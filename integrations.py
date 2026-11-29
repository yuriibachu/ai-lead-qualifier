"""Where qualified leads go. Each sink is tiny so swapping CSV for HubSpot/Pipedrive/Sheets is one class."""
from __future__ import annotations

import csv
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import httpx

from qualifier import Lead, Qualification


class Sink(Protocol):
    def send(self, lead: Lead, q: Qualification) -> None: ...


class CsvCRM:
    """Stand-in CRM. Replace with HubSpot/Pipedrive/Google Sheets API in client projects."""

    FIELDS = ["received_at", "name", "email", "company", "source", "score", "tier", "service", "summary", "message"]

    def __init__(self, path: str | Path):
        self.path = Path(path)

    def send(self, lead: Lead, q: Qualification) -> None:
        new = not self.path.exists()
        with self.path.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=self.FIELDS)
            if new:
                w.writeheader()
            w.writerow({"received_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                        **lead.model_dump(include={"name", "email", "company", "source", "message"}),
                        **q.model_dump(include={"score", "tier", "service", "summary"})})


class SlackAlert:
    """Pings the sales channel, only for hot leads."""

    def __init__(self, webhook_url: str, client: httpx.Client | None = None):
        self.url, self.client = webhook_url, client or httpx.Client(timeout=10)

    def send(self, lead: Lead, q: Qualification) -> None:
        if q.tier != "hot":
            return
        text = f"🔥 Hot lead ({q.score}/100): *{lead.name}* <{lead.email}> — {q.service}\n{q.summary}"
        self.client.post(self.url, json={"text": text}).raise_for_status()


def sinks_from_env() -> list[Sink]:
    sinks: list[Sink] = [CsvCRM(os.getenv("CRM_CSV", "leads.csv"))]
    if url := os.getenv("SLACK_WEBHOOK_URL"):
        sinks.append(SlackAlert(url))
    return sinks
