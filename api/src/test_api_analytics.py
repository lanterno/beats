"""The analytics routes: the heatmap and the days it is cut into, the rhythm,
the gaps and the tags.

Same harness as `test_api_intelligence.py`, which it was carved out of at the
size ceiling (CLAUDE.md § Conventions).
"""

import pytest


class TestAnalyticsRouterEndpoints:
    """Smoke tests for /api/analytics/rhythm, /gaps, /tags. The
    existing device-token tests stop at 403 / no-data and don't
    exercise the route bodies; this class hits each endpoint with
    a session token + (where needed) seeded data so the route
    handlers actually run."""

    def _create_project(self, client, auth_headers) -> str:
        resp = client.post(
            "/api/projects/",
            json={"name": "Analytics Probe"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        return resp.json()["id"]

    def test_rhythm_returns_48_slots_for_session_token(self, client, auth_headers):
        """GET /api/analytics/rhythm returns 48 half-hour slots
        (one for every 30-minute window in a day). Pin so the
        chart never renders holes — even on an empty account
        all 48 slots are present with minutes=0."""
        resp = client.get("/api/analytics/rhythm", headers=auth_headers)
        assert resp.status_code == 200
        slots = resp.json()
        assert len(slots) == 48
        # Each slot has a slot index 0..47 and a minutes field
        assert {s["slot"] for s in slots} == set(range(48))
        assert all("minutes" in s for s in slots)

    def test_gaps_returns_list_for_session_token(self, client, auth_headers):
        """GET /api/analytics/gaps returns a list (possibly empty
        for a no-data day). Pin the array shape — the dashboard's
        Untracked Gaps panel iterates directly on the response."""
        resp = client.get("/api/analytics/gaps", headers=auth_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert isinstance(body, list)

    def test_tags_returns_sorted_unique_tags_from_user_beats(self, client, auth_headers):
        """GET /api/analytics/tags surfaces every unique tag across
        the user's beats, sorted alphabetically. Tags are auto-derived
        from the daemon's flow-window signals (repo + editor language)
        when a timer stops — the app takes no manual tag input."""
        project_id = self._create_project(client, auth_headers)

        # Seed daemon flow windows inside the session's range. The stop
        # handler auto-tags the beat from these (repo basename + language).
        def _post_window(start: str, end: str, repo: str | None, language: str | None):
            client.post(
                "/api/signals/flow-windows",
                json={
                    "window_start": start,
                    "window_end": end,
                    "flow_score": 0.8,
                    "cadence_score": 0.5,
                    "coherence_score": 0.5,
                    "category_fit_score": 0.5,
                    "idle_fraction": 0.1,
                    "editor_repo": repo,
                    "editor_language": language,
                },
                headers=auth_headers,
            )

        _post_window("2026-04-01T09:05:00Z", "2026-04-01T09:15:00Z", "/home/me/beats", "Python")
        _post_window("2026-04-01T09:16:00Z", "2026-04-01T09:25:00Z", None, "TypeScript")

        # Start + stop a timer spanning those windows -> auto-tagged beat.
        client.post(
            f"/api/projects/{project_id}/start",
            json={"time": "2026-04-01T09:00:00Z"},
            headers=auth_headers,
        )
        client.post(
            "/api/projects/stop",
            json={"time": "2026-04-01T09:30:00Z"},
            headers=auth_headers,
        )

        resp = client.get("/api/analytics/tags", headers=auth_headers)
        assert resp.status_code == 200
        tags = resp.json()
        # Deduplicated AND sorted: repo basename + lowercased languages.
        assert tags == ["beats", "python", "typescript"]


class TestAnalyticsTimezone:
    """End-to-end tz-correctness for /api/analytics/heatmap. The API
    stores UTC; a late-evening session must bucket to the correct LOCAL
    calendar day for the requesting timezone, and an unknown IANA name
    is rejected with the unified 400 envelope. The UTC default keeps the
    historical (no-tz) behavior."""

    def _seed_late_evening_beat(self, client, auth_headers) -> None:
        """Create one completed 30-min beat at 2026-01-01T23:30Z."""
        resp = client.post(
            "/api/projects/",
            json={"name": "TZ Probe"},
            headers=auth_headers,
        )
        assert resp.status_code == 201
        project_id = resp.json()["id"]
        client.post(
            f"/api/projects/{project_id}/start",
            json={"time": "2026-01-01T23:30:00Z"},
            headers=auth_headers,
        )
        client.post(
            "/api/projects/stop",
            json={"time": "2026-01-02T00:00:00Z"},
            headers=auth_headers,
        )

    def _heatmap_dates(self, client, auth_headers, params: str = "") -> set[str]:
        url = "/api/analytics/heatmap?year=2026"
        if params:
            url += f"&{params}"
        resp = client.get(url, headers=auth_headers)
        assert resp.status_code == 200
        return {d["date"] for d in resp.json()}

    def test_no_tz_buckets_to_utc_day(self, client, auth_headers):
        self._seed_late_evening_beat(client, auth_headers)
        # 23:30Z stays on 2026-01-01 with the UTC default.
        assert "2026-01-01" in self._heatmap_dates(client, auth_headers)

    def test_negative_offset_keeps_same_local_day(self, client, auth_headers):
        self._seed_late_evening_beat(client, auth_headers)
        # 23:30Z = 18:30 EST → still 2026-01-01 in New York.
        assert "2026-01-01" in self._heatmap_dates(client, auth_headers, "tz=America/New_York")

    def test_positive_offset_rolls_to_next_local_day(self, client, auth_headers):
        self._seed_late_evening_beat(client, auth_headers)
        # 23:30Z = 08:30 JST next day → 2026-01-02 in Tokyo.
        dates = self._heatmap_dates(client, auth_headers, "tz=Asia/Tokyo")
        assert "2026-01-02" in dates
        assert "2026-01-01" not in dates

    @pytest.mark.parametrize("zone", ["Not/AZone", "A" * 256], ids=["unknown", "too long"])
    def test_invalid_timezone_returns_400_envelope(self, client, auth_headers, zone):
        resp = client.get(
            "/api/analytics/heatmap",
            params={"year": 2026, "tz": zone},
            headers=auth_headers,
        )
        assert resp.status_code == 400
        body = resp.json()
        assert body["code"] == "INVALID_TIMEZONE"
        assert isinstance(body["detail"], str)

    def test_a_week_in_place_of_the_year(self, client, auth_headers):
        """What the browser extension asks for, which PRIVACY.md says is the
        week's totals and no more."""
        self._seed_late_evening_beat(client, auth_headers)

        def week(monday: str):
            return client.get(
                "/api/analytics/heatmap",
                params={"week_of": monday, "tz": "Asia/Tokyo"},
                headers=auth_headers,
            )

        assert {d["date"] for d in week("2025-12-29").json()} == {"2026-01-02"}
        # The week after has none, and neither does the calendar's first or
        # last whole one, which must not be an overflow.
        for monday in ("2026-01-05", "0001-01-01", "9999-12-20"):
            resp = week(monday)
            assert (resp.status_code, resp.json()) == (200, [])
        refused = week("2025-12-30")
        assert refused.status_code == 422
        assert refused.json()["fields"][0]["path"] == "week_of"
