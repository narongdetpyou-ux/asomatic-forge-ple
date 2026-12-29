# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""A model proxy with a ledger, and a mock of Kaggle's Model Proxy behind it.

tools/dev_budget_gateway.py is built on the proxy, and the tests run the harness
against the mock. Chat Completions requests go through as they are (streaming,
tool calls and usage included). A request is never sent twice, and there is no
other provider to fall back to. The ledger keeps request ids, roles, token
counts, times and outcomes: no prompt, answer, key or quota balance.

Nothing here leaves the machine. The way to Kaggle itself was taken out on 22 Dec
2026, after the competition's FAQ said that its Model Proxy is not for dev runs
(kaggle.com/competitions/physical-engineerings-last-exam/discussion/771070).

  python3 tools/kaggle_proxy.py check --tasks a,b --dev-set ple/eval/dev_set.yaml
  MODEL_PROXY_KEY=... python3 tools/kaggle_proxy.py serve --task a --campaign c --ledger a.jsonl
  python3 tools/kaggle_proxy.py summary a.jsonl
"""

import argparse
import contextlib
import datetime
import decimal
import hmac
import http.client
import http.server
import json
import os
import re
import secrets
import select
import signal
import socket
import sys
import threading
import time
from urllib.parse import urlsplit

MODEL = "gpt-oss-120b"  # the name the kit and the harness use
JUDGE_MODEL = MODEL + "-judge"  # the name the kit gives judge calls
UPSTREAM_MODEL = "openai/gpt-oss-120b"
TOKEN_HOST = "api.kaggle.com"
TOKEN_PATH = "/v1/models.ModelProxyApiService/CreateDefaultModelProxyToken"
HOSTS = (".kaggle.com", ".kaggle.net")

RENEW_SEC = 120  # a token with less time left is renewed before a request
CONNECT_SEC = 20
READ_SEC = 600  # the longest silence from Kaggle in the middle of a request
MAX_BODY = 32 << 20
MAX_ANSWER = 32 << 20
MAX_REQUESTS = 400
MAX_TOKENS = 12_000_000
# Tokens set aside for a request before it leaves: a byte-level tokenizer never
# makes more tokens than bytes, plus what the chat template adds on its own.
TEMPLATE_TOKENS = 2_000
MAX_OUTPUT = 131_072  # the model's whole context, when a request names no limit

BAD_REQUEST = (400, 404, 413, 422)  # the harness's to correct, so not a failure
# Words that mark a text as being about the account: it goes to no log.
ACCOUNT_WORDS = re.compile(r"(?i)quota|credit|balance|billing|refill|reset|usd|\$")


class Refused(Exception):
  """A setting, address or token that must not be used. Nothing was sent."""


class Stop(Exception):
  """No more requests for this task: the harness finishes with what it has."""

  def __init__(self, code, message):
    super().__init__(message)
    self.code = code


# --- the route ------------------------------------------------------------------


def gradings(text):
  """Task id -> grading, from the text of the kit's eval/dev_set.yaml."""
  found, task = {}, None
  for line in text.splitlines():
    if m := re.match(r"- id:\s*(\S+)\s*$", line):
      task = m[1]
    elif task and (m := re.match(r"\s+grading:\s*(\S+)\s*$", line)):
      found[task] = m[1]
  return found


def check_tasks(tasks, dev_set, judge=False):
  """Refuses tasks this proxy cannot measure, before any model call."""
  known = gradings(dev_set)
  if not tasks:
    raise Refused("no task is named")
  if len(set(tasks)) != len(tasks):
    raise Refused("a task is named twice")
  for task in tasks:
    if known.get(task) not in ("checks", "rubric", "checks-judge"):
      raise Refused(f"{task}: not in the dev set, or its grading is unknown")
  asks = [t for t in tasks if known[t] != "checks"]
  if asks and not judge:
    raise Refused("NOT EVALUATED, no judge is enabled here: " + ", ".join(asks))


def chat_url(base_uri):
  """(host, path) of Chat Completions under the address Kaggle gave."""
  try:
    u = urlsplit(base_uri)
    host, port = (u.hostname or "").lower(), u.port
  except (AttributeError, ValueError):
    raise Refused("Kaggle's proxy address cannot be read") from None
  if (u.scheme != "https" or port not in (None, 443) or u.username or u.password
      or u.query or u.fragment or not host.endswith(HOSTS)):
    raise Refused("Kaggle's proxy address is not an https address under kaggle.com or kaggle.net")
  path = u.path.rstrip("/").removesuffix("/v1").removesuffix("/openapi")
  return host, path + "/openapi/v1/chat/completions"


def https_connect(host, timeout):
  """A verified TLS connection. http.client follows no redirect."""
  return http.client.HTTPSConnection(host, timeout=timeout)


class Tokens:
  """The short-lived proxy token, renewed before a request when it runs out."""

  def __init__(self, key, connect):
    self.key, self.connect = key, connect
    self.lock = threading.Lock()
    self.token, self.expires, self.target = None, 0.0, None

  def get(self):
    """Returns (host, path, token), or raises Refused."""
    with self.lock:
      if self.token is None or self.expires - time.time() < RENEW_SEC:
        self.renew()
      return *self.target, self.token

  def renew(self):
    self.token = None
    conn = self.connect(TOKEN_HOST, CONNECT_SEC)
    try:
      conn.request("POST", TOKEN_PATH, b"{}", {
          "Authorization": "Bearer " + self.key, "Content-Type": "application/json",
          "Accept": "application/json", "User-Agent": "model-proxy/1.0"})
      resp = conn.getresponse()
      status, data = resp.status, resp.read(1 << 18)
    except (OSError, http.client.HTTPException) as exc:
      raise Refused(f"Kaggle gave no proxy token ({type(exc).__name__})") from None
    finally:
      conn.close()
    if status != 200:
      raise Refused(f"Kaggle gave no proxy token (HTTP {status})")
    try:
      answer = json.loads(data)
      token = answer["token"]
      expires = datetime.datetime.fromisoformat(answer["expiryTime"].replace("Z", "+00:00"))
      if expires.tzinfo is None or not isinstance(token, str) or not token.strip():
        raise ValueError
      expires = expires.timestamp()
    except (AttributeError, KeyError, TypeError, ValueError):
      raise Refused("Kaggle's token answer has an unexpected form") from None
    if expires <= time.time() + 5:
      raise Refused("Kaggle's proxy token has expired already")
    self.target = chat_url(answer.get("baseUri"))
    self.token, self.expires = token.strip(), expires


# --- the ledger -----------------------------------------------------------------


def read_usage(usage):
  """Token counts from a usage object, or None when any of them cannot be right."""
  if not isinstance(usage, dict):
    return None
  p, o = usage.get("prompt_tokens"), usage.get("completion_tokens")
  c = (usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0
  r = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0
  if any(type(x) is not int or x < 0 for x in (p, o, c, r)) or c > p or r > o:
    return None
  return {"prompt": p, "cached": c, "completion": o, "reasoning": r}


def stated_cost(usage):
  """What an answer says it cost, in nano-USD, or None. It is Kaggle's figure for
  one request, not what the quota lost, so a run's cost stays NOT EVALUATED."""
  cost = usage.get("cost") if isinstance(usage, dict) else None
  try:
    parts = [decimal.Decimal(str(cost[f"{k}_tokens_cost_nanodollars"])) for k in ("input", "output")]
  except (KeyError, TypeError, decimal.InvalidOperation):
    return None
  return int(sum(parts)) if all(p.is_finite() and p >= 0 for p in parts) else None


def speaks(part):
  """Whether a delta or a message holds text or a tool call, not only hidden thinking."""
  return isinstance(part, dict) and bool(part.get("content") or part.get("tool_calls"))


class Ledger:
  """One task's requests in an append-only file.

  `open` is on disk before a request leaves and `close` after its outcome is
  known. A request without a complete usage keeps all the tokens set aside for
  it, also after a restart; a restart never gives back what was used. One failed
  request stops the task: the harness would ask for the same again.
  """

  def __init__(self, path, campaign, task, max_requests=MAX_REQUESTS, max_tokens=MAX_TOKENS):
    self.path, self.lock = path, threading.Lock()
    self.name = {"campaign": campaign, "task": task, "provider": "kaggle", "model": MODEL, "mode": "mock"}
    self.max_requests, self.max_tokens = max_requests, max_tokens
    self.requests = self.used = 0
    self.pending, self.stopped = {}, None
    for row in read_ledger(path):
      if row["ev"] == "start" and any(row.get(k) != v for k, v in self.name.items()):
        raise Refused("the ledger belongs to another campaign, task, model or mode")
      self.apply(row)
    if self.pending:  # the last process died with requests out
      self.stopped = self.stopped or ("kaggle_stopped", "an earlier run left requests with an unknown outcome")
    self.write({"ev": "start", **self.name})

  def write(self, row):
    row = {"t": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds"), **row}
    with open(self.path, "ab") as f:
      f.write(json.dumps(row).encode() + b"\n")
      f.flush()
      os.fsync(f.fileno())

  def apply(self, row):
    if row["ev"] == "open":
      self.requests += 1
      self.used += row["upper"]
      self.pending[row["id"]] = row["upper"]
    elif row["ev"] == "close":
      upper = self.pending.pop(row["id"])
      if row["state"] == "not_sent":
        self.used -= upper
      elif row["usage"]:
        total = row["usage"]["prompt"] + row["usage"]["completion"]
        self.used += total - upper
        if total > upper:
          self.stopped = self.stopped or ("cap_breach", "a request used more tokens than were set aside for it")
      if row["failed"]:
        self.stopped = self.stopped or ("kaggle_stopped", "Kaggle failed a request, so nothing more is sent")
    elif row["ev"] == "stop":
      self.stopped = self.stopped or (row["code"], row["why"])

  def add(self, row):
    before = self.stopped
    self.write(row)
    self.apply(row)
    if self.stopped and not before and row["ev"] != "stop":
      self.write({"ev": "stop", "code": self.stopped[0], "why": self.stopped[1]})

  def open(self, role, upper):
    """Sets tokens aside and returns the request's id, or raises Stop."""
    with self.lock:
      stop = self.stopped
      if not stop and self.requests >= self.max_requests:
        stop = ("task_budget_exhausted", f"the task's {self.max_requests} requests are used up")
      if not stop and self.used + upper > self.max_tokens:
        stop = ("task_budget_exhausted", f"the task's {self.max_tokens} tokens do not cover this request")
      if stop:
        self.write({"ev": "denied", "role": role, "why": stop[0]})
        raise Stop(*stop)
      rid = f"r{self.requests + 1:04d}-{secrets.token_hex(4)}"
      self.add({"ev": "open", "id": rid, "role": role, "upper": upper})
      return rid

  def close(self, rid, state, usage=None, failed=False, **info):
    """Records a request's outcome once; a second outcome changes nothing."""
    with self.lock:
      if rid in self.pending:
        self.add({"ev": "close", "id": rid, "state": state, "usage": usage, "failed": failed, **info})
      return self.stopped

  def stop(self, code, why):
    with self.lock:
      if not self.stopped:
        self.add({"ev": "stop", "code": code, "why": why})
      return self.stopped

  def denied(self, role, why):
    with self.lock:
      self.write({"ev": "denied", "role": role, "why": why})


def read_ledger(path):
  """The ledger's rows; Refused when the file is damaged."""
  if not os.path.exists(path):
    return []
  rows, seen = [], {}
  try:
    with open(path, "rb") as f:
      for line in f.read().splitlines():
        row = json.loads(line)
        kind, rid = row["ev"], row.get("id")
        if kind == "open":
          if rid in seen or type(row["upper"]) is not int:
            raise ValueError
          seen[rid] = "open"
        elif kind == "close":
          if seen.get(rid) != "open" or "usage" not in row or "failed" not in row:
            raise ValueError
          seen[rid] = row["state"]
        rows.append(row)
  except (KeyError, TypeError, ValueError):
    raise Refused(f"the ledger {os.path.basename(path)} is damaged: settle it by hand before running again") from None
  return rows


def summarize(path):
  """Counts per role. A cost that was not measured is None, never zero."""
  rows = read_ledger(path)
  if not rows:
    raise Refused("there is no ledger to summarize")
  out = {k: rows[0].get(k) for k in ("campaign", "task", "provider", "model", "mode")}
  opened = {r["id"]: r for r in rows if r["ev"] == "open"}
  closed = {r["id"]: r for r in rows if r["ev"] == "close"}
  roles = {}
  for rid, row in opened.items():
    end = closed.get(rid, {"state": "unknown", "usage": None})
    role = roles.setdefault(row["role"], {
        "requests": 0, "states": {}, "prompt": 0, "cached": 0, "completion": 0, "reasoning": 0,
        "without_usage": 0, "tokens_kept_aside": 0, "empty_answers": 0})
    role["requests"] += 1
    role["states"][end["state"]] = role["states"].get(end["state"], 0) + 1
    role["empty_answers"] += end.get("empty") is True
    if end["usage"]:
      for k, v in end["usage"].items():
        role[k] += v
    elif end["state"] != "not_sent":
      role["without_usage"] += 1
      role["tokens_kept_aside"] += row["upper"]
  denied = {}
  for row in rows:
    if row["ev"] == "denied":
      denied[row["why"]] = denied.get(row["why"], 0) + 1
  stops = [r["code"] for r in rows if r["ev"] == "stop"]
  out.update(roles=roles, denied=denied, stopped=stops[0] if stops else None,
             cost_usd=None, cost_status="NOT EVALUATED")
  return out


def quota_change(before, after):
  """What moved in the AI Models quota between two GetModelProxyQuotas answers.

  Returns (usd, why). The daily and monthly figures count the same spend, so they
  are compared, never added. usd is None (NOT EVALUATED) unless both could be read, neither
  was reset in between and both moved by the same amount above zero.
  """
  def rows(answer):
    found = {}
    for r in answer.get("quotaBalances") or []:
      period = str(r.get("refillPeriod")).upper().split("_")[-1]
      period = {"1": "DAILY", "2": "MONTHLY"}.get(period, period)
      try:
        used = decimal.Decimal(str(r["quotaUsed"]))
      except (KeyError, decimal.InvalidOperation):
        used = None  # a missing amount is unknown, not zero
      found[period] = (used, str(r.get("totalQuotaAllowed")), str(r.get("refillTime")))
    return found

  old, new, moved = rows(before), rows(after), {}
  for period in ("DAILY", "MONTHLY"):
    a, b = old.get(period), new.get(period)
    if not a or not b or a[0] is None or b[0] is None:
      return None, f"the {period.lower()} quota could not be read"
    if a[1:] != b[1:] or b[0] < a[0]:
      return None, f"the {period.lower()} quota period changed in between"
    moved[period] = b[0] - a[0]
  if moved["DAILY"] != moved["MONTHLY"]:
    return None, "the daily and monthly quotas moved by different amounts"
  if moved["DAILY"] <= 0:
    return None, "the quota has not moved yet"
  return moved["DAILY"], "both quotas moved by this amount"


# --- the proxy ------------------------------------------------------------------


class Meter:
  """Reads usage and the finish reason off an event stream as it passes."""

  def __init__(self):
    self.usage, self.finished, self.done = None, False, False
    self.failed, self.bad = False, None  # an error in the stream: Kaggle's, or the request's
    self.empty = True  # until a piece holds text or a tool call
    self.shapes = {}  # how many pieces had which fields, for a harness that fails on one
    self.held = b""  # what goes on only when the answer is whole

  def whole(self):
    return self.finished and not self.failed

  def line(self, line):
    """Notes one line and returns it as it may go on to the harness. [DONE] and an
    error are held back: the outcome is on record before the harness can act on it."""
    if not line.startswith(b"data:"):
      return line
    data = line[5:].strip()
    if data == b"[DONE]":
      self.done = self.finished = True
      return b""
    try:
      event = json.loads(data)
    except ValueError:
      return line
    if not isinstance(event, dict):
      return line
    fields = shape(event)
    if fields in self.shapes or len(self.shapes) < 12:
      self.shapes[fields] = self.shapes.get(fields, 0) + 1
    if event.get("error"):
      self.done, self.bad = True, bad_request(event["error"])
      self.failed = self.bad is None
      return b""
    # the last usage is the request's total: earlier ones are running counts
    self.usage = event.get("usage") or self.usage
    for choice in event.get("choices") or []:
      if isinstance(choice, dict):
        self.finished = self.finished or bool(choice.get("finish_reason"))
        self.empty = self.empty and not speaks(choice.get("delta"))
    return line


def shape(value, depth=8):
  """The field names of a piece and which are null, never what the fields say."""
  if isinstance(value, dict) and depth:
    names = [(k if re.fullmatch(r"[A-Za-z_]{1,40}", k) else "?") + shape(v, depth - 1) for k, v in value.items()]
    return "{" + ",".join(sorted(names))[:400] + "}"
  if isinstance(value, list) and depth:
    return "[" + (shape(value[0], depth - 1) if value else "") + "]"
  return "=null" if value is None else ""


def bad_request(error, status=None):
  """The error to pass on when the request itself was at fault, else None.

  A text about the account is never passed on: it can name a quota or its reset
  time.
  """
  if isinstance(error, dict) and isinstance(error.get("error"), dict):
    error = error["error"]
  error = error if isinstance(error, dict) else {"message": str(error or "")}
  kind = {k: str(error[k])[:80] for k in ("type", "code") if error.get(k)}
  text = str(error.get("message") or error.get("detail") or "bad request")[:1000]
  bad = status in BAD_REQUEST if status else (
      "invalid_request" in kind.get("type", "") or "context_length" in kind.get("code", ""))
  return {**kind, "message": text} if bad and not ACCOUNT_WORDS.search(f"{kind} {text}") else None


def as_events(answer):
  """A whole answer as an event stream, for a harness that asked for one."""
  head = {k: answer.get(k) for k in ("id", "created", "model")}
  head["object"] = "chat.completion.chunk"
  events = []
  for choice in answer.get("choices") or []:
    delta = dict(choice.get("message") or {})
    if delta.get("tool_calls"):
      delta["tool_calls"] = [{"index": i, **c} for i, c in enumerate(delta["tool_calls"])]
    events.append({**head, "choices": [
        {"index": choice.get("index", 0), "delta": delta, "finish_reason": choice.get("finish_reason")}]})
  events.append({**head, "choices": [], "usage": answer.get("usage")})
  return b"".join(sse(e) for e in events)


def sse(event):
  return b"data: " + json.dumps(event).encode() + b"\n\n"


class Proxy(http.server.ThreadingHTTPServer):
  """`keys` maps each accepted key to its role: the runner decides who is the
  solver and who the judge, not the name in the request."""

  daemon_threads = True
  names = {"solver": MODEL, "judge": JUDGE_MODEL}  # what each role may ask for
  upstream = {"solver": UPSTREAM_MODEL, "judge": UPSTREAM_MODEL}  # what the provider calls it

  def __init__(self, address, keys, ledger, tokens, connect):
    super().__init__(address, Handler)
    self.keys, self.ledger, self.tokens, self.connect = keys, ledger, tokens, connect

  def tell(self, rid):
    """Headers for the answer to a request."""
    del rid
    return {}

  def meter(self, rid):
    del rid
    return Meter()

  def reserve(self, role, body, payload):
    """Sets the most a request can take aside, or raises Stop. Returns the
    request's id and the payload to send."""
    room = body.get("max_completion_tokens") or body.get("max_tokens")
    room = room if type(room) is int and room > 0 else MAX_OUTPUT
    return self.ledger.open(role, len(payload) + TEMPLATE_TOKENS + room), payload

  def handle_error(self, request, client_address):
    exc = sys.exc_info()[1]
    if not isinstance(exc, OSError):  # a dropped connection is the harness's choice
      print(f"proxy error: {type(exc).__name__}", file=sys.stderr, flush=True)


class Handler(http.server.BaseHTTPRequestHandler):
  protocol_version = "HTTP/1.1"
  server_version, sys_version = "proxy", ""
  told = {}  # headers that go with the answer to the request at hand

  def log_message(self, *args):
    pass  # the ledger is the record

  def do_GET(self):  # pylint: disable=invalid-name
    path = self.path.rstrip("/")
    if path in ("/health", "/health/liveliness"):
      self.answer(200, {"status": "ok"})
    elif path not in ("/v1/models", "/models"):
      self.refuse(404, "not_found", "unknown path")
    elif not self.role():
      self.refuse(401, "bad_key", "unknown key")
    else:
      self.answer(200, {"object": "list", "data": [{"id": self.server.names["solver"], "object": "model"}]})

  def do_POST(self):  # pylint: disable=invalid-name
    length = self.headers.get("Content-Length") or ""
    if not length.isdigit() or int(length) > MAX_BODY:
      return self.refuse(413 if length.isdigit() else 411, "bad_length", "a Content-Length up to 32 MiB is needed")
    data = self.rfile.read(int(length))
    if self.path.rstrip("/") not in ("/v1/chat/completions", "/chat/completions"):
      return self.refuse(404, "not_found", "this proxy serves Chat Completions only")
    role = self.role()
    if not role:
      return self.refuse(401, "bad_key", "unknown key")
    try:
      body = json.loads(data)
      if not isinstance(body, dict):
        raise ValueError
    except ValueError:
      return self.refuse(400, "bad_json", "the request is not a JSON object")
    if body.get("model") != self.server.names[role]:
      self.server.ledger.denied(role, "model_not_allowed")
      return self.refuse(403, "model_not_allowed", f"this key may not use {str(body.get('model'))[:80]!r}")
    if body.get("n") not in (None, 1):
      return self.refuse(400, "one_answer", "n must be 1")
    return self.forward(role, body)

  def role(self):
    given = (self.headers.get("Authorization") or "").removeprefix("Bearer ").strip().encode()
    return next((role for key, role in self.server.keys.items() if hmac.compare_digest(key.encode(), given)), None)

  def forward(self, role, body):
    """Sends one request once, and records what is known of it afterwards."""
    server, ledger = self.server, self.server.ledger
    stream = body.get("stream") is True
    body = {**body, "model": server.upstream[role]}
    if stream:
      body["stream_options"] = {**(body.get("stream_options") or {}), "include_usage": True}
    payload = json.dumps(body, separators=(",", ":")).encode()
    try:
      rid, payload = server.reserve(role, body, payload)
    except Stop as stop:
      return self.refuse(402, stop.code, str(stop))
    began = time.monotonic()

    def close(state, usage=None, failed=False, **info):
      return ledger.close(rid, state, usage, failed, dur_s=round(time.monotonic() - began, 2), **info)

    try:
      host, path, token = server.tokens.get()
    except Refused as exc:
      close("not_sent", note=str(exc))
      return self.refuse(402, *ledger.stop("no_token", str(exc)))
    conn = server.connect(host, CONNECT_SEC)
    try:
      conn.connect()
    except OSError as exc:
      close("not_sent", note=type(exc).__name__)
      return self.refuse(503, "unreachable", "the provider could not be reached; nothing was sent")
    if hung_up(self.connection):  # while the token or the connection was made
      conn.close()
      close("not_sent", note="the harness dropped the request")
      return None
    # From here on the request may reach Kaggle: whatever happens is recorded,
    # and nothing is sent again.
    sock = conn.sock
    sock.settimeout(READ_SEC)
    finished, gone = threading.Event(), threading.Event()
    threading.Thread(target=watch, args=(self.connection, sock, finished, gone), daemon=True).start()
    started = False  # the harness has a 200 and part of the stream
    try:
      conn.request("POST", path, payload, {
          "Authorization": "Bearer " + token, "Content-Type": "application/json",
          "Accept": "text/event-stream" if stream else "application/json", "User-Agent": "model-proxy/1.0"})
      resp = conn.getresponse()
      self.told = server.tell(rid)
      kind = (resp.getheader("Content-Type") or "").lower()
      if resp.status != 200:
        return self.pass_error(resp, close)
      if stream and kind.startswith("text/event-stream"):
        meter = server.meter(rid)
        self.start_stream()
        started = True
        self.relay(resp, meter)
        if meter.bad:
          close("refused", http=200, stream="native", shapes=meter.shapes)
          return self.end_stream(sse({"error": meter.bad}))
        if not meter.whole():
          close("unknown", failed=True, http=200, stream="native", shapes=meter.shapes,
                note="an error in the stream" if meter.failed else "no finish reason")
          self.close_connection = True  # the harness sees a cut stream, not an answer
          return None
        close("answered", read_usage(meter.usage), http=200, stream="native", empty=meter.empty,
              cost_nano=stated_cost(meter.usage), shapes=meter.shapes)
        self.end_stream(meter.held + b"data: [DONE]\n\n")
        return None
      data = resp.read(MAX_ANSWER + 1)
      answer = json.loads(data)
      if len(data) > MAX_ANSWER or not answer.get("choices"):
        raise ValueError("no answer in it")
      usage = read_usage(answer.get("usage"))
      info = {"http": 200, "empty": not any(speaks(c.get("message")) for c in answer["choices"]),
              "cost_nano": stated_cost(answer.get("usage")), "shapes": {shape(answer): 1}}
      if stream:  # Kaggle did not stream: the harness gets the whole answer as one event
        data = as_events(answer) + b"data: [DONE]\n\n"
        close("answered", usage, stream="whole", **info)
        self.start_stream()
        started = True
        self.end_stream(data)
      else:
        close("answered", usage, stream="none", **info)
        self.answer(200, answer)
    except Exception as exc:  # pylint: disable=broad-except
      # Kaggle's failure, unless the harness has left; a no-op when the outcome
      # is on record already
      left = gone.is_set() or hung_up(self.connection)
      stopped = close("unknown", failed=not left, stream="cut" if started else "none",
                      note="the harness dropped the request" if left else type(exc).__name__)
      self.close_connection = True  # a cut stream ends without its last chunk
      if stopped and not started and not left:
        with contextlib.suppress(OSError):
          self.refuse(402, *stopped)
    finally:
      finished.set()
      conn.close()
    return None

  def pass_error(self, resp, close):
    """An error status from Kaggle: recorded, then passed on without account details."""
    status = resp.status
    try:
      detail = json.loads(resp.read(1 << 16))
    except ValueError:
      detail = None
    error = bad_request(detail, status)
    stopped = close("refused" if status < 500 else "unknown", failed=not error, http=status, stream="none")
    if stopped:
      return self.refuse(402, *stopped)
    return self.answer(status, {"error": error or {"type": "proxy", "message": f"the provider answered HTTP {status}"}})

  def relay(self, resp, meter):
    """Passes the stream on line by line as it arrives, up to [DONE] or an error."""
    rest = b""
    while not meter.done and (data := resp.read1(1 << 16)):
      *lines, rest = (rest + data).split(b"\n")
      out = b""
      for line in lines:
        out += meter.line(line) + b"\n"
        if meter.done:
          break
      if out:
        self.send_chunk(out)
    if rest and not meter.done:
      self.send_chunk(meter.line(rest) + b"\n")

  def start_stream(self):
    self.send_response(200)
    self.send_header("Content-Type", "text/event-stream")
    self.send_header("Cache-Control", "no-cache")
    self.tell()
    self.chunked = self.request_version != "HTTP/1.0"
    if self.chunked:
      self.send_header("Transfer-Encoding", "chunked")
    else:
      self.close_connection = True
    self.end_headers()

  def send_chunk(self, data):
    self.wfile.write(b"%x\r\n%s\r\n" % (len(data), data) if self.chunked else data)

  def end_stream(self, data):
    self.send_chunk(data)
    if self.chunked:
      self.wfile.write(b"0\r\n\r\n")

  def answer(self, status, obj):
    data = json.dumps(obj).encode()
    self.send_response(status)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(data)))
    self.tell()
    self.end_headers()
    self.wfile.write(data)

  def tell(self):
    told, self.told = self.told, {}
    for name, value in told.items():
      self.send_header(name, value)

  def refuse(self, status, code, message):
    if status in (411, 413):
      self.close_connection = True  # the body was not read
    self.answer(status, {"error": {"type": "proxy", "code": code, "message": message}})


def hung_up(client):
  """Whether the other end of a connection has closed it."""
  try:
    return bool(select.select([client], [], [], 0)[0]) and not client.recv(1, socket.MSG_PEEK)
  except (OSError, ValueError):
    return True


def watch(client, upstream, finished, gone):
  """Drops the request at Kaggle as soon as the harness drops it here."""
  while not finished.wait(0.2):
    if hung_up(client):
      gone.set()
      with contextlib.suppress(OSError):
        upstream.shutdown(socket.SHUT_RDWR)
      return


# --- the mock ---------------------------------------------------------------------


def rehearse(body, n):
  """The mock's answers: write a marked placeholder where the task names a path
  the harness listed, then answer. No model is called.

  Without tools in the request the call comes as Kaggle passed it on in the live
  run of 22 Dec 2026: gpt-oss's own markup as the text of the answer.
  """
  del n
  said = [str(m.get("content")) for m in body["messages"] if m.get("role") != "system"]
  if not any(m.get("role") == "tool" for m in body["messages"]) and not any("[output of " in text for text in said):
    listed = re.search(r"asks? you to produce: (.+?)\. Confirm", " ".join(said), re.S)
    paths = [p.strip() for p in listed[1].split(",")] if listed else []
    arguments = {"command": "; ".join(["pwd"] + [
        f"mkdir -p \"$(dirname '{p}')\" && {{ [ -e '{p}' ] || echo 'MOCK rehearsal: no model wrote this' > '{p}'; }}"
        for p in paths if "'" not in p])}
    if body.get("tools"):
      message, finish = {"role": "assistant", "content": None, "tool_calls": [{
          "id": "call_mock_1", "type": "function",
          "function": {"name": "bash", "arguments": json.dumps(arguments)}}]}, "tool_calls"
    else:
      message, finish = {"role": "assistant", "content": (
          "<|start|>assistant<|channel|>commentary to=tool code<|message|>"
          + json.dumps({"name": "bash", "arguments": arguments}) + "\n<|call|>")}, "stop"
  else:
    message, finish = {"role": "assistant", "content": "MOCK rehearsal answer: no model was called."}, "stop"
  answer = {"id": "mock", "created": 0, "model": UPSTREAM_MODEL,
            "choices": [{"index": 0, "message": message, "finish_reason": finish}],
            "usage": {"prompt_tokens": len(json.dumps(body)) // 4, "completion_tokens": 40}}
  if not body.get("stream"):
    return 200, "application/json", [json.dumps(answer).encode()]
  return 200, "text/event-stream", [as_events(answer), b"data: [DONE]\n\n"]


class MockKaggle(http.server.ThreadingHTTPServer):
  """Kaggle's two endpoints on loopback, for rehearsals and tests.

  `script(body, n)` gives (status, content type, parts) for the n-th chat
  request. A part is bytes to send, a number of seconds to wait, or None to
  drop the connection there.
  """

  daemon_threads = True
  account = "mock-account-key"

  def __init__(self, script=rehearse, base="https://mock.kaggle.net/models", ttl=3600):
    super().__init__(("127.0.0.1", 0), MockHandler)
    self.script, self.base, self.ttl = script, base, ttl
    self.token_calls, self.chats, self.dropped = 0, [], threading.Event()
    threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

  def connect(self, host, timeout):
    del host  # every address leads here
    return http.client.HTTPConnection("127.0.0.1", self.server_address[1], timeout=timeout)

  def handle_error(self, request, client_address):
    pass


class MockHandler(http.server.BaseHTTPRequestHandler):
  protocol_version = "HTTP/1.1"

  def log_message(self, *args):
    pass

  def do_POST(self):  # pylint: disable=invalid-name
    mock = self.server
    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    given = self.headers.get("Authorization")
    if self.path == TOKEN_PATH:
      mock.token_calls += 1
      status, kind = (200 if given == "Bearer " + mock.account else 401), "application/json"
      until = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=mock.ttl)
      parts = [json.dumps({"baseUri": mock.base, "token": f"mock-token-{mock.token_calls}",
                           "expiryTime": until.isoformat().replace("+00:00", "Z")}).encode()]
    else:
      mock.chats.append({"path": self.path, "auth": given, "body": body, "headers": dict(self.headers)})
      status, kind, parts = mock.script(body, len(mock.chats))
    self.send_response(status)
    self.send_header("Content-Type", kind)
    if status in (301, 302, 307, 308):
      self.send_header("Location", "https://elsewhere.example/openapi/v1/chat/completions")
    self.send_header("Transfer-Encoding", "chunked")
    self.end_headers()
    try:
      for part in parts:
        if part is None:
          self.close_connection = True
          self.connection.shutdown(socket.SHUT_RDWR)
          return
        if isinstance(part, (int, float)):
          if select.select([self.connection], [], [], part)[0]:  # the proxy hung up
            raise BrokenPipeError
          continue
        self.wfile.write(b"%x\r\n%s\r\n" % (len(part), part))
      self.wfile.write(b"0\r\n\r\n")
    except OSError:
      mock.dropped.set()
      self.close_connection = True


# --- command line -------------------------------------------------------------------


def serve(args):
  solver, judge = (os.environ.pop(k, "").strip() for k in ("MODEL_PROXY_KEY", "JUDGE_PROXY_KEY"))
  if len(solver) < 16 or (judge and (len(judge) < 16 or judge == solver)):
    raise Refused("MODEL_PROXY_KEY (and JUDGE_PROXY_KEY, if used) must be separate keys of 16 characters or more")
  mock = MockKaggle()
  ledger = Ledger(args.ledger, args.campaign, args.task, args.max_requests, args.max_tokens)
  keys = {solver: "solver", **({judge: "judge"} if judge else {})}
  proxy = Proxy((args.host, args.port), keys, ledger, Tokens(mock.account, mock.connect), mock.connect)
  signal.signal(signal.SIGTERM, lambda *_: threading.Thread(target=proxy.shutdown).start())
  print(f"{MODEL} proxy for {args.task} on port {proxy.server_address[1]}, MOCK: nothing leaves this machine;"
        f" judge {'on' if judge else 'off'}", flush=True)
  proxy.serve_forever(0.2)
  proxy.server_close()


def main(argv=None):
  parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
  commands = parser.add_subparsers(dest="command", required=True)
  p = commands.add_parser("check", help="refuse a wrong task before anything is sent")
  p.add_argument("--tasks", required=True)
  p.add_argument("--dev-set", required=True)
  p.add_argument("--judge", action="store_true")
  p = commands.add_parser("serve", help="run the proxy for one task")
  p.add_argument("--task", required=True)
  p.add_argument("--campaign", required=True)
  p.add_argument("--ledger", required=True)
  p.add_argument("--host", default="0.0.0.0")  # the task containers come in over the Docker bridge
  p.add_argument("--port", type=int, default=4000)
  p.add_argument("--max-requests", type=int, default=MAX_REQUESTS)
  p.add_argument("--max-tokens", type=int, default=MAX_TOKENS)
  p = commands.add_parser("summary", help="print a ledger's totals as JSON")
  p.add_argument("ledger")
  args = parser.parse_args(argv)
  try:
    if args.command == "check":
      with open(args.dev_set, encoding="utf-8") as f:
        check_tasks([t.strip() for t in args.tasks.split(",") if t.strip()], f.read(), args.judge)
      print(f"ready for {args.tasks}")
    elif args.command == "serve":
      serve(args)
    else:
      print(json.dumps(summarize(args.ledger), indent=2))
  except Refused as exc:
    print(f"::error::{exc}", flush=True)
    return 1
  return 0


if __name__ == "__main__":
  sys.exit(main())
