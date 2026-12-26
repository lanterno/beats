import base64
import ipaddress
import os
import re
from pathlib import Path
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from beats.brand import APP_NAME

# RFC 7518 §3.2 requires at least 32 bytes for HS256 HMAC keys.
# Anything shorter is rejected: pyjwt logs InsecureKeyLengthWarning,
# but more importantly an attacker who can guess or brute-force a
# short shared secret can mint arbitrary session tokens for any user.
JWT_SECRET_MIN_BYTES = 32

# What `.env.example` holds, for a local run. The repository is public, so whoever reads
# it could sign a session for any account of a server that kept it.
JWT_SECRET_OF_THE_EXAMPLE = "local-dev-secret-change-in-production"

# AES-256.
SEALING_KEY_BYTES = 32

_api_dir = Path(__file__).resolve().parent.parent.parent

# Which env file to load, named explicitly. conftest.py points this at
# .env.test before any test module imports this one. It used to be inferred by
# scanning sys.argv for the substring "test", which meant any argument that
# happened to contain it — a path, a module name, a --latest flag — silently
# swung the whole application onto test configuration.
_env_file = _api_dir / os.getenv("BEATS_ENV_FILE", ".env")


def is_private_in_transit(url: str) -> bool:
    """HTTPS, or plain http that never leaves this machine."""
    parsed = urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1")
    return parsed.scheme == "https" or (parsed.scheme == "http" and local)


def _require_https(url: str, what: str) -> None:
    """HTTPS, except on this machine: a code or a client secret sent in the
    clear can be read by anyone on the path, and a local IdP for development
    has no certificate."""
    if not is_private_in_transit(url):
        raise ValueError(f"{what} must be an https:// URL (http:// only for localhost): {url}")


def _keys(listed: str) -> list[str]:
    return [key.strip() for key in listed.split(",") if key.strip()]


class OIDCProviderSettings(BaseModel):
    """One provider people can sign in with: by OpenID Connect, or GitHub."""

    # Same reason as Settings below: a bad provider entry must not print the
    # client secret it was read from.
    model_config = ConfigDict(hide_input_in_errors=True)

    # Names the provider in URLs and on a linked identity. Changing it later
    # leaves existing links working (they are keyed on issuer and subject)
    # but listed under the old id until the next sign-in through it.
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,31}$")
    # On the button: "Continue with <name>".
    name: str = Field(min_length=1)
    # Exactly as the provider's discovery document states it; the ID token's
    # `iss` must equal it. Microsoft's `common/v2.0` is the exception, whose
    # document states a template (`auth/microsoft.py`).
    issuer: str
    client_id: str = Field(min_length=1)
    # Empty for a public client. PKCE protects the code either way; a
    # confidential client adds the secret on top.
    client_secret: str = ""
    scopes: str = "openid email profile"
    # Whether someone the provider vouches for, but who has no account here
    # yet, can make one. Off unless named: a provider like Google vouches for
    # everyone with an account there, which is rarely who should get in.
    allow_signup: bool = False
    # A callback of this provider's own, `…/auth/callback/<id>`, in place of the one
    # they share (OIDC_REDIRECT_URI): which of two providers sent the browser back
    # can then be told by the address. Register both with it, since a web app from
    # before there were any uses the shared one.
    redirect_uri: str = ""

    @model_validator(mode="after")
    def _own_callback(self) -> OIDCProviderSettings:
        if self.redirect_uri:
            _require_https(self.redirect_uri, "redirect_uri")
            if not self.redirect_uri.endswith(f"/auth/callback/{self.id}"):
                raise ValueError(f"redirect_uri must end in /auth/callback/{self.id}")
        return self

    @field_validator("issuer")
    @classmethod
    def _issuer_https(cls, v: str) -> str:
        _require_https(v, "issuer")
        return v.rstrip("/")

    @field_validator("scopes")
    @classmethod
    def _scopes_openid(cls, v: str) -> str:
        if "openid" not in v.split():
            raise ValueError("scopes must include openid")
        return v


class Settings(BaseSettings):
    # `hide_input_in_errors` is why a failed start is safe to read. Settings()
    # is built at import, so a missing or malformed setting raises before the
    # app exists and the traceback is all a Cloud Run revision leaves behind.
    # Without it pydantic appends `input_value=` to every error — for a missing
    # field that is a shortened copy of the whole env mapping it read (the
    # start of DB_DSN, the tail of JWT_SECRET), and for a JWT_SECRET under 32
    # bytes it is the secret itself. The field name and the reason are enough
    # to fix a deployment; the value never needs printing.
    model_config = SettingsConfigDict(
        env_file=_env_file,
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    # Database settings
    db_dsn: str = Field(default="mongodb://localhost:27017", validation_alias="DB_DSN")
    db_name: str = Field(default="beats", validation_alias="DB_NAME")

    # WebAuthn settings
    webauthn_rp_id: str = Field(default="localhost", validation_alias="WEBAUTHN_RP_ID")
    # Display only: the browser shows it in the passkey prompt. Credentials are
    # bound to the RP ID above, so changing the name strands no one.
    webauthn_rp_name: str = Field(default=APP_NAME, validation_alias="WEBAUTHN_RP_NAME")
    webauthn_origin: str = Field(
        default="http://localhost:8080", validation_alias="WEBAUTHN_ORIGIN"
    )

    # The origin this API answers on, as a browser or an assistant writes it.
    # Assistants that sign in (docs/mcp.md) are told it, and compare what they
    # are told with the address they called, so it is named here and never
    # read off a request's Host. Unset, it is the web app's origin, which is
    # right wherever one host serves both; on lifepete.com they are two
    # (terraform/cloudrun.tf).
    api_origin: str = Field(default="", validation_alias="API_ORIGIN")

    @field_validator("api_origin")
    @classmethod
    def _validate_api_origin(cls, v: str) -> str:
        origin = v.strip().rstrip("/").lower()
        if origin and not re.fullmatch(r"https?://[^/?#@\s]+", origin):
            raise ValueError("API_ORIGIN must be an origin, such as https://api.example.com")
        return origin

    # JWT settings
    jwt_secret: str = Field(validation_alias="JWT_SECRET")

    @field_validator("jwt_secret")
    @classmethod
    def _validate_jwt_secret_length(cls, v: str) -> str:
        """JWT_SECRET must be at least 32 bytes (RFC 7518 §3.2 for
        HS256). A shorter secret lets an attacker who can guess
        or brute-force the shared key mint session tokens for
        any user. Generate one with: `openssl rand -base64 48`."""
        if len(v.encode("utf-8")) < JWT_SECRET_MIN_BYTES:
            raise ValueError(
                f"JWT_SECRET must be at least {JWT_SECRET_MIN_BYTES} bytes "
                f"(got {len(v.encode('utf-8'))}). "
                "Generate one with: openssl rand -base64 48"
            )
        return v

    @model_validator(mode="after")
    def _refuse_the_examples_secret(self) -> Settings:
        host = urlparse(self.webauthn_origin).hostname
        if self.jwt_secret == JWT_SECRET_OF_THE_EXAMPLE and host not in ("localhost", "127.0.0.1"):
            raise ValueError(
                "JWT_SECRET is the one of .env.example, which anybody can read and sign in "
                "with. Generate one with: openssl rand -base64 48. Everybody then signs in "
                "again, and every device pairs again"
            )
        return self

    # The proxies in front of this API whose X-Forwarded-For is believed, as
    # IP addresses and CIDR networks, comma-separated. The client's address —
    # what every rate limit keys on — is the right-most X-Forwarded-For entry
    # not written by one of them (uvicorn's ProxyHeadersMiddleware, which
    # server.py installs with this list). Each proxy appends the address it
    # saw, so that entry is the one a client cannot write itself; the entries
    # to its left are whatever the client sent.
    #
    # Required, and no `*`: every deployment names its own proxies, because a
    # wrong value fails quietly in one of two ways. Trust too little and every
    # visitor shares the proxy's address and one rate-limit bucket (what Cloud
    # Run's front end did to all of them, at 169.254.169.126); trust everything
    # and a client picks its own address, and with it a fresh bucket per
    # request.
    #   Cloud Run  169.254.0.0/16 (terraform/cloudrun.tf: the platform connects
    #              from link-local, which nothing on the internet can)
    #   self-host  the compose network nginx proxies from (compose.selfhost.yml)
    #   local      127.0.0.1: nothing stands in front, and loopback is this machine
    forwarded_allow_ips: str = Field(validation_alias="FORWARDED_ALLOW_IPS")

    @field_validator("forwarded_allow_ips")
    @classmethod
    def _validate_forwarded_allow_ips(cls, v: str) -> str:
        """Every entry an address or a network, checked here because uvicorn
        reads one it cannot parse as a name no address ever matches, which
        would trust nothing without saying so."""
        entries = [entry.strip() for entry in v.split(",")]
        for entry in entries:
            if entry == "*":
                raise ValueError(
                    "FORWARDED_ALLOW_IPS must name the proxies, not '*': trusting every "
                    "address lets a client choose its own address in X-Forwarded-For"
                )
            try:
                network = ipaddress.ip_network(entry)
            except ValueError:
                raise ValueError(
                    f"FORWARDED_ALLOW_IPS entry {entry!r} is not an IP address or a "
                    "CIDR network (one with no host bits set, e.g. 169.254.0.0/16)"
                ) from None
            if network.prefixlen == 0:
                raise ValueError(
                    f"FORWARDED_ALLOW_IPS entry {entry!r} spans every address, which is '*'"
                )
        return ",".join(entries)

    # Google Calendar OAuth (optional)
    google_client_id: str = Field(default="", validation_alias="GOOGLE_CLIENT_ID")
    google_client_secret: str = Field(default="", validation_alias="GOOGLE_CLIENT_SECRET")
    google_redirect_uri: str = Field(
        default="http://localhost:8080/settings?calendar=callback",
        validation_alias="GOOGLE_REDIRECT_URI",
    )

    # Google Health (optional, docs/body-data.md): off unless all but the address are set.
    # A client of a Google Cloud project of its own, since taking one access away at
    # Google takes every access that project was given. The key is what the tokens are
    # encrypted under, made and replaced as SECOND_FACTOR_KEY is; without it, whoever
    # had connected connects again.
    google_health_client_id: str = Field(default="", validation_alias="GOOGLE_HEALTH_CLIENT_ID")
    google_health_client_secret: str = Field(
        default="", validation_alias="GOOGLE_HEALTH_CLIENT_SECRET"
    )
    google_health_redirect_uri: str = Field(
        default="http://localhost:8080/settings?google-health=callback",
        validation_alias="GOOGLE_HEALTH_REDIRECT_URI",
    )
    google_health_key: str = Field(default="", validation_alias="GOOGLE_HEALTH_KEY")

    # GitHub OAuth (optional)
    github_client_id: str = Field(default="", validation_alias="GITHUB_CLIENT_ID")
    github_client_secret: str = Field(default="", validation_alias="GITHUB_CLIENT_SECRET")
    github_redirect_uri: str = Field(
        default="http://localhost:8080/settings?github=callback",
        validation_alias="GITHUB_REDIRECT_URI",
    )

    # Single sign-on through OpenID Connect (optional second front door)
    #
    # Beats keeps its own email + passkey login exactly as it is. Each entry
    # here adds a "Continue with <name>" button for one OIDC provider —
    # Google, Microsoft, Keycloak, Authentik, anything that publishes
    # `/.well-known/openid-configuration`, and GitHub, which is read another way
    # (`auth/github.py`). Microsoft's issuer for any account is
    # `https://login.microsoftonline.com/common/v2.0`. Empty (the default) means no
    # buttons and /api/auth/sso/* answering that nothing is configured.
    #
    # Set as JSON, e.g.
    #   OIDC_PROVIDERS='[{"id": "google", "name": "Google",
    #     "issuer": "https://accounts.google.com",
    #     "client_id": "…", "client_secret": "…"}]'
    oidc_providers: list[OIDCProviderSettings] = Field(
        default_factory=list, validation_alias="OIDC_PROVIDERS"
    )

    # Where every provider sends the browser back, unless it has a `redirect_uri` of
    # its own: the web app's `/auth/callback`, which hands the code to the API.
    # Register exactly this URL with each provider. One per deployment — `https://lifepete.com/auth/callback`
    # for the split deployment, the same origin as the API for a single-origin
    # one. Required as soon as one provider is configured: guessing it from
    # a request's Host would let that header choose where a code is sent.
    oidc_redirect_uri: str = Field(default="", validation_alias="OIDC_REDIRECT_URI")

    @model_validator(mode="after")
    def _validate_oidc(self) -> Settings:
        if not self.oidc_providers:
            return self
        if not self.oidc_redirect_uri:
            raise ValueError("OIDC_REDIRECT_URI is required when OIDC_PROVIDERS is set")
        _require_https(self.oidc_redirect_uri, "OIDC_REDIRECT_URI")
        ids = [p.id for p in self.oidc_providers]
        duplicates = sorted({i for i in ids if ids.count(i) > 1})
        if duplicates:
            raise ValueError(f"OIDC_PROVIDERS repeats the id(s): {', '.join(duplicates)}")
        return self

    # The mail server, and the address mail comes from: both, or neither for a
    # deployment that sends none. `smtps://user:password@host:465`, or `smtp://`
    # for STARTTLS, the password percent-encoded; `smtp+insecure://` is for a
    # catcher on this machine. The address is a plain one, on a domain whose SPF,
    # DKIM and DMARC name that server. Replies go to it, or to `mail_reply_to` where
    # it has no mailbox. Checked as they are read (`beats/infrastructure/mail.py`), at
    # startup.
    mail_smtp_url: str = Field(default="", validation_alias="MAIL_SMTP_URL")
    mail_from: str = Field(default="", validation_alias="MAIL_FROM")
    mail_reply_to: str = Field(default="", validation_alias="MAIL_REPLY_TO")

    @model_validator(mode="after")
    def _validate_mail(self) -> Settings:
        if bool(self.mail_smtp_url) != bool(self.mail_from):
            raise ValueError("MAIL_SMTP_URL and MAIL_FROM are set together or not at all")
        return self

    # Whether an address can sign somebody in, by a code sent to it. Without mail it
    # can't, and this then counts for nothing rather than stopping the start: emptying
    # the two above is how mail is turned off in a hurry. Somebody may have no other way
    # in, so turning this off shuts people out (docs/account-controls.md).
    email_sign_in: bool = Field(default=False, validation_alias="EMAIL_SIGN_IN")

    # Whether a webhook may be sent to an address off the public internet: this
    # machine, its network, a home's. Off, a webhook's host must resolve to public
    # addresses alone, when it is registered and again at each delivery, which goes
    # to the address checked. On is for a self-hosted instance whose webhooks go to
    # the machines beside it, and never for one strangers can sign up to
    # (docs/webhooks.md).
    webhooks_to_private_addresses: bool = Field(
        default=False, validation_alias="WEBHOOKS_TO_PRIVATE_ADDRESSES"
    )

    # The keys an authenticator app's secret is encrypted under (docs/account-controls.md
    # § The authenticator app), comma-separated: the first encrypts, and all of them
    # decrypt, so a new one goes in front of the old. None, and nobody is offered an
    # app here. Losing one leaves whoever has the app on with their recovery codes, so
    # it isn't made from JWT_SECRET, which may change.
    second_factor_key: str = Field(default="", validation_alias="SECOND_FACTOR_KEY")

    @field_validator("second_factor_key", "google_health_key")
    @classmethod
    def _validate_sealing_key(cls, v: str, info: ValidationInfo) -> str:
        for key in _keys(v):
            try:
                right = len(base64.b64decode(key, validate=True)) == SEALING_KEY_BYTES
            except ValueError:
                right = False
            if not right:
                raise ValueError(
                    f"{str(info.field_name).upper()} must be {SEALING_KEY_BYTES} bytes in base64. "
                    "Generate one with: openssl rand -base64 32"
                )
        return v

    @property
    def second_factor_keys(self) -> list[bytes]:
        return [base64.b64decode(key) for key in _keys(self.second_factor_key)]

    @property
    def google_health_keys(self) -> list[bytes]:
        return [base64.b64decode(key) for key in _keys(self.google_health_key)]

    # Per-account write ceilings (docs/account-controls.md § Per-account limits): the first
    # rate limits on the routes a hostile or broken client can flood, keyed on
    # the account rather than the address. None (the default) means no limit —
    # each is turned on by setting it, and **before one is turned on, check it
    # against the per-account rate those routes actually see** in the request
    # logs: a default that refuses a real client is a 429 storm in the SPA's
    # sync engine, which retries 429. Recommended starting values, about ten
    # times the clients' own cadence: 120 (beats), 60 (signals — the daemon
    # flushes once a minute and replays at most its 32-window buffer), 10
    # (imports — a restore is a few calls, not a stream). An `account_limits`
    # document may set a different ceiling for one account; these are the
    # defaults beneath it. Counted per instance, like the IP limits and by the
    # same decision (the comment above `limiter` in beats/api/routers/auth.py).
    writes_per_minute_beats: int | None = Field(
        default=None, validation_alias="WRITES_PER_MINUTE_BEATS"
    )
    writes_per_minute_signals: int | None = Field(
        default=None, validation_alias="WRITES_PER_MINUTE_SIGNALS"
    )
    imports_per_hour: int | None = Field(default=None, validation_alias="IMPORTS_PER_HOUR")

    # AI Coach (Stage 2)
    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")
    # Sonnet 5.5, at $2/$10 per Mtok. Set COACH_MODEL=claude-opus-5-5 for the
    # stronger model at $4/$20 — coach/pricing.py bills either correctly.
    coach_model: str = Field(default="claude-sonnet-5-5", validation_alias="COACH_MODEL")
    coach_monthly_budget_usd: float = Field(
        default=10.0, validation_alias="COACH_MONTHLY_BUDGET_USD"
    )


settings = Settings()
