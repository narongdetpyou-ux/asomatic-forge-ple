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
      # without the documents at the start of the conversation: OpeningTest has them
      for name, value in {"EVIDENCE_MODE": mode, "REVIEW_MODE": review, "OPENING_PACK": 0, **patches}.items():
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
    self.assertEqual(list(looks), ["answer", "after the fix", "end"])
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
    agent = types.SimpleNamespace(evidence=checks, path=lambda p: p)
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
      self.assertEqual(self.play(*self.WORK, EVIDENCE_LOOK_SEC=5.5), DONE)
    self.assertIn("took longer than", self.looks()["answer"]["error"])
    self.assertEqual(went_on, [False, True], "the first one's thread ended early, the last look ran")
    self.assertEqual(self.notes(), [])
    self.assertIs(asyncio.run(harness.Agent.look(types.SimpleNamespace(evidence=object()), "answer", 4.9)), False, "too little time to begin")

  def test_what_an_older_look_found_is_not_told_at_the_end(self):
    check, n = evidence.Evidence.check, []

    def last_fails(*args, **kwargs):
      n.append(1)
      if len(n) == 4:
        raise RuntimeError("made-up failure")
      return check(*args, **kwargs)
    with mock.patch.object(evidence.Evidence, "check", last_fails):
      answer = self.play(*self.WORK, "Both files are saved.")
    self.assertEqual((len(n), answer), (4, "Both files are saved."))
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

  def test_a_hanging_writer_does_not_hold_the_round(self):
    hang = lambda body: (200, "text/event-stream", [15.0])
    answer = self.play([save("output/memo.md", MEMO)], [save("output/table.csv", TABLE.format("0.896"))], DONE,
                       [save("output/table.csv", TABLE.format("0.057"))], DONE, aside=hang, W1_AT=0.0, W2_AT=0.0)
    self.assertTrue(answer.startswith(DONE))
    self.assertLess(self.took, 12)
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.057"))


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

  def test_while_a_backup_writer_works(self):
    self.cancel([self.hang], lambda r: len(r.mock.chats) >= 2, aside=self.hang, W1_AT=0.0)

  def test_while_a_reviewer_reads(self):
    said = self.cancel([self.FILES, DONE], lambda r: len(r.mock.chats) >= 3, aside=self.hang, mode="observe", review="quick")
    self.assertEqual(said, DONE)

  def test_while_it_waits_after_a_429(self):
    busy = lambda body: (429, "application/json", [b'{"error": {"message": "slow down"}}'])
    self.cancel([busy], lambda r: len(r.mock.chats) >= 1, direct=True)

  def test_while_files_are_read(self):
    mark = os.path.join(rig.tempfile.mkdtemp(prefix="mark_"), "reading")
    slow = f"import time\nopen({mark!r}, 'w').close()\ntime.sleep(30)\n"
    said = self.cancel([self.FILES, DONE], lambda r: os.path.exists(mark), EXTRACT_PY=slow)
    self.assertEqual(said, DONE)

  def test_while_the_files_are_compared(self):
    began = []

    def slow(*args, **kwargs):
      began.append(1)
      time.sleep(4)
    with mock.patch.object(evidence.Evidence, "check", slow):
      self.assertEqual(self.cancel([self.FILES, DONE], lambda r: began), DONE)


if __name__ == "__main__":
  unittest.main()
