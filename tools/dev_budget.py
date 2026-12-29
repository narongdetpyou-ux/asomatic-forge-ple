# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The money account of a dev campaign on a paid model: 29 tasks, one budget.

An amount is reserved before a request leaves, at the most the request can cost,
and settled once by its final usage. What is not known stays reserved in full. A
restart, a new run or a second grading finds the same account and gets no new
money. Integers only: nano-USD for prices, satang for the plan's limits.

The account holds roles, ids, token counts, states and amounts: no prompt,
answer, rubric or key. It bounds what is accepted under the prices and bounds it
was given. That is no proof of what the provider bills.

  python3 tools/dev_budget.py check --dev-set ple/eval/dev_set.yaml
  python3 tools/dev_budget.py open account.db --campaign X --dev-set ple/eval/dev_set.yaml --rate 40.00 --shared 150.00
  python3 tools/dev_budget.py open account.db --campaign Y --scheme second --dev-set ple/eval/dev_set.yaml --rate 40.00
  python3 tools/dev_budget.py report account.db
  python3 tools/dev_budget.py todo account.db --only "a b"     # as JSON: which of these tasks, or of all, have not run
  python3 tools/dev_budget.py close account.db --task a --graded yes       # once the processes of its run are gone
  python3 tools/dev_budget.py trouble account.db --task a      # fails when what comes next should wait for a person
  python3 tools/dev_budget.py dump account.db --task a > account.json      # and restore account.db --started "a" < account.json
  python3 tools/dev_budget.py replay serve.log --task a --dev-set ple/eval/dev_set.yaml   # a run that is over, on paper
"""

import argparse
import contextlib
import datetime
import hashlib
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
from typing import Any, Iterable, Iterator, NamedTuple

NUSD = 1_000_000_000
TOTAL = 160_000  # satang for the main campaign: 1,600 baht
SHARED = 15_000  # satang of them for runners and other shared costs, at least
RATE = 4_000  # satang set aside for a dollar, at least
TASK_CAP = 2_500_000_000  # nano-USD for one task, whatever its limit in satang
ROLES = ("solver", "judge")
TEMPLATE_TOKENS = 4_000  # for what the provider puts around messages and tools

# batch, task, how the kit grades it, and the limits in baht for the solver and
# the judge. The names serve the account only; the harness never sees this table.
PLAN = """
01 backfeed-energization-reply       rubric       42.00 8.00
01 cooling-water-flush-plan          checks       42.00 0.00
01 data-center-site-model            checks       42.00 0.00
02 data-hall-device-takeoff          checks       42.00 0.00
02 data-hall-mep-routing             checks       53.64 0.00
02 data-hall-mep-routing-offset      checks       55.77 0.00
03 division-26-specifications        checks       42.00 0.00
03 emergency-spillway-check          rubric       42.00 8.00
03 engineers-estimate-check          rubric       42.00 8.00
04 eor-review-corrections            checks-judge 62.80 8.00
04 fill-compaction-acceptance        rubric       42.00 8.00
04 fire-solve-convergence            rubric       42.00 8.00
05 fire-test-validation-memo         rubric       42.00 8.00
05 footing-settlement-verification   rubric       42.00 8.00
05 foundation-strategy               checks-judge 54.22 8.00
06 frame-extension-method            checks       42.00 0.00
06 heat-rejection-life-cycle-cost    checks       42.00 0.00
06 landscape-sheet-revision          rubric       45.47 8.00
07 les-mesh-resolution               rubric       42.00 8.00
07 lv-cable-sizing                   checks-judge 42.00 8.00
07 mv-conveyance-study               checks       42.00 0.00
08 permission-to-operate-memo        rubric       42.00 8.00
08 pre-application-capacity-response rubric       42.00 8.00
08 roof-deck-design                  checks       42.00 0.00
09 seismic-diaphragm-shear           checks       64.17 0.00
09 shoring-design-verification       rubric       42.00 8.00
09 solar-supplemental-review         rubric       42.00 8.00
10 solar-witness-test-package        rubric       42.00 8.00
10 wind-diaphragm-shear              checks       42.00 0.00
"""


class Refused(Exception):
  """Nothing may be sent. `code` says why in one word."""

  def __init__(self, code: str, message: str):
    super().__init__(message)
    self.code = code


class Task(NamedTuple):
  batch: str
  grading: str
  solver: int  # satang
  judge: int


class Scheme(NamedTuple):
  """What a campaign runs on and what it may spend."""
  model: str  # the solver's
  judge: str
  total: int  # satang for everything
  shared: int  # of them for runners and other shared costs, at least
  percent: int  # of the plan's limits, for the solver
  judged: int | None  # satang for a judge, where the plan has one; None for the plan's own
  checks_first: bool  # whether the tasks that a program grades go before those with a judge
  tasks: tuple[str, ...] = ()  # its tasks in their order; none for all of the plan's


# The second campaign asks how much of the result is the model's: the same tasks,
# harness and judge with a smaller model. By the tokens of the main campaign's first
# tasks it costs 35% of what they cost, so with 35% of a limit it can take as many.
# Its pool covers the judge's requests at December's price, not at the next year's.
#
# `again` asks what a new version of the harness changes: the main campaign's model,
# judge and limits on 12 of the 24 tasks that it ran on one version. They were
# fixed before the new version ran, and not by their scores: the eight that a
# program grades, and every third of the plan's tasks with a rubric.
#
# `last` has four of the five tasks that only the first live version has run. One
# of them left no file then, and the kit refuses it. 97% of the limits are what the
# money that is left can cover.
#
# `check` runs no dev task but the kit's full check, with the model that is to run in
# the second stage, on what was left after the others.
OWN = {"kit-check": Task("00", "checks", 3_000, 0)}  # what is not on the kit's list of tasks
SCHEMES = {
    "main": Scheme("gemini-3.8-flash", "gemini-3.8-flash", TOTAL, SHARED, 100, None, False),
    "again": Scheme("gemini-3.8-flash", "gemini-3.8-flash", 58_400, 0, 100, None, False, (
        "roof-deck-design", "data-hall-mep-routing-offset", "division-26-specifications", "frame-extension-method", "heat-rejection-life-cycle-cost",
        "mv-conveyance-study", "seismic-diaphragm-shear", "wind-diaphragm-shear",
        "engineers-estimate-check", "fire-test-validation-memo", "les-mesh-resolution", "shoring-design-verification")),
    "last": Scheme("gemini-3.8-flash", "gemini-3.8-flash", 17_425, 0, 97, None, False, (
        "data-hall-mep-routing", "cooling-water-flush-plan", "data-center-site-model", "data-hall-device-takeoff")),
    "second": Scheme("gemini-3.1-flash-lite", "gemini-3.8-flash", 52_800, 0, 35, 300, True),
    "check": Scheme("gemini-4-neon", "gemini-3.8-flash", 3_000, 0, 100, None, False, ("kit-check",)),
}


class Price(NamedTuple):
  """Nano-USD per token. `since` and `until` are moments in UTC."""
  provider: str
  model: str
  prompt: int
  cached: int
  output: int  # thinking included
  since: str
  until: str


# https://aistudio.google.com/docs/pricing, read 20, 23 and 29 Dec 2026. The time zone
# of the changes in January is not stated: the higher price counts as soon as it is
# that day anywhere. From 12 January on Gemini 4 takes a price for writing to its cache.
PRICES = (
    Price("aistudio", "gemini-3.8-flash", 750, 75, 3_750, "2026-12-01T00:00:00+00:00", "2026-12-31T10:00:00+00:00"),
    Price("aistudio", "gemini-3.8-flash", 1_500, 150, 7_500, "2026-12-31T10:00:00+00:00", "2027-03-01T00:00:00+00:00"),
    Price("aistudio", "gemini-3.1-flash-lite", 250, 25, 1_500, "2026-12-01T00:00:00+00:00", "2027-03-01T00:00:00+00:00"),
    Price("aistudio", "gemini-4-neon", 3_000, 150, 15_000, "2026-12-01T00:00:00+00:00", "2027-01-11T10:00:00+00:00"),
)


def baht(text: str) -> int:
  """"42.00" in satang; Refused for anything else."""
  if not re.fullmatch(r"\d{1,6}\.\d\d", text):
    raise Refused("bad_amount", f"{text!r} is no amount such as 40.00")
  return int(text.replace(".", ""))


def plan(scheme: Scheme = SCHEMES["main"]) -> dict[str, Task]:
  """The tasks in their order, with their limits: the plan's, or a scheme's share of them."""
  tasks: dict[str, Task] = {}
  for line in PLAN.split("\n"):
    if line.strip():
      batch, task, grading, solver, judge = line.split()
      if task in tasks:
        raise Refused("bad_plan", f"{task} is in the plan twice")
      own = baht(judge)
      tasks[task] = Task(batch, grading, baht(solver) * scheme.percent // 100, own if scheme.judged is None or not own else scheme.judged)
  if scheme.tasks:
    return {task: tasks[task] if task in tasks else OWN[task] for task in scheme.tasks}
  return dict(sorted(tasks.items(), key=lambda t: t[1].grading != "checks")) if scheme.checks_first else tasks


def ceil_div(a: int, b: int) -> int:
  if a < 0 or b <= 0:
    raise ValueError("amounts are not negative")
  return (a + b - 1) // b


def satang(nusd: int, rate: int) -> int:
  return ceil_div(nusd * rate, NUSD)


def price_at(provider: str, model: str, when: float) -> Price:
  """The one price that holds at a time. Without one nothing is sent."""
  moment = datetime.datetime.fromtimestamp(when, datetime.timezone.utc)
  found = [p for p in PRICES if (p.provider, p.model) == (provider, model)
           and datetime.datetime.fromisoformat(p.since) <= moment < datetime.datetime.fromisoformat(p.until)]
  if len(found) != 1:
    raise Refused("no_price", f"no confirmed price of {model} at {provider} for {moment:%Y-%m-%d}")
  return found[0]


def cost(usage: dict[str, int], price: Price) -> int:
  """What a complete usage costs. Thinking is part of the completion: it is not
  added again, and a missing cache count is no discount."""
  p, o, c = usage["prompt"], usage["completion"], usage.get("cached") or 0
  if any(type(x) is not int or x < 0 for x in (p, o, c)) or c > p:
    raise Refused("bad_usage", "the token counts contradict each other")
  return (p - c) * price.prompt + c * price.cached + o * price.output


def check_plan(dev_set: str, rate: int = RATE, shared: int = 0, scheme: Scheme = SCHEMES["main"]) -> dict[str, Task]:
  """The scheme's tasks, once the kit's list has the plan's tasks with the same grading and
  the sums hold. Reads `grading`: `final_message` says nothing of a judge."""
  official: dict[str, str | None] = {}
  task = None
  for line in dev_set.splitlines():
    if m := re.match(r"\s*- id:\s*[\"']?([\w.-]+)[\"']?\s*(?:#.*)?$", line):
      task = m[1]
      if task in official:
        raise Refused("bad_tasks", f"{task} is in the kit's list twice")
      official[task] = None
    elif task and (m := re.match(r"\s+grading:\s*[\"']?([\w-]+)", line)):
      official[task] = m[1]
  every, tasks = plan(), plan(scheme)
  if set(official) != set(every):
    raise Refused("bad_tasks", "the kit's list has other tasks: " + ", ".join(sorted(set(official) ^ set(every))))
  for name, t in tasks.items():
    if name in OWN:
      continue
    if official[name] not in ("checks", "rubric", "checks-judge") or (official[name] == "checks") != (t.grading == "checks"):
      raise Refused("bad_tasks", f"{name} is graded as {official[name]}, and the plan says {t.grading}")
    if (t.judge == 0) != (t.grading == "checks"):
      raise Refused("bad_plan", f"{name} has a wrong amount for its judge")
  if pool(sum(t.solver + t.judge for t in tasks.values()), max(scheme.shared, shared), scheme.total) < 0:
    raise Refused("no_pool", "the shared costs leave less than the tasks were given: assign the money again first")
  if rate < 1:
    raise Refused("bad_rate", "there is no exchange rate")
  return tasks


def pool(assigned: int, shared: int, total: int = TOTAL) -> int:
  """What is given to no task yet, in satang."""
  return total - shared - assigned


SCHEMA = """
create table campaign (id text primary key, provider text not null, model text not null, live integer not null, rate integer not null,
  shared integer not null, seq integer not null, stopped text, why text, total integer not null default 160000, judge text);
create table task (id text primary key, grading text not null, solver integer not null, judge integer not null, phase text not null,
  graded integer);
create table request (id text primary key, task text not null references task, role text not null, state text not null, upper integer not null,
  actual integer, prompt integer, cached integer, completion integer, note text, opened real not null, closed real);
create table move (request text primary key references request, task text not null references task, satang integer not null);
create table refusal (task text not null, role text not null, code text not null, n integer not null, primary key (task, role, code));
"""
TABLES = ("campaign", "task", "request", "move", "refusal")


class Account:
  """One campaign in one SQLite file. Each change is one transaction on disk
  before anything is sent; no lock is held while a request is out."""

  def __init__(self, path: str, clock=time.time):
    if not os.path.exists(path):
      raise Refused("no_account", "the account is missing: what was spent before is unknown, so nothing is sent")
    self.path, self.clock = path, clock
    with self.change(quiet=True) as db:
      self.campaign = db.execute("select id from campaign").fetchone()["id"]

  @classmethod
  def create(cls, path: str, campaign: str, provider: str, model: str, tasks: dict[str, Task], rate: int = RATE, shared: int = SHARED,
             live: bool = False, clock=time.time, judge: str = "", total: int = TOTAL) -> "Account":
    """A new account. `judge` when another model than the solver's grades."""
    if os.path.exists(path):
      raise Refused("account_exists", "there is an account already: a new one would forget what it holds")
    if not re.fullmatch(r"[\w.-]{1,60}", campaign):
      raise Refused("bad_campaign", "a campaign needs a plain name")
    for name in (model, judge or model):
      price_at(provider, name, clock())
    db = sqlite3.connect(path)
    with contextlib.closing(db), db:
      db.executescript(SCHEMA)
      db.execute("insert into campaign values (?,?,?,?,?,?,0,null,null,?,?)",
                 (campaign, provider, model, int(live), max(RATE, rate), shared, total, judge or None))
      db.executemany("insert into task values (?,?,?,?,'new',null)", [(k, t.grading, t.solver, t.judge) for k, t in tasks.items()])
    return cls(path, clock)

  @contextlib.contextmanager
  def change(self, quiet: bool = False) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(self.path, timeout=30, isolation_level=None)
    db.row_factory = sqlite3.Row
    try:
      db.execute("pragma synchronous=full")
      db.execute("begin immediate")
      try:
        yield db
        if not quiet:
          db.execute("update campaign set seq = seq + 1")
        db.execute("commit")
      except Refused:
        db.execute("commit")  # a stop that was put down stays
        raise
      except BaseException:
        db.execute("rollback")
        raise
    except sqlite3.DatabaseError as exc:
      raise Refused("no_account", f"the account cannot be used ({type(exc).__name__}): settle it by hand before anything is sent") from None
    finally:
      db.close()

  # amounts

  @staticmethod
  def held(db: sqlite3.Connection, task: str, role: str = "", states: str = "'pending','unknown','settled'") -> int:
    """Nano-USD a task is or may be charged: the real amount once it is known."""
    return db.execute(f"select coalesce(sum(coalesce(actual, upper)), 0) from request where task = ? and state in ({states})"
                      + (" and role = ?" if role else ""), (task, role) if role else (task,)).fetchone()[0]

  @staticmethod
  def moved(db: sqlite3.Connection, task: str = "") -> int:
    return db.execute("select coalesce(sum(satang), 0) from move" + (" where task = ?" if task else ""), (task,) if task else ()).fetchone()[0]

  def left(self, db: sqlite3.Connection) -> int:
    """The pool, after what was moved out of it."""
    given, head = db.execute("select sum(solver + judge) from task").fetchone()[0], self.head(db)
    return pool(given + self.moved(db), head["shared"], head["total"])

  @staticmethod
  def head(db: sqlite3.Connection) -> sqlite3.Row:
    return db.execute("select * from campaign").fetchone()

  @staticmethod
  def price(head: sqlite3.Row, role: str, when: float) -> Price:
    return price_at(head["provider"], head["judge"] or head["model"] if role == "judge" else head["model"], when)

  def models(self) -> dict[str, str]:
    """Which model answers which role."""
    with self.change(quiet=True) as db:
      head = self.head(db)
      return {"solver": head["model"], "judge": head["judge"] or head["model"]}

  def stop(self, db: sqlite3.Connection, code: str, why: str) -> None:
    db.execute("update campaign set stopped = coalesce(stopped, ?), why = coalesce(why, ?)", (code, why))

  def task(self, db: sqlite3.Connection, task: str) -> sqlite3.Row:
    row = db.execute("select * from task where id = ?", (task,)).fetchone()
    if row is None:
      raise Refused("unknown_task", f"{task} is no task of this campaign")
    return row

  # a task's phases, which only the runner changes

  def begin(self, task: str, again: bool = False) -> None:
    """Opens a task for its solver. `again` goes on after a crash, with the same
    money: requests that were out are kept in full."""
    with self.change() as db:
      head, phase = self.head(db), self.task(db, task)["phase"]
      if head["stopped"]:
        raise Refused(head["stopped"], head["why"])
      if phase != "new" and not (again and phase == "solver"):
        raise Refused("started_before", f"{task} was started before (phase {phase}): it gets no second budget")
      others = db.execute("select id from task where phase in ('solver', 'judge') and id != ?", (task,)).fetchall()
      if others:
        raise Refused("one_at_a_time", f"{others[0]['id']} is still open")
      self.lose(db, task, "the process ended before its outcome was known")
      db.execute("update task set phase = 'solver' where id = ?", (task,))

  def end_solver(self, task: str, cut: bool = False) -> None:
    """The solver is done: the judge's requests may come, where the task has one.
    `cut` when nobody waits for the solver's last requests any more: they are
    kept in full until their outcome is known."""
    with self.change() as db:
      row = self.task(db, task)
      if row["phase"] != "solver":
        raise Refused("wrong_phase", f"{task} is in phase {row['phase']}")
      if cut:
        self.lose(db, task, "still out when the solver had ended")
      elif db.execute("select 1 from request where task = ? and state = 'pending'", (task,)).fetchone():
        raise Refused("requests_out", "a request of the solver is still out")
      db.execute("update task set phase = ? where id = ?", ("closed" if row["grading"] == "checks" else "judge", task))

  def end(self, task: str, cut: bool = False) -> None:
    """No more requests for this task. `cut` when the way out is gone: requests
    that are still out are kept in full. A task that has sent nothing cost nothing
    and may start again."""
    with self.change() as db:
      phase = self.task(db, task)["phase"]
      if phase == "new":
        raise Refused("wrong_phase", f"{task} was never started")
      if cut:
        self.lose(db, task, "cut at the end of the task")
      elif db.execute("select 1 from request where task = ? and state = 'pending'", (task,)).fetchone():
        raise Refused("requests_out", "a request is still out")
      sent = db.execute("select 1 from request where task = ? and state != 'not_sent'", (task,)).fetchone()
      self.give_back(db, task)
      db.execute("update task set phase = ? where id = ?", ("closed" if sent else "new", task))

  def give_back(self, db: sqlite3.Connection, task: str) -> None:
    """The pool gets back what it had set aside for the judge's requests and they
    did not cost. An amount that is not known counts in full."""
    row = self.task(db, task)
    needed = max(0, satang(self.held(db, task), self.head(db)["rate"]) - row["solver"] - row["judge"])
    for move in db.execute("select * from move where task = ? order by rowid desc", (task,)).fetchall():
      over = min(self.moved(db, task) - needed, move["satang"])
      if over > 0:
        db.execute("update move set satang = satang - ? where request = ?", (over, move["request"]))

  def grade(self, task: str, graded: bool) -> None:
    """Puts down whether a task that has ended was graded."""
    with self.change() as db:
      if (phase := self.task(db, task)["phase"]) != "closed":
        raise Refused("wrong_phase", f"{task} is in phase {phase}")
      db.execute("update task set graded = ? where id = ?", (int(graded), task))

  def trouble(self, task: str) -> str:
    """Why nothing should start by itself after this task, or "" when all is well."""
    with self.change(quiet=True) as db:
      head, row = self.head(db), self.task(db, task)
      if head["stopped"]:
        return f"the campaign has stopped ({head['stopped']}): {head['why']}"
      if db.execute("select 1 from refusal where task = ? and code = 'provider_stop'", (task,)).fetchone():
        return "the provider takes no more calls on this account"
      if not self.held(db, task, "solver", "'settled'"):
        return f"no call of the solver was answered for {task}"
      if satang(self.held(db, task, "solver", "'unknown'"), head["rate"]) * 2 > row["solver"]:
        return f"more than half of the solver's money for {task} went to calls whose outcome is not known"
      last = db.execute("select t.graded from task t where t.phase = 'closed' order by (select max(r.rowid) from request r where r.task = t.id) desc limit 2")
      if [bool(r["graded"]) for r in last.fetchall()] == [False, False]:
        return "two tasks in a row were not graded"
    return ""

  def todo(self, only: Iterable[str] = ()) -> list[str]:
    """The tasks that have not run, in the plan's order; `only` these when some are named."""
    only = set(only)
    with self.change(quiet=True) as db:
      head = self.head(db)
      if head["stopped"]:
        raise Refused(head["stopped"], head["why"])
      for task in sorted(only):
        self.task(db, task)
      left = [r["id"] for r in db.execute("select id from task where phase = 'new' order by rowid") if r["id"] in only or not only]
    if not left:
      raise Refused("complete", "every task that was asked for has run")
    return left

  def lose(self, db: sqlite3.Connection, task: str, note: str) -> None:
    db.execute("update request set state = 'unknown', closed = ?, note = ? where task = ? and state = 'pending'", (self.clock(), note, task))

  def phase(self, task: str) -> str:
    with self.change(quiet=True) as db:
      return self.task(db, task)["phase"]

  # requests

  def reserve(self, task: str, role: str, request: str, prompt: int, output: int) -> int:
    """Sets the most a request can cost aside, or raises Refused: "later" when the
    task's other requests hold money that may come back. `prompt` and `output`
    are upper bounds in tokens. Returns the amount in nano-USD."""
    with self.change() as db:
      try:
        upper = self.accept(db, task, role, request, prompt, output)
      except Refused as exc:
        if exc.code == "task_budget_exhausted" and self.held(db, task, states="'pending'"):
          raise Refused("later", "other requests of the task hold the money that this one needs") from None
        self.refuse(db, task, role, exc.code)
        raise
      db.execute("insert into request values (?,?,?,'pending',?,null,null,null,null,null,?,null)", (request, task, role, upper, self.clock()))
      return upper

  @staticmethod
  def refuse(db: sqlite3.Connection, task: str, role: str, code: str) -> None:
    db.execute("insert into refusal values (?,?,?,1) on conflict (task, role, code) do update set n = n + 1", (task, role, code))

  def halt(self, code: str, why: str) -> None:
    """Stops the whole campaign: something was charged that has no price here."""
    with self.change() as db:
      self.stop(db, code, why)

  def refused(self, task: str, role: str, code: str) -> None:
    """Counts a request that was turned away before it came to an amount."""
    with self.change() as db:
      self.refuse(db, task, role, code)

  def accept(self, db: sqlite3.Connection, task: str, role: str, request: str, prompt: int, output: int) -> int:
    head, row = self.head(db), self.task(db, task)
    if head["stopped"]:
      raise Refused(head["stopped"], head["why"])
    if db.execute("select 1 from request where id = ?", (request,)).fetchone():
      raise Refused("request_id_used", "a request id is used once")
    if role not in ROLES or type(prompt) is not int or type(output) is not int or prompt < 0 or output < 1:
      raise Refused("no_bound", "the most this request can cost is not known")
    if role == "judge" and row["grading"] == "checks":
      raise Refused("no_judge", f"{task} is graded by a program: no judge is paid for it")
    if row["phase"] != role:
      raise Refused("wrong_phase", f"{task} is in phase {row['phase']}: a request of the {role} is not due")
    price = self.price(head, role, self.clock())
    upper, rate = prompt * price.prompt + output * price.output, head["rate"]
    if self.left(db) < 0:
      raise Refused("no_pool", "the shared costs leave less than the tasks were given")
    if self.held(db, task) + upper > TASK_CAP:
      raise Refused("task_budget_exhausted", "the task's limit in dollars does not cover this request")
    if role == "judge":
      self.cover_judge(db, row, request, upper, rate)
    elif satang(self.held(db, task, "solver") + upper, rate) > row["solver"]:
      raise Refused("task_budget_exhausted", "what is left of the task's money does not cover this request")
    return upper

  def gone(self, task: str, prompt: int, output: int) -> float:
    """How much of the solver's money is gone for good, as a share of what can be
    spent with requests that take up to `prompt` and `output` tokens: at 1 no
    other one like it fits."""
    with self.change(quiet=True) as db:
      head, row = self.head(db), self.task(db, task)
      price = self.price(head, "solver", self.clock())
      room = row["solver"] - satang(prompt * price.prompt + output * price.output, head["rate"])
      return min(1.0, satang(self.held(db, task, "solver", "'unknown','settled'"), head["rate"]) / room) if room > 0 else 1.0

  def cover_judge(self, db: sqlite3.Connection, row: sqlite3.Row, request: str, upper: int, rate: int) -> None:
    """The judge has its own column and what the solver left, where an amount that
    is not known counts in full. Only when all amounts of the task are known does
    the pool cover the rest, once a request."""
    short = satang(self.held(db, row["id"]) + upper, rate) - row["solver"] - row["judge"] - self.moved(db, row["id"])
    if short > 0 and self.held(db, row["id"], states="'unknown'"):
      raise Refused("task_budget_exhausted", "an amount of this task is unknown, so the pool pays nothing for its judge")
    if short > self.left(db):
      raise Refused("task_budget_exhausted", "neither the task's money nor the pool covers this request of the judge")
    if short > 0:
      db.execute("insert into move values (?,?,?)", (request, row["id"], short))

  def outcome(self, request: str, state: str, usage: dict[str, int] | None = None, note: str = "") -> str | None:
    """Puts down once what became of a request: "settled" with its final usage,
    "unknown" when it may have been charged, "not_sent" when nothing left. Returns
    why the campaign has stopped, if it has."""
    with self.change() as db:
      row = db.execute("select * from request where id = ?", (request,)).fetchone()
      if row is None:
        raise Refused("unknown_request", "nothing was reserved for this request")
      if state == "settled" and usage is None:
        state = "unknown"  # no usage is an unknown amount, never zero
      head = self.head(db)
      actual = None
      if state == "settled":
        try:
          actual = cost(usage, self.price(head, row["role"], row["opened"]))
        except Refused as exc:
          state, note = "unknown", f"{note} {exc}".strip()
      if row["state"] != "pending":
        if row["state"] == "unknown" and state == "settled":
          pass  # the real amount is known at last
        elif (row["state"], row["actual"]) == (state, actual) or state == "unknown":
          return head["stopped"]
        else:
          self.stop(db, "conflict", "two outcomes of one request contradict each other")
          return self.head(db)["stopped"]
      tokens = [usage.get(k) for k in ("prompt", "cached", "completion")] if usage else [None] * 3
      db.execute("update request set state = ?, actual = ?, prompt = ?, cached = ?, completion = ?, note = ?, closed = ? where id = ?",
                 (state, actual, *tokens, note[:200] or None, self.clock(), request))
      if actual is not None and actual > row["upper"]:
        self.stop(db, "cap_breach", "a request cost more than the bound it was accepted under: the bound does not hold")
      return self.head(db)["stopped"]

  def revalue(self, rate: int, shared: int) -> None:
    """New costs per dollar or shared costs, for everything that is not settled in
    baht yet. Stops the campaign when they no longer fit."""
    with self.change() as db:
      head, rate = self.head(db), max(RATE, rate)
      if rate < head["rate"] or shared < head["shared"]:
        raise Refused("bad_rate", "a limit is not raised by a lower rate or lower shared costs")
      db.execute("update campaign set rate = ?, shared = ?", (rate, shared))
      total = shared + sum(max(t["solver"] + t["judge"] + self.moved(db, t["id"]), satang(self.held(db, t["id"]), rate))
                           for t in db.execute("select * from task").fetchall())
      if total > head["total"]:
        self.stop(db, "over_budget", "at these rates the campaign no longer fits its budget")

  # what is there

  def report(self) -> dict[str, Any]:
    """The account by task. Tasks without a request are named, not counted as free."""
    with self.change(quiet=True) as db:
      head, tasks = dict(self.head(db)), {}
      for t in db.execute("select * from task order by rowid").fetchall():
        rows = db.execute("select * from request where task = ?", (t["id"],)).fetchall()
        refused: dict[str, dict[str, int]] = {}
        for r in db.execute("select * from refusal where task = ?", (t["id"],)):
          refused.setdefault(r["role"], {})[r["code"]] = r["n"]
        if rows or refused or t["phase"] != "new":
          tasks[t["id"]] = {"phase": t["phase"], "satang_held": satang(self.held(db, t["id"]), head["rate"]),
                            "satang_limit": t["solver"] + t["judge"] + self.moved(db, t["id"]),
                            **{role: self.tally([r for r in rows if r["role"] == role]) for role in ROLES if any(r["role"] == role for r in rows)},
                            **({"refused": refused} if refused else {}),
                            # a judge without money is no score of zero
                            **({"result": "UNMEASURED_BUDGET"} if t["grading"] != "checks" and refused.get("judge") else {})}
      return {**{k: head[k] for k in ("id", "provider", "model", "rate", "total", "shared", "stopped", "why")}, "judge": head["judge"] or head["model"],
              "mode": "live" if head["live"] else "mock",
              "pool": self.left(db), "tasks": tasks, "not_started": [t["id"] for t in db.execute("select id from task where phase = 'new' order by rowid")],
              "status": "METERED, NOT RECONCILED WITH A BILL" if head["live"] else "OFFLINE"}

  @staticmethod
  def tally(rows: list[sqlite3.Row]) -> dict[str, Any]:
    states = [r["state"] for r in rows]
    known = [r for r in rows if r["state"] == "settled"]
    return {"requests": {s: states.count(s) for s in dict.fromkeys(states)}, "nano_usd": sum(r["actual"] for r in known),
            "nano_usd_unknown": sum(r["upper"] for r in rows if r["state"] in ("pending", "unknown")),
            **{k: sum(r[k] or 0 for r in known) for k in ("prompt", "cached", "completion")}}

  def dump(self, task: str = "") -> dict[str, Any]:
    """The whole account as JSON, to carry it to another machine. `task` is the
    one that ran here: a run that died leaves no other sign of itself."""
    with self.change(quiet=True) as db:
      if task:
        self.task(db, task)
      tables = {name: [dict(r) for r in db.execute(f"select * from {name} order by rowid")] for name in TABLES}
    return {"tables": tables, "sha256": digest(tables), **({"task": task} if task else {})}

  @classmethod
  def restore(cls, path: str, saved: dict[str, Any], clock=time.time, started: Iterable[str] = ()) -> "Account":
    """The account as it was dumped. Never on top of one that is there, and
    requests that were out when it was dumped are kept in full. `started` names
    tasks that are known to have run: a copy that does not know them is older."""
    if os.path.exists(path):
      raise Refused("account_exists", "there is an account already: a copy may be older than it")
    tables = saved.get("tables") if isinstance(saved, dict) else None
    if not isinstance(tables, dict) or set(tables) != set(TABLES) or digest(tables) != saved.get("sha256"):
      raise Refused("no_account", "the copy of the account is damaged")
    if unknown := sorted(set(started) - {t["id"] for t in tables["task"] if t["phase"] != "new"}):
      raise Refused("old_account", f"{', '.join(unknown)} ran before, and this copy of the account does not know it: a newer one is missing")
    db = sqlite3.connect(path)
    with contextlib.closing(db), db:
      db.executescript(SCHEMA)
      for name in TABLES:
        for row in tables[name]:
          db.execute(f"insert into {name} ({','.join(row)}) values ({','.join('?' * len(row))})", tuple(row.values()))
      db.execute("update request set state = 'unknown', note = 'out when the account was copied' where state = 'pending'")
    return cls(path, clock)


def digest(tables: dict[str, Any]) -> str:
  return hashlib.sha256(json.dumps(tables, sort_keys=True).encode()).hexdigest()


def replay(trace: Iterable[str], task: str, tasks: dict[str, Task], density: float, room: int, when: float, rate: int = RATE,
           shared: int = SHARED) -> dict[str, Any]:
  """A run that is over, charged to an account of its own, call by call in the
  order of its trace. A trace keeps the tokens of a call and not its size, so the
  bounds are made up: `density` bytes a prompt token and `room` tokens for the
  answer. As in the gateway, a prompt that begins as the last one did takes that
  one's tokens and the bytes that are new; what came from the cache tells. Says
  where the account ends the run, what is not known by then and which files there
  are. What would have come after that is not known either."""
  events = []
  for line in trace:
    if (at := line.find("TRACE {")) >= 0:
      with contextlib.suppress(ValueError):
        events.append(json.loads(line[at + 6:]))
  calls = [e for e in events if e.get("ev") == "call"]
  out: dict[str, Any] = {"task": task, "assumed": {"bytes_a_token": density, "answer_tokens": room}, "calls": len(calls), "accepted": 0,
                         "stop": None, "files": []}
  with tempfile.TemporaryDirectory() as folder:
    account = Account.create(os.path.join(folder, "replay.db"), "replay", *PRICES[0][:2], tasks, rate, shared, clock=lambda: when)
    account.begin(task)
    size, last, n = 0, 0, 0
    for e in events:
      kind, lost = e.get("ev"), str(e.get("result") or "").startswith("failed: Timeout")
      if kind == "deliverables":
        out["files"] = [{"path": i[1], "state": i[0]} for i in e.get("items") or []]
      elif kind == "deliverable_seen" and e.get("path") not in [f["path"] for f in out["files"]]:
        out["files"].append({"path": e["path"], "state": "present"})
      if kind not in ("call", "retry") and not (kind == "review" and lost):
        continue
      n += 1
      usage = {"prompt": e.get("prompt_tokens"), "cached": e.get("cached_tokens") or 0, "completion": e.get("completion_tokens")}
      known = kind == "call" and None not in usage.values()
      if known:  # a call without counts is taken to be as large as the one before it
        prompt = usage["prompt"]
        size = last + (prompt - last) * density if last <= prompt and usage["cached"] * 2 > last > 0 else prompt * density
        last = prompt
      try:
        account.reserve(task, "solver", str(n), int(size) + TEMPLATE_TOKENS, room)
      except Refused as exc:
        out["stop"] = {"call": out["accepted"] + 1, "sec": round((e.get("t") or 0) - (e.get("dur_s") or 0)), "why": exc.code}
        break
      account.outcome(str(n), "settled" if known else "unknown", usage if known else None)
      out["accepted"] += kind == "call"
    row = account.report()["tasks"][task]
  out["satang"] = {"held": row["satang_held"], "limit": tasks[task].solver}
  out["nano_usd"] = {k: row.get("solver", {}).get(v, 0) for k, v in (("known", "nano_usd"), ("unknown", "nano_usd_unknown"))}
  out["score_after_the_stop"] = "NOT EVALUATED"
  return out


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  commands = parser.add_subparsers(dest="command", required=True)
  for name in ("check", "open", "report", "todo", "close", "trouble", "dump", "restore", "replay"):
    p = commands.add_parser(name)
    if name != "check":
      p.add_argument("trace" if name == "replay" else "account")
    if name in ("check", "open", "replay"):
      p.add_argument("--dev-set", required=True)
      p.add_argument("--rate", default="40.00", help="baht for a dollar, all costs included")
      p.add_argument("--shared", default="0.00", help="baht for runners and other shared costs, when they are more than the scheme's")
    if name in ("check", "open"):
      p.add_argument("--scheme", choices=SCHEMES, default="main", help="the campaign's models and what it may spend")
    if name == "open":
      p.add_argument("--campaign", required=True)
      p.add_argument("--provider", default="aistudio")
      p.add_argument("--live", action="store_true")
    if name in ("open", "restore"):
      p.add_argument("--started", default="", help="tasks of this campaign that ran before: without an account that knows them nothing starts")
    if name in ("close", "trouble", "dump", "replay"):
      p.add_argument("--task", required=name != "dump", default="")
    if name == "todo":
      p.add_argument("--only", default="", help="task names, parted by spaces")
    if name == "close":
      p.add_argument("--graded", choices=("yes", "no"), default="no")
    if name == "replay":
      p.add_argument("--density", type=float, default=3, help="bytes sent for each prompt token")
      p.add_argument("--room", type=int, default=32_000, help="the answer's limit in tokens")
      p.add_argument("--date", default="2026-12-19", help="whose price counts")
  args = parser.parse_args(argv)
  try:
    if args.command in ("check", "open", "replay"):
      scheme = SCHEMES[getattr(args, "scheme", "main")]
      with open(args.dev_set, encoding="utf-8") as f:
        rate, shared = max(RATE, baht(args.rate)), max(scheme.shared, baht(args.shared))
        tasks = check_plan(f.read(), rate, shared, scheme)
      if args.command == "replay":
        when = datetime.datetime.fromisoformat(args.date).replace(tzinfo=datetime.timezone.utc).timestamp()
        with open(args.trace, encoding="utf-8", errors="replace") as f:
          print(json.dumps(replay(f, args.task, tasks, args.density, args.room, when, rate, shared), indent=2, ensure_ascii=False))
        return 0
      if args.command == "open":
        if args.started.split():
          raise Refused("no_account", f"{', '.join(args.started.split())} ran before, and the account is missing: what was spent is unknown")
        Account.create(args.account, args.campaign, args.provider, scheme.model, tasks, rate, shared, args.live, judge=scheme.judge, total=scheme.total)
      print(f"{len(tasks)} tasks, {sum(t.solver for t in tasks.values()) / 100:.2f} baht for solvers and {sum(t.judge for t in tasks.values()) / 100:.2f}"
            f" for judges, {pool(sum(t.solver + t.judge for t in tasks.values()), shared, scheme.total) / 100:.2f} in the pool, {shared / 100:.2f} shared")
    elif args.command == "restore":
      Account.restore(args.account, json.load(sys.stdin), started=args.started.split())
      print("restored")
    else:
      account = Account(args.account)
      if args.command == "close":
        # a run that ended by itself has closed its task, and one that never
        # came to a request may start again
        if account.phase(args.task) not in ("new", "closed"):
          account.end(args.task, cut=True)
        if account.phase(args.task) == "closed":
          account.grade(args.task, args.graded == "yes")
        print(f"{args.task}: {account.phase(args.task)}, graded: {args.graded}")
      elif args.command == "trouble":
        if why := account.trouble(args.task):
          raise Refused("trouble", f"the next task waits for a person: {why}")
        print("the next task may start")
      elif args.command == "todo":
        print(json.dumps(account.todo(args.only.split())))
      else:
        print(json.dumps(account.report() if args.command == "report" else account.dump(args.task), indent=2))
  except (Refused, OSError, ValueError) as exc:
    print(f"::error::{exc}", flush=True)
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
