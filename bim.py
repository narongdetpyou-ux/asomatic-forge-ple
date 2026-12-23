# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Building models (IFC): what the program that receives one finds in it.

Two tasks of the dev run of 22 Dec 2026 wanted a model, and both scored 0 with
one that the agent had called finished. In the first each list of coordinates was
nested one level too deep, so none of its seven buildings had a shape. In the
second, delivered as free of clashes, the racks of two rows stood in each other
and a tray ran through a column. IfcOpenShell, the open library for such files,
shows either in seconds.

`look` runs in the harness and leaves the file to `main` in a process of its own
(apart.py). The agent reads the report after each command that changed a model,
and what is still wrong at the end goes into the check of the deliverables.
"""

import collections
import dataclasses
import hashlib
import json
import os
import re
import tempfile
import time
from typing import Any, Callable

import apart

TYPES = (".ifc",)
SECONDS, LEAST_SECONDS = 25, 5  # for one look: at most, and below that none begins
TOLERANCE = 0.001  # metres that two solids may share, for rounding
LINES, NAMED = 6, 3  # points of one sort that are told, and examples in each
# How a task says that no solid may run into another.
NO_CLASH = re.compile(r"\b(?:clash|overlap|interfer|collision|collid|intersect)\w*", re.I)
SOLID = re.compile(r"swept|brep|csg|clipping|tessellation|surface|solid", re.I)  # representations with a surface
# What is no solid thing, or belongs inside another one.
NO_THING = ("IfcFeatureElement", "IfcSpace", "IfcVirtualElement", "IfcGrid", "IfcAnnotation", "IfcPort", "IfcElementComponent",
            "IfcReinforcingElement", "IfcCovering")


@dataclasses.dataclass
class Report:
  """What was found in one version of a model."""

  about: str = ""  # its elements and its size
  faults: list[str] = dataclasses.field(default_factory=list)  # what cannot be read or built, or breaks the schema
  overlaps: list[str] = dataclasses.field(default_factory=list)  # solids that run into each other
  error: str = ""  # why it was not looked at, or not to the end

  def words(self, name: str) -> str:
    """The report for the agent, "" when there is none."""
    if not self.about and not self.faults:
      return ""
    lines = [f"{name}, opened with IfcOpenShell: {self.about or 'no element of it can be shown'}."]
    if self.faults:
      lines += ["Not right in it:"] + [f"- {x}" for x in self.faults]
    if self.overlaps:
      lines += ["Solids that run into each other (right only where that is meant, such as a column standing in a slab):"]
      lines += [f"- {x}" for x in self.overlaps]
    if self.faults or self.overlaps:
      lines.append("Correct the script that makes the file and run it again; you will see this report anew when it changes.")
    return "\n".join(lines)


_known: dict[str, Report] = {}  # by the content of the file


async def look(data: bytes, seconds: float = SECONDS) -> Report:
  """The report on this version of a model. One that is known already takes no time."""
  key = hashlib.sha256(data).hexdigest()
  if key in _known:
    return _known[key]
  if seconds < LEAST_SECONDS:
    return Report(error="there was no time to look at it")
  report, seconds = Report(), min(seconds, SECONDS)
  with tempfile.TemporaryDirectory(prefix="model_") as folder:
    source, target = os.path.join(folder, "model.ifc"), os.path.join(folder, "out")
    with open(source, "wb") as f:
      f.write(data)
    said = await apart.run("bim", [source, target, f"{seconds:.1f}"], folder, seconds)
    if os.path.exists(target):  # line by line, so that what was found before the time was up counts
      with open(target, encoding="utf-8") as f:
        for line in f:
          if line.endswith("\n"):
            for name, found in json.loads(line).items():
              setattr(report, name, getattr(report, name) + found)
  if said is None:
    report.error = report.error or f"it took longer than {seconds:.0f} s"
  elif not said and not report.error:
    report.error = "it could not be opened to the end"
  while len(_known) >= 64:
    del _known[next(iter(_known))]
  _known[key] = report
  return report


PROOF = b"""ISO-10303-21;
HEADER;
FILE_DESCRIPTION((''),'2;1');
FILE_NAME('','2026-01-01T00:00:00',(''),(''),'','','');
FILE_SCHEMA(('IFC4'));
ENDSEC;
DATA;
#1=IFCCARTESIANPOINT((0.,0.,0.));
#2=IFCAXIS2PLACEMENT3D(#1,$,$);
#3=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#2,$);
#4=IFCDIRECTION((0.,0.,1.));
#5=IFCRECTANGLEPROFILEDEF(.AREA.,$,$,1.,1.);
#6=IFCEXTRUDEDAREASOLID(#5,#2,#4,1.);
#7=IFCSHAPEREPRESENTATION(#3,'Body','SweptSolid',(#6));
#8=IFCPRODUCTDEFINITIONSHAPE($,$,(#7));
#9=IFCLOCALPLACEMENT($,#2);
#10=IFCWALL('0000000000000000000001',$,$,$,$,#9,#8,$,$);
ENDSEC;
END-ISO-10303-21;
"""


async def proved() -> str:
  """What opening a model of one cube says here: "ok", or what is wrong."""
  try:
    report = await look(PROOF)
  except OSError as exc:
    return str(exc)
  return report.error or ("ok" if report.about and not report.faults else "; ".join(report.faults) or "it shows nothing")


# --- the process that opens the file ---------------------------------------------


def short(text: str, limit: int) -> str:
  text = " ".join(text.split())
  return text if len(text) <= limit else text[: limit - 3] + "..."


def several(names: list[str], limit: int = NAMED) -> str:
  return ", ".join(names[:limit]) + (f" and {len(names) - limit} more" if len(names) > limit else "")


def by_kind(points: list[tuple[str, str]]) -> list[str]:
  """Points as (what is wrong, where) in one line for each kind, with the first
  place and how many there are. Names and numbers make no kind of their own."""
  kinds: dict[str, list[tuple[str, str]]] = {}
  for what, where in points:
    kinds.setdefault(re.sub(r"'[^']*'|\d+", "*", what), []).append((what, where))
  lines = [what + (f": {where}" if where else "") + (f" ({len(same)} such places)" if len(same) > 1 else "")
           for same in kinds.values() for what, where in same[:1]]
  return lines[:LINES] + ([f"{len(lines) - LINES} other kinds of faults"] if len(lines) > LINES else [])


def unread(log: str, text: bytes) -> list[str]:
  """What the library's own log says it could not read."""
  points = []
  for said in re.findall(r"^\[(?:Error|Warning)\] (?:\[[^\]\n]*\] )?(.+)$", log, re.M):
    if said.startswith(("Instance reference", "Overwriting instance")):
      continue  # forge.step_faults says so already
    if said.startswith("Aggregates of"):
      said = "a list is nested deeper than its attribute allows, or holds other values, so it was left out"
    said = re.sub(r" at offset (\d+)", lambda m: f", in line {text.count(b'\n', 0, int(m[1])) + 1}", said)
    points.append((short(said, 200), ""))
  return by_kind(points)


def unbuilt(log: str, names: dict[str, str]) -> list[tuple[str, str]]:
  """What the log says of shapes that were not built, or were built of an outline
  that crosses itself. `names` has the elements by their GlobalId."""
  points, lines = [], re.sub(r"(?m)^(\[\w+\]) \[[^\]\n]*\] ", r"\1 ", log).splitlines() + [""]
  for line, after in zip(lines, lines[1:]):
    said = re.match(r"\[(\w+)\] (?:\{(.{22})\} )?(.+?):?$", line)
    if not said:
      continue
    if "Self-intersection" in said[3]:
      points.append(("an outline crosses itself", names.get(said[2] or "", "")))
    elif "Triangulation missing" in said[3]:
      points.append(("an outline has no area: too few points, or all of them on one line", names.get(said[2] or "", "")))
    elif said[1] == "Error" and not re.search(r"Failed to|held at index|out of range|Unexpected topology", said[3]):  # no reasons
      points.append((short(said[3], 160), short(after, 110) if re.match(r"#\d+=", after) else names.get(said[2] or "", "")))
  return points


def schema_type(model: Any, attribute: str) -> str:
  """The type that the schema gives to IfcEntity.Attribute, as in "list [1:?] of list [2:2] of IfcLengthMeasure"."""
  import ifcopenshell  # pylint: disable=g-import-not-at-top
  entity, _, name = attribute.partition(".")
  try:
    declared = ifcopenshell.schema_by_name(model.schema_identifier).declaration_by_name(entity).as_entity().all_attributes()
    said = next(str(a.type_of_attribute()) for a in declared if a.name() == name)
  except Exception:  # pylint: disable=broad-except
    return ""
  return (short(re.sub(r"<(?:type|entity|enumeration|select) (\w+).*|[<>]", lambda m: m[1] or "", said), 120)
          + (", a real number, which has a point in it, as in 3000." if "<real>" in said else ""))


def invalid(model: Any, text: bytes) -> list[str]:
  """Where the model breaks its schema: a value of another type, one that is
  missing, a GlobalId that is none. Not its where-rules, which working models break too."""
  import ifcopenshell.validate  # pylint: disable=g-import-not-at-top
  logger = ifcopenshell.validate.json_logger()
  ifcopenshell.validate.validate(model, logger)
  points = []
  for s in logger.statements:
    message, attribute = str(s.get("message")), str(s.get("attribute") or "")
    at = re.match(r"#(\d+)\s*=\s*(\w+)", str(s.get("instance")))
    entity = at[2] if at else ""
    if message.startswith(("On instance", "For instance")):  # it repeats the instance and marks a place in it
      said = re.sub(r"(?m)^[ ]*\^+[ ]*$", "", re.sub(r"\A.*?\n[ ]*\^+[ ]*\n", "", message, flags=re.S))
      if "base64" in said:
        said = "GlobalId is not valid: " + said.partition("Violated by:")[2].strip(" .\n")
    elif message == "Attribute not optional":
      said = f"{attribute} is required, and it is empty or could not be read"
    elif message == "Invalid attribute value":
      said = f"{attribute} is missing or not valid"
    elif message.startswith("With attribute"):
      value = re.search(r"Value:\s*(.*?)\s*Not valid", message, re.S)
      attribute = attribute if "." in attribute else f"{entity}.{attribute}"
      said = f"{attribute} is not valid" + (f" with the value {short(value[1], 60)}" if value else "")
    else:
      said = f"{entity}: {message}"
    if "." in attribute and attribute in said and (kind := schema_type(model, attribute)):
      said += f" (the schema wants {kind})"
    line = re.search(rb"(?m)^\s*(#%s\s*=[^;]*)" % at[1].encode(), text) if at else None
    points.append((short(said, 330), short(line[1].decode("utf-8", "replace"), 110) if line else ""))
  return by_kind(points)


def has_body(product: Any) -> bool:
  """Whether an element has a representation that is a solid or a surface."""
  shape = getattr(product, "Representation", None)
  return shape is not None and any(
      r.RepresentationIdentifier == "Body" or not r.RepresentationIdentifier and SOLID.search(r.RepresentationType or "")
      for r in getattr(shape, "Representations", None) or ())


def name_of(element: Any) -> str:
  return short(str(getattr(element, "Name", None) or f"#{element.id()}"), 40)


def build(model: Any, until: float, say: Callable[..., None]) -> dict[int, Any]:
  """The triangles of each element with a body, in metres, by the element's id.
  Tells what there is, how large it is, and what no shape can be built of."""
  import ifcopenshell  # pylint: disable=g-import-not-at-top
  import ifcopenshell.geom  # pylint: disable=g-import-not-at-top
  import numpy as np  # pylint: disable=g-import-not-at-top
  wanted = {p.id(): p for p in model.by_type("IfcProduct") if has_body(p)}
  solids: dict[int, Any] = {}
  if not wanted:
    say(about="no element in it has a body")
    return solids
  ifcopenshell.get_log()  # what it holds is told already
  settings = ifcopenshell.geom.settings()
  settings.set("use-world-coords", True)
  iterator = ifcopenshell.geom.iterator(settings, model, 1, include=list(wanted.values()))
  more = iterator.initialize()
  while more and time.monotonic() < until:
    shape = iterator.get()
    points, faces = np.array(shape.geometry.verts).reshape(-1, 3), np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
    if len(faces) and len(faces) > len(solids.get(shape.id, ())):
      solids[shape.id] = points[faces]
    more = iterator.next()
  counts = collections.Counter(wanted[i].is_a() for i in solids).most_common()
  about = f"{len(solids)} of {len(wanted)} elements with a body have a shape" if len(solids) < len(wanted) else (
      f"{len(solids)} element{'s' if len(solids) > 1 else ''} with a shape")
  if solids:
    low, high = (f([f(t.reshape(-1, 3), axis=0) for t in solids.values()], axis=0) for f in (np.min, np.max))
    about += (f" ({several([f'{n} {kind}' for kind, n in counts], 5)}), together " + " x ".join(f"{x:.4g}" for x in high - low)
              + f" m, from z = {low[2]:.4g} to {high[2]:.4g} m")
  say(about=about + (", as far as the time allowed" if more else ""))
  points = unbuilt(ifcopenshell.get_log(), {str(p.GlobalId): f"{p.is_a()} {name_of(p)}" for p in wanted.values()})
  gone = [p for i, p in wanted.items() if i not in solids]
  if gone and not more:
    say(faults=[f"no shape can be built for {len(gone)} of {len(wanted)} elements with a body, so a program shows nothing there: "
                + several([f"{p.is_a()} {name_of(p)}" for p in gone], 5)])
  say(faults=by_kind(points))
  return solids


def inside(points: Any, triangles: Any) -> Any:
  """Which points lie in the solid that these triangles close: a ray upwards
  from there leaves it an odd number of times."""
  import numpy as np  # pylint: disable=g-import-not-at-top
  a, b, c = triangles[:, 0], triangles[:, 1], triangles[:, 2]
  area = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
  a, b, c, area = (x[np.abs(area) > 1e-12] for x in (a, b, c, area))
  dx, dy = points[:, :1] - c[:, 0], points[:, 1:2] - c[:, 1]
  u = ((b[:, 1] - c[:, 1]) * dx + (c[:, 0] - b[:, 0]) * dy) / area
  v = ((c[:, 1] - a[:, 1]) * dx + (a[:, 0] - c[:, 0]) * dy) / area
  above = u * a[:, 2] + v * b[:, 2] + (1 - u - v) * c[:, 2] > points[:, 2:]
  return ((u >= 0) & (v >= 0) & (u + v <= 1) & above).sum(1) % 2 == 1


def overlaps(model: Any, solids: dict[int, Any], until: float) -> list[str]:
  """Solids that share more than a rounding error, by the classes of the two."""
  import numpy as np  # pylint: disable=g-import-not-at-top
  whole = {}  # the element that another one is a part of, fills or covers
  for kind, one, many in (("IfcRelAggregates", "RelatingObject", "RelatedObjects"), ("IfcRelNests", "RelatingObject", "RelatedObjects")):
    for r in model.by_type(kind):
      whole.update({x.id(): getattr(r, one).id() for x in getattr(r, many) or ()})
  for r in model.by_type("IfcRelFillsElement"):  # a window lies in its wall
    for v in r.RelatingOpeningElement.VoidsElements if r.RelatingOpeningElement else ():
      whole[r.RelatedBuildingElement.id()] = v.RelatingBuildingElement.id()

  def part_of(one: int, other: int) -> bool:
    for _ in range(30):
      one = whole.get(one, other if one == other else 0)
      if one in (0, other):
        return one == other
    return False

  ids, full, room = [], [], []
  for i, t in solids.items():
    element = model.by_id(i)
    cross = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    if any(element.is_a(x) for x in NO_THING) or np.linalg.norm(cross.sum(0)) > 1e-4 * np.linalg.norm(cross, axis=1).sum():
      continue  # the second: its surface is not closed
    size = np.ptp(t.reshape(-1, 3), axis=0).prod()
    ids.append(i)
    full.append(abs(np.einsum("ij,ij->i", t[:, 0], np.cross(t[:, 1], t[:, 2])).sum() / 6) > 0.999 * size)  # it fills its box
    room.append(element.is_a("IfcSpatialElement") or element.is_a("IfcSpatialStructureElement"))
  if len(ids) < 2:
    return []
  low, high = (np.array([f(solids[i].reshape(-1, 3), axis=0) for i in ids]) for f in (np.min, np.max))
  order = np.argsort(low[:, 0])
  starts = low[order, 0]
  steps = (np.arange(5) + 0.5) / 5
  grid = np.stack(np.meshgrid(steps + 0.0137, steps + 0.0291, steps + 0.0073, indexing="ij"), -1).reshape(-1, 3)
  found: dict[tuple[str, str], list[tuple[float, str]]] = {}
  for n, k in enumerate(order):
    if time.monotonic() > until:
      break
    near = order[n + 1:np.searchsorted(starts, high[k, 0] - TOLERANCE)]
    shared = np.minimum(high[k], high[near]) - np.maximum(low[k], low[near])
    for j, size in zip(near, shared):
      if size.min() <= TOLERANCE or room[k] != room[j] or part_of(ids[k], ids[j]) or part_of(ids[j], ids[k]):
        continue
      if not (full[k] and full[j]):
        points = np.maximum(low[k], low[j]) + grid * size
        both = np.ones(len(points), bool)
        for x in (k, j):
          if not full[x]:
            both &= inside(points, solids[ids[x]])
        if not both.any():
          continue
        size = np.ptp(points[both], axis=0) + size / 5
        if size.min() <= TOLERANCE:
          continue
      one, other = sorted((model.by_id(ids[k]), model.by_id(ids[j])), key=lambda e: (e.is_a(), name_of(e)))
      found.setdefault((one.is_a(), other.is_a()), []).append((size.min(), f"{name_of(one)} and {name_of(other)}"))
  lines = []
  for (one, other), pairs in sorted(found.items(), key=lambda x: -len(x[1])):
    pairs.sort(key=lambda p: (-round(p[0], 3), p[1]))
    lines.append(f"{len(pairs)} pair{'s' if len(pairs) > 1 else ''} of {one if one == other else f'{one} and {other}'}: "
                 + several([f"{names} by {1000 * deep:.0f} mm" for deep, names in pairs]))
  return lines[:LINES] + ([f"{len(lines) - LINES} other pairs of classes"] if len(lines) > LINES else [])


def examine(source: str, seconds: float, say: Callable[..., None]) -> None:
  import ifcopenshell  # pylint: disable=g-import-not-at-top
  began = time.monotonic()
  with open(source, "rb") as f:
    text = f.read()
  try:
    model = ifcopenshell.open(source)
  except Exception as exc:  # pylint: disable=broad-except
    say(faults=[f"IfcOpenShell cannot open it: {short(str(exc).replace(source, 'the file'), 200)}"])
    return
  say(faults=unread(ifcopenshell.get_log(), text))
  solids = build(model, began + 0.5 * seconds, say)
  say(overlaps=overlaps(model, solids, began + 0.7 * seconds))
  say(faults=invalid(model, text))


def main(args: list[str]) -> None:
  source, target, seconds = args
  with open(target, "w", encoding="utf-8") as out:

    def say(**found: Any) -> None:
      out.write(json.dumps(found) + "\n")
      out.flush()

    try:
      examine(source, float(seconds), say)
    except ImportError as exc:
      say(error=f"this harness cannot open models here ({exc})")
    except MemoryError:
      say(error="it is too large")
    except Exception as exc:  # pylint: disable=broad-except
      say(error=short(f"{type(exc).__name__}: {exc}", 200))
  print("done")
