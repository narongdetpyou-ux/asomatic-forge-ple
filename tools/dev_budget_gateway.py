# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The only way out of a dev run on a paid model: one process per task.

  harness and judge -> front -> LiteLLM -> exit -> Google

The front knows by the key who asks and gives each request a number. LiteLLM only
translates. The exit lets a call out once, when it carries such a number and the
task's account (dev_budget.py) covers the most it can cost. It alone holds
Google's key, and what a call cost comes from Google's own answer.

With each answer the harness hears how much of the money for its calls is gone
(the header SPENT), so that it can plan its work by that as it does by the clock.

LiteLLM 1.90.0 hands a stream that was cut on as a finished one, with the tokens
so far, and a refusal of the exit as a server error to try again (seen with a
stand-in for Google, 22 Dec 2026). The front puts both right: the harness sees a
cut stream, and HTTP 402 when there is no money.

Without --live a mock takes Google's place and nothing leaves the machine.

  python3 tools/dev_budget_gateway.py serve --account account.db --task a [--bound payload] [--room 8000] [--live]

With --live Google's key comes in on standard input: the processes next to this
one could read its environment. No call may be kept in the project's log at Google
("store": false), whatever the project's own setting is.

What a call can cost at most:
  --bound model    the model's published limits, 41 baht a call
  --bound payload  the bytes that are sent, as if each were a token, and the
                   output limit in the request. What Google has counted before is
                   not counted by its bytes again: a call that begins as an
                   earlier one did takes that one's tokens and the bytes that are
                   new. The first call that costs more stops the whole campaign.

--room N is for a harness that should run as in the second stage, with little money:
Google is told to stop each of the solver's answers at N tokens, and the harness hears
of the end of an answer that this cut, but nothing of the limit or of the money.
"""

import argparse
import collections
import hashlib
import hmac
import http.client
import http.server
import json
import os
import re
import secrets
import shlex
import signal
import sys
import threading
import time
from typing import Any, NamedTuple

import dev_budget
import kaggle_proxy
from dev_budget import TEMPLATE_TOKENS, Account, Refused
from kaggle_proxy import CONNECT_SEC, MAX_ANSWER, MAX_BODY, READ_SEC

GOOGLE, BASE = "generativelanguage.googleapis.com", "/v1beta"
MAX_PROMPT, MAX_OUTPUT = 1_048_576, 65_536  # of Gemini 3.8 Flash, 3.1 Flash-Lite and 4 Neon: https://ai.google.dev/gemini-api/docs/models
IMAGE_TOKENS = 2_500  # for a picture, whatever its size: 2,240 at the finest, https://ai.google.dev/gemini-api/docs/media-resolution
WAIT_SEC = 10  # for the solver's last calls to end once the judge asks
NUMBER = "x-budget-id"
SPENT = "x-budget-spent"  # a share: at 1 the money covers no other request like the last one

# What a call may hold. Anything else could cost something that has no price here:
# Google's own tools, stored context, files elsewhere, other kinds of output.
FIELDS = {"contents", "tools", "toolConfig", "tool_config", "generationConfig", "systemInstruction", "system_instruction", "safetySettings"}
PARTS = {"text", "thought", "thoughtSignature", "functionCall", "function_call", "functionResponse", "function_response", "inlineData", "inline_data",
         "mediaResolution", "media_resolution"}
MODES = {"candidateCount", "candidate_count", "responseModalities", "response_modalities", "speechConfig", "imageConfig"}
KNOWN = 8  # calls whose size is remembered: the conversation's last ones and those beside it
# Google's words (15 Dec 2026, HTTP 402 and 429) when the owner's own limits end it.
# Trying again, as with other errors, would only set more money aside.
NO_MORE = re.compile(rb"prepayment credits|spending cap")


class Outline(NamedTuple):
  """What tells one prompt from another, as digests: what surrounds the messages,
  and each message."""
  around: str
  messages: list[str]

  @classmethod
  def of(cls, body: dict[str, Any]) -> "Outline":
    def mark(x: Any) -> str:
      return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()
    around = {k: v for k, v in body.items() if k != "contents"}
    if isinstance(settings := around.get("generationConfig"), dict):  # how long the answer may be adds nothing to the prompt
      around["generationConfig"] = {k: v for k, v in settings.items() if k not in ("maxOutputTokens", "max_output_tokens")}
    return cls(mark(around), [mark(c) for c in body.get("contents") or []])

  def shared(self, other: "Outline") -> int:
    """With how many of the same messages both begin."""
    return next((n for n, (a, b) in enumerate(zip(self.messages, other.messages)) if a != b), min(len(self.messages), len(other.messages)))


def plain(x: Any) -> Any:
  """A request without the marks for a stored cache. LiteLLM would put a marked
  part into a store at Google, which has a price of its own and no account here.
  Google's own cache works without them."""
  if isinstance(x, dict):
    return {k: plain(v) for k, v in x.items() if k != "cache_control"}
  return [plain(v) for v in x] if isinstance(x, list) else x


def media(messages: list[dict[str, Any]]) -> tuple[int, int, set[str]]:
  """(the most tokens of the pictures, their bytes in the call, what has no price)
  in some messages, a tool's answer included."""
  pictures, size, extra = 0, 0, set()
  parts = [p for m in messages for p in m.get("parts") or []]
  while parts:
    part = parts.pop()
    extra |= set(part) - PARTS
    if picture := part.get("inlineData") or part.get("inline_data"):
      pictures += IMAGE_TOKENS
      size += len(picture.get("data") or "")
      kind = str(picture.get("mimeType") or picture.get("mime_type"))
      extra |= set() if kind.startswith("image/") else {kind}
    if told := part.get("functionResponse") or part.get("function_response"):
      extra |= set(told) - {"id", "name", "response", "parts"}
      parts += told.get("parts") or []
  return pictures, size, extra


def shorten(body: dict[str, Any], room: int) -> None:
  """Has Google stop its answer at `room` tokens, or before, where the call says so."""
  settings = body.setdefault("generationConfig", {})
  asked = [settings.pop(name, None) for name in ("maxOutputTokens", "max_output_tokens")]
  settings["maxOutputTokens"] = min([room, *(n for n in asked if n)])


def bound(body: dict[str, Any], size: int, by: str, steady: bool = True) -> tuple[int, int]:
  """The most tokens a call of `size` bytes to Google can take, as (prompt,
  output). `steady` as long as no bound was too low: a picture has its own then,
  and its bytes do not count."""
  settings = body.get("generationConfig") or {}
  extra = set(body) - FIELDS | set(settings) & MODES
  for tool in body.get("tools") or []:
    extra |= set(tool) - {"functionDeclarations", "function_declarations"}
  pictures, inline, unpriced = media([*(body.get("contents") or []), body.get("systemInstruction") or body.get("system_instruction") or {}])
  if extra | unpriced:
    raise Refused("no_bound", "no price is known for " + ", ".join(sorted(str(x)[:40] for x in extra | unpriced)))
  if by == "model":
    return MAX_PROMPT, MAX_OUTPUT
  room = settings.get("maxOutputTokens") or settings.get("max_output_tokens")
  room = min(room, MAX_OUTPUT) if type(room) is int and room > 0 else MAX_OUTPUT
  return min(size - inline * steady + pictures + TEMPLATE_TOKENS, MAX_PROMPT), room


def read_usage(usage: Any) -> dict[str, int] | None:
  """Google's count of one call. None when it is not whole or does not add up:
  then the amount is unknown."""
  if not isinstance(usage, dict):
    return None
  prompt, total = usage.get("promptTokenCount"), usage.get("totalTokenCount")
  seen, thought, cached = (usage.get(k) or 0 for k in ("candidatesTokenCount", "thoughtsTokenCount", "cachedContentTokenCount"))
  if any(type(x) is not int or x < 0 for x in (prompt, total, seen, thought, cached)) or cached > prompt or prompt + seen + thought != total:
    return None
  return {"prompt": prompt, "cached": cached, "completion": seen + thought}


def ends(event: dict[str, Any]) -> bool:
  return any(c.get("finishReason") for c in event.get("candidates") or []) or bool((event.get("promptFeedback") or {}).get("blockReason"))


class Ticket:
  """A request on its way from the front to the exit and back."""

  def __init__(self, role: str):
    self.role, self.number = role, f"{role}-{secrets.token_hex(12)}"
    self.used = False  # one call for one request
    self.stop: tuple[str, str] | None = None  # why the exit let nothing out
    self.whole = False  # Google finished its answer
    self.outline, self.prompt = Outline("", []), 0  # what was sent, and its bound
    self.gone: float | None = None  # the share of the solver's money that was gone before it


class Desk:
  """What front and exit share: the task's account and the requests that are out.
  The front speaks to it the way kaggle_proxy speaks to its ledger."""

  def __init__(self, account: Account, task: str, room: int = 0):
    self.account, self.name, self.lock = account, task, threading.Lock()
    self.room = room  # the most tokens of a solver's answer, when the harness is to hear nothing of the money
    self.models = account.models()  # by role
    self.tickets: dict[str, Ticket] = {}
    self.counted: collections.deque[tuple[Outline, int]] = collections.deque(maxlen=KNOWN)
    self.last = 0  # what Google counted for the newest prompt
    self.steady = True  # so far no prompt had more tokens than its bound
    self.over: tuple[str, str] | None = None  # why Google takes no more calls

  def issue(self, role: str) -> Ticket:
    if role == "judge":
      self.turn()
    ticket = Ticket(role)
    with self.lock:
      self.tickets[ticket.number] = ticket
    return ticket

  def turn(self) -> None:
    """The judge's key is the runner's word that the solver is done: only the kit
    has it, and the kit grades after the harness has stopped. A call that the
    harness left behind has some seconds to end; then its money is kept in full."""
    until = time.monotonic() + WAIT_SEC
    while self.account.phase(self.name) == "solver":
      try:
        self.account.end_solver(self.name, cut=time.monotonic() > until)
      except Refused as exc:
        if exc.code != "requests_out":  # another of the judge's requests was first
          return
        time.sleep(0.1)

  def take(self, number: str | None, model: str) -> Ticket | None:
    """The request a call belongs to, once, and only for its role's model: the
    account counts with that one's price."""
    with self.lock:
      ticket = self.tickets.get(number or "")
      if ticket is None or ticket.used or model != self.models[ticket.role]:
        return None
      ticket.used = True
      return ticket

  def grown(self, body: dict[str, Any], outline: Outline) -> int:
    """The most tokens of a prompt that begins as an earlier one did: what Google
    counted then, and the bytes that are new."""
    most = MAX_PROMPT
    with self.lock:
      counted = list(self.counted)
    for before, tokens in counted:
      if before.around == outline.around:
        new = body["contents"][before.shared(outline):]
        pictures, inline, _ = media(new)
        most = min(most, tokens + len(json.dumps(new)) - inline + pictures + TEMPLATE_TOKENS)
    return most

  def reserve(self, ticket: Ticket, output: int, left: Any) -> None:
    """Sets the most a call can cost aside. A call that finds too little waits for
    the task's other calls, which give back what they did not need, unless its
    asker has `left`."""
    if ticket.role == "solver":  # by the last prompt: the bound of one that begins anew may be three times its tokens
      ticket.gone = self.account.gone(self.name, min(ticket.prompt, self.last or ticket.prompt), output)
    while True:
      try:
        self.account.reserve(self.name, ticket.role, ticket.number, ticket.prompt, output)
        return
      except Refused as exc:
        if exc.code != "later" or left():
          raise
      time.sleep(0.2)

  def count(self, ticket: Ticket, tokens: int) -> None:
    """Keeps what Google counted for a prompt, as long as the bounds hold."""
    with self.lock:
      if tokens > ticket.prompt and self.steady:
        self.steady = False
        print(f"a prompt of {tokens} tokens was bounded at {ticket.prompt}: from here on every byte counts", flush=True)
      self.counted.append((ticket.outline, tokens))
      self.last = tokens
      if not self.steady:
        self.counted.clear()

  def close(self, number: str, state: str, usage: Any = None, failed: bool = False, **info: Any) -> tuple[str, str] | None:
    """The end of a request at the front. The money was settled at the exit."""
    del state, usage, failed, info
    with self.lock:
      return self.tickets.pop(number).stop if number in self.tickets else None

  def stop(self, code: str, why: str) -> tuple[str, str]:
    return code, why

  def denied(self, role: str, why: str) -> None:
    self.account.refused(self.name, role, why)


class Meter(kaggle_proxy.Meter):
  """Holds the end of a stream back until it is known that Google finished it."""

  def __init__(self, ticket: Ticket):
    super().__init__()
    self.ticket = ticket

  def line(self, line: bytes) -> bytes:
    line = super().line(line)
    if self.finished:
      self.held += line + b"\n"
      return b""
    return line

  def whole(self) -> bool:
    return super().whole() and self.ticket.whole


class Front(kaggle_proxy.Proxy):
  """Where the harness and the judge ask, each with its own key."""

  def __init__(self, address: tuple[str, int], keys: dict[str, str], desk: Desk, port: int, master: str):
    super().__init__(address, keys, desk, self, self.reach)
    self.names, self.upstream = {**desk.models, "judge": desk.models["judge"] + "-judge"}, desk.models
    self.port, self.master = port, master

  def get(self) -> tuple[str, str, str]:
    return "127.0.0.1", "/v1/chat/completions", self.master

  def reach(self, host: str, timeout: float) -> http.client.HTTPConnection:
    return http.client.HTTPConnection(host, self.port, timeout=timeout)

  def reserve(self, role: str, body: dict[str, Any], payload: bytes) -> tuple[str, bytes]:
    del payload
    number = self.ledger.issue(role).number
    return number, json.dumps({**plain(body), "extra_headers": {NUMBER: number}}, separators=(",", ":")).encode()

  def meter(self, rid: str) -> Meter:
    return Meter(self.ledger.tickets[rid])

  def tell(self, rid: str) -> dict[str, str]:
    gone = self.ledger.tickets[rid].gone
    return {} if gone is None or self.ledger.room else {SPENT: f"{gone:.3f}"}


class Exit(http.server.ThreadingHTTPServer):
  """Where LiteLLM believes Google is. Only this process knows Google's key."""

  daemon_threads = True

  def __init__(self, port: int, desk: Desk, by: str, word: str, key: str, connect: Any, host: str = GOOGLE):
    super().__init__(("127.0.0.1", port), ExitHandler)
    self.desk, self.by, self.word, self.key, self.connect, self.host = desk, by, word, key, connect, host


class ExitHandler(kaggle_proxy.Handler):

  def do_GET(self) -> None:  # pylint: disable=invalid-name
    self.refuse(404, "not_found", "unknown path")

  def do_POST(self) -> None:  # pylint: disable=invalid-name
    server, desk = self.server, self.server.desk
    length = self.headers.get("Content-Length") or ""
    if not length.isdigit() or int(length) > MAX_BODY:
      return self.refuse(413 if length.isdigit() else 411, "bad_length", "a Content-Length up to 32 MiB is needed")
    data = self.rfile.read(int(length))
    path = re.fullmatch(r"/models/([\w.-]+):(generateContent|streamGenerateContent\?alt=sse)", self.path)
    known = hmac.compare_digest((self.headers.get("x-goog-api-key") or "").encode(), server.word.encode())
    ticket = desk.take(self.headers.get(NUMBER), path[1]) if known and path else None
    if ticket is None:
      desk.denied("exit", "no_ticket")
      return self.refuse(403, "no_ticket", "this call belongs to no request that is waiting")
    try:
      try:
        body = json.loads(data)
        if desk.room and ticket.role == "solver":
          shorten(body, desk.room)
        ticket.prompt, output = bound(body, len(data), server.by, desk.steady)
        if server.by == "payload":
          ticket.outline = Outline.of({**body, "model": path[1]})  # another model counts otherwise
          ticket.prompt = min(ticket.prompt, desk.grown(body, ticket.outline))
      except (AttributeError, TypeError, ValueError):
        raise Refused("no_bound", "the call cannot be read") from None
      except Refused as exc:
        desk.denied(ticket.role, exc.code)
        raise
      if desk.over:
        desk.denied(ticket.role, desk.over[0])
        raise Refused(*desk.over)
      desk.reserve(ticket, output, lambda: kaggle_proxy.hung_up(self.connection))
    except Refused as exc:
      ticket.stop = exc.code, str(exc)
      return self.refuse(402, *ticket.stop)
    return self.send_out(ticket, json.dumps({**body, "store": False}).encode())

  def send_out(self, ticket: Ticket, data: bytes) -> None:
    """Calls Google once. The outcome is in the account before LiteLLM has it."""
    server = self.server
    outcome = server.desk.account.outcome
    conn = server.connect(server.host, CONNECT_SEC)
    try:
      conn.connect()
    except OSError as exc:
      outcome(ticket.number, "not_sent", note=type(exc).__name__)
      return self.refuse(503, "unreachable", "Google could not be reached; nothing was sent")
    conn.sock.settimeout(READ_SEC)
    finished, gone = threading.Event(), threading.Event()
    threading.Thread(target=kaggle_proxy.watch, args=(self.connection, conn.sock, finished, gone), daemon=True).start()
    note = "cut"
    try:
      conn.request("POST", BASE + self.path, data, {"x-goog-api-key": server.key, "Content-Type": "application/json", "User-Agent": "model-proxy/1.0"})
      resp = conn.getresponse()
      if resp.status != 200:
        note = f"HTTP {resp.status}"
        answer = resp.read(1 << 16)
        outcome(ticket.number, "unknown", note=note)
        if NO_MORE.search(answer):
          server.desk.over = ticket.stop = "provider_stop", "Google takes no more calls on this account"
          server.desk.denied(ticket.role, ticket.stop[0])
          return self.refuse(402, *ticket.stop)
        return self.whole(resp.status, answer)
      if "alt=sse" in self.path:
        self.start_stream()
        last, usage = self.relay_google(resp, ticket)
      else:
        last = resp.read(MAX_ANSWER + 1)
        event = json.loads(last)
        ticket.whole, usage = len(last) <= MAX_ANSWER and ends(event), event.get("usageMetadata")
      if not ticket.whole:
        raise ValueError("no end")
      self.settle(ticket, usage)
      if "alt=sse" in self.path:
        self.end_stream(last)
      else:
        self.whole(200, last)
    except (OSError, http.client.HTTPException, ValueError, AttributeError) as exc:
      self.close_connection = True  # LiteLLM sees a cut answer, and the front knows
      outcome(ticket.number, "unknown", note=f"{note}: {'the harness left' if gone.is_set() else type(exc).__name__}")
    finally:
      finished.set()
      conn.close()
    return None

  def relay_google(self, resp: http.client.HTTPResponse, ticket: Ticket) -> tuple[bytes, Any]:
    """Passes a stream on up to its end, which waits until the cost is on record."""
    held, usage, over = b"", None, False
    for line in resp:
      if line.startswith(b"data:"):
        event = json.loads(line[5:])
        over = over or ends(event)
        if over:  # a count before the end is the call's so far, not its total
          usage = event.get("usageMetadata") or usage
      if over:
        held += line
      else:
        self.send_chunk(line)
    ticket.whole = over
    return held, usage

  def settle(self, ticket: Ticket, usage: Any) -> None:
    account = self.server.desk.account
    counted = read_usage(usage)
    account.outcome(ticket.number, "settled", counted, "" if counted else "a count that does not add up")
    if counted and self.server.by == "payload":
      self.server.desk.count(ticket, counted["prompt"])
    if isinstance(usage, dict) and usage.get("toolUsePromptTokenCount"):
      account.halt("no_price", "Google counted tokens that have no price here")

  def whole(self, status: int, data: bytes) -> None:
    self.send_response(status)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)


# --- the mock ---------------------------------------------------------------------


def kit_check(asked: str, ran: list[str], tools: list[str]) -> dict[str, Any] | None:
  """What to call next in one of the small tasks of the kit's own check, or None when
  it is done or the task is another: write a word to a file, write what a tool of the
  task's MCP server returns, and work until the kit cancels it."""
  bash = lambda command: {"name": "bash", "args": {"command": command}}
  if (long := re.search(r"into `([\w./-]+/memo\.md)`", asked)) and len(ran) < 8:
    return bash(f"sleep 15; echo 'MOCK step {len(ran) + 1}' >> {long[1]}")
  task = re.search(r"file named `([\w.-]+)`.{0,80}? whose entire content is the single (?:line:\s+(\w+)\s|word the tool returns)", asked, re.DOTALL)
  if not task or len(ran) > (0 if task[2] else 1):
    return None
  if not task[2] and not ran:
    return next(({"name": t, "args": {}} for t in tools if "secret_word" in t), None)
  word = task[2] or next(iter(re.findall(r"MCP-[0-9A-F]{8}", ran[0])), "MOCK")
  return bash(f"printf '{word}\\n' > {task[1]}")


def rehearse(body: dict[str, Any], n: int) -> tuple[int, list[Any]]:
  """The mock's answer to the n-th call, in Google's form. Where a command can be
  run, the first two answers write the file that the task asks for (a zip file with
  nothing in it, or a line of text): a rehearsal is to deliver something too."""
  del n
  parts = [p for m in body.get("contents") or [] for p in m.get("parts") or []]
  asked = " ".join(str(p.get("text") or "") for p in parts[:4])
  file = re.search(r"`(/[^`\s'\"$\\\\]+/(?:output|submission)/[^`\s/'\"$\\\\]+\.\w+)`", asked)
  results = [json.dumps(p) for p in parts if "functionResponse" in p or "function_response" in p]
  tools = [f["name"] for t in body.get("tools") or [] for f in t.get("functionDeclarations") or t.get("function_declarations") or []]
  ran, part = len(results), {"text": "MOCK rehearsal answer: no model was called."}
  if "bash" in tools and (call := kit_check(asked, results, tools)):
    part = {"functionCall": call}
  elif file and ran < 2 and "bash" in tools:
    text = "PK\\005\\006" + "\\000" * 18 if file[1].endswith(".zip") else f"# MOCK rehearsal, version {ran + 1}: no model was called."
    part = {"functionCall": {"name": "bash", "args": {"command": f"sleep {10 * ran}; mkdir -p {shlex.quote(os.path.dirname(file[1]))} && printf '{text}' > {shlex.quote(file[1])}"}}}
  return 200, [{"candidates": [{"content": {"role": "model", "parts": [part]}, "finishReason": "STOP"}],
                "usageMetadata": {"promptTokenCount": len(json.dumps(body)) // 4, "candidatesTokenCount": 10, "thoughtsTokenCount": 5,
                                  "totalTokenCount": len(json.dumps(body)) // 4 + 15}}]


class MockGoogle(http.server.ThreadingHTTPServer):
  """Google on loopback. `script(body, n)` gives (status, pieces): each piece is an
  event or an error, a number of seconds to wait, or None to drop the line."""

  daemon_threads = True

  def __init__(self, script: Any = rehearse):
    super().__init__(("127.0.0.1", 0), MockGoogleHandler)
    self.script, self.calls = script, []
    threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

  def connect(self, host: str, timeout: float) -> http.client.HTTPConnection:
    del host
    return http.client.HTTPConnection("127.0.0.1", self.server_address[1], timeout=timeout)

  def handle_error(self, request: Any, client_address: Any) -> None:
    pass


class MockGoogleHandler(http.server.BaseHTTPRequestHandler):

  def log_message(self, *args: Any) -> None:
    pass

  def do_POST(self) -> None:  # pylint: disable=invalid-name
    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    self.server.calls.append({"path": self.path, "body": body, "headers": {k.lower(): v for k, v in self.headers.items()}})
    status, pieces = self.server.script(body, len(self.server.calls))
    stream = status == 200 and "alt=sse" in self.path
    self.send_response(status)
    self.send_header("Content-Type", "text/event-stream" if stream else "application/json")
    self.end_headers()  # HTTP/1.0: the end of the connection ends the answer
    for piece in pieces:
      if piece is None:
        self.connection.setsockopt(kaggle_proxy.socket.SOL_SOCKET, kaggle_proxy.socket.SO_LINGER, b"\1\0\0\0\0\0\0\0")
        return self.connection.close()
      if isinstance(piece, (int, float)):
        time.sleep(piece)
      else:
        text = json.dumps(piece).encode()
        self.wfile.write(b"data: " + text + b"\r\n\r\n" if stream else text)
        self.wfile.flush()
    return None


# --- command line -------------------------------------------------------------------


def serve(args: argparse.Namespace) -> None:
  keys = {k: os.environ.pop(k, "").strip() for k in ("MODEL_PROXY_KEY", "JUDGE_PROXY_KEY", "LITELLM_KEY", "EXIT_KEY")}
  if min(map(len, keys.values())) < 16 or len(set(keys.values())) < 4:
    raise Refused("bad_keys", ", ".join(keys) + " must be four different keys of 16 characters or more")
  account = Account(args.account)
  mode = account.report()["mode"]
  if (mode == "live") != args.live:
    raise Refused("bad_mode", f"this is a {mode} account: a rehearsal and a paid run never share one")
  if args.live:
    key, connect = sys.stdin.readline().strip(), kaggle_proxy.https_connect
    if not key:
      raise Refused("bad_keys", "--live needs Google's key on standard input")
  else:
    key, connect = "mock", MockGoogle().connect
  desk = Desk(account, args.task, args.room)
  way_out = Exit(args.exit_port, desk, args.bound, keys["EXIT_KEY"], key, connect)
  front = Front((args.host, args.port), {keys["MODEL_PROXY_KEY"]: "solver", keys["JUDGE_PROXY_KEY"]: "judge"}, desk, args.litellm_port, keys["LITELLM_KEY"])
  account.begin(args.task, again=args.again)
  threading.Thread(target=way_out.serve_forever, args=(0.2,), daemon=True).start()
  signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=front.shutdown).start())
  print(f"budget gateway for {args.task} on port {front.server_address[1]}, LiteLLM's way out on port {way_out.server_address[1]}, bound by {args.bound}, "
        + (f"answers of at most {args.room} tokens, " if args.room else "") + ("LIVE on Google" if args.live else "MOCK: nothing leaves this machine"), flush=True)
  front.serve_forever(0.2)
  front.server_close()
  way_out.shutdown()
  way_out.server_close()
  account.end(args.task, cut=True)
  print(json.dumps(account.report()["tasks"].get(args.task, {"phase": account.phase(args.task)})), flush=True)


def main(argv: list[str] | None = None) -> int:
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  p = parser.add_subparsers(dest="command", required=True).add_parser("serve")
  p.add_argument("--account", required=True)
  p.add_argument("--task", required=True)
  p.add_argument("--bound", choices=("model", "payload"), default="model")
  p.add_argument("--room", type=int, default=0, metavar="N", help="stop the solver's answers at N tokens, and tell the harness nothing of the money")
  p.add_argument("--again", action="store_true", help="go on with a task whose process died, with the money it has left")
  p.add_argument("--host", default="0.0.0.0")  # the task containers come in over the Docker bridge
  p.add_argument("--port", type=int, default=4000)
  p.add_argument("--litellm-port", type=int, default=4100)
  p.add_argument("--exit-port", type=int, default=4200)
  p.add_argument("--live", action="store_true", help="call Google; without it the answers are a mock")
  args = parser.parse_args(argv)
  try:
    serve(args)
  except (Refused, OSError) as exc:
    print(f"::error::{exc}", flush=True)
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
