# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Offline checks of the D1-D3 fixes (fix_strategy_v3, tests O1-O21) with real
bash in a temporary folder and a scripted model: no Docker, no model, no cost.

Run: python3 tools/rescue_check.py
"""

import asyncio
import base64
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import signal
import sys
import tempfile
import time
import types
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("MODEL_NAME", "gemini-3.8-flash")

try:
  import httpx  # pylint: disable=g-import-not-at-top
except ImportError:  # newer openai releases ship it as httpx2
  import httpx2 as httpx  # pylint: disable=g-import-not-at-top
import openai  # pylint: disable=g-import-not-at-top
import forge  # pylint: disable=g-import-not-at-top
import harness  # pylint: disable=g-import-not-at-top
import taskbridge  # pylint: disable=g-import-not-at-top

FAILS: list[str] = []
EVENTS: list[dict] = []
DIRS: list[str] = []


def expect(cond, what):
  print(("ok   " if cond else "FAIL ") + what, flush=True)
  if not cond:
    FAILS.append(what)


def record(event, **fields):
  EVENTS.append({"ev": event, "at": time.monotonic(), **fields})


harness.trace = record


def events(name, **match):
  return [e for e in EVENTS if e["ev"] == name and all(e.get(k) == v for k, v in match.items())]


class RealSession:
  """A task session on this machine: `bash -c` in a folder, as the kit runs it
  (output head and tail past 100 KB, exit 124 on timeout, the whole process
  group stopped then, task requests refused after cancel)."""

  read_most = 10_000_000  # the bytes of a file that one read returns

  def __init__(self, workdir, total=1200.0, instruction="", hard=None):
    self.workdir, self.instruction, self.task = workdir, instruction, {}
    self.limits, self.mcp_servers = {"exec_timeout_sec": 600}, []
    self.deadline = time.monotonic() + total
    self.hard_deadline = None if hard is None else time.monotonic() + hard
    self.final_message, self.logs, self.calls = "", [], []
    self.cancelled = asyncio.Event()

  def time_left(self):
    return self.deadline - time.monotonic()

  def _gate(self, kind, what):
    if self.cancelled.is_set():
      raise taskbridge.Cancelled()
    self.calls.append((time.monotonic(), kind, str(what)[:80]))

  async def exec(self, command, timeout_sec=120):
    self._gate("exec", command)
    proc = await asyncio.create_subprocess_exec(
        "bash", "-c", command, cwd=self.workdir, stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, start_new_session=True)
    buf = bytearray()

    async def pump():
      while chunk := await proc.stdout.read(65536):
        buf.extend(chunk)

    reader = asyncio.ensure_future(pump())
    waiting = [asyncio.ensure_future(proc.wait()), asyncio.ensure_future(self.cancelled.wait())]
    done, pending = await asyncio.wait(waiting, timeout=timeout_sec,
                                       return_when=asyncio.FIRST_COMPLETED)
    for t in pending:
      t.cancel()
    if waiting[0] not in done:
      with contextlib.suppress(ProcessLookupError):
        os.killpg(proc.pid, signal.SIGKILL)
      await proc.wait()
    with contextlib.suppress(asyncio.TimeoutError):
      await asyncio.wait_for(asyncio.shield(reader), 1)
    reader.cancel()
    if waiting[1] in done:
      raise taskbridge.TaskError("cancelled: the time is up")
    data = bytes(buf)
    cut = len(data) > 100_000
    if cut:
      data = data[:66_666] + b"\n[... output cut ...]\n" + data[-33_190:]
    timed_out = waiting[0] not in done
    return {"ok": True, "exit_code": 124 if timed_out else proc.returncode,
            "output": data.decode("utf-8", "replace"), "truncated": cut, "timed_out": timed_out}

  async def read_result(self, path):
    self._gate("read", path)
    try:
      with open(path, "rb") as f:
        data = f.read(self.read_most)
      size = os.path.getsize(path)
    except OSError as exc:
      return {"ok": False, "error": f"{path}: no such file ({exc})"}
    return {"ok": True, "content_b64": base64.b64encode(data).decode(), "size": size, "truncated": size > len(data)}

  read_file = taskbridge.Session.read_file

  async def write_file(self, path, data, append=False):
    self._gate("write", path)
    data = data.encode() if isinstance(data, str) else bytes(data)
    try:
      with open(path, "ab" if append else "wb") as f:
        f.write(data)
    except OSError as exc:
      raise taskbridge.TaskError(str(exc)) from None
    return os.path.getsize(path)

  async def log(self, text):
    self.logs.append(text)

  async def usage(self, *args):
    del args


def write(work, rel, text):
  path = os.path.join(work, rel)
  os.makedirs(os.path.dirname(path), exist_ok=True)
  with open(path, "wb") as f:
    f.write(text if isinstance(text, bytes) else text.encode())
  return path


async def make(total=1200.0, instruction="", deliverables=(), hard=None):
  root = tempfile.mkdtemp(prefix="forge_check_")
  DIRS.append(root)
  work = os.path.join(root, "app")
  os.makedirs(os.path.join(work, "output"))
  os.makedirs(os.path.join(work, "calc"))
  s = RealSession(work, total, instruction.replace("/app/", work + "/"), hard)
  agent = harness.Agent(s)
  agent.total_time = total
  for rel in deliverables:
    agent.ledger.add_deliverable(os.path.join(work, rel))
  await agent.start_recorder()
  return s, agent, work


# --- a scripted model ---------------------------------------------------------

USAGE = types.SimpleNamespace(prompt_tokens=100, completion_tokens=10, prompt_tokens_details=None)


def part(i, name, args):
  return types.SimpleNamespace(
      index=i, id=f"call_{i}_{time.monotonic_ns()}", type="function",
      function=types.SimpleNamespace(name=name, arguments=json.dumps(args)))


def chunk(content=None, calls=None, finish=None, usage=None):
  delta = types.SimpleNamespace(content=content, tool_calls=calls, reasoning_content=None)
  return types.SimpleNamespace(usage=usage, choices=[types.SimpleNamespace(delta=delta, finish_reason=finish)])


class FakeModel:
  """`script(kwargs, elapsed)` gives (delay, text, [(tool, args)]) or an exception;
  `writer(kwargs)` answers the backup writer's call."""

  def __init__(self, script, writer=None):
    self.script, self.writer, self.requests, self.t0 = script, writer, [], time.monotonic()
    self.completions = self
    harness.client = types.SimpleNamespace(chat=types.SimpleNamespace(completions=self))

  async def create(self, **kw):
    now = time.monotonic()
    # the harness passes its live message list: keep it as it was at this request
    self.requests.append((now, {**kw, "messages": [dict(m) for m in kw.get("messages", [])]}))
    if not kw.get("stream"):
      text = await self.writer(kw) if self.writer else ""
      choice = types.SimpleNamespace(message=types.SimpleNamespace(content=text), finish_reason="stop")
      return types.SimpleNamespace(usage=USAGE, choices=[choice])
    step = self.script(kw, now - self.t0)
    if isinstance(step, Exception):
      raise step
    return self.stream(*step)

  async def stream(self, delay, text, calls):
    await asyncio.sleep(delay)
    if calls:
      yield chunk(calls=[part(i, n, a) for i, (n, a) in enumerate(calls)])
    yield chunk(content=text or None, finish="tool_calls" if calls else "stop", usage=USAGE)


READ = [("bash", {"command": "cat /etc/hostname"})]

MK_DOCX = r'''import sys, zipfile
with zipfile.ZipFile(sys.argv[1] if len(sys.argv) > 1 else "output/report.docx", "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Beam design report: B1 "
               "passes at 450 mm depth, utilisation 0.82 under 1.2G+1.5Q.</w:t></w:r></w:p></w:body></w:document>")
'''
ADD_TABLE = r'''import sys, zipfile
p = sys.argv[1]
with zipfile.ZipFile(p) as z:
    parts = {n: z.read(n) for n in z.namelist()}
parts["word/document.xml"] = parts["word/document.xml"].replace(
    b"</w:body>", b"<w:tbl><w:tr><w:tc><w:p><w:r><w:t>TABLE B1 0.82</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body>")
with zipfile.ZipFile(p, "w") as z:
    for n, b in parts.items():
        z.writestr(n, b)
'''


# --- D1: wrapper and recorder ---------------------------------------------------

async def test_o7_wrapper():
  s, agent, work = await make(deliverables=["output/r.md"])
  expect(agent.ledger.stat_ok, "O7 stat works here, so commands run wrapped")
  paths = list(agent.ledger.deliverables)
  cases = [
      ("set -e\nfalse\necho after", "set -e, then the first line fails"),
      ("echo hi; exit 3", "exit 3"),
      ("echo a # the last line is a comment without a newline", "a last comment line without a newline"),
      ("cat <<'EOF'\nline 1\nline $HOME\nEOF", "its own heredoc at the end"),
      ('read x || echo eof; echo "[$x]"', "a command that reads stdin"),
      ("printf '%s\\n' \"a\\\\b\" 'c$d' \"$(echo sub)\"; echo ทดสอบ", "quotes, backslashes, unicode"),
      ("cd /tmp && pwd; echo $0", "cd and $0"),
      ("python3 -c \"print('x' * 300000)\"; echo tail-end", "300 KB of output"),
  ]
  for i, (cmd, what) in enumerate(cases):
    direct = await s.exec(cmd, 30)
    token = f"{i:02d}a1b2c3d4e5f607"
    wrapped = await s.exec(forge.wrap(cmd, paths, token), 30)
    out, pre, post = forge.unwrap(wrapped["output"], token)
    if direct["truncated"]:
      same = out[:60000] == direct["output"][:60000] and out[-30000:] == direct["output"][-30000:]
    else:
      same = out == direct["output"]
    expect(same and wrapped["exit_code"] == direct["exit_code"] and pre is not None and post is not None,
           f"O7 wrapped = direct, with both stats: {what}")
  direct = await s.exec("echo start; sleep 5", 1)
  token = "ffeeddccbbaa9988"
  wrapped = await s.exec(forge.wrap("echo start; sleep 5", paths, token), 1)
  out, pre, post = forge.unwrap(wrapped["output"], token)
  later = await forge.stat_paths(s, paths)
  expect(direct["exit_code"] == wrapped["exit_code"] == 124 and out == direct["output"]
         and pre is not None and post is None and later is not None,
         "O7 timeout: same exit code and output; the stat after it comes separately")


async def test_o21_background():
  s, agent, work = await make(deliverables=["output/r.txt"])
  r = os.path.join(work, "output/r.txt")
  d = agent.ledger.deliverables[r]
  await agent.bash("printf AAAA > output/r.txt")
  expect(d.cmds == ["printf AAAA > output/r.txt"] and d.model_t is not None,
         "O21 the command that made a deliverable is recorded")
  await agent.bash("printf BBBB > output/r.txt")
  expect(len(d.cmds) == 2, "O21 a same-size change within the same second is still seen")
  with open(r, "w") as f:
    f.write("CCCC")
  EVENTS.clear()
  await agent.bash("echo unrelated")
  expect(events("background_change", path=r) and len(d.cmds) == 2 and not events("autobuild", path=r),
         "O21 a change between commands is recorded as background, not tied to the next command")


async def test_o14_short_final_kept():
  s, agent, work = await make(deliverables=["output/report.md"])
  p = os.path.join(work, "output/report.md")
  await agent.write_file(p, "# Draft\n" + "long draft text " * 320)
  await agent.write_file(p, "# Final\n" + "short " * 250)
  report, actions = await forge.rescue(s, agent.ledger, 60, trace=record)
  data = open(p, "rb").read()
  expect(data.startswith(b"# Final") and not report[p] and not actions
         and agent.ledger.deliverables[p].good == data,
         "O14 a shorter final version stays at the end; the longer draft never comes back")


async def test_o2_two_step_build():
  for keep in (True, False):
    s, agent, work = await make(deliverables=["output/report.docx"])
    p = os.path.join(work, "output/report.docx")
    write(work, "calc/mk.py", MK_DOCX)
    write(work, "calc/table.py", ADD_TABLE)
    await agent.bash("python3 calc/mk.py output/report.docx")
    await agent.bash("python3 calc/table.py output/report.docx")
    await agent.bash("head -c 100 output/report.docx > /tmp/forge_cut_$$ && mv /tmp/forge_cut_$$ output/report.docx")
    d = agent.ledger.deliverables[p]
    if not keep:
      d.good = None  # as for a file over 10 MB: no copy in memory
    EVENTS.clear()
    report, _ = await forge.rescue(s, agent.ledger, 100, trace=record)
    body = zipfile.ZipFile(p).read("word/document.xml") if not report[p] else b""
    stage = "restore" if keep else "replay"
    expect(not report[p] and b"TABLE B1" in body and events("rescue_stage", stage=stage)
           and d.good_upto == 2,
           f"O2 a two-step build broken at the end comes back with its table ({stage})")


async def test_o1_unrun_script():
  s, agent, work = await make(deliverables=["output/report.docx"])
  write(work, "calc/build_report.py", MK_DOCX)
  EVENTS.clear()
  report, actions = await forge.rescue(s, agent.ledger, 100, trace=record)
  p = os.path.join(work, "output/report.docx")
  expect(not report[p] and events("rescue_stage", stage="scripts")
         and any("build_report.py" in a for a in actions),
         "O1 a script that builds the report but never ran is found and run at the end")


async def test_o3_zip():
  s, agent, work = await make(instruction="Write the report and workbook, then submit /app/output/submission.zip.",
                              deliverables=["output/submission.zip"])
  z = os.path.join(work, "output/submission.zip")
  write(work, "output/report.pdf", forge.pdf_from_text("Report\n" + "B1 passes. " * 300))
  write(work, "output/calcs.xlsx", forge.xlsx_from_text("Case|kN\nDead|4.5"))
  write(work, "output/build.py", "print('build')\n")
  report, actions = await forge.rescue(s, agent.ledger, 60, s.instruction, trace=record)
  names = sorted(zipfile.ZipFile(z).namelist()) if not report[z] else []
  expect(names == ["MANIFEST.txt", "calcs.xlsx", "report.pdf"] and agent.ledger.deliverables[z].harness_made,
         "O3 the zip is packed from the files beside it, with MANIFEST.txt and no script")
  s, agent, work = await make(deliverables=["output/submission.zip"])
  z = os.path.join(work, "output/submission.zip")
  write(work, "output/report.md", "# Report v1\n")
  await agent.bash("cd output && python3 -c \"import zipfile; z = zipfile.ZipFile('submission.zip', 'w');"
                   " z.write('report.md'); z.close()\"")
  time.sleep(0.05)
  write(work, "output/report.md", "# Report v2, after the zip\n")
  report, actions = await forge.rescue(s, agent.ledger, 60, trace=record)
  body = zipfile.ZipFile(z).read("report.md") if not report[z] else b""
  expect(body.startswith(b"# Report v2") and actions and not agent.ledger.deliverables[z].harness_made,
         "O3 the agent's own zip gets the report edited after it was made")


async def test_o15_pack_bytes():
  s, agent, work = await make(deliverables=["output/bundle.zip"])
  originals = {
      "fig.png": b"\x89PNG\r\n\x1a\n" + os.urandom(5000),
      "report.pdf": forge.pdf_from_text("Report\n" + "x " * 900),
      "report.docx": forge.docx_from_text("Report\nB1 passes"),
      "calcs.xlsx": forge.xlsx_from_text("a|1\nb|2"),
  }
  for name, data in originals.items():
    write(work, "output/" + name, data)
  report, _ = await forge.rescue(s, agent.ledger, 60, trace=record)
  z = zipfile.ZipFile(os.path.join(work, "output/bundle.zip"))
  same = all(hashlib.sha256(z.read(n)).hexdigest() == hashlib.sha256(b).hexdigest()
             for n, b in originals.items())
  expect(same and not report[os.path.join(work, "output/bundle.zip")],
         "O15 png, pdf, docx and xlsx come out of the packed zip byte for byte (SHA-256)")


async def test_o4_notes_only():
  s, agent, work = await make(deliverables=["output/report.docx", "output/plan.dwg"])
  agent.ledger.note_text("Design summary. " + "Beam B1 is 450 mm deep and passes with utilisation 0.82. " * 12)
  text = await agent.finish("Time is almost up.")
  p = os.path.join(work, "output/report.docx")
  first = ""
  if os.path.exists(p):
    first = zipfile.ZipFile(p).read("word/document.xml").decode().split("</w:t>")[0].split(">")[-1]
  expect(first == forge.NOTE_HEADER and "Beam B1" in zipfile.ZipFile(p).read("word/document.xml").decode(),
         "O4 the agent only talked: a docx from its notes, whose first line says so")
  expect(not os.path.exists(os.path.join(work, "output/plan.dwg")) and "plan.dwg" in text
         and "INCOMPLETE (missing)" in text, "O4 a .dwg is reported missing, not faked")


async def test_o5_rerun_breaks_another():
  s, agent, work = await make(deliverables=["output/a.docx", "output/b.md"])
  a, b = os.path.join(work, "output/a.docx"), os.path.join(work, "output/b.md")
  write(work, "calc/both.py", "open('output/b.md', 'w').write('')\n" + MK_DOCX.replace(
      'sys.argv[1] if len(sys.argv) > 1 else "output/report.docx"', '"output/a.docx"'))
  await agent.bash("python3 calc/both.py")
  await agent.write_file(b, "# Notes\nkept")
  await agent.bash(": > output/a.docx")
  agent.ledger.deliverables[a].good = None
  EVENTS.clear()
  report, _ = await forge.rescue(s, agent.ledger, 100, trace=record)
  replay = events("rescue_stage", stage="replay")
  expect(not report[a] and open(b).read() == "# Notes\nkept" and replay and "put back" in replay[0]["result"],
         "O5 a rerun that breaks another deliverable: that one is put back")


async def test_o16_rerun_needs_deleted_temp():
  s, agent, work = await make(deliverables=["output/a.docx", "output/b.md"])
  a, b = os.path.join(work, "output/a.docx"), os.path.join(work, "output/b.md")
  tmp = os.path.join(os.path.dirname(work), "tmp_build.py")
  write(work, "../tmp_build.py", MK_DOCX)
  await agent.bash(f"python3 {tmp} output/a.docx")
  await agent.write_file(b, "# B\n")
  os.remove(tmp)
  await agent.bash(": > output/a.docx")
  agent.ledger.deliverables[a].good = None
  EVENTS.clear()
  report, _ = await forge.rescue(s, agent.ledger, 100, trace=record)
  replay = events("rescue_stage", stage="replay")
  expect(replay and "failed" in replay[0]["result"] and open(b).read() == "# B\n" and report[a]
         and events("rescue_stage", stage="generate"),
         "O16 a rerun that needs a deleted temp file fails safely; the others stay; later stages go on")


async def test_o20_orphan_stopped():
  s, agent, work = await make(deliverables=["output/r.docx"])
  p = os.path.join(work, "output/r.docx")
  good = forge.docx_from_text("Report\n" + "B1 passes. " * 40)
  await agent.write_file(p, good)
  await agent.bash("setsid bash -c 'while true; do printf junk > output/r.docx; sleep 0.05; done'"
                   " >/dev/null 2>&1 < /dev/null & echo started")
  await asyncio.sleep(0.3)
  EVENTS.clear()
  report, _ = await forge.rescue(s, agent.ledger, 60, trace=record)
  await asyncio.sleep(0.4)
  kill = events("rescue_stage", stage="kill")
  expect(kill and "TERM" in kill[0]["result"] and open(p, "rb").read() == good and not report[p],
         "O20 a process left running by a command is stopped before the kept copy goes back")


async def test_o8_all_stages():
  s, agent, work = await make(deliverables=["output/a.docx", "output/b.docx", "output/c.docx",
                                            "output/d.md", "output/out.zip"])
  w = lambda n: os.path.join(work, "output", n)  # pylint: disable=unnecessary-lambda-assignment
  await agent.write_file(w("a.docx"), forge.docx_from_text("A\n" + "text " * 50))
  write(work, "calc/b.py", MK_DOCX)
  await agent.bash("python3 calc/b.py output/b.docx")
  await agent.bash("printf junk > output/a.docx; printf junk > output/b.docx")
  agent.ledger.deliverables[w("b.docx")].good = None
  write(work, "calc/build_c.py", MK_DOCX.replace(
      'sys.argv[1] if len(sys.argv) > 1 else "output/report.docx"', '"output/c.docx"'))
  agent.ledger.note_text("Summary. " + "All members pass. " * 40)
  budget = forge.pending_budget(agent.ledger) + 10
  began = time.monotonic()
  report, _ = await forge.rescue(s, agent.ledger, budget, notes=agent.notes_text(), trace=record)
  took = time.monotonic() - began
  expect(all(not v for v in report.values()) and took <= budget,
         f"O8 every stage at once: all {len(report)} deliverables fixed in {took:.1f} s of a {budget:.0f} s budget")


async def test_o13_margin():
  s, agent, work = await make(deliverables=["output/a.md"])
  m_missing = agent.margin()
  await agent.bash("echo hi > output/a.md")
  m_ok = agent.margin()
  agent.ledger.add_deliverable(os.path.join(work, "output/s.zip"))
  agent.ledger.deliverables[os.path.join(work, "output/s.zip")].state = "ok"
  m_zip = agent.margin()
  await agent.bash(": > output/a.md")
  m_bad = agent.margin()
  expect((m_missing, m_ok, m_zip, m_bad) == (70, 38, 58, 123),
         f"O13 the margin follows the work left: {m_missing}, {m_ok}, {m_zip}, {m_bad} s")


async def test_o18_hard_deadline():
  _, agent, work = await make(total=1200, hard=1300, deliverables=["output/a.md"])
  await agent.bash("echo hi > output/a.md")
  m = agent.margin()
  to_cut, to_grace = agent.lines()
  late_room = min(harness.LATE_TOOLS_SEC, agent.hard_left() - m - 5)
  rescue = forge.pending_budget(agent.ledger) + 10
  end = to_grace + late_room + rescue
  expect(abs(to_grace - (1300 - m - 20)) < 1 and to_grace < to_cut + harness.GRACE_SEC and end < 1300,
         f"O18 kit deadline 1300 s, cap 1200 s: grace ends at {to_grace:.0f} s, all done by {end:.0f} s")
  _, agent, _ = await make(total=1200, hard=1200, deliverables=["output/a.md"])
  to_cut, to_grace = agent.lines()
  expect(to_grace == to_cut, "O18 kit deadline equal to the cap: no grace")


# --- D2: reminders and backup writers ---------------------------------------------

async def test_o19_no_clobber():
  s, agent, work = await make(deliverables=["output/r.md"])
  p = os.path.join(work, "output/r.md")
  write(work, "output/r.md", "agent's own")
  ok = await agent.no_clobber(p, b"writer draft")
  expect(not ok and open(p).read() == "agent's own", "O19 the backup writer never replaces a file that is there")
  os.remove(p)
  agent.busy, _ = 1, agent.idle.clear()
  job = asyncio.ensure_future(agent.no_clobber(p, b"writer draft"))
  await asyncio.sleep(0.2)
  write(work, "output/r.md", "written while the writer waited")
  agent.busy = 0
  agent.idle.set()
  ok = await job
  expect(not ok and open(p).read() == "written while the writer waited",
         "O19 a file the agent writes while the writer waits stays the agent's")
  os.remove(p)
  expect(await agent.no_clobber(p, b"writer draft") and open(p).read() == "writer draft",
         "O19 the draft is made where no file is")


def writer_answer(path, body):
  async def answer(kw):
    del kw
    return f"=== FILE: {path} ===\n{body}\n=== END FILE ==="
  return answer


# it names the share of the time that is really gone
FIRST_REMINDER = re.compile(r"\[harness\] [3-9]\d% of the time is gone and you have not written any deliverable yet")


async def test_o9_reminders_and_w1():
  harness.WRITER_MIN_SEC = 0
  total = 20.0
  s, agent, work = await make(total=total, deliverables=["output/report.md"])
  agent.margin = lambda: 1.0
  p = os.path.join(work, "output/report.md")
  long_call = {}

  def script(kw, t):
    # the shares are of the time that was left when the run's clock started
    del kw, t
    gone = (time.monotonic() - agent.t0) / agent.total_time
    if gone < 0.29:
      return (0.2, "", READ)
    if not long_call:
      long_call["start"] = time.monotonic()
      return (3.0, "", READ)
    if gone < 0.6:
      return (0.2, "", READ)
    return (0.05, "Done: the report is at output/report.md.", [])

  fake = FakeModel(script, writer_answer(p, "# Report draft\nB1 passes at 450 mm."))
  agent.t0 = fake.t0 = time.monotonic()
  EVENTS.clear()
  await agent.run()
  t0, total = agent.t0, agent.total_time  # what opening the task took is not in it
  nudges = events("nudge")
  writes = [t for t, kw in fake.requests if not kw.get("stream")]
  seen = events("deliverable_seen", path=p)
  separate = any(kw["messages"][-1]["role"] == "user" and FIRST_REMINDER.search(kw["messages"][-1]["content"])
                 for _, kw in fake.requests if kw.get("stream"))
  expect(len(nudges) == 2 and nudges[0]["at"] - t0 >= 0.30 * total and separate,
         "O9 two reminders from 0.30T, the first as a separate user message")
  w1 = writes[0] - t0 if writes else -1
  expect(abs(w1 - 0.33 * total) < 0.4 and long_call and long_call["start"] < writes[0] < long_call["start"] + 3,
         f"O9 W1 starts on the clock at 0.33T ({w1:.2f} s) while the agent's long call is in flight")
  expect(seen and seen[0]["by"] == "writer" and seen[0]["share"] < 0.40,
         "O9 a draft exists before 0.40T")


async def test_o10_user_message_refused():
  total = 10.0
  s, agent, work = await make(total=total, deliverables=["output/report.md"])
  agent.margin = lambda: 1.0
  refused = []

  def script(kw, t):
    last = kw["messages"][-1]
    if last["role"] == "user" and str(last["content"]).startswith("[harness]"):
      refused.append(t)
      return openai.BadRequestError(
          "a user message may not follow tool results",
          response=httpx.Response(400, request=httpx.Request("POST", "http://fake/v1/chat/completions")),
          body=None)
    return (0.1, "", READ) if t < 0.5 * total else (0.05, "Done.", [])

  fake = FakeModel(script)
  agent.t0 = fake.t0 = time.monotonic()
  EVENTS.clear()
  await agent.run()
  inside = any(m.get("role") == "tool" and FIRST_REMINDER.search(str(m.get("content")))
               for _, kw in fake.requests for m in kw["messages"])
  expect(refused and inside and not agent.user_msgs_ok and events("nudge", fallback="appended to the tool result"),
         "O10 the endpoint refuses the user message: the reminder goes into the tool result, no crash")


async def test_o6_writer_unusable():
  harness.WRITER_MIN_SEC = 0
  s, agent, work = await make(total=1200, deliverables=["output/report.json"])
  calls = []

  async def junk(kw):
    calls.append(kw)
    return "I cannot do that."

  FakeModel(lambda kw, t: (0.05, "Done.", []), junk)
  EVENTS.clear()
  began = time.monotonic()
  await asyncio.wait_for(agent.write_drafts("W1"), 60)
  failed = events("writer", which="W1")
  expect(len(calls) == 2 and failed and failed[0]["failed"] and time.monotonic() - began < 5,
         "O6 the backup writer answers junk twice: it stops, nothing written, within its budget")
  agent.ledger.note_text("Summary. " + "Utilisation 0.82. " * 40)
  text = await agent.finish("Time is almost up.")
  expect("INCOMPLETE" in text and not os.path.exists(os.path.join(work, "output/report.json")),
         "O6 then the end goes on (no JSON is faked from notes)")


# --- D3: grace, cut, cancel ----------------------------------------------------

async def test_o11_grace_finishes():
  harness.GRACE_SEC = 3
  total = 6.0
  s, agent, work = await make(total=total, deliverables=["output/r.md"])
  agent.margin = lambda: 1.0
  p = os.path.join(work, "output/r.md")

  def script(kw, t):
    del kw
    if t < 0.5:
      return (0.1, "", READ)
    return (max(0.0, 5.8 - t), "", [("write_file", {"path": p, "content": "late but whole"})])

  fake = FakeModel(script)
  agent.t0 = fake.t0 = time.monotonic()
  EVENTS.clear()
  await agent.run()
  expect(os.path.exists(p) and open(p).read() == "late but whole" and events("cutoff", kind="finished_in_grace"),
         "O11 a call still streaming at the cut line finishes in the grace time, and its write runs")


async def test_o12_grace_expires():
  harness.GRACE_SEC = 2
  s, agent, work = await make(total=4.0, deliverables=["output/r.md"])
  agent.margin = lambda: 1.0
  fake = FakeModel(lambda kw, t: (30.0, "", READ))
  agent.t0 = fake.t0 = time.monotonic()
  EVENTS.clear()
  began = time.monotonic()
  await agent.run()
  took = time.monotonic() - began
  expect(events("cutoff", kind="cut") and 4.5 < took < 7.5,
         f"O12 a call that does not finish in the grace time is cut, then the end runs ({took:.1f} s)")


async def run_until_cancel(agent, s, at):
  task = asyncio.ensure_future(agent.run())
  await asyncio.sleep(at)
  s.cancelled.set()
  cancelled_at = time.monotonic()
  try:
    await asyncio.wait_for(task, 3)
    outcome = "returned"
  except taskbridge.Cancelled:
    outcome = "cancelled"
  except asyncio.TimeoutError:
    outcome = "hung"
  return outcome, time.monotonic() - cancelled_at, cancelled_at


async def test_o17_cancel():
  harness.GRACE_SEC = 5
  harness.WRITER_MIN_SEC = 0
  cases = {"a model call": (30.0, 1.0, None), "the grace time": (3.0, 2.5, None),
           "W1": (20.0, 0.33 * 20 + 0.5, "W1"), "W2": (20.0, 0.10 * 20 + 0.5, "W2")}
  for what, (total, at, writer) in cases.items():
    s, agent, work = await make(total=total, deliverables=["output/a.md", "output/b.md"])
    agent.margin = lambda: 1.0
    if writer == "W2":
      harness.W1_AT, harness.W2_AT = 0.05, 0.10
      write(work, "output/a.md", "exists")
      agent.ledger.deliverables[os.path.join(work, "output/a.md")].state = "ok"

    async def slow(kw):
      del kw
      await asyncio.sleep(10)
      return ""

    fake = FakeModel(lambda kw, t: (30.0, "", READ), slow)
    agent.t0 = fake.t0 = time.monotonic()
    outcome, took, cancelled_at = await run_until_cancel(agent, s, at)
    harness.W1_AT, harness.W2_AT = 0.33, 0.50
    after = [c for c in s.calls if c[0] > cancelled_at]
    late_calls = [t for t, _ in fake.requests if t > cancelled_at]
    writer_ok = writer is None or (fake.requests and any(not kw.get("stream") for _, kw in fake.requests))
    expect(outcome == "cancelled" and took < 1.0 and not after and not late_calls and writer_ok
           and (agent.writer_task is None or agent.writer_task.done()),
           f"O17 cancel during {what}: stops in {took:.2f} s, nothing sent after it")
  s, agent, work = await make(deliverables=["output/a.docx"])
  await agent.bash("python3 -c 'print(1)' > /dev/null; sleep 0 && printf junk > output/a.docx")
  d = agent.ledger.deliverables[os.path.join(work, "output/a.docx")]
  d.cmds, d.good, d.state = ["sleep 5"], None, "broken"
  task = asyncio.ensure_future(agent.finish("Time is almost up."))
  await asyncio.sleep(0.8)
  s.cancelled.set()
  cancelled_at = time.monotonic()
  try:
    await asyncio.wait_for(task, 3)
    outcome = "returned"
  except taskbridge.Cancelled:
    outcome = "cancelled"
  took = time.monotonic() - cancelled_at
  after = [c for c in s.calls if c[0] > cancelled_at]
  expect(outcome == "cancelled" and took < 1.0 and not after,
         f"O17 cancel during the rescue: stops in {took:.2f} s, nothing sent after it")


# --- the second review's findings ---------------------------------------------

async def test_r1_no_rerun_over_made_file():
  s, agent, work = await make(deliverables=["output/a.md", "output/b.md"])
  write(work, "calc/both.py", "open('output/a.md', 'w').write('# A\\n')\nopen('output/b.md', 'w').write('# B\\n')\n")
  await agent.bash("python3 calc/both.py")
  await agent.bash(": > output/a.md; : > output/b.md")
  for d in agent.ledger.deliverables.values():
    d.good = None
  EVENTS.clear()
  report, actions = await forge.rescue(s, agent.ledger, 100, trace=record)
  replay = events("rescue_stage", stage="replay")
  expect(all(not v for v in report.values()) and replay and replay[0]["result"].count("rebuilt") == 1
         and len([a for a in actions if a.startswith("rebuilt")]) == 1,
         "R1 one rerun made two files: the second is not rerun over, since it opens")


async def test_r2_put_back_after_timeout():
  s, agent, work = await make(deliverables=["output/a.docx", "output/b.md"])
  write(work, "calc/slow.py", "open('output/b.md', 'w').write('')\nimport time\ntime.sleep(100)\n")
  await agent.write_file(os.path.join(work, "output/b.md"), "# B\nkept")
  d = agent.ledger.deliverables[os.path.join(work, "output/a.docx")]
  d.cmds, d.state = ["python3 calc/slow.py"], "broken"
  write(work, "output/a.docx", "junk")
  began = time.monotonic()
  report, _ = await forge.rescue(s, agent.ledger, 18, trace=record)
  took = time.monotonic() - began
  expect(open(os.path.join(work, "output/b.md")).read() == "# B\nkept" and took < 19,
         f"R2 a rerun that runs out its time still has the damage it did put back ({took:.1f} s)")


async def test_r3_answer_unchanged():
  s, agent, work = await make(deliverables=["output/a.md"])
  await agent.write_file(os.path.join(work, "output/a.md"), "# A\nall good")
  answer = "Summary: " + "x" * 5000
  s.final_message = answer
  text = await agent.finish("The model answered.", answered=True)
  expect(text == answer, "R3 the model finishes by itself and all is in order: its answer goes out unchanged")


async def test_r6_large_file_put_back():
  s, agent, work = await make(deliverables=["output/a.docx", "output/big.csv"])
  write(work, "calc/a.py", "open('output/big.csv', 'w').write('ruined')\n" + MK_DOCX.replace(
      'sys.argv[1] if len(sys.argv) > 1 else "output/report.docx"', '"output/a.docx"'))
  await agent.bash("python3 calc/a.py")
  big = write(work, "output/big.csv", b"x,y\n" * (3 * 1024 * 1024))
  before = hashlib.sha256(open(big, "rb").read()).hexdigest()
  await agent.bash(": > output/a.docx")
  agent.ledger.deliverables[os.path.join(work, "output/a.docx")].good = None
  report, _ = await forge.rescue(s, agent.ledger, 100, trace=record)
  after = hashlib.sha256(open(big, "rb").read()).hexdigest()
  expect(not report[os.path.join(work, "output/a.docx")] and after == before,
         "R6 a deliverable over 10 MB that a rerun ruins is put back from a copy in the container")


async def cleanup():
  proc = await asyncio.create_subprocess_exec("bash", "-c", forge.KILL_MARKED,
                                              stdout=asyncio.subprocess.DEVNULL)
  await proc.wait()


def main():
  harness.REVIEW_MODE = "off"  # the review has its own suite
  harness.EVIDENCE_MODE = "observe"  # and the fix round its own tests
  saved = (harness.GRACE_SEC, harness.WRITER_MIN_SEC, harness.W1_AT, harness.W2_AT)
  tests = [test_o7_wrapper, test_o21_background, test_o14_short_final_kept, test_o2_two_step_build,
           test_o1_unrun_script, test_o3_zip, test_o15_pack_bytes, test_o4_notes_only,
           test_o5_rerun_breaks_another, test_o16_rerun_needs_deleted_temp, test_o20_orphan_stopped,
           test_o8_all_stages, test_o13_margin, test_o18_hard_deadline, test_o19_no_clobber,
           test_o9_reminders_and_w1, test_o10_user_message_refused, test_o6_writer_unusable,
           test_o11_grace_finishes, test_o12_grace_expires, test_o17_cancel,
           test_r1_no_rerun_over_made_file, test_r2_put_back_after_timeout, test_r3_answer_unchanged,
           test_r6_large_file_put_back]
  only = set(sys.argv[1:])
  for test in tests:
    if only and not any(name in test.__name__ for name in only):
      continue
    try:
      asyncio.run(test())
    except Exception as exc:  # pylint: disable=broad-except
      expect(False, f"{test.__name__} raised {type(exc).__name__}: {exc}")
    finally:
      harness.GRACE_SEC, harness.WRITER_MIN_SEC, harness.W1_AT, harness.W2_AT = saved
      asyncio.run(cleanup())
  for d in DIRS:
    shutil.rmtree(d, ignore_errors=True)
  print(f"\n{len(FAILS)} failed" if FAILS else "\nall rescue checks passed")
  sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
  main()
