# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The evidence checks on real, made-up files: workbooks with and without formulas,
lost sheets, lost values and errors (E04), and a file saved again (E05). The text
comes from the script the harness runs in the task container."""

import re
import time
import unittest

import rig

import evidence  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order
from evidence import Evidence  # pylint: disable=g-bad-import-order

setUpModule = rig.small_files

BOOK, MEMO, PACK = "/app/output/loads.xlsx", "/app/output/memo.docx", "/app/output/submission.zip"
ROWS = [["Zone", "Area (ft2)", "Load (psf)", "Total (lb)"], ["Lobby", 120, 100, 12000], ["Office", 400, 50, 20000]]
FORMULAS = [ROWS[0], ["Lobby", 120, 100, ("B2*C2", 12000)], ["Office", 400, 50, ("B3*C3", 20000)]]
ASKS = f'Save the load table as {BOOK}, with a sheet named "Loads" and a sheet named "Checks".'


def findings(task, files, problems=None, versions=None, checks=None):
  """What the checks say about files given as bytes, sorted by kind."""
  checks = checks or Evidence(task, "/app")
  out = checks.check(rig.extracted(files), problems or {}, "", versions or {path: "1" for path in files})
  return sorted((f.kind, f.status, f.problem) for f in out)


class WorkbookTest(unittest.TestCase):
  """E04: each fault has its own name, and a table of constants has none."""

  def test_a_table_of_constants_is_not_broken(self):
    book = rig.workbook({"Loads": ROWS, "Checks": [["Check", "Result"], ["Lobby", "ok"]]})
    self.assertEqual(findings(ASKS, {BOOK: book}), [])
    self.assertEqual(findings(ASKS + " Values only, no formulas.", {BOOK: book}), [])

  def test_a_task_that_asks_for_formulas(self):
    asks = ASKS + " The totals must be live formulas."
    plain = rig.workbook({"Loads": ROWS, "Checks": [["Check"]]})
    self.assertEqual(findings(asks, {BOOK: plain}), [("formulas", "confirmed", "has no formula in any cell")])
    self.assertEqual(findings(asks, {BOOK: rig.workbook({"Loads": FORMULAS, "Checks": [["Check"]]})}), [])

  def test_a_task_that_speaks_against_formulas_is_left_to_the_model(self):
    """"without formulas" may be a wish or a warning, so code draws nothing from it."""
    for book in (FORMULAS, ROWS):
      for more in ("", " Values only, no formulas.", " A workbook without formulas will be rejected."):
        self.assertEqual(findings(ASKS + more, {BOOK: rig.workbook({"Loads": book, "Checks": [["Check"]]})}), [], more)

  def test_a_lost_sheet(self):
    self.assertEqual(findings(ASKS, {BOOK: rig.workbook({"Loads": ROWS})}), [("part", "confirmed", 'has no sheet "Checks"')])

  def test_a_formula_without_its_value(self):
    book = rig.workbook({"Loads": [ROWS[0], ["Lobby", 120, 100, ("B2*C2", None)], FORMULAS[2]], "Checks": [["Check"]]})
    [(kind, status, problem)] = findings(ASKS, {BOOK: book})
    self.assertEqual((kind, status), ("no saved value", "confirmed"))
    self.assertIn("1 of 2 formula cells", problem)

  def test_a_formula_that_gives_an_empty_text_is_saved(self):
    book = rig.workbook({"Loads": [ROWS[0], ["Lobby", 120, 100, ('IF(C2>0,"","bad")', "")]], "Checks": [["Check"]]})
    self.assertEqual(findings(ASKS, {BOOK: book}), [])

  def test_an_error_pasted_as_a_value(self):
    book = rig.workbook({"Loads": [ROWS[0], ["Lobby", 120, 100, "#REF!"]], "Checks": [["Check"]]})
    self.assertEqual(findings(ASKS, {BOOK: book}), [("error value", "confirmed", "1 cells hold an error value: D2 #REF!")])

  def test_a_value_from_a_formula_has_its_method(self):
    checks = Evidence(ASKS, "/app")
    findings("", {BOOK: rig.workbook({"Loads": FORMULAS, "Checks": [["Check"]]})}, checks=checks)
    self.assertEqual(checks.summary()["numbers"], {"stated": 4, "derived": 2})

  def test_a_sheet_that_is_only_talked_about(self):
    book = rig.workbook({"Loads": ROWS + [["The checks are in the calculation."]]})
    [(kind, status, problem)] = findings(ASKS, {BOOK: book})
    self.assertEqual((kind, status, problem), ("part", "uncertain", 'has no sheet "Checks"'), "its words are there: a question")

  def test_error_values(self):
    for error in ("#REF!", "#DIV/0!", "#NAME?", "#N/A"):
      with self.subTest(error):
        book = rig.workbook({"Loads": [ROWS[0], ["Lobby", 120, 100, ("B2*Old!C2", error)], FORMULAS[2]], "Checks": [["Check"]]})
        self.assertEqual(findings(ASKS, {BOOK: book}), [("error value", "confirmed", f"1 cells hold an error value: D2 {error}")])

  def test_all_faults_at_once_keep_their_names(self):
    book = rig.workbook({"Loads": [ROWS[0], ["Lobby", 120, 100, ("B2*Old!C2", "#REF!")], ["Office", 400, 50, ("B3*C3", None)]]})
    self.assertEqual([kind for kind, *_ in findings(ASKS, {BOOK: book})], ["error value", "no saved value", "part"])

  def test_text_about_an_error_is_no_error(self):
    note = "Cells that showed #REF! in the client's workbook were linked again before this table was made."
    book = rig.workbook({"Loads": ROWS + [[note]], "Checks": [["Check"]]})
    self.assertEqual(findings(ASKS, {BOOK: book}), [])

  def test_a_file_that_does_not_open_is_not_judged_by_its_parts(self):
    out = findings(ASKS, {BOOK: b"PK\x03\x04 not a workbook"}, problems={BOOK: ["not a valid zip/Office file"]})
    self.assertEqual([(kind, status) for kind, status, _ in out], [("file", "confirmed")])


class DocumentTest(unittest.TestCase):

  def test_a_lost_file_whose_folder_was_a_guess_is_a_question(self):
    checks = Evidence("Save the memo as memo.md and the table as /app/output/table.csv.", "/app")
    lost = {"/app/memo.md": ["missing"], "/app/output/table.csv": ["missing"]}
    out = {f.file: (f.kind, f.status, f.rank) for f in checks.check({}, lost, guessed={"/app/memo.md"})}
    self.assertEqual(out, {"/app/memo.md": ("file", "uncertain", 0), "/app/output/table.csv": ("file", "confirmed", 0)})

  def test_length_and_format(self):
    task = f"Save the memo as {MEMO}. The memo must not exceed 50 words. Send it as a Word document."
    self.assertEqual(findings(task, {MEMO: forge.docx_from_text("The wall is stable. " * 10)}), [])
    self.assertEqual(findings(task, {MEMO: forge.docx_from_text("The wall is stable. " * 20)}),
                     [("length", "confirmed", "is about 80 words long, and the limit is 50")])
    self.assertEqual([kind for kind, *_ in findings(task, {"/app/output/memo.txt": "The wall is stable."})], ["type"])

  def test_a_page_limit_code_cannot_check(self):
    out = findings(f"Save the memo as {MEMO}. The memo must not exceed 2 pages.", {MEMO: forge.docx_from_text("Stable.")})
    self.assertEqual(out, [("length", "not_checked", "has no page count that this check can read")])

  def test_members_of_an_archive(self):
    task = f"Deliver {PACK}, which contains memo.docx and loads.csv at its root."
    full = {"memo.docx": forge.docx_from_text("The wall is stable."), "loads.csv": "Zone,Load (psf)\nLobby,100\n"}
    self.assertEqual(findings(task, {PACK: rig.archive(full)}), [])
    self.assertEqual(findings(task, {PACK: rig.archive({"memo.docx": full["memo.docx"]})}),
                     [("member", "confirmed", "has no member loads.csv")])
    self.assertEqual(findings(task, {PACK: rig.archive({"final/memo.docx": full["memo.docx"], "final/LOADS.csv": full["loads.csv"]})}), [])

  def test_a_member_named_with_a_letter_for_each_item(self):
    task = (f"## Deliverable\n\nProduce `{PACK}` containing, for **each** of the two plants P in {{NORTH, SOUTH}}:\n\n1. `CALC_P.csv`, the calculation\n\n"
            "plus, once for the package:\n\n2. `memo.md`, the memo.")
    table = "Zone,Load (psf)\nLobby,100\n"
    self.assertEqual(findings(task, {PACK: rig.archive({"CALC_NORTH.csv": table, "CALC_SOUTH.csv": table, "memo.md": "Stable."})}), [])
    self.assertEqual(findings(task, {PACK: rig.archive({"CALC_NORTH.txt": table, "memo.md": "Stable."})}), [("member", "confirmed", "has no member CALC_P.csv")])
    plain = f"Deliver {PACK}, which contains sheet_A.csv and sheet_B.csv at its root."
    self.assertEqual(findings(plain, {PACK: rig.archive({"sheet_A.csv": table})}), [("member", "confirmed", "has no member sheet_B.csv")], "no letter for something else")

  def test_an_archive_with_very_many_members_is_not_called_incomplete(self):
    task = f"Deliver {PACK}, which contains memo.md and loads.csv at its root."
    many = {f"data/{i}.txt": "x" for i in range(2100)}
    [(kind, status, _)] = findings(task, {PACK: rig.archive({"memo.md": "The wall is stable.", **many, "loads.csv": "Zone\n"})})
    self.assertEqual((kind, status), ("member", "uncertain"), "loads.csv comes after the last member that is looked at")
    text = rig.extracted({PACK: rig.archive(many)})[PACK]
    self.assertEqual((text.count("\nx"), text.count("too many members")), (300, 1700))

  def test_a_file_that_cannot_be_read_is_not_checked(self):
    checks = Evidence(f"Save the sheet as /app/output/sheet.dwg and the memo as {MEMO}.", "/app")
    out = findings("", {"/app/output/sheet.dwg": b"AC1032\x00\x01\x02", MEMO: forge.docx_from_text("Stable.")}, checks=checks)
    self.assertEqual(out, [])
    self.assertEqual((checks.unread, checks.checked), (["/app/output/sheet.dwg"], 1))


class DataTest(unittest.TestCase):
  """Data files that are broken or very large cost one file's numbers, not the check."""

  TASK = f"Save the memo as {MEMO} and the data as /app/output/data.csv."
  LINE = "The seismic wall drift at grid A is 0.896 in."

  def check(self, name, data):
    files = {MEMO: forge.docx_from_text(self.LINE), f"/app/output/{name}": data, "/app/output/checks.md": self.LINE.replace("0.896", "0.057")}
    began = time.monotonic()
    out = [(kind, status) for kind, status, _ in findings(self.TASK, files)]
    self.assertLess(time.monotonic() - began, 5)
    return [f for f in out if f[0] == "conflict"]

  def test_a_file_that_is_not_what_its_name_says(self):
    for name, data in (("data.csv", 'Item,Note\n1.5,"' + "an open quote, 2.5 in, " * 8000), ("data.json", "[" * 90000 + "]" * 90000),
                       ("data.json", '{"a": ' * 5000 + "1.5" + "}" * 5000), ("data.json", '{"a": 1.5'), ("data.csv", "a,b\n1.5,\0 2\n")):
      with self.subTest(name=name, begins=data[:12]):
        self.assertEqual(self.check(name, data), [("conflict", "confirmed")])

  def test_very_large_files(self):
    wide = ",".join(f"{i / 7:.3f}" for i in range(30000))
    long = "\n".join(f"{i},pier {i},{i / 7:.3f},kip" for i in range(9000))
    for name, data in (("data.csv", f"a,b\npier,{wide}"), ("data.csv", f"No,Item,Force,Unit\n{long}"), ("data.md", wide.replace(",", " in, ")),
                       ("data.json", f'{{"force_kip": [{wide}]}}'), ("data.txt", "9" * 5000 + " in and 1e999 kip")):
      with self.subTest(name=name, begins=data[:12]):
        self.assertEqual(self.check(name, data), [("conflict", "confirmed")])

  def test_the_first_numbers_of_a_long_table_are_read(self):
    rows = "\n".join(f"{i},{i / 7:.3f}" for i in range(30000))
    unit = evidence.Unit("/app/output/data.csv", f"No,Force (kip)\n{rows}")
    self.assertEqual(len(evidence.statements(unit)), evidence.NUMBERS)


class DrawingTest(unittest.TestCase):
  """A drawing written by hand, as on 22 December: one line too many, and no program opens it."""

  PLAN = "/app/output/plan.dxf"
  GOOD = ("0\nSECTION\n2\nTABLES\n0\nLAYER\n2\nGRID\n70\n0\n0\nENDSEC\n0\nSECTION\n2\nENTITIES\n0\nLINE\n8\nGRID\n10\n0.0\n20\n-1.5\n1\n\n"
          "0\nENDSEC\n0\nEOF\n")

  def faults(self, data):
    return forge.file_problems(self.PLAN, data if isinstance(data, bytes) else data.encode(), set())

  def test_what_opens_is_left_alone(self):
    for data in (self.GOOD, self.GOOD.replace("\n", "\r\n"), "\ufeff" + self.GOOD, re.sub(r"(?m)^(\d)$", r"  \1", self.GOOD), self.GOOD + "\n\n",
                 self.GOOD + "\x1a", self.GOOD + "made by hand\n", self.GOOD.replace("\n", "\r"), b"AutoCAD Binary DXF\r\n\x1a\0\0\0SECTION\0"):
      with self.subTest(data[:30]):
        self.assertEqual(self.faults(data), [])

  def test_a_missing_end_is_told_but_replaces_nothing(self):
    faults = self.faults(self.GOOD.replace("0\nEOF\n", ""))
    self.assertEqual((len(faults), forge.broken(faults)), (1, False), "some programs open it")
    self.assertIn("0, EOF", faults[0])

  def test_a_fault_is_told_with_its_place(self):
    for data, place in ((self.GOOD.replace("LINE\n8", "LINE\n0\n8"), "line 21 holds 'GRID'"),
                        ("A plan of the roof.\n", "line 1 holds 'A plan of the roof.'")):
      with self.subTest(place):
        faults = self.faults(data)
        self.assertEqual((faults[0], forge.broken(faults)), ("not a valid DXF", True))
        self.assertIn(place, faults[1])
    checks = Evidence(f"Draw the plan and save it as {self.PLAN}.", "/app")
    checks.check({self.PLAN: "Layers: GRID"}, {self.PLAN: faults}, "", {self.PLAN: "1"})
    self.assertIn("1. /app/output/plan.dxf has this problem: not a valid DXF; line 1 holds", checks.message())


class RewriteTest(unittest.TestCase):
  """E05: a file saved again is checked again; what held for the old one is gone."""

  TASK = f"Check the wall. Save the memo as {MEMO} and the table as /app/output/table.csv."
  LINE = "The seismic wall drift at grid A is {} in."

  def setUp(self):
    self.checks = Evidence(self.TASK, "/app")
    self.table = "Case,Location,Wall drift (in)\nSeismic,Grid A,0.057\n"

  def round(self, drift, version, table=None):
    files = {MEMO: forge.docx_from_text(self.LINE.format(drift)), "/app/output/table.csv": table or self.table}
    return findings("", files, versions={MEMO: version, "/app/output/table.csv": "1"}, checks=self.checks)

  def test_a_point_that_was_sent_is_resolved_by_the_new_version(self):
    self.assertEqual([kind for kind, *_ in self.round("0.896", "1")], ["conflict"])
    message = self.checks.message()
    self.assertIn("0.896", message)
    self.assertEqual(self.round("0.057", "2"), [])
    self.assertEqual([f.status for f in self.checks.sent], ["resolved"])
    self.assertEqual(self.checks.open_points(), [])

  def test_a_new_fault_is_not_covered_by_the_old_check(self):
    self.assertEqual(self.round("0.057", "1"), [])
    self.assertEqual([kind for kind, *_ in self.round("0.896", "2")], ["conflict"])

  def test_only_a_changed_file_is_read_again(self):
    self.round("0.057", "1")
    looked = []
    alone = self.checks._alone  # pylint: disable=protected-access
    self.checks._alone = lambda unit: (looked.append(unit.name), alone(unit))[1]  # pylint: disable=protected-access
    self.round("0.057", "1")
    self.assertEqual(looked, [])
    self.round("0.058", "2")
    self.assertEqual(looked, ["memo.docx"])

  def test_a_finding_belongs_to_the_version_it_was_found_in(self):
    self.round("0.896", "7")
    self.assertEqual([f.version for f in self.checks.findings.values()], ["7"])

  def test_half_a_repair_is_not_a_repair(self):
    checks = Evidence(ASKS, "/app")
    rows = [ROWS[0], ["Lobby", 120, 100, ("B2*Old!C2", "#REF!")], ["Office", 400, 50, ("B3*Old!C3", "#REF!")]]
    for version, left in (("1", 2), ("2", 1), ("3", 0)):
      book = rig.workbook({"Loads": rows[:1 + left] + FORMULAS[1 + left:], "Checks": [["Check"]]})
      findings("", {BOOK: book}, versions={BOOK: version}, checks=checks)
      if version == "1":
        checks.message()
      self.assertEqual([f.status for f in checks.sent], ["confirmed" if left else "resolved"], left)
      self.assertEqual([point.split(":")[0] for point in checks.open_points()], [f"loads.xlsx {left} cells hold an error value"] if left else [])

  def test_a_conflict_with_a_lost_file_is_not_resolved(self):
    self.round("0.896", "1")
    self.checks.message()
    self.checks.check({MEMO: self.LINE.format("0.896")}, {"/app/output/table.csv": ["missing"]}, "", {MEMO: "1"})
    self.assertEqual([f.status for f in self.checks.sent], ["not_checked"])

  def test_a_file_that_can_no_longer_be_read_is_not_resolved(self):
    self.round("0.896", "1")
    self.checks.message()
    lost = {MEMO: "[not extracted: the text extraction ran out of time]", "/app/output/table.csv": self.table}
    self.checks.check(lost, {}, "", {MEMO: "2", "/app/output/table.csv": "1"})
    self.assertEqual([f.status for f in self.checks.sent], ["not_checked"])


class MessageTest(unittest.TestCase):
  """The one message for the model: short, most important first, no verdict of its own."""

  def test_order_length_and_rules(self):
    task = (f"Calculate the wall drift. Save {BOOK} with a sheet named \"Checks\", and the memo as {MEMO}. The totals must be live formulas."
            " Use an allowable bearing pressure of 900 psf.")
    checks = Evidence(task, "/app")
    lines = ["The seismic wall drift at grid A is 0.0460 in, below the limit of 0.0461 in."] + [
        f"Item {i}: utilisation {1 + i / 100:.2f} <= 1.00, OK." for i in range(1, 15)]
    files = {BOOK: rig.workbook({"Loads": ROWS}), MEMO: forge.docx_from_text("\n".join(lines))}
    checks.check(rig.extracted(files), {}, "The seismic wall drift at grid A is 0.0470 in.", {path: "1" for path in files})
    message = checks.message("12 minutes and 30% of the budget")
    points = re.findall(r"(?m)^\d+\. (.*)$", message)
    self.assertEqual(len(points), evidence.SHOWN)
    self.assertIn('has no sheet "Checks"', points[0])
    self.assertLess(message.index("Checks"), message.index("does not hold"))
    self.assertIn("About 12 minutes and 30% of the budget are left", message)
    self.assertLess(len(message), 6000)
    self.assertEqual(len(checks.sent), len(points) + message.count("\n- "))
    for word in ("verified", "approved", "passed all"):
      self.assertNotIn(word, message)

  def test_a_conflict_blames_neither_file_and_no_limit_is_no_minute(self):
    checks = Evidence("Write memo.md and loads.csv.", "/app")
    files = {"/app/memo.md": "P-1 has a duty flow of 40 L/s and a head of 32 m. P-2 has a duty flow of 55 L/s and a head of 81 m.\n",
             "/app/loads.csv": "tag,duty_flow_lps,head_m\nP-1,40,32\nP-2,55,18\n"}
    checks.check(files, {}, "", {path: "1" for path in files})
    message = checks.message()
    self.assertIn("either may be the wrong one", message)
    self.assertNotIn("minutes", message)
    self.assertNotIn("either may be the wrong one", self.lost_sheet().message("5 minutes"))
    self.assertIn("About 5 minutes are left", self.lost_sheet().message("5 minutes"))

  @staticmethod
  def lost_sheet():
    checks = Evidence(ASKS, "/app")
    checks.check(rig.extracted({BOOK: rig.workbook({"Loads": ROWS})}), {}, "", {BOOK: "1"})
    return checks

  def test_the_final_message_names_only_what_was_sent_or_broken_since(self):
    checks = Evidence(ASKS, "/app")
    lost, whole = rig.workbook({"Loads": ROWS}), rig.workbook({"Loads": ROWS, "Checks": [["Check"]]})
    checks.check(rig.extracted({BOOK: lost}), {}, "", {BOOK: "1"})
    self.assertEqual(checks.open_points(), [], "the model was not told, so the user is not either")
    self.assertIn("1. ", checks.message())
    self.assertEqual(checks.open_points(), ['loads.xlsx has no sheet "Checks"'])
    broken = rig.workbook({"Loads": [ROWS[0], ["Lobby", 120, 100, ("B2*Old!C2", "#REF!")]], "Checks": [["Check"]]})
    checks.check(rig.extracted({BOOK: broken}), {}, "", {BOOK: "2"})
    self.assertEqual(checks.open_points(), ["loads.xlsx 1 cells hold an error value: D2 #REF!"], "one repaired, one new")
    checks.check(rig.extracted({BOOK: whole}), {}, "", {BOOK: "3"})
    self.assertEqual(checks.open_points(), [])

  def test_nothing_to_fix_sends_nothing(self):
    checks = Evidence(ASKS, "/app")
    self.assertEqual(checks.message(), "")
    files = {BOOK: rig.workbook({"Loads": ROWS, "Checks": [["Check"]]})}
    checks.check(rig.extracted(files), {}, "", {BOOK: "1"})
    self.assertEqual((checks.message(), checks.open_points()), ("", []))


if __name__ == "__main__":
  unittest.main()
