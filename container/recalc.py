#!/usr/bin/env python3
# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Computes the formulas of a workbook and saves their values beside them.

  recalc FILE.xlsx [FILE.xlsx ...]     recalc ARCHIVE.zip

A workbook made with code (openpyxl, XlsxWriter) holds formulas without values,
or with a 0 in place of each, so a reader that does not calculate sees nothing.
Only the values are written: formulas, styles and all else stay as they are. A
formula that cannot be computed here goes to LibreOffice when it is installed,
and is named otherwise. Errors such as #VALUE! are listed with the formula where
they begin; the exit code is 1 then. Needs only Python's standard library.
"""

import copy
import datetime
import decimal
import io
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from xml.etree import ElementTree
from xml.sax.saxutils import escape

MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
LAST_ROW, LAST_COL = 1048576, 16384
DAY_0 = datetime.datetime(1899, 12, 30)
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
NOT_XML = re.compile("[^\t\n\r\x20-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]")
MOST_SEC = 60  # for one workbook; what is not computed by then is named


class Bad(Exception):
  """An error value: #DIV/0!, #N/A ... and, where it is known, what is wrong."""


class Unknown(Exception):
  """Cannot be computed here; says why."""


class Area:
  """Cells of one sheet, read when they are needed."""

  def __init__(self, book, sheet, r1, c1, r2, c2):
    self.book, self.sheet, self.r1, self.c1, self.r2, self.c2 = book, sheet, r1, c1, r2, c2

  def size(self):
    return self.r2 - self.r1 + 1, self.c2 - self.c1 + 1

  def cut(self):
    """Without the empty rows and columns behind the sheet's last cell."""
    rows, cols = self.book.ends[self.sheet]
    return Area(self.book, self.sheet, self.r1, self.c1, max(self.r1, min(self.r2, rows)), max(self.c1, min(self.c2, cols)))

  def rows(self):
    a = self.cut()
    return [[self.book.value(a.sheet, r, c) for c in range(a.c1, a.c2 + 1)] for r in range(a.r1, a.r2 + 1)]


# Which arguments a function takes as one value. Where an array or a list stands in
# their place, the function is worked out for each of its values.
SINGLE = {
    **dict.fromkeys(("NOT", "LEFT", "RIGHT", "MID", "REPT", "LEN", "UPPER", "LOWER", "TRIM", "VALUE", "SUBSTITUTE", "FIND", "SEARCH", "EXACT", "CHAR",
                     "TEXT", "DATE", "YEAR", "MONTH", "DAY", "DAYS", "WEEKDAY", "ISERROR", "ISERR", "ISNA"), lambda i: True),
    **dict.fromkeys(("MATCH", "VLOOKUP", "HLOOKUP", "LOOKUP", "XLOOKUP"), lambda i: i == 0),
    **dict.fromkeys(("COUNTIF", "COUNTIFS"), lambda i: i % 2 == 1),
    **dict.fromkeys(("SUMIF", "AVERAGEIF", "LARGE", "SMALL"), lambda i: i == 1),
    **dict.fromkeys(("SUMIFS", "AVERAGEIFS", "MINIFS", "MAXIFS"), lambda i: i > 1 and i % 2 == 0),
}
# Which arguments are computed as arrays in every formula.
WHOLE = {"LOOKUP": (1, 2), "MATCH": (1,), "INDEX": (0,)}


# --- values --------------------------------------------------------------------


def sound(v):
  """The value itself; an error is raised."""
  if isinstance(v, Bad):
    raise v.with_traceback(None)  # it stays with its cell and may be raised often
  return v


def number(v):
  if sound(v) is None:
    return 0.0
  if isinstance(v, str):
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", v.strip())
    if re.fullmatch(r"[+-]?\$?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?%?", text):
      return float(text.rstrip("%").replace("$", "")) / (100 if text.endswith("%") else 1)
    raise Bad("#VALUE!", "%r is a text" % v[:40])
  return float(v)


def text_of(v):
  if sound(v) is None:
    return ""
  if isinstance(v, bool):
    return "TRUE" if v else "FALSE"
  if isinstance(v, str):
    return v
  v = float(v)
  if v == int(v) and abs(v) < 1e20:
    return str(int(v))
  out = "%.15g" % v
  if "e-" in out and len(plain := format(decimal.Decimal(out), "f")) <= 20:
    return plain
  if "e" in out:
    mantissa, power = out.split("e")
    out = "%sE%s%02d" % (mantissa, power[0] if power[0] in "+-" else "+", abs(int(power)))
  return out


def truth(v):
  if isinstance(sound(v), str):
    if v.upper() in ("TRUE", "FALSE"):
      return v.upper() == "TRUE"
    raise Bad("#VALUE!", "%r is a text" % v[:40])
  return bool(v)


def order(a, b):
  """-1, 0 or 1. Numbers stand before texts, and texts before TRUE and FALSE."""
  sound(a), sound(b)
  if a is None:
    a = "" if isinstance(b, str) else False if isinstance(b, bool) else 0.0
  if b is None:
    b = "" if isinstance(a, str) else False if isinstance(a, bool) else 0.0
  kind = lambda v: 2 if isinstance(v, bool) else 1 if isinstance(v, str) else 0
  if kind(a) != kind(b):
    return -1 if kind(a) < kind(b) else 1
  if isinstance(a, str):
    a, b = a.lower(), b.lower()
  elif kind(a) == 0 and a != b and abs(a - b) <= 1e-15 * max(abs(a), abs(b)) * 4:
    return 0  # equal in the 15 digits that a sheet compares
  return (a > b) - (a < b)


def rounded(x, digits, how):
  if not math.isfinite(x):
    raise Bad("#NUM!")
  digits = int(digits)
  if abs(digits) > 300:
    return x if digits > 0 else 0.0
  d = decimal.Decimal(repr(float("%.15g" % x)))
  with decimal.localcontext() as ctx:
    ctx.prec = 400
    return float(d.quantize(decimal.Decimal(1).scaleb(-digits), rounding=how))


def finite(x):
  if isinstance(x, complex) or not math.isfinite(x):
    raise Bad("#NUM!")
  return x


# --- a formula as a tree ----------------------------------------------------------

_TOKEN = re.compile(r"""\s*(?:
    (?P<str>"(?:[^"]|"")*")
  | (?P<err>\#(?:N/A|REF!|VALUE!|DIV/0!|NAME\?|NUM!|NULL!))
  | (?P<ref>(?:(?:'(?:[^']|'')+'|[A-Za-z_\u0080-\uffff][\w.\u0080-\uffff]*)!)?
      (?:\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6}(?::\$?[A-Za-z]{1,3}\$?[1-9]\d{0,6})?|\$?[A-Za-z]{1,3}:\$?[A-Za-z]{1,3}|\$?[1-9]\d*:\$?[1-9]\d*)
      (?![\w.(!\[]))
  | (?P<num>(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)
  | (?P<name>(?:(?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)?[A-Za-z_\\\u0080-\uffff][\w.\\\u0080-\uffff]*)
  | (?P<op><>|<=|>=|[-+*/^&=<>%(),;{}:@])
)""", re.X)


def column(letters):
  n = 0
  for c in letters.upper():
    n = n * 26 + ord(c) - 64
  return n


def letters(n):
  out = ""
  while n:
    n, r = divmod(n - 1, 26)
    out = chr(65 + r) + out
  return out


class Parser:

  def __init__(self, text):
    self.tokens, at = [], 0
    text = re.sub(r"^\s*=?\s*", "", text)
    while at < len(text):
      m = _TOKEN.match(text, at)
      if not m:
        raise Unknown("cannot read %r" % text[at:at + 20])
      self.tokens.append((m.lastgroup, m[m.lastgroup]))
      at = m.end()
      while text[at:at + 1].isspace():
        at += 1
    self.at = 0

  def peek(self):
    return self.tokens[self.at] if self.at < len(self.tokens) else ("end", "")

  def take(self, *ops):
    kind, text = self.peek()
    if kind == "op" and text in ops:
      self.at += 1
      return text
    return None

  def need(self, op):
    if not self.take(op):
      raise Unknown("%r expected in the formula" % op)

  def whole(self):
    tree = self.compare()
    if self.peek()[0] != "end":
      raise Unknown("cannot read %r" % self.peek()[1])
    return tree

  def chain(self, below, *ops):
    tree = below()
    while op := self.take(*ops):
      tree = ("bin", op, tree, below())
    return tree

  def compare(self):
    return self.chain(self.joined, "=", "<>", "<=", ">=", "<", ">")

  def joined(self):
    return self.chain(self.sum, "&")

  def sum(self):
    return self.chain(self.product, "+", "-")

  def product(self):
    return self.chain(self.power, "*", "/")

  def power(self):
    return self.chain(self.unary, "^")

  def unary(self):
    if op := self.take("-", "+", "@"):
      return ("neg", self.unary()) if op == "-" else ("pos", self.unary())
    tree = self.primary()
    while self.take("%"):
      tree = ("pct", tree)
    return tree

  def primary(self):
    kind, text = self.peek()
    self.at += 1
    if kind == "num":
      return ("val", float(text))
    if kind == "str":
      return ("val", text[1:-1].replace('""', '"'))
    if kind == "err":
      return ("val", Bad(text))
    if kind == "ref":
      tree = self.reference(text)
      if self.peek() == ("op", ":"):
        raise Unknown("a range between computed cells")
      return tree
    if kind == "name":
      if self.take("("):
        args = []
        if not self.take(")"):
          while True:
            args.append(("none",) if self.peek() in (("op", ","), ("op", ")")) else self.compare())
            if self.take(")"):
              break
            self.need(",")
        return ("call", re.sub(r"^(?:_xlfn\.|_xlws\.)+", "", text, flags=re.I).upper(), args)
      if text.upper() in ("TRUE", "FALSE"):
        return ("val", text.upper() == "TRUE")
      return ("name", text)
    if (kind, text) == ("op", "("):
      tree = self.compare()
      self.need(")")
      return tree
    if (kind, text) == ("op", "{"):
      rows = [[]]
      while True:
        sign = self.take("-", "+")
        rows[-1].append(self.primary()[1])
        if sign == "-":
          rows[-1][-1] = -number(rows[-1][-1])
        if self.take("}"):
          return ("array", rows)
        if self.take(";"):
          rows.append([])
        else:
          self.need(",")
    raise Unknown("cannot read %r" % text)

  @staticmethod
  def reference(text):
    sheet, _, cells = text.rpartition("!")
    sheet = sheet[1:-1].replace("''", "'") if sheet.startswith("'") else sheet
    first, _, last = cells.replace("$", "").partition(":")
    a, b = (re.fullmatch(r"([A-Za-z]*)(\d*)", part) for part in (first, last or first))
    r1, r2 = int(a[2] or 1), int(b[2] or LAST_ROW)
    c1, c2 = column(a[1]) or 1, column(b[1]) or LAST_COL
    return ("ref", sheet, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2))


_CELL = re.compile(r"""("(?:[^"]|"")*"|'(?:[^']|'')+'!?)|(?<![\w.$])(\$?)([A-Za-z]{1,3})(\$?)([1-9]\d{0,6})(?![\w.(!])""")


def moved(text, down, right):
  """A shared formula as it reads `down` rows below and `right` columns beside its first cell."""

  def cell(m):
    if m[1]:  # a text or a sheet's name
      return m[0]
    return m[2] + (m[3] if m[2] else letters(column(m[3]) + right)) + m[4] + (m[5] if m[4] else str(int(m[5]) + down))

  return _CELL.sub(cell, text)


# --- functions ---------------------------------------------------------------------


def flat(args):
  """Each value of the arguments, with whether it stood in a cell."""
  for a in args:
    if isinstance(a, Area):
      a = a.rows()
    if isinstance(a, list):
      for row in a:
        for v in row:
          yield v, True
    else:
      yield a, False


def numbers(args):
  """What SUM and the like add: a text or TRUE in a cell does not count, but one that was typed in does."""
  out = []
  for v, in_cell in flat(args):
    if in_cell:
      if isinstance(sound(v), (int, float)) and not isinstance(v, bool):
        out.append(float(v))
    elif v is not None:
      out.append(number(v))
  return out


def pattern(text):
  """A text with the wildcards * and ?, as a regular expression; None without any."""
  if not re.search(r"[*?~]", text):
    return None
  out = re.sub(r"~([*?~])|(\*)|(\?)|([^*?~]+|~)", lambda m: re.escape(m[1]) if m[1] else ".*" if m[2] else "." if m[3] else re.escape(m[4]), text)
  return re.compile(out, re.I | re.S)


def as_number(v):
  """A number, or a text that reads as one; None for all else."""
  try:
    return None if v is None or isinstance(v, bool) or v == "" else number(v)
  except Bad:
    return None


def matcher(want):
  """The test of a criterion such as ">=5", "<>x" or "abc*"."""
  if isinstance(want, Area) or isinstance(want, list):
    raise Unknown("a range as a criterion")
  op = "="
  if isinstance(want, str):
    m = re.match(r"<>|<=|>=|=|<|>", want)
    op, want = (m[0], want[m.end():]) if m else ("=", want)
    typed = bool(m)
    try:
      want = number(want) if want.strip() else want
    except Bad:
      want = {"TRUE": True, "FALSE": False}.get(want.upper(), want)
  else:
    typed = False
  if want is None:
    want = 0.0
  like = pattern(want) if isinstance(want, str) and op in ("=", "<>") else None

  def test(v):
    if isinstance(v, Bad):
      return False
    if want == "" and isinstance(want, str):
      empty = v is None or v == "" and not typed
      return empty if op == "=" else not empty if op == "<>" else False
    if isinstance(want, str):
      same = isinstance(v, str) and (like.fullmatch(v) is not None if like else v.lower() == want.lower())
    elif isinstance(want, bool):
      same = isinstance(v, bool) and v == want
    else:
      same = as_number(v) is not None and order(as_number(v), want) == 0
    if op == "=":
      return same
    if op == "<>":
      return not same
    if v is None or isinstance(v, str) != isinstance(want, str) or isinstance(v, bool) != isinstance(want, bool):
      return False
    sign = order(v, want)
    return {"<": sign < 0, "<=": sign <= 0, ">": sign > 0, ">=": sign >= 0}[op]

  return test


def chosen(pairs, values=None):
  """The values where every (range, criterion) of `pairs` holds, and how many empty cells behind the sheet's end do too."""
  if len(pairs) % 2 or not pairs or not all(isinstance(a, Area) for a in pairs[::2]):
    raise Unknown("criteria without a range")
  tests = [(a, matcher(w)) for a, w in zip(pairs[::2], pairs[1::2])]
  rows, cols = tests[0][0].size()
  if any(a.size() != (rows, cols) for a, _ in tests):
    raise Bad("#VALUE!")
  used, cells = [a.cut() for a, _ in tests], rows * cols
  rows = max(a.r2 - a.r1 for a in used) + 1
  cols = max(a.c2 - a.c1 for a in used) + 1
  book, target = tests[0][0].book, values or tests[0][0]
  out = []
  for r in range(rows):
    for c in range(cols):
      if all(test(book.value(a.sheet, a.r1 + r, a.c1 + c)) for a, test in tests):
        out.append(book.value(target.sheet, target.r1 + r, target.c1 + c))
  return out, cells - rows * cols if all(test(None) for _, test in tests) else 0


def mean(values):
  if not values:
    raise Bad("#DIV/0!")
  return math.fsum(values) / len(values)


def variance(values, less):
  if len(values) <= less:
    raise Bad("#DIV/0!")
  m = mean(values)
  return math.fsum((v - m) ** 2 for v in values) / (len(values) - less)


def table(v):
  v = v.rows() if isinstance(v, Area) else v
  return v if isinstance(v, list) else [[v]]


def one(v, key=None):
  """An argument where a single value is wanted; of a row or column it is the cell that lies level with the formula."""
  if isinstance(v, Area):
    rows, cols = v.size()
    if (rows, cols) == (1, 1):
      return v.book.value(v.sheet, v.r1, v.c1)
    if key and cols == 1 and v.r1 <= key[1] <= v.r2:
      return v.book.value(v.sheet, key[1], v.c1)
    if key and rows == 1 and v.c1 <= key[2] <= v.c2:
      return v.book.value(v.sheet, v.r1, key[2])
    raise Bad("#VALUE!", "a range where one value is wanted")
  if isinstance(v, list):
    if len(v) == 1 and len(v[0]) == 1:
      return v[0][0]
    raise Unknown("an array where one value is wanted")
  return v


def many(v, array):
  """Whether a function that takes one value here is to be worked out for each: of
  cells only where the formula is computed as an array, as in SUMPRODUCT."""
  return isinstance(v, list) and (len(v), len(v[0])) != (1, 1) or array and isinstance(v, Area) and v.size() != (1, 1)


def find(want, line, kind):
  """The place of `want` in a list, as MATCH counts it (from 0)."""
  want = 0.0 if sound(want) is None else want
  same = lambda v: v is not None and isinstance(v, str) == isinstance(want, str) and isinstance(v, bool) == isinstance(want, bool)
  if kind == 0:
    like = pattern(want) if isinstance(want, str) else None
    for i, v in enumerate(line):
      if not isinstance(v, Bad) and same(v) and (like.fullmatch(v) if like else order(v, want) == 0):
        return i
    raise Bad("#N/A", "%r is not in the list" % (want,))
  best = None
  for i, v in enumerate(line):  # sorted, so the last that is not beyond it
    if isinstance(v, Bad) or not same(v):
      continue
    if order(v, want) * kind > 0:
      break
    best = i
  if best is None:
    raise Bad("#N/A")
  return best


def looked_up(want, cells, index, near, across):
  cells = table(cells)
  if across:
    cells = [list(row) for row in zip(*cells)]
  index = int(number(index))
  if index < 1:
    raise Bad("#VALUE!")
  if index > len(cells[0]):
    raise Bad("#REF!")
  return cells[find(want, [row[0] for row in cells], 1 if near else 0)][index - 1]


def shown(v, form):
  """TEXT() for the plain number formats."""
  if isinstance(v, str):
    return v
  x = number(v)
  if re.fullmatch(r"(?i)general|@?", form):
    return text_of(v) if form else ""
  if re.fullmatch(r"(?i)(?:yyyy|yy|m{1,4}|d{1,4}|[-/., ])+", form) and re.search(r"(?i)[ymd]", form):
    d = day(x)
    names = {"yyyy": "%d" % d.year, "yy": "%02d" % (d.year % 100), "mmmm": MONTHS[d.month - 1], "mmm": MONTHS[d.month - 1][:3], "mm": "%02d" % d.month,
             "m": "%d" % d.month, "dddd": DAYS[d.weekday()], "ddd": DAYS[d.weekday()][:3], "dd": "%02d" % d.day, "d": "%d" % d.day}
    return re.sub(r"(?i)yyyy|yy|m+|d+", lambda q: names[q[0].lower()], form)
  m = re.fullmatch(r'((?:"[^"]*"|[$ (+])*)([#0,]*[#0])(?:\.(0*#*))?(%?)((?:"[^"]*"|[ )/a-zA-Z]|\\.)*)', form)
  if not m or re.search(r"(?i)(?<!\\)[ymdhse]", re.sub(r'"[^"]*"', "", m[5])):
    raise Unknown("the format %r" % form)
  digits = len(m[3] or "")
  x = rounded(x * (100 if m[4] else 1), digits, decimal.ROUND_HALF_UP)
  whole, _, part = ("%.*f" % (digits, abs(x))).partition(".")
  whole = whole.zfill(m[2].replace(",", "").count("0"))
  if "0" not in m[2]:
    whole = whole.lstrip("0")
  if "," in m[2]:
    whole = re.sub(r"(?<=\d)(?=(\d{3})+$)", ",", whole)
  must = (m[3] or "").count("0")
  part = part[:must] + part[must:].rstrip("0")
  plain = lambda s: re.sub(r'"([^"]*)"|\\(.)', lambda q: q[1] if q[1] is not None else q[2], s)
  return ("-" if x < 0 else "") + plain(m[1]) + whole + ("." + part if part else "") + m[4] + plain(m[5])


def day(v):
  x = number(v)
  if x < 0:
    raise Bad("#NUM!")
  return DAY_0 + datetime.timedelta(days=math.floor(x))


def serial(d):
  return float((datetime.datetime(d.year, d.month, d.day) - DAY_0).days)


def months(d, n):
  m = d.year * 12 + d.month - 1 + int(n)
  last = (datetime.datetime(m // 12 + (m % 12 == 11), (m + 1) % 12 + 1, 1) - datetime.timedelta(days=1)).day
  return datetime.datetime(m // 12, m % 12 + 1, min(d.day, last)), last


def payment(rate, periods, now, later=0.0, early=0.0):
  if not periods:
    raise Bad("#NUM!")
  if not rate:
    return -(now + later) / periods
  grown = (1 + rate) ** periods
  return -rate * (now * grown + later) / ((1 + rate * (1 if early else 0)) * (grown - 1))


def worth(rate, periods, pay, other=0.0, early=0.0, now=True):
  """PV, or FV with now=False."""
  grown = (1 + rate) ** periods
  paid = pay * periods if not rate else pay * (1 + rate * (1 if early else 0)) * (grown - 1) / rate
  return -(other + paid) / grown if now else -(other * grown + paid)


UP, DOWN, HALF = decimal.ROUND_UP, decimal.ROUND_DOWN, decimal.ROUND_HALF_UP


def step(x, by, up):
  """CEILING and FLOOR: the next multiple of `by`."""
  if not by:
    return 0.0
  if x > 0 > by:
    raise Bad("#NUM!")
  n = float("%.15g" % (x / by))
  return finite((math.ceil(n) if up else math.floor(n)) * by)


def step_math(x, by=1.0, mode=0.0, up=True):
  by = abs(by)
  if not by:
    return 0.0
  n = float("%.15g" % (x / by))
  if x < 0 and mode:
    up = not up
  return (math.ceil(n) if up else math.floor(n)) * by


def log(x, base=10.0):
  if x <= 0 or base <= 0:
    raise Bad("#NUM!")
  if base == 1:
    raise Bad("#DIV/0!")
  return math.log10(x) if base == 10 else math.log(x) / math.log(base)


def power(a, b):
  if a == 0 and b == 0:
    raise Bad("#NUM!")
  if a == 0 and b < 0:
    raise Bad("#DIV/0!")
  try:
    return finite(a ** b)
  except OverflowError:
    raise Bad("#NUM!") from None


def divided(a, b):
  if not b:
    raise Bad("#DIV/0!")
  return finite(a / b)


def root(f, x, ok):
  if not ok:
    raise Bad("#NUM!")
  return f(x)


# functions of plain numbers
MATH = {
    "ABS": abs, "SQRT": lambda x: root(math.sqrt, x, x >= 0), "EXP": lambda x: finite(math.exp(x)) if x < 709.78 else power(-1, 0.5),
    "LN": lambda x: root(math.log, x, x > 0), "LOG": log, "LOG10": lambda x: log(x), "POWER": power, "PI": lambda: math.pi,
    "MOD": lambda a, b: a - b * math.floor(float("%.15g" % divided(a, b))), "INT": lambda x: float(math.floor(x)),
    "TRUNC": lambda x, n=0.0: rounded(x, n, DOWN), "ROUND": lambda x, n: rounded(x, n, HALF), "ROUNDUP": lambda x, n: rounded(x, n, UP),
    "ROUNDDOWN": lambda x, n: rounded(x, n, DOWN), "MROUND": lambda x, by: rounded(divided(x, by), 0, HALF) * by if by else 0.0,
    "CEILING": lambda x, by: step(x, by, True), "FLOOR": lambda x, by: step(x, by, False) if by else divided(x, by),
    "CEILING.MATH": step_math, "FLOOR.MATH": lambda x, by=1.0, mode=0.0: step_math(x, by, mode, False),
    "SIGN": lambda x: float((x > 0) - (x < 0)), "SIN": math.sin, "COS": math.cos, "TAN": math.tan, "ATAN": math.atan,
    "ASIN": lambda x: root(math.asin, x, abs(x) <= 1), "ACOS": lambda x: root(math.acos, x, abs(x) <= 1),
    "ATAN2": lambda x, y: math.atan2(y, x) if x or y else divided(1, 0), "SINH": math.sinh, "COSH": math.cosh, "TANH": math.tanh,
    "RADIANS": math.radians, "DEGREES": math.degrees, "QUOTIENT": lambda a, b: float(math.trunc(divided(a, b))),
    "NPER": lambda rate, pay, now, later=0.0, early=0.0: divided(-(now + later), pay) if not rate else (
        log(divided(pay * (1 + rate * early) - later * rate, pay * (1 + rate * early) + now * rate), math.e) / math.log(1 + rate)),
    "PMT": payment, "PV": worth, "FV": lambda *a: worth(*a, now=False) if len(a) == 5 else worth(*a, *[0.0] * (5 - len(a)), now=False),
}

# functions of all the numbers in their arguments
SETS = {
    "SUM": math.fsum, "PRODUCT": lambda v: math.prod(v) if v else 0.0, "SUMSQ": lambda v: math.fsum(x * x for x in v), "AVERAGE": mean,
    "MIN": lambda v: min(v, default=0.0), "MAX": lambda v: max(v, default=0.0), "COUNT": None,
    "MEDIAN": lambda v: mean(sorted(v)[(len(v) - 1) // 2:len(v) // 2 + 1]) if v else power(0, 0),
    "STDEV": lambda v: math.sqrt(variance(v, 1)), "STDEV.S": lambda v: math.sqrt(variance(v, 1)), "VAR": lambda v: variance(v, 1),
    "VAR.S": lambda v: variance(v, 1), "STDEVP": lambda v: math.sqrt(variance(v, 0)), "STDEV.P": lambda v: math.sqrt(variance(v, 0)),
    "VARP": lambda v: variance(v, 0), "VAR.P": lambda v: variance(v, 0),
}


class Book:
  """A workbook's cells and formulas, and the values computed for them."""

  def __init__(self, data):
    self.data = data
    self.zip = zipfile.ZipFile(io.BytesIO(data))
    names = set(self.zip.namelist())
    top = ElementTree.fromstring(self.zip.read("xl/workbook.xml"))
    links = {e.get("Id"): e.get("Target") for e in ElementTree.fromstring(self.zip.read("xl/_rels/workbook.xml.rels"))}
    self.parts, self.sheets, self.titles = {}, [], {}  # sheet name in lower case -> its part, -> as it is written; the names in order
    for e in top.iter(MAIN + "sheet"):
      target = links.get(e.get(REL)) or ""
      part = target.lstrip("/") if target.startswith("/") else "xl/" + target
      if part in names and "worksheets/" in part:
        self.parts[e.get("name").lower()] = part
      self.sheets.append(e.get("name").lower())
      self.titles[self.sheets[-1]] = e.get("name")
    self.names = {(self.sheets[int(e.get("localSheetId"))] if e.get("localSheetId") else "", e.get("name").lower()): e.text or ""
                  for e in top.iter(MAIN + "definedName")}
    shared = []
    if "xl/sharedStrings.xml" in names:
      for item in ElementTree.fromstring(self.zip.read("xl/sharedStrings.xml")).iter(MAIN + "si"):
        shared.append("".join(t.text or "" for t in item.iter(MAIN + "t") if t is not None))
    self.cells, self.formulas, self.ends, self.done, self.busy, self.arrays = {}, {}, {}, {}, set(), set()
    self.reached = None  # where a chain of formulas was too long for one go
    for sheet, part in self.parts.items():
      self.read(sheet, part, shared)

  def read(self, sheet, part, shared):
    row = col = rows = cols = 0
    masters = {}
    for r in ElementTree.fromstring(self.zip.read(part)).iter(MAIN + "row"):
      row, col = int(r.get("r") or row + 1), 0
      for c in r.iter(MAIN + "c"):
        place = re.fullmatch(r"([A-Z]+)(\d+)", c.get("r") or "")
        col = column(place[1]) if place else col + 1
        rows, cols, key = max(rows, row), max(cols, col), (sheet, row, col)
        kind, v, f = c.get("t"), c.find(MAIN + "v"), c.find(MAIN + "f")
        text = v.text if v is not None else None
        if kind == "inlineStr":
          value = "".join(t.text or "" for t in c.iter(MAIN + "t"))
        elif text is None:
          value = None
        elif kind == "s":
          value = shared[int(text)]
        elif kind == "b":
          value = text.strip() == "1"
        elif kind == "e":
          value = Bad(text)
        elif kind in ("str", "d"):
          value = text
        else:
          value = float(text)
        self.cells[key] = value
        if f is not None:
          formula, number_of = f.text or "", f.get("si")
          if f.get("t") == "shared" and formula:
            masters[number_of] = (formula, row, col)
          elif f.get("t") == "shared" and number_of in masters:
            first, r0, c0 = masters[number_of]
            formula = moved(first, row - r0, col - c0)
          if f.get("t") == "array" and f.get("ref", "").partition(":")[2] in ("", c.get("r")):
            self.arrays.add(key)
          elif f.get("t") in ("array", "dataTable"):
            formula = ""
          self.formulas[key] = formula or None
    self.ends[sheet] = (max(rows, 1), max(cols, 1))

  def value(self, sheet, row, col):
    """A cell's value. Raises Unknown where it hangs on what cannot be computed."""
    key = (sheet, row, col)
    if key not in self.formulas:
      return self.cells.get(key)
    if key not in self.done:
      if key in self.busy:
        raise Unknown("it refers to itself")
      self.busy.add(key)
      try:
        self.done[key] = self.computed(self.formulas[key], key)
      except (Bad, Unknown) as exc:
        self.done[key] = exc
      except (OverflowError, ZeroDivisionError):
        self.done[key] = Bad("#NUM!")
      except RecursionError:
        self.reached = self.reached or key
        raise
      finally:
        self.busy.discard(key)
    if isinstance(self.done[key], Unknown):
      raise self.done[key].with_traceback(None)
    return self.done[key]

  def computed(self, formula, key):
    if formula is None:
      raise Unknown("an array formula over several cells")
    v = sound(one(self.eval(Parser(formula).whole(), key, key in self.arrays), key))
    if isinstance(v, str) and NOT_XML.search(v):
      raise Unknown("its text holds a character that a workbook cannot keep")
    return 0.0 if v is None else finite(v) if isinstance(v, float) else v

  def compute(self, seconds=math.inf):
    """All the formulas: their values, and why some cannot be computed here (in the time)."""
    values, why, end = {}, {}, time.monotonic() + seconds
    for first in self.formulas:
      todo = [first]  # each one hangs on the next: a long chain is computed from where the last go ended
      while todo:
        if time.monotonic() > end:
          return values, {**why, **{k: "there was no time for it" for k in self.formulas if k not in values and k not in why}}
        key, self.reached = todo[-1], None
        try:
          values[key] = self.value(*key)
        except Unknown as exc:
          why[key] = str(exc)
        except RecursionError:
          if self.reached != key:
            self.busy.add(key)
            todo.append(self.reached)
            continue
          self.done[key] = Unknown("it is too long")
          why[key] = "it is too long"
        todo.pop()
        self.busy.difference_update(todo[-1:])
    return values, why

  def eval(self, tree, key, array=False):
    """The value of a formula's part: one value, an Area, or rows of values."""
    kind = tree[0]
    if kind == "val":
      return tree[1]
    if kind == "none":
      return None
    if kind == "array":
      return tree[1]
    if kind == "ref":
      sheet = tree[1].lower() or key[0]
      if sheet not in self.parts:
        raise Unknown("the sheet or file %r" % tree[1]) if "[" in sheet or sheet in self.sheets else Bad("#REF!", "there is no sheet %r" % tree[1])
      return Area(self, sheet, *tree[2:])
    if kind == "name":
      sheet, _, name = tree[1].lower().rpartition("!")
      text = self.names.get((sheet.strip("'") or key[0], name), self.names.get(("", name)))
      if text is None:
        raise Bad("#NAME?", "there is no name %r" % tree[1]) if re.fullmatch(r"[a-z_]\w*", name) else Unknown("the name %r" % tree[1])
      return self.eval(Parser(text).whole(), key, array)
    if kind == "call":
      return self.call(tree[1], tree[2], key, array)
    sides = [self.eval(t, key, array) for t in tree[2 if kind == "bin" else 1:]]
    if kind == "bin":
      work = lambda a, b: self.binary(tree[1], a, b)
    else:
      work = {"neg": lambda a: -number(a), "pos": lambda a: a, "pct": lambda a: number(a) / 100}[kind]
    if any(isinstance(s, list) or array and isinstance(s, Area) and s.size() != (1, 1) for s in sides):
      return self.spread(work, sides)
    return work(*[one(side, key) for side in sides])

  @staticmethod
  def spread(work, sides):
    """An operation on arrays, value by value."""
    sides = [table(s) for s in sides]
    rows, cols = max(len(s) for s in sides), max(len(s[0]) for s in sides)
    if any(len(s) not in (1, rows) or len(s[0]) not in (1, cols) for s in sides):
      raise Unknown("arrays of different sizes")

    def cell(r, c):
      try:
        return work(*(s[r if len(s) > 1 else 0][c if len(s[0]) > 1 else 0] for s in sides))
      except Bad as exc:
        return exc

    return [[cell(r, c) for c in range(cols)] for r in range(rows)]

  @staticmethod
  def binary(op, a, b):
    if op == "&":
      return text_of(a) + text_of(b)
    if op in ("=", "<>", "<", ">", "<=", ">="):
      sign = order(a, b)
      return {"=": sign == 0, "<>": sign != 0, "<": sign < 0, ">": sign > 0, "<=": sign <= 0, ">=": sign >= 0}[op]
    a, b = number(a), number(b)
    if op == "/":
      return divided(a, b)
    if op == "^":
      return power(a, b)
    out = a + b if op == "+" else a - b if op == "-" else a * b
    if op in "+-" and out and abs(out) < 1e-15 * max(abs(a), abs(b)):
      return 0.0  # as a sheet takes the last bits for nothing
    return finite(out)

  def call(self, name, args, key, array):
    count = len(args)
    if name in SINGLE:
      args, places = list(args), [i for i in range(count) if SINGLE[name](i) and args[i] != ("none",)]
      for i in places:
        try:
          args[i] = ("val", self.eval(args[i], key, array))
        except Bad as exc:
          args[i] = ("val", exc)
      if any(many(args[i][1], array) for i in places):
        for_each = lambda *values: self.call(name, [("val", values[places.index(i)]) if i in places else a for i, a in enumerate(args)], key, False)
        return self.spread(for_each, [args[i][1] for i in places])

    def get(i, other=None):
      if i >= count or args[i] == ("none",):
        return other
      return self.eval(args[i], key, array or i in WHOLE.get(name, ()))

    def single(i, other=None):
      v = get(i, other)
      if many(v, array):
        raise Unknown("%s of an array" % name)
      return one(v, key)

    # those that look at only some of their arguments
    if name == "IF":
      test = get(0)
      if isinstance(test, list) or array and isinstance(test, Area) and test.size() != (1, 1):
        return self.spread(lambda t, a, b: a if truth(t) else b, [test, get(1, True if count < 2 else 0.0), get(2, False if count < 3 else 0.0)])
      yes = truth(one(test, key))
      return get(1, 0.0) if yes else get(2, 0.0 if count > 2 else False)
    if name in ("IFERROR", "IFNA"):
      try:
        v = get(0)
        if array and isinstance(v, (list, Area)):
          return self.spread(lambda a, b: b if isinstance(a, Bad) and (name == "IFERROR" or a.args[0] == "#N/A") else a, [v, get(1, 0.0)])
        v = sound(one(v, key))
        return 0.0 if v is None else v
      except Bad as exc:
        if name == "IFNA" and exc.args[0] != "#N/A":
          raise
        return get(1, 0.0)
    if name in ("ISERROR", "ISERR", "ISNA"):
      try:
        v = single(0)
      except Bad as exc:
        v = exc
      return isinstance(v, Bad) and (name == "ISERROR" or (v.args[0] == "#N/A") == (name == "ISNA"))
    if name == "IFS":
      for i in range(0, count - 1, 2):
        if truth(single(i)):
          return get(i + 1)
      raise Bad("#N/A")
    if name == "SWITCH":
      want = single(0)
      for i in range(1, count - 1, 2):
        if order(want, single(i)) == 0:
          return get(i + 1)
      if count % 2 == 0:
        return get(count - 1)
      raise Bad("#N/A")
    if name == "CHOOSE":
      i = int(number(single(0)))
      if not 0 < i < count:
        raise Bad("#VALUE!")
      return get(i)

    # those that want to know where their arguments stand
    if name in ("ROW", "COLUMN"):
      if not count:
        return float(key[1 if name == "ROW" else 2])
      a = get(0)
      if not isinstance(a, Area):
        raise Unknown("%s of an array" % name)
      if many(a, array):
        a = a.cut()
        return [[float(r)] for r in range(a.r1, a.r2 + 1)] if name == "ROW" else [[float(c) for c in range(a.c1, a.c2 + 1)]]
      return float(a.r1 if name == "ROW" else a.c1)
    if name == "OFFSET":
      a = get(0)
      if not isinstance(a, Area):
        raise Bad("#VALUE!")
      r, c = a.r1 + int(number(single(1, 0.0))), a.c1 + int(number(single(2, 0.0)))
      rows, cols = int(number(single(3, a.size()[0]))), int(number(single(4, a.size()[1])))
      if r < 1 or c < 1 or rows < 1 or cols < 1:
        raise Bad("#REF!")
      return Area(self, a.sheet, r, c, r + rows - 1, c + cols - 1)
    if name == "INDIRECT" and count == 1:
      return self.eval(Parser(text_of(single(0))).whole(), key, array)
    if name in ("ROWS", "COLUMNS"):
      a = get(0)
      size = a.size() if isinstance(a, Area) else (len(table(a)), len(table(a)[0]))
      return float(size[name == "COLUMNS"])

    if name == "SUMPRODUCT":
      tables = [table(self.eval(a, key, True)) for a in args]
      size = (len(tables[0]), len(tables[0][0]))
      if any((len(t), len(t[0])) != size for t in tables):
        whole = [self.eval(a, key, True) for a in args]
        if not all(isinstance(a, Area) and a.size() == whole[0].size() for a in whole):
          raise Bad("#VALUE!")
        size = (max(len(t) for t in tables), max(len(t[0]) for t in tables))  # the ends of whole columns were cut
      total = []
      for r in range(size[0]):
        for c in range(size[1]):
          line = [sound(t[r][c]) if r < len(t) and c < len(t[0]) else None for t in tables]
          total.append(math.prod(float(v) if isinstance(v, (int, float)) and (count == 1 or not isinstance(v, bool)) else 0.0 for v in line))
      return math.fsum(total)
    if name in SETS and name != "COUNT":
      return float(SETS[name](numbers([self.eval(a, key, array) for a in args if a != ("none",)])))
    if name in MATH:
      if array and any(isinstance(get(i), (list, Area)) for i in range(count)):
        return self.spread(lambda *a: MATH[name](*map(number, a)), [get(i, 0.0) for i in range(count)])
      try:
        return float(MATH[name](*(number(single(i)) for i in range(count))))
      except TypeError:
        raise Unknown("%s with %d arguments" % (name, count)) from None
    if name in ("AND", "OR", "XOR"):
      seen = []
      for v, in_cell in flat([self.eval(a, key, array) for a in args]):
        if sound(v) is not None and not (in_cell and isinstance(v, str)):
          seen.append(truth(v))
      if not seen:
        raise Bad("#VALUE!")
      return all(seen) if name == "AND" else any(seen) if name == "OR" else sum(seen) % 2 == 1
    if name == "NOT":
      return not truth(single(0))
    if name in ("TRUE", "FALSE"):
      return name == "TRUE"
    if name == "NA":
      raise Bad("#N/A")
    if name in ("ISBLANK", "ISNUMBER", "ISTEXT", "ISNONTEXT", "ISLOGICAL"):
      test = {"ISBLANK": lambda v: v is None, "ISNUMBER": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
              "ISTEXT": lambda v: isinstance(v, str), "ISNONTEXT": lambda v: not isinstance(v, str), "ISLOGICAL": lambda v: isinstance(v, bool)}[name]
      try:
        v = get(0)
        if array and isinstance(v, (list, Area)):
          return self.spread(test, [v])
        return test(one(v, key))
      except Bad:
        return name == "ISNONTEXT"
    if name in ("N", "T"):
      v = sound(single(0))
      return (v if isinstance(v, str) else "") if name == "T" else (0.0 if isinstance(v, str) or v is None else float(v))

    if name in ("COUNT", "COUNTA", "COUNTBLANK"):
      if name == "COUNTBLANK":
        a = get(0)
        rows, cols = a.size()
        return float(rows * cols - sum(v is not None and v != "" for v, _ in flat([a])))
      seen = []
      for i in range(count):
        try:
          seen += flat([get(i)])
        except Bad as exc:  # an error is counted by COUNTA and passed over by COUNT
          seen.append((exc, False))
      if name == "COUNTA":
        return float(sum(v is not None for v, _ in seen))
      return float(sum(isinstance(v, (int, float)) and not isinstance(v, bool) or not in_cell and (isinstance(v, bool) or as_number(v) is not None)
                       for v, in_cell in seen))
    if name in ("COUNTIF", "COUNTIFS"):
      hits, behind = chosen([get(i) if i % 2 == 0 else single(i) for i in range(count)])
      return float(len(hits) + behind)
    if name in ("SUMIF", "AVERAGEIF"):
      hits = numbers([[chosen([get(0), single(1)], get(2))[0]]])
      return math.fsum(hits) if name == "SUMIF" else mean(hits)
    if name in ("SUMIFS", "AVERAGEIFS", "MINIFS", "MAXIFS"):
      target = get(0)
      if isinstance(target, Area) and isinstance(get(1), Area) and target.size() != get(1).size():
        raise Bad("#VALUE!")
      hits = numbers([[chosen([get(i) if i % 2 else single(i) for i in range(1, count)], target)[0]]])
      return {"SUMIFS": math.fsum, "AVERAGEIFS": mean, "MINIFS": lambda v: min(v, default=0.0), "MAXIFS": lambda v: max(v, default=0.0)}[name](hits)
    if name in ("LARGE", "SMALL"):
      values, k = sorted(numbers([get(0)]), reverse=name == "LARGE"), math.ceil(number(single(1)))
      if not 0 < k <= len(values):
        raise Bad("#NUM!")
      return values[k - 1]
    if name in ("RANK", "RANK.EQ"):
      x, values, up = number(single(0)), numbers([get(1)]), number(single(2, 0.0))
      if x not in values:
        raise Bad("#N/A")
      return 1.0 + sum(v < x if up else v > x for v in values)
    if name == "SUBTOTAL":
      which = {1: "AVERAGE", 2: "COUNT", 3: "COUNTA", 4: "MAX", 5: "MIN", 6: "PRODUCT", 9: "SUM"}.get(int(number(single(0))) % 100)
      if not which or any(re.search(r"(?i)subtotal\s*\(", self.formulas.get((a.sheet, r, c)) or "") for a in map(get, range(1, count)) if isinstance(a, Area)
                          for r in range(a.cut().r1, a.cut().r2 + 1) for c in range(a.cut().c1, a.cut().c2 + 1)):
        raise Unknown("this SUBTOTAL")
      return self.call(which, args[1:], key, array)
    if name in ("PERCENTILE", "PERCENTILE.INC", "QUARTILE", "QUARTILE.INC"):
      values, k = sorted(numbers([get(0)])), number(single(1)) / (4 if name[0] == "Q" else 1)
      if not values or not 0 <= k <= 1:
        raise Bad("#NUM!")
      at = k * (len(values) - 1)
      low = int(at)
      return values[low] + (at - low) * (values[min(low + 1, len(values) - 1)] - values[low])
    if name in ("SLOPE", "INTERCEPT", "CORREL", "RSQ", "FORECAST", "FORECAST.LINEAR"):
      ys, xs = ([v for v, _ in flat([get(i)])] for i in ((1, 2) if name[0] == "F" else (0, 1)))
      if len(xs) != len(ys):
        raise Bad("#N/A")
      both = [(x, y) for x, y in zip(xs, ys) if all(isinstance(sound(v), float) for v in (x, y))]
      mx, my = mean([x for x, _ in both]), mean([y for _, y in both])
      sxy, sxx, syy = (math.fsum(terms) for terms in zip(*[((x - mx) * (y - my), (x - mx) ** 2, (y - my) ** 2) for x, y in both]))
      if name in ("CORREL", "RSQ"):
        r = divided(sxy, math.sqrt(sxx * syy))
        return r if name == "CORREL" else r * r
      slope = divided(sxy, sxx)
      return slope if name == "SLOPE" else my + slope * ((number(single(0)) if name[0] == "F" else 0.0) - mx)
    if name == "IRR":
      flows = numbers([get(0)])
      worth_at = lambda rate: math.fsum(v / (1 + rate) ** i for i, v in enumerate(flows))
      low, high = -0.99, 10.0
      if not flows or worth_at(low) * worth_at(high) > 0:
        raise Bad("#NUM!")
      for _ in range(200):
        middle = (low + high) / 2
        low, high = (middle, high) if worth_at(low) * worth_at(middle) > 0 else (low, middle)
      return low
    if name == "NPV":
      rate = number(single(0))
      return math.fsum(divided(v, (1 + rate) ** i) for i, v in enumerate(numbers([get(i) for i in range(1, count)]), 1))

    if name in ("VLOOKUP", "HLOOKUP"):
      return looked_up(single(0), get(1), single(2), truth(single(3, True if count < 4 else False)), name == "HLOOKUP")
    if name == "MATCH":
      cells = table(get(1))
      if len(cells) > 1 and len(cells[0]) > 1:
        raise Bad("#N/A")
      kind = number(single(2, 1.0 if count < 3 else 0.0))
      return 1.0 + find(single(0), cells[0] if len(cells) == 1 else [row[0] for row in cells], (kind > 0) - (kind < 0))
    if name == "INDEX":
      a = get(0)
      rows, cols = a.size() if isinstance(a, Area) else (len(table(a)), len(table(a)[0]))
      r, c = int(number(single(1, 0.0))), int(number(single(2, 0.0)))
      if count < 3 and rows == 1:
        r, c = 1, r
      if count > 3 or not 0 <= r <= rows or not 0 <= c <= cols:
        raise Unknown("INDEX with an area number") if count > 3 else Bad("#REF!")
      if (r == 0 and rows > 1) or (c == 0 and cols > 1):
        if not isinstance(a, Area):
          lines = table(a)[r - 1:r] if r else table(a)
          return [line[c - 1:c] if c else line for line in lines]
        return Area(self, a.sheet, a.r1 + r - 1 if r else a.r1, a.c1 + c - 1 if c else a.c1,
                    a.r1 + r - 1 if r else a.r2, a.c1 + c - 1 if c else a.c2)
      r, c = max(r, 1), max(c, 1)
      return self.value(a.sheet, a.r1 + r - 1, a.c1 + c - 1) if isinstance(a, Area) else table(a)[r - 1][c - 1]
    if name in ("LOOKUP", "XLOOKUP"):
      if name == "XLOOKUP" and (number(single(5, 1.0)) != 1 or number(single(4, 0.0)) != 0):
        raise Unknown("this form of %s" % name)
      line = lambda v: v[0] if len(v) == 1 else [row[0] for row in v] if len(v[0]) == 1 else None
      where, result = line(table(get(1))), line(table(get(2 if count > 2 else 1)))
      if where is None or result is None:
        raise Unknown("%s in a table" % name)
      try:
        i = find(single(0), where, 0 if name == "XLOOKUP" else 1)
      except Bad:
        if name == "XLOOKUP" and count > 3:
          return get(3)
        raise
      return result[i] if i < len(result) else None

    if name in ("CONCATENATE", "CONCAT"):
      return "".join(text_of(v) for v, _ in flat([get(i) for i in range(count)]))
    if name == "TEXTJOIN":
      parts = [text_of(v) for v, _ in flat([get(i) for i in range(2, count)])]
      return text_of(single(0)).join(p for p in parts if p or not truth(single(1)))
    if name in ("LEFT", "RIGHT", "MID", "REPT"):
      text, n = text_of(single(0)), int(number(single(1, 1.0)))
      if n < 0 or name == "MID" and n < 1:
        raise Bad("#VALUE!")
      return text[:n] if name == "LEFT" else text[len(text) - min(n, len(text)):] if name == "RIGHT" else text * n if name == "REPT" else (
          text[n - 1:n - 1 + int(number(single(2)))])
    if name in ("LEN", "UPPER", "LOWER", "TRIM", "VALUE"):
      v = single(0)
      return {"LEN": lambda: float(len(text_of(v))), "UPPER": lambda: text_of(v).upper(), "LOWER": lambda: text_of(v).lower(),
              "TRIM": lambda: re.sub(" +", " ", text_of(v)).strip(" "),
              "VALUE": lambda: number(v.replace(",", "").replace("$", "") if isinstance(v, str) and v.strip() else v if not isinstance(v, str) else "x")}[name]()
    if name == "SUBSTITUTE" and count == 3:
      old = text_of(single(1))
      return text_of(single(0)).replace(old, text_of(single(2))) if old else text_of(single(0))
    if name in ("FIND", "SEARCH"):
      what, text, start = text_of(single(0)), text_of(single(1)), int(number(single(2, 1.0)))
      if name == "SEARCH":
        like = pattern(what) or re.compile(re.escape(what), re.I)
        m = like.search(text, start - 1)
        i = m.start() if m else -1
      else:
        i = text.find(what, start - 1)
      if i < 0 or start < 1:
        raise Bad("#VALUE!")
      return float(i + 1)
    if name == "HYPERLINK":
      return single(1) if count > 1 else single(0)
    if name == "EXACT":
      return text_of(single(0)) == text_of(single(1))
    if name == "CHAR":
      return chr(int(number(single(0))))
    if name == "TEXT":
      return shown(single(0), text_of(single(1)))

    if name == "DATE":
      y, m, d = (int(number(single(i))) for i in range(3))
      y += 1900 if y < 1900 else 0
      first, _ = months(datetime.datetime(y, 1, 1), m - 1)
      return serial(first) + d - 1
    if name in ("YEAR", "MONTH", "DAY"):
      return float(getattr(day(single(0)), name.lower()))
    if name in ("EDATE", "EOMONTH"):
      d, last = months(day(single(0)), number(single(1)))
      return serial(d if name == "EDATE" else d.replace(day=last))
    if name == "DAYS":
      return number(single(0)) - number(single(1))
    if name == "WEEKDAY":
      n, kind = day(single(0)).isoweekday(), int(number(single(1, 1.0)))
      if kind not in (1, 2, 3):
        raise Unknown("this form of WEEKDAY")
      return float({1: n % 7 + 1, 2: n, 3: n - 1}[kind])
    if name in ("TODAY", "NOW"):
      now = datetime.datetime.now()
      return serial(now) + ((now - now.replace(hour=0, minute=0, second=0, microsecond=0)).total_seconds() / 86400 if name == "NOW" else 0)
    raise Unknown("the function %s" % name)


# --- the values go into the file --------------------------------------------------------


def with_values(xml, values):
  """A sheet's XML with `values` ((row, column) -> value) in its formula cells."""

  def cell(m):
    place = re.search(r'\br="([A-Z]+)(\d+)"', m["attrs"])
    key = (int(place[2]), column(place[1])) if place else None
    if key not in values or not re.search(r"<(?:\w+:)?f\b", m["inner"]):
      return m[0]
    v, p = values[key], m["p"]
    kind = "b" if isinstance(v, bool) else "str" if isinstance(v, str) else "e" if isinstance(v, Bad) else ""
    text = ("1" if v else "0") if kind == "b" else v.args[0] if kind == "e" else v if kind else repr(v)[:-2] if repr(v).endswith(".0") else repr(v)
    attrs = re.sub(r'\s+t="[^"]*"', "", m["attrs"].rstrip()) + (f' t="{kind}"' if kind else "")
    inner = re.sub(r"<(?:\w+:)?v\b[^>]*/>|<(?:\w+:)?v\b[^>]*>.*?</(?:\w+:)?v>", "", m["inner"], flags=re.S)
    f = re.search(r"<(?:\w+:)?f\b[^>]*/>|<(?:\w+:)?f\b[^>]*>.*?</(?:\w+:)?f>", inner, re.S)
    space = ' xml:space="preserve"' if kind == "str" and text != text.strip() else ""
    return f"<{p}c{attrs}>{inner[:f.end()]}<{p}v{space}>{escape(text)}</{p}v>{inner[f.end():]}</{p}c>"

  return re.sub(r"<(?P<p>(?:\w+:)?)c\b(?P<attrs>(?:[^>/\"]|\"[^\"]*\")*)>(?P<inner>.*?)</(?P=p)c>", cell, xml, flags=re.S)


def packed(source, changed):
  """The same archive with some members' content replaced."""
  out = io.BytesIO()
  with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    z.comment = source.comment
    for info in source.infolist():
      data = changed[info.filename] if info.filename in changed else source.read(info)
      z.writestr(copy.copy(info), data, info.compress_type)
  return out.getvalue()


def by_libreoffice(data):
  """The cells as LibreOffice computes them; {} when it is not there or fails."""
  office = shutil.which("soffice") or shutil.which("libreoffice")
  if not office:
    return {}
  with tempfile.TemporaryDirectory() as folder:
    path = os.path.join(folder, "in.xlsx")
    with open(path, "wb") as f:
      f.write(data)
    try:
      subprocess.run([office, "--headless", "-env:UserInstallation=file://%s/profile" % folder, "--convert-to", "xlsx",
                      "--outdir", os.path.join(folder, "out"), path], timeout=90, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
      with open(os.path.join(folder, "out", "in.xlsx"), "rb") as f:
        return Book(f.read()).cells
    except (OSError, subprocess.SubprocessError, KeyError, ValueError, zipfile.BadZipFile, ElementTree.ParseError):
      return {}


def origins(book, values):
  """The cells where the errors among `values` begin; what hangs on such a cell repeats its error."""
  seen, out = set(), []
  for key in [*book.done, *values]:  # a cell is done after those that it needs
    v = values.get(key)
    if isinstance(v, Bad) and id(v) not in seen:
      seen.add(id(v))
      out.append((key, v))
  return out


def place(book, key):
  title = book.titles[key[0]]
  return "%s!%s%d" % (title if re.fullmatch(r"\w+", title) else "'%s'" % title.replace("'", "''"), letters(key[2]), key[1])


def told(book, values, why, most=8):
  """What a reader should know about the computed values, in lines."""
  lines = [f"{len(book.formulas)} formulas, {len(values)} values saved"]
  if errors := sum(isinstance(v, Bad) for v in values.values()):
    first = origins(book, values)
    lines.append(f"{errors} of them give an error. It begins in:")
    for key, v in first[:most]:
      lines.append(f"  {place(book, key)} {v.args[0]} from ={str(book.formulas[key])[:120]}" + (f" ({v.args[1]})" if len(v.args) > 1 else ""))
    if len(first) > most:
      lines.append(f"  and {len(first) - most} more cells like these")
  if why:
    lines.append(f"{len(why)} could not be computed here and hold no new value:")
    lines += [f"  {place(book, key)}: {reason}" for key, reason in list(why.items())[:most]]
  return lines


def doubts(data, seconds=3):
  """For a check that changes nothing: the formulas that give an error, and those saved as 0 that give something else."""
  book = Book(data)
  values, _ = book.compute(seconds)
  out = {}
  if errors := sum(isinstance(v, Bad) for v in values.values()):
    key, v = origins(book, values)[0]
    out["errors"] = (f"{errors} of {len(book.formulas)} formulas give an error when they are calculated; it begins in {place(book, key)}, where"
                     f" ={str(book.formulas[key])[:160]} gives {v.args[0]}" + (f" ({v.args[1]})" if len(v.args) > 1 else ""))
  zeros = [k for k, v in values.items() if book.cells.get(k) == 0 and book.cells[k] is not False and not isinstance(v, (Bad, bool)) and v != 0 and v != ""]
  if zeros:
    out["zeros"] = (f"{len(zeros)} of {len(book.formulas)} formula cells are saved with the value 0, though the formula gives another, such as"
                    f" {text_of(values[zeros[0]])[:40]} in {place(book, zeros[0])}")
  return out


def recalculated(data):
  """A workbook's bytes with its formulas' values, the lines to print, and whether every formula gives a value that is no error."""
  book = Book(data)
  values, why = book.compute(MOST_SEC)
  if why:
    other = by_libreoffice(data)
    for key in [k for k in why if other.get(k) is not None and not isinstance(other[k], Bad)]:
      values[key] = other[key]
      del why[key]
  changed = {}
  for sheet, part in book.parts.items():
    mine = {(r, c): v for (s, r, c), v in values.items() if s == sheet}
    if mine:
      changed[part] = with_values(book.zip.read(part).decode("utf-8"), mine).encode("utf-8")
      ElementTree.fromstring(changed[part])  # a sheet that cannot be read again is not saved
  good = not why and not any(isinstance(v, Bad) for v in values.values())
  return packed(book.zip, changed) if changed else data, told(book, values, why), good


def handled(name, data):
  """The same for a workbook or for the workbooks in an archive."""
  if name.lower().endswith((".xlsx", ".xlsm")):
    data, lines, good = recalculated(data)
    return data, [f"{name}: {lines[0]}"] + lines[1:], good
  with zipfile.ZipFile(io.BytesIO(data)) as z:
    books = [i.filename for i in z.infolist() if i.filename.lower().endswith((".xlsx", ".xlsm"))]
    if not books:
      return data, [f"{name}: there is no workbook in it"], False
    changed, lines, good = {}, [], True
    for member in books:
      changed[member], more, fine = handled(member, z.read(member))
      lines += [f"{name} > {more[0]}"] + more[1:]
      good = good and fine
    return packed(z, changed), lines, good


def main(paths):
  if not paths or paths[0] in ("-h", "--help"):
    print(__doc__.strip())
    return 0 if paths else 2
  code = 0
  for path in paths:
    try:
      with open(path, "rb") as f:
        data = f.read()
      new, lines, good = handled(os.path.basename(path), data)
      if new != data:
        side = f"{path}.recalc-{os.getpid()}"
        with open(side, "wb") as f:
          f.write(new)
        shutil.copymode(path, side)
        os.replace(side, path)
    except (OSError, KeyError, ValueError, RuntimeError, zipfile.BadZipFile, ElementTree.ParseError) as exc:
      print(f"{path}: not a workbook that can be read ({type(exc).__name__}: {exc})")
      code = 1
      continue
    print("\n".join(lines))
    code = code or (0 if good else 1)
  return code


if __name__ == "__main__":
  sys.setrecursionlimit(5_000)
  sys.exit(main(sys.argv[1:]))
