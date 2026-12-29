# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""B03, B04, B05 and B07: nothing that costs money gets past the account.

Google is a mock on loopback. LiteLLM's place is taken by a stand-in that does
what version 1.90.0 was seen to do; set PLE_LITELLM to its `litellm` command to
run the same tests through the real one."""

import contextlib
import http.client
import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
import zipfile

import rig  # skips on a bare Python
import yaml
import dev_budget as budget  # pylint: disable=g-bad-import-order
import dev_budget_gateway as gateway
from dev_budget import Account, Refused
from test_budget_account import dev_set

DECEMBER = 1_797_940_800
MODEL, LITE, NEON = "gemini-3.8-flash", "gemini-3.1-flash-lite", "gemini-4-neon"
PLAN = budget.plan()
CHECKS, RUBRIC = "roof-deck-design", "les-mesh-resolution"
SOLVER, JUDGE, MASTER, WORD = "sk-solver-0123456789", "sk-judge-0123456789", "sk-litellm-0123456789", "exit-0123456789abcd"
HELLO = {"model": MODEL, "messages": [{"role": "user", "content": "hello"}], "max_completion_tokens": 1_000}
TOOL = {"type": "function", "function": {"name": "bash", "description": "run", "parameters": {"type": "object", "properties": {"command": {"type": "string"}}}}}


def event(text="", usage=None, finish=None):
  candidate = {"content": {"role": "model", "parts": [{"text": text}]}, **({"finishReason": finish} if finish else {})}
  prompt, cached, seen, thought = usage or (0, 0, 0, 0)
  return {"candidates": [candidate], **({"usageMetadata": {
      "promptTokenCount": prompt, "cachedContentTokenCount": cached, "candidatesTokenCount": seen, "thoughtsTokenCount": thought,
      "totalTokenCount": prompt + seen + thought}} if usage else {})}


def answer(*usage):
  """A whole answer in three pieces, each with the counts so far."""
  prompt, cached, seen, thought = usage or (100, 60, 20, 30)
  return lambda body, n: (200, [event("he", (prompt, cached, 1, thought // 2)), event("llo", (prompt, cached, seen, thought)), event("", (prompt, cached, seen, thought), "STOP")])


def whole(script):
  """The same answer for a call that did not ask for a stream."""
  def play(body, n):
    status, pieces = script(body, n)
    return status, pieces[-1:]
  return play


def fails(status):
  return lambda body, n: (status, [{"error": {"code": status, "message": "the mock says no"}}])


class StandIn(http.server.ThreadingHTTPServer):
  """Translates as LiteLLM 1.90.0 does: a stream that was cut on becomes a
  finished one, a refusal with HTTP 402 a server error, the detail of a picture
  its resolution, and a mark for the cache a call to Google's store first."""

  daemon_threads = True

  def __init__(self, port, tries=1, number=True):
    super().__init__(("127.0.0.1", 0), StandInHandler)
    self.exit, self.tries, self.number, self.lines = port, tries, number, []
    threading.Thread(target=self.serve_forever, args=(0.05,), daemon=True).start()

  def handle_error(self, request, client_address):
    pass


class StandInHandler(http.server.BaseHTTPRequestHandler):

  def log_message(self, *args):
    pass

  def do_POST(self):  # pylint: disable=invalid-name
    body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
    stream = body.get("stream") is True
    call = {"contents": [{"role": "user", "parts": [{"text": m["content"]}]} if isinstance(m["content"], str) else {"role": "user", "parts": [
        {"text": p["text"]} if p["type"] == "text" else {
            "inline_data": {"mime_type": "image/png", "data": p["image_url"]["url"].split(",")[1]},
            **({"media_resolution": {"level": "MEDIA_RESOLUTION_" + p["image_url"]["detail"].upper()}} if "detail" in p["image_url"] else {})} for p in m["content"]]}
                         for m in body["messages"]],
            "generationConfig": {"max_output_tokens": body.get("max_completion_tokens", 0), "temperature": 1.0}}
    if body.get("tools"):
      call["tools"] = [{"function_declarations": [t["function"]]} if "function" in t else t for t in body["tools"]]
    headers = {"Content-Type": "application/json", "x-goog-api-key": WORD, **((body.get("extra_headers") or {}) if self.server.number else {})}
    path = f"/models/{body['model']}:" + ("streamGenerateContent?alt=sse" if stream else "generateContent")
    if '"cache_control":' in json.dumps(body):
      path = "/cachedContents"
    for _ in range(self.server.tries):
      conn = http.client.HTTPConnection("127.0.0.1", self.server.exit, timeout=30)
      self.server.lines.append(conn)
      conn.request("POST", path, json.dumps(call), headers)
      try:
        resp = conn.getresponse()
        status = resp.status
        if status != 200:
          text = resp.read().decode()
          continue
        if not stream:
          return self.say(200, self.translate(json.loads(resp.read()), "stop"))
      except (OSError, http.client.HTTPException, ValueError):
        status, text = 500, "Server disconnected"
        continue
      return self.relay(resp)
    return self.say(status if status in (400, 429, 500, 503) else 500, {"error": {"message": f"litellm.Error: {text}", "code": str(status)}})

  def relay(self, resp):
    self.send_response(200)
    self.send_header("Content-Type", "text/event-stream")
    self.end_headers()
    last = {}
    with contextlib.suppress(OSError, http.client.HTTPException):
      for line in resp:
        if line.startswith(b"data:"):
          last = json.loads(line[5:]) if b"usageMetadata" in line else last
          self.piece({"choices": self.translate(json.loads(line[5:]), None, "delta")["choices"]})
    self.piece({"choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
    self.piece({"choices": [], "usage": self.translate(last, "stop").get("usage")})
    self.wfile.write(b"data: [DONE]\n\n")

  def piece(self, piece):
    self.wfile.write(b"data: " + json.dumps(piece).encode() + b"\n\n")

  @staticmethod
  def translate(told, finish, name="message"):
    text = "".join(p.get("text", "") for c in told.get("candidates") or [] for p in c["content"]["parts"])
    out = {"choices": [{"index": 0, name: {"role": "assistant", "content": text}, "finish_reason": finish}]}
    if u := told.get("usageMetadata"):
      seen = u.get("candidatesTokenCount", 0) + u.get("thoughtsTokenCount", 0)
      out["usage"] = {"prompt_tokens": u["promptTokenCount"], "completion_tokens": seen, "total_tokens": u["promptTokenCount"] + seen}
    return out

  def say(self, status, told):
    data = json.dumps(told).encode()
    self.send_response(status)
    self.send_header("Content-Type", "application/json")
    self.send_header("Content-Length", str(len(data)))
    self.end_headers()
    self.wfile.write(data)


class GatewayCase(unittest.TestCase):

  def setUp(self):
    self.folder = tempfile.TemporaryDirectory()
    self.addCleanup(self.folder.cleanup)
    self.account = Account.create(os.path.join(self.folder.name, "a.db"), "main-01", "aistudio", MODEL, PLAN, clock=lambda: DECEMBER)

  def second(self, scheme="second"):
    """The account of a campaign whose judge is another model than its solver."""
    s = budget.SCHEMES[scheme]
    self.account = Account.create(os.path.join(self.folder.name, scheme + ".db"), scheme + "-01", "aistudio", s.model, budget.plan(s), shared=s.shared,
                                  clock=lambda: DECEMBER, judge=s.judge, total=s.total)

  def start(self, script=None, task=RUBRIC, by="payload", tries=1, number=True):
    self.task, self.google = task, gateway.MockGoogle(script or answer())
    self.desk = gateway.Desk(self.account, task)
    self.exit = gateway.Exit(0, self.desk, by, WORD, "google-key", self.google.connect)
    litellm = self.translator(self.exit.server_address[1], tries, number)
    self.front = gateway.Front(("127.0.0.1", 0), {SOLVER: "solver", JUDGE: "judge"}, self.desk, litellm, MASTER)
    for server in (self.exit, self.front):
      threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
    for server in (self.google, self.exit, self.front):
      self.addCleanup(server.server_close)
      self.addCleanup(server.shutdown)
    self.account.begin(task)

  def translator(self, port, tries, number):
    if not os.environ.get("PLE_LITELLM") or tries != 1 or not number:
      server = StandIn(port, tries, number)
      self.addCleanup(lambda: [conn.close() for conn in server.lines])
      self.addCleanup(server.server_close)
      self.addCleanup(server.shutdown)
      return server.server_address[1]
    with socket.create_server(("127.0.0.1", 0)) as s:
      own = s.getsockname()[1]
    config, name = os.path.join(self.folder.name, "litellm.yaml"), "budget_proxy.yaml"
    if self.desk.models["solver"] == NEON:  # with the kit's callback beside it, as in the workflow
      name = "neon_proxy.yaml"
      shutil.copy(os.path.join(os.environ["PLE_KIT"], "kit", "model_proxy", "effort_default.py"), self.folder.name)
    with open(os.path.join(rig.ROOT, "tools", name), encoding="utf-8") as f, open(config, "w", encoding="utf-8") as g:
      g.write(f.read().replace(":4200", f":{port}"))
    env = {**os.environ, "LITELLM_KEY": MASTER, "EXIT_KEY": WORD, "LITELLM_LOCAL_MODEL_COST_MAP": "True"}
    process = subprocess.Popen([os.environ["PLE_LITELLM"], "--config", config, "--host", "127.0.0.1", "--port", str(own)], env=env,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    self.addCleanup(process.wait)
    self.addCleanup(process.terminate)
    for _ in range(600):
      with contextlib.suppress(OSError), contextlib.closing(http.client.HTTPConnection("127.0.0.1", own, timeout=2)) as conn:
        conn.request("GET", "/health/liveliness")
        if conn.getresponse().status == 200:
          return own
      time.sleep(0.1)
    self.fail("LiteLLM did not start")

  def ask(self, body=None, key=SOLVER, path="/v1/chat/completions", stream=False, leave=None, **more):
    """(status, answer). A stream comes as its text, None when it was cut, and its last usage."""
    conn = http.client.HTTPConnection("127.0.0.1", self.front.server_address[1], timeout=30)
    self.addCleanup(conn.close)
    conn.request("POST", path, json.dumps({**(body or HELLO), **({"stream": True} if stream else {}), **more}), {"Authorization": "Bearer " + key, "Content-Type": "application/json"})
    if leave:
      time.sleep(leave)
      conn.close()
      return None
    resp = conn.getresponse()
    if resp.status != 200 or not stream:
      return resp.status, json.loads(resp.read())
    try:
      events = [json.loads(x[6:]) for x in resp.read().decode().split("\n") if x.startswith("data: {")]
    except http.client.IncompleteRead:
      return 200, None
    text = "".join(c["delta"].get("content") or "" for e in events for c in e.get("choices") or [])
    return 200, (text, [e["usage"] for e in events if e.get("usage")][-1:])

  def code(self, reply):
    return reply[0], reply[1]["error"].get("code")

  def books(self, role="solver"):
    return self.account.report()["tasks"][self.task].get(role, {"requests": {}, "nano_usd": 0, "nano_usd_unknown": 0})

  def settled(self):
    """Waits for requests whose asker has left."""
    until = time.monotonic() + 15
    while "pending" in self.books()["requests"] and time.monotonic() < until:
      time.sleep(0.05)
    return self.books()


class CountTest(GatewayCase):
  """B04: each request is counted once, with all its tokens."""

  def test_a_stream_with_running_counts(self):
    self.start(answer(1_000, 600, 20, 30))
    status, (text, usage) = self.ask(stream=True)
    self.assertEqual((status, text, usage[0]["prompt_tokens"], usage[0]["completion_tokens"]), (200, "hello", 1_000, 50))
    self.assertEqual((self.books()["requests"], self.books()["nano_usd"]), ({"settled": 1}, 400 * 750 + 600 * 75 + 50 * 3_750))
    self.assertEqual(self.books()["nano_usd_unknown"], 0)

  def test_an_answer_in_one_piece(self):
    self.start(whole(answer(1_000, 600, 20, 30)))
    status, told = self.ask(tools=[TOOL])
    self.assertEqual((status, told["usage"]["completion_tokens"]), (200, 50))
    self.assertEqual(self.books()["nano_usd"], 400 * 750 + 600 * 75 + 50 * 3_750)
    sent = self.google.calls[0]
    self.assertEqual((sent["path"], sent["headers"]["x-goog-api-key"]), (f"/v1beta/models/{MODEL}:generateContent", "google-key"))
    self.assertEqual(sent["body"]["tools"], [{"function_declarations": [TOOL["function"]]}])
    self.assertNotIn(gateway.NUMBER, sent["headers"], "the number is no business of Google's")

  def test_the_thinking_level_and_the_system_prompt_arrive(self):
    files = {}
    for name in ("budget_proxy", "neon_proxy"):
      with open(os.path.join(rig.ROOT, "tools", name + ".yaml"), encoding="utf-8") as f:
        files[name] = yaml.safe_load(f)
    known = {m["model_name"]: m for file in files.values() for m in file.pop("model_list")}
    self.assertEqual(files["neon_proxy"]["litellm_settings"].pop("callbacks"), ["effort_default.instance"])
    self.assertEqual(files["neon_proxy"], files["budget_proxy"], "nothing else is different")
    self.assertEqual(set(known), {m for s in budget.SCHEMES.values() for m in s[:2]})
    for name, m in known.items():
      self.assertEqual((m["model_info"], m["litellm_params"]), ({"supports_reasoning": True, "supports_system_messages": True},
                       {"model": "gemini/" + name, "api_base": "http://127.0.0.1:4200", "api_key": "os.environ/EXIT_KEY"}))
    if not os.environ.get("PLE_LITELLM"):
      self.skipTest("needs the real LiteLLM: PLE_LITELLM=<its program>")
    self.second()
    self.start(whole(answer()))
    for level in ("low", "medium", "high"):
      self.assertEqual(self.ask(model=LITE, reasoning_effort=level)[0], 200)
      self.assertEqual(self.google.calls[-1]["body"]["generationConfig"]["thinkingConfig"]["thinkingLevel"], level)
    self.account = Account.create(os.path.join(self.folder.name, "c.db"), "main-01", "aistudio", MODEL, PLAN, clock=lambda: DECEMBER)
    self.start(whole(answer()))
    for level in ("low", "medium", "high"):
      self.assertEqual(self.ask(reasoning_effort=level)[0], 200)
      self.assertEqual(self.google.calls[-1]["body"]["generationConfig"]["thinkingConfig"]["thinkingLevel"], level)
    self.assertEqual(self.ask(tools=[TOOL], tool_choice="none")[0], 200, "as the harness asks for notes")
    self.assertEqual(self.google.calls[-1]["body"]["toolConfig"], {"functionCallingConfig": {"mode": "NONE"}})
    self.assertEqual(self.ask(messages=[{"role": "system", "content": "the rules"}, *HELLO["messages"]])[0], 200)
    sent = self.google.calls[-1]["body"]
    self.assertEqual((sent["system_instruction"], sent["contents"]), ({"parts": [{"text": "the rules"}]}, [{"role": "user", "parts": [{"text": "hello"}]}]))
    if not os.environ.get("PLE_KIT"):
      self.skipTest("needs the kit's callback for Gemini 4: PLE_KIT=<its folder>")
    self.second("check")
    self.start(whole(answer()), task="kit-check")
    for asked in ({"reasoning_effort": "xhigh"}, {"reasoning_effort": "high"}, {"reasoning_effort": "medium"}, {}):
      self.assertEqual(self.ask(model=NEON, **asked)[0], 200)
      self.assertEqual(self.google.calls[-1]["body"]["generationConfig"]["thinkingConfig"]["thinkingLevel"], asked.get("reasoning_effort", "xhigh"))
    self.assertEqual(self.google.calls[-1]["path"], f"/v1beta/models/{NEON}:generateContent")

  def test_the_judge_has_its_own_line(self):
    self.start(whole(answer(1_000, 0, 20, 30)))
    self.ask()
    self.assertEqual(self.ask(key=JUDGE, model=MODEL + "-judge")[0], 200)
    self.assertEqual((self.books()["requests"], self.books("judge")["requests"]), ({"settled": 1}, {"settled": 1}))
    self.assertEqual(self.google.calls[1]["path"], f"/v1beta/models/{MODEL}:generateContent")
    self.assertEqual(self.code(self.ask()), (402, "wrong_phase"), "the solver is done once the judge has asked")
    self.assertEqual(len(self.google.calls), 2)

  def test_the_judge_may_be_another_model(self):
    self.second()
    self.start(whole(answer(1_000, 0, 20, 30)))
    for key, names in ((SOLVER, (MODEL, MODEL + "-judge", LITE + "-judge")), (JUDGE, (LITE, LITE + "-judge", MODEL))):
      for name in names:
        self.assertEqual(self.ask(key=key, model=name)[0], 403, name)
    self.assertEqual((self.ask(model=LITE)[0], self.ask(key=JUDGE, model=MODEL + "-judge")[0]), (200, 200))
    self.assertEqual([c["path"] for c in self.google.calls], [f"/v1beta/models/{m}:generateContent" for m in (LITE, MODEL)])
    self.assertEqual((self.books()["nano_usd"], self.books("judge")["nano_usd"]), (1_000 * 250 + 50 * 1_500, 1_000 * 750 + 50 * 3_750))

  def test_a_call_to_the_other_roles_model_does_not_leave(self):
    self.second()
    self.start(whole(answer()))
    ticket = self.desk.issue("solver")
    for model, code in ((MODEL, 403), (LITE, 200), (LITE, 403)):  # its price would be another one; and one call for one request
      conn = http.client.HTTPConnection(*self.exit.server_address, timeout=10)
      conn.request("POST", f"/models/{model}:generateContent", json.dumps({"contents": [{"role": "user", "parts": [{"text": "x"}]}]}),
                   {"x-goog-api-key": WORD, gateway.NUMBER: ticket.number})
      self.assertEqual(conn.getresponse().status, code)
      conn.close()
    self.assertEqual([c["path"] for c in self.google.calls], [f"/v1beta/models/{LITE}:generateContent"])

  def test_counts_that_do_not_add_up(self):
    good = {"promptTokenCount": 10, "candidatesTokenCount": 2, "thoughtsTokenCount": 3, "totalTokenCount": 15}
    self.assertEqual(gateway.read_usage(good), {"prompt": 10, "cached": 0, "completion": 5})
    for wrong in ({"totalTokenCount": 16}, {"totalTokenCount": None}, {"promptTokenCount": None}, {"cachedContentTokenCount": 11}, {"thoughtsTokenCount": 4}, {"candidatesTokenCount": 2.0}):
      with self.subTest(wrong=wrong):
        self.assertIsNone(gateway.read_usage({**good, **wrong}))
    self.start(lambda body, n: (200, [{**event("hi", (10, 0, 2, 3), "STOP"), "usageMetadata": {**good, "totalTokenCount": 99}}]))
    self.assertEqual(self.ask()[0], 200, "the answer is good, its price is not known")
    self.assertEqual((self.books()["requests"], self.books()["nano_usd"]), ({"unknown": 1}, 0))

  def test_only_the_count_at_the_end_is_the_total(self):
    for last in (None, (1_000, 600, 20, 30)):
      with self.subTest(last=last):
        self.setUp()
        self.start(lambda body, n, last=last: (200, [event("he", (1_000, 0, 1, 0)), event("llo"), event("", last, "STOP")]))
        self.assertEqual(self.ask(stream=True)[0], 200)
        self.assertEqual(self.settled()["requests"], {"settled": 1} if last else {"unknown": 1}, "a count on the way says nothing of the rest")
    self.assertEqual(self.books()["nano_usd"], 400 * 750 + 600 * 75 + 50 * 3_750)

  def test_tokens_without_a_price_stop_the_campaign(self):
    self.start(lambda body, n: (200, [{**event("hi", (10, 0, 2, 3), "STOP"), "usageMetadata": {
        "promptTokenCount": 10, "candidatesTokenCount": 2, "thoughtsTokenCount": 3, "totalTokenCount": 20, "toolUsePromptTokenCount": 5}}]))
    self.assertEqual(self.ask()[0], 200)
    self.assertEqual(self.code(self.ask()), (402, "no_price"))
    self.assertEqual((self.books()["requests"], len(self.google.calls)), ({"unknown": 1}, 1))


class UnknownTest(GatewayCase):
  """B05: what may have been charged stays reserved, and nothing is sent twice."""

  def test_a_stream_that_is_cut_on(self):
    self.start(lambda body, n: (200, [event("he", (1_000, 600, 1, 15)), None]))
    self.assertEqual(self.ask(stream=True), (200, None), "the harness sees a cut stream, whatever the translator made of it")
    books = self.settled()
    self.assertEqual((books["requests"], books["nano_usd"]), ({"unknown": 1}, 0))
    self.assertGreater(books["nano_usd_unknown"], 1_000 * 3_750, "all of the output that was allowed")

  def test_a_stream_that_ends_without_a_word(self):
    self.start(lambda body, n: (200, [event("he", (1_000, 600, 1, 15))]))
    self.assertEqual(self.ask(stream=True), (200, None))
    self.assertEqual(self.settled()["requests"], {"unknown": 1})

  def test_errors_of_google(self):
    self.start(lambda body, n: fails((429, 500, 503, 400)[n - 1])(body, n))
    for i, status in enumerate((429, 500, 503, 400)):
      with self.subTest(status=status):
        self.assertEqual(self.ask(stream=i % 2 == 0)[0], status)
        self.assertEqual((self.books()["requests"], len(self.google.calls)), ({"unknown": i + 1}, i + 1))

  def ended(self, status, said):
    self.start(lambda body, n: (status, [{"error": {"code": status, "message": said}}]))
    for _ in range(2):
      self.assertEqual(self.code(self.ask(stream=True)), (402, "provider_stop"))
    self.assertEqual(self.code(self.ask(key=JUDGE, model=MODEL + "-judge")), (402, "provider_stop"))
    self.assertEqual(len(self.google.calls), 1, "it is not asked again")
    self.assertEqual(self.books()["requests"], {"unknown": 1}, "one amount set aside, not one for each try")
    self.assertIn("takes no more calls", self.account.trouble(self.task), "and the next task does not start")

  def test_the_owners_monthly_cap_ends_the_run_at_once(self):
    self.ended(429, "Your project has exceeded its monthly spending cap. Please go to")

  def test_an_empty_balance_ends_the_run_at_once(self):
    self.ended(402, "Your prepayment credits are depleted. Please go to")

  def test_google_drops_the_line(self):
    self.start(lambda body, n: (200, [None]))
    self.assertGreaterEqual(self.ask()[0], 500)
    self.assertEqual((self.settled()["requests"], len(self.google.calls)), ({"unknown": 1}, 1))

  def test_the_harness_leaves(self):
    self.start(lambda body, n: (200, [event("he", (1_000, 0, 1, 1)), 3, event("llo", (1_000, 0, 2, 2), "STOP")]))
    self.ask(stream=True, leave=1)
    books = self.settled()
    self.assertEqual(sum(books["requests"].values()), 1)
    self.assertNotIn("pending", books["requests"])

  def test_a_call_that_nobody_waits_for_does_not_keep_the_judge_out(self):
    release = threading.Event()
    self.addCleanup(release.set)

    def slowly(body, n):
      if n == 1:
        release.wait(20)
      return whole(answer(1_000, 0, 20, 30))(body, n)

    self.start(slowly)
    self.ask(leave=0.5)
    with unittest.mock.patch.object(gateway, "WAIT_SEC", 0.5):
      self.assertEqual(self.ask(key=JUDGE, model=MODEL + "-judge")[0], 200)
    self.assertEqual((self.books("judge")["requests"], self.books()["requests"]), ({"settled": 1}, {"unknown": 1}), "its money is kept in full")
    release.set()
    until = time.monotonic() + 15
    while "unknown" in self.books()["requests"] and time.monotonic() < until:
      time.sleep(0.05)
    self.assertIn(self.books()["requests"], ({"settled": 1}, {"unknown": 1}), "what it cost is known if it ended after all")

  def test_google_cannot_be_reached(self):
    self.start()
    self.google.shutdown()
    self.google.server_close()
    self.assertGreaterEqual(self.ask()[0], 500)
    self.assertEqual((self.books()["requests"], self.books()["nano_usd_unknown"]), ({"not_sent": 1}, 0))

  def test_each_new_try_sets_money_aside_until_there_is_none(self):
    self.start(fails(429), by="model")
    self.assertEqual(self.ask()[0], 429)
    for _ in range(3):
      self.assertEqual(self.code(self.ask()), (402, "task_budget_exhausted"))
    self.assertEqual(len(self.google.calls), 1, "a whole request of this model takes 41 of the 42 baht")
    self.assertEqual(self.account.report()["tasks"][self.task]["refused"], {"solver": {"task_budget_exhausted": 3}})

  def test_a_judge_without_money_is_no_score_of_zero(self):
    self.start(whole(answer(1_000, 0, 20, 30)), by="model")
    self.assertEqual(self.ask()[0], 200)
    with self.account.change() as db:
      db.execute("update task set solver = 100, judge = 100 where id = ?", (self.task,))
      db.execute("update campaign set shared = 16193 + 4800")
    self.assertEqual(self.code(self.ask(key=JUDGE, model=MODEL + "-judge")), (402, "task_budget_exhausted"))
    self.assertEqual(self.account.report()["tasks"][self.task]["result"], "UNMEASURED_BUDGET")

  def test_a_bound_that_does_not_hold(self):
    self.start(answer(100_000, 0, 20, 30))
    self.assertEqual(self.ask(stream=True)[0], 200)
    self.assertEqual(self.code(self.ask()), (402, "cap_breach"))
    self.assertEqual((self.books()["nano_usd"], len(self.google.calls)), (100_000 * 750 + 50 * 3_750, 1))


class BoundTest(GatewayCase):
  """What Google has counted once is not counted by its bytes again."""

  LONG = {"role": "user", "content": "word " * 8_000}

  def upper(self, n):
    with self.account.change(quiet=True) as db:
      return [r["upper"] for r in db.execute("select upper from request order by opened, rowid")][n]

  def say(self, *messages):
    self.assertEqual(self.ask(messages=list(messages))[0], 200)
    return (self.upper(-1) - 1_000 * 3_750) // 750 - budget.TEMPLATE_TOKENS  # tokens of the prompt, at most

  def test_a_conversation_that_grows(self):
    self.start(whole(answer(9_000, 0, 20, 30)))
    self.assertGreater(self.say(self.LONG), 40_000, "nothing is known yet: each byte is a token")
    more = {"role": "assistant", "content": "x" * 500}
    self.assertTrue(9_500 < self.say(self.LONG, more) < 9_700)
    self.assertTrue(9_500 < self.say(self.LONG, more, {"role": "user", "content": "y" * 500}) < 9_700)
    self.assertLess(self.say(self.LONG), 9_100, "one that ends earlier has no more than that")
    other = {"role": "user", "content": "other " * 8_000}
    self.assertGreater(self.say(other, more), 48_000, "another beginning")
    with self.subTest("other tools"):
      self.ask(messages=[self.LONG], tools=[TOOL])
      self.assertGreater((self.upper(-1) - 1_000 * 3_750) // 750, 40_000)

  def test_what_another_model_counted_is_no_bound(self):
    self.second()
    self.start(whole(answer(10, 0, 1, 1)))
    text = {"messages": [{"role": "user", "content": "x" * 9_000}]}
    self.assertEqual((self.ask(model=LITE, **text)[0], self.ask(key=JUDGE, model=MODEL + "-judge", **text)[0]), (200, 200))
    with self.account.change(quiet=True) as db:
      solver, judge = (r["upper"] for r in db.execute("select upper from request order by rowid"))
    self.assertGreaterEqual(judge, (9_000 + 4_000) * 750, "by its bytes, although the solver's model counted ten tokens")
    self.assertLess(solver, judge)

  def test_pictures_that_are_new(self):
    self.start(whole(answer(9_000, 0, 20, 30)))
    self.say(self.LONG)
    picture = {"role": "user", "content": [{"type": "text", "text": "see"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,AAAA"}}]}
    self.assertTrue(9_000 + gateway.IMAGE_TOKENS < self.say(self.LONG, {"role": "assistant", "content": "ok"}, picture) < 9_300 + gateway.IMAGE_TOKENS)

  def test_a_prompt_that_was_larger_than_its_bound(self):
    self.start(lambda body, n: whole(answer(9_000 if n == 1 else 30_000, 29_000 if n > 1 else 0, 20, 30))(body, n))
    self.say(self.LONG)
    more = [self.LONG, {"role": "assistant", "content": "x"}]
    self.assertLess(self.say(*more), 9_200)  # and Google counts 30,000, most of them cheap
    self.assertGreater(self.say(*more, {"role": "user", "content": "y"}), 40_000, "from then on every byte counts")
    self.assertGreater(self.say(*more), 40_000)


class WayRoundTest(GatewayCase):
  """B03 and B07: what the mock of Google saw is what the account accepted."""

  def accepted(self):
    return sum(sum(self.books(role)["requests"].values()) for role in budget.ROLES)

  def test_requests_that_fit_only_one_by_one(self):
    """The agent's call waits for another one's, rather than end the run."""
    out, most = [0], [0]

    def slowly(body, n):
      out[0] += 1
      most[0] = max(most[0], out[0])
      time.sleep(0.4)
      out[0] -= 1
      return fails(503)(body, n) if n == 3 else whole(answer())(body, n)

    self.start(slowly, by="model")  # 41 of the task's 42 baht a call
    replies = []
    threads = [threading.Thread(target=lambda: replies.append(self.ask()[0])) for _ in range(4)]
    for t in threads:
      t.start()
    for t in threads:
      t.join()
    self.assertEqual((sorted(replies), most[0], len(self.google.calls)), ([200, 200, 402, 503], 1, 3), "the third one's money did not come back")

  def test_a_translator_that_tries_again_by_itself(self):
    self.start(fails(503), tries=4)
    self.assertGreaterEqual(self.ask()[0], 500)
    self.assertEqual((len(self.google.calls), self.accepted()), (1, 1))
    self.assertEqual(self.account.report()["tasks"][self.task]["refused"], {"exit": {"no_ticket": 3}})

  def test_a_call_without_a_number(self):
    self.start(number=False)
    self.assertGreaterEqual(self.ask()[0], 500)
    self.assertEqual((len(self.google.calls), self.accepted()), (0, 0))

  def test_other_names_paths_and_keys(self):
    self.start()
    for reply, code in ((self.ask(model=MODEL + "-judge"), 403), (self.ask(model="gemini-4-neon"), 403), (self.ask(key=JUDGE), 403), (self.ask(key=MASTER), 401),
                        (self.ask(key=WORD), 401), (self.ask(path="/v1/responses"), 404), (self.ask(path=f"/v1beta/models/{MODEL}:generateContent"), 404),
                        (self.ask(n=2), 400)):
      self.assertEqual(reply[0], code)
    for path, word in ((f"/models/{MODEL}:generateContent", WORD), (f"/models/{MODEL}:generateContent", "x"), ("/models/gemini-4-neon:generateContent", WORD), ("/files", WORD)):
      conn = http.client.HTTPConnection(*self.exit.server_address, timeout=10)
      conn.request("POST", path, "{}", {"x-goog-api-key": word, gateway.NUMBER: "solver-1"})
      self.assertEqual(conn.getresponse().status, 403)
      conn.close()
    self.assertEqual((len(self.google.calls), self.accepted()), (0, 0))
    self.assertEqual(self.account.report()["tasks"][self.task]["refused"]["exit"], {"no_ticket": 4})

  def test_a_program_that_grades_calls_no_judge(self):
    self.start(task=CHECKS)
    self.assertEqual(self.code(self.ask(key=JUDGE, model=MODEL + "-judge")), (402, "no_judge"))
    self.assertEqual(len(self.google.calls), 0)

  def test_what_has_no_price(self):
    text = {"contents": [{"parts": [{"text": "x"}]}]}
    self.assertEqual(gateway.bound(text, 100, "model"), (1_048_576, 65_536))
    self.assertEqual(gateway.bound({**text, "generationConfig": {"maxOutputTokens": 500}}, 100, "payload"), (4_100, 500))
    self.assertEqual(gateway.bound({**text, "generationConfig": {"maxOutputTokens": 10**9}}, 10**9, "payload"), (1_048_576, 65_536))
    picture = {"contents": [{"parts": [{"inline_data": {"mime_type": "image/png", "data": "AAAA"}}]}]}
    self.assertEqual(gateway.bound(picture, 100, "payload")[0], 96 + 2_500 + 4_000, "not its bytes, once it is known to be a picture")
    self.assertEqual(gateway.bound(picture, 100, "payload", steady=False)[0], 100 + 2_500 + 4_000, "unless a bound was too low before")
    fine = {"contents": [{"parts": [{**picture["contents"][0]["parts"][0], "media_resolution": {"level": "MEDIA_RESOLUTION_ULTRA_HIGH"}}]}]}
    self.assertEqual(gateway.bound(fine, 100, "payload")[0], 96 + 2_500 + 4_000)
    seen = {"contents": [{"parts": [{"function_response": {"id": "1", "name": "a", "response": {"b": 1}, "parts": picture["contents"][0]["parts"] * 2}}]}]}
    self.assertEqual(gateway.bound(seen, 100, "payload")[0], 92 + 2 * 2_500 + 4_000, "a tool's answer can hold pictures")
    for wrong in ({"tools": [{"googleSearch": {}}]}, {"tools": [{"function_declarations": [], "codeExecution": {}}]}, {"cachedContent": "x"}, {"serviceTier": "priority"},
                  {"generationConfig": {"candidateCount": 2}}, {"generationConfig": {"responseModalities": ["AUDIO"]}},
                  {"contents": [{"parts": [{"fileData": {"fileUri": "https://example.com/x.pdf"}}]}]},
                  {"contents": [{"parts": [{"inlineData": {"mimeType": "application/pdf", "data": "AAAA"}}]}]},
                  {"contents": [{"parts": [{"function_response": {"name": "a", "response": {}, "parts": [{"inline_data": {"mime_type": "application/pdf", "data": "AAAA"}}]}}]}]},
                  {"contents": [{"parts": [{"functionResponse": {"name": "a", "parts": [{"fileData": {"fileUri": "https://example.com/x.png"}}]}}]}]},
                  {"contents": [{"parts": [{"functionResponse": {"name": "a", "scheduling": "WHEN_IDLE"}}]}]}):
      with self.subTest(wrong=wrong), self.assertRaises(Refused):
        gateway.bound({**text, **wrong}, 100, "payload")

  def test_a_picture_goes_through(self):
    self.start(whole(answer()))
    parts = [{"type": "text", "text": "see"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="}}]
    self.assertEqual(self.ask(messages=[{"role": "user", "content": parts}])[0], 200)
    self.assertIn("inline_data", json.dumps(self.google.calls[0]["body"]))

  def test_google_keeps_no_log_of_a_call(self):
    self.start(answer())
    self.ask(stream=True)
    self.google.script = whole(answer())
    self.ask()
    self.assertEqual([c["body"]["store"] for c in self.google.calls], [False, False])
    self.assertEqual([c["body"]["contents"] for c in self.google.calls], [[{"role": "user", "parts": [{"text": "hello"}]}]] * 2)

  def test_no_text_or_key_in_the_account(self):
    self.start(whole(answer()))
    self.ask(messages=[{"role": "user", "content": "SECRET-PROMPT"}])
    with open(self.account.path, "rb") as f:
      data = f.read()
    for word in (b"SECRET-PROMPT", b"hello", b"google-key", SOLVER.encode(), JUDGE.encode()):
      self.assertNotIn(word, data)


class SpentTest(GatewayCase):
  """The harness hears with each answer how much of its money is gone."""

  def ask_for_head(self, stream=False, key=SOLVER, **more):
    conn = http.client.HTTPConnection("127.0.0.1", self.front.server_address[1], timeout=30)
    self.addCleanup(conn.close)
    conn.request("POST", "/v1/chat/completions", json.dumps({**HELLO, "stream": stream, **more}), {"Authorization": "Bearer " + key})
    resp = conn.getresponse()
    resp.read()
    said = resp.getheader(gateway.SPENT)
    return resp.status, None if said is None else float(said)

  def test_each_answer_tells_what_went_before_it(self):
    # 39,000 tokens cost US$0.14625, or 5.85 of the task's 42 baht
    self.start(whole(answer(1_000, 0, 39_000, 0)))
    told = [self.ask_for_head(stream=n % 2 == 1, max_completion_tokens=40_000) for n in range(8)]
    self.assertEqual([status for status, _ in told], [200] * 7 + [402])
    room = 42 - 40e-6 * (0.75 * 1_000 + 3.75 * 40_000)  # what such calls can use up
    for n, (_, share) in enumerate(told):
      self.assertAlmostEqual(share, min(1, n * 5.88 / room), delta=0.002)
    self.assertEqual((told[0][1], told[-1][1]), (0, 1), "at 1 no other one like it fits")
    status, share = self.ask_for_head(max_completion_tokens=100)
    self.assertEqual((status, 0.9 < share < 1), (200, True), "but one with less to answer does")

  def test_a_prompt_that_begins_anew_does_not_look_like_the_end(self):
    self.start(whole(answer(1_000, 0, 39_000, 0)))
    anew = [{"role": "user", "content": "x" * 300_000}]  # bounded by its bytes: 9 baht more than its tokens cost
    shares = [self.ask_for_head(max_completion_tokens=40_000, **more)[1] for more in ({}, {}, {}, {"messages": anew}, {})]
    for n, share in enumerate(shares):
      self.assertAlmostEqual(share, n * 5.88 / 36, delta=0.003)
    self.ask_for_head(max_completion_tokens=40_000)
    other = [{"role": "user", "content": "y" * 300_000}]
    self.assertEqual(self.ask_for_head(max_completion_tokens=40_000, messages=other)[0], 402, "6 calls cost 35 of 42 baht")
    status, share = self.ask_for_head(max_completion_tokens=100)
    self.assertEqual((status, share < 0.9), (200, True))

  def test_a_lower_output_limit_does_not_bound_the_prompt_anew(self):
    """The harness asks for less output when its money runs out. Bounded by its bytes
    again, such a call was turned away with a fifth of the task's money left: seen in
    each of 8 live tasks that ended this way."""
    self.start(whole(answer(100_000, 0, 1_000, 0)))
    long = [{"role": "user", "content": "x" * 900_000}]  # 27 baht by its bytes, 3 by its tokens
    ask = lambda room: self.ask_for_head(max_completion_tokens=room, messages=long, reasoning_effort="medium")[0]
    self.assertEqual([ask(32_000) for _ in range(5)], [200] * 5)
    self.assertEqual([ask(room) for room in (10_000, 4_000)], [200, 200])

  def test_the_judge_hears_nothing(self):
    self.start(whole(answer()))
    self.assertEqual(self.ask_for_head(key=JUDGE, model=MODEL + "-judge"), (200, None))

  def test_a_harness_as_in_the_second_stage_hears_nothing(self):
    self.start(whole(answer(1_000, 0, 500, 0)))
    self.desk.room = 8_000
    self.assertEqual([self.ask_for_head(max_completion_tokens=n) for n in (64_000, 512)], [(200, None)] * 2)
    self.assertEqual(self.ask_for_head(key=JUDGE, model=MODEL + "-judge", max_completion_tokens=64_000), (200, None))
    told = [{k: v for k, v in c["body"]["generationConfig"].items() if "utput" in k} for c in self.google.calls]
    self.assertEqual(told, [{"maxOutputTokens": 8_000}, {"maxOutputTokens": 512}, {"max_output_tokens": 64_000}], "Google is told where to stop, and never for a judge")
    for body in ({}, {"generationConfig": {}}, {"generationConfig": {"maxOutputTokens": 9_000, "max_output_tokens": 64_000}}, {"generationConfig": {"maxOutputTokens": None}}):
      gateway.shorten(body, 8_000)
      self.assertEqual(body, {"generationConfig": {"maxOutputTokens": 8_000}})


class JudgeTest(GatewayCase):
  """What a judge may send comes through. The kit lets one look at rendered pages,
  one call for each group of documents (eval/README.md)."""

  PAGE = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="

  def grade(self, content="grade", **more):
    return self.ask({"model": MODEL + "-judge", "messages": [{"role": "user", "content": content}]}, key=JUDGE, **more)

  def test_pages_in_any_detail(self):
    self.start(whole(answer()))
    for detail in ("low", "high", None):
      with self.subTest(detail=detail):
        page = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + self.PAGE, **({"detail": detail} if detail else {})}}
        self.assertEqual(self.grade([{"type": "text", "text": "grade"}, page])[0], 200)
        self.assertIn("inline_data", json.dumps(self.google.calls[-1]["body"]))

  def test_large_pages_cost_no_more_than_small_ones(self):
    self.start(whole(answer()))
    page = {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "A" * 600_000, "detail": "high"}}
    self.assertEqual(self.grade([page] * 12)[0], 200)
    with self.account.change(quiet=True) as db:
      upper = db.execute("select upper from request").fetchone()["upper"]
    self.assertLess(budget.satang(upper, budget.RATE), 1_100, "7 MB of pages: 0.9 baht and the room for the answer")

  def test_a_mark_for_the_cache_is_taken_out(self):
    self.start(whole(answer()))
    mark = {"cache_control": {"type": "ephemeral"}}
    self.assertEqual(self.grade([{"type": "text", "text": "rules", **mark}, {"type": "text", "text": "grade the word cache_control"}])[0], 200)
    self.assertEqual(self.ask(key=JUDGE, body={"model": MODEL + "-judge", "messages": [{"role": "user", "content": "grade", **mark}]}, tools=[{**TOOL, **mark}])[0], 200)
    self.assertEqual([p["text"] for p in self.google.calls[0]["body"]["contents"][0]["parts"]], ["rules", "grade the word cache_control"])

  def test_calls_that_fit_only_one_by_one_wait_for_each_other(self):
    out, most = [0], [0]

    def slowly(body, n):
      out[0] += 1
      most[0] = max(most[0], out[0])
      time.sleep(0.4)
      out[0] -= 1
      return whole(answer())(body, n)

    self.start(slowly, by="model")  # 41 of the task's 50 baht a call
    replies = []
    threads = [threading.Thread(target=lambda: replies.append(self.grade()[0])) for _ in range(3)]
    for t in threads:
      t.start()
    for t in threads:
      t.join()
    self.assertEqual((replies, most[0], self.books("judge")["requests"]), ([200] * 3, 1, {"settled": 3}))
    self.assertNotIn("refused", self.account.report()["tasks"][self.task])

  def test_a_call_that_waited_for_nothing(self):
    self.start(lambda body, n: (time.sleep(0.5), fails(503)(body, n))[1], by="model")
    replies = []
    threads = [threading.Thread(target=lambda: replies.append(self.grade())) for _ in range(2)]
    for t in threads:
      t.start()
    for t in threads:
      t.join()
    self.assertEqual(sorted(r[0] for r in replies), [402, 503], "the other's money did not come back")
    self.assertEqual(len(self.google.calls), 1)

  def test_an_error_does_not_close_the_way(self):
    self.start(lambda body, n: fails(503)(body, n) if n == 1 else whole(answer())(body, n))
    self.assertEqual([self.grade()[0] for _ in range(2)], [503, 200], "LiteLLM would answer 429 by itself for some seconds")


class ServeTest(GatewayCase):
  """The command itself, as the runner starts it."""

  def serve(self, *argv, **env):
    keys = {"MODEL_PROXY_KEY": SOLVER, "JUDGE_PROXY_KEY": JUDGE, "LITELLM_KEY": MASTER, "EXIT_KEY": WORD}
    return subprocess.Popen(
        [sys.executable, "-B", os.path.join(rig.ROOT, "tools", "dev_budget_gateway.py"), "serve", "--account", self.account.path, "--task", CHECKS,
         "--host", "127.0.0.1", "--port", "0", "--exit-port", "0", *argv],
        env={"PATH": os.environ["PATH"], **keys, **env}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

  def test_what_it_refuses(self):
    live = os.path.join(self.folder.name, "live.db")
    Account.create(live, "main-01", "aistudio", MODEL, PLAN, live=True)
    for argv, env, why in (([], {"JUDGE_PROXY_KEY": SOLVER}, "different keys"), ([], {"EXIT_KEY": ""}, "different keys"),
                           (["--live"], {}, "mock account"), (["--task", "none"], {}, "no task of this campaign"),
                           (["--account", live], {}, "live account"), (["--account", live, "--live"], {"PROVIDER_KEY": "x" * 20}, "on standard input")):
      with self.subTest(why=why):
        process = self.serve(*argv, **env)
        told = process.communicate(timeout=30)[0]
        self.assertEqual((process.returncode, why in told), (1, True), told)
    self.assertEqual(Account(live).phase(CHECKS), "new")

  def test_a_rehearsal_from_start_to_end(self):
    process = self.serve()
    self.assertIn("MOCK: nothing leaves this machine", process.stdout.readline())
    process.terminate()
    told = process.communicate(timeout=30)[0]
    self.assertEqual((process.returncode, json.loads(told)["phase"]), (0, "new"), "nobody asked, so it may start again")


class MockTest(unittest.TestCase):
  """What stands in for Google in a rehearsal."""

  TOOLS = [{"functionDeclarations": [{"name": "bash"}]}]

  def answer(self, text, ran=0, tools=None):
    contents = [{"role": "user", "parts": [{"text": text}]}] + [{"role": "user", "parts": [{"functionResponse": {"name": "bash"}}]}] * ran
    status, (piece,) = gateway.rehearse({"contents": contents, "tools": self.TOOLS if tools is None else tools}, 1)
    self.assertEqual(status, 200)
    part, = piece["candidates"][0]["content"]["parts"]
    return part.get("text") or part["functionCall"]["args"]["command"]

  def test_it_hands_in_the_file_that_is_asked_for(self):
    with tempfile.TemporaryDirectory() as folder:
      for name, opens in (("output/submission.zip", True), ("submission/model.txt", False)):
        path = f"{folder}/work/{name}"
        seen = []
        for ran in (0, 1):
          command = self.answer(f"Write it to `{path}`.", ran)
          self.assertIn(f"sleep {10 * ran};", command)
          subprocess.run(["sh", "-c", command.replace("sleep 10", "sleep 0")], check=True)
          with open(path, "rb") as f:
            seen.append(f.read())
        self.assertEqual(zipfile.is_zipfile(path), opens)
        self.assertEqual(seen[0] == seen[1], opens, "a new version, or the same empty file written again")
        self.assertIn("no model was called", self.answer(f"Write it to `{path}`.", 2))

  def test_or_it_only_answers(self):
    self.assertIn(" '/a;id>x;/output/a.zip'", self.answer("Write it to `/a;id>x;/output/a.zip`."))
    for text, tools in (("Write a memo.", None), ("Write it to `output/a.zip`.", None), ("Write it to `/app/$(id)/output/a.zip`.", None), ("Write it to `/app/output/a.zip`.", [])):
      with self.subTest(text=text, tools=tools):
        self.assertEqual(self.answer(text, tools=tools), "MOCK rehearsal answer: no model was called.")


  # the kit's own small tasks (kit/check.py, Apache License 2.0)
  WORD = ("Create a file named `hello.txt` in the current working directory (`/app`) whose entire content is the single line:\n\nHELLO\n\nDo not create any"
          " other files. When the file exists, reply with the word done and stop.")
  TOOL = ("The task's MCP server `apps` has a tool named `secret_word`. Call it, then create a file named `mcp.txt` in the current working directory (`/app`)"
          " whose entire content is the single word the tool returns. Do not create any other files. When the file exists, reply with the word done and stop.")
  LONG = ("Write a thorough design memo, at least 3000 words, on sizing the cooling plant of a 10 MW data hall, into `/app/memo.md`. Work in several steps"
          " and check your numbers with shell commands as you go.")

  def calls(self, text, *results, tools=("bash", "apps__secret_word")):
    """The mock's next call in one of them, or its words."""
    contents = [{"role": "user", "parts": [{"text": text}]}] + [{"role": "user", "parts": [{"functionResponse": {"response": {"result": r}}}]} for r in results]
    _, (piece,) = gateway.rehearse({"contents": contents, "tools": [{"function_declarations": [{"name": t} for t in tools]}]}, 1)
    part, = piece["candidates"][0]["content"]["parts"]
    return (part["functionCall"]["name"], part["functionCall"]["args"].get("command")) if "functionCall" in part else part["text"]

  def test_the_kits_own_small_tasks(self):
    if os.environ.get("PLE_KIT"):
      with open(os.path.join(os.environ["PLE_KIT"], "kit", "check.py"), encoding="utf-8") as f:
        kit = {}
        for name in ("SMOKE", "LONG", "MCP_TASK"):
          kit[name] = eval(re.search(rf"^{name} = (\(.*?^\))", f.read(), re.DOTALL | re.MULTILINE)[1])  # pylint: disable=eval-used
          f.seek(0)
      self.assertEqual((kit["SMOKE"], kit["MCP_TASK"], kit["LONG"]), (self.WORD, self.TOOL, self.LONG))
    said = "MOCK rehearsal answer: no model was called."
    self.assertEqual([self.calls(self.WORD, *[""] * n) for n in range(2)], [("bash", "printf 'HELLO\\n' > hello.txt"), said])
    self.assertEqual([self.calls(self.TOOL, *["MCP-0A1B2C3D", ""][:n]) for n in range(3)],
                     [("apps__secret_word", None), ("bash", "printf 'MCP-0A1B2C3D\\n' > mcp.txt"), said])
    self.assertEqual([self.calls(self.LONG, *[""] * n)[0] for n in range(8)], ["bash"] * 8, "two minutes of work: the kit cancels it after 45 s")
    self.assertEqual((self.calls(self.LONG, *[""] * 8), self.calls(self.WORD, tools=()), self.calls(self.TOOL, tools=("bash",))), (said,) * 3)


class WorkflowTest(unittest.TestCase):
  """The jobs `budget-tasks` and `budget` in ple-run.yml: what starts them, for
  which tasks, and who gets which key."""

  LABELS = {"run-ple-budget", "run-ple-budget-live", "run-ple-budget-rest", "run-ple-budget-second", "run-ple-budget-second-live", "run-ple-budget-second-rest"}

  def setUp(self):
    with open(os.path.join(rig.ROOT, ".github", "workflows", "ple-run.yml"), encoding="utf-8") as f:
      self.flow = yaml.safe_load(f)
    self.jobs = self.flow["jobs"]
    self.lister, self.job = self.jobs["budget-tasks"], self.jobs["budget"]
    self.steps = {step.get("name"): step for step in self.job["steps"]}
    self.listing = self.lister["steps"][-1]
    self.only = {label: self.told(self.listing["env"]["ONLY"], label).split() for label in self.LABELS}

  @staticmethod
  def told(text, label):
    """What GitHub makes of a text for a label. Its && and || give one of their sides back, as Python's words do."""
    def value(m):
      code = m[1].replace("&&", " and ").replace("||", " or ").replace("github.event.label.name", "label").replace("github.run_number", "7").replace("matrix.task", "'a-task'")
      return str(eval(code.strip(), {"__builtins__": {}}, {  # pylint: disable=eval-used
          "label": label, "contains": lambda a, b: b in a, "endsWith": str.endswith, "fromJSON": json.loads, "format": lambda t, *a: t.format(*a)}))
    return re.sub(r"\$\{\{(.*?)\}\}", value, text, flags=re.DOTALL)

  def shell(self, step, folder, **env):
    """Runs a step's shell in a folder, as GitHub would."""
    done = subprocess.run(["bash", "-e", "-c", step["run"]], cwd=folder, capture_output=True, text=True, timeout=60, check=False,
                          env={"PATH": os.environ["PATH"], "RUNNER_TEMP": os.path.join(folder, "temp"), **env})
    return done.returncode, done.stdout + done.stderr

  def folder(self, files):
    """A runner's folder with the entry and a run of the kit."""
    folder = tempfile.TemporaryDirectory()
    self.addCleanup(folder.cleanup)
    os.symlink(rig.ROOT, os.path.join(folder.name, "entry"))
    for name, text in {"temp/x": "", "gateway.log": "ready", **{f"ple/runs/entry-1/{k}": v for k, v in files.items()}}.items():
      os.makedirs(os.path.dirname(os.path.join(folder.name, name)), exist_ok=True)
      with open(os.path.join(folder.name, name), "w", encoding="utf-8") as f:
        f.write(text)
    return folder.name

  def test_the_check_of_each_push(self):
    [run] = [step["run"] for step in self.jobs["preflight"]["steps"] if step.get("name") == "Validate submission and proxy configuration"]
    script, folder = re.search(r"<<'PY'\n(.*?)\nPY\n", run, re.DOTALL)[1], self.folder({})
    done = subprocess.run([sys.executable, "-c", script], cwd=folder, capture_output=True, text=True, timeout=60, check=False)
    self.assertEqual((done.returncode, done.stdout), (0, f"Validated model alias: {budget.SCHEMES['check'].model}\n"), done.stderr)

  def test_the_job_stands_apart(self):
    text = yaml.safe_dump(self.job)
    self.assertEqual(set(re.findall(r"secrets\.(\w+)", text)), {"GEMINI_API_KEY_GEMMA", "GEMINI_API_KEY", "HF_TOKEN"})
    self.assertNotRegex(text, r"(?i)openrouter|nvidia|typhoon|kaggle|MODEL_CHOICE")
    self.assertEqual(set(re.findall(r'"(run-ple[\w-]*)"', self.job["if"])), self.LABELS)
    for name, job in self.jobs.items():
      if job not in (self.lister, self.job):
        self.assertNotIn("run-ple-budget", str(job.get("if")), name)
    self.assertNotIn("workflow_dispatch", self.job["if"], "no button starts it by accident")
    self.assertNotIn("secrets.", yaml.safe_dump(self.lister))
    self.assertEqual((self.lister["if"], self.lister["steps"][:3], {**self.lister["env"], "TASK": "${{ matrix.task }}"}),
                     (self.job["if"], self.job["steps"][:3], self.job["env"]), "both look at the same account")
    self.assertEqual((self.job["strategy"]["max-parallel"], self.job["strategy"]["fail-fast"]), (1, True))
    self.assertEqual(self.flow["concurrency"], {"group": "ple-${{ contains(github.event.label.name, 'run-ple-budget') && 'budget' || github.run_id }}",
                                                "cancel-in-progress": False}, "two runs at once would share one account")
    self.assertNotIn("concurrency", self.job, "a group keeps one waiting job and cancels the other tasks")

  def test_only_the_live_label_brings_the_key(self):
    holders = [name for name, step in self.steps.items() if "secrets.GEMINI" in str(step)]
    self.assertEqual(holders, ["Start the budget gateway", "Hold the results back if a key is in them"])
    for name in holders:
      self.assertTrue(self.steps[name]["env"]["PROVIDER_KEY"].startswith("${{ env.LIVE != '' && "), name)
    for label in self.LABELS:
      with self.subTest(label=label):
        live, second = label.endswith(("-live", "-rest")), "-second" in label
        env = {k: self.told(v, label) for k, v in self.job["env"].items() if k != "TASK"}
        self.assertEqual((env["LIVE"], env["SCHEME"]), ("--live" if live else "", "second" if second else "check"))
        self.assertEqual(env["CAMPAIGN"], ("second-02" if second else "check-01") if live else "rehearsal-7", "a rehearsal never touches a live account, nor one campaign the other's")
        self.assertEqual(self.told(self.job["name"], label), f"PLE budget {'second ' if second else ''}{'live' if live else 'mock'} (a-task)")
    # in the shell it goes nowhere but down the gateway's pipe, and nothing starts before it is out of the environment
    lines = self.steps[holders[0]]["run"].splitlines()
    self.assertEqual([line.split(" | ")[0].strip() for line in lines if "$provider" in line], ["printf '%s\\n' \"$provider\""])
    self.assertIn("dev_budget_gateway.py serve", lines[next(i for i, line in enumerate(lines) if "$provider" in line) + 1])
    self.assertLess(lines.index("unset PROVIDER_KEY"), next(i for i, line in enumerate(lines) if "openssl" in line))
    self.assertNotIn("HF_TOKEN", str(self.steps[holders[0]]))

  def test_which_account_a_label_opens(self):
    folder = self.folder({})
    for name, text in {"ple/eval/dev_set.yaml": dev_set(), "tools/gh": "#!/bin/sh\n"}.items():  # no artifact yet
      os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
      with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(os.path.join(folder, "tools", "gh"), 0o755)
    for label in self.LABELS:
      with self.subTest(label=label):
        env = {k: self.told(v, label) for k, v in self.job["env"].items()}
        code, said = self.shell(self.steps["Get the campaign's account"], folder, GITHUB_RUN_ATTEMPT="1", GITHUB_REPOSITORY="o/r", **env,
                                PATH=os.path.join(folder, "tools") + ":" + os.environ["PATH"])
        self.assertEqual(code, 1 if label.endswith("-rest") else 0, said)
        if code == 0:
          found, scheme = Account(os.path.join(folder, "account.db")).report(), budget.SCHEMES["second" if "-second" in label else "check"]
          self.assertEqual([found[k] for k in ("id", "mode", "model", "judge", "total", "shared", "rate")],
                           [env["CAMPAIGN"], "live" if label.endswith("-live") else "mock", *scheme[:4], 4_000])
          os.remove(os.path.join(folder, "account.db"))
        else:
          self.assertIn("ran before, and the account is missing", said)

  def test_the_account_is_there_before_and_saved_after(self):
    names = [step.get("name") for step in self.job["steps"]]
    order = ["Get the campaign's account", "Claim the task before any model call", "Start the budget gateway", "Watch the deliverables grow", "Run the kit's full check through the budget gateway",
             "Run the task through the budget gateway", "Write the account down", "Save the account", "Hold the results back if a key is in them", "Export the results (encrypted)", "Upload the encrypted results",
             "Grade the copies where a program grades"]
    self.assertEqual([n for n in names if n in order], order)
    for name in ("Write the account down", "Save the account"):
      self.assertTrue(self.steps[name]["if"].startswith("always()"), name)
      self.assertNotIn("cancelled", self.steps[name]["if"], "a cancelled run has used money too")
    self.assertEqual(self.steps["Claim the task before any model call"]["with"]["name"], "claim-${{ env.CAMPAIGN }}-${{ matrix.task }}")
    self.assertEqual(self.steps["Save the account"]["with"]["name"], "account-${{ env.CAMPAIGN }}-${{ matrix.task }}")

  def test_what_was_paid_for_is_saved(self):
    names = list(self.steps)
    for name in ("Hold the results back if a key is in them", "Export the results (encrypted)", "Upload the encrypted results"):
      self.assertTrue(self.steps[name]["if"].startswith("always()"), name)
      self.assertNotIn("cancelled", self.steps[name]["if"], name)
    trial = "attempt1/jobs/dev/made-up__x"
    files = {"results.json": "{}", f"{trial}/result.json": "{}", f"{trial}/agent/serve.log": "log", f"{trial}/verifier/detail.json": "the grader's",
             f"{trial}/deliverables/files/app/memo.md": "memo", f"{trial}/other.txt": "x"}
    common = ["attempt1/jobs/dev/made-up__x/agent/serve.log", "attempt1/jobs/dev/made-up__x/result.json", "results.json"]
    for graded, extra in ((False, [f"{trial}/deliverables/files/app/memo.md"]), (True, ["artifacts/made-up/files/app/memo.md"])):
      with self.subTest(graded=graded):
        folder = self.folder({**files, **({"artifacts/made-up/files/app/memo.md": "memo"} if graded else {})})
        code, said = self.shell(self.steps["Export the results (encrypted)"], folder, TASK="made-up")
        self.assertEqual((code, "TRACE-BUNDLE-END" in said), (0, True), said)
        stage = os.path.join(folder, "temp", "stage")
        self.assertEqual(sorted(os.path.relpath(os.path.join(at, name), stage) for at, _, inside in os.walk(stage) for name in inside),
                         sorted(["gateway.log"] + ["run/" + name for name in common + extra]))
    self.assertEqual(names[-1], "Say whether the next task may start", "after everything is saved")
    self.assertIn("steps.account.outcome == 'success'", self.steps[names[-1]]["if"])

  def test_the_curve_costs_the_run_nothing(self):
    watch, grade = self.steps["Watch the deliverables grow"], self.steps["Grade the copies where a program grades"]
    self.assertTrue(watch["run"].rstrip().endswith("&"), "beside the run")
    self.assertNotIn("env", watch)
    self.assertEqual((grade["if"], grade["continue-on-error"], set(grade["env"])), ("steps.run.outputs.graded == 'yes'", True, {"HF_TOKEN"}), "no key, and no way to fail the job")
    minutes = self.steps["Run the task through the budget gateway"]["timeout-minutes"] + grade["timeout-minutes"]
    self.assertLessEqual(minutes + 30, self.job["timeout-minutes"], "a job that is cut says nothing about the next task")
    folder = self.folder({"results.json": "{}"})
    for name in ("curve/versions.json", "curve/1/deliverables/files/app/a.zip", "watch.log"):
      os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
      with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write("a copy")
    self.shell(self.steps["Export the results (encrypted)"], folder, TASK="made-up")
    self.assertEqual(sorted(os.listdir(os.path.join(folder, "temp", "stage"))), ["gateway.log", "run", "versions.json", "watch.log"])
    self.assertEqual(self.shell(self.steps["Hold the results back if a key is in them"], folder, PROVIDER_KEY="copy", HF_TOKEN="")[0], 1)

  def test_only_a_real_key_holds_the_results_back(self):
    step = self.steps["Hold the results back if a key is in them"]
    folder = self.folder({"results.json": "a key-of-this-run-only and a word"})
    for key, code in (("key-that-pays", 0), ("", 0), ("a word", 1)):
      with self.subTest(key=key):
        self.assertEqual(self.shell(step, folder, PROVIDER_KEY=key, HF_TOKEN="")[0], code)

  def test_the_first_task_goes_alone(self):
    run = self.steps["Get the campaign's account"]["run"]
    self.assertEqual(run.count('--started "$STARTED"'), 2, "with an account and without one")
    self.assertIn(".workflow_run.head_repository_id", run)
    for name in ("run-ple-budget", "run-ple-budget-second"):
      first, = self.only[name + "-live"]
      self.assertEqual([self.told(self.job["env"]["STARTED"], name + end) for end in ("", "-live", "-rest")], ["", "", first])
      self.assertEqual((len(self.only[name]), self.only[name + "-rest"]), (2 if "-second" in name else 1, []), "which is for all that is left")
    self.assertEqual(PLAN[first].grading, "checks", "the second campaign begins with a task that needs no judge")
    self.assertEqual(self.job["strategy"]["matrix"], {"task": "${{ fromJSON(needs.budget-tasks.outputs.tasks) }}"})
    self.assertEqual((self.job["needs"], self.lister["outputs"]), ("budget-tasks", {"tasks": "${{ steps.list.outputs.tasks }}"}))

  def test_each_label_has_its_tasks(self):
    for name, scheme in (("run-ple-budget", "check"), ("run-ple-budget-second", "second")):
      with self.subTest(name=name):
        folder, tasks = self.folder({}), budget.plan(budget.SCHEMES[scheme])
        account = Account.create(os.path.join(folder, "account.db"), "x-01", "aistudio", MODEL, tasks, clock=lambda: DECEMBER)
        output = os.path.join(folder, "temp", "output")

        def listed(label):
          with open(output, "w", encoding="utf-8"):
            pass
          code, said = self.shell(self.listing, folder, ONLY=" ".join(self.only[label]), GITHUB_OUTPUT=output)
          with open(output, encoding="utf-8") as f:
            told = f.read()
          return json.loads(told.removeprefix("tasks=")) if code == 0 else said

        first, other = *self.only[name + "-live"], "data-center-site-model"
        self.assertEqual(set(listed(name)), set(self.only[name]))
        self.assertEqual(listed(name + "-live"), [first])
        if scheme == "check":
          self.assertEqual((self.only[name], list(tasks)), ([first], [first]))
        for done in (first, other)[:len(tasks)]:
          account.begin(done)
          account.reserve(done, "solver", done, 100, 100)
          account.outcome(done, "settled", {"prompt": 100, "cached": 0, "completion": 10})
          account.end(done)
        self.assertIn("every task that was asked for has run", listed(name + "-live"), "it cannot run twice")
        if scheme == "check":
          self.assertIn("every task that was asked for has run", listed(name + "-rest"), "and nothing else is left for it")
        else:
          self.assertEqual(listed(name + "-rest"), [t for t in tasks if t not in (first, other)], "also after a stop")

  def test_the_entry_runs_as_it_is_committed(self):
    self.assertEqual(self.job["steps"][0]["with"]["ref"], "${{ github.event.pull_request.head.sha }}", "the commit that the results name")
    self.assertNotIn("commit", self.steps["Check the entry as it is committed"]["run"])
    for tasks in self.only.values():
      self.assertLessEqual(set(tasks), {*PLAN, *budget.OWN})
    names = list(self.steps)
    self.assertEqual([n for n, step in self.steps.items() if "submission.yaml" in str(step)], ["Name the second model in this copy of the entry"])
    self.assertEqual(self.steps["Name the second model in this copy of the entry"]["if"], "contains(github.event.label.name, '-second')")
    self.assertLess(names.index("Check the entry as it is committed"), names.index("Name the second model in this copy of the entry"))

  def test_the_second_model_is_named_in_the_copy_alone(self):
    step, folder = self.steps["Name the second model in this copy of the entry"], tempfile.TemporaryDirectory()
    self.addCleanup(folder.cleanup)
    entry, tools = os.path.join(folder.name, "entry"), os.path.join(folder.name, "tools")
    for name, text in {"entry/submission.yaml": None, "entry/harness.py": "x = 1\n", "ple/x": "", "tools/uv": "#!/bin/sh\necho checked: $*\n"}.items():
      os.makedirs(os.path.dirname(os.path.join(folder.name, name)), exist_ok=True)
      if text is None:
        with open(os.path.join(rig.ROOT, "submission.yaml"), encoding="utf-8") as f:
          committed = text = f.read()
      with open(os.path.join(folder.name, name), "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(os.path.join(tools, "uv"), 0o755)
    git = ["git", "-c", "user.name=x", "-c", "user.email=x@example.org"]
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "x"]):
      subprocess.run([*git, *argv], cwd=entry, check=True)
    code, said = self.shell(step, folder.name, PATH=tools + ":" + os.environ["PATH"])
    self.assertEqual((code, "checked: run python -m kit validate ../entry" in said), (0, True), said)
    with open(os.path.join(entry, "submission.yaml"), encoding="utf-8") as f:
      before, after = yaml.safe_load(committed), yaml.safe_load(f)
    named = {"model_api": "openai-compatible/" + budget.SCHEMES["second"].model, "model_base_url": "https://llm.example.org/v1"}
    self.assertEqual(after, {**before, **named})
    self.assertNotEqual(self.shell(step, folder.name, PATH=tools + ":" + os.environ["PATH"])[0], 0, "a copy that is changed already")

  def test_what_the_kit_is_told(self):
    step, folder = self.steps["Run the task through the budget gateway"], self.folder({"results.json": '{"complete": true, "unmeasured": []}'})
    stand_in = f"#!{sys.executable}\nimport json, os, sys\njson.dump([sys.argv[1:], dict(os.environ)], open(os.environ['RUNNER_TEMP'] + '/seen.json', 'w'))\n"
    for name, text in {"tools/uv": stand_in, "temp/run_keys": "the-solvers\nthe-judges\nx\ny\n"}.items():
      os.makedirs(os.path.dirname(os.path.join(folder, name)), exist_ok=True)
      with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
        f.write(text)
    os.chmod(os.path.join(folder, "tools", "uv"), 0o755)
    for label in self.LABELS:
      with self.subTest(label=label):
        output = os.path.join(folder, "temp", "output")
        code, said = self.shell(step, folder, PATH=os.path.join(folder, "tools") + ":" + os.environ["PATH"], TASK="made-up", LIVE="", HF_TOKEN="hf",
                                GITHUB_OUTPUT=output, SERVER=self.told(step["env"]["SERVER"], label))
        self.assertEqual((code, "every task graded: True" in said), (0, True), said)
        with open(os.path.join(folder, "temp", "seen.json"), encoding="utf-8") as f:
          argv, env = json.load(f)
        server = ["--model-base-url", "http://localhost:4000/v1"] if "-second" in label else []
        self.assertEqual(argv, ["run", "python", "eval/run.py", "../entry", *server, "--tasks", "made-up", "--trials", "1", "--attempts", "1", "--no-export"])
        self.assertEqual({k: v for k, v in env.items() if k.startswith(("MODEL_", "JUDGE_"))}, {
            # a model on the competition's list is asked for with the first two, one of our own with the third
            "MODEL_PROXY_URL": "http://localhost:4000", "MODEL_PROXY_KEY": "the-solvers", "MODEL_API_KEY": "the-solvers",
            "JUDGE_BASE_URL": "http://localhost:4000", "JUDGE_API_KEY": "the-judges", "JUDGE_MODEL": budget.SCHEMES["second" if "-second" in label else "main"].judge})
        with open(output, encoding="utf-8") as f:
          self.assertIn("graded=yes", f.read())
    self.assertEqual({s.judge for s in budget.SCHEMES.values()}, {budget.SCHEMES["main"].model}, "one judge for all")

  def stubs(self, folder, *names):
    """Programs that only write down how they were called. Returns the PATH that finds them first."""
    os.makedirs(os.path.join(folder, "tools"), exist_ok=True)
    for name in names:
      path = os.path.join(folder, "tools", name)
      with open(path, "w", encoding="utf-8") as f:
        f.write(f"#!/bin/sh\necho \"{name} $* [$MODEL_PROXY_URL $MODEL_PROXY_KEY $JUDGE_API_KEY]\" >> \"$RUNNER_TEMP/called\"\nexit ${{STUB_EXIT:-0}}\n")
      os.chmod(path, 0o755)
    return os.path.join(folder, "tools") + ":" + os.environ["PATH"]

  @staticmethod
  def called(folder):
    path = os.path.join(folder, "temp", "called")
    with open(path, encoding="utf-8") as f:
      told = f.read().splitlines()
    os.remove(path)
    return told

  def test_what_the_kits_full_check_is_told(self):
    check, run, watch = (self.steps[n] for n in ("Run the kit's full check through the budget gateway", "Run the task through the budget gateway", "Watch the deliverables grow"))
    self.assertEqual([s["if"] for s in (check, run, watch)], ["matrix.task == 'kit-check'"] + ["matrix.task != 'kit-check'"] * 2, "one or the other")
    self.assertNotIn("env", check, "no key of anybody's")
    self.assertIn("steps.check.outputs.graded", self.steps["Write the account down"]["env"]["GRADED"])
    self.assertLessEqual(check["timeout-minutes"], run["timeout-minutes"])
    folder = self.folder({"results.json": "{}"})
    path, output = self.stubs(folder, "uv"), os.path.join(folder, "temp", "output")
    with open(os.path.join(folder, "temp", "run_keys"), "w", encoding="utf-8") as f:
      f.write("the-solvers\nthe-judges\nx\ny\n")
    for live, fails, more in (("", "0", "--cancel-test "), ("--live", "0", ""), ("--live", "1", "")):
      with self.subTest(live=live, fails=fails):
        with open(output, "w", encoding="utf-8"):
          pass
        code, said = self.shell(check, folder, PATH=path, LIVE=live, GITHUB_OUTPUT=output, STUB_EXIT=fails)
        self.assertEqual(code, int(fails), said)
        self.assertEqual(self.called(folder), [f"uv run python -m kit check {more}--work ../check ../entry [http://localhost:4000 the-solvers ]"])
        with open(output, encoding="utf-8") as f:
          self.assertEqual(f.read(), "" if fails == "1" else "graded=yes\n")

  def test_the_full_check_runs_as_in_the_second_stage(self):
    with open(os.path.join(rig.ROOT, "submission.yaml"), encoding="utf-8") as f:
      self.assertEqual(yaml.safe_load(f)["model_api"], "google-cloud/" + budget.SCHEMES["check"].model, "the gateway lets no other model through")
    start = self.steps["Start the budget gateway"]
    for task, config, room in (("kit-check", "proxy/neon_proxy.yaml", 8_000), ("a-task", "entry/tools/budget_proxy.yaml", 0)):
      with self.subTest(task=task):
        folder = self.folder({"results.json": "{}"})
        os.makedirs(os.path.join(folder, "ple", "kit", "model_proxy"))
        with open(os.path.join(folder, "ple", "kit", "model_proxy", "effort_default.py"), "w", encoding="utf-8") as f:
          f.write("# the kit's")
        path = self.stubs(folder, "uv", "python3", "curl")
        # what it started has ended by the time that the step looks for it: the stand-ins write at once
        code, said = self.shell({"run": start["run"].replace("> litellm.log 2>&1 < /dev/null &", "").replace("> gateway.log 2>&1 &", "").replace("echo $! >", "echo 0 >")},
                                folder, PATH=path, TASK=task, LIVE="", PROVIDER_KEY="")
        self.assertEqual(code, 0, said)
        told = self.called(folder)
        self.assertEqual([f"--config {config} --host 127.0.0.1 --port 4100" in line for line in told if line.startswith("uv")], [True], told)
        self.assertEqual([f"serve --account account.db --task {task} --bound payload --room {room}" in line for line in told if line.startswith("python3")], [True], told)
        self.assertTrue(os.path.exists(os.path.join(folder, config)))
        self.assertEqual(os.path.exists(os.path.join(folder, "proxy", "effort_default.py")), task == "kit-check")

  def test_the_full_checks_logs_are_kept(self):
    folder = self.folder({"results.json": "{}"})
    for name in ("check.json", "relay.log", "bundle/x.log", "bundle.tar"):
      os.makedirs(os.path.dirname(os.path.join(folder, "check", name)), exist_ok=True)
      with open(os.path.join(folder, "check", name), "w", encoding="utf-8") as f:
        f.write("a log")
    self.assertEqual(self.shell(self.steps["Hold the results back if a key is in them"], folder, PROVIDER_KEY="a log", HF_TOKEN="")[0], 1)
    code, said = self.shell(self.steps["Export the results (encrypted)"], folder, TASK="kit-check")
    self.assertEqual((code, sorted(os.listdir(os.path.join(folder, "temp", "stage", "check")))), (0, ["check.json", "relay.log"]), said)

  def test_the_shell_is_whole(self):
    for name, step in {**self.steps, "List": self.listing}.items():
      if "run" in step:
        done = subprocess.run(["bash", "-n"], input=step["run"], capture_output=True, text=True, check=False)
        self.assertEqual((done.returncode, done.stderr), (0, ""), name)


if __name__ == "__main__":
  unittest.main()
