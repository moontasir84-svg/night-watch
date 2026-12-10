# Night Watch: Final Verification Report

Audit date: 10 Dec 2026, about 8:50 PM BST. Auditor: Claude (AI coding assistant).
Repository: `moontasir84-svg/night-watch`. Live service: `https://night-watch-08yy.onrender.com`.

**Status key:** PASS = verified with evidence · FAIL = tested and failed · PARTIAL = working, not fully verified · NOT TESTED · BLOCKED = no access or no evidence.

**What the auditor could reach:**

| Resource | Access |
|---|---|
| GitHub repo | Full (clone, history, push) |
| Code, run locally | Full: every test below ran against the exact files in the repo |
| Live API | **None from the audit machine**: its network blocks `onrender.com`. Live results come from the team's own runs (screenshots and terminal output) |
| Render dashboard, logs, env vars | **None**: evidence is the team's screenshots only |
| UptimeRobot | **None**: evidence is one team screenshot only |

---

## 1. GitHub

| Check | Status | Evidence |
|---|---|---|
| Latest code committed and pushed | PASS | Local `HEAD` = `origin/main` = `34a46b8` |
| Local and remote in sync, no uncommitted changes | PASS | `git status` is clean; history is `ebcff3e` → `3a7f361` → `34a46b8` |
| Required files present | PASS | `main.py`, `compiler.py`, `requirements.txt`, `README.md` |
| Test scripts kept out of the repo | PASS | `replay_night0.py` and `test_compiler.py` are only on the team laptop |
| Merge issues | PASS | Linear history on `main`, no branches |
| `.gitignore` | FAIL (minor) | There is no `.gitignore`. Nothing harmful is committed, but `venv/`, `__pycache__/` and `.env` are not protected from a future upload |
| Secrets exposed | PASS | Searched the whole history for Gemini (`AIza…`, `AQ.…`), OpenAI-style and hard-coded `LLM_API_KEY` values: none found. The key is read only from the `LLM_API_KEY` environment variable |
| Latest commit = version deployed on Render | PARTIAL | Screenshot at 8:28 PM shows `3a7f361` live. `34a46b8` (field validation) was pushed at about 8:45 PM; its deploy has **not been confirmed**. Check Render → Events for "Deploy live for 34a46b8" |

## 2. Render deployment

| Check | Status | Evidence |
|---|---|---|
| Service configured | PASS | Screenshot: Python 3, branch `main`, Singapore, Free, build `pip install -r requirements.txt`, start `uvicorn main:app --host 0.0.0.0 --port $PORT`, `LLM_API_KEY` set |
| Alive and responding | PASS (as of team's last run) | Team ran `/health` → `{"status":"ok"}`, `/selftest` → `compiled_ok: true, matches_expected: true`, and the Night 0 replay 7/7 on the live URL (commit `3a7f361`) |
| Env vars and dependencies | PASS | `LLM_API_KEY` present (selftest reports `key_set: true`); dependencies are only `fastapi`, `uvicorn[standard]`, `httpx` |
| Runtime errors, crashes, restarts | BLOCKED | No access to Render logs. Team should open Render → Logs and look for `Traceback` or `LLM error` lines |
| Risk of going down during grading | PARTIAL | See the free-tier assessment below |

**Free-tier assessment:**

- **Sleep:** a free service sleeps after 15 minutes without traffic, and waking takes about 30–60 s. The grader waits 90 s for `/health` only before the **first** night. A sleep between later nights would make that night's first request time out (8 s limit). **Mitigation: a 5-minute pinger (UptimeRobot), which is in place.**
- **State lives in memory.** A restart (crash, platform maintenance, a redeploy) wipes every night in progress. Nights are short, so the damage is limited to nights running at that moment. **Never redeploy during 10 Dec 10 PM – 12 Dec 10 PM.** Turn Auto-Deploy **off**.
- **CPU:** 0.1 CPU, 512 MB. Measured engine cost is about 1.7 ms per event locally, so a 30-request burst stays far below the 8 s limit even at 10× slower CPU.
- **Free hours:** 750 per month per workspace, shared with the team's other free service. 48 h of grading is well within it.
- **Gemini free tier (the biggest external risk):** see section 5. Rule compilation depends on Google's free quota and availability. During testing Google returned `503 high demand` twice; the code fell back to `gemini-3.5-flash-lite` and still compiled every rule correctly.

## 3. UptimeRobot / pinger

| Check | Status | Evidence |
|---|---|---|
| Connected to the Render app | PASS | Screenshot 7:24 PM: monitor `night-watch-08yy.onrender.com`, HTTP, **Up**, 100% |
| Monitors `/health` specifically | PARTIAL | The dashboard shows only the host name. If the URL is the bare domain, each ping gets `404 {"detail":"Not Found"}`. UptimeRobot showed it as Up, which means it is most likely `/health`. It still wakes Render either way. **Open the monitor and confirm the URL ends in `/health`** |
| Interval is 5 minutes | PASS | Screenshot shows "5 min" |
| Requests actually sent every 5 min | BLOCKED | Only one screenshot (Up for 46 s). Check the monitor's response-time chart for a point every 5 min |
| Render receiving them | BLOCKED | Render → Logs should show `GET /health 200` about every 5 min |
| Keeps Render awake | PASS (by design) | 5 min is shorter than Render's 15-minute idle limit |
| Can Render still sleep or restart? | PARTIAL | Sleep: no, while pings succeed. Restarts for platform maintenance can still happen and can't be prevented on the free plan |
| Best $0 setup | PASS | Recommended: keep UptimeRobot and add **cron-job.org** on `/health` every 5 min as a second, independent pinger |

## 4. API verification (run locally against the repo code; Gemini replaced by the published correct translations so results are exact)

| Check | Status | Evidence |
|---|---|---|
| Official Night 0, all 7 responses | PASS | Status and every graded field identical to `Night_Watch_Night_0.json`, including the out-of-order wave `[4, 3]`, the mid-night `RULES_UPDATE`, `HOLD` by `R-ATO-03`, `balance_after: 65000`, and facts `{f.mins_since_sim_swap: 15, counterparty.is_new: true, f.out_count_10m: 0, f.failed_logins_45m: 2}` |
| Night 0 on the **live** service | PASS | Team ran `replay_night0.py`: 7/7 (on `3a7f361`) |
| `/health` | PASS | `200 {"status":"ok"}` |
| `/selftest` (live) | PASS | `compiled_ok: true, matches_expected: true`, 2.6–3.5 s |
| Non-money events → plain ACK | PASS | `{"decision":"ACK","reason_codes":["NONE"],"matched_rules":[],"actions":[]}` |
| Duplicate → same first answer | PASS | Duplicate of seq 6 → same `HOLD` |
| Different payload, same seq → `409 PAYLOAD_MISMATCH` | PASS | |
| Late copy after give-up → `409 STALE_SEQ` | PASS | |
| Gap timeout gives up missing seqs | PASS | |
| Whole night delivered in **reverse** order | PASS | All decisions and balances correct |
| 25 nights concurrently, each with a dropped seq, a duplicate and a late copy | PASS | 25/25 correct; only 2 compile calls thanks to the cache |
| Holds, hourly hold capacity → `APPROVE` with `HOLD_CAPACITY_EXCEEDED` | PASS | |
| Analyst FRAUD → release; LEGIT → capture; repeated verdict → no effect | PASS | |
| FRAUD on transfer → `counterparty.confirmed_fraud: true` later | PASS | |
| DECLINE with freeze → `FREEZE` action, later `ACCOUNT_FROZEN` | PASS | |
| `INSUFFICIENT_FUNDS`, money in (even into frozen) | PASS | |
| INTERNAL transfer: credit on approve; credit on LEGIT of a hold | PASS | |
| Card-testing features, `contains_any` (case-insensitive), several matched rules | PASS | |
| Validation: 19 invalid cases (malformed JSON, JSON array, unknown session/type/account, missing/null/wrong-type fields in every block, bad enums, amount 0/decimal/string, bad timestamp, bad date) | PASS | Exact status and error code for each (needs `34a46b8` to be live) |
| `memo` null or absent accepted | PASS | |

## 5. Performance

Measured locally (laptop-class CPU), HTTP through uvicorn:

| What | Result |
|---|---|
| `/health`, 200 calls | min 1.2 ms · avg 1.8 ms · median 1.6 ms · p95 2.0 ms · max 29.2 ms |
| `/decide`, normal events, 500 calls | min 1.3 ms · avg 1.7 ms · median 1.6 ms · p95 2.1 ms · max 4.3 ms |
| 30 concurrent requests, 10 nights, out-of-order | min 19 ms · avg 49 ms · median 46 ms · p95 74 ms · max 76 ms |
| Rule compilation by Gemini (team laptop, real API) | 2.3 s, 3.3 s, 5.8 s per 4-rule ruleset (the 5.8 s one hit a `503` and fell back) |
| Rule compilation, live `/selftest` | 2.6 s and 3.5 s (2 rules) |
| Live cold start | NOT TESTED (pinger keeps it warm; the grader allows 90 s) |
| Live latency percentiles | BLOCKED (no network access to the live host from the audit machine) |

- **Fast enough:** yes. Only `SESSION_START` and `RULES_UPDATE` call Gemini (budget 7 s, limit 8 s). Everything else is pure Python in milliseconds.
- **Unnecessary external calls:** none. Each rule text is compiled once and cached across nights. Disabled rules are never compiled. Identical texts compiling at the same time share one call.
- **Deterministic:** yes. 100 replays of the same night gave byte-identical answers. Gemini is used only to translate text, and decisions are plain code.
- **Faster without risk:** not meaningfully. Turning off Gemini's thinking or using flash-lite first would save about 1 s but lower translation accuracy.

## 6. Compliance with the official documents (line-by-line review)

| Area | Status | Notes |
|---|---|---|
| API contract: two endpoints, status codes, 422 only on rules events | PASS | |
| Envelope, all 15 event types, required fields, memo optional | PASS | |
| Error codes and their precedence; 400 doesn't take its seq's turn; 422 does | PASS | |
| Ordering per night, gap timeout from `config.gap_timeout_ms`, duplicates ignore `received_at` | PASS | |
| Pipeline steps 1–7 in order | PASS | |
| Available balance, hold reserve/release/capture, INTERNAL credits | PASS | |
| Hold capacity per Dhaka-clock hour of the held event; converted holds don't count | PASS | |
| Freeze permanent; money in still credited | PASS | |
| Facts: every built-in fact and feature read by enabled rules; no `event.*`; `null` when missing | PASS | |
| Conditions all/any/not incl. empty groups | PASS | |
| Operators incl. strict types (bool ≠ number), missing → false (also `neq`, `not_in`), NFC + lower-case `contains_any` | PASS | |
| All 8 built-in facts, all 50 features (windows `[t−W, t]`, "current counts" cases, missing keys, distinct values with types) | PASS | |
| Priority order with id tie-break; disabled rules skipped; `stop` | PASS | |
| 422 handling: failed `SESSION_START` → default only; failed `RULES_UPDATE` → previous ruleset stays | PASS | |
| Desk conventions (§1.7) understood by the translator | PASS (sample) | 2/2 published rules + 12/12 hard rules covering lists, `not`, Bangla, "the number 1", empty lists, undefined facts, "including this one" windows |
| **Several rules match one event: which decision wins** | **PARTIAL (spec silent)** | Not defined in either document. Implemented: strictest wins (DECLINE > HOLD > APPROVE); reason codes = matched rules' reasons in evaluation order, duplicates and `NONE` removed. The "Participant Guidelines" document mentioned by the statement was not available |
| Non-string `type` value | PARTIAL (spec ambiguous) | Answered `INVALID_FIELD`; `UNKNOWN_TYPE` is also a possible reading |
| Gap timer measured from when each gap starts | PARTIAL | Found in this audit: if a second gap opens while the first timer is still running, the wait can reach up to 2× `gap_timeout_ms` (about 3 s instead of 1.5 s). **Answers stay correct** (the grader never delivers anything in that window); only latency rises. Small fix available |
| Translation accuracy on unseen wording | PARTIAL | Strong sample results, but no LLM is guaranteed 100%. A mistranslated rule costs marks on events it touches |

## 7. README

| Check | Status | Notes |
|---|---|---|
| Describes the real architecture | PASS | Validation → ordering → AI compiler → exact engine → bank mechanics |
| Endpoints, env vars, run locally | PASS | Models listed correctly (`gemini-3.5-flash, gemini-3.5-flash-lite`) |
| AI tools disclosed | PASS | Claude (coding assistant), Gemini (runtime translation) |
| Missing details | PARTIAL | Doesn't mention the 3-rule parallel batches, retry on busy, the strict-validation rules, or how to test |

## 8. Final assessment

1. **Readiness:** high for everything that is plain code, verified locally and on the live service with Night 0. Two external dependencies remain: Gemini (free quota and availability) and the free Render instance (no restarts during grading).
2. **Completely correct (verified):** API contract, validation, ordering, duplicates, gaps, stale seqs, ledger, holds and capacity, verdicts, freezes, all facts and features, operators, determinism, concurrency, performance.
3. **Uncertain:** (a) which decision wins when several rules match (spec silent); (b) Gemini translating unseen wording; (c) whether `34a46b8` is live; (d) UptimeRobot URL path.
4. **Could lose marks:** a mistranslated rule; Gemini quota exhausted or overloaded during the 48 h (→ 422 → defaults for that night); a Render restart mid-night; the multi-match reading if the official one differs.
5. **Fix now (all small, each needs approval, and all must be live well before 10 PM):**
   - **A.** Confirm `34a46b8` is deployed and the replay gives 7/7. *(No code change.)*
   - **B.** Support several Gemini keys (each teammate's free key), tried in turn when one is busy or out of quota. Triples free capacity at $0.
   - **C.** Make the gap timer restart for each new gap (latency only).
   - **D.** Add `.gitignore` and update README. *(Docs only.)*
   - **E.** Add cron-job.org as a second pinger; turn Render Auto-Deploy **off** after the final deploy. *(No code.)*
6. **Is free Render + UptimeRobot reliable enough?** Yes, with conditions: the pinger must keep working (add the second one), and nobody redeploys during grading. The remaining risk is a platform restart, which can't be removed at $0.

---

## 9. Automated grader simulation

`grader_sim.py` plays 7 adversarial nights **at the same time** (A, B, C, D and 3 extra copies of B), with expected answers worked out by hand from the official documents. It compares status, error code, decision, reason_codes, matched_rules, actions, balance_after and facts.

**Run 1: repo code `34a46b8`, run locally, Gemini replaced by the correct translations (tests the engine).** Result: **90/90 checks PASS** in 7.5 s. Latency: median 8 ms, p95 319 ms (the requests waiting on rule compiles or out-of-order slots), max 2548 ms (the lost-seq give-up).

**Run 2: live service with real Gemini (tests deployment and translation of new wording).** PENDING: the team runs `python grader_sim.py https://night-watch-08yy.onrender.com` from the laptop. The audit machine can't reach onrender.com.

| Area | What the simulation sent | Result |
|---|---|---|
| SESSION_START / RULES_UPDATE | 7 starts (one with an empty ruleset), 4 mid-night updates with a disabled rule | PASS |
| Every event type | All 15 types, each valid at least once | PASS |
| Operators | gte, gt, lte, eq, neq, not, contains_any (case and Bangla), undefined fact, bool ≠ number 1 | PASS |
| all / any groups | all + not + neq (R-C3) | PASS |
| Number boundaries | 20000 is not "more than 20000"; 50000 is "50000 or more"; spending exactly the whole balance | PASS |
| Time-window boundaries | Event exactly 30 min before (inside) vs 30 min 1 s (outside); 30 min 59 s rounds down to 30; 31 min | PASS |
| Duplicates | Duplicate after a verdict returns the original HOLD; changed payload → 409 PAYLOAD_MISMATCH | PASS |
| Out of order | Waves [3, 2] and [10, 9] in 4 nights at once | PASS |
| Lost event | seq 11 dropped → SESSION_END answered after give-up; late copy 4.2 s later → 409 STALE_SEQ | PASS |
| Freeze / stop | DECLINE + FREEZE with stop; later ACCOUNT_FROZEN; money in still credited | PASS |
| Ledger | Hold reserve, FRAUD release (+20001 confirmed by a later credit), repeated verdict, capacity overflow debit, INTERNAL credit then spend | PASS |
| Validation | MALFORMED_JSON, UNKNOWN_SESSION, UNKNOWN_ACCOUNT (INTERNAL), INVALID_FIELD ×2, MISSING_FIELD ×2, UNKNOWN_TYPE; none of them took their seq's turn | PASS |
| Concurrency / isolation | 7 nights at once; night C reuses account id `A-1` with its own balance | PASS |
| Failed compilation | NOT TESTED as a grader case: the spec says the grader's rulesets are always valid, so a 422 is never expected. Behaviour after a failure (default only / previous ruleset kept) was code-reviewed | PARTIAL |
| Taka saved | NOT TESTED directly: it needs the grader's hidden fraud labels. The spec says applying the official rules exactly scores 1.0, so it follows from the correctness above | PARTIAL |

**Hidden-test risks, most severe first:**

| # | Risk | Severity | Status |
|---|---|---|---|
| 1 | Gemini free quota or overload during the 48 h → 422 → that night runs on defaults | HIGH | Mitigated (fallback model + retry); fix B (more keys) proposed |
| 2 | Gemini mistranslates new wording | HIGH | 14/14 sample rules correct; the live simulator run tests 11 more |
| 3 | Render restart during grading wipes nights in progress | MEDIUM | Can't be removed at $0; never redeploy during grading |
| 4 | Several matched rules: official combination may differ from "strictest wins" | MEDIUM | Spec silent |
| 5 | Gap timer can wait 2× `gap_timeout_ms` (measured 2.5 s instead of 1.5 s) | LOW | Answers unaffected; fix C proposed |
| 6 | Non-string `type` → INVALID_FIELD vs UNKNOWN_TYPE | LOW | Spec ambiguous |

**Critical bugs found by the simulation: none.**

---

## 10. Live grader run #1 and the fix

**Live run on `34a46b8` (team laptop → Render, real Gemini): 74/90.** All 16 failures came from one cause. The 4 concurrent B nights sent an identical RULES_UPDATE, which shared a single compile; Gemini was overloaded, and the compiler spent its whole 7 s budget on the busy main model, so the backup model was never tried. Result: `422 COMPILATION_FAILED` in all four, and their later events ran on the old ruleset. Slowest response was 7.5 s. Severity: **CRITICAL**, because it hits whole nights.

**Fix in `compiler.py` (engine unchanged):**

- Each attempt is capped at 4 s (`LLM_PER_TRY_S`), so the backup model always gets a turn.
- A model that answers 503/5xx or times out is skipped for 60 s on every key. A key that answers 429 is skipped for 60 s.
- Optional extra free keys, `LLM_API_KEY_2` … `LLM_API_KEY_5`: models are tried first, then keys.
- Compile budget 7.2 s (the request limit is 8 s).

**Tests of the fix (simulated Gemini, run locally):** main model hangs → backup answers at 4.0 s; 503 → backup at once; key 1 out of quota → key 2. All earlier suites still pass (Night 0 7/7, ledger, 25 concurrent nights, 12/12 translation check, grader simulation 90/90).

**Next:** after the redeploy, re-run `grader_sim.py` live.

---

## 11. Full test campaign on the final code

Run locally on the exact repo code. Gemini is simulated at the network level, so the real compiler code runs, including its retries and fallbacks.

**Result: 33/33 groups PASS** (one group = many checks; the grader simulation alone is 90 checks).

| Kind | Checks | Result |
|---|---|---|
| Smoke | `/health` exact body; `/selftest`; official Night 0 7/7 (also re-run at the end) | PASS |
| API | Empty body, `null`, `42`, string, array, broken JSON, invalid UTF-8 → 400 MALFORMED_JSON; text/plain content-type still parsed; GET /decide → 405; unknown path → 404 | PASS |
| Regression | Grader simulation 90/90 through the real compiler | PASS |
| Resilience | Grader simulation 90/90 with the main model **busy (503)**, **hanging**, **returning garbage**, and **key 1 out of quota**; both models down → 422 within 8 s, its duplicate → same 422, night continues on defaults | PASS |
| Edge | 5 simultaneous SESSION_START copies; 6 simultaneous copies of one payment (debited once, identical answers); duplicate with a different `received_at`; extra unknown fields; amounts above 32 bits; 10 nights at once; `seq` = 10^30 | PASS |
| Fuzz | 600 randomly corrupted events → no 5xx and no crash (583 × 400, 15 × 409, 2 × 200); still healthy afterwards | PASS |

**Bugs found and fixed in this campaign:**

1. **CRITICAL (crash): a huge `seq` (10^30) after a gap made the server try to record every skipped number, using up all memory.** That set was never used, so it was removed. Late copies are still detected by `seq < next_seq` (STALE_SEQ verified).
2. **LOW (latency): the gap timer could wait up to 2× `gap_timeout_ms`.** Each gap now waits exactly 1.5 s from the moment it opens (measured 1.5 s).
