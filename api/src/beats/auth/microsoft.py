"""Signing in with Microsoft: OpenID Connect, from as many issuers as it has customers.

Everybody signs in at one address, and the ID token names the directory they are in (`tid`,
a company's or the one that all personal accounts share) as its issuer. So the issuer a
token may name is a template filled in with its own `tid`, and the key that signed it has
to be one Microsoft publishes for that issuer
(https://learn.microsoft.com/en-us/entra/identity-platform/access-tokens#validate-the-issuer).

A deployment for one company configures that directory's own issuer instead, and no other
is let in.
"""

import re
from typing import Any

from beats.auth.oidc import OIDCProvider

MICROSOFT = "https://login.microsoftonline.com/"

_TEMPLATE = f"{MICROSOFT}{{tenantid}}/v2.0"
# Any account, and any company's. What each one's document names is the template.
_FOR_MANY = {f"{MICROSOFT}common/v2.0", f"{MICROSOFT}organizations/v2.0"}
_DIRECTORY = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
_PERSONAL = "9188040d-6c67-4c5b-b112-36a304b66dad"


class MicrosoftSignIn(OIDCProvider):
    # It sends no `iss` beside a code.
    own_callback_only = True
    asks_which_account = True

    @property
    def discovered_issuer(self) -> str:
        return _TEMPLATE if self.config.issuer in _FOR_MANY else self.config.issuer

    def _issuer_for(self, claims: dict[str, Any], jwk: dict[str, Any]) -> str | None:
        directory = claims.get("tid")
        if not isinstance(directory, str) or not _DIRECTORY.fullmatch(directory):
            return None
        # A personal account's keys are published for its directory alone, so that none of
        # them can sign for a company.
        theirs = str(jwk.get("issuer")).replace("{tenantid}", directory)
        for_us = self.discovered_issuer.replace("{tenantid}", directory)
        return for_us if theirs == for_us else None

    def _managed(self, claims: dict[str, Any]) -> bool:
        return claims["tid"] != _PERSONAL
