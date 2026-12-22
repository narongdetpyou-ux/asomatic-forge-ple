"""Path metrics from asomatic-forge traces (TRACE=1): the checker of SOP AF-PLE cycles.

Reads the TRACE lines that serve.py prints, one task run per start...end
segment, and reports per run:

- C1 completeness: a start, at least one model call, and an end event.
- harness time and the time budget.
- C3 deliverables: with --dev-set and a run folder, the state of each required
  deliverable at the end of the run, from the harness's last deliverables
  check when the trace has one; otherwise from the run's exported artifacts,
  which hold only what the run wrote, so an absent file there is "not written"
  rather than missing. Also the score from the run's results.json.
- C4 budget use: planner share of the budget; time of the first file write and
  of the first write into a deliverable, read from each command as the trace
  keeps it (shell redirections and file commands, with quoted text and
  embedded Python left out; Python's own file writes inside the Python);
  share of repeated tool calls (same tool, same arguments); and, for each stage
  after the first, the re-orientation time: until the last tool call before
  the first one that writes, or that uses a path or command no earlier stage
  used.
- C5 verification: the verifier's verdicts and the skipped checks.
- C6 robustness: model errors, retries, give-ups, an end with an error; tool
  calls by non-zero exit code, tool error results, and deadline aborts (a
  model call cut at a stage's deadline); throttles and their waits. A wait
  during which serve.py stopped a test run's clock (PAUSE_MAX_SEC) is left out
  of every time above.
- C8 cost: tokens, prompt growth per model call in each stage, and an estimate
  at the given prices (cached prompt tokens at --price-cached, which defaults
  to --price-in).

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

# Writes (AF-PLE-C01 K2). Shell text is read without quoted strings and
# without embedded Python, so "2>/dev/null", a quoted ">" or a comparison in
# Python is not a redirection; Python is read for its own file writes. A
# command clipped in the trace is read as far as it goes.
HEREDOC = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?([^\n]*)\n(.*?)(?:\n\s*\1\b|\Z)", re.S)
PY_INLINE = re.compile(r"python3?\s+-c\s+(['\"])(.*?)(?:(?<!\\)\1|\Z)", re.S)
QUOTED = re.compile(r"'[^']*'|\"(?:\\.|[^\"\\])*\"")
SH_WRITE = re.compile(
    r"(?<![\d&<>])>>?\s*(?!&|/dev/null)[^\s;&|)]"
    r"|\b(?:cp|mv|tee|touch|install|rsync|unzip)\s|\bzip\s+-|\btar\s+-?\w*[cx]"
    r"|\bsed\s+-i|\b(?:pandoc|curl|wget|gcc)\b[^\n]*\s-o\s|--convert-to\b"
)
PY_WRITE = re.compile(
    r"open\([^)\n]*['\"](?:[wax]b?\+?|[rwa]\+b?)['\"]|mode\s*=\s*['\"][wax+]"
    r"|\.(?:save|savefig|to_csv|to_excel|to_json|to_parquet|to_html|write_text|write_bytes"
    r"|writestr|write_pdf)\(|ZipFile\([^)\n]*['\"][wax]['\"]|shutil\.(?:copy\w*|move)\("
    r"|os\.(?:rename|replace)\("
)
# Re-orientation (K3): paths a command uses, and commands that only look
PATH = re.compile(
    r"(?:/[\w.@+-]+){2,}/?|\b[\w.-]+/[\w./-]*\.\w{1,5}\b"
    r"|\b[\w-]+\.(?:pdf|docx?|xlsx?|csv|json|md|txt|zip|dxf|dwg|ifc|ya?ml|xml|html?|png|jpe?g|py)\b"
)
LOOK = re.compile(
    r"^\s*(?:cd\s+\S+\s*(?:&&|;)\s*)?(?:ls|find|pwd|tree|cat|head|tail|wc|file|stat|grep|du|which"
    r"|pip3?\s+(?:list|show)|python3?\s+-c\s+['\"]\s*import\b)"
)
EXIT = re.compile(r"exit code (-?\d+)")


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


def command_of(e):
  """The tool call's command, or its path, as far as the trace keeps it."""
  args = e.get("args") or ""
  try:
    value = json.loads(args)
  except ValueError:  # clipped: read the JSON text as far as it goes
    return args.replace("\\n", "\n").replace('\\"', '"')
  if isinstance(value, dict):
    return str(value.get("command") or value.get("path") or args)
  return str(value)


def writes(e):
  """Whether a tool call writes a file (K2)."""
  if e.get("name") == "write_file":
    return True
  if e.get("name") != "bash":
    return False
  command = command_of(e)
  python = [m.group(2) for m in PY_INLINE.finditer(command)]
  shell = PY_INLINE.sub(" ", command)

  def body(m):
    line = shell[shell.rfind("\n", 0, m.start()) + 1:m.start()]
    if "python" in line:
      python.append(m.group(3))
    return " " + m.group(2) + "\n"

  shell = QUOTED.sub(" ", HEREDOC.sub(body, shell))
  return bool(SH_WRITE.search(shell)) or any(PY_WRITE.search(p) for p in python)


def stage_label(e):
  return e.get("seat", "-") + ("" if e.get("round") is None else f" {e['round']}")


def reorientation(events, active):
  """Seconds each stage after the first spends repeating earlier stages (K3).

  A tool call repeats when it writes nothing and runs a command an earlier
  stage ran, uses only paths earlier stages used, or only looks around (ls,
  find, cat, an import probe, ...). Each repeat counts the time since the
  event before it, so the model's turn that chose it is included.
  """
  result, seen_commands, seen_paths = {}, set(), set()
  label, previous = None, None
  commands, paths = set(), set()
  for e in events:
    if e["ev"] == "stage":
      seen_commands |= commands
      seen_paths |= paths
      commands, paths = set(), set()
      label, previous = stage_label(e), e["t"]
      continue
    if label is None:
      continue
    if e["ev"] == "tool" and (seen_commands or seen_paths):
      command = " ".join(command_of(e).split())
      used = set(PATH.findall(command))
      if not writes(e) and (
          command in seen_commands
          or (used and used <= seen_paths)
          or (not used and LOOK.match(command))):
        result[label] = round(
            result.get(label, 0) + active(e["t"]) - active(previous), 1)
      commands.add(command)
      paths |= used
    elif e["ev"] == "tool":
      command = " ".join(command_of(e).split())
      commands.add(command)
      paths |= set(PATH.findall(command))
    if e["ev"] == "tool":
      previous = e["t"]
  return result


def prompt_growth(events):
  """Prompt tokens added per model call in each stage: the least-squares slope (K6)."""
  growth, label, tokens = {}, None, []

  def close():
    n = len(tokens)
    if label is None or n < 2:
      return
    mean_x, mean_y = (n - 1) / 2, sum(tokens) / n
    growth[label] = round(
        sum((x - mean_x) * (y - mean_y) for x, y in enumerate(tokens))
        / sum((x - mean_x) ** 2 for x in range(n)))

  for e in events:
    if e["ev"] == "stage":
      close()
      label, tokens = stage_label(e), []
    elif e["ev"] == "call" and e.get("prompt_tokens") is not None and not any(e.get(k) for k in ("wrap_up", "notes", "writer", "reviewer")):
      tokens.append(e["prompt_tokens"])  # these add a request of their own
  close()
  return growth


def deliverable_state(run_dir, task, deliverables, events=()):
  """The state of each deliverable at the end of the run (K7).

  From the harness's last deliverables check when the trace has one; else
  from the exported artifacts, which hold only what the run wrote.
  """
  listed = {}
  checks = [e for e in events if e["ev"] == "deliverables"]
  if checks:
    listed = {p.rstrip("/"): s for s, p, _ in checks[-1].get("items", [])}
  base = run_dir / "artifacts" / task / "files"
  state = {}
  for path in deliverables:
    key = path.rstrip("/")
    hit = next((s for p, s in listed.items()
                if p == key or key.endswith("/" + p.lstrip("./"))), None)
    if hit is not None:
      state[path] = hit
      continue
    target = base / path.lstrip("/")
    if path.endswith("/"):
      files = [f for f in target.rglob("*") if f.is_file()] if target.is_dir() else []
      written = any(f.stat().st_size > 0 for f in files)
    else:
      written = target.is_file() and target.stat().st_size > 0
    state[path] = "present" if written else "not written (export)"
  return state


def measure(events, task=None, run_dir=None, deliverables=None, scores=None,
            price_in=0.0, price_out=0.0, price_cached=None, workdir=None):
  """Computes the path metrics of one task run."""
  start, end = events[0], next((e for e in events if e["ev"] == "end"), None)
  workdir = (start.get("workdir") or workdir or "").rstrip("/")  # where bash starts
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

  first_write = active(next((e["t"] for e in tools if writes(e)), None))
  first_deliverable = None
  if deliverables:
    # a folder deliverable, or the folder of a file deliverable (a shell often
    # changes into the folder and names the file alone)
    roots = [d.rstrip("/") if d.endswith("/") else d.rsplit("/", 1)[0] for d in deliverables]
    # relative writes land in the working folder, which may lie in a root
    home = bool(workdir) and any((workdir + "/").startswith(r + "/") for r in roots)

    def into_deliverable(e):
      if e.get("name") == "write_file":
        try:
          path = str(json.loads(e.get("args") or "").get("path", ""))
        except (ValueError, AttributeError):
          path = e.get("args") or ""
        if workdir and not path.startswith("/"):
          path = f"{workdir}/{path}"
        return any(path.startswith(r + "/") or path == r for r in roots)
      command = command_of(e)
      return writes(e) and (
          any(r in command for r in roots) or (home and not re.search(r"\bcd\s+/", command)))

    first_deliverable = active(next((e["t"] for e in tools if into_deliverable(e)), None))
  # the harness's own record of when each deliverable first existed and opened,
  # and who made it, replaces the guess from command text when present
  seen = [e for e in events if e["ev"] == "deliverable_seen"]
  if seen:
    first_deliverable = active(min(e["t"] for e in seen))
  first_model = active(min((e["t"] for e in seen if e.get("by") == "model"), default=None))

  by_seat = collections.defaultdict(float)
  for e in calls + tools:
    by_seat[e["seat"]] += e.get("dur_s") or 0

  exits, tool_errors = collections.Counter(), 0
  for e in tools:
    result = str(e.get("result") or "")
    code = EXIT.match(result)
    if code and code.group(1) != "0":
      exits[code.group(1)] += 1
    elif result.startswith("error:"):
      tool_errors += 1

  prompt = sum(e.get("prompt_tokens") or 0 for e in calls)
  completion = sum(e.get("completion_tokens") or 0 for e in calls)
  cached = sum(e.get("cached_tokens") or 0 for e in calls)
  errors = [e for e in events if e["ev"] == "error"]
  checks = sorted(
      [{"round": e.get("round"), "passed": e.get("passed")}
       for e in events if e["ev"] == "verdict"]
      + [{"round": e.get("round"), "skipped": True, "left_s": round(e.get("left_s") or 0)}
         for e in events if e["ev"] == "skip_check"],
      key=lambda v: v["round"] or 0)
  reorient = reorientation(events, active)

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
      "C4_first_model_deliverable_share": (
          round(first_model / budget, 3) if budget and first_model is not None else None),
      "C4_repeated_tool_share": round(repeats / len(tools), 3) if tools else None,
      "C4_reorientation_s": reorient,
      "C5_verdicts": checks,
      "C6_errors": collections.Counter(str(e.get("status")) for e in errors),
      "C6_retries": sum(e["ev"] == "retry" for e in events),
      "C6_gave_up": sum(e["ev"] == "gave_up" for e in events),
      "C6_tool_exits": dict(exits),
      "C6_tool_errors": tool_errors,
      "C6_deadline_aborts": sum(e["ev"] == "timeout" for e in events),
      "C6_throttles": collections.Counter(str(e.get("status")) for e in throttles),
      "C6_throttle_wait_s": sum(e.get("wait_s") or 0 for e in throttles),
      "C6_paused_s": sum(w for _, w in pauses),
      "context_events": collections.Counter(
          e["ev"] for e in events if e["ev"] in ("fold", "shorten", "nudge", "timeout", "wrap_up")),
      "C8_prompt_tokens": prompt,
      "C8_completion_tokens": completion,
      "C8_cached_tokens": cached,
      "C8_prompt_growth_per_call": prompt_growth(events),
      "C8_cost_estimate_usd": round(
          ((prompt - cached) * price_in + cached * (price_in if price_cached is None else price_cached)
           + completion * price_out) / 1e6, 4),
  }
  if run_dir is not None and task and deliverables is not None:
    state = deliverable_state(run_dir, task, deliverables, events)
    result["C3_deliverables"] = state
    result["C3_all_present"] = bool(state) and all(v == "present" for v in state.values())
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
  ap.add_argument("--workdir", help="where bash starts, for traces that do not record it")
  a = ap.parse_args(argv)

  dev = {}
  if a.dev_set:
    import yaml  # only needed for deliverables
    dev = {t["id"]: t["deliverables"] for t in yaml.safe_load(a.dev_set.read_text())["tasks"]}

  results = []
  if a.source.is_file():
    for events in segments(a.source.read_text(encoding="utf-8").splitlines()):
      results.append(measure(events, price_in=a.price_in, price_out=a.price_out,
                             price_cached=a.price_cached, workdir=a.workdir))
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
                                 a.price_in, a.price_out, a.price_cached, a.workdir))

  if a.json:
    a.json.write_text(json.dumps(results, indent=2, default=str))
  print("| task | C1 complete | harness s | calls | tools | planner share | first write | "
        "first deliverable | repeats | re-orientation s | checks | model errors | tool exits, "
        "errors, deadline aborts | throttles (paused s) | prompt growth a call | tokens in/out |"
        " est. US$ | C3 | score |")
  print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
  for r in results:
    checks = " ".join(
        f"skip({v['left_s']} s)" if v.get("skipped") else ("P" if v["passed"] else "G")
        for v in r["C5_verdicts"]) or "-"
    reorient = ", ".join(f"{k} {v}" for k, v in r["C4_reorientation_s"].items()) or "-"
    growth = ", ".join(f"{k} {v:+}" for k, v in r["C8_prompt_growth_per_call"].items()) or "-"
    c3 = r.get("C3_deliverables")
    c3 = "; ".join(f"{p}: {s}" for p, s in c3.items()) if c3 else "-"
    print(f"| {r['task'] or '-'} | {r['C1_complete']} | {r['harness_s']} | {r['calls']} | {r['tools']} |"
          f" {r['C4_planner_share']} | {r['C4_first_write_share']} | {r['C4_first_deliverable_share']} |"
          f" {r['C4_repeated_tool_share']} | {reorient} | {checks} | {dict(r['C6_errors']) or '-'} |"
          f" {r['C6_tool_exits'] or '-'}, {r['C6_tool_errors']}, {r['C6_deadline_aborts']} |"
          f" {sum(r['C6_throttles'].values())} ({r['C6_paused_s']}) | {growth} |"
          f" {r['C8_prompt_tokens']}/{r['C8_completion_tokens']} | {r['C8_cost_estimate_usd']} |"
          f" {c3} | {r.get('score', '-')} |")
  return 0 if results and all(r["C1_complete"] for r in results) else 1


if __name__ == "__main__":
  sys.exit(main())
