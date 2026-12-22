# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""K01-K08: the Kaggle route with made-up data. No key, no model, loopback only.

Run: python3 -m unittest discover -s tests -p 'test_kaggle_proxy*.py' -v
"""

import asyncio
import contextlib
import decimal
import io
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

import rig
from rig import KEY, JUDGE_KEY, Rig, USAGE, events, whole

import harness  # pylint: disable=g-bad-import-order
import kaggle_proxy
import openai
import yaml

DEV_SET = """tasks:
- id: plain-task
  grading: checks
  deliverables: [/app/x]
- id: judged-task
  title: grading: not this line
  grading: rubric
- id: mixed-task
  grading: checks-judge
"""
WORKFLOW = os.path.join(rig.ROOT, ".github", "workflows", "ple-run.yml")


class Watched(dict):
  """An environment that remembers which variables were read."""

  def __init__(self, *args):
    super().__init__(*args)
    self.read = set()

  def get(self, key, default=None):
    self.read.add(key)
    return super().get(key, default)

  def __getitem__(self, key):
    self.read.add(key)
    return super().__getitem__(key)


def command(*args):
  """Runs the command line in this process: (exit status, output)."""
  out = io.StringIO()
  with contextlib.redirect_stdout(out):
    status = kaggle_proxy.main(list(args))
  return status, out.getvalue()


class ProxyTest(unittest.TestCase):

  def setUp(self):
    rig.OUTSIDE.clear()

  def tearDown(self):
    self.assertEqual(rig.OUTSIDE, [], "something tried to leave this machine")

  def rig(self, script=kaggle_proxy.rehearse, **options):
    made = Rig(script, **options)
    self.addCleanup(made.close)
    return made

  def refused(self, call, status, code=None):
    with self.assertRaises(openai.APIStatusError) as caught:
      call()
    self.assertEqual(caught.exception.status_code, status)
    if code:
      self.assertEqual(caught.exception.body["code"], code)
    return str(caught.exception)


class K01Selection(ProxyTest):

  def test_only_its_own_route_and_key(self):
    env = Watched({"GEMINI_API_KEY": "g", "OPENROUTER_API_KEY": "o", "NVIDIA_API_KEY": "n"})
    for route in ("auto", "aistudio", "gpt-oss", "nvidia", "", "kaggle"):
      with self.assertRaises(kaggle_proxy.Refused):
        kaggle_proxy.account_key(route, env, live=True)
    self.assertEqual(env.read, set(), "a wrong route reads no variable")
    for key in (None, "", "  ", "two words", "kéy"):
      env = Watched({"GEMINI_API_KEY": "g", **({} if key is None else {"KAGGLE_API_TOKEN": key})})
      with self.assertRaises(kaggle_proxy.Refused):
        kaggle_proxy.account_key("kaggle-gpt-oss", env, live=True)
      self.assertEqual(env.read, {"KAGGLE_API_TOKEN"})
    env = Watched({"KAGGLE_API_TOKEN": "made-up"})
    self.assertIsNone(kaggle_proxy.account_key("kaggle-gpt-oss", env, live=False))
    self.assertEqual(env.read, set(), "a mock run reads no key")

  def test_live_without_a_key_stops_before_sending(self):
    with (mock.patch.dict(os.environ, {"MODEL_PROXY_KEY": KEY, "GEMINI_API_KEY": "g"}),
          mock.patch.object(kaggle_proxy, "https_connect", side_effect=AssertionError("it tried to connect"))):
      os.environ.pop("KAGGLE_API_TOKEN", None)
      ledger = os.path.join(tempfile.mkdtemp(), "l.jsonl")
      status, out = command("serve", "--live", "--task", "t", "--campaign", "c", "--ledger", ledger)
    self.assertEqual(status, 1)
    self.assertIn("KAGGLE_API_TOKEN is missing", out)
    self.assertFalse(os.path.exists(ledger))

  def test_the_workflow_job_stands_apart(self):
    with open(WORKFLOW, encoding="utf-8") as f:
      jobs = yaml.safe_load(f)["jobs"]
    job = yaml.safe_dump(jobs["kaggle"])
    self.assertEqual(set(re.findall(r"secrets\.(\w+)", job)), {"KAGGLE_API_TOKEN", "HF_TOKEN"})
    self.assertNotRegex(job, r"(?i)gemini|openrouter|nvidia|typhoon|JUDGE_|MODEL_CHOICE")
    self.assertIn("inputs.model != 'kaggle-gpt-oss'", jobs["run"]["if"])
    self.assertNotIn("run-ple-kaggle", jobs["run"]["if"])
    self.assertEqual(set(re.findall(r'"(run-ple[\w-]*)"', jobs["kaggle"]["if"])),
                     {"run-ple-kaggle", "run-ple-kaggle-live"})
    # every use of the key depends on the live label
    for step in jobs["kaggle"]["steps"]:
      if "KAGGLE_API_TOKEN" in (step.get("env") or {}):
        self.assertIn("env.LIVE != ''", step["env"]["KAGGLE_API_TOKEN"])
    self.assertIn("run-ple-kaggle-live", jobs["kaggle"]["env"]["LIVE"])
    with open(os.path.join(rig.ROOT, "submission.yaml"), encoding="utf-8") as f:
      self.assertEqual(yaml.safe_load(f)["model_api"], "google-cloud/gemini-3.8-flash", "the entry keeps its model")


class K02Address(ProxyTest):

  def test_one_address_from_every_form(self):
    for base in ("https://m.kaggle.net/models", "https://m.kaggle.net/models/", "https://m.kaggle.net/models/openapi",
                 "https://m.kaggle.net/models/openapi/v1", "https://m.kaggle.net:443/models/openapi/v1/"):
      self.assertEqual(kaggle_proxy.chat_url(base), ("m.kaggle.net", "/models/openapi/v1/chat/completions"), base)
    self.assertEqual(kaggle_proxy.chat_url("https://M.Kaggle.com"), ("m.kaggle.com", "/openapi/v1/chat/completions"))

  def test_wrong_addresses_are_refused(self):
    for base in ("http://m.kaggle.net", "https://m.kaggle.net:8443", "https://m.kaggle.net:x", "https://kaggle.net.example",
                 "https://notkaggle.com", "https://me:pw@m.kaggle.net", "https://m.kaggle.net/?a=1", "m.kaggle.net", "", None, 5):
      with self.assertRaises(kaggle_proxy.Refused, msg=base):
        kaggle_proxy.chat_url(base)

  def test_wrong_address_gets_no_request(self):
    r = self.rig(mock={"base": "https://evil.example/openapi"})
    self.refused(r.ask, 402, "no_token")
    self.assertEqual(r.mock.chats, [])

  def test_a_redirect_is_not_followed(self):
    r = self.rig(lambda b, n: (307, "text/html", [b"moved"]))
    self.refused(r.ask, 402, "kaggle_stopped")
    self.assertEqual(len(r.mock.chats), 1)
    self.assertEqual(r.rows("close")[0]["http"], 307)


class K03Token(ProxyTest):

  def test_renewed_only_when_it_runs_out(self):
    for ttl, wanted in ((3600, 1), (kaggle_proxy.RENEW_SEC - 30, 3)):
      r = self.rig(lambda b, n: whole(usage=USAGE), mock={"ttl": ttl})
      for _ in range(3):
        r.ask()
      self.assertEqual(r.mock.token_calls, wanted, ttl)
      self.assertEqual({c["auth"] for c in r.mock.chats}, {f"Bearer mock-token-{i + 1}" for i in range(wanted)})

  def test_no_token_no_request(self):
    for options in ({"account": "wrong-account-key"}, {"mock": {"ttl": -10}}):
      r = self.rig(**options)
      self.refused(r.ask, 402, "no_token")
      self.refused(r.ask, 402, "no_token")
      self.assertEqual((r.mock.chats, r.mock.token_calls), ([], 1), "it stops at the first refusal")
      self.assertEqual(r.rows("close")[0]["state"], "not_sent")
      self.assertEqual(r.ledger.used, 0, "nothing was sent, so nothing stays set aside")
      self.assertEqual(r.summary()["stopped"], "no_token")

  def test_unexpected_token_answers(self):
    good = {"baseUri": "https://m.kaggle.net", "token": "t", "expiryTime": "2999-01-01T00:00:00.123456789Z"}
    for change, fine in (({}, True), ({"expiryTime": None}, False), ({"expiryTime": "soon"}, False), ({"token": ""}, False),
                         ({"expiryTime": "2999-01-01T00:00:00"}, False), ({"token": None}, False)):
      answer = json.dumps({**good, **change}).encode()
      conn = mock.Mock()
      conn.getresponse.return_value = mock.Mock(status=200, read=lambda n, a=answer: a)
      tokens = kaggle_proxy.Tokens("k", lambda host, timeout, c=conn: c)
      if fine:
        self.assertEqual(tokens.get(), ("m.kaggle.net", "/openapi/v1/chat/completions", "t"))
      else:
        with self.assertRaises(kaggle_proxy.Refused, msg=change):
          tokens.get()

  def test_no_key_leaves_the_proxy(self):
    r = self.rig(lambda b, n: whole(usage=USAGE) if n == 1 else (400, "application/json", [b'{"error":"bad field"}']))
    said = r.ask().model_dump_json() + self.refused(r.ask, 400)
    for secret in (r.mock.account, "mock-token", KEY):
      self.assertNotIn(secret, said + r.text())
    self.assertNotIn(KEY, json.dumps(r.mock.chats), "the run's own key does not go to Kaggle")
    agents = {c["headers"]["User-Agent"] for c in r.mock.chats}
    self.assertEqual(agents, {"model-proxy/1.0"}, "no project name in a request to Kaggle")


class K04Streaming(ProxyTest):

  def tool_stream(self, n_first_usage):
    call = lambda i, name=None, args="", rid=None: {"tool_calls": [{  # pylint: disable=g-long-lambda
        "index": i, **({"id": rid, "type": "function"} if rid else {}), "function": {
            **({"name": name} if name else {}), "arguments": args}}]}
    running = kaggle_proxy.sse({"choices": [], "usage": {"prompt_tokens": 500, "completion_tokens": n_first_usage}})
    return events({"role": "assistant", "content": None}, call(0, "bash", "", "call_a"), call(0, args='{"comm'),
                  running, call(1, "read_file", '{"pa', "call_b"), call(0, args='and": "ls"}'), call(1, args='th": "/é"}'),
                  finish="tool_calls", usage={"prompt_tokens": 500, "completion_tokens": 60,
                                              "prompt_tokens_details": {"cached_tokens": 100},
                                              "completion_tokens_details": {"reasoning_tokens": 40}})

  def test_split_tool_calls_and_one_usage(self):
    r = self.rig(lambda b, n: self.tool_stream(3))
    s, _ = rig.session()
    counted = []

    async def usage(*args):
      counted.append(args)

    s.usage = usage

    async def turn():
      agent = harness.Agent(s)
      agent.messages = [{"role": "user", "content": "made-up"}]
      return await agent.complete()

    reply = r.drive(turn)
    self.assertEqual([(c["id"], c["name"], json.loads(c["arguments"])) for c in reply.calls.values()],
                     [("call_a", "bash", {"command": "ls"}), ("call_b", "read_file", {"path": "/é"})])
    self.assertEqual(reply.finish, "tool_calls")
    self.assertEqual(counted, [("gpt-oss-120b", 500, 60, 100)])
    role = r.summary()["roles"]["solver"]
    self.assertEqual((role["requests"], role["prompt"], role["cached"], role["completion"], role["reasoning"]),
                     (1, 500, 100, 60, 40), "the last usage counts, once, and thinking is not added again")
    sent = r.mock.chats[0]["body"]
    self.assertEqual((sent["model"], sent["stream_options"], bool(sent["tools"])),
                     ("openai/gpt-oss-120b", {"include_usage": True}, True))

  def test_a_piece_without_a_delta_ends_the_answer(self):
    """The first live run (22 Dec 2026) failed on its first answer over such a piece."""
    call = {"tool_calls": [{"index": 0, "id": "call_a", "type": "function", "function": {
        "name": "bash", "arguments": '{"command": "ls"}'}}]}
    for last in ({"delta": None}, {}):
      with self.subTest(last):
        end = kaggle_proxy.sse({"choices": [{"index": 0, **last, "finish_reason": "tool_calls"}], "usage": USAGE})
        r = self.rig(lambda b, n, end=end: events(call, end, finish=None))
        s, _ = rig.session()

        async def turn(s=s):
          agent = harness.Agent(s)
          agent.messages = [{"role": "user", "content": "made-up"}]
          return await agent.complete()

        reply = r.drive(turn)
        self.assertEqual([(c["name"], c["arguments"]) for c in reply.calls.values()], [("bash", '{"command": "ls"}')])
        self.assertEqual((reply.finish, reply.usage.total_tokens), ("tool_calls", 107))

  def test_the_ledger_notes_fields_but_not_what_they_say(self):
    r = self.rig(lambda b, n: events({"content": "แรงลม"}, {"content": "1.6W"}, {"content": None, "a secret name": 1},
                                     usage=USAGE))
    for _ in r.ask(stream=True):
      pass
    head = "{choices[{delta{%s},finish_reason%s,index}],created,id,model,object%s}"
    self.assertEqual(r.rows("close")[0]["shapes"], {
        head % ("content", "=null", ""): 2,
        head % ("?,content=null", "=null", ""): 1,
        head % ("", "", ""): 1,
        "{choices[],created,id,model,object,usage{completion_tokens,prompt_tokens,total_tokens}}": 1})
    for word in ("แรงลม", "1.6W", "secret"):
      self.assertNotIn(word, r.text())

  def test_text_arrives_while_the_model_writes(self):
    r = self.rig(lambda b, n: events({"content": "first"}, 1.0, {"content": " second"}, usage=USAGE))
    at = [time.monotonic() for _ in r.ask(stream=True)]
    self.assertGreater(at[1] - at[0], 0.5)

  def test_events_split_anywhere(self):
    status, kind, parts = events({"content": "แรงลม 1.6W"}, usage=USAGE)
    data = b"".join(parts)
    r = self.rig(lambda b, n: (status, kind, [data[i:i + 7] for i in range(0, len(data), 7)]))
    self.assertEqual("".join(c.choices[0].delta.content or "" for c in r.ask(stream=True) if c.choices), "แรงลม 1.6W")
    self.assertEqual(r.rows("close")[0]["usage"]["completion"], 35)

  def test_a_whole_answer_to_a_stream_request_is_told_apart(self):
    tool = [{"id": "call_a", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]
    r = self.rig(lambda b, n: whole(None, USAGE, tool_calls=tool))
    parts = [c for c in r.ask(stream=True)]
    self.assertEqual(parts[0].choices[0].delta.tool_calls[0].function.name, "bash")
    self.assertEqual(parts[-1].usage.total_tokens, 107)
    self.assertEqual(r.rows("close")[0]["stream"], "whole", "not evidence that Kaggle streams")


class K05Failures(ProxyTest):

  def test_a_failed_request_is_not_sent_again(self):
    quota = b'{"error":{"message":"quota 9.87 of 10 USD used, resets 2026-12-22T00:00:00Z","type":"invalid_request_error"}}'
    cases = {
        "429": lambda b, n: (429, "application/json", [quota]),
        "503": lambda b, n: (503, "text/plain", [b"busy"]),
        "silence": lambda b, n: (200, "text/event-stream", [3.0]),
        "cut": lambda b, n: events({"content": "half"}, None),
        "no finish": lambda b, n: events({"content": "half"}, finish=None, done=False),
        "error event": lambda b, n: events({"content": "a"}, kaggle_proxy.sse(json.loads(quota)), finish=None),
        "not json": lambda b, n: (200, "application/json", [b"<html>"]),
        "odd answer": lambda b, n: (200, "application/json", [b'{"choices": 1}']),
        "odd event": lambda b, n: events({"content": "a"}, kaggle_proxy.sse({"choices": 1})),
        "account text in a 400": lambda b, n: (400, "application/json", [quota]),
    }
    for name, script in cases.items():
      with self.subTest(name), mock.patch.object(kaggle_proxy, "READ_SEC", 0.4):
        r = self.rig(script)
        with self.assertRaises(openai.OpenAIError) as caught:
          for _ in r.ask(stream=True):
            pass
        said = str(caught.exception) + self.refused(r.ask, 402, "kaggle_stopped") + r.text()
        for detail in ("quota 9.87", "10 USD", "T00:00:00Z"):
          self.assertNotIn(detail, said)
        self.assertEqual(len(r.mock.chats), 1, "one request reached Kaggle")
        row, opened = r.rows("close")[0], r.rows("open")[0]
        self.assertEqual((row["state"], row["usage"]), ("refused" if row.get("http") in (400, 429) else "unknown", None))
        self.assertEqual(r.ledger.used, opened["upper"], "what was set aside stays set aside")
        self.assertEqual(r.summary()["roles"]["solver"]["tokens_kept_aside"], opened["upper"])

  def test_a_bad_request_keeps_its_text_and_does_not_stop_the_task(self):
    text = "This model's maximum context length is 131072 tokens"
    error = {"error": {"message": text, "type": "invalid_request_error", "code": "context_length_exceeded"}}
    r = self.rig(lambda b, n: (400, "application/json", [json.dumps(error).encode()]) if n == 1 else whole(usage=USAGE))
    self.assertIn(text, self.refused(r.ask, 400, "context_length_exceeded"))
    self.assertEqual(r.ask().choices[0].message.content, "OK")
    # the same inside a stream that had started already
    r = self.rig(lambda b, n: events(kaggle_proxy.sse(error), finish=None, done=False) if n == 1 else whole(usage=USAGE))
    with self.assertRaises(openai.APIError) as caught:
      list(r.ask(stream=True))
    self.assertIn(text, str(caught.exception))
    self.assertEqual(r.rows("close")[0]["state"], "refused")
    self.assertEqual(r.ask().choices[0].message.content, "OK")

  def test_a_refused_field_is_named_to_the_harness(self):
    detail = [{"type": "extra_forbidden", "loc": ["body", "messages", 2, "reasoning_content"], "msg": "Extra inputs"}]
    r = self.rig(lambda b, n: (422, "application/json", [json.dumps({"detail": detail}).encode()]))
    self.assertIn("reasoning_content", self.refused(r.ask, 422))
    r = self.rig(lambda b, n: (422, "application/json", [b'{"detail": "quota 9.87 USD used up"}']))
    self.assertNotIn("9.87", self.refused(r.ask, 402))

  def test_unreachable_is_known_not_to_be_sent(self):
    r = self.rig()
    r.proxy.tokens.get()
    r.mock.shutdown()
    r.mock.server_close()
    self.refused(r.ask, 503, "unreachable")
    self.assertEqual((r.rows("close")[0]["state"], r.ledger.used, r.ledger.stopped), ("not_sent", 0, None))

  def closed(self, r):
    """The first request's outcome, which the proxy may record after its caller left."""
    for _ in range(100):
      with r.ledger.lock:  # the row and the totals change together
        if rows := r.rows("close"):
          return rows[0]
      time.sleep(0.05)
    return self.fail("no outcome on record")

  def test_a_harness_that_leaves_is_not_a_failure_of_kaggle(self):
    flowing = events(*[{"content": "x "}, 0.01] * 300)
    for _ in range(3):
      r = self.rig(lambda b, n: flowing if n == 1 else whole(usage=USAGE))
      stream = r.ask(stream=True)
      next(iter(stream))
      stream.close()
      row = self.closed(r)
      self.assertEqual((row["state"], row["failed"], row["note"]), ("unknown", False, "the harness dropped the request"))
      self.assertGreater(r.ledger.used, 0, "what it used is not known")
      self.assertEqual(r.ask().choices[0].message.content, "OK", "the next call may go")

  def test_a_harness_that_left_early_sends_nothing(self):
    r = self.rig()
    get = r.proxy.tokens.get
    r.proxy.tokens.get = lambda: time.sleep(0.8) or get()
    with self.assertRaises(openai.APITimeoutError):
      r.client().with_options(timeout=0.3).chat.completions.create(
          model="gpt-oss-120b", messages=[{"role": "user", "content": "x"}])
    self.assertEqual(self.closed(r)["state"], "not_sent")
    self.assertEqual((r.mock.chats, r.ledger.used), ([], 0))

  def test_cancel_in_mid_stream_drops_the_request_at_kaggle(self):
    r = self.rig(lambda b, n: events({"content": "part"}, 20.0, {"content": "never"}))
    s, _ = rig.session()

    async def turn():
      agent = harness.Agent(s)
      agent.messages = [{"role": "user", "content": "made-up"}]
      asyncio.get_running_loop().call_later(0.5, s.cancelled.set)
      began = time.monotonic()
      with self.assertRaises(harness.taskbridge.Cancelled):
        await agent.complete(head="")
      return time.monotonic() - began

    self.assertLess(r.drive(turn), 2.5, "the harness is free within two seconds of the cancel")
    self.assertTrue(r.mock.dropped.wait(2), "Kaggle's side is closed too")
    self.assertEqual(s.final_message, "part", "what had arrived is kept")
    self.assertEqual((self.closed(r)["state"], self.closed(r)["failed"]), ("unknown", False))
    self.assertGreater(r.ledger.used, 0)
    self.assertEqual(len(r.mock.chats), 1)

  def test_cancel_over_the_task_socket(self):
    r = self.rig(lambda b, n: events({"content": "B1 passes so far"}, 20.0, {"content": "never"}))

    async def streaming():
      while not r.mock.chats:
        await asyncio.sleep(0.02)
      await asyncio.sleep(0.3)

    closing, took, late = r.drive(lambda: rig.cancelled_run("Write the memo /app/output/memo.md.", streaming))
    self.assertEqual([m["type"] for m in closing], ["done"], "one closing message")
    self.assertIn("B1 passes so far", closing[0]["final_message"])
    self.assertLess(took, 2)
    self.assertEqual(late, [], "nothing is asked of the task after the cancel")
    self.assertEqual((len(r.mock.chats), r.ledger.used), (1, r.rows("open")[0]["upper"]))

  def test_the_harness_keeps_its_work_when_kaggle_stops(self):
    made = "Beam B1 passes: utilisation 0.82 under 1.2G+1.5Q, checked by hand.\n" * 3
    call = lambda path: events({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {  # pylint: disable=g-long-lambda
        "name": "write_file", "arguments": json.dumps({"path": path, "content": made})}}]}, finish="tool_calls", usage=USAGE)
    s, work = rig.session("Write the beam memo and save it as /app/output/memo.md.")
    path = os.path.join(work, "output/memo.md")
    r = self.rig(lambda b, n: call(path) if n == 1 else (429, "application/json", [b"{}"]))
    began = time.monotonic()
    answer = r.drive(lambda: harness.Agent(s).run())
    self.assertLess(time.monotonic() - began, 5, "it does not wait to ask again")
    with open(path, encoding="utf-8") as f:
      self.assertEqual(f.read(), made)
    self.assertIn(path, answer)
    self.assertEqual(len(r.mock.chats), 2)


class K06Costs(ProxyTest):

  def test_a_good_answer_without_usage_has_no_known_cost(self):
    bad = {"prompt_tokens": 5, "completion_tokens": 1, "prompt_tokens_details": {"cached_tokens": 9}}
    for usage in (None, bad, {"prompt_tokens": 5}, {"prompt_tokens": -1, "completion_tokens": 2}):
      r = self.rig(lambda b, n, u=usage: whole(usage=u))
      self.assertEqual(r.ask().choices[0].message.content, "OK")
      total = r.summary()
      role = total["roles"]["solver"]
      self.assertEqual((role["states"], role["without_usage"], total["cost_usd"], total["cost_status"]),
                       ({"answered": 1}, 1, None, "NOT EVALUATED"))
      self.assertEqual(role["tokens_kept_aside"], r.rows("open")[0]["upper"])
      self.assertEqual(r.ask().choices[0].message.content, "OK", "a missing usage is not a failure")

  def test_quota_change(self):
    def quota(day="1.25", month="7.5", reset="2026-12-23T00:00:00Z"):
      rows = [("QUOTA_REFILL_PERIOD_DAILY", day, reset), (2, month, "2027-01-01T00:00:00Z")]
      return {"quotaBalances": [{"refillPeriod": p, "totalQuotaAllowed": 10, "refillTime": t,
                                 **({} if u is None else {"quotaUsed": u})} for p, u, t in rows]}
    change = kaggle_proxy.quota_change
    self.assertEqual(change(quota(), quota("1.2625", "7.5125"))[0], decimal.Decimal("0.0125"), "compared, not added")
    for after, why in ((quota(None), "could not be read"), (quota(reset="2026-12-24T00:00:00Z"), "period changed"),
                       (quota("0.1", "7.6"), "period changed"), (quota("1.26", "7.52"), "different amounts"),
                       (quota(), "has not moved"), ({}, "could not be read")):
      usd, said = change(quota(), after)
      self.assertIsNone(usd)
      self.assertIn(why, said)

  def test_more_tokens_than_set_aside_stops_the_task(self):
    r = self.rig(lambda b, n: whole(usage={"prompt_tokens": 50_000, "completion_tokens": 64}))
    r.ask()
    self.assertEqual(r.ledger.used, 50_064, "the real number, not a trimmed one")
    self.refused(r.ask, 402, "cap_breach")
    self.assertEqual(r.summary()["stopped"], "cap_breach")

  def test_limits_hold_with_requests_at_the_same_time(self):
    r = self.rig(lambda b, n: events(0.5, {"content": "x"}, usage=USAGE), max_tokens=5_000)
    first = r.ask(stream=True)  # holds about 2,200 tokens until it ends
    second = r.ask(stream=True)
    self.refused(r.ask, 402, "task_budget_exhausted")
    self.assertEqual(len(r.mock.chats), 2)
    for stream in (first, second):
      list(stream)
    self.assertEqual(r.ledger.used, 214)
    r.ask(stream=True).close()
    self.assertEqual(r.summary()["denied"], {"task_budget_exhausted": 1})
    r = self.rig(lambda b, n: whole(usage=USAGE), max_requests=1)
    r.ask()
    self.refused(r.ask, 402, "task_budget_exhausted")


class K07Judge(ProxyTest):

  def test_the_solver_cannot_use_the_judge(self):
    r = self.rig(lambda b, n: whole(usage=USAGE), judge=True)
    for model in ("gpt-oss-120b-judge", "openai/gpt-oss-120b", "gemini-3.8-flash", "claude-opus-5-5"):
      self.refused(lambda m=model: r.ask(model=m), 403, "model_not_allowed")
    self.refused(lambda: r.ask(key=JUDGE_KEY), 403, "model_not_allowed")
    self.refused(lambda: r.ask(key="another-key"), 401)
    self.assertEqual(r.mock.chats, [])
    self.assertEqual(r.summary()["denied"], {"model_not_allowed": 5})
    r.ask(key=JUDGE_KEY, model="gpt-oss-120b-judge")
    self.assertEqual(r.mock.chats[0]["body"]["model"], "openai/gpt-oss-120b")
    self.assertEqual(set(r.summary()["roles"]), {"judge"}, "its use is on the judge's account")

  def test_without_a_judge_key_there_is_no_judge(self):
    r = self.rig()
    self.refused(lambda: r.ask(key=JUDGE_KEY, model="gpt-oss-120b-judge"), 401)
    self.assertEqual(r.mock.chats, [])

  def test_judged_tasks_are_not_started(self):
    path = os.path.join(tempfile.mkdtemp(), "dev_set.yaml")
    with open(path, "w", encoding="utf-8") as f:
      f.write(DEV_SET)
    run = lambda tasks, *more: command("check", "--route", "kaggle-gpt-oss", "--tasks", tasks, "--dev-set", path, *more)
    self.assertEqual(run("plain-task")[0], 0)
    for tasks in ("judged-task", "plain-task,mixed-task"):
      status, out = run(tasks)
      self.assertEqual(status, 1)
      self.assertIn("NOT EVALUATED", out)
      self.assertEqual(run(tasks, "--judge")[0], 0)
    for tasks in ("no-such-task", "", "plain-task,plain-task"):
      self.assertEqual(run(tasks)[0], 1)

  def test_the_real_dev_set(self):
    if not os.environ.get("PLE_KIT"):
      self.skipTest("PLE_KIT does not name a checkout of the kit")
    path = os.path.join(os.environ["PLE_KIT"], "eval", "dev_set.yaml")
    with open(path, encoding="utf-8") as f:
      text = f.read()
    found = kaggle_proxy.gradings(text)
    self.assertEqual(found, {t["id"]: t["grading"] for t in yaml.safe_load(text)["tasks"]})
    self.assertEqual(sorted(found.values()).count("checks"), 12)
    self.assertEqual(len(found), 29)


# Runs the command line with every connection off this machine refused.
GUARDED = """
import socket, sys
connect = socket.socket.connect
def guarded(sock, address):
  if sock.family != socket.AF_UNIX and address[0] not in ("127.0.0.1", "::1"):
    print("OUTSIDE", address, flush=True)
    raise OSError("outside")
  return connect(sock, address)
socket.socket.connect = guarded
sys.path.insert(0, sys.argv.pop(1))
import kaggle_proxy
sys.exit(kaggle_proxy.main())
"""


class K08Rehearsal(ProxyTest):

  def serve(self, ledger, *more):
    """Starts the proxy the way the workflow does, without any provider's key."""
    env = {"PATH": os.environ["PATH"], "MODEL_PROXY_KEY": KEY}
    proc = subprocess.Popen(
        [sys.executable, "-c", GUARDED, os.path.join(rig.ROOT, "tools"), "serve", "--task", "plain-task",
         "--campaign", "rehearsal", "--ledger", ledger, "--port", "0", "--host", "127.0.0.1", *more],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    self.addCleanup(proc.stdout.close)
    self.addCleanup(proc.wait)
    self.addCleanup(proc.kill)
    line = proc.stdout.readline()
    self.assertIn("MOCK: nothing leaves this machine; judge off", line)
    return proc, "http://127.0.0.1:" + re.search(r"port (\d+)", line)[1] + "/v1"

  def test_from_the_choice_to_the_results(self):
    folder = tempfile.mkdtemp()
    dev_set, ledger = os.path.join(folder, "dev_set.yaml"), os.path.join(folder, "ledger.jsonl")
    with open(dev_set, "w", encoding="utf-8") as f:
      f.write(DEV_SET)
    self.assertEqual(command("check", "--route", "kaggle-gpt-oss", "--tasks", "plain-task", "--dev-set", dev_set)[0], 0)
    proc, url = self.serve(ledger)
    s, work = rig.session("Write the beam memo and save it as /app/output/memo.md.")

    async def run():
      harness.MODEL = "gpt-oss-120b"
      harness.client = openai.AsyncOpenAI(base_url=url, api_key=KEY, max_retries=0, timeout=60)
      return await harness.Agent(s).run()

    rig.rescue_check.EVENTS.clear()
    answer = asyncio.run(run())
    proc.send_signal(signal.SIGTERM)
    self.assertEqual(proc.wait(10), 0)
    self.assertNotIn("OUTSIDE", proc.stdout.read())
    with open(os.path.join(work, "output/memo.md"), encoding="utf-8") as f:
      self.assertIn("MOCK rehearsal", f.read())
    self.assertIn("MOCK rehearsal answer", answer)
    status, out = command("summary", ledger)
    total = json.loads(out)
    self.assertEqual((status, total["campaign"], total["provider"], total["stopped"], total["cost_status"]),
                     (0, "rehearsal", "kaggle", None, "NOT EVALUATED"))
    calls = len(rig.rescue_check.events("call"))
    self.assertGreaterEqual(calls, 3, "a tool turn, an answer and a reviewer call")
    self.assertEqual(total["roles"]["solver"]["states"], {"answered": calls}, "the proxy and the harness count the same")
    with open(ledger, encoding="utf-8") as f:
      exported = f.read() + answer + json.dumps(rig.rescue_check.EVENTS, default=str) + "".join(s.logs)
    for secret in (KEY, kaggle_proxy.MockKaggle.account, "mock-token"):
      self.assertNotIn(secret, exported)
    self.assertNotIn("beam memo", exported[:exported.index(answer)], "no text of the task in the ledger")

  def test_a_killed_proxy_does_not_forget(self):
    folder = tempfile.mkdtemp()
    ledger = os.path.join(folder, "ledger.jsonl")
    proc, url = self.serve(ledger)
    client = openai.OpenAI(base_url=url, api_key=KEY, max_retries=0, timeout=30)
    ask = lambda c: c.chat.completions.create(model="gpt-oss-120b", messages=[{"role": "user", "content": "x"}], max_tokens=9)
    ask(client)
    proc.kill()
    proc.wait()
    again = kaggle_proxy.Ledger(ledger, "rehearsal", "plain-task")
    self.assertEqual((again.requests, again.stopped), (1, None), "a restart keeps the count")
    again.open("solver", 1_000)  # a request whose outcome nobody saw
    late = kaggle_proxy.Ledger(ledger, "rehearsal", "plain-task")
    self.assertEqual(late.stopped[0], "kaggle_stopped")
    with self.assertRaises(kaggle_proxy.Stop):
      late.open("solver", 1)
    self.assertGreaterEqual(late.used, 1_000)
    for campaign, task in (("another", "plain-task"), ("rehearsal", "another")):
      with self.assertRaises(kaggle_proxy.Refused):
        kaggle_proxy.Ledger(ledger, campaign, task)
    with open(ledger, "ab") as f:
      f.write(b'{"ev": "open", "id"')
    with self.assertRaises(kaggle_proxy.Refused):
      kaggle_proxy.Ledger(ledger, "rehearsal", "plain-task")


if __name__ == "__main__":
  unittest.main()
