# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The evidence checks on made-up text: what a task asks for (E01), which values
can be compared (E02), where a value comes from (E03) and what a command proves
about a file (E05). No model, no file and no command runs here."""

import unittest

import rig  # pylint: disable=unused-import

import evidence  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order
from evidence import Evidence, Sources  # pylint: disable=g-bad-import-order
from quantities import claims, compare, recompute, untrue  # pylint: disable=g-bad-import-order

MEMO, SUMMARY, TABLE = "/app/output/memo.md", "/app/output/summary.md", "/app/output/table.csv"
WALL = """The files in `inputs/` are the record of a small retaining wall. Start from inputs/wall_memo.docx and compare it
with /app/inputs/loads.xlsx.

## Deliverables

1. Save the review memo to /app/output/wall_memo.docx.
2. Save the load table as `loads_check.xlsx`, with a sheet named "Loads" and a sheet named "Checks".
3. Write a short summary in output/summary.md. The summary must not exceed 300 words.

Use an allowable bearing pressure of 900 psf. Calculate the sliding factor of safety.
Save the review memo to /app/output/wall_memo.docx.
"""


def wanted(text, workdir="/app"):
  """The files a task asks for, as the harness registers them."""
  return sorted(set(forge.scope_paths(text)) | {path for path, _ in evidence.deliverables(text, workdir)})


def found(task, files, final="", problems=None, kind=None):
  """What the checks say about files given as text."""
  checks = Evidence(task, "/app")
  out = checks.check(files, problems or {}, final, {path: "1" for path in files})
  return [f for f in out if kind is None or f.kind == kind]


class RequirementTest(unittest.TestCase):
  """E01: the requirements are the task's own words."""

  def test_bare_names_and_paths_in_one_task(self):
    self.assertEqual(wanted(WALL), ["/app/loads_check.xlsx", "/app/output/summary.md", "/app/output/wall_memo.docx"])

  def test_an_input_is_not_a_file_to_save(self):
    for text in ("Review inputs/wall_memo.docx and tell me what is wrong.",
                 "Compare the load table to /app/inputs/loads.xlsx.",
                 "Read /app/inputs/results.csv before you answer.",
                 "Check the calculation against `design_loads.xlsx`, which the client supplied.",
                 "Write a note that responds to inputs/comments.docx and is based on inputs/survey.pdf."):
      with self.subTest(text):
        self.assertEqual(wanted(text), [])

  def test_an_input_with_the_name_of_an_output(self):
    names = [(n.name, n.role) for n in evidence.named(WALL)]
    self.assertIn(("inputs/wall_memo.docx", "input"), names)
    self.assertIn(("/app/output/wall_memo.docx", "output"), names)
    self.assertNotIn("/app/inputs/wall_memo.docx", wanted(WALL))

  def test_words_of_the_thing_saved_do_not_make_it_an_input(self):
    for text in ("Save the review memo to /app/output/memo.docx.", "Write the load schedule to /app/output/memo.docx.",
                 "Export the attached template, filled in, to /app/output/memo.docx.",
                 "Put your open issues list into /app/output/memo.docx."):
      with self.subTest(text):
        self.assertEqual(wanted(text), ["/app/output/memo.docx"])

  def test_one_name_in_two_folders_is_two_files(self):
    text = "Write the summary for each wall to north/summary.md and to south/summary.md."
    self.assertEqual(wanted(text), ["/app/north/summary.md", "/app/south/summary.md"])

  def test_a_name_given_with_and_without_its_folder_is_one_file(self):
    text = "Save it as memo.docx. The file output/memo.docx must open in Word. Deliver /app/output/memo.docx only once."
    self.assertEqual(wanted(text), ["/app/output/memo.docx"])

  def test_members_examples_and_options_are_not_files_to_save(self):
    text = ("Deliver one archive, submission.zip, that contains report.md and loads.csv at its root.\n"
            "You may also add notes.txt. Log files go to any name you like, e.g. run.log.\n")
    self.assertEqual(wanted(text), ["/app/submission.zip"])
    members = [r.file for r in evidence.requirements(text, "/app") if r.kind == "member"]
    self.assertEqual(sorted(members), ["loads.csv", "report.md"])

  def test_a_file_beside_an_archive_is_no_member_of_it(self):
    text = "Save the drawings as drawings.zip. Save the memo as memo.md."
    self.assertEqual(wanted(text), ["/app/drawings.zip", "/app/memo.md"])

  def test_a_name_first_without_and_then_with_its_folder(self):
    self.assertEqual(wanted("Write memo.md in plain words. Save it as output/memo.md."), ["/app/output/memo.md"])

  def test_what_describes_the_inputs_or_the_scoring_asks_for_nothing(self):
    text = ("## Inputs\n\nThe workbook loads.xlsx has a sheet named \"Raw\" with live formulas. Use a bearing pressure of 900 psf. The drift must"
            " not exceed 1 in there. Calculate the live load as it does.\n\n## Deliverables\n\n"
            "Save check.xlsx with a sheet named \"Checks\". The concrete cover must be at least 3 in.\n\n"
            "## How it is judged\n\nUse a column shear of 12 kip. Calculate the base shear. The report must have a section \"Loads\".\n")
    got = [(r.kind, r.what, r.op, r.value) for r in evidence.requirements(text, "/app") if r.kind != "file"]
    self.assertEqual(got, [("given", "bearing pressure", "", 900.0), ("part", "sheet Checks", "", None), ("limit", "concrete cover", ">=", 3.0)])

  def test_a_tolerance_of_the_scoring_is_no_requirement(self):
    text = "Save memo.md. Use a wall height of 12 ft. The settlement is scored with a tolerance of 0.1 in."
    got = [(r.what, r.value) for r in evidence.requirements(text, "/app") if r.kind in ("given", "limit")]
    self.assertEqual(got, [("height wall", 12.0)])

  def test_every_requirement_quotes_the_task(self):
    listed = evidence.requirements(WALL, "/app")
    self.assertGreaterEqual(len(listed), 8)
    for r in listed:
      with self.subTest(r.id):
        span = evidence.find_quote(r.quote, WALL)
        self.assertIsNotNone(span, r.quote)
        self.assertEqual(" ".join(WALL[r.at:r.at + len(r.quote) + 8].split())[:len(r.quote)], r.quote)

  def test_a_requirement_said_twice_is_one(self):
    files = [r.file for r in evidence.requirements(WALL, "/app") if r.kind == "file"]
    self.assertEqual(sorted(files), sorted(set(files)))
    self.assertEqual(files.count("/app/output/wall_memo.docx"), 1)
    twice = 'Save loads.xlsx with a sheet named "Loads". Fill the sheet named "Loads" in full.'
    self.assertEqual([r.what for r in evidence.requirements(twice, "/app") if r.kind == "part"], ["sheet Loads"])

  def test_what_code_reads_in_the_task(self):
    got = {(r.kind, r.file, r.what, r.op, r.value, r.unit) for r in evidence.requirements(WALL, "/app")}
    for one in [("part", "loads_check.xlsx", "sheet Loads", "", None, ""), ("part", "loads_check.xlsx", "sheet Checks", "", None, ""),
                ("limit", "output/summary.md", "", "<=", 300.0, "word"), ("given", "", "bearing pressure", "", 900.0, "psf"),
                ("calc", "", "sliding factor of safety", "", None, "")]:
      self.assertIn(one, got)

  def test_an_extractor_adds_only_what_the_task_says(self):
    """The extractor is a stub: none is called in a run."""
    stub = [{"kind": "part", "quote": "The summary must not exceed 300 words", "what": "section Summary"},
            {"kind": "part", "quote": "The memo must have a cover sheet", "what": "section Cover"},  # not in the task
            {"kind": "file", "quote": "Save the review memo to /app/output/secret.docx", "file": "/app/output/secret.docx"},
            {"kind": "verdict", "quote": "Use an allowable bearing pressure of 900 psf"},  # not a kind of requirement
            {"kind": "part", "quote": ""}, {"kind": "part"}, {"quote": 7}, "not an item", None, {"kind": "calc", "quote": "of"}]
    plain, more = evidence.requirements(WALL, "/app"), evidence.requirements(WALL, "/app", stub)
    self.assertEqual(len(more), len(plain) + 1)
    self.assertEqual([r.what for r in more if r not in plain and r.what == "section Summary"], ["section Summary"])
    self.assertFalse([r for r in more if "secret" in r.file or "Cover" in r.what])

  def test_a_quote_may_differ_in_its_marks_only(self):
    text = "Save the table as **`loads.csv`**, with one row\nper zone."
    self.assertIsNotNone(evidence.find_quote('Save the table as "loads.csv", with one row per zone', text))
    self.assertIsNone(evidence.find_quote("Save the table as loads.xlsx", text))
    self.assertIsNone(evidence.find_quote("with one row per zones", text))

  def test_no_task_text_breaks_it(self):
    for text in ("", " \n", "```", "| a | b |", "# ", "Save it as `", "/", "a" * 50000, "`x`, " * 5000, "Save as (((.docx", "\ue001\ue002"):
      with self.subTest(text[:20]):
        evidence.requirements(text, "/app")
        evidence.deliverables(text, "")


class ComparisonTest(unittest.TestCase):
  """E02: 0.057 in and 0.896 in are a conflict only for one point, axis and load."""

  TASK = f"Review the drift of the roof diaphragm. Write {MEMO} and {SUMMARY}."

  def pair(self, one, two):
    return [(f.status, f.rank) for f in found(self.TASK, {MEMO: one, SUMMARY: two}, kind="conflict")]

  def test_one_case_is_a_conflict(self):
    line = "The seismic roof drift at grid A is {} in.\n"
    out = found(self.TASK, {MEMO: line.format("0.057"), SUMMARY: line.format("0.896")}, kind="conflict")
    self.assertEqual([(f.status, f.file) for f in out], [("confirmed", MEMO)])
    self.assertIn("0.057 in", out[0].file_quote)
    self.assertIn("0.896 in", out[0].other_quote)

  def test_another_point_axis_or_load_is_none(self):
    line = "The {} roof drift {} at grid {} is {} in.\n"
    for a, b in [(("seismic", "in the N-S direction", "A"), ("seismic", "in the N-S direction", "B")),
                 (("seismic", "in the N-S direction", "A"), ("seismic", "in the E-W direction", "A")),
                 (("seismic", "in the N-S direction", "A"), ("wind", "in the N-S direction", "A"))]:
      with self.subTest(b):
        self.assertEqual(self.pair(line.format(*a, "0.057"), line.format(*b, "0.896")), [])

  def test_the_case_may_stand_behind_the_number_or_in_a_heading(self):
    self.assertEqual(self.pair("Roof drift is 0.057 in at grid A under seismic load.", "Roof drift is 0.896 in at grid B under seismic load."), [])
    self.assertEqual(self.pair("# Grid A, seismic\n\nRoof drift is 0.057 in.", "# Grid B, seismic\n\nRoof drift is 0.896 in."), [])
    self.assertEqual(self.pair("# Grid A\n\n## Seismic\n\nRoof drift is 0.057 in.", "Roof drift is 0.896 in at grid A under seismic load."),
                     [("confirmed", 2)])
    self.assertEqual(self.pair("Roof drift is 0.057 in at grid A and 0.896 in at grid B.", "Roof drift is 0.896 in at grid B."), [])
    self.assertEqual(self.pair("Roof drift is 0.057 in at grid A and 0.896 in at grid B.", "Roof drift is 0.057 in at grid B."),
                     [("confirmed", 2)])

  def test_too_little_context_is_put_down_as_not_checked(self):
    for one, two in [("The drift is 0.057 in.", "The drift is 0.896 in."),
                     ("The seismic drift is 0.057 in.", "The drift is 0.896 in."),
                     ("The seismic drift at grid A is 0.057 in.", "The seismic drift is 0.896 in.")]:
      with self.subTest(two):
        self.assertEqual(self.pair(one, two), [("not_checked", 2)])
    checks = Evidence(self.TASK, "/app")
    checks.check({MEMO: "The drift is 0.057 in.", SUMMARY: "The drift is 0.896 in."}, {}, "", {MEMO: "1", SUMMARY: "1"})
    self.assertEqual(checks.message(10), "", "what is not checked is no request to change a file")
    self.assertEqual(checks.summary()["findings"], {"conflict: not_checked": 1})

  def test_a_table_and_a_text(self):
    text, table = "The seismic roof drift at grid A is 0.057 in.\n", "Case,Location,Roof drift (in)\nSeismic,Grid A,{}\nSeismic,Grid B,0.412\n"
    out = found(self.TASK, {MEMO: text, TABLE: table.format("0.896")}, kind="conflict")
    self.assertEqual([f.status for f in out], ["confirmed"])
    self.assertEqual(found(self.TASK, {MEMO: text, TABLE: table.format("0.0572")}, kind="conflict"), [])

  def test_rows_with_other_labels_are_other_things(self):
    one = "| Part | Max thickness (in) |\n|---|---|\n| Slab on grade | 4 |\n"
    two = "| Part | Max thickness (in) |\n|---|---|\n| Footing | 12 |\n"
    self.assertEqual(self.pair(one, two), [])
    self.assertEqual(self.pair(one, two.replace("Footing", "Slab on grade")), [("confirmed", 2)])

  def test_the_file_that_stands_alone_is_the_one_named(self):
    line = "The seismic roof drift at grid A is {} in.\n"
    for odd in (MEMO, SUMMARY, TABLE):
      with self.subTest(odd):
        files = {path: line.format("0.896" if path == odd else "0.057") for path in (MEMO, SUMMARY, TABLE)}
        files[TABLE] = "Case,Location,Roof drift (in)\nSeismic,Grid A," + ("0.896\n" if odd == TABLE else "0.057\n")
        [f] = found(self.TASK, files, kind="conflict")
        self.assertEqual((f.file, len(f.others)), (odd, 2))

  def test_words_beside_a_number_that_are_no_unit(self):
    self.assertEqual([(c.text, c.unit) for c in claims("There are 3 in the east bay and 4 in each west bay.")], [("3 in", ""), ("4 in", "")])
    self.assertEqual(claims("Issued on 12 March 2026, see lines 1 and 2 of Table 3."), [])
    self.assertEqual(claims("The load is " + "9" * 400 + " kip."), [], "too large for a number")
    got = evidence.statements(evidence.Unit("/app/flow.json", '{"seepage_cm2_s": 5, "seepage_time_s": 7}'))
    self.assertEqual([(c.text, c.unit) for c in got], [("7", "s")], "square centimetres per second are not seconds")

  def test_a_factor_in_a_working_is_no_value_of_its_name(self):
    got = [(c.text, sorted(c.name)) for c in claims("0.35 * 2 = 0.70 in", label="Wall drift")]
    self.assertEqual(got, [("0.35", []), ("2", []), ("0.70 in", ["drift", "wall"])])
    line = "The seismic {} factor at grid A is {}."
    self.assertEqual([f.status for f in found(self.TASK, {MEMO: line.format("steel", "0.6"), SUMMARY: line.format("steel", "1215")}, kind="conflict")],
                     ["not_checked"], "a factor and a force that lost its unit")

  def test_a_numbered_line_with_a_value_is_no_heading(self):
    unit = evidence.Unit(MEMO, "1. The seismic drift at grid A is 0.057 in\n2. The seismic drift at grid B is 0.412 in\n\nThe wind drift is 0.310 in\n")
    got = evidence.statements(unit)
    self.assertEqual([c.text for c in got], ["0.057 in", "0.412 in", "0.310 in"])
    self.assertEqual(got[2].context, {"load": frozenset({"wind"})}, "it does not stand under grid B")

  def test_the_final_message_is_compared_too(self):
    line = "The seismic roof drift at grid A is {} in."
    out = found(self.TASK, {MEMO: line.format("0.057")}, line.format("0.896"), kind="conflict")
    self.assertEqual([(f.status, f.file) for f in out], [("confirmed", evidence.FINAL)])

  def test_units_are_converted_and_others_are_never_compared(self):
    line = "The seismic {} at grid A is {}."
    for name, a, b, want in [("drift", "1.00 in", "25.4 mm", 0), ("drift", "1.00 in", "2.10 cm", 1), ("moment", "12.0 kip-ft", "144 kip-in", 0),
                             ("shear", "12.4 kip", "55.2 kN", 0), ("shear", "12.4 kip", "12.4 kip-ft", 0), ("pressure", "900 psf", "6.25 psi", 0)]:
      with self.subTest(a=a, b=b):
        self.assertEqual(len(self.pair(line.format(name, a), line.format(name, b))), want)

  def test_a_file_that_gives_a_range_is_not_judged(self):
    self.assertEqual(self.pair("The seismic site factor at grid A is 0.42 to 0.58.", "The seismic site factor at grid A is 0.50."), [])

  def test_costs_do_not_need_a_load_case(self):
    out = found(self.TASK, {MEMO: "# Seismic scope\n\n* Chords, collectors and drag struts: $14,820\n",
                            SUMMARY: "* Chords, collectors and drag struts: $25,287.00\n"}, kind="conflict")
    self.assertEqual([f.status for f in out], ["uncertain"], "no file names a case: a question, not a conflict")
    self.assertEqual(self.pair("Total installed cost: $210k at grid A.", "Total installed cost: $210,000 at grid A."), [])


class ValueTest(unittest.TestCase):
  """E03: a given value needs its source, a calculated one a method; rounding
  matters where it changes a verdict."""

  GIVEN = f"Use an allowable bearing pressure of 900 psf. Write the memo {MEMO}."
  WORK = f"Calculate the allowable bearing pressure. Write the memo {MEMO}."

  def kinds(self, task, text, **more):
    return [(f.kind, f.status) for f in found(task, {MEMO: text, **more})]

  def test_a_value_the_task_gives_needs_no_working(self):
    self.assertEqual(self.kinds(self.GIVEN, "The allowable bearing pressure is 900 psf."), [])
    checks = Evidence(self.GIVEN, "/app")
    checks.check({MEMO: "The allowable bearing pressure is 900 psf.\nThe surcharge is assumed as 100 psf.\n"}, {}, "", {MEMO: "1"})
    self.assertEqual(checks.summary()["numbers"], {"given": 1, "assumed": 1})

  def test_a_given_value_that_was_changed_is_asked_about(self):
    out = found(self.GIVEN, {MEMO: "The allowable bearing pressure is 1000 psf."})
    self.assertEqual([(f.kind, f.status, f.task_quote) for f in out], [("given", "uncertain", "900 psf")])

  def test_a_file_that_names_the_given_value_too_is_not_asked(self):
    text = "The allowable bearing pressure is 1200 psf with the wind increase.\nThe allowable bearing pressure is 900 psf otherwise.\n"
    self.assertEqual(self.kinds(self.GIVEN, text), [])

  def test_the_same_value_to_be_calculated_needs_a_method(self):
    """Noted, never told: prose can show a method in ways that code does not see."""
    bare = "The allowable bearing pressure is 900 psf.\n"
    self.assertEqual(self.kinds(self.WORK, bare), [("no method", "uncertain")])
    checks = Evidence(self.WORK, "/app")
    checks.check({MEMO: bare, SUMMARY: "The seismic drift at grid A is 0.4 in < 0.3 in.\n"}, {}, "", {})
    self.assertIn("no method", {f.kind for f in checks.findings.values()})
    self.assertNotIn("900 psf", checks.message(5))
    self.assertEqual(self.kinds(self.WORK, "The allowable bearing pressure is 2700 psf / 3 = 900 psf.\n"), [])
    self.assertEqual(self.kinds(self.WORK, "Ultimate capacity over the factor of safety: 2700 / 3 = 900 psf.\n\n" + bare), [])
    self.assertEqual(self.kinds(self.WORK, bare, **{"/app/output/calc.py": "allowable_bearing_pressure = q_ult / 3\n"}), [])

  def test_saying_that_it_was_calculated_is_no_method(self):
    self.assertEqual(self.kinds(self.WORK, "The allowable bearing pressure was calculated and verified as 900 psf.\n"), [("no method", "uncertain")])

  def test_rounding_across_the_cut_line_is_found(self):
    """0.0460 and 0.0461 are 0.2 % apart; what counts is the line between them."""
    task = f"Check the drift ratio. Write {MEMO} and {SUMMARY}."
    one, two = "The seismic drift ratio at grid A is 0.0460, below the limit of {}.\n", "The seismic drift ratio at grid A is 0.0461.\n"
    out = found(task, {MEMO: one.format("0.04605"), SUMMARY: two})
    self.assertEqual([(f.kind, f.rank, f.status) for f in out], [("conflict", 1, "confirmed")])
    self.assertIn("0.04605 lies between them", out[0].problem)
    self.assertEqual(found(task, {MEMO: one.format("0.0500"), SUMMARY: two}), [], "the same pair far from the line")

  def test_no_general_tolerance_of_two_percent(self):
    task = f"Check the utilisation. Write {MEMO} and {SUMMARY}."
    line = "The seismic utilisation at grid A is {}.\n"
    self.assertEqual([f.rank for f in found(task, {MEMO: line.format("0.990 <= 1.00"), SUMMARY: line.format("1.008")})], [1])
    self.assertEqual([f.rank for f in found(task, {MEMO: line.format("0.412"), SUMMARY: line.format("0.418")})], [2], "1.4 % apart")

  def test_a_number_and_its_rounded_form_agree(self):
    one = lambda text: claims("shear " + text)[0]
    for a, b, want in [("12 kip", "12.4 kip", "same"), ("2800 lb", "2754 lb", "same"), ("12 kip", "13 kip", "different"), ("900 psf", "1000 psf", "different"),
                       ("0.0460", "0.0461", "last digit"), ("-0.61 in", "0.61 in", "same"), ("0.046", "0.0461538", "same")]:
      with self.subTest(a=a, b=b):
        self.assertEqual(compare(one(a), one(b)), want)

  def test_a_working_is_computed_again(self):
    self.assertEqual(recompute("M = 4.2 kip/ft * (18 ft)^2 / 8 = 170.1 kip-ft"), [])
    [(left, stated, value, how)] = recompute("M = 4.2 kip/ft * (18 ft)^2 / 8 = 107.1 kip-ft")
    self.assertEqual((left, stated, round(value, 1), how), ("4.2 kip/ft * (18 ft)^2 / 8", "107.1 kip-ft", 170.1, "wrong"))
    self.assertEqual(recompute("V = 12 kip * 3 = 3.0 ft"), [], "units that do not fit are left alone")

  def test_a_statement_that_does_not_hold(self):
    self.assertEqual([(a.text, op, b.text) for a, op, b in untrue("Utilisation 1.08 <= 1.00, OK")], [("1.08", "\u2264", "1.00")])
    for line in ("Utilisation 1.08 <= 1.00 is not satisfied", "Utilisation 0.98 <= 1.00, OK", "12 in <= 1.5 ft", "If 1.08 <= 1.00, stop"):
      self.assertEqual(untrue(line), [], line)
    self.assertEqual(untrue("The axial stress 500 <= 0.6 F_y"), [], "only the first factor of the limit is shown")
    self.assertEqual(self.kinds(self.GIVEN, "| Check | Result |\n|---|---|\n| Ratio 1.08 <= 1.00 | FAILS |\n"), [], "the row says so")
    self.assertEqual(self.kinds(self.GIVEN, "| Check | Result |\n|---|---|\n| Ratio 1.08 <= 1.00 | OK |\n"), [("untrue", "confirmed")])


class SourcesTest(unittest.TestCase):
  """E05: what the output of a command proves about a project file."""

  LOG = "/app/inputs/boring_log.txt"
  TEXT = "\n".join(f"Depth {i} ft: stiff clay layer number {i * 7}, blow count {i + 11}, moisture {i * 0.3:.1f} percent" for i in range(1, 60))

  def state(self, *calls, texts=None, files=None):
    s = Sources()
    s.list(files or {self.LOG: "1"})
    for command, output in calls:
      s.saw(command, output)
    s.read(texts or {self.LOG: self.TEXT})
    self.sources = s
    return s.refs[self.LOG].state

  def test_a_name_in_a_listing_is_only_listed(self):
    for command in ("ls -la /app/inputs", "find /app -name '*.txt'", "unzip -l /app/inputs/pack.zip", "echo reading boring_log.txt",
                    "stat /app/inputs/boring_log.txt", "ls inputs && echo 'Source: inputs/boring_log.txt' >> notes.md"):
      with self.subTest(command):
        self.assertEqual(self.state((command, "boring_log.txt  4096  22 Dec\n")), "listed")

  def test_a_listing_that_hands_the_names_on_may_have_read_them(self):
    self.assertEqual(self.state(("find inputs -name 'boring*.txt' -exec cp {} /tmp \\;", "")), "unknown")
    self.assertEqual(self.state(("find inputs -name 'boring*.txt'", "")), "listed")

  def test_a_few_words_in_common_prove_nothing(self):
    self.assertEqual(self.state(("cat other.txt", "the stiff clay layer number was found at the site")), "unknown")

  def test_unpacking_an_archive_is_not_reading(self):
    self.assertEqual(self.state(("unzip -o pack.zip -d /app/inputs", "  inflating: /app/inputs/boring_log.txt")), "listed")

  def test_its_own_words_prove_that_it_was_read(self):
    self.assertEqual(self.state(("cat /app/inputs/boring_log.txt", self.TEXT)), "extracted")
    self.assertEqual(self.sources.refs[self.LOG].how, "cat /app/inputs/boring_log.txt")
    self.assertEqual(self.state(("head -5 /app/inputs/boring_log.txt", "\n".join(self.TEXT.splitlines()[:5]))), "opened")
    self.assertEqual(self.state(("python3 read_all.py", self.TEXT)), "extracted", "whatever the command is called")

  def test_a_command_without_output_proves_little(self):
    self.assertEqual(self.state(("cat /app/inputs/boring_log.txt > /tmp/copy.txt", "")), "unknown")
    self.assertEqual(self.state(("python3 -c \"open('/app/inputs/boring_log.txt').read()\"", "")), "unknown")

  def test_a_script_that_only_names_a_file_did_not_read_it(self):
    run = "python3 - <<'EOF'\n{}\nEOF"
    for says in ("rec = {'sources': ['boring_log.txt', 'survey.txt']}", 'memo = """# Soil\nValues are taken from boring_log.txt\n"""',
                 "open('memo.md', 'w').write('from ' + 'boring_log.txt')", "ws.append(['Load case 1', 4.2, 'boring_log.txt'])",
                 "loads.append(('Dead', 4.2, 'boring_log.txt'))", "memo.write('Dead load (D) from ' '\"boring_log.txt\"')"):
      with self.subTest(says):
        self.assertEqual(self.state((run.replace("{}", says), "saved")), "listed")
        self.assertEqual(self.state(('python3 -c "\n' + says.replace('"', '\\"') + '\n"', "saved")), "listed")
        self.sources.saw(says, "", "script")
        self.sources.read({self.LOG: self.TEXT})
        self.assertEqual(self.sources.refs[self.LOG].state, "listed", "as a file of its own")
    for reads in ("print(len(open('/app/inputs/boring_log.txt').read()))", "df = pd.read_csv(base + '/boring_log.txt', sep=',')",
                  "text = (BASE / 'boring_log.txt').read_text()", "out = subprocess.run(['cat', 'inputs/boring_log.txt'], capture_output=True)",
                  "const text = fs.readFileSync('inputs/boring_log.txt', 'utf8')", "rec = json.load(open('boring_log.txt')); n = len(rec)"):
      with self.subTest(reads):
        self.assertEqual(self.state((run.replace("{}", reads), "42")), "unknown")
    self.assertEqual(self.state(("bash <<'EOF'\ncat inputs/boring_log.txt > copy.txt\nEOF", "")), "unknown")
    self.assertEqual(self.state(("python3 - <<'EOF' | tee run.log\nprint(len(open('inputs/boring_log.txt').read()))\nEOF", "4711")), "unknown")
    self.assertEqual(self.state(('python3 -c "print(len(open(\\"inputs/boring_log.txt\\").read()))"', "4711")), "unknown")

  def test_a_few_lines_found_by_a_search_are_reading(self):
    lines = self.TEXT.splitlines()[13:15]
    for shown in ("\n".join(f"inputs/boring_log.txt:{n}:{line}" for n, line in enumerate(lines, 14)), "==> inputs/boring_log.txt <==\n" + lines[0],
                  "boring_log.txt:14:" + lines[0]):
      with self.subTest(shown[:40]):
        self.assertEqual(self.state(("grep -rn 'Depth 1[4-5]' inputs/", shown)), "opened")
    self.assertNotEqual(self.state(("grep -rhn 'Depth 1[4-5]' inputs/", lines[0])), "opened", "with nothing to say where it is from")

  def test_a_part_names_which_part(self):
    text = "\n".join(f"## Sheet: {name}\nR1: A=Zone; B={name} load\n" + "\n".join(
        f"R{i}: A={name} zone {i}; B={i * k}.5" for i in range(2, 30)) for name, k in (("Dead", 3), ("Live", 7), ("Wind", 11)))
    shown = "\n".join(f"Dead zone {i} {i * 3}.5" for i in range(2, 30))
    self.assertEqual(self.state(("python3 show.py", shown), texts={self.LOG: text}), "opened")
    self.assertEqual(self.sources.refs[self.LOG].parts, ["sheet Dead"])

  def test_a_changed_source_has_to_be_read_again(self):
    self.assertEqual(self.state(("cat /app/inputs/boring_log.txt", self.TEXT)), "extracted")
    ref = self.sources.refs[self.LOG]
    self.sources.list({self.LOG: "1"})
    self.assertEqual(ref.state, "extracted")
    self.sources.list({self.LOG: "2"})
    self.assertEqual((ref.state, ref.how, ref.parts), ("listed", "", []))
    self.sources.read({self.LOG: self.TEXT.replace("stiff clay", "loose sand").replace("blow count", "N value")})
    self.assertNotEqual(ref.state, "extracted")

  def test_the_later_edition_was_not_opened(self):
    old, new = "/app/inputs/S-101_rev1.txt", "/app/inputs/S-101_rev2.txt"
    texts = {self.LOG: self.TEXT, old: self.TEXT.replace("clay", "silt"), new: self.TEXT.replace("clay", "gravel")}
    self.state(("cat S-101_rev1.txt", texts[old]), texts=texts, files={self.LOG: "1", old: "1", new: "1"})
    self.assertEqual([(a.path, b.path, sure) for a, b, sure in self.sources.editions()], [(old, new, True)])
    self.state(("cat S-101_rev*.txt", texts[old] + texts[new]), texts=texts, files={self.LOG: "1", old: "1", new: "1"})
    self.assertEqual(self.sources.editions(), [])

  def test_a_later_edition_that_code_cannot_read_is_left_alone(self):
    old, new = "/app/inputs/S-101_rev1.pdf", "/app/inputs/S-101_rev2.pdf"  # the later one is a scan: a picture without text
    self.state(("pdftotext S-101_rev1.pdf -", self.TEXT), texts={self.LOG: "x", old: self.TEXT, new: "\f\f"}, files={self.LOG: "1", old: "1", new: "1"})
    self.assertEqual(self.sources.editions(), [])
    checks = Evidence(f"Review the drawings. Write the memo {MEMO}.", "/app")
    checks.sources = self.sources
    self.assertEqual(checks.check({MEMO: "Sheet S-101_rev2.pdf shows the wall.\n"}, {}, "", {MEMO: "1"}), [], "nor is it called unread")

  def test_two_files_of_one_name_are_one_question(self):
    old, new = "/app/inputs/old/boring_log.txt", "/app/inputs/new/boring_log.txt"
    texts = {old: self.TEXT, new: self.TEXT.replace("clay", "gravel")}
    for shown, want in ("", ["unread"]), (texts[old], []):
      with self.subTest(shown=shown[:20]):
        checks = Evidence(f"Review the soil record. Write the memo {MEMO}.", "/app")
        checks.sources.list({old: "1", new: "1"})
        checks.sources.saw("cat old/*.txt", shown)
        checks.sources.read(texts)
        out = checks.check({MEMO: "The boring log (boring_log.txt) shows a stiff layer.\n"}, {}, "", {MEMO: "1"})
        self.assertEqual([f.kind for f in out], want)

  def test_naming_a_file_nobody_opened_is_a_finding(self):
    checks = Evidence(f"Review the soil record. Write the memo {MEMO}.", "/app")
    checks.sources.list({self.LOG: "1"})
    checks.sources.saw("ls /app/inputs", "boring_log.txt")
    checks.sources.read({self.LOG: self.TEXT})
    memo = {MEMO: "The boring log (boring_log.txt) was reviewed and confirms stiff clay.\n"}
    out = checks.check(memo, {}, "", {MEMO: "1"})
    self.assertEqual([(f.kind, f.status, f.rank) for f in out], [("unread", "confirmed", 3)])
    self.assertEqual(checks.sources.refs[self.LOG].cited_in, [MEMO])
    aside = {MEMO: "boring_log.txt is superseded and was not used.\n"}
    self.assertEqual(checks.check(aside, {}, "", {MEMO: "2"}), [])
    checks.sources.saw("cat /app/inputs/boring_log.txt", self.TEXT)
    checks.sources.read({self.LOG: self.TEXT})
    self.assertEqual(checks.check(memo, {}, "", {MEMO: "1"}), [])


class ReadFirstTest(unittest.TestCase):
  """Which files a run must read that handed in its work without them."""

  TASK = ("# Tank foundation\n\nRead brief/scope_note.txt first, then design the ring foundation of the storage tank. The project"
          f" documents are in project/. Save the memo as {MEMO}. Start from the template in templates/.\n")
  DOCS = {
      "brief/scope_note.txt": "The scope covers one foundation under the northern vessel and nothing else besides it at all.",
      "project/criteria.pdf": "Design criteria of the storage tank: the ring foundation rests on the design bearing pressure given here.",
      "project/bolts.csv": "size,grade,count\nM20,8.8,12\nM24,10.9,16\nM30,10.9,4\nM36,8.8,2\nM42,8.8,1\nM48,8.8,1\n",
      "project/survey.txt": "Levels taken by the surveyor on Monday morning before the crew arrived from the yard with the crane.",
      "project/99_archive/criteria_2019.pdf": "Design criteria of the storage tank in 2019: the ring foundation rests on the design pressure of that year.",
      "templates/memo_template.md": "Title, purpose, basis, results and checks go here, one heading each, in this very order please.",
  }

  def checks(self, *calls, docs=None, memo="The ring is 1.2 m wide.\n", final=""):
    docs = {f"/app/{name}": text for name, text in (docs or self.DOCS).items()}
    checks = Evidence(self.TASK, "/app")
    checks.sources.list({path: "1" for path in docs})
    for command, output in calls:
      checks.sources.saw(command, output)
    checks.sources.read(docs)
    checks.check({MEMO: memo}, {}, final, {MEMO: "1"})
    return checks

  def order(self, *calls, **more):
    return [ref.path.removeprefix("/app/") for ref in self.checks(*calls, **more).first_reads()]

  def many(self, n):
    return {f"project/doc_{i}.txt": " ".join(f"word{i}x{k}" for k in range(20)) for i in range(n)}

  def test_the_order(self):
    names = "\n".join(self.DOCS)
    self.assertEqual(self.order(("find . -type f", names)), [
        "brief/scope_note.txt", "templates/memo_template.md", "project/criteria.pdf", "project/bolts.csv", "project/survey.txt",
        "project/99_archive/criteria_2019.pdf"], "what the task names, the forms, by the task's words, the archive last")
    self.assertEqual(self.order(memo="The levels are in survey.txt.\n")[2], "project/survey.txt", "what the files cite goes before the rest")

  def test_how_much_is_enough(self):
    read = lambda n, docs: [("cat x", docs[f"project/doc_{i}.txt"]) for i in range(n)]
    for total, opened, cited, wanted in ((5, 0, False, 5), (5, 1, True, 0), (12, 1, True, 11), (12, 1, False, 0), (12, 2, True, 0),
                                         (60, 3, True, 57), (60, 4, True, 0), (1, 0, False, 1)):
      with self.subTest(total=total, opened=opened, cited=cited):
        docs = self.many(total)
        memo = f"See doc_{total - 1}.txt.\n" if cited else "The ring is 1.2 m wide.\n"
        self.assertEqual(len(self.order(*read(opened, docs), docs=docs, memo=memo)), wanted)

  def test_a_form_that_was_read_is_no_document(self):
    form = "templates/memo_template.md"
    self.assertIn("project/criteria.pdf", self.order((f"cat {form}", self.DOCS[form])))
    self.assertEqual(self.order(docs={form: self.DOCS[form]}), [], "with nothing but a form there is nothing to read")

  def test_the_tasks_own_text_is_read_already(self):
    docs = {"brief/scope_note.txt": self.TASK, "project/survey.txt": self.DOCS["project/survey.txt"]}
    checks = self.checks(docs=docs)
    self.assertEqual([ref.path for ref in checks.first_reads()], ["/app/project/survey.txt"])
    self.assertEqual([f.kind for f in checks.findings.values() if "scope_note" in f.problem], [])

  def test_names_in_a_listing_are_no_text_of_an_index(self):
    docs = self.many(8)
    index = "\n".join(docs)
    checks = self.checks(("ls -R", index), docs={**docs, "project/index.txt": index})
    self.assertEqual(checks.sources.refs["/app/project/index.txt"].state, "listed")

  def test_the_saved_file_is_not_the_form_it_came_from(self):
    docs = {**self.DOCS, "templates/memo.md": self.DOCS["templates/memo_template.md"]}
    checks = self.checks(docs=docs, final="The memo is in /app/output/memo.md, from criteria.pdf.")
    self.assertEqual([f.problem.split(",")[0] for f in checks.findings.values() if f.kind == "unread" and f.file],
                     ["names criteria.pdf"])


if __name__ == "__main__":
  unittest.main()
