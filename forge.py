# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Ledger, deterministic checker, command recorder and finish rescue.

Nothing here calls a model. The harness owns the ledger; the model updates it
through the `ledger_update` tool. The harness also records by itself which
commands made each deliverable (`wrap`, `Ledger.observe`) and keeps in memory
the latest version of each deliverable that opens (`remember`). When time runs
out, `rescue` repairs deliverables that are missing or do not open, from cheap
to dear, and never replaces a deliverable that opens.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import posixpath
import re
import secrets
import shlex
import tarfile
import time
import zipfile
import zlib
from dataclasses import dataclass, field
from typing import Any, Callable

import taskbridge

# Absolute paths with a file extension in the task instruction, e.g.
# /app/output/report.pdf or /filesystem/out/calcs.xlsx
PATH_RE = re.compile(r"(?<![\w.])(/(?:[\w.\-]+/)*[\w.\-]+\.[A-Za-z0-9]{1,6})\b")
# words near a path that mark it as something to produce, not to read
OUTPUT_HINT = re.compile(
    r"\b(save|write|produce|create|deliver|submit|output|export|generate|"
    r"prepare|upload|place|put|update|revise)\w*\b",
    re.I,
)
INPUT_HINT = re.compile(
    r"\b(read|open|use|using|given|provided|attached|from|see|review|load|"
    r"based on|refer)\w*\b",
    re.I,
)
# Template leftovers only. Words such as TBD or "placeholder" also occur in real
# engineering text and in Office layout names, so they are not flagged.
PLACEHOLDER_RE = re.compile(
    r"\b(TODO|lorem ipsum|insert (?:value|text) here)\b|\[(?:insert|fill in)[^\]]*\]|"
    r"\{\{[^}]*\}\}|<<[^>]*>>",
    re.I,
)
# document text inside Office files: content parts only, tags stripped
CONTENT_PARTS = re.compile(
    r"^(word/document\.xml|xl/sharedStrings\.xml|xl/worksheets/sheet\d+\.xml|"
    r"ppt/slides/slide\d+\.xml)$|\.(txt|md|csv|json)$"
)
TAG_RE = re.compile(r"<[^>]+>")
TEXT_TYPES = (".md", ".txt", ".csv", ".json", ".py", ".html", ".htm", ".tex",
              ".yaml", ".yml", ".xml", ".ifc", ".dxf", ".svg", ".m", ".sh")
XML_ILLEGAL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
NUMBER = re.compile(r"^-?\d+(\.\d+)?([eE][-+]?\d+)?$")
NOT_FOUND = re.compile(r"no such file|not found|does not exist|ENOENT", re.I)
MAX_CHECK_BYTES = 10 * 1024 * 1024
ZIP_TYPES = (".zip", ".docx", ".xlsx", ".pptx")
TAR_TYPES = (".tar.gz", ".tgz")
ARCHIVES = (".zip",) + TAR_TYPES
# A deliverable with one of these problems is broken: missing, or it does not
# open. Only a broken deliverable is ever restored, rebuilt or written.
REBUILD = ("missing", "empty", "not a valid zip/Office file", "zip member corrupt",
           "zip has no entries", "not a valid tar.gz", "tar has no entries",
           "not a valid PDF", "invalid JSON", "not a valid DXF", "not a valid STEP file")


def scope_paths(instruction: str) -> list[str]:
  """Returns paths the instruction appears to ask the agent to produce."""
  found: list[str] = []
  for match in PATH_RE.finditer(instruction):
    path = match.group(1)
    before = instruction[max(0, match.start() - 100) : match.start()]
    # the verb nearest before the path decides: "read X" is an input,
    # "write ... X" an output
    outs = [m.end() for m in OUTPUT_HINT.finditer(before)]
    ins = [m.end() for m in INPUT_HINT.finditer(before)]
    if outs and (not ins or max(outs) > max(ins)) and path not in found:
      found.append(path)
  return found


# "Save it as X.docx": a file name with no folder after a verb of producing
_EXT = r"(?:docx|xlsx|xlsm|pdf|md|txt|csv|json|zip|dxf|pptx|xml|html|yaml|yml|ipynb|png|svg)"
_NAME = (r"(?:[`'\"\u201c\u2018]([^`'\"\u201d\u2019\n/\\]{1,120}?\." + _EXT + r")[`'\"\u201d\u2019]"
         r"|([A-Za-z0-9_][\w.\-]{0,120}?\." + _EXT + r")\b)")
BARE_RE = re.compile(
    r"\b(?:save|name|call|title|deliver|submit|export|write|produce|issue|output)\w*\b[^.\n]{0,40}?"
    r"\b(?:as|named|called|to|into)\s+" + _NAME + r"|\b(?:call|name|title)\s+it\s+" + _NAME,
    re.I,
)
# a folder right after the name: "as X.docx in /srv/out" or "in the output folder"
FOLDER_RE = re.compile(
    r"\s*,?\s*(?:in|into|under|inside|to)\s+(?:(/[\w.\-/]+)|(?:the\s+|your\s+)?([A-Za-z0-9_\-]+)\s+"
    r"(?:folder|directory)\b)", re.I)
SAME_FOLDER = ("same", "current", "working", "project", "root", "main", "task", "this", "work")


def bare_paths(instruction: str, workdir: str) -> list[str]:
  """File names the task asks to save under with no folder: in the folder
  named right after the name, else the working folder. The caller drops any
  that exist at the start (inputs)."""
  found: list[str] = []
  text, base0 = instruction or "", workdir.rstrip("/")
  for match in BARE_RE.finditer(text):
    name = next(g for g in match.groups() if g).strip()
    folder, base = FOLDER_RE.match(text, match.end()), base0
    if folder and folder.group(1):
      base = folder.group(1).rstrip(".,;:").rstrip("/") or "/"
    elif folder and folder.group(2).lower() not in SAME_FOLDER:
      base = base0 + "/" + folder.group(2)
    path = base + "/" + name
    if workdir and path not in found:
      found.append(path)
  return found


@dataclass
class Deliverable:
  path: str
  what: str = ""
  draft: str = ""  # latest text content for the rescue, from the ledger
  build: str = ""  # the model's own command that (re)builds this file, any format
  source: str = "model"  # "scope" when found by regex
  cmds: list[str] = field(default_factory=list)  # commands that made or changed it
  good_upto: int = 0  # cmds[:good_upto] made the last version that opened
  sig: str | None = None  # last stat "inode|size|mtime"; "" absent; None unknown
  state: str = "unknown"  # unknown, missing, broken or ok
  seen: float | None = None  # seconds into the run when a version that opens existed
  by: str = ""  # who made that first version: model, harness or start
  model_t: float | None = None  # when the model itself first changed it
  good: bytes | None = None  # the latest version that opened, kept in memory
  harness_made: bool = False  # the harness packed or generated the current file
  first: str = ""  # the digest of a version taken from the text of an answer that was asked for it


@dataclass
class Ledger:
  """The harness-owned record of the task. Survives context compaction."""

  deliverables: dict[str, Deliverable] = field(default_factory=dict)
  requirements: list[str] = field(default_factory=list)
  review: str = ""  # the reviewer's findings being fixed; kept through compaction
  facts: list[str] = field(default_factory=list)
  read: dict[str, str] = field(default_factory=dict)  # path -> digest note
  input_hashes: set[str] = field(default_factory=set)
  phase: str = "scope"
  workdir: str = "/"
  notes: list[str] = field(default_factory=list)  # the model's longer texts, last 3
  stat_ok: bool = False  # stat works in the container, so commands are wrapped
  wrapped: bool = False  # a wrapped command ran: marked processes may be left
  kept_bytes: int = 0
  t0: float = 0.0  # time.monotonic() at the start of the run

  def norm(self, path: str) -> str:
    path = str(path).strip()
    return posixpath.normpath(path if path.startswith("/") else posixpath.join(self.workdir, path))

  def add_deliverable(self, path: str, what: str = "", source: str = "model"):
    path = self.norm(path)
    if path not in self.deliverables:
      self.deliverables[path] = Deliverable(path, what, source=source)
    elif what:
      self.deliverables[path].what = what

  def update(self, args: dict[str, Any]) -> str:
    """Applies a `ledger_update` tool call and returns a short receipt."""
    done = []
    for item in args.get("deliverables") or []:
      if isinstance(item, dict) and item.get("path"):
        self.add_deliverable(str(item["path"]), str(item.get("what", "")))
        if item.get("build"):
          self.deliverables[self.norm(item["path"])].build = str(item["build"])[:500]
        done.append(f"deliverable {item['path']}")
      elif isinstance(item, str):
        self.add_deliverable(item)
        done.append(f"deliverable {item}")
    for key in ("requirements", "facts"):
      for text in args.get(key) or []:
        text = str(text).strip()[:500]
        if text and text not in getattr(self, key):
          getattr(self, key).append(text)
          done.append(key[:-1])
    for item in args.get("read") or []:
      if isinstance(item, dict) and item.get("path"):
        self.read[str(item["path"])] = str(item.get("digest", ""))[:600]
        done.append(f"read {item['path']}")
    for item in args.get("drafts") or []:
      if isinstance(item, dict) and item.get("path"):
        path = self.norm(item["path"])
        self.add_deliverable(path)
        self.deliverables[path].draft = str(item.get("text", ""))[:200_000]
        done.append(f"draft {path}")
    return "ledger updated: " + (", ".join(done) or "nothing")

  def note_text(self, text: str) -> None:
    """Keeps the model's last three longer visible texts for drafts at the end."""
    text = (text or "").strip()
    if len(text) >= 400 and text not in self.notes:
      self.notes = (self.notes + [text[:20_000]])[-3:]

  def observe(self, paths: list[str], pre: dict[str, str] | None,
              post: dict[str, str], command: str | None) -> tuple[list[str], list[str]]:
    """Updates stat signatures after one command.

    `pre` and `post` map each existing path to its signature, from stat run in
    the same exec just before and just after the command; `pre` is None when
    unknown. A change between the previous stat and `pre` happened between
    commands (a background process) and is never the command's. Returns (paths
    the command made or changed, paths changed in the background).
    """
    by_cmd: list[str] = []
    background: list[str] = []
    for path in paths:
      d = self.deliverables.get(path)
      if d is None:
        continue
      after = post.get(path, "")
      if pre is not None:
        start = pre.get(path, "")
        if d.sig is not None and start != d.sig:
          background.append(path)
          if not start:
            d.cmds, d.good_upto = [], 0
        if after != start:
          if not start or not after:  # made anew or deleted: a new history
            d.cmds, d.good_upto = [], 0
          if after and command is not None:
            d.cmds.append(command)
            if len(d.cmds) > MAX_CMDS:
              drop = len(d.cmds) - MAX_CMDS
              d.cmds, d.good_upto = d.cmds[drop:], max(0, d.good_upto - drop)
            by_cmd.append(path)
      elif d.sig is not None and after != d.sig:
        background.append(path)  # changed, by whom is not known
        if not after:
          d.cmds, d.good_upto = [], 0
      d.sig = after
      if not after:
        d.state = "missing"
    return by_cmd, background

  def render(self, limit: int = 6000) -> str:
    """Returns the ledger as text to re-inject after compaction."""
    lines = [f"LEDGER (phase: {self.phase})", "Deliverables:"]
    for d in self.deliverables.values():
      lines.append(f"- {d.path}: {d.what}" + (" [draft saved]" if d.draft else ""))
    if self.review:
      lines += ["Reviewer findings being fixed:", self.review]
    if self.requirements:
      lines.append("Requirements:")
      lines += [f"- {r}" for r in self.requirements]
    if self.facts:
      lines.append("Facts and assumptions:")
      lines += [f"- {f}" for f in self.facts]
    if self.read:
      lines.append("Inputs already read (do not re-read):")
      lines += [f"- {p}: {n}" for p, n in self.read.items()]
    text = "\n".join(lines)
    return text if len(text) <= limit else text[: limit - 40] + "\n[ledger clipped]"


DXF_END = "the DXF does not end with the pair 0, EOF"  # some programs open it all the same


def dxf_fault(data: bytes) -> str:
  """Where a text DXF stops being one, or "": it is made of pairs of lines, a
  number that says what follows and the value. One line too many, as a hand-made
  file easily has, and no program opens it. What stands behind the end is ignored."""
  if data.startswith(b"AutoCAD Binary DXF"):
    return ""
  lines = data.removeprefix(b"\xef\xbb\xbf").rstrip().splitlines()
  for n in range(0, len(lines), 2):
    if not re.fullmatch(rb"\s*-?\d{1,4}\s*", lines[n]):
      return f"line {n + 1} holds {lines[n][:40].decode('utf-8', 'replace').strip()!r} where a DXF group code belongs"
    if int(lines[n]) == 0 and lines[n + 1 : n + 2] and lines[n + 1].strip() == b"EOF":
      return ""
  return DXF_END


STEP_TYPES = (".ifc", ".stp", ".step")
_STEP_ASIDE = re.compile(rb"'[^']*'|/\*.*?\*/", re.S)  # a string (one with '' in it counts as two), a comment
_STEP_BLANK = {kind: bytes(c if c == 10 else ord(b) for c in range(256)) for kind, b in ((b"'", "_"), (b"/", " "))}  # keeps the lines
_STEP_INSTANCE = re.compile(rb"\s*#(\d+)\s*=\s*!?\w*\s*\(")


def step_faults(data: bytes) -> list[str]:
  """What breaks the form of a STEP file, such as a building model (IFC): it is a
  list of instances, #1=NAME(...);, between two marks. A program that reads one
  leaves out what it cannot follow, often without a word."""
  text = data.removeprefix(b"\xef\xbb\xbf")
  bare = _STEP_ASIDE.sub(lambda m: m[0].translate(_STEP_BLANK[m[0][:1]]), text)
  begin = re.search(rb"\bDATA\s*(?:\([^;]*\)\s*)?;", bare)
  if re.match(rb"\s*ISO-10303-21\s*;", bare) and b"'" in bare:  # what follows it is misread
    odd = [n for n, row in enumerate(text.splitlines(), 1) if row.count(b"'") % 2]
    return [f"in line {odd[0] if odd else 1} a quote is not closed"]
  if not re.match(rb"\s*ISO-10303-21\s*;", bare) or not begin:
    return ["not a valid STEP file", "it does not begin with ISO-10303-21; and a header, and then DATA;"]
  kinds: dict[str, list[tuple[int, str]]] = {}
  told = lambda kind, at, what="": kinds.setdefault(kind, []).append((at, what))
  outside = re.search(rb"\bREFERENCE\s*;(.*?)\bENDSEC\s*;", bare[: begin.start()], re.S)  # instances that are in other files
  end = re.search(rb"\bEND-ISO-10303-21\s*;", bare)
  at, known, used = begin.end(), set(re.findall(rb"#(\d+)\s*=", outside[1]) if outside else ()), []
  for piece in bare[at : end.start() if end else None].split(b";"):
    began, at = at + len(piece) - len(piece.lstrip()), at + len(piece) + 1
    if not (said := piece.strip()) or re.fullmatch(rb"ENDSEC|DATA\s*(?:\(.*\))?", said, re.S):
      continue
    if not (head := _STEP_INSTANCE.match(piece)):
      told("no instance of the form #1=NAME(...);", began)
      continue
    if head[1] in known:
      told("a number that another instance has already", began, f" (#{head[1].decode()})")
    known.add(head[1])
    used.append((began, set(re.findall(rb"#(\d+)", piece[head.end():]))))
    if re.search(rb"\)\s*#\d+\s*=", piece):
      told("no ; between two instances", began)
    elif more := piece.count(b"(") - piece.count(b")"):
      told("brackets that do not pair", began, f" ({abs(more)} too many {'opened' if more > 0 else 'closed'})")
    elif not said.endswith(b")"):
      told("something between the last bracket and the ;", began)
  for began, names in used:
    if lost := names - known:
      told("a reference to an instance that is not there", began, f" (#{min(lost).decode()})")
  line = lambda at: text.count(b"\n", 0, at) + 1
  faults = [f"{kind}: " + ", ".join(f"line {line(at)}{what}" for at, what in places[:3])
            + (f" and {len(places) - 3} more" if len(places) > 3 else "") for kind, places in kinds.items()]
  if not end:
    faults.append("the file does not end with END-ISO-10303-21;, so it is cut off or not finished")
  elif (more := bare[end.end() :].lstrip()) and not more.startswith(b"SIGNATURE"):
    faults.append(f"something follows END-ISO-10303-21; in line {line(len(bare) - len(more))}")
  return faults


def file_problems(path: str, data: bytes | None, inputs: set[str]) -> list[str]:
  """Returns problems with one deliverable's bytes; empty when it looks real."""
  if data is None:
    return ["missing"]
  if not data.strip():
    return ["empty"]
  problems = []
  if hashlib.sha256(data).hexdigest() in inputs:
    problems.append("identical to an input file")
  low = path.lower()
  if low.endswith(ZIP_TYPES):
    try:
      with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        if not names:
          problems.append("zip has no entries")
        try:
          if z.testzip() is not None:
            return problems + ["zip member corrupt"]
        except (zlib.error, EOFError):
          return problems + ["zip member corrupt"]
        except (NotImplementedError, RuntimeError):
          pass  # a compression method or encryption zipfile cannot check
        text = TAG_RE.sub(" ", b" ".join(
            z.read(n)[:500_000] for n in names if CONTENT_PARTS.search(n)
        ).decode("utf-8", "ignore"))
    except (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError):
      return problems + ["not a valid zip/Office file"]
    except (NotImplementedError, RuntimeError):
      text = ""
  elif low.endswith(TAR_TYPES):
    try:
      with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        if not t.getmembers():
          problems.append("tar has no entries")
    except (tarfile.TarError, zlib.error, EOFError, OSError):
      return problems + ["not a valid tar.gz"]
    text = ""
  elif low.endswith(".pdf"):
    if not data.startswith(b"%PDF"):
      problems.append("not a valid PDF")
    text = ""
  elif low.endswith(".dxf"):
    text = data[:MAX_CHECK_BYTES].decode("utf-8", "ignore")
    if fault := dxf_fault(data):
      problems += [fault] if fault == DXF_END else ["not a valid DXF", fault]
  elif low.endswith(STEP_TYPES):
    text = data[:MAX_CHECK_BYTES].decode("utf-8", "ignore")
    problems += step_faults(data)
  elif low.endswith(".json"):
    text = data.decode("utf-8", "ignore")
    try:
      json.loads(text)
    except ValueError:
      problems.append("invalid JSON")
  else:
    text = data[:MAX_CHECK_BYTES].decode("utf-8", "ignore")
  hits = PLACEHOLDER_RE.findall(text)
  if hits:
    problems.append(f"placeholder text ({len(hits)}x)")
  return problems


def broken(problems: list[str]) -> bool:
  """Whether the problems mean the file is missing or does not open."""
  return any(p in REBUILD for p in problems)


def thin(path: str, data: bytes) -> bool:
  """An empty shell that opens: under 200 characters of text in a docx or pptx,
  no cell value in an xlsx, a PDF under 1500 bytes. For traces and the P1
  measure only: it never decides a write."""
  low = path.lower()
  try:
    if low.endswith((".docx", ".pptx")):
      with zipfile.ZipFile(io.BytesIO(data)) as z:
        body = b" ".join(z.read(n) for n in z.namelist() if CONTENT_PARTS.search(n))
      return len(" ".join(TAG_RE.sub(" ", body.decode("utf-8", "ignore")).split())) < 200
    if low.endswith(".xlsx"):
      with zipfile.ZipFile(io.BytesIO(data)) as z:
        body = b" ".join(z.read(n) for n in z.namelist()
                         if n.startswith("xl/worksheets/") or n == "xl/sharedStrings.xml")
      return not re.search(rb"<v>[^<]+</v>|<t[^>]*>[^<]+</t>", body)
    if low.endswith(".pdf"):
      return len(data) < 1500
  except (zipfile.BadZipFile, zlib.error, EOFError, OSError, ValueError, RuntimeError,
          NotImplementedError):
    return False
  return False


def quality(path: str, data: bytes | None, problems: list[str]) -> str:
  """broken, thin or ok, for traces."""
  if broken(problems):
    return "broken"
  return "thin" if data is not None and thin(path, data) else "ok"


def no_trace(event: str, **fields: Any) -> None:
  del event, fields


def stop_if_cancelled(session: Any, exc: BaseException | None = None) -> None:
  """Re-raises a cancel; after any other error, stops if the kit cancelled the task.

  After `cancel` the kit refuses every task request with an error, so after a
  TaskError nothing may go on once the session is cancelled.
  """
  if exc is not None and type(exc).__name__ == "Cancelled":
    raise exc
  flag = getattr(session, "cancelled", None)
  if flag is not None and flag.is_set():
    raise taskbridge.Cancelled() from exc


async def run(session: Any, command: str, timeout: float) -> dict[str, Any] | None:
  """`session.exec`, or None when the request fails. A cancel propagates."""
  stop_if_cancelled(session)
  try:
    return await session.exec(command, max(1, int(timeout)))
  except Exception as exc:  # pylint: disable=broad-except
    stop_if_cancelled(session, exc)
    return None


async def exists(session: Any, path: str) -> bool | None:
  """True or False from `test -e` in the container; None if that fails."""
  result = await run(session, f"test -e {shlex.quote(path)}", 20)
  code = (result or {}).get("exit_code")
  return True if code == 0 else False if code == 1 else None


async def look(session: Any, path: str, inputs: set[str]) -> tuple[str, bytes | None, list[str]]:
  """Reads one deliverable: (state, bytes, problems).

  The state is ok, broken, missing, or unknown when the read failed for
  another reason; an unknown file is never treated as broken. A file over the
  10 MB a read returns is present and not checked (state ok, bytes None).
  """
  stop_if_cancelled(session)
  try:
    data = await session.read_file(path)
  except Exception as exc:  # pylint: disable=broad-except
    stop_if_cancelled(session, exc)
    text = str(exc)
    if "10 MB" in text:
      return "ok", None, []
    there = await exists(session, path)
    if there is False or (there is None and NOT_FOUND.search(text)):
      return "missing", None, ["missing"]
    return "unknown", None, [f"unreadable ({text[:80]})"]
  problems = file_problems(path, data, inputs)
  return ("broken" if broken(problems) else "ok"), data, problems


async def check_one(session: Any, path: str, inputs: set[str]) -> list[str]:
  """Checks one deliverable. "missing" only when the file surely is not there."""
  return (await look(session, path, inputs))[2]


async def check(session: Any, ledger: Ledger) -> dict[str, list[str]]:
  """Reads every registered deliverable through the session and checks it."""
  return {p: await check_one(session, p, ledger.input_hashes) for p in ledger.deliverables}


def docx_from_text(text: str) -> bytes:
  """A minimal valid .docx holding `text`, one paragraph per line."""
  from xml.sax.saxutils import escape  # pylint: disable=g-import-not-at-top
  paras = "".join(
      f'<w:p><w:r><w:t xml:space="preserve">{escape(line)}</w:t></w:r></w:p>'
      for line in XML_ILLEGAL.sub("", text).splitlines() or [""]
  )
  ns = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
  parts = {
      "[Content_Types].xml": (
          '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/'
          'vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>'),
      "_rels/.rels": (
          '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
          '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
          'relationships/officeDocument" Target="word/document.xml"/></Relationships>'),
      "word/document.xml": (
          f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          f'<w:document {ns}><w:body>{paras}</w:body></w:document>'),
  }
  buf = io.BytesIO()
  with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    for name, body in parts.items():
      z.writestr(name, body)
  return buf.getvalue()


def xlsx_from_text(text: str) -> bytes:
  """A minimal valid .xlsx: one row per line, cells split on tab, | or comma."""
  from xml.sax.saxutils import escape  # pylint: disable=g-import-not-at-top
  def col(n):
    name = ""
    while n:
      n, r = divmod(n - 1, 26)
      name = chr(65 + r) + name
    return name
  rows = []
  for i, line in enumerate(XML_ILLEGAL.sub("", text).splitlines(), 1):
    sep = "\t" if "\t" in line else "|" if "|" in line else ","
    if sep == "|":  # markdown table row: | a | b |
      line = line.strip().removeprefix("|").removesuffix("|")
    cells = []
    for j, raw in enumerate(c.strip() for c in line.split(sep)):
      ref = f"{col(j + 1)}{i}"
      if not raw:
        continue  # an empty cell keeps its column
      if NUMBER.match(raw):
        cells.append(f'<c r="{ref}"><v>{raw}</v></c>')
      else:
        cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{escape(raw)}</t></is></c>')
    rows.append(f'<row r="{i}">{"".join(cells)}</row>')
  main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
  rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
  parts = {
      "[Content_Types].xml": (
          '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/'
          'vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/'
          'vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>'),
      "_rels/.rels": (
          '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
          f'<Relationship Id="rId1" Type="{rel}/officeDocument" Target="xl/workbook.xml"/>'
          '</Relationships>'),
      "xl/workbook.xml": (
          f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{main}" '
          f'xmlns:r="{rel}"><sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'),
      "xl/_rels/workbook.xml.rels": (
          '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
          f'<Relationship Id="rId1" Type="{rel}/worksheet" Target="worksheets/sheet1.xml"/>'
          '</Relationships>'),
      "xl/worksheets/sheet1.xml": (
          f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{main}">'
          f'<sheetData>{"".join(rows)}</sheetData></worksheet>'),
  }
  buf = io.BytesIO()
  with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
    for name, body in parts.items():
      z.writestr(name, body)
  return buf.getvalue()


def pdf_from_text(text: str) -> bytes:
  """A minimal valid text PDF (A4, Helvetica 10 pt, 60 lines a page)."""
  lines = []
  for line in text.splitlines() or [""]:
    line = XML_ILLEGAL.sub("", line).encode("latin-1", "replace").decode("latin-1")
    lines += [line[i:i + 95] for i in range(0, max(len(line), 1), 95)]
  pages = [lines[i:i + 60] for i in range(0, len(lines), 60)] or [[""]]
  objs = ["<< /Type /Catalog /Pages 2 0 R >>", None,
          "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
  kids = []
  for page in pages:
    body = "BT /F1 10 Tf 12 TL 50 800 Td " + " ".join(
        "(" + l.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ") '"
        for l in page) + " ET"
    objs.append(f"<< /Length {len(body)} >>\nstream\n{body}\nendstream")
    objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 3 0 R >> >> /Contents {len(objs)} 0 R >>")
    kids.append(f"{len(objs)} 0 R")
  objs[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"
  out, offsets = b"%PDF-1.4\n", []
  for n, obj in enumerate(objs, 1):
    offsets.append(len(out))
    out += f"{n} 0 obj\n{obj}\nendobj\n".encode("latin-1")
  xref = len(out)
  out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
  out += "".join(f"{o:010d} 00000 n \n" for o in offsets).encode()
  out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
  return out


GENERATORS = {".docx": docx_from_text, ".xlsx": xlsx_from_text, ".pdf": pdf_from_text}


def draft_bytes(path: str, draft: str) -> bytes | None:
  """The bytes to write for a draft, or None when no generator fits the format.

  Text formats get the text; docx, xlsx and pdf get a minimal valid file of that
  format. Any other format (zip, pptx, dwg, ...) is left to the model's own
  commands and scripts, and is reported as incomplete if those fail too.
  """
  low, draft = path.lower(), draft.encode("utf-8", "replace").decode()  # half a surrogate pair cannot be written
  if low.endswith(TEXT_TYPES):
    return draft.encode()
  for ext, make in GENERATORS.items():
    if low.endswith(ext):
      return make(draft)
  return None


def render_check(report: dict[str, list[str]]) -> str:
  if not report:
    return "CHECK: no deliverables registered. Register them with ledger_update."
  lines = ["CHECK:"]
  for path, problems in report.items():
    lines.append(f"- {path}: " + ("OK" if not problems else "; ".join(problems)))
  return "\n".join(lines)


UNREVISED = "it is still the first version, written before the work was done"


def unrevised(d: Deliverable) -> bool:
  """Whether a file is as an answer gave it that had to hold the files before the work was done."""
  return bool(d.first and d.good is not None and hashlib.sha256(d.good).hexdigest() == d.first)


def final_message(ledger: Ledger, report: dict[str, list[str]], note: str = "") -> str:
  """Builds the final answer from the ledger and checker, without a model."""
  lines = ["Deliverables:"]
  for path, d in ledger.deliverables.items():
    if d.source == "made":  # nobody asked for it
      continue
    problems = report.get(path, [])
    state = "INCOMPLETE (" + "; ".join(problems) + ")" if problems else "complete"
    if not problems and unrevised(d):
      state = "NOT FINISHED (" + UNREVISED + ")"
    lines.append(f"- {path}: {d.what or 'deliverable'} [{state}]")
  if ledger.facts:
    lines.append("Key results and assumptions:")
    lines += [f"- {f}" for f in ledger.facts[-15:]]
  if note:
    lines.append(note)
  return "\n".join(lines)


# --- Command recorder --------------------------------------------------------

STAT_FMT = "%n|%i|%s|%y"
STAT_LINE = re.compile(r"^(/[^|\n]*)\|(\d+)\|(\d+)\|(\d{4}-\d\d-\d\d [^|\n]+)$", re.M)
FORGE_DIR = "/tmp/.forge"
START_MARK = FORGE_DIR + "/start"
BIN = FORGE_DIR + "/bin"  # the harness's own commands for the agent (container/), last on the PATH
# A script in calc/ finds the folder that a command runs in, for "from calc.x import y": last of
# all, so that no file there takes the place of one of Python's own modules. The container's own
# sitecustomize, which this one stands before, runs first.
SITE = FORGE_DIR + "/py"
SITE_CODE = """import os, sys
for _p in sys.path:
  _f = os.path.join(_p, "sitecustomize.py")
  if os.path.dirname(os.path.abspath(_f)) != os.path.dirname(os.path.abspath(__file__)) and os.path.isfile(_f):
    try:
      with open(_f, encoding="utf-8") as _s:
        exec(compile(_s.read(), _f, "exec"), {"__name__": "sitecustomize", "__file__": _f})
    except Exception:
      pass
    break
try:
  sys.path += [p for p in dict.fromkeys([os.getcwd(), os.environ.get("FORGE_WORK", "")]) if p and p not in sys.path]
except OSError:
  pass
"""
WITH_BIN = f'PATH="$PATH:{BIN}" FORGE_WORK="$PWD" PYTHONPATH="{SITE}${{PYTHONPATH:+:$PYTHONPATH}}"'
# The kit stages longer commands through a file, but `bash -c "$cmd"` passes the
# command as one argument, which Linux caps at 128 KiB.
MAX_WRAP_BYTES = 100_000
MAX_CMDS = 20
KEEP_BYTES = 10 * 1024 * 1024  # the largest file kept in memory
KEEP_TOTAL = 64 * 1024 * 1024  # all kept files together
# Stops every process that carries the FORGE_RUN mark (set on each wrapped
# command), the way the kit stops a trial's processes by an environment mark.
KILL_MARKED = (
    "for sig in TERM KILL; do "
    "p=$(grep -lzs '^FORGE_RUN=' /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3 | grep -vx \"$$\"); "
    "if [ -n \"$p\" ]; then echo \"$sig\" $p; kill -$sig $p 2>/dev/null; sleep 0.3; fi; done; "
    "echo __FORGE_KILL_DONE"
)


def stat_command(paths: list[str]) -> str:
  if not paths:
    return ":"
  return f"stat -L -c '{STAT_FMT}' -- {' '.join(shlex.quote(p) for p in paths)} 2>/dev/null"


def parse_stat(text: str) -> dict[str, str]:
  """path -> "inode|size|mtime" (nanoseconds) for each stat line in `text`."""
  return {m.group(1): f"{m.group(2)}|{m.group(3)}|{m.group(4)}" for m in STAT_LINE.finditer(text)}


def wrap(command: str, paths: list[str], token: str) -> str | None:
  """`command` run as a child bash between two stats of `paths`; None if it cannot be.

  The command is kept whole in a quoted heredoc with a random end line, and
  runs as `bash -c "$cmd"` in the working folder, so `set -e`, `exit`, a last
  line without a newline, its own heredocs and stdin behave as when the kit
  runs it directly, and so does its exit code. Its processes carry FORGE_RUN.
  The stats print between random markers that `unwrap` removes.
  """
  end = f"FORGE_{token}_EOF"
  if (not command.strip() or end in command or "\0" in command
      or len(command.encode()) > MAX_WRAP_BYTES):
    return None
  stat = stat_command(paths)
  return (
      f"IFS= read -r -d '' __forge_cmd <<'{end}'\n{command}\n{end}\n"
      "__forge_cmd=${__forge_cmd%$'\\n'}\n"
      f"if [ -z \"$__forge_cmd\" ]; then echo __FORGE_{token}_NOREAD; exit 97; fi\n"
      f"echo __FORGE_{token}_PRE\n{stat}\necho __FORGE_{token}_RUN\n"
      f"FORGE_RUN={token} {WITH_BIN} bash -c \"$__forge_cmd\"\n__forge_rc=$?\n"
      f"printf '\\n%s\\n' __FORGE_{token}_POST\n{stat}\nexit $__forge_rc\n"
  )


def unwrap(output: str, token: str) -> tuple[str, dict[str, str] | None, dict[str, str] | None]:
  """Splits a wrapped command's output into (its own output, stat before, stat after).

  A stat is None when its marker is missing, e.g. after a timeout.
  """
  pre = post = None
  start, run_mark = f"__FORGE_{token}_PRE\n", f"__FORGE_{token}_RUN\n"
  i = output.find(start)
  j = output.find(run_mark, i + 1) if i != -1 else -1
  if i != -1 and j != -1:
    pre = parse_stat(output[i + len(start):j])
    output = output[:i] + output[j + len(run_mark):]
  end = f"\n__FORGE_{token}_POST\n"
  k = output.rfind(end)
  if k != -1:
    post = parse_stat(output[k + len(end):])
    output = output[:k]
  return output, pre, post


async def stat_paths(session: Any, paths: list[str]) -> dict[str, str] | None:
  """Stats `paths` in one exec: path -> signature for those that exist; None on failure."""
  if not paths:
    return {}
  result = await run(session, stat_command(paths) + "; echo __FORGE_STAT_OK", 15)
  out = (result or {}).get("output") or ""
  return parse_stat(out) if "__FORGE_STAT_OK" in out else None


async def mark_start(session: Any, ledger: Ledger) -> None:
  """Marks the run's start in the container and checks that stat works there."""
  ledger.t0 = ledger.t0 or time.monotonic()
  result = await run(session, f"mkdir -p {BIN} {SITE} && touch {START_MARK} && "
                     f"{stat_command([START_MARK])} && echo __FORGE_OK", 20)
  out = (result or {}).get("output") or ""
  ledger.stat_ok = "__FORGE_OK" in out and START_MARK in parse_stat(out)


async def remember(session: Any, ledger: Ledger, path: str, by: str, t: float) -> dict[str, Any]:
  """Looks at a deliverable after a change, and keeps it in memory if it opens.

  The kept copy is always the latest version that opens, whatever its length:
  a short final version replaces a long draft. Returns a record for traces;
  "first" is true when this is the first version that opens.
  """
  d = ledger.deliverables[path]
  state, data, problems = await look(session, path, ledger.input_hashes)
  if state != "unknown":
    d.state = state
  record: dict[str, Any] = {"state": state, "bytes": None if data is None else len(data)}
  if state != "ok":
    return record
  d.good_upto = len(d.cmds)
  old = len(d.good) if d.good is not None else 0
  if data is not None and len(data) <= KEEP_BYTES and ledger.kept_bytes - old + len(data) <= KEEP_TOTAL:
    d.good, ledger.kept_bytes = data, ledger.kept_bytes - old + len(data)
  else:  # too large to keep: the rescue replays its commands instead
    d.good, ledger.kept_bytes = None, ledger.kept_bytes - old
  record.update(quality=quality(path, data, problems), first=d.seen is None)
  if d.seen is None:
    d.seen, d.by = t, by
  return record


# --- Finish rescue -----------------------------------------------------------

# (stage, budget in seconds), from cheap to dear. "repack" uses time left over.
STAGES = (("kill", 3), ("restore", 5), ("archive", 20), ("replay", 30), ("scripts", 30),
          ("generate", 5), ("repack", 10), ("final", 10))
BUDGET = dict(STAGES)
PACK_TYPES = (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".pptx", ".csv", ".md", ".txt", ".json",
              ".png", ".jpg", ".jpeg", ".gif", ".svg", ".tif", ".tiff", ".dxf", ".dwg", ".ifc",
              ".step", ".stp", ".stl", ".html", ".htm", ".tex", ".xml", ".yaml", ".yml", ".rtf",
              ".odt", ".ods")
SCRIPT_TYPES = (".py", ".sh", ".ipynb", ".js", ".r", ".m", ".pl", ".bat")
NAMED_RE = re.compile(
    r"(?<![\w\-./])((?:/?[\w\-.]+/)*[\w\-.]*\w\.(?:"
    + "|".join(sorted({e[1:] for e in PACK_TYPES + SCRIPT_TYPES}, key=len, reverse=True))
    + r"))(?![\w\-])", re.I)
PACK_LIMIT = 50 * 1024 * 1024
MANIFEST_NOTE = ("Packed by the agent harness at the time limit, from files the agent wrote"
                 " during the task. The harness wrote only this manifest.")
NOTE_HEADER = "Draft assembled by the agent harness from the agent's working notes at the time limit."
NOTES_TYPES = (".md", ".txt", ".docx", ".pdf", ".xlsx")
# libraries or calls that suggest a script writes that format
FORMAT_HINTS = {
    ".docx": "docx", ".pptx": "pptx", ".xlsx": "openpyxl|xlsxwriter|to_excel",
    ".pdf": "reportlab|fpdf|savefig|PdfPages|weasyprint", ".zip": "zipfile|make_archive",
    ".tar.gz": "tarfile|make_archive", ".tgz": "tarfile|make_archive", ".csv": "to_csv|csv",
    ".png": "savefig|PIL", ".json": "json.dump",
}
DRAFT_BLOCK = re.compile(
    r"^=== (FILE|SCRIPT): ([^\n]+?) ===[ \t]*\n(.*?)\n=== END \1 ===[ \t]*$", re.S | re.M)
FENCED = re.compile(r"^```[\w+-]*\n(.*)\n```\s*$", re.S)


def pending_budget(ledger: Ledger) -> float:
  """Seconds the rescue may need now: the budgets of the stages with work."""
  items = list(ledger.deliverables.values())
  bad = [d for d in items if d.state != "ok"]
  need = BUDGET["restore"] + BUDGET["final"]
  if ledger.wrapped:
    need += BUDGET["kill"]
  if any(d.path.lower().endswith(ARCHIVES) for d in items):
    need += BUDGET["archive"]
  if any(d.cmds or d.build for d in bad):
    need += BUDGET["replay"]
  if bad:
    need += BUDGET["scripts"] + BUDGET["generate"]
  return float(need)


def since(ledger: Ledger) -> str:
  """A find test for files changed since the run began."""
  if ledger.stat_ok:
    return f"-newer {START_MARK}"
  return f"-mmin -{int((time.monotonic() - ledger.t0) / 60) + 2}" if ledger.t0 else ""


def work_dirs(ledger: Ledger) -> list[str]:
  """Where the agent's files are: the working folder and the deliverables' folders."""
  out = [ledger.workdir] if ledger.workdir not in ("", "/") else []
  for p in ledger.deliverables:
    parent = posixpath.dirname(p)
    if parent not in ("", "/") and not any(
        parent == o or parent.startswith(o.rstrip("/") + "/") for o in out):
      out.append(parent)
  return out


def find_prefix(dirs: list[str]) -> str:
  return (f"find {' '.join(shlex.quote(d) for d in dirs)} -xdev -mindepth 1 \\( -name '.*' "
          "-o -name node_modules -o -name site-packages -o -name __pycache__ \\) -prune -o -type f")


async def new_files(session: Any, ledger: Ledger, dirs: list[str],
                    timeout: float = 10) -> dict[str, tuple[int, float]]:
  """Files made or changed under `dirs` since the run began: path -> (size, mtime)."""
  if not dirs:
    return {}
  cmd = f"{find_prefix(dirs)} {since(ledger)} -printf '%p|%s|%T@\\n' 2>/dev/null | head -5000"
  out = ((await run(session, cmd, timeout)) or {}).get("output") or ""
  files: dict[str, tuple[int, float]] = {}
  for line in out.splitlines():
    parts = line.rsplit("|", 2)
    if len(parts) == 3 and parts[0].startswith("/"):
      try:
        files[parts[0]] = (int(parts[1]), float(parts[2]))
      except ValueError:
        pass
  return files


def named_files(instruction: str) -> list[str]:
  """File names in the task text, e.g. report.pdf or /app/out/calcs.xlsx."""
  return list(dict.fromkeys(m.group(1) for m in NAMED_RE.finditer(instruction or "")))


def choose_members(archive: str, instruction: str, files: dict[str, tuple[int, float]],
                   workdir: str) -> tuple[list[str], str]:
  """Files to pack: those the task names, else those beside the archive, else
  the documents the agent made. Only files made or changed in this run."""
  adir = posixpath.dirname(archive)
  newest = sorted(files, key=lambda p: -files[p][1])

  def allowed(p):
    return p != archive and not p.lower().endswith(ARCHIVES)

  named: list[str] = []
  for name in named_files(instruction):
    if name.lower().endswith(ARCHIVES):
      continue
    if name.startswith("/"):
      hits = [posixpath.normpath(name)]
    else:
      tail = "/" + name.lstrip("./")
      hits = [posixpath.normpath(posixpath.join(adir, name)),
              posixpath.normpath(posixpath.join(workdir, name))]
      hits += [p for p in newest if p.endswith(tail)]
    hit = next((h for h in hits if h in files and allowed(h)), None)
    if hit and hit not in named:
      named.append(hit)
  if named:
    return named, "files named in the task"
  top = adir in ("", "/", posixpath.normpath(workdir or "/"))
  beside = [p for p in newest if allowed(p) and not p.lower().endswith(SCRIPT_TYPES)
            and (posixpath.dirname(p) == adir if top else p.startswith(adir.rstrip("/") + "/"))]
  if beside:
    return beside[:200], "files in the archive's folder"
  docs = [p for p in newest if allowed(p) and p.lower().endswith(PACK_TYPES)]
  return docs[:200], "documents the agent made"


def arcname(path: str, adir: str, workdir: str, taken: set[str]) -> str:
  name = posixpath.basename(path)
  for base in (adir, workdir):
    base = (base or "").rstrip("/")
    if base and path.startswith(base + "/"):
      name = path[len(base) + 1:]
      break
  stem, n = name, 2
  while name in taken:
    name, n = f"{n}_{stem}", n + 1
  taken.add(name)
  return name


def pack_archive(path: str, files: list[tuple[str, bytes]], skipped: list[str]) -> bytes:
  """A zip or tar.gz (by `path`) of `files` [(name, bytes)], with a MANIFEST.txt."""
  lines = [MANIFEST_NOTE, "", "Files:"] + [f"- {n} ({len(b)} bytes)" for n, b in files]
  if skipped:
    lines += ["", "Not packed (too large, or does not open):"] + [f"- {s}" for s in skipped]
  manifest = "MANIFEST.txt" if all(n != "MANIFEST.txt" for n, _ in files) else "MANIFEST_harness.txt"
  entries = files + [(manifest, ("\n".join(lines) + "\n").encode())]
  buf = io.BytesIO()
  if path.lower().endswith(".zip"):
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
      for name, data in entries:
        z.writestr(name, data)
  else:
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
      for name, data in entries:
        info = tarfile.TarInfo(name)
        info.size, info.mtime, info.mode = len(data), int(time.time()), 0o644
        t.addfile(info, io.BytesIO(data))
  return buf.getvalue()


def refreshed(archive: bytes, updates: dict[str, bytes]) -> bytes:
  """A copy of the zip `archive` with the members in `updates` replaced."""
  buf = io.BytesIO()
  with zipfile.ZipFile(io.BytesIO(archive)) as src, \
       zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as out:
    for info in src.infolist():
      if info.filename in updates:
        new = zipfile.ZipInfo(info.filename, time.localtime()[:6])
        new.compress_type, new.external_attr = info.compress_type, info.external_attr
        out.writestr(new, updates[info.filename])
      else:
        out.writestr(info, src.read(info.filename))
  return buf.getvalue()


def parse_drafts(text: str, ledger: Ledger) -> tuple[dict[str, str], dict[str, str]]:
  """The files that an answer holds as blocks: ({path: file content}, {path: script})."""
  files: dict[str, str] = {}
  scripts: dict[str, str] = {}
  for kind, path, body in DRAFT_BLOCK.findall(text or ""):
    fenced = FENCED.match(body.strip("\n"))
    if fenced:
      body = fenced.group(1)
    (files if kind == "FILE" else scripts)[ledger.norm(path.strip())] = body
  return files, scripts


async def rescue(session: Any, ledger: Ledger, budget_sec: float, instruction: str = "",
                 notes: str = "", trace: Callable[..., None] = no_trace
                 ) -> tuple[dict[str, list[str]], list[str]]:
  """Repairs deliverables at the end. Returns (check report, actions taken).

  Stages, each within its own budget and all within `budget_sec`: stop the
  processes left by commands; restore the kept copy of each file that is
  broken; refresh or pack archives; run again the commands that built a file;
  run the agent's own scripts; write saved drafts or notes through the
  generators; check. A deliverable that opens is never replaced, except that a
  zip of the agent's gets the newer versions of its own members.
  """
  job = Rescue(session, ledger, budget_sec, instruction, notes, trace)
  report = await job.run()
  return report, job.actions


class Rescue:
  """One pass of the finish rescue ladder."""

  def __init__(self, session: Any, ledger: Ledger, budget_sec: float, instruction: str,
               notes: str, trace: Callable[..., None]):
    self.session, self.ledger, self.trace = session, ledger, trace
    self.instruction, self.notes = instruction, notes
    self.until = time.monotonic() + budget_sec
    self.stage_until = self.until
    self.workdir = ledger.workdir
    self.state: dict[str, tuple[str, bytes | None, list[str]]] = {}
    self.actions: list[str] = []
    self.files: dict[str, tuple[int, float]] | None = None
    self.made: set[str] = set()  # deliverables made by replay, scripts or generate
    self.marked = False  # a rerun ran with the FORGE_RUN mark

  async def run(self) -> dict[str, list[str]]:
    for name, budget in STAGES:
      stop_if_cancelled(self.session)
      keep = 0 if name == "final" else BUDGET["final"]
      give = min(budget, self.until - time.monotonic() - keep)
      if give < 1:
        self.trace("rescue_stage", stage=name, result="skipped: no time left")
        continue
      began = time.monotonic()
      self.stage_until = began + give
      try:
        result = await asyncio.wait_for(getattr(self, "do_" + name)(), give)
      except asyncio.TimeoutError:
        result = "stopped at its time budget"
      except Exception as exc:  # pylint: disable=broad-except
        stop_if_cancelled(self.session, exc)
        result = f"error: {type(exc).__name__}: {exc}"
      if result:
        self.trace("rescue_stage", stage=name, dur_s=round(time.monotonic() - began, 2),
                   result=str(result)[:600])
    return {p: (self.state[p][2] if p in self.state else ["not checked"])
            for p in self.ledger.deliverables}

  def room(self) -> float:
    """Seconds left in the current stage."""
    return self.stage_until - time.monotonic() - 0.5

  async def see(self, path: str) -> tuple[str, bytes | None, list[str]]:
    self.state[path] = await look(self.session, path, self.ledger.input_hashes)
    d = self.ledger.deliverables.get(path)
    if d is not None and d.source == "made" and self.state[path][0] in ("missing", "broken"):
      self.state[path] = ("ok", None, [])  # nobody asked for this file: it is not repaired
    if d is not None and self.state[path][0] != "unknown":
      d.state = self.state[path][0]
    return self.state[path]

  def bad(self) -> list[str]:
    return [p for p in self.ledger.deliverables
            if self.state.get(p, ("unknown",))[0] in ("missing", "broken")]

  async def put(self, path: str, data: bytes) -> bool:
    for attempt in (1, 2):
      try:
        await self.session.write_file(path, data)
        return True
      except Exception as exc:  # pylint: disable=broad-except
        stop_if_cancelled(self.session, exc)
        if attempt == 1:
          await run(self.session, f"mkdir -p {shlex.quote(posixpath.dirname(path))}", 5)
    return False

  def dirs(self) -> list[str]:
    return work_dirs(self.ledger)

  async def new_files(self) -> dict[str, tuple[int, float]]:
    if self.files is None:
      self.files = await new_files(self.session, self.ledger, self.dirs(), max(1, min(10, self.room())))
    return self.files

  async def wrapped(self, command: str, timeout: float) -> dict[str, Any] | None:
    """Runs a command of the agent's again, from the working folder, in a child
    bash with the FORGE_RUN mark, so what it leaves running can be stopped."""
    self.marked = True
    if "\0" in command or len(command.encode()) > MAX_WRAP_BYTES:
      return await run(self.session, command, timeout)
    return await run(self.session, f"FORGE_RUN={secrets.token_hex(8)} {WITH_BIN} bash -c {shlex.quote(command)}",
                     timeout)

  def run_room(self) -> float:
    """Seconds a rerun may take: the stage's time, less what checking the
    deliverables and putting them back needs afterwards."""
    return self.room() - (2 + 0.5 * len(self.ledger.deliverables))

  async def see_all(self) -> list[str]:
    for p in self.ledger.deliverables:
      await self.see(p)
    return self.bad()

  async def stop_marked(self) -> str:
    out = ((await run(self.session, KILL_MARKED, 5)) or {}).get("output") or ""
    return " ".join(l for l in out.splitlines() if l.startswith(("TERM", "KILL")))

  @staticmethod
  def bak(path: str) -> str:
    return f"{FORGE_DIR}/bak/{hashlib.sha256(path.encode()).hexdigest()[:16]}"

  async def snapshot(self, skip: set[str]) -> dict[str, Any]:
    """What to put back after a rerun: the bytes of every other deliverable that
    opens, and a copy in the container of each one too large to read."""
    data: dict[str, bytes | None] = {}
    large: list[str] = []
    for p in self.ledger.deliverables:
      if p not in skip:
        state, body, _ = await look(self.session, p, self.ledger.input_hashes)
        data[p] = body if state == "ok" else None
        if state == "ok" and body is None:
          large.append(p)
    if large:
      q = shlex.quote
      result = await run(self.session, f"mkdir -p {FORGE_DIR}/bak && " + " && ".join(
          f"cp -p -- {q(p)} {q(self.bak(p))}" for p in large), 30)
      if not result or result.get("exit_code") != 0:
        large = []
    return {"bytes": data, "large": large}

  async def put_back(self, snap: dict[str, Any]) -> list[str]:
    """Puts back each deliverable the rerun changed or broke; a file that cannot
    be read now is left alone."""
    back = []
    for p, data in snap["bytes"].items():
      if data is None:
        continue
      state, now, _ = await self.see(p)
      if (state in ("missing", "broken") or (state == "ok" and now != data)) and await self.put(p, data):
        back.append(p)
        await self.see(p)
    if snap["large"]:
      q = shlex.quote
      out = ((await run(self.session, "; ".join(
          f"cmp -s {q(self.bak(p))} {q(p)} || {{ cp -p -- {q(self.bak(p))} {q(p)} && echo {q(p)}; }}"
          for p in snap["large"]), 30)) or {}).get("output") or ""
      back += [line for line in out.splitlines() if line in snap["large"]]
    return back

  async def do_kill(self) -> str:
    if not self.ledger.wrapped:
      return ""
    stopped = await self.stop_marked()
    return f"stopped left-over processes: {stopped}" if stopped else ""

  async def do_restore(self) -> str:
    for p in self.ledger.deliverables:
      await self.see(p)
    done = []
    for p in self.bad():
      d = self.ledger.deliverables[p]
      if d.good is not None and await self.put(p, d.good) and (await self.see(p))[0] == "ok":
        done.append(p)
        self.trace("restore", path=p, bytes=len(d.good))
    if done:
      self.actions.append("restored the last version that opened of " + ", ".join(done))
    return f"restored {', '.join(done)}" if done else ""

  async def do_archive(self) -> str:
    archives = [p for p in self.ledger.deliverables if p.lower().endswith(ARCHIVES)]
    if not archives:
      return ""
    files = await self.new_files()
    out = []
    for a in archives:
      state, data, _ = self.state.get(a) or await self.see(a)
      d = self.ledger.deliverables[a]
      if state == "ok" and not d.harness_made:
        if a.lower().endswith(".zip") and data is not None:
          out.append(await self.refresh(a, data, files))
      elif state in ("missing", "broken") or (state == "ok" and d.harness_made):
        out.append(await self.pack_new(a, files))
    return "; ".join(o for o in out if o)

  async def refresh(self, archive: str, data: bytes, files: dict[str, tuple[int, float]]) -> str:
    """Puts into the agent's own zip the newer versions of its members, if they open."""
    if archive not in files:
      return f"{archive}: not made in this run, left as it is"
    zdir, made_at = posixpath.dirname(archive), files[archive][1]
    with zipfile.ZipFile(io.BytesIO(data)) as z:
      members = {i.filename: z.read(i.filename) for i in z.infolist() if not i.is_dir()}
    updates = {}
    for name, old in members.items():
      sources = dict.fromkeys(posixpath.normpath(posixpath.join(base, part)) for base, part in (
          (zdir, name), (self.workdir, name), (zdir, posixpath.basename(name))))
      for source in sources:
        if source == archive or source not in files:
          continue
        if files[source][1] > made_at:
          state, body, _ = await look(self.session, source, set())
          if state == "ok" and body is not None and body != old:
            updates[name] = body
        break
    if not updates:
      return f"{archive}: members up to date"
    new = refreshed(data, updates)
    if broken(file_problems(archive, new, set())):
      return f"{archive}: could not refresh"
    if not await self.put(archive, new) or (await self.see(archive))[0] != "ok":
      await self.put(archive, data)  # a partial write must not leave the agent's zip broken
      await self.see(archive)
      return f"{archive}: the refreshed copy did not work; the agent's own is back"
    self.actions.append(f"put into {archive} the newer versions of {', '.join(sorted(updates))}")
    return f"{archive}: refreshed {sorted(updates)}"

  async def pack_new(self, archive: str, files: dict[str, tuple[int, float]]) -> str:
    picked, why = choose_members(archive, self.instruction, files, self.workdir)
    if not picked:
      return f"{archive}: no files to pack"
    entries: list[tuple[str, bytes]] = []
    skipped: list[str] = []
    total, taken, adir = 0, set(), posixpath.dirname(archive)
    for p in picked:
      size = files.get(p, (0, 0.0))[0]
      if size > KEEP_BYTES or total + size > PACK_LIMIT:
        skipped.append(f"{p} ({size} bytes)")
        continue
      state, body, _ = await look(self.session, p, set())
      if state != "ok" or body is None:
        skipped.append(f"{p} (does not open)")
        continue
      entries.append((arcname(p, adir, self.workdir, taken), body))
      total += len(body)
    if not entries:
      return f"{archive}: no file could be read"
    if not await self.put(archive, pack_archive(archive, entries, skipped)):
      return f"{archive}: could not write it"
    self.ledger.deliverables[archive].harness_made = True
    await self.see(archive)
    self.actions.append(f"packed {archive} from {len(entries)} file(s) the agent wrote ({why});"
                        " its MANIFEST.txt lists them")
    return f"{archive}: packed {len(entries)} file(s) ({why})"

  async def do_replay(self) -> str:
    out = []
    try:
      for p in list(self.ledger.deliverables):
        d = self.ledger.deliverables[p]
        # look again first: an earlier rerun may have made this file already,
        # and nothing is rerun over a file that opens
        if not (d.cmds or d.build) or (await self.see(p))[0] not in ("missing", "broken"):
          continue
        attempts = ([[d.build]] if d.build else []) + ([d.cmds[:d.good_upto] or d.cmds] if d.cmds else [])
        for cmds in attempts:
          if self.run_room() < 1:
            break
          snap = await self.snapshot({p})
          failed, back = "", []
          try:
            for c in cmds:
              if self.run_room() < 1:
                failed = "no time left"
                break
              result = await self.wrapped(c, self.run_room())
              if result is None or result.get("exit_code") != 0:
                failed = f"exit {(result or {}).get('exit_code')} from {c[:80]!r}"
                break
          finally:
            back = await self.put_back(snap)
          state = (await self.see(p))[0]
          tail = f"; put back {', '.join(back)}" if back else ""
          if state == "ok":
            self.made.add(p)
            self.actions.append(f"rebuilt {p} by running again the {len(cmds)} command(s) that built it")
            out.append(f"{p}: rebuilt by {len(cmds)} command(s){tail}")
            break
          out.append(f"{p}: rerun failed ({failed or 'the file still does not open'}){tail}")
    finally:
      if self.marked:
        await self.stop_marked()
    return "; ".join(out)

  async def find_scripts(self, todo: list[str]) -> list[str]:
    """The agent's .py and .sh files made in this run that name a missing file
    (first) or its format's library, newest first."""
    dirs = self.dirs()
    if not dirs:
      return []
    names = " ".join("-e " + shlex.quote(posixpath.basename(p)) for p in todo)
    libs = "|".join(sorted({v for p in todo for k, v in FORMAT_HINTS.items() if p.lower().endswith(k)}))
    lib_test = f"elif grep -qE {shlex.quote(libs)} \"$f\" 2>/dev/null; then echo \"2 $f\"; " if libs else ""
    cmd = (f"{find_prefix(dirs)} \\( -name '*.py' -o -name '*.sh' \\) {since(self.ledger)} -size -1000k "
           "-printf '%T@ %p\\n' 2>/dev/null | sort -rn | cut -d' ' -f2- | head -200 | "
           f"while IFS= read -r f; do if grep -qF {names} \"$f\" 2>/dev/null; then echo \"1 $f\"; "
           f"{lib_test}fi; done | sort -s -k1,1n | cut -d' ' -f2- | head -4")
    out = ((await run(self.session, cmd, max(1, min(10, self.room())))) or {}).get("output") or ""
    return [line for line in out.splitlines() if line.startswith("/")]

  async def do_scripts(self) -> str:
    """At most two of the agent's scripts, each picked for what is still broken."""
    out: list[str] = []
    ran: set[str] = set()
    await self.see_all()
    try:
      for _ in range(2):
        todo = self.bad()
        if not todo or self.run_room() < 1:
          break
        found = [f for f in await self.find_scripts(todo) if f not in ran]
        if not found:
          break
        command, label = ("bash " if found[0].endswith(".sh") else "python3 ") + shlex.quote(found[0]), f"the agent's script {found[0]}"
        ran.add(found[0])
        snap = await self.snapshot(set(todo))
        result, back = None, []
        try:
          result = await self.wrapped(command, max(1, self.run_room()))
        finally:
          back = await self.put_back(snap)
        fixed = [p for p in todo if (await self.see(p))[0] == "ok"]
        self.made.update(fixed)
        if fixed:
          self.actions.append(f"made {', '.join(fixed)} by running {label}")
        out.append(f"{label}: exit {(result or {}).get('exit_code')}, made {fixed or 'nothing'}"
                   + (f"; put back {', '.join(back)}" if back else ""))
    finally:
      if self.marked:
        await self.stop_marked()
    return "; ".join(out)

  async def do_generate(self) -> str:
    out = []
    for p in await self.see_all():
      d = self.ledger.deliverables[p]
      if d.draft:
        data, source = draft_bytes(p, d.draft), "its saved draft"
      elif self.notes and p.lower().endswith(NOTES_TYPES):
        data, source = draft_bytes(p, NOTE_HEADER + "\n\n" + self.notes), "the agent's notes"
      else:
        out.append(f"{p}: left as it is (no draft, and notes are not turned into this format)")
        continue
      if data is None or broken(file_problems(p, data, set())):
        out.append(f"{p}: {source} gives no valid file of this format")
        continue
      if await self.put(p, data) and (await self.see(p))[0] == "ok":
        d.harness_made = True
        self.made.add(p)
        self.actions.append(f"wrote {p} from {source}"
                            + (", with a first line that says so" if source == "the agent's notes" else ""))
        out.append(f"{p}: written from {source}")
    return "; ".join(out)

  async def do_repack(self) -> str:
    """Packs again a harness-made archive when later stages made more files."""
    archives = [p for p in self.ledger.deliverables if p.lower().endswith(ARCHIVES)
                and self.ledger.deliverables[p].harness_made and p not in self.made]
    if not self.made or not archives:
      return ""
    self.files = None
    files = await self.new_files()
    return "; ".join([await self.pack_new(a, files) for a in archives])

  async def do_final(self) -> str:
    items = []
    for p, d in self.ledger.deliverables.items():
      state, data, problems = await self.see(p)
      items.append(["present" if not problems else ("missing" if problems[0] == "missing" else "problem"),
                    p, "; ".join(problems) or "ok", quality(p, data, problems), d.by or "-",
                    d.seen, d.model_t, d.harness_made])
    self.trace("deliverables", at="end", declared=len(items), items=items)
    return ""
