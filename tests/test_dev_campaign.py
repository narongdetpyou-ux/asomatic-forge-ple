# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""E08: 29 tasks rehearsed with made-up results and a stop halfway. What is
there, what is missing, what is there twice, and that rehearsals stay apart
(tools/dev_campaign.py), with one account for all tasks (tools/dev_budget.py)."""

import contextlib
import io
import json
import os
import tempfile
import unittest
import unittest.mock

import rig  # pylint: disable=unused-import  # skips on a bare Python
import dev_budget as budget  # pylint: disable=g-bad-import-order
import dev_campaign as campaign
from dev_budget import Account, Refused

TASKS = list(budget.plan())
FIRST = "backfeed-energization-reply"


class CampaignCase(unittest.TestCase):

  def setUp(self):
    folder = tempfile.TemporaryDirectory()
    self.addCleanup(folder.cleanup)
    self.out, self.runs = os.path.join(folder.name, "out"), os.path.join(folder.name, "runs")
    os.mkdir(self.runs)
    self.dev_set = os.path.join(folder.name, "dev_set.yaml")
    with open(self.dev_set, "w", encoding="utf-8") as f:
      f.write("tasks:\n" + "".join(f"  - id: {name}\n    grading: {t.grading}\n" for name, t in budget.plan().items()))
    self.n = 0

  def export(self, task, score=0.25, mode="live", tree="t1", results=True, **more):
    """What the workflow leaves behind for one run. Returns its folder."""
    self.n += 1
    folder = os.path.join(self.out, str(self.n))
    os.makedirs(os.path.join(folder, "run"))
    files = {"ledger.jsonl": {"ev": "start", "campaign": "c1", "task": task, **({"mode": mode} if mode else {})}}
    if results:
      files["run/results.json"] = {"complete": score is not None, "model": "m", "tasks_revision": "d1", "judge_model": "j", **more,
                                   "tasks": [{"id": task, "score": score, "measured": score is not None}]}
      files["run/export.json"] = {"dev_set": "s1", "harness": {"tree": tree}}
    for name, content in files.items():
      with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(json.dumps(content) + "\n")
    return folder

  def keep(self, task, **how):
    return campaign.keep(self.export(task, **how), self.runs)

  def state(self):
    return campaign.report(campaign.gather(self.runs), TASKS)

  def refused(self, code, call, *args):
    with self.assertRaises(Refused) as caught:
      call(*args)
    self.assertEqual(caught.exception.code, code, str(caught.exception))

  @staticmethod
  def content(folder):
    out = {}
    for root, _, names in os.walk(folder):
      for name in names:
        with open(os.path.join(root, name), "rb") as f:
          out[os.path.relpath(os.path.join(root, name), folder)] = f.read()
    return out


class RehearsalTest(CampaignCase):

  def test_29_tasks_with_a_stop_halfway(self):
    account = Account.create(os.path.join(self.out + ".db"), "c1", "aistudio", "gemini-3.8-flash", budget.plan(), live=True, clock=lambda: 1_797_940_800)

    def run(task, results=True):
      self.assertEqual(campaign.next_task(self.state()), task)
      account.begin(task)
      account.reserve(task, "solver", f"{task}-1", 1_000, 100)
      if not results:  # the machine is gone: no settling, no result
        return self.keep(task, results=False)
      account.outcome(f"{task}-1", "settled", {"prompt": 1_000, "cached": 0, "completion": 10})
      account.end(task)
      return self.keep(task, score=0.5)

    first = run(TASKS[0])
    before = self.content(first)
    for task in TASKS[1:14]:
      run(task)
    run(TASKS[14], results=False)

    state = self.state()
    self.assertEqual((len(state["measured"]), list(state["no_result"]), state["missing"]), (14, [TASKS[14]], TASKS[15:]))
    self.assertEqual((state["mean_of_measured"], state["dev_score"]), (0.5, "NOT EVALUATED"), "half a set has no score, and the cut run is no zero")
    self.refused("no_result", campaign.next_task, state)

    # the account of the cut task still holds its request in full, and it gets no second budget
    self.refused("started_before", account.begin, TASKS[14])
    account.begin(TASKS[14], again=True)
    account.end(TASKS[14])
    held = account.report()["tasks"][TASKS[14]]["solver"]
    self.assertEqual((held["requests"], held["nano_usd_unknown"]), ({"unknown": 1}, 1_000 * 750 + 100 * 3_750))

    # a person has looked at it and put it away: the rest goes on, and the first results are as they were
    os.rename(os.path.join(self.runs, os.path.basename(state["no_result"][TASKS[14]][0])), os.path.join(self.out, "cut"))
    self.keep(TASKS[14], score=0.0)
    for task in TASKS[15:]:
      run(task)
    state = self.state()
    self.assertEqual((len(state["measured"]), state["missing"], state["twice"], state["mixed"]), (29, [], {}, {}))
    self.assertAlmostEqual(state["dev_score"], 28 * 0.5 / 29, places=5)
    self.refused("complete", campaign.next_task, state)
    self.assertEqual(self.content(first), before)
    self.assertEqual(len(account.report()["tasks"]), 29)

  def test_the_first_task_is_the_one_that_was_agreed(self):
    self.assertEqual((TASKS[0], campaign.next_task(self.state())), (FIRST, FIRST))

  def test_rehearsals_never_count(self):
    for task in TASKS:
      self.keep(task, mode="mock", score=1.0)
    state = self.state()
    self.assertEqual((state["measured"], len(state["missing"]), len(state["rehearsals"])), ({}, 29, 29))
    self.assertEqual((state["mean_of_measured"], state["dev_score"]), ("NOT EVALUATED", "NOT EVALUATED"))
    self.assertEqual(campaign.next_task(state), FIRST, "a rehearsal does not use a task up")

  def test_a_run_that_does_not_say_what_it_was(self):
    path = self.keep(FIRST, mode=None)
    state = self.state()
    self.assertEqual((state["measured"], state["unclear"]), ({}, [os.path.basename(path)]))
    self.refused("unclear", campaign.next_task, state)


class SetTest(CampaignCase):

  def test_two_runs_of_a_task_are_named_and_not_chosen_from(self):
    paths = [self.keep(FIRST, score=0.1), self.keep(FIRST, score=0.9)]
    state = self.state()
    self.assertNotEqual(*paths)
    self.assertEqual((state["measured"], state["twice"]), ({}, {FIRST: [os.path.basename(p) for p in paths]}))
    self.refused("twice", campaign.next_task, state)

  def test_results_that_do_not_belong_together(self):
    for field, how in (("harness", {"tree": "t2"}), ("model", {"model": "n"}), ("dataset", {"tasks_revision": "d2"}), ("judge", {"judge_model": "k"}),
                       ("dataset", {"tasks_revision": None})):
      with self.subTest(field=field, how=how):
        for name in os.listdir(self.runs):
          os.rename(os.path.join(self.runs, name), os.path.join(self.out, f"old-{self.n}-{name}"))
        self.keep(TASKS[0])
        self.keep(TASKS[1], **how)
        state = self.state()
        self.assertEqual(list(state["mixed"]), [field])
        self.assertEqual(state["dev_score"], "NOT EVALUATED")
        self.refused("mixed", campaign.next_task, state)

  def test_two_campaigns_make_no_score(self):
    self.keep(TASKS[0])
    folder = self.export(TASKS[1])
    with open(os.path.join(folder, "ledger.jsonl"), "w", encoding="utf-8") as f:
      f.write(json.dumps({"ev": "start", "campaign": "c9", "task": TASKS[1], "mode": "live"}) + "\n")
    campaign.keep(folder, self.runs)
    state = self.state()
    self.assertEqual((state["mixed"], state["dev_score"]), ({"campaign": {"c1": [TASKS[0]], "c9": [TASKS[1]]}}, "NOT EVALUATED"))
    self.refused("mixed", campaign.next_task, state)

  def test_a_task_that_was_not_graded_is_no_zero(self):
    self.keep(TASKS[0], score=None)
    self.keep(TASKS[1], score=0.0)
    state = self.state()
    self.assertEqual((list(state["no_result"]), state["measured"][TASKS[1]]["score"], state["mean_of_measured"]), ([TASKS[0]], 0.0, 0.0))

  def test_a_task_of_another_list(self):
    self.keep("no-such-task")
    self.assertEqual((self.state()["other_tasks"], self.state()["measured"]), (["no-such-task"], {}))


class CostTest(CampaignCase):

  def test_what_a_task_took_as_billed_and_at_the_locked_prices(self):
    account = Account.create(self.out + ".db", "c1", "aistudio", "gemini-3.8-flash", budget.plan(), live=True, clock=lambda: 1_797_940_800)
    usage = {"prompt": 1_000_000, "cached": 800_000, "completion": 20_000}

    def run(task, unknown=False):
      account.begin(task)
      account.reserve(task, "solver", f"{task}-1", 1_000_000, 32_000)
      account.outcome(f"{task}-1", "settled", usage)
      if unknown:
        account.reserve(task, "solver", f"{task}-2", 1_000, 100)
        account.outcome(f"{task}-2", "unknown")
      account.end_solver(task)
      if budget.plan()[task].grading != "checks":
        account.reserve(task, "judge", f"{task}-j", 10_000, 1_000)
        account.outcome(f"{task}-j", "settled", {"prompt": 10_000, "cached": 0, "completion": 1_000})
        account.end(task)
      folder = self.export(task, score=0.5)
      os.remove(os.path.join(folder, "ledger.jsonl"))
      with open(os.path.join(folder, "account.json"), "w", encoding="utf-8") as f:
        json.dump(account.dump(task), f)
      campaign.keep(folder, self.runs)

    run(TASKS[0])
    run("roof-deck-design", unknown=True)
    state = self.state()
    self.assertEqual(state["measured"][TASKS[0]]["used"], {
        "requests": 1, **usage, "locked_usd": 0.57, "billed_usd": 0.285, "judge_billed_usd": 0.01125, "unknown_requests": 0})
    second = state["measured"]["roof-deck-design"]["used"]
    self.assertEqual((second["requests"], second["locked_usd"], second["judge_billed_usd"], second["unknown_requests"]), (1, 0.57, 0.0, 1),
                     "each run counts its own task only")
    self.assertEqual(state["mean_locked_usd"], 0.57)
    self.keep(TASKS[1])
    self.assertEqual(self.state()["mean_locked_usd"], "NOT EVALUATED", "a run without an account has no cost, which is not zero")


class CarryTest(CampaignCase):
  """The account on its way from one job on GitHub to the next."""

  @staticmethod
  def listed(*names, campaign="c1", **more):
    return [{"id": i, "name": name.replace("*", campaign), "created_at": f"2026-12-22T10:{i:02}:00Z", "expired": False, "own": True, **more} for i, name in enumerate(names, 1)]

  def test_the_newest_account_goes_on(self):
    names = ("claim-*-a", "account-*-a", "claim-*-b", "account-*-b", "ple-run-7")
    self.assertEqual(campaign.account_to_use(self.listed(*names), "c1"), 4)
    self.assertEqual(campaign.account_to_use(self.listed(*names)[::-1], "c1"), 4, "in whatever order they are listed")
    self.assertIsNone(campaign.account_to_use(self.listed(*names), "c2"), "another campaign has its own money")
    self.assertIsNone(campaign.account_to_use([], "c1"))
    again = self.listed(*names, "claim-*-a", "account-*-a")
    self.assertEqual(campaign.account_to_use(again, "c1"), 7, "a task whose first run never came to a model call")

  def test_when_nothing_may_start(self):
    for names in (("claim-*-a",), ("claim-*-a", "account-*-a", "claim-*-b"), ("claim-*-a", "account-*-a", "claim-*-a"), ("account-*-a",)):
      with self.subTest(names=names):
        self.refused("no_account", campaign.account_to_use, self.listed(*names), "c1")
    self.refused("no_account", campaign.account_to_use, self.listed("claim-*-a", "account-*-a", expired=True), "c1")

  def test_a_fork_cannot_hand_in_an_account(self):
    own, fork = self.listed("claim-*-a", "account-*-a"), self.listed("claim-*-z", "account-*-z", "claim-*-b", own=False)
    self.assertEqual(campaign.account_to_use([*own, *[{**a, "id": a["id"] + 10, "created_at": "2026-12-23T00:00:00Z"} for a in fork]], "c1"), 2)
    self.assertIsNone(campaign.account_to_use(fork, "c1"))

  def test_the_command_line_tells_an_error_from_a_new_campaign(self):
    path = os.path.join(self.runs, "artifacts.jsonl")
    def run(*names):
      with open(path, "w", encoding="utf-8") as f:
        f.writelines(json.dumps(a) + "\n" for a in self.listed(*names))
      out, err = io.StringIO(), io.StringIO()
      with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = campaign.main(["account", path, "--campaign", "c1"])
      return code, out.getvalue().strip(), "::error::" in err.getvalue()
    self.assertEqual(run(), (0, "", False))
    self.assertEqual(run("claim-*-a", "account-*-a"), (0, "2", False))
    self.assertEqual(run("claim-*-a"), (1, "", True), "an error never looks like a campaign that has not begun")


class FolderTest(CampaignCase):

  def test_a_copy_that_was_cut_is_no_run(self):
    source = self.export(FIRST)
    with unittest.mock.patch("shutil.copytree", side_effect=OSError("disk full")), self.assertRaises(OSError):
      campaign.keep(source, self.runs)
    self.assertEqual(self.state()["measured"], {})

  def test_what_is_no_run(self):
    empty = os.path.join(self.out, "empty")
    os.makedirs(empty)
    self.refused("no_run", campaign.keep, empty, self.runs)
    both = self.export(FIRST)
    os.makedirs(os.path.join(both, "again"))
    with open(os.path.join(both, "again", "results.json"), "w", encoding="utf-8") as f:
      f.write("{}")
    self.refused("two_results", campaign.keep, both, self.runs)

  def test_a_run_of_the_budget_gateway(self):
    account = Account.create(os.path.join(self.out + ".db"), "c2", "aistudio", "gemini-3.8-flash", budget.plan(), live=True, clock=lambda: 1_797_940_800)
    def leaves(task, **how):
      folder = self.export(task, **how)
      os.remove(os.path.join(folder, "ledger.jsonl"))
      with open(os.path.join(folder, "account.json"), "w", encoding="utf-8") as f:
        json.dump(account.dump(task), f)
      return campaign.keep(folder, self.runs)
    self.assertIn("c2_live_" + FIRST, leaves(FIRST, score=0.4))
    self.assertEqual(self.state()["measured"][FIRST]["score"], 0.4)
    self.assertEqual(self.state()["no_result"], {})
    # a run whose machine died has its account and no result: that is no task still to run
    path = leaves(TASKS[1], results=False)
    state = self.state()
    self.assertEqual((state["no_result"], state["missing"]), ({TASKS[1]: [os.path.basename(path)]}, TASKS[2:]))
    self.refused("no_result", campaign.next_task, state)

  def test_from_the_command_line(self):
    def run(*argv):
      out = io.StringIO()
      with contextlib.redirect_stdout(out):
        code = campaign.main(list(argv))
      return code, out.getvalue().strip()
    code, path = run("keep", self.export(FIRST), self.runs)
    self.assertEqual((code, os.path.dirname(path)), (0, self.runs))
    self.assertEqual(run("next", self.runs, "--dev-set", self.dev_set), (0, TASKS[1]))
    code, text = run("report", self.runs, "--dev-set", self.dev_set)
    self.assertEqual((code, list(json.loads(text)["measured"])), (0, [FIRST]))
    self.assertEqual(run("next", self.runs, "--dev-set", self.runs)[0], 1)

  def test_a_campaign_with_tasks_of_its_own(self):
    own = list(budget.SCHEMES["again"].tasks)
    def run(command):
      out = io.StringIO()
      with contextlib.redirect_stdout(out):
        code = campaign.main([command, self.runs, "--dev-set", self.dev_set, "--scheme", "again"])
      return code, out.getvalue().strip()
    self.keep(FIRST)
    self.keep(own[0], score=0.4)
    code, text = run("report")
    state = json.loads(text)
    self.assertEqual((code, list(state["measured"]), state["missing"], state["other_tasks"]), (0, own[:1], own[1:], [FIRST]))
    self.assertEqual(run("next"), (0, own[1]))
    for task in own[1:]:
      self.keep(task, score=0.4)
    state = json.loads(run("report")[1])
    self.assertEqual((state["missing"], state["mean_of_measured"], state["dev_score"]), ([], 0.4, "NOT EVALUATED"), "12 tasks are not the dev set")


if __name__ == "__main__":
  unittest.main()
