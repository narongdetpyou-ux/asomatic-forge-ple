# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Files that are there and hold next to nothing, and a model that stops too early.
In 12 runs of 23 Dec 2026 a small model ended the work itself after 27 to 185 of its
1,200 seconds: papers of a title and headings, tables with one row, a building model
of one element. Made-up data, a scripted model, loopback only."""

import asyncio
import json
import time
import types
import unittest

import rig
from test_bim import model_file, needs_library, walls
from test_evidence_run import RunTest, save
from test_pace import PaceRun

import bim  # pylint: disable=g-bad-import-order
import evidence  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order
import guards  # pylint: disable=g-bad-import-order
import harness  # pylint: disable=g-bad-import-order

SAID = ("The footing at grid B carries the roof and two floors, so its load is the sum of the three areas times their loads. The soil report"
        " gives stiff clay down to forty feet, and the blow counts rise with depth. The settlement comes from the layers below the footing,"
        " each with its own modulus, and the sum stays below the limit of the design brief at every grid line.")
STUB = "# Footing review\n\n## 1. Basis\n\n## 2. Loads\n\n## 3. Settlement\n"
PAPER = f"# Footing review\n\n## 1. Basis\n\n{SAID}\n\n## 2. Loads\n\nThe loads are in loads.csv.\n\n## 3. Settlement\n\n{SAID}\n"
HEAD = "Item,Load (kip),Width (ft)\n"
ROWS = HEAD + "\n".join(f"F{i},{100 + 7 * i},{4 + 0.5 * i}" for i in range(1, 8))


def workbook(**sheets):
  """The text of a workbook as the harness reads it."""
  row = lambda n, cells: f"R{n}: " + "; ".join(f"{column}={said}" for column, said in zip("ABCDEFG", cells))
  return "\n".join("\n".join([f"## Sheet: {name}", *(row(n, cells) for n, cells in enumerate(rows, 1))]) for name, rows in sheets.items())


class PaperTest(unittest.TestCase):
  """Papers of a title and headings."""

  def thin(self, text, name="review.md", ext=""):
    return guards.thin(name, ext or name.rsplit(".", 1)[1], text)

  def test_headings_alone(self):
    sign = self.thin(STUB)
    self.assertTrue(sign.sure)
    self.assertEqual(sign.problem, "holds 8 words in all and has nothing under 3 of its 4 headings (1. Basis, 2. Loads, 3. Settlement):"
                     " write out what the task asks this file to say")
    self.assertIsNone(self.thin(PAPER))

  def test_a_few_words_or_enough(self):
    words = SAID.split()
    self.assertIn("holds 49 words in all: write out", self.thin(" ".join(words[:49])).problem)
    self.assertIsNone(self.thin(" ".join(words[:50])))
    self.assertEqual([self.thin(" ".join(words[:n])).sure for n in (29, 30, 49)], [True, False, False], "a short answer may be all that is wanted")

  def test_a_short_answer_with_a_result(self):
    answer = "# Answer\n\nThe governing load is 42.6 kN/m (1.2D + 1.6L). Use a W310x39: Mu/phiMn = 0.87, deflection L/412. Adequate.\n"
    for text, sure in ((answer, False), (answer.replace("# Answer\n\nThe", "**The"), False), ("# Answer\n\nThe load is given in the brief, and the beam that was chosen for it holds. Adequate.\n", True), ("Lateral package, initial draft, allowable stress design 0.6 W", True),
                       ("- Took the lengths from the plans A-11 and A-12.\n- A waste of 7% is included.", True), ("# The governing load at the grid line is 42.6 kN/m.\n", True),
                       ("This report will size the beam for the 6 m span. To be completed.", True), ("TODO: check the load of 42.6 kN/m and write the rest.", True),
                       ("The details are given in item 3 in the appendix.", True), ("Holds. The load is 42.6 kN/m. The rest is to be confirmed.", False),
                       ("The total load on the roof is approx. 42 kN.", False), ("The required pipe size is max. 150 mm.", False), ("The load follows. Then approx. 42 kN", True)):
      with self.subTest(text):
        self.assertEqual(self.thin(text).sure, sure)

  def test_what_the_extraction_adds_is_not_the_papers(self):
    pages = "\n".join(f"--- page {n} ---" for n in range(1, 60))
    slides = "\n".join(f"## slide{n}.xml" for n in range(1, 60))
    for marks, name in ((pages, "report.pdf"), (slides, "report.pptx"), ("[the file holds 0 images and 0 charts]\n## Headers, footers and notes", "report.docx")):
      with self.subTest(name):
        self.assertIn("holds 3 words in all", self.thin(f"{marks.replace('0 images', 'no images')}\nConveyance Study Report\n", name).problem)

  def test_long_and_yet_empty_below_its_headings(self):
    half = f"# Specification\n\n## 1.1 Summary\n\n{SAID}\n\n{SAID}\n\n## 1.2 References\n\n## 1.3 Submittals\n\n## 1.4 Warranty\n"
    self.assertEqual(self.thin(half).problem, "has nothing under 3 of its 5 headings (1.2 References, 1.3 Submittals, 1.4 Warranty): write out what the task"
                     " asks this file to say")
    self.assertIsNone(self.thin(half.replace("## 1.4 Warranty\n", f"## 1.4 Warranty\n\n{SAID}\n")), "two may be so on purpose")
    many = half + "".join(f"\n## 2.{n} Part\n\n{SAID}\n" for n in range(1, 9))
    self.assertIsNone(self.thin(many), "3 of 13 are fewer than a quarter")
    self.assertTrue(self.thin(half + "".join(f"\n## 2.{n} Part\n\n{SAID}\n" for n in range(1, 8))), "3 of 12 are a quarter")

  def test_which_headings_have_nothing_under_them(self):
    for text, empty, heads in (
        ("# A\n## B\ntext\n", [], 2),  # a heading of a lower level is something
        ("# A\n## B\n# C\ntext\n", ["B"], 3),
        ("PART 1 GENERAL\n1.1 SUMMARY\nThe section.\n1.2 REFERENCES\nPART 2 PRODUCTS\n-- End of Section --\n", ["1.2 REFERENCES", "PART 2 PRODUCTS"], 4),
        ("**1.1 SCOPE**\nEnd of report\n", ["1.1 SCOPE"], 1),
        ("SECTION 26 05 19\nPART A\nSection of the wall is thick\n", ["SECTION 26 05 19"], 2),
        ("1.5 kN per metre of wall\n2.0 m\n", [], 0),  # numbers, not headings
        ("1.1 REFERENCES\n1.1.1 ASTM A615\n1.1.2 ASTM A992\n1.1.3 ACI 301\n1.2 SUBMITTALS\nNone.\n", [], 2),  # a list
        ("PART 1 GENERAL\nPART 2 PRODUCTS\nPART 3 EXECUTION\n", ["PART 1 GENERAL", "PART 2 PRODUCTS", "PART 3 EXECUTION"], 3),
        ("# Guide\n```bash\n# install\n# configure\n# run\n```\ntext\n", [], 1),  # comments in a program
        ("# Loads\ntext\n# Prepared by\n# Signature\n# Date\n", [], 4),  # for a person to fill in
        ("# 7. Engineer's Seal and Signature\n# Approvals\n# Sign-off\n# Checked by / Date\n", [], 4),
        ("# Reviewer Signature\n# Authorized Signature\n# Signature of Responsible Engineer\n# Certification and Seal\n# Structural Engineer's Stamp\n", [], 5),
        ("# Pump seals\n# Schedule dates\n# Permit approvals\n# Traffic signs\n", ["Pump seals", "Schedule dates", "Permit approvals", "Traffic signs"], 4),
        ("# Mechanical seals\n# Certification\n", ["Mechanical seals", "Certification"], 2),
        ("# Updated design\n# Signals\n", ["Updated design", "Signals"], 2),
        (f"# {'A long line ' * 9}\n# B\ntext\n", [], 1),
    ):
      with self.subTest(text[:40]):
        self.assertEqual(guards.bare(text), (empty, heads))

  def test_a_table_of_contents_is_no_heading_without_text(self):
    lines = ("1.1 SUMMARY", "1.2 REFERENCES", "1.3 SUBMITTALS")
    for dots in (" ........ ", " "):
      with self.subTest(dots):
        paper = "\n".join(f"{x}{dots}{n}" for n, x in enumerate(lines, 3)) + "\n" + "\n".join(f"{x}\n{SAID}" for x in lines)
        self.assertEqual(guards.bare(paper), ([], 3))
        self.assertIsNone(self.thin(paper, "spec.docx"))

  def test_files_that_may_be_short(self):
    for name in ("README.md", "cover_letter.docx", "title-sheet.pdf", "TitleSheet.pdf", "LICENSE.md", "drawing_labels.docx", "notes.txt", "page.html", "run.py", "paper.tex",
                 "output/01_cover_sheet_rev2.pdf", "cover.docx", "cover_letter_to_client.docx", "transmittal_001_structural.docx", "README_calc.md", "Transmittal Letter.docx", "submission.zip::docs/title-block.pdf"):
      with self.subTest(name):
        self.assertIsNone(self.thin(STUB, name))
    for name in ("license_amendment_request.docx", "heat_recover.docx", "recovery_plan.docx", "discovery_report.md", "coverage.md", "Subtitles.docx", "title_24_compliance_report.docx", "cover_system_design_report.docx", "TitleVPermitMemo.docx",
                 "transmittal_review_report.docx", "cover_pages/design_memo.docx"):
      with self.subTest(name):
        self.assertTrue(self.thin(STUB, name).sure)
    for picture in ("[figure]", "[chart]", "[the file holds 3 images]"):
      with self.subTest(picture):
        self.assertIsNone(self.thin(f"Load path\n{picture}\n", "loads.docx"))

  def test_large_texts_take_no_time(self):
    began = time.monotonic()
    for text in ("a" + "." * 100000 + "x", "a" + " " * 100000 + "x", "\n" * 100000 + "x", "```\n" * 50001, "# a\n" * 100000, "1.1 A\n" * 100000, "|" + " " * 3000 + "|\n", "| a" + " " * 3000 + "|\n" * 300):
      guards.thin("review.md", "md", text)
      harness.GOES_ON.search(text)
      harness.GOES_ON.search("I will now " + text)
    self.assertLess(time.monotonic() - began, 5)

  def test_a_pdf_is_sure_only_where_its_name_says_that_it_is_written(self):
    self.assertEqual([self.thin("Sheet A-101 plan", name).sure for name in ("calculations.pdf", "design-basis.pdf", "A-101.pdf", "plan.pdf")], [True, True, False, False])
    self.assertTrue(self.thin(STUB, "A-101.pdf").sure, "headings make it a text")


class TableTest(unittest.TestCase):
  """Tables with a heading and nothing or one thing under it, and data without values."""

  def test_how_many_rows(self):
    self.assertEqual([guards.sizes("csv", HEAD + "F1,1,2\n" * n)[""] for n in range(4)], [0, 1, 2, 2])
    self.assertEqual(guards.sizes("tsv", HEAD.replace(",", "\t") + "F1\t1\t2\n"), {"": 1})
    self.assertEqual(guards.sizes("csv", "F1,1,2\nF2,3,4\n"), {"": 2}, "no heading")
    self.assertEqual(guards.sizes("csv", ""), {})
    self.assertEqual(guards.sizes("md", STUB), {})
    head = ["Item", "Load (kip)", "Width (ft)"]
    book = workbook(Loads=[head], Areas=[["Harbor Point"], head, ["F1", 1, 2]], Sums=[head, ["F1", 1, 2], ["F2", 1, 2]], Notes=[["Made by hand"]])
    self.assertEqual(guards.sizes("xlsx", book), {"Loads": 0, "Areas": 1, "Sums": 2, "Notes": 2})

  def test_data_without_values(self):
    data = {"project": "Harbor Point", "crew": [], "valves": {}, "pumps": None, "start": "", "steps": [], "cost": {"total": 0, "items": [0.0], "final": False}}
    sign = guards.no_rows("json", json.dumps(data))
    self.assertTrue(sign.sure)
    self.assertIn("holds nothing under 5 of its 7 names (crew, valves, pumps, start, steps)", sign.problem)
    self.assertFalse(guards.no_rows("json", json.dumps({**data, "cost": {"items": [{"usd": 12}]}})).sure, "it has results")
    for other in ({"a": [], "b": [], "c": 1}, {"a": [], "b": [], "c": [], "d": 1, "e": 2, "f": 3, "g": 0}, {"a": 0, "b": False, "c": 0.0}, [[], [], []],
                  {"errors": [], "warnings": [], "clashes": [], "status": "checked"}, {"open_points": [], "missing_files": [], "a": [], "b": []},
                  {"clashes_found": [], "violations_detected": [], "errors_list": []}, {"issues_log": [], "warnings_list": [], "exceptionsTaken": []},
                  {"designGaps": [], "failedChecks": [], "review_comments": [], "excluded_panels": []}, {"missing_files": [], "failedChecks": [], "excluded_panels": [], "unmet_loads": []}):
      with self.subTest(other):
        self.assertIsNone(guards.no_rows("json", json.dumps(other)))
    self.assertTrue(guards.no_rows("json", json.dumps({"a": [], "b": [], "c": [], "d": 1, "e": 2, "f": 3})), "half of them")
    for empty in ({"pump_list": [], "valve_table": [], "log": []}, {"open_channel_flow": None, "opening_sizes": [], "pipes": []}, {"failure_modes": [], "gap_analysis": [], "open_channel_flow": None, "openingSizes": [], "notes": ""}, {"version": 1, "devices": [], "panels": [], "circuits": []},
                  {"schema_version": 2.1, "issue_date": 20261223, "devices": [], "panels": [], "circuits": [], "rows": [0, {"n": 0}]}):
      with self.subTest(empty):
        self.assertTrue(guards.no_rows("json", json.dumps(empty)).sure)
    deep = '{"a": [], "b": [], "c": [], "d": ' + "[" * 3000 + "%s" + "]" * 3000 + "}"
    self.assertEqual([guards.no_rows("json", deep % n).sure for n in (0, 7)], [True, False], "however deep it lies")
    self.assertIsNone(guards.no_rows("json", '{"a": [], "b": ['))

  def test_tables_with_one_row(self):
    tables = lambda one, more: {**{(f"t{n}.csv", ""): 1 for n in range(one)}, **{(f"m{n}.csv", ""): 2 for n in range(more)}}
    sign = guards.one_row(tables(4, 1))
    self.assertTrue(sign.sure)
    self.assertIn("is one of 4 tables that have a single row under the heading, of 5 in all (t0.csv, t1.csv, t2.csv, t3.csv): enter every item", sign.problem)
    self.assertEqual([getattr(guards.one_row(tables(*n)), "sure", None) for n in ((1, 0), (2, 0), (2, 1), (3, 2), (3, 3), (3, 8))], [None, False, None, True, False, False])
    self.assertIsNone(guards.one_row({("book.xlsx", s): 1 for s in ("Project Info", "Totals", "Summary", "Governing case")}), "they have one row by right")
    self.assertIsNone(guards.one_row({("project_summary.csv", ""): 1, ("loads.csv", ""): 1}))
    self.assertIsNone(guards.one_row({(name, ""): 1 for name in ("out/project.csv", "project_data.csv", "RevisionLog.csv", "GoverningCases.csv", "title_block.csv", "metadata.csv")}))
    self.assertTrue(guards.one_row({(name, ""): 1 for name in ("project_schedule.csv", "project_takeoff.csv", "metal_quantities.csv", "totalizer_points.csv")}).sure)
    self.assertTrue(guards.one_row({(f"project_summary/{name}.csv", ""): 1 for name in ("loads", "piers", "walls")}).sure, "the folder's name says nothing")
    self.assertEqual(guards.one_row({("project.xlsx", s): 1 for s in ("Loads", "Piers", "Walls")}).sure, True, "the sheet's name decides")
    self.assertIn("(Loads in book.xlsx, areas.csv)", guards.one_row({("book.xlsx", "Loads"): 1, ("areas.csv", ""): 1}).problem)

  def test_words_of_a_template(self):
    opened = lambda ext, text: [s.problem for s in guards.left_open(ext, text)]
    [told] = opened("dxf", "GENERAL NOTES\nREPLACE THIS TEXT WITH YOUR OWN NOTES\nSHEET S-1\n")
    self.assertEqual(told, 'still has the words of a template: "REPLACE THIS TEXT WITH YOUR OWN NOTES"')
    self.assertEqual(len(opened("docx", "INSERT YOUR TEXT HERE")), 1)
    self.assertEqual(opened("docx", "The contractor may replace this text in the drawing after approval."), [], "a sentence")
    self.assertEqual(opened("dxf", "REPLACE THIS VALVE"), [])


class ModelTest(unittest.TestCase):
  """What is said of a building model of a few elements."""

  def test_fewer_than_three(self):
    about = "1 element with a shape (1 IfcBuilding), together 60 x 75 x 9 m, from z = 0 to 9 m"
    self.assertEqual(bim.Report(about=about, count=1).stub(), f"holds next to nothing: {about}. Put in every element that the task asks for")
    self.assertEqual([bool(bim.Report(about=about, count=n).stub()) for n in (0, 2, 3, 60)], [True, True, False, False])
    for other in ({"error": "no time"}, {"cut": 1}, {"faults": ["it cannot be read"]}, {"about": ""}):
      with self.subTest(other):
        self.assertEqual(bim.Report(**{"about": about, "count": 1, **other}).stub(), "", "something else is said of it, or it was not seen whole")

  @needs_library
  def test_the_elements_are_counted(self):
    row = lambda n: walls(*((f"W{k}", (0.0, 1000.0 * k, 0.0), (900, 200, 3000)) for k in range(n))).encode()
    few, enough = (asyncio.run(bim.look(row(n), 25.0)) for n in (2, 3))
    self.assertEqual((few.count, enough.count, enough.stub()), (2, 3, ""))
    self.assertRegex(few.stub(), r"^holds next to nothing: .*2 IfcWall.*\. Put in every element")


class CheckTest(unittest.TestCase):
  """The same as findings of the evidence check."""

  TASK = "Check the footings. Save the memo as /app/output/memo.md, the model as /app/output/model.ifc and the tables in /app/output/."

  def check(self, stubs=None, **files):
    checks = evidence.Evidence(self.TASK, "/app")
    checks.stubs = {f"/app/output/{name}": said for name, said in (stubs or {}).items()}
    files = {f"/app/output/{name.replace('__', '.')}": text for name, text in files.items()}
    checks.check(files, {}, "", {p: "1" for p in files})
    return checks

  def test_what_is_as_good_as_missing(self):
    checks = self.check({"model.ifc": "holds next to nothing: 1 element"}, memo__md=STUB, a__csv=HEAD + "F1,1,2\n", b__csv=HEAD + "F1,3,2\n", c__csv=HEAD + "F1,4,2\n", d__csv=HEAD)
    told = checks.hollow()
    self.assertEqual(len(told), 4)
    for part in ("memo.md holds 8 words in all", "model.ifc holds next to nothing: 1 element", "of 3 tables that have a single row under the heading, of 4 in all (a.csv, b.csv, c.csv)",
                 "d.csv holds a heading and no row"):
      with self.subTest(part):
        self.assertEqual(sum(part in line for line in told), 1)
    self.assertEqual(self.check(memo__md=PAPER, a__csv=ROWS).hollow(), [])

  def test_what_is_only_likely_is_not_counted(self):
    checks = self.check(memo__md=PAPER, a__csv=HEAD + "F1,1,2\n", b__csv=HEAD + "F1,3,2\n")
    self.assertEqual(checks.hollow(), [])
    self.assertIn("one row", {f.kind for f in checks.findings.values() if f.status == "uncertain"})

  def test_a_file_and_its_copy_in_the_package_count_once(self):
    one = HEAD + "F1,1,2\n"
    files = {"/app/output/a.csv": one, "/app/output/b.csv": one.replace("1,2", "3,2"), "/app/output/p.zip::a.csv": one, "/app/output/p.zip::b.csv": one.replace("1,2", "3,2")}
    checks = evidence.Evidence(self.TASK, "/app")
    checks.check(files, {}, "", {p: "1" for p in files})
    [found] = [f for f in checks.findings.values() if f.kind == "one row"]
    self.assertIn("one of 2 tables that have a single row under the heading, of 2 in all", found.problem)

  def test_the_reader_of_the_finished_work_sees_for_himself(self):
    checks = self.check(memo__md=STUB, a__csv=HEAD)
    self.assertIn("memo.md holds 8 words", checks.message())
    self.assertEqual([any("words" in p for p in checks.open_points(end=end)) for end in (False, True)], [True, False])
    self.assertTrue(any("a.csv holds a heading and no row" in p for p in checks.open_points(end=True)))
    self.assertEqual(checks.message(without=evidence.HOLLOW), "", "nothing else is wrong with them")


class StopTest(RunTest):
  """A model that stops with next to nothing in its files, or while it announces its next step."""

  TASK = "Check the footings. The record is in /app/inputs/. Save the memo as /app/output/memo.md and the loads as /app/output/loads.csv."
  DONE = "The memo and the loads are saved."
  EMPTY = [save("output/memo.md", STUB), save("output/loads.csv", HEAD)]
  FULL = [save("output/memo.md", PAPER), save("output/loads.csv", ROWS)]
  READ = ["cat inputs/soil_report.txt inputs/survey_log.txt"]

  def told(self, note):
    """The messages to the model that begin like this one, in order, once per request that brought a new one."""
    begin, out = note.split("{")[0], []
    for body in self.model.bodies:
      found = [m["content"] for m in body["messages"] if m["role"] == "user" and m["content"].startswith(begin)]
      out += found[len(out):]
    return out

  def test_it_goes_back_to_work(self):
    answer = self.play(self.READ, self.EMPTY, self.DONE, self.FULL, self.DONE, task=self.TASK)
    [told] = self.told(harness.HOLLOW_NOTE)
    self.assertIn("memo.md holds 8 words in all and has nothing under 3 of its 4 headings", told)
    self.assertIn("loads.csv holds a heading and no row", told)
    self.assertRegex(told, r"About \d+ minutes are left\. Use them")
    self.assertEqual((answer, self.read("output/loads.csv").strip()), (self.DONE, ROWS))
    self.assertEqual(self.notes(), [], "nothing is left to fix")
    [seen] = rig.rescue_check.events("hollow")
    self.assertEqual((seen["n"], len(seen["points"])), (1, 2))

  def test_a_table_of_one_and_the_same_row(self):
    same = "Wet bulb (F),Dry bulb (F),Hours,Load (tons),Total (kW)\n" + "75,100,219,800,600\n" * 12
    like = HEAD.strip() + ",Cost (USD)\n" + "".join(f"F{i},120,4,5000\n" for i in range(1, 8))
    checks = evidence.Evidence(self.TASK, "/app")
    checks.check({"/app/output/memo.md": PAPER, "/app/output/loads.csv": same, "/app/output/b.csv": like}, {}, "", {f"/app/output/{n}": "1" for n in ("memo.md", "loads.csv", "b.csv")})
    [told] = checks.hollow()
    self.assertIn("loads.csv holds one and the same row 12 times in its 12 rows (Wet bulb (F) 75; ", told, "equal footings may be right")
    self.assertNotIn("one and the same row", checks.message(without=evidence.HOLLOW), "the model has just answered for it")

  def test_files_that_are_right_as_they_are(self):
    why = "The memo is short because the task asks for a note, and there are no loads to list."
    answer = self.play(self.READ, self.EMPTY, self.DONE, why, task=self.TASK)
    self.assertEqual(len(self.told(harness.HOLLOW_NOTE)), 1, "told once for the same files")
    self.assertEqual(self.notes(), [], "and not again as a point to fix")
    self.assertEqual(answer, why)

  def test_only_so_often(self):
    versions = [[save("output/memo.md", STUB + f"\n## {n}. More\n")] for n in range(4, 12)]
    turns = [turn for v in versions for turn in (v, self.DONE)]
    self.play(self.READ, [save("output/loads.csv", ROWS)], *turns, task=self.TASK)
    self.assertEqual(len(self.told(harness.HOLLOW_NOTE)), harness.HOLLOW_MAX)

  def test_not_when_the_checks_only_look_on(self):
    self.assertEqual(self.play(self.READ, self.EMPTY, self.DONE, mode="observe", task=self.TASK), self.DONE)
    self.assertEqual(self.told(harness.HOLLOW_NOTE), [])

  def test_after_the_fix_round_too(self):
    wrong = [save("output/memo.md", PAPER.replace("The loads are", "The load of F1 is [OPEN: roof load] kip. The loads are")), self.FULL[1]]
    self.play(self.READ, wrong, self.DONE, self.EMPTY, self.DONE, self.FULL, self.DONE, task=self.TASK)
    [fix], [back] = self.notes(), self.told(harness.HOLLOW_NOTE)
    self.assertIn("still says OPEN in 1 place", fix)
    self.assertIn("memo.md holds 8 words in all", back)
    self.assertEqual(self.read("output/memo.md").strip(), PAPER.strip())

  def test_whether_there_is_room_for_it(self):
    for left, stop, rounds, goes_on, count in ((600.0, False, 0, True, None), (600.0, False, 1, True, 0), (None, False, 0, True, None), (harness.REVIEW_FIX_MIN_SEC + 19, False, 0, False, 7),
                                               (harness.REVIEW_FIX_MIN_SEC + 20, False, 0, True, None), (600.0, True, 0, False, 7)):
      with self.subTest(left=left, stop=stop, rounds=rounds):
        agent = types.SimpleNamespace(plan_left=lambda left=left: left, margin=lambda: 20.0, budget_stop=stop, hollow=lambda: "a note", messages=[], fix_requests=7, review_rounds=rounds,
                                      ledger=forge.Ledger())
        self.assertEqual((harness.Agent.sent_back(agent), agent.fix_requests, len(agent.messages)), (goes_on, count, int(goes_on)), "a fix round counts its requests anew")

  @needs_library
  def test_a_building_model_of_two_walls(self):
    task = "Build the model of the five walls and save it as /app/output/model.ifc."
    row = lambda n: walls(*((f"W{k}", (0.0, 1000.0 * k, 0.0), (900, 200, 3000)) for k in range(n)))
    self.play(self.READ, model_file(row(2)), "The model is saved.", model_file(row(5)), "The model of five walls is saved.", task=task)
    [told] = self.told(harness.HOLLOW_NOTE)
    self.assertRegex(told, r"- output/model\.ifc holds next to nothing: .*2 IfcWall|- /app/output/model\.ifc holds next to nothing: .*2 IfcWall|model\.ifc holds next to nothing")
    self.assertEqual(self.notes(), [], "what was said of the former version is gone")

  def test_an_answer_that_announces_the_next_step(self):
    says = "I have saved a first version.\n\nI am now proceeding with the full set of checks."
    answer = self.play(self.READ, self.FULL, says, self.DONE, task=self.TASK)
    [told] = self.told(harness.GOES_ON_NOTE)
    self.assertRegex(told, r"says what you do next.* About \d+ minutes are left: go on now")
    self.assertEqual(answer, self.DONE + "\n\nI have saved a first version.", "what it said before stands, but not the step that it then took")

  def test_an_answer_that_only_announces_and_goes_on_announcing(self):
    self.assertEqual(self.play(self.READ, self.FULL, "I will now check the loads.", self.DONE, task=self.TASK), self.DONE)
    self.assertEqual(self.play(self.READ, self.FULL, "Both are saved. I will now check the loads.", "The loads hold. Next, I'll check the memo:", self.DONE, task=self.TASK),
                     self.DONE + "\n\nThe loads hold.\n\nBoth are saved.")
    self.assertEqual(len(self.told(harness.GOES_ON_NOTE)), 2)

  def test_which_words_announce_a_step(self):
    for text, goes_on in (("I am now proceeding with the full set of checks.", True), ("Next, I'll check the loads:", True), ("Let me read the drawings", True),
                          ("I'm going to write the memo now.", True), ("Let\u2019s first look at the soil report", True), ("**Status:** I will now plot sheet 2.", True), ("Okay. Now I need to build the zip", True),
                          ("- Then I'll run the check...", True), ("Tell the owner that we are proceeding with the pour on Monday.", False), ("Once the report arrives, I will then update the check.", False),
                          ("Let me explain the basis: it is ASCE 7.", False), ("I will now run a check. The result is 5.", False), ("As the basis, let me give ASCE 7.", False), ("I need to stress one limit.", False),
                          ("Both files are saved. Let me know if you want more.", False), ("The contractor will proceed with the pour.", False),
                          ("I will now build the model.\n\nBoth files are saved in output/.", False), ("The next step is up to the owner.", False), ("I proceeded with the check; all values hold.", False),
                          ("The beam is adequate. Let me highlight the one caveat about the assumed soil load.", False), ("Both files are saved. Let me add that the soil report is a draft.", False),
                          ("All files are saved. I will continue to assume 150 psf if no geotechnical report follows.", False), ("I will continue to assume 150 psf for the roof.", False), ("I will then revise the memo once the survey arrives.", False),
                          ("I will now stop, unless the owner asks for more.", False), ("Let me now quickly double-check the loads.", True), ("Let me re-read the brief once more.", True),
                          ("Done. Let me also set out the assumptions:", False), ("Done. Let me draw your attention to the assumed soil capacity of 150 kPa.", False),
                          ("Done. Let me make clear that the soil capacity is assumed.", False), ("The report is complete. I will continue to monitor the loads.", False),
                          ("Now I will revise the design if required.", False), ("Then I will issue revision B when the owner has answered the RFI.", False), ("I will now proceed on this basis unless directed otherwise.", False),
                          ("Then I will update the schedule after the vendor's drawings arrive.", False), ("Now let me tabulate the results.", True), ("Let me reformat the report.", True), ("Let me now carefully write the report.", True),
                          ("Now let me write the report once the numbers are in.", True), ("Next, I will run check.py to see if needed changes remain.", True), ("Let me make the figure.", True), ("Let me set up the model.", True),
                          ("I will continue to read the drawings.", True), ("Let's begin by calculating the wall loads:", True), ("Let me add the missing rows to the table.", True), ("I will now check if the loads hold.", True),
                          ("Let me check if the supply fan schedule is complete:", True), ("Now let me fix the script after that issue.", True), ("Let me update the table when sizing the supply ducts.", True),
                          ("Let me check the totals after the objective function.", True), ("Now I will update the memo after the last request.", True), ("Let me see if the client's drawings show the anchors.", True),
                          ("Now let me run it again if the file is available:", True), ("Now I will revise the memo if the file is available.", False), ("I will now wait until the supplier sends the data.", False),
                          ("Next, I will issue the drawings after your approval.", False), ("Then I will finish the schedule once we receive the vendor's data.", False), ("I will now revise the pump size as soon as the curves are provided.", False)):
      with self.subTest(text):
        self.assertEqual(bool(harness.GOES_ON.search(text)), goes_on)

  def test_a_program_that_nobody_ran(self):
    task = "Write the program that lists the loads. Save it as /app/output/loads.py."
    program, more = save("output/loads.py", "print('F1', 107)\n"), save("output/loads.py", "print('F1', 107)\nprint('F2', 114)\n")
    self.play(self.READ, [program, "python3 output/loads.py"], [more], "The program is saved.", ["cd output && python3 loads.py"], "The program is saved and runs.", task=task)
    [told] = self.told(harness.HOLLOW_NOTE)
    self.assertIn("- loads.py has not been run since it was last changed: run it the way the task says", told)

  def test_which_commands_run_a_program(self):
    agent = types.SimpleNamespace(ledger=types.SimpleNamespace(deliverables={"/app/output/loads.py": None}), ran={})
    for n, (command, runs) in enumerate((("python3 output/loads.py", True), ("cd output; python3 -u loads.py > log.txt 2>&1", True), ("./output/loads.py", True), ("cat x && ./loads.py", True),
                                         ("python3 - <<'E'\nimport loads\nloads.main()\nE", True), ("python3 -c \"import runpy; runpy.run_path('output/loads.py')\"", True),
                                         ("cat output/loads.py", False), ("python3 -m py_compile output/loads.py", False), ("python3 other.py; ls loads.py", False), ("python3 my-loads.py", False),
                                         ("python3 loads.py.bak", False), ("cp loads.py x.py", False), ("cat source/loads.py", False), ("cp /app/output/loads.py /app/x.py", False), ("cat > loads.py", False),
                                         ("/app/output/loads.py", True), ("chmod +x a.py && $PWD/loads.py", True), ("(${HOME}/loads.py)", True), ("python3 -m output.loads", True), ("pytest -q loads.py", True),
                                         ("python3 - <<'E'\nimport os, loads\nE", True), ("python3 - <<'E'\nfrom output import loads\nE", True), ("python3 - <<'E'\nfrom output.loads import run\nE", True),
                                         ("python3 - <<'E'\nimport loads_old\nE", False), ("python3 -c \"import loads\"", True), ("python3 -B -c 'import sys; from output.loads import run; run()'", True),
                                         ("cat > x.sh <<'E'\n   import loads\nE", True), ("python3 -c \"print('loads')\"", False), ("python3 -c \"import loads_old\"", False))):
      with self.subTest(command):
        agent.ran.clear()
        harness.Agent.note_run(agent, command, {"/app/output/loads.py": str(n)})
        self.assertEqual(agent.ran, {"/app/output/loads.py": str(n)} if runs else {})


  def test_a_long_command_takes_no_time(self):
    agent = types.SimpleNamespace(ledger=types.SimpleNamespace(deliverables={"/app/output/loads.py": None}), ran={})
    began = time.monotonic()
    for command in ("cat > x <<E\n" + "\n" * 30000 + "E", "\n" + " " * 100000 + "x", ";" + " " * 100000 + "x", "python3 -c 'import x" + "; import y" * 10000 + "'", "python3 x " * 10000, "/a" * 50000):
      harness.Agent.note_run(agent, command, {"/app/output/loads.py": "1"})
    self.assertLess(time.monotonic() - began, 5)
    self.assertEqual(agent.ran, {})


class StepsTest(PaceRun):
  """How many more steps the time and the budget are enough for."""

  def steps(self, pace, left=600.0):
    agent = types.SimpleNamespace(session=types.SimpleNamespace(time_left=lambda: left), pace=pace)
    return harness.Agent.steps_left(agent)

  def test_the_slower_of_the_two_decides(self):
    self.assertEqual(self.steps([(10.0 * n, 0.0) for n in range(6)]), 60)
    self.assertEqual(self.steps([(10.0 * n, 0.02 * n) for n in range(6)]), 40, "a tenth is gone in five steps: 45, to one digit")
    self.assertEqual(self.steps([(10.0 * n, 0.001 * n) for n in range(6)]), 60)
    self.assertEqual(self.steps([(0.001 * n, 0.0) for n in range(6)]), 1000, "at least half a second each")
    self.assertEqual([self.steps([(10.0 * n, 0.0) for n in range(4)]), self.steps([(10.0 * n, 0.0) for n in range(6)], None), self.steps([(10.0 * n, 0.0) for n in range(6)], -60.0),
                      self.steps([(10.0 * n, 0.5 + 0.1 * n) for n in range(6)])], [0, 0, 0, 0], "too few to tell, no limit, no time, no money")

  def test_it_is_said_with_what_is_left(self):
    looks = [[f"head -{n} inputs/soil_report.txt"] for n in range(1, 8)]
    self.spend([0.02 * n for n in range(1, 40)], *looks, StopTest.EMPTY, StopTest.DONE, StopTest.FULL, StopTest.DONE, task=StopTest.TASK)
    told = StopTest.told(self, harness.HOLLOW_NOTE)
    self.assertRegex(told[0], r"About \d+ minutes and 82% of the budget for model calls \(about 40 more steps at your pace\) are left")


if __name__ == "__main__":
  unittest.main()
