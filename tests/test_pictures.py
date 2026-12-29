# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Pictures for the model: how a file becomes one (pictures.py), and how it goes into
the conversation and out of it again. In the dev runs of 22 Dec 2026 three of five
tasks gave drawings or records as pictures, and the model decoded them pixel by
pixel. Made-up files, a scripted model, loopback only."""

import asyncio
import base64
import importlib.util
import io
import json
import math
import os
import unittest
import zipfile
from unittest import mock

import rig
from test_blank_answers import gateway
from test_evidence_run import DONE, MEMO, TABLE, RunTest, save

import apart  # pylint: disable=g-bad-import-order
import harness  # pylint: disable=g-bad-import-order
import pictures  # pylint: disable=g-bad-import-order
import text_tools  # pylint: disable=g-bad-import-order

if importlib.util.find_spec("PIL") and importlib.util.find_spec("pypdfium2"):
  from PIL import Image  # pylint: disable=g-import-not-at-top
elif os.environ.get("PLE_KIT"):
  raise ImportError("requirements.txt has pillow and pypdfium2")
else:
  raise unittest.SkipTest("not installed: pillow, pypdfium2")

RED, BLUE, WHITE = (200, 30, 30), (30, 30, 200), (255, 255, 255)
WORK = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]


def sheet(w=400, h=200, kind="PNG", **more):
  """A sheet that is red in its upper left quarter and blue in its lower right one."""
  image = Image.new("RGB", (w, h), WHITE)
  image.paste(RED, (0, 0, w // 2, h // 2))
  image.paste(BLUE, (w // 2, h // 2, w, h))
  out = io.BytesIO()
  image.save(out, kind, **more)
  return out.getvalue()


def office(**files):
  out = io.BytesIO()
  with zipfile.ZipFile(out, "w") as z:
    for name, data in files.items():
      z.writestr("word/media/" + name.replace("_", "."), data)
  return out.getvalue()


def looked(picture):
  """(size, colour in the middle) of what the model gets."""
  image = Image.open(io.BytesIO(base64.b64decode(picture.data))).convert("RGB")
  return image.size, image.getpixel((image.size[0] // 2, image.size[1] // 2))


class ViewTest(unittest.TestCase):

  def view(self, data, page=1, region=None):
    return asyncio.run(pictures.view(data, "a.file", page, region))

  def alike(self, a, b):
    self.assertTrue(all(abs(x - y) < 12 for x, y in zip(a, b)), (a, b))

  def test_a_large_sheet_whole_and_by_region(self):
    data = sheet(6800, 4400)
    whole = self.view(data)
    self.assertEqual(whole.size, (1920, 1242))
    self.assertEqual(whole.about, "a.file (6800 x 4400 pixels), scaled down to 28% (view one region at a time to read small text)")
    self.assertEqual(looked(whole)[0], whole.size)
    for region, colour in (([0, 0, 25, 25], RED), ([0.75, 0.75, 1, 1], BLUE), ("[60, 60, 80, 80]", BLUE), (["10", "10", "20", "20"], RED), ([50, 0, 100, 50], WHITE)):
      with self.subTest(region):
        part = self.view(data, region=region)
        self.alike(looked(part)[1], colour)
        self.assertIn("the region ", part.about)
        self.assertEqual("scaled down" in part.about, colour == WHITE, "half a sheet is still 3,400 pixels wide")

  def test_a_picture_is_as_large_as_the_model_reads_it(self):
    """Claude reads more of a drawing than Gemini: a token for each 28 x 28 pixels, up to
    4,784 tokens and 2,576 pixels on the long side. What is larger it shrinks once more."""
    spec = importlib.util.spec_from_file_location("pictures_for_claude", pictures.__file__)
    claude = importlib.util.module_from_spec(spec)
    with mock.patch.dict(os.environ, {"MODEL_NAME": "claude-opus-5-5"}):
      spec.loader.exec_module(claude)
    self.assertEqual([(m.LONG, m.AREA) for m in (pictures, claude)], [(1920, 2_600_000), (2576, 3_630_000)])
    for w, h in ((6800, 4400), (5000, 5000), (2577, 2000), (9000, 4990), (9000, 5030), (800, 12_000), (2000, 1900), (1950, 1950)):
      with self.subTest((w, h)):
        size = [round(x * min(1, claude.scale_of(w, h, (claude.LONG, claude.AREA)))) for x in (w, h)]
        self.assertLessEqual(max(size), 2576)
        self.assertLessEqual(math.prod(-(-x // 28) for x in size), 4784)
    sheets = sheet(6800, 4400), sheet(1600, 1100)
    self.assertEqual([asyncio.run(claude.view(s, "a.file")).size for s in sheets], [(2369, 1533), (1600, 1100)])
    first, out = Image.new("RGB", (1700, 2200), WHITE), io.BytesIO()
    first.save(out, "PDF", resolution=200)
    self.assertEqual([asyncio.run(m.view(out.getvalue(), "a.pdf")).size for m in (pictures, claude)], [(1418, 1835), (1675, 2168)])
    wide = io.BytesIO()
    Image.new("RGB", (2349, 485), WHITE).save(wide, "PDF", resolution=72)
    self.assertEqual(asyncio.run(claude.view(wide.getvalue(), "a.pdf")).size, (2576, 532), "a page is rounded up")

  def test_a_small_region_is_enlarged(self):
    self.assertEqual(self.view(sheet(400, 200)).size, (1200, 600))
    self.assertEqual(self.view(sheet(4000, 2000), region=[0, 0, 5, 5]).size, (800, 400), "at most four times")

  def test_a_page_of_a_pdf(self):
    first, out = Image.new("RGB", (600, 400), WHITE), io.BytesIO()
    first.save(out, "PDF", resolution=100, save_all=True, append_images=[Image.open(io.BytesIO(sheet(600, 400)))])
    self.alike(looked(self.view(out.getvalue()))[1], WHITE)
    self.assertIn("page 2 of 2 (6 x 4 inches)", self.view(out.getvalue(), page=2).about)
    for region, colour in (([0, 0, 40, 40], RED), ([60, 60, 100, 100], BLUE), ([60, 0, 100, 40], WHITE), ([0, 60, 40, 100], WHITE)):
      with self.subTest(region):
        self.alike(looked(self.view(out.getvalue(), 2, region))[1], colour)

  def test_pages_of_a_scan_and_pictures_in_an_office_file(self):
    out = io.BytesIO()
    Image.new("1", (300, 200), 1).save(out, "TIFF", save_all=True, append_images=[Image.new("1", (200, 300), 0)])
    self.assertEqual(looked(self.view(out.getvalue(), page=2))[1], (0, 0, 0))
    data = office(image10_png=sheet(), image2_jpeg=sheet(300, 300, "JPEG"), image1_emf=b"x")
    self.assertIn("picture 1 of 2 (300 x 300 pixels)", self.view(data).about)
    self.assertIn("picture 2 of 2 (400 x 200 pixels)", self.view(data, page="2").about)

  def test_what_cannot_be_shown_says_why(self):
    for data, page, region, why in (
        (b"plain words", 1, None, "it is no picture, PDF or office file"), (b"", 1, None, "it is no picture"),
        (b"%PDF-1.7 broken", 1, None, "it could not be opened"), (sheet(), 2, None, "it has 1 page(s): there is no page 2"),
        (sheet(), "two", None, "page must be a whole number"), (sheet(), 1, [50, 0, 40, 10], "region must be"),
        (sheet(), 1, [0, 0, 200, 100], "region must be"), (sheet(), 1, "all", "region must be"),
        (office(image1_emf=b"x"), 1, None, "0 picture(s) that can be shown, and 1 in other formats")):
      with self.subTest(why), self.assertRaises(pictures.Unshown) as caught:
        self.view(data, page, region)
      self.assertIn(why, str(caught.exception))

  def test_more_than_8_bits_a_pixel(self):
    for mode in ("I;16", "I;16B", "I", "F"):
      with self.subTest(mode):
        deep, out = Image.new("I" if mode != "F" else "F", (40, 40), 1_000), io.BytesIO()
        deep.paste(5_000, (20, 20, 40, 40))
        deep.convert(mode).save(out, "TIFF")
        self.alike(looked(self.view(out.getvalue(), region=[0, 0, 40, 100]))[1], (0, 0, 0))
        self.alike(looked(self.view(out.getvalue(), region=[25, 25, 100, 100]))[1], WHITE)

  def test_a_file_that_ends_early_shows_what_is_there(self):
    whole = sheet(1000, 800, "JPEG")
    self.alike(looked(self.view(whole[:-20], region=[0, 0, 40, 40]))[1], RED)

  def test_it_is_known_beforehand_whether_any_can_be_opened(self):
    with mock.patch.dict(pictures._proved, clear=True):
      self.assertEqual(asyncio.run(pictures.proved()), {"png": "ok", "pdf": "ok"})
      with mock.patch.object(asyncio, "create_subprocess_exec", side_effect=AssertionError("asked again")):
        self.assertEqual(asyncio.run(pictures.proved()), {"png": "ok", "pdf": "ok"})
    with mock.patch.dict(pictures._proved, clear=True), mock.patch.object(apart.sys, "executable", "/no/such/python"):
      self.assertIn("No such file", asyncio.run(pictures.proved())["png"])

  def test_the_process_that_opens_it_gets_no_key(self):
    given, start = [], asyncio.create_subprocess_exec

    async def watched(*args, **more):
      given.append(more["env"])
      return await start(*args, **more)

    with mock.patch.dict(os.environ, {"MODEL_API_KEY": "sk-made-up"}), mock.patch.object(asyncio, "create_subprocess_exec", watched):
      self.view(sheet())
    self.assertEqual([sorted(env) for env in given], [["LANG", "PATH"]])


def look(*asked):
  """The model asks for pictures: a path, or the tool's arguments."""
  return lambda body: gateway(body, {"tool_calls": [
      {"id": f"v{n}", "type": "function", "function": {"name": "view_image", "arguments": json.dumps(a if isinstance(a, dict) else {"path": a})}}
      for n, a in enumerate(asked)]}, finish="tool_calls")


class ConversationTest(RunTest):

  def play(self, *turns, **more):
    more = {"VIEW_IMAGES": True, "more": {"plan.png": sheet(), "scan.png": sheet(500, 300)}, **more}
    return super().play(*turns, **more)

  def shapes(self, body):
    """Each message after the task: its role, and the number of pictures in it."""
    return [(m["role"], sum(p["type"] == "image_url" for p in m["content"]) if isinstance(m["content"], list) else 0)
            for m in self.model.bodies[body]["messages"][2:]]

  def names(self, body):
    return {t["function"]["name"] for t in self.model.bodies[body]["tools"]}

  def results(self, body):
    return [m["content"] for m in self.model.bodies[body]["messages"] if m["role"] == "tool"]

  def test_they_come_after_the_results_of_all_calls(self):
    self.assertEqual(self.play(look("inputs/plan.png", {"path": "inputs/scan.png", "region": [0, 0, 50, 50]}), WORK, DONE), DONE)
    self.assertIn("view_image", self.names(0))
    self.assertIn("Look at drawings, scans", self.model.bodies[0]["messages"][0]["content"])
    self.assertIn("2 of the project's files are pictures: inputs/plan.png, inputs/scan.png. Look at them with view_image.",
                  self.model.bodies[0]["messages"][1]["content"])
    self.assertEqual(self.shapes(1), [("assistant", 0), ("tool", 0), ("tool", 0), ("user", 2)])
    text, first, second = self.model.bodies[1]["messages"][-1]["content"]
    self.assertEqual(text["text"].splitlines()[1:], [
        "Picture 1: inputs/plan.png (400 x 200 pixels)",
        "Picture 2: inputs/scan.png (500 x 300 pixels), the region 0, 0, 50, 50 (left, top, right, bottom in percent)"])
    kind, _, data = first["image_url"]["url"].partition(";base64,")
    self.assertEqual((kind, Image.open(io.BytesIO(base64.b64decode(data))).size), ("data:image/png", (1200, 600)))
    self.assertNotEqual(first, second)
    self.assertTrue(self.results(1)[0].startswith("inputs/plan.png (400 x 200 pixels). The picture comes right after the results of your calls."))
    before, after = self.model.bodies[1]["messages"], self.model.bodies[2]["messages"]
    self.assertEqual(after[:len(before)], before, "what a provider has in its cache stays as it is")

  def test_the_same_one_is_not_sent_twice(self):
    self.play(look("inputs/plan.png"), look("inputs/plan.png"), WORK, DONE)
    self.assertEqual(self.shapes(2)[-2:], [("assistant", 0), ("tool", 0)])
    self.assertIn("You have this very picture already", self.results(2)[-1])

  def test_no_more_than_eight_a_turn(self):
    asked = [{"path": "inputs/plan.png", "region": [0, 0, 100, 10 * n]} for n in range(1, 11)]
    self.play(look(*asked), WORK, DONE)
    self.assertEqual(self.shapes(1)[-1], ("user", harness.PICTURES_TURN))
    self.assertEqual(sum("look at them first" in r for r in self.results(1)), 2)

  def test_a_file_that_is_no_picture_costs_only_the_call(self):
    self.play(look("inputs/soil_report.txt", "inputs/nowhere.png"), WORK, DONE)
    self.assertEqual(self.shapes(1), [("assistant", 0), ("tool", 0), ("tool", 0)])
    self.assertIn("error: inputs/soil_report.txt cannot be shown: it is no picture", self.results(1)[0])
    self.assertTrue(self.results(1)[1].startswith("error"), self.results(1)[1])

  def refusing(self, when, *turns):
    """A model behind an endpoint that answers HTTP 400 when `when(body)` is true.
    Its last turn repeats."""
    left = list(turns)

    def step(body):
      if when(body):
        return 400, "application/json", [json.dumps({"error": {"message": "Invalid content: this model does not support image input"}}).encode()]
      turn = left.pop(0) if len(left) > 1 else left[0]
      return turn(body) if callable(turn) else harness_answer(body, turn)
    return step

  def test_an_endpoint_that_takes_none(self):
    has = lambda body: any(isinstance(m["content"], list) for m in body["messages"])
    self.assertEqual(self.play(self.refusing(has, look("inputs/plan.png"), WORK, DONE), direct=True), DONE)
    self.assertEqual(self.shapes(1)[-1], ("user", 1), "sent once")
    self.assertEqual(self.shapes(2)[-1], ("user", 0))
    self.assertIn("this model's endpoint takes no pictures", self.model.bodies[2]["messages"][-1]["content"])
    self.assertNotIn("view_image", self.names(2))

  def test_one_that_is_refused_after_others_were_taken(self):
    count = lambda body: sum(len(m["content"]) - 1 for m in body["messages"] if isinstance(m["content"], list))
    self.assertEqual(self.play(self.refusing(lambda body: count(body) > 1, look("inputs/plan.png"), look("inputs/scan.png"), WORK, DONE), direct=True), DONE)
    self.assertEqual([count(body) for body in self.model.bodies][:5], [0, 1, 2, 1, 1])
    self.assertIn("view_image", self.names(-1))

  def test_the_older_half_leaves_at_the_limit(self):
    asked = [{"path": "inputs/plan.png", "region": [0, 0, 100, 20 * n]} for n in range(1, 6)]
    self.play(*[look(a) for a in asked], WORK, DONE, PICTURES_KEPT=4)
    shown = [sum(n for _, n in self.shapes(k)) for k in range(1, 6)]
    self.assertEqual(shown, [1, 2, 3, 4, 2])
    self.assertIn("removed to save context; call view_image again if needed", str(self.model.bodies[5]["messages"]))

  def test_old_ones_leave_when_the_context_is_cut(self):
    steps = [look("inputs/plan.png")] + [["head -c 3000 /dev/zero | tr '\\0' x"]] * 12
    self.play(*steps, WORK, DONE, COMPACT_AT_TOKENS=60, NOTES_AT=1e6, KEEP_RECENT_RESULTS=4)
    self.assertEqual(self.shapes(1)[-1], ("user", 1))
    self.assertEqual(sum(n for _, n in self.shapes(-1)), 0)

  def test_a_model_that_reads_only_text(self):
    self.play(look("inputs/plan.png"), WORK, DONE, VIEW_IMAGES=False)
    self.assertNotIn("view_image", self.names(0))
    self.assertNotIn("view_image", str(self.model.bodies[0]["messages"]))
    self.assertIn("no pictures can be shown here", self.results(1)[0])

  def test_where_none_can_be_opened_there_is_no_tool(self):
    with mock.patch.dict(pictures._proved, {"png": "no module named PIL", "pdf": "ok"}):
      self.play(look("inputs/plan.png"), WORK, DONE)
    self.assertNotIn("view_image", self.names(0))
    self.assertNotIn("view_image", str(self.model.bodies[0]["messages"]))
    self.assertEqual([e["png"] for e in rig.rescue_check.events("pictures")], ["no module named PIL"])

  def test_looking_at_a_page_counts_as_reading_it(self):
    out = io.BytesIO()
    Image.open(io.BytesIO(sheet())).save(out, "PDF")
    self.play(look("inputs/record.pdf"), WORK, DONE, mode="observe", more={"record.pdf": out.getvalue()})
    self.assertEqual(self.looks()["answer"]["sources"], {"opened": 1, "listed": 2})

  def test_a_file_over_one_read_comes_in_parts(self):
    out = io.BytesIO()
    Image.effect_noise((3300, 3300), 90).save(out, "BMP")
    self.assertGreater(len(out.getvalue()), rig.rescue_check.RealSession.read_most)
    self.play(look("inputs/noise.bmp"), WORK, DONE, more={"noise.bmp": out.getvalue()})
    self.assertEqual(self.shapes(1)[-1], ("user", 1))
    self.assertIn("inputs/noise.bmp (3300 x 3300 pixels)", self.results(1)[0])

  def test_an_mcp_tool_that_answers_with_one(self):
    agent = harness.Agent(rig.session("made-up task")[0])
    agent.sees = True
    server = mock.Mock(pictures=[base64.b64encode(sheet()).decode(), "bm8gcGljdHVyZQ=="])
    said = asyncio.run(agent.mcp_pictures(server, "camera"))
    self.assertEqual((len(agent.fresh), agent.fresh[0].about), (1, "from camera (400 x 200 pixels)"))
    self.assertIn("[a picture, which comes right after the results of your calls]\n[a picture that cannot be shown: it is no picture", said)


def harness_answer(body, turn):
  from test_blank_answers import calls  # pylint: disable=g-import-not-at-top
  return gateway(body, calls(*turn), finish="tool_calls") if isinstance(turn, list) else gateway(body, {"content": turn})


class FormTest(unittest.TestCase):
  """The same message for each kind of endpoint."""

  def setUp(self):
    self.album = {3: pictures.Picture("QUJD", "image/png", (1, 1), "a")}
    self.messages = [{"role": "system", "content": "rules"}, {"role": "user", "content": "task"},
                     {"role": "user", "content": "[harness] Picture 3: a", "pictures": [3]}]

  def test_claude_reuses_the_prompt_up_to_the_last_picture(self):
    with mock.patch.object(harness, "CACHE_MARK", True):
      out = harness.marked(harness.pictured(self.messages, self.album))
    text, picture = out[-1]["content"]
    self.assertEqual((text, picture["cache_control"]), ({"type": "text", "text": "[harness] Picture 3: a"}, {"type": "ephemeral"}))
    self.assertEqual(self.messages[-1], {"role": "user", "content": "[harness] Picture 3: a", "pictures": [3]}, "the conversation stays as it is")

  def test_the_responses_api(self):
    out = harness.response_input(harness.pictured(self.messages, self.album))
    self.assertEqual(out[-1]["content"], [{"type": "input_text", "text": "[harness] Picture 3: a"},
                                          {"type": "input_image", "image_url": "data:image/png;base64,QUJD"}])

  def test_calls_written_as_text(self):
    out = harness.pictured(text_tools.as_text(self.messages, []), self.album)
    self.assertEqual([p["type"] for p in out[-1]["content"]], ["text", "image_url"])
    self.assertEqual(out[-1]["content"][0]["text"], "task\n\n[harness] Picture 3: a")


if __name__ == "__main__":
  unittest.main()
