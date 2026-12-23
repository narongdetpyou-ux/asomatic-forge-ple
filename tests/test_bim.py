# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Building models among the deliverables: the form of the file (forge.step_faults),
what a program finds in it (bim.py), and when the agent hears of it. In the dev run
of 22 Dec 2026 a model without a single shape and one with 60 pairs of racks inside
each other were handed in as finished. Made-up walls, a scripted model, loopback only."""

import asyncio
import importlib.util
import os
import random
import time
import unittest
from unittest import mock

import rig
from test_blank_answers import gateway
from test_evidence_run import RunTest, save

import apart  # pylint: disable=g-bad-import-order
import bim  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order

INSTALLED = bool(importlib.util.find_spec("ifcopenshell") and importlib.util.find_spec("numpy"))
if not INSTALLED and os.environ.get("PLE_KIT"):
  raise ImportError("requirements.txt has ifcopenshell and numpy")
needs_library = unittest.skipUnless(INSTALLED, "not installed: ifcopenshell")

WALL = (1000, 200, 3000)  # length, width, height in millimetres
TASK = "Build the model of the two walls and save it as /app/output/model.ifc."
OUTLINE = "((0.,0.),(1000.0,0.),(1000.0,200.0),(0.,200.0),(0.,0.))"


def guid(n):
  """A valid GlobalId: 22 characters, the first of them 0, 1, 2 or 3."""
  pick = random.Random(n)
  return pick.choice("0123") + "".join(pick.choice("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz_$") for _ in range(21))


def walls(*boxes, schema="IFC4", more=""):
  """A model of boxes, each given as (name, corner, size, direction of its length, class)."""
  lines = [
      f"#1=IFCPROJECT('{guid(1)}',$,'P',$,$,$,$,(#6),#7);", "#2=IFCCARTESIANPOINT((0.,0.,0.));", "#3=IFCDIRECTION((0.,0.,1.));",
      "#4=IFCDIRECTION((1.,0.,0.));", "#5=IFCAXIS2PLACEMENT3D(#2,#3,#4);", "#6=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#5,$);",
      "#7=IFCUNITASSIGNMENT((#8));", "#8=IFCSIUNIT(*,.LENGTHUNIT.,.MILLI.,.METRE.);", f"#9=IFCBUILDING('{guid(9)}',$,'B',$,$,#10,$,$,$,$,$,$);",
      "#10=IFCLOCALPLACEMENT($,#5);", f"#11=IFCRELAGGREGATES('{guid(11)}',$,$,$,#1,(#9));"]
  made = []
  for k, (name, (x, y, z), (w, d, h), *rest) in enumerate(boxes):
    n = 20 * (k + 1)
    (a, b), kind = rest[0] if rest else (1.0, 0.0), rest[1] if len(rest) > 1 else "IFCWALL"
    made.append(f"#{n + 10}")
    lines += [
        f"#{n}=IFCCARTESIANPOINT(({x:.1f},{y:.1f},{z:.1f}));", f"#{n + 1}=IFCDIRECTION(({a},{b},0.));", f"#{n + 2}=IFCAXIS2PLACEMENT3D(#{n},#3,#{n + 1});",
        f"#{n + 3}=IFCLOCALPLACEMENT(#10,#{n + 2});",
        f"#{n + 4}=IFCCARTESIANPOINTLIST2D(((0.,0.),({w:.1f},0.),({w:.1f},{d:.1f}),(0.,{d:.1f}),(0.,0.)));", f"#{n + 5}=IFCINDEXEDPOLYCURVE(#{n + 4},$,.F.);",
        f"#{n + 6}=IFCARBITRARYCLOSEDPROFILEDEF(.AREA.,$,#{n + 5});", f"#{n + 7}=IFCEXTRUDEDAREASOLID(#{n + 6},#5,#3,{h:.1f});",
        f"#{n + 8}=IFCSHAPEREPRESENTATION(#6,'Body','SweptSolid',(#{n + 7}));", f"#{n + 9}=IFCPRODUCTDEFINITIONSHAPE($,$,(#{n + 8}));",
        f"#{n + 10}={kind}('{guid(1000 + n)}',$,'{name}',$,$,#{n + 3},#{n + 9},$,$);"]
  lines.append(f"#12=IFCRELCONTAINEDINSPATIALSTRUCTURE('{guid(12)}',$,$,$,({','.join(made)}),#9);")
  return ("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION((''),'2;1');\nFILE_NAME('m.ifc','2026-01-01T00:00:00',(''),(''),'','','');\n"
          f"FILE_SCHEMA(('{schema}'));\nENDSEC;\nDATA;\n" + "\n".join(lines) + f"\n{more}ENDSEC;\nEND-ISO-10303-21;\n")


APART = walls(("A", (0, 0, 0), WALL), ("B", (2000, 0, 0), WALL))
NESTED = APART.replace(OUTLINE, f"({OUTLINE})")  # each list of points one level too deep


class FormTest(unittest.TestCase):
  """The form of a STEP file, which needs no library."""

  def faults(self, text, name="/app/output/model.ifc"):
    return forge.file_problems(name, text.encode(), set())

  def test_a_right_file_has_no_fault(self):
    for text in (APART, APART.replace("'A'", "'It''s wall #999 (a; b)'"), APART.replace("DATA;\n", "DATA;\n/* it's #5=X( */\n"), "\ufeff" + APART,
                 APART.replace("DATA;\n", "DATA;\n#900=(NAMED_UNIT(*)SI_UNIT($,.METRE.)LENGTH_UNIT());\n"), APART.replace("\n", "\r\n"),
                 APART.replace("'A'", "'a name that goes on\nin the next line'")):
      self.assertEqual(self.faults(text), [])
      self.assertEqual(self.faults(text, "/app/part.STEP"), [])

  def test_each_fault_is_told_with_its_line(self):
    for change, said in (
        (("3000.0);", "3000.0));"), "brackets that do not pair: line 26 (1 too many closed), line 37 (1 too many closed)"),
        (("(0.,0.)));", "(0.,0.));"), "brackets that do not pair: line 23 (1 too many opened), line 34 (1 too many opened)"),
        (("#10,#22)", "#10,#999)"), "a reference to an instance that is not there: line 22 (#999)"),
        (("#41=", "#21="), "a number that another instance has already: line 31 (#21)"),
        (("'A'", "'A"), "in line 29 a quote is not closed"),
        (("DATA;\n", "DATA;\nfoo;\n"), "no instance of the form #1=NAME(...);: line 8"),
        (("$,$);\n#40", "$,$)\n#40"), "no ; between two instances: line 29"),
        (("END-ISO-10303-21;", ""), "the file does not end with END-ISO-10303-21;, so it is cut off or not finished")):
      faults = self.faults(APART.replace(*change))
      self.assertIn(said, faults, change)
      self.assertFalse(forge.broken(faults), "some programs open it all the same, so nothing may write over it")

  def test_text_that_is_no_step_file_at_all(self):
    for text in ("hello", "ISO-10303-21;\nHEADER;\nENDSEC;\n", "solid part\nendsolid"):
      self.assertTrue(forge.broken(self.faults(text)), text)

  def test_many_faults_take_no_time(self):
    began = time.monotonic()
    faults = self.faults(walls(*((f"W{i}", (2000 * i, 0, 0), WALL) for i in range(4000))).replace("3000.0);", "3000.0));"))
    self.assertIn("and 3997 more", faults[0])
    self.assertLess(time.monotonic() - began, 5)


@needs_library
class LookTest(unittest.TestCase):

  def look(self, text, **more):
    return asyncio.run(bim.look(text.encode(), **more))

  def test_a_right_model_has_a_size_and_no_fault(self):
    report = self.look(APART)
    self.assertEqual((report.faults, report.overlaps, report.error), ([], [], ""))
    self.assertEqual(report.about, "2 elements with a shape (2 IfcWall), together 3 x 0.2 x 3 m, from z = 0 to 3 m")

  def test_the_whole_of_what_is_wrong_with_lists_nested_too_deep(self):
    report = self.look(NESTED)
    self.assertEqual(report.about, "0 of 2 elements with a body have a shape")
    told = "\n".join(report.faults)
    for said in ("no shape can be built for 2 of 2 elements with a body, so a program shows nothing there: IfcWall A, IfcWall B",
                 "IfcCartesianPointList2D.CoordList is required, and it is empty or could not be read (the schema wants list [1:?] of list [2:2] of",
                 "#24=IFCCARTESIANPOINTLIST2D((((0.,0.),(1000.0,0.)", "(2 such places)"):
      self.assertIn(said, told)

  def test_values_that_break_the_schema(self):
    for change, said in (((f"IFCWALL('{guid(1020)}'", f"IFCWALL('_{guid(1020)[1:]}'"), "GlobalId is not valid: Guid first character must be either a 0, 1, 2, or 3"),
                         (("3000.0)", "3000)"), "IfcExtrudedAreaSolid.Depth is not valid with the value 3000 (the schema wants IfcPositiveLengthMeasure, a real"),
                         ((",#3,3000.0)", ",#3)"), "Expected 4 attribute values, found 3 for instance #27"),
                         ((".METRE.", ".METER."), "An enumeration literal 'METER' is not valid for type 'IfcSIUnitName', in line 15"),
                         (("IFCARBITRARYCLOSEDPROFILEDEF", "IFCCLOSEDPROFILE"), "Entity with name 'IFCCLOSEDPROFILE' not found in schema 'IFC4', in line 25"),
                         ((guid(1040), guid(1020)), "The attribute GlobalId should be unique")):
      self.assertIn(said, "\n".join(self.look(APART.replace(*change)).faults), change)

  def test_shapes_that_cannot_be_built_say_why(self):
    for change, said in (((",#3,3000.0)", ",#3,0.0)"), "Non-positive extrusion height encountered for: #27=IfcExtrudedAreaSolid(#26,#5,#3,0.)"),
                         ((OUTLINE, "((0.,0.),(1000.0,200.0),(1000.0,0.0),(0.,200.0),(0.,0.))"), "an outline crosses itself: IfcWall A"),
                         ((OUTLINE, "((0.,0.),(1000.0,0.))"), "an outline has no area: too few points, or all of them on one line: IfcWall A")):
      self.assertIn(said, "\n".join(self.look(APART.replace(*change)).faults), change)

  def test_solids_that_run_into_each_other(self):
    corner = (0.70710678, 0.70710678)  # its length points to the upper right
    for boxes, said in (
        ([("A", (0, 0, 0), WALL), ("B", (1000, 0, 0), WALL)], []),  # they touch
        ([("A", (0, 0, 0), WALL), ("B", (999.5, 0, 0), WALL)], []),  # half a millimetre is rounding
        ([("A", (0, 0, 0), WALL), ("B", (900, 0, 0), WALL)], ["1 pair of IfcWall: A and B by 100 mm"]),
        ([("A", (0, 0, 0), WALL), ("B", (900, 0, 0), WALL), ("C", (0, 0, -300), (2000, 200, 310), (1.0, 0.0), "IFCSLAB")],
         ["2 pairs of IfcSlab and IfcWall: C and A by 10 mm, C and B by 10 mm", "1 pair of IfcWall: A and B by 100 mm"]),
        ([("A", (0, 0, 0), (1000, 1000, 100)), ("B", (1400, 693, 0), (1000, 1000, 100), corner)], []),  # only their boxes meet
        ([("A", (0, 0, 0), (1000, 1000, 100)), ("B", (1200, 493, 0), (1000, 1000, 100), corner)], ["1 pair of IfcWall: A and B by 100 mm"]),
    ):
      got = self.look(walls(*boxes)).overlaps
      self.assertEqual(len(got), len(said), (boxes, got))
      for line, start in zip(got, said):
        self.assertTrue(line.startswith(start), (line, start))

  def test_a_part_may_lie_in_its_whole_and_a_window_in_its_wall(self):
    two = walls(("A", (0, 0, 0), WALL), ("B", (100, 0, 500), (500, 200, 500)))
    self.assertEqual(len(self.look(two).overlaps), 1)
    self.assertEqual(self.look(two.replace("ENDSEC;\nEND-", f"#900=IFCRELAGGREGATES('{guid(900)}',$,$,$,#30,(#50));\nENDSEC;\nEND-")).overlaps, [])
    window = two.replace("IFCWALL('" + guid(1040), "IFCWINDOW('" + guid(1040)).replace("#49,$,$);", "#49,$,$,$,$,$,$);")
    more = (f"#901=IFCOPENINGELEMENT('{guid(901)}',$,'O',$,$,#43,#49,$,$);\n#902=IFCRELVOIDSELEMENT('{guid(902)}',$,$,$,#30,#901);\n"
            f"#903=IFCRELFILLSELEMENT('{guid(903)}',$,$,$,#901,#50);\n")
    self.assertEqual(len(self.look(window).overlaps), 1)
    self.assertEqual(self.look(window.replace("ENDSEC;\nEND-", more + "ENDSEC;\nEND-")).overlaps, [])

  def test_a_file_that_is_no_model(self):
    report = self.look("hello")
    self.assertIn("IfcOpenShell cannot open it", report.faults[0])
    self.assertEqual(self.look(walls()).about, "no element in it has a body")

  def test_each_version_is_opened_once(self):
    text = APART.replace("'A'", "'opened once'")
    first = self.look(text)
    with mock.patch.object(asyncio, "create_subprocess_exec", side_effect=AssertionError("opened again")):
      self.assertIs(self.look(text), first)
      self.assertIs(self.look(text, seconds=0), first)
      self.assertTrue(self.look(APART.replace("'A'", "'too late'"), seconds=2).error)
    self.assertFalse(self.look(APART.replace("'A'", "'too late'")).error, "the look that had no time is made up for")

  def test_what_was_found_before_the_time_was_up_counts(self):
    async def late(module, args, folder, seconds):
      with open(args[1], "w", encoding="utf-8") as f:
        f.write('{"about": "9 elements"}\n{"faults": ["one"]}\n{"faults": ["cut o')
    with mock.patch.object(apart, "run", late):
      report = self.look(APART.replace("'A'", "'late'"))
    self.assertEqual((report.about, report.faults), ("9 elements", ["one"]))
    self.assertIn("took longer", report.error)

  def test_the_library_is_proved_at_the_start(self):
    self.assertEqual(asyncio.run(bim.proved()), "ok")


READ = ["cat inputs/soil_report.txt", "cat inputs/survey_log.txt"]  # the made-up record of RunTest


def model_file(text):
  return [save("output/model.ifc", text)]


@needs_library
class AgentTest(RunTest):

  def reports(self):
    """The reports that came with the results of commands, in order."""
    last = self.model.bodies[-1]["messages"]
    return [m["content"][m["content"].index("[harness] model.ifc"):] for m in last if m["role"] == "tool" and "[harness] model.ifc" in m["content"]]

  def looks_at_models(self):
    return [e for e in rig.rescue_check.events("ifc") if e["at"] == "command"]

  def test_the_report_comes_with_the_command_that_changed_the_model(self):
    final = self.play(READ, model_file(NESTED), ["ls output"], model_file(APART), model_file(APART.replace("'P'", "'Q'")),
                      "The model of both walls is saved.", task=TASK)
    first, second = self.reports()
    self.assertIn("no shape can be built for 2 of 2 elements", first)
    self.assertIn("2 elements with a shape (2 IfcWall), together 3 x 0.2 x 3 m", second)
    self.assertNotIn("Not right in it", second)
    self.assertEqual([e["told"] for e in self.looks_at_models()], [True, True, False])
    self.assertEqual([e["opens"] for e in rig.rescue_check.events("ifc") if e["at"] == "start"], ["ok"])
    self.assertEqual((final, self.notes()), ("The model of both walls is saved.", []))

  def test_a_model_that_shows_nothing_is_sent_back(self):
    final = self.play(READ, model_file(NESTED), "The model is saved.", model_file(APART), "The model is corrected.", task=TASK)
    [note] = self.notes()
    self.assertIn("model.ifc has this problem: ", note)
    self.assertIn("no shape can be built for 2 of 2 elements", note)
    self.assertEqual(final, "The model is corrected.")

  def test_what_is_still_wrong_is_said_at_the_end(self):
    final = self.play(READ, model_file(NESTED), "The model is saved.", ["true"], "It is right as it is.", task=TASK)
    self.assertIn("Points the harness still finds open", final)
    self.assertIn("no shape can be built for 2 of 2 elements", final)

  def test_solids_in_each_other_count_where_the_task_speaks_of_it(self):
    into = walls(("A", (0, 0, 0), WALL), ("B", (400, 0, 0), WALL))
    for task, sent in ((TASK, 0), (TASK + " No element may overlap another.", 1)):
      with self.subTest(task=task):
        self.play(READ, model_file(into), "The model is saved.", task=task)
        self.assertIn("1 pair of IfcWall: A and B by 200 mm", self.reports()[0])
        self.assertEqual(len(self.notes()), sent)
        if sent:
          self.assertIn("solids run into each other: 1 pair of IfcWall: A and B by 200 mm", self.notes()[0])

  def test_a_file_cut_off_is_told_at_once(self):
    self.play(READ, model_file(APART[:len(APART) // 2]), model_file("no model"), model_file(APART), "The model is saved.", task=TASK)
    cut, none, right = self.reports()
    self.assertIn("so it is cut off or not finished", cut)
    self.assertIn("not a valid STEP file", none)
    self.assertNotIn("Not right in it", right)

  def test_check_deliverables_says_it_too(self):
    ask = lambda body: gateway(body, {"tool_calls": [{"id": "c0", "type": "function", "function": {
        "name": "check_deliverables", "arguments": "{}"}}]}, finish="tool_calls")
    self.play(READ, model_file(NESTED), ask, "The model is saved.", task=TASK)
    [said] = {m["content"] for m in self.model.bodies[-1]["messages"] if m["role"] == "tool" and m["content"].startswith("CHECK:")}
    self.assertIn("no shape can be built for 2 of 2 elements", said)

  def test_a_run_goes_on_without_when_models_take_too_long_to_open(self):
    async def slow(data, seconds=0):
      del seconds
      await asyncio.sleep(0.4)
      return bim.Report(about=f"{len(data)} bytes")
    with mock.patch.object(bim, "look", slow):
      self.play(READ, model_file(APART), model_file(APART + "\n\n"), model_file(APART + "\n\n\n"), "The model is saved.", task=TASK,
                MODELS_SHARE=0.0005)
    self.assertEqual(len(self.looks_at_models()), 2, "0.8 s are more than 0.05 percent of 1200 s")

  def test_a_look_that_fails_costs_nothing_but_itself(self):
    with mock.patch.object(bim, "look", side_effect=OSError("no space left")):
      final = self.play(READ, model_file(APART), "The model is saved.", task=TASK)
    self.assertEqual(final, "The model is saved.")
    self.assertIn("no space left", self.looks_at_models()[0]["error"])


if __name__ == "__main__":
  unittest.main()
