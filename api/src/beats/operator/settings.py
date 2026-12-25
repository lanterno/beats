"""The operator deployment's settings — and nothing of the API's.

Deliberately not `beats.settings`, which requires `JWT_SECRET`: the operator
deployment never holds it, because holding it is holding every user's session
(docs/backoffice.md § Authentication). That isn't a rule enforced at
runtime — this class simply has no such field, and `operator_server` composes
nothing that reads it.
"""

import os
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_api_dir = Path(__file__).resolve().parent.parent.parent.parent

# Named like BEATS_ENV_FILE and for the same reason (beats/settings.py): which
# file to load is said, never inferred. `.env.operator` is gitignored like
# `.env`.
_env_file = _api_dir / os.getenv("BEATS_OPERATOR_ENV_FILE", ".env.operator")


class OperatorIdentity(BaseModel):
    """One person the allowlist admits, keyed on IAP's stable `sub`.

    The email is shown on `/me` and in the audit, never matched: an address
    can change hands, which is the same reason an SSO identity is keyed on
    issuer + subject (`auth/sso_accounts.py`). Two roles from day one, so a
    second person can look without acting: a `viewer` reads every page and
    runs no command.
    """

    sub: str = Field(min_length=1)
    email: str = ""
    role: Literal["viewer", "operator"] = "viewer"


class OperatorSettings(BaseSettings):
    # Same reasoning as Settings (beats/settings.py): a failed start must not
    # print the env mapping it read.
    model_config = SettingsConfigDict(
        env_file=_env_file,
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
    )

    # The operator's own database credential — in production a user whose
    # grant is the short write list in terraform/README.md's Operator
    # Deployment section, never the API's.
    db_dsn: str = Field(default="mongodb://localhost:27017", validation_alias="OPERATOR_DB_DSN")
    db_name: str = Field(default="beats", validation_alias="OPERATOR_DB_NAME")

    # The IAP audience the assertion's `aud` must equal:
    # /projects/PROJECT_NUMBER/locations/REGION/services/beats-operator,
    # with the project number, not its id.
    iap_audience: str = Field(default="", validation_alias="OPERATOR_IAP_AUDIENCE")

    # Locally, stands in for the IAP assertion the way BEATS_TEST_ENV stands
    # in for testcontainers: the value is the `sub` every request is treated
    # as. Exactly one of it and the audience may be set — a stand-in left in
    # a deployment's environment stops the deploy instead of replacing the
    # wall, and a deployment with neither has no way in rather than an open
    # one.
    dev_operator: str = Field(default="", validation_alias="BACKOFFICE_DEV_OPERATOR")

    # Who may act, by IAP's `sub`. IAP's IAM binding says who reaches the
    # app; this says what they may do, so an IAM grant made by mistake
    # reaches a 403. JSON, e.g.
    #   OPERATOR_ALLOWLIST='[{"sub": "accounts.google.com:1234",
    #     "email": "op@example.com", "role": "operator"}]'
    allowlist: list[OperatorIdentity] = Field(
        default_factory=list, validation_alias="OPERATOR_ALLOWLIST"
    )

    # The owner's own accounts, by id as JSON, which are in no figure of the
    # Results page (infrastructure/operator_cohorts.py): somebody who builds the
    # product would otherwise count as a person who stayed.
    own_accounts: list[str] = Field(default_factory=list, validation_alias="OPERATOR_OWN_ACCOUNTS")

    # The app's own origin, which the command check compares `Origin`
    # against: the run.app URL in production, the Vite dev server locally.
    origin: str = Field(default="http://localhost:8081", validation_alias="OPERATOR_ORIGIN")

    # Mirrors the API's COACH_MONTHLY_BUDGET_USD — the operator deployment
    # cannot read beats.settings, so what "near the cap" means on the landing
    # page is set here, to the same value. Display and attention math only;
    # the API's own setting is what refuses.
    coach_monthly_budget_usd: float = Field(
        default=10.0, validation_alias="COACH_MONTHLY_BUDGET_USD"
    )

    # Live health (operator/health.py). Both are set by Terraform beside the
    # values above, and both default to what a fresh deployment has, so
    # nobody deploying sets either by hand. Off Google Cloud they are unused.
    api_service_name: str = Field(default="beats-api", validation_alias="OPERATOR_API_SERVICE")
    api_max_instances: int | None = Field(
        default=None, validation_alias="OPERATOR_API_MAX_INSTANCES"
    )

    # The cluster's storage limit, in MB of 1,048,576 bytes, as Atlas counts
    # it: the documents uncompressed plus their indexes (Capacity's database
    # tile, and a row on the queue near it — operator/reads.py). Set by
    # Terraform, whose default is the free tier's 512 MB, and changed in the
    # same edit as the tier, which is resized by hand in Atlas: nothing asks
    # Atlas, so no Atlas key is held here. Unset is no ceiling, as on a
    # dedicated tier sized by hand.
    database_storage_limit_mb: int | None = Field(
        default=None, gt=0, validation_alias="OPERATOR_DATABASE_STORAGE_LIMIT_MB"
    )

    # The API's deploy state (operator/deploy_state.py): the region its
    # service is read in, set by Terraform. Unset, the state reads as
    # "unavailable", and so does the API's commit on the releases page.
    api_region: str = Field(default="", validation_alias="OPERATOR_API_REGION")

    # Release history (operator/releases.py). The web origin is set by
    # Terraform; the repository has the project's own as default. Unset, the
    # web app's commit reads as "unknown" and the rest of the page answers.
    web_origin: str = Field(default="", validation_alias="OPERATOR_WEB_ORIGIN")
    # The deploy freeze's bucket (operator/deploy_freeze.py), set by Terraform.
    freeze_bucket: str = Field(default="", validation_alias="OPERATOR_FREEZE_BUCKET")
    # The public status file's bucket (operator/status_page.py), set by Terraform.
    status_bucket: str = Field(default="", validation_alias="OPERATOR_STATUS_BUCKET")
    # The marketing and sales plan's bucket (operator/plan.py), set by Terraform,
    # and the same file from disk for local development.
    plans_bucket: str = Field(default="", validation_alias="OPERATOR_PLANS_BUCKET")
    # Where the owner's answers to it are kept (operator/plan_answers.py).
    plan_answers_bucket: str = Field(default="", validation_alias="OPERATOR_PLAN_ANSWERS_BUCKET")
    plan_file: Path | None = Field(default=None, validation_alias="OPERATOR_PLAN_FILE")
    github_repository: str = Field(
        default="lanterno/beats", validation_alias="OPERATOR_GITHUB_REPOSITORY"
    )

    @model_validator(mode="after")
    def _exactly_one_door(self) -> OperatorSettings:
        if bool(self.iap_audience) == bool(self.dev_operator):
            raise ValueError(
                "exactly one of OPERATOR_IAP_AUDIENCE and BACKOFFICE_DEV_OPERATOR must be set: "
                "the audience is production's wall, the stand-in is local development's, and "
                "neither means no way in"
            )
        if self.plan_file and not self.dev_operator:
            raise ValueError("OPERATOR_PLAN_FILE is for local development, beside the stand-in")
        subs = [i.sub for i in self.allowlist]
        duplicates = sorted({s for s in subs if subs.count(s) > 1})
        if duplicates:
            raise ValueError(f"OPERATOR_ALLOWLIST repeats the sub(s): {', '.join(duplicates)}")
        return self

    @property
    def database_storage_limit_bytes(self) -> int | None:
        if self.database_storage_limit_mb is None:
            return None
        return self.database_storage_limit_mb * 1024 * 1024

    def identity_for(self, sub: str) -> OperatorIdentity | None:
        return next((i for i in self.allowlist if i.sub == sub), None)
