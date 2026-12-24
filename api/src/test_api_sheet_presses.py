"""The month sheet's links: a press by somebody with no account is a number per week, link
and language, and nothing that says whose it was (PRIVACY.md).
"""


def test_a_press_is_a_number_and_needs_no_account(client, mongo, operator_client):
    for link, language in (("phone", "de"), ("phone", "de"), ("german", "en")):
        sent = client.post("/api/sheet-presses", json={"link": link, "language": language})
        assert sent.status_code == 204, sent.text
    refused = client.post("/api/sheet-presses", json={"link": "my boss Ana", "language": "de"})
    assert refused.status_code == 422

    rows = operator_client.get("/api/operator/sheet-presses").json()
    assert [(r["link"], r["language"], r["presses"]) for r in rows] == [
        ("phone", "de", 2),
        ("german", "en", 1),
    ]
    kept = {"_id", "week", "link", "language", "presses", "expires_at"}
    assert all(set(row) == kept for row in mongo.sheet_presses.find())
