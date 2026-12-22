# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The numbers of a table against the same numbers in the other files.

A schedule, a results file and a memo about one design agree in most of their
numbers. So the numbers around a number tell whether two files speak of the same
thing, and no sentence has to be understood for that: a number is called wrong
only when its neighbours, found in the same way, are the same in both files.
Tables that differ in most cells are about different things, and nothing is said.
No model, no file, no project knowledge.
"""

from __future__ import annotations

import bisect
import itertools
import re
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Iterator

from quantities import FORMER, HEADED, Claim, about, clean, compare, dims

TABLES, CELLS, LINES = 40, 3000, 4000  # tables of a run, cells of a table and lines of a text that are compared, at most
SINGLE = 80  # a file with more numbers in its tables is data; a memo repeats only some of them


@dataclass
class Clash:
  """A number that other files give otherwise, although they agree in those around it."""
  file: str
  claim: Claim
  others: list[tuple[str, Claim]]
  what: str  # the row and the column
  same: int  # how many of the numbers around it are the same
  sure: bool


@dataclass
class _Table:
  file: str
  name: str
  rows: dict[str, dict[str, Claim | None]] = field(default_factory=dict)  # by row and column; None where two cells have one name
  labels: dict[str, str] = field(default_factory=dict)  # the rows' names as written
  columns: dict[str, str] = field(default_factory=dict)
  names: dict[str, str] = field(default_factory=dict)  # what else a row may be called: its first cell, when no other row begins so

  def close(self) -> None:
    """Gives the rows their short names, once all are in."""
    firsts = Counter(_key(label.split(" | ")[0]) for label in self.labels.values())
    for row, label in self.labels.items():
      first = _key(label.split(" | ")[0])
      if firsts[first] == 1 and first not in self.rows:
        self.names[first] = row
    self.names |= {row: row for row in self.rows}

  @property
  def size(self) -> int:
    return sum(map(len, self.rows.values()))

  def what(self, row: str, column: str) -> str:
    return ", ".join(filter(None, (self.labels[row], self.columns.get(column, ""))))

  def cells(self) -> Iterator[tuple[str, str, Claim]]:
    """Its numbers by row and column, but for those that two cells share a name of."""
    return ((row, column, c) for row, cells in self.rows.items() for column, c in cells.items() if c is not None)


# what a text says of such a row may be said of anything
_VAGUE = frozenset("total totals sum subtotal average mean maximum minimum max min other others none value values note notes item items unit units governing all"
                   " yes no ok date result results load loads design base case demand capacity limit check checks ratio cost costs".split())
_CLAUSE = re.compile(r"[;:]\s|,\s|\b(?:and|but|while|whereas)\b", re.I)
_SENTENCE = re.compile(r"[.;!?](?=\s)")
_TOKEN = re.compile(r"[^\W\d_]+|\d+")
_GAP = re.compile(r"\s?[-_/&'(]?\s?|\.")
_MONEY = frozenset(("cost", "price", "amoun"))  # what the unit says already


def _join(words: list[str]) -> str:
  """"LP-2", "LP 2" and "LP2" are one name, "B1.2" and "B12" are two."""
  out = ""
  for word in words:
    out += (" " if out[-1:].isdigit() and word[0].isdigit() else "") + word
  return out.replace("northsouth", "ns").replace("eastwest", "ew")


def _key(text: str) -> str:
  return _join(_TOKEN.findall(re.sub(r"\s*[(\[][^()\[\]]{1,14}[)\]]\s*$", "", clean(text)).lower()))


def _stems(name: frozenset[str], context: dict[str, frozenset[str]], row: bool = False) -> frozenset[str]:
  """The words that tell what a number is, but for the place it is of. By their
  stems: "settles" and "settlement"."""
  words = set(name)
  for group, senses in context.items():
    if group not in ("point", "at", "row") or row and group == "row":
      words |= senses
  return frozenset(w[:5] for w in words)


def _agree(a: Claim, b: Claim) -> bool | None:
  """Whether two numbers are the same; None when their units do not allow to say no."""
  if dims(a) == dims(b):
    return compare(a, b) in ("same", "last digit")
  if a.unit and b.unit:
    return None
  return True if compare(replace(a, unit=""), replace(b, unit="")) == "same" else None


def _apart(a: Claim, b: Claim, placed: bool = False) -> bool:
  """Whether both name a case, and not the same one. `placed` when their place is known to be one."""
  for k in a.context.keys() & b.context.keys() - {"at", "row"} - ({"point"} if placed else set()):
    one, two = a.context[k], b.context[k]
    if k == "point":  # "building a" is no other place than its pump "p-1", but "building b" is
      one, two = ({p for p in x if any(p.rpartition(" ")[0] == o.rpartition(" ")[0] for o in y)} for x, y in ((one, two), (two, one)))
    if one and two and not one & two:
      return True
  return False


def _digits(c: Claim) -> int:
  """How many digits of a number count: 12,000 has two, and is met by chance."""
  return len(re.sub(r"\D", "", c.text.split()[0]).strip("0"))


# words of a file's name that say what kind of paper it is, and words that say which case it is of
_PAPER = frozenset("memo report summary schedule table tables workbook spreadsheet book calc calcs calculation calculations result results output outputs data list register"
                   " sheet sheets appendix note notes document doc letter narrative basis design review response package estimate takeoff sizing check checks analysis model"
                   " export file files final message answer readme cover main full complete deliverable deliverables submission of for and the to in by".split())
_CASES = re.compile(r"summer|winter|spring|autumn|fall|season\w*|day|night|peak|off|normal|emergency|standby|backup|base|alternat\w*|option\w*|scenario\w*|cases?|phase\w*|stage\w*"
                    r"|scheme\w*|variant\w*|run|trial|dry|wet|rev\w*|ver\w*|v|before|after|existing|proposed|future|present|current|actual|measured|field|test\w*|observed|predicted|planned|tender|contract|bid|budget"
                    r"|min|max|low|high|upper|lower|best|worst|north|south|east|west|left|right|inlet|outlet|supply|return|heating|cooling|full|part|partial|empty|buildout|ultimate"
                    r"|initial|interim|temporary|permanent|construction|operat\w*|startup|shutdown|bypass|wind|seismic|snow|dead|live|service|factored|drained|undrained|static|dynamic")
_TOPICS = frozenset("wind seismic snow supply return heating cooling construction static dynamic".split())  # "seismic.md" may well be the memo of "forces.csv"


def two_cases(a: str, b: str, own: set[str], titles: tuple[str, str] = ("", "")) -> bool:
  """Whether two files may differ because they are of two cases or issues:
  "summer.csv" and "winter.csv", "loads.csv" and "loads_rev_b.csv". `own` are the
  stems of the words in the files themselves, `titles` the sheets or sections."""
  words, cases = [], []
  for file, title in ((a, titles[0]), (b, titles[1])):
    name, title = ({w.lower() for w in re.findall(r"[A-Z]?[a-z]+|[A-Z]+|\d+", x)} for x in (re.sub(r"\.\w+$", "", re.split("[/:]", file)[-1]), title))
    words.append({w for w in name - _PAPER if w[:5] not in own})
    cases.append({w for w in name | title if _CASES.fullmatch(w)})
  if not all(cases):
    cases = [c - _TOPICS for c in cases]
  return cases[0] != cases[1] or bool(words[0] - words[1] and words[1] - words[0])


def _two_tables(a: _Table, b: _Table) -> bool:
  own = {w[:5].lower() for t in (a, b) for x in (*t.labels.values(), *t.columns.values()) for w in re.findall(r"[A-Za-z]+", x)}
  return two_cases(a.file, b.file, own, (a.name, b.name))


def _tables(numbers: dict[str, list[Claim]]) -> list[_Table]:
  found: dict[tuple[str, str], _Table] = {}
  for file, claims in numbers.items():
    for c in claims:
      if not c.cell:
        continue
      name, label, column = c.cell
      if (file, name) not in found:
        if len(found) >= TABLES:
          break
        found[file, name] = _Table(file, name)
      t, row, at = found[file, name], _key(label.replace(" | ", " ")), _key(column)
      cells = t.rows.setdefault(row, {})
      t.labels.setdefault(row, label)
      t.columns.setdefault(at, " ".join(column.split()))
      cells[at] = None if at in cells else c
  for t in found.values():
    t.close()
  return [t for t in found.values() if not FORMER.search(f"{t.file.rsplit('/', 1)[-1]} {t.name}".replace("_", " "))]


# --- a table and a table ------------------------------------------------------------


def _with_table(a: _Table, b: _Table, columns: _Columns) -> Iterator[Clash]:
  """The cells that differ in two tables with the same rows and columns."""
  cells = []
  for row, mine in a.rows.items():
    first = _key(a.labels[row].split(" | ")[0])
    other = row if row in b.rows else b.names.get(first) if a.names.get(first) == row else None
    for column in mine.keys() & b.rows[other].keys() if other is not None else ():
      x, y = mine[column], b.rows[other][column]
      if x is not None and y is not None and not FORMER.search(column):
        cells.append((row, column, x, y, None if _apart(x, y) or columns.follows(y, x, row, a, b) or columns.follows(x, y, other, b, a) else _agree(x, y)))
  same = sum(verdict is True for *_, verdict in cells)
  kept = {column for _, column, _, _, verdict in cells if verdict is True}
  # a column that differs in every row is of another case; a single row says nothing of that
  off = [(row, column, x, y) for row, column, x, y, verdict in cells
         if verdict is False and (column in kept or sum(c == column for _, c, *_ in cells) == 1)]
  if same >= 2 * len(off):
    for row, column, x, y in off:
      yield Clash(a.file, x, [(b.file, y)], a.what(row, column), same, same >= max(2, 3 * len(off)))


# --- a table and a text -------------------------------------------------------------


@dataclass
class _Said:
  """A number in a text, and what is said of it."""
  claim: Claim
  words: frozenset[str]  # of the clause that leads to it
  around: frozenset[str]  # behind it: "in the second stage"
  before: frozenset[str]  # of the clauses before: "P-2 serves the cooling loop: ..."
  sentence: tuple[int, int]  # its line and its sentence
  plain: bool  # it gives a value: it is no part of a working, no bound and no former value
  held: bool = False  # a row's name in brackets stands right behind it: "41.0 A (LP-1)"


@dataclass
class _Line:
  text: str
  numbers: list[_Said]
  hits: list[tuple[int, int, str]]  # the names of rows in it
  points: frozenset[str]  # the marks it names, such as "P-20"
  ends: list[int]  # of its sentences

  def sentence(self, at: int) -> tuple[int, int]:
    i = bisect.bisect_left(self.ends, at)
    return self.ends[i - 1] if i else 0, self.ends[i] if i < len(self.ends) else len(self.text)


def _names(text: str, known: set[str], taken: list[int]) -> list[tuple[int, int, str]]:
  """Where a text has one of the names. "B1 2 m" is not "B12", nor "level 2.4 m" "level 2":
  `taken` says where its numbers stand."""
  words, out, taken = [(m[0].lower(), m.start(), m.end()) for m in _TOKEN.finditer(text)], [], sorted(taken)
  for i, (_, start, _) in enumerate(words):
    if start and (text[start - 1].isalnum() or text[start - 1] in ".," and text[start - 2:start - 1].isdigit()):
      continue
    for n in range(1, min(8, len(words) - i) + 1):
      end = words[i + n - 1][2]
      if n > 1 and not (words[i + n - 2][2] == words[i + n - 1][1] or _GAP.fullmatch(text, words[i + n - 2][2], words[i + n - 1][1])):
        break
      held = bisect.bisect_left(taken, start)
      if not text[end:end + 1].isalnum() and not re.match(r"[.,]\d", text[end:end + 2]) and not (held < len(taken) and taken[held] < end):
        key = _join([w for w, _, _ in words[i:i + n]])
        if key in known:
          out.append((start, end, key))
  return out


def _lines(claims: list[Claim], known: set[str]) -> list[_Line]:
  """The lines of a text that hold numbers, without its tables, and the rows they name."""
  lines: dict[tuple[int, str], list[Claim]] = {}
  for c in claims:
    if not c.cell and c.full:
      lines.setdefault((c.row, c.full), []).append(c)
  out = []
  for (_, text), found in itertools.islice(lines.items(), LINES):
    text = clean(text)[:4000]
    line = _Line(text, [], _names(text, known, [c.at for c in found]), about(text)[1].get("point", frozenset()),
                 [m.end() for m in _SENTENCE.finditer(text)])
    headed = HEADED.match(text)  # "Factored loads (kN): C1 1,240; C2 1,860"
    for c in found:
      first = line.sentence(c.at)[0]
      lead = text[max(first, c.at - 240):c.at]
      words = _stems(c.name, {}) | (_stems(*about(_CLAUSE.split(lead)[-1])) or _stems(*about(lead)))
      if headed and c.at >= headed.end():
        words |= _stems(*about(headed[1]))
      line.numbers.append(_Said(c, words, _stems(c.rider, {}), _stems(c.intro, {}), (len(out), first), not (c.part or c.aside or c.loose)))
    out.append(line)
  return out


def _told(names: dict[str, str], lines: list[_Line], total: str = "") -> dict[str, list[_Said]]:
  """What a text says of each row. A number that may be of two rows is left out.
  `total` is the row of totals, which a text need not name at its beginning."""
  told: dict[str, list[_Said]] = {}
  for line in lines:
    hits = [(start, end, names[key]) for start, end, key in line.hits if key in names]
    hits = [h for h in hits if not any(g[0] <= h[0] and h[1] <= g[1] and g[1] - g[0] > h[1] - h[0] for g in hits)]
    held = {}  # "41.0 A (LP-1)": a name in brackets behind a number is its own
    for start, end, row in hits:
      if line.text[start - 1:start] == "(" and line.text[end:end + 1] == ")":
        held |= {n.claim.at: (start, row) for n in line.numbers
                 if (stop := n.claim.at + len(n.claim.text)) < start and not line.text[stop:start - 1].strip()}
    hits = [h for h in hits if h[0] not in {start for start, _ in held.values()}]
    for m in re.finditer(r"\brespectively\b", line.text):
      first, stop = line.sentence(m.start())
      mine, marks = [n.claim.at for n in line.numbers if first <= n.claim.at < stop], [h for h in hits if first <= h[0] < stop]
      if len(mine) == len(marks) > 1:
        held |= {at: (start, row) for at, (start, _, row) in zip(mine, marks)}
    owner, last, sentence = None, 0, -1  # the row that the number before is of
    heads = bool(re.match(r"\W*(?:grand )?totals?\W*[:|]", line.text, re.I))  # "**Totals:** supply 1,950 cfm; return 1,640 cfm"
    for i, n in enumerate(line.numbers):
      # "building a" over the text says nothing of a table of pumps; "zone 7" does of one of zones
      at, points = n.claim.at, [p for p in n.claim.context.get("point", ()) if " " not in p or any(k.startswith(_key(p.rpartition(" ")[0])) for k in names)]
      own = {names[_key(p)] for p in points if _key(p) in names}
      if at in held:
        n.held = True
        told.setdefault(held[at][1], []).append(n)
        continue
      if total and (heads or "total" in n.words | n.before) and not any(first <= start < stop for start, *_ in hits for first, stop in [line.sentence(at)]):
        n.words |= {"total"}
        told.setdefault(total, []).append(n)
      if not hits and not own:
        continue
      first, stop = line.sentence(at)
      since = {row for start, _, row in hits if max(first, last if sentence == first else 0) <= start < at}
      if points:
        row = own.pop() if len(own) == 1 else None
      elif since:
        row = since.pop() if len(since) == 1 else None
      elif sentence == first and last:
        row = owner
      else:
        after = min([x.claim.at for x in line.numbers[i + 1:]] + [stop])
        behind, earlier = {r for start, _, r in hits if at < start < after}, {r for start, _, r in hits if start < first}
        row = behind.pop() if len(behind) == 1 else earlier.pop() if len(earlier) == 1 and not behind else None
      owner, last, sentence = row, at, first
      if row is not None:
        told.setdefault(row, []).append(n)
  return told


class _Numbers:
  """All numbers of a file, by their size."""

  def __init__(self, claims: list[Claim]):
    self.by = [(size, sorted(claims, key=size)) for size in (lambda c: c.base, lambda c: c.value)]

  def have(self, a: Claim, bare: bool = False, besides: set[int] = frozenset()) -> bool:
    """Whether the file has a number, rounded or not, whatever it says of it. With
    `bare` a number without the unit, or with another, will do; `besides` are those
    known to be of something else."""
    for size, known in self.by:
      near = abs(size(a)) * 0.06  # 12 kip for 12.4 kip
      i = bisect.bisect_left(known, size(a) - near, key=size)
      while i < len(known) and size(known[i]) <= size(a) + near:
        b = known[i]
        if id(b) not in besides and (
            _agree(a, b) if a.unit and dims(a) == dims(b) else (bare or _digits(a) > 2) and compare(replace(a, unit=""), replace(b, unit="")) == "same"):
          return True
        i += 1
    return False


class _Columns:
  """The columns and the cells of all tables: what else a number of a text may be."""

  def __init__(self, tables: list[_Table]):
    self.heads: dict[str, set[frozenset[str]]] = {}  # the words of each column, by one of them
    self.cells: dict[str, list[tuple[frozenset[str], Claim, _Table]]] = {}  # the cells of each row with their table, by its names
    self.files: dict[frozenset[str], list[tuple[Claim, str]]] = {}  # the cells of each kind of column with their file
    for t in tables:
      keys: dict[str, list[str]] = {}
      for key, row in t.names.items():
        keys.setdefault(row, []).append(key)
      for row, _, c in t.cells():
        words = _stems(c.name, c.context)
        if words:
          self.heads.setdefault(min(words), set()).add(words)
          self.files.setdefault(words, []).append((c, t.file))
        for key in keys.get(row, ()):
          self.cells.setdefault(key, []).append((words, c, t))

  def named(self, n: _Said, words: frozenset[str]) -> bool:
    """Whether a number that does not come with all the `words` of a column comes with those of another."""
    return not words <= n.words and any(w <= n.words and not w <= words for one in n.words for w in self.heads.get(one, ()))

  def given(self, n: _Said, words: frozenset[str], row: str) -> bool:
    """Whether such a number is what another column has in the row."""
    return not words <= n.words and any(not w <= words and not words <= w and _agree(c, n.claim) for w, c, _ in self.cells.get(row, ()))

  def elsewhere(self, n: _Said, words: frozenset[str], file: str) -> bool:
    """Whether another file has the number in such a column: the text speaks of its case."""
    return any(f != file and _agree(c, n.claim) for c, f in self.files.get(words, ()))

  def follows(self, y: Claim, x: Claim, row: str, t: _Table, but: _Table | None = None) -> bool:
    """Whether what differs from a table's cell `x` is what its sister of another case has there."""
    words = _stems(x.name, x.context)
    return any(w == words and s is not t and s is not but and _agree(c, y) and (s.file == t.file or but is None or _two_tables(s, t))
               for key, r in t.names.items() if r == row for w, c, s in self.cells.get(key, ()))


def _with_text(t: _Table, other: str, numbers: _Numbers, lines: list[_Line], columns: _Columns, whole: bool = False) -> Iterator[Clash]:
  """What a text says of the rows of a table, against the table. `whole` when a
  row is a whole sheet, and its lines are the columns."""
  totals = [row for row, label in t.labels.items() if re.fullmatch(r"\W*(?:grand |sub)?totals?\W*", label.split(" | ")[0], re.I)]
  total = totals[0] if len(totals) == 1 else ""
  told = _told({key: row for key, row in t.names.items() if _telling(key)}, lines, total)
  same, off = 0, []
  usual: set[str] = set()  # the words that come with the numbers on which both agree
  matched: set[int] = set()  # those numbers
  anchored: set[tuple[str, tuple[int, int]]] = set()  # the sentences with such a number, by row
  measured: dict[Any, set[str]] = {}  # the columns of each kind of unit
  for _, column, a in t.cells() if told else ():
    measured.setdefault(dims(a), set()).add(column)
  spoken: Counter[tuple[str, frozenset[str]]] = Counter()  # how the text names a column where both agree: "LP-1: 41.0 A" leaves it out
  for row, column, a in t.cells() if told else ():
    if row not in told or FORMER.search(column):
      continue
    words = _stems(a.name, a.context, whole)
    words = words - _MONEY or words if a.unit in ("USD", "$") else words
    # the unit alone says which column it is
    lone = bool(a.unit) and (len(measured[dims(a)]) == 1 or row == total and sum(c is not None and dims(c) == dims(a) for c in t.rows[row].values()) == 1)
    equal = [n for n in told[row] if _agree(a, n.claim) and (words & n.words or lone and n.claim.unit or _digits(n.claim) > 2)
             and not columns.named(n, words)]
    if equal:
      same += 1
      spoken.update({(column, words & n.words) for n in equal})
      usual.update(*(n.words | n.before for n in equal))
      anchored |= {(row, n.sentence) for n in equal}
      matched |= {id(n.claim) for n in equal}
    elif words:
      rest = [n for n in told[row] if n.plain and (words <= n.words or lone and n.claim.unit) and _agree(a, n.claim) is False and not _apart(a, n.claim, n.held)
              and not columns.named(n, words) and not any(columns.given(n, words, key) for key in t.names if t.names[key] == row)
              and not columns.follows(n.claim, a, row, t)
              and not any(compare(x, n.claim) == "same" for _, c, x in t.cells() if c == column)]  # that of another row: only not seen as such
      if rest:
        off.append((row, column, a, words, rest))
  off = [(row, column, a, rest, words | _stems(*about(t.labels[row]), row=True)) for row, column, a, words, found in off
         if (rest := [n for n in found if words <= n.words or spoken[column, words & n.words] > 1])
         and (other == t.file or not numbers.have(a, besides=matched))]
  if same < 2 * len(off):
    return
  for row, column, a, rest, words in off:
    adds = [cells.get(column) for r, cells in t.rows.items() if r != row] if row == total else []
    adds = sum(c.base for c in adds) if len(adds) > 1 and None not in adds else None  # what the total should be
    # words that no number of this column came with: perhaps another quantity
    plain = [n.claim for n in rest if not (n.words | n.around | (frozenset() if (row, n.sentence) in anchored else n.before)) - words - usual
             and _holds(a, n.claim, t.rows[row], words) or adds and n.claim.unit and abs(n.claim.base - adds) <= 0.002 * abs(adds)]
    if plain and len({c.base for c in plain}) == 1:
      yield Clash(t.file, a, [(other, plain[0])], t.what(row, column), same, same >= max(3, 3 * len(off)))


def _holds(a: Claim, c: Claim, cells: dict[str, Claim | None], words: frozenset[str]) -> bool:
  """Whether the row meets the conditions that a text's number holds for: "for the
  25-year storm" in the row of 25 years, "with 15% contingency" in the row of that."""
  for x in c.context.get("at", frozenset()) - a.context.get("at", frozenset()):
    value, *rest = x.split()
    if not (rest and rest[-1][:5] in words) and not any(b is not None and value == f"{b.value:g}" for b in cells.values()):
      return False
  return True


def _telling(key: str) -> bool:
  """Whether a row's name in a text can only mean that row."""
  return key not in _VAGUE and bool(re.search("[a-z]", key)) and (bool(re.search(r"\d", key)) or len(key) > 3 or key in ("ns", "ew"))


def _with_values(tables: list[_Table], other: str, numbers: _Numbers, lines: list[_Line], known: _Columns) -> Iterator[Clash]:
  """A small results file against a text that does not name its rows: a value that
  the text gives nowhere, although it gives the others and something else under the
  same words."""
  spoken = [n for line in lines for n in line.numbers]
  rows = {key for t in tables for key in t.names if _telling(key)}
  marks = {p for line in lines for p in line.points}
  free = [n for line in lines if not any(key in rows for *_, key in line.hits) and (len(marks) < 2 or not line.points) for n in line.numbers if n.plain]
  columns: dict[str, list[Claim]] = {}
  met: set[int] = set()  # the cells the text repeats
  for t in tables:
    for _, column, a in t.cells():
      columns.setdefault(column, []).append(a)
      words = _stems(a.name, a.context)
      if a.name and any(_agree(a, n.claim) and (words & n.words or _digits(n.claim) > (1 if a.unit and n.claim.unit else 2)) for n in spoken):
        met.add(id(a))
  off = []
  for t in tables:
    for row, column, a in t.cells():
      if id(a) in met or not a.name or not a.unit or numbers.have(a, True):
        continue
      words = _stems(a.name, a.context)
      rest = [n for n in free if words <= n.words and _agree(a, n.claim) is False and not any(_agree(x, n.claim) for x in columns[column])
              and not known.elsewhere(n, words, t.file)]
      if rest:
        words |= _stems(*about(t.labels[row]), row=True)
        exact = [n for n in rest if not (n.words | n.around | n.before) - words and _holds(a, n.claim, t.rows[row], words)]
        off.append((t, row, column, a, rest, exact))
  if len(off) != 1 or len(met) < 4:
    return
  [(t, row, column, a, rest, exact)] = off
  one = len({n.claim.base for n in exact}) == 1
  # of a column with several rows all the others must be in the text, and one value left over
  if len(columns[column]) == 1 or one and all(id(x) in met for x in columns[column] if x is not a):
    yield Clash(t.file, a, [(other, n.claim) for n in (exact if one else rest)[:4]], t.what(row, column), len(met), one)


def _sheets(tables: list[_Table]) -> list[_Table]:
  """Each workbook as one table with a row for each sheet: "Option A" is a sheet,
  and its lines are what a text says of it."""
  books: dict[str, _Table] = {}
  for t in tables:
    if t.name:
      book, key = books.setdefault(t.file, _Table(t.file, "")), _key(t.name)
      book.labels[key], cells = t.name, book.rows.setdefault(key, {})
      for row, columns in t.rows.items():
        for column, c in columns.items():
          label = f"{t.labels[row]} {t.columns[column]}".strip() if len(columns) > 1 or not row else t.labels[row]
          at = _key(label)
          book.columns[at] = label
          cells[at] = None if at in cells else c
  for book in books.values():
    book.close()
  return [book for book in books.values() if len(book.rows) > 1]


# --- all of them --------------------------------------------------------------------


def clashes(numbers: dict[str, list[Claim]], go_on: Callable[[], None] = lambda: None) -> list[Clash]:
  """Every number that another file, which agrees in the numbers around it, gives
  otherwise. Of several files the one that stands alone is the one named."""
  tables = _tables(numbers)
  found: list[Clash] = []
  small = [t for t in tables if t.size <= CELLS]
  books = _sheets(small)
  names = {key for t in small + books for key in t.names if _telling(key)}
  columns = _Columns(small + books)
  for a, b in itertools.combinations(tables, 2):
    go_on()
    if a.file != b.file and not _two_tables(a, b):
      found += _with_table(a, b, columns)
  by_file: dict[str, list[_Table]] = {}
  for t in small:
    by_file.setdefault(t.file, []).append(t)
  for other, claims in numbers.items():
    go_on()
    lines, known = _lines(claims, names), _Numbers(claims)
    for t in small if lines else ():
      go_on()
      found += _with_text(t, other, known, lines, columns)
    for book in books if lines else ():
      if book.file != other:
        found += _with_text(book, other, known, lines, columns, whole=True)
    for file, group in by_file.items() if lines else ():
      go_on()
      if file != other and sum(t.size for t in group) <= SINGLE:
        found += _with_values(group, other, known, lines, columns)
  often = Counter(id(c) for x in found for c in [x.claim] + [c for _, c in x.others])
  out: dict[int, Clash] = {}
  seen: set[int] = set()
  for x in sorted(found, key=lambda x: (not x.sure, -max(often[id(c)] for c in [x.claim] + [c for _, c in x.others]))):
    (other, c), *more = x.others
    if not more and often[id(c)] > often[id(x.claim)]:
      x = replace(x, file=other, claim=c, others=[(x.file, x.claim)])
    if id(x.claim) in out:
      known = {id(c) for _, c in out[id(x.claim)].others}
      out[id(x.claim)].others += [(k, c) for k, c in x.others if id(c) not in known]
    elif not {id(x.claim)} | {id(c) for _, c in x.others} <= seen:
      out[id(x.claim)] = x
    seen |= {id(x.claim)} | {id(c) for _, c in x.others}
  return list(out.values())
