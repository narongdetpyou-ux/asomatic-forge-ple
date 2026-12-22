# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""What the unit tests share: the Kaggle proxy in front of a made-up Kaggle, a
task session on this machine, and a guard that keeps every connection on it."""

import asyncio
import base64
import importlib.util
import json
import os
import socket
import sys
import tempfile
import threading
import time
import unittest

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
import harness  # pylint: disable=g-import-not-at-top
import kaggle_proxy  # pylint: disable=g-import-not-at-top
import rescue_check  # pylint: disable=g-import-not-at-top
import taskbridge  # pylint: disable=g-import-not-at-top
import websockets.asyncio.client  # pylint: disable=g-import-not-at-top
import websockets.asyncio.server  # pylint: disable=g-import-not-at-top

KEY, JUDGE_KEY = "solver-key-0123456789", "judge-key-0123456789"
OUTSIDE = []  # addresses off this machine that something tried to reach
_connect = socket.socket.connect


def guarded(sock, address):
  if sock.family != socket.AF_UNIX and address[0] not in ("127.0.0.1", "::1"):
    OUTSIDE.append(address)
    raise OSError(f"tests reach nothing outside: {address}")
  return _connect(sock, address)


socket.socket.connect = guarded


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
