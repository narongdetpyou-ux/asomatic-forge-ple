# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""tools/dev_curve.py: copies of the deliverables beside a run, graded after it."""

import contextlib
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

import rig
import dev_curve

KIT = os.environ.get("PLE_KIT")
RUNNER = """
import json, pathlib, sys
sys.path.insert(0, KIT)
from kit import artifacts
arg = lambda name: sys.argv[sys.argv.index(name) + 1]
entry, task, out = pathlib.Path(arg("--artifacts")), arg("--tasks"), pathlib.Path(arg("--out"))
dev = {task: artifacts.DevTask(id=task, grading="checks", deliverables=(PATH,))}
review = artifacts.review_directory(entry, dev)
found = entry / "artifacts" / task / "files" / PATH.lstrip("/")
assert review.accepted and review.tasks[task].status == artifacts.OK, review.lines()
assert not (entry / ".git").exists() and (entry / "harness.py").exists()
text = found.read_text()
out.mkdir(parents=True)
print("said by the kit")
if text != "broken":
  json.dump({"tasks": [{"id": task, "measured": True, "score": float(text), "status": "graded"}]}, open(out / "results.json", "w"))
"""


@unittest.skipUnless(KIT, "the kit is not here (the preflight in ple-run.yml sets PLE_KIT)")
class CurveTest(unittest.TestCase):

  def setUp(self):
    folder = tempfile.TemporaryDirectory()
    self.addCleanup(folder.cleanup)
    self.top = pathlib.Path(os.path.realpath(folder.name))
    self.file = self.top / "app" / "output" / "result.txt"
    self.file.parent.mkdir(parents=True)
    self.k = dev_curve.kit(KIT)
    self.task = self.k.artifacts.DevTask(id="made-up", grading="checks", deliverables=(str(self.file),))
    self.up = {"main"}  # which containers run
    self.asked = []
    self.silent = False
    for name, value in (("docker", self.docker), ("the_task", lambda k, name: self.task)):
      patch = mock.patch.object(dev_curve, name, value)
      patch.start()
      self.addCleanup(patch.stop)

  def docker(self, *args, timeout=60):
    """Docker on this machine: the container's files are this machine's."""
    self.asked.append(args)
    if self.silent:
      return None
    if args[0] == "ps":
      wanted = "serve" if "name=plebench-serve-" in args else "main"
      return wanted + "\n" if wanted in self.up else ""
    if args[0] == "exec":
      return subprocess.run(["sh", "-c", args[-1]], capture_output=True, text=True, timeout=timeout, check=False).stdout
    self.assertEqual(args[0], "cp", "nothing else is asked of Docker")
    return subprocess.run(["cp", args[1].split(":", 1)[1], args[2]], capture_output=True, text=True, check=False).stdout

  def watch(self):
    return dev_curve.Watch(self.k, self.task, self.top / "curve")

  def looks(self, eye, n=2):
    return [eye.look() for _ in range(n)]

  def quietly(self, call, *args):
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
      value = call(*args)
    return value, said.getvalue()

  def test_each_version_that_came_to_rest_is_copied(self):
    (self.top / "curve").mkdir()
    eye = self.watch()
    self.file.write_text("the template")
    self.quietly(self.looks, eye)
    self.assertEqual((eye.told["versions"], eye.begun), ([], False), "what is there before the harness begins is no work of its")
    self.up.add("serve")
    self.quietly(self.looks, eye, 3)
    self.assertEqual(eye.told["versions"], [])
    for text in ("0.1", "0.25"):
      self.file.write_text(text)
      self.quietly(self.looks, eye, 1)
      count = len(eye.told["versions"])
      self.quietly(self.looks, eye, 3)
      self.assertEqual(len(eye.told["versions"]), count + 1, "once, and only after a look that found nothing new")
    self.file.write_text("0.3")
    eye.look()
    self.file.write_text("0.35")  # still being written
    self.quietly(self.looks, eye)
    self.up.remove("serve")
    self.file.write_text("the grader's")
    self.assertEqual(self.looks(eye), [False, False], "the run is over")
    copies = [(self.top / "curve" / str(v["n"]) / "deliverables" / "files" / str(self.file).lstrip("/")).read_text() for v in eye.told["versions"]]
    self.assertEqual(copies, ["0.1", "0.25", "0.35"])
    self.assertEqual([v["bytes"] for v in eye.told["versions"]], [3, 4, 4])
    self.assertEqual(json.loads((self.top / "curve" / "versions.json").read_text())["versions"], eye.told["versions"])
    self.assertFalse([a for a in self.asked if a[0] == "cp" and ":" in a[2]], "nothing goes into the container")

  def test_what_is_known_of_the_ends(self):
    (self.top / "curve").mkdir()
    eye = self.watch()
    self.up.add("serve")  # before the first look
    self.file.write_text("the template")
    self.quietly(self.looks, eye)
    self.assertEqual((eye.told["baseline"], len(eye.told["versions"])), (False, 1), "nobody can tell it from the harness's work")
    self.file.unlink()
    self.quietly(self.looks, eye)
    self.assertEqual((eye.told["versions"][-1]["bytes"], eye.told["versions"][-1]["copied"]), (0, False))
    self.file.write_text("0.5")
    self.quietly(self.looks, eye, 1)
    self.up.remove("serve")
    self.assertEqual(self.looks(eye, 1), [False])
    self.assertEqual(len(eye.told["versions"]), 2, "the last words of the harness are in the run's own result")

  def test_a_deleted_file_is_told(self):
    other = self.file.with_name("other.txt")
    self.task = self.k.artifacts.DevTask(id="made-up", grading="checks", deliverables=(str(self.file), str(other)))
    (self.top / "curve").mkdir()
    other.write_text("a template")
    eye = self.watch()
    self.quietly(self.looks, eye)
    self.up.add("serve")
    other.unlink()
    self.file.write_text("0.1")
    self.quietly(self.looks, eye)
    told = json.loads((self.top / "curve" / "1" / "deliverables" / "capture.json").read_text())
    self.assertEqual((list(told["files"]), told["deleted"], eye.told["baseline"]), ([str(self.file).lstrip("/")], [str(other)], True))

  def test_a_silent_docker_is_no_end(self):
    (self.top / "curve").mkdir()
    eye = self.watch()
    self.quietly(self.looks, eye)
    self.up.add("serve")
    self.quietly(self.looks, eye)
    self.silent = True
    self.assertEqual(self.looks(eye), [True, True])
    self.silent = False
    self.file.write_text("0.1")
    self.assertEqual(self.quietly(self.looks, eye)[0], [True, True])
    self.assertEqual(len(eye.told["versions"]), 1)

  def test_a_judged_task_is_written_down_without_copies(self):
    self.task = self.k.artifacts.DevTask(id="made-up", grading="rubric", deliverables=(str(self.file.parent) + "/",))
    (self.top / "curve").mkdir()
    eye = self.watch()
    self.quietly(self.looks, eye)
    self.up.add("serve")
    self.file.write_text("a memo")
    (self.file.parent / "more").mkdir()
    (self.file.parent / "more" / "b.txt").write_text("b")
    self.quietly(self.looks, eye)
    version, = eye.told["versions"]
    self.assertEqual((version["copied"], sorted(version["files"].values())), (False, [1, 6]))
    self.assertEqual(os.listdir(self.top / "curve"), ["versions.json"])
    value, said = self.quietly(dev_curve.main, ["grade", "--kit", KIT, "--task", "made-up", "--out", str(self.top / "curve"), "--entry", rig.ROOT, "--account", "none"])
    self.assertEqual(value, 0)
    self.assertIn("a judge grades this task", said)

  def kit(self, own="0.35", delivered="0.35"):
    """The kit's folder as the workflow has it, with a run of the task and a stand-in for its runner."""
    folder = self.top / "ple"
    trial = folder / "runs" / "entry-1" / "attempt1" / "trial"
    held = trial / "deliverables" / "files" / str(self.file).lstrip("/")
    held.parent.mkdir(parents=True)
    held.write_text(delivered)
    (folder / "runs" / "entry-1" / "results.json").write_text(json.dumps({"tasks": [{"id": "made-up", "measured": True, "score": float(own), "trial": "attempt1/trial"}]}))
    (folder / "eval").mkdir()
    (folder / "eval" / "run.py").write_text(f"KIT, PATH = {KIT!r}, {str(self.file)!r}\n" + RUNNER)
    return folder

  def grade(self, versions, calls, folder, *more):
    """What `grade` prints for versions (text, time) and calls (time, nano-USD or None)."""
    curve = self.top / "curve"
    told = []
    for n, (text, at) in enumerate(versions, 1):
      if text:
        held = curve / str(n) / "deliverables" / "files" / str(self.file).lstrip("/")
        held.parent.mkdir(parents=True)
        held.write_text(text)
        (curve / str(n) / "deliverables" / "final_message.md").write_text("")
        (curve / str(n) / "deliverables" / "capture.json").write_text(json.dumps({"files": {str(self.file).lstrip("/"): {"bytes": len(text), "mode": "644"}}, "skipped": [], "deleted": []}))
      told.append({"n": n, "at": at, "bytes": len(text), "copied": bool(text)})
    curve.mkdir(exist_ok=True)
    (curve / "versions.json").write_text(json.dumps({"versions": told, "baseline": True, "ended": 500}))
    rows = [{"task": "made-up", "role": "solver", "opened": at - 5, "closed": at, "actual": cost, "upper": 9_000_000, "prompt": 100, "completion": 10} for at, cost in calls]
    rows += [{**rows[0], "role": "judge"}, {**rows[0], "task": "another"}, {**rows[0], "closed": None}]
    account = self.top / "account.json"
    account.write_text(json.dumps({"tables": {"request": rows, "task": [{"id": "made-up", "solver": 400}], "campaign": [{"rate": 4000}]}}))
    # the entry is the repository itself: a copy of it goes without its history
    with mock.patch.object(dev_curve, "kit", lambda _: self.k):
      value, said = self.quietly(dev_curve.main, ["grade", "--kit", str(folder), "--task", "made-up", "--out", str(curve), "--entry", rig.ROOT, "--account", str(account), *more])
    self.assertEqual(value, 0)
    return [json.loads(line[6:]) for line in said.splitlines() if line.startswith("CURVE ")], said

  def test_the_copies_are_graded_against_what_was_spent(self):
    calls = [(100, 1_000_000), (200, 2_000_000), (300, None), (400, 5_000_000)]
    lines, _ = self.grade([("0.1", 150), ("", 210), ("0.25", 301), ("0.35", 399)], calls, self.kit())
    head, *rest = lines
    self.assertEqual({key: head[key] for key in ("task", "versions", "own", "last_is_delivered", "watched_to_the_end", "baseline")},
                     {"task": "made-up", "versions": 4, "own": 0.35, "last_is_delivered": True, "watched_to_the_end": True, "baseline": True})
    self.assertEqual((head["end"]["calls"], head["end"]["nano_usd"], head["end"]["seconds"]), (4, 17_000_000, 305.0), "an amount that nobody knows counts in full")
    self.assertEqual([(r["n"], r["score"], r["calls"], r["nano_usd"], r["seconds"]) for r in rest],
                     [(4, 0.35, 3, 12_000_000, 304.0), (1, 0.1, 1, 1_000_000, 55.0), (2, 0.0, 2, 3_000_000, 115.0), (3, 0.25, 3, 12_000_000, 206.0)], "the last first")
    self.assertEqual([r["share"] for r in rest], [0.12, 0.01, 0.03, 0.12], "of the 4 baht at 40 baht a dollar")
    self.assertEqual(rest[0]["tokens"], 330)

  def test_what_could_not_be_graded_says_so(self):
    lines, said = self.grade([("broken", 150), ("0.25", 301)], [(100, 1_000_000)], self.kit(delivered="0.5"))
    self.assertFalse(lines[0]["last_is_delivered"])
    self.assertEqual([r.get("score") for r in lines[1:]], [0.25, None])
    self.assertEqual(lines[2]["status"], "the kit gave no result")
    self.assertIn("said by the kit", said)
    lines, _ = self.grade([], [(100, 1_000_000)], self.top / "ple")
    self.assertEqual((len(lines), lines[0]["versions"]), (1, 0), "a run that delivered nothing")

  def test_none_is_begun_that_may_not_end_in_time(self):
    clock = [0.0]

    def slow(*_):
      clock[0] += 400
      return {"score": 0.5}

    with mock.patch.object(dev_curve.Grader, "grade", slow), mock.patch.object(dev_curve, "time", types.SimpleNamespace(monotonic=lambda: clock[0])):
      lines, _ = self.grade([(f"0.{n}", 100 * n) for n in range(1, 6)], [(100, 1_000_000)], self.kit(), "--minutes", "20")
    self.assertEqual([(r["n"], r.get("score", r.get("status"))) for r in lines[1:]],
                     [(5, 0.5), (1, 0.5), (2, 0.5), (3, "no time left"), (4, "no time left")])

  def test_a_few_versions_stand_for_many(self):
    versions = [{"n": n, "nano_usd": cost} for n, cost in enumerate([0, 1, 2, 3, 4, 5, 6, 50, 98, 99, 100, 100, 100], 1)]
    self.assertEqual([v["n"] for v in dev_curve.pick(versions, 4)], [1, 8, 9, 13])
    self.assertEqual(len(dev_curve.pick(versions, 8)), 8)
    self.assertEqual(dev_curve.pick(versions[:3], 4), versions[:3])
    self.assertEqual(dev_curve.pick([], 4), [])


if __name__ == "__main__":
  unittest.main()
