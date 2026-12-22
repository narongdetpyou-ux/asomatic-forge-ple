# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""E02 and E03: a number in a table that another file gives otherwise is found when
the numbers around it agree, and nothing is said of tables and sentences about
something else. All files here are made up."""

import json
import unittest

import rig  # pylint: disable=unused-import  # skips on a bare Python
import crosscheck  # pylint: disable=g-bad-import-order
import evidence  # pylint: disable=g-bad-import-order

TASK = "Prepare the schedule. Write memo.md, schedule.csv, book.xlsx and results.json."
MEMO = """# Pumps

P-1 lifts water to the roof tank: duty flow 40 L/s, total head 32 m, motor rating 22 kW.
P-2 serves the cooling loop: duty flow 55 L/s, total head 18 m, motor rating 15 kW.
P-3 drains the pit: duty flow 12 L/s and total head 9 m.
"""
PUMPS = "tag,duty_flow_lps,total_head_m,motor_rating_kW\nP-1,40,32,22\nP-2,55,18,15\nP-3,12,9,2.2\n"
SHEET = ("## Sheet: Pumps\nR1: A=Tag; B=Duty flow (L/s); C=Total head (m); D=Motor rating (kW)\nR2: A=P-1; B=40; C=32; D=22\n"
         "R3: A=P-2; B=55; C=18; D=15\nR4: A=P-3; B=12; C=9; D=2.2\n")
OPTIONS = ("## Sheet: Option A\nR1: A=Item; B=Cost ($)\nR2: A=Pipework; B=310000\nR3: A=Direct cost; B=840000\nR4: A=Total with contingency; B=966000\n"
           "## Sheet: Option B\nR1: A=Item; B=Cost ($)\nR2: A=Pipework; B=280000\nR3: A=Direct cost; B=905000\nR4: A=Total with contingency; B=1040750\n")
ADVICE = ("Option A has a direct cost of $840,000 and a total with contingency of $966,000. Option B has a direct cost of $905,000 and a total"
          " with contingency of $1,040,750.\n")
RESULTS = {"flow_m3h": 144, "head_m": 32, "power_kW": 17.9, "npsha_m": 7.4, "npshr_m": 3.2}
CALC = ("# Pump P-1\n\nThe design flow is 144 m3/h and the head is 32 m. Shaft power = 17.9 kW. NPSHa = 7.4 m and NPSHr = 3.2 m.\n"
        "The static part of the head is 26 m.\n")


def clashes(**files):
  """(file, value, what, other values, whether it is sure) of each clash."""
  numbers = {}
  for name, text in files.items():
    name = name.replace("_dot_", ".")
    for unit in evidence.units(f"/app/{name}", text):
      numbers[unit.key] = evidence.statements(unit)
  return [(c.file.rsplit("/", 1)[-1], c.claim.text, c.what, sorted({x.text for _, x in c.others}), c.sure) for c in crosscheck.clashes(numbers)]


def once(text, old, new):
  assert text.count(old) >= 1, old
  return text.replace(old, new, 1)


class TableTest(unittest.TestCase):

  def test_files_that_agree(self):
    self.assertEqual(clashes(memo_dot_md=MEMO, schedule_dot_csv=PUMPS, book_dot_xlsx=SHEET), [])
    self.assertEqual(clashes(memo_dot_md=ADVICE, book_dot_xlsx=OPTIONS), [])
    self.assertEqual(clashes(memo_dot_md=CALC, results_dot_json=json.dumps(RESULTS)), [])

  def test_a_table_and_a_table(self):
    """The one that stands alone is named, whichever comes first."""
    for wrong in ({"schedule_dot_csv": once(PUMPS, "P-2,55,18", "P-2,55,81"), "book_dot_xlsx": SHEET},
                  {"book_dot_xlsx": once(SHEET, "B=55; C=18", "B=55; C=81"), "schedule_dot_csv": PUMPS}):
      with self.subTest(sorted(wrong)):
        table = "| Tag | Duty flow (L/s) | Total head (m) |\n|---|---|---|\n| P-1 | 40 | 32 |\n| P-2 | 55 | 18 |\n"
        [(file, value, what, others, sure)] = clashes(memo_dot_md=table, **wrong)
        self.assertEqual((file, value, others, sure), (next(iter(wrong)).replace("_dot_", "."), "81", ["18"], True))
        self.assertIn("P-2", what)

  def test_a_table_and_a_text(self):
    for old, new, value, other in (("P-2,55,18,15", "P-2,55,18,51", "51", "15 kW"), ("P-3,12,9", "P-3,21,9", "21", "12 L/s")):
      with self.subTest(new):
        self.assertEqual([c[1:2] + c[3:] for c in clashes(memo_dot_md=MEMO, schedule_dot_csv=once(PUMPS, old, new))], [(value, [other], True)])
    for name in ("P2", "P 2", "p-2"):
      with self.subTest(name):
        self.assertEqual(len(clashes(memo_dot_md=MEMO.replace("P-2", name), schedule_dot_csv=once(PUMPS, "P-2,55,18", "P-2,55,81"))), 1)
    self.assertEqual(clashes(memo_dot_md=MEMO.replace("P-2", "P-20"), schedule_dot_csv=once(PUMPS, "P-2,55,18", "P-2,55,81")), [], "another pump")

  def test_a_table_in_the_same_file(self):
    table = "\n| Tag | Total head (m) | Duty flow (L/s) |\n|---|---|---|\n| P-1 | 32 | 40 |\n| P-2 | 81 | 55 |\n"
    self.assertEqual(clashes(memo_dot_md=MEMO + table), [("memo.md", "81", "P-2, Total head", ["18 m"], True)])

  def test_a_sheet_and_what_a_text_says_of_it(self):
    self.assertEqual(clashes(memo_dot_md=once(ADVICE, "$966,000", "$996,000"), book_dot_xlsx=OPTIONS),
                     [("book.xlsx", "966000", "Option A, Total with contingency", ["$996,000"], True)])

  def test_single_values_of_a_results_file(self):
    wrong = json.dumps({**RESULTS, "head_m": 23})
    self.assertEqual(clashes(memo_dot_md=CALC, results_dot_json=wrong), [("results.json", "23", "head", ["32 m"], True)])
    self.assertEqual(clashes(memo_dot_md=CALC.replace("the head is", "the total head is"), results_dot_json=wrong)[0][-1], False, "perhaps another head")
    self.assertEqual(clashes(memo_dot_md=CALC + "Shut-off head 23 m.\n", results_dot_json=wrong), [], "the text has that value too")
    two = json.dumps({**RESULTS, "head_m": 23, "npsha_m": 4.7})
    self.assertEqual(clashes(memo_dot_md=CALC, results_dot_json=two), [], "two that differ: perhaps another pump")
    few = json.dumps({"head_m": 23, "flow_m3h": 144})
    self.assertEqual(clashes(memo_dot_md=CALC, results_dot_json=few), [], "too little in common")

  def test_numbers_of_another_case(self):
    """Tables with the same rows and columns that are not of the same thing."""
    other = "tag,duty_flow_lps,total_head_m,motor_rating_kW\nP-1,40,35,22\nP-2,55,21,15\nP-3,12,11,2.2\n"
    self.assertEqual(clashes(a_dot_csv=PUMPS, b_dot_csv=other), [], "a column that differs in every row")
    most = "tag,duty_flow_lps,total_head_m,motor_rating_kW\nP-1,40,35,30\nP-2,60,18,18\nP-3,12,11,3\n"
    self.assertEqual(clashes(a_dot_csv=PUMPS, b_dot_csv=most), [], "more than a third differs")
    wrong = once(PUMPS, "P-2,55,18", "P-2,55,81")
    for a, b in (("pumps_v1_dot_csv", "pumps_v2_dot_csv"), ("pumps_dot_csv", "pumps_original_dot_csv"), ("winter_wind_dot_csv", "winter_seismic_dot_csv")):
      with self.subTest(b):
        self.assertEqual(clashes(**{a: PUMPS, b: wrong}), [])
    self.assertEqual(len(clashes(pumps_dot_csv=PUMPS, list_dot_csv=wrong)), 1)

  def test_two_rows_with_one_name(self):
    twice = PUMPS + "P-2,55,81,15\n"
    self.assertEqual(clashes(memo_dot_md=MEMO, schedule_dot_csv=twice), [])
    self.assertEqual(clashes(schedule_dot_csv=twice, book_dot_xlsx=SHEET), [])

  def test_what_a_text_says_of_something_else(self):
    wrong = once(PUMPS, "P-2,55,18", "P-2,55,81")
    for line in ("P-2 serves the cooling loop: duty flow 55 L/s, static head 18 m, motor rating 15 kW.",
                 "P-2 serves the cooling loop: duty flow 55 L/s, motor rating 15 kW. The vendor's sheet gave a total head of 18 m.",
                 "P-2 serves the cooling loop: duty flow 55 L/s, motor rating 15 kW. The total head was corrected from 18 m.",
                 "P-2 serves the cooling loop: duty flow 55 L/s, motor rating 15 kW; the total head stays below the limit of 18 m.",
                 "P-1 and P-2 share the header, and the total head is 18 m; duty flow 55 L/s at P-2, motor rating 15 kW at P-2.",
                 "P-2 serves the cooling loop: duty flow 55 L/s, motor rating 15 kW.\nThe total head at valve V-7 is 18 m.",
                 "P-2 serves the cooling loop: duty flow 55 L/s, motor rating 15 kW, total head 18 to 25 m."):
      with self.subTest(line):
        memo = "\n".join(line if x.startswith("P-2") else x for x in MEMO.splitlines()) + "\n"
        self.assertEqual(clashes(memo_dot_md=memo, schedule_dot_csv=wrong), [])

  def test_a_name_that_is_part_of_a_number_or_a_word(self):
    table = "beam,moment_kNm,shear_kN\nB1,140,62\nB12,95,41\nB2,88,37\n"
    memo = "Beam B1 has a moment of 140 kN-m and a shear of 62 kN.\nBeam B2 has a moment of 88 kN-m and a shear of 37 kN.\nOn beam B1 2 m from the support the moment is 59 kN-m.\n"
    self.assertEqual(clashes(memo_dot_md=memo, schedule_dot_csv=table), [], '"B1 2 m" is not B12')

  def test_rounded_and_converted_numbers_agree(self):
    memo = MEMO.replace("55 L/s", "198 m3/h").replace("32 m", "105 ft").replace("22 kW", "22.4 kW")
    self.assertEqual(clashes(memo_dot_md=memo, schedule_dot_csv=PUMPS), [])

  def test_a_table_of_data_is_left_out(self):
    rows = "".join(f"P-{i},{i % 7 + 1},{i % 5 + 2},{i % 3 + 1}\n" for i in range(1, crosscheck.CELLS // 3 + 5))
    self.assertEqual(clashes(memo_dot_md=MEMO, schedule_dot_csv="tag,duty_flow_lps,total_head_m,motor_rating_kW\n" + rows), [])

  def test_it_stops_when_it_is_told_to(self):
    def stop():
      raise TimeoutError
    numbers = {"/app/memo.md": evidence.statements(evidence.Unit("/app/memo.md", MEMO))}
    self.assertRaises(TimeoutError, crosscheck.clashes, numbers, stop)


AIR = "zone,supply (cfm),return (cfm),outdoor air (cfm)\nZone 1,1250,1100,210\nZone 2,600,540,160\nZone 3,820,700,190\n"
PANELS = "panel,connected (kVA),demand (kVA),load (A),volt drop (%)\nLP-1,48.6,36.4,101,1.8\nLP-2,30,24,67,2.4\nLP-3,22.5,19.1,53,1.1\n"
PANEL_MEMO = ("# Building A\n\nThe connected load is 48.6 kVA for LP-1, 30.0 kVA for LP-2 and 22.5 kVA for LP-3.\nThe demand is 36.4 kVA at LP-1, 24.0 kVA"
              " at LP-2 and 19.1 kVA at LP-3.\n")
COLUMNS = "mark,factored load (kN),capacity (kN)\nC1,1240,2200\nC2,1860,2200\nC3,1010,1600\n"
PIPES = ("segment,flow (gpm),pipe size (in),velocity (ft/s)\nA,64,2.5,4.2\nB,45,2,4.6\nC,30,1.5,4.7\n")
PIPE_MEMO = ("Segment A carries 64 gpm in a 2.5 in pipe at a velocity of 4.2 ft/s.\nSegment B carries 45 gpm in a 2 in pipe at a velocity of 4.6 ft/s.\n"
             "Segment C carries 30 gpm in a 1.5 in pipe at a velocity of 4.7 ft/s.\n")


class TwoCasesTest(unittest.TestCase):
  """Files and sheets for two cases of one thing may differ; nothing is said of that."""

  def test_the_names_of_the_files_tell_the_case(self):
    other = once(AIR, "Zone 2,600", "Zone 2,840")
    for one, two in (("summer.csv", "winter.csv"), ("air.csv", "air_winter.csv"), ("option_a.csv", "option_b.csv"), ("air_rev_a.csv", "air_rev_b.csv"),
                     ("air.csv", "air_rev1.csv"), ("design.csv", "field.csv"), ("phase1.csv", "phase2.csv"), ("base.csv", "alternate.csv"),
                     ("normal_power.csv", "emergency_power.csv"), ("air_existing.csv", "air_proposed.csv"), ("tower.csv", "podium.csv")):
      with self.subTest(one=one, two=two):
        self.assertEqual(clashes(**{one: AIR, two: other}), [])

  def test_the_kind_of_paper_or_its_subject_is_no_case(self):
    other = once(AIR, "Zone 2,600", "Zone 2,840")
    for one, two in (("air.csv", "air_schedule.csv"), ("schedule.csv", "report.csv"), ("hvac_zones.csv", "zones.csv"), ("heating.csv", "table.csv"),
                     ("air.zip::output/air.csv", "summary.csv")):
      with self.subTest(one=one, two=two):
        [(_, value, what, others, _)] = clashes(**{one: AIR, two: other})
        self.assertEqual((what, {value, *others}), ("Zone 2, supply", {"600", "840"}))

  def test_the_sheets_tell_the_case(self):
    book = ("## Sheet: Scheme A\nR1: A=Beam; B=Depth (mm); C=Weight (kg/m)\nR2: A=B1; B=310; C=39\nR3: A=B2; B=360; C=51\nR4: A=B3; B=250; C=25\n"
            "## Sheet: Scheme B\nR1: A=Beam; B=Depth (mm); C=Weight (kg/m)\nR2: A=B1; B=310; C=39\nR3: A=B2; B=460; C=60\nR4: A=B3; B=250; C=25\n")
    chosen = "beam,depth (mm),weight (kg/m)\nB1,310,39\nB2,460,60\nB3,250,25\n"
    self.assertEqual(clashes(**{"calc.xlsx": book, "chosen.csv": chosen}), [])

  def test_a_text_about_both_cases(self):
    memo = "In summer Zone 1 needs a supply of 1,250 cfm and Zone 2 one of 600 cfm. In winter Zone 2 needs a supply of 840 cfm.\n"
    self.assertEqual(clashes(**{"memo.md": memo, "summer.csv": AIR, "winter.csv": once(AIR, "Zone 2,600", "Zone 2,840")}), [])


class WaysToSayItTest(unittest.TestCase):
  """The same number in the ways a memo has of giving it: nothing is said of the
  right one, and one that differs from the table is found."""

  def check(self, table, memo, old, wrong, what, known=""):
    self.assertEqual(clashes(**{"memo.md": known + memo, "table.csv": table}), [])
    [(_, value, found, others, sure)] = clashes(**{"memo.md": known + once(memo, old, wrong), "table.csv": table})
    self.assertEqual((found, [x.split()[0] for x in others], sure), (what, [wrong.split()[0]], True))
    self.assertNotEqual(value, wrong.split()[0])

  def test_the_unit_alone_names_the_column(self):
    self.check(PANELS, "LP-1 carries 101 A, LP-2 carries 67 A and LP-3 carries 53 A.\n", "67 A", "97 A", "LP-2, load", PANEL_MEMO)

  def test_the_row_in_brackets_behind_its_number(self):
    self.check(PANELS, "The panels draw 101 A (LP-1), 67 A (LP-2) and 53 A (LP-3).\n", "67 A", "97 A", "LP-2, load", PANEL_MEMO)

  def test_respectively(self):
    self.check(COLUMNS, "The factored loads are 1,240, 1,860 and 1,010 kN for C1, C2 and C3 respectively. The capacity is 2,200 kN for C1 and C2, and"
               " 1,600 kN for C3.\n", "1,860", "1,680", "C2, factored load")

  def test_a_heading_with_the_unit(self):
    self.check(COLUMNS, "Capacity (kN): C1 2,200; C2 2,200; C3 1,600\nFactored load (kN): C1 1,240; C2 1,860; C3 1,010\n", "1,860", "1,680",
               "C2, factored load")

  def test_a_row_with_a_single_letter(self):
    self.check(PIPES, PIPE_MEMO, "4.6 ft/s", "6.4 ft/s", "segment B, velocity")

  def test_a_place_that_the_table_does_not_speak_of(self):
    self.check(PANELS, once(PANEL_MEMO, "Building A", "Building A, level 2"), "24.0 kVA", "42.0 kVA", "LP-2, demand")

  def test_the_row_of_totals(self):
    table = AIR + "Total,2670,2340,560\n"
    memo = ("Zone 1 has a supply of 1,250 cfm and a return of 1,100 cfm. Zone 2 has a supply of 600 cfm and a return of 540 cfm.\n\n"
            "**Totals:** supply 2,670 cfm, return 2,340 cfm, outdoor air 560 cfm.\n")
    self.check(table, memo, "2,670", "2,870", "Total, supply")

  def test_the_number_of_another_column(self):
    """"Zone 2 returns 540 cfm" says nothing of its supply."""
    memo = "Zone 1: supply 1,250 cfm, return 1,100 cfm. Zone 2: supply 600 cfm. Its fan returns 540 cfm, and 60 cfm leak out. Zone 3: supply 820 cfm.\n"
    self.assertEqual(clashes(**{"memo.md": memo, "air.csv": AIR}), [])


class FindingTest(unittest.TestCase):

  def check(self, checks, **files):
    files = {"/app/" + name.replace("_dot_", "."): text for name, text in files.items()}
    return [f for f in checks.check(files, {}, "", {p: str(hash(t)) for p, t in files.items()}) if f.status in ("confirmed", "uncertain")]

  def test_told_once_with_both_places(self):
    checks = evidence.Evidence(TASK, "/app")
    wrong = once(PUMPS, "P-2,55,18", "P-2,55,81")
    [f] = self.check(checks, memo_dot_md=MEMO, schedule_dot_csv=wrong)
    self.assertEqual((f.kind, f.rank, f.status, f.file), ("conflict", 2, "confirmed", "/app/schedule.csv"))
    self.assertIn("gives 81 for P-2, total head, and memo.md gives 18 m", " ".join(f.problem.replace("_", " ").split()))
    text = checks.message(5)
    self.assertIn("/app/schedule.csv, row 3 gives 81", text)
    self.assertIn("P-2 serves the cooling loop", text)
    self.assertEqual(self.check(checks, memo_dot_md=MEMO, schedule_dot_csv=PUMPS), [])
    self.assertEqual([x.status for x in checks.sent], ["resolved"])

  def test_a_limit_between_the_two_comes_first(self):
    memo = MEMO.replace("total head 18 m", "total head 18 m, below the limit of 25 m")
    [f] = self.check(evidence.Evidence(TASK, "/app"), memo_dot_md=memo, schedule_dot_csv=once(PUMPS, "P-2,55,18", "P-2,55,81"))
    self.assertEqual(f.rank, 1)
    self.assertIn("the limit 25 m lies between them", f.problem)

  def test_one_mistake_is_one_finding(self):
    """The comparison by names finds the same pair and does not repeat it."""
    memo = MEMO + "\nThe total head of the roof tank supply pump P-2 is 18 m.\n"
    got = self.check(evidence.Evidence(TASK, "/app"), memo_dot_md=memo, schedule_dot_csv=once(PUMPS, "P-2,55,18", "P-2,55,81"), book_dot_xlsx=SHEET)
    self.assertEqual([(f.kind, f.file) for f in got], [("conflict", "/app/schedule.csv")])


class ReadingTest(unittest.TestCase):

  def numbers(self, name, text):
    return [(c.text, c.unit, sorted(c.name), {k: sorted(v) for k, v in c.context.items()}) for c in evidence.statements(evidence.Unit("/app/" + name, text))]

  def test_the_unit_in_a_data_key(self):
    text = json.dumps({"power_kW": 17.9, "maxShear": 3.5, "flow_m3h": 144, "headM": 32})
    self.assertEqual([(c[0], c[1], c[2]) for c in self.numbers("r.json", text)],
                     [("17.9", "kW", ["power"]), ("3.5", "", ["shear"]), ("144", "m3/h", ["flow"]), ("32", "m", ["head"])])

  def test_a_load_factor_is_no_value(self):
    self.assertEqual([c[0] for c in self.numbers("m.md", "The combination 1.2D + 1.6L gives 40 kip.\nThe ASD base shear (0.6W) is 82 kip.\nThe lamp takes 60W.\n")],
                     ["40 kip", "82 kip", "60W"])

  def test_the_years_of_a_storm(self):
    self.assertEqual(self.numbers("m.md", "The headwater for the 25-year storm is 2.9 ft.\n"), [("2.9 ft", "ft", ["headwater", "storm"], {"at": ["25 years"]})])

  def test_a_size_in_brackets_behind_a_mark(self):
    self.assertEqual(self.numbers("m.md", "Footing F1 (6 ft wide) settles 0.72 in.\n")[0][:3], ("6 ft", "ft", ["width"]))

  def test_the_name_of_a_data_file_says_the_case(self):
    for name, text in (("wind.csv", "direction,base shear (kip)\nN-S,137\n"), ("wind.json", '{"N-S": {"base_shear_kip": 137}}')):
      with self.subTest(name):
        self.assertEqual(self.numbers(name, text), [("137", "kip", ["base", "shear"], {"load": ["wind"], "axis": ["n-s"]})])

  def test_the_place_of_a_cell(self):
    text = "Level,Space,Area (ft2),Remark,Load\n1,Office,3000,open,20\n2,Office,1800,open,12\n"
    self.assertEqual([c.cell for c in evidence.statements(evidence.Unit("/app/a.csv", text))],
                     [("", f"Level {n} | Office", column) for n in (1, 2) for column in ("Area ", "Load")])
    book = "## Sheet: Results\nR1: A=No.; B=Quantity; C=Value; D=Unit\nR2: A=1; B=Head; C=32; D=m\n"
    self.assertEqual([c.cell for c in evidence.statements(evidence.Unit("/app/a.xlsx", book)) if c.text == "32"], [("Results", "", "Head")])


if __name__ == "__main__":
  unittest.main()
