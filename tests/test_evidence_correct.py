# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Right files get no finding: a wrong one costs the fix round and may spoil the
file. Each case has a twin with a real mistake of the same kind, which is found.
All cases are made up."""

import unittest

import rig  # skips on a bare Python
import evidence  # pylint: disable=g-bad-import-order
from evidence import Evidence  # pylint: disable=g-bad-import-order
from quantities import claims, recompute  # pylint: disable=g-bad-import-order

setUpModule = rig.small_files

MEMO, TABLE = "/app/memo.md", "/app/calc.csv"
TASK = "Review the design. Write memo.md and calc.csv."
KV = "item,value,unit\n"


def findings(files, task=TASK, final="", sources=None):
  """(kind, status) of what is found in files given as text."""
  checks = Evidence(task, "/app")
  if sources:
    checks.sources = sources
  got = checks.check(files, {}, final, {p: "1" for p in files})
  return [(f.kind, f.status) for f in got if f.status in ("confirmed", "uncertain")]


# what the memo says; a table that is right beside it; one that contradicts it
PRESSURE = "height (ft),windward wall wind pressure (psf)\n"
PAIRS = [
    ("The windward wall wind pressure at 15 ft is 18 psf.", PRESSURE + "15,18\n40,24\n", PRESSURE + "15,21\n40,24\n"),
    ("The windward wall wind pressure at 15 ft is 18 psf and at 40 ft is 24 psf.", PRESSURE + "40,24\n", PRESSURE + "40,27\n"),
    ("| Height | Windward wall wind pressure (psf) |\n|---|---|\n| 0-15 ft | 18 |", "height,windward wall wind pressure (psf)\n30-40 ft,24\n",
     "height,windward wall wind pressure (psf)\n0-15 ft,24\n"),
    ("| Elevation (ft) | Windward wall wind pressure (psf) |\n|---|---|\n| 15 | 18 |", KV + "windward wall wind pressure at roof height,24,psf\n",
     "elevation (ft),windward wall wind pressure (psf)\n15,24\n"),
    ("Wind pressure for the roof at 115 mph: 28 psf.", KV + "wind pressure for the roof at 140 mph,42,psf\n", KV + "wind pressure for the roof at 115 mph,42,psf\n"),
    ("Peak wind drift for the 10-year wind: 0.6 in.", KV + "peak wind drift for the 700-year wind,1.3,in\n", KV + "peak wind drift for the 10-year wind,1.3,in\n"),
    ("Roof rain load for the 15 min storm: 12 psf.", KV + "roof rain load for the 60 min storm,7,psf\n", KV + "roof rain load for the 15 min storm,7,psf\n"),
    ("The 28 day strength of the wall concrete is 4,000 psi.", KV + "7 day strength of the wall concrete,2600,psi\n", KV + "28 day strength of the wall concrete,5000,psi\n"),
    ("The dead load of the roof slab (6 in thick) is 75 psf.", KV + "dead load of the roof slab 8 in thick,100,psf\n", KV + "dead load of the roof slab 6 in thick,100,psf\n"),
    ("Tower A seismic base shear is 850 kip.", KV + "Tower B seismic base shear,990,kip\n", KV + "Tower A seismic base shear,990,kip\n"),
    ("Tank 2 required foam solution rate: 250 gpm.", KV + "Tank 3 required foam solution rate,400,gpm\n", KV + "Tank 2 required foam solution rate,400,gpm\n"),
    ("## Building A\nAllowable soil bearing pressure: 3,000 psf\n\n## Building B\nAllowable soil bearing pressure: 4,000 psf",
     KV + "allowable soil bearing pressure,3000,psf\n", KV + "allowable soil bearing pressure for Building A,3500,psf\n"),
    ("Risk Category II roof wind uplift pressure: 30 psf.", KV + "Risk Category IV roof wind uplift pressure,38,psf\n", KV + "Risk Category II roof wind uplift pressure,38,psf\n"),
    ("The slab depression at grid line A is 1 1/2 in.", "location,slab depression (in)\nGrid A,1.5\n", "location,slab depression (in)\nGrid A,1.25\n"),
    ("| No. | Item | Wall pressure (psf) |\n|---|---|---|\n| 1 | North wall | 18 |", "item,wall pressure (psf)\nSouth wall,24\n",
     "item,wall pressure (psf)\nNorth wall,24\n"),
    ("| Height | Windward wall wind pressure (psf) |\n|---|---|\n| \u2264 15 ft | 18 |", "height,windward wall wind pressure (psf)\n> 15 ft,24\n",
     "height,windward wall wind pressure (psf)\n<= 15 ft,24\n"),
    ("The relief pressure of tank 2 is set at 150 psi.", KV + "relief pressure of tank 3,165,psi\n", KV + "relief pressure of tank 2,165,psi\n"),
    ("The clear height at door D1 is 7 ft 8 in.", KV + "clear height at door D1,92,in\n", KV + "clear height at door D1,7.2,ft\n"),
    ("The haul road at zone 2 has a total route length of 3 km 400 m.", KV + "haul road total route length at zone 2,3400,m\n",
     KV + "haul road total route length at zone 2,3040,m\n"),
]

# a statement, the same for another condition, and one that contradicts it
CONDITIONS = [
    ("Pad P1: 3 m wide, soil bearing pressure 120 kPa.", "Pad P1: 5 m wide, soil bearing pressure 150 kPa.", "Pad P1: 3 m wide, soil bearing pressure 150 kPa."),
    ("Wind speed 5 m/s: stack S1 deflection 12 mm.", "Wind speed 12 m/s: stack S1 deflection 69 mm.", "Wind speed 5 m/s: stack S1 deflection 69 mm."),
    ("Bolt spacing 75 mm: plate P1 capacity 210 kN.", "Bolt spacing 100 mm: plate P1 capacity 260 kN.", "Bolt spacing 75 mm: plate P1 capacity 260 kN."),
    ("The voltage drop of feeder F2 is 1.8%.", "The voltage drop of feeder F2 is 2.6% during start-up.", "The voltage drop of feeder F2 is 2.6%."),
    ("The current of panel LP-4 is 54 A.", "On its own, the current of panel LP-4 is 31 A.", "The current of panel LP-4 is 31 A."),
    ("The width of footing F10 is 6 ft.", "The width of footing F10 is 2 ft more than that of F9.", "The width of footing F10 is 8 ft."),
    ("The current of panel LP-4 is 54 A.", "The current of panel LP-4 must not exceed 70 A.", "The current of panel LP-4 is 70 A."),
    ("The bearing pressure of footing F3 is 2.5 ksf.", "With a 25% margin the bearing pressure of footing F3 is 3.1 ksf.", "The bearing pressure of footing F3 is 3.1 ksf."),
    ("The current of panel LP-4 is 54 A.", "The vendor's sheet gave a current of 60 A for panel LP-4.", "The current is 60 A for panel LP-4."),
    ("The voltage drop of feeder F2 is 1.8%.", "Assuming a voltage drop of 3% for feeder F2, the losses double.", "A voltage drop of 3% for feeder F2."),
]

# a line that is right, and the same with a mistake
LINES = [
    ("Provided cover 2.5 in > 1 1/2 in minimum.", "Provided cover 1.25 in > 1 1/2 in minimum."),
    ("Headroom 7.5 ft <= 7 ft 8 in.", "Headroom 7.9 ft <= 7 ft 8 in."),
    ("Fire rating 90 min <= 1 h 45 min.", "Fire rating 110 min <= 1 h 45 min."),
    ("Utilization 96% <= 1.0.", "Utilization 106% <= 1.0."),
    ("Duct velocity 1,800 fpm < 2,000 fpm; loss 0.08 in. w.g. per 100 ft < 0.1.", "Duct velocity 2,100 fpm < 2,000 fpm."),
    ("The run is 100 ft and the loss is 0.08 in per 100 ft < 0.1.", "The run is 100 ft, longer than the limit: 100 ft < 80 ft."),
    ("Area = 12 ft 6 in x 10 ft = 125 ft2.", "Area = 12 ft 6 in x 10 ft = 145 ft2."),
    ("Weight of the slab = 150 pcf x 8 in / 12 = 100 psf.", "Weight of the slab = 150 pcf x 8 in / 12 = 120 psf."),
    ("v = 99.5 kips x 1000 / 240 ft = 415 plf.", "v = 99.5 kips x 1000 / 240 ft = 515 plf."),
    ("M = 2 klf x 20 ft^2 / 8 = 100 kip-ft.", "M = 2 klf x 20 ft^2 / 8 = 140 kip-ft."),
    ("Speed: 60 mph x 1.467 = 88 ft/s.", "Speed: 60 mph x 1.467 = 98 ft/s."),
    ("Route length 3 km 400 m > 3.2 km.", "Route length 3 km 100 m > 3.2 km."),
    ("Curing time 1 day 6 h > 28 h.", "Curing time 1 day 2 h > 28 h."),
    ("W12 x 26 beams = 26 plf.", "3 x 26 plf = 98 plf."),
    ("Load on the strip = 4.8 x 3 m = 14.4 kN/m.", "Load on the strip = 4.8 kN/m2 x 3 m = 16.4 kN/m."),
]


class RightFilesTest(unittest.TestCase):

  def test_values_of_other_places_and_conditions(self):
    for memo, right, wrong in PAIRS:
      with self.subTest(memo[:60]):
        self.assertEqual(findings({MEMO: memo + "\n", TABLE: right}), [])
        self.assertEqual(findings({MEMO: memo + "\n", TABLE: wrong}), [("conflict", "confirmed")])

  def test_the_same_quantity_under_another_condition(self):
    for memo, right, wrong in CONDITIONS:
      with self.subTest(right):
        self.assertEqual(findings({MEMO: memo + "\n", "/app/note.md": right + "\n"}), [])
        [(kind, _)] = findings({MEMO: memo + "\n", "/app/note.md": wrong + "\n"})
        self.assertEqual(kind, "conflict")

  def test_the_answer_beside_the_files(self):
    memo = "The windward wall wind pressure at 40 ft is 24 psf.\n"
    self.assertEqual(findings({MEMO: memo}, final="The windward wall wind pressure at 15 ft is 18 psf and at 40 ft is 24 psf."), [])
    self.assertEqual(findings({MEMO: memo}, final="The windward wall wind pressure at 15 ft is 18 psf and at 40 ft is 29 psf."), [("conflict", "confirmed")])

  def test_a_task_about_one_building(self):
    """Its name beside a value says nothing then; in a task about two it does."""
    memo, table = "# Building B\n\nThe seismic base shear is 310 kip.\n", KV + "seismic base shear,365,kip\n"
    self.assertEqual(findings({MEMO: memo, TABLE: table}, TASK + " It is Building B."), [("conflict", "confirmed")])
    self.assertEqual(findings({MEMO: memo, TABLE: table}, TASK + " Compare Building A with Building B."), [])

  def test_statements_and_workings(self):
    for right, wrong in LINES:
      with self.subTest(right):
        self.assertEqual(findings({MEMO: right + "\n"}), [])
        self.assertIn(findings({MEMO: wrong + "\n"}), ([("untrue", "confirmed")], [("working", "confirmed")]))

  def test_a_working_is_told_with_its_conversion(self):
    self.assertEqual([(stated, round(value, 1)) for _, stated, value, _ in recompute("150 pcf x 8 in / 12 = 120 psf")], [("120 psf", 100.0)])

  def test_a_conversion_that_the_working_does_not_show(self):
    for right in ("Weight = 25.5 x 2400 = 61.2 t.", "Force = 0.35 x 1200 x 300 = 126 kN.", "Moment = 14.4 x 5^2 / 8 = 540 kip-in.", "Flow = 2.5 x 3600 = 9 m3/h."):
      with self.subTest(right):
        self.assertEqual(findings({MEMO: right + "\n"}), [])
    self.assertEqual(findings({MEMO: "Weight = 25.5 x 24 = 672 kN.\n"}), [("working", "uncertain")], "the factors have no units")
    self.assertEqual(findings({MEMO: "Weight = 25.5 m3 x 24 kN/m3 = 672 kN.\n"}), [("working", "confirmed")])

  def test_where_the_method_may_stand(self):
    task = "Calculate the factored bending moment for beam B1. Write memo.md and calc.xlsx."
    says, book = "The factored bending moment is 144 kip-ft.\n", "/app/calc.xlsx"
    symbols = "## Sheet: Calc\nR1: A=Symbol; B=Value; C=Unit\nR2: A=wu; B=2.88 [=1.2*1+1.6*1.05]; C=klf\nR3: A=Mu; B=144 [=B2*20^2/8]; C=kip-ft\n"
    far = says + "\n" * 2 + "Scope of the work.\n" * 12 + "\n$$M_u = \\frac{(2.88)(20)^2}{8} = 144 \\text{ kip-ft}$$\n"
    for shown in ({MEMO: far}, {MEMO: says, book: symbols}, {MEMO: "Mu = wu L² / 8\nwu = 2.88 klf, L = 20 ft\n" + says},
                  {MEMO: "The factored bending moment is one eighth of 2.88 klf times 20 ft squared, 144 kip-ft.\n"}):
      with self.subTest(shown[MEMO][:40]):
        self.assertEqual(findings(shown, task), [])
    typed = "## Sheet: Calc\nR1: A=Item; B=Value (kip-ft)\nR2: A=Factored bending moment; B=144\nR3: A=Service moment; B=101 [=2.02*20^2/8]\n"
    self.assertEqual(findings({book: typed}, task), [], "typed over beside its formulas: not without a method")
    shear, gap = "Shear: 2.88 x 20 / 2 = 28.8 kip\n", "\n" * 2 + "Scope.\n" * 12
    for text in (says, "The factored beam bending moment is 144 kip-ft.\n", says + gap + shear, shear + gap + says):
      self.assertEqual(findings({MEMO: text}, task), [("no method", "uncertain")], "a file may show it in a way code does not see")

  def test_texts_about_errors_and_tabs(self):
    log = "## Sheet: Audit\nR1: A=Cell; B=Error found\nR2: A=Calc!D4; B=#REF!\n"
    self.assertEqual(findings({"/app/audit.xlsx": log}, "Write audit.xlsx."), [], "a list of errors is no error")
    self.assertEqual(findings({"/app/audit.xlsx": log.replace("#REF!", "#REF! [error value]")}, "Write audit.xlsx."), [("error value", "confirmed")])
    self.assertEqual(findings({"/app/dir.tsv": "metal, fine\tau\nrelay 1\text 4102\n"}, "Write dir.tsv."), [])
    self.assertEqual(findings({MEMO: "relay 1\text 4102\n"}, "Write memo.md."), [])
    self.assertEqual(findings({MEMO: "The load is 3\text{ kN}, as shown.\n"}, "Write memo.md."), [("garbled", "confirmed")])


class NumbersTest(unittest.TestCase):

  def test_a_number_in_the_first_column_is_the_name_of_its_row(self):
    for text, want in (("height (ft),wall pressure (psf)\n15,18\n40,24\n", [("18", ["15 ft"]), ("24", ["40 ft"])]),
                       ("Value,Quantity\n18 psf,North wall pressure\n", [("18 psf", [])]),
                       ("No.,item,wall pressure (psf)\n1,North,18\n", [("1", []), ("18", [])])):
      with self.subTest(text[:20]):
        got = [(c.text, sorted(c.context.get("at", ()))) for c in evidence.statements(evidence.Unit("/app/a.csv", text))]
        self.assertEqual(got, want)

  def test_a_length_that_only_describes_its_thing(self):
    span, moment = claims("The 20 ft span carries a factored roof beam moment of 144 kip-ft at grid B.")
    self.assertTrue(span.aside)
    self.assertEqual((moment.context["at"], moment.context["method"]), ({"20 ft"}, {"factored"}))


# what a task says, and what it asks for: (kind, what or op)
ASKED = [
    ('Write a.md. It must have sections "Scope" and "Results".', [("part", "section Scope"), ("part", "section Results")]),
    ("Save r.csv. Columns: ITEM, TAG.", [("part", "column ITEM"), ("part", "column TAG")]),
    ("Convert d.csv into d.json with keys `id` and `value`.", [("part", "key id"), ("part", "key value")]),
    ("Write b.xlsx. Keep the existing sheet `Loads`.", []),
    ("Write b.xlsx. Keep every sheet except `Draft`.", []),
    ("Write b.xlsx. Include all sheets but `Draft`.", []),
    ("Write b.xlsx. Make sure the `Temp` sheet is gone.", []),
    ("Write b.xlsx. You must not have a `Temp` sheet.", []),
    ("Write b.xlsx with a `Checks` sheet. Unlike the old file, include no `Macro` sheet.", [("part", "sheet Checks")]),
    ("Write r.csv with columns `A` and `B`, not `C`.", []),
    ("Write r.csv. Use the columns `x` and `y` from q.csv to compute column `z`.", []),
    ("Submit s.zip with a.md, excluding raw.csv.", [("member", "a.md")]),
    ("Submit s.zip containing everything except debug.log and notes.md.", []),
    ("Submit s.zip with a.md but without scratch.py.", [("member", "a.md")]),
    ("Submit s.zip containing a comparison against old.xlsx.", []),
    ("Write a.md. Read the sheet `Loads` in b.xlsx first.", []),
    ("Write b.xlsx. Do not add a sheet named `Scratch`.", []),
    ('Write a.md. Avoid columns named "TBD" in r.csv.', []),
    ("Write r.xlsx. Delete the column `Cost` before issuing.", []),
    ("Write r.csv. Rename the column `Qty` to `Quantity`.", []),
    ("The client sent the fields `tag` and `rating` in e.json. Check them and write a.md.", []),
    ("Review the workbook. The existing sheet `Rev A` has errors; report them in a.md.", []),
    ("Write a.md. The SCADA export has columns `time` and `flow`.", []),
    ("## Deliverables\n\n- `a.md`: errors in the sheet `Rev A` of the client's workbook\n", []),
    ("## Deliverables\n\n- `b.xlsx`, sheet `Loads`\n", [("part", "sheet Loads")]),
    ('Compare the plan with the checklist, under the heading "Means of Escape", and write a.md.', []),
    ("Write b.xlsx. Use live formulas.", [("formulas", "")]),
    ("Write b.xlsx. Values only, no formulas.", []),
    ("Write b.xlsx with no formulas.", []),
    ("Write b.xlsx. A workbook without formulas will be rejected.", []),
    ("Write b.xlsx. Hard-coded results with no formulas behind them are not acceptable.", []),
    ("Write b.xlsx. Never send values only; the reviewer must be able to trace them.", []),
    ("Write b.xlsx with formulas, not pasted values.", [("formulas", "")]),
    ("Write b.xlsx. Don't hard-code: use live formulas.", [("formulas", "")]),
    ("Write b.xlsx. The Inputs tab holds constants only, with no formulas.", []),
    ("Write b.xlsx with live formulas. The Inputs tab holds constants only, with no formulas.", [("formulas", "")]),
    ("Write a.md on why the contractor's formulas must not be hard-coded values. Also write b.xlsx.", []),
    ("Review whether the vendor's workbook uses live formulas and write b.xlsx.", []),
    ("Explain whether the vendor's live formulas are right. Write b.xlsx.", []),
    ("Write b.xlsx with live formulas. Constants stay as they are, with no formulas.", [("formulas", "")]),
    ("Do not use formulas in e.csv; values only. Also write b.xlsx.", []),
    ("Use the formulas in the design guide and write b.xlsx.", []),
    ("Write a.md of at most 300 words.", [("limit", "")]),
    ("Write summary.md. The summary must not exceed 300 words.", [("limit", "")]),
    ("Write a.md. The body must be no more than 300 words, excluding the appendix.", [("limit", "body")]),
    ("Write a.md with a summary of at most 50 words at the top.", [("limit", "summary top")]),
    ("Write a.md of at most 300 words for each finding.", [("limit", "for each finding")]),
    ("Write a.md. The risk statement should be under 25 words.", [("limit", "risk statement")]),
    ("Deliverables: a memo (a.docx), not exceeding 2 pages; and a workbook (b.xlsx).", [("limit", "")]),
    ("Give your findings in a.md (at most 300 words).", [("limit", "")]),
    ("Write a.md within 2 pages of the current one.", []),
    ("Give the answer as a Word memo, not as a spreadsheet.", [("type", "docx")]),
    ("Do not submit a spreadsheet. The client opens no Excel files.", []),
    ("Do not deliver it as a PDF; write b.docx.", []),
    ("The client sent an Excel workbook and a PDF summary. Write a.md.", []),
    ("Deliverable: an Excel workbook and a two-page PDF summary.", [("type", "xlsx"), ("type", "pdf")]),
    ("Zip these files into s.zip: a.py, b.md and README.md.", [("member", "a.py"), ("member", "b.md"), ("member", "README.md")]),
]
FORMS = ("Answer with a single number.", "Your final answer must be a single number in kN.", "Reply with the JSON object and no commentary.",
         "Output just the letter.", "State the answer as \\boxed{value}.", "End your response with a line of the form `ANSWER: <value>`.",
         "Format your answer as a JSON object with keys a and b.")
FREE = ("Please put your answer in a Word document.", "Save your answer as `answer.md`.", "Answer in chat.", "Write up the answer to each comment in a.md.")


class WordingTest(unittest.TestCase):

  def test_what_is_asked_and_what_is_only_told(self):
    for text, want in ASKED:
      with self.subTest(text):
        got = [(r.kind, r.file if r.kind == "member" else r.op if r.kind == "formulas" else r.what)
               for r in evidence.requirements(text, "/app") if r.kind != "file"]
        self.assertEqual(sorted(got), sorted(want))

  def test_a_file_somebody_else_writes_or_nobody(self):
    for text, want in (("Do not write a report.docx; just answer in chat.", []), ("Write the result to stdout, not to results.txt.", []),
                       ("Your colleague will later produce a summary.pdf from your notes. Write notes.md.", ["/app/notes.md"]),
                       ("Do not overwrite original.xlsx; save the copy as fixed.xlsx.", ["/app/fixed.xlsx"]),
                       ("We would like you to prepare pricing.xlsx.", ["/app/pricing.xlsx"]), ("Do not forget to save memo.docx.", ["/app/memo.docx"]),
                       ("Not later than Friday, submit bid.xlsx.", ["/app/bid.xlsx"]), ("The client expects e.xlsx.", ["/app/e.xlsx"]),
                       ("There is no need for a separate summary.docx.", []), ("A summary.docx is not required.", []),
                       ("The reviewer's comments go back to you next week as comments.xlsx.", []),
                       ("Deliverables: a memo (memo.docx), at most 2 pages; and a workbook (calc.xlsx).", ["/app/memo.docx", "/app/calc.xlsx"]),
                       ("## Deliverables\n\n1. **Memo** (`memo.docx`), based on `loads.xlsx`\n", ["/app/memo.docx"])):
      with self.subTest(text):
        self.assertEqual([p for p, _ in evidence.deliverables(text, "/app")], want)

  def test_a_file_that_may_not_be_wanted_is_only_asked_about(self):
    for text, status in (("Save /app/memo.md and /app/loads.csv.", "confirmed"), ("When you are done, save /app/memo.md and /app/loads.csv.", "confirmed"),
                         ("Write /app/memo.md. If the loads change, also save /app/loads.csv.", "uncertain"),
                         ("Write /app/memo.md. Do not save /app/loads.csv again.", "uncertain"),
                         ("Write /app/memo.md. The supplier must submit /app/loads.csv before the award.", "uncertain")):
      with self.subTest(text):
        [lost] = Evidence(text, "/app").check({MEMO: "The work is done.\n"}, {"/app/loads.csv": ["missing"]}, "", {MEMO: "1"})
        self.assertEqual((lost.file, lost.kind, lost.status), ("/app/loads.csv", "file", status))

  def test_a_file_that_takes_what_was_found(self):
    for text, want in (("The sheet has errors; report them in a.md.", ["/app/a.md"]), ("Record your assumptions in a separate `a.md`.", ["/app/a.md"]),
                       ("Check the loads and document the results in a.md.", ["/app/a.md"]), ("Read x.csv, then list them in a.md.", ["/app/a.md"]),
                       ("Do not record them in a.md.", []), ("Summarise the data in a.csv.", []), ("List the errors in a.csv.", []),
                       ("Explain it as shown in a.pdf.", []), ("Open the report the client sent in a.pdf.", [])):
      with self.subTest(text):
        self.assertEqual([p for p, _ in evidence.deliverables(text, "/app")], want)

  def test_a_part_belongs_to_the_file_named_with_it(self):
    text = "Write r.csv and memo.docx. The register must have the columns `tag` and `rating`. Add a sheet `Loads` to b.xlsx. Write c.xlsx."
    self.assertEqual([(r.what, r.file) for r in evidence.requirements(text, "/app") if r.kind == "part"],
                     [("column tag", "r.csv"), ("column rating", "r.csv"), ("sheet Loads", "b.xlsx")])

  def test_columns_between_one_pair_of_marks(self):
    text = "Deliver r.csv with the columns `id, clause, items_bound`. Write c.xlsx with the sheets `Loads, live` and `Checks`."
    self.assertEqual([(r.what, r.file) for r in evidence.requirements(text, "/app") if r.kind == "part"],
                     [("column id", "r.csv"), ("column clause", "r.csv"), ("column items_bound", "r.csv"), ("sheet Loads, live", "c.xlsx"), ("sheet Checks", "c.xlsx")])

  def test_an_item_in_bold_is_a_sheet_only_as_a_heading(self):
    text = ("## Deliverable\n\nWrite c.xlsx. It must have these sheets:\n\n* **Loads**: `zone`, `area`\n* **`Checks`**: one row for each check\n\nWhat two of the"
            " names mean, for everybody who reads the book:\n\n* **`Demand_kW`** is the largest demand of the pumps.\n* **`Loads` gives what was found** in the field\n")
    self.assertEqual([r.what for r in evidence.requirements(text, "/app") if r.kind == "part"], ["sheet Loads", "column zone", "column area", "sheet Checks"])

  def test_what_a_word_file_is_made_of_is_no_file_to_deliver(self):
    text = "Deliver pack.zip, which contains memo.docx. Without Word, write `[Content_Types].xml`, `_rels/.rels` and `word/document.xml` and zip them to a .docx."
    self.assertEqual([r.file for r in evidence.requirements(text, "/app") if r.kind == "member"], ["memo.docx"])

  def test_a_fixed_form_of_the_answer(self):
    for texts, want in ((FORMS, True), (FREE, False)):
      for text in texts:
        with self.subTest(text):
          self.assertEqual(Evidence(text, "/app").fixed_format, want)

  def test_a_part_with_a_limit_is_not_measured(self):
    text, task = "word " * 400, "Write memo.md. {} must be no more than 100 words."
    self.assertEqual(findings({MEMO: text}, task.format("The abstract")), [])
    self.assertEqual(findings({MEMO: text}, task.format("It")), [("length", "confirmed")])
    self.assertEqual(findings({MEMO: "word " * 110}, task.format("It")), [("length", "uncertain")], "counting words is not exact")

  def test_a_part_that_may_be_in_text_that_was_not_read(self):
    book, task = "## Sheet: Loads\nR1: A1=Zone | B1=Load\n", "Write b.xlsx with the sheets `Loads` and `Checks`."
    for more, status in (("", "confirmed"), ("[further cells not read]\n", "uncertain")):
      self.assertEqual(findings({"/app/b.xlsx": book + more}, task), [("part", status)])

  def test_a_part_that_another_file_has_is_only_asked_about(self):
    task = "Write a.csv and b.csv with the column `tag`."
    self.assertEqual(findings({"/app/a.csv": "tag,q\nP1,2\n", "/app/b.csv": "q\n2\n"}, task), [("part", "uncertain")])
    self.assertEqual(findings({"/app/a.csv": "id,q\nP1,2\n", "/app/b.csv": "q\n2\n"}, task), [("part", "confirmed")])

  def test_pages_that_the_text_marks(self):
    pages = "".join(f"--- page {i} ---\nPage {i} of the summary.\n" for i in (1, 2, 3))
    self.assertEqual(findings({"/app/s.pdf": pages}, "Write s.pdf of no more than 2 pages."), [("length", "confirmed")])
    self.assertEqual(findings({"/app/s.pdf": pages}, "Write s.pdf of no more than 3 pages."), [])


class ReadingTest(unittest.TestCase):

  def test_tags_are_no_editions(self):
    a = "Vessel service nitrogen receiver, design pressure 150 psig, shell material SA-516, corrosion allowance 0.125 in"
    b = "Vessel service instrument air receiver, design pressure 175 psig, head material SA-240, no corrosion allowance"
    for old, new, want in (("sheet_V-101", "sheet_V-102", []), ("reactor_R-1", "reactor_R-2", []), ("calc_r1", "calc_r2", [("old edition", "uncertain")]),
                           ("calc_issue_1", "calc_issue_2", [("old edition", "uncertain")]), ("calc_rev1", "calc_rev2", [("old edition", "confirmed")])):
      with self.subTest(old):
        sources = evidence.Sources()
        old, new = f"/app/in/{old}.txt", f"/app/in/{new}.txt"
        sources.list({old: "1", new: "1"})
        sources.saw(f"cat {old}", a)
        sources.read({old: a, new: b})
        self.assertEqual(findings({MEMO: "The vessel was reviewed.\n"}, sources=sources), want)

  def test_a_table_printed_row_by_row(self):
    """A script that finds the file by a pattern shows the cells, not the lines."""
    path, table = "/app/loads.csv", "id,dead,live\n" + "".join(f"{i},{100 + i},{250 + i}\n" for i in range(1, 10))
    frame = "  id  dead  live\n" + "".join(f"{i - 1}   {i}   {100 + i}   {250 + i}\n" for i in range(1, 10))
    memo = {MEMO: "The loads of loads.csv are fine.\n"}
    for shown, want in ((frame, "uncertain"), (frame[:60], "confirmed"), ("9 files", "confirmed")):
      with self.subTest(shown[:20]):
        sources = evidence.Sources()
        sources.list({path: "1"})
        sources.saw("python3 show_tables.py", shown)
        sources.read({path: table})
        self.assertEqual(findings(memo, sources=sources), [("unread", want)])
    sources = evidence.Sources()
    sources.list({path: "1"})
    sources.saw("python3 show_tables.py", "1 file: a b, 2 folders")
    sources.read({path: "a,b\n1,2\n"})
    self.assertEqual(findings(memo, sources=sources), [("unread", "confirmed")], "a few common words prove nothing")

  def test_the_line_that_names_a_file(self):
    self.assertEqual(evidence.cites("Loads and rules.\n  See loads.csv  for them.\nEnd.\n", "/app/loads.csv"), "See loads.csv for them.")

  def test_a_comparison_that_was_given_up_ends_itself(self):
    checks = Evidence(TASK, "/app")
    alone = checks._alone  # pylint: disable=protected-access

    def given_up(unit):
      checks.stop()
      return alone(unit)
    checks._alone = given_up  # pylint: disable=protected-access
    with self.assertRaises(TimeoutError):
      checks.check({MEMO: "a\n", TABLE: "b\n"}, {}, "", {})
    checks._alone = alone  # pylint: disable=protected-access
    self.assertEqual(checks.check({MEMO: "a\n", TABLE: "b\n"}, {}, "", {}), [])
    checks.sources.list({"/app/x.txt": "1"})
    checks.sources.words = None  # reading ends before it needs them
    self.assertRaises(TimeoutError, checks.sources.go_on, checks.sources.turn - 1)


if __name__ == "__main__":
  unittest.main()
