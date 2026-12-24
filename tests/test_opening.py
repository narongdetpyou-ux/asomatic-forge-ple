# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""The project's documents at the start of the conversation. Opened one by one, each
took a model call of its own: 62 of 109 calls of one dev run of 22 Dec 2026. Made-up
files, a scripted model, loopback only."""

import json
import unittest
from unittest import mock

import rig
from test_blank_answers import gateway
from test_evidence_run import DONE, MEMO, SOIL, SURVEY, TABLE, RunTest, save

import evidence  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order
import harness  # pylint: disable=g-bad-import-order

WORK = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]


class OpeningTest(RunTest):

  def play(self, *turns, **more):
    return super().play(*turns, **{"OPENING_PACK": harness.READ_PACK, **more})

  def opening(self, body=0):
    """The message with the documents in one request, or None."""
    found = [m["content"] for m in self.model.bodies[body]["messages"] if m["role"] == "user" and m["content"].startswith("[harness] The text of the project's")]
    self.assertLess(len(found), 2)
    return found[0] if found else None

  def test_the_first_call_has_them_all(self):
    self.assertEqual(self.play(WORK, DONE), DONE)
    system, task, documents = self.model.bodies[0]["messages"]
    self.assertEqual((system["role"], task["role"], documents["role"]), ("system", "user", "user"))
    self.assertTrue(task["content"].startswith("Check the drift of the wall."))
    for name, text in (("soil_report.txt", SOIL), ("survey_log.txt", SURVEY)):
      self.assertIn(f"=== inputs/{name} ===\n{text}", documents["content"])
    self.assertNotIn(harness.TEXT_DIR, documents["content"], "plain text has no copy there")
    self.assertEqual((len(self.model.bodies), rig.rescue_check.events("reading")), (2, []), "nothing is left to read")
    self.assertEqual(self.looks()["answer"]["sources"], {"opened": 2})

  def test_long_blank_and_pictured_files(self):
    lines = [f"Clause {i}: the allowable drift of wall type {i} is {i * 0.013:.3f} in." for i in range(1, 400)]
    scan = b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n" \
           b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 100]>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF"
    more = {"criteria.docx": forge.docx_from_text("\n\n".join(lines)), "record.pdf": scan, "plan.png": b"\x89PNG made up"}
    self.play(WORK, DONE, more=more, VIEW_IMAGES=True)
    said = self.opening()
    self.assertIn("=== inputs/criteria.docx (the first 8000 of ", said)
    self.assertIn(f"all of it: cat {harness.TEXT_DIR}/inputs/criteria.docx.txt) ===\n", said)
    self.assertIn(f"those that are not plain text can be read as text in {harness.TEXT_DIR} with cat or grep -n.", said)
    self.assertIn(lines[0], said)
    self.assertNotIn(lines[-1], said)
    self.assertTrue(said.endswith("=== no text in them: look at them with view_image ===\ninputs/record.pdf"), said[-200:])
    self.assertNotIn("plan.png", said, "the first message names the pictures")

  def test_no_more_than_there_is_room_for(self):
    more = {f"part_{n}.txt": f"Part {n}: ".encode() + b"the wall is stiff here. " * 300 for n in range(12)}
    self.play(WORK, DONE, more=more, OPENING_PACK=20_000)
    said = self.opening()
    self.assertLess(len(said), 22_000)
    self.assertIn("=== not printed, there is no room ===\ninputs/", said)
    self.play(WORK, DONE, more=more, OPENING_PACK=0)
    self.assertIsNone(self.opening())

  def test_a_failure_costs_only_the_message(self):
    with mock.patch.object(harness.Agent, "extracted", side_effect=RuntimeError("made up")):
      self.play(["cat inputs/soil_report.txt"], WORK, DONE, mode="observe")
    self.assertIsNone(self.opening())
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.057"))
    self.assertIn("RuntimeError: made up", rig.rescue_check.events("opening")[0]["error"])

  def test_it_leaves_when_the_window_is_too_small(self):
    def small(body):
      if any("[harness] The text of the project's" in str(m["content"]) for m in body["messages"]):
        return 400, "application/json", [json.dumps({"error": {"message": "This model's maximum context length is 9000 tokens. Your messages have too many tokens."}}).encode()]
      return gateway(body, {"content": DONE})

    with mock.patch.object(harness.Agent, "unfinished", mock.AsyncMock(return_value="")):
      self.play(small, small, small, small, mode="off", direct=True, EVIDENCE_MODE="observe")
    self.assertIsNone(self.opening(-1))
    self.assertTrue(rig.rescue_check.events("opening")[-1]["removed"])

  def test_a_stub_that_the_agent_replaced_is_no_document_left_to_read(self):
    path, stub = "/app/output/sum.py", '"""Nothing is here yet, the script is still to come."""\nraise SystemExit("never replaced")\n'
    names = lambda body: gateway(body, {"tool_calls": [{"id": "c0", "type": "function", "function": {
        "name": "ledger_update", "arguments": json.dumps({"deliverables": [{"path": "output/sum.py", "what": "the script"}]})}}]}, finish="tool_calls")
    self.play(names, [save("output/sum.py", "print(0.019 * 3)\n"), "python3 output/sum.py"], DONE,
              task="Write the script that prints the drift of the wall. A stub is in the output folder.", more={"../output/sum.py": stub.encode()})
    self.assertIn("the script is still to come", self.opening())
    self.assertEqual(self.looks()["answer"]["sources"], {"opened": 2, "own": 1})
    e = evidence.Evidence(f"Write {path}.", "/app")
    e.sources.list({path: "90|1.0"})
    e.sources.printed.add(path)
    for sig, own, left in (("90|1.0", (), []), ("700|2.0", [path], []), ("800|3.0", (), [path])):
      e.sources.list({path: sig}, own)
      e.sources.read({path: stub if sig == "90|1.0" else "import math\nprint(math.hypot(0.019, 0.057))\n" * 9})
      self.assertEqual([ref.path for ref in e.first_reads()], left, "what somebody else changed is to be read again")
      self.assertEqual(len(e.sources.documents()), 0 if own else 1)

  def test_after_the_notes_the_folder_is_named(self):
    seen = []

    async def notes(agent, turns):
      seen.append(any(m is agent.opened for m in turns))
      return "Beam B1 holds."

    late = lambda agent: 40 if len(agent.messages) > 12 else 60_000
    with mock.patch.multiple(harness.Agent, compact_at=late, take_notes=notes):
      self.play(*[["echo step"]] * 6, WORK, DONE)
      self.assertNotIn(harness.TEXT_DIR, self.model.bodies[-1]["messages"][3]["content"], "nothing is in it")
      self.play(*[["echo step"]] * 6, WORK, DONE, more={"criteria.docx": forge.docx_from_text("The drift is to stay below 0.06 in.")})
    self.assertTrue(seen[0], "the notes are made with the documents in view")
    self.assertEqual(self.opening(-1), self.opening(), "and these stay, as the provider has them in its cache")
    first, last = (self.model.bodies[n]["messages"] for n in (0, -1))
    self.assertEqual(last[:3], first)
    self.assertIn("Beam B1 holds.", last[3]["content"])
    self.assertIn(f"can be read in {harness.TEXT_DIR}, with cat or grep -n.", last[3]["content"])


if __name__ == "__main__":
  unittest.main()
