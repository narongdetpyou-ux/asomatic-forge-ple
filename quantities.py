# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Numbers in engineering text: their units, what they are about, and whether
they agree.

Reads the values in a line of prose, Markdown, LaTeX or a table cell, compares
two values only when both name the same quantity in the same case, and checks
the arithmetic and the "a <= b" statements that a line shows. What it cannot
read with confidence it leaves alone. No model, no file, no project knowledge.
"""

from __future__ import annotations

import functools
import math
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Claim:
  """A number a file states, with what it is about."""
  text: str  # as written
  value: float
  step: float  # one unit in its last decimal place, 0 for a whole number
  unit: str = ""
  name: frozenset[str] = frozenset()  # the quantity's words
  context: dict[str, frozenset[str]] = field(default_factory=dict)  # case, axis, place
  status: str = "stated"  # derived (a method stands with it), given (by the task), assumed, or only stated
  method: bool = False  # a formula or a working stands next to it
  limit: Claim | None = None
  where: str = ""  # file, sheet or section, row
  row: int = -1  # the line of the file's text, when it is known
  aside: bool = False  # it describes a thing in passing: "the 20 ft span"
  part: bool = False  # it is one of the numbers of a working
  loose: bool = False  # it bounds a value, is a difference, or is what was or may be: not what the thing has
  rider: frozenset[str] = frozenset()  # words behind it that may change what it is of: "in the second stage", "per bay"
  intro: frozenset[str] = frozenset()  # words of the sentence before its own clause: "On its own, the pump gives 40 L/s"
  at: int = -1  # where it stands in the cleaned line
  beside: frozenset[tuple[Any, ...]] = frozenset()  # the other measures in its sentence, or in its row's label
  cell: tuple[str, ...] = ()  # the table, the row and the column it stands in; no row when the column alone names it
  line: str = ""
  full: str = ""  # the whole line, in which `at` counts

  @property
  def base(self) -> float:
    return self.value * UNITS[self.unit][0] if self.unit else self.value

  @property
  def base_step(self) -> float:
    return self.step * UNITS[self.unit][0] if self.unit else self.step


# --- units --------------------------------------------------------------------

# length in mm, force in N, time in s; the exponents are of length, force, time,
# voltage, current and money
_IN, _FT, _LB = 25.4, 304.8, 4.4482216152605
_KINDS: dict[tuple[float, ...], dict[str, float]] = {
    (1, 0, 0, 0, 0, 0): {"in": _IN, "inch": _IN, "inches": _IN, "ft": _FT, "feet": _FT, "foot": _FT, "yd": 3 * _FT,
                         "mm": 1, "cm": 10, "m": 1e3, "km": 1e6, "mil": _IN / 1e3, "um": 1e-3},
    (2, 0, 0, 0, 0, 0): {"in2": _IN**2, "sqin": _IN**2, "ft2": _FT**2, "sqft": _FT**2, "sf": _FT**2, "mm2": 1,
                         "cm2": 100, "m2": 1e6, "acre": 43560 * _FT**2, "acres": 43560 * _FT**2, "ha": 1e10},
    (3, 0, 0, 0, 0, 0): {"in3": _IN**3, "ft3": _FT**3, "cf": _FT**3, "yd3": 27 * _FT**3, "cy": 27 * _FT**3,
                         "mm3": 1, "cm3": 1e3, "m3": 1e9, "L": 1e6, "gal": 231 * _IN**3},
    (0, 1, 0, 0, 0, 0): {"lb": _LB, "lbs": _LB, "lbf": _LB, "kip": 1e3 * _LB, "kips": 1e3 * _LB, "N": 1, "kN": 1e3,
                         "MN": 1e6},
    (-2, 1, 0, 0, 0, 0): {"psi": _LB / _IN**2, "ksi": 1e3 * _LB / _IN**2, "psf": _LB / _FT**2,
                          "ksf": 1e3 * _LB / _FT**2, "Pa": 1e-6, "kPa": 1e-3, "MPa": 1, "GPa": 1e3, "bar": 0.1,
                          "N/mm2": 1, "kN/m2": 1e-3, "N/m2": 1e-6, "lb/ft2": _LB / _FT**2, "lb/in2": _LB / _IN**2},
    (-1, 1, 0, 0, 0, 0): {"plf": _LB / _FT, "klf": 1e3 * _LB / _FT, "lb/ft": _LB / _FT, "lbs/ft": _LB / _FT,
                          "k/ft": 1e3 * _LB / _FT, "kip/ft": 1e3 * _LB / _FT, "kips/ft": 1e3 * _LB / _FT,
                          "lb/in": _LB / _IN, "N/m": 1e-3, "kN/m": 1, "N/mm": 1},
    (1, 1, 0, 0, 0, 0): {"kip-ft": 1e3 * _LB * _FT, "kips-ft": 1e3 * _LB * _FT, "k-ft": 1e3 * _LB * _FT,
                         "ft-kip": 1e3 * _LB * _FT, "ft-kips": 1e3 * _LB * _FT, "ft-k": 1e3 * _LB * _FT,
                         "kip-in": 1e3 * _LB * _IN, "k-in": 1e3 * _LB * _IN, "in-kip": 1e3 * _LB * _IN,
                         "lb-ft": _LB * _FT, "ft-lb": _LB * _FT, "ft-lbs": _LB * _FT, "lb-in": _LB * _IN,
                         "in-lb": _LB * _IN, "in-lbs": _LB * _IN, "N-m": 1e3, "kN-m": 1e6,
                         "J": 1e3, "kJ": 1e6, "MJ": 1e9, "Wh": 3.6e6, "kWh": 3.6e9, "MWh": 3.6e12},
    (-3, 1, 0, 0, 0, 0): {"pcf": _LB / _FT**3, "pci": _LB / _IN**3, "lb/ft3": _LB / _FT**3, "kN/m3": 1e-6},
    (0, 0, 1, 0, 0, 0): {"s": 1, "sec": 1, "secs": 1, "second": 1, "seconds": 1, "ms": 1e-3, "min": 60, "mins": 60,
                         "minute": 60, "minutes": 60, "h": 3600, "hr": 3600, "hrs": 3600, "hour": 3600, "hours": 3600,
                         "day": 86400, "days": 86400},
    (1, 0, -1, 0, 0, 0): {"mph": 5280 * _FT / 3600, "fps": _FT, "ft/s": _FT, "fpm": _FT / 60, "ft/min": _FT / 60,
                          "m/s": 1e3, "km/h": 1e6 / 3600, "mm/s": 1},
    (3, 0, -1, 0, 0, 0): {"gpm": 231 * _IN**3 / 60, "cfm": _FT**3 / 60, "cfs": _FT**3, "ft3/s": _FT**3, "L/s": 1e6,
                          "L/min": 1e6 / 60, "m3/s": 1e9, "m3/h": 1e9 / 3600},
    (1, 1, -1, 0, 0, 0): {"W": 1e3, "kW": 1e6, "MW": 1e9, "hp": 745.699872e3, "Btu/h": 293.07107, "Btu/hr": 293.07107,
                          "MBH": 293071.07},
    (0, 0, 0, 1, 0, 0): {"V": 1, "kV": 1e3, "mV": 1e-3, "Vac": 1, "Vdc": 1},
    (0, 0, 0, 0, 1, 0): {"A": 1, "kA": 1e3, "mA": 1e-3, "amps": 1},
    (0, 0, 0, 1, 1, 0): {"VA": 1, "kVA": 1e3, "MVA": 1e6},
    (0, 0, 0, 1, -1, 0): {"ohm": 1, "ohms": 1, "mohm": 1e-3, "kohm": 1e3},
    (0, 0, 0, 0, 0, 1): {"$": 1, "USD": 1},
}
UNITS = {unit: (factor, dims) for dims, units in _KINDS.items() for unit, factor in units.items()}
# never multiplied or converted, only compared with themselves
UNITS.update({"%": (1.0, ("percent",)), "percent": (1.0, ("percent",)), "pct": (1.0, ("percent",)), "deg": (1.0, ("deg",)),
              "degrees": (1.0, ("deg",)), "degF": (1.0, ("degF",)), "degC": (1.0, ("degC",)), "g": (1.0, ("g",))})
_ONE_NAME: dict[str, str] = {}  # "feet" and "foot" are "ft"
for _u, _same in UNITS.items():
  _ONE_NAME[_u] = next(u for u, same in UNITS.items() if same == _same)
_LOWER = {}
for _u in UNITS:
  _LOWER.setdefault(_u.lower(), _u)
_UNIT = "|".join(sorted(map(re.escape, UNITS), key=len, reverse=True))
_UNIT_ANY = "|".join(sorted((re.escape(u) for u in UNITS if len(u) > 2 and u.isalnum()), key=len, reverse=True))

_SAME = {ord(a): b for a, b in zip("\u2018\u2019\u201a\u201b\u2032\u201c\u201d\u201e\u2033"
                                   "\u2010\u2011\u2012\u2013\u2014\u2015\u2212\u00a0\u202f\u2009\u2007"
                                   "\u22c5\u00b7\u2219\u03a9\u2126\u00b5\u03bc", "''''''\"\"\"-------    ***OOuu")}
_SUPER = {ord(a): b for a, b in zip("\u2070\u00b9\u00b2\u00b3\u2074\u2075\u2076\u2077\u2078\u2079\u207a\u207b",
                                    "0123456789+-")}
_LATEX = [(re.compile(p), r) for p, r in (
    (r"\\(?:text|mathrm|mathbf|mathit|textbf|operatorname|boldsymbol)\s*\{([^{}]*)\}", r"\1"),
    (r"_\s*\{([^{}]*)\}", lambda m: "_" + re.sub(r"[^A-Za-z0-9]", "", m[1])),
    (r"\\[dt]?frac\s*\{([^{}]*)\}\s*\{([^{}]*)\}", r"((\1)/(\2))"),
    (r"\^\s*\{([^{}]*)\}", r"^\1"),
    (r"\\sqrt\s*\{([^{}]*)\}", r"sqrt(\1)"))]
_SIGNS = [(re.compile(p), r) for p, r in (
    (r"\\(?:left|right|,|;|:|!|quad|qquad|displaystyle|bigl?|bigr?)(?![A-Za-z])|\\ ", " "),
    (r"\\(?:leq?|leqslant)(?![A-Za-z])|<=|=<", "\u2264"), (r"\\(?:geq?|geqslant)(?![A-Za-z])|>=", "\u2265"),
    (r"\\(?:times|cdot)(?![A-Za-z])", "*"), (r"\\div(?![A-Za-z])", "/"), (r"\\pm(?![A-Za-z])", "\u00b1"),
    (r"\\(?:approx|simeq)(?![A-Za-z])", "="), (r"\\(?:to|rightarrow|implies)(?![A-Za-z])", " ; "),
    (r"\\log_?(?:10)?(?![A-Za-z0-9])|\blog_?10\b", "log10"), (r"\\ln(?![A-Za-z])", "ln"), (r"\^\s*\\circ", "deg"),
    (r"\\([%#&_])", r"\1"), (r"\\([A-Za-z]+)", r"\1"))]
_MONEY = re.compile(r"\$\s?(\d[\d,]*(?:\.\d+)?)\s?(k|K|M|million|thousand|billion)\b")
_TIMES = {"k": 1e3, "K": 1e3, "thousand": 1e3, "M": 1e6, "million": 1e6, "billion": 1e9}
# "7 ft 8 in", 7'-8", "1 1/2 in", "1 h 45 min" are one value each
_INCH = r"(?:\"|(?:inches|inch|in)\b)"
_COMPOUND = [(re.compile(p, re.I), f) for p, f in (
    (r"(?<![\w.,/-])(\d[\d,]*)\s*(?:'|(?:feet|foot|ft)\b\.?)[\s-]?(?=\d)(?:(\d(?:\.\d+)?|1[01](?:\.\d+)?)(?![\d/]))?[\s-]?(?:(\d{1,2})/(\d{1,2}))?\s*" + _INCH,
     lambda m: f"{12 * _plain(m[1]) + _plain(m[2]) + _plain(m[3]) / _plain(m[4], 1):g} in"),
    (r"(?<![\w.,/-])(?:(\d{1,4})[\s-])?(\d{1,2})/(2|4|8|16|32|64)[\s-]?(" + _INCH + r"|(?:feet|foot|ft)\b)",
     lambda m: f"{_plain(m[1]) + _plain(m[2]) / _plain(m[3]):g} {'ft' if m[4][0] in 'fF' else 'in'}"),
    (r"(?<![\w.,/-])(\d[\d,]*)\s*(?:hours?|hrs?|h)\s?([0-5]?\d)\s*(?:minutes?|mins?)\b", lambda m: f"{60 * _plain(m[1]) + _plain(m[2]):g} min"),
    (r"(?<![\w.,/-])(\d[\d,]*)\s*(?:minutes?|mins?)\s?([0-5]?\d)\s*(?:seconds?|secs?|s)\b", lambda m: f"{60 * _plain(m[1]) + _plain(m[2]):g} s"))]
# "3 km 400 m", "1 day 6 h": how many of the second make one of the first
_PARTS_OF = {("km", "m"): 1000, ("m", "cm"): 100, ("m", "mm"): 1000, ("cm", "mm"): 10, ("yd", "ft"): 3, ("yd", "in"): 36, ("day", "h"): 24}
_COMPOUND.append((re.compile(r"(?<![\w.,/-])(\d[\d,]*)\s?(km|m|cm|yd|day)s?\s(\d{1,3}(?:\.\d+)?)\s?(m|cm|mm|ft|in|h)(?:rs?|ours?)?\b(?![/-])"),
                  lambda m: (f"{_plain(m[1]) * _PARTS_OF[m[2], m[4]] + float(m[3]):g} {m[4]}"
                             if float(m[3]) < _PARTS_OF.get((m[2], m[4]), 0) else m[0])))
# "$x$" is math when no blank stands inside its marks and no digit follows it; the rest is money
_MATH = re.compile(r"\$\$?(?=\S)([^$\n]*?[^\s$])\$\$?(?!\d)")


def _plain(digits: str | None, none: float = 0.0) -> float:
  return float(digits.replace(",", "")) if digits else none


@functools.lru_cache(maxsize=4096)  # a line is read for its numbers, its workings and its limits
def clean(text: str) -> str:
  """One line of Markdown or LaTeX as plain text, so that its numbers can be read.
  Of a very long line only the beginning: a data file on one line is not prose."""
  text = text[:12000].translate(_SAME).replace("\\$", "\ue000")
  text = _MATH.sub(r"\1", text).replace("\ue000", "$")
  if "\\" in text:
    for _ in range(6):  # inside out: a fraction may hold \text{} or a fraction
      before = text
      for pattern, new in _LATEX:
        text = pattern.sub(new, text)
      if text == before:
        break
  for pattern, new in _SIGNS:
    text = pattern.sub(new, text)
  text = re.sub(r"(?<=\d)([\u2070\u00b9\u00b2\u00b3\u2074-\u2079\u207a\u207b]+)", lambda m: "^" + m[1].translate(_SUPER), text)
  text = text.translate(_SUPER).replace("{", "").replace("}", "").replace("**", "").replace("`", "")
  text = re.sub(r"(\d)\s*[\u00d7x*]\s*10\s*\^?\s*([-+]?\d{1,2})(?![\d.])", r"\1e\2", text.replace("\u00b0", "deg"))
  text = re.sub(r"\bsq\.?\s*(ft|in)\b\.?", r"sq\1", text.replace("\u00d7", "*").replace("\u00f7", "/"))
  text = re.sub(r"(?<=[\d)]) x (?=[\d(])", " * ", text)
  text = _MONEY.sub(lambda m: f"${_plain(m[1]) * _TIMES[m[2]]:.0f}", text)
  for pattern, new in _COMPOUND:
    text = pattern.sub(new, text)
  return re.sub(r"(?<=[A-Za-z])\^([23])(?!\d)", r"\1", text)


# --- numbers and what they are about --------------------------------------------

_NUM = r"[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:e[-+]?\d{1,2})?"
VALUE = re.compile(r"(?<![\w.,/#\u00a7-])(\$\s?)?(" + _NUM + r")(?![\d,]*[-/.:]\d)(?:(?:\s*|-)(" + _UNIT
                   + r"|(?i:" + _UNIT_ANY + r")))?(?![\w%])")
# "3 in the": a preposition, not inches
_NOT_INCH = re.compile(r"\s+(?:the|a|an|this|that|these|each|any|all|both|which|order|accordance|addition|total|its|our"
                       r"|your|one|two|section|table|figure|zone|line|grid|level|[A-Z][a-z]+)\b")
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?"
          r"|nov(?:ember)?|dec(?:ember)?)")
_IS_DATE = re.compile(r"(?:st|nd|rd|th)?\s+" + _MONTH + r"\b", re.I)
_REFERENCE = re.compile(r"(?:\b(?:(?:sec(?:tion)?|clause|table|fig(?:ure)?|eq(?:uation)?|chapter|article|paragraph|item|sheet|page|step|part|note"
                        r"|option|type|grade|phase|stage|level|grid|line|case|zone|round)s?|class(?:es)?|appendix|rev|revision|nos?|p"
                        r"|asce|aci|aisc|aisi|astm|nfpa|ibc|iec|ieee|nec|iso|en|" + _MONTH + r")\.?|[#\u00a7])\s*$", re.I)
WORD = re.compile(r"[A-Za-z\u0370-\u03ff][A-Za-z0-9\u0370-\u03ff'/]*(?:[_-][A-Za-z0-9\u0370-\u03ff']+)*")
_STOP = frozenset("""a an and are as at be been being but by can could did do does each for from had has have here if in into
is it its may more most no not of on onto only or our over per shall should so such than that the their then there these they
this those thus to under up use used uses using value values was were when where which while will with within would yes equal
equals result results resulting gives give giving given calculated computed about approximately approx roughly exact exactly
precise precisely rounded unrounded also both between across along near next all any same new see ref note check checks checked
verified ok pass passes passed satisfied complies compliant below above less greater exceeds exceed well thus therefore hence
governs governing govern row unit units id adopt adopts adopted report reports reported show shows shown state states stated
find finds found take takes taken assume assumes assumed assuming select selected chosen obtain obtained estimated recommended
must least need needs needed remain remains reach reaches reached become becomes keep keeps kept set sets get gets around say just
respectively vs versus against compared carries carry resists yields weighs controls produces
""".split())
_GROUPS = {
    "method": {"asd": "asd", "unfactored": "service", "service": "service", "lrfd": "lrfd", "factored": "factored",
               "ultimate": "factored"},
    "load": {"seismic": "seismic", "earthquake": "seismic", "wind": "wind", "snow": "snow", "live": "live", "dead": "dead",
             "rain": "rain", "gravity": "gravity", "uplift": "uplift", "thermal": "thermal"},
    "stat": {"max": "max", "maximum": "max", "peak": "max", "min": "min", "minimum": "min", "mean": "mean", "average": "mean",
             "avg": "mean", "total": "total", "differential": "differential", "net": "net", "gross": "gross"},
    "side": {"demand": "demand", "required": "demand", "actual": "demand", "applied": "demand", "predicted": "demand",
             "capacity": "limit", "allowable": "limit", "limit": "limit", "permitted": "limit", "permissible": "limit",
             "provided": "limit", "available": "limit", "criterion": "limit", "threshold": "limit", "cap": "limit",
             "budget": "limit", "tolerance": "limit"},
    "time": {"before": "before", "existing": "before", "initial": "before", "immediate": "before", "short-term": "before",
             "after": "after", "proposed": "after", "final": "after", "long-term": "after", "amplified": "amplified",
             "elastic": "elastic"},
    "axis": {"x": "x", "y": "y", "z": "z", "n-s": "n-s", "ns": "n-s", "north-south": "n-s", "transverse": "transverse",
             "e-w": "e-w", "ew": "e-w", "east-west": "e-w", "longitudinal": "longitudinal", "vertical": "vertical",
             "horizontal": "horizontal", "north": "n", "south": "s", "east": "e", "west": "w"},
    "position": {"top": "top", "bottom": "bottom", "roof": "roof", "floor": "floor", "interior": "interior",
                 "exterior": "exterior", "edge": "edge", "corner": "corner", "center": "center", "centre": "center",
                 "midspan": "midspan", "support": "support", "upper": "top", "lower": "bottom"},
}
_GROUP_OF = {word: (group, sense) for group, words in _GROUPS.items() for word, sense in words.items()}
# "grids A and B", "lines 1 and 2", but not "grid A and 12 kip"
_LETTERS, _DIGITS = r"(?:[A-Z]{1,3}-?\d+[A-Za-z]?(?:[.\-]\d+)*|[A-Z]{1,2})(?![\w%])", r"\d+[A-Za-z]?(?:[.\-]\d+)*(?![\w%])"
_ALSO = r"\s*(?:,|/|&|and|to)\s*"
_MARK = rf"(?:{_LETTERS}|{_DIGITS})"
_POINT = re.compile(r"\b(?i:(grid(?:\s?line)?|line|level|wall|zone|case|combination|combo|pad|footing|column|beam|boring|pier|panel|bay|room"
                    r"|feeder|pump|scenario|story|storey|floor|joint|node|span|bus|unit|test|sample|run|building|tower|tank|phase|option"
                    r"|alternative|scheme|block|area|segment|reach|circuit|train|system|loop|stage|group|class|category|type|shaft|stair"
                    r"|duct|pipe|vessel|reactor|boiler|chiller|transformer|generator|truss|girder|frame|abutment|manhole|riser|exit|site)s?)\s+"
                    rf"({_LETTERS}(?:{_ALSO}{_LETTERS})*|{_DIGITS}(?:{_ALSO}\d+[A-Za-z]?(?![\w%]|\.\d|\s?(?:{_UNIT})(?!\w)))*)"
                    r"|\b([A-Z]{1,4}-?\d{1,4}[A-Za-z]?(?:-\d+)?)\b")
# a number that says where or when a value holds: "at 15 ft", "for the 60 min storm", "per 100 ft"
_ARTICLE = r"(?:(?:a|an|the|each|every|about|approximately)\s+)?"
_WHEN = re.compile(r"(?:^|[\s(,;])(?:at|for|after|over|during|per|along)\s+" + _ARTICLE + "$", re.I)
# "is set at 0.95": here a verb makes it the value
_IS_AT = re.compile(r"\b(?:is|are|was|were|be|been|set|rated|estimated|capped|limited|remains?|stands?|peaks?|governs|held|kept)\s+(?:at|for|after|over)\s+"
                    + _ARTICLE + "$", re.I)
# "the 20 ft span", "a 10-year wind": the number belongs to the next word, and the thing named before is still to get its value
_ITS = re.compile(r"\b(?:a|an|the|each|every|this|that|its|their|our|one|both)\s+$", re.I)
_VERB = re.compile(r"(?:\b(?:is|are|was|were|be|has|have|with|of|equals)|=)\s*(?:(?:a|an|the|about|approximately|only)\s+)?$", re.I)
_GETS = re.compile(r"\s*(?:is|are|was|were|=|:|of)?\s*(?:about|approximately|only)?[\s~\u2248=:]*", re.I)
_RANGE = re.compile(r"(?<![\w.,/-])(\d[\d.,]*)\s*(?:-|to)\s*(\d[\d.,]*)\s*-?(" + _UNIT + r")(?!\w)")
_YEARS = re.compile(r"(?<![\w.,/-])(\d[\d,]*)[\s-]+(?:years?|yrs?)\b", re.I)
_LENGTH, _TIME = UNITS["ft"][1], UNITS["h"][1]
# "0.057 in at grid A and 0.896 in at grid B": where and when a number holds may stand behind it
_PLACE = r"(?:at|in|on|for|under|along|from|due to|during|when|after|over|per)"
_BEHIND = re.compile(r"[\s,(]*" + _PLACE + r"\s")
# "3 in of cover", "a 4,000 psi concrete strength", "12 ft high"
_THING = r"((?:(?!(?:" + _PLACE + r"|and|but|or|which|that|with|is|are|was|were|per|by|to|as|than)\b)[A-Za-z][\w'\-]*[ ]?){1,4})"
_OF, _NOUN, _LONG = re.compile(r"\s+of\s+" + _THING), re.compile(r"\s+" + _THING), re.compile(r"\s+(high|tall|wide|deep|long|thick)\b")
_BEFORE_SYMBOL = re.compile(r"\s*(?:[A-Za-z]+_\w+|[A-Za-z]'\w*|[\u0370-\u03ff]\w*|[B-Zb-z](?![\w'.-]))")
_MEASURE = {"high": "height", "tall": "height", "wide": "width", "deep": "depth", "long": "length", "thick": "thickness"}
_NEXT = re.compile(r"[.;:!?|()\u2264\u2265<>=](?:\s|$)|,\s|\b(?:and|but|while|whereas|versus|vs|or|which|is|are|was|were)\b", re.I)
_JOINED = re.compile(r"[\s,;/&-]*(?:and|to|or|vs\.?|versus|but|through)?[\s,~\u2248-]*(?:(?:is|are|was|were)\s+)?", re.I)
_HELD = re.compile(r"\b(?:at|for|after|over|during|per|along)\s+" + _ARTICLE + VALUE.pattern, re.I)
_ENDS = re.compile(r"[.;!?](?=\s)")
# "below 25 m", "18 to 25 m", "3 m more than that of P-2": not what a thing has
_BOUND = re.compile(r"(?:\b(?:below|under|less than|lower than|within|at most|at least|exceed\w*|limit\w*(?: value)?(?: of| to| is)?|up to|more than|greater than|above"
                    r"|over|between|from|by|(?:room|space|sized|designed|allows?|enough|good) for(?: an?)?|(?:can|could|may|might|able to|capable of)(?: only)? [a-z]+)"
                    r"|\d\S*(?:\s\S{1,6})?\s+(?:to|and)|[<>\u2264\u2265])"
                    r"\s*(?:(?:an?|the|about)\s+)?[\s$(~]*$", re.I)
_IF = re.compile(r"\W*(?:assum\w*|suppos\w*|if|when|where|unless|once|without|given|in case|(?:for|with|at|under|during|in)\s+(?:an?|one|two|each|all|no|both))\b"
                 r"|.{0,200}?\b(?:assuming|provided that|as long as|in case|when|where|once|unless)\b", re.I)
_RANGES = re.compile(r"\s*(?:to|-)\s*\d")
_CLAUSES = re.compile(r"[;:()]\s?|,\s|\b(?:and|but|while|whereas|which|that)\b", re.I)
HEADED = re.compile(r"\W*([A-Za-z][^:;.()\[\]]{2,80}?)\s*[(\[]\s*([^()\[\]]{1,12}?)\s*[)\]]\W{0,2}:\W")
_PLAIN_WORDS = frozenset("load case direction side face line location point position value section table figure".split())
_WITH = re.compile(r"\b(?:with|plus|including|adding|after)\s+(?:an?\s+|the\s+)?$", re.I)
_DIFFERS = re.compile(r"\s*(?:more|less|greater|higher|lower|larger|smaller|longer|shorter|above|below|over|under|apart|each|every|extra|additional|margin|spare|short of)\b", re.I)
# numbers that were wrong, are replaced or belong to another state differ on purpose
FORMER = re.compile(r"(?<![a-z])(?:original(?:ly)?|as.?found|as.?received|before|old(?:er)?|former(?:ly)?|previous(?:ly)?|prior|earlier|vendor|submitted|supersed\w+"
                    r"|uncorrected|incorrect(?:ly)?|wrong(?:ly)?|initial(?:ly)?|baseline|draft|existing|correct(?:ed|s|ion)|revised?|revision|after|proposed|instead"
                    r"|rather|replac\w+|considered|alternative|spare|not|if|would|could|might|error|typo|mis\w+|discrepan\w+|differ(?:s|ence)?|conflict\w*"
                    r"|change[ds]?|vs\.?|versus|against|compared)(?![a-z])", re.I)
NOT_OK = re.compile(r"\b(?:ng|n\.g\.?|not ok|fail\w*|exceed\w*|not satisf\w+|unsatisf\w+|violat\w*|inadequate|unacceptable|"
                     r"insufficient|does not|do not|did not|is not|are not|cannot|non-?complian\w*|over(?:stress\w*)?|no|if|unless"
                     r"|would|should|must|shall|requires?|otherwise|deficien\w*|reject\w*|short(?:fall)?)\b|[\u2717\u2718\u274c\u2716]", re.I)


def about(text: str, extra: str = "") -> tuple[frozenset[str], dict[str, frozenset[str]]]:
  """The quantity's words and the case, axis and place named in `text`.

  `extra` holds words that only say where: a row's first cells, a section. A
  number with a unit among the words says where or when too: "at 15 ft".
  """
  name, context = set(), {}
  points = set()
  for m in [m for part in (text, extra) for m in _POINT.finditer(part)]:
    for mark in re.findall(_MARK, m[2]) if m[2] else [m[3]]:  # "grid 1" is not "case 1", but "pump P-101" is "P-101"
      points.add(mark.lower() if re.match(r"[A-Z]+-?\d", mark) else f"{'grid' if m[1].lower().startswith('grid') else m[1]} {mark}".lower())
  if points:
    context["point"] = points
  at = set()
  for part in (text, extra):
    at |= {f"{_plain(m[1]):g} years" for m in _YEARS.finditer(part)} | {f"{m[1]}-{m[2]} {_ONE_NAME[m[3]]}" for m in _RANGE.finditer(part)}
    at |= {measure(m) for m in VALUE.finditer(_RANGE.sub(" ", part)) if m[1] or unit_of(m[3])}
  if at:
    context["at"] = at
  for part, keep in ((text, True), (extra, False)):
    for match in WORD.finditer(VALUE.sub(" ", _YEARS.sub(" ", _POINT.sub(" ", part)))):
      # "max_shear" is two words, "C_s" is a symbol
      for word in [match[0]] if match[0].find("_") in (-1, 1) else match[0].split("_"):
        low = word.lower().strip("'/")
        low = low[:-2] if low.endswith("'s") else low
        if low in _GROUP_OF:
          group, sense = _GROUP_OF[low]
          context.setdefault(group, set()).add(sense)
        elif keep and low and low not in _STOP and low not in _LOWER:
          name.add(low[:-1] if len(low) > 4 and low.endswith("s") and not low.endswith("ss") else low)
  return frozenset(name), {k: frozenset(v) for k, v in context.items()}


def _words(text: str) -> frozenset[str]:
  """The words of a phrase that say what, and in which case, but not where or when."""
  name, context = about(text)
  return name.union(*(senses for group, senses in context.items() if group not in ("point", "at")))


def measure(m: re.Match[str]) -> str:
  """A match of VALUE in one spelling: "15 feet" and "15.0 ft" are "15 ft"."""
  unit = "USD" if m[1] else unit_of(m[3])
  return f"{number(m[2])[0]:g} {_ONE_NAME[unit] if unit else ''}".strip()


def number(text: str) -> tuple[float, float]:
  """A number and one unit in its last decimal place (0 for a whole number)."""
  raw = text.replace(",", "").lower()
  mantissa, _, power = raw.partition("e")
  places = len(mantissa.partition(".")[2])
  scale = 10.0 ** int(power or 0)
  return float(raw), (10.0 ** -places) * scale if places else 0.0


def unit_of(text: str | None) -> str:
  if not text:
    return ""
  return text if text in UNITS else _LOWER.get(text.lower(), "")


_KEY_UNITS = {"m3h": "m3/h", "m3hr": "m3/h", "m3s": "m3/s", "ft3s": "ft3/s", "lps": "L/s", "mps": "m/s", "kph": "km/h", "kipft": "kip-ft",
              "kft": "k-ft", "knm": "kN-m", "psig": "psi", "usd": "USD"}


def key_words(key: str) -> list[str]:
  """The words of a data key: "power_kW", "maxShear"."""
  return [part for word in re.split(r"[_\s]+", key) if word
          for part in ([word] if unit_of(word) or word.lower() in _KEY_UNITS else re.split(r"(?<=[a-z])(?=[A-Z])", word))]


def key_unit(words: list[str]) -> tuple[list[str], str | None]:
  """The words of a data key or a column name without the unit they end with, and
  the unit: "" when there is none, None for one this code does not hold."""
  if len(words) > 2 and f"{words[-2]}/{words[-1]}" in UNITS:
    return words[:-2], f"{words[-2]}/{words[-1]}"
  unit = (_KEY_UNITS.get(words[-1].lower()) or unit_of(words[-1])) if len(words) > 1 else ""
  if not unit or len(words[-1]) == 1 and re.fullmatch(r"(?i)zone|grid|phase|case|option|type|panel|line|class|group", words[-2]):
    return words, ""
  if len(words) > 2 and unit_of(words[-2]):
    return words, None  # cm2_s
  return words[:-1], unit


def claims(line: str, where: str = "", label: str = "", extra: str = "", unit: str = "") -> list[Claim]:
  """The numbers in one line of prose or one cell. `label` and `unit` come from
  the table around it and name the first number that is no part of a working;
  `extra` says where all of them hold."""
  text, found, lead = clean(line)[:4000], [], ""
  start = last = 0  # where the words for the next number begin; where the number before ended, with its place
  front: dict[str, frozenset[str]] = {}  # the case that stood before the last number
  skipped, spots = False, list(VALUE.finditer(text))
  if len(spots) > 40 and len(WORD.findall(text)) < len(spots):
    return []  # a row of data, not a statement
  tags = {at for p in _POINT.finditer(text) for at in range(*p.span())}
  named = False  # whether the label has found its number
  headed = HEADED.match(text)  # "Factored loads (kN): C1 1,240; C2 1,860"
  shared = unit_of(headed[2]) if headed else ""
  stops, shares = [0] + [m.end() for m in _ENDS.finditer(text)] + [len(text)], {}  # its sentences; "with a 25% margin" in one of them
  away: dict[int, bool] = {}  # the sentences about another state, by their start
  for i, m in enumerate(spots):
    kind, end = "USD" if m[1] else unit_of(m[3]), m.end()
    if m.start() < last:
      continue  # "at grid 3" behind the number before
    if kind == "in" and "." not in m[2] and _NOT_INCH.match(text, end):
      kind = ""
    if not kind and m.start() in tags or kind in ("W", "L") and re.fullmatch(r"[012](?:\.\d+)?[WL]", m[0]):
      continue  # "Phase 2 peak load is 600 kW", "1.2D + 1.6L"
    before, joined = text[start:m.start()], bool(last and _JOINED.fullmatch(_HELD.sub(" ", text[last:m.start()])))
    if not kind and (_REFERENCE.search(before) or _IS_DATE.match(text, end) or skipped and joined):
      start, last, skipped = end, end, True  # "lines 1 and 2", "12 March"
      continue
    skipped, first = False, max(s for s in stops if s <= m.start())
    under = bool(shared) and not kind and m.start() >= headed.end()
    kind = kind or (shared if under else "")
    if kind in ("%", "percent") and _WITH.search(before):
      what = WORD.search(text, end, end + 40)
      shares.setdefault(first, set()).add(f"{measure(m)} {what[0].lower() if what else ''}".strip())  # "15 % contingency"
    of, size = _OF.match(text, end), _LONG.match(text, end)
    if not of and _WHEN.search(before) and not _IS_AT.search(before):
      continue  # where or when, not what: the words before it still wait for their value
    noun = _NOUN.match(text, end)
    thing = kind and noun and not of and _ITS.search(before) and not _VERB.search(before)  # "the 28 day strength", "the 20 ft span"
    if thing and i + 1 < len(spots) and (UNITS[kind][1] == _TIME or _GETS.fullmatch(text, min(noun.end(), spots[i + 1].start()), spots[i + 1].start())):
      continue  # "the 28 day strength of the wall is 4,000 psi"
    head, after = before.rstrip(), text[end:end + 3].lstrip(" )]")
    operand = (head.endswith(("*", "/", "^", "+")) or head.endswith(("(", "[")) and not re.search(r"(?:[A-Za-z]{3,}|\b[A-Z]{1,3}-?\d+)\s+[(\[]$", head)
               or after[:1] in tuple("*/^+") or after[:2] == "- " or not kind and bool(_BEFORE_SYMBOL.match(text, end)))
    # the words since the last number, at most one clause back
    words = re.split(r"[.;:!?|](?:\s|$)|,\s(?=and\b|which\b|while\b|but\b)", before)[-1][-120:]
    if not WORD.search(words):
      # "= 5 ft" after a working belongs to what the working began with
      words = lead if head.endswith("=") else before[-120:] if head.endswith(":") else ""
    elif "=" in words or not operand:
      lead = words.split("=")[0]
      words = words if not operand else ""
    value, step = number(m[2])
    if not math.isfinite(value):
      start = last = end
      continue
    if (not operand and (thing or kind and size and not of and not _VERB.search(before))
        and (about(words)[0] or thing and UNITS[kind][1] == _LENGTH)):
      # "the 20 ft span", "a slab 6 in thick": it has a name of its own, and the words before it wait on
      near = " ".join(WORD.findall(words)[-2:]) + " " + _MEASURE[size[1]] if size else noun[1]
      found.append(Claim(m[0].strip(), value, step, kind, *about(near, extra), where=where, line=line.strip()[:300], full=line, aside=True, at=m.start()))
      continue
    # what stands behind the number: what it is of, then where and when it holds
    if of or size:
      end = (of or size).end()
      words = of[1] if of else f"{words} {_MEASURE[size[1]]}"
    if under and not operand:
      words = f"{headed[1]} {words}"
    if named:
      label = unit = ""
    named = not operand
    name, front_now = about(f"{label} {words}", extra)
    if not name and not operand and kind and not joined and noun:
      name, front_now = about(noun[1], f"{extra} {words}")
      end = noun.end()
    rest, behind = text[end:end + 80], ""
    if _BEHIND.match(rest):
      marks = [p.span() for p in _POINT.finditer(rest)]
      breaks = [b.start() for b in _NEXT.finditer(rest)] + [n.start() - end for n in spots[i + 1:i + 9] if not _WHEN.search(rest[:max(0, n.start() - end)])]
      behind = rest[:min([b for b in breaks if b >= 0 and not any(p < b < q for p, q in marks)] + [len(rest)])]
    context = dict(front_now)
    for group, senses in about("", behind)[1].items():
      context[group] = context.get(group, frozenset()) | senses
    if operand:
      name = frozenset()
    elif not name and joined and found and (not found[-1].unit or found[-1].unit == (kind or unit)):
      # "0.4 to 0.6 in", "3 kip at A and 5 kip at B": two values of one thing
      name, found[-1].unit = found[-1].name, kind or unit
      context, front_now = {**front, **context}, {**front, **front_now}
    if first in shares and kind not in ("%", "percent"):  # the value holds with that share
      context["at"] = context.get("at", frozenset()) | shares[first]
    until = min(s for s in stops if s > m.start())
    if first not in away:
      away[first] = bool(FORMER.search(text, first, until) or _IF.match(text, first, until))
    loose = bool(away[first] or _BOUND.search(text, max(first, m.start() - 80), m.start()) or _RANGES.match(text, m.end())
                 or _DIFFERS.match(text, m.end()))
    ahead = [part for part in _CLAUSES.split(text[max(first, spots[i - 1].end() if i else 0):m.start()]) if WORD.search(part)]
    rest = text[m.end():min(until, spots[i + 1].start() if i + 1 < len(spots) else until)]
    rider, intro = (_words(part) - _PLAIN_WORDS - name for part in (_CLAUSES.split(rest)[0], " ; ".join(ahead[:-1])))
    working = text[max(0, m.start() - 200):m.start()]
    found.append(Claim(m[0].strip(), value, step, kind or ("" if operand else unit), name, context, where=where, line=line.strip()[:300], full=line, at=m.start(), part=operand, loose=loose, rider=rider, intro=intro,
                       method=not operand and bool(re.search(r"\d\D{0,12}[*/+^-]\D{0,12}\d[^.;|]*=\s*[$(]*$", working))))
    # "a <= b" and "a, below the limit of b": b is a's limit
    if len(found) > 1:
      a, b = found[-2], found[-1]
      if dims(a) == dims(b) and re.fullmatch(
          r"[\s,()]*(?:[\u2264<\u2265>]|(?:is |are |which is |being |well )*(?:below|within|less than|under|against|vs\.?|versus)"
          r"\b[^.;0-9]{0,60})\s*[\s($]*", before):
        a.limit = b
    start = last = end + len(behind)
    front = front_now
  ends = [m.start() for m in _ENDS.finditer(text)]
  parts: dict[int, list[Claim]] = {}
  for c in found:
    parts.setdefault(sum(e < c.at for e in ends), []).append(c)
  for part in parts.values():
    for c in part:
      c.beside = frozenset((dims(x), x.base) for x in part if x is not c and x.unit)
  return found


def apart(a: Claim, b: Claim) -> bool:
  """Whether both stand beside another measure that the other side does not have:
  "3 m below grade: 20 kPa" and "8 m below grade: 50 kPa" are two cases."""
  def lacks(one, two):
    near = two.beside | {(dims(two), two.base)}
    return any(not any(d == e and abs(x - y) <= 0.01 * max(abs(x), abs(y)) for e, y in near) for d, x in one.beside)
  return lacks(a, b) and lacks(b, a)


def ridden(a: Claim, b: Claim) -> bool:
  """Whether the words around one say something of it that the other does not say:
  "40 L/s in the second stage"."""
  return any((x.rider | x.intro) - y.name - y.rider - y.intro - frozenset().union(*y.context.values()) for x, y in ((a, b), (b, a)))


def dims(claim: Claim) -> tuple[Any, ...]:
  return UNITS[claim.unit][1] if claim.unit else ()


def case(c: Claim) -> tuple[tuple[str, tuple[str, ...]], ...]:
  """The case, axis, place and row a value is of. A cost has no load case."""
  skip = ("load", "axis", "method", "position") if c.unit == "USD" else ()
  return tuple(sorted((k, tuple(sorted(v))) for k, v in c.context.items() if k not in skip))


def comparable(a: Claim, b: Claim) -> str:
  """same, likely, unclear or different: whether two values are of one quantity in one case.

  "likely" when neither side names a case, an axis or a place, and the quantity
  has a unit and a name of three words or more. "unclear" when a side leaves
  that open: code must not call it a conflict.
  """
  if dims(a) != dims(b):
    return "different" if a.unit and b.unit else "unclear"
  if not a.name or not b.name:
    return "unclear"
  if a.name != b.name:
    return "unclear" if a.name & b.name else "different"
  one, two = dict(case(a)), dict(case(b))
  if any(not set(one[k]) & set(two[k]) for k in one.keys() & two.keys()):
    return "different"
  if not a.unit and max(abs(a.value), abs(b.value)) > 30 * min(abs(a.value), abs(b.value)):
    return "unclear"  # 0.6 and 1215 without units: a factor beside a force
  if one != two:
    return "unclear"
  if one.keys() - {"stat", "side"}:
    return "same"
  return "likely" if a.unit and len(a.name) > 2 else "unclear"


def _last_digit(c: Claim) -> float:
  """One unit in the last digit that counts, in base units. In a whole number that
  is the last one but its zeros, and at least two digits count: 12 is 1, 2800 is 100."""
  if c.step:
    return c.base_step
  digits = str(abs(int(c.value)))
  zeros = len(digits) - len(digits.rstrip("0"))
  return 10.0 ** max(0, min(zeros, len(digits) - 2)) * (UNITS[c.unit][0] if c.unit else 1.0)


def compare(a: Claim, b: Claim, limit: Claim | None = None, tolerance: float = 0.0) -> str:
  """same, last digit, different, or verdict when a limit lies between them.

  `tolerance` is the task's own, as a share of the value; there is no other.
  """
  x, y = a.base, b.base
  if x * y < 0 and (x + y == 0 or abs(x + y) <= max(a.base_step, b.base_step) / 2):
    return "same"  # -0.61 in and 0.61 in of settlement: a sign convention
  tiny = 1e-9 * max(abs(x), abs(y), 1e-9)
  if limit is not None and dims(limit) == dims(a) and (x <= limit.base + tiny) != (y <= limit.base + tiny):
    return "verdict"
  gap, step = abs(x - y), max(a.base_step, b.base_step)
  if gap <= max(step / 2, tolerance * max(abs(x), abs(y))) + tiny:
    return "same"
  p, q = _last_digit(a), _last_digit(b)
  if p != q and gap <= max(p, q) / 2 + tiny:
    return "same"  # one is the other, rounded: 12 kip and 12.4 kip
  return "last digit" if gap <= step + tiny else "different"


# --- arithmetic shown in a file ---------------------------------------------------

_TOKEN = re.compile(r"\s*(?:(" + _NUM.replace("[-+]?", "", 1) + r")(?:\s*-?(" + _UNIT + r")(?![\w/]))?|(log10|ln|sqrt)(?=\s*\()|([-+*/^()\[\]]))")
# what a missing conversion looks like: then the working is not judged
_CONVERTS = (12, 24, 27, 60, 100, 144, 1000, 1728, 2000, 3600, 5280, 8760, 43560, 1e6, 7.48052, 62.4, 25.4, 304.8, 3.28084, 4.44822,
             47.8803, 6.89476, 14.5939, 1.35582, 3.41214, 745.7, 1.34102, 10.7639, 35.3147, 2.20462, 9.81, 32.2, 8.33, 3412.14,
             1.46667, 3.6, 448.83, 1.60934, 1055.06, 3.78541)
_FACTORS = _CONVERTS + (2, 3, 9, 10, 500, 3**0.5, math.pi)


class Skip(ValueError):
  """An expression this code does not judge."""


class _Sum:
  """Reads one arithmetic expression of numbers with units; Skip on anything else."""

  def __init__(self, text: str):
    self.items, at, self.loose, self.ops = [], 0, 0.0, 0
    self.bare: list[float] = []  # by what the result may be off: a conversion written out, or "20 ft^2" for (20 ft)^2
    text = text.strip()
    while at < len(text):
      m = _TOKEN.match(text, at)
      if not m:
        raise Skip(text[at:at + 20])
      self.items.append(m.groups())
      at = m.end()
      while at < len(text) and text[at] == " ":
        at += 1
    self.i = 0

  def peek(self) -> str:
    if self.i >= len(self.items):
      return ""
    num, _, func, op = self.items[self.i]
    return "num" if num else func or op

  def whole(self):
    out = self.add()
    if self.peek():
      raise Skip("unread rest")
    return out

  def add(self):
    value, dim = self.mul()
    while self.peek() in ("+", "-"):
      sign = self.peek()
      self.i += 1
      self.ops += 1
      other, dim2 = self.mul()
      if dim != dim2:
        raise Skip("a sum of different units")
      value = value + other if sign == "+" else value - other
    return value, dim

  def mul(self):
    value, dim = self.power()
    while self.peek() in ("*", "/", "(", "[", "log10", "ln", "sqrt"):
      sign = self.peek()
      if sign in "*/":
        self.i += 1
      self.ops += 1
      other, dim2 = self.power()
      if len(dim) != 6 or len(dim2) != 6:
        raise Skip("a unit that is not multiplied")
      if sign == "/":
        if not other:
          raise Skip("division by zero")
        value, dim = value / other, tuple(p - q for p, q in zip(dim, dim2))
      else:
        value, dim = value * other, tuple(p + q for p, q in zip(dim, dim2))
    return value, dim

  def power(self):
    value, dim = self.atom()
    if self.peek() == "^":
      self.i += 1
      self.ops += 1
      sign = -1 if self.peek() == "-" else 1
      self.i += sign < 0
      n, none = self.atom()
      if any(none) or value <= 0 or len(dim) != 6 or abs(n) > 20:
        raise Skip("a power")
      value, dim = value ** (sign * n), tuple(sign * n * p for p in dim)
    return value, dim

  def atom(self):
    kind = self.peek()
    if not kind:
      raise Skip("ends early")
    num, unit, func, _ = self.items[self.i]
    self.i += 1
    if num:
      value, step = number(num)
      if value:
        self.loose += step / 2 / abs(value)
      factor, dim = UNITS[unit] if unit else (1.0, (0,) * 6)
      if unit:
        off = value ** (dim[0] - 1) if dim[0] in (2, 3) and not any(dim[1:]) else 0.0
      else:
        off = value if any(abs(value * f - 1) < 0.005 or abs(value / f - 1) < 0.005 for f in _CONVERTS) else 0.0
      if off and len(self.bare) < 8:
        self.bare += [off] + [off * other for other in self.bare]
      return value * factor, dim
    if kind == "-":
      self.ops -= 1  # a sign, not a working
      value, dim = self.atom()
      return -value, dim
    if func:
      value, dim = self.atom()
      if any(dim) or value <= 0:
        raise Skip("a function of a unit")
      self.ops += 1
      return {"log10": math.log10, "ln": math.log, "sqrt": math.sqrt}[func](value), dim
    if kind in "([":
      out = self.add()
      if self.peek() not in (")", "]"):
        raise Skip("an open bracket")
      self.i += 1
      return out
    raise Skip(kind)


def _working(text: str) -> tuple[str, _Sum, float, tuple[float, ...]] | None:
  """The longest expression that `text` ends with, evaluated, or None."""
  for start in [m.start() for m in re.finditer(r"(?<![\w.])[(\d]|\b(?:log10|ln|sqrt)\b", text)][:12]:
    before = text[:start].rstrip()
    if re.search(r"[*/^+(\[-]$", before) and before[-1:] != "(":
      continue  # an operand is missing on the left
    if re.search(r"(?:^|[^A-Za-z])(?:[A-Za-z\u0370-\u03ff]\w{0,2}|\w+_\w+|\))$", before):
      continue  # a symbol times the rest
    try:
      expression = _Sum(text[start:])
      value, dim = expression.whole()
    except (Skip, OverflowError, ValueError, ZeroDivisionError):
      continue
    return (text[start:].strip(), expression, value, dim) if expression.ops else None
  return None


def recompute(line: str) -> list[tuple[str, str, float, str]]:
  """Checks each working in a line, `numbers = number`.

  Returns (expression, stated result, computed value in the result's unit,
  "wrong" or "doubtful") for those that do not come out. A working whose units
  do not fit, or that a unit conversion would explain, is not judged.
  """
  out = []
  text = re.sub(r"(?<=[A-Za-z0-9)\]])\s+x\s+(?=[\d(\[])", " * ", clean(line)[:4000])  # "12.5 ft x 10 ft"
  parts = re.split(r"([=\u2264\u2265<>;:]|(?<!\d),|,(?!\d))", text)
  for left, sign, right in zip(parts[::2], parts[1::2], parts[2::2]):
    m = VALUE.match(right.strip()) if sign == "=" and not re.search(r"\d/\d{1,2}/\d", left) else None
    if not m or not re.search(r"\d.*[*/^+(-].*\d", left) or re.match(r"\s*[*/^+(-]", right.strip()[m.end():]):
      continue
    read = _working(left)
    if not read:
      continue
    left, expression, value, dim = read
    unit = "USD" if m[1] else unit_of(m[3])
    stated, step = number(m[2])
    factor, want = UNITS[unit] if unit else (1.0, (0,) * 6)
    fits = tuple(round(p, 6) for p in dim) == tuple(want) if len(want) == 6 else False
    computed = value / factor if fits else value
    if not stated or not computed:
      continue
    # the numbers shown are rounded: their half steps, and never less than 1 %
    room = max(0.01, expression.loose + step / 2 / abs(stated))
    ratio = computed / stated
    if abs(ratio - 1) <= room:
      continue
    if not any(dim) and any(abs(r / f / g - 1) <= room for f in (1, *_FACTORS) for g in (1, 12, 100, 1000, 1e6) for r in (ratio, 1 / ratio)):
      continue  # "25.5 x 2400 = 61.2 t": no unit says that nothing was converted
    if fits and any(abs(r / f - 1) <= room for f in expression.bare for r in (ratio, 1 / ratio)):
      continue  # "150 pcf * 8 in / 12 = 100 psf": the conversion is written out
    if not fits and (any(dim) or unit or any(
        abs(ratio / f - 1) <= room or abs(ratio * f - 1) <= room for f in _FACTORS)):
      # units missing on one side, or a conversion the line does not show
      if not (unit and not any(dim)) or any(
          abs(r / f / g - 1) <= room for f in _FACTORS for g in (1, 12, 1000, 0.001) for r in (ratio, 1 / ratio)):
        continue
    if fits and any(dim) and expression.bare:  # what it gives with its conversion
      computed = min([computed] + [v for f in expression.bare for v in (computed * f, computed / f)], key=lambda v: abs(v - stated))
    out.append((left[-160:], m[0].strip(), computed,
                "wrong" if (fits or not unit) and abs(ratio - 1) > max(0.05, 1.5 * room)
                and (unit or not re.match(r"\s*[A-Za-z$\u20ac\u00a3%]", right.strip()[m.end():])) else "doubtful"))  # "= 61.2 cy": a unit not known here
  return out


_FACTOR = re.compile(r"\s*(?:[*/^(]|(?:[A-Za-z]{1,2}|[A-Za-z]+_\w+|[\u0370-\u03ff]\w*)(?![A-Za-z]))(?!\s*(?:$|[.;,)]))")


def untrue(line: str) -> list[tuple[Claim, str, Claim]]:
  """The statements "a <= b" in a line that do not hold, unless the line says so."""
  text = clean(line)[:4000]
  if not re.search("[\u2264\u2265<>]", text) or NOT_OK.search(text):
    return []
  out = []
  found = claims(line)
  spots = [m for m in VALUE.finditer(text)]
  by_text = {}
  for c in found:
    by_text.setdefault(c.text, c)
  for one, two in zip(spots, spots[1:]):
    op = text[one.end():two.start()].strip(" $(")
    a, b = by_text.get(one[0].strip()), by_text.get(two[0].strip())
    if op not in ("\u2264", "\u2265", "<", ">") or a is None or b is None:
      continue
    if a.unit and b.unit and dims(a) != dims(b):
      continue
    # "<= 0.6 A_g f_y": only the first factor of the limit; "per 100 ft < 0.1": not the value
    if _FACTOR.match(text[two.end():]) or _WHEN.search(text[:one.start()]):
      continue
    pairs = [(a.base, b.base) if a.unit and b.unit else (a.value, b.value)]
    if "%" in (a.unit, b.unit) and a.unit != b.unit:  # "96% <= 1.0"
      pairs.append((a.value / (100 if a.unit else 1), b.value / (100 if b.unit else 1)))
    holds = any({"\u2264": x <= y + r, "\u2265": x >= y - r, "<": x < y + r, ">": x > y - r}[op]
                for x, y in pairs for r in [1e-9 * max(abs(x), abs(y), 1e-9)])
    # part of "a - b <= c" or a range: not the whole left side
    if not holds and not re.search(r"[*/+^-]\s*\(?\s*$", text[:one.start()]):
      out.append((a, op, b))
  return out
