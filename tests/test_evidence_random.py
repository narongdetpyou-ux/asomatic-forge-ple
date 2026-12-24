# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""E02 on made-up sets of a memo, a schedule and a table, in many wordings: nothing
may be said of a right set, and most planted mistakes are found. The sets follow
from their seeds. All numbers and sentences here are made up."""

import collections
import random
import unittest

import rig  # pylint: disable=unused-import  # skips on a bare Python
import evidence  # pylint: disable=g-bad-import-order

R = random.Random()

# (tags, thing, [(column names, prose names, [(unit in text, factor)], low, high, decimals)])
KINDS = [
    (["P-{}", "PMP-{}"], "pump", [
        (["flow_lps", "Duty flow (L/s)", "Flow (L/s)"], ["duty flow", "flow"], [("L/s", 1), ("m3/h", 3.6)], 5, 90, 0),
        (["head_m", "Total head (m)"], ["total head", "head"], [("m", 1), ("ft", 3.28084)], 8, 60, 0),
        (["motor_kW", "Motor (kW)"], ["motor rating", "motor"], [("kW", 1)], 2, 75, 1),
        (["npsh_m", "NPSH available (m)"], ["NPSH available"], [("m", 1)], 3, 11, 1),
    ]),
    (["F{}", "PF-{}"], "footing", [
        (["width_ft", "Width (ft)"], ["width"], [("ft", 1)], 4, 14, 1),
        (["pressure_ksf", "Bearing pressure (ksf)"], ["bearing pressure"], [("ksf", 1), ("psf", 1000)], 1, 6, 2),
        (["settlement_in", "Settlement (in)"], ["settlement", "total settlement"], [("in", 1), ("mm", 25.4)], 0.2, 1.4, 2),
        (["column_load_kip", "Column load (kip)"], ["column load"], [("kip", 1)], 60, 700, 0),
    ]),
    (["B{}", "G-{}"], "beam", [
        (["moment_kipft", "Moment (kip-ft)"], ["moment", "factored moment"], [("kip-ft", 1)], 40, 600, 1),
        (["shear_kip", "Shear (kip)"], ["shear", "end shear"], [("kip", 1)], 8, 90, 1),
        (["deflection_in", "Live load deflection (in)"], ["live load deflection"], [("in", 1)], 0.2, 1.3, 2),
        (["span_ft", "Span (ft)"], ["span"], [("ft", 1)], 12, 45, 0),
    ]),
    (["LP-{}", "DP-{}"], "panel", [
        (["load_kVA", "Load (kVA)"], ["connected load", "load"], [("kVA", 1)], 20, 220, 0),
        (["current_A", "Current (A)"], ["current", "load current"], [("A", 1)], 25, 270, 1),
        (["breaker_A", "Breaker (A)"], ["breaker", "breaker rating"], [("A", 1)], 60, 400, 0),
        (["voltage_drop_pct", "Voltage drop (%)"], ["voltage drop"], [("%", 1)], 0.6, 2.9, 2),
    ]),
    (["AHU-{}", "RTU-{}"], "unit", [
        (["supply_cfm", "Supply air (cfm)"], ["supply air", "supply airflow"], [("cfm", 1)], 2000, 24000, -2),
        (["outdoor_cfm", "Outdoor air (cfm)"], ["outdoor air"], [("cfm", 1)], 400, 6000, -2),
        (["cooling_kW", "Cooling (kW)"], ["cooling capacity", "cooling"], [("kW", 1)], 20, 240, 0),
        (["static_in", "Static pressure (in)"], ["external static pressure", "static pressure"], [("in", 1)], 0.8, 4.5, 1),
    ]),
    (["Zone {}", "Level {}"], "space", [
        (["area_m2", "Area (m2)"], ["area", "floor area"], [("m2", 1)], 80, 4000, 0),
        (["occupants", "Occupant load"], ["occupant load", "occupant count"], [("", 1), ("persons", 1)], 12, 600, 0),
        (["travel_m", "Travel distance (m)"], ["travel distance"], [("m", 1)], 12, 75, 0),
        (["exit_width_mm", "Exit width (mm)"], ["exit width"], [("mm", 1)], 900, 3600, -1),
    ]),
]


def fmt(v, d, sep=True):
  if d <= 0:
    return f"{int(round(v, d)):,}" if sep else str(int(round(v, d)))
  return f"{v:.{d}f}"


def build(kind):
  tags, thing, cols = kind
  style, n = R.choice(tags), R.randint(2, 6)
  marks = [style.format(i) for i in R.sample(range(1, 13), n)]
  cols = R.sample(cols, R.randint(2, 4))
  rows = {m: [round(R.uniform(c[3], c[4]), c[5]) for c in cols] for m in marks}
  return thing, marks, cols, rows


def csv_of(marks, cols, rows, wrong=None):
  """A schedule; `wrong` maps (row, column) to a number planted there."""
  out = ["tag," + ",".join(c[0][0] for c in cols)]
  for m in marks:
    out.append(",".join([m] + [fmt((wrong or {}).get((m, i), rows[m][i]), c[5], False) for i, c in enumerate(cols)]))
  return "\n".join(out) + "\n"


def md_of(marks, cols, rows, which):
  out = ["| Tag | " + " | ".join(cols[i][0][1] for i in which) + " |", "|" + "---|" * (len(which) + 1)]
  for m in marks:
    out.append(f"| {m} | " + " | ".join(fmt(rows[m][i], cols[i][5]) for i in which) + " |")
  return "\n".join(out) + "\n"


def said(cols, rows, m, i):
  """A name of the column and its number for the row, as a sentence has them."""
  c = cols[i]
  unit, f = R.choice(c[2]) if R.random() < 0.3 else c[2][0]
  v = rows[m][i] * f
  d = c[5] if f == 1 else max(0, c[5] + (1 if f < 10 else 0)) if f != 1000 else 0
  text = fmt(v, d)
  return R.choice(c[1]), f"{text} {unit}".replace(" %", "%").strip()


def memo_of(thing, marks, cols, rows, trick):
  """A memo that says some of the numbers and, with `trick`, things that sound like them."""
  out = ["# Design memo", ""]
  for m in marks:
    if R.random() < 0.3:
      continue
    ids = [i for i in range(len(cols)) if R.random() < 0.75] or [0]
    R.shuffle(ids)
    facts = [said(cols, rows, m, i) for i in ids]
    out.append((
        f"{m}: " + ", ".join(f"{a} {b}" for a, b in facts) + ".",
        f"The {thing} {m} has a {facts[0][0]} of {facts[0][1]}" + "".join(f" and a {a} of {b}" for a, b in facts[1:]) + ".",
        f"For {m} the " + "; the ".join(f"{a} is {b}" for a, b in facts) + ".",
        f"- **{m}** - " + "; ".join(f"{a} = {b}" for a, b in facts),
        " ".join(f"The {a} at {m} is {b}." for a, b in facts),
        " ".join(f"The {a} is {b} at {m}." for a, b in facts),
        f"{m} was checked first. Its {facts[0][0]} is {facts[0][1]}." + "".join(f" The {a} is {b}." for a, b in facts[1:]),
        f"{thing.capitalize()} {m} ({facts[0][0]} {facts[0][1]})"
        + (" works with " + " and ".join(f"{a} {b}" for a, b in facts[1:]) if facts[1:] else " is acceptable") + ".",
        f"- {m}: " + ", ".join(b for _, b in facts),
        f"{thing.capitalize()} {m} takes " + " and ".join(b for _, b in facts) + ".",
    )[R.randint(0, 9)])
    if trick and R.random() < 0.5:
      i = R.randrange(len(cols))
      a, b = said(cols, rows, m, i)
      v, u, d = rows[m][i], cols[i][2][0][0], cols[i][5]
      x = lambda f: (fmt(v * f, d) + " " + u).strip()
      other = R.choice([q for q in marks if q != m])
      out.append(R.choice([
        f"With a 25% margin the design {a} of {m} is {x(1.25)}.",
        f"The {a} of {m} stays below the limit of {x(1.4)}.",
        f"The {a} of {m} must not exceed {x(1.3)}; it is {b}.",
        f"The vendor's sheet gave {x(0.8)} for the {a} of {m}.",
        f"An earlier issue had a {a} of {x(0.7)} for {m}.",
        f"{m} and {other} share a header, whose {a} is {x(2.2)}.",
        f"The {a} of {m} is {fmt(abs(v) * 0.3, d)} {u} more than that of {other}.",
        f"The minimum {a} for {m} is {x(0.5)}.",
        f"The average {a} of all {len(marks)} is {x(1.1)}.",
        f"The total {a} is {x(3.1)}.",
        f"A spare {thing} with a {a} of {x(1.7)} was considered.",
        f"If {m} is replaced, its {a} rises to {x(1.5)}.",
        f"{m} has room for a {a} of up to {x(1.6)}.",
        f"The {a} of the existing {thing} was {x(0.9)}.",
        f"The test at {m} showed a {a} of {x(1.02)}.",
        f"Peak {a} at {m}: {x(1.35)}.",
        f"{a.capitalize()} per metre at {m} is {x(0.1)}.",
        f"Next to {m}, the old {thing} had a {a} of {x(0.6)}.",
        f"{m} replaces two smaller ones with a {a} of {x(0.55)} each.",
        f"In winter the {a} of {m} drops to {x(0.75)}.",
        f"The {a} between {m} and {other} differs by {x(0.2)}.",
        f"{m} was sized for a {a} of {x(1.15)}.",
        f"{m} is fed by a {x(1.2)} supply.",
        f"{m}: {b} now, {x(1.3)} after the extension.",
        f"{m} (spare of {x(0.9)} kept in the store).",
        f"{m} loses {x(0.1)} on the way.",
        f"{m} was {x(0.8)} in the tender.",
        f"{m}: {x(1.45)} for one hour.",
        f"{m}, next to a {x(0.65)} {thing}.",
        f"{m} and {other} together: {x(1.9)}.",
        f"{m} can take {x(1.8)}.",
        f"{m} needs {x(0.7)} more than {other}.",
      ]))
  if R.random() < 0.2:
    i = R.randrange(len(cols))
    facts = [said(cols, rows, m, i) for m in marks]
    out.append(f"The {facts[0][0]} is " + ", ".join(f"{b} ({m})" for m, (_, b) in zip(marks, facts)) + ".")
  for _ in range(R.randint(1, 5) if trick else 0):
    m, o = R.sample(marks, 2)
    i = R.randrange(len(cols))
    (a, v), (_, w) = said(cols, rows, m, i), said(cols, rows, o, i)
    u, d, big = cols[i][2][0][0], cols[i][5], max(marks, key=lambda q: rows[q][i])
    x, bigv = ((fmt(n, d) + " " + u).strip() for n in (rows[m][i] * R.choice([0.4, 0.6, 0.85, 1.2, 1.5, 2.5]), rows[big][i]))
    out.append(R.choice([
      f"{m} and {o} have a {a} of {v} and {w}.",
      f"{m} and {o} have a {a} of {v} and {w} respectively.",
      f"The {a} is {v} for {m} and {w} for {o}.",
      f"{o} has a larger {a} than {m}: {w} against {v}.",
      f"Unlike {m}, {o} has a {a} of {w}.",
      f"{m}, which works with {o}, has a {a} of {v}.",
      f"The {a} of {m} is {v}; that of {o} is {w}.",
      f"{a.capitalize()}: {m} {v}, {o} {w}.",
      f"{v} is the {a} of {m}.",
      f"{m}'s {a} ({v}) is not that of {o} ({w}).",
      f"Between {m} and {o} the {a} goes from {v} to {w}.",
      f"The {a} at {m} is {v}, at {o} {w}.",
      f"{m} and {o} are acceptable, with a {a} of {bigv} at most.",
      f"{m} serves {o}; its {a} is {v}.",
      f"The largest {a} is {bigv}, at {big}.",
      f"The next size up from {m} has a {a} of {x}.",
      f"{m}: {a} {v} ({x} with the standby unit running).",
      f"{m}: {a} {v} in summer and {x} in winter.",
      f"{m}: {a} {v}, {x} during start-up.",
      f"At start-up the {a} of {m} is {x}.",
      f"For a {a} of {x}, {m} needs a larger frame.",
      f"Two units like {m} give a {a} of {x}.",
      f"The code value for the {a} of {m} is {x}.",
      f"Measured {a} at {m}: {x}.",
      f"{m} has a rated {a} of {x}.",
      f"The {a} of {m} in the second stage is {x}.",
      f"The {a} of {m} is {v}. In the second stage it is {x}.",
      f"The {a} of {m} is {v}, and {x} in the second stage.",
      f"The {a} of {m} is {x} in the second stage.",
      f"The {a} of {m} is {x} during maintenance.",
      f"With one unit off, the {a} of {m} is {x}.",
      f"{m} on its own: {a} {x}.",
      f"The {a} at {m} reaches {x} when {o} is off.",
      f"Assuming a {a} of {x} for {m}, the cost is 12% lower.",
      f"The {a} for {m} by hand calculation: {x}.",
      f"The {a} of {m} is {x} per bay.",
      f"The {a} of {m} is {x} on the north side.",
      f"The {a} of {m} is {v} on the north side and {x} on the south side.",
      f"The sum of the {a} of {m} and {o} is {x}.",
      f"The {a} upstream of {m} is {x}.",
      f"The {a} downstream of {m} is {x}.",
      f"{m} was tested with a {a} of {x}.",
      f"The mean {a} of {m} and {o} is {x}.",
      f"Without the lining the {a} of {m} is {x}.",
      f"The {a} of {m} for the 50-year event is {x}.",
      f"Net {a} at {m} is {x}.",
      f"## {m}\n\nThe {a} is {v}.\n\n## {o}\n\nThe {a} is {w}.\n\n## General",
      f"## {m}\n\nThe {a} is {v}.\n\n## General\n\nThe {a} of the site is {x}.",
      f"| Item | {m} | {o} |\n|---|---|---|\n| {a} | {v} | {w} |",
      f"| Case | {a} |\n|---|---|\n| {m} winter | {x} |\n| {m} summer | {v} |",
    ]))
  return "\n".join(out) + "\n"


def conflicts(files):
  found = evidence.Evidence("Prepare the design. Write memo.md, schedule.csv and book.md.", "/app").check(
      {"/app/" + name: text for name, text in files.items()}, {}, "", {})
  return {(f.where, f.problem): f.status for f in found if f.kind == "conflict" and f.status in ("confirmed", "uncertain")}


def trial(tally):
  """One right set, and the same with one wrong number in its schedule."""
  thing, marks, cols, rows = build(R.choice(KINDS))
  memo = memo_of(thing, marks, cols, rows, R.random() < 0.7)
  which = [i for i in range(len(cols)) if R.random() < 0.7] or [0]
  files = {"memo.md": memo, "schedule.csv": csv_of(marks, cols, rows)}
  if R.random() < 0.4:
    files["book.md"] = md_of(marks, cols, rows, which)
  right = conflicts(files)
  tally.update(f"wrongly {status}" for status in right.values())
  m, i = R.choice(marks), R.randrange(len(cols))
  value = rows[m][i]
  bad = round(value * R.choice([0.5, 0.7, 1.3, 1.6, 2, 10, 0.1]), cols[i][5]) or value * 3
  if not ("book.md" in files and i in which
          or any(m in line and any(name.lower() in line.lower() for name in cols[i][1]) for line in memo.splitlines())):
    return  # no other file has this number
  new = [status for key, status in conflicts({**files, "schedule.csv": csv_of(marks, cols, rows, {(m, i): bad})}).items() if key not in right]
  tally.update(["planted"] + ["found"] * bool(new))


class RandomSets(unittest.TestCase):

  def test_right_sets_and_planted_mistakes(self):
    tally = collections.Counter()
    for seed in range(300):
      R.seed(seed)
      trial(tally)
    self.assertEqual(tally["wrongly confirmed"], 0, tally)
    self.assertLessEqual(tally["wrongly uncertain"], 1, tally)
    self.assertGreater(tally["planted"], 180, tally)
    self.assertGreater(tally["found"], 0.6 * tally["planted"], tally)


if __name__ == "__main__":
  unittest.main()
