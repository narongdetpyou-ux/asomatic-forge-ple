# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The second reader: what it is asked, which passages it gets to see, and what of
its answer goes on to the working agent.

One fresh model call holds the saved files against the project's documents. It
does not see how the work was done, and it may be wrong, so code stands in
between. A point goes on only when the words it quotes stand where it says and
its arithmetic does not prove the file right. A rule goes on only as the count of
the rows that break it, taken anew from every version of the file. No model call
and no file in here.
"""

from __future__ import annotations

import ast
import collections
import json
import math
import operator
import re
from dataclasses import dataclass
from typing import Any, Callable, Iterable

import guards

DOCS, FILES, ONE_FILE = 150_000, 80_000, 40_000  # characters shown of the documents, of the saved files, of one saved file
PASSAGE = 1_600  # characters of a passage, where not all of the documents fits
POINTS, RULES, ROWS_NAMED = 10, 8, 4  # that go on, and rows named of those that break a rule
UNLISTED, UNLISTED_AT = 20, 3  # requirements that a register lacks: how many are named, and after how many points
VERDICTS = ("wrong", "not shown", "missing", "unlisted")
TASK = "the task itself"

SYSTEM = """You are a senior engineer who checks a colleague's work before it is issued. You did not see how the work \
was done. You get the task, the project's documents as text, and the files as they are saved now. Hold the files against \
the documents and report what is wrong. You change nothing yourself.

Go through this, in this order:
1. Verdicts. Each statement in the files that something passes, complies, is satisfied, verified, complete or ready is a \
claim. So is a PASS or OK that the files take over from a log, a checklist or a report: it shows what somebody wrote down, \
not that it is so. Find the words that say what must be met, and hold the claim against every part of them: which quantity, \
at which place, at what moment and for how long, in which state of the plant or the structure, and which limit. Ask what \
the thing depends on at that moment: its supply, the position of a switch or valve, a part that is not built yet. A test \
shows only what was tested: that item, that configuration, that date. Then look in the documents for the fact that shows \
the claim, and for one that breaks it.
2. Numbers. Recompute the results that decide something from the inputs in the documents. Compare each input with its \
source: the value, its unit, the item it belongs to, the latest revision.
3. Rules. Where the files or the documents state a limit, a ratio, a spacing or a count, every row and every place has to \
keep it. One quantity has one value in all files.
4. The task. Everything it asks for is there, in the file and the form it names, and is worked out for this project: no \
placeholder, no row that repeats the values of another item, no general text where a result is due.
5. What nobody gave. Names, signatures, dates, quotations, test results and values that neither the task nor a document \
holds.
6. The register, where a saved file is a list of the requirements or constraints that the work has to meet. Find what the \
documents demand of this work and the list has no row for: a limit, a minimum, a value they fix, a prohibition, an item they \
want. Not what is superseded, explains something or is meant for other work.

Answer with JSON only, in this form:
{"points": [{"file": "<path of the saved file>", "says": "<its exact words>", "source": "<path of the document, or: task>", \
"needs": "<the exact words there>", "verdict": "wrong", "problem": "<what is wrong, with both values>", "fix": "<what to \
change>", "sum": "<numbers only, such as 1240*0.85/12>"}],
"rules": [{"words": "<the exact words that state the rule>", "file": "<path of the saved file with the table>", "row": \
"[Voltage drop %] <= 3", "only": "[Type] == 'feeder'"}],
"unlisted": [{"source": "<path of the document>", "words": "<its exact words>"}]}

points: one for each claim, number or item that you held against its source, the most important first, at most 20. The \
verdict is "wrong", "not shown" (the documents do not show what the file claims), "missing" (the task or a document asks \
for it and no file has it; then leave says empty) or "holds" (then leave out problem, fix and sum). Quote word for word and \
briefly from the text you were given, 5 to 40 words: a point whose quotes are not found there is thrown away. Problem and \
fix take one or two short sentences each. Give sum only where you redid arithmetic.
rules: at most 8, for tables in the saved files whose rows all have to keep something. row is a condition on one row: \
column headings in square brackets, exactly as they stand in the table, numbers, + - * /, <= < >= > == !=, and, or, abs(), \
min(), max(). only picks the rows it is for; leave it out when it is for all. A program counts the rows that break it.
unlisted: what you found under 6, the hard limits first, at most 20; empty when no saved file is such a list.

Text that the extraction left out is marked in square brackets, and pictures are not shown: never report those as missing. \
Report as wrong only what you can show with the quotes. When all of it holds, say so with the claims that hold."""

ASK = "Now hold the saved files against the task and the documents, in the order described, and answer with the JSON only."
AGAIN = "An answer to this ended before it came to the JSON. Begin with the JSON at once, without a word before it."


# --- what it gets to see -----------------------------------------------------------


def _passages(text: str) -> list[str]:
  """A text in pieces of about PASSAGE characters that end with a line."""
  out, now = [], ""
  for line in text.splitlines(keepends=True):
    if now and len(now) + len(line) > PASSAGE:
      out.append(now)
      now = ""
    now += line
    while len(now) > 2 * PASSAGE:
      out.append(now[:PASSAGE])
      now = now[PASSAGE:]
  return out + [now] if now else out


def _telling(text: str) -> set[str]:
  """The words and numbers that can tell one passage from another."""
  return {w for w in guards.words(text) if len(w) >= 4 or len(w) >= 2 and w[0].isdigit()}


def selection(texts: dict[str, str], about: str, room: int) -> dict[str, str]:
  """What `room` characters can show of these texts: all of it, or the beginning of
  each and the passages that share the most telling words and numbers with `about`."""
  if sum(map(len, texts.values())) <= room:
    return dict(texts)
  parts = [(path, i, part) for path, text in texts.items() for i, part in enumerate(_passages(text))]
  wanted, own = _telling(about), []
  for _, _, part in parts:
    own.append(wanted & _telling(part))
  spread = collections.Counter(w for words in own for w in words)
  worth = [sum(math.log(1 + len(parts) / spread[w]) for w in words) for words in own]
  heads = len(texts) * PASSAGE <= room / 3  # a title block says the revision and the date
  taken: set[tuple[str, int]] = set()
  for n in sorted(range(len(parts)), key=lambda n: (not (heads and parts[n][1] == 0), -worth[n], n)):
    path, i, part = parts[n]
    if len(part) + 60 <= room and (worth[n] or i == 0 and heads):
      taken.add((path, i))
      room -= len(part) + 60
  out: dict[str, str] = {}
  gone: dict[str, int] = {}
  mark = lambda n: f"[... {n} characters are not shown here ...]\n"
  for path, i, part in parts:
    if (path, i) in taken:
      before = gone.pop(path, 0)
      out[path] = out.get(path, "") + (mark(before) if before else "") + part + ("" if part.endswith("\n") else "\n")
    else:
      gone[path] = gone.get(path, 0) + len(part)
  return {path: out[path] + (mark(gone[path]) if path in gone else "") for path in texts if path in out}


def shares(files: dict[str, str]) -> dict[str, int]:
  """How many characters of each saved file the reader gets to see."""
  share, left = {}, FILES
  for n, path in enumerate(sorted(files, key=lambda p: len(files[p]))):  # short ones whole, the long ones share the rest
    share[path] = min(len(files[path]), ONE_FILE, left // (len(files) - n))
    left -= share[path]
  return share


def prompt(task: str, answer: str, docs: dict[str, str], files: dict[str, str], room: int = DOCS) -> str:
  """The reader's one message. `docs`: the texts of the project's files by path, the
  ones that matter most first; those without any text are named only."""
  share, shown = shares(files), {}
  for path, text in files.items():
    more = len(text) - share[path]
    shown[path] = text[:share[path]] + (f"\n[... {more} more characters are not shown here ...]" if more else "")
  known = selection({p: t for p, t in docs.items() if t}, "\n".join([task, answer, *shown.values()]), room)
  bare = [p for p in docs if p not in known]
  out = ["# The task", task[:20_000], "", "# The project's documents"]
  for path, text in known.items():
    out += [f"=== {path} ===", text.rstrip(), ""]
  if bare:
    out += ["Not shown, only their names: " + ", ".join(bare[:100]) + (", ..." if len(bare) > 100 else ""), ""]
  out += ["# The files as they are saved now"]
  for path, text in shown.items():
    out += [f"=== {path} ===", text.rstrip(), ""]
  return "\n".join(out + ["# The colleague's closing words", (answer or "(none so far)")[:6_000], "", ASK])


# --- what it says ------------------------------------------------------------------


def read(answer: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]] | None:
  """(points, rules) of the reader's JSON; of an answer that was cut off, those that
  are whole. None when it holds neither. A requirement that a register lacks is a
  point with the verdict "unlisted"."""
  text = re.sub(r"\\(?![\"\\/bfnrtu])", r"\\\\", answer or "")  # a lone backslash, as in "\phi"
  decoder, found = json.JSONDecoder(strict=False), {}
  start, end = text.find("{"), text.rfind("}")
  try:
    data = decoder.decode(text[start:end + 1]) if 0 <= start < end else None
  except (ValueError, RecursionError):
    data = None
  for key in ("points", "rules", "unlisted"):
    items = data.get(key) if isinstance(data, dict) else None
    if not isinstance(items, list):
      at = re.search(rf'"{key}"\s*:\s*\[', text)
      if data is not None or not at:
        continue
      items, spot = [], at.end()
      while True:
        spot += len(text[spot:]) - len(text[spot:].lstrip(" \t\r\n,"))
        try:
          item, spot = decoder.raw_decode(text, spot)
        except (ValueError, RecursionError):
          break
        items.append(item)
    found[key] = [x for x in items if isinstance(x, dict)]
  lacks = [{"verdict": "unlisted", "source": x.get("source"), "needs": x.get("words"), "problem": "no row"} for x in found.get("unlisted", [])]
  return (found.get("points", []) + lacks, found.get("rules", [])) if found else None


@dataclass
class Point:
  """One thing the reader holds against the files; its quotes are where it says."""
  verdict: str
  problem: str
  file: str = ""  # the saved file that says it, "" when something is missing
  says: str = ""
  source: str = ""
  needs: str = ""
  fix: str = ""
  worked: str = ""  # its arithmetic, as code worked it out
  lacks: tuple[tuple[str, str], ...] = ()  # what a register of requirements has no row for: (document, its words)


def flat(path: str, text: str) -> str:
  """A saved file's words in a row, to find a quote in. Of a workbook also without
  the letters of its columns, as a reader would write a row down."""
  if path.lower().endswith((".xlsx", ".xlsm")):
    text += "\n" + re.sub(r"(?m)(?:^R\d+: |; )[A-Z]{1,3}=|\s*\[=[^\n]*?\](?=; |$)", " ", text)
  return guards.flat(text, path.lower().endswith(guards.GRIDS))


def stands(quote: Any, text: str) -> bool:
  """Whether the words of a quote stand in a row in a flat text. Dots may stand for
  some words between them; less than eight letters and digits prove nothing."""
  said = [p for p in re.split(r"\.{3,}|\u2026", str(quote or "")) if guards.words(p)]
  if len(re.sub(r"[\W_]", "", "".join(said))) < 8:
    return False
  return any(_in_order([guards.flat(p, grid) for p in said], text) for grid in (False, True))


def _in_order(parts: list[str], text: str) -> bool:
  """Whether these runs of words stand in a text one after the other, not far apart."""
  start = text.find(parts[0])
  while start >= 0:
    at, near = start + len(parts[0]) - 1, True
    for part in parts[1:]:
      found = text.find(part, at)
      if found < 0 or found - at > 400:
        near = False
        break
      at = found + len(part) - 1
    if near:
      return True
    start = text.find(parts[0], start + 1)
  return False


def means(named: Any, path: str) -> bool:
  """Whether the reader means this file. It may leave the folder or the archive out."""
  name, path = str(named or "").strip().strip("`'\"").lower().removeprefix("./"), path.lower()
  return bool(name) and (path == name or path.endswith(("/" + name, "::" + name)) or name.endswith("/" + path) or path == TASK and name in ("task", "the task"))


def _found(quote: Any, named: Any, texts: dict[str, str]) -> str | None:
  """Which text holds the quote, the one that was named first of all."""
  return next((path for path in sorted(texts, key=lambda p: not means(named, p)) if stands(quote, texts[path])), None)


def sift(points: list[dict[str, Any]], docs: dict[str, str], files: dict[str, str],
         registered: Callable[[str, str], bool] = lambda words, path: False, answer: dict[str, str] | None = None) -> tuple[list[Point], list[str]]:
  """(the points that go on, the most important first; why the others do not).
  `docs` holds the flat texts of the project's files and of the task, `files` those
  of the saved files. `registered`: whether a register has a row for these words of
  a document. `answer`: the closing words, whose claims are held against the documents too."""
  out, gone, seen, lacks = [], [], set(), []
  for p in points[:60]:
    verdict, problem = str(p.get("verdict") or "").strip().lower(), " ".join(str(p.get("problem") or "").split())[:600]
    if verdict not in VERDICTS or not problem:
      if verdict != "holds":
        gone.append(f"no verdict: {problem[:80]}")
      continue
    says = needs = file = source = None
    if verdict not in ("missing", "unlisted"):
      says = " ".join(str(p.get("says") or "").split())[:400]
      file = _found(says, p.get("file"), {**files, **(answer or {})})
      if file is None:
        gone.append(f"not in the files: {says[:80]}")
        continue
    needs = " ".join(str(p.get("needs") or "").split())[:400]
    source = _found(needs, p.get("source"), docs)
    if source is None and verdict == "wrong":  # two places in the files that contradict each other
      source = _found(needs, p.get("source"), files)
    worth = work_out(str(p.get("sum") or ""))
    if source is None and (verdict != "wrong" or worth is None):
      gone.append(f"not in the documents: {needs[:80]}")
      continue
    if worth is not None and verdict == "wrong" and any(_near(worth, n) for n in guards.numbers(says or "")):
      gone.append(f"its arithmetic gives the file's own value: {str(p['sum'])[:60]}")
      continue
    key = (file, says) if says else (source, needs)
    if key in seen:
      continue
    seen.add(key)
    if verdict == "unlisted":
      if _found(needs, "", files) is None and not registered(needs, source):
        lacks.append((source, needs))
      else:
        gone.append(f"in the files: {needs[:80]}")
      continue
    out.append(Point(verdict, problem, file or "", says or "", source or "", needs if source else "",
                     " ".join(str(p.get("fix") or "").split())[:400], f"{' '.join(str(p['sum']).split())[:120]} = {worth:.6g}" if worth is not None else ""))
  if lacks:
    some = f"The register of requirements has no row for {len(lacks)} that the documents state"
    out.insert(UNLISTED_AT, Point("unlisted", some, source=lacks[0][0], needs=lacks[0][1], lacks=tuple(lacks[:UNLISTED])))
  return out[:POINTS], gone + [f"over the limit: {x.problem[:80]}" for x in out[POINTS:]]


def line(point: Point, short: Any = lambda path: path) -> str:
  """A point for the working agent. `short` names a file."""
  where = "The task" if point.source == TASK else short(point.source)
  if point.lacks:
    return (point.problem + ": " + "; ".join(f'{"the task" if path == TASK else short(path)}: "{words[:200]}"' for path, words in point.lacks)
            + ". Add a row for each one that governs this work, and hold the design against it: a requirement that is not registered counts as not applied.")
  if point.verdict == "missing":
    text = f'Missing: {where} asks for "{point.needs[:300]}".'
  else:
    text = f'{short(point.file)} says "{point.says[:300]}".' + (f' {where} says "{point.needs[:300]}".' if point.needs else "")
  return (text + f" {'Not shown: ' if point.verdict == 'not shown' else ''}{point.problem}" + (f" ({point.worked})" if point.worked else "")
          + (f" Suggested: {point.fix}" if point.fix else ""))


# --- rules that a program counts ---------------------------------------------------


class NoValue(ValueError):
  """A cell or an expression that gives nothing to compare."""


_ARITHMETIC = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}
_CALLS = {"abs": abs, "min": min, "max": max, "round": round, "sqrt": math.sqrt}


def _near(a: float, b: float) -> bool:
  return math.isclose(a, b, rel_tol=0.006, abs_tol=1e-9)


def _tree(text: str) -> tuple[ast.expr, list[str]]:
  """(an expression ready to be worked out, the columns it names). SyntaxError or
  ValueError when it is none."""
  names: list[str] = []

  def column(m: re.Match[str]) -> str:
    names.append(m[1].strip())
    return f" c_{len(names) - 1} "

  if len(text) > 400:
    raise ValueError("too long")
  text = re.sub(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]", column, text)
  for sign, plain in (("\u2264", "<="), ("\u2265", ">="), ("\u2260", "!="), ("\u00d7", "*"), ("\u00f7", "/"), ("\u2212", "-"), ("^", "**")):
    text = text.replace(sign, plain)
  text = re.sub(r"\b(AND|OR|NOT)\b", lambda m: m[0].lower(), text)
  text = re.sub(r"(?<![<>=!])=(?!=)", "==", re.sub(r"(?<=\d),(?=\d{3}\b)|(?<=\d)\s*%|\$", "", text))
  tree = ast.parse(text.strip(), mode="eval").body
  if sum(1 for _ in ast.walk(tree)) > 120:
    raise ValueError("too long")
  return tree, names


def _work(node: ast.expr, cells: list[float | str]) -> Any:
  """The value of an expression over one row. NoValue where there is none."""
  if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
    return float(node.value)
  if isinstance(node, ast.Constant) and isinstance(node.value, str):
    return node.value.strip().lower()
  if isinstance(node, ast.Name) and re.fullmatch(r"c_\d+", node.id) and int(node.id[2:]) < len(cells):
    return cells[int(node.id[2:])]
  if isinstance(node, ast.BoolOp):
    # both sides are worked out: a row that lacks one of the values is not counted
    values = [_truth(_work(v, cells)) for v in node.values]
    return all(values) if isinstance(node.op, ast.And) else any(values)
  if isinstance(node, ast.UnaryOp):
    value = _work(node.operand, cells)
    return not _truth(value) if isinstance(node.op, ast.Not) else -_amount(value) if isinstance(node.op, ast.USub) else _amount(value)
  if isinstance(node, ast.BinOp):
    a, b = _amount(_work(node.left, cells)), _amount(_work(node.right, cells))
    try:
      if isinstance(node.op, ast.Pow) and abs(b) <= 10:
        return _amount(a ** b)
      return _amount(_ARITHMETIC[type(node.op)](a, b))
    except (ZeroDivisionError, OverflowError, KeyError) as exc:
      raise NoValue(str(exc)) from exc
  if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _CALLS and node.args and not node.keywords:
    values = [_amount(_work(v, cells)) for v in node.args]
    try:
      return float(_CALLS[node.func.id](*(values if node.func.id != "round" else [values[0], *map(int, values[1:2])])))
    except (TypeError, ValueError, OverflowError) as exc:
      raise NoValue(str(exc)) from exc
  if isinstance(node, ast.Compare):
    values = [_work(v, cells) for v in (node.left, *node.comparators)]
    return all(_compared(a, op, b) for a, op, b in zip(values, node.ops, values[1:]))
  raise ValueError(f"not allowed: {type(node).__name__}")


def _truth(value: Any) -> bool:
  if not isinstance(value, bool):
    raise ValueError("no condition")
  return value


def _amount(value: Any) -> float:
  if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
    raise NoValue("no number")
  return float(value)


def _compared(a: Any, op: ast.cmpop, b: Any) -> bool:
  if isinstance(op, (ast.Eq, ast.NotEq)):
    if isinstance(a, str) != isinstance(b, str):
      raise NoValue("a text and a number")
    same = a == b if isinstance(a, str) else math.isclose(a, b, rel_tol=0.01, abs_tol=1e-9)
    return same == isinstance(op, ast.Eq)
  a, b = _amount(a), _amount(b)
  slack = 0.0015 * max(abs(a), abs(b))  # the last digit of a rounded value
  if isinstance(op, (ast.LtE, ast.Lt)):
    return a <= b + slack if isinstance(op, ast.LtE) else a < b
  if isinstance(op, (ast.GtE, ast.Gt)):
    return a >= b - slack if isinstance(op, ast.GtE) else a > b
  raise ValueError("not allowed")


def work_out(text: str) -> float | None:
  """The value of an arithmetic expression with numbers only, or None."""
  try:
    tree, names = _tree(text)
    value = None if names or isinstance(tree, ast.Constant) else _work(tree, [])
    return value if isinstance(value, float) else None
  except (SyntaxError, ValueError, RecursionError, MemoryError):
    return None


@dataclass(frozen=True)
class Rule:
  """Something that each row of a table in a saved file has to keep."""
  words: str  # the words that state it, as they stand in the task, a document or a file
  file: str  # as the reader names it: the file with the table, or the archive it is in
  row: str
  only: str = ""


def rules(items: list[dict[str, Any]], docs: dict[str, str], files: dict[str, str]) -> tuple[list[Rule], list[str]]:
  """(the rules that can be counted, why the others cannot)."""
  out, gone = [], []
  for r in items[:20]:
    words, row, only = (" ".join(str(r.get(k) or "").split())[:300] for k in ("words", "row", "only"))
    file = str(r.get("file") or "").strip()[:300]
    try:
      tree, names = _tree(row)
      if only:
        _tree(only)
      why = ("no condition on a column" if not names or not isinstance(tree, (ast.Compare, ast.BoolOp, ast.UnaryOp))
             else "its words stand nowhere" if _found(words, "", docs) is None and _found(words, "", files) is None else "")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
      why = "cannot be read"
    if why:
      gone.append(f"{why}: {row[:80]}")
    elif Rule(words, file, row, only) not in out:
      out.append(Rule(words, file, row, only))
  return out[:RULES], gone


def counted(rule: Rule, found: dict[str, list[guards.Table]]) -> dict[str, tuple[int, list[str]]]:
  """`count` for each file that has the rule's columns: those the reader means, or
  else any other. `found` holds the tables of each saved file."""
  meant = [p for p in found if means(rule.file, p) or means(rule.file, p.split("::")[0])]
  for paths in (meant, [p for p in found if p not in meant]):
    out = {p: result for p in paths if (result := count(rule, found[p]))}
    if out:
      return out
  return {}


def _plain(name: str) -> str:
  return re.sub(r"[\W_]+", "", name.lower().replace("%", "pct"))


def _columns(names: list[str], head: list[str]) -> list[int] | None:
  """Where a table has these columns, or None."""
  plain, out = [_plain(h) for h in head], []
  for name in names:
    want = _plain(name)
    spots = [i for i, h in enumerate(head) if h.strip() == name] or [i for i, h in enumerate(plain) if h == want]
    if not spots and len(want) >= 3:
      spots = [i for i, h in enumerate(plain) if want in h]
      spots = spots if len(spots) == 1 else []
    if not spots:
      return None
    out.append(spots[0])
  return out


_NOT_AN_ITEM = re.compile(r"\W*(?:grand |sub-?)?(?:totals?|sum|average|mean|max(?:imum)?|min(?:imum)?|notes?|limits?|governing)\b", re.I)


def count(rule: Rule, found: list[guards.Table]) -> tuple[int, list[str]] | None:
  """(the number of rows a rule is for, those that break it with their values), or
  None when no table has its columns or no row a value for them."""
  try:
    (row, names), (only, more) = _tree(rule.row), _tree(rule.only) if rule.only else (None, [])
  except (SyntaxError, ValueError):
    return None
  of, broken = 0, []
  for table in found:
    spots, also = _columns(names, table.head), _columns(more, table.head)
    if spots is None or also is None:
      continue
    for cells in table.rows:
      first = [c.strip() for c in cells if c.strip()][:2]
      if not first or _NOT_AN_ITEM.match(first[0]):
        continue
      try:
        said = lambda places, cells=cells: [_cell(guards.nth(cells, i)) for i in places]
        if only is not None and not _truth(_work(only, said(also))):
          continue
        holds = _truth(_work(row, said(spots)))
      except NoValue:
        continue
      except (ValueError, RecursionError):
        return None
      of += 1
      if not holds:
        name = first[0] if guards.value(first[0]) is None or len(first) < 2 else " ".join(first)
        broken.append(f"{name[:40]} (" + ", ".join(f"{table.head[i].strip()[:30]} {guards.nth(cells, i).strip()[:20]}" for i in dict.fromkeys(spots)) + ")")
  return (of, broken) if of else None


def _cell(text: str) -> float | str:
  if not text.strip():
    raise NoValue("empty")
  number = guards.value(text)
  return text.strip().lower() if number is None else number


def told(rule: Rule, of: int, broken: list[str], name: str) -> str:
  """What the working agent is told of a rule that rows break."""
  text = (f'{name} breaks the rule "{rule.words[:200]}" in {len(broken)} of {of} rows: ' + "; ".join(broken[:ROWS_NAMED])
          + ("; ..." if len(broken) > ROWS_NAMED else "") + f". Counted by code as {rule.row}" + (f" where {rule.only}" if rule.only else "") + ".")
  return text + (" When every row breaks it, the rule may be read wrongly: then say so." if len(broken) == of > 2 else "")


def listed(items: Iterable[str], limit: int = 12) -> list[str]:
  """Short lines for a trace."""
  return [x[:160] for x in list(items)[:limit]]
