"""Block 3.3 — 5-bucket MECE failure breakdown of the dev-baseline run.

Every FAILED trial (final attempt status 'fail' or 'error') gets exactly ONE bucket: the first rule that fires.

  5a Harness / Infra Error        status == 'error' OR termination_reason in {'infra_error', 'max_turns'}
  4 Simulator / Ambiguity Breakdown   audit.sim_drift_evidence(...) fires OR audit.has_uncertainty(...)
  2 Tool Schema / Arg Error       a WRITE tool call returned "Error: ..." and no LATER call to the same tool name
                                  succeeded (the agent never recovered)
  1 Policy / Reasoning Violation  replaying the successful write calls in order on a fresh env, at least one
                                  violates policy_rules.check_action (evaluated on the DB *before* that call)
  5b Harness / Infra Error        some TOOL message contains "[truncated by harness]" AND the trajectory has no
                                  successful write call (the agent never saw the data it needed)
  3 Context / State Tracking Loss  the agent performed FEWER successful write calls than the golden answer has,
                                  or wrote to an order that no golden action touches
  Other                           none of the above (should stay < 15 %)

Evaluation order: 5a -> 4 -> 2 -> 1 -> 5b -> 3 -> Other (MECE by construction).
"""
from __future__ import annotations

from collections import Counter

from benchmarks.tau2_bench_lite import RetailEnv, WRITE_TOOLS, load_fresh_db

from . import audit
from .common import FAILURE_BUCKETS, OTHER_BUCKET, tool_calls_with_results
from .ofat import final_attempts
from .policy_rules import check_action

TRUNC = "[truncated by harness]"


def classify_failure(rec: dict, task: dict, rules: dict, fresh_db: dict | None = None) -> tuple[str, str]:
    """Return (bucket, evidence) for ONE failed final attempt."""
    fresh_db = fresh_db or load_fresh_db()
    calls = tool_calls_with_results(rec)
    good_writes = audit.successful_write_calls(rec)
    infra, policy, tool, state, sim = ("Harness / Infra Error", "Policy / Reasoning Violation",
                                       "Tool Schema / Arg Error", "Context / State Tracking Loss",
                                       "Simulator / Ambiguity Breakdown")
    # 5a — infra / harness guardrail
    term = rec.get("termination_reason")
    if rec.get("status") == "error" or term in {"infra_error", "max_turns"}:
        detail = next((m["content"][:80] for m in rec["messages"] if m["role"] == "tool"
                       and m["content"].startswith("Error:") and any(mk in m["content"].lower()
                                                                    for mk in rules["infra_markers"])), "")
        return infra, f"5a: status={rec.get('status')}, termination_reason={term}" + (f"; {detail}" if detail else "")
    # 4 — simulator drift / ambiguity
    drift = audit.sim_drift_evidence(rec, task, fresh_db, rules)
    if drift:
        return sim, f"4: simulator drift — {drift}"
    if audit.has_uncertainty(rec, rules):
        mk = next(mk for txt in (m["content"] for m in rec["messages"] if m["role"] == "user")
                  for mk in rules["uncertainty_markers"] if mk in txt.lower())
        return sim, f"4: user simulator could not resolve the request ('{mk}'); agent had to guess"
    # 2 — unrecovered tool / schema error on a write call
    for i, (tc, res) in enumerate(calls):
        if tc["name"] in WRITE_TOOLS and str(res).startswith("Error"):
            recovered = any(later["name"] == tc["name"] and not str(lres).startswith("Error")
                            for later, lres in calls[i + 1:])
            if not recovered:
                return tool, f"2: {tc['name']} ({tc['id']}) returned \"{str(res)[:90]}\" and was never retried successfully"
    # 1 — policy violation (check on the DB state before each successful write)
    env = RetailEnv()
    for tc in good_writes:
        violated = check_action(env.db, tc["name"], tc["arguments"])
        if violated:
            return policy, (f"1: {tc['name']} ({tc['id']}) on {tc['arguments'].get('order_id')} violates "
                            f"{', '.join(violated)} (args {tc['arguments']})")
        env.call(tc["name"], tc["arguments"])
    # 5b — harness truncation hid the data the agent needed
    if not good_writes and any(TRUNC in m["content"] for m in rec["messages"] if m["role"] == "tool"):
        n = sum(TRUNC in m["content"] for m in rec["messages"] if m["role"] == "tool")
        return infra, f"5b: {n} tool output(s) cut by the harness ('{TRUNC}') and no successful write call"
    # 3 — context / state tracking loss
    golden_writes = [a for a in task["golden_actions"] if a["name"] in WRITE_TOOLS]
    golden_orders = {a["arguments"].get("order_id") for a in golden_writes}
    if len(good_writes) < len(golden_writes):
        return state, (f"3: {len(good_writes)} successful write call(s) vs {len(golden_writes)} in the golden answer "
                       f"(intents dropped mid-conversation)")
    stray = [tc["arguments"].get("order_id") for tc in good_writes if tc["arguments"].get("order_id") not in golden_orders]
    if stray:
        return state, f"3: wrote to order(s) {', '.join(stray)} that no golden action touches"
    return OTHER_BUCKET, (f"none of the rules fired: {len(good_writes)} successful write(s), termination={term}")


def failure_breakdown(records: list[dict], tasks: dict, rules: dict) -> list[dict]:
    """One row per failed trial, sorted by (task_id, trial): task_id, trial, attempt, status, bucket, evidence."""
    fresh = load_fresh_db()
    rows = []
    for (tid, trial), r in sorted(final_attempts(records).items()):
        if r["status"] == "pass":
            continue
        bucket, ev = classify_failure(r, tasks[tid], rules, fresh)
        rows.append({"task_id": tid, "trial": trial, "attempt": r["attempt"], "status": r["status"],
                     "bucket": bucket, "evidence": ev})
    return rows


def prioritise(rows: list[dict], leverage: dict[str, float]) -> list[dict]:
    """Frequency x Fix-Leverage matrix. One row per bucket in FAILURE_BUCKETS + [OTHER_BUCKET] with keys
    bucket, count, share (= count / total failures, round 4), leverage, priority_score (= share * leverage,
    round 4), rank (1 = highest score; ties broken by higher count, then bucket name). Sorted by rank."""
    counts = Counter(r["bucket"] for r in rows)
    total = sum(counts.values())
    out = []
    for b in FAILURE_BUCKETS + [OTHER_BUCKET]:
        share = round(counts[b] / total, 4) if total else 0.0
        lev = float(leverage.get(b, 0.0))
        out.append({"bucket": b, "count": counts[b], "share": share, "leverage": lev,
                    "priority_score": round(share * lev, 4)})
    out.sort(key=lambda r: (-r["priority_score"], -r["count"], r["bucket"]))
    for i, r in enumerate(out, start=1):
        r["rank"] = i
    return out
