"""Lead qualification: the LLM scores and summarises a raw form submission and drafts a follow-up."""
from __future__ import annotations

import json
import os
from typing import Callable, Literal

from pydantic import BaseModel, EmailStr, Field

LLM = Callable[[str, str], str]  # (system_prompt, user_message) -> raw text


class Lead(BaseModel):
    name: str = Field(min_length=1)
    email: EmailStr
    company: str = ""
    message: str = Field(min_length=1)
    budget: str = ""
    source: str = "website"


class Qualification(BaseModel):
    score: int = Field(ge=0, le=100)
    tier: Literal["hot", "warm", "cold", "spam"]
    service: str
    summary: str
    follow_up_email: str


SYSTEM_PROMPT = """You qualify inbound sales leads for {company}, which sells: {offer}.
Ideal customer: {icp}

Return ONLY JSON:
{{"score": 0-100, "tier": "hot|warm|cold|spam", "service": "<which of our services fits>",
  "summary": "<one sentence for the sales team>",
  "follow_up_email": "<short, personal reply to the lead, signed '{company} team'>"}}

hot = clear need + budget/timeline that fits; warm = real need, details missing;
cold = poor fit; spam = irrelevant or automated."""


def tier_for(score: int) -> str:
    return "hot" if score >= 75 else "warm" if score >= 45 else "cold"


def anthropic_llm(model: str | None = None) -> LLM:
    import anthropic

    client = anthropic.Anthropic()
    model = model or os.getenv("LLM_MODEL", "claude-haiku-4-5")

    def call(system: str, user: str) -> str:
        msg = client.messages.create(model=model, max_tokens=700, system=system,
                                     messages=[{"role": "user", "content": user}])
        return msg.content[0].text

    return call


class LeadQualifier:
    def __init__(self, llm: LLM, company: str, offer: str, icp: str):
        self.llm = llm
        self.system = SYSTEM_PROMPT.format(company=company, offer=offer, icp=icp)

    def qualify(self, lead: Lead) -> Qualification:
        user = "\n".join(f"{k}: {v}" for k, v in lead.model_dump().items() if v)
        try:
            raw = self.llm(self.system, user)
            data = json.loads(raw[raw.find("{") : raw.rfind("}") + 1])
            q = Qualification(**data)
            if q.tier != "spam":
                q.tier = tier_for(q.score)  # keep tiers consistent with the score
            return q
        except Exception:
            # The lead is never lost: route it to a human for manual review.
            return Qualification(score=50, tier="warm", service="unknown",
                                 summary="AI qualification failed — review manually.",
                                 follow_up_email="")
