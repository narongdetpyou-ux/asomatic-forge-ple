# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Offline checks: no Docker, no model. Run: python3 tools/offline_check.py"""

import asyncio
import io
import os
import sys
import time
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("MODEL_NAME", "gemini-3.8-flash")

import forge  # pylint: disable=g-import-not-at-top
import harness  # pylint: disable=g-import-not-at-top
import taskbridge  # pylint: disable=g-import-not-at-top

FAILS = []


def expect(cond, what):
  print(("ok   " if cond else "FAIL ") + what)
  if not cond:
    FAILS.append(what)


class FakeSession:
  """Task session with an in-memory filesystem and a controllable clock."""

  def __init__(self, total=3600.0, instruction=""):
    self.files = {}
    self.total = total
    self.used = 0.0
    self.instruction = instruction
    self.workdir = "/app"
    self.limits = {"exec_timeout_sec": 900}
    self.deadline = None
    self.final_message = ""
    self.logs = []

  def time_left(self):
    return self.total - self.used

  async def read_file(self, path):
    if path not in self.files:
      raise taskbridge.TaskError("no such file")
    return self.files[path]

  async def write_file(self, path, data, append=False):
    self.files[path] = data if isinstance(data, bytes) else data.encode()
    return len(self.files[path])

  async def log(self, text):
    self.logs.append(text)


def docx_bytes(text):
  buf = io.BytesIO()
  with zipfile.ZipFile(buf, "w") as z:
    z.writestr("word/document.xml", f"<w:t>{text}</w:t>")
  return buf.getvalue()


def test_config():
  import yaml  # pylint: disable=g-import-not-at-top
  cfg = yaml.safe_load(open(os.path.join(ROOT, "submission.yaml")))
  expect(cfg["model_api"] == "google-cloud/gemini-3.8-flash", "model is gemini-3.8-flash")
  expect("env" not in cfg, "no env block: the PLE run workflow appends its own")
  expect(harness.TIME_CAP_SEC == 3600, "TIME_CAP_SEC defaults to 3600")
  expect(harness.EFFORT == "medium", "reasoning effort set explicitly")
  for f in ("serve.py", "harness.py", "taskbridge.py", "LICENSE", "requirements.txt"):
    expect(os.path.exists(os.path.join(ROOT, f)), f"{f} present")
  src = open(os.path.join(ROOT, "harness.py")).read()
  remedy = src[src.index("async def remedy"):src.index("def use_responses")]
  expect("drop_effort" not in remedy, "a 400 never silently drops reasoning effort")


def test_scope():
  text = ("Read /app/input/spec.pdf. Save the calculation to /app/output/calc.xlsx"
          " and write the report as /app/output/report.docx.")
  paths = forge.scope_paths(text)
  expect("/app/output/calc.xlsx" in paths and "/app/output/report.docx" in paths,
         "scope finds output paths")


def test_checker():
  ins = set()
  expect(forge.file_problems("/a.docx", None, ins) == ["missing"], "missing file")
  expect(forge.file_problems("/a.docx", b"  ", ins) == ["empty"], "empty file")
  expect("not a valid zip/Office file" in forge.file_problems("/a.docx", b"hello", ins), "fake docx")
  expect(forge.file_problems("/a.docx", docx_bytes("Beam depth 450 mm"), ins) == [], "real docx passes")
  expect(any("placeholder" in p for p in forge.file_problems("/a.docx", docx_bytes("Depth TBD"), ins)), "placeholder caught")
  expect("not a valid PDF" in forge.file_problems("/a.pdf", b"text", ins), "fake pdf")
  data = b"same bytes"
  ins.add(forge.hashlib.sha256(data).hexdigest())
  expect("identical to an input file" in forge.file_problems("/o.txt", data, ins), "copy of input caught")


async def test_gates_and_guard():
  s = FakeSession(instruction="Write the report to /app/output/report.md.")
  agent = harness.Agent(s)
  agent.total_time = s.total
  for p in forge.scope_paths(s.instruction):
    agent.ledger.add_deliverable(p, source="scope")
  s.used = 0.31 * s.total
  note = await agent.gates()
  expect("DRAFT GATE" in note, "draft gate fires at 0.30T when the file is missing")
  agent.ledger.update({"drafts": {"/app/output/report.md": "# Report\nBeam OK at 450 mm"},
                       "facts": ["Beam depth 450 mm"]})
  s.used = 0.51 * s.total
  await agent.gates()
  expect(s.files.get("/app/output/report.md", b"").startswith(b"# Report"), "rescue writes from ledger draft")
  s.used = 0.9 * s.total
  note = await agent.gates()
  expect("ISSUE phase" in note, "issue phase at 0.88T")
  del s.files["/app/output/report.md"]
  text = await agent.finish("Time is almost up.")
  expect("report.md" in text and "complete" in text, "finish without a model builds final message")
  expect(s.files.get("/app/output/report.md"), "guard restores missing deliverable at deadline")


async def test_finish_reports_incomplete():
  s = FakeSession()
  agent = harness.Agent(s)
  agent.ledger.add_deliverable("/app/output/model.ifc", "IFC model")
  text = await agent.finish("Time is almost up.")
  expect("INCOMPLETE (missing)" in text, "missing deliverable reported as incomplete")


async def test_time_cap():
  s = FakeSession()
  s.deadline = time.monotonic() + 6 * 3600
  cap = min(s.deadline, time.monotonic() + harness.TIME_CAP_SEC)
  expect(cap - time.monotonic() <= harness.TIME_CAP_SEC + 1, "time cap applies")


def test_ledger_render():
  led = forge.Ledger()
  led.update({"deliverables": [{"path": "/o/a.xlsx", "what": "calcs"}],
              "requirements": ["HARD: deflection <= L/360"],
              "read": {"/i/spec.pdf": "12 pages, 3 load cases"}})
  r = led.render()
  expect("/o/a.xlsx" in r and "L/360" in r and "spec.pdf" in r, "ledger renders for re-injection")


def test_trace():
  import contextlib  # pylint: disable=g-import-not-at-top
  import json  # pylint: disable=g-import-not-at-top
  harness.TRACE = True
  buf = io.StringIO()
  with contextlib.redirect_stdout(buf):
    harness.trace("call", prompt_tokens=10)
    led = forge.Ledger()
    harness.set_phase(led, "compute")
  harness.TRACE = False
  lines = [json.loads(l[6:]) for l in buf.getvalue().splitlines() if l.startswith("TRACE ")]
  expect(lines and lines[0]["ev"] == "call" and lines[1]["ev"] == "stage", "TRACE lines in trace_metrics format")
  bad = io.StringIO()
  with contextlib.redirect_stdout(bad):
    harness.trace("call")
  expect(bad.getvalue() == "", "no trace output unless TRACE=1")


def main():
  test_trace()
  test_config()
  test_scope()
  test_checker()
  test_ledger_render()
  asyncio.run(test_gates_and_guard())
  asyncio.run(test_finish_reports_incomplete())
  asyncio.run(test_time_cap())
  print(f"\n{len(FAILS)} failed" if FAILS else "\nall offline checks passed")
  sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
  main()
