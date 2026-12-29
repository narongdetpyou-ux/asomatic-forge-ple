# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""When old tool results leave the conversation. Each cut changes the beginning of
the prompt, so a provider's cache of it is lost and the next call pays the full
price: in a run of 19 Dec 2026, 11 of 94 calls did that for one result each."""

import asyncio
import copy
import json
import os
import unittest
from unittest import mock

import rig
from test_blank_answers import gateway

import harness  # pylint: disable=g-bad-import-order

CUT = "[... removed to save context"


def written(agent):
  """A first version of a file is there: from then on old results may leave."""
  agent.ledger.add_deliverable("/app/output/memo.md")
  agent.ledger.deliverables["/app/output/memo.md"].model_t = 1.0
  return agent


def talk(agent, results):
  """The conversation after these tool results, none of which is unread."""
  agent.messages = [{"role": "system", "content": "made-up rules"}, {"role": "user", "content": "made-up task"}]
  for n, text in enumerate(results):
    step(agent, n, text)
  agent.messages.append({"role": "assistant", "content": "next"})
  agent.prompt_tokens = agent.estimate_prompt_tokens()


def step(agent, n, text, own=""):
  agent.messages += [
      {"role": "assistant", "content": own, "tool_calls": [
          {"id": f"c{n}", "type": "function", "function": {"name": "bash", "arguments": '{"command": "cat a"}'}}]},
      {"role": "tool", "tool_call_id": f"c{n}", "content": text}]


class PolicyTest(unittest.TestCase):

  def setUp(self):
    self.agent = written(harness.Agent(rig.session("made-up task")[0]))
    self.asked = []  # the calls for notes: how many messages each one got
    rig.rescue_check.EVENTS.clear()

    async def notes(agent, messages, tool_choice, reserve, head=None, apart=False):
      del tool_choice, head, apart
      self.asked.append(len(messages))
      self.seconds = agent.session.time_left() - reserve
      reply = harness.Reply()
      reply.text, reply.finish = "made-up notes", "stop"
      return reply

    for patch in (mock.patch.object(harness.Agent, "stream", notes), mock.patch.object(harness, "COMPACT_AT_TOKENS", 60_000)):
      patch.start()
      self.addCleanup(patch.stop)

  def compact(self, policy="compact", force=False):
    with mock.patch.object(harness, "INPUT_POLICY", policy):
      return asyncio.run(self.agent.compact(force))

  def cut(self):
    return [n for n, m in enumerate(m for m in self.agent.messages if m["role"] == "tool") if CUT in m["content"]]

  def plans(self):
    return [e["plan"] for e in rig.rescue_check.events("input")]

  def test_nothing_changes_for_the_sake_of_one_result(self):
    talk(self.agent, ["x" * 20_000] * 13)
    self.assertGreater(self.agent.prompt_tokens, harness.COMPACT_AT_TOKENS)
    before = copy.deepcopy(self.agent.messages)
    self.assertFalse(self.compact())
    self.assertEqual(self.agent.messages, before, "the beginning stays as the provider has it")
    self.assertEqual((self.plans(), self.asked), (["wait"], []))
    self.assertTrue(self.compact("baseline"), "as it was before")
    self.assertEqual(self.cut(), [0])

  def test_what_is_old_goes_at_once_when_it_is_a_third(self):
    talk(self.agent, ["x" * 8_000] * 40)
    step(self.agent, 40, "y" * 9_000)  # not read yet
    whole = self.agent.estimate_prompt_tokens()
    self.assertTrue(self.compact())
    self.assertEqual(self.cut(), list(range(29)), "all but the last twelve")
    self.assertLess(self.agent.prompt_tokens, whole / 2)
    self.assertEqual(self.agent.messages[-1]["content"], "y" * 9_000)
    after = copy.deepcopy(self.agent.messages)
    self.agent.prompt_tokens = harness.COMPACT_AT_TOKENS + 1  # the provider counts more than the estimate
    self.assertFalse(self.compact())
    self.assertEqual(self.agent.messages, after, "a second cut finds nothing")
    self.assertEqual((self.plans(), self.asked), (["cut", "wait"], []))

  def test_until_a_first_version_is_there_nothing_leaves_before_the_notes(self):
    self.agent.ledger.deliverables["/app/output/memo.md"].model_t = None
    talk(self.agent, ["x" * 8_000] * 40)
    whole = copy.deepcopy(self.agent.messages)
    self.assertFalse(self.compact())
    self.assertEqual((self.agent.messages, self.plans(), self.asked), (whole, ["wait"], []))
    self.agent.prompt_tokens = 90_001
    self.assertTrue(self.compact())
    self.assertEqual((self.plans(), len(self.cut())), (["wait", "cut"], 28), "then the window is what counts")

  def test_the_documents_of_the_opening_stay_in_front_of_the_notes(self):
    for full in (False, True):
      with self.subTest(full=full):
        talk(self.agent, ["x" * 20_000] * 14)
        self.agent.opened = {"role": "user", "content": f"[harness] The text of the project's documents, also in {harness.TEXT_DIR}: made up"}
        self.agent.messages.insert(2, self.agent.opened)
        self.agent.prompt_tokens, before = 90_001, self.agent.messages[:3]
        self.agent.context_window = 1_000 if full else None
        self.assertTrue(self.compact(force=full))
        now = self.agent.messages
        self.assertEqual(now[:3] == before, not full, "they leave only when the window is full")
        self.assertIn("made-up notes", now[2 if full else 3]["content"])
        self.assertIn(f"can be read in {harness.TEXT_DIR}", now[2 if full else 3]["content"])

  def test_an_unread_result_is_never_cut(self):
    talk(self.agent, ["x" * 900] * 3)
    for n in range(3, 20):
      step(self.agent, n, "")
    self.agent.messages[-34:] = [
        {"role": "assistant", "content": "", "tool_calls": []},
        *[{"role": "tool", "tool_call_id": f"u{n}", "content": "u" * 9_000} for n in range(17)]]
    self.assertFalse(self.compact(), "the old ones are too short to pay")
    self.assertEqual(self.cut(), [])
    self.compact("baseline")
    self.assertEqual(self.cut(), [0, 1, 2])

  def test_notes_take_over_when_a_cut_would_not_pay(self):
    talk(self.agent, ["x" * 20_000] * 14)
    self.agent.prompt_tokens = int(1.5 * harness.COMPACT_AT_TOKENS)
    self.assertFalse(self.compact())
    self.agent.prompt_tokens += 1
    size = len(self.agent.messages)
    self.assertTrue(self.compact())
    self.assertEqual((self.plans(), len(self.asked)), (["wait", "notes"], 1))
    self.assertIn("made-up notes", self.agent.messages[2]["content"])
    self.assertLess(len(self.agent.messages), size / 2)
    self.assertEqual(self.cut(), [], "the kept turns are whole")
    self.assertAlmostEqual(self.seconds, harness.NOTES_SEC, delta=2, msg="a call that hangs does not take the rest of the time")

  def test_a_small_window_brings_the_notes_forward(self):
    self.assertEqual(self.agent.notes_at(), 90_000)
    for window in (1_000_000, 131_072, 100_000, 64_000, 16_000):
      with self.subTest(window=window):
        self.agent.context_window = window
        room = min(self.agent.output_ceiling, window // 2)
        at, notes = self.agent.compact_at(), self.agent.notes_at()
        self.assertGreaterEqual(notes, at)
        self.assertLessEqual(notes, 1.5 * at)
        self.assertLessEqual(notes, max(at, window - room - harness.CONTEXT_MARGIN), "an answer still fits")

  def test_a_full_window_is_met_as_before(self):
    said = {}
    for policy in ("baseline", "observe", "compact"):
      talk(self.agent, ["x" * 5_000] * 30)
      self.agent.context_window = 32_000
      self.agent.prompt_tokens = 40_000
      self.assertTrue(self.compact(policy, force=True))
      said[policy] = self.agent.messages
    self.assertEqual(said["compact"], said["baseline"])
    self.assertEqual(said["observe"], said["baseline"])
    self.assertEqual(self.plans(), [], "nothing to weigh there")

  def test_observe_does_as_before_and_says_what_compact_would_do(self):
    ends = {}
    for policy in ("baseline", "observe"):
      talk(self.agent, ["x" * 20_000] * 13)
      self.compact(policy)
      ends[policy] = self.agent.messages
    self.assertEqual(ends["observe"], ends["baseline"])
    self.assertEqual(self.plans(), ["wait"])
    event, = rig.rescue_check.events("input")
    self.assertEqual((event["results"], event["gain"]), (1, (20_000 - 400) // 4))

  def test_a_long_run_changes_its_beginning_only_a_few_times(self):
    changes, sent = {}, {}
    for policy in ("baseline", "compact"):
      talk(self.agent, [])
      changes[policy] = sent[policy] = 0
      for n in range(150):  # more of its own text than results, as when it writes files
        step(self.agent, n, "x" * 2_500, own="o" * 5_000)
        self.agent.prompt_tokens = self.agent.estimate_prompt_tokens()
        sent[policy] = max(sent[policy], self.agent.prompt_tokens)
        before = copy.deepcopy(self.agent.messages)
        if self.agent.prompt_tokens > self.agent.compact_at():
          self.compact(policy)
        changes[policy] += self.agent.messages[:len(before)] != before
    self.assertGreater(changes["baseline"], 50, changes)
    self.assertLess(changes["compact"], 6, changes)
    self.assertLess(sent["compact"], 1.6 * harness.COMPACT_AT_TOKENS, "and the prompt stays bounded")


class NotesTest(unittest.TestCase):
  """The call for notes, over loopback. In the runs of 18 and 19 Dec 2026 the model
  answered 14 of 17 of them with nothing, one after the other at up to 100,000 tokens."""

  def run_with(self, answers, steps):
    """Asks for notes at each prompt size of `steps`; the model gives `answers` in turn."""
    self.bodies = []
    rig.rescue_check.EVENTS.clear()

    def script(body, n):
      self.bodies.append(body)
      answer = answers[n - 1] if n <= len(answers) else None
      if isinstance(answer, tuple):  # a tool's name and arguments, and what the model says beside the call
        call = {"id": "c0", "type": "function", "function": {"name": answer[0], "arguments": answer[1]}}
        return gateway(body, {"tool_calls": [call], "content": answer[2]}, finish="tool_calls")
      return (200, "text/event-stream", [answer]) if isinstance(answer, bytes) else gateway(body, {"content": answer})

    async def run():
      agent = written(harness.Agent(rig.session("made-up task")[0]))
      talk(agent, ["x" * 20_000] * 14)
      done = []
      for size in steps:
        if done and done[-1]:
          talk(agent, ["y" * 20_000] * 14)
        agent.prompt_tokens = size
        done.append(await agent.compact())
      return agent, done

    r = rig.Rig(script)
    self.addCleanup(r.close)
    with mock.patch.object(harness, "COMPACT_AT_TOKENS", 60_000):
      return r.drive(run)

  def forms(self):
    return ["with tools" if "tools" in body else "apart" for body in self.bodies]

  def test_after_an_empty_answer_the_turns_go_as_text(self):
    agent, done = self.run_with([None, "Beam B1 holds.", "Beam B2 holds."], [90_001, 90_001])
    self.assertEqual((done, self.forms()), ([True, True], ["with tools", "apart", "apart"]), "and it stays at that")
    first, second, _ = self.bodies
    self.assertEqual(first["tool_choice"], "auto", "as in every other call, or Gemini finds nothing of the prompt in its cache")
    self.assertTrue(first["messages"][-1]["content"].startswith(harness.SUMMARY_PROMPT))
    self.assertNotIn("tool_choice", second)
    message, = second["messages"]
    self.assertEqual(message["role"], "user")
    for part in ("[user]\nmade-up task", "[call of bash]\ncat a", "[output]\nxxx", harness.SUMMARY_PROMPT):
      self.assertIn(part, message["content"])
    self.assertNotIn("made-up rules", message["content"])
    self.assertEqual(second["reasoning_effort"], "low")
    room = lambda body: body.get("max_completion_tokens") or body.get("max_tokens")
    self.assertEqual((room(first) > harness.NOTES_TOKENS, room(second)), (True, harness.NOTES_TOKENS))
    self.assertIn("Beam B2 holds.", agent.messages[2]["content"])
    self.assertEqual([(e["apart"], e["prompt_tokens"], e["finish"]) for e in rig.rescue_check.events("call") if e.get("notes")],
                     [(False, 72, "stop"), (True, 72, "stop"), (True, 72, "stop")], "what they cost is on record")

  def test_a_call_of_a_tool_is_no_note_and_is_not_run(self):
    for said in (None, "Let me look at the files first."):
      with self.subTest(said):
        agent, done = self.run_with([("bash", '{"command": "touch ran"}', said), "Beam B1 holds."], [90_001])
        self.assertEqual((done, self.forms()), ([True], ["with tools", "apart"]))
        self.assertIn("Beam B1 holds.", agent.messages[2]["content"])
        self.assertNotIn("touch ran", json.dumps(agent.messages))
        self.assertNotIn("Let me look", json.dumps(agent.messages))
        self.assertFalse(os.path.exists(os.path.join(agent.session.workdir, "ran")))
        self.assertEqual([e["calls"] for e in rig.rescue_check.events("call") if e.get("notes")], [1, 0])

  def test_whole_notes_count_with_a_call_behind_them(self):
    notes = "Beam B1 holds with 42 kPa. " * 40
    agent, done = self.run_with([("bash", '{"command": "touch ran"}', notes)], [90_001])
    self.assertEqual((done, self.forms()), ([True], ["with tools"]))
    self.assertIn(notes.strip(), agent.messages[2]["content"])
    self.assertFalse(os.path.exists(os.path.join(agent.session.workdir, "ran")))

  def test_without_notes_the_turns_stay_and_the_next_call_waits(self):
    agent, done = self.run_with([], [90_001, 90_001, 112_501, 112_502])
    self.assertEqual((done, len(agent.messages)), ([False] * 4, 31))
    self.assertEqual([e["plan"] for e in rig.rescue_check.events("input")], ["notes", "wait", "wait", "notes"])
    self.assertEqual(self.forms(), ["with tools", "apart", "apart"], "one call for each time the prompt has grown by a quarter")

  def test_a_request_that_the_provider_calls_wrong_costs_only_the_notes(self):
    wrong = b'data: {"error": {"message": "invalid argument", "type": "invalid_request_error", "code": 400}}\n\n'
    agent, done = self.run_with([wrong], [90_001])
    self.assertEqual((done, len(agent.messages), self.forms()), ([False], 31, ["with tools"]))

  def test_the_log_fits_and_clips_its_long_parts_alike(self):
    agent = harness.Agent(rig.session("made-up task")[0])
    talk(agent, ["short result"] + [f"<{n}>" + "x" * 30_000 + f"</{n}>" for n in range(60)])
    text = harness.work_log(agent.messages)
    self.assertLessEqual(len(text), harness.NOTES_CHARS)
    self.assertGreater(len(text), harness.NOTES_CHARS / 3)
    self.assertIn("[output]\nshort result\n", text)
    for n in range(60):
      self.assertIn(f"<{n}>", text)
      self.assertIn(f"</{n}>", text)
    talk(agent, ["x" * 30_000] * 400)
    self.assertLessEqual(len(harness.work_log(agent.messages)), harness.NOTES_CHARS)


if __name__ == "__main__":
  unittest.main()
