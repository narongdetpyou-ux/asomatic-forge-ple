# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Whether two solids run into each other (solids.py), on made-up shapes: boxes, L-shaped
walls, rods and pipes, side by side, touching, crossing and one in the other."""

import importlib.util
import math
import os
import time
import tracemalloc
import unittest

import rig  # pylint: disable=unused-import

if importlib.util.find_spec("numpy"):
  import numpy as np
  import solids  # pylint: disable=g-bad-import-order
elif os.environ.get("PLE_KIT"):
  raise ImportError("requirements.txt has numpy")

BOX = ((0, 1, 2), (0, 2, 3))  # the triangles of an outline of four corners
ELL = ((0, 1, 2), (0, 2, 3), (0, 3, 4), (0, 4, 5))


def upright(outline, parts, height, turn=0.0, tilt=0.0, at=(0, 0, 0)):
  """The outline drawn up along z, tilted about x, turned about z and moved."""
  n = len(outline)
  points = np.array([(x, y, z) for z in (0.0, height) for x, y in outline], float)
  faces = [(a, c, b) for a, b, c in parts] + [(a + n, b + n, c + n) for a, b, c in parts]
  faces += [f for i in range(n) for j in [(i + 1) % n] for f in ((i, j, j + n), (i, j + n, i + n))]
  c, s, u, v = math.cos(turn), math.sin(turn), math.cos(tilt), math.sin(tilt)
  turned = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ np.array([[1, 0, 0], [0, u, -v], [0, v, u]])
  return solids.Solid(points @ turned.T + np.array(at, float), np.array(faces))


def box(w, d, h, **more):
  return upright([(0, 0), (w, 0), (w, d), (0, d)], BOX, h, **more)


def ell(w, d, thick, h, **more):
  """Two walls that meet at a corner, in one solid."""
  return upright([(0, 0), (w, 0), (w, thick), (thick, thick), (thick, d), (0, d)], ELL, h, **more)


def rod(radius, length, sides=24, **more):
  corners = [(radius * math.cos(math.tau * i / sides), radius * math.sin(math.tau * i / sides)) for i in range(sides)]
  return upright(corners, [(0, i, i + 1) for i in range(1, sides - 1)], length, **more)


def pipe(radius, bore, length, sides=24, **more):
  """A rod with a hole along it."""
  out, hole = rod(radius, length, sides, **more), rod(bore, length, sides, **more)
  n, sheath, ends = len(out.points), out.faces[-2 * sides:], []
  for i in range(sides):
    j = (i + 1) % sides
    ends += [(i, i + n, j), (j, i + n, j + n), (i + sides, j + sides, i + sides + n), (j + sides, j + sides + n, i + sides + n)]
  return solids.Solid(np.concatenate((out.points, hole.points)), np.concatenate((sheath, hole.faces[-2 * sides:][:, ::-1] + n, np.array(ends))))


@unittest.skipUnless(importlib.util.find_spec("numpy"), "not installed: numpy")
class MeetTest(unittest.TestCase):

  def meet(self, one, other):
    """What is found, asked both ways."""
    there, back = (solids.meet(a, b, time.monotonic() + 20) for a, b in ((one, other), (other, one)))
    self.assertEqual(there is None, back is None)
    return there

  def test_solids_that_are_apart_or_touch(self):
    half, flat = math.pi / 4, math.pi / 2
    for name, one, other in (
        ("side by side", box(1, 1, 1), box(1, 1, 1, at=(1, 0, 0))), ("half a millimetre", box(1, 1, 1), box(1, 1, 1, at=(0.9995, 0, 0))),
        ("both turned, side by side", box(2, 1, 1, turn=half), box(2, 1, 1, turn=half, at=(-math.sin(half), math.cos(half), 0))),
        ("in the corner of two walls", ell(4, 3, 0.2, 3), box(2, 2, 3, at=(0.2, 0.2, 0))),
        ("the same, turned", ell(4, 3, 0.2, 3, turn=half), box(2, 2, 3, turn=half, at=(0, 0.2 * math.sqrt(2), 0))),
        ("free in the corner", ell(4, 3, 0.2, 3), rod(0.05, 3, at=(2, 1, 0))), ("a rod on a slab", box(1, 1, 0.2), rod(0.05, 3, at=(0.5, 0.5, 0.2))),
        ("a rod beside a box", box(1, 1, 1), rod(0.05, 3, at=(1.052, 0.5, -1))), ("rods that pass", rod(0.05, 3), rod(0.05, 3, tilt=flat, at=(0.101, 1.5, 1.5))),
        ("a cable in a pipe", pipe(0.1, 0.09, 3), rod(0.03, 5, at=(0, 0, -1))), ("the pipe on the cable's box", pipe(0.1, 0.09, 3), box(0.12, 0.12, 5, at=(-0.06, -0.06, -1)))):
      with self.subTest(name):
        self.assertIsNone(self.meet(one, other))

  def test_convex_solids_share_a_known_width(self):
    half, flat = math.pi / 4, math.pi / 2
    for name, one, other, width in (
        ("boxes", box(1, 1, 1), box(1, 1, 1, at=(0.9, 0.5, 0)), 0.1), ("the same twice", box(1, 2, 3, turn=0.3), box(1, 2, 3, turn=0.3), 1),
        ("walls that cross", box(10, 0.1, 3, turn=half), box(10, 0.1, 3, turn=-half, at=(0, 7.07, 0)), 0.1),
        ("one in the other", box(5, 5, 5), box(1, 0.2, 1, turn=1, at=(2, 2, 2)), 0.2),
        ("rods that cross", rod(0.05, 3), rod(0.05, 3, tilt=flat, at=(0.06, 1.5, 1.5)), 0.04)):
      with self.subTest(name):
        self.assertAlmostEqual(self.meet(one, other)[0], width, places=3)

  def test_solids_with_a_corner_or_a_hole(self):
    flat = math.pi / 2
    for name, one, other in (
        ("five millimetres into the wall", ell(4, 3, 0.2, 3), box(2, 2, 3, at=(0.195, 0.2, 0))), ("the same twice", ell(4, 3, 0.2, 3), ell(4, 3, 0.2, 3)),
        ("walls of one height that cross", ell(4, 3, 0.2, 3), ell(4, 3, 0.2, 3, turn=0.5, at=(1, -1, 0))),
        ("a rod through a wall", ell(4, 3, 0.2, 3), rod(0.05, 3, tilt=flat, at=(2, 1, 1))), ("a box in a wall", ell(4, 3, 0.2, 3), box(0.05, 0.05, 0.05, at=(1, 0.1, 1))),
        ("a thick cable in a pipe", pipe(0.1, 0.09, 3), rod(0.095, 5, at=(0, 0, -1))), ("a pipe through a wall", pipe(0.1, 0.09, 3), box(2, 0.2, 2, at=(-1, -0.1, 1)))):
      with self.subTest(name):
        width, place = self.meet(one, other)
        near = place + np.random.default_rng(1).uniform(-0.003, 0.003, (2000, 3))
        held = one.holds(near, math.inf) & other.holds(near, math.inf)
        self.assertEqual((width, bool(held.any())), (0.0, True))

  def test_an_end_that_is_turned_the_wrong_way(self):
    for name, shape in (("rod", rod(0.05, 3)), ("pipe", pipe(0.1, 0.09, 3)), ("walls", ell(4, 3, 0.2, 3)), ("all of it", box(1, 1, 1))):
      flat = np.ptp(shape.points[shape.faces][:, :, 2], axis=1) == 0
      faces = np.where((flat if name != "all of it" else flat | True)[:, None] & (shape.points[shape.faces[:, 0], 2:] == 0) | (name == "all of it"),
                       shape.faces[:, ::-1], shape.faces)
      with self.subTest(name):
        odd = solids.Solid(shape.points, faces)
        self.assertFalse(np.array_equal(faces, shape.faces))
        self.assertTrue(odd.closed)
        np.testing.assert_allclose(odd.inner, shape.inner, atol=1e-9)
        self.assertEqual(self.meet(odd, box(1, 1, 1, at=(-0.5, -0.5, 0.5))) is None, self.meet(shape, box(1, 1, 1, at=(-0.5, -0.5, 0.5))) is None)

  def test_a_surface_with_a_hole_is_not_closed(self):
    self.assertTrue(box(1, 1, 1).closed)
    self.assertFalse(solids.Solid(box(1, 1, 1).points, box(1, 1, 1).faces[1:]).closed)

  def test_large_meshes_take_little_room(self):
    one, other = rod(1, 3, sides=2500), rod(1, 3, sides=2500, at=(1.5, 1.5, 0))
    tracemalloc.start()
    self.assertIsNone(solids.meet(one, other, time.monotonic() + 20))
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    self.assertLess(peak, 200e6)

  def test_many_triangles_end_with_the_time(self):
    one, other = pipe(1, 0.9, 3, sides=1200), pipe(1, 0.9, 3, sides=1200, at=(0.5, 0, 0))
    with self.assertRaises(TimeoutError):
      solids.meet(one, other, time.monotonic())


if __name__ == "__main__":
  unittest.main()
