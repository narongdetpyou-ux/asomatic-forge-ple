# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The evidence checks inside a run: a scripted model over the mock Kaggle, real
bash and real, made-up files. What the model is told and when (E05), how a run
ends (E06) and how fast a cancel gets through (E07)."""

import asyncio
import contextlib
import hashlib
import json
import os
import re
import shlex
import time
import types
import unittest
from unittest import mock

import rig
from rig import Rig
from test_blank_answers import calls, gateway

import evidence  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order
import harness  # pylint: disable=g-bad-import-order

setUpModule = rig.small_files

TASK = ("Check the drift of the wall. The record is in /app/inputs/. Save the memo as /app/output/memo.md and the"
        " table as /app/output/table.csv.")
SOIL = "\n".join(f"Depth {i} ft: stiff clay layer number {i * 7}, blow count {i + 11}, moisture {i * 0.3:.1f} percent" for i in range(1, 40))
SURVEY = "\n".join(f"Point P{i}: offset {i * 1.7:.1f} mm north, level {i * 0.9:.1f} m, tape corrected by surveyor {i % 5}" for i in range(1, 40))
MEMO = ("# Wall drift\n\nThe seismic wall drift at grid A is 0.057 in, from soil_report.txt and survey_log.txt.\n"
        + "The wall was measured at the top and at mid height.\n" * 5)
TABLE = "Case,Location,Wall drift (in)\nSeismic,Grid A,{}\n"
DONE = "The memo and the table are saved. The seismic wall drift at grid A is 0.057 in."
NOTE = ("[harness] The saved files were compared", "[harness] Your answer was compared")
OPEN = "Points the harness still finds open"
SAME = harness.UNCHANGED_NOTE.split(",")[0]


def save(path, text):
  return f"cat > {path} <<'EOT'\n{text.rstrip()}\nEOT"


BOTH = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]


class Play:
  """The model's turns in order: a list of bash commands, a text, or an answer
  ready to send. The last one repeats. What is asked without tools goes to `aside`."""

  def __init__(self, *turns, aside=None):
    self.turns, self.aside, self.bodies = turns, aside, []

  def __call__(self, body, n):
    if self.aside and not body.get("tools"):
      return self.aside(body)
    turn = self.turns[min(len(self.bodies), len(self.turns) - 1)]
    self.bodies.append(body)
    if callable(turn):
      return turn(body)
    return gateway(body, calls(*turn), finish="tool_calls") if isinstance(turn, list) else gateway(body, {"content": turn})


class RunTest(unittest.TestCase):

  def setUp(self):
    rig.OUTSIDE.clear()
    rig.rescue_check.EVENTS.clear()

  def tearDown(self):
    self.assertEqual(rig.OUTSIDE, [])

  def play(self, *turns, mode="repair", task=TASK, review="off", aside=None, direct=False, limit=60, total=1200.0, more=None, **patches):
    """Runs a task; returns the final message. The record has two files, and `more`."""
    s, self.work = rig.session(task, total)
    for name, text in (("soil_report.txt", SOIL), ("survey_log.txt", SURVEY)):
      rig.rescue_check.write(self.work, f"inputs/{name}", text)
    for name, data in (more or {}).items():
      with open(self.path(f"inputs/{name}"), "wb") as f:
        f.write(data)
    self.model = Play(*turns, aside=aside)
    self.rig = r = Rig(self.model)
    self.addCleanup(r.close)
    if direct:
      r.url = f"http://127.0.0.1:{r.mock.server_address[1]}/v1"
    began = time.monotonic()
    with contextlib.ExitStack() as stack:
      # without the documents at the start of the conversation, and without the second reader: OpeningTest and SecondReaderTest have them
      for name, value in {"EVIDENCE_MODE": mode, "REVIEW_MODE": review, "OPENING_PACK": 0, "SECOND_READER": False, **patches}.items():
        stack.enter_context(mock.patch.object(harness, name, value))
      answer = r.drive(lambda: asyncio.wait_for(harness.solve(s), limit))
    self.took = time.monotonic() - began
    return answer

  def said(self, body):
    """What the model was told in one request, without the names of temporary folders."""
    return json.dumps(body["messages"], ensure_ascii=False).replace(self.work, "/app")

  def notes(self):
    """Each message with findings, once."""
    return list(dict.fromkeys(m["content"] for b in self.model.bodies for m in b["messages"]
                              if m["role"] == "user" and m["content"].startswith(NOTE)))

  def sent_back(self):
    """Each message that says that no file has changed, once."""
    return list(dict.fromkeys(m["content"] for b in self.model.bodies for m in b["messages"]
                              if m["role"] == "user" and m["content"].startswith(SAME)))

  def looks(self):
    return {e["at"]: e for e in rig.rescue_check.events("evidence")}

  def path(self, rel):
    return os.path.join(self.work, rel)

  def read(self, rel):
    with open(self.path(rel), encoding="utf-8") as f:
      return f.read()


class FixRoundTest(RunTest):
  """E05 in a run: the states follow the commands, a changed file is checked again."""

  WORK = [["ls inputs"], ["cat inputs/soil_report.txt"], [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.896"))], DONE]
  FIX = [["cat inputs/survey_log.txt", save("output/table.csv", TABLE.format("0.057"))], DONE]

  def test_one_message_one_round(self):
    answer = self.play(*self.WORK, *self.FIX)
    [note] = self.notes()
    self.assertLess(note.index("0.896"), note.index("survey_log.txt, but no command has shown any of its text"), "values before sources")
    self.assertNotIn("soil_report.txt, but", note)
    self.assertEqual(answer, DONE, "nothing is added when nothing is open")
    self.assertEqual(len(self.model.bodies), 6, "no reviewer, no self-check and no second round")
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.057"))
    looks = self.looks()
    self.assertEqual(list(looks), ["version", "answer", "after the fix", "end"])
    self.assertEqual(looks["answer"]["sources"], {"extracted": 1, "listed": 1})
    self.assertEqual(looks["answer"]["findings"], {"conflict: confirmed": 1, "unread: confirmed": 1},
                     "the memo and the answer agree against the table: one point")
    self.assertEqual((looks["end"]["sources"], looks["end"]["findings"]), ({"extracted": 2}, {}))
    self.assertEqual(set(looks["end"]["sent"].values()), {"resolved"})

  def test_what_stays_open_is_said_at_the_end(self):
    answer = self.play(*self.WORK, "I looked at it again. " + DONE)
    self.assertEqual((len(self.notes()), len(self.sent_back()), len(self.model.bodies)), (1, 1, 6))
    self.assertTrue(answer.startswith("I looked at it again."))
    self.assertIn(OPEN, answer)
    self.assertIn("0.896", answer.split(OPEN)[1])
    self.assertTrue(answer.endswith(harness.UNCHANGED_END))
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.896"), "the harness does not change the file itself")
    for word in ("verified", "approved"):
      self.assertNotIn(word, answer.lower())

  def test_a_correction_that_is_only_said_goes_back_once(self):
    """As in all three fix rounds of 22 December: the answer says that it is
    corrected, and the files are as they were."""
    fixed = "I corrected the table: it now gives 0.057 in."
    answer = self.play(*self.WORK, fixed, *self.FIX)
    [note] = self.sent_back()
    self.assertIn("0.896", note)
    self.assertRegex(note, r"About 1\d minutes are left")
    self.assertEqual((answer, self.read("output/table.csv")), (DONE, TABLE.format("0.057")), "nothing is left to say about it")
    self.assertEqual(len(self.model.bodies), 7)
    self.assertEqual([e["result"] for e in rig.rescue_check.events("review")], ["sent", "sent back: no file has changed"])

  def test_the_same_text_in_a_new_file_is_no_change(self):
    """An archive that is packed again, and a file that is written again."""
    task = "Check the wall. Pack memo.md and table.csv into /app/output/pack.zip."
    pack = ("python3 - <<'EOF'\nimport zipfile\nwith zipfile.ZipFile('output/pack.zip', 'w') as z:\n  z.writestr('memo.md', %r)\n"
            "  z.writestr('table.csv', %r)\nEOF")
    work = [["cat inputs/soil_report.txt inputs/survey_log.txt"], [pack % (MEMO, TABLE.format("0.896"))], DONE, ["sleep 1.1\n" + pack % (MEMO, TABLE.format("0.896"))], DONE]
    answer = self.play(*work, task=task)
    self.assertEqual((len(self.notes()), len(self.sent_back())), (1, 1))
    self.assertTrue(answer.endswith(harness.UNCHANGED_END))
    self.play(*work, [pack % (MEMO, TABLE.format("0.057"))], DONE, task=task)
    self.assertEqual(set(self.looks()["end"]["sent"].values()), {"resolved"})

  def test_a_change_that_does_not_help_ends_the_round(self):
    answer = self.play(*self.WORK, [save("output/table.csv", TABLE.format("0.412"))], DONE)
    self.assertEqual((self.sent_back(), len(self.model.bodies)), ([], 6))
    self.assertIn("0.412", answer.split(OPEN)[1])
    self.assertNotIn(harness.UNCHANGED_END, answer)

  def test_it_does_not_go_back_without_time_or_money(self):
    def late(body):
      harness.REVIEW_FIX_MIN_SEC = 1190.0  # as if the time had gone by in the fix round
      return gateway(body, {"content": DONE})
    with mock.patch.object(harness, "REVIEW_FIX_MIN_SEC", harness.REVIEW_FIX_MIN_SEC):
      answer = self.play(*self.WORK, late)
    self.assertEqual((self.sent_back(), len(self.model.bodies)), ([], 5))
    self.assertTrue(answer.endswith(harness.UNCHANGED_END))
    stop = lambda body: (429, "application/json", [b"{}"])
    self.assertIn(OPEN, self.play(*self.WORK, DONE, stop, "never asked"))
    self.assertEqual(len(self.rig.mock.chats), 6, "the money ran out in the second try: the files as they are")

  def test_formulas_that_give_no_value(self):
    """A workbook that code made: its cells are formulas without values, or with
    an error that only calculating them shows."""
    task = "Compare the options. Save the study as /app/output/study.xlsx."
    rows = lambda first: {"Cost": [["Option", "Rate", "Total"], ["A", 12.5, (first, None)], ["B", 14, ("C2+B3*2", None)]]}
    more = {"bad.xlsx": rig.workbook(rows("A2*40")), "good.xlsx": rig.workbook(rows("B2*40"))}
    read = ["cat inputs/soil_report.txt inputs/survey_log.txt"]
    done = "The study is saved as study.xlsx."
    self.assertEqual(self.play(read, ["cp inputs/bad.xlsx output/study.xlsx"], done,
                               ["cp inputs/good.xlsx output/study.xlsx && recalc output/study.xlsx"], done, task=task, more=more), done)
    [note] = self.notes()
    self.assertIn("2 of 2 formulas give an error when they are calculated; it begins in Cost!C2", note)
    self.assertIn("run the command: recalc study.xlsx", note)
    self.assertEqual(set(self.looks()["end"]["sent"].values()), {"resolved"})
    answer = self.play(read, ["cp inputs/good.xlsx output/study.xlsx"], done, done, task=task, more=more)
    self.assertIn("2 of 2 formula cells have no saved value", answer.split(OPEN)[1])

  def test_a_point_is_not_resolved_by_other_words(self):
    """The answer no longer names the value, but the two files still disagree."""
    answer = self.play(*self.WORK, "Both files are saved.")
    self.assertEqual([v for k, v in self.looks()["end"]["sent"].items() if k == "F1"], ["confirmed"])
    self.assertIn("0.896", answer.split(OPEN)[1])

  def test_a_mistake_made_in_the_fix_round_is_seen(self):
    """What was right before says nothing about the file saved after it."""
    wrong = [save("output/memo.md", MEMO.replace("0.057", "0.412")), save("output/table.csv", TABLE.format("0.057"))]
    self.play(*self.WORK, wrong, DONE)
    self.assertIn("conflict: confirmed", self.looks()["after the fix"]["findings"])
    self.assertEqual(len(self.notes()), 1)

  def test_only_watching_changes_nothing_for_the_model(self):
    seen = {}
    for mode in ("off", "observe"):
      rig.rescue_check.EVENTS.clear()
      seen[mode] = (self.play(*self.WORK, mode=mode), [self.said(b) for b in self.model.bodies], self.looks())
    self.assertEqual(seen["off"][:2], seen["observe"][:2])
    self.assertEqual((seen["off"][2], list(seen["observe"][2])), ({}, ["answer", "end"]))
    self.assertEqual(seen["observe"][2]["answer"]["findings"], {"conflict: confirmed": 1, "unread: confirmed": 1})

  def test_the_fix_round_is_what_happens_without_a_setting(self):
    self.assertEqual((rig.DEFAULT_MODE, "EVIDENCE_MODE" in os.environ), ("repair", False))

  def test_what_each_tool_proves(self):
    log, checks = "/app/inputs/survey_log.txt", evidence.Evidence(TASK, "/app")
    checks.sources.list({log: "1"})
    agent = types.SimpleNamespace(evidence=checks, path=lambda p: p, changed=set(), own=harness.owncheck.OwnCheck())
    memo = {"path": "/app/output/memo.md", "content": "Levels: 'survey_log.txt'.\n" + SURVEY}
    for tool, args, result, state in (("write_file", memo, "saved", "listed"), ("ledger_update", {"facts": [log]}, "noted", "listed"),
                                      ("read_file", {"path": log}, "", "unknown"), ("read_file", {"path": log}, SURVEY, "extracted")):
      with self.subTest(tool=tool, state=state):
        harness.Agent.saw(agent, tool, args, result)
        checks.sources.read({log: SURVEY})
        self.assertEqual(checks.sources.refs[log].state, state)

  def test_a_comparison_that_takes_too_long_is_given_up(self):
    check, went_on = evidence.Evidence.check, []

    def slow(checks, *args, **kwargs):
      went_on.append(False)
      number, turn, until = len(went_on), checks.sources.turn, time.monotonic() + 8
      while number == 1 and time.monotonic() < until:
        checks.sources.go_on(turn)  # ends the thread once the comparison was given up
        time.sleep(0.05)
      went_on[number - 1] = True
      return check(checks, *args, **kwargs)
    with mock.patch.object(evidence.Evidence, "check", slow):
      self.assertEqual(self.play(*self.WORK, EVIDENCE_LOOK_SEC=5.5, VERSION_SEC=0), DONE)
    self.assertIn("took longer than", self.looks()["answer"]["error"])
    self.assertEqual(went_on, [False, True], "the first one's thread ended early, the last look ran")
    self.assertEqual(self.notes(), [])
    self.assertIs(asyncio.run(harness.Agent.look(types.SimpleNamespace(evidence=object()), "answer", 4.9)), False, "too little time to begin")

  def test_what_an_older_look_found_is_not_told_at_the_end(self):
    check, n = evidence.Evidence.check, []

    def last_fails(*args, **kwargs):
      n.append(1)
      if len(n) == 5:
        raise RuntimeError("made-up failure")
      return check(*args, **kwargs)
    with mock.patch.object(evidence.Evidence, "check", last_fails):
      answer = self.play(*self.WORK, "Both files are saved.")
    self.assertEqual((len(n), answer), (5, "Both files are saved."))
    self.assertIn("made-up failure", self.looks()["end"]["error"])

  def test_a_failing_check_costs_the_check_not_the_run(self):
    def broken(*args, **kwargs):
      raise RuntimeError("made-up failure")
    for name in ("requirements", "Evidence", "deliverables"):
      with self.subTest(name), mock.patch.object(evidence, name, broken):
        self.assertEqual(self.play(*self.WORK), DONE)
    with mock.patch.object(evidence.Evidence, "check", broken):
      self.assertEqual(self.play(*self.WORK), DONE)
    self.assertIn("made-up failure", self.looks()["answer"]["error"])


class VersionTest(RunTest):
  """What code finds in a new version of a file comes with the result of the command that made it."""

  SAME = "Item,Load (kip),Width (ft),Cost (USD)\n" + "\n".join(f"F{i},120,4,5000" for i in range(1, 8))
  GOOD = "Item,Load (kip),Width (ft),Cost (USD)\n" + "\n".join(f"F{i},{100 + 7 * i},4,{4000 + 90 * i}" for i in range(1, 8))
  READ = ["cat inputs/soil_report.txt", "cat inputs/survey_log.txt"]
  CHECKED = "[harness] The saved files were checked after this command."

  def told(self):
    """The note in the last tool result of each request, "" where there is none."""
    out = []
    for body in self.model.bodies[1:]:
      text = body["messages"][-1]["content"]
      out.append(text[text.index(self.CHECKED):].replace(self.work, "/app") if self.CHECKED in text else "")
    return out

  def test_told_with_the_command_and_counted_when_fixed(self):
    answer = self.play(self.READ, [save("output/memo.md", MEMO), save("output/table.csv", self.SAME)], ["cat output/table.csv"],
                       [save("output/table.csv", self.GOOD)], DONE)
    told = self.told()
    self.assertEqual([bool(t) for t in told], [False, True, False, True], "the reading command changed no file")
    self.assertIn("- /app/output/table.csv has the same numbers in 7 of 7 rows, which are for different items (F1, F2, F3, F4, ...)", told[1])
    self.assertEqual(told[3], self.CHECKED + " 1 point told before is fixed.")
    self.assertEqual((answer, self.notes()), (DONE, []), "nothing is left for the round at the end")
    self.assertEqual([e["at"] for e in rig.rescue_check.events("evidence")], ["version", "version", "answer", "end"])

  def test_a_write_by_the_tool_is_checked_too(self):
    text = json.dumps({"path": "output/table.csv", "content": self.SAME})
    self.play(self.READ, lambda body: gateway(body, {"tool_calls": [{"index": 0, "id": "w1", "type": "function", "function": {
        "name": "write_file", "arguments": text}}]}, finish="tool_calls"), [save("output/memo.md", MEMO)], DONE)
    self.assertIn("has the same numbers in 7 of 7 rows", self.told()[1])

  def test_what_is_missing_is_told_once_the_files_should_be_whole(self):
    self.play([save("output/memo.md", MEMO)], ["cat inputs/soil_report.txt"], DONE, DONE, REVIEW_AT=0.0, UNFINISHED_MAX=0)
    self.assertIn("table.csv is missing", self.told()[0])
    self.assertEqual(self.told()[1], "", "once")
    self.assertEqual(rig.rescue_check.events("evidence")[0]["at"], "whole")

  def test_nothing_is_told_while_the_check_only_watches(self):
    self.play(self.READ, [save("output/memo.md", MEMO), save("output/table.csv", self.SAME)], DONE, mode="observe")
    self.assertEqual(self.told(), ["", ""])
    self.assertNotIn("version", self.looks())

  def test_the_checks_of_versions_have_a_share_of_the_run(self):
    files = lambda n: [save("output/memo.md", MEMO + f"Version {n}.\n"), save("output/table.csv", self.GOOD)]
    self.play(self.READ, files(1), files(2), files(3), DONE, VERSION_SHARE=0.0)
    self.assertEqual([e["at"] for e in rig.rescue_check.events("evidence")], ["version", "answer", "end"], "none after the first, which used up the share")

  def test_a_failure_costs_the_note_not_the_run(self):
    with mock.patch.object(evidence.Evidence, "news", side_effect=RuntimeError("made-up failure")):
      self.assertEqual(self.play(self.READ, [save("output/memo.md", MEMO), save("output/table.csv", self.GOOD)], DONE), DONE)
    self.assertIn("made-up failure", self.looks()["news"]["error"])


class SecondReaderTest(RunTest):
  """A fresh model call holds the saved files against the documents, once a run."""

  READ = ["cat inputs/soil_report.txt", "cat inputs/survey_log.txt"]
  WORK = [READ, [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]]
  SAYS = {"file": "output/memo.md", "says": "The wall was measured at the top and at mid height", "source": "inputs/survey_log.txt",
          "needs": "Point P3: offset 5.1 mm north, level 2.7 m", "verdict": "wrong", "problem": "The log holds points on one level only.", "fix": "Say what was measured."}
  RULE = {"words": "The seismic wall drift at grid A is 0.057 in", "file": "output/table.csv", "row": "[Wall drift (in)] <= 0.05"}
  BETTER = MEMO.replace("The wall was measured at the top and at mid height.", "The wall was measured at its survey points.")
  SECOND = "A second engineer has read the saved files"

  def reader(self, *points, rules=(), text=None):
    self.asked = []

    def aside(body):
      self.asked.append(body)
      return gateway(body, {"content": json.dumps({"points": list(points), "rules": list(rules)}) if text is None else text})
    return aside

  def second(self):
    """Each message with the reader's points, once."""
    return list(dict.fromkeys(m["content"].replace(self.work, "/app") for b in self.model.bodies for m in b["messages"]
                              if m["role"] == "user" and self.SECOND in m["content"]))

  def events(self):
    return rig.rescue_check.events("reader")

  def test_at_the_answer(self):
    answer = self.play(*self.WORK, DONE, ["cat inputs/survey_log.txt", save("output/memo.md", self.BETTER)], DONE, SECOND_READER=True, aside=self.reader(self.SAYS))
    [note] = self.second()
    self.assertIn('1. /app/output/memo.md says "The wall was measured at the top and at mid height". inputs/survey_log.txt says "Point P3: offset', note)
    self.assertIn("The log holds points on one level only. Suggested: Say what was measured.", note)
    self.assertEqual(answer, DONE, "a point that was dealt with is not in the final message")
    [event] = self.events()
    self.assertEqual((event["at"], event["verdicts"], event["documents"], event["files"]), ("answer", {"wrong": 1}, 2, 2))
    [body] = self.asked
    said = self.said(body)
    for part in ("Check the drift of the wall", "blow count 12", "tape corrected by surveyor", "The seismic wall drift at grid A", "Seismic,Grid A,0.057", DONE):
      self.assertIn(part, said)
    self.assertNotIn("cat inputs/survey_log.txt", said, "the reader does not see how the work was done")
    self.assertFalse(body.get("tools"))

  def test_nothing_to_say_and_the_answer_stands(self):
    for n, aside in enumerate((self.reader({**self.SAYS, "verdict": "holds"}), self.reader({**self.SAYS, "says": "The wall was never measured at all"}), self.reader(text="All of it is fine."))):
      rig.rescue_check.EVENTS.clear()
      self.asked = []
      with self.subTest(n):
        self.assertEqual(self.play(*self.WORK, DONE, SECOND_READER=True, aside=aside), DONE)
        self.assertEqual((self.second(), len(self.model.bodies), len(self.asked), len(self.events())), ([], 3, 1 + n // 2, 1))
    self.assertEqual(self.events()[0]["result"], "its answer is not JSON")

  def test_an_answer_that_was_all_thought(self):
    right = self.reader(self.SAYS)
    thought = lambda body: right(body) if len(self.asked) else (self.asked.append(body), gateway(body, {"content": "First I look at the wall. " * 50}))[1]
    self.play(*self.WORK, DONE, ["cat inputs/survey_log.txt", save("output/memo.md", self.BETTER)], DONE, SECOND_READER=True, READER_EFFORT="medium", aside=thought)
    self.assertEqual(([b.get("reasoning_effort") for b in self.asked], len(self.second()), self.events()[0]["again"]), (["medium", "low"], 1, True))
    first, again = (b["messages"][-1]["content"] for b in self.asked)
    self.assertEqual(again, first + "\n" + harness.reader.AGAIN, "what the provider has cached of it stays")

  def test_a_point_that_the_agent_does_not_take_up(self):
    kept = DONE + " The second reader is mistaken about the heights: the log gives them."
    answer = self.play(*self.WORK, DONE, kept, kept, SECOND_READER=True, aside=self.reader(self.SAYS))
    self.assertEqual(answer, kept, "an opinion is not reported as an open point")
    self.assertEqual((len(self.second()), len(self.sent_back()), len(self.asked)), (1, 1, 1), "told once, asked once more, read once")

  def test_while_the_agent_is_at_work(self):
    table = lambda drift: save("output/table.csv", TABLE.format(drift) + "Wind,Grid A,0.021\n")
    self.play(self.READ, [save("output/memo.md", MEMO), table("0.057")], ["true"], [table("0.04")], [save("output/memo.md", self.BETTER)], DONE,
              SECOND_READER=True, READER_AT=0.0, aside=self.reader(self.SAYS, rules=[self.RULE]))
    [note] = self.second()
    self.assertTrue(note.startswith("[harness] A second engineer"), note)
    self.assertIn('1. /app/output/table.csv breaks the rule "The seismic wall drift at grid A is 0.057 in" in 1 of 2 rows: Seismic (Wall drift (in) 0.057)', note)
    self.assertIn("Then go on with your work.", note)
    self.assertEqual([(e["at"], e["rules"], len(e["broken"])) for e in self.events()], [("run", 1, 1)])
    said = [self.said(b) for b in self.model.bodies]
    self.assertIn("1 point told before is fixed", said[-1])
    self.assertNotIn(self.SECOND, "".join(self.notes()), "nothing of it is left for the round at the end")

  def test_not_before_the_model_has_written_a_file(self):
    self.play(self.READ, ["true"], DONE, DONE, DONE, SECOND_READER=True, READER_AT=0.0, UNFINISHED_MAX=0, aside=self.reader(self.SAYS))
    self.assertEqual((self.asked, self.events()), ([], []))

  def test_not_when_too_little_is_left(self):
    self.assertEqual(self.play(*self.WORK, DONE, SECOND_READER=True, total=200.0, aside=self.reader(self.SAYS)), DONE)
    self.assertEqual((self.asked, self.events()), ([], []))

  def test_off(self):
    self.assertEqual(self.play(*self.WORK, DONE, aside=self.reader(self.SAYS)), DONE)
    self.assertEqual(self.asked, [])
    for at in (0.65, 0.0):
      self.assertEqual(self.play(*self.WORK, DONE, SECOND_READER=True, mode="observe", READER_AT=at, aside=self.reader(self.SAYS)), DONE)
      self.assertEqual(self.asked, [])

  def test_a_failure_costs_the_points_not_the_run(self):
    def refuse(body):
      self.asked.append(body)
      return 500, {"error": {"message": "made-up failure"}}
    self.asked = []
    self.assertEqual(self.play(*self.WORK, DONE, SECOND_READER=True, aside=refuse), DONE)
    self.assertIn("failed: ", self.events()[0]["result"])

  def test_a_reader_that_takes_too_long(self):
    def slow(body):
      time.sleep(3)
      return gateway(body, {"content": "{}"})
    self.asked = []
    self.assertEqual(self.play(*self.WORK, DONE, SECOND_READER=True, READER_SEC=(1.0, 0.0, 1.0), aside=slow), DONE)
    self.assertIn("TimeoutError", self.events()[0]["result"])


class RecordsTest(RunTest):
  """The agent's own records of its inputs and conditions: what code finds in them
  comes with the result of the command that wrote them."""

  READ = ["cat inputs/soil_report.txt", "cat inputs/survey_log.txt"]
  HEAD = "quantity,value,unit,document,quote\n"
  RIGHT = HEAD + 'level of P3,2.7,m,survey_log.txt,"Point P3: offset 5.1 mm north, level 2.7 m"\n'
  WRONG = HEAD + 'level of P3,2.9,m,survey_log.txt,"Point P3: offset 5.1 mm north, level 2.9 m"\nblow count,12,-,survey_log.txt,"blow count 12, moisture 0.3 percent"\n'

  def told(self):
    """What came with the results of commands about the two records, and with which answer."""
    out = {}
    for n, body in enumerate(self.model.bodies):
      for line in (x for m in body["messages"] if m["role"] != "system" for x in str(m["content"]).split("\n")):
        if line.startswith("- calc/") or "told before" in line:
          out.setdefault(line, n)
    return out

  def test_before_there_is_any_file(self):
    self.play(self.READ, ["mkdir -p calc", save("calc/inputs.csv", self.WRONG)], [save("calc/inputs.csv", self.RIGHT)], [save("output/memo.md", MEMO),
              save("output/table.csv", TABLE.format("0.057"))], DONE, OPENING_PACK=harness.READ_PACK)
    wrong, fixed = self.told()
    self.assertIn("- calc/inputs.csv has 2 of 2 lines whose quote does not stand in the document that they name: line 2 (level of P3): not in survey_log.txt;"
                  " line 3 (blow count): not in survey_log.txt, but in soil_report.txt. Read those places again", wrong)
    self.assertIn("1 point told before is fixed", fixed)
    self.assertEqual(list(self.told().values()), [2, 3], "with the result of the command each time")

  def test_a_record_that_was_deleted_is_no_record(self):
    self.play(self.READ, ["mkdir -p calc", save("calc/inputs.csv", self.WRONG)], ["rm calc/inputs.csv", save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))],
              DONE, OPENING_PACK=harness.READ_PACK)
    self.assertEqual([x.split(" has ")[0] for x in self.told()], ["- calc/inputs.csv"], "told once, and nothing is called fixed")
    checks = harness.evidence.Evidence("Save the memo as /app/memo.md", "/app")
    checks.records["calc/inputs.csv"] = self.WRONG
    agent = types.SimpleNamespace(records_at={"calc/inputs.csv": ("/app/calc/inputs.csv", "9|1")}, at_start=set(), evidence=checks)
    asyncio.run(harness.Agent.read_records(agent, {"/app/memo.md": "3|1"}))
    self.assertEqual((checks.records, agent.records_at), ({}, {}), "made again with the same size and time it is read again")

  def test_the_records_in_the_projects_own_folder(self):
    """The newest calc/inputs.csv of the agent counts, wherever calc/ is; one that the project came with does not."""
    self.play(self.READ, ["mkdir -p project/calc", save("project/calc/inputs.csv", self.WRONG)], BOTH, DONE, OPENING_PACK=harness.READ_PACK)
    self.assertIn("- calc/inputs.csv has 2 of 2 lines whose quote does not stand in the document", " ".join(self.told()))
    read = []

    async def read_file(path):
      read.append(path)
      return b"quantity\nx\n"
    checks = harness.evidence.Evidence("Save the memo as /app/memo.md", "/app")
    agent = types.SimpleNamespace(records_at={}, at_start={"/app/old/calc/inputs.csv"}, evidence=checks, session=types.SimpleNamespace(read_file=read_file))
    now = {"/app/a/calc/inputs.csv": "9|10.5", "/app/calc/inputs.csv": "9|9.5", "/app/old/calc/inputs.csv": "9|11", "/app/my_calc/inputs.csv": "9|12"}
    for _ in range(2):
      asyncio.run(harness.Agent.read_records(agent, now))
    self.assertEqual((read, list(checks.records)), (["/app/a/calc/inputs.csv"], ["calc/inputs.csv"]), "read once")

  def test_what_is_open_waits_until_the_files_should_be_whole(self):
    lines = "verdict,requirement,document,evidence,evidence_document,holds\nDrift passes,level 2.7 m,survey_log.txt,,OPEN,OPEN\n"
    for at, want in ((2.0, 0), (0.0, 1)):
      with self.subTest(at):
        self.play(self.READ, ["mkdir -p calc", save("calc/conditions.csv", lines), save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))], DONE,
                  OPENING_PACK=harness.READ_PACK, REVIEW_AT=at)
        told = [x for x in self.told() if "1 of 1 lines without a yes: line 2 (Drift passes). The deliverables have to say the same" in x]
        self.assertEqual(len(told), want, self.told())

  def test_a_record_that_cannot_be_read_costs_nothing(self):
    self.play(self.READ, ["mkdir -p calc/inputs.csv; head -c 90000 /dev/urandom > calc/conditions.csv", save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))],
              DONE, OPENING_PACK=harness.READ_PACK)
    self.assertEqual(self.told(), {})
    self.assertNotIn("error", self.looks()["version"])
    large = f"mkdir -p calc; printf '%s' {shlex.quote(self.WRONG)} > calc/inputs.csv; head -c 1100000 /dev/zero | tr '\\0' '\\n' >> calc/inputs.csv"
    self.play(self.READ, [large, *BOTH], DONE, OPENING_PACK=harness.READ_PACK)
    self.assertEqual(self.told(), {}, "nobody writes a megabyte of inputs by hand")

  def test_the_checks_between_commands_take_a_share_of_the_time_at_most(self):
    self.play(self.READ, ["mkdir -p calc", save("calc/inputs.csv", self.WRONG)], [save("calc/inputs.csv", self.RIGHT)], BOTH, DONE, OPENING_PACK=harness.READ_PACK, VERSION_SHARE=0.0)
    self.assertEqual(list(self.told().values()), [2], "the first was checked, the next was not")


class ReadingTest(RunTest):
  """Work handed in without the project's documents goes back with their text."""

  GUESS = [save("output/memo.md", MEMO.replace("0.057", "0.9")), save("output/table.csv", TABLE.format("0.9"))]
  RIGHT = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]

  def sent(self):
    return list(dict.fromkeys(m["content"] for b in self.model.bodies for m in b["messages"] if m["role"] == "user"
                              and m["content"].startswith("[harness] Not accepted yet") and not m["content"].startswith(SAME)))

  def test_the_documents_come_back_with_the_work(self):
    # as on 22 December: a listing, a form, every file from one script, and a summary
    answer = self.play(["ls -R inputs"], self.GUESS, "All is done.", self.RIGHT, DONE)
    [note] = self.sent()
    self.assertIn("without opening any of the project's 2 documents", note)
    for name, text in (("inputs/soil_report.txt", SOIL), ("inputs/survey_log.txt", SURVEY)):
      self.assertIn(f"=== {name} ===\n{text}", note)
    self.assertRegex(note, r"About 1\d minutes are left")
    self.assertEqual((answer, self.read("output/table.csv")), (DONE, TABLE.format("0.057")))
    self.assertEqual((len(self.model.bodies), self.notes()), (5, []), "once, and what it printed counts as read")
    looks = self.looks()
    self.assertEqual((looks["answer"]["sources"], looks["answer"]["to_read"]), ({"opened": 2}, 0))
    self.assertEqual([(e["n"], e.get("opened"), e.get("of")) for e in rig.rescue_check.events("reading")], [(1, 0, 2)])

  def test_the_fix_round_still_comes_after_it(self):
    self.play(self.GUESS, DONE, self.RIGHT[:1], DONE, self.RIGHT[1:], DONE)
    self.assertEqual((len(self.sent()), len(self.notes()), len(self.model.bodies)), (1, 1, 6))
    self.assertIn("0.9", self.notes()[0])
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.057"))

  def test_a_model_that_changes_nothing_is_told_once_more(self):
    self.play(self.GUESS, DONE)
    first, second = self.sent()
    self.assertIn(SOIL, first)
    self.assertIn("no saved file has changed", second)
    self.assertNotIn(SOIL, second)
    self.assertEqual((len(self.notes()), len(self.sent_back()), len(self.model.bodies)), (1, 1, 6), "then the points, twice, and the end")

  def test_who_read_something_is_left_alone(self):
    for command in ("cat inputs/soil_report.txt", "python3 -c \"print(open('inputs/survey_log.txt').read()[:900])\"",
                    "cd inputs && for f in *.txt; do head -c 400 $f; done"):
      with self.subTest(command):
        self.play([command], self.RIGHT, DONE)
        self.assertEqual(self.sent(), [])

  def test_watching_only_records_it(self):
    for mode in ("off", "observe"):
      with self.subTest(mode):
        rig.rescue_check.EVENTS.clear()
        self.assertEqual(self.play(self.RIGHT, DONE, mode=mode), DONE)
        self.assertEqual((self.sent(), len(self.model.bodies)), ([], 2))
        self.assertEqual([look["to_read"] for look in self.looks().values()], [] if mode == "off" else [2, 2])

  def test_not_without_time_or_money(self):
    self.play(self.GUESS, DONE, total=300.0)
    self.assertEqual(self.sent(), [])
    stop = lambda body: (429, "application/json", [b"{}"])
    self.assertTrue(self.play(self.GUESS, DONE, stop, "never asked").startswith(DONE))
    self.assertEqual((len(self.rig.mock.chats), self.read("output/table.csv")), (3, TABLE.format("0.9")))

  def test_a_long_document_can_be_read_to_its_end(self):
    lines = [f"Clause {i}: the allowable drift of wall type {i} is {i * 0.013:.3f} in." for i in range(1, 400)]
    given = []

    def reads(body):
      given.extend(re.findall(r"all of it: (.+?)\) ===", body["messages"][-1]["content"]))
      return gateway(body, calls(*[f"{command} | tail -n 2" for command in given]), finish="tool_calls")

    self.play(self.GUESS, DONE, reads, self.RIGHT, DONE, more={
        "criteria.docx": forge.docx_from_text("\n\n".join(lines)), "site.geojson": "\n".join(lines).replace("Clause", "Point").encode()})
    [note] = self.sent()
    self.assertIn("=== inputs/criteria.docx (the first 8000 of ", note)
    self.assertIn(lines[0], note)
    self.assertNotIn(lines[-1], note)
    self.assertCountEqual(given, [f"cat {harness.TEXT_DIR}/inputs/criteria.docx.txt", f"cat {self.path('inputs/site.geojson')}"])
    for line in (lines[-1], lines[-1].replace("Clause", "Point")):
      self.assertIn(line, self.said(self.model.bodies[3]), "the command that the note gives shows the end")
    self.assertFalse(os.path.exists(harness.TEXT_DIR + "/inputs/soil_report.txt.txt"), "plain text needs no copy")

  def test_a_name_in_a_text_that_was_written_is_no_reading(self):
    memo = "# Wall\n\nThe drift is 0.9 in, from soil_report.txt and\nthe log survey_log.txt here\n" + "The wall was measured at mid height.\n" * 5
    self.play([save("output/memo.md", memo), save("output/table.csv", TABLE.format("0.9"))], DONE, self.RIGHT, DONE)
    self.assertEqual(len(self.sent()), 1)
    script = "cat > calc.py <<'EOT'\nprint(len(open('inputs/soil_report.txt').read()))\nEOT\npython3 calc.py"
    self.play([script], self.RIGHT, DONE)
    self.assertEqual(self.sent(), [], "a script that uses the record did open it")

  def test_sources_named_by_the_script_that_made_the_files(self):
    made = f"""python3 - <<'EOF'
open('output/memo.md', 'w').write('''# Wall
The drift is 0.9 in.
Values are taken from soil_report.txt
and also survey_log.txt
''')
sources = ['soil_report.txt', 'survey_log.txt']
open('output/table.csv', 'w').write({TABLE.format('0.9')!r})
EOF"""
    self.play(["ls inputs"], [made], DONE, self.RIGHT, DONE)
    self.assertEqual((len(self.sent()), self.read("output/table.csv")), (1, TABLE.format("0.057")))

  def test_a_failure_costs_the_note_and_not_the_run(self):
    cut = {"tool_calls": [{"id": "c0", "type": "function", "function": {"name": "write_file", "arguments": '{"path": "calc.py", "content": "pri'}}]}
    self.play(lambda body: gateway(body, cut, finish="tool_calls"), self.GUESS, DONE, self.RIGHT, DONE)
    self.assertEqual((len(self.sent()), self.read("output/table.csv")), (1, TABLE.format("0.057")), "arguments that broke off")
    for where, name in ((harness, "squeezed"), (evidence.Evidence, "first_reads")):
      with self.subTest(name), mock.patch.object(where, name, side_effect=ValueError("made up")):
        rig.rescue_check.EVENTS.clear()
        self.assertTrue(self.play(self.GUESS, DONE).startswith(DONE))
        self.assertEqual((self.sent(), self.read("output/table.csv")), ([], TABLE.format("0.9")))
        self.assertIn("ValueError: made up", json.dumps(rig.rescue_check.events("reading") + rig.rescue_check.events("evidence")))

  def test_the_note_fits_a_small_window(self):
    with mock.patch.object(harness.Agent, "compact_at", lambda agent: 1000):
      self.play(self.GUESS, DONE, self.RIGHT, DONE)
    [note] = self.sent()
    self.assertLess(len(note), 3600)
    self.assertRegex(note, r"=== not printed ===\ninputs/\w+\.txt$")


class EndTest(RunTest):
  """E06: how a run ends. No file that opens is replaced, and nothing is certified."""

  READ = ["cat inputs/soil_report.txt"]

  def hashes(self):
    out = {}
    for p in ("output/memo.md", "output/table.csv"):
      if os.path.exists(self.path(p)):
        with open(self.path(p), "rb") as f:
          out[p] = hashlib.sha256(f.read()).hexdigest()
    return out

  def test_an_early_answer_without_a_file(self):
    """The model never writes the table: it is asked for it, and its loss is reported."""
    answer = self.play([save("output/memo.md", MEMO)], DONE)
    self.assertIn("table.csv", self.notes()[0].splitlines()[1], "a missing file comes first")
    self.assertEqual(self.read("output/memo.md"), MEMO)
    self.assertIn("table.csv", answer.replace(DONE, ""))
    self.assertNotIn("verified", answer.lower())

  def test_a_task_without_a_file(self):
    answer = "The footing is 4 ft deep."
    self.assertEqual(self.play(self.READ, answer, task="How deep is the footing? Answer in one sentence."), answer)
    self.assertEqual(len(self.model.bodies), 2)
    self.assertEqual(list(self.looks()), ["answer", "end"], "the answer itself is still looked at")

  def test_a_wrong_statement_in_a_task_without_a_file(self):
    wrong, right = "Utilisation 1.08 <= 1.00, so the beam is fine.", "Utilisation 1.08 exceeds 1.00, so the beam fails."
    self.assertEqual(self.play(self.READ, wrong, right, task="Is the beam fine?"), right)
    self.assertIn("does not hold", self.notes()[0])
    self.assertIn("your answer", self.notes()[0])

  def test_a_fixed_form_of_answer_is_kept(self):
    task = TASK + " Reply with only the number of the drift, and nothing else."
    answer = self.play([save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.896"))], "0.057", "0.057", task=task)
    self.assertEqual(answer, "0.057")
    self.assertEqual(len(self.notes()), 1)
    self.assertIn("conflict: confirmed", self.looks()["end"]["findings"], "what is open is kept inside")

  def test_a_file_broken_in_the_fix_round_comes_back_and_is_checked(self):
    task = "Check the wall. Save the memo as /app/output/memo.docx and the table as /app/output/table.csv."
    good = forge.docx_from_text(MEMO)
    made = os.path.join(rig.tempfile.mkdtemp(prefix="made_"), "memo.docx")
    with open(made, "wb") as f:
      f.write(good)
    answer = self.play(self.READ, [f"cp {made} output/memo.docx", save("output/table.csv", TABLE.format("0.896"))], DONE,
                       ["head -c 90 output/memo.docx > cut && mv cut output/memo.docx", save("output/table.csv", TABLE.format("0.057"))], DONE, task=task)
    with open(self.path("output/memo.docx"), "rb") as f:
      self.assertEqual(f.read(), good)
    self.assertTrue(rig.rescue_check.events("review_put_back"))
    self.assertEqual((self.looks()["end"]["files"], self.looks()["end"]["unread_files"]), (2, []), "the copy put back was read")
    self.assertNotIn("verified", answer.lower())

  def test_files_that_open_are_never_replaced(self):
    for turns in ((DONE,), ([save("output/table.csv", TABLE.format("0.057"))], DONE)):
      with self.subTest(turns=len(turns)):
        before = {}

        def last(body, turns=turns, before=before):
          before.update(self.hashes())
          return gateway(body, {"content": DONE})
        self.play([save("output/memo.md", "x"), save("output/table.csv", TABLE.format("0.896"))], *turns[:-1], last)
        self.assertEqual(self.hashes(), before)
        self.assertEqual(self.read("output/memo.md").strip(), "x", "a thin file is still the model's")

  def test_the_money_stop_ends_the_round_without_a_call(self):
    """HTTP 402 in the fix round: the run ends from the files, in every mode."""
    stop = lambda body: (429, "application/json", [b"{}"])
    work = [[save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.896"))], DONE]
    answer = self.play(*work, stop, "never asked")
    self.assertEqual(len(self.rig.mock.chats), 3)
    self.assertTrue(answer.startswith(DONE))
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.896"))
    for mode in ("off", "observe", "repair"):
      with self.subTest(mode):
        self.play(work[0], stop, "never asked", mode=mode)
        self.assertEqual(len(self.rig.mock.chats), 2)

  def test_no_time_for_a_round_ends_the_run(self):
    work = [[save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.896"))], DONE]
    self.assertTrue(self.play(*work, "never asked", total=125.0).startswith(DONE))
    self.assertEqual((len(self.model.bodies), self.notes()), (2, []))


class CancelTest(RunTest):
  """E07: from the cancel to `done` in two seconds, and nothing after it."""

  def cancel(self, turns, ready, aside=None, direct=False, mode="repair", review="off", **patches):
    """Cancels a run over the real task socket once `ready(rig)` is true."""
    self.model = Play(*turns, aside=aside)
    self.rig = r = Rig(self.model)
    self.addCleanup(r.close)
    if direct:
      r.url = f"http://127.0.0.1:{r.mock.server_address[1]}/v1"

    async def wait():
      until = time.monotonic() + 20
      while not ready(r) and time.monotonic() < until:
        await asyncio.sleep(0.02)
      self.assertTrue(ready(r), "the moment to cancel never came")
      await asyncio.sleep(0.2)
      self.asked = len(r.mock.chats)

    with contextlib.ExitStack() as stack:
      for name, value in {"EVIDENCE_MODE": mode, "REVIEW_MODE": review, **patches}.items():
        stack.enter_context(mock.patch.object(harness, name, value))
      closing, took, late = r.drive(lambda: rig.cancelled_run(TASK, wait))
    self.assertEqual([m["type"] for m in closing], ["done"], "one closing message")
    self.assertLess(took, 2)
    self.assertEqual(late, [], "nothing is asked of the task after the cancel")
    self.assertEqual(len(r.mock.chats), self.asked, "nor of the model")
    self.assertEqual(rig.rescue_check.events("rescue"), [])
    return closing[0]["final_message"]

  FILES = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.896"))]
  hang = staticmethod(lambda body: (200, "text/event-stream", [15.0]))

  def test_while_the_fix_round_is_streaming(self):
    said = self.cancel([self.FILES, DONE, self.hang], lambda r: len(self.model.bodies) == 3)
    self.assertEqual(said, DONE)
    self.assertGreater(self.rig.ledger.used, self.rig.rows("open")[-1]["upper"], "what the open request may cost stays reserved")

  def test_while_the_files_come_as_text(self):
    look = ["cat inputs/soil_report.txt"]
    self.cancel([look, look, self.hang], lambda r: any(b.get("tool_choice") == "none" for b in self.model.bodies), DRAFT_BY=0.0, NOT_WRITTEN=1)

  def test_while_a_reviewer_reads(self):
    said = self.cancel([self.FILES, DONE], lambda r: len(r.mock.chats) >= 3, aside=self.hang, mode="observe", review="quick")
    self.assertEqual(said, DONE)

  def test_while_it_waits_after_a_429(self):
    busy = lambda body: (429, "application/json", [b'{"error": {"message": "slow down"}}'])
    self.cancel([busy], lambda r: len(r.mock.chats) >= 1, direct=True)

  def test_while_files_are_read(self):
    mark = os.path.join(rig.tempfile.mkdtemp(prefix="mark_"), "reading")
    slow = f"import time\nopen({mark!r}, 'w').close()\ntime.sleep(30)\n"
    self.assertEqual(self.cancel([self.FILES, DONE], lambda r: os.path.exists(mark), EXTRACT_PY=slow, VERSION_SEC=0), DONE)

  def test_while_a_new_version_is_read(self):
    mark = os.path.join(rig.tempfile.mkdtemp(prefix="mark_"), "reading")
    slow = f"import time\nopen({mark!r}, 'w').close()\ntime.sleep(30)\n"
    self.cancel([self.FILES, DONE], lambda r: os.path.exists(mark), EXTRACT_PY=slow)
    self.assertEqual(len(self.model.bodies), 1)

  def test_while_the_files_are_compared(self):
    began = []

    def slow(*args, **kwargs):
      began.append(1)
      time.sleep(4)
    with mock.patch.object(evidence.Evidence, "check", slow):
      self.assertEqual(self.cancel([self.FILES, DONE], lambda r: began, VERSION_SEC=0), DONE)


if __name__ == "__main__":
  unittest.main()
