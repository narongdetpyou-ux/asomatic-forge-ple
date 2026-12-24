#!/usr/bin/env python3
# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Changes text files as a patch says, all of it or nothing.

  apply_patch <<'PATCH'
  *** Begin Patch
  *** Update File: path/to/file.py
  @@ def total(rows):
   a line that stays
  -a line to take out
  +a line to put in
  *** Add File: notes.md
  +first line
  *** Delete File: old.csv
  *** End Patch
  PATCH

A line after "@@" is optional and names a line above the change. "*** Move to: path"
under "*** Update File" renames the file. The patch may also be the only argument.
"""

import difflib
import os
import re
import sys

MARK = re.compile(r"\*\*\* (Add File|Delete File|Update File|Move to): (.+?)\s*$")
PLAIN = {**dict.fromkeys(map(ord, "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"), "-"), **dict.fromkeys(map(ord, "\u2018\u2019\u201a\u201b"), "'"),
         **dict.fromkeys(map(ord, "\u201c\u201d\u201e\u201f"), '"'),
         **dict.fromkeys(map(ord, "\u00a0\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a\u202f\u205f\u3000"), " ")}


class Failed(Exception):
  pass


class Stopped(Exception):
  """The disk failed while the files were written; holds those that are changed."""


def parsed(text):
  """The patch as a list of [action, path, new path, blocks]; a block is (line above, old lines, new lines, at the end)."""
  lines = text.replace("\r\n", "\n").split("\n")
  begin = next((i for i, line in enumerate(lines) if line.strip() == "*** Begin Patch"), -1)
  end = next((i for i, line in enumerate(lines) if i > begin and line.rstrip() == "*** End Patch"), len(lines))
  steps = []
  for number, line in enumerate(lines[begin + 1:end], begin + 2):
    m = MARK.match(line if steps else line.strip())
    if m and m[1] == "Move to":
      if not steps or steps[-1][0] != "Update File":
        raise Failed(f"line {number}: '*** Move to' belongs under '*** Update File'")
      steps[-1][2] = m[2]
    elif m:
      steps.append([m[1], m[2], None, []])
    elif not steps:
      if line.strip():
        raise Failed(f"line {number}: a patch begins with '*** Update File: path', '*** Add File: path' or '*** Delete File: path', not with {line[:60]!r}")
    elif steps[-1][0] == "Add File":
      if not steps[-1][3]:
        steps[-1][3].append([None, [], [], False])
      if line.startswith("+"):
        steps[-1][3][0][2].append(line[1:])
      elif line.strip():
        raise Failed(f"line {number}: each line of a new file begins with '+', not {line[:60]!r}")
    elif steps[-1][0] == "Delete File":
      if line.strip():
        raise Failed(f"line {number}: nothing may follow '*** Delete File', but there is {line[:60]!r}")
    elif line.startswith("@@"):
      above = re.sub(r"^@@ ?(-\d+(,\d+)? \+\d+(,\d+)? @@ ?)?", "", line)
      steps[-1][3].append([above if above.strip(" @") else None, [], [], False])
    elif line.rstrip() == "*** End of File":
      if steps[-1][3]:
        steps[-1][3][-1][3] = True
    else:
      if not steps[-1][3]:
        steps[-1][3].append([None, [], [], False])
      block, sign, rest = steps[-1][3][-1], line[:1], line[1:]
      if sign not in ("", " ", "+", "-"):
        rest = line  # a line that stays, written without its blank in front
      if sign != "+":
        block[1].append(rest)
      if sign != "-":
        block[2].append(rest)
  if not steps:
    raise Failed("the patch is empty")
  return steps


def place(lines, wanted, start, at_end):
  """Where the wanted lines stand from `start` on: letter by letter, else with other spaces or signs at first sight alike."""
  spots = range(start, len(lines) - len(wanted) + 1)
  if at_end:
    spots = [*reversed(spots)]
  for same in (lambda s: s, str.rstrip, str.strip, lambda s: s.translate(PLAIN).strip()):
    want = [same(line) for line in wanted]
    for i in spots:
      if [same(line) for line in lines[i:i + len(want)]] == want:
        return i
  return None


def nearest(lines, wanted):
  """The part of the file that looks most like the wanted lines, for the message."""
  first = next((line for line in wanted if len(line.strip()) > 3), "")
  close = difflib.get_close_matches(first, lines, 1, 0.5) if len(lines) < 20_000 else []
  if not close:
    return ""
  at = lines.index(close[0])
  return f"\nThe file has at line {at + 1}:\n" + "\n".join(lines[at:at + min(len(wanted) + 1, 12)])


def updated(path, text, blocks):
  """The file's text with the blocks applied."""
  ends = "\r\n" if text.count("\r\n") * 2 > text.count("\n") else "\n"
  lines = text.replace("\r\n", "\n").split("\n") if ends == "\r\n" else text.split("\n")
  last = lines.pop() if lines[-1] == "" else None
  out, at = [], 0  # what is finished; the first line that is not
  for above, old, new, at_end in blocks:
    start = at
    if above is not None:
      found = place(lines, [above], at, False)
      if found is None:
        raise Failed(f"{path}: the line {above[:100]!r} is not there" + (" below the change before it" if at else "") + nearest(lines, [above]))
      start = found + 1
    if not old:  # nothing to look for: below the named line, else at the end of the file
      found = start if above is not None else len(lines)
    else:
      found = place(lines, old, start, at_end)
      while found is None and old[-1:] == new[-1:] == [""]:  # blank lines between two parts of the patch
        old, new = old[:-1], new[:-1]
        found = place(lines, old, start, at_end) if old else len(lines)
      if found is None:
        raise Failed(f"{path}: these lines are not in the file" + (" below the change before them" if at else "") + ":\n"
                     + "\n".join(old[:12]) + nearest(lines, old))
    # lines that stay are taken from the file, so that its own spaces and signs stay too
    kept, i = [], found
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, False).get_opcodes():
      kept += lines[found + i1:found + i2] if tag == "equal" else new[j1:j2]
    out += lines[at:found] + kept
    at = found + len(old)
  out += lines[at:]
  return ends.join(out) + (ends if out and (last is not None or not text) else "")


def applied(text):
  """Applies a patch; returns the lines to print."""
  now, renamed, said = {}, {}, []  # path -> its new content, None once it is deleted

  def content(path):
    if path not in now:
      try:
        with open(path, encoding="utf-8", newline="") as f:
          return f.read()
      except FileNotFoundError:
        raise Failed(f"{path}: there is no such file") from None
      except UnicodeDecodeError:
        raise Failed(f"{path}: not a text file; change it with a program, for example in Python") from None
    if now[path] is None:
      raise Failed(f"{path}: this patch has deleted it")
    return now[path]

  for action, path, to, blocks in parsed(text):
    if action == "Add File":
      now[path] = "".join(line + "\n" for line in (blocks[0][2] if blocks else []))
      said.append("A " + path)
    elif action == "Delete File":
      if path in now and now[path] is None or path not in now and not os.path.isfile(path):
        raise Failed(f"{path}: there is no such file")
      now[path] = None
      said.append("D " + path)
    else:
      if not blocks and not to:
        raise Failed(f"{path}: the patch says nothing to change")
      now[to or path] = updated(path, content(path), blocks)
      if to and to != path:
        now[path], renamed[to] = None, path
      said.append("M " + (f"{path} -> {to}" if to else path))
  done = []
  try:
    for path, content_ in now.items():
      if content_ is not None:
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
          done.append(path)
          f.write(content_)
        if path in renamed:
          os.chmod(path, os.stat(renamed[path]).st_mode & 0o7777)
    for path, content_ in now.items():
      if content_ is None and os.path.lexists(path):
        os.remove(path)
        done.append(path)
  except OSError as exc:
    if done:
      raise Stopped(f"{exc}\nSo only a part of the patch was applied. Changed already: {', '.join(done)}") from None
    raise
  return said


def main(args):
  if len(args) > 1 or args[:1] in (["-h"], ["--help"]):
    print(__doc__.strip())
    return 0 if args[0] in ("-h", "--help") else 2
  if args and os.path.isfile(args[0]):
    with open(args[0], encoding="utf-8") as f:
      text = f.read()
  else:
    text = args[0] if args else sys.stdin.buffer.read().decode("utf-8", "replace")
  try:
    said = applied(text)
  except Stopped as exc:
    print(exc)
    return 1
  except (Failed, OSError) as exc:
    print(f"The patch was not applied, no file was changed.\n{exc}")
    return 1
  print("Done:\n" + "\n".join(said))
  if any(line[0] in "AM" and line.endswith((".py", ".sh")) for line in said):
    print("Changed is not run: run the script again to renew the files that it writes.")
  return 0


if __name__ == "__main__":
  sys.exit(main(sys.argv[1:]))
