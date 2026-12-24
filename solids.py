# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Solids given by the triangles of their surface: whether two of them run into
each other by more than a rounding error.

Boxes and other convex solids are compared exactly: they are apart when there is
a direction in which their shadows do not meet, and only the directions of faces
and edges have to be tried. Of a solid with a bend, a notch or a hole the edges
are followed instead: two surfaces that cross always have an edge of one that
passes into the other.
"""

import functools
import time
from typing import Any

import numpy as np

TOLERANCE = 0.001  # metres that two solids may share
MOST_AXES = 20_000  # directions to try for two convex solids; with more, their edges are followed
SOME_AXES = 200  # for other solids, which directions can only show to be apart
AT_ONCE = 200_000  # numbers of one kind in memory, such as a triangle seen from a point
# A ray along the third axis would often meet an edge exactly; along this slanted one hardly ever.
SLANT = np.array([[1, 0, 0], [0, 1, 0], [-0.01373, -0.02911, 1]])


def batches(items: Any, each: int, until: float) -> Any:
  """The items a few at a time, so that no more than AT_ONCE numbers are held when
  each of them takes `each`. Raises TimeoutError once the time is up."""
  step = max(1, AT_ONCE // max(1, each))
  for n in range(0, len(items), step):
    if time.monotonic() > until:
      raise TimeoutError
    yield items[n:n + step]


def directions(vectors: Any) -> Any:
  """The directions of these vectors, each once, whichever way along it they point."""
  length = np.linalg.norm(vectors, axis=1)
  units = vectors[length > 1e-9] / length[length > 1e-9, None]
  first = np.argmax(np.abs(units) > 1e-6, axis=1)
  units = units * np.sign(units[np.arange(len(units)), first])[:, None]
  return units[np.unique(np.round(units, 6), axis=0, return_index=True)[1]]


def agreed(faces: Any, points: Any) -> tuple[Any, bool]:
  """(the triangles, turned so that each two neighbours have the same side out;
  whether every side of a triangle has a neighbour). IfcOpenShell 0.8.5 leaves one
  end of a swept pipe turned the wrong way."""
  sides = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)  # side k is one of triangle k // 3
  ways = sides[:, 0] < sides[:, 1]
  _, place, times = np.unique(sides.min(1) * len(points) + sides.max(1), return_inverse=True, return_counts=True)
  if (times % 2).any():
    return faces, False
  if (2 * np.bincount(place, ways) == times).all() or (times != 2).any():
    return faces, True
  one, other = np.argsort(place, kind="stable").reshape(-1, 2).T
  beside, odd = np.empty(len(sides), int), np.empty(len(sides), bool)
  beside[one], beside[other] = other // 3, one // 3
  odd[one] = odd[other] = ways[one] == ways[other]
  beside, odd = beside.reshape(-1, 3), odd.reshape(-1, 3)
  turn, seen = np.zeros(len(faces), bool), np.zeros(len(faces), bool)
  while not seen.all():  # one shell after the other, from neighbour to neighbour
    front = np.flatnonzero(~seen)[:1]
    shell = [front]
    seen[front] = True
    while len(front):
      near, turned = beside[front].ravel(), (turn[front][:, None] ^ odd[front]).ravel()
      new = ~seen[near]
      front, index = np.unique(near[new], return_index=True)
      turn[front], seen[front] = turned[new][index], True
      shell.append(front)
    shell = np.concatenate(shell)
    a, b, c = (points[faces[shell]] - points[0]).transpose(1, 0, 2)
    if (np.einsum("ij,ij->i", a, np.cross(b, c)) * np.where(turn[shell], -1, 1)).sum() < 0:
      turn[shell] ^= True
  return np.where(turn[:, None], faces[:, ::-1], faces), True


class Solid:
  """One closed surface: its points in metres, and three of them for each triangle."""

  def __init__(self, points: Any, faces: Any):
    self.points, self.faces = points, faces
    self.low, self.high = points.min(0), points.max(0)

  @functools.cached_property
  def _form(self) -> tuple[Any, Any, bool, float]:
    """(its triangles that have an area, the normal of each that points out of it,
    whether the surface is closed, its volume)."""
    faces, closed = agreed(self.faces, self.points)
    a, b, c = (self.points[faces[:, k]] - self.low for k in range(3))
    areas = np.cross(b - a, c - a)
    size, volume = np.linalg.norm(areas, axis=1), np.einsum("ij,ij->", a, np.cross(b, c)) / 6
    real = size > 1e-12
    normals = areas[real] / size[real, None] * (1 if volume > 0 else -1)
    closed = closed or bool(np.linalg.norm(areas.sum(0)) <= 1e-4 * size.sum())  # the second for triangles that share no points
    return faces[real], normals, closed, abs(volume)

  @property
  def closed(self) -> bool:
    return self._form[2]

  @functools.cached_property
  def box(self) -> bool:
    """Whether it fills the box around it."""
    return self.closed and self._form[3] > 0.999 * (self.high - self.low).prod()

  @functools.cached_property
  def convex(self) -> bool:
    """Whether no point of it lies outside the plane of any of its faces."""
    faces, normals, closed, _ = self._form
    if not closed or len(faces) * len(self.points) > 4_000_000:
      return False
    points = self.points - self.low
    return bool((points @ normals.T - np.einsum("ij,ij->i", points[faces[:, 0]], normals)).max() < 1e-5)

  @functools.cached_property
  def edges(self) -> Any:
    """The sides of its triangles, each once, as the numbers of two points."""
    return np.unique(np.sort(self._form[0][:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0)

  @functools.cached_property
  def across(self) -> Any:
    """The directions in which its faces look."""
    return directions(self._form[1])

  @functools.cached_property
  def along(self) -> Any:
    """The directions of its edges."""
    return directions(self.points[self.edges[:, 0]] - self.points[self.edges[:, 1]])

  @functools.cached_property
  def inner(self) -> Any:
    """Its points, each moved into it by the tolerance from every face that it lies on."""
    faces, normals = self._form[:2]
    corners = self.points[faces]
    ahead, back = np.roll(corners, -1, axis=1) - corners, np.roll(corners, 1, axis=1) - corners
    angles = np.arctan2(np.linalg.norm(np.cross(ahead, back), axis=2), np.einsum("ijk,ijk->ij", ahead, back))
    way = np.zeros_like(self.points)  # by the angle of each triangle at the point, so that their number does not count
    np.add.at(way, faces, angles[..., None] * normals[:, None])
    least = np.full(len(self.points), np.inf)
    np.minimum.at(least, faces, np.einsum("ijk,ik->ij", way[faces], normals))
    return self.points - TOLERANCE * way / np.maximum(least, 0.2 * np.linalg.norm(way, axis=1) + 1e-12)[:, None]

  def holds(self, points: Any, until: float) -> Any:
    """Which of these points lie in it: a ray from there leaves it an odd number of times."""
    a, b, c = ((self.points[self._form[0][:, k]] - self.low) @ SLANT for k in range(3))
    points = (points - self.low) @ SLANT
    area = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    a, b, c, area = (x[np.abs(area) > 1e-15] for x in (a, b, c, area))
    held = []
    for some in batches(points, len(area), until):
      dx, dy = some[:, :1] - c[:, 0], some[:, 1:2] - c[:, 1]
      u = ((b[:, 1] - c[:, 1]) * dx + (c[:, 0] - b[:, 0]) * dy) / area
      v = ((c[:, 1] - a[:, 1]) * dx + (a[:, 0] - c[:, 0]) * dy) / area
      ahead = u * a[:, 2] + v * b[:, 2] + (1 - u - v) * c[:, 2] > some[:, 2:]
      held.append(((u >= 0) & (v >= 0) & (u + v <= 1) & ahead).sum(1) % 2 == 1)
    return np.concatenate(held)

  def cuts(self, starts: Any, ways: Any, until: float) -> tuple[Any, Any]:
    """Where the lines from `starts` along `ways` pass through its surface: the
    number of each such line, and how far along it, from 0 to 1."""
    low, high = np.minimum(starts, starts + ways).min(0), np.maximum(starts, starts + ways).max(0)
    corners = self.points[self._form[0]]
    a, b, c = corners[((corners.min(1) <= high) & (corners.max(1) >= low)).all(1)].transpose(1, 0, 2)
    lines, places = [np.zeros(0, int)], [np.zeros(0)]
    for some in batches(np.arange(len(starts)), len(a), until):
      way, start = ways[some, None], starts[some, None]
      p, q = np.cross(way, c - a), np.cross(start - a, b - a)
      with np.errstate(divide="ignore", invalid="ignore"):
        whole = 1 / np.einsum("ijk,jk->ij", p, b - a)
        u = np.einsum("ijk,ijk->ij", start - a, p) * whole
        v = np.einsum("ijk,ijk->ij", np.broadcast_to(way, q.shape), q) * whole
        t = np.einsum("jk,ijk->ij", c - a, q) * whole
        hit = np.isfinite(whole) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 0) & (t < 1)
      lines.append(some[np.nonzero(hit)[0]])
      places.append(t[hit])
    return np.concatenate(lines), np.concatenate(places)

  def reaches_into(self, other: "Solid", until: float) -> Any:
    """The middle of the longest piece of an edge of it that lies in the other
    solid, or None. Its edges are drawn in, so that those which only touch do not count."""
    ends = self.inner[self.edges]
    ends = ends[((ends.min(1) < other.high) & (ends.max(1) > other.low)).all(1)]
    if not len(ends):
      return None
    starts, ways, every = ends[:, 0], ends[:, 1] - ends[:, 0], np.arange(len(ends))
    line, place = other.cuts(starts, ways, until)
    line, place = np.concatenate((line, every, every)), np.concatenate((place, 0.0 * every, 0.0 * every + 1))
    order = np.lexsort((place, line))
    line, place = line[order], place[order]
    length = np.diff(place) * np.linalg.norm(ways, axis=1)[line[:-1]]
    pieces = np.nonzero((line[1:] == line[:-1]) & (length > TOLERANCE))[0]
    pieces = pieces[np.argsort(-length[pieces])]
    middles = starts[line[pieces]] + ((place[pieces] + place[pieces + 1]) / 2)[:, None] * ways[line[pieces]]
    for some in batches(middles, len(other.faces), until):
      if (held := other.holds(some, until)).any():
        return some[np.argmax(held)]
    return None


def meet(one: Solid, other: Solid, until: float) -> tuple[float, Any] | None:
  """(how wide what two closed solids share is at its narrowest, a place in it),
  or None when they are apart or only touch. The width is 0.0 where it is not
  known: for solids that are not convex."""
  low, high = np.maximum(one.low, other.low), np.minimum(one.high, other.high)
  width = (high - low).min()
  if width <= TOLERANCE:
    return None
  if one.box and other.box:
    return width, (low + high) / 2
  axes = [one.across, other.across]
  if exact := one.convex and other.convex and len(one.along) * len(other.along) <= MOST_AXES:
    axes.append(directions(np.cross(one.along[:, None], other.along).reshape(-1, 3)))
  else:
    axes = [some[::1 + len(some) // SOME_AXES] for some in axes]
  for some in batches(np.concatenate(axes), len(one.points) + len(other.points), until):
    a, b = (one.points - low) @ some.T, (other.points - low) @ some.T
    width = min(width, (np.minimum(a.max(0), b.max(0)) - np.maximum(a.min(0), b.min(0))).min())
    if width <= TOLERANCE:
      return None
  if exact:
    return width, (low + high) / 2
  for a, b in ((one, other), (other, one)):
    if (place := a.reaches_into(b, until)) is not None:
      return 0.0, place
  return None
