"""Path metrics from asomatic-forge traces (TRACE=1): the checker of SOP AF-PLE-C01.

Reads the TRACE lines that serve.py prints, one task run per start...end
segment, and reports per run:

- C1 completeness: a start, at least one model call, and an end event.
- harness time and the time budget.
- C3 deliverables: with --dev-set and a run folder, whether each required
  deliverable is in the run's exported artifacts, non-empty; and the score from
  the run's results.json.
- C4 budget use: planner share of the budget, time of the first file write and
  of the first write into a deliverable (heuristic for shell commands: a write
  operator and a deliverable folder in the same command), share of repeated
  tool calls (same tool, same arguments).
- C5 verification: the verifier's verdicts beside the score.
- C6 robustness: model errors, retries, give-ups, and an end with an error;
  throttles (the model API's in-flight budget or rate limit) and their waits.
  A wait during which serve.py stopped a test run's clock (PAUSE_MAX_SEC) is
  left out of every time above, so that shares compare with an unthrottled run.
- C8 cost: tokens and an estimate at the given prices (cached prompt tokens at
  --price-cached, which defaults to --price-in).

Usage:
  python3 tools/trace_metrics.py <run folder or trace log> [--dev-set FILE]
      [--price-in USD_PER_MTOK] [--price-cached USD_PER_MTOK]
      [--price-out USD_PER_MTOK] [--json FILE]
  Gemini 3.8 Flash on AI Studio until 2026-12-31: --price-in 0.75
  --price-cached 0.075 --price-out 3.75 (thinking counts as output).

Only the standard library is needed (plus PyYAML for --dev-set).
"""

import argparse
import collections
import json
import pathlib
import re
import sys

WRITE_HINT = re.compile(r"(>>?(?!\s*/dev/null)|\bcp\b|\bmv\b|\bzip\s+-|\bzipfile\b|\btee\b|\bwrite\b|\.save\(|open\([^)]*['\"][wa])")
# AF-PLE-C01 K2: "2>/dev/null" and Python's zip() are not writes


def segments(lines):
  """Splits trace events into task runs, one per start event."""
  runs, current = [], None
  for line in lines:
    if not line.startswith("TRACE "):
      continue
    try:
      event = json.loads(line[6:])
    except ValueError:
      continue
    if event.get("ev") == "start":
      current = [event]
      runs.append(current)
    elif current is not None:
      current.append(event)
  return runs


def deliverable_state(run_dir, task, deliverables):
  """Tells, for each deliverable path, whether the exported artifacts hold it."""
  base = run_dir / "artifacts" / task / "files"
  state = {}
  for path in deliverables:
    target = base / path.lstrip("/")
    if path.endswith("/"):
      files = [f for f in target.rglob("*") if f.is_file()] if target.is_dir() else []
      state[path] = bool(files) and any(f.stat().st_size > 0 for f in files)
    else:
      state[path] = target.is_file() and target.stat().st_size > 0
  return state


def measure(events, task=None, run_dir=None, deliverables=None, scores=None,
            price_in=0.0, price_out=0.0, price_cached=None):
  """Computes the path metrics of one task run."""
  start, end = events[0], next((e for e in events if e["ev"] == "end"), None)
  budget = start.get("budget_s") or 0
  calls = [e for e in events if e["ev"] == "call"]
  tools = [e for e in events if e["ev"] == "tool"]
  stages = [e for e in events if e["ev"] == "stage"]
  throttles = [e for e in events if e["ev"] == "throttle"]
  pauses = [(e["t"], e.get("wait_s") or 0) for e in throttles if e.get("paused")]

  def active(t):
    """Task time at trace time `t`, without the paused waits before it."""
    return None if t is None else round(t - sum(w for at, w in pauses if at < t), 2)

  worker_start = active(next((e["t"] for e in stages if e["seat"] == "worker"), None))

  seen, repeats = set(), 0
  for e in tools:
    key = (e.get("name"), e.get("args"))
    repeats += key in seen
    seen.add(key)

  def writes(e):
    return e.get("name") == "write_file" or (
        e.get("name") == "bash" and WRITE_HINT.search(e.get("args") or ""))

  first_write = active(next((e["t"] for e in tools if writes(e)), None))
  first_deliverable = None
  if deliverables:
    # a folder deliverable, or the folder of a file deliverable (a shell often
    # changes into the folder and names the file alone)
    roots = [d.rstrip("/") if d.endswith("/") else d.rsplit("/", 1)[0] for d in deliverables]

    def into_deliverable(e):
      args = e.get("args") or ""
      if e.get("name") == "write_file":
        try:
          path = json.loads(args).get("path", "")
        except (ValueError, AttributeError):
          path = args
        return any(str(path).startswith(r) for r in roots)
      return writes(e) and any(r in args for r in roots)

    first_deliverable = active(next((e["t"] for e in tools if into_deliverable(e)), None))

  by_seat = collections.defaultdict(float)
  for e in calls + tools:
    by_seat[e["seat"]] += e.get("dur_s") or 0

  prompt = sum(e.get("prompt_tokens") or 0 for e in calls)
  completion = sum(e.get("completion_tokens") or 0 for e in calls)
  cached = sum(e.get("cached_tokens") or 0 for e in calls)
  errors = [e for e in events if e["ev"] == "error"]
  verdicts = [{"round": e.get("round"), "passed": e.get("passed")}
              for e in events if e["ev"] == "verdict"]

  result = {
      "task": task,
      "model": start.get("model"),
      "C1_complete": bool(end) and bool(calls),
      "events": len(events),
      "harness_s": active(end["t"] if end else (events[-1]["t"] if events else None)),
      "wall_s": end["t"] if end else (events[-1]["t"] if events else None),
      "budget_s": round(budget, 1) if budget else None,
      "end_error": end.get("error") if end else "no end event",
      "calls": len(calls),
      "tools": len(tools),
      "time_by_seat_s": {k: round(v, 1) for k, v in by_seat.items()},
      "C4_planner_share": round(worker_start / budget, 3) if budget and worker_start is not None else None,
      "C4_first_write_share": round(first_write / budget, 3) if budget and first_write is not None else None,
      "C4_first_deliverable_share": (
          round(first_deliverable / budget, 3) if budget and first_deliverable is not None else None),
      "C4_repeated_tool_share": round(repeats / len(tools), 3) if tools else None,
      "C5_verdicts": verdicts,
      "C6_errors": collections.Counter(str(e.get("status")) for e in errors),
      "C6_retries": sum(e["ev"] == "retry" for e in events),
      "C6_gave_up": sum(e["ev"] == "gave_up" for e in events),
      "C6_throttles": collections.Counter(str(e.get("status")) for e in throttles),
      "C6_throttle_wait_s": sum(e.get("wait_s") or 0 for e in throttles),
      "C6_paused_s": sum(w for _, w in pauses),
      "context_events": collections.Counter(
          e["ev"] for e in events if e["ev"] in ("fold", "shorten", "nudge", "timeout", "wrap_up")),
      "C8_prompt_tokens": prompt,
      "C8_completion_tokens": completion,
      "C8_cached_tokens": cached,
      "C8_cost_estimate_usd": round(
          ((prompt - cached) * price_in + cached * (price_in if price_cached is None else price_cached)
           + completion * price_out) / 1e6, 4),
  }
  if run_dir is not None and task and deliverables is not None:
    state = deliverable_state(run_dir, task, deliverables)
    result["C3_deliverables"] = state
    result["C3_all_present"] = bool(state) and all(state.values())
  if scores is not None and task in scores:
    result["score"] = scores[task]
  return result


def main(argv=None):
  ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
  ap.add_argument("source", type=pathlib.Path, help="a run folder or a trace log")
  ap.add_argument("--dev-set", type=pathlib.Path, help="eval/dev_set.yaml, for deliverables")
  ap.add_argument("--price-in", type=float, default=0.09, help="US$ per million prompt tokens")
  ap.add_argument("--price-out", type=float, default=0.36, help="US$ per million completion tokens")
  ap.add_argument("--price-cached", type=float, help="US$ per million cached prompt tokens (default: --price-in)")
  ap.add_argument("--json", type=pathlib.Path, help="write the metrics here as JSON")
  a = ap.parse_args(argv)

  dev = {}
  if a.dev_set:
    import yaml  # only needed for deliverables
    dev = {t["id"]: t["deliverables"] for t in yaml.safe_load(a.dev_set.read_text())["tasks"]}

  results = []
  if a.source.is_file():
    for events in segments(a.source.read_text(encoding="utf-8").splitlines()):
      results.append(measure(events, price_in=a.price_in, price_out=a.price_out,
                             price_cached=a.price_cached))
  else:
    runs = sorted({p.parent for p in a.source.rglob("results.json")}) or [a.source]
    for run_dir in runs:
      scores = {}
      results_file = run_dir / "results.json"
      if results_file.is_file():
        scores = {t["id"]: t.get("score") for t in json.loads(results_file.read_text()).get("tasks", [])}
      # a task's artifacts can hold a copy of its agent logs: count each run once
      for log in sorted(q for q in run_dir.rglob("agent/serve.log")
                        if "artifacts" not in q.relative_to(run_dir).parts):
        task = log.parent.parent.name.rsplit("__", 1)[0]
        for events in segments(log.read_text(encoding="utf-8", errors="replace").splitlines()):
          results.append(measure(events, task, run_dir, dev.get(task), scores,
                                 a.price_in, a.price_out, a.price_cached))

  if a.json:
    a.json.write_text(json.dumps(results, indent=2, default=str))
  print("| task | C1 complete | harness s | calls | tools | planner share | first write | "
        "first deliverable | repeats | verdicts | errors | throttles (paused s) | tokens in/out |"
        " est. US$ | score |")
  print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
  for r in results:
    verdicts = " ".join("P" if v["passed"] else "G" for v in r["C5_verdicts"]) or "-"
    print(f"| {r['task'] or '-'} | {r['C1_complete']} | {r['harness_s']} | {r['calls']} | {r['tools']} |"
          f" {r['C4_planner_share']} | {r['C4_first_write_share']} | {r['C4_first_deliverable_share']} |"
          f" {r['C4_repeated_tool_share']} | {verdicts} | {dict(r['C6_errors']) or '-'} |"
          f" {sum(r['C6_throttles'].values())} ({r['C6_paused_s']}) |"
          f" {r['C8_prompt_tokens']}/{r['C8_completion_tokens']} | {r['C8_cost_estimate_usd']} |"
          f" {r.get('score', '-')} |")
  return 0 if results and all(r["C1_complete"] for r in results) else 1


if __name__ == "__main__":
  sys.exit(main())
