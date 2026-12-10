"""Turns the desk's English rule texts into exact JSON rules, using an LLM.

Works with any OpenAI-compatible chat API. Default: Google Gemini (free key from
aistudio.google.com). Set these environment variables on Render:
  LLM_API_KEY   your key (required)
  LLM_BASE_URL  default https://generativelanguage.googleapis.com/v1beta/openai
  LLM_MODELS    comma list, tried in order: default "gemini-3.5-flash,gemini-3.5-flash-lite"

Every text is compiled once and cached, so repeated rules cost nothing.
"""
import asyncio
import json
import os
import re
import time

import httpx

API_KEY = os.environ.get("LLM_API_KEY", "")
BASE_URL = os.environ.get("LLM_BASE_URL",
                          "https://generativelanguage.googleapis.com/v1beta/openai").rstrip("/")
MODELS = [m.strip() for m in os.environ.get(
    "LLM_MODELS", "gemini-3.5-flash,gemini-3.5-flash-lite").split(",") if m.strip()]
BUDGET_S = float(os.environ.get("COMPILE_BUDGET_S", "7.2"))

CACHE = {}       # rule text -> compiled {"when","then","stop"}
INFLIGHT = {}    # rule text -> asyncio.Future (same text compiling for another night)
_client = None

DECISIONS = {"APPROVE", "HOLD", "DECLINE"}
REASONS = {"ACCOUNT_TAKEOVER", "MULE_ACTIVITY", "SOCIAL_ENGINEERING_SCAM", "CARD_TESTING",
           "DORMANT_REACTIVATION", "NONE"}
OPS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "not_in", "contains_any", "is_missing"}

SYSTEM_PROMPT = r"""
You compile a bank risk desk's spoken English fraud rules into an exact JSON rule language.
Every text has exactly ONE correct meaning. Translate literally. Never add, drop or "improve" conditions.

OUTPUT: a JSON object {"rules":[{"id":..., "when": condition, "then": {"decision":..., "reason":..., "freeze": bool}, "stop": bool}, ...]}
one entry per input rule, same ids.
condition = {"fact": KEYWORD, "op": OP, "value": V} | {"all":[c,...]} | {"any":[c,...]} | {"not": c}
decision: APPROVE | HOLD | DECLINE   ("approve it" / "hold it (for the analysts)" / "decline it")
reason: "as an account takeover"=ACCOUNT_TAKEOVER, "as mule activity"=MULE_ACTIVITY,
  "as a social engineering scam"=SOCIAL_ENGINEERING_SCAM, "as card testing"=CARD_TESTING,
  "as a dormant reactivation"=DORMANT_REACTIVATION, "with no fraud reason"=NONE
freeze: true only if the text says "freeze the account"; otherwise false.
stop: true for "don't check any further rules" (or same meaning); false for "keep checking the rest".

OPERATORS and how the desk says them:
 gte: "X or more", "at least X"   lte: "X or less", "no more than X"   gt: "more than X"   lt: "less than X"
 eq: "is/equals"  neq: "is not equal to", "is something other than"
 not: "it is not the case that ..." (wraps the whole group it covers)
 is_missing: "is missing or null" (value null)
 in: "is one of [...]"   not_in: "is none of [...]"  (value is a JSON array, even with one element)
 contains_any: "contains any of these, ignoring case: ..." (array of strings)
 An empty list/group is said with what it gives: "one of an empty list of values, which is never true" -> {"fact":..,"op":"in","value":[]};
 "all of an empty list of conditions, which is always true" -> {"all":[]}; "any of an empty list ... never true" -> {"any":[]}.
 Grouping: "both A and B" / "all of these" / "three things: ..." -> all; "either A or B" / "any one of these" -> any.
VALUES: numbers are integers exactly as written. Quoted text is a string, exact case/spaces/Bangla kept.
 true/false are booleans, null is null. "the number 1" -> 1 (integer). "the string \"7000\"" -> "7000" (string).
 Enum words in plain English map to the exact enum: rails NPSB, BEFTN, RTGS, INTERNAL; segments STUDENT, SALARIED,
 BUSINESS, ELDERLY, EXPAT_FAMILY, GENERAL ("elderly customers" -> "ELDERLY"); age bands "18-25","26-35","36-45","46-59","60+"
 ("aged 60 or more" -> "60+"); entry modes ONLINE, POS; verdicts FRAUD, LEGIT; event types TRANSFER, MFS_CASHOUT,
 CARD_TXN, BILL_PAY, LOGIN, DEVICE_CHANGE, SIM_SWAP, PASSWORD_RESET, BENEFICIARY_ADD, SALARY_CREDIT, REMITTANCE_IN, ANALYST_VERDICT.
 "Outgoing payments" always means the four kinds: transfers, MFS cash-outs, card payments, bill payments.
If a phrase means something NOT defined below (a risk score, a window or count not listed), use fact "undefined.<short_name>"
with the operator and value as said. Never invent a keyword. Pick the keyword whose meaning fits EXACTLY (window minutes,
event kinds, key, whether the current event counts).

KEYWORDS (facts):
Event fields of the CURRENT event (use "event.<path>"): event.type, event.amount, event.account_id, event.customer.id,
 event.customer.segment, event.customer.age_band, event.customer.account_age_days, event.customer.last_active_days,
 event.customer.avg_monthly_out, event.customer.home_geo, event.geo (where the event was made), event.device_id, event.rail,
 event.memo, event.counterparty.account_id, event.counterparty.bank, event.counterparty.name, event.counterparty.first_seen,
 event.agent_id, event.card_id, event.merchant.id, event.merchant.category, event.merchant.country, event.entry_mode,
 event.biller_category, event.source (who paid the salary), event.source_country, event.success, event.old_device_id,
 event.new_device_id, event.method, event.beneficiary.account_id, event.beneficiary.bank, event.beneficiary.name,
 event.ref_seq, event.verdict
Built-in facts:
 account.balance = what the customer could still spend from the account just before this event
 txn.hour = hour of the Dhaka clock when it happened (0-23)
 txn.geo_is_home = the event's place is exactly the customer's home city/district (boolean)
 txn.amount_pct_of_monthly_avg = amount as a whole percentage of the customer's average monthly outgoing amount
 counterparty.is_new = transfer to a payee this customer has never paid before (boolean)
 counterparty.first_seen_days = how many days ago the customer first paid this payee
 counterparty.confirmed_fraud = analysts have confirmed this payee as a fraudster (boolean)
 counterparty.mins_since_beneficiary_add = full minutes since the customer last added this payee as a beneficiary
Features ("earlier" = earlier events of tonight; windows include both ends; "current counts" means this event is included):
 f.agents_90m = number of different MFS agents among MFS cash-outs of the same account in the 90 min before (current counts)
 f.bills_20m = number of earlier bill payments of the same account in the 20 min before
 f.card_30m = number of earlier card payments of the same card in the 30 min before
 f.card_cnt_5m = ... same card, 5 min        f.card_count_10m = ... same card, 10 min      f.card_txn_15m = ... same card, 15 min
 f.card_max_120m = largest amount among card payments of the same card in the 120 min before (current counts)
 f.card_max_30m = largest amount among earlier card payments of the same card in the 30 min before (current does not count)
 f.cash_count_60m = number of earlier MFS cash-outs of the same CUSTOMER in the 60 min before
 f.cash_max_45m = largest amount among earlier MFS cash-outs of the same account in the 45 min before
 f.cashouts_10m = number of earlier MFS cash-outs of the same account in the 10 min before
 f.cp_senders_30m = number of different sending accounts among transfers to the same payee account in the 30 min before (current counts)
 f.cust_amt_60m = sum of amounts of earlier transfers or logins of the same customer in the 60 min before
 f.dev_big_60m = number of earlier transfers or MFS cash-outs from the same device with amount at least 10000 in the 60 min before
 f.dev_fail_30m = number of earlier failed logins on the same device in the 30 min before
 f.dev_people_60m = number of different customers among earlier logins or transfers on the same device in the 60 min before
 f.devices_60m = number of different devices among earlier logins of the same customer in the 60 min before
 f.failed_25m = number of earlier failed logins of the same customer in the 25 min before
 f.failed_logins_20m / f.failed_logins_30m / f.failed_logins_45m / f.failed_logins_60m = same, 20/30/45/60 min (no other windows)
 f.last_memo = memo of the latest earlier transfer of the same account
 f.last_out_memo = memo of the latest earlier transfer or MFS cash-out of the same account
 f.last_reset_method = method of the customer's latest earlier password reset
 f.mins_since_device_change = minutes since the customer's latest earlier device change
 f.mins_since_fail = minutes since the customer's latest earlier failed login
 f.mins_since_login = minutes since the customer's latest earlier successful login
 f.mins_since_out = minutes since the latest earlier outgoing payment of the same account
 f.mins_since_reset = minutes since the customer's latest earlier password reset
 f.mins_since_sim_swap = minutes since the customer's latest earlier SIM swap
 f.new_device = new device id of the customer's latest earlier device change
 f.out_cnt_60m = number of earlier outgoing payments of the same account in the 60 min before
 f.out_count_10m / _15m / _20m / _25m / _30m = number of earlier outgoing payments of the same account in N min before
 f.out_new_sum_90m = sum of earlier transfers of the same account to never-paid-before payees in the 90 min before
 f.out_sum_30m_inc = sum of outgoing payments of the same account in the 30 min before (current counts)
 f.out_sum_15m / _30m / _60m / _90m = sum of earlier outgoing payments of the same account in N min before (current does not count)
 f.payers_60m = number of different sending accounts among earlier transfers to the same payee account in the 60 min before
 f.senders_15m = number of different sending accounts among transfers to the same payee account in the 15 min before (current counts)
 f.senders_to_cp_60m = same, 60 min (current counts)
 f.small_card_10m = number of earlier card payments of the same card with amount at most 100 in the 10 min before
 f.tr_max_60m = largest amount among earlier transfers of the same account in the 60 min before

EXAMPLE input rule R-ATO-02: "If the customer's SIM was swapped 60 minutes ago or less, and it's a transfer to a payee they
have never paid before, and on top of both of those either the amount is 50000 Taka or more or the account has already sent 1
or more outgoing payments (transfers, MFS cash-outs, card payments or bill payments) in the 10 minutes before this one, then
decline it as an account takeover, freeze the account, and don't check any further rules."
EXAMPLE input rule R-ATO-03: "If the customer has failed to log in 2 or more times in the 45 minutes before this event, and
their SIM was swapped 60 minutes ago or less, hold it for the analysts as an account takeover, and keep checking the rest."
EXAMPLE output:
{"rules":[{"id":"R-ATO-02","when":{"all":[{"fact":"f.mins_since_sim_swap","op":"lte","value":60},
 {"fact":"counterparty.is_new","op":"eq","value":true},{"any":[{"fact":"event.amount","op":"gte","value":50000},
 {"fact":"f.out_count_10m","op":"gte","value":1}]}]},"then":{"decision":"DECLINE","reason":"ACCOUNT_TAKEOVER","freeze":true},"stop":true},
 {"id":"R-ATO-03","when":{"all":[{"fact":"f.failed_logins_45m","op":"gte","value":2},
 {"fact":"f.mins_since_sim_swap","op":"lte","value":60}]},"then":{"decision":"HOLD","reason":"ACCOUNT_TAKEOVER","freeze":false},"stop":false}]}
Reply with the JSON object only.
""".strip()


def _valid_cond(c, depth=0):
    if not isinstance(c, dict) or depth > 8:
        return False
    if "all" in c or "any" in c:
        k = "all" if "all" in c else "any"
        return isinstance(c[k], list) and all(_valid_cond(x, depth + 1) for x in c[k])
    if "not" in c:
        return _valid_cond(c["not"], depth + 1)
    return isinstance(c.get("fact"), str) and c.get("op") in OPS


def _clean(rule):
    """Validate one compiled rule; return normalised dict or None."""
    if not isinstance(rule, dict) or not _valid_cond(rule.get("when")):
        return None
    then = rule.get("then") or {}
    dec, rea = then.get("decision"), then.get("reason", "NONE")
    if dec not in DECISIONS or rea not in REASONS:
        return None
    freeze = bool(then.get("freeze")) and dec == "DECLINE"
    return {"when": rule["when"], "then": {"decision": dec, "reason": rea, "freeze": freeze},
            "stop": bool(rule.get("stop"))}


def _extract_json(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?", "", text).strip()
    text = re.sub(r"```$", "", text).strip()
    start, end = text.find("{"), text.rfind("}")
    return json.loads(text[start:end + 1])


KEYS = [k for k in [API_KEY] + [os.environ.get(f"LLM_API_KEY_{n}", "") for n in range(2, 6)] if k]
PER_TRY_S = float(os.environ.get("LLM_PER_TRY_S", "4.0"))
COOLDOWN_S = 60.0
_cool = {}  # (model, key index) -> time until which it is skipped (busy / rate-limited / slow)


def _attempts():
    """Every (model, key) pair, ones that are not cooling down first, in configured order."""
    # switch model first (overload / slowness is model-wide), then key (quota is per key)
    pairs = [(m, k) for k in range(len(KEYS) or 1) for m in MODELS]
    now = time.monotonic()
    return [p for p in pairs if _cool.get(p, 0) <= now] + [p for p in pairs if _cool.get(p, 0) > now]


async def _ask_llm(rules, deadline):
    """rules: list of (id, text). Returns {id: compiled} for the ones that came back valid."""
    global _client
    if _client is None:
        _client = httpx.AsyncClient()
    user = "Compile these rules:\n" + json.dumps([{"id": i, "text": t} for i, t in rules], ensure_ascii=False)
    last_err = None
    tries = _attempts()
    for n, (model, ki) in enumerate(tries):
        left = deadline - time.monotonic()
        if left < 0.8:
            break
        # leave time for a backup attempt, unless this is the last one
        limit = left if n == len(tries) - 1 else min(left, PER_TRY_S)
        key = KEYS[ki] if KEYS else ""
        body = {"model": model, "temperature": 0,
                "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                             {"role": "user", "content": user}]}
        if "gemini-2.5" in model:
            body["reasoning_effort"] = "none"  # no "thinking": much faster
        elif "gemini-3" in model:
            body["reasoning_effort"] = os.environ.get("LLM_REASONING", "low")  # light thinking: fast
        try:
            r = await asyncio.wait_for(_client.post(f"{BASE_URL}/chat/completions", json=body, timeout=limit,
                                                    headers={"Authorization": f"Bearer {key}"}), limit)
            if r.status_code == 400 and "reasoning_effort" in body:
                body.pop("reasoning_effort")
                left = deadline - time.monotonic()
                lim2 = max(min(left, limit), 0.5)
                r = await asyncio.wait_for(_client.post(f"{BASE_URL}/chat/completions", json=body, timeout=lim2,
                                                        headers={"Authorization": f"Bearer {key}"}), lim2)
            if r.status_code != 200:
                last_err = f"{model}/key{ki + 1}: HTTP {r.status_code} {r.text[:200]}"
                print("LLM error", last_err)
                if r.status_code == 429:  # this key's quota
                    _cool[(model, ki)] = time.monotonic() + COOLDOWN_S
                elif r.status_code in (404, 500, 502, 503, 504):  # the model itself is busy / gone
                    for k in range(len(KEYS) or 1):
                        _cool[(model, k)] = time.monotonic() + (3600 if r.status_code == 404 else COOLDOWN_S)
                continue
            data = _extract_json(r.json()["choices"][0]["message"]["content"])
            out = {}
            for item in data.get("rules", []):
                c = _clean(item)
                if c is not None and item.get("id") is not None:
                    out[str(item["id"])] = c
            if all(i in out for i, _ in rules):
                return out
            last_err = f"{model}: incomplete answer"
            print("LLM incomplete", json.dumps(data)[:500])
        except Exception as ex:
            last_err = f"{model}/key{ki + 1}: {ex!r}"
            print("LLM exception", last_err)
            for k in range(len(KEYS) or 1):  # slow / no answer: try the other model first next time
                _cool[(model, k)] = time.monotonic() + COOLDOWN_S
    raise RuntimeError(last_err or "no model answered in time")


CHUNK = int(os.environ.get("COMPILE_CHUNK", "3"))


async def _ask_with_retry(rules, deadline):
    """Try all models; if Google is busy (429/5xx) wait a moment and try again, until the deadline."""
    last = None
    while deadline - time.monotonic() > 1.0:
        try:
            return await _ask_llm(rules, deadline)
        except Exception as ex:
            last = ex
            await asyncio.sleep(0.4)
    raise RuntimeError(f"gave up: {last}")


async def compile_ruleset(ruleset):
    """Return sorted list of compiled enabled rules, or None if it cannot be compiled."""
    deadline = time.monotonic() + BUDGET_S
    if not isinstance(ruleset, dict) or not isinstance(ruleset.get("rules", []), list):
        return None
    enabled = [r for r in ruleset.get("rules", []) if isinstance(r, dict) and r.get("enabled") is True]
    enabled.sort(key=lambda r: (r.get("priority", 0), str(r.get("id"))))

    todo, waits = [], []
    for r in enabled:
        txt = r.get("text", "")
        if txt in CACHE:
            continue
        if txt in INFLIGHT:
            waits.append(INFLIGHT[txt])
        elif txt not in [t for _, t in todo]:
            todo.append((str(r["id"]), txt))

    if todo:
        loop = asyncio.get_event_loop()
        futs = {}
        for _, txt in todo:
            futs[txt] = loop.create_future()
            INFLIGHT[txt] = futs[txt]
        chunks = [todo[i:i + CHUNK] for i in range(0, len(todo), CHUNK)]
        try:
            answers = await asyncio.gather(*[_ask_with_retry(ch, deadline) for ch in chunks])
            for ch, got in zip(chunks, answers):
                for rid, txt in ch:
                    CACHE[txt] = got[rid]
                    futs[txt].set_result(True)
        except Exception as ex:
            print("compile failed:", ex)
            return None
        finally:
            for f in futs.values():
                if not f.done():
                    f.set_result(False)
            for _, txt in todo:
                INFLIGHT.pop(txt, None)
    for w in waits:
        try:
            ok = await asyncio.wait_for(asyncio.shield(w), timeout=max(deadline - time.monotonic(), 0.1))
        except asyncio.TimeoutError:
            ok = False
        if not ok:
            return None

    compiled = []
    for r in enabled:
        c = CACHE.get(r.get("text", ""))
        if c is None:
            return None
        compiled.append({"id": r["id"], **c})
    return compiled
