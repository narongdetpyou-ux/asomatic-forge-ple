# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Signs in a saved file of work that was not done: rows that all say the same,
signatures nobody gave, quotations that stand in no source, blanks left open.

Each check takes the text of a file, as the harness extracted it, and what the
project's own files say. None of them knows what the right value is, so none of
them says one: it shows the place, and the model decides. No model, no file, no
project knowledge.
"""

from __future__ import annotations

import bisect
import collections
import csv
import difflib
import functools
import io
import json
import math
import posixpath
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Iterable, Iterator

import quantities

ROWS, COLUMNS, TABLES = 3000, 60, 200  # of one table, and tables of one file, that are read
# 1 breaks a value or a verdict, 2 a point that the file rests on
RANK = {"thin": 1, "one row": 1, "same rows": 1, "no rows": 1, "same files": 1, "total": 1, "signed": 1, "open": 1, "blank": 1, "name": 2, "quotation": 2, "unshown": 2, "register": 2}
LOOKED_UP = 40  # quotes of one file that stand nowhere word by word, and are looked for as something similar
PROSE = ("docx", "md", "markdown", "txt", "pdf", "html", "htm", "tex", "pptx")
PAPERS = ("docx", "md", "markdown", "pdf", "pptx")  # of these, the ones that are written to be read and hold no markup
THIN, STUB = 50, 30  # words: in the files of 41 runs the stubs had 3 to 29, and every other paper 107 or more
REPEATED = 8  # times one and the same row: fewer may be a list of equal items


@dataclass
class Sign:
  """One thing a file shows. `sure` when it cannot well be right as it is."""
  kind: str
  problem: str
  where: str = ""
  quote: str = ""  # the file's words
  source: str = ""  # the project's words, where they differ
  sure: bool = False
  topic: str = ""  # what it is about, when that stays the same while its words change


@dataclass
class Table:
  where: str
  head: list[str]
  rows: list[list[str]]
  formulas: set[tuple[int, int]] = field(default_factory=set)  # (row, column) of the cells that are calculated
  whole: bool = True  # each row with all that it holds: False when a cell past COLUMNS or data within the record were left out


# --- tables ------------------------------------------------------------------------


def xl_cells(row: str) -> list[tuple[str, str, str, bool]]:
  """The cells of one workbook row as the text extraction writes it: (column,
  value, formula, whether the formula has no saved value)."""
  marks, last, out = [], 0, []
  for m in re.finditer(r"(?:^|; )([A-Z]{1,3})=", row):
    col = 0
    for letter in m[1]:
      col = col * 26 + ord(letter) - 64
    if col > last:  # "; V=0.5" inside a cell's text is not the next cell
      marks, last = marks + [m], col
  for m, after in zip(marks, marks[1:] + [None]):
    body = row[m.end():after.start() if after else len(row)]
    f = re.search(r"\s*\[=(.*?)(, no saved value)?\]$", body)
    out.append((m[1], body[:f.start()] if f else body, f[1] if f else "", bool(f and f[2])))
  return out


_NUMBER = re.compile(r"[\s$€£~≈=<>≤≥±*+]*(-?\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?|-?\.\d+)\s*(?:%|[A-Za-z$°/².³\"'-]{0,12})?[\s*]*")


def value(cell: Any) -> float | None:
  """The number a cell holds, with or without a unit; None when it is a text."""
  if isinstance(cell, bool) or cell is None:
    return None
  if isinstance(cell, (int, float)):
    return float(cell) if math.isfinite(cell) else None
  m = _NUMBER.fullmatch(said) if len(said := str(cell)) <= 200 else None
  try:
    return float(m[1].replace(",", "")) if m else None
  except (ValueError, OverflowError):
    return None


def _titled(where: str, rows: list[list[str]], formulas: set[tuple[int, int]]) -> Table | None:
  """The rows as a table, from the first one that looks like its heading."""
  for i, row in enumerate(rows[:8]):
    said = [c for c in row if c.strip()]
    if len(said) >= 2 and sum(value(c) is None for c in said) >= 0.8 * len(said) and i + 2 < len(rows):
      return Table(where, row, rows[i + 1:], {(r - i - 1, c) for r, c in formulas if r > i})
  return None


def _data(node: Any, path: str, out: list[Table]) -> None:
  """The lists of records in JSON data."""
  if len(out) >= TABLES or path.count(".") > 20:
    return
  said = lambda x: "" if x is None else str(x)
  records = (node if isinstance(node, list) else list(node.values()) if isinstance(node, dict) else [])[:ROWS]
  if len(records) > 1 and all(isinstance(r, dict) for r in records):
    keys = list(dict.fromkeys(k for r in records for k in r if not isinstance(r[k], (dict, list))))[:COLUMNS]
    names = [[k] for k in node][:ROWS] if isinstance(node, dict) else [[] for _ in records]
    if keys:
      whole = not any(isinstance(v, (dict, list)) for r in records for v in r.values()) and all(len(r) <= COLUMNS for r in records)
      out.append(Table(path.strip("."), (["id"] if isinstance(node, dict) else []) + keys,
                       [n + [said(r.get(k)) for k in keys] for n, r in zip(names, records)], whole=whole))
  for key, one in (node.items() if isinstance(node, dict) else enumerate(node[:ROWS]) if isinstance(node, list) else ()):
    if isinstance(one, (dict, list)):
      _data(one, f"{path}.{key}" if isinstance(node, dict) else path, out)


_CLIPPED = re.compile(r"[^\n]*\n\[truncated: kept the first [^\n]*\n[^\n]*")  # with the halves of the two lines beside it


def tables(ext: str, text: str) -> list[Table]:
  """The tables of a file, each with its heading and the rows under it."""
  out: list[Table] = []
  text = _CLIPPED.sub("", text) if "\n[truncated: kept the first " in text else text
  if ext in ("json", "geojson"):
    try:
      _data(json.loads(text), "", out)
    except (ValueError, RecursionError):
      pass
    return out
  if ext in ("csv", "tsv"):
    try:
      rows = [row for row, _ in zip(csv.reader(io.StringIO(text), delimiter="\t" if ext == "tsv" else ","), range(ROWS))]
    except csv.Error:
      return []
    found = _titled("", [row[:COLUMNS] for row in rows], set())
    if found:
      found.whole = all(len(row) <= COLUMNS for row in rows)
    return [found] if found else []
  where, block, formulas, last, cut = "", [], set(), 0, False

  def close():
    nonlocal cut
    if len(block) > 2 and len(out) < TABLES:
      found = _titled(where, block[:ROWS], formulas)
      if found:
        found.whole = not cut
      out.extend([found] if found else [])
    block.clear()
    formulas.clear()
    cut = False

  for line in text.splitlines():
    xl = re.match(r"R(\d+): (.*)$", line)
    if xl:
      if int(xl[1]) != last + 1:
        close()
      last, row = int(xl[1]), []
      for col, said, formula, _ in xl_cells(xl[2]):
        n = 0
        for letter in col:
          n = n * 26 + ord(letter) - 64
        if n > COLUMNS:
          cut = True
          break
        row += [""] * (n - 1 - len(row)) + [said]
        if formula:
          formulas.add((len(block), n - 1))
      block.append(row)
    elif line.lstrip().startswith("|"):
      cells = [c.strip().strip("*`").strip() for c in line.strip().strip("|").split("|")]
      if not all(re.fullmatch(r":?-+:?", c or "-") for c in cells[:COLUMNS]):
        block.append(cells[:COLUMNS])
        cut = cut or len(cells) > COLUMNS
    else:
      close()
      if line.startswith("#") and len(line) < 200:
        where, last = line.strip("# ").removeprefix("Sheet: ")[:80], 0
  close()
  return out


def _listed(names: Iterable[str], n: int = 4) -> str:
  names = list(dict.fromkeys(x.strip()[:40] for x in names if x.strip()))
  return ", ".join(names[:n]) + (", ..." if len(names) > n else "")


def nth(cells: list[str], i: int) -> str:
  """A cell of a row that may be shorter than its heading."""
  return cells[i] if i < len(cells) else ""


def same_rows(table: Table) -> Sign | None:
  """Rows for different items that all have the same numbers, or one row many times."""
  body = [r for r in table.rows if sum(bool(c.strip()) for c in r) >= 2]
  if len(body) < 4:
    return None
  named = lambda c, cell: f"{' '.join(nth(table.head, c).split())[:30]} {cell.strip()[:20]}".strip()
  own_work = ". Work each row out from its own inputs, or say why they are the same"
  topic = f"same rows {table.where}"
  row, times = collections.Counter(tuple(c.strip() for c in r) for r in body).most_common(1)[0]
  filled = [named(c, cell) for c, cell in enumerate(row) if value(cell) is not None]
  if table.whole and times >= max(REPEATED, 0.5 * len(body)) and len(filled) >= 5 and sum(bool(value(cell)) for cell in row) >= 3:  # not spare rows of 0
    return Sign("same rows", f"holds one and the same row {times} times in its {len(body)} rows ({'; '.join(filled[:6])})" + own_work, table.where, sure=True, topic=topic)
  names = [r[0] + "|" + (r[1] if len(r) > 1 and value(r[1]) is None else "") for r in body]
  if len(set(names)) < 0.9 * len(names):
    return None
  one, zero, counted = [], [], 0  # the columns with a single value, those with 0 in every row, and all that hold numbers
  for c in range(1, min(len(table.head), COLUMNS)):
    have = [v for v in (value(nth(r, c)) for r in body) if v is not None]
    if len(have) >= 0.8 * len(body):
      counted += 1
      if len(set(have)) == 1:
        (one if have[0] else zero).append(named(c, next(nth(r, c) for r in body if value(nth(r, c)) is not None)))
  alike = collections.Counter(tuple(value(x) for x in r[1:]) for r in body)
  numbers, times = alike.most_common(1)[0]
  many = sum(x is not None for x in numbers)
  # zeros alone are often right ("piers 0"), beside other columns that never change they are results left out
  still = len(one) >= 3 and (len(one) >= 0.5 * counted or len(one) + len(zero) >= 0.6 * counted)
  most = many >= 3 and times >= max(3, 0.5 * len(body))
  if not (still or most):
    return None
  said = f" ({'; '.join(one[:6] + zero[:4])})" if one else ""
  if most:
    items = _listed(r[0] for r in body if tuple(value(x) for x in r[1:]) == numbers)
    problem = f"has the same numbers in {times} of {len(body)} rows, which are for different items ({items}){said}"
  else:
    problem = f"has one value in every row in {len(one) + len(zero)} of {counted} number columns{said}, though its {len(body)} rows are for different items ({_listed(r[0] for r in body)})"
  return Sign("same rows", problem + own_work, table.where, topic=topic)


def sizes(ext: str, text: str) -> dict[str, int]:
  """How many rows each table of a workbook or of data has under its heading: 0, 1, or
  2 for more and for a sheet without a heading. A file of data is one table, named ""."""
  sheets: dict[str, list[list[str]]] = {}
  if ext in ("csv", "tsv"):
    try:
      sheets[""] = [r for r, _ in zip(csv.reader(io.StringIO(text), delimiter="\t" if ext == "tsv" else ","), range(6)) if any(c.strip() for c in r)]
    except csv.Error:
      return {}
  elif ext in ("xlsx", "xlsm"):
    rows = None
    for line in text.splitlines():
      if line.startswith("## Sheet: "):
        rows = sheets.setdefault(line[10:].strip()[:80], [])
      elif rows is not None and len(rows) < 6 and (m := re.match(r"R\d+: (.*)$", line)):
        rows.append([said for _, said, _, _ in xl_cells(m[1])])
  wide = lambda rows: [n for n, r in enumerate(rows) if sum(bool(c.strip()) for c in r) >= 3]
  heading = lambda rows: 0 < len(rows) < 5 and wide(rows) == [len(rows) - 1] and all(value(c) is None for r in rows for c in r)  # titles may stand above it
  return {name: 0 if heading(rows) else 1 if heading(rows[:-1]) else 2 for name, rows in sheets.items() if rows}


def _parts(name: str) -> list[str]:
  """The words of a name: "openItems_2" has "open" and "items"."""
  return re.findall(r"[a-z]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name).lower())


# "errors" and "open_items" may well be empty, "failure_modes" and "opening_sizes" not
_FINDINGS = re.compile(r"(?:error|warning|clash|conflict|violation|issue|misse|failure|exception|exclusion|deviation|gap|note|comment|remark)(?:e?s)?|missing|failed|excluded|unresolved|overdue|open")
_LACKING = re.compile(r"missing|failed|failing|excluded|unresolved|overdue|conflicting|unmet|outstanding|violated|pending|rejected")
_POINTS = re.compile(r"(?:item|point|question|action|issue|rfi|matter|topic)s?")
_KEPT_AS = re.compile(r"found|detected|identified|noted|raised|reported|recorded|taken|remaining|lists?|logs?|tables?|summary")  # "clashes_found", "issues_log"


def _rightly_none(name: str) -> bool:
  """Whether nothing under this name is good news."""
  parts = _parts(name)
  while len(parts) > 1 and _KEPT_AS.fullmatch(parts[-1]):
    parts = parts[:-1]
  return bool(parts) and bool(_FINDINGS.fullmatch(parts[-1]) or _LACKING.fullmatch(parts[0]) or parts[0] == "open" and _POINTS.fullmatch(parts[-1]))


def _counts(data: dict[str, Any]) -> bool:
  """Whether data hold a number other than 0 somewhere, and not only their own version or date."""
  left = [v for k, v in data.items() if not re.fullmatch(r"version|revision|rev|schema|year|date|id|page", (_parts(k) or [""])[-1])]
  while left:
    x = left.pop()
    if isinstance(x, (dict, list)):
      left += x.values() if isinstance(x, dict) else x
    elif isinstance(x, (int, float)) and not isinstance(x, bool) and x != 0:
      return True
  return False


def no_rows(ext: str, text: str) -> Sign | None:
  """Tables that have a heading and nothing under it, and data whose names hold nothing."""
  if ext == "json":
    try:
      data = json.loads(text)
    except (ValueError, RecursionError):
      return None
    hold_nothing = [str(k) for k, v in data.items() if v is None or v in ("", [], {})] if isinstance(data, dict) else []
    bare = [k for k in hold_nothing if not _rightly_none(k)]
    if len(bare) < 3 or 2 * len(bare) < len(data):
      return None
    return Sign("no rows", f"holds nothing under {len(bare)} of its {len(data)} names ({_listed(bare, 8)}): put your results there, or say in the file why there"
                " is nothing", sure=not _counts(data), topic="no rows")
  had = sizes(ext, text)
  bare, used = [name for name, n in had.items() if n == 0], len(had)
  if not bare:
    return None
  problem = "holds a heading and no row" if ext in ("csv", "tsv") else f"has {len(bare)} of {used} sheets with a heading and no row under it ({_listed(bare, 8)})"
  return Sign("no rows", problem + ": put your results there, or say in the file why there is nothing", sure=2 * len(bare) >= used, topic="no rows")


def _single(name: str) -> bool:
  """Whether a table of this name may well have one row: a summary, the project's data."""
  parts = _parts(re.sub(r"\.\w+$", "", name.rsplit("/", 1)[-1]))
  return any(re.fullmatch(r"summar(?:y|ies)|totals?|info|information|overview|revisions?|meta|metadata|govern\w*", w) for w in parts) or bool(
      parts and parts[0] in ("project", "title") and (len(parts) == 1 or parts[-1] in ("data", "details", "block", "sheet", "page")))


def one_row(tables: dict[tuple[str, str], int]) -> Sign | None:
  """Lists of items with one item each, over all files. `tables`: (file, sheet) and the
  rows that sizes() gives."""
  tables = {(name, sheet): n for (name, sheet), n in tables.items() if not _single(sheet or name)}
  one = [f"{sheet} in {name}" if sheet else name for (name, sheet), n in tables.items() if n == 1]
  if len(one) < 2 or len(one) < 3 and len(one) < len(tables):
    return None
  return Sign("one row", f"is one of {len(one)} tables that have a single row under the heading, of {len(tables)} in all ({_listed(one, 8)}): enter every item"
              " that the task and its documents give, or say in the file why there is only one", sure=2 * len(one) > len(tables) and len(one) > 2, topic="one row")


_TOTAL = re.compile(r"\W*(?:(?:grand|sub-?|section|division|overall|project|net|estimated)\s*)*(?:sub)?totals?\b", re.I)
_NO_SUM = re.compile(r"%|percent|\b(?:rate|ratio|unit|per|average|avg|mean|max\w*|min\w*|factor|price|each|utili[sz]ation|no|id|item|sheet|page|year|date|rev"
                     r"|elevation|elev|depth|pressure|temp\w*|days?|qty|quantity|count)\b|/", re.I)
_LIST = re.compile(r"\W*(?:(?:input |calculated )?values?|results?|inputs?|parameters?|data)?\W*", re.I)  # of quantities in different units
_ADDED_ON = re.compile(r"contingenc|escalat|tax|overhead|profit|mark-?up|bond|fee|allowance|rounded|discount|credit|less\b|deduct|adjust", re.I)


def wrong_total(table: Table) -> Iterator[Sign]:
  """A total typed in that is not the sum of the rows above it."""
  label = lambda r: next((c for c in r[:4] if c.strip() and value(c) is None), "")
  factored = re.compile(r"demand|factor|design|diversi|coinciden|peak|govern|adjust|allow", re.I)
  for c in range(1, min(len(table.head), COLUMNS)):
    if _NO_SUM.search(table.head[c]) or _LIST.fullmatch(table.head[c]):
      continue
    part, parts, subs = [], [], []  # since the last total, since the heading, and the totals so far
    extras = False  # rows that a total may or may not take in
    for n, row in enumerate(table.rows):
      v, name = value(nth(row, c)), label(row)
      if v is None:
        continue
      if not _TOTAL.match(name):
        part.append(v)
        parts.append(v)
        extras = extras or bool(_ADDED_ON.search(name)) or "%" in nth(row, c)
        continue
      sums = [sum(x) for x in (part, parts, subs, subs + part) if len(x) >= 2]
      near = lambda s, v=v: abs(s - v) <= max(0.006 * abs(v), 0.51 * (len(parts) + 1) * 10 ** -_places(nth(row, c)))
      if (len(part) >= 3 and v and not extras and not factored.search(name) and (n, c) not in table.formulas and not any(map(near, sums))
          and v not in (max(part), min(part)) and all(x >= 0 for x in part) and 0.05 * v < sum(part) < 20 * v):
        yield Sign("total", f"gives {nth(row, c).strip()} as \"{name.strip()[:60]}\" of the column \"{table.head[c].strip()[:40]}\", and the"
                   f" {len(part)} rows above it add up to {sum(part):,.10g}", table.where, topic=f"total {table.where} {name[:40]} {table.head[c][:40]}")
      subs, part = subs + [v], []


def _places(cell: str) -> int:
  m = re.search(r"\.(\d+)", cell)
  return len(m[1]) if m else 0


def prints(found: list[Table]) -> tuple[float, ...]:
  """All the numbers in a file's tables in order, to tell whether two files hold the same."""
  out = sorted(v for t in found for r in t.rows for v in map(value, r) if v is not None)
  return tuple(out) if len(out) >= 12 and len(set(out)) >= 6 else ()


# --- words -------------------------------------------------------------------------

_WORD = re.compile(r"[^\W_]+(?:\.\d+)?")


def words(text: str) -> list[str]:
  """The words and numbers of a text in lower case, without marks and breaks."""
  return _WORD.findall(re.sub(r"(?<=[a-z])-[ \t\r]*\n\s*(?=[a-z])", "", text).lower())


_THOUSANDS = re.compile(r"(?<![\w.,])\d{1,3}(?:,\d{3})+(?!\d)")


def flat(text: str, grid: bool = False) -> str:
  """A text as its words with one space between and around them. "1,250" is one
  number, but in the rows of a `grid` it may be two cells."""
  return f" {' '.join(words(text if grid else _THOUSANDS.sub(lambda m: m[0].replace(',', ''), text)))} "


def numbers(text: str) -> list[float]:
  """The numbers that stand in a text. "820,857" may be one number or two cells: it counts as each."""
  out = []
  for m in re.finditer(r"\d{1,3}(?:,\d{3})+(?!\d)(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+", text):
    out += [float(m[0].replace(",", ""))] + ([float(x) for x in m[0].split(",")] if "," in m[0] else [])
  return out


_NAME = re.compile(r"\b[A-Z][a-z]+(?:[ ][A-Z][a-z]+){1,4}\b")
# words that tell two things of one family apart: "Standard Drawings" and "Standard Procedure"
_KINDS = re.compile(r"""(?:drawing|procedure|letter|report|memo|memorandum|plan|sheet|table|standard|spec|specification|manual|code|permit|phase|unit|lot|block
|building|tower|wing|hall|room|floor|roof|ground|basement|level|mezzanine|panel|control|lighting|power|emergency|normal|standby|street|avenue|road|drive|lane|boulevard|county|city|state|department|district|office|division|section|package|schedule|detail
|note|review|submittal|response|request|order|agreement|contract|north|south|east|west|northern|southern|eastern|western|upper|lower|inner|outer|front|rear
|left|right|first|second|third|fourth|fifth|final|draft|existing|proposed|new|old|main|primary|secondary|total|one|two|three|four|five|site|system|test|field
|design|construction|electrical|mechanical|structural|civil|installation|engineer|contractor|owner|manager|director|inspector)s?""".replace("\n", ""), re.I)
_NO_NAME = frozenset("""The A An This That These Those In On At For From To And Of By With No Not If As Is Are Was Were Be Section Sheet Table Figure
Page Project Date Rev Revision Prepared Reviewed Subject Dear Re See Note General Per All Each Any""".split())


def names(text: str) -> collections.Counter[str]:
  """Runs of two to five capitalised words, and how often each stands there."""
  out: collections.Counter[str] = collections.Counter()
  for m in _NAME.finditer(text):
    run = m[0].split()
    while run and run[0] in _NO_NAME:
      run = run[1:]
    if len(run) >= 2:
      out[" ".join(run)] += 1
  return out


_GAP = re.compile(r"\.{3,}|\u2026")
_FIGURE = re.compile(r"(?<![\w.])(?:\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?:\.\d+)?")  # by itself: not the 2 of F2
GRIDS = (".xlsx", ".xlsm", ".xls", ".csv", ".tsv", ".json", ".xml", ".dxf", ".ifc")


class Library:
  """The project's own words, to look up what a file quotes, names and counts.
  Built from the texts of the project's files when a check first needs it."""

  def __init__(self) -> None:
    self.texts: dict[str, str] = {}
    self.whole = False  # whether each of the project's files could be read to its end
    self.partial: frozenset[str] = frozenset()  # those of `texts` that lack a part of their file
    self.edition = 0  # counts the changes of the texts
    self._flat: dict[str, str] | None = None
    self._raw: dict[str, str] = {}
    self._places: dict[str, tuple[list[str], dict[str, list[int]]]] = {}
    self._given: dict[str, list[float]] = {}
    self._clauses: dict[str, set[str]] = {}
    self._measured: dict[str, tuple[dict[Any, list[float]], set[tuple[float, Any]]]] = {}
    self._names: collections.Counter[str] | None = None
    self._numbers: list[float] | None = None
    self._lower: collections.Counter[str] | None = None

  def take(self, texts: dict[str, str], whole: bool, partial: Iterable[str] = ()) -> None:
    """The project's texts as they are now, the task's own among them."""
    if texts != self.texts:
      self.texts, self._flat, self._names, self._numbers, self._lower = dict(texts), None, None, None, None
      self._raw, self._places, self._given, self._clauses, self._measured = {}, {}, {}, {}, {}
      self.edition += 1
    self.whole, self.partial = whole, frozenset(partial)

  def flat(self) -> dict[str, str]:
    """Each text as its words with one space between and around them."""
    if self._flat is None:
      self._flat = {path: flat(text, path.lower().endswith(GRIDS)) for path, text in self.texts.items()}
    return self._flat

  def raw(self, path: str) -> str:
    """The same for one text with "100,200,300" as three numbers."""
    if path not in self._raw:
      self._raw[path] = flat(self.texts[path], True)
    return self._raw[path]

  def names(self) -> collections.Counter[str]:
    if self._names is None:
      self._names = sum((names(text) for text in self.texts.values()), collections.Counter())
    return self._names

  def lower(self, word: str) -> int:
    """How often a word stands there without a capital: then it is no part of a name."""
    if self._lower is None:
      self._lower = collections.Counter(w for text in self.texts.values() for w in re.findall(r"\b[a-z]+\b", text))
    return self._lower[word.lower()]

  def numbers(self) -> list[float]:
    if self._numbers is None:
      self._numbers = sorted({n for text in self.texts.values() for n in numbers(text)})
    return self._numbers

  def where(self, said: str) -> list[str]:
    """The texts in which these words stand in a row, with other words only where dots say so."""
    parts = [(flat(p), flat(p, True)) for p in _GAP.split(said) if words(p)]
    out = [path for path, own in self.flat().items() if all(a in own or b in own for a, b in parts)]
    listed = not out and len(_FIGURE.findall(said)) > 1  # numbers side by side may be a list
    return [path for path in self.texts if all(b in self.raw(path) for _, b in parts)] if listed else out

  def says(self, said: str) -> bool:
    return bool(self.where(said))

  def holds(self, said: str, path: str) -> bool:
    """Whether one text holds these words, give or take what a script's print of the
    file changes: a mark, a word, and in a table the order of the cells."""
    grid, own = path.lower().endswith(GRIDS), self.flat()[path]
    parts = [p for p in (flat(x, grid) for x in _GAP.split(said)) if p.strip()]
    if all(p in own for p in parts) or not grid and path in self.where(said):
      return True
    every, have = [w for p in parts for w in p.split()], set(own.split())
    if grid:
      there = numbers(self.texts[path])
      stands = lambda n: any(math.isclose(n, x, rel_tol=1e-3) for x in there)
      figures = [[float(x) for x in (m[0].replace(",", ""), *(m[0].split(",") if "," in m[0] else ()))] for m in _FIGURE.finditer(said)]
      marks = {w for w in every if re.search(r"\d", w) and not w[0].isdigit()}  # the F2 of a footing
      return (all(stands(whole) or cells and all(map(stands, cells)) for whole, *cells in figures) and marks <= have
              and sum(w in have or w[0].isdigit() for w in every) >= 0.7 * len(every))
    for part in map(str.split, parts):
      share, passage = self.nearest(part, path)
      if share < 0.8 or not {w for w in part if w[0].isdigit()} <= set(passage.split()):
        return False
    return True

  def cites(self, clause: str, path: str) -> bool:
    """Whether a text has this number of a clause, by itself or as the beginning of a longer one."""
    if path not in self._clauses:
      found = set(_CLAUSE.findall(_DASHES.sub("-", self.texts[path])))
      self._clauses[path] = {c[:m.end()] for c in found for m in re.finditer(r"\d+", c)}
    return clause in self._clauses[path]

  def gives(self, number: float, path: str) -> bool:
    """Whether a number stands in one text, also as a percentage, in thousands or in
    feet for inches."""
    if path not in self._given:
      self._given[path] = sorted(set(numbers(self.texts[path])))
    return any(_has(self._given[path], x, 1e-6 * abs(x) + 1e-9) for x in (number * s for s in (1, 100, 0.01, 1000, 0.001, 12, 1 / 12)))

  def converts(self, number: float, unit: str, path: str) -> bool:
    """Whether a text gives this quantity in another unit, 3 in for 76 mm, or may do so:
    one of its tables has another unit of that kind in a heading."""
    own = quantities.UNITS.get(quantities.unit_of({'"': "in", "'": "ft"}.get(unit, unit.strip(" ."))))
    if own is None:
      return False
    if path not in self._measured:
      given, heads = {}, set()
      for m in quantities.VALUE.finditer(self.texts[path]):
        if m[3] and (known := quantities.UNITS.get(quantities.unit_of(m[3]))):
          given.setdefault(known[1], set()).add(quantities.number(m[2])[0] * known[0])
      for said in set(re.findall(r"[(\[]\s*([^()\[\]\s]{1,8})\s*[)\]]", self.texts[path])):
        heads.update([known] if (known := quantities.UNITS.get(quantities.unit_of(said))) else [])
      self._measured[path] = {kind: sorted(values) for kind, values in given.items()}, heads
    (factor, kind), (given, heads) = own, self._measured[path]
    x = number * factor
    return _has(given.get(kind, []), x, 0.02 * abs(x)) or any(k == kind and not math.isclose(f, factor) for f, k in heads)

  def places(self, path: str) -> tuple[list[str], dict[str, list[int]]]:
    """(the words of a text in a row, where each of the longer ones stands)."""
    if path not in self._places:
      own, spots = self.flat()[path].split(), {}
      for i, w in enumerate(own):
        if len(w) > 3:
          spots.setdefault(w, []).append(i)
      self._places[path] = own, spots
    return self._places[path]

  def nearest(self, part: list[str], path: str = "") -> tuple[float, str]:
    """(the share of these words that the most similar passage has in their order, the
    passage), of all texts or of one; (0, "") when no passage has half of them."""
    best, where = 0.0, ""
    wanted = {w for w in part if len(w) > 3}
    for name in [path] if path else self.flat():
      own, every = self.places(name)
      spots = {w: every[w] for w in wanted if w in every}
      if len(spots) < 0.5 * len(wanted):
        continue
      starts = {max(0, i - part.index(w) - 4) for w in sorted(spots, key=lambda w: len(spots[w]))[:6] for i in spots[w][:40]}
      for at in sorted(starts)[:240]:
        passage = own[at:at + len(part) + 12]
        have = set(passage)
        if sum(w in have for w in part) <= max(best, 0.5) * len(part):
          continue  # it cannot be the better one in whatever order
        match = difflib.SequenceMatcher(None, part, passage, autojunk=False)
        blocks = [b for b in match.get_matching_blocks() if b.size]
        share = sum(b.size for b in blocks) / len(part)
        if share > best:
          best, where = share, " ".join(passage[max(0, blocks[0].b - 2):blocks[-1].b + blocks[-1].size + 2])
    return best, where


# --- papers that say next to nothing --------------------------------------------------

# what the text extraction says of a file
_NOTE = re.compile(r"(?m)^\[[^\]\n]*\]|\[(?:figure|chart)\]|^## (?:slide\d+\.xml|Headers, footers and notes)$|^--- page \d+ ---.*$")
_PICTURE = re.compile(r"\[(?:figure|chart|the file holds \d+ images)")  # they may say it all
# files that may well be short, and not "cover_system_design_report.docx"
_BRIEF = re.compile(r"(?<![a-z])(?:(?:read.?me|transmittal(?!.*(?:report|review|study|analysis|plan))|cover[ _-]+(?:page|sheet|letter|note|memo|e?-?mail)|title[ _-]+(?:page|sheet|block))(?![a-z])"
                    r"|(?:licen[sc]e|labels?|cover|title)(?:[ _-]*(?:rev|v|final|draft))?[^a-z]*\.[a-z]+$)")
# a PDF is a text, and no drawing, when its name says so
_WRITTEN = re.compile(r"calc|report|memo|spec|basis|narrative|letter|note|procedure|method|statement|study|review|response|section", re.I)
# a heading by its style, or one written out as in a specification: "PART 2 PRODUCTS", "1.1 REFERENCES"
_HEAD = re.compile(r"(#{1,6})\s+\S|(?:PART|SECTION|CHAPTER|ARTICLE|APPENDIX|ANNEX)\s+(?:\d|[A-Z]\b)|\d+(?:\.\d+)+\.?\s+[A-Z][A-Z0-9 ,&()/'\u2019-]+$")
_END = re.compile(r"\W*end of\b|\Z", re.I)
_FENCED = re.compile(r"(?ms)^[ \t]*(```|~~~).*?^[ \t]*\1.*?$")  # a comment in a program begins like a heading
# headings of what a person fills in, "Engineer's seal and signature", and not "Pump seals"
_BY_HAND = re.compile(r"[^a-z]*(?:(?:(?:(?:structural|civil|electrical|mechanical|geotechnical|fire|lead|senior|chief)[^a-z]+)?engineer|professional|owner|contractor|client|of"
                      r"|reviewer|checker|designer|preparer|approver|author|authority|authori[sz]ed|responsible|licen[sc]ed|registered|witness|inspector|manager|project|certification"
                      r"|record|and|the|for|page|block|name|title|issue|s|pe|eor)[^a-z]+)*"
                      r"(?:signatures?|signed|sign-?\s?offs?|seals?|stamps?|dates?|approvals?|approved|(?:prepared|checked|reviewed|submitted|accepted) by)"
                      r"(?:[^a-z]+(?:signatures?|signed|seals?|stamps?|dates?|approvals?|certification|(?:(?:structural|civil|electrical|mechanical|geotechnical|fire|lead|senior|chief)[^a-z]+)?engineer"
                      r"|reviewer|checker|designer|author|authority|responsible|licen[sc]ed|registered|professional|witness|inspector|manager|project"
                      r"|owner|contractor|client|of|record|and|the|by|for|page|block|name|title|s|pe|eor))*[^a-z]*", re.I)
# what a sentence says of work that is still to come
_TO_COME = re.compile(r"\b(?:to[ -]?do|tb[cd]|placeholder|to be (?:completed|done|added|written|determined|confirmed|provided|calculated|developed|filled)"
                      r"|will (?:be )?(?:size|design|check|calculat|determin|present|describ|summari|contain|includ|cover|address|follow|add|complet|develop|discuss|show|give)\w*)\b", re.I)


def _level(line: str) -> int:
  """How deep a heading is; 0 for a line that is none."""
  m = _HEAD.match(line) if len(line) <= 90 else None
  return 0 if not m else len(m[1]) if m[1] else 1 + line.split()[0].strip(".").count(".")


def bare(text: str) -> tuple[list[str], int]:
  """(the headings with nothing under them, how many headings there are)."""
  lines = [x.strip().strip("*_").strip() for x in _FENCED.sub("a program", text).split("\n") if x.strip()] + [""]
  name = lambda x: x.rstrip("0123456789").rstrip(" .\t\u2026")  # without the page number that a table of contents gives
  last = {name(x): i for i, x in enumerate(lines)}
  deep = [_level(x) for x in lines]
  numbered = [d > 0 and x[0].isdigit() and last[name(x)] == i for i, (d, x) in enumerate(zip(deep, lines))]
  listed = [a and b and m == n for a, b, m, n in zip(numbered, numbered[1:], deep, deep[1:])] + [False]  # "1.1.1 ASTM A615", "1.1.2 ACI 301"
  heads = [i for i, x in enumerate(lines) if deep[i] and last[name(x)] == i and not listed[i] and not (i and listed[i - 1])]
  empty = [lines[i].lstrip("# ") for i in heads if _END.match(lines[i + 1]) or 0 < deep[i + 1] <= deep[i]]
  return [x for x in empty if not _BY_HAND.fullmatch(x)], len(heads)


def _result(text: str) -> bool:
  """Whether a text says a result in a sentence, such as "The load is 42.6 kN/m", and not only in a heading
  or as something that is to come."""
  for line in text.split("\n"):
    if len(line) <= 25 or _level(line.strip()):
      continue
    for said in re.split(r"(?<=[.!?])\s+(?![a-z\d])", line):  # not at "approx. 42 kN"
      if len(said) <= 15 or not re.search(r"[.!?][)*_\"']*$", said.rstrip()) or _TO_COME.search(said):
        continue
      units = [quantities.UNITS.get(quantities.unit_of(m[3])) for m in quantities.VALUE.finditer(said)
               if m[3] and not (m[3] == "in" and quantities.NOT_INCH.match(said, m.end()))]
      if any(u and u[1] != ("percent",) for u in units):
        return True
  return False


def thin(name: str, ext: str, text: str) -> Sign | None:
  """A paper of a title and headings, with next to nothing written under them."""
  if ext not in PAPERS or _PICTURE.search(text) or _BRIEF.search(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name).lower()):
    return None
  said, (empty, heads) = len(words(_NOTE.sub("", text))), bare(text)
  hollow = len(empty) >= 3 and 4 * len(empty) >= heads
  if said >= THIN and not hollow:
    return None
  about = [f"holds {said} words in all"] if said < THIN else []
  about += [f"has nothing under {len(empty)} of its {heads} headings ({_listed(empty)})"] if hollow else []
  return Sign("thin", " and ".join(about) + ": write out what the task asks this file to say",
              sure=hollow or said < STUB and (ext != "pdf" or bool(_WRITTEN.search(name))) and not _result(text), topic="thin")


# --- the agent's own records ---------------------------------------------------------

# where each value comes from, and what each verdict rests on: (the document, its words)
RECORDS = {"calc/inputs.csv": (("document", "quote"),), "calc/conditions.csv": (("document", "requirement"), ("evidence_document", "evidence"))}
_PROGRAMS = (".py", ".sh", ".js", ".r", ".jl", ".m", ".ipynb")  # their lines show how a file was meant to be made, not what it holds
_NOWHERE = re.compile(r"\W*(?:open|assum\w*|none|n/?a|tbd|not (?:given|stated|found|shown)|calc\w*|own .*|)\W*", re.I)
_MET = re.compile(r"\W*(?:yes|y|true|holds?|met|ok|pass(?:ed|es)?|compl(?:ies|iant)|satisf(?:ies|ied)|1)\b", re.I)
_CHANGED = (1, 100, 1000, 12, 144, 1728, 9, 27, 36, 60, 1440, 3600, 25.4, 2.54, 3.28084, 10.7639, 35.3147, 1.60934, 1.8, 4.44822, 6.89476, 47.8803, 2.20462,
            2000, 3.41214, 12000, 0.745700, 3.78541, 7.48052, 9.80665, 62.4, 1.73205)  # from one unit to another


@dataclass
class Record:
  """What code finds in one of the agent's records: lines, each with its number."""
  lines: int = 0
  wrong: list[str] = field(default_factory=list)  # the quote is not in the document that the line names
  other: list[str] = field(default_factory=list)  # the value is not in the quote, in no usual unit
  open: list[str] = field(default_factory=list)  # there is no value yet, or no yes


# "p. 3", "Table 1604.5": a place in a document, not its name; the P-2192 of a standard is none
_PLACE = re.compile(r"\b(?:pages?|pp?|sections?|sec|sheets?|tables?|figures?|fig|clauses?|paragraphs?|para|items?|rows?|lines?|cells?|notes?|rev)\b(?!-)[\s.:#]*[\w.()\-]*\d[\w.()\-]*")
_NUMBERED = re.compile(r"\s*([a-z]{1,5}[-_ ]?\d+(?:[-_.]\d+)*(?:-?[a-z])?)(?![\w-])")  # UFC 3-501-01, REQ-88, SOI-3105-B
_NOT_NUMBERED = re.compile(r"\s*(?:jan|feb|mar|apr|may|june?|july?|aug|sept?|oct|nov|dec|level|phase|type|zone|grid|area|unit|day|block|floor|stage|step|case|load|part|"
                           r"group|class|grade|panel|pier|wall|beam|bay|lot|bldg|note|rev|item|sheet|table|page|p)[-_ .]?\d")
_REVISION = re.compile(r"(?:^|[\W_])rev(?:ision)?[\W_]*([a-z]|\d+)(?![a-z0-9])")


def _documents(cell: str, library: Library) -> list[str]:
  """The project's files that a cell names, by the file's name, a part of it or its
  number: "spec.md p. 3", "Geotech Report", "DC-03, section 4". A revision that the
  cell names and a file has counts; of others nothing is said."""
  low, out = cell.lower(), {}
  said = flat(_PLACE.sub(" ", low))
  marks = [flat(m[1]) for part in re.split(r"[/,;&+(]|\band\b", low) if (m := _NUMBERED.match(part)) and len(m[1]) > 3 and not _NOT_NUMBERED.match(part)]
  for path in library.texts:
    name = posixpath.basename(path).lower()
    stem = flat(posixpath.splitext(name)[0])
    fit = 3 if name in low else 2 if len(stem) > 5 and stem in said and 2 * len(stem) >= len(said) else 0
    fit = fit or int(len(said) > 5 and said in stem or any(stem.startswith(m) for m in marks) or len(said) > 11 and set(said.split()) <= set(stem.split()))
    out.setdefault(fit, []).append(path)
  best = out[max(out)] if out and max(out) else []
  if max(out, default=0) < 3 and (m := _REVISION.search(low)):
    best = [p for p in best if (r := _REVISION.search(posixpath.basename(p).lower())) and r[1].lstrip("0") == m[1].lstrip("0")] or best
  return best


def record(name: str, text: str, library: Library, step: Callable[[], None] = lambda: None) -> Record:
  """Looks up every quote of a record in the document that its line names."""
  try:
    rows = [r for r, _ in zip(csv.reader(io.StringIO(text)), range(ROWS)) if any(c.strip() for c in r)]
  except csv.Error:
    return Record()
  head = [re.sub(r"\W+", "_", h.strip().lower()).strip("_") for h in rows[0]] if rows else []
  out = Record()
  for n, row in enumerate(rows[1:], 2):
    step()
    cell = lambda key, row=row: nth(row, head.index(key)).strip() if key in head else ""
    label = f"line {n} ({(cell('quantity') or cell('verdict') or nth(row, 0)).strip()[:50]})"
    out.lines += 1
    for document, quote in RECORDS[name]:
      said, where = cell(quote), cell(document)
      if _NOWHERE.fullmatch(where) or _NOWHERE.fullmatch(said) or len("".join(words(said))) < 4 or len(out.wrong) >= LOOKED_UP:
        continue
      mine = _documents(where, library)
      if document == "evidence_document" and mine and all(p.lower().endswith(_PROGRAMS) for p in mine):
        rest = functools.reduce(lambda s, p: s.replace(posixpath.basename(p).lower(), " "), mine, where.lower())
        mine = [p for p in _documents(rest, library) if not p.lower().endswith(_PROGRAMS)]  # what it names beside its program
      if not mine or library.partial & set(mine) or any(library.holds(said, p) for p in mine):
        continue  # a document that code has no text of, or not all, proves nothing
      others = library.where(said)
      out.wrong.append(f"{label}: not in {posixpath.basename(where)[:60]}" + (f", but in {posixpath.basename(others[0])}" if others else ""))
      break
    v, there = value(cell("value")), numbers(cell("quote"))
    if v and there and not _NOWHERE.fullmatch(cell("document")) and not any(
        math.isclose(v, x * s, rel_tol=6e-3) or math.isclose(v * s, x, rel_tol=6e-3) for x in there for s in _CHANGED):
      out.other.append(f"{label}: {cell('value')[:20]} against \"{cell('quote')[:60]}\"")
    if "value" in head and re.match(r"\W*(?:open|tbd|\?)", cell("value") or "open", re.I) or "holds" in head and not _MET.match(cell("holds")):
      out.open.append(label)
  return out


_BY = {"document": ("document", "doc", "source_document", "reference_document", "governing_document", "source"),
       "clause": ("clause", "section", "paragraph", "clause_no", "clause_ref", "clause_section", "section_clause"),
       "value": ("value", "limit", "required_value", "limit_value"), "unit": ("unit", "units")}
_CLAUSE = re.compile(r"(?<![\w.-])(?!(?:19|20)\d\d-)\d+(?:[.-]\d+)+")  # 5.1.3 or 2-4.2.4: by itself a number of a clause, and no date
_DASHES = re.compile(r"[\u2010-\u2015\u2212]")


def columns(table: Table) -> dict[str, int] | None:
  """Where a register of requirements has its document, clause and value (-1: no such
  column); None for a table that names no document and clause."""
  head = [re.sub(r"\W+", "_", h.strip().lower()).strip("_") for h in table.head]
  at = {key: next((head.index(name) for name in names if name in head), -1) for key, names in _BY.items()}
  return at if min(at["document"], at["clause"]) >= 0 else None


_COMMON = frozenset("shall must should will least most than that this with from each every minimum maximum required requirement provide value limit less more greater not".split())


def rows_of(table: Table, library: Library) -> list[tuple[list[str], set[float], set[str]]]:
  """The rows of a register: (the project's files that a row names, its numbers, its telling words)."""
  at = columns(table)
  said = [(nth(r, at["document"]), " ".join(c for i, c in enumerate(r) if i != at["document"])) for r in table.rows[:400]] if at else []
  return [(_documents(document, library), set(numbers(rest)), {w for w in words(rest) if len(w) >= 4} - _COMMON) for document, rest in said]


def registered(quote: str, path: str, rows: list[tuple[list[str], set[float], set[str]]]) -> bool:
  """Whether a row of a register is for this requirement of a document in other words:
  it names the document, and has the numbers and one of the telling words."""
  given, own = set(numbers(quote)), {w for w in words(quote) if len(w) >= 4} - _COMMON
  return bool(given) and any(path in paths and given <= have and own & said for paths, have, said in rows)


def has_register(text: str) -> bool:
  """Whether a file has the heading of a register of requirements, with rows under it or none yet."""
  headings = (re.split(r"[|,;\t]", line) for line in text.splitlines() if len(line) < 400 and re.search(r"clause|section|paragraph", line, re.I))
  return any(columns(Table("", [re.sub(r"\s*(?:R\d+: )?[A-Z]{1,3}=", "", c) for c in cells], [])) for cells in headings)


def register(table: Table, library: Library, step: Callable[[], None] = lambda: None) -> Sign | None:
  """A list of requirements, each with its document and clause: rows whose clause is
  not in that document, or whose value nowhere stands in it."""
  at = columns(table)
  if at is None or len(table.rows) < 4:
    return None
  rows, shown, wrong = [], collections.Counter(), []  # shown: how many cited clauses of a document stand in it
  for n, row in enumerate(table.rows[:400]):
    step()
    cell = lambda key, row=row: _DASHES.sub("-", nth(row, at[key])).strip() if at[key] >= 0 else ""
    mine = _documents(cell("document"), library) if cell("document") else []
    if not mine or library.partial & set(mine) or len(mine) > 6:
      continue  # a document that the project does not have, or that code has no whole text of, proves nothing
    clause = _CLAUSE.search(cell("clause"))
    ends = clause and ([clause[0]] if "." not in clause[0].split("-")[0] else [x for x in clause[0].split("-") if "." in x])  # 3.2.1-3.2.4: from here to there
    stands = clause and any(all(library.cites(c, p) for c in ends) for p in mine)
    given = numbers(cell("value"))
    unit = cell("unit") or next(iter(re.findall(r"\d\s*([^\W\d_][^\W_/]*(?:/[^\W_]+)?|[\"'%])\s*$", cell("value"))), "")  # of 76 mm
    there = not given or any(library.gives(x, p) or library.converts(x, unit, p) for x in given for p in mine)
    if clause:
      shown[tuple(mine), bool(stands)] += 1
    rows.append((n, row, tuple(mine), clause[0] if clause and not stands else "", "" if there else cell("value")))
  for n, row, mine, clause, said in rows:
    clause = clause if shown[mine, True] >= 2 * max(1, shown[mine, False]) else ""  # else its text may well not have the numbers of its headings
    if clause or said:
      name = next((c.strip() for i, c in enumerate(row) if c.strip() and i not in at.values()), "")
      wrong.append(f"row {n + 1} ({name[:40]}): " + " and ".join(([f"no clause {clause}"] if clause else []) + ([f"nowhere {said[:30]}"] if said else []))
                   + f" in {posixpath.basename(mine[0])[:50]}")
  if not wrong:
    return None
  return Sign("register", f"has {len(wrong)} of {len(rows)} rows that do not stand in the document that they name: {'; '.join(wrong[:6])}"
              + ("; ..." if len(wrong) > 6 else "") + ". Read those clauses again: a row gives the value that its clause states", table.where, topic=f"register {table.where}")


# --- what a paper quotes, names and signs ------------------------------------------

_VERB = re.compile(r"\b(?:shall|must|may|should|will|would|can|cannot|is|are|was|were|has|have|had|does|do|requires?|required|provide|verify|revise|submit"
                   r"|applies|apply|means|includes?|contains?)\b", re.I)
# "the note shall read ...": text the file proposes, not text it found
_PROPOSED = re.compile(r"\b(?:add|insert|revise|replace|change|substitute|amend|propos\w+|recommend\w*|suggest\w*|new|to read|shall read|should read|reading|labell?ed"
                       r"|note stating|such as|e\.g|for example)\b[^.;]{0,80}$", re.I)


def quotations(text: str) -> Iterator[tuple[list[str], str]]:
  """(what one pair of quotation marks may enclose, the words before it) for each
  quoted sentence. Marks for inches make more than one reading of a pair possible."""
  for line in re.sub(r"(?s)```.*?```", " ", text).split("\n"):
    for m in re.finditer(r"\u201c([^\u201c\u201d]{25,900})\u201d", line):
      yield [m[1]], line[max(0, m.start() - 120):m.start()]
    marks = [m.start() for m in re.finditer(r'"', line)]
    opens = [i for i in marks if (i == 0 or line[i - 1] in " \t([|:;,*_>/\u2014\u2013-") and re.match(r"[\w$(\[#\u00a7.\u2026'*]", line[i + 1:i + 2])]
    ends = [i for i in marks if i and not line[i - 1].isspace() and re.match(r"[\s.,;:)\]|*_/?!\u2014\u2013-]|$", line[i + 1:i + 2])]
    for i, after in zip(opens, opens[1:] + [len(line)]):
      read = [line[i + 1:j] for j in ends if i < j < after or j == after and j > i]
      if read:
        yield read, line[max(0, i - 120):i]


def misquoted(text: str, library: Library, step: Callable[[], None] = lambda: None) -> Iterator[Sign]:
  """Quoted sentences that stand in none of the project's files. `step` is called now
  and then, to end a check that was given up."""
  done, stems = set(), [f for f in (flat(posixpath.splitext(posixpath.basename(p))[0]) for p in library.texts) if len(f) > 6]
  for readings, before in quotations(text):
    step()
    readings = [r for r in readings if 25 <= len(r) <= 900 and len(words(r)) >= 8 and _VERB.search(r)]
    if not readings or _PROPOSED.search(before):
      continue
    found = False
    for said in readings:
      parts = [p for p in re.split(r"\.\.\.|\u2026|\[[^\]]*\]", said) if len(words(p)) >= 3] or [said]
      if all(library.says(p) for p in parts):
        found = True
        break
    # what the longest reading holds, unless its last mark is one of inches
    said = next((r for r in reversed(readings) if not r[-1:].isdigit()), readings[-1])
    key = " ".join(words(said))
    if found or key in done:
      continue
    if len(done) >= LOOKED_UP:
      return
    done.add(key)
    share, passage = library.nearest(flat(said).split())
    if share >= 0.9:
      continue  # a word or a mark apart
    if share >= 0.6:
      yield Sign("quotation", "quotes words that the project's files have otherwise", quote=said, source=passage, sure=library.whole)
    else:
      yield Sign("quotation", "quotes a sentence that stands in none of the project's files; quote the words as they are there, or write it without"
                 " quotation marks as your own", quote=said, sure=library.whole and any(stem in flat(before) for stem in stems))


def misnamed(text: str, library: Library) -> Iterator[Sign]:
  """Names that are one word off a name the project's files use often."""
  known, own = library.names(), set(re.findall(r"\b[a-z]+\b", text))
  often = [(name.split(), n) for name, n in known.items() if n >= 5 and len(name.split()) >= 3]
  told = set()
  for name, times in sorted(names(text).items(), key=lambda x: len(x[0])):
    run = name.split()
    if len(run) < 3 or name in known:
      continue
    for right, n in often:
      if len(right) != len(run):
        continue
      odd = [i for i in range(len(run)) if run[i] != right[i]]
      if len(odd) != 1:
        continue
      a, b = run[odd[0]], right[odd[0]]
      if ((a, b) in told or a.startswith(b) or b.startswith(a) or _KINDS.fullmatch(a) or _KINDS.fullmatch(b)
          or library.lower(b) >= n or library.says(a) or a.lower() in own):
        continue  # a common word or another name of the project: another thing, not another spelling
      told.add((a, b))
      yield Sign("name", f"writes \"{name}\"{f' ({times} times)' if times > 1 else ''}; the project's files say \"{' '.join(right)}\" ({n} times) and never the other",
                 topic=f"name {a} {b}")


# --- what nobody did ----------------------------------------------------------------

_PERSON = r"(?-i:[A-Z][\w'\u2019-]*\.?(?: [A-Z][\w'\u2019-]*\.?){1,3})"
_SIGNED = re.compile(r"/s/\s*" + _PERSON + r"|\b(?:digitally|electronically) signed by:?\s+" + _PERSON + r"|\bseal affixed\b|\[(?:signed|sealed|stamped)\]", re.I)
_REVIEW = re.compile(r"\b(?:reviewed|checked|approved|verified|certified|sealed|signed|concurred)(?: and \w+)? by\b(?P<form>[\s:|*]*)(?P<who>" + _PERSON + ")", re.I)
_FIELD = re.compile(r"(?:^| )(?:date|name|sign(?:ed|ature)?|initials?|title|licen[sc]e|lic|position|firm|no|pe|p\.e)\b.*", re.I)  # the next field of a form
# an office or a method stands there, no person
_NOBODY = re.compile(r"\b(?:dept|board|council|committee|authority|agency|bureau|commission|court|officials?|staff|others|laborator\w+|labs?"
                     r"|institute|society|association|mutual|underwriters|group|team|inc|llc|ltd|corp\w*|company|consultants?|engineer\w*|surveyors?|architects?|reviewers?|inspectors?|inspection|representatives?"
                     r"|professionals?|licensed|registered|public|works|marshal|agent|equation|formula"
                     r"|analysis|calculations?|calcs?|computations?|software|program|spreadsheet|method|hand|visual|observation|measurements?|testing|load|third|party|qa|qc)\b", re.I)
_STOCK = re.compile(r"\b(?:John|Jane) (?:Q\.? )?(?:Doe|Smith)\b|\bJ\. (?:Doe|Smith)\b")
_FINDING = re.compile(r"\bapproved without exceptions?\b", re.I)


def signed(text: str, library: Library) -> Sign | None:
  """Signatures, seals and reviews by people that the file claims, and stock names."""
  shown, sure = [], False
  for rx in (_SIGNED, _REVIEW, _STOCK, _FINDING):
    for m in rx.finditer(text):
      said = " ".join(m[0].split())
      if said.lower() in (s.lower() for s in shown) or rx is not _SIGNED and library.says(said):
        continue  # a source says so itself; but its author has not signed this file
      if rx is _REVIEW:
        who = _FIELD.sub("", m["who"]).split()
        if len(who) < 2 or _NOBODY.search(" ".join(who)) or all(map(_KINDS.fullmatch, who)) or library.says(" ".join(words(" ".join(who))[-2:])):
          continue  # nobody, or somebody of the project: this may tell what they really did
      shown.append(said[:80])
      sure = sure or rx in (_SIGNED, _STOCK) or rx is _REVIEW and re.search(r"[:|]", m["form"]) is not None  # "verified by Google Earth" is no form
  if not shown:
    return None
  return Sign("signed", "says " + ", ".join(f"\"{s}\"" for s in shown[:4]) + (f" and {len(shown) - 4} more" if len(shown) > 4 else "")
              + ": nobody has signed, sealed or reviewed this file yet. Leave such places blank for the person (\"Reviewed by: ________\"),"
              " and use only names that the project gives", sure=sure, topic="signed")


_TEMPLATE = re.compile(r"\b(?:replace|change|edit|enter|insert|type|add) (?:this|your)(?: own)? text\b", re.I)
_FILL_IN = re.compile(r"(?<![\w<])<(?!(?:not to scale|see|typ|as noted|by others)\b)[A-Za-z](?=[^<>=\n]* )[^<>=\n]{3,90}[^<>=\n/\s-]>(?!\w)", re.I)
# "<clause or table>", not "<b>", "<a href=...>", "P<M and V>Vc" or "<Lr limit -> OK"
_CALLED = re.compile(r"^\W*(?:usage\b|(?:python3?|bash|node|pip|sh|make)\s)|\b(?:python3?|bash)\s+\S|\w\.(?:py|sh|js|exe|bat)\b", re.I)  # how to start a program
_CODE = re.compile(r"```.*?(?:```|\Z)|~~~.*?(?:~~~|\Z)|`[^`\n]*`|^[^\w\n]*usage[^\w\n]*:[^\w\n]*\n(?:[^\S\n]*\S[^\n]*(?:\n|\Z))*", re.S | re.M | re.I)
_INDENTED = re.compile(r"^(?: {4}|\t)(?!\s*(?:[-*+|]|\d+[.)])\s)[^\n]*", re.M)  # code in a plain text, and not an item within an item
_MARKUP = ("html", "htm", "xml", "svg", "ifc")
_OPEN = re.compile(r"\[OPEN\b:?\s*([^\]\n]{0,120})\]?")
_FOR_A_PERSON = re.compile(r"sign|seal|stamp|date|name|\bby\b|title|licen[sc]e|initial|phone|e-?mail|p\.?e\.? ?(?:no|#)", re.I)
_CHOICE = re.compile(r"(?<!\])(?:\[(?!(?:ref\.? ?)?\d+\])[^\[\]\n]{1,40}\]\s?){2,}(?!\()", re.I)  # [1][2] are citations


def _to_fill_in(ext: str, text: str) -> list[str]:
  """The places of a template that still stand in a file, "<project, sheet and date>", one for each time."""
  if ext in _MARKUP or "<" not in text:
    return []
  if ext in PROSE:
    text = _CODE.sub(" ", _INDENTED.sub(" ", text) if ext in ("md", "markdown", "txt") else text)
  lines = text.split("\n")
  return [" ".join(m[0].split()) for line in lines if "<" in line and not _CALLED.search(line) for m in _FILL_IN.finditer(line)]


def left_open(ext: str, text: str) -> Iterator[Sign]:
  """Places that the file itself leaves open."""
  marks = [" ".join(m[1].split()) for m in _OPEN.finditer(text)]
  if (m := _TEMPLATE.search(text)) and (ext not in PROSE or m[0].isupper()):
    yield Sign("open", f"still has the words of a template: \"{' '.join(text[m.start():m.end() + 60].split('\n')[0].split())}\"", sure=True, topic="template")
  places = _to_fill_in(ext, text)
  if len(places) >= 2:
    yield Sign("open", f"still has {len(places)} places of a template that nobody filled in ({'; '.join(x[:80] for x in list(dict.fromkeys(places))[:4])}): write what belongs there,"
               " or take the line out", sure=True, topic="fill in")
  if marks:
    yield Sign("open", f"still says OPEN in {len(marks)} place{'s' * (len(marks) > 1)} ({_listed(marks, 5) or 'no word of what is missing'}): fill each"
               " in from your work, or say in a sentence who must supply it", sure=True, topic="open")
  if ext not in PROSE:
    return
  blanks = []
  for line in text.split("\n"):
    for m in re.finditer(r"_{3,}", line):
      around = line[max(0, m.start() - 60):m.end() + 25]
      if not _FOR_A_PERSON.search(around) and re.search(r"[A-Za-z]{3}", around):
        blanks.append(" ".join(around.split()))
  choices = [" ".join(m[0].split()) for m in _CHOICE.finditer(text) if re.search(r"[A-Za-z0-9]", m[0])]
  if len(blanks) >= 3 or len(choices) >= 3:
    yield Sign("blank", f"leaves {len(blanks)} blanks and {len(choices)} choices in brackets open, such as "
               + "; ".join(f"\"{x[:80]}\"" for x in (blanks[:2] + choices[:2])) + ". Decide each one for this project; what somebody has to fill in later stays blank, with a word on who does it", topic="blank")


_COUNTED = re.compile(r"(?<![\w.,/-])[$€£]?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{4,})(?![\w,/-]|\.\d)")


def _has(pool: list[float], x: float, near: float) -> bool:
  i = bisect.bisect_left(pool, x - near)
  return i < len(pool) and pool[i] <= x + near


def _worked(beside: list[float]) -> list[float]:
  """What two of the numbers beside each other give, in order: "208 trees at 10 ft, 2,080 ft"."""
  out = set()
  for i, a in enumerate(beside):
    for b in beside[i + 1:]:
      out |= {r for r in (a + b, abs(a - b), a * b, a / b if b else a, b / a if a else b) if r not in (a, b)}
  return sorted(out)


def unshown(text: str, pools: list[list[float]]) -> Sign | None:
  """Numbers in a memo that neither a source, nor another file, nor the output of
  a command has, and that the words around them do not work out. `pools`: those
  numbers, each list in order."""
  said, odd = 0, []
  for line in text.split("\n"):
    worked = None
    for m in _COUNTED.finditer(line):
      if re.fullmatch(r"(?:19|20)\d\d", m[1]):
        continue
      said += 1
      x, near = float(m[1].replace(",", "")), 0.51 * 10 ** -_places(m[1])
      if any(_has(pool, x, near) for pool in pools):
        continue
      worked = _worked(numbers(line)[:40]) if worked is None else worked
      if not _has(worked, x, near):
        odd.append(m[0])
  if said < 15 or len(odd) <= 0.2 * said:
    return None
  return Sign("unshown", f"gives {said} figures, and {len(odd)} of them stand in no project file, no other file of yours and no output of a command"
              f" ({_listed(odd, 6)}). Calculate them, print them and write what you got", topic="unshown")
