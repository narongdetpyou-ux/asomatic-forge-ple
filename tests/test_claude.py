# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Claude Opus 5.5 ties each thinking block to all that came before it, and may refuse
a conversation in which that has changed. Here a scripted endpoint makes the check as
the documentation describes it (platform.claude.com, "Prefix checks on thinking
blocks"), and answers in the shape of LiteLLM's Chat Completions route. Made-up data,
loopback only."""

import base64
import hashlib
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

import rig
from test_blank_answers import calls
from test_evidence_run import DONE, MEMO, TABLE, RunTest, save

import harness  # pylint: disable=g-bad-import-order
import pictures  # pylint: disable=g-bad-import-order

BOTH = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]
LONG = ["head -c 3000 /dev/zero | tr '\\0' x"]
SHORT = ["ls inputs"]
OTHER = ("messages.3.content.0: Invalid `signature` in `thinking` block. The block is bound to a different conversation."
         " Remove the block, or set `thinking.block_binding.prefix_mismatch_behavior` to \"drop_block\".")
BUDGET = ("\"thinking.type.enabled\" is not supported for this model. Use \"thinking.type.adaptive\" and"
          " \"output_config.effort\" to control thinking behavior.")


def look(name):
  return {"tool_calls": [{"type": "function", "function": {"name": "view_image", "arguments": json.dumps({"path": f"inputs/{name}"})}}]}


def reached(message):
  """A message as it reaches Claude, without marks and thinking. The gateway makes one
  text of a user's string and of a list with one text in it, but not of a tool's."""
  content = message.get("content")
  if isinstance(content, list):
    content = [{k: v for k, v in part.items() if k != "cache_control"} for part in content]
  elif message["role"] != "tool":
    content = [{"type": "text", "text": content}] if content else []
  return [message["role"], content, message.get("tool_calls"), message.get("tool_call_id")]


class Claude:
  """Plays its turns: an answer's text, a list of commands, a message, or an error to
  refuse the call with, as an exception. It thinks before each answer."""

  def __init__(self, enforce=True, late=False):
    self.enforce, self.late = enforce, late
    self.made = {}  # what each block was made behind
    self.refused, self.kept = [], []  # why calls were refused; the blocks in each other call

  def digest(self, body, messages):
    return hashlib.sha256(json.dumps([body.get("tools"), [reached(m) for m in messages]], sort_keys=True).encode()).hexdigest()

  def check(self, body):
    """Returns the last block's signature. Raises ValueError when a call is not in order."""
    last, count, marks = "", 0, 0
    for n, m in enumerate(body["messages"]):
      content = m.get("content")
      if m["role"] != "tool" and not m.get("tool_calls") and not content:
        raise ValueError(f"messages.{n}: all messages must have non-empty content")
      texts = [part.get("text", "x") for part in content] if isinstance(content, list) else [content] if content and m["role"] != "tool" else []
      if not all(text.strip() for text in texts):
        raise ValueError("messages: text content blocks must contain non-whitespace text")
      marks += sum("cache_control" in part for part in content) if isinstance(content, list) else 0
      for block in m.get("thinking_blocks") or []:
        if self.made.get(block["signature"]) != (self.digest(body, body["messages"][:n]), last):
          raise ValueError(OTHER)
        last, count = block["signature"], count + 1
    if marks > 4:
      raise ValueError(f"A maximum of 4 blocks with cache_control may be provided. Found {marks}.")
    self.kept.append(count)
    return last

  def turn(self, answer):
    def play(body):
      try:
        last = self.check(body)
        if isinstance(answer, Exception):
          raise answer
      except ValueError as exc:
        self.refused.append(str(exc))
        if self.enforce or isinstance(answer, Exception):
          said = {"error": {"message": f"litellm.BadRequestError: Vertex_aiException - {exc}", "type": "invalid_request_error", "code": "400"}}
          return 400, "application/json", [json.dumps(said).encode()]
        last = ""
      message = {"content": answer} if isinstance(answer, str) else calls(*answer) if isinstance(answer, list) else answer
      seal = f"seal-{len(self.made)}"
      self.made[seal] = (self.digest(body, body["messages"]), last)
      deltas = [{"thinking_blocks": [{"type": "thinking", "thinking": ""}]},
                {"thinking_blocks": [{"type": "thinking", "thinking": "", "signature": seal}]},
                {"content": message.get("content") or "\n\n"}]
      for i, call in enumerate(message.get("tool_calls") or []):
        deltas.append({"tool_calls": [{"index": i, **call, "id": f"toolu_{len(self.made)}_{i}"}]})
        if self.late:
          self.made[f"late-{seal}"] = ("behind the call", seal)
          deltas.append({"thinking_blocks": [{"type": "thinking", "thinking": "", "signature": f"late-{seal}"}]})
      if not body.get("stream"):  # all blocks in one list, whatever came between them
        run = [b for d in deltas for b in d.get("thinking_blocks") or [] if b.get("signature")]
        called = [{k: v for k, v in c.items() if k != "index"} for d in deltas for c in d.get("tool_calls") or []]
        return rig.whole(message.get("content"), rig.USAGE, thinking_blocks=run, **({"tool_calls": called} if called else {}))
      return rig.events(*[{**d, "provider_specific_fields": d} if "thinking_blocks" in d else d for d in deltas],
                        finish=message.get("finish") or ("tool_calls" if message.get("tool_calls") else "stop"),
                        usage={**rig.USAGE, "prompt_tokens": 5000})
    return play


class SettingsTest(unittest.TestCase):
  """What follows from the model, as a new process finds it."""

  def settings(self, model):
    code = ("import json, harness as h; print(json.dumps([h.TIME_CAP_SEC, h.EFFORT, h.READER_EFFORT, h.MAX_OUTPUT_TOKENS, h.READER_TOKENS, h.NOTES_SEC,"
            " h.client.timeout, sum(h.RETRY_WAITS), h.REVIEW_FIX_REQUESTS, h.CACHE_MARK, h.pictures.LONG, h.PICTURE_BYTES >> 20, h.PICTURE_TOKENS]))")
    own = ("TIME_CAP_SEC", "REASONING_EFFORT", "READER_EFFORT", "MAX_OUTPUT_TOKENS", "COMPACT_AT_TOKENS")
    out = subprocess.run([sys.executable, "-B", "-c", code], cwd=os.path.dirname(harness.__file__), capture_output=True, text=True, check=True,
                         env={**{k: v for k, v in os.environ.items() if k not in own}, "MODEL_NAME": model})
    return json.loads(out.stdout.splitlines()[-1])

  def test_the_second_stage_and_the_dev_runs(self):
    self.assertEqual(self.settings("claude-opus-5-5"), [18000, "high", "high", 64000, 64000, 600, 1750, 2630, 120, True, 2576, 18, 4000])
    for model in ("gemini-4-neon", "google-cloud/gemini-4-neon", "gemini-helium"):  # pictures and cache as on the Gemini of the dev runs
      self.assertEqual(self.settings(model), [18000, "xhigh", "xhigh", 64000, 64000, 600, 1750, 2630, 120, False, 1920, 12, 1500], model)
    for model in ("gemini-3.8-flash", "gemini-3.1-flash-lite", ""):
      self.assertEqual(self.settings(model), [1200, "medium", "medium", 32000, 24000, 120, 900, 230, 40, False, 1920, 12, 1500], model)


class ClaudeTest(RunTest):

  def drive(self, *turns, claude=None, **more):
    self.claude = c = claude or Claude()
    return self.play(*[c.turn(t) for t in turns], aside=c.turn("made-up notes " * 80), direct=True,
                     **{"mode": "observe", "CACHE_MARK": True, "EFFORT": "medium", **more})

  def dropped(self):
    return [(e["blocks"], e["kept"]) for e in rig.rescue_check.events("thinking_dropped")]

  def test_all_thinking_stays_while_nothing_changes(self):
    answer = self.drive(LONG, ["cat inputs/survey_log.txt", "ls"], BOTH, DONE)
    self.assertEqual((answer, self.claude.refused, self.claude.kept, self.dropped()), (DONE, [], [0, 1, 2, 3], []))

  def test_a_cut_of_old_results(self):
    answer = self.drive(*[LONG] * 12, BOTH, DONE, COMPACT_AT_TOKENS=60, NOTES_AT=1e6, KEEP_RECENT_RESULTS=4)
    self.assertIn("removed to save context", self.said(self.model.bodies[-1]))
    self.assertEqual((answer, self.claude.refused), (DONE, []))
    self.assertTrue(self.dropped())
    self.assertTrue(all(kept >= 1 for _, kept in self.dropped()), "the first result was cut: the thinking before it stays")
    self.assertEqual(self.claude.kept[-1], len(self.claude.made) - 1 - sum(n for n, _ in self.dropped()))

  def test_notes_in_the_place_of_old_turns(self):
    answer = self.drive(*[SHORT] * 14, BOTH, DONE, COMPACT_AT_TOKENS=60, NOTES_AT=1)
    self.assertIn("Your notes on the work so far", self.said(self.model.bodies[-1]))
    self.assertEqual((answer, self.claude.refused, bool(self.dropped())), (DONE, [], True))

  def test_pictures_that_leave_the_conversation(self):
    async def view(data, about, page=1, region=None):  # pylint: disable=unused-argument
      return pictures.Picture(base64.b64encode(data).decode(), "image/png", (400, 200), about)
    files = {f"p{i}.png": b"made up %d" % i for i in range(5)}
    with mock.patch.object(pictures, "view", view), mock.patch.dict(pictures._proved, {"png": "ok", "pdf": "ok"}):  # pylint: disable=protected-access
      answer = self.drive(*map(look, files), BOTH, DONE, VIEW_IMAGES=True, PICTURES_KEPT=3, more=files)
      self.assertEqual((answer, self.claude.refused, len(rig.rescue_check.events("pictures_put_away"))), (DONE, [], 3))
      self.assertEqual((self.dropped(), self.claude.kept), ([(3, 1)], [0, 1, 2, 3, 1, 2, 3]))
      # no picture was ever taken: the tool goes as well, and all thinking with it
      answer = self.drive(look("p0.png"), ValueError("this model does not take images"), BOTH, DONE, VIEW_IMAGES=True, more=files)
    self.assertEqual((answer, self.claude.refused, self.claude.kept), (DONE, ["this model does not take images"], [0, 1, 0, 1]))
    self.assertNotIn("view_image", str(self.model.bodies[-1]["tools"]))

  def test_documents_that_do_not_fit(self):
    full = ValueError("prompt is too long: 210000 tokens > 200000 maximum")
    answer = self.drive(SHORT, full, BOTH, DONE, OPENING_PACK=harness.READ_PACK)
    self.assertNotIn("The text of the project's", self.said(self.model.bodies[-1]))
    self.assertEqual((answer, len(self.claude.refused), self.claude.kept), (DONE, 1, [0, 1, 0, 1]))

  def test_thinking_behind_a_call_does_not_go_back(self):
    answer = self.drive(SHORT, LONG, BOTH, DONE, claude=Claude(late=True))
    self.assertEqual((answer, self.claude.refused, self.claude.kept), (DONE, [], [0, 1, 2, 3]))

  def test_an_answer_in_one_piece(self):
    whole = [n for n, form in enumerate(harness.FORMS) if form[1] and not form[2]][0]
    for late, kept in ((False, [0, 1, 2, 3]), (True, [0, 0, 0, 0])):
      with self.subTest(late):  # then nothing tells what came behind the call
        answer = self.drive(SHORT, LONG, BOTH, DONE, claude=Claude(late=late), FORM_FIRST=whole)
        self.assertEqual((answer, self.claude.refused, self.claude.kept), (DONE, [], kept))

  def test_a_block_refused_all_the_same(self):
    answer = self.drive(SHORT, SHORT, ValueError(OTHER), SHORT, SHORT, ValueError(OTHER), SHORT, BOTH, DONE)
    self.assertEqual((answer, len(self.claude.refused)), (DONE, 2))
    self.assertEqual(self.claude.kept, [0, 1, 2, 0, 1, 2, 0, 0, 0], "all of it leaves, and after the second time none comes back")

  def test_an_answer_that_was_stopped(self):
    stopped = {"content": "The wall is", "finish": "content_filter"}
    self.assertEqual(self.drive(SHORT, stopped, BOTH, DONE), DONE)
    self.assertNotIn("The wall is", [m.get("content") for m in self.model.bodies[-1]["messages"]])
    self.assertEqual((self.claude.refused, len(rig.rescue_check.events("blank"))), ([], 1))

  def test_an_effort_in_words_that_claude_knows(self):
    answer = self.drive(ValueError(BUDGET), SHORT, BOTH, DONE)
    first, *others = self.model.bodies
    self.assertEqual((answer, first["reasoning_effort"]), (DONE, "medium"))
    for body in others:
      self.assertEqual((body.get("reasoning_effort"), body["thinking"], body["output_config"]), (None, {"type": "adaptive"}, {"effort": "medium"}))
    self.assertEqual(self.drive(ValueError(BUDGET), ValueError("output_config: Extra inputs are not permitted"), SHORT, BOTH, DONE), DONE)
    self.assertFalse({"reasoning_effort", "thinking", "output_config"} & set(self.model.bodies[-1]))

  def test_what_goes_out(self):
    self.drive(["true"] * 12, LONG, SHORT, BOTH, DONE)
    for one, two in zip(self.model.bodies, self.model.bodies[1:]):
      a, b = one["messages"], two["messages"]
      self.assertEqual([reached(m) for m in a], [reached(m) for m in b[:len(a)]], "nothing that was sent changes, not in form either")
      marks = [n for n, m in enumerate(b) if isinstance(m.get("content"), list) and any("cache_control" in part for part in m["content"])]
      self.assertEqual(marks, [0, len(a) - 1, len(b) - 1], "the prompt, where the last call ended, and the end")

  def test_other_models_get_what_they_got(self):
    self.drive(LONG, BOTH, DONE, claude=Claude(enforce=False), CACHE_MARK=False)
    last = self.model.bodies[-1]["messages"]
    self.assertEqual([len(m.get("thinking_blocks") or []) for m in last if m["role"] == "assistant"], [1, 1])
    self.assertFalse(any(isinstance(m.get("content"), list) for m in last))

  def test_a_thinking_level_that_gemini_refuses(self):
    said = ValueError("Invalid value at 'generation_config.thinking_config.thinking_level' (ThinkingLevel), \"XHIGH\"")
    for refused, sent in ((1, ["xhigh", "high", "high", "high"]), (2, ["xhigh", "high", None, None, None])):
      with self.subTest(refused=refused):
        self.assertEqual(self.drive(*[said] * refused, SHORT, BOTH, DONE, claude=Claude(enforce=False), CACHE_MARK=False, EFFORT="xhigh"), DONE)
        self.assertEqual([body.get("reasoning_effort") for body in self.model.bodies], sent)
        agent = harness.Agent(rig.session("made-up task")[0])
        agent.effort = {"reasoning_effort": "xhigh"}
        self.assertEqual([agent.asking("xhigh"), agent.asking("low")], [{"reasoning_effort": "xhigh"}, {"reasoning_effort": "low"}])
        self.assertEqual([agent.drop_effort(str(said)) for _ in range(refused)], [True] * refused)
        self.assertEqual([agent.asking(level).get("reasoning_effort") for level in ("xhigh", "low")], [sent[-1], sent[-1] and "low"], "also for a call beside the work")


if __name__ == "__main__":
  unittest.main()
