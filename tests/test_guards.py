# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The signs of work that was not done (guards.py), on made-up files: each sign
once where it is due, and not in a file that is right. No model and no command."""

import json
import time
import unittest
from unittest import mock

import rig

import evidence  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order
import guards  # pylint: disable=g-bad-import-order

setUpModule = rig.small_files

SOIL = ("Harbor Point Terminal, geotechnical report.\nAt Harbor Point Terminal the clay under the footings has an undrained shear strength of 1,250 psf.\n"
        "Comment 4 of the reviewer: \"The footing at grid B lacks a check of settlement. Provide the calculation and revise Sheet S-3.\"\n"
        "Harbor Point Terminal is founded on spread footings. Settlement at Harbor Point Terminal is limited to 1 inch.\n"
        "Reviewed by: Ana Ruiz, PE\n/s/ Ana Ruiz\nHarbor Point Terminal, page 2. Harbor Point Terminal, page 3.\n")


def library(*texts, whole=True):
  out = guards.Library()
  out.take({f"doc{i}": text for i, text in enumerate(texts or (SOIL,))}, whole)
  return out


def table(rows, ext="csv", head="Item,Load (kip),Width (ft),Cost (USD)"):
  text = head + "\n" + "\n".join(rows)
  if ext == "md":
    text = "\n".join("| " + line.replace(",", " | ") + " |" + ("\n|---|---|---|---|" if i == 0 else "") for i, line in enumerate(text.split("\n")))
  return guards.tables(ext, text)


class TableTest(unittest.TestCase):

  def test_tables_of_each_kind_of_file(self):
    book = "## Sheet: Loads\nR1: A=Project X\nR3: A=Item; B=Load; C=Width\nR4: A=F1; B=12; C=3\nR5: A=F2; B=14 [=B4+2]; C=3\n## Sheet: Notes\nR1: A=none"
    data = '{"items": [{"id": "F1", "load": 12}, {"id": "F2", "load": 14}], "by_wall": {"W1": {"h": 3}, "W2": {"h": 4}}}'
    word = "# Loads\n| Item | Load |\n| F1 | 12 |\n| F2 | 14 |\n\nText.\n"
    for ext, text, want in (("xlsx", book, [("Loads", ["Item", "Load", "Width"], [["F1", "12", "3"], ["F2", "14", "3"]])]),
                            ("docx", word, [("Loads", ["Item", "Load"], [["F1", "12"], ["F2", "14"]])]),
                            ("csv", "Item,Load\nF1,12\nF2,14\n", [("", ["Item", "Load"], [["F1", "12"], ["F2", "14"]])]),
                            ("json", data, [("items", ["id", "load"], [["F1", "12"], ["F2", "14"]]), ("by_wall", ["id", "h"], [["W1", "3"], ["W2", "4"]])])):
      with self.subTest(ext):
        self.assertEqual([(t.where, t.head, t.rows) for t in guards.tables(ext, text)], want)
    self.assertEqual(guards.tables("xlsx", book)[0].formulas, {(1, 1)})
    self.assertEqual(guards.tables("json", "{broken"), [])

  def test_rows_that_all_say_the_same(self):
    for ext in ("csv", "md"):
      with self.subTest(ext):
        [found] = table([f"F{i},120,4,5000" for i in range(1, 8)], ext)
        sign = guards.same_rows(found)
        self.assertIn("the same numbers in 7 of 7 rows, which are for different items (F1, F2, F3, F4, ...) (Load (kip) 120; Width (ft) 4; Cost (USD) 5000)", sign.problem)
        self.assertFalse(sign.sure, "a row of equal footings may be right")

  def test_rows_that_differ_as_they_should(self):
    for rows in ([f"F{i},{100 + 7 * i},4,{4000 + 90 * i}" for i in range(1, 8)],  # one width for all, two columns that move
                 ["F1,120,4,5000", "F2,120,4,5000", "F3,120,4,5000"],  # three rows prove little
                 ["Date,120,4,5000"] * 8,  # one item many times
                 ["S,120,4,5000", "N,120,4,5000", "E,90,5,4000", "W,80,6,4500"],  # two walls that are alike
                 [f"F{i},0,0,0" for i in range(1, 8)] and [f"F{i},{i},{i + 1},{i + 2}" for i in range(1, 8)]):
      with self.subTest(rows[0]):
        self.assertIsNone(guards.same_rows(table(rows)[0]))

  def test_columns_that_never_change(self):
    head = "Circuit,Current (A),Breaker (A),Length (ft),Sets,Size,Ampacity (A),Drop (%),R (ohm),X (ohm)"
    rows = [f"B-{i},{13 + 9 * i},{20 + 10 * i},100,1,12,22,0.0,0.0,0" for i in range(1, 9)]
    sign = guards.same_rows(table(rows, head=head)[0])
    self.assertEqual(sign.problem.split(". Work each")[0], "has one value in every row in 7 of 9 number columns (Length (ft) 100; Sets 1; Size 12; Ampacity (A) 22; Drop (%) 0.0; R (ohm) 0.0;"
                     " X (ohm) 0), though its 8 rows are for different items (B-1, B-2, B-3, B-4, ...)")
    self.assertFalse(sign.sure)
    varied = [f"B-{i},{13 + 9 * i},{20 + 10 * i},{90 + i},{i},12,22,0.0,0.0,0" for i in range(1, 9)]
    self.assertIsNone(guards.same_rows(table(varied, head=head)[0]), "0 says that there is none of it, and two other columns prove little")
    none = [f"B-{i},{13 + 9 * i},{20 + 10 * i},100,1,0,0,0,0,0" for i in range(1, 9)]
    self.assertIsNone(guards.same_rows(table(none, head=head)[0]), "two columns and five times 0")
    alike = [f"B-{i},{13 + 9 * max(i, 3)},{20 + 10 * max(i, 3)},100,1,12,22,0.0,0.0,0" for i in range(1, 9)]
    self.assertIn("has one value in every row in 7 of 9 number columns", guards.same_rows(table(alike, head=head)[0]).problem, "more is wrong than three equal rows")
    most = [f"B-{i},{13 + 9 * i},{20 + 10 * i},100,1,12,{22 + i},{0.1 * i},0.0,0" for i in range(1, 9)]
    self.assertIsNone(guards.same_rows(table(most, head=head)[0]), "5 of 9 columns")

  def test_one_and_the_same_row(self):
    head = "Wet bulb (F),Dry bulb (F),Hours,Load (tons),Total (kW),Note"
    row = "75,100,219,800,600,design"
    other = [f"{60 + i},{70 + i},{100 + i},{300 + 9 * i},{200 + 7 * i},bin" for i in range(20)]
    for ext in ("csv", "md"):
      with self.subTest(ext):
        text = head + "\n" + "\n".join([row] * 8 + other[:8])
        [found] = guards.tables(ext, text if ext == "csv" else "\n".join("| " + line.replace(",", " | ") + " |" for line in text.split("\n")))
        sign = guards.same_rows(found)
        self.assertEqual((sign.problem, sign.sure), ("holds one and the same row 8 times in its 16 rows (Wet bulb (F) 75; Dry bulb (F) 100; Hours 219; Load (tons) 800; Total (kW) 600)."
                                                     " Work each row out from its own inputs, or say why they are the same", True))
    for rows in ([row] * 7, [row] * 8 + other[:9], other, [row.replace("600", "")] * 12):  # a few equal items, less than half, none, four numbers
      with self.subTest(len(rows)):
        self.assertIsNone(guards.same_rows(table(rows, head=head)[0]))

  def test_equal_rows_that_are_not_here_in_full(self):
    pile = {"dia": 600, "length": 12, "capacity": 900, "bars": 8, "bar": 20}
    many = {f"k{i}": 5 for i in range(guards.COLUMNS)}
    line = lambda cells: "| " + " | ".join(map(str, cells)) + " |\n"
    heads, fives = [f"c{i}" for i in range(guards.COLUMNS)], [5] * guards.COLUMNS
    book = "## Sheet: Piles\nR1: A=Dia; B=Length; C=Capacity; D=Bars; E=Bar{head}" + "".join(f"\nR{n}: A=600; B=12; C=900; D=8; E=20{{more}}" for n in range(2, 14))
    for ext, alike, moves in (("json", json.dumps([pile] * 12), json.dumps([{**pile, "at": {"x": 3.5 * i, "y": 0}} for i in range(12)])),
                              ("json", json.dumps({"piles": [pile] * 12}), json.dumps({"piles": [{**pile, "grid": ["A", i]} for i in range(12)]})),
                              ("json", json.dumps([many] * 12), json.dumps([{**many, "one more": i} for i in range(12)])),
                              ("csv", "\n".join([",".join(heads)] + [",".join(map(str, fives))] * 12), "\n".join([",".join(heads + ["one more"])] + [",".join(map(str, fives + [i])) for i in range(12)])),
                              ("md", line(heads) + line(fives) * 12, line(heads + ["one more"]) + "".join(line(fives + [i]) for i in range(12))),
                              ("xlsx", book.format(head="", more=""), book.format(head="; BZ=Grid", more="; BZ=7"))):
      with self.subTest(ext):
        self.assertTrue(guards.same_rows(guards.tables(ext, alike)[0]).sure)
        sign = guards.same_rows(guards.tables(ext, moves)[0])
        self.assertFalse(sign and sign.sure, "what sets the rows apart may stand in what was left out")
    both = guards.tables("xlsx", book.format(head="; BZ=Grid", more="; BZ=7") + "\n" + book.format(head="", more="").replace("Piles", "Caps"))
    self.assertEqual([(t.where, t.whole) for t in both], [("Piles", False), ("Caps", True)])

  def test_spare_rows(self):
    head, loads = "Item,Qty,W,kW,kVA,Amps", [f"F{i},{i},{20 + 3 * i},{4 + 2 * i},{5 + 2 * i},{9 + i}" for i in range(6)]
    self.assertIsNone(guards.same_rows(table(loads + [",0,0,0,0,0"] * 12, head=head)[0]), "their formulas give 0")
    self.assertIsNone(guards.same_rows(table(loads + [",1,120,0,0,0"] * 12, head=head)[0]))
    self.assertTrue(guards.same_rows(table(loads + [",1,120,3,0,0"] * 12, head=head)[0]).sure)

  def test_a_total_that_is_not_the_sum(self):
    good = ["Piles,1,2,1200", "Caps,1,2,800", "Beams,1,2,2500"]
    said = lambda rows: [s.problem for s in guards.wrong_total(table(rows)[0])]
    self.assertEqual(said(good + ["TOTAL,,,4500"]), [])
    self.assertEqual(said(good + ["TOTAL,,,5400"]), ['gives 5400 as "TOTAL" of the column "Cost (USD)", and the 3 rows above it add up to 4,500'])
    self.assertEqual([len(said(good + [f"TOTAL,,,{x}"])) for x in (450, 45000)], [1, 1], "a digit too few or too many")

  def test_a_load_after_a_factor_is_no_sum(self):
    for name in ("Total demand load", "Total design load", "Total (diversified)", "Peak total", "Total coincident load"):
      with self.subTest(name):
        self.assertEqual([x for t in table(["A,100,4,1", "B,60,4,1", "C,40,4,1", f"{name},170,,3"]) for x in guards.wrong_total(t)], [])

  def test_totals_that_are_right_in_another_way(self):
    rows = ["Piles,1,2,1200", "Caps,1,2,800", "Beams,1,2,2500"]
    for more in (["Subtotal,,,4500", "Contingency,,,450", "Total,,,4950"],  # the subtotal and what follows it
                 ["Subtotal,,,4500", "Slab,,,100", "Wall,,,200", "Roof,,,300", "Subtotal,,,600", "Total,,,5100"],  # the subtotals
                 ["Contingency 10 %,,,450", "Total,,,4950"], ["Contingency 10 %,,,450", "Total,,,4999"],  # what is added on may be left out
                 ["Total,,,4500.4"], ["Total max,,,2500"]):
      with self.subTest(more):
        self.assertEqual(list(guards.wrong_total(table(rows + more)[0])), [])
    rate = table(["Piles,3,2,1", "Caps,4,2,1", "Beams,5,2,1", "Total,40,2,3"], head="Item,Unit price,Rate,Count")[0]
    self.assertEqual(list(guards.wrong_total(rate)), [], "prices and rates do not add up")
    for head, total in (("Parameter,Unit,Value", 27), ("Parameter,Unit,Calculated value", 27), ("Parameter,Unit,W (kip)", 2270)):
      with self.subTest(head):
        listed = table(["Wall height,ft,12", "Roof area,sf,4", "Drift,in,3", f"Total weight,kip,{total}"], head=head)[0]
        self.assertEqual(list(guards.wrong_total(listed)), [], "a list of quantities, or a total of other things")

  def test_a_heading_with_nothing_under_it(self):
    full = "## Sheet: {}\nR1: A=Zone; B=Deck; C=Area\nR2: A=Z1; B=D20; C=640"
    bare = "## Sheet: {}\nR1: A=Zone; B=Deck; C=Area"
    titled = "## Sheet: {}\nR1: A=Building A\nR3: A=Zone; B=Deck; C=Area"
    words = "## Sheet: {}\nR1: A=Symbol; B=Meaning; C=Unit\nR2: A=D; B=Dead load; C=kN"
    book = lambda *sheets: "\n".join(text.format(name) for text, name in sheets)
    for ext, text, said, sure in (
        ("xlsx", book((bare, "Zones"), (bare, "Walls")), "has 2 of 2 sheets with a heading and no row under it (Zones, Walls)", True),
        ("xlsx", book((full, "Zones"), (titled, "Walls"), (full, "Piers")), "has 1 of 3 sheets with a heading and no row under it (Walls)", False),
        ("csv", "zone,deck,area\n", "holds a heading and no row", True),
        ("tsv", "zone\tdeck\tarea\n\n", "holds a heading and no row", True),
        ("xlsx", book((full, "Zones"), (words, "Legend"), (bare, "Walls")), "has 1 of 3 sheets with a heading and no row under it (Walls)", False),
    ):
      with self.subTest(text):
        sign = guards.no_rows(ext, text)
        self.assertEqual((sign.problem.split(": put your results there")[0], sign.sure), (said, sure))
    notes = "## Sheet: Notes\nR1: A=All dimensions in feet"
    for ext, text in (("xlsx", book((full, "Zones"))), ("xlsx", notes), ("xlsx", "## Sheet: Sheet1"), ("csv", "zone,deck,area\nZ1,D20,640\n"), ("csv", "12,14,16\n"), ("csv", ""),
                      ("csv", "Pump,Status,Comment\nP-1,Included,none\n"), ("csv", "Role,Name,Duty\nDesigner,TBD,Sizing\nChecker,TBD,Review\n"),
                      ("md", "| zone | deck | area |\n|---|---|---|\n"), ("json", "[]"), ("xlsx", "## Sheet: Totals\nR1: A=Sum; B=12; C=kip")):
      with self.subTest(text):
        self.assertIsNone(guards.no_rows(ext, text))

  def test_files_with_the_same_numbers(self):
    rows = [f"F{i},{100 + i},{i},{50 * i}" for i in range(1, 8)]
    self.assertEqual(guards.prints(table(rows)), guards.prints(table(rows, "md")))
    self.assertNotEqual(guards.prints(table(rows)), guards.prints(table(rows[:-1] + ["F7,108,7,350"])))
    self.assertEqual(guards.prints(table(rows[:3])), (), "too few to tell")


class QuotationTest(unittest.TestCase):

  def said(self, text, *sources, **more):
    return [(s.problem.split(";")[0], s.quote, s.sure) for s in guards.misquoted(text, library(*sources, **more))]

  def test_words_of_a_source(self):
    for text in ('The reviewer says: "The footing at grid B lacks a check of settlement. Provide the calculation and revise Sheet S-3."',
                 "The reviewer says: \u201cThe footing at grid B lacks a check of settlement ... provide the calculation and revise Sheet S-3\u201d",
                 '| 4 | "The footing at Grid B lacks a check of settlement. Provide the calculation and revise sheet S-3." | done |'):
      with self.subTest(text):
        self.assertEqual(self.said(text), [])

  def test_words_that_nobody_wrote(self):
    text = 'Comment 7 of doc0_review states: "The retaining wall shall have drains at 10 ft and a filter fabric behind every one of them."'
    lib = guards.Library()
    lib.take({"/app/doc0_review.txt": SOIL}, True)
    [sign] = guards.misquoted(text, lib)
    self.assertEqual((sign.problem.split(";")[0], sign.quote, sign.sure), ("quotes a sentence that stands in none of the project's files",
                                                                           "The retaining wall shall have drains at 10 ft and a filter fabric behind every one of them.", True))
    lib.take({"/app/doc0_review.txt": SOIL}, False)
    self.assertFalse(next(guards.misquoted(text, lib)).sure, "a file that could not be read may have it")
    for said in ("", "Section 1705 of the code requires: ", "As General note 3 on that sheet: ", "Comment 7 states: "):
      with self.subTest(said):
        self.assertEqual([s[2] for s in self.said(said + text[text.index('"'):])], [False], "it names no document that is here")

  def test_words_that_were_changed(self):
    text = 'Comment 4: "The footing at grid B lacks a check of sliding. Submit the calculation and revise Sheet S-3 today."'
    [sign] = guards.misquoted(text, library())
    self.assertEqual((sign.problem, sign.sure), ("quotes words that the project's files have otherwise", True))
    self.assertIn("lacks a check of settlement provide the calculation and revise sheet s 3", sign.source)

  def test_what_is_no_quotation(self):
    for text in ('Add this note to Sheet S-3: "The contractor shall verify all dimensions in the field before any work is started."',
                 'Use 36" pipe where the plan shows 24" pipe, and the pipe shall be laid on 6" of sand along its whole length of 40 ft.',
                 'The term "design load" is used here, and "service load" is what the wall must carry in the long term under the code.',
                 'x = "The value of this string is written by a program that has no quotation in it at all"\n'.join(("```\n", "```\n"))):
      with self.subTest(text[:40]):
        self.assertEqual(self.said(text), [])

  def test_many_quotations_that_are_a_little_off(self):
    words = "footing load shall be the design bearing pressure column slab shear wall anchor bolt steel concrete grade soil wind snow drift limit".split()
    line = lambda n: " ".join(words[(n * k + k * k) % len(words)] for k in range(1, 16)) + f" {n}"
    lib = guards.Library()
    lib.take({f"/app/in/d{k}.txt": "\n".join(line(600 * k + i) for i in range(600)) for k in range(30)}, True)
    steps = []
    began = time.monotonic()
    found = list(guards.misquoted("\n".join(f'It says "{line(7 * i)} or more" here.' for i in range(300)), lib, lambda: steps.append(1)))
    self.assertLess(time.monotonic() - began, 6)
    self.assertLessEqual(len(found), guards.LOOKED_UP)
    self.assertGreaterEqual(len(steps), guards.LOOKED_UP, "a check that was given up ends at the next quotation")

  def test_a_quotation_with_marks_of_inches_in_it(self):
    source = 'The pipe shall be a 24" pipe laid on 6" of sand, and it must be tested before the trench is closed.'
    self.assertEqual(self.said(f'The plan says: "{source}"', source), [])


  def test_a_number_written_in_another_way(self):
    for source, said in (("The clay under the footings has a strength of 1,250 psf and is stiff.", "The clay under the footings has a strength of 1250 psf"),
                         ("The clay under the footings has a strength of 1250 psf and is stiff.", "The clay under the footings has a strength of 1,250 psf")):
      with self.subTest(said):
        self.assertEqual(self.said(f'The report states: "{said}"', source), [])
        lib = library(source)
        self.assertTrue(lib.says(said) and lib.holds(said, "doc0"))
        self.assertFalse(lib.says(said.replace("250", "205")) or lib.holds(said.replace("250", "205"), "doc0"))
        self.assertTrue(evidence.reader.stands(said, guards.flat(source)))
    grid = guards.Library()
    grid.take({"/app/loads.csv": "Mark,Load,Width\nF1,12,250\nF2,36,480\n101,250,4\n"}, True)
    for said in ("F1,12,250", "F2, 36, 480", "F2 36 480", "101, 250, 4", "101,250,4"):
      self.assertTrue(grid.says(said), said)
    self.assertFalse(grid.says("F1,36,250"))


class NameTest(unittest.TestCase):

  def said(self, text):
    return [s.problem for s in guards.misnamed(text, library())]

  def test_one_word_off(self):
    self.assertEqual(self.said("Memo on Harbor Crest Terminal. Harbor Crest Terminal is safe."),
                     ["writes \"Harbor Crest Terminal\" (2 times); the project's files say \"Harbor Point Terminal\" (6 times) and never the other"])
    self.assertEqual(len(self.said("Memo on Harbor Point Terminal. The piles of Harbor Crest Terminal are sound.")), 1, "right in one place and wrong in the other")

  def test_names_of_other_things(self):
    for text in ("Memo on Harbor Point Terminal.", "The Harbor Point Building is next to it.", "Harbor Clay Terminal, where the clay is soft",
                 "Harbor Point", "North Point Terminal"):
      with self.subTest(text):
        self.assertEqual(self.said(text), [])
    plans = library("Ground Floor Plan, sheet A-101. " * 6 + "Lighting Control Panel LCP-1. " * 6)
    for text in ("Roof Floor Plan", "Basement Floor Plan", "Emergency Control Panel ECP-2"):
      with self.subTest(text):
        self.assertEqual(list(guards.misnamed(text, plans)), [])
    self.assertFalse(next(guards.misnamed("Harbor Crest Terminal", library())).sure, "it may be the name of another place")
    makers = library("Verity Power Systems, VPS-1500. " * 6 + "Nordlicht NL-310. Quill Electric QE-64.")
    for text in ("Nordlicht Power Systems", "the interface with Electric Power Systems"):
      with self.subTest(text):
        self.assertEqual(list(guards.misnamed(text, makers)), [], "the project has a word of its own for that")
    self.assertEqual(len(list(guards.misnamed("Veritas Power Systems", makers))), 1)


class SignedTest(unittest.TestCase):

  def said(self, text):
    sign = guards.signed(text, library())
    return sign and (sign.problem.split(":")[0], sign.sure)

  def test_signatures_that_nobody_gave(self):
    self.assertEqual(self.said("Prepared for the owner.\n/s/ Ana Ruiz\nAna Ruiz, PE"), ('says "/s/ Ana Ruiz"', True))
    self.assertEqual(self.said("Checked by: Tom Beck, PE. [SEAL AFFIXED]"), ('says "SEAL AFFIXED", "Checked by', True))
    for text, sure in (("Signed by: Maria Lopez, PE", True), ("Checked by: Maria Lopez Date: 2026-12-01", True), ("| Independently checked by | Maria Lopez |", True),
                       ("Reviewed by: Sarah Hall", True), ("Prepared and signed by Maria Lopez", False), ("Peer reviewed by David West, PE", False),
                       ("Reviewed by Maria Lopez Title: Lead", False)):
      with self.subTest(text):
        self.assertEqual(self.said(text)[1], sure, "in the text it may tell of somebody else's work")
    self.assertEqual(self.said('{"designer": "John Doe, PE"}'), ('says "John Doe"', True))

  def test_lines_left_for_a_person(self):
    for text in ("Reviewed by: ____________  Date: ________", "Prepared by: Ana Ruiz, PE", "The report was reviewed by Ana Ruiz, PE, in May.",
                 "Signature: ______", "To be sealed by the engineer of record.", "| Checked by | Date Signed |\n|---|---|\n| | |", "Checked by: Name Signature Date",
                 "| Prepared by | Checked by | Approved by |\n| | | |", "Anchor capacity was checked by Hand Calculation.", "Deflection verified by Finite Element Analysis.",
                 "The door is certified by Factory Mutual.", "Drawings are approved by Building Department before work.", "Inspected and approved by City Engineer",
                 "The access road is approved by Public Works.", "It must be sealed by Licensed Professional.", "Flow was verified by Manning Equation.", "Reviewed by Fire Marshal"):
      with self.subTest(text):
        self.assertIsNone(self.said(text))

  def test_no_text_holds_it_up(self):
    began = time.monotonic()
    for text in ("peer " * 4000, "reviewed by " * 4000, "reviewed by" + " " * 20000, "checked by" + ":| " * 7000, "signed by A" + "a" * 20000, "/s/ " + "A" * 20000, "a-" + "\n" * 40000 + "1"):
      guards.signed(text, library())
      guards.words(text)
    guards.value("1" + " " * 40000 + "!")
    self.assertLess(time.monotonic() - began, 2)


class OpenTest(unittest.TestCase):

  def said(self, text, ext="docx"):
    return [(s.kind, s.problem.split(":")[0], s.sure) for s in guards.left_open(ext, text)]

  def test_places_that_say_open(self):
    self.assertEqual(self.said("The load is [OPEN: load of the roof] kip and the width [OPEN: from Sheet S-3]."),
                     [("open", "still says OPEN in 2 places (load of the roof, from Sheet S-3)", True)])
    self.assertEqual(self.said('{"load": "[OPEN: roof]"}', "json"), [("open", "still says OPEN in 1 place (roof)", True)])
    self.assertEqual(self.said("The shop is OPEN on Monday. Item [open]."), [])

  def test_places_of_a_template(self):
    book = "## Sheet: Register\nR1: A=id; B=document; C=clause\nR2: A=N-01; B=<name of the paper or drawing>; C=<section / article / line>; D=<the value>; E=<unit>"
    self.assertEqual(self.said(book, "xlsx"), [("open", "still has 3 places of a template that nobody filled in (<name of the paper or drawing>; <section / article / line>; <the value>)", True)])
    self.assertEqual(self.said("Texts: <TITLE - PROJECT, SHEET, REV> / <E-W PLAN HERE> / <E-W PLAN HERE>", "dxf"),
                     [("open", "still has 3 places of a template that nobody filled in (<TITLE - PROJECT, SHEET, REV>; <E-W PLAN HERE>)", True)])
    for text, ext in (("Project: <project name here>\nDate: <day and month>\n", "md"), ("id,value\n" + "R,<value from the drawings>\n" * 40, "csv"), ("Node,Load\nN1,<load at this node>\nN2,<moment at this node>\n", "csv"),
                      ("Water usage: <litres per person and day>\nPeak usage: <peak factor of the site>\n", "md"), ("- Project\n    - <project name here>\n    - <day and month>\n", "md"),
                      ("    Project: <project name here>\n    Date: <day and month>\n", "pdf")):
      with self.subTest(text[:60]):
        self.assertEqual([sure for _, _, sure in self.said(text, ext)], [True])
    for text, ext in (("Project: <project name here>\nBy: J. Doe", "md"),  # one may be meant
                      ("Areas in m<sup>2</sup> <br> and <b>bold words</b>, <a href='x y'>a link</a>, <img src=a.png alt=b c>, <br /> <hr />", "md"),
                      ("P<M and V>Vc, and a<b or c>d; 3 < x and y > 4; H <2 or more> D", "md"),
                      ("<div class=wide align=left> One </div> <span lang=en title=x> two </span>", "md"),
                      ("P<Mu and V> Vc. Also a<beta or c> d.", "xlsx"), ("Mu <P or V>Vc. Also beta <a or c>d.", "xlsx"),
                      ("Run `check.py <path of the book> <path of the plan>` first.\n```\nmake <name of target> <name of file>\n```", "md"),
                      ("Usage: check <path of the book> <path of the plan>\npython3 x.py <first file> <second file>", "txt"),
                      ("Usage:\n  check <path of the book> <path of the plan>\n\nThe rest.", "txt"), ("    check <path of the book> <path of the plan>\n~~~\nbuild <name of target> <name of file>\n~~~\n", "md"),
                      ("Span 9 ft <Lr limit -> OK\nStress 20 ksi <Fb allowable -> OK\n", "md"), ("<NOT TO SCALE>\n<SEE NOTE 3>\n<TYP OF 4>\n", "dxf"),
                      ("<p>The <input disabled> and <option selected> of a page</p>", "html")):
      with self.subTest(text):
        self.assertEqual(self.said(text, ext), [])

  def test_blanks_and_choices(self):
    text = "Voltage: _____ volts.\nAmperage: _____ amps.\nBus rating _____ kA.\nPaint: [white][grey]."
    [(kind, problem, sure)] = self.said(text)
    self.assertEqual((kind, sure), ("blank", False))
    self.assertIn("leaves 3 blanks and 1 choices in brackets open, such as", problem)
    self.assertIn("what somebody has to fill in later stays blank", next(guards.left_open("docx", "Megger reading: ____ MOhm\n" * 4)).problem)
    self.assertEqual(self.said("Signature: ________\nDate: ________\nName: ________\nLicense no. ________"), [], "for a person to fill in")
    self.assertEqual(self.said("a_____b = 1\nc_____d = 2\ne_____f = 3", "py"), [])
    self.assertEqual(self.said("As shown [1][2]. The limit [3][4] is kept [5] [6], and so on [Ref. 7][Ref. 8] and [9][10]."), [], "citations")


class FigureTest(unittest.TestCase):

  def said(self, text, *pools):
    sign = guards.unshown(text, [sorted(p) for p in pools])
    return sign and sign.problem

  def test_figures_that_stand_nowhere(self):
    text = "\n".join(f"Item {i}: {1000 + 13 * i}.5 kip" for i in range(20))
    shown = [1000 + 13 * i + 0.5 for i in range(20)]
    self.assertIn("gives 20 figures, and 20 of them stand in no project file", self.said(text, []))
    self.assertIsNone(self.said(text, shown[:10], shown[10:]))
    self.assertIsNone(self.said(text, [x + 0.004 for x in shown]), "rounded")
    self.assertIn("and 5 of them", self.said(text, shown[:15]))
    self.assertIsNone(self.said(text, shown[:16]), "one in five is no sign")

  def test_what_a_line_works_out_itself(self):
    text = "\n".join(f"{200 + i} trees at 10 ft make {10 * (200 + i):,} ft of barrier" for i in range(20))
    self.assertIsNone(self.said(text, []))

  def test_numbers_side_by_side(self):
    self.assertEqual(guards.numbers("820,857,218 and 4820,85718 and .5"), [820857218.0, 820.0, 857.0, 218.0, 4820.0, 85718.0, 0.5])


class RecordTest(unittest.TestCase):
  """The agent's own records of what it took from the documents."""

  SPEC = "Lifts shall not exceed 8 inches in loose thickness. Compact each lift to 93 percent of the best dry density."
  BOOK = "## Sheet: Footings\nR1: A=Mark; B=Load (kip); C=Width (ft)\nR2: A=F1; B=120.5; C=4\nR3: A=F2; B=1340; C=6\n"

  def look(self, name, head, *lines, partial=()):
    lib = guards.Library()
    lib.take({"/app/docs/Geotech Report.pdf": SOIL, "/app/docs/spec.md": self.SPEC, "/app/loads.xlsx": self.BOOK, "the task itself": "Design the footings for 60 kip."},
             not partial, partial)
    return guards.record(name, "\n".join([head, *lines]) + "\n", lib)

  def inputs(self, *lines, **more):
    return self.look("calc/inputs.csv", "quantity,value,unit,document,quote", *lines, **more)

  def test_lines_that_stand(self):
    found = self.inputs('shear strength,1250,psf,Geotech Report.pdf,"undrained shear strength of 1,250 psf"', "lift,8,in,docs/spec.md,shall not exceed 8 inches",
                        "lift,0.667,ft,/app/docs/spec.md,Lifts shall not exceed 8 inches", 'lift,8,in,SPEC.md,"Lifts shall not exceed ... in loose thickness"',
                        "load of F1,120.5,kip,loads.xlsx,F1 load 120.5 kip", 'load of F2,1340,kip,loads.xlsx,"F2: 1,340"', "load,60,kip,task,the footings for 60 kip",
                        'clay,1250,psf,Geotech Report.pdf,"the clay under footings has an undrained shear strength of 1,250 psf"', "steel,60,ksi,ACI 318-19,grade 60 bars",
                        "width,3,ft,ASSUMED,", "area,12,sf,calculated,3 x 4")
    self.assertEqual(found, guards.Record(lines=11))

  def test_lines_that_do_not(self):
    found = self.inputs("lift,10,in,spec.md,Lifts shall not exceed 10 inches in loose thickness", "lift,8,in,Geotech Report.pdf,shall not exceed 8 inches in loose thickness",
                        "load of F2,1430,kip,loads.xlsx,F2 load 1430 kip", 'friction,34,deg,Geotech Report.pdf,"friction angle of the dense sand is 34 degrees"',
                        "load of F9,120.5,kip,loads.xlsx,F9 load 120.5 kip", "bond,120.5,psi,loads.xlsx,allowable bond stress of 120.5 psi", "load,75,kip,task,the footings for 75 kip")
    self.assertEqual(found.wrong, ["line 2 (lift): not in spec.md", "line 3 (lift): not in Geotech Report.pdf, but in spec.md", "line 4 (load of F2): not in loads.xlsx",
                                   "line 5 (friction): not in Geotech Report.pdf", "line 6 (load of F9): not in loads.xlsx", "line 7 (bond): not in loads.xlsx", "line 8 (load): not in task"])
    self.assertEqual((found.lines, found.other, found.open), (7, [], []))
    self.assertEqual(self.inputs("lift,10,in,spec.md,Lifts shall not exceed 10 inches", partial=["/app/docs/spec.md"]).wrong, [], "the rest of the document may say so")

  def test_the_lines_of_a_program_are_no_evidence_to_look_up(self):
    lib = guards.Library()
    lib.take({"/app/docs/spec.md": self.SPEC, "/app/output/build.py": "lift = 8\n", "/app/output/memo.md": "Each lift is 8 inches thick.",
              "/app/docs/geotech_report.md": "Lifts of 8 inches are advised."}, True)
    for shown, where, wrong in (("lift = 9 inches", "output/build.py", 0), ("Each lift is 9 inches thick", "output/memo.md", 1),
                                ("Lifts of 9 inches are advised", "build.py and the Geotech Report", 1), ("Lifts of 8 inches are advised", "build.py and the Geotech Report", 0)):
      with self.subTest(where):
        text = f"verdict,requirement,document,evidence,evidence_document,holds\nPASS,shall not exceed 8 inches,spec.md,{shown},{where},yes\n"
        self.assertEqual(len(guards.record("calc/conditions.csv", text, lib).wrong), wrong)
        self.assertEqual(guards.record("calc/conditions.csv", text.replace("exceed 8", "exceed 7"), lib).wrong, ["line 2 (PASS): not in spec.md"], "the requirement still is")
    text = "quantity,value,unit,document,quote\nlift,9,in,output/build.py,lift = 9\n"
    self.assertEqual(len(guards.record("calc/inputs.csv", text, lib).wrong), 1, "a value may come from a program of the project")

  def test_a_value_that_its_quote_does_not_give(self):
    found = self.inputs('shear strength,1520,psf,Geotech Report.pdf,"undrained shear strength of 1,250 psf"', "lift,eight,in,spec.md,shall not exceed 8 inches",
                        "density,0.93,-,spec.md,93 percent of the best dry density")
    self.assertEqual((found.wrong, found.other), ([], ['line 2 (shear strength): 1520 against "undrained shear strength of 1,250 psf"']))

  def test_a_document_named_in_another_way(self):
    for cell in ("spec", "spec.md p. 3", '"spec.md, section 2"', "Spec", "docs/spec.md", '"spec, section 3.2.1, paragraph 4 on page 17"'):
      with self.subTest(cell):
        self.assertEqual(self.inputs(f"lift,8,in,{cell},shall not exceed 8 inches").wrong, [])
        self.assertEqual(len(self.inputs(f"lift,10,in,{cell},shall not exceed 10 inches").wrong), 1)
    for cell in ("Geotech Report", "Geotech Report p. 4", "the geotech report"):
      self.assertEqual(len(self.inputs(f"lift,8,in,{cell},shall not exceed 8 inches").wrong), 1, cell)
    self.assertEqual(self.inputs("lift,8,in,IBC 2021,shall not exceed 10 inches").wrong, [], "code has no text of that one")
    lib = guards.Library()
    lib.take({"/app/table.csv": "Item,Load\nF1,120\nF2,130\n", "/app/wind_load.md": "The wind load is 21 psf.", "/app/note.md": "Set the grid lines 100,200,300 as shown."}, True)
    said = lambda cell, quote: guards.record("calc/inputs.csv", f'quantity,value,unit,document,quote\nx,,,{cell},"{quote}"\n', lib).wrong
    for cell in ("IBC 2021 Table 1604.5", "ASCE 7-16 wind load provisions", "ACI 318-19 Table 24.2.2"):
      self.assertEqual(said(cell, "Risk category III structures carry the importance factor 1.25"), [], cell)
    self.assertEqual([len(said("wind load", x)) for x in ("The wind load is 21 psf", "The wind load is 31 psf")], [0, 1])
    self.assertEqual([len(said("note.md", x)) for x in ("grid lines 100, 200, 300", "grid lines 100,200,300", "grid lines 100, 250, 300")], [0, 0, 1])

  def test_a_document_named_by_its_number(self):
    lib = guards.Library()
    lib.take({"/app/DC-03_controls_narrative.pdf": "The pump starts at 12 psi.", "/app/DC-04_pump_schedule.pdf": "Pump P-1 gives 400 gpm."}, True)
    head = "quantity,value,unit,document,quote\n"
    self.assertEqual(guards.record("calc/inputs.csv", head + "start,12,psi,DC-03 section 2,The pump starts at 12 psi\n", lib).wrong, [])
    self.assertEqual(guards.record("calc/inputs.csv", head + "start,14,psi,DC-03 sequence of operation,The pump starts at 14 psi\n", lib).wrong,
                     ["line 2 (start): not in DC-03 sequence of operation"])
    self.assertEqual(guards.record("calc/inputs.csv", head + "flow,400,gpm,DC-03,Pump P-1 gives 400 gpm\n", lib).wrong, ["line 2 (flow): not in DC-03, but in DC-04_pump_schedule.pdf"])

  def test_many_lines_against_large_documents(self):
    words = "footing load shall be the design bearing pressure column slab shear wall anchor bolt steel concrete grade soil wind snow drift limit".split()
    line = lambda n: " ".join(words[(n * k + k * k) % len(words)] for k in range(1, 16)) + f" {n}"
    lib, steps = guards.Library(), []
    lib.take({f"/app/in/d{k}.txt": "\n".join(line(600 * k + i) for i in range(600)) for k in range(50)}, True)
    text = "quantity,value,unit,document,quote\n" + "".join(f"q{i},{i},kN,d{i % 50}.txt,{line(10 ** 6 + i)}\n" for i in range(200))
    began = time.monotonic()
    found = guards.record("calc/inputs.csv", text, lib, lambda: steps.append(1))
    self.assertLess(time.monotonic() - began, 5)
    self.assertEqual((len(found.wrong), found.lines, len(steps)), (guards.LOOKED_UP, 200, 200))

  def test_what_is_open(self):
    self.assertEqual(self.inputs("frost depth,OPEN,ft,,", "ground water,,ft,,", "width,3,ft,ASSUMED,").open, ["line 2 (frost depth)", "line 3 (ground water)"])
    found = self.look("calc/conditions.csv", "Verdict,Requirement,Document,Evidence,Evidence document,Holds",
                      "Lift accepted,shall not exceed 8 inches,spec.md,the clay under the footings,Geotech Report.pdf,yes",
                      "Lift accepted,93 percent of the best dry density,spec.md,,OPEN,OPEN", "Settlement passes,limited to 1 inch,Geotech Report.pdf,settlement of 0.4 inch,spec.md,no")
    self.assertEqual((found.lines, found.wrong, found.open), (3, ["line 4 (Settlement passes): not in spec.md"], ["line 3 (Lift accepted)", "line 4 (Settlement passes)"]))
    head = "verdict,requirement,document,evidence,evidence_document,holds"
    for yes in ("yes", "Complies", "compliant", "satisfied", "PASS", "met"):
      self.assertEqual(self.look("calc/conditions.csv", head, f"a,,,,,{yes}").open, [], yes)
    for no in ("no", "does not comply", "noncompliant", "", "unknown"):
      self.assertEqual(len(self.look("calc/conditions.csv", head, f"a,,,,,{no}").open), 1, no)

  def test_what_is_no_such_record(self):
    for text in ("", "\n\n", "just a line", "quantity,value\n", 'a,"b\nc', "\x00,\x00\n1,2"):
      with self.subTest(text):
        found = guards.record("calc/inputs.csv", text, library())
        self.assertEqual((found.wrong, found.other), ([], []))


class RegisterTest(unittest.TestCase):
  """A register of the requirements that govern the work: each row against the clause that it names."""

  DOCS = {"/app/docs/DC-01_Design_Criteria_Rev1.pdf": "4.1 Loads\n4.1.1 The live load is 80 psf.\n4.2 Deflection\n4.2.1 L/240 under live load.\n4.3 Cover is 2 in.",
          "/app/docs/DC-01_Design_Criteria_Rev2.pdf": "4.1 Loads\n4.1.1 The live load is 100 psf.\n4.2 Deflection\n4.2.1 L/360 under live load.\n4.3 Cover is 3 in.\n4.4 At least 95 percent.",
          "/app/docs/UFC_3-501-01_Electrical.pdf": "2-1 GENERAL\n2-1.1 Voltage drop is at most 3 percent.\n2-1.2 Spare capacity is 25 percent. Fault duty 65,000 A.\n2-4.2 Depth 2 ft.",
          "/app/docs/UFC_3-520-01_Interior.pdf": "3-1 SCOPE\n3-1.1 Demand is 1.25 of the load.\n3-2.1 Height 48 in.",
          "/app/docs/Geotech_Report.docx": "Bearing pressure\nThe allowable bearing pressure is 3,000 psf.\nFrost\nThe frost depth is 42 in."}
  HEAD = "ID,Document,Clause,Requirement,Value,Unit"

  def look(self, *lines, head=HEAD, partial=(), docs=None):
    lib = guards.Library()
    lib.take(docs or self.DOCS, not partial, partial)
    [found] = guards.tables("csv", "\n".join([head, *lines]))
    return guards.register(found, lib)

  RIGHT = ("C1,DC-01 Rev 2,4.1.1,live load,100,psf", "C2,DC-01 Rev 2,\u00a74.2.1,deflection,L/360,", "C3,DC-01 Rev 2,4.3,cover,3,in", "C4,DC-01 Rev 2,4.4,density,0.95,-",
           "C5,UFC 3-501-01,2\u20111.1,voltage drop,3%,", "C6,UFC 3-501-01,2-1.2,fault duty,65,kA", "C7,UFC 3-501-01,2-4.2,depth,24,in", "C8,UFC 3-520-01,3-1.1,demand,125,%",
           "C5b,UFC 3-501-01,2-4,depth,2,ft", "C9,Geotech Report,3.2,bearing,3000,psf", "C10,Geotech Report,4.1,frost depth,42,in", "C11,ACI 318-19,20.5.1,cover,75,mm",
           "C12,NFPA 70,310.16,ampacity,230,A", "C13,DC-01 Rev 2,4.1.1-4.2.1,loads and deflection,,", "C14,DC-01 Rev 2,4.3\u20134.4,cover,76 mm,",
           "C15,Geotech Report,2024-12-17,frost depth,1.07,m", "C16,Geotech Report,3.2,bearing,144,kPa", "C17,DC-01 Rev 2,4.3(b),cover,3 in.,", "C19,DC-01 Rev 2,2024-12-17,cover,3,in", "C18,DC-01 Rev 2,Sec. 4.2,deflection,,")

  def test_rows_that_stand(self):
    self.assertIsNone(self.look(*self.RIGHT))

  def test_rows_that_do_not(self):
    said = self.look(*self.RIGHT, "D1,DC-01 Rev 2,4.1.1,live load,80,psf", "D2,UFC 3-501-01,2-7.3,spare capacity,25,%", "D3,UFC 3-520-01,3-2.1,height,54,in",
                     "D4,Geotech Report,3.3,friction,34,deg", "D5,DC-01 Rev 2,4.1.1-4.1.9,loads,,", "D6,DC-01 Rev 2,4.3,cover,50,mm")
    self.assertEqual((said.kind, said.where, said.topic), ("register", "", "register "))
    self.assertIn("6 of 24 rows", said.problem)
    self.assertIn("row 21 (D1): nowhere 80 in DC-01_Design_Criteria_Rev2.pdf; row 22 (D2): no clause 2-7.3 in UFC_3-501-01_Electrical.pdf; row 23 (D3): nowhere 54 in "
                  "UFC_3-520-01_Interior.pdf; row 24 (D4): nowhere 34 in Geotech_Report.docx; row 25 (D5): no clause 4.1.1-4.1.9 in DC-01_Design_Criteria_Rev2.pdf; "
                  "row 26 (D6): nowhere 50 in DC-01_Design_Criteria_Rev2.pdf", said.problem)

  def test_a_table_in_another_unit(self):
    docs = {"/app/Catalogue.pdf": "1.1 Deck\nThickness (in)\nD20 0.0358\nD22 0.0295\n1.2 Span (ft)\nD20 9.5\n1.3 Yield 50 ksi\n"}
    rows = ("C1,Catalogue,1.1,deck,0.0358,in", "C2,Catalogue,1.2,span,9.5,ft", "C3,Catalogue,1.3,yield,345,MPa", "C4,Catalogue,1.1,thickness,0.91,mm")
    self.assertIsNone(self.look(*rows, docs=docs), "0.91 mm may be 0.0358 in of the table")
    self.assertIn("nowhere 60 in Catalogue.pdf", self.look(*rows, "C5,Catalogue,1.3,yield,60,ksi", docs=docs).problem)
    docs = {path: text.replace("(ft)", "") for path, text in docs.items()}
    self.assertIn("nowhere 0.047 in Catalogue.pdf", self.look(*rows[:3], "C4,Catalogue,1.1,deck,0.047,in", docs=docs).problem, "its only heading has this very unit")

  def test_what_proves_nothing(self):
    wrong = ("C13,DC-01 Rev 2,4.1.1,live load,81,psf", "C14,DC-01 Rev 2,4.9,cover,3,in")
    self.assertIn("2 of", self.look(*self.RIGHT, *wrong).problem)
    self.assertIsNone(self.look(*self.RIGHT, *wrong, partial=["/app/docs/DC-01_Design_Criteria_Rev2.pdf"]), "the rest of the document may have it")
    self.assertIsNone(self.look(*self.RIGHT[:2], *wrong[:1]), "too short for a register")
    self.assertIsNone(self.look(*self.RIGHT, *wrong, head="ID,Source file,Place,Requirement,Value,Unit"), "no register of clauses")
    self.assertIsNone(self.look("C1,DC-01 Rev 2,4.7,a,,", "C2,DC-01 Rev 2,4.8,b,,", "C3,DC-01 Rev 2,4.9,c,,", "C4,DC-01 Rev 2,4.3,d,,"),
                      "a text without most of the cited numbers may have lost those of its headings")
    self.assertIsNone(self.look(*self.RIGHT, "D1,DC-01 Rev 2,General Notes,live load,as shown,", "D2,,4.1,live load,81,psf", "D3"))

  def test_the_file_that_a_document_name_means(self):
    lib = guards.Library()
    lib.take(dict.fromkeys(("/app/EM_1110-1-1905_Bearing.pdf", "/app/EM_1110-2-2502_Walls.pdf", "/app/UFC_3-220-01N_2005.pdf", "/app/UFC_3-220-01_2012.pdf", "/app/FEMA_P-2082-1.pdf",
                            "/app/FEMA_P-2192-V1_Ch7.pdf", "/app/XDS-31_standard_rev2_SUPERSEDED.pdf", "/app/XDS-31_standard_rev4.pdf", "/app/RV-12_Comment.pdf", "/app/TPL-4_Protocol_REV1.pdf",
                            "/app/a615_mill_cert.md", "/app/may_12_minutes.md", "/app/Level_2_plan.dxf", "/app/SOI-3105-B_borings.pdf", "/app/Harbor_Cable_price_list_2026.csv", "/app/Town_letter_TL-19-0352.pdf"), "x"), True)
    for cell, files in {"EM 1110-2-2502": ["EM_1110-2-2502_Walls.pdf"], "EM 1110-2-1902": [], "UFC 3-220-01": ["UFC_3-220-01_2012.pdf"], "UFC 3-501-01": [], "FEMA P-2192-V1": ["FEMA_P-2192-V1_Ch7.pdf"],
                        "XDS-31 Rev 4": ["XDS-31_standard_rev4.pdf"], "XDS-31": ["XDS-31_standard_rev2_SUPERSEDED.pdf", "XDS-31_standard_rev4.pdf"],
                        "XDS-31 Rev 3": ["XDS-31_standard_rev2_SUPERSEDED.pdf", "XDS-31_standard_rev4.pdf"], "XDS-31_standard_rev2_SUPERSEDED.pdf": ["XDS-31_standard_rev2_SUPERSEDED.pdf"],
                        "RV-12 / TPL-4": ["RV-12_Comment.pdf", "TPL-4_Protocol_REV1.pdf"], "SOI-3105-B Report": ["SOI-3105-B_borings.pdf"], "Harbor price list": ["Harbor_Cable_price_list_2026.csv"],
                        "Town Letter TL-19-0352": ["Town_letter_TL-19-0352.pdf"], "29 CFR 1926.451": [], "drawings": [], "2024 IBC": [], "": [],
                        "ASTM A615": [], "Letter of May 12": [], "May 12 letter": [], "Level 2 riser schedule": [], "Section 4 of TPL-4": []}.items():
      with self.subTest(cell):
        self.assertEqual([p.rsplit("/", 1)[1] for p in guards._documents(cell, lib)], files)  # pylint: disable=protected-access

  def test_the_heading_of_a_register(self):
    for text in (self.HEAD, self.HEAD + "\n" + "\n".join(self.RIGHT), "## Sheet: Register\nR1: A=ID; B=Document; C=Clause; D=Value\n", "# Basis\n\n| Source | Section | Limit |\n|---|---|---|\n"):
      self.assertTrue(guards.has_register(text), text[:60])
    for text in ("", "Item,Load,Width\nF1,Section 3,4\n", "The document names a clause, a section and a value.\n", "## Sheet: S\nR1: A=Mark; B=Section; C=Load\nR2: A=B1; B=W12x26; C=40\n"):
      self.assertFalse(guards.has_register(text), text[:60])

  def test_a_long_register_and_large_documents(self):
    docs = {f"/app/DC-{k}_criteria.txt": "\n".join(f"{k}.{i}.1 The value of item {i} is {k * 7919 + i * 3} kN." for i in range(8000)) for k in range(10, 30)}
    rows, steps = [f"C{i},DC-{10 + i % 20},{10 + i % 20}.{i}.1,value,{(10 + i % 20) * 7919 + i * 3},kN" for i in range(400)], []
    lib = guards.Library()
    lib.take(docs, True)
    began = time.monotonic()
    [found] = guards.tables("csv", "\n".join([self.HEAD, *rows, "C400,DC-10,10.9999.1,value,1,kN"]))
    self.assertIsNone(guards.register(found, lib, lambda: steps.append(1)))
    self.assertLess(time.monotonic() - began, 5)
    self.assertEqual(len(steps), 400)


class TogetherTest(unittest.TestCase):
  """The signs as findings of the evidence check, and what is told after each version."""

  TASK = "Check the footings at Harbor Point Terminal. Save the memo as /app/output/memo.md and the table as /app/output/table.csv."
  SAME = "Item,Load (kip),Width (ft),Cost (USD)\n" + "\n".join(f"F{i},120,4,5000" for i in range(1, 8))
  GOOD = "Item,Load (kip),Width (ft),Cost (USD)\n" + "\n".join(f"F{i},{100 + 7 * i},4,{4000 + 90 * i}" for i in range(1, 8))
  MEMO = "# Footings\n\nHarbor Point Terminal stands on spread footings.\n"

  def setUp(self):
    self.checks, self.n = evidence.Evidence(self.TASK, "/app"), 0
    self.checks.sources.list({"/app/inputs/soil.txt": "1"})
    self.checks.sources.read({"/app/inputs/soil.txt": SOIL})

  def news(self, memo=MEMO, rows=GOOD, every=False, problems=None, **more):
    self.n += 1
    files = {"/app/output/memo.md": memo, "/app/output/table.csv": rows, **more}
    files = {p: t for p, t in files.items() if t is not None}
    self.found = self.checks.check(files, problems or {}, "", {p: str(self.n) for p in files})
    return self.checks.news(every)

  def test_told_once_then_counted_as_fixed(self):
    first = self.news(self.MEMO + "The load is [OPEN: roof load] kip and the width [OPEN: Sheet S-3].\n", self.SAME)
    self.assertIn("Put these right while you have the numbers at hand", first)
    self.assertIn("table.csv has the same numbers in 7 of 7 rows", first)
    self.assertIn("memo.md still says OPEN in 2 places", first)
    self.assertEqual(self.news(self.MEMO + "The load is [OPEN: roof load] kip and the width [OPEN: Sheet S-3].\n", self.SAME), "", "nothing new")
    less = self.news(self.MEMO + "The load is 120 kip and the width [OPEN: Sheet S-3].\n")
    self.assertIn("1 point told before is fixed.", less)
    self.assertIn("still says OPEN in 1 place (Sheet S-3)", less)
    self.assertEqual(self.news(), "[harness] The saved files were checked after this command. 1 point told before is fixed.")
    self.assertEqual(self.news(), "")

  def test_what_stays_comes_back_in_short(self):
    self.assertIn("rows, which are for different items", self.news(rows=self.SAME))
    self.assertEqual([bool(self.news(rows=self.SAME)) for _ in range(6)], [False, False, True, False, False, True])

  def test_what_is_missing_waits_until_the_files_should_be_whole(self):
    gone = {"/app/output/table.csv": ["missing"]}
    self.assertEqual(self.news(rows=None, problems=gone), "")
    self.assertIn("/app/output/table.csv is missing", self.news(rows=None, problems=gone, every=True))
    self.assertEqual(self.news(rows=None, problems=gone), "", "a quick check does not look for it, which does not make it fixed")
    self.assertIn("1 point told before is fixed", self.news(every=True))

  def test_what_cannot_be_seen_is_not_fixed(self):
    for rows in ("[not extracted: reading it took longer than 8 s]", None):
      with self.subTest(rows):
        self.setUp()
        self.assertIn("same numbers in 7 of 7 rows", self.news(rows=self.SAME))
        self.assertEqual(self.news(rows=rows), "")
        self.assertEqual("fixed" in self.news(), rows is not None, "read again, and it is right now; of a new file nothing was told")

  def test_what_only_a_full_check_finds_is_not_fixed_by_a_quick_one(self):
    line = "The shear utilisation of beam B1 under factored loads is {}.\n"
    files = {"/app/output/memo.md": self.MEMO + line.format("0.57"), "/app/output/table.csv": self.GOOD, "/app/output/more.md": "# Beams\n\n" + line.format("0.89")}
    look = lambda quick, n: (self.checks.check(files, {}, "", {p: n for p in files}, quick=quick), self.checks.news(True))[1]
    first = look(False, "1")
    self.assertIn("0.57", first)
    self.assertIn("0.89", first)
    self.assertEqual([look(True, "1"), look(False, "2")], ["", ""])
    files["/app/output/more.md"] = files["/app/output/more.md"].replace("0.89", "0.57")
    self.assertEqual(look(True, "3"), "", "it may be right now, which the next full check will say")
    self.assertIn("1 point told before is fixed", look(False, "3"))

  def test_what_a_second_reader_missed_is_not_fixed_by_any_change(self):
    self.news()
    self.checks.take_reading([{"verdict": "missing", "problem": "No settlement check is in any file", "needs": "Check the footings at Harbor Point Terminal", "source": "task"}], [])
    self.assertIn("No settlement check is in any file", self.checks.reading())
    self.assertEqual(self.news(self.MEMO + "\nOne more line.\n"), "")

  def test_a_rule_that_cannot_be_counted_any_more_is_not_fixed(self):
    rule = {"words": "Settlement at Harbor Point Terminal is limited to 1 inch", "file": "table.csv", "row": "[Width (ft)] >= 5"}
    for rows, fixed in ((self.GOOD.replace("Width (ft)", "B"), False), (self.GOOD.replace(",4,", ",6,"), True)):
      with self.subTest(fixed):
        self.setUp()
        self.news()
        self.checks.take_reading([], [rule])
        self.assertIn("table.csv", self.checks.reading())
        self.assertEqual("fixed" in self.news(rows=rows), fixed)

  def test_the_agents_own_record(self):
    record = "quantity,value,unit,document,quote\nstrength,1520,psf,soil.txt,undrained shear strength of 1520 psf\n"
    self.checks.records["calc/inputs.csv"] = record
    self.assertIn("calc/inputs.csv has 1 of 1 lines whose quote does not stand", self.news())
    with mock.patch.object(guards, "record", side_effect=AssertionError("nothing has changed")):
      self.assertEqual(self.news(self.MEMO + "One more line.\n"), "")
    self.checks.records["calc/inputs.csv"] = record.replace("1520", "1250")
    self.assertIn("1 point told before is fixed", self.news())
    self.checks.records["calc/inputs.csv"] = record
    self.news()
    self.checks.records.clear()
    self.assertEqual(self.news(), "", "a record that is gone is not put right")

  def test_a_register_and_an_empty_table(self):
    """Both are counted again with each version."""
    head, rows = "ID,Document,Clause,Requirement,Value,Unit\n", [f"C{i},soil.txt,1.{i},settlement,1,inch\n" for i in range(1, 6)]
    self.assertIn("register.csv holds a heading and no row: put your results there", self.news(**{"/app/output/register.csv": head}))
    told = self.news(**{"/app/output/register.csv": head + "".join(rows) + "C6,soil.txt,1.6,shear strength,1520,psf\nC7,soil.txt,1.7,settlement,7,inch\n"})
    self.assertIn("1 point told before is fixed", told)
    self.assertIn("register.csv has 2 of 7 rows that do not stand in the document that they name: row 6 (C6): nowhere 1520 in soil.txt; row 7 (C7): nowhere 7 in soil.txt", told)
    self.assertIn("has 1 of 7 rows", self.news(**{"/app/output/register.csv": head + "".join(rows) + "C6,soil.txt,1.6,shear strength,1250,psf\nC7,soil.txt,1.7,settlement,7,inch\n"}))

  def test_the_place_where_it_is_sure_stands_for_the_others(self):
    maybe = "| Pump | Flow | V | Ph | Hz |\n" + "".join(f"| P{i} | {i + 10} | 480 | 3 | 60 |\n" for i in range(6))
    surely = "| W | D | C | N | Dia |\n" + "| 300 | 600 | 40 | 4 | 20 |\n" * 20
    for tables in ((maybe, surely), (surely, maybe)):
      with self.subTest(tables[0][:20]):
        self.setUp()
        self.news(self.MEMO + "\n## Sizes\n\n" + "\n".join(tables))
        [sign] = [f for f in self.found if f.kind == "same rows"]
        self.assertEqual(sign.status, "confirmed")
        self.assertIn("holds one and the same row 20 times in its 20 rows", sign.problem)

  def test_a_table_that_was_cut_has_no_total(self):
    rows = [f"F{i},{i},4,{4000 + 90 * i}" for i in range(1, 2900)]
    text = "Item,Load (kip),Width (ft),Cost (USD)\n" + "\n".join(rows) + f"\nTotal,{sum(range(1, 2900))},,1\n"
    cut = text[:30000] + "\n[truncated: kept the first 30000 and the last 9000 of 200000 characters]\n" + text[-9000:]
    self.assertEqual(self.news(rows=cut), "")
    [table_] = guards.tables("csv", cut)
    self.assertEqual([x.kind for x in guards.wrong_total(table_)], ["total"], "of the rows that are left it is not the sum")
    self.assertEqual({len(r) for r in table_.rows if r}, {4}, "nor are the halves of two rows a row")

  def test_a_file_that_does_not_open_is_told_at_once(self):
    self.assertIn("table.csv has this problem: does not open", self.news(problems={"/app/output/table.csv": ["does not open"]}))
    self.assertEqual(self.news(problems={"/app/output/memo.md": [forge.UNREVISED]}), "[harness] The saved files were checked after this command."
                     " 1 point told before is fixed.", "that it is the first version was said when it was written")

  def test_a_quick_check_leaves_what_was_sent_as_it_is(self):
    odd = {"/app/output/memo.md": "The seismic wall drift at grid A is 0.057 in.", "/app/output/table.csv": "Case,Location,Wall drift (in)\nSeismic,Grid A,0.896\n"}
    self.checks.check(odd, {}, "", {p: "1" for p in odd})
    self.assertIn("0.896", self.checks.message())
    self.checks.check(odd, {}, "", {p: "2" for p in odd}, quick=True)
    self.assertEqual([(f.kind, f.status) for f in self.checks.sent], [("conflict", "confirmed")])

  def test_one_paper_in_three_forms_is_one_point(self):
    memo = self.MEMO.replace("Point", "Crest")
    self.news(memo, **{"/app/output/memo.txt": memo})
    [f] = [f for f in self.found if f.kind == "name"]
    self.assertIn("(the same in memo.txt)", f.problem)
    self.assertEqual(f.status, "uncertain")

  def test_two_files_with_the_same_numbers(self):
    self.news(**{"/app/output/table_b.csv": self.GOOD})
    [f] = [f for f in self.found if f.kind == "same files"]
    self.assertIn("holds the same numbers as table_b.csv", f.problem)
    archive = f"### member: table.csv (90 bytes)\n{self.GOOD}\n### member: memo.md (90 bytes)\n{self.MEMO}"
    self.news(**{"/app/output/all.zip": archive})
    self.assertEqual([f for f in self.found if f.kind == "same files"], [], "a copy in an archive")

  def test_an_output_that_shows_the_memo_proves_none_of_its_figures(self):
    memo = self.MEMO + "\n".join(f"The footing at grid line {i} of the terminal carries a load of {1000 + 13 * i}.5 kip under wind and snow." for i in range(20))
    self.news(memo)
    self.assertEqual([f.kind for f in self.found], ["unshown"])
    self.checks.sources.saw("cat output/memo.md", memo)
    self.news(memo)
    self.assertEqual([f.kind for f in self.found], ["unshown"])
    self.checks.sources.saw("python3 calc/loads.py", "\n".join(f"{i} {1000 + 13 * i}.5" for i in range(20)))
    self.news(memo)
    self.assertEqual(self.found, [])

  def test_large_files_are_quick(self):
    text = "\n".join(f'Line {i}: the "load of the footing" at grid {i} is {i * 1.37:.2f} kip and Harbor Crest Terminal must carry it.' for i in range(9000))
    units = [evidence.Unit("/app/output/memo.md", text, "1"),
             evidence.Unit("/app/output/table.csv", "Item,Load\n" + "\n".join(f"F{i},{i * 3.1:.1f}" for i in range(20000)), "1")]
    began = time.monotonic()
    self.assertEqual([f.kind for f in self.checks._signs(units)], ["name", "unshown"])  # pylint: disable=protected-access
    self.assertLess(time.monotonic() - began, 5)


if __name__ == "__main__":
  unittest.main()
