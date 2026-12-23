# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The agent's own check of its files (owncheck.py): what its output says, what the
model is told of it and when, by itself and inside a run with real bash."""

import asyncio
import json
import subprocess
import tempfile
import time
import types
import unittest
from pathlib import Path
from unittest import mock

import rig
from test_evidence_run import BOTH, DONE, MEMO, TABLE, RunTest, gateway, save

import forge  # pylint: disable=g-bad-import-order
import harness  # pylint: disable=g-bad-import-order
import owncheck  # pylint: disable=g-bad-import-order
from owncheck import OwnCheck, Run

NAME = "calc/check.py"


class CountTest(unittest.TestCase):

  def test_what_says_how_many(self):
    for text, want in (
        ("ok\nMISSES 3", (3, None)),
        ("MISSES 0\nTOTAL 1,234.50", (0, 1234.5)),
        ("** Total misses: 12 **\nTOTAL: $ 88,000.50", (12, 88000.5)),
        ("MISSES 0\nTOTAL = 45.2 t", (0, 45.2)),
        ("MISSES 0\nTotal checks: 240\nTOTAL A992 steel, t: 45\nTOTAL concrete (m3): 45.2", (0, None)),  # which number is it?
        ("number of misses = 1,204", (1204, None)),
        ("4 misses in 38 items", (4, None)),
        ("MISSES 7\n...\nMISSES 2", (2, None)),  # the last one counts
        ("TOTAL -3.5e2 kg\nMISSES 0", (0, -350.0)),
        ("print(f'MISSES {len(misses)}')", (None, None)),  # its source, not its output
        ("near misses were 3", (None, None)),
        ("Subtotal 5\nW01 misses its limit", (None, None)),
        ("", (None, None)),
    ):
      with self.subTest(text):
        self.assertEqual(owncheck.count(text), want)


class CommandTest(unittest.TestCase):
  """The command in a real shell."""

  def setUp(self):
    self.root = Path(tempfile.mkdtemp(prefix="own_"))

  def script(self, folder, code):
    path = self.root / folder / NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(code)
    return path

  def run_it(self, seconds=20, since=""):
    began = time.monotonic()
    done = subprocess.run(["bash", "-c", owncheck.command(str(self.root), seconds, since)], capture_output=True, text=True, timeout=60, check=False)
    self.took = time.monotonic() - began
    return owncheck.read(done.stdout, seconds)

  def test_no_script(self):
    self.assertEqual(self.run_it(), Run("", there=False))
    self.assertEqual(owncheck.read("", 5), Run("", failed="gave nothing back within 5 seconds", slow=True))

  def test_a_script_of_the_project_is_not_the_agents(self):
    self.script("project", "print('MISSES 1')")
    time.sleep(0.02)
    mark = self.root / "start mark"
    mark.write_text("")
    self.assertFalse(self.run_it(since=str(mark)).there)
    self.assertEqual(self.run_it(since="/no/such/mark").misses, 1)
    time.sleep(0.02)
    self.script("", "print('MISSES 2')")
    self.assertEqual(self.run_it(since=str(mark)).misses, 2)

  def test_a_copy_that_was_kept_is_not_the_one(self):
    self.script("", "print('MISSES 7')")
    time.sleep(0.02)
    self.script("keep", "print('MISSES 0')")
    self.assertEqual(self.run_it().misses, 7, "the one nearest to the root, though the copy is newer")

  def test_a_process_that_it_leaves_behind(self):
    self.script("", "import subprocess\nsubprocess.Popen(['sleep', '20'])\nprint('MISSES 3')")
    self.assertEqual((self.run_it().misses, self.took < 5), (3, True))

  def test_it_runs_beside_calc_wherever_that_is(self):
    self.script("project a/work", "import os\nprint('W7 drop 3.4 over 3.0')\nprint('MISSES', 1)\nprint('TOTAL', len(os.listdir('.')))\nraise SystemExit(1)\n")
    self.assertEqual(self.run_it(), Run("W7 drop 3.4 over 3.0\nMISSES 1\nTOTAL 1", 1, 1.0, ""), "an exit code of 1 is no error when there is a count")

  def test_the_newest_of_two(self):
    self.script("a", "print('MISSES 1')")
    time.sleep(0.02)
    self.script("b", "print('MISSES 2')")
    self.assertEqual(self.run_it().misses, 2)

  def test_hidden_folders_are_not_the_agents(self):
    self.script(".cache", "print('MISSES 1')")
    self.assertFalse(self.run_it().there)

  def test_what_goes_wrong(self):
    self.script("", "import nothing_here")
    run = self.run_it()
    self.assertIn("ModuleNotFoundError", run.text)
    self.assertEqual((run.misses, run.failed), (None, f"stopped with exit code 1 (run in {self.root})"))
    self.script("", "print('all fine')")
    self.assertEqual(self.run_it().failed, "printed no line MISSES <number>")
    self.script("", "import time\nprint('W1', flush=True)\ntime.sleep(30)")
    run = self.run_it(1)
    self.assertEqual((run.failed, run.text, run.slow), ("did not end within 1 seconds", "W1", True))
    self.script("", "print(input())")
    self.assertIn("EOFError", self.run_it().text, "it cannot wait for somebody to type")

  def test_a_flood_of_output_keeps_the_count(self):
    self.script("", "print('x' * 99 + '\\n', end='') if False else None\nfor i in range(200000): print('row', i, 'misses its limit')\nprint('MISSES 200000')")
    run = self.run_it()
    self.assertEqual(run.misses, 200000)
    self.assertLess(len(run.text), 17000)
    self.script("", "while True: print('x' * 1000)")
    run = self.run_it(30)
    self.assertTrue(run.failed, "it is stopped at 100 MB")
    self.assertLess(self.took, 20)


class WordsTest(unittest.TestCase):
  """What the model is told."""

  def test_what_is_shown_has_its_beginning_and_its_end(self):
    text = "\n".join(f"W{i} drop over 3.0" for i in range(400)) + "\nMISSES 400"
    said = owncheck.shown(text)
    self.assertLess(len(said), owncheck.SHOWN + 80)
    self.assertTrue(said.startswith("W0 drop over 3.0\nW1 "))
    self.assertTrue(said.endswith("W399 drop over 3.0\nMISSES 400"))
    self.assertIn("characters are not shown here", said)
    self.assertEqual(owncheck.shown("MISSES 0"), "MISSES 0")

  def test_a_count_that_grows_or_stays(self):
    own = OwnCheck()
    first = own.take(Run("W1 over\nMISSES 1", 1))
    self.assertEqual(first, f"[harness] {NAME}, run on the files as they are saved now:\nW1 over\nMISSES 1")
    self.assertEqual(own.take(Run("W1 over\nMISSES 1", 1)), f"[harness] {NAME} prints the same as before the last change: MISSES 1.")
    self.assertTrue(own.take(Run("W1 over\nW2 over\nMISSES 2", 2)).endswith(
        "MISSES 2\nThat is worse than an earlier version, which had 1 misses. See what the last change did."))
    self.assertNotIn("worse", own.take(Run("W2 over\nMISSES 1", 1)), "as good as the best")
    self.assertNotIn("worse", own.take(Run("MISSES 0\nTOTAL 50", 0, 50.0)))
    self.assertIn("which had 0 misses and a total of 50.", own.take(Run("MISSES 0\nTOTAL 60", 0, 60.0)))

  def test_a_new_script_counts_anew(self):
    own = OwnCheck()
    own.take(Run("MISSES 0", 0))
    own.saw(f"cat > {NAME} <<'E'\nprint(1)\nE", "exit code 0\n")
    self.assertTrue(own.due)
    self.assertNotIn("worse", own.take(Run("W1 over\nMISSES 9", 9)), "a stricter script finds more, and no file got worse")

  def test_a_failure_is_told_once(self):
    own = OwnCheck()
    failed = Run("KeyError: 'Drop'", None, None, "stopped with exit code 1 (run in /app)")
    self.assertEqual(own.take(failed), f"[harness] {NAME} was run on the saved files and stopped with exit code 1 (run in /app):\nKeyError: 'Drop'\n"
                     "Put the script right: nothing else checks these files item by item.")
    self.assertEqual(own.take(failed), "")
    self.assertIn("KeyError: 'Size'", own.take(Run("KeyError: 'Size'", None, None, failed.failed)))
    self.assertIsNone(own.open(), "nothing is known of the files")

  def test_one_that_does_not_end_waits_for_another_script(self):
    own = OwnCheck()
    said = own.take(Run("", failed="did not end within 60 seconds", slow=True))
    self.assertTrue(said.endswith("item by item. It is run again once it has changed."), said)
    own.changed()
    self.assertTrue(own.slow)
    own.saw(NAME, "", "write_file")
    self.assertEqual((own.slow, own.due), (False, True))

  def test_a_check_that_changes_the_files(self):
    own, more = OwnCheck(), "\nIt also changed table.xlsx while it ran. A check only reads: take that out of the script."
    self.assertTrue(own.take(Run("MISSES 0", 0), "table.xlsx").endswith("MISSES 0" + more))
    failed = Run("KeyError", failed="stopped with exit code 1 (run in /app)")
    own.take(failed)
    self.assertEqual(own.take(failed, "table.xlsx"), f"[harness] {NAME} was run on the saved files." + more)

  def test_what_the_agent_ran_itself_is_not_run_again(self):
    for said, output, due in (
        (f"python3 calc/build.py && python3 {NAME}", "exit code 0\nMISSES 2", False),
        ("cd calc && python3 check.py", "exit code 0\nMISSES 2", False),
        ("cd calc 2>/dev/null; python3 check.py", "exit code 0\nMISSES 2", False),  # what is written is not the script
        (f"python3 calc/build.py > build.log && python3 {NAME}", "exit code 0\nMISSES 2", False),
        (f"python3 {NAME}; python3 calc/build.py", "exit code 0\nMISSES 2", True),  # the files came after the check
        (f"python3 {NAME}", "exit code 1\nKeyError", True),
        (f"cat {NAME}", "exit code 0\nprint('MISSES', n)", True),
        ("python3 calc/build.py", "exit code 0\nMISSES 2", True),  # another script's count
        ("python3 calc/precheck.py", "exit code 0\nMISSES 2", True),
    ):
      with self.subTest(said):
        own = OwnCheck()
        own.changed()
        own.saw(said, output)
        self.assertEqual(own.due, due)
        self.assertEqual(own.there, "/check.py" in said or " check.py" in said)

  def test_which_commands_change_the_script(self):
    for said, writes in ((f"cat > {NAME} <<'E'", True), (f"cat >> '/app/{NAME}' <<E", True), (f"tee {NAME} <<E", True), (f"sed -i 's/3/4/' {NAME}", True), (f"cp draft.py {NAME}", True),
                         (f"*** Update File: {NAME}", True), (f"open('{NAME}', 'w').write(x)", True), (f"python3 {NAME} > out.txt", False), (f"cat a.txt > b.txt; python3 {NAME}", False),
                         (f"cp a b && python3 {NAME}", False), (f"grep -n x {NAME}", False)):
      with self.subTest(said):
        own = OwnCheck()
        own.least = Run("MISSES 1", 1)
        own.saw(said, "exit code 0\n")
        self.assertEqual((own.least is None, own.due), (writes, writes))

  def test_the_first_misses_for_the_open_points(self):
    own = OwnCheck()
    own.saw(f"python3 {NAME}", "exit code 1\nW1 over\n\nW2 over\nTotal checks: 40\nPASS W3\nTOTAL 7\nMISSES 2")
    self.assertEqual(own.open(), (2, "W1 over; W2 over"))
    own.changed()
    self.assertIsNone(own.open(), "that was said of other files")

  def test_when_a_lower_total_is_asked_for(self):
    own = OwnCheck()
    own.take(Run("MISSES 0\nTOTAL 1250.5", 0, 1250.5))
    self.assertEqual(own.lower(0.71, "3 minutes"), "", "less than 30% of the run is left")
    self.assertIn("its total is 1,250.5. About 9 minutes are left.", own.lower(0.5, "9 minutes"))
    self.assertEqual(own.lower(0.5, "9 minutes"), "", "the total did not fall")
    own.take(Run("MISSES 1\nTOTAL 900", 1, 900.0))
    self.assertEqual(own.lower(0.5, "9 minutes"), "", "first the misses")
    own.take(Run("MISSES 0\nTOTAL 1000", 0, 1000.0))
    self.assertIn("total is 1,000.", own.lower(0.6, "7 minutes"))
    own.take(Run("MISSES 0\nTOTAL 900", 0, 900.0))
    self.assertEqual(own.lower(0.6, "7 minutes"), "", "twice at most")
    for run in (Run("MISSES 0", 0), Run("MISSES 0\nTOTAL 0", 0, 0.0)):
      own = OwnCheck()
      own.take(run)
      self.assertEqual(own.lower(0.1, "x"), "", "there is nothing to lower")


CHECK = """import csv
rows = list(csv.DictReader(open("output/table.csv")))
bad = [r for r in rows if float(r["Wall drift (in)"]) > {}]
for r in bad:
  print(r["Location"], "wall drift", r["Wall drift (in)"], "limit {}")
print("MISSES", len(bad))
print("TOTAL", sum(float(r["Wall drift (in)"]) for r in rows))
"""


class InARunTest(RunTest):
  """The check beside a scripted model: who runs it, and what comes with which result."""

  READ = ["cat inputs/soil_report.txt", "cat inputs/survey_log.txt"]

  def told(self):
    """The harness's words about the script, each with the number of the request that brought it."""
    out = {}
    for n, body in enumerate(self.model.bodies):
      for m in body["messages"][1:]:
        for part in str(m["content"]).split("[harness] ")[1:]:
          if NAME in part:
            out.setdefault(part.strip(), n)
    return out

  def test_each_new_version_is_checked(self):
    self.play(self.READ, BOTH, ["mkdir -p calc", save(NAME, CHECK.format(0.05, 0.05))], [save("output/table.csv", TABLE.format("0.044"))], DONE)
    said = self.told()
    asked, found, better = list(said)[:3]
    self.assertTrue(asked.startswith("A first version is saved, and nothing checks it yet."))
    self.assertEqual(found, f"{NAME}, run on the files as they are saved now:\nGrid A wall drift 0.057 limit 0.05\nMISSES 1\nTOTAL 0.057")
    self.assertEqual(better, f"{NAME}, run on the files as they are saved now:\nMISSES 0\nTOTAL 0.044")
    self.assertEqual(list(said.values())[:3], [2, 3, 4], "with the result of the command that made the version")

  def test_it_is_asked_for_once(self):
    self.play(self.READ, BOTH, [save("output/table.csv", TABLE.format("0.044"))], [save("output/table.csv", TABLE.format("0.043"))], DONE)
    [last] = [m["content"] for m in self.model.bodies[-1]["messages"] if m["role"] == "tool" and "nothing checks it yet" in str(m["content"])]
    self.assertEqual(str(last).count("nothing checks it yet"), 1)

  def test_a_version_written_with_the_other_tool(self):
    text = json.dumps({"path": "output/table.csv", "content": TABLE.format("0.044")})
    self.play(self.READ, ["mkdir -p calc", save(NAME, CHECK.format(0.05, 0.05)), *BOTH], lambda body: gateway(body, {"tool_calls": [{
        "index": 0, "id": "w1", "type": "function", "function": {"name": "write_file", "arguments": text}}]}, finish="tool_calls"), DONE)
    self.assertEqual([e["misses"] for e in rig.rescue_check.events("own")], [1, 0])

  def test_no_second_run_after_the_agents_own(self):
    self.play(self.READ, ["mkdir -p calc", save(NAME, CHECK.format(0.06, 0.06)), *BOTH, f"python3 {NAME}"], ["ls"], DONE)
    self.assertEqual(rig.rescue_check.events("own"), [])
    self.assertEqual([x for x in self.told() if "run on the files" in x], [])

  def test_what_it_still_finds_goes_into_the_fix_round(self):
    fixed = save("output/table.csv", TABLE.format("0.044"))
    self.play(self.READ, ["mkdir -p calc", save(NAME, CHECK.format(0.05, 0.05)), *BOTH], DONE, [fixed, save("output/memo.md", MEMO.replace("0.057", "0.044"))],
              DONE.replace("0.057", "0.044"))
    [note] = self.notes()
    self.assertIn(f"1. {NAME} still finds 1 miss in the saved files: Grid A wall drift 0.057 limit 0.05.", note)
    self.assertEqual(self.looks()["end"]["findings"], {}, "the next version has none")

  def rounds(self, *versions, rounds=3):
    """The drifts of the four walls in each version, one version in each round; returns the messages that begin a round."""
    table = lambda drifts: save("output/table.csv", "Location,Wall drift (in)\n" + "\n".join(f"Grid {g},{d}" for g, d in zip("ABCD", drifts)))
    begin = [self.READ, ["mkdir -p calc", save(NAME, CHECK.format(0.05, 0.05)), save("output/memo.md", MEMO.replace("0.057", "0.044")), table(versions[0])]]
    done = DONE.replace("0.057", "0.044")
    self.play(*begin, done, *(turn for v in versions[1:] for turn in ([table(v)], done)), FIX_ROUNDS=rounds)
    return [m["content"] for m in self.model.bodies[-1]["messages"] if m["role"] == "user" and "in the saved files before this round" in str(m["content"])]

  def test_rounds_go_on_while_the_misses_become_fewer(self):
    four, two, one, none = (0.057, 0.058, 0.059, 0.061), (0.044, 0.058, 0.059, 0.045), (0.044, 0.046, 0.059, 0.045), (0.044, 0.046, 0.047, 0.045)
    [second, third] = self.rounds(four, two, one, none)
    self.assertIn(f"{NAME} counted 4 misses in the saved files before this round, and 2 misses now. Still open: Grid B wall drift 0.058 limit 0.05; Grid C wall drift 0.059 limit 0.05\n", second)
    self.assertIn("counted 2 misses in the saved files before this round, and 1 miss now. Still open: Grid C", third)
    self.assertRegex(third, r"About \d+ minutes are left\. Answer again")
    self.assertEqual([(e["round"], e["result"]) for e in rig.rescue_check.events("review")], [(1, "sent"), (2, "sent: fewer misses"), (3, "sent: fewer misses")])

  def test_no_further_round(self):
    four, two, other, none = (0.057, 0.058, 0.059, 0.061), (0.044, 0.058, 0.059, 0.045), (0.058, 0.044, 0.045, 0.059), (0.044, 0.046, 0.047, 0.045)
    for name, versions, rounds, sent in (("one is all that the plan allows", (four, two), harness.FIX_ROUNDS, 0), ("as many as before", (two, other), 3, 0),
                                         ("none is left", (four, none), 3, 0), ("so many and no more", (four, two, (0.044, 0.046, 0.059, 0.045)), 2, 1)):
      with self.subTest(name):
        self.assertEqual(len(self.rounds(*versions, rounds=rounds)), sent)

  def test_no_further_round_without_time_or_budget(self):
    async def keep():
      pass
    for left, stop, goes_on in ((None, False, True), (harness.REVIEW_FIX_MIN_SEC + 20, False, True), (harness.REVIEW_FIX_MIN_SEC + 19, False, False), (900.0, True, False), (900.0, False, True)):
      with self.subTest(left=left, stop=stop), mock.patch.object(harness, "FIX_ROUNDS", 3):
        own = OwnCheck()
        if left == 900.0:
          own.saw(f"sed -i '/beam/d' {NAME}", "")
        own.take(Run("F2 fails\nMISSES 1", 1))
        agent = types.SimpleNamespace(plan_left=lambda left=left: left, margin=lambda: 20.0, budget_stop=stop, own=own, missed=4, missed_by=0, review_rounds=1, messages=[], ledger=forge.Ledger(),
                                      what_is_left=lambda: "9 minutes", contents=dict, keep_prefix=keep)
        self.assertEqual((asyncio.run(harness.Agent.fewer(agent)), len(agent.messages)), (goes_on, int(goes_on)))
        if goes_on:
          self.assertEqual("1 miss now, but it is another script by now. Still open" in agent.messages[0]["content"], left == 900.0, "counts of two scripts do not compare")

  def test_a_lower_total_is_asked_for_once_nothing_misses(self):
    light = save("output/table.csv", TABLE.format("0.044"))
    memo = save("output/memo.md", MEMO.replace("0.057", "0.044"))
    done = DONE.replace("0.057", "0.044")
    self.play(self.READ, ["mkdir -p calc", save(NAME, CHECK.format(0.06, 0.06)), *BOTH], DONE, [light, memo], done)
    asked = [m["content"] for m in self.model.bodies[-1]["messages"] if m["role"] == "user" and "finds no miss" in str(m["content"])]
    self.assertEqual([x.split("its total is ")[1].split(" ")[0] for x in asked], ["0.06.", "0.04."], "again after it fell, and no third time")

  def test_what_the_agent_put_right_and_checked_itself_is_not_open(self):
    fixed = [save("output/memo.md", MEMO.replace("0.057", "0.044")), save("output/table.csv", TABLE.format("0.044")) + f"\npython3 {NAME}"]
    self.play(self.READ, ["mkdir -p calc", save(NAME, CHECK.format(0.05, 0.05)), *BOTH], fixed, DONE.replace("0.057", "0.044"))
    self.assertEqual([e["misses"] for e in rig.rescue_check.events("own")], [1], "the second count was the agent's own")
    self.assertEqual((self.notes(), self.looks()["end"]["findings"]), ([], {}))

  def test_a_check_that_writes_a_deliverable(self):
    writes = CHECK.format(0.05, 0.05) + "open('output/table.csv', 'a').write('\\n')\n"
    self.play(self.READ, BOTH, ["mkdir -p calc", save(NAME, writes)], ["ls"], ["ls output"], DONE)
    self.assertEqual([[p.rsplit("/", 1)[1] for p in e["changed"]] for e in rig.rescue_check.events("own")], [["table.csv"]], "once: its own change is no reason to run it again")
    self.assertIn("It also changed table.csv while it ran.", "".join(self.told()))

  def test_calc_in_the_projects_own_folder(self):
    script = CHECK.format(0.05, 0.05).replace("output/table.csv", "../output/table.csv")
    self.play(self.READ, BOTH, ["mkdir -p project/calc", save("project/" + NAME, script)], DONE)
    self.assertIn("MISSES 1", "".join(self.told()))
    self.assertEqual(rig.rescue_check.events("own")[0]["misses"], 1)

  def test_a_script_that_is_slow_or_wrong_costs_little(self):
    self.play(self.READ, BOTH, ["mkdir -p calc", save(NAME, "import time\ntime.sleep(60)")], [save("output/table.csv", TABLE.format("0.044"))], DONE,
              OWN_SEC=(5.0, 0.0, 5.0))
    [event] = rig.rescue_check.events("own")
    self.assertEqual((event["misses"], event["failed"]), (None, "did not end within 5 seconds"), "it does not run again before it is another script")
    self.assertLess(self.took, 30)

  def test_its_share_of_the_time(self):
    self.play(self.READ, BOTH, ["mkdir -p calc", save(NAME, "import time\ntime.sleep(1)\n" + CHECK.format(0.05, 0.05))], [save("output/table.csv", TABLE.format("0.044"))], DONE,
              OWN_SHARE=0.0005)
    self.assertEqual([e["misses"] for e in rig.rescue_check.events("own")], [1], "the second version finds the share used up")

  def test_nothing_of_it_without_the_repair_mode(self):
    self.play(self.READ, BOTH, ["mkdir -p calc", save(NAME, CHECK.format(0.05, 0.05))], DONE, mode="off")
    self.assertEqual((self.told(), rig.rescue_check.events("own")), ({}, []))

  def test_prose_alone_needs_no_such_script(self):
    task = "Check the drift of the wall. The record is in /app/inputs/. Save the memo as /app/output/memo.md."
    self.play(self.READ, [save("output/memo.md", MEMO)], DONE, task=task)
    self.assertEqual(self.told(), {})

  def test_an_import_from_calc_works_from_a_script_in_calc(self):
    made = ["mkdir -p calc", save("calc/numbers_here.py", "X = 41"), save("calc/random.py", "raise SystemExit('the wrong module')"),
            save("calc/build.py", "import sys\nfrom calc.numbers_here import X\nprint('built', X + 1)"), "python3 calc/build.py; cd output && python3 ../calc/build.py"]
    self.play(self.READ, made, BOTH, DONE)
    results = [str(m["content"]) for m in self.model.bodies[-1]["messages"] if m["role"] == "tool"]
    self.assertEqual("".join(results).count("built 42"), 2)
    self.assertNotIn("ModuleNotFoundError", "".join(results))
    self.assertIn("Of the usual modules, Python has ", self.model.bodies[0]["messages"][0]["content"])


class SiteTest(unittest.TestCase):
  """The folder of a command as the last place where Python looks for a module."""

  def test_it_shadows_nothing(self):
    root = Path(tempfile.mkdtemp(prefix="site_"))
    (root / "py").mkdir()
    (root / "py/sitecustomize.py").write_text(forge.SITE_CODE)
    (root / "work/calc").mkdir(parents=True)
    (root / "work/json.py").write_text("raise SystemExit('the wrong module')")
    (root / "work/calc/a.py").write_text("X = 1")
    (root / "work/calc/b.py").write_text("import json\nfrom calc.a import X\nprint(json.dumps(X))")
    env = forge.WITH_BIN.replace(forge.SITE, str(root / "py"))
    done = subprocess.run(["bash", "-c", f"cd {root}/work && {env} python3 calc/b.py"], capture_output=True, text=True, check=False)
    self.assertEqual((done.stdout, done.stderr), ("1\n", ""))

  def test_the_containers_own_start_file_runs_too(self):
    root = Path(tempfile.mkdtemp(prefix="site_"))
    for name, code in (("py", forge.SITE_CODE), ("image", "import sys\nsys.path.append('/opt/packages')\n"), ("broken", "raise ValueError('of the image')")):
      (root / name).mkdir()
      (root / name / "sitecustomize.py").write_text(code)
    env = forge.WITH_BIN.replace(forge.SITE, str(root / "py"))
    for image, there in (("image", True), ("broken", False)):
      done = subprocess.run(["bash", "-c", f"cd {root} && PYTHONPATH={root}/{image} && {env} python3 -c \"import sys; print('/opt/packages' in sys.path, sys.path[-1])\""],
                            capture_output=True, text=True, check=False)
      self.assertEqual((done.stdout, done.stderr), (f"{there} {root}\n", ""))


if __name__ == "__main__":
  unittest.main()
