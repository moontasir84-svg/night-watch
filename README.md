# Night Watch — Byte City AI Hackathon (Mission 01)

Real-time fraud rule engine for Byte City Bank.

## Endpoints
- `GET /health` → `{"status":"ok"}`
- `POST /decide` → one event in, one decision out
- `GET /selftest` → our own check that the LLM compiler works (not used by the grader)

## How it works
1. **Validation** – every request is checked first (400 / 409 errors with exact codes).
2. **Ordering** – each night (session) keeps a queue and processes events strictly by `seq`.
   Out-of-order events wait; a missing `seq` is given up after `gap_timeout_ms`, and a late copy gets `409 STALE_SEQ`.
   Duplicates get the stored first answer; a different payload gets `409 PAYLOAD_MISMATCH`.
3. **Rule compiler (AI)** – the desk's English rules are translated into the JSON rule language by an LLM
   (`compiler.py`), validated, and cached by text. One LLM call per ruleset.
4. **Rule engine (plain code)** – facts, all 40+ features from the keyword table and the conditions are evaluated
   exactly in Python. No AI is used in decisions, so answers are deterministic.
5. **Bank mechanics** – balances, holds, hold capacity per Dhaka hour, analyst verdicts, freezes.

## Tech stack
Python 3, FastAPI, Uvicorn, httpx. Hosted on Render. LLM: Google Gemini via its OpenAI-compatible API.

## Run locally
```
pip install -r requirements.txt
export LLM_API_KEY=your_key
uvicorn main:app --reload
```

## Environment variables
- `LLM_API_KEY` (required)
- `LLM_BASE_URL` (default Gemini OpenAI-compatible endpoint)
- `LLM_MODELS` (default `gemini-2.5-flash,gemini-2.5-flash-lite`, tried in order)

## AI tools used
- Claude (Anthropic) as a coding assistant: reading the specification, designing and writing the code.
- Google Gemini at runtime: translating English rule texts into JSON rules.

## Credits
FastAPI, Uvicorn, httpx (open source).
