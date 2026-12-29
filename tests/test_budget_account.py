# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""B01, B02, B05, B06, B08 and B09 for the money account (tools/dev_budget.py): what is
accepted, what is refused before it is sent, and what a restart finds. No model,
no key, and every amount is made up but for the plan's own limits."""

import contextlib
import datetime
import io
import json
import multiprocessing
import os
import sqlite3
import tempfile
import unittest
import unittest.mock

import rig  # pylint: disable=unused-import  # skips on a bare Python
import dev_budget as budget  # pylint: disable=g-bad-import-order
from dev_budget import Account, Refused

DECEMBER, NEW_YEAR = 1_797_940_800, 1_798_800_000  # 22 Dec 2026 and 1 Jan 2027, in UTC
PLAN = budget.plan()
CHECKS, RUBRIC, BOTH = "roof-deck-design", "les-mesh-resolution", "lv-cable-sizing"


def dev_set(tasks=None):
  """The kit's list of tasks, in its own form."""
  rows = [(name, t.grading) for name, t in PLAN.items()] if tasks is None else tasks
  return "tasks:\n" + "".join(f"  - id: {name}\n    final_message: {str(i % 2 == 0).lower()}\n    grading: {grading}\n" for i, (name, grading) in enumerate(rows))


def tokens(nusd):
  """(prompt, output) whose bound is a number of nano-USD at December's prices, for multiples of 750."""
  output, rest = divmod(nusd, 3_750)
  if not output:
    output, rest = 1, nusd - 3_750
  assert rest % 750 == 0 and rest >= 0, nusd
  return rest // 750, output


class AccountCase(unittest.TestCase):

  def setUp(self):
    self.folder = tempfile.TemporaryDirectory()
    self.addCleanup(self.folder.cleanup)
    self.path = os.path.join(self.folder.name, "account.db")
    self.now = DECEMBER

  def account(self, **settings):
    return Account.create(self.path, "main-01", "aistudio", "gemini-3.8-flash", PLAN, clock=lambda: self.now, **settings)

  def refused(self, code, call, *args, **kwargs):
    with self.assertRaises(Refused) as caught:
      call(*args, **kwargs)
    self.assertEqual(caught.exception.code, code, str(caught.exception))

  def spend(self, account, task, role, name, nusd):
    """A request that costs exactly what was set aside for it."""
    prompt, output = tokens(nusd)
    account.reserve(task, role, name, prompt, output)
    self.assertIsNone(account.outcome(name, "settled", {"prompt": prompt, "cached": 0, "completion": output}))


class LimitTest(AccountCase):
  """B01: the limit of every task holds to the nano-USD."""

  def test_the_plan_adds_up(self):
    self.assertEqual(len(PLAN), 29)
    self.assertEqual((sum(t.solver for t in PLAN.values()), sum(t.judge for t in PLAN.values())), (130_207, 13_600))
    self.assertEqual(budget.pool(143_807, budget.SHARED), 1_193)
    self.assertEqual(budget.check_plan(dev_set()), PLAN)

  def test_each_task_to_the_last_unit(self):
    account = self.account()
    for name, t in PLAN.items():
      with self.subTest(name):
        account.begin(name)
        most = min(budget.TASK_CAP, t.solver * budget.NUSD // budget.RATE)
        with account.change() as db:  # up to 749 nano-USD below the limit, which is no multiple of a token's price
          db.execute("insert into request values (?,?,'solver','settled',?,?,0,0,0,null,0,0)", (f"{name}-0", name, most % 750, most % 750))
        prompt, output = tokens(most - most % 750)
        self.refused("task_budget_exhausted", account.reserve, name, "solver", f"{name}-1", prompt + 1, output)
        account.reserve(name, "solver", f"{name}-2", prompt, output)
        self.refused("later", account.reserve, name, "solver", f"{name}-3", 0, 1)
        account.outcome(f"{name}-2", "settled", {"prompt": prompt, "cached": 0, "completion": output})
        self.refused("task_budget_exhausted", account.reserve, name, "solver", f"{name}-3", 0, 1)
        account.end(name)
    self.assertLessEqual(sum(t["satang_held"] for t in account.report()["tasks"].values()), 130_207)

  def test_one_nano_dollar_over(self):
    for used, ok in ((1_049_996_250, True), (1_049_996_251, False)):  # 42 baht are 1.05 dollars; one output token more is 3,750
      with self.subTest(used=used):
        self.path = os.path.join(self.folder.name, f"{used}.db")
        account = self.account()
        account.begin(CHECKS)
        with account.change() as db:
          db.execute("insert into request values ('r0', ?, 'solver', 'settled', ?, ?, 0, 0, 0, null, 0, 0)", (CHECKS, used, used))
        if ok:
          account.reserve(CHECKS, "solver", "r1", 0, 1)
        else:
          self.refused("task_budget_exhausted", account.reserve, CHECKS, "solver", "r1", 0, 1)

  def test_a_program_needs_no_judge(self):
    account = self.account()
    for name, t in PLAN.items():
      if t.grading == "checks":
        self.refused("no_judge", account.reserve, name, "judge", f"j-{name}", 1, 1)
    account.begin(CHECKS)
    account.end_solver(CHECKS)
    self.assertEqual(account.report()["tasks"][CHECKS]["phase"], "closed")
    self.refused("no_judge", account.reserve, CHECKS, "judge", "j", 1, 1)

  def test_the_solver_cannot_use_the_judges_money(self):
    account = self.account()
    account.begin(RUBRIC)
    self.spend(account, RUBRIC, "solver", "r1", 1_050_000_000)
    self.refused("task_budget_exhausted", account.reserve, RUBRIC, "solver", "r2", 0, 1)
    self.refused("wrong_phase", account.reserve, RUBRIC, "judge", "j1", 0, 1)

  def test_the_judge_may_use_what_the_solver_left(self):
    account = self.account()
    account.begin(RUBRIC)
    self.spend(account, RUBRIC, "solver", "r1", 300_000_000)
    account.end_solver(RUBRIC)
    self.refused("wrong_phase", account.reserve, RUBRIC, "solver", "r2", 0, 1)
    account.reserve(RUBRIC, "judge", "j1", *tokens(950_000_250))  # 8 baht alone are 0.2 dollars
    self.assertEqual(account.report()["pool"], 1_192, "a request that is 1 satang over takes that from the pool")

  def test_2_50_dollars_are_the_most_for_a_task(self):
    account = self.account()
    account.begin(RUBRIC)
    account.end_solver(RUBRIC)
    with account.change() as db:
      db.execute("update task set solver = case when id = ? then 100000 else 0 end", (RUBRIC,))
    self.refused("task_budget_exhausted", account.reserve, RUBRIC, "judge", "j1", *tokens(2_500_000_500))
    account.reserve(RUBRIC, "judge", "j2", *tokens(2_499_999_750))


class SecondTest(AccountCase):
  """A second campaign: the same tasks with a smaller model, on money of its own."""

  SCHEME = budget.SCHEMES["second"]

  def second(self, **settings):
    s = self.SCHEME
    return Account.create(self.path, "second-01", "aistudio", s.model, budget.plan(s), shared=s.shared, judge=s.judge, total=s.total,
                          clock=lambda: self.now, **settings)

  def test_its_limits_add_up(self):
    s, tasks = self.SCHEME, budget.check_plan(dev_set(), shared=0, scheme=self.SCHEME)
    self.assertEqual({name: t.grading for name, t in tasks.items()}, {name: t.grading for name, t in PLAN.items()})
    for name, t in tasks.items():
      self.assertEqual((t.solver, t.judge), (PLAN[name].solver * s.percent // 100, s.judged if PLAN[name].judge else 0), name)
    order = [t.grading == "checks" for t in tasks.values()]
    self.assertEqual(order, sorted(order, reverse=True), "first the tasks that a program grades")
    self.assertEqual([n for n in tasks if PLAN[n].judge], [n for n in PLAN if PLAN[n].judge], "and else the plan's order")
    account = self.second()
    self.assertEqual((account.todo(), account.report()["total"]), (list(tasks), s.total))
    self.assertEqual(account.report()["pool"], s.total - sum(t.solver + t.judge for t in tasks.values()))
    self.assertGreaterEqual(account.report()["pool"], 1_440, "the most that one request of the judge had to set aside in the main campaign")
    self.refused("no_pool", budget.check_plan, dev_set(), shared=s.total // 10, scheme=s)

  def test_each_role_pays_its_models_price(self):
    account, usage = self.second(), {"prompt": 1_000, "cached": 400, "completion": 100}
    self.assertEqual(account.models(), {"solver": self.SCHEME.model, "judge": "gemini-3.8-flash"})
    account.begin(RUBRIC)
    self.assertEqual(account.reserve(RUBRIC, "solver", "r1", 1_000, 100), 1_000 * 250 + 100 * 1_500)
    account.outcome("r1", "settled", usage)
    account.end_solver(RUBRIC)
    self.assertEqual(account.reserve(RUBRIC, "judge", "j1", 1_000, 100), 1_000 * 750 + 100 * 3_750)
    account.outcome("j1", "settled", usage)
    row = account.report()["tasks"][RUBRIC]
    self.assertEqual((row["solver"]["nano_usd"], row["judge"]["nano_usd"]), (600 * 250 + 400 * 25 + 100 * 1_500, 600 * 750 + 400 * 75 + 100 * 3_750))

  def test_how_much_is_gone_goes_by_the_solvers_price(self):
    account = self.second()
    account.begin(CHECKS)
    limit = budget.plan(self.SCHEME)[CHECKS].solver
    account.reserve(CHECKS, "solver", "r1", 0, 100_000)
    account.outcome("r1", "settled", {"prompt": 0, "cached": 0, "completion": 100_000})  # 6 baht
    self.assertAlmostEqual(account.gone(CHECKS, 60_000, 32_000), 600 / (limit - 252))

  def test_it_stops_at_its_own_total(self):
    account = self.second()
    account.revalue(4_000, account.report()["pool"])
    self.assertEqual((account.report()["stopped"], account.report()["pool"]), (None, 0))
    account.revalue(4_000, account.report()["shared"] + 1)
    self.assertEqual(account.report()["stopped"], "over_budget")

  def test_a_model_without_a_price(self):
    self.refused("no_price", Account.create, self.path, "c", "aistudio", self.SCHEME.model, PLAN, clock=lambda: self.now, judge="gemini-helium")
    self.assertFalse(os.path.exists(self.path))

  def test_an_account_from_before(self):
    account = self.account()
    account.begin(RUBRIC)
    self.spend(account, RUBRIC, "solver", "r1", 300_000_000)
    saved = account.dump()
    for field in ("total", "judge"):  # as the main campaign's first runs wrote it
      del saved["tables"]["campaign"][0][field]
    there = Account.restore(self.path + ".2", {**saved, "sha256": budget.digest(saved["tables"])}, clock=lambda: self.now)
    self.assertEqual((there.report(), there.models()), (account.report(), {"solver": "gemini-3.8-flash", "judge": "gemini-3.8-flash"}))


class AgainTest(AccountCase):
  """The campaign that measures a new version of the harness."""

  SCHEME = budget.SCHEMES["again"]

  def test_the_same_limits_on_tasks_that_were_fixed_beforehand(self):
    tasks, rubric = budget.check_plan(dev_set(), shared=0, scheme=self.SCHEME), [n for n, t in PLAN.items() if t.grading == "rubric"]
    old = {"backfeed-energization-reply", "cooling-water-flush-plan", "data-center-site-model", "data-hall-device-takeoff", "data-hall-mep-routing"}  # on an older version
    self.assertEqual({n for n in tasks if PLAN[n].grading == "checks"}, {n for n, t in PLAN.items() if t.grading == "checks"} - old)
    self.assertEqual([n for n in tasks if PLAN[n].grading != "checks"], rubric[2::3], "every third")
    self.assertFalse(old & set(tasks))
    for name, t in tasks.items():
      self.assertEqual((t.solver, t.grading, t.judge), (PLAN[name].solver, PLAN[name].grading, PLAN[name].judge), name)
    self.assertEqual(self.SCHEME[:2], budget.SCHEMES["main"][:2], "the same models")
    account = Account.create(self.path, "main-02", "aistudio", self.SCHEME.model, tasks, shared=self.SCHEME.shared, judge=self.SCHEME.judge, total=self.SCHEME.total, clock=lambda: self.now)
    self.assertEqual((account.todo(), account.report()["total"]), (list(tasks), 58_400))
    main = budget.SCHEMES["main"]
    self.assertGreaterEqual(account.report()["pool"], main.total - main.shared - sum(t.solver + t.judge for t in PLAN.values()), "what the main campaign had for 17 judges")

  def test_the_kits_list_still_has_all_tasks(self):
    self.refused("bad_tasks", budget.check_plan, dev_set().replace("les-mesh-resolution", "another-task"), scheme=self.SCHEME)
    self.refused("bad_tasks", budget.check_plan, dev_set().replace("backfeed-energization-reply", "another-task"), scheme=self.SCHEME)


class LastTest(AccountCase):
  """The campaign for the tasks that only the first live version has run."""

  SCHEME = budget.SCHEMES["last"]

  def test_four_tasks_within_what_is_left(self):
    tasks = budget.check_plan(dev_set(), shared=0, scheme=self.SCHEME)
    self.assertEqual(list(tasks), ["data-hall-mep-routing", "cooling-water-flush-plan", "data-center-site-model", "data-hall-device-takeoff"])
    self.assertFalse(set(tasks) & set(budget.SCHEMES["again"].tasks))
    for name, t in tasks.items():
      self.assertEqual((t.solver, t.grading, t.judge), (PLAN[name].solver * 97 // 100, "checks", 0), name)
    self.assertEqual((sum(t.solver for t in tasks.values()), self.SCHEME.total), (17_425, 17_425), "no more than each task's own money")
    self.assertEqual(self.SCHEME[:2], budget.SCHEMES["main"][:2], "the same models")
    account = Account.create(self.path, "main-03", "aistudio", self.SCHEME.model, tasks, shared=self.SCHEME.shared, judge=self.SCHEME.judge, total=self.SCHEME.total, clock=lambda: self.now)
    self.assertEqual((account.todo(), account.report()["total"]), (list(tasks), 17_425))


class KitCheckTest(AccountCase):
  """The kit's full check with the model of the second stage, on what was left."""

  SCHEME = budget.SCHEMES["check"]

  def test_one_item_that_the_kits_list_does_not_have(self):
    tasks = budget.check_plan(dev_set(), shared=0, scheme=self.SCHEME)
    self.assertEqual((tasks, set(tasks) & set(PLAN)), ({"kit-check": budget.Task("00", "checks", 3_000, 0)}, set()))
    self.refused("bad_tasks", budget.check_plan, dev_set().replace("les-mesh-resolution", "another-task"), scheme=self.SCHEME)
    account = Account.create(self.path, "check-01", "aistudio", self.SCHEME.model, tasks, shared=self.SCHEME.shared, judge=self.SCHEME.judge, total=self.SCHEME.total, clock=lambda: self.now)
    account.begin("kit-check")
    # 30 baht are US$0.75, and an answer of 64,000 tokens could cost 0.96 of them
    self.refused("task_budget_exhausted", account.reserve, "kit-check", "solver", "r1", 10_000, 64_000)
    self.assertEqual(account.reserve("kit-check", "solver", "r2", 10_000, 8_000), 150_000_000)
    account.outcome("r2", "settled", {"prompt": 10_000, "cached": 6_000, "completion": 1_000})
    self.assertEqual(account.report()["tasks"]["kit-check"]["solver"]["nano_usd"], 4_000 * 3_000 + 6_000 * 150 + 1_000 * 15_000)
    self.refused("no_judge", account.reserve, "kit-check", "judge", "r3", 10, 10)

  def test_its_price_ends_when_the_cache_gets_one(self):
    day = lambda *d: datetime.datetime(*d, tzinfo=datetime.timezone.utc).timestamp()
    self.assertEqual(budget.price_at("aistudio", self.SCHEME.model, day(2027, 1, 10)).prompt, 3_000)
    self.refused("no_price", budget.price_at, "aistudio", self.SCHEME.model, day(2027, 1, 12))


class PriceTest(AccountCase):
  """B02: rates, shared costs, missing prices, and money moved from the pool once."""

  def test_a_higher_rate_leaves_fewer_dollars(self):
    account = self.account(rate=4_100)
    account.begin(CHECKS)
    self.refused("task_budget_exhausted", account.reserve, CHECKS, "solver", "r1", *tokens(1_049_250_000))
    account.reserve(CHECKS, "solver", "r2", *tokens(1_024_389_750))  # 42 baht at 41 baht for a dollar

  def test_a_lower_rate_is_not_believed(self):
    account = self.account(rate=3_425)
    self.assertEqual(account.report()["rate"], 4_000)

  def test_shared_costs_that_leave_nothing(self):
    self.refused("no_pool", budget.check_plan, dev_set(), 4_000, 18_000)
    account = self.account()
    account.begin(CHECKS)
    account.revalue(4_000, 18_000)
    self.refused("over_budget", account.reserve, CHECKS, "solver", "r1", 0, 1)

  def test_a_new_rate_values_what_was_spent_again(self):
    account = self.account()
    account.begin(CHECKS)
    self.spend(account, CHECKS, "solver", "r1", 1_050_000_000)
    account.revalue(4_045, 15_000)  # 0.4725 baht more for this task
    self.assertIsNone(account.report()["stopped"])
    account.revalue(5_200, 15_000)
    self.assertEqual(account.report()["stopped"], "over_budget")
    self.refused("bad_rate", account.revalue, 4_000, 15_000)

  def test_no_price_no_request(self):
    self.refused("no_price", budget.price_at, "aistudio", "gemini-helium", DECEMBER)
    self.refused("no_price", budget.price_at, "kaggle", "gemini-3.8-flash", DECEMBER)
    self.refused("no_price", budget.price_at, "aistudio", "gemini-3.8-flash", NEW_YEAR + 100 * 86_400)
    account = self.account()
    account.begin(CHECKS)
    self.now = NEW_YEAR + 100 * 86_400
    self.refused("no_price", account.reserve, CHECKS, "solver", "r1", 0, 1)

  def test_the_new_years_price(self):
    account = self.account()
    account.begin(CHECKS)
    self.assertEqual(account.reserve(CHECKS, "solver", "r1", 1_000, 1_000), 4_500_000)
    self.now = NEW_YEAR - 12 * 3_600  # it is 1 January in the east
    self.assertEqual(account.reserve(CHECKS, "solver", "r2", 1_000, 1_000), 9_000_000)
    account.outcome("r1", "settled", {"prompt": 1_000, "cached": 0, "completion": 1_000})
    self.assertEqual(account.report()["tasks"][CHECKS]["solver"]["nano_usd"], 4_500_000, "at the price when it was sent")

  def test_money_moves_from_the_pool_once(self):
    account = self.account()
    account.begin(RUBRIC)
    self.spend(account, RUBRIC, "solver", "r1", 1_050_000_000)
    account.end_solver(RUBRIC)
    account.reserve(RUBRIC, "judge", "j1", *tokens(225_000_000))  # 9 baht, and the judge has 8
    self.assertEqual(account.report()["pool"], 1_093)
    self.refused("request_id_used", account.reserve, RUBRIC, "judge", "j1", *tokens(225_000_000))
    self.assertEqual((account.report()["pool"], account.report()["tasks"][RUBRIC]["satang_limit"]), (1_093, 5_100))
    account.outcome("j1", "settled", {"prompt": tokens(225_000_000)[0], "cached": 0, "completion": tokens(225_000_000)[1]})
    self.refused("task_budget_exhausted", account.reserve, RUBRIC, "judge", "j2", *tokens(300_000_000))
    self.assertEqual(account.report()["pool"], 1_093, "a refused request moves nothing")

  def test_what_the_judge_did_not_need_comes_back(self):
    account = self.account()
    account.begin(RUBRIC)
    self.spend(account, RUBRIC, "solver", "r1", 1_050_000_000)
    account.end_solver(RUBRIC)
    account.reserve(RUBRIC, "judge", "j1", *tokens(300_000_000))  # 12 of the 19.93 baht that the judge can have
    self.refused("later", account.reserve, RUBRIC, "judge", "j2", *tokens(300_000_000))
    self.assertNotIn("refused", account.report()["tasks"][RUBRIC], "it is not turned away yet")
    account.outcome("j1", "settled", {"prompt": 1_000, "cached": 0, "completion": 100})
    account.reserve(RUBRIC, "judge", "j2", *tokens(300_000_000))
    self.refused("later", account.reserve, RUBRIC, "judge", "j3", *tokens(300_000_000))
    account.outcome("j2", "unknown", note="cut")
    self.refused("task_budget_exhausted", account.reserve, RUBRIC, "judge", "j3", *tokens(300_000_000))

  def test_the_pool_gets_back_what_a_judge_did_not_cost(self):
    for cost, pool in ((1_500_000, 1_193), (199_999_500, 1_193), (225_000_000, 1_093), (300_000_000, 793), (None, 793)):
      with self.subTest(cost=cost):
        self.path = os.path.join(self.folder.name, f"back-{cost}.db")
        account = self.account()
        account.begin(RUBRIC)
        self.spend(account, RUBRIC, "solver", "r1", 1_050_000_000)
        account.end_solver(RUBRIC)
        account.reserve(RUBRIC, "judge", "j1", *tokens(300_000_000))  # 12 baht, and the judge has 8
        if cost:
          prompt, completion = tokens(cost)
          account.outcome("j1", "settled", {"prompt": prompt, "cached": 0, "completion": completion})
        else:
          account.outcome("j1", "unknown", note="cut")
        self.assertEqual(account.report()["pool"], 793, "the judge may ask again with it")
        for _ in range(2):
          account.end(RUBRIC)
          self.assertEqual(account.report()["pool"], pool)
        again = Account.restore(self.path + ".copy", account.dump())
        self.assertEqual((again.report()["pool"], again.report()["stopped"]), (pool, None))

  def test_the_pool_gets_back_the_sum_of_several_calls(self):
    account = self.account()
    account.begin(RUBRIC)
    self.spend(account, RUBRIC, "solver", "r1", 1_050_000_000)
    account.end_solver(RUBRIC)
    self.spend(account, RUBRIC, "judge", "j1", 225_000_000)  # 9 baht: 1 from the pool
    account.reserve(RUBRIC, "judge", "j2", *tokens(150_000_000))  # 6 more
    self.assertEqual(account.report()["pool"], 493)
    account.outcome("j2", "settled", {"prompt": 0, "cached": 0, "completion": 20_000})  # 3 of them
    account.end(RUBRIC)
    self.assertEqual((account.report()["pool"], account.report()["tasks"][RUBRIC]["satang_limit"]), (793, 5_400))
    self.assertEqual(account.report()["tasks"][RUBRIC]["satang_held"], 5_400)

  def test_the_pool_does_not_pay_for_what_is_unknown(self):
    account = self.account()
    account.begin(RUBRIC)
    account.reserve(RUBRIC, "solver", "r1", *tokens(300_000_000))
    account.outcome("r1", "unknown", note="cut")
    account.end_solver(RUBRIC)
    self.refused("task_budget_exhausted", account.reserve, RUBRIC, "judge", "j1", *tokens(950_250_000))
    account.reserve(RUBRIC, "judge", "j2", *tokens(949_999_500))  # 50 baht less the 12 that are unknown
    self.assertEqual(account.report()["pool"], 1_193)


class UsageTest(AccountCase):
  """B04 and B05 in the account: one usage a request, and an unknown stays unknown."""

  def setUp(self):
    super().setUp()
    self.books = self.account()
    self.books.begin(CHECKS)

  def solver(self):
    return self.books.report()["tasks"][CHECKS]["solver"]

  def test_what_a_usage_costs(self):
    december = budget.price_at("aistudio", "gemini-3.8-flash", DECEMBER)
    self.assertEqual(budget.cost({"prompt": 4_708_801, "cached": 3_338_158, "completion": 86_906}, december), 1_604_241_600)
    self.assertEqual(budget.satang(1_604_241_600, 4_000), 6_417)
    self.assertEqual(budget.cost({"prompt": 100, "cached": None, "completion": 0}, december), 75_000, "a missing cache count is no discount")
    for wrong in ({"prompt": 1, "cached": 2, "completion": 0}, {"prompt": -1, "completion": 0}, {"prompt": 1.5, "completion": 0}, {"prompt": True, "completion": 1}):
      with self.subTest(wrong=wrong), self.assertRaises(Refused):
        budget.cost(wrong, december)

  def test_a_usage_counts_once(self):
    self.books.reserve(CHECKS, "solver", "r1", 1_000, 1_000)
    usage = {"prompt": 900, "cached": 800, "completion": 100}
    for _ in range(3):
      self.assertIsNone(self.books.outcome("r1", "settled", usage))
    self.assertIsNone(self.books.outcome("r1", "unknown"), "a late word that knows less changes nothing")
    self.assertEqual((self.solver()["nano_usd"], self.solver()["nano_usd_unknown"]), (100 * 750 + 800 * 75 + 100 * 3_750, 0))

  def test_two_outcomes_that_contradict_each_other(self):
    self.books.reserve(CHECKS, "solver", "r1", 1_000, 1_000)
    self.books.outcome("r1", "settled", {"prompt": 900, "cached": 0, "completion": 100})
    self.assertEqual(self.books.outcome("r1", "settled", {"prompt": 900, "cached": 0, "completion": 200}), "conflict")
    self.refused("conflict", self.books.reserve, CHECKS, "solver", "r2", 0, 1)

  def test_what_is_not_known_stays_reserved(self):
    for i, usage in enumerate((None, {"prompt": 5, "cached": 9, "completion": 1}, {"prompt": 5, "cached": 0, "completion": -1})):
      self.books.reserve(CHECKS, "solver", f"r{i}", 1_000, 1_000)
      self.assertIsNone(self.books.outcome(f"r{i}", "settled", usage))
    self.assertEqual((self.solver()["requests"], self.solver()["nano_usd"], self.solver()["nano_usd_unknown"]), ({"unknown": 3}, 0, 13_500_000))
    self.books.outcome("r0", "settled", {"prompt": 10, "cached": 0, "completion": 1})
    self.assertEqual((self.solver()["nano_usd"], self.solver()["nano_usd_unknown"]), (11_250, 9_000_000), "until the real amount is known")

  def test_what_never_left_costs_nothing(self):
    self.books.reserve(CHECKS, "solver", "r1", 1_000, 1_000)
    self.books.outcome("r1", "not_sent", note="ConnectionRefusedError")
    self.assertEqual((self.solver()["nano_usd"], self.solver()["nano_usd_unknown"]), (0, 0))
    self.assertEqual(self.books.outcome("r1", "settled", {"prompt": 1, "cached": 0, "completion": 1}), "conflict", "it was sent after all")

  def test_a_bound_that_does_not_hold_stops_everything(self):
    self.books.reserve(CHECKS, "solver", "r1", 1_000, 1_000)
    self.assertEqual(self.books.outcome("r1", "settled", {"prompt": 1_001, "cached": 0, "completion": 1_000}), "cap_breach")
    self.assertEqual(self.solver()["nano_usd"], 4_500_750, "the real amount, not one that fits")
    self.refused("cap_breach", self.books.reserve, CHECKS, "solver", "r2", 0, 1)

  def test_a_request_without_a_bound(self):
    for prompt, output in ((None, 10), (10, None), (-1, 10), (10, 0), (10.0, 10)):
      with self.subTest(prompt=prompt, output=output):
        self.refused("no_bound", self.books.reserve, CHECKS, "solver", "r1", prompt, output)


def race(path, name, prompt, output, results):
  try:
    results.put((name, Account(path, clock=lambda: DECEMBER).reserve(CHECKS, "solver", name, prompt, output)))
  except Refused as exc:
    results.put((name, exc.code))


class RestartTest(AccountCase):
  """B06: no crash, restart or second run gives a task new money."""

  def test_after_a_crash(self):
    account = self.account()
    account.begin(CHECKS)
    self.spend(account, CHECKS, "solver", "r1", 300_000_000)
    account.reserve(CHECKS, "solver", "r2", *tokens(600_000_000))
    account = Account(self.path, clock=lambda: self.now)  # the process died with r2 out
    self.refused("started_before", account.begin, CHECKS)
    account.begin(CHECKS, again=True)
    self.assertEqual(account.report()["tasks"][CHECKS]["solver"]["requests"], {"settled": 1, "unknown": 1})
    self.refused("task_budget_exhausted", account.reserve, CHECKS, "solver", "r3", *tokens(150_000_750))
    account.reserve(CHECKS, "solver", "r4", *tokens(150_000_000))

  def test_a_transaction_that_was_cut_leaves_nothing(self):
    account = self.account()
    account.begin(CHECKS)
    with self.assertRaises(ZeroDivisionError), account.change() as db:
      db.execute("insert into request values ('r1', ?, 'solver', 'pending', 5, null, null, null, null, null, 0, null)", (CHECKS,))
      raise ZeroDivisionError
    self.assertNotIn("solver", account.report()["tasks"][CHECKS])

  def test_a_task_that_sent_nothing_may_start_again(self):
    account = self.account()
    account.begin(CHECKS)
    account.end(CHECKS)
    account.begin(CHECKS)  # its containers did not start
    account.reserve(CHECKS, "solver", "r1", 1_000, 100)
    account.outcome("r1", "not_sent", note="ConnectionRefusedError")
    account.end(CHECKS)
    self.assertEqual(account.phase(CHECKS), "new", "no call left this machine")
    self.refused("wrong_phase", account.grade, CHECKS, False)
    self.assertIn(CHECKS, account.todo())
    account.begin(CHECKS)
    account.reserve(CHECKS, "solver", "r2", 1_000, 100)
    account.end(CHECKS, cut=True)
    self.refused("started_before", account.begin, CHECKS)
    self.assertEqual(account.todo(), [task for task in PLAN if task != CHECKS])

  def test_what_is_still_to_do(self):
    account = self.account()
    self.assertEqual((account.todo(), account.todo([RUBRIC, CHECKS])), (list(PLAN), [t for t in PLAN if t in (RUBRIC, CHECKS)]))
    self.refused("unknown_task", account.todo, [CHECKS, "no-such-task"])
    account.begin(CHECKS)
    account.reserve(CHECKS, "solver", "r1", 1_000, 100)
    account.end(CHECKS, cut=True)
    self.assertEqual(account.todo([RUBRIC, CHECKS]), [RUBRIC])
    self.refused("complete", account.todo, [CHECKS])

  def test_a_campaign_that_has_stopped_starts_nothing(self):
    account = self.account()
    account.halt("no_price", "Google counted tokens that have no price here")
    self.refused("no_price", account.begin, CHECKS)
    self.refused("no_price", account.todo)
    self.assertEqual(account.phase(CHECKS), "new")

  def test_a_lost_or_damaged_account(self):
    self.refused("no_account", Account, self.path)
    with open(self.path, "wb") as f:
      f.write(b"not a database, but as long as one would be" * 40)
    self.refused("no_account", Account, self.path)
    self.refused("account_exists", self.account)

  def test_a_finished_task_is_not_run_again(self):
    account = self.account()
    account.begin(BOTH)
    self.refused("one_at_a_time", account.begin, CHECKS)
    self.spend(account, BOTH, "solver", "r1", 300_000_000)
    account.end_solver(BOTH)
    self.refused("started_before", account.begin, BOTH)
    self.refused("started_before", account.begin, BOTH, again=True)
    account.end(BOTH)
    self.refused("started_before", account.begin, BOTH, again=True)
    self.refused("wrong_phase", account.reserve, BOTH, "judge", "j1", 0, 1)  # a second grading finds no open account

  def test_a_copy_on_another_machine(self):
    account = self.account()
    account.begin(CHECKS)
    self.spend(account, CHECKS, "solver", "r1", 300_000_000)
    account.reserve(CHECKS, "solver", "r2", 1_000, 1_000)
    saved = json.loads(json.dumps(account.dump()))
    self.refused("account_exists", Account.restore, self.path, saved)
    there = Account.restore(self.path + ".2", saved, clock=lambda: self.now)
    self.assertEqual(there.report()["tasks"][CHECKS]["solver"]["requests"], {"settled": 1, "unknown": 1})
    self.assertEqual(there.report()["tasks"][CHECKS]["satang_held"], account.report()["tasks"][CHECKS]["satang_held"])
    saved["tables"]["request"][0]["actual"] = 1
    self.refused("no_account", Account.restore, self.path + ".3", saved)
    self.refused("no_account", Account.restore, self.path + ".3", {})

  def test_an_older_copy_gives_no_money_back(self):
    account, there = self.account(), self.path + ".2"
    for task in (CHECKS, RUBRIC):
      account.begin(task)
      self.spend(account, task, "solver", task, 300_000_000)
      account.end(task)
      if task == CHECKS:
        older = account.dump()
    self.refused("old_account", Account.restore, there, older, started=[CHECKS, RUBRIC])
    self.refused("old_account", Account.restore, there, account.dump(), started=["a-task-of-no-plan"])
    self.assertFalse(os.path.exists(there))
    self.assertEqual(Account.restore(there, account.dump(), started=[CHECKS, RUBRIC]).phase(RUBRIC), "closed")

  def test_a_copy_says_whose_run_it_was(self):
    account = self.account()
    self.assertNotIn("task", account.dump())
    self.assertEqual(account.dump(CHECKS)["task"], CHECKS)
    self.assertEqual(account.dump(CHECKS)["sha256"], account.dump()["sha256"])
    self.refused("unknown_task", account.dump, "none")

  def test_what_the_solver_left_behind(self):
    account = self.account()
    account.begin(RUBRIC)
    upper = account.reserve(RUBRIC, "solver", "r1", 1_000, 100)
    self.refused("requests_out", account.end_solver, RUBRIC)
    account.end_solver(RUBRIC, cut=True)
    self.assertEqual(account.phase(RUBRIC), "judge")
    self.assertEqual(account.report()["tasks"][RUBRIC]["solver"]["nano_usd_unknown"], upper)
    account.reserve(RUBRIC, "judge", "j1", 1_000, 100)
    account.outcome("r1", "settled", {"prompt": 1_000, "cached": 0, "completion": 10})  # it ended after all
    self.assertEqual(account.report()["tasks"][RUBRIC]["solver"]["nano_usd"], 1_000 * 750 + 10 * 3_750)

  def test_two_processes_at_once(self):
    """B03: each request fits, both together do not, and only one is accepted."""
    account = self.account()
    account.begin(CHECKS)
    results = multiprocessing.get_context("fork").Queue()
    prompt, output = tokens(600_000_000)
    workers = [multiprocessing.get_context("fork").Process(target=race, args=(self.path, f"r{i}", prompt, output, results)) for i in range(6)]
    for w in workers:
      w.start()
    got = sorted(str(results.get(timeout=30)[1]) for _ in workers)
    for w in workers:
      w.join()
    self.assertEqual(got, ["600000000"] + ["later"] * 5)


class MappingTest(AccountCase):
  """B09: the kit's list has to be the one the money was given for."""

  def test_other_tasks_or_gradings(self):
    rows = [(name, t.grading) for name, t in PLAN.items()]
    swapped = [(name, "rubric" if name == CHECKS else grading) for name, grading in rows]
    for wrong in (rows[1:], rows + [("a-new-task", "checks")], rows + rows[:1], swapped, [(n, "" if n == BOTH else g) for n, g in rows],
                  [(n, "checks" if n == RUBRIC else g) for n, g in rows]):
      with self.subTest(n=len(wrong)):
        self.refused("bad_tasks", budget.check_plan, dev_set(wrong))
    either = [(n, {"rubric": "checks-judge", "checks-judge": "rubric"}.get(g, g)) for n, g in rows]
    self.assertEqual(budget.check_plan(dev_set(either)), PLAN, "both need a judge, so the money is the same")

  def test_the_last_message_says_nothing_of_the_judge(self):
    text = dev_set()
    self.assertEqual(budget.check_plan(text.replace("final_message: true", "final_message: false")), PLAN)

  def test_unknown_names(self):
    account = self.account()
    self.refused("unknown_task", account.begin, "no-such-task")
    self.refused("unknown_task", account.reserve, "no-such-task", "solver", "r1", 0, 1)
    account.begin(BOTH)
    self.refused("no_bound", account.reserve, BOTH, "reviewer", "r1", 0, 1)
    self.refused("unknown_request", account.outcome, "r9", "unknown")

  def test_the_command_line(self):
    listing = os.path.join(self.folder.name, "dev_set.yaml")
    with open(listing, "w", encoding="utf-8") as f:
      f.write(dev_set())
    def run(*argv):
      out = io.StringIO()
      with contextlib.redirect_stdout(out):
        code = budget.main(list(argv))
      return code, out.getvalue()
    self.assertEqual(run("check", "--dev-set", listing), (0, "29 tasks, 1302.07 baht for solvers and 136.00 for judges, 11.93 in the pool, 150.00 shared\n"))
    self.assertEqual(run("check", "--dev-set", listing, "--shared", "180.00")[0], 1)
    self.assertEqual(run("check", "--dev-set", listing, "--shared", "100.00")[1][-15:], ", 150.00 shared\n"[-15:], "never less than the plan says")
    self.assertEqual(run("check", "--dev-set", listing, "--rate", "40")[0], 1, "40 is no amount such as 40.00")
    self.assertEqual(run("report", self.path)[0], 1, "no account is not an empty account")
    opened = ("open", self.path, "--dev-set", listing, "--campaign", "c1")
    code, told = run(*opened, "--started", CHECKS)
    self.assertEqual((code, "the account is missing" in told), (1, True), told)
    self.assertFalse(os.path.exists(self.path))
    self.assertEqual(run(*opened, "--started", "")[0], 0)
    self.assertEqual(run("open", self.path + ".3", "--dev-set", listing, "--campaign", "c3", "--scheme", "second")[0], 0)
    told = json.loads(run("report", self.path + ".3")[1])
    self.assertEqual((told["model"], told["judge"], told["total"], told["shared"], told["mode"]), (*budget.SCHEMES["second"][:4], "mock"))
    copy = json.dumps(json.loads(run("dump", self.path, "--task", CHECKS)[1]))
    for started, code in ((CHECKS, 1), ("", 0)):
      with unittest.mock.patch("sys.stdin", io.StringIO(copy)):
        self.assertEqual(run("restore", self.path + ".2", "--started", started)[0], code)

  def test_a_task_is_closed_after_its_processes(self):
    account = self.account()
    def close(task, *graded):
      out = io.StringIO()
      with contextlib.redirect_stdout(out):
        self.assertEqual(budget.main(["close", self.path, "--task", task, *graded]), 0)
      return out.getvalue().strip()
    self.assertEqual(close(CHECKS), f"{CHECKS}: new, graded: no", "it never came to a request, so it may start")
    account.begin(CHECKS)
    upper = account.reserve(CHECKS, "solver", "r1", 1_000, 100)
    self.assertEqual((close(CHECKS), close(CHECKS, "--graded", "yes")), (f"{CHECKS}: closed, graded: no", f"{CHECKS}: closed, graded: yes"))
    self.assertEqual(account.report()["tasks"][CHECKS]["solver"]["nano_usd_unknown"], upper, "what was out is kept in full")
    account.begin(RUBRIC)

  def test_when_the_next_task_waits_for_a_person(self):
    account = self.account()

    def told(task):
      out = io.StringIO()
      with contextlib.redirect_stdout(out):
        code = budget.main(["trouble", self.path, "--task", task])
      self.assertEqual(code, int("::error::" in out.getvalue()))
      return out.getvalue()

    def run(task, spent, graded, **unknown):
      account.begin(task)
      if spent:
        self.spend(account, task, "solver", f"{task}-1", spent)
      for name, nusd in unknown.items():
        account.reserve(task, "solver", f"{task}-{name}", *tokens(nusd))
      account.end(task, cut=True)
      if account.phase(task) == "closed":
        account.grade(task, graded)
      return told(task)

    tasks = [name for name, t in PLAN.items() if t.solver == 4_200]
    self.assertIn("may start", run(tasks[0], 300_000_000, True, lost=510_000_000))
    self.assertIn("no call of the solver", run(tasks[1], 0, False))
    self.assertIn("no call of the solver", run(tasks[2], 0, False, lost=300_000_000), "nothing that was sent came back")
    self.assertIn("more than half", run(tasks[3], 300_000_000, True, lost=540_000_000))
    self.assertIn("may start", run(tasks[4], 300_000_000, False), "one task without a grade is no reason")
    self.assertIn("two tasks in a row", run(tasks[5], 300_000_000, False))
    self.assertIn("may start", run(tasks[6], 300_000_000, True))
    self.assertIn("may start", run(tasks[7], 300_000_000, False), "not in a row")
    account.refused(tasks[7], "solver", "provider_stop")
    self.assertIn("takes no more calls", told(tasks[7]))
    account.halt("cap_breach", "a request cost more than its bound")
    self.assertIn("cap_breach", told(tasks[6]))

  def test_the_account_holds_no_text(self):
    account = self.account()
    with contextlib.closing(sqlite3.connect(self.path)) as db:
      names = {row[1] for table in budget.TABLES for row in db.execute(f"pragma table_info({table})")}
    self.assertFalse(names & {"prompt_text", "answer", "body", "key", "rubric"})
    report = account.report()
    self.assertEqual((report["mode"], report["status"], len(report["not_started"])), ("mock", "OFFLINE", 29))


class ReplayTest(AccountCase):
  """B08, on a made-up trace: the runs it was tried on are not public. A run that
  is over, charged on paper: where it would have ended, and with which files."""

  BOUND = 20_000 * 750 + 4_000 * 750 + 1_000 * 3_750  # the most a call below is taken to cost: 0.02175 dollars

  def replay(self, *events, task=CHECKS, **settings):
    lines = ["a line of the server's own log"] + [f"INFO TRACE {json.dumps(e)}" for e in events] + ["TRACE {cut off"]
    return budget.replay(lines, task, PLAN, **{"density": 2, "room": 1_000, "when": DECEMBER, **settings})

  @staticmethod
  def call(at, prompt=10_000, completion=1_000, **more):
    return {"ev": "call", "t": at, "dur_s": 5, "prompt_tokens": prompt, "cached_tokens": 0, "completion_tokens": completion, **more}

  @staticmethod
  def files(at, state):
    return {"ev": "deliverables", "t": at, "items": [[state, "/work/a.docx", "ok"]]}

  def test_where_it_stops_and_what_is_there(self):
    # a call costs 0.01125 dollars and the task has 1.05: the 93rd no longer fits with its bound
    calls = [self.call(10 * i) for i in range(1, 121)]
    out = self.replay(self.files(1, "missing"), *calls[:50], self.files(501, "present"), *calls[50:], self.files(1201, "newer"))
    fits = (1_050_000_000 - self.BOUND) // 11_250_000 + 1
    self.assertEqual((out["calls"], out["accepted"], out["stop"]), (120, fits, {"call": fits + 1, "sec": 10 * (fits + 1) - 5, "why": "task_budget_exhausted"}))
    self.assertEqual(out["nano_usd"], {"known": fits * 11_250_000, "unknown": 0})
    self.assertEqual(out["files"], [{"path": "/work/a.docx", "state": "present"}], "a file that came after the stop is not there")
    self.assertEqual(out["score_after_the_stop"], "NOT EVALUATED")

  def test_a_prompt_that_grows_is_bounded_by_the_last_one(self):
    prompts = [10_000 + 100 * i for i in range(2_000)]
    out = self.replay(*[self.call(10 * i, prompt=p, completion=100, cached_tokens=p - 200) for i, p in enumerate(prompts, 1)])
    spent = [200 * 750 + (p - 200) * 75 + 100 * 3_750 for p in prompts]
    # each call: the tokens of the last one, 100 new ones of 2 bytes, and the answer; nothing is known before the first
    bounds = [(size + 4_000) * 750 + 1_000 * 3_750 for size in [prompts[0] * 2, *[p + 200 for p in prompts[:-1]]]]
    fits = next(n for n in range(len(prompts)) if sum(spent[:n]) + bounds[n] > 1_050_000_000)
    self.assertEqual((out["accepted"], out["stop"]["why"]), (fits, "task_budget_exhausted"))

  def test_a_run_that_fits(self):
    out = self.replay(self.call(10), {"ev": "deliverable_seen", "t": 11, "path": "/work/b.json"}, self.call(20, 100, 10))
    self.assertEqual((out["accepted"], out["stop"], out["files"]), (2, None, [{"path": "/work/b.json", "state": "present"}]))

  def test_what_the_trace_does_not_know_is_kept_in_full(self):
    late = {"ev": "review", "t": 30, "dur_s": 95, "result": "failed: TimeoutError: no answer"}
    out = self.replay(self.call(10), self.call(20, completion=None), late, {"ev": "retry", "t": 40}, {"ev": "review", "t": 50, "result": "clean"})
    self.assertEqual(out["nano_usd"], {"known": 11_250_000, "unknown": 3 * self.BOUND})
    self.assertEqual((out["calls"], out["accepted"]), (2, 2), "the two that are no calls of their own in the trace are not counted as such")

  def test_from_the_command_line(self):
    paths = [os.path.join(self.folder.name, name) for name in ("dev_set.yaml", "serve.log")]
    for path, text in zip(paths, (dev_set(), "TRACE " + json.dumps(self.call(10)) + "\n")):
      with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
      self.assertEqual(budget.main(["replay", paths[1], "--task", CHECKS, "--dev-set", paths[0]]), 0)
    self.assertEqual(json.loads(out.getvalue())["accepted"], 1)


if __name__ == "__main__":
  unittest.main()
