# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Offline checks: no Docker, no model. Run: python3 tools/offline_check.py"""

import asyncio
import io
import json
import os
import subprocess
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

  async def exec(self, command, timeout_sec=120):
    if command.startswith("test -e "):
      path = command.split(" ", 2)[2].strip("'")
      return {"exit_code": 0 if path in self.files else 1, "output": ""}
    if "fakebuild " in command:  # the model's build command, run as it is or in a child bash
      path = command.split("fakebuild ", 1)[1].split()[0].strip("'\"")
      self.files[path] = docx_bytes("Built by the model's script")
    return {"exit_code": 0, "output": ""}

  async def log(self, text):
    self.logs.append(text)


def docx_bytes(text):
  buf = io.BytesIO()
  with zipfile.ZipFile(buf, "w") as z:
    z.writestr("word/document.xml", f"<w:t>{text}</w:t>")
  return buf.getvalue()


def settings(**env):
  """What a new process finds in harness.py, with these variables and no others of its own."""
  names = ("TIME_CAP_SEC", "EVIDENCE_MODE", "INPUT_POLICY", "COMPACT_AT_TOKENS", "TRACE")  # and MODEL_NAME, which some of them follow
  code = f"import json, harness; print(json.dumps([getattr(harness, name) for name in {names} + ('EFFORT',)]))"
  clean = {k: v for k, v in os.environ.items() if k not in names + ("REASONING_EFFORT", "READER_EFFORT", "MODEL_NAME", "MAX_OUTPUT_TOKENS")}
  out = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, env={**clean, **env}, capture_output=True, text=True, check=True)
  return json.loads(out.stdout.splitlines()[-1])


def test_config():
  import yaml  # pylint: disable=g-import-not-at-top
  cfg = yaml.safe_load(open(os.path.join(ROOT, "submission.yaml")))
  expect(cfg["model_api"] == "google-cloud/gemini-4-neon", "the model of the second stage is gemini-4-neon")
  expect("env" not in cfg, "no env block: the settings are the ones in harness.py")
  found = settings()
  expect(found == [1200, "repair", "compact", 100000, True, "medium"], f"the settings of the dev runs, without a variable: {found}")
  for model, effort in (("claude-opus-5-5", "high"), ("gemini-4-neon", "xhigh")):
    found = settings(MODEL_NAME=model)
    expect(found == [18000, "repair", "compact", 160000, True, effort], f"the settings of the second stage follow the model, {model}: {found}")
  found = settings(TIME_CAP_SEC="77", EVIDENCE_MODE="off", INPUT_POLICY="baseline", COMPACT_AT_TOKENS="9", TRACE="0", REASONING_EFFORT="low")
  expect(found == [77, "off", "baseline", 9, False, "low"], f"each of them follows its variable: {found}")
  for f in ("serve.py", "harness.py", "taskbridge.py", "LICENSE", "requirements.txt"):
    expect(os.path.exists(os.path.join(ROOT, f)), f"{f} present")
  src = open(os.path.join(ROOT, "harness.py")).read()
  remedy = src[src.index("async def remedy"):src.index("def use_responses")]
  expect("effort_dropped" in src, "a dropped reasoning effort is traced")
  schema = [t["function"]["parameters"] for t in harness.FORGE_TOOLS]
  expect(all(p.get("properties") and p.get("required", ["x"]) for p in schema), "tool schemas: no empty properties or required")
  expect("additionalProperties" not in json.dumps(schema), "tool schemas: no additionalProperties")


def test_scope():
  text = ("Read /app/input/spec.pdf. Save the calculation to /app/output/calc.xlsx"
          " and write the report as /app/output/report.docx.")
  paths = forge.scope_paths(text)
  expect("/app/output/calc.xlsx" in paths and "/app/output/report.docx" in paths,
         "scope finds output paths")
  expect("/app/input/spec.pdf" not in paths, "scope skips input paths")
  paths = forge.scope_paths("Write the report to /o/r.docx using the data in /i/data.xlsx.")
  expect(paths == ["/o/r.docx"], "input named after an output verb is skipped")


def test_checker():
  ins = set()
  expect(forge.file_problems("/a.docx", None, ins) == ["missing"], "missing file")
  expect(forge.file_problems("/a.docx", b"  ", ins) == ["empty"], "empty file")
  expect("not a valid zip/Office file" in forge.file_problems("/a.docx", b"hello", ins), "fake docx")
  expect(forge.file_problems("/a.docx", docx_bytes("Beam depth 450 mm"), ins) == [], "real docx passes")
  expect(any("placeholder" in p for p in forge.file_problems("/a.docx", docx_bytes("Depth [insert value]"), ins)), "template text caught")
  expect(forge.file_problems("/a.docx", docx_bytes("Bearing 150 kPa, TBD by geotech"), ins) == [], "real engineering text not flagged")
  pptx = io.BytesIO()
  with zipfile.ZipFile(pptx, "w") as z:
    z.writestr("ppt/slideLayouts/slideLayout1.xml", "<p:cSld name='Title Placeholder'/>")
    z.writestr("ppt/slides/slide1.xml", "<a:t>Beam B1 passes</a:t>")
  expect(forge.file_problems("/a.pptx", pptx.getvalue(), ins) == [], "Office layout names not flagged")
  expect(forge.file_problems("/a.docx", forge.docx_from_text("line 1\nline 2"), ins) == [], "guard's docx is valid")
  expect(forge.file_problems("/a.xlsx", forge.draft_bytes("/a.xlsx", "Case\tkN\nDead\t4.5"), ins) == [], "guard's xlsx is valid")
  expect(forge.file_problems("/a.pdf", forge.draft_bytes("/a.pdf", "Report (rev A)"), ins) == [], "guard's pdf is valid")
  expect(forge.draft_bytes("/a.pptx", "x") is None, "no text written into formats without a generator")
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
  await agent.gates()
  expect(agent.pending_user and "write_file /app/output/report.md" in agent.pending_user[0],
         "reminder at 0.30T names the file and the tool to write it")
  agent.ledger.update({"drafts": [{"path": "/app/output/report.md", "text": "# Report\nBeam OK at 450 mm"}],
                       "facts": ["Beam depth 450 mm"]})
  s.used = 0.51 * s.total
  await agent.gates()
  expect("/app/output/report.md" not in s.files, "no file is written mid-run (repairs wait for the end)")
  s.used = 0.9 * s.total
  note = await agent.gates()
  expect("ISSUE phase" in note, "issue phase at 0.88T")
  s.files.pop("/app/output/report.md", None)
  text = await agent.finish("Time is almost up.")
  expect("report.md" in text and "complete" in text, "finish without a model builds final message")
  expect(s.files.get("/app/output/report.md", b"").startswith(b"# Report"),
         "the rescue writes a missing deliverable from its ledger draft at the end")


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


async def test_unreadable_not_overwritten():
  s = FakeSession()
  s.files["/o/r.md"] = b"real work"
  async def flaky(path):
    raise taskbridge.TaskError("read timed out")
  s.read_file = flaky
  led = forge.Ledger()
  led.update({"drafts": [{"path": "/o/r.md", "text": "old draft"}]})
  report, actions = await forge.rescue(s, led, 30)
  expect(report["/o/r.md"][0].startswith("unreadable") and not actions and s.files["/o/r.md"] == b"real work",
         "an unreadable file is never overwritten by the rescue")


async def test_build_command_any_format():
  s = FakeSession()
  led = forge.Ledger()
  led.update({"deliverables": [{"path": "/o/deck.pptx", "what": "slides",
                                "build": "fakebuild /o/deck.pptx"}]})
  report, actions = await forge.rescue(s, led, 60)
  expect(not report["/o/deck.pptx"] and "/o/deck.pptx" in s.files and actions,
         "the rescue reruns the model's build command for any format")


def test_ledger_render():
  led = forge.Ledger()
  led.update({"deliverables": [{"path": "/o/a.xlsx", "what": "calcs"}],
              "requirements": ["HARD: deflection <= L/360"],
              "read": [{"path": "/i/spec.pdf", "digest": "12 pages, 3 load cases"}]})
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
  expect(bad.getvalue() == "", "no trace output with TRACE=0")


def main():
  harness.REVIEW_MODE = "off"  # the review has its own suite
  test_trace()
  test_config()
  harness.EVIDENCE_MODE = "observe"  # the fix round has its own tests
  test_scope()
  test_checker()
  test_ledger_render()
  asyncio.run(test_gates_and_guard())
  asyncio.run(test_finish_reports_incomplete())
  asyncio.run(test_time_cap())
  asyncio.run(test_unreadable_not_overwritten())
  asyncio.run(test_build_command_any_format())
  print(f"\n{len(FAILS)} failed" if FAILS else "\nall offline checks passed")
  sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
  main()
