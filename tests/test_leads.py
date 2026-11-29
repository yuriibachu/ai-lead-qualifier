import csv
import json
import sys
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import create_app  # noqa: E402
from integrations import CsvCRM, SlackAlert  # noqa: E402
from qualifier import LeadQualifier  # noqa: E402

LEAD = {"name": "Maria Lopez", "email": "maria@greenleafcafe.com", "company": "Greenleaf Cafe",
        "message": "Need an online ordering site before our March opening, budget around $6k.", "budget": "$6k"}


def llm_returning(payload):
    return lambda system, user: "Here you go:\n" + json.dumps(payload)


HOT = {"score": 88, "tier": "hot", "service": "e-commerce store", "summary": "Cafe needs ordering site by March, $6k.",
       "follow_up_email": "Hi Maria, ..."}


class FakeSlack:
    def __init__(self):
        self.posts = []

    def __call__(self, request: httpx.Request):
        self.posts.append(json.loads(request.content))
        return httpx.Response(200)


def make_client(tmp_path, llm, api_key=None):
    slack = FakeSlack()
    sinks = [CsvCRM(tmp_path / "leads.csv"),
             SlackAlert("https://hooks.example/x", httpx.Client(transport=httpx.MockTransport(slack)))]
    app = create_app(LeadQualifier(llm, "Northwind", "websites", "SMBs"), sinks, api_key)
    return TestClient(app), slack, tmp_path / "leads.csv"


def test_hot_lead_saved_and_alerted(tmp_path):
    client, slack, path = make_client(tmp_path, llm_returning(HOT))
    r = client.post("/leads", json=LEAD)
    assert r.status_code == 200 and r.json()["tier"] == "hot"
    rows = list(csv.DictReader(path.open()))
    assert rows[0]["email"] == LEAD["email"] and rows[0]["score"] == "88"
    assert "Maria Lopez" in slack.posts[0]["text"]


def test_warm_lead_saved_but_not_alerted(tmp_path):
    client, slack, path = make_client(tmp_path, llm_returning({**HOT, "score": 55, "tier": "hot"}))
    r = client.post("/leads", json=LEAD)
    assert r.json()["tier"] == "warm"  # tier corrected to match score
    assert slack.posts == [] and path.exists()


def test_llm_failure_keeps_lead_for_manual_review(tmp_path):
    def broken(s, u):
        raise RuntimeError("API down")

    client, _, path = make_client(tmp_path, broken)
    r = client.post("/leads", json=LEAD)
    assert r.status_code == 200 and "manually" in r.json()["summary"]
    assert len(list(csv.DictReader(path.open()))) == 1


def test_invalid_email_rejected(tmp_path):
    client, _, _ = make_client(tmp_path, llm_returning(HOT))
    assert client.post("/leads", json={**LEAD, "email": "nope"}).status_code == 422


def test_api_key_required_when_set(tmp_path):
    client, _, _ = make_client(tmp_path, llm_returning(HOT), api_key="secret")
    assert client.post("/leads", json=LEAD).status_code == 401
    assert client.post("/leads", json=LEAD, headers={"x-api-key": "secret"}).status_code == 200


def test_broken_slack_does_not_lose_lead(tmp_path):
    def down(request):
        return httpx.Response(500)

    sinks = [CsvCRM(tmp_path / "leads.csv"), SlackAlert("https://x", httpx.Client(transport=httpx.MockTransport(down)))]
    client = TestClient(create_app(LeadQualifier(llm_returning(HOT), "N", "w", "s"), sinks, None))
    assert client.post("/leads", json=LEAD).status_code == 200
    assert (tmp_path / "leads.csv").exists()
