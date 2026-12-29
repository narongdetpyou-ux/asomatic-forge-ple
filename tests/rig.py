# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""What the unit tests share: the Kaggle proxy in front of a made-up Kaggle, a
task session on this machine, and a guard that keeps every connection on it."""

import asyncio
import base64
import importlib.util
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from unittest import mock
from xml.sax.saxutils import escape

# The repository checks (main.yml) run tests/ on a bare Python: there the tests
# skip and say why. The preflight of ple-run.yml installs the packages and sets
# PLE_KIT, so a package missing there is a failure.
MISSING = [name for name in ("openai", "websockets", "yaml") if importlib.util.find_spec(name) is None]
if MISSING and not os.environ.get("PLE_KIT"):
  raise unittest.SkipTest(f"not installed: {', '.join(MISSING)} (the preflight in ple-run.yml runs these tests)")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
os.environ["MODEL_NAME"] = "gpt-oss-120b"
for name in [k for k in os.environ if k.lower() in ("http_proxy", "https_proxy", "all_proxy")]:
  del os.environ[name]

import openai  # pylint: disable=g-import-not-at-top
import bim  # pylint: disable=g-import-not-at-top
import guards  # pylint: disable=g-import-not-at-top
import harness  # pylint: disable=g-import-not-at-top
import kaggle_proxy  # pylint: disable=g-import-not-at-top
import rescue_check  # pylint: disable=g-import-not-at-top
import taskbridge  # pylint: disable=g-import-not-at-top
import websockets.asyncio.client  # pylint: disable=g-import-not-at-top
import websockets.asyncio.server  # pylint: disable=g-import-not-at-top

KEY, JUDGE_KEY = "solver-key-0123456789", "judge-key-0123456789"
DEFAULT_MODE = harness.EVIDENCE_MODE
harness.EVIDENCE_MODE = "observe"  # tests/test_evidence_run.py turns the fix round on
OUTSIDE = []  # addresses off this machine that something tried to reach
_connect = socket.socket.connect


def guarded(sock, address):
  if sock.family != socket.AF_UNIX and address[0] not in ("127.0.0.1", "::1"):
    OUTSIDE.append(address)
    raise OSError(f"tests reach nothing outside: {address}")
  return _connect(sock, address)


socket.socket.connect = guarded


def small_files():
  """The setUpModule of tests whose papers are a line or two long and whose models
  have two walls: there none of them counts as next to empty."""
  for module, name in ((guards, "THIN"), (bim, "FEW")):
    patch = mock.patch.object(module, name, 0)
    patch.start()
    unittest.addModuleCleanup(patch.stop)


class Rig:
  """The proxy on a free port, its ledger in a new folder, and the mock Kaggle."""

  def __init__(self, script=kaggle_proxy.rehearse, account=None, judge=False, folder=None, mock=None, **limits):
    self.mock = kaggle_proxy.MockKaggle(script, **(mock or {}))
    self.folder = folder or tempfile.mkdtemp(prefix="kaggle_test_")
    self.path = os.path.join(self.folder, "ledger.jsonl")
    self.ledger = kaggle_proxy.Ledger(self.path, "camp", "task-a", **limits)
    keys = {KEY: "solver", **({JUDGE_KEY: "judge"} if judge else {})}
    self.proxy = kaggle_proxy.Proxy(
        ("127.0.0.1", 0), keys, self.ledger,
        kaggle_proxy.Tokens(account or self.mock.account, self.mock.connect), self.mock.connect)
    self.url = f"http://127.0.0.1:{self.proxy.server_address[1]}/v1"
    threading.Thread(target=self.proxy.serve_forever, args=(0.05,), daemon=True).start()

  def close(self):
    self.proxy.shutdown()
    self.proxy.server_close()
    self.mock.shutdown()
    self.mock.server_close()

  def client(self, key=KEY):
    return openai.OpenAI(base_url=self.url, api_key=key, max_retries=0, timeout=30)

  def ask(self, key=KEY, model="gpt-oss-120b", **body):
    return self.client(key).chat.completions.create(
        model=model, messages=[{"role": "user", "content": "made-up question"}], max_tokens=64, **body)

  def rows(self, kind):
    return [r for r in kaggle_proxy.read_ledger(self.path) if r["ev"] == kind]

  def text(self):
    with open(self.path, encoding="utf-8") as f:
      return f.read()

  def summary(self):
    return kaggle_proxy.summarize(self.path)

  def drive(self, coroutine):
    """Runs `coroutine()` with the harness pointed at the proxy."""
    async def run():
      harness.MODEL = "gpt-oss-120b"
      async with openai.AsyncOpenAI(base_url=self.url, api_key=KEY, max_retries=0, timeout=900) as harness.client:
        return await coroutine()
    return asyncio.run(run())


def session(instruction="", total=1200.0):
  """A task session in a new folder, which the instruction calls /app."""
  work = os.path.join(tempfile.mkdtemp(prefix="kaggle_task_"), "app")
  os.makedirs(os.path.join(work, "output"))
  return rescue_check.RealSession(work, total, instruction.replace("/app/", work + "/")), work


async def cancelled_run(instruction, ready):
  """Plays the kit over the real task socket and cancels once `ready()` returns.

  Returns the closing messages, the seconds from the cancel to the first of them,
  and what the harness still asked for after the cancel.
  """
  real, work = session(instruction)
  late, closing, took = [], [], None

  async def serve(ws, msg):
    try:
      if msg["type"] == "exec":
        result = await real.exec(msg["command"], msg["timeout_sec"])
      elif msg["type"] == "read_file":
        data = await real.read_file(msg["path"])
        result = {"ok": True, "content_b64": base64.b64encode(data).decode(), "size": len(data)}
      else:
        data = base64.b64decode(msg["content_b64"])
        result = {"ok": True, "size": await real.write_file(msg["path"], data, msg["append"])}
    except (taskbridge.TaskError, taskbridge.Cancelled) as exc:
      result = {"ok": False, "error": str(exc)}
    await ws.send(json.dumps({"type": "result", "id": msg["id"], **result}))

  async def cancel(ws):
    await ready()
    real.cancelled.set()
    await ws.send('{"type": "cancel"}')
    return time.monotonic()

  handler = lambda ws: taskbridge._session(ws, harness.solve)  # pylint: disable=protected-access
  async with websockets.asyncio.server.serve(handler, "127.0.0.1", 0) as server:
    port = server.sockets[0].getsockname()[1]
    async with websockets.asyncio.client.connect(f"ws://127.0.0.1:{port}") as ws:
      await ws.send(json.dumps({"type": "task", "instruction": real.instruction, "workdir": work,
                                "limits": {"agent_timeout_sec": 1200, "exec_timeout_sec": 600}}))
      stop, asked = asyncio.ensure_future(cancel(ws)), []
      try:
        while True:
          msg = json.loads(await asyncio.wait_for(ws.recv(), 1 if closing else 30))
          if msg["type"] in ("done", "error"):
            took = took or time.monotonic() - await stop
            closing.append(msg)
          elif "id" in msg:
            if stop.done():
              late.append(msg)
            asked.append(asyncio.ensure_future(serve(ws, msg)))
      except (asyncio.TimeoutError, websockets.ConnectionClosed):
        pass  # nothing more came after the closing message
      await asyncio.gather(*asked, return_exceptions=True)
  return closing, took, late


def events(*deltas, finish="stop", usage=None, done=True):
  """An event stream: one part per delta, then the finish, the usage and [DONE]."""
  def event(choices, **more):
    return kaggle_proxy.sse({"id": "x", "object": "chat.completion.chunk", "created": 0,
                             "model": "openai/gpt-oss-120b", "choices": choices, **more})
  parts = [d if isinstance(d, (int, float)) or d is None or isinstance(d, bytes)
           else event([{"index": 0, "delta": d, "finish_reason": None}]) for d in deltas]
  if finish:
    parts.append(event([{"index": 0, "delta": {}, "finish_reason": finish}]))
  if usage:
    parts.append(event([], usage=usage))
  if done:
    parts.append(b"data: [DONE]\n\n")
  return 200, "text/event-stream", parts


def whole(text="OK", usage=None, **message):
  """An answer in one piece, as Kaggle gave on 21 Dec 2026."""
  return 200, "application/json", [json.dumps({
      "id": "x", "object": "chat.completion", "created": 0, "model": "openai/gpt-oss-120b",
      "choices": [{"index": 0, "message": {"role": "assistant", "content": text, **message}, "finish_reason": "stop"}],
      **({"usage": usage} if usage else {})}).encode()]


USAGE = {"prompt_tokens": 72, "completion_tokens": 35, "total_tokens": 107}


def workbook(sheets):
  """A made-up .xlsx. `sheets` maps each sheet's name to its rows. A cell is None,
  a number, text (an error when it starts with #) or (formula, saved value), whose
  value is None when it was never saved."""
  def cell(ref, value):
    if value is None:
      return ""
    formula = ""
    if isinstance(value, tuple):
      formula, value = f"<f>{escape(value[0])}</f>", value[1]
    if value is None:
      return f'<c r="{ref}">{formula}</c>'
    if isinstance(value, str) and value.startswith("#"):
      return f'<c r="{ref}" t="e">{formula}<v>{escape(value)}</v></c>'
    if isinstance(value, str) and formula:
      return f'<c r="{ref}" t="str">{formula}<v>{escape(value)}</v></c>'
    if isinstance(value, str):
      return f'<c r="{ref}" t="inlineStr"><is><t>{escape(value)}</t></is></c>'
    return f'<c r="{ref}">{formula}<v>{value}</v></c>'

  main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
  rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
  package = "http://schemas.openxmlformats.org/package/2006"
  spread = "application/vnd.openxmlformats-officedocument.spreadsheetml"
  parts = {f"xl/worksheets/sheet{n}.xml": f'<worksheet xmlns="{main}"><sheetData>' + "".join(
      f'<row r="{r}">' + "".join(cell(f"{chr(65 + c)}{r}", v) for c, v in enumerate(row)) + "</row>"
      for r, row in enumerate(rows, 1)) + "</sheetData></worksheet>" for n, rows in enumerate(sheets.values(), 1)}
  parts["[Content_Types].xml"] = (
      f'<Types xmlns="{package}/content-types"><Default Extension="rels" ContentType="application/'
      'vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
      f'<Override PartName="/xl/workbook.xml" ContentType="{spread}.sheet.main+xml"/>'
      + "".join(f'<Override PartName="/xl/worksheets/sheet{n}.xml" ContentType="{spread}.worksheet+xml"/>'
                for n in range(1, len(sheets) + 1)) + "</Types>")
  parts["_rels/.rels"] = (f'<Relationships xmlns="{package}/relationships"><Relationship Id="rId1" '
                          f'Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
  parts["xl/workbook.xml"] = (f'<workbook xmlns="{main}" xmlns:r="{rel}"><sheets>' + "".join(
      f'<sheet name="{escape(name)}" sheetId="{n}" r:id="rId{n}"/>' for n, name in enumerate(sheets, 1)) + "</sheets></workbook>")
  parts["xl/_rels/workbook.xml.rels"] = f'<Relationships xmlns="{package}/relationships">' + "".join(
      f'<Relationship Id="rId{n}" Type="{rel}/worksheet" Target="worksheets/sheet{n}.xml"/>'
      for n in range(1, len(sheets) + 1)) + "</Relationships>"
  return archive({name: '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' + body for name, body in parts.items()})


def archive(members):
  """A .zip of `members`: name -> text or bytes."""
  out = io.BytesIO()
  with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for name, body in members.items():
      z.writestr(name, body)
  return out.getvalue()


def extracted(files):
  """The text of made-up files (path -> bytes or text), read by the script that
  the harness runs in the task container."""
  os.makedirs(harness.forge.FORGE_DIR, exist_ok=True)
  folder = tempfile.mkdtemp(prefix="evidence_")
  where = {}
  for path, data in files.items():
    where[os.path.join(folder, path.lstrip("/"))] = path
    rescue_check.write(folder, path.lstrip("/"), data)
  out = os.path.join(folder, "extracted.json")
  subprocess.run([sys.executable, "-c", harness.EXTRACT_PY, out, folder, *where], check=True, timeout=60,
                 env={**os.environ, "FORGE_EXTRACT": "200000,600000,400000"})
  with open(out, encoding="utf-8") as f:
    return {where[path]: text for path, text in json.load(f)["files"].items()}
