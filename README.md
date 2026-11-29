# AI Lead Qualifier

![cover](docs/cover.png)

Stop reading every contact-form submission by hand. This webhook service takes leads from **any form**,
lets AI **score, classify and summarise** them, saves them to your CRM, pings sales on Slack for hot
leads only, and drafts a personal follow-up email — in about two seconds.

## What it does
- **Scores every lead 0–100** against your ideal customer profile and tags it hot / warm / cold / spam.
- **Writes a one-line summary** for the sales team and picks the matching service.
- **Drafts a personalised reply** the team can send as-is or tweak.
- **Saves to CRM** (CSV here; HubSpot, Pipedrive, Airtable or Google Sheets in client builds).
- **Alerts Slack only for hot leads**, so the channel isn't noise.
- **Never loses a lead** — if the AI or an integration fails, the lead is still stored and flagged for manual review.

## Example
```bash
curl -X POST localhost:8000/leads -H "x-api-key: change-me" -H "Content-Type: application/json" -d '{
  "name": "Maria Lopez", "email": "maria@greenleafcafe.com", "company": "Greenleaf Cafe",
  "message": "Need an online ordering site before our March opening, budget around $6k."}'
```
```json
{"score": 88, "tier": "hot", "service": "e-commerce store",
 "summary": "Cafe needs an online ordering site before a March opening; $6k budget fits.",
 "follow_up_email": "Hi Maria, congrats on the upcoming opening! ..."}
```
Slack: `🔥 Hot lead (88/100): Maria Lopez <maria@greenleafcafe.com> — e-commerce store`

## Architecture
```
Form (Webflow / Typeform / Tally / WordPress / custom)
        │  POST /leads
        ▼
     app.py ──► qualifier.py ──► LLM (Claude; provider pluggable)
        │
        └──► integrations.py ──► CRM  ──► Slack (hot only)
```

## Run it
```bash
cp .env.example .env   # API key, your offer and ideal customer profile
pip install -r requirements.txt
python app.py          # http://localhost:8000/docs for interactive API docs
```

## Tests
```bash
pip install pytest && pytest -q
```
Covers hot/warm routing, score–tier consistency, API-key auth, validation, and failure paths (AI down,
Slack down) with a fake LLM and mocked HTTP — no keys needed.
