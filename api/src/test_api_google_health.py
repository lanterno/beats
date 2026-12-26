"""Google Health over HTTP: connecting, reading, the assistant's say and ending it
(docs/body-data.md). Google is `FakeGoogle`, which answers in the shapes of its
published reference; no test reaches the real one."""

import base64
import json
from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from beats.domain import google_health
from beats.domain.google_health import HEART, SLEEP, nights
from beats.settings import settings

KEY = base64.b64encode(b"h" * 32).decode()
TODAY = datetime.now(UTC).date()
YESTERDAY = TODAY - timedelta(days=1)


def _civil(day: date) -> dict:
    return {"year": day.year, "month": day.month, "day": day.day}


def night(day: date, asleep: int, in_bed: int | None = None, **about) -> dict:
    """As Google writes one: whole numbers are text."""
    summary = {"minutesAsleep": str(asleep)}
    if in_bed:
        summary["minutesInSleepPeriod"] = str(in_bed)
    end = f"{day.isoformat()}T07:00:00Z"
    return {
        "sleep": {
            "interval": {"endTime": end, "civilEndTime": {"date": _civil(day)}},
            "metadata": about,
            "summary": summary,
        }
    }


class FakeGoogle:
    def __init__(self) -> None:
        self.scope = f"{SLEEP} {HEART}"
        self.identity = httpx.Response(200, json={"healthUserId": "h"})
        self.refresh = httpx.Response(200, json={"access_token": "fresh", "expires_in": 3599})
        self.sleep = [night(YESTERDAY, 420, 480)]
        self.hrv = [
            {
                "dailyHeartRateVariability": {
                    "date": _civil(YESTERDAY),
                    "averageHeartRateVariabilityMilliseconds": 41.26,
                }
            }
        ]
        self.pulse = [
            {"dailyRestingHeartRate": {"date": _civil(YESTERDAY), "beatsPerMinute": "58"}}
        ]
        self.failing: dict[str, int] = {}
        self.failure: dict = {"error": {}}
        self.dead_tokens: set[str] = set()
        self.calls: list[str] = []
        self.revoked: list[str] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append(url)
        if url == google_health.REVOKE_URL:
            self.revoked += parse_qs(request.content.decode())["token"]
            return httpx.Response(200)
        if url == google_health.TOKEN_URL:
            if parse_qs(request.content.decode())["grant_type"] == ["refresh_token"]:
                return self.refresh
            first = {"access_token": "first", "refresh_token": "lasting", "expires_in": 3599}
            return httpx.Response(200, json={**first, "scope": self.scope})
        if request.headers["Authorization"].removeprefix("Bearer ") in self.dead_tokens:
            return httpx.Response(401, json={"error": {"code": 401}})
        if request.url.path.endswith("/identity"):
            return self.identity
        kind = request.url.path.split("/")[-2]
        if kind in self.failing:
            return httpx.Response(self.failing[kind], json=self.failure)
        points = {
            "sleep": self.sleep,
            "daily-heart-rate-variability": self.hrv,
            "daily-resting-heart-rate": self.pulse,
        }[kind]
        # A page each, so that following the pages is part of every read.
        at = int(request.url.params.get("pageToken", "0"))
        page: dict = {"dataPoints": points[at : at + 1]}
        if at + 1 < len(points):
            page["nextPageToken"] = str(at + 1)
        return httpx.Response(200, json=page)


@pytest.fixture
def google(monkeypatch, client, auth_headers):
    fake = FakeGoogle()
    real = httpx.AsyncClient
    monkeypatch.setattr(
        google_health.httpx,
        "AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(fake), **kw),
    )
    monkeypatch.setattr(settings, "google_health_client_id", "cid")
    monkeypatch.setattr(settings, "google_health_client_secret", "secret")
    monkeypatch.setattr(settings, "google_health_key", KEY)
    yield fake
    client.delete("/api/google-health?figures=delete", headers=auth_headers)


def connect(client, headers, assistant: bool = False):
    url = client.get(
        f"/api/google-health/auth-url?assistant_reads={str(assistant).lower()}", headers=headers
    ).json()["url"]
    state = parse_qs(urlsplit(url).query)["state"][0]
    return client.post(
        "/api/google-health/connect", params={"code": "c", "state": state}, headers=headers
    )


def status(client, headers) -> dict:
    return client.get("/api/google-health/status", headers=headers).json()


def days(client, headers) -> dict[str, dict]:
    listed = client.get(
        "/api/biometrics/",
        params={"start": str(TODAY - timedelta(days=10)), "end": str(TODAY)},
        headers=headers,
    ).json()
    return {d["date"]: d for d in listed if d["source"] == "google_health"}


def let_read_again(mongo) -> None:
    mongo.google_health_connections.update_many({}, {"$set": {"asked_at": None}})


class TestConnecting:
    def test_the_first_week_is_read_and_the_tokens_are_sealed(
        self, client, auth_headers, google, mongo
    ):
        assert connect(client, auth_headers).status_code == 200
        day = days(client, auth_headers)[str(YESTERDAY)]
        assert (day["sleep_minutes"], day["sleep_efficiency"]) == (420, 0.88)
        assert (day["hrv_ms"], day["resting_hr_bpm"], day["steps"]) == (41.3, 58, None)
        stored = json.dumps(list(mongo.google_health_connections.find()), default=str)
        assert "lasting" not in stored
        assert "first" not in stored
        now = status(client, auth_headers)
        assert now["connected"]
        assert now["sleep"]
        assert now["heart"]
        assert now["read_at"]
        assert not now["assistant_reads"]
        assert not now["ended"]

    def test_the_say_about_the_assistant_comes_back_signed(self, client, auth_headers, google):
        connect(client, auth_headers, assistant=True)
        assert status(client, auth_headers)["assistant_reads"]
        body = {"allowed": False}
        client.put("/api/google-health/assistant", json=body, headers=auth_headers)
        assert not status(client, auth_headers)["assistant_reads"]

    def test_a_sign_in_nobody_started_here_is_refused(self, client, auth_headers, google):
        refused = client.post(
            "/api/google-health/connect", params={"code": "c"}, headers=auth_headers
        )
        assert refused.json()["code"] == "INTEGRATION_STATE_INVALID"
        assert google.calls == []

    def test_nothing_granted_keeps_nothing(self, client, auth_headers, google):
        google.scope = "openid"
        refused = connect(client, auth_headers)
        assert (refused.status_code, refused.json()["code"]) == (
            409,
            "GOOGLE_HEALTH_NOTHING_GRANTED",
        )
        assert not status(client, auth_headers)["connected"]
        assert google.revoked == ["lasting"]

    def test_an_account_without_a_profile_is_told_what_to_do(self, client, auth_headers, google):
        details = [{"reason": "ACCOUNT_NOT_LINKED"}]
        google.identity = httpx.Response(400, json={"error": {"details": details}})
        assert connect(client, auth_headers).json()["code"] == "GOOGLE_HEALTH_NOT_LINKED"

    def test_what_was_not_allowed_is_not_asked_for(self, client, auth_headers, google):
        google.scope = SLEEP
        connect(client, auth_headers)
        assert not any("daily-" in url for url in google.calls)
        assert days(client, auth_headers)[str(YESTERDAY)]["hrv_ms"] is None

    def test_a_server_without_a_client_offers_nothing(self, client, auth_headers):
        assert not status(client, auth_headers)["available"]
        refused = client.get("/api/google-health/auth-url", headers=auth_headers)
        assert refused.json()["code"] == "GOOGLE_HEALTH_NOT_OFFERED"


class TestReading:
    def test_once_in_half_an_hour(self, client, auth_headers, google, mongo):
        connect(client, auth_headers)
        google.calls.clear()
        days(client, auth_headers)
        assert google.calls == []
        let_read_again(mongo)
        days(client, auth_headers)
        assert google.calls

    def test_a_night_taken_out_at_google_goes(self, client, auth_headers, google, mongo):
        connect(client, auth_headers)
        google.sleep = []
        let_read_again(mongo)
        assert days(client, auth_headers)[str(YESTERDAY)]["sleep_minutes"] is None
        google.hrv = google.pulse = []
        let_read_again(mongo)
        assert days(client, auth_headers) == {}

    def test_a_figure_that_could_not_be_read_stays(self, client, auth_headers, google, mongo):
        connect(client, auth_headers)
        google.failing = {"sleep": 503}
        google.pulse = []
        let_read_again(mongo)
        day = days(client, auth_headers)[str(YESTERDAY)]
        assert (day["sleep_minutes"], day["resting_hr_bpm"]) == (420, None)

    def test_a_dead_access_token_is_renewed(self, client, auth_headers, google, mongo):
        connect(client, auth_headers)
        google.dead_tokens = {"first"}
        google.sleep = [night(YESTERDAY, 300)]
        let_read_again(mongo)
        assert days(client, auth_headers)[str(YESTERDAY)]["sleep_minutes"] == 300
        assert not status(client, auth_headers)["ended"]

    def test_an_access_taken_back_is_said_and_the_days_stay(
        self, client, auth_headers, google, mongo
    ):
        connect(client, auth_headers)
        google.dead_tokens = {"first"}
        google.refresh = httpx.Response(400, json={"error": "invalid_grant"})
        let_read_again(mongo)
        assert str(YESTERDAY) in days(client, auth_headers)
        assert status(client, auth_headers)["ended"]
        google.dead_tokens = set()
        connect(client, auth_headers)
        assert not status(client, auth_headers)["ended"]


class TestEnding:
    @pytest.mark.parametrize(("figures", "left"), [("keep", 1), ("delete", 0)])
    def test_the_person_says_what_becomes_of_the_days(
        self, client, auth_headers, google, figures, left
    ):
        connect(client, auth_headers)
        ended = client.delete(f"/api/google-health?figures={figures}", headers=auth_headers)
        assert ended.json() == {"revoked": True}
        assert google.revoked == ["lasting"]
        assert len(days(client, auth_headers)) == left
        assert not status(client, auth_headers)["connected"]

        assert status(client, auth_headers)["days_kept"] == bool(left)

    def test_a_profile_gone_at_google_is_revoked_all_the_same(
        self, client, auth_headers, google, mongo, monkeypatch
    ):
        connect(client, auth_headers)
        details = [{"reason": "ACCOUNT_NOT_LINKED"}]
        google.failure = {"error": {"details": details}}
        google.failing = {"sleep": 400}
        let_read_again(mongo)
        days(client, auth_headers)
        assert status(client, auth_headers)["ended"]
        client.delete("/api/google-health?figures=keep", headers=auth_headers)
        assert google.revoked == ["lasting"]

    def test_a_token_no_key_opens_is_said_not_to_be_revoked(
        self, client, auth_headers, google, mongo, monkeypatch
    ):
        connect(client, auth_headers)
        other = base64.b64encode(b"o" * 32).decode()
        monkeypatch.setattr(settings, "google_health_key", other)
        let_read_again(mongo)
        days(client, auth_headers)
        ended = client.delete("/api/google-health?figures=keep", headers=auth_headers)
        assert ended.json() == {"revoked": False}

    def test_the_question_has_no_default(self, client, auth_headers, google):
        assert client.delete("/api/google-health", headers=auth_headers).status_code == 422


class TestNights:
    def test_the_main_sleep_before_a_longer_one_and_never_a_nap(self):
        found = nights(
            [
                night(TODAY, 300, mainSleep=True),
                night(TODAY, 400),
                night(YESTERDAY, 90, nap=True),
            ]
        )
        assert found == {TODAY: {"sleep_minutes": 300, "sleep_efficiency": None}}

    def test_without_a_civil_time_the_offset_says_the_day(self):
        point = night(TODAY, 400)
        point["sleep"]["interval"] = {"endTime": "2026-03-02T03:30:00Z", "endUtcOffset": "-14400s"}
        assert list(nights([point])) == [date(2026, 3, 1)]

    def test_what_cannot_be_read_is_left_out(self):
        assert nights([{}, {"sleep": {"interval": {"endTime": "soon"}}}]) == {}
