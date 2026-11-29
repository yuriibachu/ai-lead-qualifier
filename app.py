"""Webhook service: any form (Webflow, Typeform, Tally, WordPress, a custom site) POSTs leads here."""
from __future__ import annotations

import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException

from integrations import Sink, sinks_from_env
from qualifier import Lead, LeadQualifier, Qualification, anthropic_llm

load_dotenv()
log = logging.getLogger("leads")


def create_app(qualifier: LeadQualifier, sinks: list[Sink], api_key: str | None) -> FastAPI:
    app = FastAPI(title="AI Lead Qualifier")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.post("/leads", response_model=Qualification)
    def receive(lead: Lead, x_api_key: str | None = Header(default=None)) -> Qualification:
        if api_key and x_api_key != api_key:
            raise HTTPException(status_code=401, detail="invalid api key")
        q = qualifier.qualify(lead)
        for sink in sinks:
            try:
                sink.send(lead, q)
            except Exception:  # one broken integration must not drop the lead elsewhere
                log.exception("sink %s failed", type(sink).__name__)
        return q

    return app


def build() -> FastAPI:
    qualifier = LeadQualifier(
        anthropic_llm(),
        company=os.getenv("COMPANY_NAME", "Northwind Web Studio"),
        offer=os.getenv("OFFER", "website design, e-commerce stores, SEO, maintenance plans"),
        icp=os.getenv("ICP", "small and mid-size businesses with a $3k+ budget and a launch date within 3 months"),
    )
    return create_app(qualifier, sinks_from_env(), os.getenv("API_KEY"))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(build(), host="0.0.0.0", port=int(os.getenv("PORT", "8000")))
