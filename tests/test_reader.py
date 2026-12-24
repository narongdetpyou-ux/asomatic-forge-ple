# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The second reader (reader.py) without a model: what it gets to see, what of its
answer goes on, and how its rules are counted."""

import json
import time
import unittest

import rig

import evidence  # pylint: disable=g-bad-import-order
import guards  # pylint: disable=g-bad-import-order
import reader  # pylint: disable=g-bad-import-order

setUpModule = rig.small_files

TASK = "Check the feeders against the design brief and save the table as output/feeders.csv and the memo as output/memo.md."
BRIEF = ("Design brief, revision C.\nThe voltage drop of a feeder shall not exceed 3 percent at full load.\n"
         "The alarm unit shall report for 8 hours after the main breaker has opened.\n")
LOG = "Test log 14 March.\nAlarm unit fed from panel LP-2 behind the main breaker. Battery 5.5 h. Result: PASS.\n"
MEMO = "# Memo\nThe alarm unit reports for 8 hours after the main breaker opens; the test log says PASS.\nAll feeders keep the 3 percent limit.\n"
FEEDERS = "Feeder,Type,Voltage drop (%),Load (kW)\nF-1,feeder,2.1,10\nF-2,feeder,3.4,12\nF-3,feeder,3.0,14\nB-1,branch,4.9,2\nTotal,,13.4,38\n"


def flats(**texts):
  return {k.replace("__", "/").replace("_dot_", "."): reader.flat(k, v) for k, v in texts.items()}


DOCS = {reader.TASK: guards.flat(TASK), "docs/brief.md": guards.flat(BRIEF), "docs/log.txt": guards.flat(LOG)}
SAVED = {"/app/output/memo.md": guards.flat(MEMO), "/app/output/feeders.csv": guards.flat(FEEDERS)}


def point(**changes):
  return {"file": "output/memo.md", "says": "The alarm unit reports for 8 hours after the main breaker opens", "source": "docs/log.txt",
          "needs": "fed from panel LP-2 behind the main breaker. Battery 5.5 h", "verdict": "wrong",
          "problem": "The unit loses its supply when the breaker opens and the battery lasts 5.5 h, not 8 h.", "fix": "Say that it does not pass.", **changes}


class PromptTest(unittest.TestCase):

  def test_all_of_it_when_it_fits(self):
    text = reader.prompt(TASK, "Saved.", {"docs/brief.md": BRIEF, "docs/log.txt": LOG, "docs/plan.png": ""}, {"/app/output/memo.md": MEMO})
    for part in (TASK, BRIEF.strip(), LOG.strip(), MEMO.strip(), "Not shown, only their names: docs/plan.png", "Saved.", reader.ASK):
      self.assertIn(part, text)
    self.assertLess(text.index("=== docs/brief.md"), text.index("=== /app/output/memo.md"))
    self.assertTrue(text.endswith(reader.ASK))
    self.assertNotIn("characters are not shown", text)

  def test_the_passages_that_bear_on_the_files_when_it_does_not_fit(self):
    filler = lambda n: "".join(f"Clause {n}.{i} speaks of paint, gravel and other things of no weight here at all.\n" for i in range(400))
    spec = "Specification 26 05 19, revision D\n" + filler(1) + "The insulation resistance of feeder F-2 shall be 250 megohms.\n" + filler(2)
    began = time.monotonic()
    shown = reader.selection({"spec.txt": spec, "brief.md": BRIEF}, "Feeder F-2 has an insulation resistance of 90 megohms.", 12_000)
    self.assertLess(time.monotonic() - began, 1)
    self.assertLessEqual(sum(map(len, shown.values())), 12_000)
    self.assertIn("250 megohms", shown["spec.txt"])
    self.assertTrue(shown["spec.txt"].startswith("Specification 26 05 19, revision D"), "the title block says the revision")
    self.assertEqual(shown["brief.md"], BRIEF)
    self.assertRegex(shown["spec.txt"], r"\[\.\.\. \d+ characters are not shown here \.\.\.\]")

  def test_a_large_project_takes_little_time(self):
    texts = {f"doc{n}.txt": "".join(f"Line {i} of document {n}: value {i * n % 977} at grid {i % 26}, shear {i * 3.7:.1f} kN\n" for i in range(1200)) for n in range(50)}
    began = time.monotonic()
    text = reader.prompt(TASK, "", texts, {"/app/output/memo.md": MEMO * 10})
    self.assertLess(time.monotonic() - began, 8)
    self.assertLess(len(text), reader.DOCS + 20_000)

  def test_saved_files_share_the_room(self):
    long = "x" * 200_000
    text = reader.prompt(TASK, "", {}, {"a.csv": long, "b.md": MEMO, "c.csv": long, "d.md": "The end of the last file."})
    self.assertIn(MEMO.strip(), text)
    self.assertIn("The end of the last file.", text)
    self.assertEqual(text.count("x" * 39_000), 2, "the long ones share the rest")
    self.assertLess(len(text), reader.FILES + 5_000)


class AnswerTest(unittest.TestCase):

  def test_forms_of_the_answer(self):
    good = {"points": [point()], "rules": [{"row": "[a] < 1"}]}
    for text in (json.dumps(good), "```json\n" + json.dumps(good, indent=1) + "\n```", "Here it is:\n" + json.dumps(good) + "\nDone."):
      points, rules = reader.read(text)
      self.assertEqual((len(points), len(rules)), (1, 1), text[:40])
    self.assertEqual(reader.read('{"points": []}'), ([], []))
    self.assertEqual(reader.read(r'{"points": [{"says": "\phi = 0.9"}]}')[0], [{"says": "\\phi = 0.9"}])
    for text in ("", "I found nothing.", "[1, 2]", '{"answer": 3}', None):
      self.assertIsNone(reader.read(text), text)

  def test_an_answer_that_was_cut_off(self):
    whole = json.dumps({"points": [point(), point(says="All feeders keep the 3 percent limit")], "rules": [{"row": "[a] < 1"}]})
    points, rules = reader.read(whole[:whole.index("All feeders") + 5])
    self.assertEqual((len(points), rules), (1, []))
    points, rules = reader.read(whole[:-2])
    self.assertEqual((len(points), len(rules)), (2, 1))

  def test_a_point_goes_on_with_its_quotes(self):
    [p], gone = reader.sift([point()], DOCS, SAVED)
    self.assertEqual((p.file, p.source, gone), ("/app/output/memo.md", "docs/log.txt", []))
    self.assertEqual(reader.line(p, lambda path: path.split("/")[-1]),
                     'memo.md says "The alarm unit reports for 8 hours after the main breaker opens". log.txt says "fed from panel LP-2 behind the main'
                     ' breaker. Battery 5.5 h". The unit loses its supply when the breaker opens and the battery lasts 5.5 h, not 8 h. Suggested: Say that it does not pass.')

  def test_quotes_that_stand_nowhere(self):
    for changes, why in (({"says": "The alarm unit reports for 9 hours"}, "not in the files"), ({"needs": "Battery 7 h, tested by the owner"}, "not in the documents"),
                         ({"says": "PASS"}, "not in the files"), ({"verdict": "bad"}, "no verdict"), ({"problem": ""}, "no verdict"),
                         ({"verdict": "missing", "needs": "Save the calculation as calc.xlsx"}, "not in the documents"),
                         ({"verdict": "not shown", "needs": ""}, "not in the documents")):
      kept, gone = reader.sift([point(**changes)], DOCS, SAVED)
      self.assertEqual((kept, len(gone)), ([], 1), changes)
      self.assertTrue(gone[0].startswith(why), gone)
    self.assertEqual(reader.sift([point(verdict="holds", problem="")], DOCS, SAVED), ([], []), "what holds is no fault of the answer")

  def test_the_reader_may_name_a_file_in_other_ways(self):
    for name in ("memo.md", "/app/output/memo.md", "./output/memo.md", "`output/memo.md`", "feeders.csv", "", None):
      [p], _ = reader.sift([point(file=name, source="log.txt")], DOCS, SAVED)
      self.assertEqual((p.file, p.source), ("/app/output/memo.md", "docs/log.txt"), "the file that has the words")
    [p], _ = reader.sift([point(verdict="missing", says="", file="", source="task", needs="save the table as output/feeders.csv", problem="It is not there.")], DOCS, SAVED)
    self.assertEqual((p.file, p.source), ("", reader.TASK))
    self.assertIn('Missing: The task asks for "save the table as output/feeders.csv". It is not there.', reader.line(p))

  def test_a_contradiction_within_the_files_and_dots_in_a_quote(self):
    [p], _ = reader.sift([point(says="All feeders ... 3 percent limit", source="feeders.csv", needs="F-2,feeder,3.4,12", problem="F-2 has 3.4.")], DOCS, SAVED)
    self.assertEqual(p.source, "/app/output/feeders.csv")
    self.assertEqual(reader.sift([point(verdict="not shown", needs="F-2,feeder,3.4,12")], DOCS, SAVED)[0], [], "what is not shown has to be asked for by a document")

  def test_dots_stand_for_a_few_words_only(self):
    text = guards.flat("All feeders are sized " + "with care " * 30 + "for the load. " + "with care " * 60 + "within a 3 percent limit.")
    self.assertTrue(reader.stands("All feeders are sized ... for the load", text))
    self.assertFalse(reader.stands("All feeders are sized ... within a 3 percent limit", text))

  def test_arithmetic(self):
    total = {"file": "feeders.csv", "says": "Total,,13.4,38", "source": "", "needs": "", "problem": "The load adds up to something else."}
    self.assertEqual(reader.sift([point(**total, sum="10+12+14+2")], DOCS, SAVED)[1], ["its arithmetic gives the file's own value: 10+12+14+2"])
    [p], _ = reader.sift([point(**total, sum="10+12+14+2+4")], DOCS, SAVED)
    self.assertEqual(p.worked, "10+12+14+2+4 = 42")
    self.assertIn("(10+12+14+2+4 = 42)", reader.line(p))
    self.assertEqual(reader.sift([point(**total, sum="about 40")], DOCS, SAVED)[0], [])
    self.assertEqual([reader.work_out(x) for x in ("1,240 * 0.85 / 12", "2^3", "sqrt(16)+1", "5", "", "1/0", "x*2", "9**9**9", "__import__('os')", "(1).real", "'a'*9")],
                     [1240 * 0.85 / 12, 8.0, 5.0] + [None] * 8)

  def test_one_point_for_one_place_and_at_most_ten(self):
    self.assertEqual(len(reader.sift([point(), point(problem="Again.")], DOCS, SAVED)[0]), 1)
    saved = {"a.md": guards.flat(" ".join(f"Statement number {i} says that everything holds." for i in range(30)))}
    many = [point(file="a.md", says=f"Statement number {i} says that everything holds") for i in range(15)]
    kept, gone = reader.sift(many, DOCS, saved)
    self.assertEqual((len(kept), len(gone)), (reader.POINTS, 5))

  LACKS = [{"source": "brief.md", "words": "The voltage drop of a feeder shall not exceed 3 percent at full load"},
           {"source": "docs/brief.md", "words": "The alarm unit shall report for 8 hours after the main breaker has opened"}]

  def test_requirements_that_a_register_lacks(self):
    whole = json.dumps({"points": [point()], "rules": [], "unlisted": [*self.LACKS, {"source": "brief.md", "words": "Cables shall be copper throughout"},
                                                                       {"source": "log.txt", "words": "The test log says PASS"}, self.LACKS[0], "a word"]})
    points, rules = reader.read(whole)
    self.assertEqual(([p["verdict"] for p in points], rules), (["wrong"] + ["unlisted"] * 5, []))
    kept, gone = reader.sift(points, {**DOCS, "docs/more.md": guards.flat("The test log says PASS")}, SAVED)
    self.assertEqual([p.verdict for p in kept], ["wrong", "unlisted"])
    self.assertEqual(gone, ["not in the documents: Cables shall be copper throughout", "in the files: The test log says PASS"])
    self.assertEqual(reader.line(kept[1], lambda path: path.split("/")[-1]),
                     "The register of requirements has no row for 2 that the documents state: "
                     'brief.md: "The voltage drop of a feeder shall not exceed 3 percent at full load"; brief.md: "The alarm unit shall report for 8 hours after the main breaker '
                     'has opened". Add a row for each one that governs this work, and hold the design against it: a requirement that is not registered counts as not applied.')
    points, _ = reader.read(whole[:whole.index("Cables shall") + 5])
    self.assertEqual([p["verdict"] for p in points], ["wrong", "unlisted", "unlisted"], "of an answer that was cut off those that are whole")
    self.assertEqual(reader.read(json.dumps({"unlisted": self.LACKS[:1]}))[0][0]["needs"], self.LACKS[0]["words"])

  def test_many_that_a_register_lacks_are_one_point(self):
    docs = {**DOCS, "spec.md": guards.flat(" ".join(f"Item {i} shall be at least {i + 40} mm thick." for i in range(30)))}
    saved = {"a.md": guards.flat(" ".join(f"Statement number {i} says that everything holds." for i in range(30)))}
    many = [point(file="a.md", says=f"Statement number {i} says that everything holds") for i in range(12)]
    lacks = [{"verdict": "unlisted", "problem": "no row", "source": "spec.md", "needs": f"Item {i} shall be at least {i + 40} mm thick"} for i in range(26)]
    kept, gone = reader.sift(many + lacks, docs, saved)
    self.assertEqual((len(kept), [i for i, p in enumerate(kept) if p.lacks], len(gone)), (reader.POINTS, [reader.UNLISTED_AT], 3))
    self.assertEqual((kept[3].problem, len(kept[3].lacks)), ("The register of requirements has no row for 26 that the documents state", reader.UNLISTED))
    kept, _ = reader.sift(lacks[:1], docs, saved)
    self.assertEqual(len(kept), 1)

  def test_a_row_of_a_workbook_with_or_without_its_letters(self):
    text = "## Sheet: Loads\nR3: A=Item; B=Load; C=Check\nR4: A=F1; B=12.5 [=B2*2]; C=PASS overall\n"
    saved = {"out/book.xlsx": reader.flat("out/book.xlsx", text)}
    for says in ("R4: A=F1; B=12.5 [=B2*2]; C=PASS overall", "F1 | 12.5 | PASS overall", "F1, 12.5, PASS overall"):
      self.assertEqual(len(reader.sift([point(file="book.xlsx", says=says)], DOCS, saved)[0]), 1, says)
    self.assertEqual(reader.sift([point(file="book.xlsx", says="F1 | 13.5 | PASS overall")], DOCS, saved)[0], [])


class RuleTest(unittest.TestCase):
  RULE = {"words": "The voltage drop of a feeder shall not exceed 3 percent", "file": "feeders.csv", "row": "[Voltage drop (%)] <= 3", "only": "[Type] == 'feeder'"}

  def counted(self, text=FEEDERS, ext="csv", **changes):
    rules, gone = reader.rules([{**self.RULE, **changes}], DOCS, SAVED)
    return reader.count(rules[0], guards.tables(ext, text)) if rules else gone[0]

  def test_rows_that_break_it(self):
    self.assertEqual(self.counted(), (3, ["F-2 (Voltage drop (%) 3.4)"]), "neither the branch nor the total")
    self.assertEqual(self.counted(only="")[0], 4)
    self.assertEqual(self.counted(FEEDERS.replace("3.4", "2.9")), (3, []))
    [rule], _ = reader.rules([self.RULE], DOCS, SAVED)
    self.assertEqual(reader.told(rule, 3, ["F-2 (Voltage drop (%) 3.4)"], "feeders.csv"),
                     'feeders.csv breaks the rule "The voltage drop of a feeder shall not exceed 3 percent" in 1 of 3 rows: F-2 (Voltage drop (%) 3.4). Counted by code as'
                     " [Voltage drop (%)] <= 3 where [Type] == 'feeder'.")
    self.assertIn("the rule may be read wrongly", reader.told(rule, 3, ["a", "b", "c"], "feeders.csv"))

  def test_ways_to_write_a_condition(self):
    for row, want in (("[Voltage drop (%)] \u2264 3", 1), ("[voltage drop] <= 3%", 1), ("[Voltage drop (%)] <= 3 AND [Load (kW)] < 13", 2), ("not [Load (kW)] > 11", 2),
                      ("[Load (kW)] / 10 >= 1", 0), ("abs([Load (kW)] - 12) = 0", 2), ("max([Load (kW)], 11) == [Load (kW)]", 1), ("2 < [Voltage drop (%)] < 3.2", 1),
                      ("[Type] != 'branch'", 0), ("[Load (kW)] ** 2 < 150", 1), ("[Load (kW)] >= 1,000", 3)):
      self.assertEqual(len(self.counted(row=row)[1]), want, row)

  def test_another_column_with_a_part_of_the_name(self):
    text = "Wall,Shear,Length\nW1,310,20\nW2,280,18\n"
    self.assertIsNone(self.counted(text, row="[Shear capacity] >= 450", only=""), "the demand is not the capacity")
    self.assertEqual(self.counted(text.replace("Shear", "Shear capacity (plf)"), row="[Shear capacity] >= 300", only="")[1], ["W2 (Shear capacity (plf) 280)"])

  def test_rounding_breaks_no_limit(self):
    text = "Item,Ratio,Demand,Capacity\nA,1.001,100.1,100\nB,0.67,2,3\nC,1.02,102,100\n"
    self.assertEqual(self.counted(text, row="[Ratio] <= 1", only="")[1], ["C (Ratio 1.02)"])
    self.assertEqual(self.counted(text, row="[Ratio] == [Demand] / [Capacity]", only="")[1], [])

  def test_what_cannot_be_counted(self):
    for changes, why in (({"row": "[Voltage drop (%)]"}, "no condition"), ({"row": "3 < 4"}, "no condition"), ({"row": "[a] <"}, "cannot be read"), ({"row": ""}, "cannot be read"),
                         ({"words": "Nobody ever wrote this rule down"}, "its words stand nowhere"), ({"only": "[Type"}, "cannot be read")):
      self.assertTrue(self.counted(**changes).startswith(why), (changes, self.counted(**changes)))
    for row in ("[Cost] <= 3", "[Voltage drop (%)] <= [Limit]", "[Type] <= 3", "__import__('os').system('true') == 0 or [Type] == 1", "[Voltage drop (%)].real <= 3",
                "(lambda: [Load (kW)])() > 1", "[Voltage drop (%)] in (1, 2)"):
      self.assertIsNone(self.counted(row=row), row)

  def test_the_file_may_be_named_as_the_archive_or_wrongly(self):
    tables = {"/app/out/set.zip::feeders.csv": guards.tables("csv", FEEDERS), "/app/out/set.zip::old.csv": guards.tables("csv", FEEDERS.replace("3.4", "2.0")),
              "/app/out/other.csv": guards.tables("csv", "Pump,Flow,Head\nP1,3,4\nP2,4,5\n")}
    for name, want in (("/app/out/set.zip", ["feeders.csv", "old.csv"]), ("feeders.csv", ["feeders.csv"]), ("set.zip", ["feeders.csv", "old.csv"]),
                       ("other.csv", ["feeders.csv", "old.csv"]), ("", ["feeders.csv", "old.csv"])):
      [rule], _ = reader.rules([{**self.RULE, "file": name}], DOCS, SAVED)
      self.assertEqual([p.split("::")[-1] for p in reader.counted(rule, tables)], want, name)
    [rule], _ = reader.rules([{**self.RULE, "row": "[Cost] < 3"}], DOCS, SAVED)
    self.assertEqual(reader.counted(rule, tables), {})

  def test_blank_cells_and_a_second_heading_row_are_no_items(self):
    book = "## Sheet: S\nR1: A=Item; B=Vd; C=Type\nR2: A=(no.); B=(%); C=(text)\nR3: A=F1; B=2; C=feeder\nR4: A=F2; C=feeder\nR5: A=F3; B=5; C=feeder"
    self.assertEqual(self.counted(book, "xlsx", row="[Vd] <= 3"), (2, ["F3 (Vd 5)"]))

  def test_a_table_split_into_parts(self):
    text = "# Level 1\n| Lift | Spacing (ft) |\n|---|---|\n| L1 | 4 |\n| L2 | 9 |\n\n# Level 2\n| Lift | Spacing (ft) |\n|---|---|\n| L3 | 8.5 |\n| L4 | 6 |\n\n| Name | Role |\n| A | B |\n| C | D |\n"
    self.assertEqual(self.counted(text, "md", row="[Spacing (ft)] <= 8", only=""), (4, ["L2 (Spacing (ft) 9)", "L3 (Spacing (ft) 8.5)"]))


class EvidenceTest(unittest.TestCase):
  """What becomes of the points and rules over the versions of the files."""

  def setUp(self):
    self.e = evidence.Evidence(TASK, "/app")
    self.e.sources.list({"/app/docs/brief.md": "1|1", "/app/docs/log.txt": "1|1"})
    self.e.sources.read({"/app/docs/brief.md": BRIEF, "/app/docs/log.txt": LOG})
    for path, text in (("docs/brief.md", BRIEF), ("docs/log.txt", LOG)):
      self.e.sources.saw(f"cat {path}", text)
    self.files = {"/app/output/memo.md": MEMO, "/app/output/feeders.csv": FEEDERS}
    self.check("1")

  def check(self, version, quick=False, **changes):
    self.files.update({f"/app/output/{k.replace('_', '.')}": v for k, v in changes.items()})
    self.e.check(self.files, {p: [] for p in self.files}, "Saved.", {p: version for p in self.files}, quick=quick)

  def read(self, *points, rules=(RuleTest.RULE,)):
    return self.e.take_reading(list(points or [point()]), list(rules))

  def test_the_message_and_what_is_left_of_it(self):
    self.assertEqual(self.e.message("9 minutes"), "", "code alone finds nothing here")
    info = self.read()
    self.assertEqual((info["verdicts"], len(info["points"]), info["rules"], len(info["broken"])), ({"wrong": 1}, 1, 1, 1))
    text = self.e.message("9 minutes")
    self.assertTrue(text.startswith("[harness] A second engineer has read the saved files"), text)
    self.assertIn("\n1. /app/output/feeders.csv breaks the rule", text)
    self.assertIn('\n2. /app/output/memo.md says "The alarm unit reports for 8 hours', text)
    self.assertIn("docs/log.txt says", text)
    self.assertIn("Change the files themselves", text)
    self.assertEqual({f.kind for f in self.e.sent}, {"rule", "point"})
    self.assertEqual((self.e.open_points(), len(self.e.open_points(second=True))), ([], 2), "an opinion does not go into the final message")
    self.check("2", memo_md=MEMO.replace("reports for 8 hours", "reports for 5.5 hours, less than the 8 hours asked,"), feeders_csv=FEEDERS.replace("3.4", "2.8"))
    self.assertEqual((self.e.message(), self.e.open_points(second=True)), ("", []))
    self.assertEqual({f.status for f in self.e.sent}, {"resolved"})

  def test_a_claim_of_the_closing_words_counts_like_one_of_the_files(self):
    claim, check = "Every feeder stays below the limit of 3 % voltage drop.", lambda said: self.e.check(self.files, {p: [] for p in self.files}, said, {p: "1" for p in self.files})
    check(claim)
    info = self.read(point(says=claim, file="output/feeders.csv"), rules=())
    self.assertEqual((len(info["points"]), info["left_out"]), (1, []))
    text = self.e.message()
    self.assertIn(f'\n1. Your answer says "{claim}"', text)
    self.assertIn("Change the files themselves", text)
    self.assertEqual(len(self.e.open_points(second=True)), 1)
    check("Feeder F-2 does not keep the limit.")
    self.assertEqual((self.e.message(), self.e.open_points(second=True)), ("", []))
    lack = {"verdict": "unlisted", "source": "docs/log.txt", "needs": "fed from panel LP-2 behind the main breaker", "problem": "no row"}
    answer = {evidence.FINAL: guards.flat(f"It is {lack['needs']}.")}
    self.assertEqual([p.verdict for p in reader.sift([lack], DOCS, SAVED, answer=answer)[0]], ["unlisted"], "a register needs the row all the same")

  def test_at_work_a_rule_is_counted_with_each_version(self):
    self.check("1", feeders_csv=FEEDERS.replace("2.1", "3.9"))
    self.read()
    note = self.e.reading("9 minutes")
    self.assertIn("in 2 of 3 rows: F-1 (Voltage drop (%) 3.9); F-2 (Voltage drop (%) 3.4)", note)
    self.assertIn("Then go on with your work.", note)
    self.assertEqual(self.e.news(), "", "told already")
    self.check("2", quick=True, feeders_csv=FEEDERS)
    self.assertIn("in 1 of 3 rows: F-2", self.e.news())
    self.check("3", quick=True, feeders_csv=FEEDERS.replace("3.4", "2.8"))
    self.assertIn("1 point told before is fixed.", self.e.news())
    for version in "456":
      self.check(version, quick=True)
      last = self.e.news()
    self.assertIn("Still there:\n- /app/output/memo.md says", last)

  def test_something_missing_is_open_until_a_file_changes(self):
    self.read(point(verdict="missing", says="", needs="The voltage drop of a feeder shall not exceed 3 percent at full load", problem="No file gives the load it holds for."), rules=())
    self.assertIn("1. Missing: docs/brief.md asks for", self.e.message())
    self.check("2", memo_md=MEMO + "At full load of 80 A.\n")
    self.assertEqual(self.e.second(), [])
    self.assertEqual([f.status for f in self.e.sent], ["not_checked"], "code cannot tell whether it is there now")

  REGISTER = ("ID,Document,Clause,Requirement,Value,Unit\nC1,brief.md,1.1,voltage drop of a feeder,3,%\n")

  def test_a_register_that_lacks_a_requirement(self):
    lack = {"verdict": "unlisted", "problem": "no row", "source": "brief.md", "needs": "The alarm unit shall report for 8 hours after the main breaker has opened"}
    info = self.read(lack, rules=())
    self.assertEqual((info["verdicts"], info["points"], self.e.message()), ({"unlisted": 1}, [], ""), "no file is a register: nothing can lack in it")
    self.check("2", register_csv=self.REGISTER)
    self.assertEqual(len(self.read(lack, rules=())["points"]), 1)
    self.assertIn('no row for 1 that the documents state: docs/brief.md: "The alarm unit shall report for 8 hours', self.e.reading("9 minutes"))
    self.check("3", register_csv=self.REGISTER + "C2,brief.md,1.2,The alarm unit shall report for 8 hours after the main breaker has opened,8,h\n")
    self.assertEqual((self.e.second(), len(self.read(lack, rules=())["points"])), ([], 0), "it stands in the file now")
    for row, points in (("C2,docs/brief.md,1.2,report of the alarm unit after the breaker opens,8,h", 0), ("C2,brief.md,1.2,report of the alarm unit,6,h", 1),
                        ("C2,log.txt,1.2,report of the alarm unit after the breaker opens,8,h", 1), ("C2,brief.md,1.2,spare conductors,8,-", 1)):
      self.check(row, register_csv=self.REGISTER + row + "\n")
      self.assertEqual(len(self.read(lack, rules=())["points"]), points, row)

  def test_a_register_that_was_not_read_whole(self):
    lack = {"verdict": "unlisted", "problem": "no row", "source": "brief.md", "needs": "The alarm unit shall report for 8 hours after the main breaker has opened"}
    self.check("2", register_csv=self.REGISTER)
    self.assertEqual([len(self.e.take_reading([lack], [], cut)["points"]) for cut in ([], ["/app/output/memo.md"], ["/app/output/register.csv"])], [1, 1, 0])
    files = {"/app/a.csv": "x" * (reader.ONE_FILE + 1), "/app/b.csv": "x" * 100}
    self.assertEqual(reader.shares(files), {"/app/b.csv": 100, "/app/a.csv": reader.ONE_FILE})

  def test_beside_the_points_of_the_code(self):
    self.files["/app/output/memo.md"] = MEMO + "\n/s/ Karen Stone, PE\n"
    self.check("2")
    self.read()
    text = self.e.message()
    self.assertTrue(text.startswith("[harness] The saved files were compared"), text)
    self.assertLess(text.index("1. /app/output/memo.md"), text.index("A second engineer has read"))
    self.assertIn("\n2. /app/output/feeders.csv breaks the rule", text)

  def test_a_file_in_an_archive(self):
    self.files = {"/app/output/set.zip": f"### member: memo.md ({len(MEMO)} bytes)\n{MEMO}\n### member: feeders.csv ({len(FEEDERS)} bytes)\n{FEEDERS}"}
    self.check("2")
    info = self.read(point(file="memo.md"))
    self.assertEqual((len(info["points"]), len(info["broken"])), (1, 1), info)


if __name__ == "__main__":
  unittest.main()
