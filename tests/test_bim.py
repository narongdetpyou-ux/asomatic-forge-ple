# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Building models among the deliverables: the form of the file (forge.step_faults),
what a program finds in it (bim.py), and when the agent hears of it. In the dev run
of 22 Dec 2026 a model without a single shape and one with 60 pairs of racks inside
each other were handed in as finished. Made-up walls, a scripted model, loopback only."""

import asyncio
import importlib.util
import itertools
import json
import os
import random
import tempfile
import time
import tracemalloc
import unittest
from unittest import mock

import rig
from test_blank_answers import gateway
from test_evidence_run import RunTest, save

import apart  # pylint: disable=g-bad-import-order
import bim  # pylint: disable=g-bad-import-order
import forge  # pylint: disable=g-bad-import-order
import harness  # pylint: disable=g-bad-import-order

setUpModule = rig.small_files

INSTALLED = bool(importlib.util.find_spec("ifcopenshell") and importlib.util.find_spec("numpy"))
if not INSTALLED and os.environ.get("PLE_KIT"):
  raise ImportError("requirements.txt has ifcopenshell and numpy")
needs_library = unittest.skipUnless(INSTALLED, "not installed: ifcopenshell")

WALL = (1000, 200, 3000)  # length, width, height in millimetres
TASK = "Build the model of the two walls and save it as /app/output/model.ifc."
OUTLINE = "((0.,0.),(1000.0,0.),(1000.0,200.0),(0.,200.0),(0.,0.))"
RISES, FALLS = (0.70710678, 0.70710678), (0.70710678, -0.70710678)  # the length of a wall points to the upper or the lower right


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


def extended(text, *lines):
  """The model with more instances at its end."""
  return text.replace("ENDSEC;\nEND-", "\n".join(lines) + "\nENDSEC;\nEND-")


def swept(n, *points, hole="$"):
  """The instances of a pipe of 100 mm that runs through these points."""
  return (f"#{n}=IFCCARTESIANPOINTLIST3D(({','.join('(%.1f,%.1f,%.1f)' % p for p in points)}));", f"#{n + 1}=IFCINDEXEDPOLYCURVE(#{n},$,.F.);",
          f"#{n + 2}=IFCSWEPTDISKSOLID(#{n + 1},50.0,{hole},$,$);", f"#{n + 3}=IFCSHAPEREPRESENTATION(#6,'Body','AdvancedSweptSolid',(#{n + 2}));",
          f"#{n + 4}=IFCPRODUCTDEFINITIONSHAPE($,$,(#{n + 3}));", f"#{n + 5}=IFCPIPESEGMENT('{guid(n)}',$,'P{n}',$,$,#10,#{n + 4},$,$);")


APART = walls(("A", (0, 0, 0), WALL), ("B", (2000, 0, 0), WALL))
NESTED = APART.replace(OUTLINE, f"({OUTLINE})")  # each list of points one level too deep


class FormTest(unittest.TestCase):
  """The form of a STEP file, which needs no library."""

  def faults(self, text, name="/app/output/model.ifc"):
    return forge.file_problems(name, text.encode(), set())

  def test_a_right_file_has_no_fault(self):
    for text in (APART, APART.replace("'A'", "'It''s wall #999 (a; b)'"), APART.replace("DATA;\n", "DATA;\n/* it's #5=X( */\n"), "\ufeff" + APART,
                 APART.replace("DATA;\n", "DATA;\n#900=(NAMED_UNIT(*)SI_UNIT($,.METRE.)LENGTH_UNIT());\n"), APART.replace("\n", "\r\n"),
                 APART.replace("'A'", "'a name that goes on\nin the next line'"), APART + "SIGNATURE;\nMIIB+a/b==\nENDSEC;\n",
                 APART.replace("ENDSEC;\nDATA;", "ENDSEC;\nREFERENCE;\n#990=<other.ifc#wall>;\nENDSEC;\nDATA;").replace("(#30,", "(#990,#30,")):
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
        (("END-ISO-10303-21;", ""), "the file does not end with END-ISO-10303-21;, so it is cut off or not finished"),
        (("END-ISO-10303-21;\n", "END-ISO-10303-21;\n#7=X();\n"), "something follows END-ISO-10303-21; in line 44")):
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

  def test_a_long_text_in_the_file_takes_no_room(self):
    text = APART.replace("'A'", "'" + "a" * 2_000_000 + "'")
    tracemalloc.start()
    self.assertEqual(self.faults(text), [])
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    self.assertLess(peak, 20 * len(text))


@needs_library
class LookTest(unittest.TestCase):

  def look(self, text, **more):
    return asyncio.run(bim.look(text.encode(), **more))

  def test_a_right_model_has_a_size_and_no_fault(self):
    report = self.look(APART)
    self.assertEqual((report.faults, report.overlaps, report.error), ([], [], ""))
    self.assertEqual(report.about, "2 elements with a shape (2 IfcWall), together 3 x 0.2 x 3 m, from z = 0 to 3 m")
    self.assertEqual(report.parts, ["IfcWall A: x 0 to 1, y 0 to 0.2, z 0 to 3", "IfcWall B: x 2 to 3, y 0 to 0.2, z 0 to 3"])
    self.assertEqual(report.overview("a.ifc"), report.words("a.ifc") + "\nIts elements, each with the box it fills (from and to, in m):\n" + "\n".join(report.parts))
    empty = self.look(walls())
    self.assertEqual((empty.parts, empty.overview("a.ifc")), ([], empty.words("a.ifc")))

  def test_a_long_list_of_elements_has_some_of_each_class(self):
    many = [("IfcPipeSegment", f"P{n:03d}", (n, 0, 0), (n + 1, 0.1, 0.1)) for n in range(200)] + [("IfcBeam", "B", (0, 0, 3), (12.3456, 0.3, 3.5))]
    lines = bim.boxes(many)
    self.assertEqual((lines[0], lines[1], lines[60], lines[-1]), ("IfcBeam B: x 0 to 12.35, y 0 to 0.3, z 3 to 3.5", "IfcPipeSegment P000: x 0 to 1, y 0 to 0.1, z 0 to 0.1",
                                                                  "IfcPipeSegment P059: x 59 to 60, y 0 to 0.1, z 0 to 0.1", "and 140 more IfcPipeSegment"))
    self.assertEqual(bim.boxes([]), [])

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
    for boxes, said in (
        ([("A", (0, 0, 0), WALL), ("B", (1000, 0, 0), WALL)], []),  # they touch
        ([("A", (0, 0, 0), WALL), ("B", (999.5, 0, 0), WALL)], []),  # half a millimetre is rounding
        ([("A", (0, 0, 0), WALL), ("B", (900, 0, 0), WALL)], ["1 pair of IfcWall: A and B by 100 mm"]),
        ([("A", (0, 0, 0), WALL), ("B", (900, 0, 0), WALL), ("C", (0, 0, -300), (2000, 200, 310), (1.0, 0.0), "IFCSLAB")],
         ["2 pairs of IfcSlab and IfcWall: C and A by 10 mm, C and B by 10 mm", "1 pair of IfcWall: A and B by 100 mm"]),
        ([("A", (0, 0, 0), (1000, 1000, 100)), ("B", (1400, 693, 0), (1000, 1000, 100), RISES)], []),  # only their boxes meet
        ([("A", (0, 0, 0), (1000, 1000, 100)), ("B", (1200, 493, 0), (1000, 1000, 100), RISES)], ["1 pair of IfcWall: A and B by 100 mm"]),
        ([("A", (0, 0, 0), (10000, 100, 3000), RISES), ("B", (0, 7070, 0), (10000, 100, 3000), FALLS)], ["1 pair of IfcWall: A and B by 100 mm"]),
    ):
      got = self.look(walls(*boxes)).overlaps
      self.assertEqual(len(got), len(said), (boxes, got))
      for line, start in zip(got, said):
        self.assertTrue(line.startswith(start), (line, start))

  def test_a_part_may_lie_in_its_whole_and_a_window_in_its_wall(self):
    two = walls(("A", (0, 0, 0), WALL), ("B", (100, 0, 500), (500, 200, 500)))
    self.assertEqual(len(self.look(two).overlaps), 1)
    self.assertEqual(self.look(extended(two, f"#900=IFCRELAGGREGATES('{guid(900)}',$,$,$,#30,(#50));")).overlaps, [])
    window = two.replace("IFCWALL('" + guid(1040), "IFCWINDOW('" + guid(1040)).replace("#49,$,$);", "#49,$,$,$,$,$,$);")
    more = (f"#901=IFCOPENINGELEMENT('{guid(901)}',$,'O',$,$,#43,#49,$,$);", f"#902=IFCRELVOIDSELEMENT('{guid(902)}',$,$,$,#30,#901);",
            f"#903=IFCRELFILLSELEMENT('{guid(903)}',$,$,$,#901,#50);")
    self.assertEqual(len(self.look(window).overlaps), 1)
    self.assertEqual(self.look(extended(window, *more)).overlaps, [])

  def test_a_covering_counts_like_other_solids(self):
    """A column through a roof panel was called free of clashes: a live run scored 0."""
    cover = lambda kind: walls(("A", (0, 0, 0), WALL), ("B", (100, 0, 500), (500, 200, 500))).replace(
        "IFCWALL('" + guid(1040), "IFCCOVERING('" + guid(1040)).replace("#49,$,$);", f"#49,$,{kind});")
    for kind, pairs in (("$", 1), (".CEILING.", 1), (".ROOFING.", 1), (".INSULATION.", 0), (".SLEEVING.", 0)):
      with self.subTest(kind):
        self.assertEqual(self.look(cover(kind)).overlaps, ["1 pair of IfcCovering and IfcWall: B and A by 200 mm"] * pairs)
    typed = (f"#900=IFCCOVERINGTYPE('{guid(900)}',$,'T',$,$,$,$,$,$,.INSULATION.);", f"#901=IFCRELDEFINESBYTYPE('{guid(901)}',$,$,$,(#50),#900);")
    self.assertEqual(self.look(extended(cover("$"), *typed)).overlaps, [])
    self.assertEqual(self.look(extended(cover(".CLADDING."), f"#900=IFCRELCOVERSBLDGELEMENTS('{guid(900)}',$,$,$,#30,(#50));")).overlaps, [],
                     "it was made for that wall")
    parts = (f"#910=IFCROOF('{guid(910)}',$,'R',$,$,$,$,$,$);", f"#911=IFCRELAGGREGATES('{guid(911)}',$,$,$,#910,(#30,#50));", f"#920=IFCSLAB('{guid(920)}',$,'S',$,$,$,$,$,$);")
    self.assertEqual(self.look(extended(cover(".ROOFING."), *parts, f"#921=IFCRELCOVERSBLDGELEMENTS('{guid(921)}',$,$,$,#920,(#50));")).overlaps, [],
                     "a part of the same roof, whatever it covers")

  def test_pipes_are_compared_too(self):
    wall = walls(("A", (0, 0, 0), WALL))
    report = self.look(extended(wall, *swept(900, (500, -1000, 1000), (500, 1000, 1000)),
                                *swept(910, (500, -1000, 1800), (500, 1000, 2800), (3000, 1000, 2800)),
                                *swept(920, (500, 300, 1500), (500, 1000, 1500), (3000, 1000, 1500), hole=40.0)))
    self.assertEqual((report.error, report.cut, len(report.overlaps)), ("", 0, 1), report)
    self.assertRegex(report.overlaps[0], r"^2 pairs of IfcPipeSegment and IfcWall: P900 and A by \d+ mm, P910 and A near \(0\.\d+, 0\.\d+, 2\.\d+\) m$")

  def test_a_surface_with_a_hole_is_said_to_be_left_out(self):
    corners = "".join(f"#{901 + i}=IFCCARTESIANPOINT(({x}.,{y}.,{z}.));" for i, (z, y, x) in enumerate(itertools.product((0, 900), repeat=3)))
    sides = ((0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2))  # one is missing
    loops = "".join(f"#{910 + i}=IFCPOLYLOOP(({','.join(f'#{901 + p}' for p in side)}));#{920 + i}=IFCFACEOUTERBOUND(#{910 + i},.T.);#{930 + i}=IFCFACE((#{920 + i}));"
                    for i, side in enumerate(sides))
    shell = f"#940=IFCOPENSHELL(({','.join(f'#{930 + i}' for i in range(5))}));#941=IFCSHELLBASEDSURFACEMODEL((#940));"
    body = f"#942=IFCSHAPEREPRESENTATION(#6,'Body','SurfaceModel',(#941));#943=IFCPRODUCTDEFINITIONSHAPE($,$,(#942));#944=IFCWALL('{guid(944)}',$,'O',$,$,#10,#943,$,$);"
    report = self.look(extended(walls(("A", (0, 0, 0), WALL)), corners, loops, shell, body))
    self.assertEqual(report.overlaps, [])
    self.assertIn("; the surface of IfcWall O is not closed, so it was not compared with what is next to it", report.about)

  def test_the_parts_of_a_curtain_wall_may_share_space_and_those_of_a_group_may_not(self):
    parts = walls(("A", (0, 0, 0), WALL), ("B", (400, 0, 0), WALL))
    for kind, pairs in (("IFCCURTAINWALL('%s',$,'W',$,$,#10,$,$,$);", 0), ("IFCELEMENTASSEMBLY('%s',$,'G',$,$,#10,$,$,$,$);", 1)):
      whole = extended(parts, "#900=" + kind % guid(900), f"#901=IFCRELAGGREGATES('{guid(901)}',$,$,$,#900,(#30,#50));")
      self.assertEqual(len(self.look(whole).overlaps), pairs, kind)

  def test_an_empty_relation_hides_nothing(self):
    into = walls(("A", (0, 0, 0), WALL), ("B", (400, 0, 0), WALL))
    report = self.look(extended(into, f"#900=IFCRELNESTS('{guid(900)}',$,$,$,$,(#30));", f"#901=IFCRELFILLSELEMENT('{guid(901)}',$,$,$,$,$);"))
    self.assertEqual((report.overlaps, report.error), (["1 pair of IfcWall: A and B by 200 mm"], ""))
    self.assertIn("IfcRelNests.RelatingObject is required, and it is empty", "\n".join(report.faults))

  def test_a_step_that_fails_leaves_the_others(self):
    said = {"about": "", "faults": [], "error": ""}
    say = lambda **found: said.update({k: said[k] + v for k, v in found.items() if k in said})
    with tempfile.TemporaryDirectory() as folder, mock.patch.object(bim, "overlaps", side_effect=ValueError("odd")):
      with open(os.path.join(folder, "m.ifc"), "w", encoding="utf-8") as f:
        f.write(APART.replace(guid(1020), "_" + guid(1020)[1:]))
      bim.examine(f.name, time.monotonic() + 20, say)
    self.assertIn("2 elements with a shape", said["about"])
    self.assertIn("GlobalId is not valid", said["faults"][0])
    self.assertEqual(said["error"], "whether solids run into each other (ValueError: odd)")

  def test_a_large_file_with_faults_is_read_to_the_end(self):
    report = self.look(APART.replace("3000.0)", "3000)").replace("DATA;\n", "DATA;\n" + "\n" * 80_000))
    self.assertIn("IfcExtrudedAreaSolid.Depth is not valid with the value 3000", "\n".join(report.faults))
    self.assertEqual(report.error, "")

  def test_what_there_was_no_time_for_is_said(self):
    import ifcopenshell  # pylint: disable=g-import-not-at-top
    model, shapes, said = ifcopenshell.file.from_string(walls(("A", (0, 0, 0), WALL), ("B", (400, 0, 0), WALL))), {}, []
    bim.build(model, shapes, time.monotonic() + 20, lambda **found: said.append(found))
    self.assertEqual((len(bim.overlaps(model, shapes, time.monotonic() + 20)[0]), bim.overlaps(model, shapes, 0.0)), (1, ([], [], False)))
    with mock.patch("solids.meet", side_effect=MemoryError):
      self.assertEqual(bim.overlaps(model, shapes, time.monotonic() + 20), ([], [], False))
    bim.build(model, {}, 0.0, lambda **found: said.append(found))
    self.assertEqual(said[-2], {"about": "0 of 2 elements with a body have a shape; there was no time to build the others", "cut": 1, "count": 0})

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
    text = APART.replace("'A'", "'late'")
    with self.ended('{"begun": 1}\n{"about": "9 elements"}\n{"faults": ["one"]}\n{"faults": ["cut o', None, 6.0):
      report = self.look(text, seconds=6)
    self.assertEqual((report.about, report.faults, report.error), ("9 elements", ["one"], "it took longer than 6 s"))
    self.assertIn("Not all of it was checked: it took longer than 6 s. That can be a limit of the harness", report.words("m.ifc"))
    with self.ended('{"begun": 1}\n', None, bim.SECONDS):
      full = self.look(text)
      self.assertIn("nothing could be found out about it.", full.words("m.ifc"))
    self.assertIs(self.look(text), full, "a look that had all the time is not made again, one that had little is")
    text = APART.replace("'A'", "'cut short'")
    with self.ended('{"begun": 1}\n{"about": "1 element", "cut": 1}\n', b"done\n", 6.0):
      self.assertEqual(self.look(text, seconds=6).about, "1 element")
    self.assertIn("2 elements with a shape", self.look(text).about, "nor does it count as known when it ended by itself without a part")

  def ended(self, wrote, said, had):
    """As if the process that opens a model had had so many seconds and written and printed this."""
    async def run(module, args, *rest):
      del module, rest
      with open(args[1], "w", encoding="utf-8") as f:
        f.write(wrote)
      return said, had
    return mock.patch.object(apart, "run", run)

  def test_a_file_that_crashes_the_program_is_told(self):
    with self.ended('{"begun": 1}\n', b"", 1.0):
      report = self.look(APART.replace("'A'", "'crash'"))
    self.assertIn("- the program that opens it crashes on it", report.words("m.ifc"))
    with self.ended('{"error": "this harness cannot open models here (no library)"}\n', b"done\n", 1.0):
      self.assertEqual(self.look(APART.replace("'A'", "'none'")).words("m.ifc"), "", "the agent can do nothing about it")

  def test_the_wait_for_a_turn_is_part_of_the_time(self):
    async def wait():
      async with apart._turns:
        began = time.monotonic()
        return await apart.run("bim", [], ".", 0.5, 0.2), time.monotonic() - began
    result, took = asyncio.run(wait())
    self.assertEqual(result, (None, 0.0))
    self.assertLess(took, 0.5)

  def test_the_library_is_proved_at_the_start(self):
    self.assertEqual(asyncio.run(bim.proved()), "ok")


READ = ["cat inputs/soil_report.txt", "cat inputs/survey_log.txt"]  # the made-up record of RunTest


def model_file(text):
  return [save("output/model.ifc", text)]


@needs_library
class AgentTest(RunTest):

  CHECK = staticmethod(lambda body: gateway(body, {"tool_calls": [{"id": "c0", "type": "function", "function": {
      "name": "check_deliverables", "arguments": "{}"}}]}, finish="tool_calls"))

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

  def test_the_model_that_a_program_makes_is_looked_at_though_nobody_named_it(self):
    task = "Write the program /app/output/build_walls.py. It builds the IFC4 model of the two walls and saves it to the path that it is given."
    run = "python3 output/build_walls.py output/model.ifc"
    makes = lambda text: [save("output/build_walls.py", f"import sys\nopen(sys.argv[1], 'w').write({text!r})\n"), run]
    final = self.play(READ, makes(NESTED), "The program is saved.", makes(APART), "The program is corrected.", task=task)
    first, second = self.reports()
    self.assertIn("no shape can be built for 2 of 2 elements", first)
    self.assertIn("2 elements with a shape (2 IfcWall), together 3 x 0.2 x 3 m", second)
    [note] = self.notes()
    self.assertIn("model.ifc has this problem: ", note)
    self.assertEqual(final, "The program is corrected.")
    for more, about in ((["rm output/model.ifc"], task), ([], task.replace("IFC4 model", "drawing"))):  # tried and removed, and a task that speaks of no such model
      with self.subTest(about):
        rig.rescue_check.EVENTS.clear()
        self.assertEqual(self.play(READ, makes(APART) + more, "The program is saved.", task=about), "The program is saved.")
        self.assertEqual((len(self.looks_at_models()), rig.rescue_check.events("unfinished"), self.notes()), (len(more), [], []))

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

  def test_the_second_reader_gets_the_elements_in_place_of_the_lines(self):
    asked, says = [], "IfcWall A: x 0 to 1, y 0 to 0.2, z 0 to 3"

    def aside(body):
      asked.append(body["messages"][-1]["content"])
      return gateway(body, {"content": json.dumps({"points": [{"file": "output/model.ifc", "says": says, "source": "the task", "needs": "Build the model of the two walls and save it as", "verdict": "wrong",
                                                              "problem": "Wall A is 3 m high.", "fix": "Make it 4 m."}], "rules": []})})
    self.play(READ, model_file(APART), "The model is saved.", ["true"], "It is right as it is.", task=TASK, SECOND_READER=True, aside=aside)
    [prompt] = asked
    self.assertIn(says, prompt)
    self.assertNotIn("IFCWALL", prompt)
    told = [m["content"] for m in self.model.bodies[-1]["messages"] if m["role"] == "user"][1:]
    self.assertIn("Wall A is 3 m high.", "\n".join(told), "its quote is looked up in the report")
    asked.clear()
    self.play(READ, model_file(APART), self.CHECK, model_file("no model at all"), "The model is saved.", ["true"], "It is right as it is.",
              task=TASK, SECOND_READER=True, aside=aside)
    self.assertNotIn("each with the box it fills", asked[0], "not what was found in the version before")

  def test_the_second_reader_waits_for_a_model_with_something_in_it(self):
    """In a live run it read a model without a single body, a minute before the first real one."""
    asked = []

    def aside(body):
      asked.append(body["messages"][-1]["content"])
      return gateway(body, {"content": json.dumps({"points": [], "rules": []})})
    with mock.patch.object(bim, "FEW", 2):  # switched off in this module: here two walls are a model, and one is not
      self.play(READ, model_file(walls(("A", (0, 0, 0), WALL))), ["ls output"], model_file(APART), ["ls output"], "The model is saved.",
                task=TASK, SECOND_READER=True, READER_AT=0.0, aside=aside)
      [prompt] = asked
      self.assertRegex(prompt, "2 IfcWall")
      asked.clear()
      with mock.patch.object(harness.Agent, "used", lambda _: 0.41):  # of the time from 0 to 0.8, half is over
        self.play(READ, model_file(walls(("A", (0, 0, 0), WALL))), ["ls output"], "The model is saved.", task=TASK, SECOND_READER=True, READER_AT=0.0, aside=aside)
      self.assertRegex(asked[0], "1 IfcWall", "it does not wait for ever")
    self.assertEqual([e["at"] for e in rig.rescue_check.events("reader")], ["run"] * 2, "while the agent is at work")

  def test_a_file_cut_off_is_told_at_once(self):
    self.play(READ, model_file(APART[:len(APART) // 2]), model_file("no model"), model_file(APART), "The model is saved.", task=TASK)
    cut, none, right = self.reports()
    self.assertIn("so it is cut off or not finished", cut)
    self.assertIn("not a valid STEP file", none)
    self.assertNotIn("Not right in it", right)

  def test_check_deliverables_says_it_too(self):
    self.play(READ, model_file(NESTED), self.CHECK, "The model is saved.", task=TASK)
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
