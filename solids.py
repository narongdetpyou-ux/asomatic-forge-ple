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
AT_ONCE = 200_000  # pairs of an edge and a triangle
# A ray along the third axis would often meet an edge exactly; along this slanted one hardly ever.
SLANT = np.array([[1, 0, 0], [0, 1, 0], [-0.01373, -0.02911, 1]])


def directions(vectors: Any) -> Any:
  """The directions of these vectors, each once, whichever way along it they point."""
  length = np.linalg.norm(vectors, axis=1)
  units = vectors[length > 1e-9] / length[length > 1e-9, None]
  first = np.argmax(np.abs(units) > 1e-6, axis=1)
  units = units * np.sign(units[np.arange(len(units)), first])[:, None]
  return units[np.unique(np.round(units, 6), axis=0, return_index=True)[1]]


class Solid:
  """One closed surface: its points in metres, and three of them for each triangle."""

  def __init__(self, points: Any, faces: Any):
    self.points, self.faces = points, faces
    self.low, self.high = points.min(0), points.max(0)

  @functools.cached_property
  def _form(self) -> tuple[Any, Any, bool, float]:
    """(its triangles that have an area, the normal of each that points out of it,
    whether the surface is closed, its volume)."""
    triangles = self.points[self.faces]
    a, b, c = (triangles[:, k] - self.low for k in range(3))
    areas = np.cross(b - a, c - a)
    size, volume = np.linalg.norm(areas, axis=1), np.einsum("ij,ij->", a, np.cross(b, c)) / 6
    real = size > 1e-12
    normals = areas[real] / size[real, None] * (1 if volume > 0 else -1)
    return self.faces[real], normals, bool(np.linalg.norm(areas.sum(0)) <= 1e-4 * size.sum()), abs(volume)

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

  def holds(self, points: Any) -> Any:
    """Which of these points lie in it: a ray from there leaves it an odd number of times."""
    a, b, c = (self.points[self._form[0][:, k]] @ SLANT for k in range(3))
    points = points @ SLANT
    area = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    a, b, c, area = (x[np.abs(area) > 1e-15] for x in (a, b, c, area))
    dx, dy = points[:, :1] - c[:, 0], points[:, 1:2] - c[:, 1]
    u = ((b[:, 1] - c[:, 1]) * dx + (c[:, 0] - b[:, 0]) * dy) / area
    v = ((c[:, 1] - a[:, 1]) * dx + (a[:, 0] - c[:, 0]) * dy) / area
    ahead = u * a[:, 2] + v * b[:, 2] + (1 - u - v) * c[:, 2] > points[:, 2:]
    return ((u >= 0) & (v >= 0) & (u + v <= 1) & ahead).sum(1) % 2 == 1

  def cuts(self, starts: Any, ways: Any, until: float) -> tuple[Any, Any]:
    """Where the lines from `starts` along `ways` pass through its surface: the
    number of each such line, and how far along it, from 0 to 1."""
    low, high = np.minimum(starts, starts + ways).min(0), np.maximum(starts, starts + ways).max(0)
    corners = self.points[self._form[0]]
    a, b, c = corners[((corners.min(1) <= high) & (corners.max(1) >= low)).all(1)].transpose(1, 0, 2)
    lines, places, step = [np.zeros(0, int)], [np.zeros(0)], max(1, AT_ONCE // max(1, len(a)))
    for n in range(0, len(starts), step):
      if time.monotonic() > until:
        raise TimeoutError
      way, start = ways[n:n + step, None], starts[n:n + step, None]
      p, q = np.cross(way, c - a), np.cross(start - a, b - a)
      with np.errstate(divide="ignore", invalid="ignore"):
        whole = 1 / np.einsum("ijk,jk->ij", p, b - a)
        u = np.einsum("ijk,ijk->ij", start - a, p) * whole
        v = np.einsum("ijk,ijk->ij", np.broadcast_to(way, q.shape), q) * whole
        t = np.einsum("jk,ijk->ij", c - a, q) * whole
        hit = np.isfinite(whole) & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1 + 1e-9) & (t > 0) & (t < 1)
      lines.append(np.nonzero(hit)[0] + n)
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
    for n in range(0, len(middles), 1000):
      held = np.nonzero(other.holds(middles[n:n + 1000]))[0]
      if len(held):
        return middles[n + held[0]]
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
  for some in axes:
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
