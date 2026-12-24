# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The two commands that the harness puts into the task container: recalc, which
computes a workbook's formulas, and apply_patch, which gpt-oss calls by itself."""

import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

import rig
from test_evidence_run import DONE, MEMO, RunTest, save

FOLDER = os.path.join(rig.ROOT, "container")


def load(name):
  spec = importlib.util.spec_from_file_location("tool_" + name, os.path.join(FOLDER, name + ".py"))
  module = importlib.util.module_from_spec(spec)
  spec.loader.exec_module(module)
  return module


recalc, apply_patch = load("recalc"), load("apply_patch")

MEMBERS = [["Member", "Kind", "Length", "Load", "Date", "Note"], ["Beam B1", "beam", 24, 1.75, 46000, "ok"],
           ["Beam B2", "beam", 18.5, 2.4, 46031, None], ["Column C1", "column", 12, 40.25, 46059, "n/a"],
           ["Slab S1", "slab", 30, 0.125, 46090, "ok"], ["Beam B10", "beam", 7.25, 3.3, 46120, "5"],
           ["Wall W1", "wall", None, -2.5, 46151, "check"]]
CASES = [["D", 1.2], ["L", 1.6], ["E", 1]]
# made-up formulas over these rows; LibreOffice 25.2 gives the same values
GIVES = """
SUM(D2:D7) -> 45.325 | SUM(C:C) -> 91.75 | SUM(C2:C7,D2,1.5) -> 95 | AVERAGE(C2:C7) -> 18.35 | MIN(D2:D7) -> -2.5 | MAX(C2:C7,31) -> 31
MEDIAN(D2:D7) -> 2.075 | COUNT(C2:C7) -> 5 | COUNTA(F2:F7) -> 5 | COUNTBLANK(C2:C7) -> 1 | PRODUCT(C2:C4) -> 5328 | SUMSQ(D2:D4) -> 1628.885
STDEV(C2:C6) -> 9.09945053286186 | STDEVP(C2:C6) -> 8.138795979750322 | VAR(D2:D7) -> 260.72960416666666 | VARP(D2:D7) -> 217.27467013888887
LARGE(D2:D7,2) -> 3.3 | SMALL(C2:C7,2) -> 12 | RANK(D3,D2:D7) -> 3 | RANK(D3,D2:D7,1) -> 4 | PERCENTILE(C2:C6,0.9) -> 27.6
QUARTILE(C2:C6,1) -> 12 | SUBTOTAL(9,D2:D7) -> 45.325 | SLOPE(D2:D6,C2:C6) -> -0.8469618055555554
INTERCEPT(D2:D6,C2:C6) -> 25.106749131944447 | CORREL(D2:D6,C2:C6) -> -0.44826721011792053 | RSQ(D2:D6,C2:C6) -> 0.20094349166690392
FORECAST(20,D2:D6,C2:C6) -> 8.167513020833336 | COUNTIF(B2:B7,"beam") -> 3 | COUNTIF(A2:A7,"beam*") -> 3 | COUNTIF(A2:A7,"Beam B?") -> 2
COUNTIF(C2:C7,">=18.5") -> 3 | COUNTIF(F2:F7,"<>ok") -> 4 | COUNTIF(F2:F7,"") -> 1 | SUMIF(B2:B7,"beam",D2:D7) -> 7.449999999999999
SUMIF(C2:C7,"<20") -> 37.75 | SUMIF(B:B,"beam",D:D) -> 7.449999999999999 | SUMIF(B2:B7,"beam",D2) -> 7.449999999999999
SUMIFS(D2:D7,B2:B7,"beam",C2:C7,">8") -> 4.15 | COUNTIFS(B2:B7,"beam",C2:C7,"<20") -> 2 | AVERAGEIF(B2:B7,"beam",C2:C7) -> 16.583333333333332
AVERAGEIFS(D2:D7,B2:B7,"beam",D2:D7,">2") -> 2.8499999999999996 | SUMPRODUCT(C2:C6,D2:D6) -> 597.075
SUMPRODUCT((B2:B7="beam")*D2:D7) -> 7.449999999999999 | SUMPRODUCT(--(C2:C7>10),D2:D7) -> 44.525
VLOOKUP("Column C1",A2:D7,4,FALSE) -> 40.25 | VLOOKUP(46040,E2:F7,2) -> 0 | VLOOKUP("none",A2:D7,2,FALSE) -> "#N/A"
HLOOKUP("Load",A1:F7,3,FALSE) -> 2.4 | MATCH("slab",B2:B7,0) -> 4 | MATCH(46100,E2:E7,1) -> 4 | MATCH("w*",A2:A7,0) -> 6
INDEX(D2:D7,MATCH("Slab S1",A2:A7,0)) -> 0.125 | INDEX(A1:F7,2,3) -> 24 | SUM(INDEX(A2:F7,0,4)) -> 45.325
LOOKUP(46100,E2:E7,D2:D7) -> 0.125 | SUM(OFFSET(C2,1,0,3,1)) -> 60.5 | INDIRECT("D"&4) -> 40.25 | CHOOSE(2,"a","b") -> "b"
IF(C2>20,"long","short") -> "long" | IF(A2="beam b1",1,0) -> 1 | IF(C7="",0,1) -> 0 | IF(1=2,"x") -> false | IFERROR(1/0,"none") -> "none"
IFERROR(D2,0) -> 1.75 | IFERROR(VLOOKUP("q",A2:B7,2,FALSE),"-") -> "-" | IFNA(MATCH("q",A2:A7,0),-1) -> -1 | AND(C2>0,D2>0) -> true
OR(C2<0,D2<0) -> false | NOT(C2<0) -> true | ISNUMBER(C2) -> true | ISTEXT(C2) -> false | ISBLANK(C7) -> true | ISERROR(1/0) -> true
ISNA(1/0) -> false | IFS(C2>30,"a",C2>20,"b") -> "b" | SWITCH(B2,"slab",1,"beam",2,3) -> 2 | ROUND(D2*1.234,2) -> 2.16 | ROUND(2.5,0) -> 3
ROUND(-2.5,0) -> -3 | ROUND(1.005,2) -> 1.01 | ROUND(1234.5,-2) -> 1200 | ROUNDUP(3.21,1) -> 3.3 | ROUNDDOWN(-3.29,1) -> -3.2
MROUND(17,5) -> 15 | CEILING(7.2,0.5) -> 7.5 | FLOOR(7.7,0.5) -> 7.5 | CEILING(0.3,0.1) -> 0.30000000000000004 | INT(-3.2) -> -4
TRUNC(-3.27,1) -> -3.2 | MOD(-7,3) -> 2 | MOD(7.5,2) -> 1.5 | QUOTIENT(17,5) -> 3 | ABS(D7) -> 2.5 | SIGN(D7) -> -1
SQRT(C2) -> 4.898979485566356 | EXP(1) -> 2.718281828459045 | LN(C2) -> 3.1780538303479458 | LOG(100) -> 2 | LOG(8,2) -> 3
LOG10(C2) -> 1.380211241711606 | POWER(C2,1.5) -> 117.57550765359255 | C2^2/8 -> 72 | -2^2 -> 4 | 2^3^2 -> 64 | PI()/4 -> 0.7853981633974483
SIN(0.5) -> 0.479425538604203 | ATAN2(3,4) -> 0.9272952180016122 | RADIANS(30) -> 0.5235987755982988 | DEGREES(0.5) -> 28.64788975654116
TAN(RADIANS(35)) -> 0.7002075382097097 | SQRT(-1) -> "#NUM!" | LN(0) -> "#NUM!" | 50%*C2 -> 12 | C2*(1+15%) -> 27.599999999999998
PMT(0.05/12,60,10000) -> -188.7123364401099 | PV(0.06,20,-500) -> 5734.960609282632 | FV(0.04,10,-100,-1000) -> 2680.8549972142055
NPV(0.08,C2:C6) -> 74.59410105243555 | NPER(0.01,-200,10000) -> 69.66071689357483 | PMT(0.05,10,-1000,0,1) -> 123.337690443292
A2&": "&C2&" ft" -> "Beam B1: 24 ft" | "x"&1/3 -> "x0.333333333333333" | CONCATENATE(A2,"-",B2) -> "Beam B1-beam"
TEXTJOIN(", ",TRUE,B2:B5) -> "beam, beam, column, slab" | LEFT(A2,4) -> "Beam" | RIGHT(A2,2) -> "B1" | MID(A4,3,4) -> "lumn" | LEN(A2) -> 7
UPPER(B2) -> "BEAM" | TRIM("  a   b ") -> "a b" | SUBSTITUTE("a-b-c","-","+") -> "a+b+c" | FIND("B",A2) -> 1 | SEARCH("b1",A2) -> 6
VALUE("12.5") -> 12.5 | "5"+3 -> 8 | REPT("ab",3) -> "ababab" | TEXT(1234.567,"#,##0.00") -> "1,234.57" | TEXT(0.256,"0.0%") -> "25.6%"
TEXT(5,"000") -> "005" | TEXT(E2,"yyyy-mm-dd") -> "2025-12-09" | TEXT(1.5,"0.0#") -> "1.5" | DATE(2026,12,22) -> 46378 | YEAR(E2) -> 2025
MONTH(E2) -> 12 | DAY(E2) -> 9 | EDATE(E2,1) -> 46031 | EOMONTH(E2,0) -> 46022 | WEEKDAY(E2) -> 3 | E3-E2 -> 31 | C2/C7 -> "#DIV/0!"
C2+A2 -> "#VALUE!" | D2*Missing!A1 -> "#REF!" | C2=24 -> true | C2<>24 -> false | "a"<"b" -> true | "a"="A" -> true | 0.1+0.2=0.3 -> true
C7+1 -> 1 | C7&"x" -> "x" | Beam_Load*2 -> 3.5 | SUM('Load cases'!B1:B3) -> 3.8 | 'Load cases'!$B$2*D2 -> 2.8000000000000003 | ROW() -> 165
COLUMN(D1) -> 4 | ROWS(A2:A7) -> 6 | SUM({1,2,3}) -> 6 | SUM({1,2;3,4}*2) -> 20 | MATCH(20,{10,20,30},0) -> 2
SUMPRODUCT((MONTH(E2:E7)=1)*D2:D7) -> 2.4 | SUMPRODUCT(LEN(A2:A7)) -> 45 | SUMPRODUCT(--ISNUMBER(SEARCH("beam",A2:A7)),D2:D7) -> 7.45
SUMPRODUCT((LEFT(A2:A7,4)="Beam")*C2:C7) -> 49.75 | SUMPRODUCT(1/COUNTIF(B2:B7,B2:B7)) -> 4 | SUMPRODUCT(--ISERROR(1/C2:C7)) -> 1
SUMPRODUCT(--ISNUMBER(MATCH(B2:B7,{"beam","slab"},0)),D2:D7) -> 7.575 | SUMPRODUCT(--(TEXT(E2:E7,"yyyy-mm")="2026-01")) -> 1
SUMPRODUCT((ROW(C2:C7)>4)*D2:D7) -> 0.925 | SUM(SUMIF(B2:B7,{"beam","slab"},D2:D7)) -> 7.575 | SUM(LARGE(D2:D7,{1,2})) -> 43.55
SUM(COUNTIFS(B2:B7,{"beam","wall"},D2:D7,">0")) -> 3 | LOOKUP(2,1/(B2:B7="beam"),A2:A7) -> "Beam B10" | LOOKUP(9.9E+307,C2:C7) -> 7.25
INDEX(A2:A7,MATCH(1,INDEX((B2:B7="beam")*(D2:D7>2),0),0)) -> "Beam B2" | TEXT(E2,"d-mmm-yy") -> "9-Dec-25"
TEXT(E2,"dddd, mmmm d, yyyy") -> "Tuesday, December 9, 2025"
"""


def book(rows, others=None, names=None, name="Members"):
  """A made-up workbook; `names` are its defined names."""
  data = rig.workbook({name: rows, **(others or {})})
  if names:
    parts = members(data)
    defined = "".join(f'<definedName name="{n}">{to}</definedName>' for n, to in names.items())
    parts["xl/workbook.xml"] = parts["xl/workbook.xml"].replace(b"</sheets>", f"</sheets><definedNames>{defined}</definedNames>".encode())
    data = rig.archive(parts)
  return data


def members(data):
  with zipfile.ZipFile(io.BytesIO(data)) as z:
    return {n: z.read(n) for n in z.namelist()}


def values(data):
  """What a reader that does not calculate sees: (sheet, cell) -> value."""
  read = recalc.Book(data)
  return {(sheet, f"{recalc.letters(c)}{r}"): v.args[0] if isinstance(v, recalc.Bad) else v for (sheet, r, c), v in read.cells.items()}


class CommandTest(unittest.TestCase):

  def setUp(self):
    folder = tempfile.TemporaryDirectory()
    self.addCleanup(folder.cleanup)
    self.folder = folder.name

  def path(self, name):
    return os.path.join(self.folder, name)

  def put(self, name, data):
    os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
    with open(self.path(name), "wb") as f:
      f.write(data if isinstance(data, bytes) else data.encode())

  def get(self, name):
    with open(self.path(name), "rb") as f:
      return f.read()

  def run_tool(self, tool, *args, stdin="", **env):
    """In a folder of its own, on an empty PATH: no LibreOffice helps out."""
    done = subprocess.run([sys.executable, "-S", os.path.join(FOLDER, tool + ".py"), *args], input=stdin.encode(), cwd=self.folder,
                          env={"PATH": self.folder, **env}, capture_output=True, timeout=60, check=False)
    self.assertEqual(done.stderr.decode(), "")
    return done.returncode, done.stdout.decode()


class RecalcTest(CommandTest):

  def test_what_the_functions_give(self):
    pairs = [pair.rsplit(" -> ", 1) for line in GIVES.strip().split("\n") for pair in re.split(r" \| (?=.* -> )", line)]
    self.assertGreater(len(pairs), 160)
    empty = [[None] * 6] * (len(pairs) + 1 - len(MEMBERS))
    rows = [row + [None, (pairs[i - 1][0], None) if 0 < i <= len(pairs) else None] for i, row in enumerate(MEMBERS + empty)]
    read = recalc.Book(book(rows, {"Load cases": CASES}, {"Beam_Load": "Members!$D$2"}))
    found, why = read.compute()
    self.assertEqual(why, {})
    for row, (formula, value) in enumerate(pairs, 2):
      with self.subTest(formula):
        got, value = found["members", row, 8], json.loads(value)
        if isinstance(got, float):
          self.assertNotIsInstance(value, (bool, str))
          self.assertAlmostEqual(got, value, delta=1e-9 * max(1, abs(value)))
        else:
          self.assertEqual(got.args[0] if isinstance(got, recalc.Bad) else got, value)

  def test_only_the_values_are_written(self):
    data = book([[2, ("A1*3", None)], [5, ('IF(A2>4,"big & <tall>","")', None)], [None, ("A2>4", 0)], [None, ("B1+1", 0)], ["B1", (" A1/0", None)]])
    parts = members(data)
    sheet = "xl/worksheets/sheet1.xml"
    parts[sheet] = parts[sheet].replace(b'<c r="B1">', b'<c r="B1" s="7">').replace(b'<c r="B2">', b'<c r="B2" t="n" s="3">').replace(
        b"</sheetData>", b'</sheetData><!-- <c r="B1"> stays --><conditionalFormatting sqref="B1:B4"><cfRule type="expression"><formula>B1&gt;5</formula>'
        b"</cfRule></conditionalFormatting>")
    parts["xl/styles.xml"] = b"<styleSheet/>"
    data = rig.archive(parts)
    new, lines, good = recalc.recalculated(data)
    self.assertEqual(values(new), {("members", "A1"): 2, ("members", "B1"): 6, ("members", "A2"): 5, ("members", "B2"): "big & <tall>",
                                   ("members", "B3"): True, ("members", "B4"): 7, ("members", "A5"): "B1", ("members", "B5"): "#DIV/0!"})
    self.assertFalse(good)
    self.assertIn("5 formulas, 5 values saved", lines[0])
    after = members(new)
    self.assertEqual([n for n in parts if parts[n] != after[n]], [sheet])
    plain = lambda xml: re.sub(rb'<v\b[^>]*>.*?</v>| t="(?:str|b|e|n)"', b"", xml)
    self.assertEqual(plain(after[sheet]), plain(parts[sheet]))
    self.assertIn(b'<c r="B1" s="7"><f>A1*3</f><v>6</v></c>', after[sheet])
    self.assertEqual(recalc.recalculated(new)[0:2], (new, lines) if members(recalc.recalculated(new)[0]) == after else None)

  def test_where_an_error_begins(self):
    """As in the run of 22 Dec 2026: every formula hung on one that took a heading for a number."""
    rates = [["base", "fringe", "total"], ["base", 0.3, ("A2*(1+B2)", None)]]
    data = book([[i, (f"A{i}*Rates!$C$2", None), (f"B{i}+1", None)] for i in range(1, 30)], {"Rates": rates}, name="Cost")
    self.put("cost.xlsx", data)
    code, said = self.run_tool("recalc", "cost.xlsx")
    self.assertEqual(code, 1)
    self.assertIn("59 of them give an error. It begins in:\n  Rates!C2 #VALUE! from =A2*(1+B2) ('base' is a text)\n", said)
    self.assertEqual(said.count("\n"), 3, said)
    self.assertEqual(recalc.doubts(data), {"errors": "59 of 59 formulas give an error when they are calculated; it begins in Rates!C2, where"
                                                     " =A2*(1+B2) gives #VALUE! ('base' is a text)"})

  def test_zeros_that_are_no_result(self):
    """XlsxWriter saves 0 for every formula."""
    data = book([[2, ("A1*3", 0)], [3, ("A2-3", 0)], [4, ("A3*1.5", 0)], [5, ("A4+1", 6)]])
    self.assertEqual(recalc.doubts(data), {"zeros": "2 of 4 formula cells are saved with the value 0, though the formula gives another, such as 6 in Members!B1"})
    self.assertEqual(recalc.doubts(recalc.recalculated(data)[0]), {})

  def test_long_chains_cycles_and_what_is_not_known(self):
    n = 3000
    rows = [[("B1", None), (f"SUM(Run!A1:A{n})", None), ("D1", None), ("C1+1", None), ('LINEST(A1:A2)+NOSUCH(1)', 4)]]
    data = book(rows, {"Run": [[i + 1, (f"A{i + 1}+B{i + 2}" if i < n - 1 else f"A{n}", None)] for i in range(n)]}, name="First sheet")
    read = recalc.Book(data)
    found, why = read.compute(20)
    self.assertEqual((found["run", 1, 2], found["first sheet", 1, 1]), (n * (n + 1) / 2, n * (n + 1) / 2))
    self.assertEqual({k[2]: v for k, v in why.items()}, {3: "it refers to itself", 4: "it refers to itself", 5: "the function LINEST"})
    ring = recalc.Book(book([[(f"A{i % n + 1}+1", None), (f"A{i}*2", None), 1] for i in range(1, n + 1)] + [[("(" * 9000 + "1" + ")" * 9000, None), ("C1+1", None)]]))
    found, why = ring.compute(20)
    self.assertEqual((found, set(list(why.values())[:-1]), list(why.items())[-1]),
                     ({("members", n + 1, 2): 2}, {"it refers to itself"}, (("members", n + 1, 1), "it is too long")))
    self.put("a.xlsx", data)
    code, said = self.run_tool("recalc", "a.xlsx")
    self.assertEqual(code, 1)
    self.assertIn("3 could not be computed here and hold no new value:\n  'First sheet'!C1: it refers to itself", said)
    self.assertEqual(values(self.get("a.xlsx"))["first sheet", "E1"], 4, "what was saved there stays")

  def test_what_it_would_get_wrong_it_leaves_open(self):
    """A wrong value is worse than none."""
    data = book([[2, ("SUMPRODUCT(N(A1:A3))", None)], [3, ("CHAR(7)&A2", None)], [4, ("SUMPRODUCT(EOMONTH(A1:A3,0))", 9)]])
    _, why = recalc.Book(data).compute()
    self.assertEqual(list(why.values()), ["N of an array", "its text holds a character that a workbook cannot keep", "EOMONTH of an array"])
    self.put("a.xlsx", data)
    self.assertEqual(self.run_tool("recalc", "a.xlsx")[0], 1)
    self.assertEqual(self.get("a.xlsx"), data)

  def test_a_sheet_that_would_not_open_is_not_saved(self):
    data = book([[2, ("A1*3", None)]])
    self.put("a.xlsx", data)
    with mock.patch.object(recalc, "with_values", lambda xml, values: xml.replace("</row>", "", 1)), mock.patch("builtins.print") as said:
      self.assertEqual(recalc.main([self.path("a.xlsx")]), 1)
    self.assertIn("ParseError", said.call_args[0][0])
    self.assertEqual((self.get("a.xlsx"), os.listdir(self.folder)), (data, ["a.xlsx"]))

  def test_no_more_than_a_minute(self):
    with mock.patch.object(recalc, "MOST_SEC", 0), mock.patch.object(recalc, "by_libreoffice", lambda data: {}):
      _, lines, good = recalc.recalculated(book([[2, ("A1*3", None)]]))
    self.assertEqual((good, lines[1:]), (False, ["1 could not be computed here and hold no new value:", "  Members!B1: there was no time for it"]))

  def test_shared_and_array_formulas(self):
    data = book([[i, 10 * i, (f"@{i}", None)] for i in range(1, 5)])
    parts, sheet = members(data), "xl/worksheets/sheet1.xml"
    for old, new in (("<f>@1</f>", '<f t="shared" ref="C1:C3" si="0">A1*$B$1+LOG10(B1)&amp;"A1"</f>'), ("<f>@2</f>", '<f t="shared" si="0"/>'),
                     ("<f>@3</f>", '<f t="shared" si="0"></f>'), ("<f>@4</f>", '<f t="array" ref="C4">SUM(A1:A4*B1:B4)</f>')):
      parts[sheet] = parts[sheet].replace(old.encode(), new.encode())
    new, _, good = recalc.recalculated(rig.archive(parts))
    self.assertTrue(good)
    got = values(new)
    self.assertEqual([got["members", f"C{i}"] for i in range(1, 5)], ["11A1", "21.301029995664A1", "31.4771212547197A1", 300])
    self.assertIn(b'<f t="shared" si="0"/><v>', members(new)[sheet])

  def test_an_archive_and_other_files(self):
    data = book([[2, ("A1*3", None)]])
    self.put("pack.zip", rig.archive({"a/study.xlsx": data, "a/notes.md": "text", "b/": ""}))
    os.chmod(self.path("pack.zip"), 0o640)
    self.assertEqual(self.run_tool("recalc", "pack.zip"), (0, "pack.zip > a/study.xlsx: 1 formulas, 1 values saved\n"))
    after = members(self.get("pack.zip"))
    self.assertEqual((list(after), after["a/notes.md"]), (["a/study.xlsx", "a/notes.md", "b/"], b"text"))
    self.assertEqual(values(after["a/study.xlsx"])["members", "B1"], 6)
    self.assertEqual(os.stat(self.path("pack.zip")).st_mode & 0o777, 0o640)
    self.put("bad.xlsx", b"no archive")
    self.put("empty.zip", rig.archive({"a.txt": "x"}))
    for name, said in (("bad.xlsx", "not a workbook that can be read"), ("none.xlsx", "not a workbook that can be read"),
                       ("empty.zip", "there is no workbook in it")):
      code, out = self.run_tool("recalc", name)
      self.assertEqual((code, said in out), (1, True), out)
    self.assertEqual(sorted(os.listdir(self.folder)), ["bad.xlsx", "empty.zip", "pack.zip"], "nothing is left behind")
    self.assertEqual(self.run_tool("recalc", "--help")[0], 0)
    self.assertEqual(self.run_tool("recalc")[0], 2)


PATCH = """*** Begin Patch
*** Update File: calc/build.py
@@ def total(rows):
-  return sum(rows)
+  return sum(rows) * 1.2
*** Add File: out/notes.md
+# Notes
+
+Factor 1.2
*** Delete File: old.csv
*** End Patch
"""
BUILD = "import csv\n\ndef mean(rows):\n  return sum(rows)\n\ndef total(rows):\n  return sum(rows)\n"


class PatchTest(CommandTest):

  def apply(self, patch):
    """Under one file: the lines behind "*** Update File"."""
    return self.run_tool("apply_patch", stdin=f"*** Begin Patch\n*** Update File: a.txt\n{patch}\n*** End Patch\n")

  def test_all_kinds_of_change(self):
    for args, stdin in (((), PATCH), ((PATCH,), "")):
      self.put("calc/build.py", BUILD)
      self.put("old.csv", "1,2\n")
      os.chmod(self.path("calc/build.py"), 0o755)
      code, said = self.run_tool("apply_patch", *args, stdin=stdin)
      self.assertEqual((code, said.split("\n")[:4]), (0, ["Done:", "M calc/build.py", "A out/notes.md", "D old.csv"]))
      self.assertIn("run the script again", said)
      self.assertEqual(self.get("calc/build.py").decode(), BUILD[:-1] + " * 1.2\n", "the second of two like lines")
      self.assertEqual(self.get("out/notes.md"), b"# Notes\n\nFactor 1.2\n")
      self.assertFalse(os.path.exists(self.path("old.csv")))
      self.assertEqual(os.stat(self.path("calc/build.py")).st_mode & 0o777, 0o755)

  def test_all_of_it_or_nothing(self):
    self.put("calc/build.py", BUILD)
    code, said = self.run_tool("apply_patch", stdin=PATCH)
    self.assertEqual((code, said), (1, "The patch was not applied, no file was changed.\nold.csv: there is no such file\n"))
    self.assertEqual((self.get("calc/build.py").decode(), os.path.exists(self.path("out"))), (BUILD, False))

  def test_a_disk_that_fails_half_way(self):
    self.put("a.txt", "one\n")
    os.mkdir(self.path("b"))
    code, said = self.apply("@@\n-one\n+two\n*** Add File: b\n+x")
    self.assertEqual(code, 1)
    self.assertIn("only a part of the patch was applied. Changed already: a.txt", said)
    self.assertEqual(self.get("a.txt"), b"two\n")
    self.assertIn("no file was changed", self.run_tool("apply_patch", stdin="*** Begin Patch\n*** Add File: b\n+x\n*** End Patch\n")[1])

  def test_lines_that_are_not_there(self):
    self.put("a.txt", "one\nload = 4.0 kip\nthree\n")
    code, said = self.apply("@@\n one\n-load = 5.0 kip\n+load = 6.0 kip")
    self.assertEqual(code, 1)
    self.assertIn("a.txt: these lines are not in the file:\none\nload = 5.0 kip\nThe file has at line 2:\nload = 4.0 kip\nthree", said)
    self.assertIn("the line 'def nothing' is not there", self.apply("@@ def nothing\n+x")[1])
    self.assertEqual(self.get("a.txt"), b"one\nload = 4.0 kip\nthree\n")

  def test_signs_that_look_alike(self):
    """What the model wrote into the file and what it now quotes differ in dashes and spaces."""
    self.put("a.txt", "# Notes \u2013 lift 1\nthree\u2011lift\u202fframe\n  indented  \nend\n")
    self.assertEqual(self.apply("@@\n # Notes - lift 1\n three-lift frame\n-indented\n+changed\n end")[0], 0)
    self.assertEqual(self.get("a.txt").decode(), "# Notes \u2013 lift 1\nthree\u2011lift\u202fframe\nchanged\nend\n")

  def test_places(self):
    for before, patch, after in (
        ("a\nb\na\nb\n", "@@\n a\n-b\n+c\n@@\n a\n-b\n+d", "a\nc\na\nd\n"),
        ("a\nb\na\nb\n", "@@\n-b\n+end\n*** End of File", "a\nb\na\nend\n"),
        ("a\nb", "@@\n-b\n+c", "a\nc"),
        ("a\r\nb\r\n", "@@\n-b\n+c\n+d", "a\r\nc\r\nd\r\n"),
        ("a\n", "@@\n+b", "a\nb\n"),
        ("", "@@\n+b", "b\n"),
        ("x\ny\nz\n", "@@ x\n+new", "x\nnew\ny\nz\n"),
        ("a\nb\nc\n", "@@ -1,3 +1,3 @@\n a\n-b\n+B\n c\n\n", "a\nB\nc\n"),
        ("def f():\n  pass\n", "@@\ndef f():\n-  pass\n+  return 1", "def f():\n  return 1\n"),
        ("a\nb\n", "-a\n-b", "")):
      with self.subTest(patch):
        self.put("a.txt", before)
        code, said = self.apply(patch)
        self.assertEqual((code, self.get("a.txt").decode()), (0, after), said)

  def test_a_file_that_moves(self):
    self.put("a.txt", "a\nb\n")
    self.assertEqual(self.apply("*** Move to: b/c.txt\n@@\n-b\n+c"), (0, "Done:\nM a.txt -> b/c.txt\n"))
    self.assertEqual((os.path.exists(self.path("a.txt")), self.get("b/c.txt")), (False, b"a\nc\n"))

  def test_what_is_no_patch(self):
    self.put("a.txt", b"\xff\xfe\x00")
    self.assertIn("not a text file", self.apply("@@\n-a\n+b")[1])
    for text, said in (("", "the patch is empty"), ("--- a/x\n+++ b/x\n", "a patch begins with '*** Update File: path'"),
                       ("*** Begin Patch\n*** Add File: x\nno sign\n*** End Patch", "each line of a new file begins with '+'"),
                       ("*** Begin Patch\n*** Update File: a.txt\n*** End Patch", "says nothing to change")):
      code, out = self.run_tool("apply_patch", stdin=text)
      self.assertEqual((code, said in out), (1, True), out)
    self.assertEqual(self.run_tool("apply_patch", "--help")[0], 0)


class InstallTest(RunTest):
  """The commands are there in a run, on real bash."""

  STUDY = book([[2, ("A1*3", None)], [3, ("A2*3+B1", None)]])

  def results(self):
    return "\n".join(str(m["content"]) for m in self.model.bodies[-1]["messages"] if m["role"] == "tool")

  def test_the_model_can_call_them(self):
    self.play(["cp inputs/study.xlsx output/table.xlsx && recalc output/table.xlsx",
               "apply_patch <<'PATCH'\n*** Begin Patch\n*** Add File: output/memo.md\n+" + MEMO.rstrip().replace("\n", "\n+") + "\n*** End Patch\nPATCH",
               "echo end:$(basename $(command -v recalc)):"], DONE, mode="off", more={"study.xlsx": self.STUDY})
    said = self.results()
    for words in ("table.xlsx: 2 formulas, 2 values saved", "Done:\nA output/memo.md", "end:recalc:"):
      self.assertIn(words, said)
    self.assertNotIn("command not found", said)
    self.assertEqual(self.read("output/memo.md"), MEMO)
    with open(self.path("output/table.xlsx"), "rb") as f:
      self.assertEqual(values(f.read())["members", "B2"], 15)
    self.assertIn("recalc FILE.xlsx computes the formulas", self.model.bodies[0]["messages"][0]["content"])
    self.assertEqual([e["installed"] for e in rig.rescue_check.events("commands")], [["apply_patch", "recalc"]])

  def test_a_container_without_them_goes_on(self):
    """python3 is missing there: nothing speaks of the commands, and the task is done as before."""
    broken = lambda session, command, timeout: old(session, command.replace("--help", "--help && false"), timeout)
    old = rig.harness.forge.run
    with mock.patch.object(rig.harness.forge, "run", broken):
      answer = self.play([save("output/memo.md", MEMO), "cp inputs/study.xlsx output/table.xlsx"], DONE, "Nothing to add.",
                         task="Save the memo as /app/output/memo.md and the table as /app/output/table.xlsx.", more={"study.xlsx": self.STUDY})
    self.assertNotIn("recalc", self.model.bodies[0]["messages"][0]["content"])
    self.assertNotIn("run the command: recalc", json.dumps(self.model.bodies[-1]["messages"]))
    self.assertIn("2 of 2 formula cells have no saved value", answer)


if __name__ == "__main__":
  unittest.main()
