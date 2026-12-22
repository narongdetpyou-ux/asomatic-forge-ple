# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""What the harness does when answers arrive empty: the model wrote something, but
neither text nor a tool call comes through. gpt-oss did so in five of seven
answers over Kaggle on 22 Dec 2026. Made-up data, a scripted model, loopback only."""

import asyncio
import json
import os
import time
import unittest
from unittest import mock

import rig
from rig import Rig

import harness  # pylint: disable=g-bad-import-order
import kaggle_proxy  # pylint: disable=g-bad-import-order
import text_tools  # pylint: disable=g-bad-import-order

MEMO = "Beam B1 passes: utilisation 0.82 under 1.2G+1.5Q, checked by hand.\n" * 3
TASK = "Write the beam memo and save it as /app/output/memo.md."
DONE = "The memo is written; B1 passes at 0.82."
USAGE = {"prompt_tokens": 72, "completion_tokens": 35, "total_tokens": 107, "prompt_tokens_details": {"cached_tokens": 8},
         "cost": {"input_tokens_cost_nanodollars": 6480, "output_tokens_cost_nanodollars": 17500}}
NAMES = {"bash", "read_file", "write_file", "edit_file", "ledger_update", "check_deliverables"}


def calls(*commands, ids=True):
  """A message that calls bash once per command."""
  return {"tool_calls": [{**({"id": f"c{i}"} if ids else {}), "type": "function", "function": {
      "name": "bash", "arguments": json.dumps({"command": command})}} for i, command in enumerate(commands)]}


def gateway(body, message=None, finish="stop", hidden=6, usage=USAGE):
  """An answer in the shape Kaggle's gateway gave: a piece without a delta for
  each hidden token, a call in one piece, then the usage. Without `message` the
  answer is empty."""
  message = {"role": "assistant", "content": None, **(message or {})}
  if not body.get("stream"):
    return 200, "application/json", [json.dumps({
        "id": "x", "object": "chat.completion", "created": 0, "model": "openai/gpt-oss-120b",
        "choices": [{"index": 0, "message": message, "finish_reason": finish}], "usage": usage}).encode()]

  def piece(delta, reason=None):
    return kaggle_proxy.sse({"id": "x", "object": "chat.completion.chunk", "created": 0, "model": "openai/gpt-oss-120b",
                             "choices": [{"index": 0, "delta": delta, "finish_reason": reason}]})
  parts = [piece({"role": "assistant"})] + [piece(None) for _ in range(hidden)]
  if message.get("tool_calls"):
    parts.append(piece({"role": "assistant", "tool_calls": [{"index": i, **c} for i, c in enumerate(message["tool_calls"])]}))
  elif message["content"]:
    parts += [piece({"content": word}) for word in message["content"].splitlines(keepends=True)]
  parts += [piece(None, finish), kaggle_proxy.sse({"id": "x", "object": "chat.completion.chunk", "created": 0,
                                                   "model": "openai/gpt-oss-120b", "choices": [], "usage": usage})]
  return 200, "text/event-stream", parts + [b"data: [DONE]\n\n"]


class Model:
  """Works through `commands`, one per answer, then says it is done. `lost(body, n)`
  tells whether the call in answer n is dropped on the way."""

  def __init__(self, commands, lost, says=DONE):
    self.commands, self.lost, self.says, self.empty = commands, lost, says, []

  def __call__(self, body, n):
    said = [str(m.get("content")) for m in body["messages"] if m["role"] != "system"]
    done = sum(m["role"] == "tool" for m in body["messages"]) + sum(text.count("[output of ") for text in said)
    self.empty.append(False)
    if done >= len(self.commands):
      return gateway(body, {"content": self.says})
    command = self.commands[done]
    if not body.get("tools"):
      return gateway(body, {"content": f"Next step.\n\n{text_tools.block('bash', json.dumps({'command': command}))}\n"})
    if self.lost(body, n):
      self.empty[-1] = True
      return gateway(body)
    return gateway(body, calls(command), finish="tool_calls")


class BlankAnswerTest(unittest.TestCase):

  def play(self, script, task=TASK, proxy=True):
    s, work = rig.session(task)
    self.path = os.path.join(work, "output/memo.md")
    r = Rig(script(self.path) if not isinstance(script, Model) else script)
    self.addCleanup(r.close)
    if not proxy:
      r.url = f"http://127.0.0.1:{r.mock.server_address[1]}/v1"
    rig.OUTSIDE.clear()
    rig.rescue_check.EVENTS.clear()
    with mock.patch.object(harness, "REVIEW_MODE", "off"), mock.patch.object(harness.Agent, "pause", self.no_pause):
      self.pauses = []
      answer = r.drive(lambda: harness.Agent(s).run())
    self.assertEqual(rig.OUTSIDE, [])
    self.bodies, self.rig = [c["body"] for c in r.mock.chats], r
    self.forms = [e["to"] for e in rig.rescue_check.events("form")]
    return answer

  async def no_pause(self, seconds):
    self.pauses.append(seconds)

  def written(self):
    with open(self.path, encoding="utf-8") as f:
      return f.read()

  def steps(self, path):
    return ["ls -la", f"printf '%s' '{MEMO[:60]}' > {path}", f"cat {path}"]

  def test_a_call_lost_in_the_stream_comes_in_one_piece(self):
    model = Model([], lambda body, n: body.get("stream"))

    def script(path):
      model.commands = self.steps(path)
      return model

    answer = self.play(script)
    self.assertEqual(answer, DONE)
    self.assertEqual(self.written(), MEMO[:60])
    self.assertEqual(self.forms, ["whole"])
    self.assertEqual(len(self.bodies), 2 + 3 + 1, "two empty answers, three steps and the summary")
    self.assertNotIn("stream_options", self.bodies[-1])
    self.assertTrue(self.bodies[-1]["tools"])

  def test_calls_that_are_always_lost_are_written_as_text(self):
    model = Model([], lambda body, n: n != 1)  # the first call arrives, as it did over Kaggle

    def script(path):
      model.commands = self.steps(path)
      return model

    answer = self.play(script)
    self.assertEqual(answer, DONE)
    self.assertEqual(self.written(), MEMO[:60])
    self.assertEqual(self.forms, ["whole", "text"])
    self.assertEqual(sum(model.empty), 4)
    text = self.bodies[-1]
    self.assertNotIn("tools", text)
    self.assertNotIn("tool_choice", text)
    self.assertEqual({m["role"] for m in text["messages"]}, {"system", "user", "assistant"})
    self.assertTrue(all(set(m) == {"role", "content"} for m in text["messages"]))
    roles = [m["role"] for m in text["messages"][1:]]
    self.assertTrue(all(a != b for a, b in zip(roles, roles[1:])), "user and assistant take turns")
    said = "\n".join(m["content"] for m in text["messages"])
    self.assertIn("```bash\nls -la\n```", said, "the call made before is shown as a block")
    self.assertIn("[output of bash]\nexit code 0", said)

  def test_every_other_answer_empty_changes_the_form_too(self):
    model = Model([], lambda body, n: n % 2 == 0)

    def script(path):
      model.commands = [f"echo step {i}" for i in range(6)] + self.steps(path)
      return model

    self.assertEqual(self.play(script), DONE)
    self.assertEqual(self.written(), MEMO[:60])
    self.assertEqual(self.forms, ["whole", "text"])
    self.assertEqual(sum(model.empty), 6, "three in each form of native calls")

  def test_a_finished_run_that_says_nothing_ends_soon(self):
    model = Model([], lambda body, n: False, says=None)

    def script(path):
      model.commands = self.steps(path)
      return model

    answer = self.play(script)
    self.assertEqual(len(self.bodies), 3 + 5, "two in each form of native calls, and one as text")
    self.assertIn("output/memo.md", answer)
    self.assertNotIn("INCOMPLETE", answer)
    self.assertEqual(self.written(), MEMO[:60])

  def test_nothing_but_empty_answers_ends_and_says_so(self):
    answer = self.play(Model(["ls"], lambda body, n: True), task=TASK.replace("Write", "Draft"))
    self.assertEqual(self.forms, ["whole", "text"], "as text the call came through")
    self.assertIn("B1 passes", answer)

    class Mute(Model):
      def __call__(self, body, n):
        return gateway(body)

    answer = self.play(Mute([], None))
    self.assertEqual(len(self.bodies), harness.BLANKS_MAX + 1)
    self.assertEqual(self.forms, ["whole", "text", "text, whole"])
    self.assertIn("INCOMPLETE", answer)

  def test_a_draft_does_not_end_a_run_whose_calls_get_lost(self):
    model = Model([], lambda body, n: n > 1)

    def script(path):
      model.commands = [f"printf 'a first draft of the memo' > {path}", f"printf '%s' '{MEMO[:60]}' > {path}"]
      return model

    self.assertEqual(self.play(script), DONE)
    self.assertEqual(self.written(), MEMO[:60])

  def test_without_files_the_last_words_stay_the_answer(self):
    words = "B1 passes at 0.82, checked by hand."

    def answers(body, n):
      return gateway(body) if n > 1 else rig.events(
          {"content": words}, {"tool_calls": [{"index": 0, **calls("echo check")["tool_calls"][0]}]}, finish="tool_calls",
          usage=USAGE)

    self.assertEqual(self.play(lambda path: answers, task="Say whether beam B1 passes."), words)
    self.assertEqual(len(self.bodies), 1 + harness.BLANKS_MAX + 1)

  def test_a_summary_that_shows_a_command_ends_the_run(self):
    summary = f"{DONE} To see it again run:\n\n```bash\necho recheck\n```"
    for task, asked in ((TASK, 3), ("Say whether beam B1 passes.", 6)):
      with self.subTest(task):
        def script(path):
          def answers(body, n):
            if body.get("tools"):
              return gateway(body)
            if "exit code 0" not in str(body["messages"]):
              return gateway(body, {"content": text_tools.block("bash", json.dumps({"command": f"echo B1 > {path}"}))})
            return gateway(body, {"content": f"{summary}\nIt takes {n} seconds; nothing else is needed for this memo."})
          return answers

        answer = self.play(script, task=task)
        self.assertTrue(answer.startswith(summary), "the whole answer, its block included")
        self.assertEqual(len(self.bodies), 4 + 1 + asked)
        self.assertIn("same block", str(self.bodies[-1]["messages"][-1]))

  def test_calls_without_ids_in_one_piece_stay_apart(self):
    def script(path):
      def answers(body, n):
        if body.get("stream"):
          return gateway(body)
        if n == 3:
          return gateway(body, calls(f"echo B1 > {path}", f"echo passes >> {path}", ids=False), finish="tool_calls")
        return gateway(body, {"content": DONE})
      return answers

    self.assertEqual(self.play(script), DONE)
    self.assertEqual(self.written(), "B1\npasses\n")

  def test_an_endpoint_that_is_busy_keeps_the_form(self):
    model = Model([], lambda body, n: body.get("stream"))

    def script(path):
      model.commands = self.steps(path)
      return lambda body, n: (503, "text/plain", [b"busy"]) if n == 3 else model(body, n)

    self.assertEqual(self.play(script, proxy=False), DONE)
    self.assertEqual(self.forms, ["whole"])

  def test_a_review_round_starts_counting_afresh(self):
    rounds = []

    async def review(agent):
      rounds.append(agent.blanks)
      agent.messages.append({"role": "user", "content": "[harness] made-up review"})
      return len(rounds) == 1

    def script(path):
      def answers(body, n):
        if n == 1:
          return gateway(body, {"content": "The memo so far"}, finish="length")
        if "made-up review" not in str(body["messages"]):
          return gateway(body)
        if str(body["messages"]).count("arrived empty") < 10:
          return gateway(body)
        return gateway(body, {"content": DONE})
      return answers

    with mock.patch.object(harness.Agent, "review", review):
      answer = self.play(script)
    self.assertEqual(rounds, [harness.BLANKS_MAX + 1, 0])
    self.assertIn(DONE, answer)

  def test_a_fix_round_that_falls_silent_keeps_the_summary_from_before_it(self):
    async def review(agent):
      agent.review_rounds, agent.review_answer = 1, DONE
      agent.messages.append({"role": "user", "content": "[harness] made-up review"})
      return True

    def script(path):
      def answers(body, n):
        if n == 1:
          return gateway(body, calls(f"echo B1 > {path}"), finish="tool_calls")
        if n == 3:
          return rig.events({"content": "I look at that finding."}, {"tool_calls": [
              {"index": 0, **calls("ls")["tool_calls"][0]}]}, finish="tool_calls", usage=USAGE)
        return gateway(body, {"content": DONE} if n == 2 else None)
      return answers

    with mock.patch.object(harness.Agent, "review", review):
      self.assertEqual(self.play(script), DONE)

  def test_waits_fit_in_the_time_left(self):
    silent = lambda body, n: gateway(body, usage=None)  # as if the endpoint wrote nothing
    self.play(lambda path: silent, proxy=False)
    self.assertEqual(self.pauses, [2, 4, 8, 16, 30, 30, 30, 30])
    with mock.patch.object(harness.Agent, "lines", lambda agent: (8.0, 9.0)):
      self.play(lambda path: silent, proxy=False)
    self.assertEqual(self.pauses, [2] + [3] * 7)

  def test_the_closing_summary_runs_no_block(self):
    r = Rig(lambda body, n: gateway(body, {"content": f"{DONE}\n```bash\nls\n```"}))
    self.addCleanup(r.close)

    async def turn(choice, form):
      agent = harness.Agent(rig.session(TASK)[0])
      agent.messages, agent.form = [{"role": "user", "content": "made-up"}], form
      reply = await agent.complete(tool_choice=choice, head="")
      return reply.text, len(reply.calls)

    self.assertEqual(r.drive(lambda: turn("none", 2)), (f"{DONE}\n```bash\nls\n```", 0))
    self.assertEqual(r.drive(lambda: turn("auto", 2)), (DONE, 1))
    self.assertEqual(r.drive(lambda: turn("auto", 0)), (f"{DONE}\n```bash\nls\n```", 0), "native calls: text stays text")

  def test_the_responses_api_keeps_its_form(self):
    s, _ = rig.session(TASK)
    r = Rig(lambda body, n: gateway(body))
    self.addCleanup(r.close)

    async def turns():
      agent = harness.Agent(s)
      agent.responses = True
      reply = harness.Reply()
      reply.finish, reply.usage = "stop", harness.types.SimpleNamespace(completion_tokens=9)
      notes = [await agent.blank(reply) for _ in range(harness.BLANKS_MAX + 1)]
      return agent.form, notes

    form, notes = r.drive(turns)
    self.assertEqual(form, 0)
    self.assertEqual(notes, [harness.BLANK_NOTE] * harness.BLANKS_MAX + [""])

  def test_thinking_up_to_the_output_limit_is_told_apart(self):
    def script(path):
      def answers(body, n):
        if n == 1:
          return gateway(body, finish="length")
        if n == 2:
          return gateway(body, calls(f"echo B1 > {path}"), finish="tool_calls")
        return gateway(body, {"content": DONE})
      return answers

    self.assertEqual(self.play(script), DONE)
    self.assertIn("Think less", self.bodies[1]["messages"][-1]["content"])
    self.assertEqual(self.forms, [])

  def test_an_answer_cut_inside_a_block_runs_nothing(self):
    def script(path):
      def answers(body, n):
        if body.get("tools"):
          return gateway(body)
        seen = "\n".join(str(m["content"]) for m in body["messages"])
        if "was cut off" not in seen:
          return gateway(body, {"content": f"```bash\ntouch {path}.wrong\ncat > {path} <<'EOF'\nBeam B1"}, finish="length")
        if "[output of bash]\nexit code 0" not in seen:
          return gateway(body, {"content": f"```bash\ncat > {path} <<'EOF'\n{MEMO}EOF\n```"})
        return gateway(body, {"content": DONE})
      return answers

    self.assertEqual(self.play(script), DONE)
    self.assertEqual(self.written(), MEMO)
    self.assertFalse(os.path.exists(self.path + ".wrong"))

  def test_an_endpoint_that_fails_on_answers_in_one_piece_is_not_asked_for_more(self):
    model = Model([], lambda body, n: True)

    def script(path):
      model.commands = self.steps(path)
      return lambda body, n: model(body, n) if body.get("stream") else (504, "text/plain", [b"upstream timed out"])

    self.assertEqual(self.play(script, proxy=False), DONE)
    self.assertEqual(self.written(), MEMO[:60])
    self.assertEqual([bool(b.get("stream")) for b in self.bodies], [True, True, False] + [True] * 4)

  def test_a_cancel_drops_an_answer_that_would_come_in_one_piece(self):
    s, _ = rig.session(TASK)
    r = Rig(lambda body, n: (200, "application/json", [30, b"{}"]))
    self.addCleanup(r.close)

    async def turn():
      agent = harness.Agent(s)
      agent.messages, agent.form = [{"role": "user", "content": "made-up"}], 1
      call = asyncio.ensure_future(agent.complete(head=""))
      while not r.mock.chats:
        await asyncio.sleep(0.02)
      s.cancelled.set()
      began = time.monotonic()
      with self.assertRaises(harness.taskbridge.Cancelled):
        await call
      return time.monotonic() - began

    self.assertLess(r.drive(turn), 2)
    self.assertTrue(r.mock.dropped.wait(5), "the request to Kaggle is dropped as well")
    self.assertEqual(len(r.mock.chats), 1)

  def test_the_private_ledger_counts_them_and_keeps_the_stated_price(self):
    model = Model([], lambda body, n: True)

    def script(path):
      model.commands = self.steps(path)
      return model

    self.play(script)
    rows = [r for r in self.rig.rows("close")]
    self.assertEqual([(r["stream"], r["empty"]) for r in rows],
                     [("native", True)] * 2 + [("none", True)] * 2 + [("native", False)] * 4)
    self.assertEqual({r["cost_nano"] for r in rows}, {23980})
    total = self.rig.summary()
    self.assertEqual(total["roles"]["solver"]["empty_answers"], 4)
    self.assertEqual((total["cost_usd"], total["cost_status"]), (None, "NOT EVALUATED"))
    self.assertNotIn("23980", json.dumps(total), "the summary goes to a public log")

  def test_a_price_that_cannot_be_read_is_unknown(self):
    good = USAGE["cost"]
    self.assertEqual(kaggle_proxy.stated_cost({"cost": {k: str(v) for k, v in good.items()}}), 23980)
    for cost in (None, 5, {}, {**good, "input_tokens_cost_nanodollars": None}, {**good, "input_tokens_cost_nanodollars": -1},
                 {**good, "input_tokens_cost_nanodollars": "NaN"}, {"input_tokens_cost_nanodollars": 1}):
      self.assertIsNone(kaggle_proxy.stated_cost({"cost": cost}), cost)
    self.assertIsNone(kaggle_proxy.stated_cost(None))


class TextToolsTest(unittest.TestCase):

  def take(self, text, **more):
    rest, calls = text_tools.take_calls(text, NAMES, **more)
    return rest, [(c["name"], json.loads(c["arguments"]), "error" in c) for c in calls]

  def test_blocks_become_calls(self):
    sh = lambda command, **more: ("bash", {"command": command, **more}, False)
    for text, rest, calls in (
        ("I look first.\n\n```bash\nls -la\n```\n", "I look first.", [sh("ls -la")]),
        ("```bash timeout=600\nmake\n```", "", [sh("make", timeout_sec=600)]),
        ("```sh\r\nls\r\npwd\r\n```\r\n", "", [sh("ls\npwd")]),
        ("- step\n  ```bash\n  ls\n  ```", "- step", [sh("ls")]),
        ("First\n```bash\nls\n```\nthen\n```bash\npwd\n```\nIt is done.", "First", [sh("ls"), sh("pwd")]),
        ("```bash\necho $((1<<n))\n```\nand\n```bash\nls\n```", "", [sh("echo $((1<<n))"), sh("ls")]),
        ("```bash\ngrep a <<< \"$x\"\n```", "", [sh('grep a <<< "$x"')]),
        ("```bash\nls -la", "", [sh("ls -la")]),
        ("```python\nprint(1)\n```", "", [sh("python3 - <<'FORGE_PYTHON'\nprint(1)\nFORGE_PYTHON")]),
        ("```bash\ngrep -c '<think>' log\n```", "", [sh("grep -c '<think>' log")]),
        ("<think>I run\n```bash\nrm x\n```\n</think>\n```bash\nls\n```", "", [sh("ls")]),
        ("```tool\n{\"name\": \"check_deliverables\", \"arguments\": {}}\n```", "", [("check_deliverables", {}, False)]),
        ("```json\n{\"name\": \"functions.read_file\", \"arguments\": \"{\\\"path\\\": \\\"a\\\"}\"}\n```", "",
         [("read_file", {"path": "a"}, False)]),
        ("{\"name\": \"bash\", \"arguments\": {\"command\": \"ls\"}}", "", [sh("ls")]),
    ):
      with self.subTest(text):
        self.assertEqual(self.take(text), (rest, calls))

  def test_a_fence_in_the_file_a_command_writes_stays_in_it(self):
    command = "cat > a.md <<'EOF'\n# Steps\n```python\nprint(1)\n```\nend\nEOF\nls"
    text = f"First\n```bash\n{command}\n```\nthen"
    self.assertEqual(self.take(text), ("First", [("bash", {"command": command}, False)]))
    self.assertEqual(text_tools.around(text), "First\nthen")
    for arguments in ({"command": command}, {"command": "printf '```\\n'\n```\nls"}, {"command": "make", "timeout_sec": 600}):
      block = text_tools.block("bash", json.dumps(arguments))
      self.assertEqual(self.take(block), ("", [("bash", arguments, False)]), "what is shown reads back the same")

  def test_a_heredoc_ends_only_at_its_own_word(self):
    for opener, end in (("<<\\EOF", "EOF"), ("<<'END-DOC'", "END-DOC"), ('<< "END OF FILE"', "END OF FILE"), ("<<-EOF", "\tEOF")):
      command = f"cat > README.md {opener}\n# Use\n```bash\nrm -rf output\n```\n{end}"
      with self.subTest(opener):
        self.assertEqual(self.take(f"```bash\n{command}\n```"), ("", [("bash", {"command": command}, False)]))
        # without its end line nothing runs: the next block may be text of the file
        _, taken = self.take(f"```bash\n{command[:-len(end)]}\nMore:\n```bash\nrm -rf input\n```")
        self.assertEqual([failed for _, _, failed in taken], [True, True], taken)

  def test_what_is_no_call_stays_text(self):
    for text in ("All done: the memo is in /a/b.md.", "Result:\n```json\n{\"max\": 3}\n```", "Use ```ls``` here.",
                 "```bash\n```", "{\"max\": 3}", "```\nplain\n```", "```text\nls\n```"):
      with self.subTest(text):
        self.assertEqual(self.take(text), (text, []))

  def test_a_block_that_cannot_be_run_tells_the_model(self):
    rest, done = self.take("```python\nprint(1)\n```\n```bash\nls\n```")
    self.assertEqual((rest, [(args, failed) for _, args, failed in done]), ("", [({}, True), ({"command": "ls"}, False)]))
    for text, more in (("```tool\n{\"name\": \"bash\", \n```", {}), ("```tool\n{\"name\": \"nope\"}\n```", {}),
                       ("```bash\ncat > a <<EOF\nabc", {"cut": True})):
      with self.subTest(text):
        rest, calls = text_tools.take_calls(text, NAMES, **more)
        self.assertEqual((rest, len(calls)), ("", 1))
        self.assertTrue(harness.parse_arguments(calls[0]).startswith("error: "))
        self.assertEqual(calls[0]["arguments"], "{}", "an endpoint accepts it in the history")
    many = "\n".join(f"```bash\necho {i}\n```" for i in range(7))
    _, calls = text_tools.take_calls(many, NAMES)
    self.assertEqual([bool(c.get("error")) for c in calls], [False] * 5 + [True] * 2)

  def test_the_tools_that_are_no_command_are_listed(self):
    text = text_tools.offer(harness.Agent.__init__.__globals__["TOOLS"] + harness.FORGE_TOOLS)
    self.assertIn("- ledger_update: ", text)
    self.assertIn("- check_deliverables: ", text)
    self.assertNotIn("- write_file: ", text)


if __name__ == "__main__":
  unittest.main()
