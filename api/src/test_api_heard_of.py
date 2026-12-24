"""Where people heard of the product: a number per week and place, and nothing that says
whose answer it was (PRIVACY.md).
"""


class TestHeardOf:
    def test_an_answer_is_a_number_and_names_nobody(
        self, client, auth_headers, mongo, operator_client
    ):
        for place in ("friend", "search", "search"):
            sent = client.post("/api/heard-of", json={"place": place}, headers=auth_headers)
            assert sent.status_code == 204, sent.text

        rows = operator_client.get("/api/operator/heard-of").json()
        assert [(r["place"], r["people"]) for r in rows] == [("search", 2), ("friend", 1)]

        kept = {"_id", "week", "place", "people", "expires_at"}
        assert all(set(row) == kept for row in mongo.heard_of.find())

        # Three a day: one person is no crowd.
        refused = client.post("/api/heard-of", json={"place": "friend"}, headers=auth_headers)
        assert refused.status_code == 429

    def test_only_a_place_on_the_list_is_taken(self, client, auth_headers):
        typed = client.post("/api/heard-of", json={"place": "my boss Ana"}, headers=auth_headers)
        assert typed.status_code == 422
