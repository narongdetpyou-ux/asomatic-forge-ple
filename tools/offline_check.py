"""Offline end-to-end check of serve.py: no Docker, model, or real task needed.

It starts serve.py as a real WebSocket server, points it at a scripted
stand-in for the model (an OpenAI-compatible server on localhost), and plays
the evaluator: it sends a task, carries out the harness's requests in a
temporary folder, answers MCP requests with a small fake MCP server, and
checks what the harness did. Three scenarios: MCP tools offered directly, a
large MCP catalog reached through mcp_find and mcp_call, and a task without
MCP servers; then one or two scenarios for each design change of cycles
AF-PLE-C02 (R1, R2) and AF-PLE-C03 (R4, R5, R9, R10, R11). It also checks the
discipline routing, the read-only filter, and the agent loop's wrap-up and
grace rules with a stand-in client.

Run it from the harness folder with the packages in requirements.txt:
    python3 tools/offline_check.py
It prints one line per check and exits with 1 if any check fails. It does not
call a real model, and it does not replace `kit check` or a dev-set run.
"""

import asyncio
import base64
import importlib
import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import openai
import websockets

HERE = pathlib.Path(__file__).resolve().parent.parent  # the harness folder
MCP_URL = "http://127.0.0.1:8000/mcp/"
PROXY_VARS = ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY")
FAILED = []
EXECS = []  # every command the harness ran in the task folder
WRAP_UP_TEXT = "Time is up for this step"
MIDWAY_TEXT = "[The harness checked the plan's deliverables halfway"
SELF_CHECK_TEXT = "The independent check gave no verdict"
PROBE_HEADING = "## Environment (the harness's probe at the start)"
ZIP_CMD = (
    "mkdir -p out && python3 -c \"import zipfile; z = zipfile.ZipFile('out/package.zip', 'w');"
    " z.writestr('calc.xlsx', 'x' * 10); z.writestr('docs/memo.docx', 'y' * 20); z.close()\""
)


def check(ok, what):
  """Prints one check's outcome and remembers failures."""
  print(("PASS  " if ok else "FAIL  ") + what)
  if not ok:
    FAILED.append(what)


def free_port():
  """Returns a free TCP port on localhost."""
  with socket.socket() as s:
    s.bind(("127.0.0.1", 0))
    return s.getsockname()[1]


def text_of(message):
  """Returns a chat message's text, also when it is a list of parts."""
  content = message.get("content")
  if isinstance(content, list):
    return "".join(p.get("text", "") for p in content if isinstance(p, dict))
  return content or ""


def seat_of(messages):
  """Names the seat that sent a model request, from its system prompt."""
  system = text_of(messages[0])
  for start, seat in (
      ("You are the planning lead", "planner"),
      ("You are an expert engineer", "worker"),
      ("You are the independent checker", "verifier"),
  ):
    if system.startswith(start):
      return seat
  return "unknown"


def call(name, **args):
  return ("call", name, args)


def say(text):
  return ("text", text)


# What the stand-in model answers: scenario -> seat -> function of (number of
# its own earlier replies in this conversation, verifier round, messages).
SAVE_ASKED = "The harness cannot find"


def asked_to_save(messages):
  return any(
      m["role"] == "user" and text_of(m).startswith(SAVE_ASKED) for m in messages
  )


def empty_worker(done, rounds, m):
  """Answers empty until the harness asks for a save step, then saves."""
  if text_of(m[-1]).startswith(SAVE_ASKED):
    return call("write_file", path="out/memo.md", content="memo\n")
  if asked_to_save(m):
    return say("Summary: saved out/memo.md.")
  return say("")


def slow_worker(done, rounds, m):
  """Works until its wrap-up, then spends the save step on a slow command."""
  if text_of(m[-1]).startswith(SAVE_ASKED):
    return call("bash", command="sleep 9")
  if done == 0 or (m[-1]["role"] == "tool" and not asked_to_save(m)):
    return call("bash", command="sleep 21")
  return say("Summary: still in progress.")


def wrap_up_asked(m):
  return text_of(m[-1]).startswith(WRAP_UP_TEXT)


def sleepy_planner(done, rounds, m):
  """Explores with 2 s commands until the harness asks for the plan (R4)."""
  if wrap_up_asked(m):
    return say("Plan.\n7. Notes: memo goes to out/.\nDELIVERABLE: out/memo.md\nDISCIPLINES: civil")
  return call("bash", command="sleep 2")


def midway_worker(done, rounds, m):
  """Works with 3 s commands and writes the memo only after the midway note (R9)."""
  if wrap_up_asked(m):
    return say("Summary: out of time.")
  if m[-1]["role"] == "tool" and text_of(m[-1]).startswith("wrote"):
    return say("Summary: out/memo.md written after the harness's note.")
  if any(x["role"] == "tool" and MIDWAY_TEXT in text_of(x) for x in m):
    return call("write_file", path="out/memo.md", content="memo\n")
  return call("bash", command="sleep 3")


def inputs_worker(done, rounds, m):
  """Writes an archive, names inputs, leaves a declared template unchanged (R11)."""
  if text_of(m[-1]).startswith(SAVE_ASKED):
    return call("write_file", path="out/form.docx", content="form, filled in\n")
  if asked_to_save(m):
    return say(
        "Summary: saved ./out/form.docx; out/package.zip holds calc.xlsx and"
        " memo.docx, from templates/register.xlsx, register.xlsx and Basis.pdf."
    )
  if done == 0:
    return call("bash", command=ZIP_CMD)
  return say(
      "Summary: delivered out/package.zip with calc.xlsx and memo.docx, from"
      " templates/register.xlsx, register.xlsx and Basis.pdf."
  )


def ok_list(*items):
  """A checklist verdict that passes (cycle AF-PLE-C05, R3)."""
  return say("\n".join(f"- [OK] {i}" for i in items) + "\nVERDICT: PASS")


ASK_TEXT = "Your plan has no DELIVERABLE lines"


def forgetful_planner(done, rounds, m):
  """Leaves out the DELIVERABLE lines until the harness asks for them (R14)."""
  if any(ASK_TEXT in text_of(x) for x in m if x["role"] == "user"):
    return say("DELIVERABLE: out/memo.md\nDISCIPLINES: civil")
  return say("Plan without the lines.\nDISCIPLINES: civil")


SCRIPTS = {
    "direct": {
        "planner": lambda done, rounds, m: [
            call("bash", command="ls -la && cat notes.txt"),
            call("apps__read_email", id="7"),
            say(
                "1. Documents: notes.txt is rev B, superseded by email 7 (rev"
                " C).\n2. Deliverables: out/schedule.csv.\n**DISCIPLINES:**"
                " electrical"
            ),
        ][done],
        "worker": lambda done, rounds, m: [
            call(
                "write_file",
                path="out/schedule.csv",
                content="circuit,vd_pct\nC3,3.4\n",
            ),
            say("Summary v1: out/schedule.csv"),
            call(
                "write_file",
                path="out/schedule.csv",
                content="circuit,vd_pct\nC3,2.6\n",
            ),
            say(
                "Summary v2: out/schedule.csv; C3 voltage drop 2.6% within"
                " the 3% limit"
            ),
        ][done],
        "verifier": lambda done, rounds, m: (
            call("read_file", path="out/schedule.csv")
            if done == 0
            else say(
                "1. [HOLD] out/schedule.csv row C3: voltage drop 3.4% exceeds"
                " the 3% limit; resize the conductor."
            )
            if rounds == 1
            else ok_list("out/schedule.csv: C3 2.6 % against 3 %, margin 0.4 %, notes.txt rev C")
        ),
    },
    "catalog": {
        "planner": lambda done, rounds, m: [
            call("mcp_find", query="email"),
            call(
                "mcp_call",
                tool="apps__send_email",
                arguments={"to": "owner@example.com"},
            ),
            call("mcp_call", tool="apps__read_email", arguments={"id": "7"}),
            say("Plan without a disciplines line."),
        ][done],
        "worker": lambda done, rounds, m: say(
            "Summary: reviewed, nothing to write."
        ),
        "verifier": lambda done, rounds, m: ok_list("no deliverable asked"),
    },
    "plain": {
        "planner": lambda done, rounds, m: say(
            "Plan.\nDISCIPLINES: structural, civil"
        ),
        "worker": lambda done, rounds, m: [
            call("bash", command="mkdir -p out && echo ok > out/memo.md"),
            say("Summary: out/memo.md"),
        ][done],
        "verifier": lambda done, rounds, m: say("- [OK] out/memo.md: written\n**VERDICT: PASS**"),
    },
    "declared": {
        "planner": lambda done, rounds, m: say(
            "Plan.\nDELIVERABLE: out/memo.md\nNOT USED: exports/ (nothing asked there)\nDISCIPLINES: civil"
        ),
        "worker": lambda done, rounds, m: [
            call("write_file", path="out/memo.md", content="memo\n"),
            say("Summary: the memo is done."),
        ][done],
        "verifier": lambda done, rounds, m: ok_list("out/memo.md: written"),
    },
    "empty": {
        "planner": lambda done, rounds, m: say(
            "Plan.\n- DELIVERABLE: `out/memo.md`\nDISCIPLINES: civil"
        ),
        "worker": empty_worker,
        "verifier": lambda done, rounds, m: ok_list("out/memo.md: written"),
    },
    "slow": {
        "planner": lambda done, rounds, m: say(
            "Plan.\nDELIVERABLE: out/memo.md\nDISCIPLINES: civil"
        ),
        "worker": slow_worker,
        "verifier": lambda done, rounds, m: say(
            "1. [HOLD] out/memo.md is missing."
        ),
    },
    "midway": {
        "planner": sleepy_planner,
        "worker": midway_worker,
        "verifier": lambda done, rounds, m: ok_list("out/memo.md: written"),
    },
    "inputs": {
        "planner": lambda done, rounds, m: say(
            "Plan.\nDELIVERABLE: out/package.zip\nDELIVERABLE: out/form.docx\n"
            "DISCIPLINES: civil"
        ),
        "worker": inputs_worker,
        "verifier": lambda done, rounds, m: ok_list("out/memo.md: written"),
    },
    "asked": {
        "planner": forgetful_planner,
        "worker": lambda done, rounds, m: [
            call("write_file", path="out/memo.md", content="memo\n"),
            say("Summary: the memo is done."),
        ][done],
        "verifier": lambda done, rounds, m: ok_list("out/memo.md: written"),
    },
    "undeclared": {
        "planner": lambda done, rounds, m: say("Plan.\nDISCIPLINES: civil"),
        "worker": lambda done, rounds, m: [
            call("write_file", path="out/memo.md", content="memo\n"),
            say("Summary v1: out/memo.md"),
            say("Summary v2: I will fix it next."),
        ][done],
        "verifier": lambda done, rounds, m: (
            say("- [HOLD] out/memo.md: the value is wrong\nVERDICT: GAPS") if rounds == 1
            else ok_list("out/memo.md: written")
        ),
    },
    "gaps": {
        "planner": lambda done, rounds, m: say("Plan.\nDELIVERABLE: out/memo.md\nDISCIPLINES: civil"),
        "worker": lambda done, rounds, m: (
            call("write_file", path="out/memo.md", content="memo\n") if done == 0
            else say(f"Summary v{done}: out/memo.md is complete")
        ),
        "verifier": lambda done, rounds, m: say(
            "- [OK] out/memo.md: opens\n- [HOLD] out/memo.md: the settlement value is wrong\nVERDICT: GAPS"),
    },
    "noverdict": {
        "planner": lambda done, rounds, m: say(
            "Plan.\nDELIVERABLE: out/memo.md\nDISCIPLINES: civil"
        ),
        "worker": lambda done, rounds, m: (
            call("write_file", path="out/memo.md", content="memo\n") if done == 0
            else say(f"Summary v{done}: out/memo.md" + (", checked again" if done > 1 else ""))
        ),
        "verifier": lambda done, rounds, m: say(""),
    },
}


class Model:
  """Scripted stand-in for the model; records every request it gets."""

  def __init__(self):
    self.lock = threading.Lock()
    self.reset(None)

  def reset(self, scenario, failures=()):
    with self.lock:
      self.scenario, self.requests, self.rounds, self.count = scenario, [], 0, 0
      self.times = []
      # (status, body, headers) answered, in order, before any model reply
      self.failures = list(failures)

  def next_failure(self):
    with self.lock:
      return self.failures.pop(0) if self.failures else None

  def answer(self, body):
    messages = body["messages"]
    seat = seat_of(messages)
    done = sum(m["role"] == "assistant" for m in messages)
    with self.lock:
      self.requests.append((seat, body))
      self.times.append(time.monotonic())
      if seat == "verifier" and done == 0:
        self.rounds += 1
      self.count += 1
      rounds, n = self.rounds, self.count
    script = SCRIPTS[self.scenario][seat]
    if (seat == "planner" and ASK_TEXT in text_of(messages[-1])
        and script is not forgetful_planner):
      # R14: a scenario that does not script the request answers it with no lines
      kind, *rest = say("The task names no file to deliver.")
    else:
      kind, *rest = script(done, rounds, messages)
    if kind == "call":
      name, args = rest
      message = {
          "role": "assistant",
          "content": None,
          "tool_calls": [{
              "id": f"call_{n}",
              "type": "function",
              "function": {"name": name, "arguments": json.dumps(args)},
          }],
      }
      finish = "tool_calls"
    else:
      message, finish = {"role": "assistant", "content": rest[0]}, "stop"
    return {
        "id": f"chatcmpl-{n}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": body.get("model", ""),
        "choices": [{"index": 0, "message": message, "finish_reason": finish}],
        "usage": {
            "prompt_tokens": 100,
            "completion_tokens": 20,
            "total_tokens": 120,
        },
    }

  def seats(self, seat):
    return [body for s, body in self.requests if s == seat]


def model_handler(model):
  """Returns an HTTP handler class serving `model` as /v1/chat/completions."""

  class Handler(BaseHTTPRequestHandler):

    def do_POST(self):  # pylint: disable=invalid-name
      size = int(self.headers.get("Content-Length") or 0)
      body = json.loads(self.rfile.read(size) or b"{}")
      if not self.path.endswith("/chat/completions"):
        self.send_error(404)
        return
      failure = model.next_failure()
      status, headers = 200, {}
      if failure:
        status, answer, headers = failure
      else:
        answer = model.answer(body)
      data = json.dumps(answer).encode()
      self.send_response(status)
      for name, value in headers.items():
        self.send_header(name, value)
      self.send_header("Content-Type", "application/json")
      self.send_header("Content-Length", str(len(data)))
      self.end_headers()
      self.wfile.write(data)

    def log_message(self, *args):
      pass

  return Handler


class FakeMCP:
  """A task MCP server with four tools, or 304 for the catalog scenario."""

  def __init__(self, big):
    self.calls = []
    self.tools = [
        {
            "name": "list_files",
            "description": "List the project's files.",
            "inputSchema": {"type": "object", "properties": {}},
            "annotations": {"readOnlyHint": True},
        },
        {
            "name": "read_email",
            "description": "Read an email by its id.",
            "inputSchema": {
                "type": "object",
                "properties": {"id": {"type": "string"}},
                "required": ["id"],
            },
        },
        {
            "name": "send_email",
            "description": "Send an email.",
            "inputSchema": {
                "type": "object",
                "properties": {"to": {"type": "string"}},
            },
        },
        {
            "name": "update_sheet",
            "description": "Change a spreadsheet cell.",
            "inputSchema": {"type": "object", "properties": {}},
            "annotations": {"readOnlyHint": False},
        },
    ]
    if big:
      self.tools += [
          {
              "name": f"get_record_{i:03d}",
              "description": "Read one record of the project database. " * 4,
              "inputSchema": {
                  "type": "object",
                  "properties": {
                      "key": {
                          "type": "string",
                          "description": "The record key, from the index.",
                      }
                  },
              },
          }
          for i in range(300)
      ]

  def handle(self, raw):
    """Answers one Streamable HTTP request: (status, headers, body)."""
    msg = json.loads(raw)
    if "id" not in msg:  # a notification
      return 202, {}, b""
    method = msg.get("method")
    if method == "initialize":
      result = {
          "protocolVersion": "2025-06-18",
          "capabilities": {"tools": {}},
          "serverInfo": {"name": "fake-apps", "version": "1"},
      }
      body = json.dumps({"jsonrpc": "2.0", "id": msg["id"], "result": result})
      return (
          200,
          {"Content-Type": "application/json", "Mcp-Session-Id": "fake-1"},
          body.encode(),
      )
    if method == "tools/list":
      result = {"tools": self.tools}
    elif method == "tools/call":
      name = msg["params"]["name"]
      self.calls.append(name)
      result = {
          "content": [{
              "type": "text",
              "text": f"{name}: email 7 says use cable schedule rev C",
          }]
      }
    else:
      result = None
    answer = {"jsonrpc": "2.0", "id": msg["id"]}
    if result is None:
      answer["error"] = {"code": -32601, "message": f"no method {method}"}
    else:
      answer["result"] = result
    # answered as Server-Sent Events, to exercise that path
    return (
        200,
        {"Content-Type": "text/event-stream"},
        f"event: message\ndata: {json.dumps(answer)}\n\n".encode(),
    )


def inside(workdir, path):
  """Resolves a task path against `workdir`; refuses paths outside it."""
  p = pathlib.Path(path)
  p = (p if p.is_absolute() else workdir / p).resolve()
  if workdir.resolve() not in (p, *p.parents):
    raise ValueError(f"{path} is outside the task folder")
  return p


async def carry_out(msg, workdir, mcp):
  """Carries out one harness request and returns the result fields."""
  kind = msg["type"]
  try:
    if kind == "exec":
      EXECS.append(msg["command"])
      proc = await asyncio.create_subprocess_exec(
          "bash",
          "-c",
          msg["command"],
          cwd=workdir,
          stdout=asyncio.subprocess.PIPE,
          stderr=asyncio.subprocess.STDOUT,
      )
      out, _ = await asyncio.wait_for(proc.communicate(), 60)
      return {
          "exit_code": proc.returncode,
          "output": out.decode("utf-8", "replace"),
          "truncated": False,
          "timed_out": False,
      }
    if kind == "read_file":
      data = inside(workdir, msg["path"]).read_bytes()
      return {
          "ok": True,
          "content_b64": base64.b64encode(data).decode(),
          "size": len(data),
          "truncated": False,
      }
    if kind == "write_file":
      path = inside(workdir, msg["path"])
      path.parent.mkdir(parents=True, exist_ok=True)
      data = base64.b64decode(msg.get("content_b64") or "")
      with open(path, "ab" if msg.get("append") else "wb") as f:
        f.write(data)
      return {"ok": True, "size": len(data)}
    if kind == "http":
      if mcp is None or not msg.get("url", "").startswith(MCP_URL):
        return {"ok": False, "error": "not one of the task's MCP servers"}
      status, headers, body = mcp.handle(
          base64.b64decode(msg.get("body_b64") or "")
      )
      return {
          "ok": True,
          "status": status,
          "headers": headers,
          "body_b64": base64.b64encode(body).decode(),
          "truncated": False,
      }
    return {"ok": False, "error": f"unknown request {kind}"}
  except (OSError, ValueError, KeyError) as exc:
    return {"ok": False, "error": str(exc)}


async def evaluate(port, workdir, mcp, instruction, timeout=900):
  """Plays the evaluator for one task; returns the last message and the logs."""
  task = {
      "type": "task",
      "protocol": 1,
      "session": "offline-check",
      "instruction": instruction,
      "workdir": str(workdir),
      "limits": {
          "agent_timeout_sec": timeout,
          "exec_timeout_sec": 120,
          "max_output_bytes": 100000,
          "max_write_bytes": 10000000,
      },
      "mcp_servers": (
          [{"name": "apps", "url": MCP_URL, "transport": "streamable-http"}]
          if mcp
          else []
      ),
  }
  logs = []
  async with websockets.connect(
      f"ws://127.0.0.1:{port}",
      max_size=16 * 2**20,
      ping_interval=None,
      proxy=None,
  ) as ws:
    await ws.send(json.dumps(task))
    while True:
      msg = json.loads(await asyncio.wait_for(ws.recv(), 120))
      kind = msg.get("type")
      if kind == "log":
        logs.append(msg.get("text", ""))
      elif kind in ("done", "error"):
        return msg, logs
      elif kind != "usage":
        result = await carry_out(msg, workdir, mcp)
        await ws.send(json.dumps({"type": "result", "id": msg["id"], **result}))


def tool_names(body):
  return {t["function"]["name"] for t in body.get("tools") or []}


def tool_results(body):
  return [m["content"] for m in body["messages"] if m["role"] == "tool"]


async def scenarios(model, port):
  """Runs the three scenarios and checks each one."""
  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    (work / "notes.txt").write_text("Cable schedule rev B\n")
    mcp = FakeMCP(big=False)
    model.reset("direct")
    final, logs = await evaluate(
        port, work, mcp, "Size the cables. Deliver out/schedule.csv."
    )
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    look = {"bash", "read_file", "apps__list_files", "apps__read_email"}
    print("-- MCP tools offered directly --")
    check(
        (len(planner), len(worker), len(verifier)) == (4, 4, 4),
        "4 planner (one asks for the missing DELIVERABLE lines, R14), 4 worker and 4 verifier model calls",
    )
    check(final.get("type") == "done", "the task ends with done")
    check(
        final.get("final_message", "").startswith("Summary v2"),
        "the final message is the summary after the fix round",
    )
    check(
        "2.6" in (work / "out/schedule.csv").read_text(),
        "the fix round rewrote the deliverable",
    )
    check(
        "changed no deliverable" not in final.get("final_message", ""),
        "a fix round that changed the deliverable keeps its own summary (R12)",
    )
    check(
        all(tool_names(b) == look for b in planner + verifier if "tools" in b)
        and [i for i, b in enumerate(planner) if "tools" not in b] == [len(planner) - 1],
        "planner and verifier get only read-only tools; the R14 request offers none",
    )
    check(
        tool_names(worker[0]) == look | {
            "write_file", "apps__send_email", "apps__update_sheet"
        },
        "the worker gets every tool",
    )
    check(
        "offers its own tools" in text_of(planner[0]["messages"][0]),
        "the planner is told about the task's tools",
    )
    system = text_of(worker[0]["messages"][0])
    check(
        "- Electrical:" in system
        and "- Structural:" not in system
        and "- Codes:" in system,
        "the worker gets the electrical notes and the common notes only",
    )
    first = text_of(verifier[0]["messages"][1])
    check(
        "## The engineer's summary\nSummary v1" in first
        and "bytes to" not in first,
        "the verifier sees the summary but not the worker's tool results",
    )
    check(
        any(
            text_of(m).startswith("An independent checker") and "[HOLD]"
            in text_of(m)
            for m in worker[-1]["messages"]
        ),
        "the verifier's [HOLD] gap goes back to the worker",
    )
    check(model.rounds == 2, "a second check passes after the fix")
    check(mcp.calls == ["read_email"], "the planner read the email via MCP")
    check("disciplines: electrical" in logs, "the log names the disciplines")

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    mcp = FakeMCP(big=True)
    model.reset("catalog")
    final, logs = await evaluate(port, work, mcp, "Review the project.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- a large MCP catalog --")
    check(
        (len(planner), len(worker), len(verifier)) == (5, 1, 1),
        "5 planner (one asks for the missing DELIVERABLE lines, R14), 1 worker and 1 verifier model calls",
    )
    check(
        final.get("final_message") == "Summary: reviewed, nothing to write.",
        "the task ends with the worker's summary",
    )
    check(
        tool_names(planner[0]) == {"bash", "read_file", "mcp_find", "mcp_call"},
        "the planner reaches the catalog through mcp_find and mcp_call",
    )
    system = text_of(planner[0]["messages"][0])
    check(
        "apps__read_email" in system
        and "apps__send_email" not in system
        and "apps__update_sheet" not in system,
        "the planner's catalog leaves out tools that change things",
    )
    check(
        "apps__send_email" in text_of(worker[0]["messages"][0]),
        "the worker's catalog has every tool",
    )
    results = tool_results(planner[-1])
    check(
        "apps__read_email" in results[0] and "apps__send_email" not in results[0],
        "mcp_find finds only open tools",
    )
    check(
        "is open to you" in results[1],
        "mcp_call refuses a tool that changes things to the planner",
    )
    check(mcp.calls == ["read_email"], "only the email read reached the server")
    check(
        "disciplines: structural, civil, electrical, mechanical" in logs,
        "a plan without a DISCIPLINES line gets all four",
    )
    check(
        all(
            f"- {d}:" in text_of(worker[0]["messages"][0])
            for d in ("Structural", "Civil", "Electrical", "Mechanical")
        ),
        "the worker then gets all four discipline notes",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("plain")
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- a task without MCP servers --")
    check(
        (len(planner), len(worker), len(verifier)) == (2, 2, 1),
        "2 planner (one asks for the missing DELIVERABLE lines, R14), 2 worker and 1 verifier model calls",
    )
    check(
        final.get("final_message", "").startswith("Summary: out/memo.md")
        and (work / "out/memo.md").exists(),
        "the worker's file and summary come through",
    )
    check(
        tool_names(planner[0]) == {"bash", "read_file"}
        and tool_names(worker[0]) == {"bash", "read_file", "write_file"},
        "only the built-in tools are offered",
    )
    check(
        "offers its own tools" not in text_of(planner[0]["messages"][0]),
        "no MCP note in the prompt",
    )
    system = text_of(worker[0]["messages"][0])
    check(
        "- Structural:" in system
        and "- Civil:" in system
        and "- Electrical:" not in system,
        "structural and civil notes for a structural and civil plan",
    )
    check(model.rounds == 1, "a checklist with **VERDICT: PASS** ends the checking after one round (R3)")

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("plain", [(402, IN_FLIGHT_BODY, {"Retry-After": "1"})])
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- OpenRouter's in-flight budget is full once --")
    check(
        final.get("final_message", "").startswith("Summary: out/memo.md")
        and (len(planner), len(worker), len(verifier)) == (2, 2, 1),
        "the run waits, retries and ends as without the 402",
    )
    check(
        any("in-flight budget is full; again in 1 s" in line for line in logs),
        "the wait follows the answer's Retry-After",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("declared")
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- a declared deliverable, written (R1) --")
    message = final.get("final_message", "")
    check(
        len(worker) == 2 and not any(asked_to_save(b["messages"]) for b in worker),
        "no save step when the declared deliverable is there",
    )
    check(
        message.startswith("Summary: the memo is done.")
        and "## Deliverables as the harness found them\n- out/memo.md: present"
        " (5 bytes)" in message,
        "the answer carries the harness's own listing",
    )
    check(
        "- out/memo.md: present" in text_of(verifier[0]["messages"][1]),
        "the verifier gets the listing",
    )
    check(
        "## Output folders the plan leaves empty\n- exports/ (nothing asked there)" in text_of(verifier[0]["messages"][1]),
        "the verifier sees the output folders the plan leaves empty (C05)",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("empty")
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- an empty summary with the deliverable missing (R1) --")
    asked = [b for b in worker if text_of(b["messages"][-1]).startswith(SAVE_ASKED)]
    check(
        len(asked) == 1 and "- out/memo.md" in text_of(asked[0]["messages"][-1]),
        "one save step names the missing declared deliverable",
    )
    check((work / "out/memo.md").is_file(), "the save step wrote it")
    check(
        "- out/memo.md: present" in final.get("final_message", ""),
        "the answer lists it as present",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("slow")
    began = time.monotonic()
    final, logs = await evaluate(
        port, work, None, "Write out/memo.md.", timeout=60
    )
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- a slow save step near the deadline (R2) --")
    check(
        any(text_of(b["messages"][-1]).startswith(SAVE_ASKED) for b in worker),
        "the save step starts after the worker's wrap-up",
    )
    check(len(verifier) >= 1, "the check still runs while the deliverable is missing")
    check(
        final.get("type") == "done"
        and "- out/memo.md: missing" in final.get("final_message", ""),
        "the run ends with an answer that lists the deliverable as missing",
    )
    check(time.monotonic() - began < 75, "the run keeps to its 60 s budget")
    wrap_ups = [b for _, b in model.requests if text_of(b["messages"][-1]).startswith(WRAP_UP_TEXT)]
    check(
        wrap_ups and all("tools" not in b and "tool_choice" not in b for b in wrap_ups),
        f"no wrap-up request offers tools ({len(wrap_ups)} wrap-ups) (R10)",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("midway")
    EXECS.clear()
    began = time.monotonic()
    final, logs = await evaluate(port, work, None, "Write out/memo.md.", timeout=60)
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- the plan within its share, one probe, a check halfway (R4, R5, R9) --")
    asked_plan = [t for (seat, b), t in zip(model.requests, model.times)
                  if seat == "planner" and wrap_up_asked(b["messages"])]
    check(
        len(asked_plan) == 1 and asked_plan[0] - began <= 6.0,
        "the plan is asked for within the planner's 10 % share"
        f" ({asked_plan[0] - began:.1f} s of 60 s)" if asked_plan else
        "the plan is asked for within the planner's 10 % share (not asked)",
    )
    check(
        sum("start_epoch" in c for c in EXECS) == 1,
        "the harness probes the environment once",
    )
    firsts = [b[0]["messages"][1] for b in (planner, worker, verifier) if b]
    check(
        len(firsts) == 3
        and all(PROBE_HEADING in text_of(m) and "python modules that import" in text_of(m)
                for m in firsts),
        "planner, worker and verifier each get the probe in their first message",
    )
    notes = [x for b in worker for x in b["messages"]
             if x["role"] == "tool" and MIDWAY_TEXT in text_of(x)]
    check(
        notes and "out/memo.md" in text_of(notes[0]) and "smallest valid version" in text_of(notes[0]),
        "the check halfway names the unwritten deliverable and asks for the smallest valid version (R13)",
    )
    check(
        all(text_of(m).startswith("Note from the harness: these Python modules do not import")
            for m in firsts),
        "each seat's first message starts with the modules that do not import (R5)",
    )
    check(
        (work / "out/memo.md").is_file()
        and not any(asked_to_save(b["messages"]) for b in worker),
        "the worker wrote it after the note, so no save step was needed",
    )
    check(
        final.get("final_message", "").startswith("Summary: out/memo.md written"),
        "the run ends with the worker's summary",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    (work / "templates").mkdir()
    (work / "out").mkdir()
    (work / "templates/register.xlsx").write_text("register template\n")
    (work / "out/form.docx").write_text("form template\n")
    old = time.time() - 3600
    for name in ("templates/register.xlsx", "out/form.docx"):
      os.utime(work / name, (old, old))
    model.reset("inputs")
    final, logs = await evaluate(port, work, None, "Deliver out/package.zip and out/form.docx.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- inputs, an unchanged template, an archive's members (R11) --")
    asked = [b for b in worker if text_of(b["messages"][-1]).startswith(SAVE_ASKED)]
    note = text_of(asked[0]["messages"][-1]) if asked else ""
    check(
        len(asked) == 1 and "- out/form.docx" in note and "out/package.zip" not in note,
        "a declared path still holding its template gets a save step",
    )
    listing = text_of(verifier[0]["messages"][1]) if verifier else ""
    # the listing section alone: the probe after it names the input files too
    listing = listing.split("## Deliverables as the harness found them")[-1].split("\n## ")[0]
    check(
        "- out/package.zip: present" in listing and "- out/form.docx: present" in listing,
        "the verifier's listing has both declared deliverables as present",
    )
    check(listing.count("form.docx") == 1,
          "a file named two ways (./out/form.docx) is listed once")
    check(
        "- calc.xlsx (inside out/package.zip): present (10 bytes)" in listing
        and "- docs/memo.docx (inside out/package.zip): present (20 bytes)" in listing,
        "files the summary names are found as members of the declared archive",
    )
    check(
        "register.xlsx" not in listing and "Basis.pdf" not in listing,
        "inputs and names found nowhere else stay out of the listing",
    )
    check(
        "register.xlsx" not in final.get("final_message", "").split("## Deliverables")[-1],
        "the answer's listing leaves the inputs out too",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("asked")
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- a plan without DELIVERABLE lines is asked for them (R14) --")
    check(
        len(planner) == 2 and ASK_TEXT in text_of(planner[1]["messages"][-1])
        and "tools" not in planner[1]
        and not any("Time is up" in text_of(x) for x in planner[1]["messages"]),
        "the planner is asked once, without tools, for the missing lines",
    )
    check(
        "DELIVERABLE: out/memo.md" in text_of(worker[0]["messages"][1])
        and "- out/memo.md: present" in text_of(verifier[0]["messages"][1]),
        "the lines reach the worker's plan, and the path is checked as declared",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("undeclared")
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- nothing declared: R12 falls back to the files the listing found --")
    message = final.get("final_message", "")
    check(
        len(planner) == 2 and message.startswith("Summary v1") and "changed no deliverable" in message,
        "a fix round that changes no listed file keeps the summary from before it",
    )

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("gaps")
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    print("-- the answer names the check's open items (C05 second review, S2) --")
    message = final.get("final_message", "")
    check("Open items from the harness's last independent check" in message
          and "[HOLD] out/memo.md: the settlement value is wrong" in message and "[OK]" not in message,
          "a GAPS verdict's gap lines reach the final answer, its [OK] lines do not")

  with tempfile.TemporaryDirectory() as tmp:
    work = pathlib.Path(tmp)
    model.reset("noverdict")
    final, logs = await evaluate(port, work, None, "Write out/memo.md.")
    planner, worker, verifier = (model.seats(s) for s in DIRECTED)
    print("-- an empty verdict is no verdict (R10) --")
    asked = [b for b in worker if text_of(b["messages"][-1]).startswith(SELF_CHECK_TEXT)]
    started = sum(len(b["messages"]) == 2 for b in verifier)  # a fresh check
    check(started == 4 and len(asked) == 4,
          "each empty verdict leads to a self-check round, not a pass, while time allows (up to the cap of 4)")
    message = final.get("final_message", "")
    check(
        message.startswith("Summary v1") and "changed no deliverable" in message,
        "rounds that write nothing keep the summary from before them, and the answer says so (R12)",
    )


DIRECTED = ("planner", "worker", "verifier")
# OpenRouter's answer when a request's hold does not fit the in-flight budget
IN_FLIGHT_BODY = {"error": {
    "message": "This request would exceed your available credits given your"
               " current in-flight requests. Retry after in-flight requests"
               " settle, or add credits.",
    "code": 402,
    "metadata": {"reason": "in_flight_budget_exhausted",
                 "limit_source": "openrouter_in_flight_budget",
                 "headers": {"Retry-After": "1"}},
}}


async def throttle_checks(serve):
  """Checks recover() on throttles: waits, and when a test run stops its clock."""

  class Failed(Exception):

    def __init__(self, status, text):
      super().__init__(text)
      self.status_code = status

  class Session:
    """The parts of a taskbridge.Session that recover() uses."""

    def __init__(self, left):
      self.deadline, self.lines = time.monotonic() + left, []

    def time_left(self):
      return self.deadline - time.monotonic()

    async def log(self, text):
      self.lines.append(text)

  slept = []

  async def no_sleep(seconds):
    slept.append(seconds)

  in_flight = "Error code: 402 - " + json.dumps({"error": {
      **IN_FLIGHT_BODY["error"],
      "metadata": {**IN_FLIGHT_BODY["error"]["metadata"], "headers": {"Retry-After": "120"}}}})
  saved = serve.TIME_CAP_SEC, serve.PAUSE_MAX_SEC, serve.asyncio.sleep
  serve.asyncio.sleep = no_sleep
  try:
    async def case(status, text, cap, pause_max, hard=10000.0):
      serve.TIME_CAP_SEC, serve.PAUSE_MAX_SEC = cap, pause_max
      session = Session(1000)
      serve._PAUSE["used"], serve._PAUSE["hard"] = 0.0, session.deadline + hard
      before, slept[:] = session.deadline, []
      again = await serve.recover(
          session, [], Failed(status, text), iter(serve.RETRY_WAITS), 100)
      return again, round(session.deadline - before), list(slept), " ".join(session.lines)

    again, moved, waits, log = await case(402, in_flight, 600, 300)
    check(again and moved == 120 and waits == [120] and "clock is stopped" in log,
          "in-flight 402: waits its Retry-After, the test run's clock stopped")
    again, moved, waits, _ = await case(402, in_flight, 600, 100)
    check(again and moved == 0 and waits == [120],
          "past PAUSE_MAX_SEC the wait counts against the time limit")
    again, moved, waits, _ = await case(402, in_flight, 0, 300)
    check(again and moved == 0 and waits == [120], "without a test cap the clock runs on")
    again, moved, _, _ = await case(402, in_flight, 600, 300, hard=60)
    check(again and moved == 0, "the task's own time limit is never passed")
    again, moved, waits, _ = await case(
        402, "Error code: 402 - given your current in-flight requests", 600, 300)
    check(again and waits == [serve.IN_FLIGHT_WAIT], "no Retry-After: waits IN_FLIGHT_WAIT")
    again, moved, waits, _ = await case(429, "Error code: 429 - rate limited", 600, 300)
    check(again and moved == serve.RETRY_WAITS[0] and waits == [serve.RETRY_WAITS[0]],
          "429: the retry wait stops the test run's clock too")
    again, _, waits, _ = await case(
        402, "Error code: 402 - {'metadata': {'limit_source': 'openrouter_credits'}}", 600, 300)
    check(not again and not waits, "a 402 for a balance that cannot pay ends the step")
  finally:
    serve.TIME_CAP_SEC, serve.PAUSE_MAX_SEC, serve.asyncio.sleep = saved
    serve._PAUSE["used"], serve._PAUSE["hard"] = 0.0, None


async def agent_checks(serve):
  """Checks the agent loop's wrap-up and grace rules with a stand-in client."""
  try:  # the HTTP package the installed openai SDK builds its errors on
    import httpx2 as httpx
  except ImportError:
    import httpx
  from openai.types.chat import ChatCompletion

  def reply(content=None, calls=()):
    message = {"role": "assistant", "content": content}
    if calls:
      message["tool_calls"] = [
          {"id": f"c{i}", "type": "function",
           "function": {"name": name, "arguments": json.dumps(args)}}
          for i, (name, args) in enumerate(calls)
      ]
    return ChatCompletion.model_validate({
        "id": "x", "object": "chat.completion", "created": 0, "model": "m",
        "choices": [{"index": 0, "message": message,
                     "finish_reason": "tool_calls" if calls else "stop"}],
    })

  class Completions:
    def __init__(self, plan):
      self.plan, self.requests = list(plan), []

    async def create(self, **request):
      self.requests.append(request)
      delay, outcome = self.plan.pop(0)
      await asyncio.sleep(delay)
      if isinstance(outcome, Exception):
        raise outcome
      return outcome

  class Session:
    def __init__(self, left):
      self.deadline, self.final_message, self.writes = time.monotonic() + left, "", []
      self.workdir = "/tmp"

    def time_left(self):
      return self.deadline - time.monotonic()

    async def log(self, text):
      pass

    async def usage(self, *args):
      pass

    async def write_file(self, path, content):
      self.writes.append(path)
      return len(content)

  async def run(plan, left, until, grace=0):
    completions = Completions(plan)
    saved = serve.client
    serve.client = type("C", (), {"chat": type("Ch", (), {"completions": completions})})()
    try:
      session = Session(left)
      messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "u"}]
      text = await serve.agent(session, messages, serve.TOOLS, until, grace=grace)
      return text, completions.requests, session.writes, messages
    finally:
      serve.client = saved

  write = reply(calls=[("write_file", {"path": "out/a.md", "content": "a"})])
  text, requests, writes, _ = await run([(1.2, write)], 10, 9.5, grace=1.5)
  check(
      writes == ["out/a.md"] and len(requests) == 1 and text == "",
      "a call in flight at the line finishes in its grace; its write runs (R9)",
  )
  text, requests, writes, _ = await run([(1.2, write), (0, reply("Answer"))], 10, 9.5)
  check(
      writes == [] and len(requests) == 2 and text == "Answer",
      "without grace the same call is stopped at the line",
  )
  check(
      "tools" not in requests[1] and "tool_choice" not in requests[1],
      "the wrap-up request offers no tools (R10)",
  )
  text, requests, _, messages = await run([(0, reply("")), (0, reply("Answer"))], 10, 20)
  check(
      text == "Answer" and len(requests) == 2
      and text_of(requests[1]["messages"][-1]) == serve.WRAP_UP_AGAIN["content"]
      and all("tools" not in r for r in requests),
      "an empty wrap-up answer is asked for once more, without tools (R10)",
  )
  text, requests, _, _ = await run([(0, reply("")), (0, reply(""))], 10, 20)
  check(text == "" and len(requests) == 2, "and only once")
  stray = reply("I will now fix it.", calls=[("bash", {"command": "true"})])
  text, requests, writes, messages = await run([(0, stray), (0, reply("Summary"))], 10, 20)
  check(
      text == "Summary" and len(requests) == 2 and not writes
      and text_of(requests[1]["messages"][-1]) == serve.WRAP_UP_NO_TOOLS["content"],
      "a tool call returned to a wrap-up without tools is not run, and the text is asked again (R12)",
  )
  refused = openai.BadRequestError(
      "Error code: 400 - Requests which include tool_use or tool_result blocks must define tools.",
      response=httpx.Response(400, request=httpx.Request("POST", "http://x")), body=None)
  try:
    text, requests, _, _ = await run([(0, refused), (0, reply("Answer"))], 10, 20)
    check(
        text == "Answer" and requests[1].get("tool_choice") == "none"
        and requests[1].get("tools") and serve._WRAP_TOOLS["needed"],
        "an API that refuses a wrap-up without tools gets them with tool_choice none",
    )
  finally:
    serve._WRAP_TOOLS["needed"] = False
  for verdict, expected in (("PASS", False), ("**Pass.**", False), ("", False), ("  \n", False),
                            ("1. [HOLD] x", False), ("- [OK] a: 2 < 3\nVERDICT: PASS", True),
                            ("- [OK] a\n- [REVIEW] b\n**Verdict: pass**", True),
                            ("- [OK] a\n- [HOLD] b\nVERDICT: PASS", False),
                            ("- [OK] a\nVERDICT: GAPS", False), ("VERDICT: PASS", False)):
    check(serve.passed(verdict) == expected, f"passed({verdict!r}) is {expected} (R3, R10)")
  for verdict, expected in (("- [OK] a: holds\n**Final verdict: PASS**", True),
                            ("- [OK] a\n- [HOLD] b\nOverall verdict: GAPS", False)):
    check(serve.passed(verdict) == expected, f"passed({verdict!r}) is {expected} (a final or overall verdict line)")
  check(not serve.has_gaps("PASS") and serve.has_gaps("- [REVIEW] b"),
        "a bare PASS names no gap, so it leads to a self-check, not a fix (R3)")
  # R6 (C05): with three calls of about 1 s, a call is not started 0.5 s before the line
  quick = reply(calls=[("write_file", {"path": "out/q.md", "content": "q"})])
  text, requests, writes, _ = await run([(1.0, quick), (1.0, quick), (1.0, quick), (0, reply("Done"))], 10, 6.5)
  check(
      len(requests) == 4 and "tools" not in requests[3] and text == "Done",
      "after three 1 s calls, no call starts with 0.5 s to the line: the wrap-up starts early (R6)",
  )


def unit_checks():
  """Checks the routing and the read-only filter directly."""
  os.environ.setdefault("MODEL_NAME", "claude-opus-5-5")
  os.environ.setdefault("OPENAI_API_KEY", "offline-check")
  sys.path.insert(0, str(HERE))
  serve = importlib.import_module("serve")
  print("-- discipline routing --")
  for plan, expected in (
      ("x\nDISCIPLINES: electrical, mechanical", ["electrical", "mechanical"]),
      ("**Disciplines:** Structural", ["structural"]),
      ("DISCIPLINES (governing): civil / geotechnical", ["civil"]),
      ("DISCIPLINES: civil\nmore\nDISCIPLINES: power", ["electrical"]),
      ("no such line", list(serve.DISCIPLINES)),
      ("DISCIPLINES: none", list(serve.DISCIPLINES)),
  ):
    check(serve.disciplines(plan) == expected, f"{plan!r} -> {expected}")
  print("-- read-only filter --")
  for spec, expected in (
      ({"name": "read_email"}, False),
      ({"name": "sendEmail"}, True),
      ({"name": "list_drafts"}, False),
      ({"name": "export_pdf"}, True),
      ({"name": "update_cell", "annotations": {"readOnlyHint": True}}, False),
      ({"name": "get_file", "annotations": {"readOnlyHint": False}}, True),
  ):
    check(
        serve.changes_things(spec) == expected,
        f"{spec['name']} changes things: {expected}",
    )
  print("-- open items (C05 second review, S2) --")
  items = serve.open_items("- [OK] a\n- [HOLD] b\n- [REVIEW] " + "c" * 400 + "\nVERDICT: GAPS")
  check(len(items) == 2 and items[0] == "- [HOLD] b" and items[1].endswith(" ...") and len(items[1]) == 304,
        "open_items keeps the gap lines only, each cut at 300 characters")
  check(serve.open_items("- [OK] a\nVERDICT: PASS") == [], "a passing checklist has no open items")
  print("-- binary files and typographic paths (cycle AF-PLE-C05) --")
  for data, expected in ((b"%PDF-1.7\n", "PDF"), (b"PK\x03\x04rest", "zip container"),
                         (b"abc\x00def", "binary data"), ("plain text, ünïcode".encode(), None)):
    kind = serve.binary_kind(data)
    check((kind or "").startswith(expected) if expected else kind is None,
          f"binary_kind({data[:8]!r}) is {expected}")

  class Files:
    workdir = "/tmp"

    async def read_file(self, path):
      return {"a.xlsx": b"PK\x03\x04" + bytes(range(256)) * 40, "b.md": b"# notes\n"}[path]

  text = asyncio.run(serve.run_tool(Files(), {"name": "read_file", "arguments": '{"path": "a.xlsx"}'}, {}))
  check(text.startswith("a.xlsx is a binary file (zip container") and len(text) < 400,
        "read_file names a binary file instead of returning its bytes")
  huge = {f"tool{i}": ("srv", {"name": f"tool{i}", "description": "x", "inputSchema": {"p": "y" * 30000}})
          for i in range(2)}
  text = asyncio.run(serve.run_tool(Files(), {"name": "mcp_find", "arguments": '{"query": "tool0"}'}, huge))
  check(len(text) <= serve.RESULT_CHARS + 150, f"an MCP search result is cut like the others ({len(text)} characters)")
  text = asyncio.run(serve.run_tool(Files(), {"name": "read_file", "arguments": '{"path": "b.md"}'}, {}))
  check(text == "# notes\n", "read_file returns a text file as it is")
  check("/out/memo\u2011v1\u202fa.md".translate(serve.PLAIN) == "/out/memo-v1 a.md",
        "typographic hyphens and spaces in a declared path become plain ones")
  print("-- model API throttles --")
  asyncio.run(throttle_checks(serve))
  print("-- the agent loop's wrap-up and grace --")
  asyncio.run(agent_checks(serve))


def main():
  unit_checks()
  model = Model()
  model_port, serve_port = free_port(), free_port()
  httpd = ThreadingHTTPServer(("127.0.0.1", model_port), model_handler(model))
  threading.Thread(target=httpd.serve_forever, daemon=True).start()
  env = {
      k: v
      for k, v in os.environ.items()
      if k.upper() not in PROXY_VARS
  }
  env.update(
      PORT=str(serve_port),
      MODEL_NAME="claude-opus-5-5",
      MODEL_API="google-cloud/claude-opus-5-5",
      OPENAI_BASE_URL=f"http://127.0.0.1:{model_port}/v1",
      OPENAI_API_KEY="offline-check",
      NO_PROXY="127.0.0.1,localhost",
  )
  log = tempfile.NamedTemporaryFile("w+", suffix=".log", delete=False)
  server = subprocess.Popen(
      [sys.executable, str(HERE / "serve.py")],
      cwd=HERE,
      env=env,
      stdout=log,
      stderr=subprocess.STDOUT,
  )
  try:
    for _ in range(100):
      with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", serve_port)) == 0:
          break
      time.sleep(0.1)
    asyncio.run(scenarios(model, serve_port))
  finally:
    server.terminate()
    server.wait(10)
    httpd.shutdown()
  if os.environ.get("TRACE") == "1":
    log.flush()
    with open(log.name, encoding="utf-8") as lines:
      events = [json.loads(l[6:]) for l in lines if l.startswith("TRACE ")]
    kinds = {e.get("ev") for e in events}
    check(events and all(isinstance(e.get("t"), (int, float)) for e in events),
          "TRACE=1 prints one JSON event per line")
    wanted = {"start", "probe", "prompt", "stage", "call", "tool", "plan", "summary", "verdict",
              "deliverables", "midway", "round_print", "unchanged_round", "skip_fix", "end",
              "outputs", "deliverables_asked", "rounds_end"}
    check(wanted <= kinds, f"the trace has every kind of event (missing: {sorted(wanted - kinds)})")
    prompts = [e for e in events if e.get("ev") == "prompt"]
    check(prompts and all(e.get("env") and e.get("note") and e.get("env_hash") for e in prompts),
          f"every seat's first message carries the probe and its note ({len(prompts)} prompts) (K5)")
    probes = [e for e in events if e.get("ev") == "probe"]
    check(probes and all(e.get("output_folders") is True and isinstance(e.get("folders"), int)
                         for e in probes),
          "the probe looks for output folders and the trace counts them")
    outputs = [e for e in events if e.get("ev") == "outputs"]
    check(outputs and any(e.get("not_used") for e in outputs),
          "the trace counts the plan's DELIVERABLE and NOT USED lines")
    asked = [e for e in events if e.get("ev") == "deliverables_asked"]
    check(any(e.get("found") for e in asked), "the trace records the request for missing DELIVERABLE lines (R14)")
    verdicts = [e for e in events if e.get("ev") == "verdict"]
    check(verdicts and all({"ok_lines", "gap_lines", "verdict_line", "no_verdict"} <= set(e) for e in verdicts),
          "every verdict event counts its checklist lines (R3)")
    ends = [e for e in events if e.get("ev") == "rounds_end"]
    reasons = {"passed", "no time for a check", "no time for a fix", "round cap"}
    check(ends and {e.get("reason") for e in ends} <= reasons and "round cap" in {e.get("reason") for e in ends},
          "the trace says why the check-and-fix rounds ended (C04 second review, S2)")
    plans = [e for e in events if e.get("ev") == "plan"]
    check(plans and all(isinstance(e.get("words"), int) for e in plans), "the plan event counts words (K5)")
    print(f"the trace is in {log.name}")
  print(f"\n{len(FAILED)} failed" if FAILED else "\nall checks passed")
  if FAILED:
    print(f"serve.py's output is in {log.name}")
  sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
  main()
