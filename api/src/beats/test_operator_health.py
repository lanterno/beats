"""Live health (docs/backoffice.md § The pages, Today): parsing Monitoring's
answers at their awkward shapes, and the cache's three states. The route is
test_operator.py's, over a fake of the port — never a stubbed Google in a
live page."""

import asyncio

import httpx
import pytest

from beats.operator.health import (
    GoogleMonitoring,
    HealthCache,
    HealthFigures,
    ProjectId,
    busiest_now,
    by_label,
    latest_value,
    share,
    total_value,
)


def _point(value, end="2026-11-14T10:00:00Z", kind="doubleValue"):
    return {"interval": {"endTime": end}, "value": {kind: value}}


class TestParsing:
    def test_an_empty_answer_is_no_data_not_zero(self):
        assert latest_value({}) is None
        assert latest_value({"timeSeries": []}) is None
        assert total_value({"timeSeries": [{"points": []}]}) is None

    def test_a_single_point(self):
        assert latest_value({"timeSeries": [{"points": [_point(0.98)]}]}) == 0.98

    def test_the_newest_point_wins_across_a_gap_and_two_series(self):
        body = {
            "timeSeries": [
                {"points": [_point(3, "2026-11-14T10:05:00Z"), _point(9, "2026-11-14T09:00:00Z")]},
                {"points": [_point(4, "2026-11-14T10:10:00Z")]},
            ]
        }
        assert latest_value(body) == 4

    def test_counts_arrive_as_strings_and_add_up(self):
        body = {
            "timeSeries": [
                {"points": [_point("12", kind="int64Value"), _point("3", kind="int64Value")]}
            ]
        }
        assert total_value(body) == 15

    def test_busiest_now_is_the_largest_series_at_the_newest_instant(self):
        body = {
            "timeSeries": [
                # The revision a rollover replaced: busy earlier, gone now.
                {"points": [_point(2, "2026-11-14T09:55:00Z")]},
                {"points": [_point(1, "2026-11-14T10:00:00Z"), _point(1, "2026-11-14T09:55:00Z")]},
                {"points": [_point(0, "2026-11-14T10:00:00Z")]},
            ]
        }
        assert busiest_now(body) == 1
        assert busiest_now({}) is None

    def test_a_share_tells_no_errors_from_no_data(self):
        assert share(None, 200) == 0.0
        assert share(4, 200) == 0.02
        assert share(4, None) is None
        assert share(0, 0) is None

    def test_by_label_sums_per_route_largest_first(self):
        body = {
            "timeSeries": [
                {
                    "metric": {"labels": {"route": "/api/beats/"}},
                    "points": [_point("2", kind="int64Value")],
                },
                {
                    "metric": {"labels": {"route": "/api/signals/"}},
                    "points": [_point("7", kind="int64Value")],
                },
                {"metric": {"labels": {}}, "points": [_point("100", kind="int64Value")]},
            ]
        }
        assert [(r.route, r.value) for r in by_label(body, "route")] == [
            ("/api/signals/", 7),
            ("/api/beats/", 2),
        ]


FIGURES = HealthFigures(availability=0.999, error_share=0.01, p95_latency_ms=420.0, instances=1)


class _Source:
    def __init__(self):
        self.fail = False
        self.reads = 0

    async def read(self):
        self.reads += 1
        if self.fail:
            raise httpx.ConnectError("google is away")
        return FIGURES


class TestCache:
    async def test_never_read_and_failing_is_unavailable(self):
        source = _Source()
        source.fail = True
        report = await HealthCache().report(source, 2)
        assert report.state == "unavailable"
        assert report.figures is None

    async def test_a_failure_after_a_success_answers_the_last_figures_as_stale(self):
        source, cache = _Source(), HealthCache(seconds=0)
        assert (await cache.report(source, 2)).state == "live"
        source.fail = True
        stale = await cache.report(source, 2)
        assert stale.state == "stale"
        assert stale.figures == FIGURES
        assert stale.age_seconds is not None

    async def test_inside_the_bound_google_is_not_asked_again(self):
        source, cache = _Source(), HealthCache(seconds=60)
        await cache.report(source, 2)
        await cache.report(source, 2)
        assert source.reads == 1

    async def test_a_failure_is_cached_too(self):
        """Off Google Cloud the metadata server never answers; a page must
        not wait on it for every request."""
        source, cache = _Source(), HealthCache(seconds=60)
        source.fail = True
        await cache.report(source, None)
        await cache.report(source, None)
        assert source.reads == 1

    async def test_a_caller_during_the_first_read_waits_for_it(self):
        """Today reloaded while the service starts: told that there are no
        figures, its title said for a minute that live health did not answer."""
        source, cache = _Source(), HealthCache()
        asked, released = source.read, asyncio.Event()

        async def slowly():
            await released.wait()
            return await asked()

        source.read = slowly
        both = [asyncio.create_task(cache.report(source, 2)) for _ in range(2)]
        await asyncio.sleep(0)
        released.set()
        assert [r.state for r in await asyncio.gather(*both)] == ["live", "live"]
        assert source.reads == 1


class TestGoogle:
    async def test_no_metadata_server_is_a_failure_the_cache_turns_into_unavailable(self):
        def refuse(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("no metadata server here")

        source = GoogleMonitoring("beats-api", transport=httpx.MockTransport(refuse))
        with pytest.raises(httpx.ConnectError):
            await source.read()
        assert (await HealthCache().report(source, None)).state == "unavailable"

    async def test_the_metadata_and_the_eight_queries_are_asked_side_by_side(self):
        """Each call waits for its phase's others to have started: asked one
        after another, as they once were — eight calls of a 3 s timeout
        each — the first would wait forever."""
        metadata, series = asyncio.Barrier(2), asyncio.Barrier(8)

        async def answer(request: httpx.Request) -> httpx.Response:
            if "metadata" in str(request.url):
                await metadata.wait()
                if "project-id" in str(request.url):
                    return httpx.Response(200, text="proj-1")
                return httpx.Response(200, json={"access_token": "t"})
            await series.wait()
            return httpx.Response(200, json={})

        source = GoogleMonitoring("beats-api", transport=httpx.MockTransport(answer))
        figures = await asyncio.wait_for(source.read(), timeout=2)
        assert figures.availability is None

    async def test_instances_are_the_busiest_revisions_active_ones_not_every_instance(self):
        """The bug this pins, seen live as "Instances now: 3 of 2": every
        revision's instances, idle and active, were added up and set against
        the ceiling, which is one revision's. Monitoring is stood in for by
        what it does with the query it is sent: drop what the filter drops,
        then add up per group."""
        now, earlier = "2026-11-14T10:00:00Z", "2026-11-14T09:55:00Z"
        raw = [  # revision, state, value, end
            ("rev-new", "active", 2, now),
            ("rev-old", "idle", 1, now),
            ("rev-old", "active", 2, earlier),
        ]

        def answer(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "project-id" in url:
                return httpx.Response(200, text="proj-1")
            if "token" in url:
                return httpx.Response(200, json={"access_token": "t"})
            f = request.url.params["filter"]
            if "instance_count" not in f:
                return httpx.Response(200, json={})
            by_revision = "revision_name" in request.url.params.get("aggregation.groupByFields", "")
            groups: dict[tuple[str, str], float] = {}
            for revision, state, value, end in raw:
                if 'metric.label.state="active"' in f and state != "active":
                    continue
                key = (revision if by_revision else "all", end)
                groups[key] = groups.get(key, 0) + value
            series: dict[str, list] = {}
            for (group, end), value in groups.items():
                series.setdefault(group, []).append(_point(value, end))
            return httpx.Response(
                200, json={"timeSeries": [{"points": p} for p in series.values()]}
            )

        figures = await GoogleMonitoring("beats-api", transport=httpx.MockTransport(answer)).read()
        assert figures.instances == 2

    async def test_a_host_is_down_as_the_pager_counts_it(self):
        """Both hosts and a whole day make one figure, so a web app that went
        down ten minutes ago leaves it above its target, and no 5xx says so:
        those are the API's. What does is each place's last try, per host."""

        def answer(request: httpx.Request) -> httpx.Response:
            url, asked = str(request.url), request.url.params
            if "project-id" in url:
                return httpx.Response(200, text="proj-1")
            if "token" in url:
                return httpx.Response(200, json={"access_token": "t"})
            if asked.get("aggregation.crossSeriesReducer") != "REDUCE_COUNT_FALSE":
                return httpx.Response(200, json={})
            assert asked["aggregation.perSeriesAligner"] == "ALIGN_NEXT_OLDER"
            assert asked["aggregation.groupByFields"] == "resource.label.host"
            failing = {"web.example": "6", "api.example": "1", "other.example": "0"}
            series = [
                {"resource": {"labels": {"host": host}}, "points": [_point(n, kind="int64Value")]}
                for host, n in failing.items()
            ]
            return httpx.Response(200, json={"timeSeries": series})

        figures = await GoogleMonitoring("beats-api", transport=httpx.MockTransport(answer)).read()
        # One place alone is usually its own network.
        assert [(h.host, h.places) for h in figures.hosts_down] == [("web.example", 6)]

    async def test_figures_are_read_off_the_answers(self):
        def answer(request: httpx.Request) -> httpx.Response:
            url = str(request.url)
            if "project-id" in url:
                return httpx.Response(200, text="proj-1")
            if "token" in url:
                return httpx.Response(200, json={"access_token": "t"})
            f = request.url.params["filter"]
            assert "/projects/proj-1/" in url
            if "uptime_check" in f:
                return httpx.Response(200, json={"timeSeries": [{"points": [_point(0.997)]}]})
            if 'response_code_class="5xx"' in f:
                return httpx.Response(
                    200, json={"timeSeries": [{"points": [_point("5", kind="int64Value")]}]}
                )
            if "request_count" in f:
                return httpx.Response(
                    200, json={"timeSeries": [{"points": [_point("500", kind="int64Value")]}]}
                )
            if "beats-api/mail_failures" in f:
                return httpx.Response(
                    200, json={"timeSeries": [{"points": [_point("3", kind="int64Value")]}]}
                )
            return httpx.Response(200, json={})

        figures = await GoogleMonitoring("beats-api", transport=httpx.MockTransport(answer)).read()
        assert figures.availability == 0.997
        assert figures.error_share == 0.01
        assert figures.errors == 5
        assert figures.p95_latency_ms is None, "no points is no data"
        assert figures.mails_failed == 3
        assert figures.refused_writes == []


class TestProjectId:
    async def test_the_project_is_read_once_and_kept(self):
        calls = 0

        def answer(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            assert request.headers["Metadata-Flavor"] == "Google"
            return httpx.Response(200, text="proj-1")

        project = ProjectId(transport=httpx.MockTransport(answer))
        assert await project.get() == "proj-1"
        assert await project.get() == "proj-1"
        assert calls == 1

    async def test_off_google_cloud_it_is_none_and_the_failure_is_kept(self):
        """The pages then link nowhere rather than to a project in the
        bundle, and do not wait on an absent metadata server each time."""
        calls = 0

        def refuse(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            raise httpx.ConnectError("no metadata server here")

        project = ProjectId(transport=httpx.MockTransport(refuse))
        assert await project.get() is None
        assert await project.get() is None
        assert calls == 1
