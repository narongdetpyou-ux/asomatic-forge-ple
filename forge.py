# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Ledger, deterministic checker and deliverable guard for the harness.

Nothing here calls a model. The harness owns the ledger; the model updates it
through the `ledger_update` tool. The checker inspects deliverables through the
task session. The guard writes missing deliverables from ledger drafts and
builds the final message when time runs out.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import posixpath
import re
import shlex
import time
import zipfile
from dataclasses import dataclass, field
from typing import Any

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


@dataclass
class Deliverable:
  path: str
  what: str = ""
  draft: str = ""  # latest text content the model recorded for the guard
  build: str = ""  # the model's own command that (re)builds this file, any format
  source: str = "model"  # "scope" when found by regex


@dataclass
class Ledger:
  """The harness-owned record of the task. Survives context compaction."""

  deliverables: dict[str, Deliverable] = field(default_factory=dict)
  requirements: list[str] = field(default_factory=list)
  facts: list[str] = field(default_factory=list)
  read: dict[str, str] = field(default_factory=dict)  # path -> digest note
  input_hashes: set[str] = field(default_factory=set)
  phase: str = "scope"
  workdir: str = "/"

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

  def render(self, limit: int = 6000) -> str:
    """Returns the ledger as text to re-inject after compaction."""
    lines = [f"LEDGER (phase: {self.phase})", "Deliverables:"]
    for d in self.deliverables.values():
      lines.append(f"- {d.path}: {d.what}" + (" [draft saved]" if d.draft else ""))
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
        text = TAG_RE.sub(" ", b" ".join(
            z.read(n)[:500_000] for n in names if CONTENT_PARTS.search(n)
        ).decode("utf-8", "ignore"))
    except zipfile.BadZipFile:
      return problems + ["not a valid zip/Office file"]
  elif low.endswith(".pdf"):
    if not data.startswith(b"%PDF"):
      problems.append("not a valid PDF")
    text = ""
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


async def exists(session: Any, path: str) -> bool | None:
  """True or False from `test -e` in the container; None if that fails."""
  try:
    result = await session.exec(f"test -e {shlex.quote(path)}", 20)
  except asyncio.CancelledError:
    raise
  except Exception as exc:  # pylint: disable=broad-except
    if type(exc).__name__ == "Cancelled":
      raise
    return None
  code = result.get("exit_code")
  return True if code == 0 else False if code == 1 else None


async def check_one(session: Any, path: str, inputs: set[str]) -> list[str]:
  """Checks one deliverable. "missing" only when the file surely is not there."""
  try:
    data = await session.read_file(path)
  except asyncio.CancelledError:
    raise
  except Exception as exc:  # pylint: disable=broad-except
    if type(exc).__name__ == "Cancelled":
      raise
    text = str(exc)
    if "10 MB" in text:
      return []  # too large to read in one go: present, not checked
    there = await exists(session, path)
    if there is False or (there is None and NOT_FOUND.search(text)):
      return ["missing"]
    return [f"unreadable ({text[:80]})"]
  return file_problems(path, data, inputs)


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
  build command, and is reported as incomplete if that fails too.
  """
  low = path.lower()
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


REBUILD = ("missing", "empty", "not a valid zip/Office file", "not a valid PDF",
           "invalid JSON", "zip has no entries")


async def guard(session: Any, ledger: Ledger, budget_sec: float = 60,
                build_sec: float = 30) -> list[str]:
  """Restores deliverables that are missing, empty or invalid. Returns paths fixed.

  In order: (1) rerun the model's own build command for that file, which works
  for any format; (2) write the ledger draft, as text or as a minimal valid
  docx, xlsx or pdf; (3) otherwise leave it, and the final message reports it
  as incomplete. A file that is only unreadable is never touched. The whole
  call keeps within `budget_sec`; each build gets at most `build_sec`.
  """
  deadline = time.monotonic() + budget_sec
  written: list[str] = []
  report = await check(session, ledger)
  for path, problems in report.items():
    if not problems or problems[0] not in REBUILD:
      continue
    item = ledger.deliverables[path]
    try:
      if item.build:
        left = deadline - time.monotonic()
        if left > 10:
          wait = min(build_sec, left - 5)
          try:
            await asyncio.wait_for(session.exec(item.build, max(1, int(wait))), wait + 3)
          except asyncio.TimeoutError:
            pass
          problems = await check_one(session, path, ledger.input_hashes)
          if not problems:
            written.append(f"{path} (rebuilt by {item.build})")
            continue
          if problems[0] not in REBUILD:  # unreadable now: leave it alone
            continue
      data = draft_bytes(path, item.draft) if item.draft else None
      if data:
        await session.write_file(path, data)
        written.append(path)
    except asyncio.CancelledError:
      raise
    except Exception as exc:  # pylint: disable=broad-except
      if type(exc).__name__ == "Cancelled":
        raise
  return written


def final_message(ledger: Ledger, report: dict[str, list[str]], note: str = "") -> str:
  """Builds the final answer from the ledger and checker, without a model."""
  lines = ["Deliverables:"]
  for path, d in ledger.deliverables.items():
    problems = report.get(path, [])
    state = "complete" if not problems else "INCOMPLETE (" + "; ".join(problems) + ")"
    lines.append(f"- {path}: {d.what or 'deliverable'} [{state}]")
  if ledger.facts:
    lines.append("Key results and assumptions:")
    lines += [f"- {f}" for f in ledger.facts[-15:]]
  if note:
    lines.append(note)
  return "\n".join(lines)
