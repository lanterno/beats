"""What the back office tells the browser (docs/backoffice.md § Deployment)."""

from starlette.testclient import TestClient

from beats.infrastructure.operator_reads import MongoOperatorReads
from beats.operator.headers import content_policy


def _scripts(policy: str) -> str:
    return next(part for part in policy.split("; ") if part.startswith("script-src"))


class TestContentPolicy:
    def test_a_script_written_into_the_page_is_allowed_by_its_hash(self):
        # The example the Content Security Policy specification gives.
        page = "<head><script>alert('Hello, world.');</script></head>"
        assert _scripts(content_policy(page)) == (
            "script-src 'self' 'sha256-qznLcsROx4GACP2dm0UCKCzCG+HiZ1guq6ZZDob/Tng='"
        )

    def test_one_it_fetches_needs_none(self):
        page = '<script type="module" crossorigin src="/assets/index.js"></script>'
        assert _scripts(content_policy(page)) == "script-src 'self'"

    def test_line_breaks_are_part_of_the_script(self):
        flat, broken = "<script>go()</script>", "<script>\n\tgo()\n</script>"
        assert _scripts(content_policy(flat)) != _scripts(content_policy(broken))
        assert _scripts(content_policy(broken)).count("sha256-") == 1


class TestEveryAnswer:
    """The headers' place: outside the sign-in and the origin line, whose
    refusals are answers a browser reads too, and outside what answers a crash."""

    def test_a_read_a_refused_write_and_a_crash_carry_them(self, operator_client, monkeypatch):
        read = operator_client.get("/api/operator/me")
        refused = operator_client.post(
            "/api/operator/accounts/lookup",
            json={"email": "a@example.test"},
            headers={"origin": "https://elsewhere.example"},
        )
        monkeypatch.setattr(MongoOperatorReads, "queue", None)
        crash = TestClient(operator_client.app, raise_server_exceptions=False).get(
            "/api/operator/queue"
        )
        assert [a.status_code for a in (read, refused, crash)] == [200, 403, 500]
        for answer in (read, refused, crash):
            assert "default-src 'none'" in answer.headers["content-security-policy"]
            assert "frame-ancestors 'none'" in answer.headers["content-security-policy"]
            assert answer.headers["x-frame-options"] == "DENY"
            assert answer.headers["x-content-type-options"] == "nosniff"
