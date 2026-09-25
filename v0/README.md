# CareTide CRM — AI Receptionist for Dental Clinics

A conversational AI receptionist that answers calls, understands the clinic context, and produces a summary report.

See [EPIC.md](EPIC.md) for the full plan, stories, and team breakdown.

## Quick start

```bash
# Install dependencies
pip install -r requirements.txt

# Run the demo
uvicorn demo:app --reload

# Open in browser
# http://localhost:8000
```

## Team

- **Nikhil** (Track A) — Voice & browser UI
- **Kalam** (Track B) — Agent brain & report generator

## Structure

- `EPIC.md` — the spec, stories, and the contract
- `voice/` — browser frontend (Nikhil)
- `agent/` — conversation loop and report (Kalam)
- `contracts.py` — shared types and endpoints
- `demo.py` — entry point

## Current scope

This build: a browser voice call → AI dentist receptionist → summary report. No CRM, no booking, no workflows.

See §7 of EPIC.md for what comes after.
