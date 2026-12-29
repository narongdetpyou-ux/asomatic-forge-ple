# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Building models (IFC): what the program that receives one finds in it.

Two tasks of the dev run of 22 Dec 2026 wanted a model, and both scored 0 with
one that the agent had called finished. In the first each list of coordinates was
nested one level too deep, so none of its seven buildings had a shape. In the
second, delivered as free of clashes, the racks of two rows stood in each other
and a tray ran through a column. IfcOpenShell, the open library for such files,
shows either in seconds.

`look` runs in the harness and leaves the file to `main` in a process of its own
(apart.py); solids.py compares the shapes there. The agent reads the report after
each command that changed a model, and what is still wrong at the end goes into
the check of the deliverables.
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
LINES, NAMED = 6, 3  # points of one sort that are told, and examples in each
PARTS = 120  # elements that the overview lists one by one
FEW = 3  # a model of fewer elements is no building and no system
# How a task says that no solid may run into another.
SPOKEN = re.compile(r"(?i)(?<![a-z])ifc(?![a-z])")  # the task speaks of such a model
NO_CLASH = re.compile(r"\b(?:clash|overlap|interfer|collision|collid|intersect)\w*", re.I)
SOLID = re.compile(r"swept|brep|csg|clipping|tessellation|surface|solid", re.I)  # representations with a surface
# What is no solid thing, or belongs inside another one.
NO_THING = ("IfcFeatureElement", "IfcSpace", "IfcVirtualElement", "IfcGrid", "IfcAnnotation", "IfcPort", "IfcElementComponent",
            "IfcReinforcingElement")
WRAPS = ("INSULATION", "MEMBRANE", "SLEEVING", "WRAPPING")  # coverings around or in the thing itself; a ceiling or a roof panel is a solid like others


@dataclasses.dataclass
class Report:
  """What was found in one version of a model."""

  about: str = ""  # its elements and its size
  faults: list[str] = dataclasses.field(default_factory=list)  # what cannot be read or built, or breaks the schema
  overlaps: list[str] = dataclasses.field(default_factory=list)  # solids that run into each other
  parts: list[str] = dataclasses.field(default_factory=list)  # its elements, each with the box it fills
  count: int = 0  # how many elements have a shape
  error: str = ""  # why it was not looked at, or not to the end
  begun: int = 0  # 1 when a program has begun with it
  cut: int = 0  # more than 0 when it had no time for a part of it

  def words(self, name: str) -> str:
    """The report for the agent, "" when there is none."""
    if not self.about and not self.faults and not self.begun:
      return ""
    lines = [f"{name}, opened with IfcOpenShell: "
             + (self.about or ("no element of it can be shown" if self.faults else "nothing could be found out about it")) + "."]
    if self.error:
      lines.append(f"Not all of it was checked: {self.error}. That can be a limit of the harness and no fault of the file.")
    if self.faults:
      lines += ["Not right in it:"] + [f"- {x}" for x in self.faults]
    if self.overlaps:
      lines += ["Solids that run into each other (right only where that is meant, such as a column standing in a slab):"]
      lines += [f"- {x}" for x in self.overlaps]
    if self.faults or self.overlaps:
      lines.append("Correct the script that makes the file and run it again; you will see this report anew when it changes.")
    return "\n".join(lines)

  def stub(self) -> str:
    """What to say of a model that holds next to nothing, else ""."""
    if self.error or self.cut or not self.about or self.faults or self.count >= FEW:
      return ""
    return f"holds next to nothing: {self.about}. Put in every element that the task asks for"

  def overview(self, name: str) -> str:
    """The report with the elements one by one, for a reader who cannot open the file."""
    words = self.words(name)
    return "\n".join([words, "Its elements, each with the box it fills (from and to, in m):", *self.parts]) if words and self.parts else words


_known: dict[str, Report] = {}  # by the content of the file


async def look(data: bytes, seconds: float = SECONDS) -> Report:
  """The report on this version of a model. One that is known already takes no time."""
  key = hashlib.sha256(data).hexdigest()
  if key in _known:
    return _known[key]
  report = Report()
  with tempfile.TemporaryDirectory(prefix="model_") as folder:
    source, target = os.path.join(folder, "model.ifc"), os.path.join(folder, "out")
    with open(source, "wb") as f:
      f.write(data)
    said, had = await apart.run("bim", [source, target], folder, min(seconds, SECONDS), LEAST_SECONDS)
    if os.path.exists(target):  # line by line, so that what was found before the time was up counts
      with open(target, encoding="utf-8") as f:
        for line in f:
          if line.endswith("\n"):
            for name, found in json.loads(line).items():
              setattr(report, name, getattr(report, name) + found)
  if not had:
    report.error = "there was no time to look at it"
  elif said is None:
    report.error += ("; " if report.error else "") + f"it took longer than {had:.0f} s"
  elif not said:
    report.faults.append("the program that opens it crashes on it, or needs more than 3 GB")
  if said is not None and not report.cut or had > 0.9 * SECONDS:  # otherwise a look with more time would find more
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


def by_kind(points: list[tuple[str, Any]], tell: Callable[[str, Any], tuple[str, str]] = lambda what, where: (what, where)) -> list[str]:
  """Points as (what is wrong, where) in one line for each kind, with the first
  place and how many there are. Names and numbers make no kind of their own.
  `tell` finds the words for the first of a kind, where that takes time."""
  kinds: dict[str, list[Any]] = {}
  for what, where in points:
    kinds.setdefault(re.sub(r"'[^']*'|\d+", "*", what), [what, where, 0])[2] += 1
  lines = []
  for what, where, times in list(kinds.values())[:LINES]:
    what, where = tell(what, where)
    lines.append(what + (f": {where}" if where else "") + (f" ({times} such places)" if times > 1 else ""))
  return lines + ([f"{len(kinds) - LINES} other kinds of faults"] if len(kinds) > LINES else [])


def unread(log: str, text: bytes) -> list[str]:
  """What the library's own log says it could not read."""
  points = []
  for said in re.findall(r"^\[(?:Error|Warning)\] (?:\[[^\]\n]*\] )?(.+)$", log, re.M):
    if said.startswith(("Instance reference", "Overwriting instance")):
      continue  # forge.step_faults says so already
    if said.startswith("Aggregates of"):
      said = "a list is nested deeper than its attribute allows, or holds other values, so it was left out"
    points.append((said, ""))
  line = lambda m: f", in line {text.count(b'\n', 0, int(m[1])) + 1}"
  return by_kind(points, lambda said, where: (short(re.sub(r" at offset (\d+)", line, said), 200), where))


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

  def tell(said: str, where: tuple[str, str]) -> tuple[str, str]:
    number, attribute = where
    if "." in attribute and attribute in said and (kind := schema_type(model, attribute)):
      said += f" (the schema wants {kind})"
    line = re.search(rb"(?<!\w)#%s\s*=[^;]*" % number.encode(), text) if number else None
    return short(said, 330), short(line[0].decode("utf-8", "replace"), 110) if line else ""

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
    points.append((said, (at[1] if at else "", attribute)))
  return by_kind(points, tell)


def has_body(product: Any) -> bool:
  """Whether an element has a representation that is a solid or a surface."""
  shape = getattr(product, "Representation", None)
  return shape is not None and any(
      r.RepresentationIdentifier == "Body" or not r.RepresentationIdentifier and SOLID.search(r.RepresentationType or "")
      for r in getattr(shape, "Representations", None) or ())


def name_of(element: Any) -> str:
  return short(str(getattr(element, "Name", None) or f"#{element.id()}"), 40)


def boxes(elements: list[tuple[str, str, Any, Any]]) -> list[str]:
  """A line for each element (class, name, low and high corner); of a long list
  the first ones of each class, and how many more there are."""
  kinds: dict[str, list[Any]] = {}
  for element in sorted(elements, key=lambda e: e[:2]):
    kinds.setdefault(element[0], []).append(element)
  room, lines = max(2, PARTS // max(1, len(kinds))), []
  for kind, group in kinds.items():
    lines += [f"{kind} {name}: " + ", ".join(f"{axis} {a:.4g} to {b:.4g}" for axis, a, b in zip("xyz", low, high)) for _, name, low, high in group[:room]]
    lines += [f"and {len(group) - room} more {kind}"] if len(group) > room else []
  return lines


def build(model: Any, shapes: dict[int, Any], until: float, say: Callable[..., None]) -> None:
  """Puts the solid of each element that has a body into `shapes`, by the element's
  id. Tells what there is, how large it is, and what no shape can be built of."""
  import ifcopenshell  # pylint: disable=g-import-not-at-top
  import ifcopenshell.geom  # pylint: disable=g-import-not-at-top
  import numpy as np  # pylint: disable=g-import-not-at-top
  import solids  # pylint: disable=g-import-not-at-top
  wanted = {p.id(): p for p in model.by_type("IfcProduct") if has_body(p)}
  if not wanted:
    say(about="no element in it has a body")
    return
  ifcopenshell.get_log()  # what it holds is told already
  settings = ifcopenshell.geom.settings()
  settings.set("use-world-coords", True)
  iterator = ifcopenshell.geom.iterator(settings, model, 1, include=list(wanted.values()))
  more = iterator.initialize()
  while more and time.monotonic() < until:
    shape = iterator.get()
    points, faces = np.array(shape.geometry.verts).reshape(-1, 3), np.array(shape.geometry.faces, dtype=int).reshape(-1, 3)
    if len(faces) and (shape.id not in shapes or len(faces) > len(shapes[shape.id].faces)):
      shapes[shape.id] = solids.Solid(points, faces)
    more = iterator.next()
  counts = collections.Counter(wanted[i].is_a() for i in shapes).most_common()
  about = f"{len(shapes)} of {len(wanted)} elements with a body have a shape" if len(shapes) < len(wanted) else (
      f"{len(shapes)} element{'s' if len(shapes) > 1 else ''} with a shape")
  if shapes:
    low, high = np.min([s.low for s in shapes.values()], axis=0), np.max([s.high for s in shapes.values()], axis=0)
    about += (f" ({several([f'{n} {kind}' for kind, n in counts], 5)}), together " + " x ".join(f"{x:.4g}" for x in high - low)
              + f" m, from z = {low[2]:.4g} to {high[2]:.4g} m")
  say(about=about + ("; there was no time to build the others" if more else ""), cut=int(bool(more)), count=len(shapes))
  if shapes:
    say(parts=boxes([(wanted[i].is_a(), name_of(wanted[i]), s.low, s.high) for i, s in shapes.items()]))
  points = unbuilt(ifcopenshell.get_log(), {str(p.GlobalId): f"{p.is_a()} {name_of(p)}" for p in wanted.values()})
  gone = [p for i, p in wanted.items() if i not in shapes]
  if gone and not more:
    say(faults=[f"no shape can be built for {len(gone)} of {len(wanted)} elements with a body, so a program shows nothing there: "
                + several([f"{p.is_a()} {name_of(p)}" for p in gone], 5)])
  say(faults=by_kind(points))


def no_thing(element: Any) -> bool:
  """Whether no other solid can run into it, as it is none or lies in what it belongs to."""
  if not element.is_a("IfcCovering"):
    return any(element.is_a(x) for x in NO_THING)
  types = [value(r, "RelatingType") for r in value(element, "IsTypedBy") or value(element, "IsDefinedBy") or ()]  # by the schema's version
  return any(value(e, "PredefinedType") in WRAPS for e in (element, *types))


def value(instance: Any, *names: str) -> Any:
  """instance.A.B, or None where one of them is empty or could not be read."""
  for name in names:
    instance = getattr(instance, name, None)
  return instance


class Family:
  """Which elements are parts of others."""

  def __init__(self, model: Any):
    self._whole: dict[int, list[Any]] = collections.defaultdict(list)  # what an element is a part of, fills or covers, by its id
    for r in model.by_type("IfcRelAggregates") + model.by_type("IfcRelNests"):
      if whole := value(r, "RelatingObject"):
        for part in value(r, "RelatedObjects") or ():
          self._whole[part.id()].append(whole)
    for r in model.by_type("IfcRelFillsElement"):  # a window lies in its wall
      for void in value(r, "RelatingOpeningElement", "VoidsElements") or ():
        if (window := value(r, "RelatedBuildingElement")) and (wall := value(void, "RelatingBuildingElement")):
          self._whole[window.id()].append(wall)
    for r in model.by_type("IfcRelCoversBldgElements"):  # a covering is made for its element
      if element := value(r, "RelatingBuildingElement"):
        for covering in value(r, "RelatedCoverings") or ():
          self._whole[covering.id()].append(element)

  def _wholes(self, element: Any) -> dict[int, Any]:
    line, left = {}, [element]
    while left:
      if (one := left.pop()).id() not in line:
        line[one.id()] = one
        left += self._whole.get(one.id(), ())
    return line

  def may_share(self, one: Any, other: Any) -> bool:
    """Whether the two are made to lie in each other: one is a part of the other, or
    both are parts of one stair, roof or curtain wall. In an assembly that is no
    more than a group, such as a row of cabinets, each part keeps to itself."""
    a, b = self._wholes(one), self._wholes(other)
    return one.id() in b or other.id() in a or any(
        a[i].is_a("IfcElement") and not a[i].is_a("IfcElementAssembly") for i in a.keys() & b.keys())


def overlaps(model: Any, shapes: dict[int, Any], until: float) -> tuple[list[str], list[str], bool]:
  """(the solids that share more than a rounding error, by the classes of the two;
  those that cannot be compared, because their surface has a hole; whether there
  was time and room for all the others)."""
  import numpy as np  # pylint: disable=g-import-not-at-top
  import solids  # pylint: disable=g-import-not-at-top
  things = [(model.by_id(i), solid) for i, solid in shapes.items()]
  things = [(e, solid) for e, solid in things if not no_thing(e)]
  if len(things) < 2:
    return [], [], True
  family = Family(model)
  room = [e.is_a("IfcSpatialElement") or e.is_a("IfcSpatialStructureElement") for e, _ in things]
  low, high = np.array([solid.low for _, solid in things]), np.array([solid.high for _, solid in things])
  order = np.argsort(low[:, 0])
  starts = low[order, 0]
  found: dict[tuple[str, str], list[tuple[float, str]]] = {}
  leaky, every = {}, True
  try:
    for n, k in enumerate(order):
      near = order[n + 1:np.searchsorted(starts, high[k, 0] - solids.TOLERANCE)]
      near = near[(np.minimum(high[k], high[near]) - np.maximum(low[k], low[near]) > solids.TOLERANCE).all(1)]
      for j in near if len(near) else (k,):
        if time.monotonic() > until:
          raise TimeoutError
        (one, a), (other, b) = things[k], things[j]
        if j == k or room[k] != room[j] or family.may_share(one, other):
          continue
        if gaps := {e.id(): f"{e.is_a()} {name_of(e)}" for e, solid in (things[k], things[j]) if not solid.closed}:
          leaky.update(gaps)
          continue
        try:
          met = solids.meet(a, b, until)
        except MemoryError:
          met, every = None, False
        if met:
          one, other = sorted((one, other), key=lambda e: (e.is_a(), name_of(e)))
          where = f"by {1000 * met[0]:.0f} mm" if met[0] else "near ({:.2f}, {:.2f}, {:.2f}) m".format(*met[1])
          found.setdefault((one.is_a(), other.is_a()), []).append((met[0], f"{name_of(one)} and {name_of(other)} {where}"))
  except TimeoutError:
    every = False
  lines = []
  for (one, other), pairs in sorted(found.items(), key=lambda x: -len(x[1])):
    pairs.sort(key=lambda p: (-round(p[0], 3), p[1]))
    lines.append(f"{len(pairs)} pair{'s' if len(pairs) > 1 else ''} of {one if one == other else f'{one} and {other}'}: "
                 + several([names for _, names in pairs]))
  return lines[:LINES] + ([f"{len(lines) - LINES} other pairs of classes"] if len(lines) > LINES else []), list(leaky.values()), every


def examine(source: str, until: float, say: Callable[..., None]) -> None:
  import ifcopenshell  # pylint: disable=g-import-not-at-top
  say(begun=1)
  began = time.monotonic()
  with open(source, "rb") as f:
    text = f.read()
  try:
    model = ifcopenshell.open(source)
  except Exception as exc:  # pylint: disable=broad-except
    say(faults=[f"IfcOpenShell cannot open it: {short(str(exc).replace(source, 'the file'), 200)}"])
    return
  say(faults=unread(ifcopenshell.get_log(), text))
  shapes: dict[int, Any] = {}

  def compare() -> None:
    lines, leaky, every = overlaps(model, shapes, began + 0.7 * (until - began))
    say(overlaps=lines, cut=int(not every), about=(
        f"; the surface of {several(leaky)} is not closed, so it was not compared with what is next to it" if leaky else "")
        + ("" if every else "; there was no time to compare every solid with those next to it"))

  failed: list[str] = []
  for what, work in (("its shapes", lambda: build(model, shapes, began + 0.5 * (until - began), say)),
                     ("whether solids run into each other", compare), ("its schema", lambda: say(faults=invalid(model, text)))):
    try:  # what one of them stumbles over leaves the others as they are
      work()
    except Exception as exc:  # pylint: disable=broad-except
      say(error=("; " if failed else "") + short(f"{what} ({type(exc).__name__}: {exc})", 200))
      failed.append(what)


def main(args: list[str], until: float) -> None:
  source, target = args
  with open(target, "w", encoding="utf-8") as out:

    def say(**found: Any) -> None:
      out.write(json.dumps(found) + "\n")
      out.flush()

    try:
      examine(source, until, say)
    except ImportError as exc:
      say(error=f"this harness cannot open models here ({exc})")
    except MemoryError:
      say(error="it is too large")
  print("done")
