#!/usr/bin/env python3
"""How a task's score grows with what its run spends: for dev runs, on the tasks
that a program grades.

  watch   stands beside a run, never in it. Whenever the deliverables in the task's
          container have changed and come to rest, it copies them out and writes down
          when. It asks no model and writes nothing into the container.
  grade   after the run. The kit grades the copies as it grades an entry's artifacts/
          (`eval/run.py --artifacts`), which asks no model either, and the campaign's
          account tells what had been spent by the time of each copy.

The numbers are for a plot of the score against the compute budget. Its last point is
the result that the kit gave the run itself ("own", at "end"): what a harness writes
in its last seconds may not have come to rest before it is gone.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import types
from typing import Any

EVERY = 4.0  # seconds between two looks, a quarter of it until the harness begins
MOST = 8  # copies to grade
MINUTES = 20.0  # for all of them
ROOM = 1 << 30  # bytes that the copies of a task may take


def kit(folder: str) -> types.SimpleNamespace:
  """The kit's own modules: a copy is to hold what the kit itself would take."""
  sys.path.insert(0, os.path.abspath(folder))
  from kit import artifacts, capture, export, stack  # pylint: disable=import-outside-toplevel,import-error
  return types.SimpleNamespace(artifacts=artifacts, capture=capture, export=export, stack=stack)


def the_task(k: Any, name: str) -> Any:
  return k.artifacts.load_dev_set(k.artifacts.DEV_SET_FILE)[name]


def write(path: pathlib.Path, value: Any) -> None:
  """Writes JSON aside and swaps it in: the watch may be stopped at any time."""
  part = path.with_name(path.name + ".part")
  part.write_text(json.dumps(value, indent=1), encoding="utf-8")
  os.replace(part, path)


# --- beside the run ---------------------------------------------------------------


def docker(*args: str, timeout: float = 60) -> str | None:
  """What a docker command prints, or None if it failed."""
  try:
    done = subprocess.run(["docker", *args], stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=timeout, check=False)
  except (OSError, subprocess.TimeoutExpired):
    return None
  return done.stdout if done.returncode == 0 else None


class Container:
  """The task's container, with the one call that the kit's listing makes."""

  def __init__(self, name: str):
    self.name = name

  async def exec(self, command: str, cwd: str, timeout_sec: float, user: str) -> Any:
    return types.SimpleNamespace(stdout=docker("exec", "-u", user, "-w", cwd, self.name, "sh", "-c", command, timeout=timeout_sec) or "")


class Watch:
  """The deliverables of one run. `look()` is called again and again, until it says that the run is over."""

  def __init__(self, k: Any, task: Any, out: pathlib.Path):
    self.k, self.task, self.out = k, task, out
    self.before: dict[str, Any] | None = None  # the listing from before the harness began
    self.begun = False
    self.seen: Any = None  # what the last look found
    self.kept: Any = ({}, [])  # what the last version holds
    self.last = 0.0  # when the last look was
    self.used = 0
    self.told = {"task": task.id, "grading": task.grading, "versions": []}

  def running(self, *filters: str) -> str | None:
    """The id of a container that runs, "" if there is none, None if Docker did not say."""
    said = docker("ps", "-q", *(x for f in filters for x in ("--filter", f)))
    return said if said is None else next(iter(said.split()), "")

  def listing(self, main: str) -> dict[str, Any] | None:
    try:
      return asyncio.run(self.k.capture.listing(Container(main), list(self.task.deliverables)))
    except (self.k.capture.CaptureError, ValueError, KeyError, TypeError):
      return None  # the container is busy, or going

  def look(self) -> bool:
    main = self.running(f"label={self.k.stack.RUN_LABEL}", "label=com.docker.compose.service=main")
    harness = self.running(f"label={self.k.stack.LABEL}", "name=plebench-serve-")
    if self.begun and harness == "":
      return False  # what changes from now on is the grader's work
    found, now = self.listing(main) if main and harness is not None else None, time.time()
    if found is None:
      return True
    if not harness:
      self.before = found
    else:
      self.told["baseline"] = self.before is not None  # without it, a file of the task's own counts as a version
      self.begun = True
      state = self.changes(found)
      if state == self.seen and state != self.kept and self.keep(main, *state):
        self.kept = state
      self.seen = state
    self.last = now
    return True

  def keep(self, main: str, changed: dict[str, Any], deleted: list[str]) -> bool:
    """Writes a version down, with a copy if a program grades the task. False if the files moved meanwhile."""
    n = len(self.told["versions"]) + 1
    size = sum(int(e[1]) for e in changed.values())
    copied = False
    if changed and self.task.grading == "checks" and self.used + size <= ROOM:
      copied = self.copy(main, self.out / str(n), changed, deleted)
      found = self.listing(main)
      if found is None or self.changes(found) != (changed, deleted):
        shutil.rmtree(self.out / str(n), ignore_errors=True)
        return False
      self.used += size
    self.told["versions"].append({"n": n, "at": round(self.changed_at(changed), 1), "bytes": size, "copied": copied,
                                  "files": {p: int(e[1]) for p, e in changed.items()}, "deleted": len(deleted)})
    write(self.out / "versions.json", self.told)
    print(f"version {n}: {len(changed)} files, {size} bytes, copied: {copied}", flush=True)
    return True

  def changes(self, found: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    return self.k.capture.compare(self.before, found, list(self.task.deliverables))[:2]

  def changed_at(self, changed: dict[str, Any]) -> float:
    """When the files got this way: by the kernel's clock where the listing has it, or else by the looks."""
    times = [e[4] / 1e9 for e in changed.values() if isinstance(e[4], int)]
    now = time.time()
    return min(max(times), now) if times and len(times) == len(changed) else self.last or now

  def copy(self, main: str, version: pathlib.Path, changed: dict[str, Any], deleted: list[str]) -> bool:
    """A copy as the kit's capture leaves one with a trial."""
    k, folder = self.k, version / self.k.capture.FOLDER
    shutil.rmtree(version, ignore_errors=True)
    skipped: list[dict[str, str]] = []
    wanted = k.capture.within_limits(dict(changed), skipped)
    files = {}
    for path, entry in wanted.items():
      target = folder / k.artifacts.FILES / path.lstrip("/")
      target.parent.mkdir(parents=True, exist_ok=True)
      if docker("cp", f"{main}:{path}", str(target)) is None or target.is_symlink() or not target.is_file() or target.stat().st_size != int(entry[1]):
        break
      files[path.lstrip("/")] = {"bytes": int(entry[1]), "mode": "644"}
    if len(files) < len(wanted):
      shutil.rmtree(version, ignore_errors=True)
      return False
    (folder / k.artifacts.FINAL_MESSAGE).write_text("", encoding="utf-8")
    write(folder / k.capture.INFO, {"files": files, "deleted": deleted, "skipped": skipped, "baseline": True, "note": None, "error": None})
    return True


def watch(args: argparse.Namespace) -> int:
  k = kit(args.kit)
  out = pathlib.Path(args.out)
  out.mkdir(parents=True, exist_ok=True)
  eye = Watch(k, the_task(k, args.task), out)
  write(out / "versions.json", eye.told)
  while eye.look():
    time.sleep(args.every if eye.begun else args.every / 4)
  eye.told["ended"] = round(time.time(), 1)
  write(out / "versions.json", eye.told)
  print(f"the run is over: {len(eye.told['versions'])} versions", flush=True)
  return 0


# --- after the run ----------------------------------------------------------------


def spent(tables: dict[str, Any], task: str, at: float | None = None) -> dict[str, Any]:
  """What the solver's calls had used of the task's money by a moment, or at the end. Amounts that nobody knows count in full."""
  rows = [r for r in tables["request"] if r["task"] == task and r["role"] == "solver"]
  at = max((r["closed"] or 0 for r in rows), default=0) if at is None else at
  done = [r for r in rows if r["closed"] is not None and r["closed"] <= at]
  limit = next(t["solver"] for t in tables["task"] if t["id"] == task)
  nano = sum(r["upper"] if r["actual"] is None else r["actual"] for r in done)
  return {"seconds": round(at - min((r["opened"] for r in rows), default=at), 1), "calls": len(done),
          "tokens": sum((r["prompt"] or 0) + (r["completion"] or 0) for r in done), "nano_usd": nano,
          "share": round(nano * tables["campaign"][0]["rate"] / 1e9 / limit, 3)}


def pick(versions: list[dict[str, Any]], most: int = MOST) -> list[dict[str, Any]]:
  """The first and the last version, and between them those that lie evenly over the money."""
  if len(versions) <= most:
    return list(versions)
  low, high = versions[0]["nano_usd"], versions[-1]["nano_usd"]
  chosen = {versions[0]["n"], versions[-1]["n"]}
  for i in range(1, most - 1):
    goal = low + (high - low) * i / (most - 1)
    chosen.add(min((v for v in versions if v["n"] not in chosen), key=lambda v: abs(v["nano_usd"] - goal))["n"])
  return [v for v in versions if v["n"] in chosen]


def result(folder: pathlib.Path, task: str) -> dict[str, Any]:
  """The kit's row for a task, or none if it did not come to one."""
  try:
    rows = json.loads((folder / "results.json").read_text(encoding="utf-8"))["tasks"]
  except (OSError, ValueError, KeyError):
    return {}
  return next((r for r in rows if r.get("id") == task), {})


def digest(folder: pathlib.Path) -> str:
  """The same for two folders if they hold the same files."""
  files = sorted(p for p in folder.rglob("*") if p.is_file())
  return json.dumps([[str(p.relative_to(folder)), hashlib.sha256(p.read_bytes()).hexdigest()] for p in files])


class Grader:
  """A copy of the entry whose artifacts/ holds one version after the other."""

  def __init__(self, k: Any, args: argparse.Namespace, work: pathlib.Path):
    self.k, self.args, self.work, self.entry = k, args, work, work / "entry"
    shutil.copytree(args.entry, self.entry, ignore=shutil.ignore_patterns(".git", "artifacts", "__pycache__"))
    self.dev_set = k.artifacts.dev_set_digest(k.artifacts.DEV_SET_FILE)
    self.harness = k.export.provenance(self.entry, "curve", "none")

  def grade(self, version: dict[str, Any], seconds: float) -> dict[str, Any]:
    n, task = version["n"], self.args.task
    trial = (pathlib.Path(self.args.out) / str(n)).resolve()
    row = {"task": task, "trial": str(trial), "measured": True, "reward": None, "ended": "", "run": "curve"}
    done, = self.k.export.export_run([row], self.entry / self.k.artifacts.ROOT, self.harness, self.dev_set)
    if done.entry is None:
      return {"status": f"no copy: {done.reason}"}
    out = self.work / f"graded-{n}"
    command = [sys.executable, "eval/run.py", "--artifacts", str(self.entry), "--tasks", task, "--trials", "1", "--attempts", "1", "--out", str(out)]
    with open(self.work / f"{n}.log", "w", encoding="utf-8") as log:
      try:
        subprocess.run(command, cwd=self.args.kit, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, timeout=seconds, check=False)
      except subprocess.TimeoutExpired:
        return {"status": "out of time"}
    row = result(out, task)
    if row.get("measured"):
      return {"score": row["score"]}
    print("\n".join((self.work / f"{n}.log").read_text(encoding="utf-8", errors="replace").splitlines()[-8:]), flush=True)
    return {"status": str(row.get("status") or "the kit gave no result")[:200]}


def grade(args: argparse.Namespace) -> int:
  k = kit(args.kit)
  task = the_task(k, args.task)
  if task.grading != "checks":
    print("nothing to do: a judge grades this task, and the judge is a model")
    return 0
  seen = json.loads((pathlib.Path(args.out) / "versions.json").read_text(encoding="utf-8"))
  with open(args.account, encoding="utf-8") as f:
    tables = json.load(f)["tables"]
  versions = [{"n": v["n"], "bytes": v["bytes"], "copied": v["copied"], **spent(tables, task.id, v["at"])} for v in seen["versions"]]
  runs = sorted(pathlib.Path(args.kit).glob("runs/*/results.json"), key=lambda p: p.stat().st_mtime)
  own = result(runs[-1].parent, task.id) if runs else {}
  files = lambda trial: digest(pathlib.Path(trial, k.capture.FOLDER, k.artifacts.FILES))
  last = bool(versions and versions[-1]["copied"] and own.get("trial")) and files(pathlib.Path(args.out, str(versions[-1]["n"]))) == files(runs[-1].parent / own["trial"])
  print("CURVE " + json.dumps({"task": task.id, "versions": len(versions), "watched_to_the_end": "ended" in seen, "baseline": seen.get("baseline"),
                               "own": own.get("score") if own.get("measured") else None, "last_is_delivered": last, "end": spent(tables, task.id)}), flush=True)
  chosen = pick(versions)
  end, longest = time.monotonic() + 60 * args.minutes, 0.0  # none is begun that would not end by then
  with tempfile.TemporaryDirectory(prefix="curve-", ignore_cleanup_errors=True) as work:
    grader, known = Grader(k, args, pathlib.Path(work)), {}
    # the last first: it says whether a copy is graded like the run itself
    for v in chosen[-1:] + chosen[:-1]:
      began, held = time.monotonic(), files(pathlib.Path(args.out, str(v["n"])))
      if not v["bytes"]:
        told = {"score": 0.0}  # nothing was there to grade
      elif not v["copied"]:
        told = {"status": "no copy"}
      elif held in known:
        told = known[held]
      elif began + longest > end:
        told = {"status": "no time left"}
      else:
        told = known[held] = grader.grade(v, max(60.0, end - began))
        longest = max(longest, time.monotonic() - began)
      print("CURVE " + json.dumps({"task": task.id, **{key: v[key] for key in v if key != "copied"}, **told}), flush=True)
  return 0


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  commands = parser.add_subparsers(dest="command", required=True)
  for name in ("watch", "grade"):
    p = commands.add_parser(name)
    p.add_argument("--kit", default=".", help="the kit's folder (default: this one)")
    p.add_argument("--task", required=True)
    p.add_argument("--out", required=True, help="the folder of the copies")
    if name == "watch":
      p.add_argument("--every", type=float, default=EVERY)
    else:
      p.add_argument("--entry", required=True)
      p.add_argument("--account", required=True, help="the account as dev_budget.py dumps it")
      p.add_argument("--minutes", type=float, default=MINUTES)
  args = parser.parse_args(argv)
  return watch(args) if args.command == "watch" else grade(args)


if __name__ == "__main__":
  sys.exit(main())
