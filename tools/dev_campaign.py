# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Which tasks of a dev campaign are measured, and which runs belong together.

Each run is kept as the workflow exports it, in a folder of its own: results.json
and export.json of eval/run.py with the ledger or the account of its proxy. This
starts no run, calls no model and changes no result. A rehearsal is listed apart
and never counted, a task with two runs is named and not decided here, and a run
without a result is not a score of zero. The kit puts the files of the entry
together: python -m kit artifacts <entry> --from <run>.

  python3 tools/dev_campaign.py keep <exported folder> runs
  python3 tools/dev_campaign.py report runs --dev-set ple/eval/dev_set.yaml
  python3 tools/dev_campaign.py next runs --dev-set ple/eval/dev_set.yaml

On GitHub the account goes from job to job as an artifact. `account` reads the
repository's list of artifacts, one JSON object a line, and prints the id of the
one to go on with, or nothing for a campaign that has not begun. Only artifacts
of the repository's own branches count: a fork's run could name its own the same.

  python3 tools/dev_campaign.py account artifacts.jsonl --campaign X
"""

import argparse
import glob
import json
import os
import re
import shutil
import sys
from typing import Any, NamedTuple

from dev_budget import NUSD, SCHEMES, Price, Refused, check_plan, cost

NOT_EVALUATED = "NOT EVALUATED"
# The prices at which the competition compares costs, whatever a run was billed:
# discussion 761530, read 22 Dec 2026.
LOCKED = {"gemini-3.8-flash": Price("locked", "gemini-3.8-flash", 1_500, 150, 7_500, "", "")}


class Run(NamedTuple):
  name: str  # its folder
  task: str
  campaign: str
  mode: str  # live, mock, or "" when nothing says so
  score: float | None  # None without a measurement
  alike: dict[str, Any]  # what has to be the same in one set of results
  used: dict[str, Any] = {}  # what the account says it took


def load(path: str) -> Any:
  try:
    with open(path, encoding="utf-8") as f:
      return json.load(f)
  except (OSError, ValueError):
    return None


def one(folder: str, name: str) -> str:
  """The file of that name in an exported run, at most two folders down."""
  found = sorted(p for depth in ("", "*", "*/*") for p in glob.glob(os.path.join(glob.escape(folder), depth, name)))
  if len(found) > 1:
    raise Refused("two_results", f"{folder} holds {len(found)} files called {name}: keep each run in a folder of its own")
  return found[0] if found else ""


def origin(folder: str) -> tuple[str, str, list[str]]:
  """(campaign, mode, tasks) as the proxy's ledger or account has them. Tasks are
  those that were started: a run that was cut leaves no other sign."""
  if path := one(folder, "ledger.jsonl"):
    with open(path, encoding="utf-8", errors="replace") as f:
      first = f.readline()
    try:
      start = json.loads(first)
      return str(start["campaign"]), str(start.get("mode") or ""), [str(start["task"])]
    except (ValueError, KeyError, TypeError):
      raise Refused("bad_ledger", f"the ledger in {folder} has no beginning") from None
  if path := one(folder, "account.json"):
    try:
      saved = load(path)
      head = saved["tables"]["campaign"][0]
      # the account knows all tasks so far: which of them ran here, it says apart
      return str(head["id"]), "live" if head["live"] else "mock", [str(saved["task"])]
    except (KeyError, IndexError, TypeError):
      raise Refused("bad_ledger", f"the account in {folder} is damaged") from None
  return "", "", []


def used(folder: str, task: str) -> dict[str, Any]:
  """The tokens of a task's harness and what they cost, from the run's account:
  as billed, and at the competition's prices. The judge is no part of the entry,
  so it stands apart. Requests of unknown cost are counted, not guessed."""
  saved = load(one(folder, "account.json"))
  if not saved:
    return {}
  tables = saved["tables"]
  rows = [r for r in tables["request"] if r["task"] == task]
  usd = lambda role: round(sum(r["actual"] for r in rows if r["role"] == role and r["state"] == "settled") / NUSD, 6)
  known = [r for r in rows if r["role"] == "solver" and r["state"] == "settled"]
  tokens = {k: sum(r[k] or 0 for r in known) for k in ("prompt", "cached", "completion")}
  price = LOCKED.get(tables["campaign"][0]["model"])
  return {"requests": len(known), **tokens, "locked_usd": round(cost(tokens, price) / NUSD, 6) if price else NOT_EVALUATED,
          "billed_usd": usd("solver"), "judge_billed_usd": usd("judge"), "unknown_requests": sum(r["state"] in ("pending", "unknown") for r in rows)}


def read(folder: str) -> list[Run]:
  """The runs in a folder: one for each task it measured or started."""
  campaign, mode, started = origin(folder)
  results, export = load(one(folder, "results.json")), load(one(folder, "export.json")) or {}
  name, rows = os.path.basename(folder.rstrip("/")), (results or {}).get("tasks") or []
  harness = export.get("harness") or {}
  alike = {"campaign": campaign, "harness": harness.get("tree"), "model": (results or {}).get("model"), "dataset": (results or {}).get("tasks_revision"),
           "dev_set": export.get("dev_set"), "judge": (results or {}).get("judge_model")}
  runs = [Run(name, row["id"], campaign, mode, row.get("score") if row.get("measured") else None, alike, used(folder, row["id"])) for row in rows]
  return runs + [Run(name, task, campaign, mode, None, {}) for task in started if task not in [r.task for r in runs]]


def gather(folder: str) -> list[Run]:
  return [run for name in sorted(os.listdir(folder)) if os.path.isdir(path := os.path.join(folder, name)) for run in read(path)]


def keep(source: str, folder: str) -> str:
  """Copies an exported run into the campaign's folder, next to those that are
  there. Nothing is written over: a second run of a task gets a number."""
  runs = read(source)
  if not runs:
    raise Refused("no_run", f"{source} holds no result and no ledger")
  base = "_".join(re.sub(r"[^\w.-]", "-", part) for part in (runs[0].campaign or "run", runs[0].mode or "unknown", runs[0].task))
  for n in range(1, 1000):
    path = os.path.join(folder, base if n == 1 else f"{base}_{n}")
    if not os.path.exists(path):
      part = f"{path}.part"
      shutil.copytree(source, part)
      os.rename(part, path)  # a copy that was cut is no run
      return path
  raise Refused("no_run", f"{base} is there a thousand times")


def report(runs: list[Run], tasks: list[str]) -> dict[str, Any]:
  """What is there and what is not, task by task, in the order of the plan."""
  by_task: dict[str, list[Run]] = {task: [] for task in tasks}
  other = sorted({r.task for r in runs} - set(tasks))
  apart = [r for r in runs if r.mode != "live" and r.task in by_task]
  for r in runs:
    if r.mode == "live" and r.task in by_task:
      by_task[r.task].append(r)
  single = {task: rows[0] for task, rows in by_task.items() if len(rows) == 1 and rows[0].score is not None}
  sets: dict[str, dict[str, list[str]]] = {}
  for task, r in single.items():
    for field, value in r.alike.items():
      if field != "judge" or value:
        sets.setdefault(field, {}).setdefault(str(value), []).append(task)
  mixed = {field: values for field, values in sets.items() if len(values) > 1 or "None" in values}
  scores = [r.score for r in single.values()]
  costs = [r.used.get("locked_usd") for r in single.values()]
  whole = len(single) == len(tasks) and not mixed
  return {
      "measured": {task: {"score": r.score, "run": r.name, **({"used": r.used} if r.used else {})} for task, r in single.items()},
      "missing": [task for task, rows in by_task.items() if not rows],
      "no_result": {task: [r.name for r in rows if r.score is None] for task, rows in by_task.items() if any(r.score is None for r in rows)},
      "twice": {task: [r.name for r in rows] for task, rows in by_task.items() if len(rows) > 1},
      "mixed": mixed,
      "rehearsals": {task: [r.name for r in apart if r.task == task and r.mode == "mock"] for task in dict.fromkeys(r.task for r in apart if r.mode == "mock")},
      "unclear": [r.name for r in apart if r.mode != "mock"],
      "other_tasks": other,
      "mean_of_measured": round(sum(scores) / len(scores), 6) if scores else NOT_EVALUATED,
      "dev_score": round(sum(scores) / len(tasks), 6) if whole else NOT_EVALUATED,
      "mean_locked_usd": round(sum(costs) / len(costs), 6) if costs and all(isinstance(c, float) for c in costs) else NOT_EVALUATED,
  }


def next_task(state: dict[str, Any]) -> str:
  """The next task to run. Refused while something is open that a person has to
  look at first: what a run without a result used is not known."""
  for field, why in (("no_result", "was started and has no result"), ("twice", "has more than one run")):
    if state[field]:
      raise Refused(field, f"{next(iter(state[field]))} {why}: settle that first")
  if state["unclear"]:
    raise Refused("unclear", f"nothing says whether {state['unclear'][0]} was live")
  if state["mixed"]:
    raise Refused("mixed", f"the results do not belong together: more than one {next(iter(state['mixed']))}")
  if not state["missing"]:
    raise Refused("complete", "every task has its run")
  return state["missing"][0]


def account_to_use(artifacts: list[dict[str, Any]], campaign: str) -> int | None:
  """The artifact with the campaign's newest account; None before its first run.

  A run leaves claim-<campaign>-<task> before its first model call and
  account-<campaign>-<task> at its end. A claim without an account is a run that
  died or is still going: what it used is not known, so nothing else may start.
  Whether a task may start once more is for the account to say.
  """
  claims: dict[str, list[dict[str, Any]]] = {}
  accounts: dict[str, list[dict[str, Any]]] = {}
  for a in artifacts:
    kind, _, rest = a["name"].partition(f"-{campaign}-")
    if kind in ("claim", "account") and rest and a["own"]:
      (claims if kind == "claim" else accounts).setdefault(rest, []).append(a)
  for task in sorted(set(claims) | set(accounts)):
    if len(claims.get(task, [])) != len(accounts.get(task, [])):
      raise Refused("no_account", f"{task} was started {len(claims.get(task, []))} times and left {len(accounts.get(task, []))} accounts:"
                                  " settle by hand what was used before anything is sent")
  if not accounts:
    return None
  newest = max((a for rows in accounts.values() for a in rows), key=lambda a: (a["created_at"], a["id"]))
  if newest.get("expired"):
    raise Refused("no_account", "the newest account has expired: what was spent before is unknown")
  return newest["id"]


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  commands = parser.add_subparsers(dest="command", required=True)
  p = commands.add_parser("keep")
  p.add_argument("source")
  p.add_argument("runs")
  for name in ("report", "next"):
    p = commands.add_parser(name)
    p.add_argument("runs")
    p.add_argument("--dev-set", required=True)
    p.add_argument("--scheme", choices=SCHEMES, default="main", help="whose tasks belong to the campaign")
  p = commands.add_parser("account")
  p.add_argument("artifacts")
  p.add_argument("--campaign", required=True)
  args = parser.parse_args(argv)
  try:
    if args.command == "keep":
      print(keep(args.source, args.runs))
      return 0
    if args.command == "account":
      with open(args.artifacts, encoding="utf-8") as f:
        found = account_to_use([json.loads(line) for line in f if line.strip()], args.campaign)
      print("" if found is None else found)
      return 0
    with open(args.dev_set, encoding="utf-8") as f:
      state = report(gather(args.runs), list(check_plan(f.read(), scheme=SCHEMES[args.scheme])))
    if SCHEMES[args.scheme].tasks:
      state["dev_score"] = NOT_EVALUATED  # some of the tasks have a mean, and not the score of the set
    print(json.dumps(state, indent=2) if args.command == "report" else next_task(state))
  except (Refused, OSError, ValueError, KeyError) as exc:
    print(f"::error::{exc}", file=sys.stderr if args.command == "account" else sys.stdout, flush=True)
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
