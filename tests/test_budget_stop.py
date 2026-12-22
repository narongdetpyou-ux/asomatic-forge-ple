# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""What the harness does when a model call is refused with HTTP 402, at each
place that calls the model. Made-up data, a scripted model, loopback only."""

import asyncio
import json
import os
import time
import unittest
from unittest import mock

import rig
from rig import Rig, USAGE, events

import harness  # pylint: disable=g-bad-import-order

MEMO = "Beam B1 passes: utilisation 0.82 under 1.2G+1.5Q, checked by hand.\n" * 3
TASK = "Write the beam memo and save it as /app/output/memo.md."


def tool(name, **args):
  """A turn of the scripted model that calls one tool."""
  return events({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {
      "name": name, "arguments": json.dumps(args)}}]}, finish="tool_calls", usage=USAGE)


def says(text):
  return events({"role": "assistant", "content": text}, usage=USAGE)


class BudgetStopTest(unittest.TestCase):

  def play(self, *steps, task=TASK):
    """Runs the harness with one answer per step and none after them."""
    s, work = rig.session(task)
    path = os.path.join(work, "output/memo.md")
    steps = [step(path) if callable(step) else step for step in steps]
    r = Rig(lambda body, n: steps[n - 1], max_requests=len(steps))
    self.addCleanup(r.close)
    rig.OUTSIDE.clear()
    rig.rescue_check.EVENTS.clear()
    began = time.monotonic()
    try:
      answer = r.drive(lambda: harness.Agent(s).run())
    finally:
      self.took = time.monotonic() - began
      self.chats, self.denied = r.mock.chats, r.summary()["denied"]
      self.assertEqual(rig.OUTSIDE, [])
    self.assertEqual(len(self.chats), len(steps), "every answer was used and nothing was sent after them")
    self.assertEqual(len(rig.rescue_check.events("budget_stop")), 1, "one refusal is enough")
    self.assertEqual(self.denied, {"task_budget_exhausted": 1}, "it does not ask again")
    return answer, path

  def content(self, path):
    with open(path, encoding="utf-8") as f:
      return f.read()

  def test_at_the_first_call_the_run_fails(self):
    with self.assertRaises(harness.BudgetStop):
      self.play()
    self.assertLess(self.took, 5)

  def test_in_mid_task_the_files_stay(self):
    answer, path = self.play(lambda p: tool("write_file", path=p, content=MEMO))
    self.assertEqual(self.content(path), MEMO)
    self.assertIn(path, answer)
    self.assertLess(self.took, 5)

  def test_with_no_file_yet_it_ends_and_says_so(self):
    answer, path = self.play(tool("bash", command="echo looked around"))
    self.assertFalse(os.path.exists(path) and MEMO in self.content(path))
    self.assertIn("memo.md", answer)
    self.assertLess(self.took, 10)

  def test_without_files_the_last_words_are_the_answer(self):
    answer, _ = self.play(events(
        {"content": "So far B1 passes at 0.82."},
        {"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {
            "name": "bash", "arguments": '{"command": "echo more"}'}}]},
        finish="tool_calls", usage=USAGE), task="Say whether beam B1 passes.")
    self.assertEqual(answer, "So far B1 passes at 0.82.")

  def test_at_the_reviewer_the_answer_stands(self):
    with mock.patch.object(harness, "REVIEW_MODE", "quick"):
      answer, path = self.play(lambda p: tool("write_file", path=p, content=MEMO),
                               lambda p: says(f"The memo is in {p}; B1 passes at 0.82."))
    self.assertIn("B1 passes at 0.82", answer)
    self.assertEqual(self.content(path), MEMO)
    review, = rig.rescue_check.events("review")
    self.assertIn("BudgetStop", review["result"], "the refused call was the reviewer's")
    self.assertNotIn("self-check", review["result"], "nothing more is asked of the model")

  def test_at_a_backup_writer_the_work_goes_on_until_its_next_call(self):
    drafts = harness.Agent.write_drafts

    async def during_a_command(agent, which):
      while not agent.busy:
        await asyncio.sleep(0.02)
      await drafts(agent, which)

    with (mock.patch.multiple(harness, WRITER_MIN_SEC=0, W1_AT=0),
          mock.patch.object(harness.Agent, "write_drafts", during_a_command)):
      answer, path = self.play(lambda p: tool("bash", command=f"sleep 2; printf '{MEMO[:60]}' > {p}"))
    self.assertEqual(self.content(path), MEMO[:60], "the command in flight finished")
    self.assertIn(path, answer)
    self.assertTrue([e for e in rig.rescue_check.events("writer") if "BudgetStop" in e["result"]])

  def test_at_the_notes_call_of_a_long_run(self):
    compact, refused = harness.Agent.compact, []

    async def noted(agent, force=False):
      try:
        return await compact(agent, force)
      except harness.BudgetStop:
        refused.append(len(agent.messages))
        raise

    with (mock.patch.object(harness, "COMPACT_AT_TOKENS", 60),  # below the 72 each answer reports
          mock.patch.object(harness.Agent, "compact", noted)):
      answer, path = self.play(lambda p: tool("write_file", path=p, content=MEMO),
                               *[tool("bash", command=f"echo step {i}") for i in range(6)])
    self.assertEqual(refused, [16], "the refused call was the one for notes")
    self.assertEqual(self.content(path), MEMO)
    self.assertIn(path, answer)

  def test_other_errors_are_retried_as_before(self):
    s, _ = rig.session(TASK)
    r = Rig(lambda b, n: (503, "text/plain", [b"busy"]) if n == 1 else says("done"))
    self.addCleanup(r.close)
    r.url = f"http://127.0.0.1:{r.mock.server_address[1]}/v1"  # without the proxy, which stops at a 503

    async def turn():
      agent = harness.Agent(s)
      agent.messages = [{"role": "user", "content": "made-up"}]
      return (await agent.complete(head="")).text, agent.budget_stop

    self.assertEqual(r.drive(turn), ("done", ""))
    self.assertEqual(len(r.mock.chats), 2)


if __name__ == "__main__":
  unittest.main()
