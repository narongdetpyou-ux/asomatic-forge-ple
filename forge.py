# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Ledger, deterministic checker and deliverable guard for the harness.

Nothing here calls a model. The harness owns the ledger; the model updates it
through the `ledger_update` tool. The checker inspects deliverables through the
task session. The guard writes missing deliverables from ledger drafts and
builds the final message when time runs out.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from typing import Any

# Absolute paths with a file extension in the task instruction, e.g.
# /app/output/report.pdf or /filesystem/out/calcs.xlsx
PATH_RE = re.compile(r"(?<![\w.])(/(?:[\w.\-]+/)*[\w.\-]+\.[A-Za-z0-9]{1,6})\b")
# words near a path that mark it as something to produce, not to read
OUTPUT_HINT = re.compile(
    r"\b(save|write|produce|create|deliver|submit|output|export|generate|"
    r"prepare|upload|place|put)\w*\b",
    re.I,
)
PLACEHOLDER_RE = re.compile(
    r"\b(TODO|TBD|TBC|lorem ipsum|placeholder|insert (?:value|text|here)|"
    r"to be (?:completed|determined|confirmed)|xx+\.x+)\b|\[(?:insert|fill)[^\]]*\]",
    re.I,
)
MAX_CHECK_BYTES = 10 * 1024 * 1024
ZIP_TYPES = (".zip", ".docx", ".xlsx", ".pptx")


def scope_paths(instruction: str) -> list[str]:
  """Returns paths the instruction appears to ask the agent to produce."""
  found: list[str] = []
  for match in PATH_RE.finditer(instruction):
    path = match.group(1)
    window = instruction[max(0, match.start() - 160) : match.end() + 40]
    if OUTPUT_HINT.search(window) and path not in found:
      found.append(path)
  return found


@dataclass
class Deliverable:
  path: str
  what: str = ""
  draft: str = ""  # latest text content the model recorded for the guard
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

  def add_deliverable(self, path: str, what: str = "", source: str = "model"):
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
    for path, note in (args.get("read") or {}).items():
      self.read[str(path)] = str(note)[:600]
      done.append(f"read {path}")
    for path, text in (args.get("drafts") or {}).items():
      self.add_deliverable(str(path))
      self.deliverables[str(path)].draft = str(text)[:200_000]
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
        text = b" ".join(
            z.read(n)[:200_000] for n in names if n.endswith((".xml", ".txt", ".md", ".csv"))
        ).decode("utf-8", "ignore")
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


async def check(session: Any, ledger: Ledger) -> dict[str, list[str]]:
  """Reads every registered deliverable through the session and checks it."""
  report: dict[str, list[str]] = {}
  for path in ledger.deliverables:
    try:
      data = await session.read_file(path)
    except Exception:  # pylint: disable=broad-except
      data = None
    report[path] = file_problems(path, data, ledger.input_hashes)
  return report


def render_check(report: dict[str, list[str]]) -> str:
  if not report:
    return "CHECK: no deliverables registered. Register them with ledger_update."
  lines = ["CHECK:"]
  for path, problems in report.items():
    lines.append(f"- {path}: " + ("OK" if not problems else "; ".join(problems)))
  return "\n".join(lines)


async def guard(session: Any, ledger: Ledger) -> list[str]:
  """Writes missing deliverables from ledger drafts. Returns paths written.

  Only text drafts are written, and only where the file is missing or empty.
  A deliverable with no draft is left alone and reported as incomplete.
  """
  written = []
  report = await check(session, ledger)
  for path, problems in report.items():
    draft = ledger.deliverables[path].draft
    if problems and problems[0] in ("missing", "empty") and draft:
      try:
        await session.write_file(path, draft.encode())
        written.append(path)
      except Exception:  # pylint: disable=broad-except
        pass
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
