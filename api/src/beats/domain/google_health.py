"""Google Health: last night's sleep, its HRV and the resting heart rate, read from
Google while somebody looks at them (docs/body-data.md).

Fitbit's own service closed in 2026 and Google Health took its place. Three daily
figures are read, never what they are made of, and only from the last week, since a
watch may sync a day late. Nothing here runs on a schedule: a page that shows the
figures, or a brief that may use them, asks for them to be fresh, and at most one read
goes out in half an hour.
"""

import asyncio
import logging
from collections.abc import Iterable
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx
from pydantic import Field

from beats.auth.sealed import Sealer, Unreadable
from beats.domain.models import BiometricDay, TzNormalizedModel
from beats.settings import Settings

logger = logging.getLogger(__name__)

SOURCE = "google_health"

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://health.googleapis.com/v4/users/me"

SLEEP = "https://www.googleapis.com/auth/googlehealth.sleep.readonly"
HEART = "https://www.googleapis.com/auth/googlehealth.health_metrics_and_measurements.readonly"
SCOPES = (SLEEP, HEART)

READ_EVERY = timedelta(minutes=30)
DAYS_READ = 7
"""How far back a read goes: a watch that was away from its phone fills in late."""

_EARLY = timedelta(minutes=2)
_PAGES = 10


class HealthConnection(TzNormalizedModel):
    """One account's access to its Google Health, `google_health_connections`. The
    tokens are sealed (`auth/sealed.py`)."""

    id: str | None = None
    refresh_token: str = ""
    access_token: str = ""
    token_expiry: datetime | None = None
    scopes: list[str] = Field(default_factory=list)
    # The person's say that the assistant may be given the figures, asked for by itself.
    assistant_reads: bool = False
    connected_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    asked_at: datetime | None = None
    read_at: datetime | None = None
    ended_at: datetime | None = None


class HealthConnectionStore(Protocol):
    async def get(self) -> HealthConnection | None: ...
    async def put(self, connection: HealthConnection, /) -> HealthConnection: ...
    async def change(self, connection: HealthConnection, /, **fields: Any) -> bool: ...
    async def claim(self, now: datetime, before: datetime) -> HealthConnection | None: ...
    async def delete(self) -> bool: ...


class HealthDays(Protocol):
    async def replace(self, day: BiometricDay) -> None: ...
    async def list_by_range(self, start: date, end: date) -> list[BiometricDay]: ...
    async def delete_day(self, day: date, source: str) -> bool: ...
    async def delete_source(self, source: str) -> int: ...
    async def has_source(self, source: str) -> bool: ...


class HealthUnreachable(Exception):
    """Google didn't answer, or not with what it says it does."""


class NothingGranted(Exception):
    """The person allowed neither sleep nor heart figures on Google's page."""


class NotLinked(Exception):
    """This Google account has no Google Health profile."""


class _Expired(Exception):
    """The access token opens nothing, though it should still have."""


class HealthEnded(Exception):
    """The access was taken back, or ran out."""


# --- What Google's answers say -------------------------------------------------------


def _whole(value: Any) -> int | None:
    """Google writes whole numbers as text."""
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def _day(value: Any) -> date | None:
    try:
        return date(value["year"], value["month"], value["day"])
    except KeyError, TypeError, ValueError:
        return None


def _woke_on(interval: dict[str, Any]) -> date | None:
    """The day a night ended on, by the clock where it was slept."""
    civil = interval.get("civilEndTime")
    if isinstance(civil, dict) and (day := _day(civil.get("date"))):
        return day
    try:
        end = datetime.fromisoformat(interval["endTime"])
        offset = float(str(interval.get("endUtcOffset") or "0s").removesuffix("s"))
        return (end.astimezone(UTC) + timedelta(seconds=offset)).date()
    except KeyError, TypeError, ValueError, OverflowError:
        return None


def nights(points: Iterable[dict[str, Any]]) -> dict[date, dict[str, Any]]:
    """Each day's night: the one Google calls the main sleep, else the longest that is
    no nap. A day with naps alone has none."""
    best: dict[date, tuple[tuple[bool, int], dict[str, Any]]] = {}
    for point in points:
        sleep = point.get("sleep") or {}
        about, summary = sleep.get("metadata") or {}, sleep.get("summary") or {}
        day = _woke_on(sleep.get("interval") or {})
        asleep = _whole(summary.get("minutesAsleep"))
        main = about.get("mainSleep") is True
        if day is None or not asleep or (about.get("nap") is True and not main):
            continue
        in_bed = _whole(summary.get("minutesInSleepPeriod"))
        night = {
            "sleep_minutes": asleep,
            "sleep_efficiency": round(min(asleep / in_bed, 1), 2) if in_bed else None,
        }
        rank = (main, asleep)
        if day not in best or rank > best[day][0]:
            best[day] = (rank, night)
    return {day: night for day, (_, night) in best.items()}


def heart_rate_variability(points: Iterable[dict[str, Any]]) -> dict[date, dict[str, Any]]:
    found: dict[date, dict[str, Any]] = {}
    for point in points:
        figure = point.get("dailyHeartRateVariability") or {}
        day = _day(figure.get("date"))
        value = figure.get("averageHeartRateVariabilityMilliseconds")
        if day and isinstance(value, int | float) and value > 0:
            found[day] = {"hrv_ms": round(float(value), 1)}
    return found


def resting_heart_rate(points: Iterable[dict[str, Any]]) -> dict[date, dict[str, Any]]:
    found: dict[date, dict[str, Any]] = {}
    for point in points:
        figure = point.get("dailyRestingHeartRate") or {}
        day, value = _day(figure.get("date")), _whole(figure.get("beatsPerMinute"))
        if day and value:
            found[day] = {"resting_hr_bpm": value}
    return found


# What is read: the type in the address, what its filter names, the scope it needs,
# what makes days of it, and the fields of a day that are its.
_FIGURES = (
    (
        "sleep",
        "sleep.interval.civil_end_time",
        SLEEP,
        nights,
        ("sleep_minutes", "sleep_efficiency"),
    ),
    (
        "daily-heart-rate-variability",
        "daily_heart_rate_variability.date",
        HEART,
        heart_rate_variability,
        ("hrv_ms",),
    ),
    (
        "daily-resting-heart-rate",
        "daily_resting_heart_rate.date",
        HEART,
        resting_heart_rate,
        ("resting_hr_bpm",),
    ),
)


def _reasons(response: httpx.Response) -> set[str]:
    try:
        details = response.json()["error"].get("details") or []
        return {d["reason"] for d in details if isinstance(d, dict) and "reason" in d}
    except AttributeError, KeyError, TypeError, ValueError:
        return set()


# --- The connection ------------------------------------------------------------------


class GoogleHealth:
    """One account's connection: made, read through, and ended."""

    def __init__(
        self, settings: Settings, user_id: str, store: HealthConnectionStore, days: HealthDays
    ) -> None:
        self._settings = settings
        self._user_id = user_id
        self._store = store
        self._days = days
        self._sealer = Sealer(settings.google_health_keys)

    @property
    def available(self) -> bool:
        """Whether this server has a Google client for it and a key for the tokens."""
        s = self._settings
        return bool(
            s.google_health_client_id and s.google_health_client_secret and s.google_health_keys
        )

    async def connection(self) -> HealthConnection | None:
        return await self._store.get()

    def auth_url(self, state: str) -> str:
        params = {
            "client_id": self._settings.google_health_client_id,
            "redirect_uri": self._settings.google_health_redirect_uri,
            "response_type": "code",
            "scope": " ".join(SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
        return f"{AUTH_URL}?{urlencode(params)}"

    async def connect(self, code: str, *, assistant_reads: bool) -> HealthConnection:
        """Take the code Google sent back, and read the first week. Raises
        `NothingGranted`, `NotLinked` or `HealthUnreachable`, and then keeps nothing."""
        async with httpx.AsyncClient(timeout=10) as client:
            tokens = await self._tokens(
                client,
                grant_type="authorization_code",
                code=code,
                redirect_uri=self._settings.google_health_redirect_uri,
            )
            refresh = tokens.get("refresh_token")
            if not refresh:
                raise HealthUnreachable("no refresh token in the answer")
            granted = [s for s in SCOPES if s in str(tokens.get("scope", "")).split()]
            try:
                if not granted:
                    raise NothingGranted
                await self._require_profile(client, tokens["access_token"])
            except NothingGranted, NotLinked, HealthUnreachable:
                # Not beside a connection that works: this would end that one too.
                stored = await self._store.get()
                if stored is None or stored.ended_at is not None:
                    await self._revoke(client, refresh)
                raise
        now = datetime.now(UTC)
        connection = await self._store.put(
            HealthConnection(
                refresh_token=self._seal(refresh, "refresh"),
                access_token=self._seal(tokens["access_token"], "access"),
                token_expiry=self._expiry(tokens),
                scopes=granted,
                assistant_reads=assistant_reads,
                connected_at=now,
            )
        )
        await self.refresh()
        return connection

    async def refresh(self) -> None:
        """Read the last days again, unless that was done within the half hour. Never
        raises: whoever asks shows what is stored either way."""
        if not self.available:
            return
        now = datetime.now(UTC)
        try:
            connection = await self._store.claim(now, now - READ_EVERY)
            if connection is None:
                return
            async with asyncio.timeout(12):
                try:
                    await self._read(connection, now)
                except _Expired:
                    # A new one says whether the access is over or the token alone was.
                    connection.token_expiry = None
                    await self._read(connection, now)
        except HealthEnded:
            # What it stored stays: whether it goes is the person's to say. So does the
            # refresh token, which may still be good at Google (no profile any more, or
            # sealed under a key that is gone) and is what disconnecting revokes.
            await self._store.change(connection, ended_at=now, access_token="", token_expiry=None)
        except _Expired, HealthUnreachable, TimeoutError:
            logger.warning("GOOGLE_HEALTH_UNREADABLE: a read did not come through", exc_info=True)

    async def allow_assistant(self, allowed: bool) -> bool:
        connection = await self._store.get()
        return connection is not None and await self._store.change(
            connection, assistant_reads=allowed
        )

    async def disconnect(self, *, delete_figures: bool) -> bool | None:
        """End it here and at Google, and delete what was read where the person says so.
        Whether Google confirmed; None when nothing was connected. The connection goes
        first, so that a read under way writes nothing after it (`_write`)."""
        connection = await self._store.get()
        await self._store.delete()
        if delete_figures:
            await self._days.delete_source(SOURCE)
        if connection is None:
            return None
        try:
            token = self._open(connection.refresh_token, "refresh")
        except HealthEnded:
            return False
        async with httpx.AsyncClient(timeout=10) as client:
            revoked = await self._revoke(client, token)
        if delete_figures:
            # Again, for the one day a read under way may have been writing.
            await self._days.delete_source(SOURCE)
        return revoked

    async def days_kept(self) -> bool:
        return await self._days.has_source(SOURCE)

    # --- Reading ---

    async def _read(self, connection: HealthConnection, now: datetime) -> None:
        async with httpx.AsyncClient(timeout=10) as client:
            access = await self._access(client, connection)
            # A day more at the end: it is tomorrow somewhere.
            first, after = now.date() - timedelta(days=DAYS_READ), now.date() + timedelta(days=2)
            asked = [figure for figure in _FIGURES if figure[2] in connection.scopes]
            answers = await asyncio.gather(
                *(self._points(client, access, kind, field, first, after)
                  for kind, field, _, _, _ in asked)
            )  # fmt: skip
        read: dict[date, dict[str, Any]] = {}
        fields: list[str] = []
        for (_, _, _, days_of, owned), points in zip(asked, answers, strict=True):
            if points is None:
                continue
            fields += owned
            for day, values in days_of(points).items():
                if first <= day < after:
                    read.setdefault(day, {}).update(values)
        if not fields:
            raise HealthUnreachable("no figure could be read")
        await self._write(connection, read, fields, first, after - timedelta(days=1))
        await self._store.change(connection, read_at=now)

    async def _write(
        self,
        connection: HealthConnection,
        read: dict[date, dict[str, Any]],
        fields: list[str],
        first: date,
        last: date,
    ) -> None:
        """Make the stored days what Google says now: a night taken out there goes here
        too. A figure that wasn't read stays as it was."""
        stored = {
            d.date: d for d in await self._days.list_by_range(first, last) if d.source == SOURCE
        }
        for day in sorted(stored.keys() | read.keys()):
            # Asked before each: somebody may disconnect, and delete them, meanwhile.
            current = await self._store.get()
            if current is None or current.id != connection.id:
                return
            before = stored.get(day) or BiometricDay(date=day, source=SOURCE)
            after = before.model_copy(
                update={
                    **{field: read.get(day, {}).get(field) for field in fields},
                    "created_at": datetime.now(UTC),
                }
            )
            if any(
                getattr(after, field) is not None
                for field in ("sleep_minutes", "hrv_ms", "resting_hr_bpm")
            ):
                await self._days.replace(after)
            else:
                await self._days.delete_day(day, SOURCE)

    async def _points(
        self,
        client: httpx.AsyncClient,
        access: str,
        kind: str,
        field: str,
        first: date,
        after: date,
    ) -> list[dict[str, Any]] | None:
        """Every record of a type in [first, after), or None where Google gave none of
        them, so that what is stored is left alone."""
        params = {"filter": f'{field} >= "{first}" AND {field} < "{after}"', "pageSize": "25"}
        points: list[dict[str, Any]] = []
        for _ in range(_PAGES):
            try:
                response = await client.get(
                    f"{API}/dataTypes/{kind}/dataPoints:reconcile",
                    headers={"Authorization": f"Bearer {access}"},
                    params=params,
                )
            except httpx.HTTPError:
                return None
            if response.status_code == 401:
                raise _Expired
            if "ACCOUNT_NOT_LINKED" in _reasons(response):
                raise HealthEnded
            if response.status_code != 200:
                # Never the body: it may hold the figures.
                logger.warning(
                    "GOOGLE_HEALTH_UNREADABLE: %s answered %s", kind, response.status_code
                )
                return None
            try:
                page = response.json()
                points += [p for p in page.get("dataPoints") or [] if isinstance(p, dict)]
                following = page.get("nextPageToken")
            except AttributeError, TypeError, ValueError:
                return None
            if not following:
                return points
            params = {**params, "pageToken": following}
        return None

    # --- Tokens ---

    async def _access(self, client: httpx.AsyncClient, connection: HealthConnection) -> str:
        """A token that still works, renewed as this read needs it."""
        expiry = connection.token_expiry
        if expiry is not None and expiry - _EARLY > datetime.now(UTC):
            return self._open(connection.access_token, "access")
        refresh = self._open(connection.refresh_token, "refresh")
        tokens = await self._tokens(client, grant_type="refresh_token", refresh_token=refresh)
        changed: dict[str, Any] = {
            "access_token": self._seal(tokens["access_token"], "access"),
            "token_expiry": self._expiry(tokens),
        }
        if tokens.get("refresh_token"):
            changed["refresh_token"] = self._seal(tokens["refresh_token"], "refresh")
        if tokens.get("scope"):
            connection.scopes = [s for s in SCOPES if s in str(tokens["scope"]).split()]
            changed["scopes"] = connection.scopes
        await self._store.change(connection, **changed)
        return tokens["access_token"]

    async def _tokens(self, client: httpx.AsyncClient, **grant: str) -> dict[str, Any]:
        try:
            response = await client.post(
                TOKEN_URL,
                data={
                    **grant,
                    "client_id": self._settings.google_health_client_id,
                    "client_secret": self._settings.google_health_client_secret,
                },
            )
            answer = response.json()
            if response.status_code == 400 and answer.get("error") == "invalid_grant":
                raise HealthEnded
            if response.status_code != 200 or not answer.get("access_token"):
                raise HealthUnreachable(f"the token endpoint answered {response.status_code}")
            return answer
        except (httpx.HTTPError, AttributeError, ValueError) as e:
            raise HealthUnreachable("the token endpoint didn't answer") from e

    async def _require_profile(self, client: httpx.AsyncClient, access: str) -> None:
        try:
            response = await client.get(
                f"{API}/identity", headers={"Authorization": f"Bearer {access}"}
            )
        except httpx.HTTPError as e:
            raise HealthUnreachable("no answer about the profile") from e
        if "ACCOUNT_NOT_LINKED" in _reasons(response):
            raise NotLinked
        if response.status_code != 200:
            raise HealthUnreachable(f"the profile answered {response.status_code}")

    async def _revoke(self, client: httpx.AsyncClient, token: str) -> bool:
        try:
            response = await client.post(REVOKE_URL, data={"token": token})
        except httpx.HTTPError:
            return False
        # 400 is a token that no longer opens anything, which is what was asked.
        return response.status_code in (200, 400)

    @staticmethod
    def _expiry(tokens: dict[str, Any]) -> datetime:
        return datetime.now(UTC) + timedelta(seconds=_whole(tokens.get("expires_in")) or 3600)

    def _seal(self, token: str, kind: str) -> str:
        return self._sealer.seal(token, f"google-health:{kind}:{self._user_id}")

    def _open(self, sealed: str, kind: str) -> str:
        try:
            return self._sealer.open(sealed, f"google-health:{kind}:{self._user_id}")
        except Unreadable as e:
            raise HealthEnded from e
