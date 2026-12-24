# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The agent's own check of its files. For a design with many items the agent writes
calc/check.py, which holds the saved files against each requirement it found. The
harness runs it whenever a saved file or the script has changed and gives back what
it prints, so that no version stays unchecked.

In here: the command, what its output says, and what to tell the model of it. What a
requirement means is the agent's to say: this counts only what its script counts. No
model call and no file in here.
"""

from __future__ import annotations

import re
import shlex
from dataclasses import dataclass

SCRIPT = "calc/check.py"
SHOWN = 1_800  # characters of its output that go to the model
ROUNDS, LOWER_FROM = 2, 0.30  # how often a lower total is asked for, and the share of the run that has to be left for it
TABLES = (".xlsx", ".xlsm", ".csv", ".tsv", ".json", ".zip", ".ifc", ".dxf", ".inp")  # files that may hold a design with many items

ASK = (f"[harness] A first version is saved, and nothing checks it yet. If the task has many items that each have to meet requirements, write"
       f" {SCRIPT} now: it opens the saved deliverables, holds every item against every requirement by the documents' own method, prints a line for"
       " each miss (item, requirement, value, limit) and ends with MISSES <number>, and TOTAL <value> where the task wants something as low as"
       " possible. It is run for you each time the files change.")
LOWER = (f"[harness] {SCRIPT} finds no miss in the saved files, and its total is {{total}}. About {{left}} are left. If the task wants this total as low"
         " as possible, go on: keep a copy of the files, take the items that cost most and still have room in the check that governs them, try the next"
         f" smaller or cheaper choice for each, and keep a change only where {SCRIPT} still prints MISSES 0. Save the deliverables again when the total"
         " is lower. Then, or when the task asks for no low total or nothing can be lowered, answer again with your complete summary.")

# "MISSES 3", "Total misses: 3", "3 misses"
_MISSES = re.compile(r"\W*(?:(?:total|number of)\s+)?misses\b\W{0,4}(\d[\d,]*)\b|\W*(\d[\d,]*)\s+misses\b", re.I)
_TOTAL = re.compile(r"\W*TOTAL\s*[:=]?\s*[$\u20ac\u00a3]?\s*(-?\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?)")  # not "Total checks: 240"
_NO_MISS = re.compile(r"\W*(?:totals?|misses|checked|ok|pass(?:ed)?)\b", re.I)  # a line that names no miss
_NAMED = re.compile(r"(?<![\w.-])check\.py\b")
# a command that makes the script or changes it, not one that sends its output elsewhere
_WRITES = re.compile(r"(?:>\s*[\"']?[^\s\"'|;&>]*?|(?:\btee\b|\bsed\s+-i|\bpatch\b|\bcp\b|\bmv\b|\*\*\* (?:Add|Update) File:|open\()[^\n|;&]{0,300}?)(?<![\w.-])check\.py\b")
_RUNS = re.compile(r"\bpython[\d.]*\s")


@dataclass
class Run:
  """What the script said of the files as they were then."""
  text: str
  misses: int | None = None
  total: float | None = None
  failed: str = ""  # why there is no count
  slow: bool = False  # it did not end
  there: bool = True  # False: no such script


def count(text: str) -> tuple[int | None, float | None]:
  """(misses, total) of the last lines that give them; None for what is not there."""
  misses = total = None
  for line in text.splitlines():
    if m := _MISSES.match(line):
      misses = int((m[1] or m[2]).replace(",", ""))
    elif m := _TOTAL.match(line):
      total = float(m[1].replace(",", ""))
  return misses, total


def command(root: str, seconds: int, since: str = "") -> str:
  """Runs the agent's calc/check.py in the folder that calc/ is in: of several under
  `root` the one nearest to it, not a copy kept somewhere below, and none that was
  there before the file `since`. Its output goes to a file, which a process that it
  leaves behind cannot hold up."""
  mark = shlex.quote(since) if since else "''"
  return (f"n=(); [ -e {mark} ] && n=(-newer {mark})\n"
          f"f=$(find {shlex.quote(root)} -xdev -maxdepth 6 -name '.?*' -prune -o -path '*/{SCRIPT}' -type f \"${{n[@]}}\" -printf '%d %T@ %p\\n' 2>/dev/null"
          " | sort -k1,1n -k2,2rn | head -n 1 | cut -d' ' -f3-)\n"
          "if [ -z \"$f\" ]; then echo FORGE_OWN none; exit 0; fi\n"
          "cd -- \"${f%/calc/check.py}/\" && echo \"FORGE_OWN $PWD\"\n"
          "o=$(mktemp) || exit 1\n"
          f"( ulimit -f 100000; exec timeout -k 5 {max(1, int(seconds))} python3 {SCRIPT} </dev/null >\"$o\" 2>&1 )\nr=$?\n"
          "tail -c 16000 \"$o\"; rm -f \"$o\"\n"
          "printf '\\nFORGE_RC %s\\n' \"$r\"")


def read(output: str, seconds: float) -> Run:
  """What came of the command."""
  head, end = re.search(r"(?m)^FORGE_OWN (.+)$", output), re.search(r"\nFORGE_RC (\d+)\s*$", output)
  if head and head[1] == "none":
    return Run("", there=False)
  if not head or not end:
    return Run("", failed=f"gave nothing back within {int(seconds)} seconds", slow=True)
  text = output[head.end():end.start()].strip()
  misses, total = count(text)
  code = int(end[1])
  failed = ("" if misses is not None else f"did not end within {int(seconds)} seconds" if code in (124, 137)
            else f"stopped with exit code {code} (run in {head[1]})" if code else "printed no line MISSES <number>")
  return Run(text, misses, total, failed, slow=code in (124, 137))


def shown(text: str, room: int = SHOWN) -> str:
  """The beginning and the end of its output: the first misses, and the count."""
  if len(text) <= room:
    return text
  head = text[:room * 2 // 3].rsplit("\n", 1)[0]
  tail = text[-(room // 3):].split("\n", 1)[-1]
  return f"{head}\n[... {len(text) - len(head) - len(tail)} characters are not shown here ...]\n{tail}"


def plain(number: float) -> str:
  return f"{number:,.2f}".rstrip("0").rstrip(".")


class OwnCheck:
  """What is known of the script and of what it said."""

  def __init__(self) -> None:
    self.there = False  # a command named the script
    self.version = 0  # how many calls wrote it
    self.due = False  # a saved file or the script has changed since it ran
    self.slow = False  # it did not end: it runs again once it is another script
    self.asked = False  # ASK went out
    self.last: Run | None = None
    self.least: Run | None = None  # the best result of the script as it is now
    self.rounds: list[float] = []  # the totals for which LOWER went out

  def changed(self) -> None:
    """A saved file was made or changed."""
    self.due = True

  def saw(self, said: str, output: str, tool: str = "bash") -> None:
    """Notes what a tool call of the agent did with the script. `said`: its command, or
    the path of the file that it wrote. When it ran the script itself, the model has seen the count."""
    named = [m.start() for m in _NAMED.finditer(said)]
    if not named:
      return
    self.there = True
    if tool != "bash" or _WRITES.search(said):
      self.due, self.least, self.slow = True, None, False  # another script counts something else
      self.version += 1
    misses, total = count(output) if tool == "bash" else (None, None)
    if misses is not None and not _RUNS.search(said[named[-1]:]):
      self.last, self.due = Run(output, misses, total), False
      self._keep()

  def _keep(self) -> bool:
    """Whether the last result is worse than the best one; keeps the better."""
    now, best = self.last, self.least
    if now is None or now.misses is None:
      return False
    if best is not None and (now.misses > best.misses or now.misses == best.misses == 0 and (now.total or 0) > (best.total or 0)):
      return True
    if best is None or (now.misses, now.total or 0) < (best.misses, best.total or 0):
      self.least = now
    return False

  def take(self, run: Run, changed: str = "") -> str:
    """Takes what the harness's own run of the script gave; returns the note for the
    model, or "" when there is nothing to say. `changed`: the saved files that the
    script itself changed."""
    note = self._take(run)
    if changed:
      note = note or f"[harness] {SCRIPT} was run on the saved files."
      note += f"\nIt also changed {changed} while it ran. A check only reads: take that out of the script."
    return note

  def _take(self, run: Run) -> str:
    before, self.due = self.last, False
    if not run.there:
      self.there, self.last = False, None
      return ""
    self.last, self.slow = run, run.slow
    if run.failed:
      if before is not None and before.failed == run.failed and before.text == run.text:
        return ""
      return (f"[harness] {SCRIPT} was run on the saved files and {run.failed}" + (f":\n{shown(run.text)}\n" if run.text else ". ")
              + "Put the script right: nothing else checks these files item by item." + (" It is run again once it has changed." if run.slow else ""))
    worse = self._keep()
    if before is not None and before.misses == run.misses and before.total == run.total and _bare(before.text) == _bare(run.text):
      return f"[harness] {SCRIPT} prints the same as before the last change: MISSES {run.misses}."
    note = f"[harness] {SCRIPT}, run on the files as they are saved now:\n{shown(run.text)}"
    if worse:
      best = self.least
      note += (f"\nThat is worse than an earlier version, which had {best.misses} misses" + (f" and a total of {plain(best.total)}" if best.total is not None else "")
               + ". See what the last change did.")
    return note

  def open(self) -> tuple[int, str] | None:
    """(how many misses the saved files have, the first of them), None when it is not known."""
    if self.due or self.last is None or self.last.misses is None:
      return None
    lines = [x.strip() for x in _bare(self.last.text).splitlines() if x.strip() and not _MISSES.match(x) and not _NO_MISS.match(x)]
    return self.last.misses, "; ".join(lines[:6])[:700]

  def lower(self, used: float, left: str) -> str:
    """The message that asks for a lower total once no item misses anything; "" when
    there is no reason, or no room, for it."""
    run = self.last
    if (self.due or run is None or run.misses != 0 or not run.total or used > 1 - LOWER_FROM or len(self.rounds) >= ROUNDS
        or self.rounds and run.total >= self.rounds[-1]):
      return ""
    self.rounds.append(run.total)
    return LOWER.format(total=plain(run.total), left=left)


def _bare(text: str) -> str:
  """An output without the line that the bash tool puts before it."""
  return re.sub(r"\Aexit code \d+[^\n]*\n", "", text).strip()
