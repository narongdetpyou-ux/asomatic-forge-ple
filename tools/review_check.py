#!/usr/bin/env python3
"""Offline checks of the review after an early answer (designs/reviewer_plan_v3.md,
quick level): a scripted model on real bash, as in rescue_check.py.

Run: python3 tools/review_check.py [name filters]
"""

import asyncio
import json
import os
import sys
import time
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import rescue_check as rc  # pylint: disable=g-import-not-at-top
from rescue_check import expect, events, make, write, FakeModel, READ, MK_DOCX, ADD_TABLE  # pylint: disable=g-import-not-at-top

harness, forge, taskbridge = rc.harness, rc.forge, rc.taskbridge

TASK = ("Write the beam design report to /app/output/report.docx. State the governing load combination"
        " and give demand and capacity for each check.")
MAKE = ("bash", {"command": "python3 - <<'EOF'\n" + MK_DOCX + "EOF"})
FIX = ("bash", {"command": "python3 - output/report.docx <<'EOF'\n" + ADD_TABLE + "EOF"})


def is_review(kw):
  return kw["messages"][0]["content"] == harness.REVIEW_SYSTEM


def reviewer(*answers):
  """Answers the reviewer's calls in turn (text, or an exception to raise)."""
  queue = list(answers)

  async def answer(kw):
    assert is_review(kw), "only the reviewer calls without streaming here"
    step = queue.pop(0) if queue else json.dumps({"findings": []})
    if isinstance(step, Exception):
      raise step
    if callable(step):
      return await step(kw)
    return step if isinstance(step, str) else json.dumps(step)
  return answer


def steps(*replies):
  """The working model's replies in turn: (text, calls[, delay]); the last one repeats."""
  replies = list(replies)
  count = {"n": 0}

  def script(kw, t):
    del kw, t
    i = min(count["n"], len(replies) - 1)
    count["n"] += 1
    text, calls, *delay = replies[i]
    return (delay[0] if delay else 0.02, text, calls)
  return script


MAJORS = {"findings": [
    {"check": "E3", "severity": "major", "file": "output/report.docx", "where": "B1",
     "file_quote": "utilisation 0.82 under 1.2G+1.5Q", "problem": "The 0.82 ratio has no demand or capacity.",
     "fix": "Add a checks table with demand and capacity."},
    {"check": "E8", "severity": "major", "task_quote": "give demand and capacity for each check",
     "problem": "No check gives demand and capacity."},
    {"check": "E2", "severity": "major", "file_quote": "words that are nowhere in the file",
     "problem": "A made-up quote: dropped."},
]}


def review_events():
  return [e for e in rc.EVENTS if e["ev"] == "review"]


def stream_requests(fake):
  return [kw for _, kw in fake.requests if kw.get("stream")]


async def test_v1_round_trip():
  harness.REVIEW_MODE = "quick"
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])
  script, seen = steps(("", [MAKE]), ("Done: output/report.docx.", []), ("", [FIX]),
                       ("Done again: the checks table is added.", [])), []

  def watch(kw, t):
    seen.append(agent.ledger.render())
    return script(kw, t)
  fake = FakeModel(watch, reviewer(MAJORS, {"findings": []}))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  reviews = review_events()
  sent = [kw for kw in stream_requests(fake)
          if kw["messages"][-1]["role"] == "user"
          and kw["messages"][-1]["content"].startswith("[harness] An independent reviewer")]
  message = sent[0]["messages"][-1]["content"] if sent else ""
  expect(len(reviews) == 2 and reviews[0]["result"] == "sent" and reviews[0]["kept_major"] == 2
         and reviews[0]["dropped"] == 1 and reviews[1]["result"] == "clean",
         "V1 round 1 sends 2 evidenced majors (a made-up quote dropped); round 2 finds nothing")
  expect(sent and "E8" in message and "give demand and capacity" in message and "made-up" not in message
         and "recompute it with code" in message,
         "V1 the findings and the rules go to the model as a user message after its answer")
  effect = events("review_effect")
  expect(effect and any(p.endswith("report.docx") for p in effect[0]["changed"]),
         "V1 the fix round's change to the deliverable is seen before round 2")
  expect(final == "Done again: the checks table is added.",
         "V1 the final message is the model's answer after the fix round")
  expect(any("give demand and capacity" in r and "Rules:" not in r for r in seen)
         and "Reviewer findings" not in agent.ledger.render(),
         "V1 the findings are in the ledger during the fix round (it survives compaction), cleared after")


async def test_v2_clean_first():
  harness.REVIEW_MODE = "quick"
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])
  minor = {"findings": [{"check": "E1", "severity": "minor", "file_quote": "450 mm depth",
                         "problem": "Units are fine but could be stated once."}]}
  fake = FakeModel(steps(("", [MAKE]), ("Done: output/report.docx.", [])), reviewer(minor))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  calls = [kw for _, kw in fake.requests if not kw.get("stream")]
  expect(len(calls) == 1 and [r["result"] for r in review_events()] == ["clean"]
         and final == "Done: output/report.docx.",
         "V2 a review with only minor findings ends the run with the model's answer")


async def test_v3_too_little_time():
  harness.REVIEW_MODE = "quick"
  s, agent, work = await make(total=200.0, instruction=TASK, deliverables=["output/report.docx"])
  fake = FakeModel(steps(("", [MAKE]), ("Done.", [])), reviewer(MAJORS))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  await agent.run()
  calls = [kw for _, kw in fake.requests if not kw.get("stream")]
  reviews = review_events()
  expect(not calls and reviews and reviews[0]["result"] == "skipped: too little time",
         "V3 with less time left than the review and a fix round need, no review")


async def test_v4_reviewer_fails():
  for what, bad in (("not JSON", "It all looks fine to me."), ("an error", RuntimeError("boom"))):
    harness.REVIEW_MODE = "quick"
    s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])
    fake = FakeModel(steps(("", [MAKE]), ("Done.", []), ("Done, checked again.", [])), reviewer(bad))
    agent.t0 = fake.t0 = time.monotonic()
    rc.EVENTS.clear()
    final = await agent.run()
    calls = [kw for _, kw in fake.requests if not kw.get("stream")]
    reviews = review_events()
    selfcheck = any(kw["messages"][-1]["content"].startswith("[harness] About")
                    for kw in stream_requests(fake) if kw["messages"][-1]["role"] == "user")
    expect(len(calls) == 1 and selfcheck and reviews[0]["result"].startswith("failed")
           and reviews[0]["result"].endswith("self-check sent")
           and reviews[-1]["result"].startswith("skipped") and final == "Done, checked again.",
           f"V4 a reviewer that gives {what}: one fixed self-check instead, then the end")
    expect("extract_s" in reviews[0] and "chars" in reviews[0],
           f"V4b a reviewer that gives {what}: extract_s and chars stay in the review trace")


async def test_v5_filter():
  task = "Issue the memo to Dana Example. Give the settlement at the corner footing."
  corpus = "Memo\nSettlement at  the corner\nfooting: 42 mm (limit 25 mm).\n| Check | 0.82 |"
  f = [
      {"check": "E8", "severity": "major", "task_quote": "give the settlement at the corner footing",
       "problem": "a"},
      {"check": "E8", "severity": "major", "file_quote": "Settlement at the corner", "problem": "no task quote"},
      {"check": "E4", "severity": "major", "file_quote": "Settlement at the corner", "problem": "revisions"},
      {"check": "e7", "severity": "MAJOR", "file_quote": "footing: 42 mm \u2026 limit 25 mm", "problem": "b"},
      {"check": "E3", "severity": "major", "file_quote": "0.82", "problem": "too short a quote"},
      {"check": "E1", "severity": "major", "file_quote": "settlement at the corner footing: 42 mm",
       "problem": ""},
  ] + [{"check": c, "severity": "major", "file_quote": "Settlement at the corner", "problem": c}
       for c in ("E6", "E2", "E6", "E9")]
  majors, minors, dropped = harness.filter_findings(f, task, corpus)
  expect([m["check"] for m in majors] == ["E8", "E9", "E7", "E2", "E6"] and len(dropped) == 4
         and len(minors) == 1 and minors[0]["check"] == "E6",
         "V5 quotes are checked (case, spaces, an ellipsis), E4 and unquoted items are dropped,"
         " majors are ranked and E2+E6 take at most two places")
  many = [{"check": "E9", "severity": "major", "file_quote": "Settlement at the corner", "problem": str(i)}
          for i in range(12)]
  majors, minors, _ = harness.filter_findings(many, task, corpus)
  expect(len(majors) == harness.REVIEW_MAJORS and len(minors) == 4, "V5 at most 8 majors go back")
  parsed = [harness.parse_findings(t) for t in (
      '```json\n{"findings": [{"check": "E1"}]}\n```', 'Here: {"findings": []} done',
      '[{"check": "E2"}]', "no json here", '{"summary": "x"}')]
  expect(parsed[0] == [{"check": "E1"}] and parsed[1] == [] and parsed[2] == [{"check": "E2"}]
         and parsed[3] is None and parsed[4] is None,
         "V5 the JSON is found in a fence, in prose or as a bare list; other answers are refused")


async def test_v6_cancel():
  harness.REVIEW_MODE = "quick"
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])

  async def slow(kw):
    del kw
    await asyncio.sleep(10)
    return "{}"

  fake = FakeModel(steps(("", [MAKE]), ("Done.", [])), reviewer(slow))
  agent.t0 = fake.t0 = time.monotonic()
  outcome, took, cancelled_at = await rc.run_until_cancel(agent, s, 1.5)
  in_call = [kw for t, kw in fake.requests if not kw.get("stream") and t < cancelled_at]
  after = [c for c in s.calls if c[0] > cancelled_at]
  expect(outcome == "cancelled" and took < 1.0 and in_call and not after,
         f"V6 a cancel during the reviewer's call stops the run in {took:.2f} s")


async def test_v7_fix_round_cut():
  harness.REVIEW_MODE = "quick"
  harness.REVIEW_CAP_MIN, harness.REVIEW_CAP_MAX, harness.REVIEW_FIX_MIN_SEC = 0.5, 1.0, 2.0
  harness.GRACE_SEC, harness.REVIEW_CALL_MIN_SEC = 1, 0.2
  s, agent, work = await make(total=12.0, instruction=TASK, deliverables=["output/report.docx"])
  agent.margin = lambda: 1.0
  fake = FakeModel(steps(("", [MAKE]), ("First summary: report written.", []), ("Fixing it.", READ, 0.5)),
                   reviewer(MAJORS))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  expect(review_events() and review_events()[0]["result"] == "sent" and final.startswith("First summary"),
         "V7 a fix round cut off by the deadline ends with the model's summary from before the round")
  harness.REVIEW_FIX_REQUESTS = 3
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])
  fake = FakeModel(steps(("", [MAKE]), ("First summary: report written.", []), ("Fixing it.", READ)),
                   reviewer(MAJORS))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  told = any("The time for review fixes is over" in str(m.get("content")) for m in agent.messages)
  expect(told and final.startswith("First summary") and len(stream_requests(fake)) == 2 + 3 + 5,
         "V7 a fix round that never answers is told to stop after its requests, then ended")


def docx_bytes():
  w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
  buf = __import__("io").BytesIO()
  with zipfile.ZipFile(buf, "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("word/document.xml", f"<w:document {w}><w:body>"
               '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Footing check</w:t></w:r></w:p>'
               '<w:p><w:r><w:t xml:space="preserve">Settlement 18 mm </w:t></w:r><w:r><w:t>(limit 25 mm).</w:t>'
               "</w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Check</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r>"
               "<w:t>0.72</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>")
  return buf.getvalue()


def xlsx_bytes():
  ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
  rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
  buf = __import__("io").BytesIO()
  with zipfile.ZipFile(buf, "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("xl/workbook.xml", f'<workbook {ns} {rel}><sheets><sheet name="Calc" sheetId="1" r:id="rId1"/>'
               "</sheets></workbook>")
    z.writestr("xl/_rels/workbook.xml.rels",
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/sharedStrings.xml", f"<sst {ns}><si><t>Load</t></si></sst>")
    z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData><row r="1">'
               '<c r="A1" t="s"><v>0</v></c><c r="B1"><v>12.5</v></c><c r="C1"><f>B1*2</f></c>'
               "</row></sheetData></worksheet>")
  return buf.getvalue()


def zip_bytes(members):
  buf = __import__("io").BytesIO()
  with zipfile.ZipFile(buf, "w") as z:
    for name, data in members.items():
      z.writestr(name, data)
  return buf.getvalue()


PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>"
       b"endobj\n4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 20 100 Td (Hello PDF) Tj ET\nendstream endobj\n"
       b"5 0 obj<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>endobj\ntrailer<</Root 1 0 R>>\n%%EOF\n")


async def test_v8_extract():
  s, agent, work = await make()
  await agent.bash("python3 - <<'EOF'\n" + MK_DOCX + "EOF")
  await agent.bash("python3 - output/report.docx <<'EOF'\n" + ADD_TABLE + "EOF")
  write(work, "output/good.docx", docx_bytes())
  write(work, "output/calc.xlsx", xlsx_bytes())
  write(work, "output/plan.dxf", "0\nSECTION\n2\nENTITIES\n0\nTEXT\n8\nNOTE\n1\nSHEAR WALL W1\n0\nENDSEC\n0\nEOF\n")
  deep = zip_bytes({"c.txt": "too deep"})
  inner = zip_bytes({"b.txt": "inner text", "deep.zip": deep})
  write(work, "output/pack.zip", zip_bytes({"a.md": "# Member A\nok", "inner.zip": inner}))
  write(work, "output/big.md", "x" * 300000)
  write(work, "output/bad.docx", b"not a zip")
  write(work, "output/note.pdf", PDF)
  names = ["report.docx", "good.docx", "calc.xlsx", "plan.dxf", "pack.zip", "big.md", "bad.docx", "note.pdf", "gone.pdf"]
  for n in names:
    agent.ledger.add_deliverable(os.path.join(work, "output", n))
  texts, listing = await agent.review_texts(30)
  t = {os.path.basename(p): v for p, v in texts.items()}
  expect("# Footing check" in t["good.docx"] and "Settlement 18 mm (limit 25 mm)." in t["good.docx"]
         and "| Check | 0.72 |" in t["good.docx"], "V8 docx: headings, paragraphs and table rows")
  expect("Beam design report" in t["report.docx"] and "TABLE B1 0.82" in t["report.docx"]
         and "not well-formed XML" in t["report.docx"],
         "V8 a docx whose XML does not parse: its text by pattern, with a warning for the reviewer")
  expect("A=Load" in t["calc.xlsx"] and "B=12.5" in t["calc.xlsx"] and "[=B1*2, no saved value]" in t["calc.xlsx"]
         and "formula cells have no saved value" in t["calc.xlsx"],
         "V8 xlsx: values, formulas and a warning for formulas without a saved value")
  expect("SHEAR WALL W1" in t["plan.dxf"] and "TEXT/NOTE: 1" in t["plan.dxf"], "V8 dxf: texts and layers")
  expect("Member A" in t["pack.zip"] and "inner text" in t["pack.zip"] and "too deep" not in t["pack.zip"]
         and "[nested archive not extracted]" in t["pack.zip"], "V8 zip: members, one nested level")
  expect("[truncated: kept the first" in t["big.md"] and len(t["big.md"]) < 60000,
         "V8 a long file is cut with a visible mark")
  expect(t["bad.docx"].startswith("[could not read: BadZipFile") and t["gone.pdf"].startswith("[missing"),
         "V8 a file that does not open, and a missing one, say so")
  expect("Hello PDF" in t["note.pdf"] or "no PDF text reader" in t["note.pdf"], "V8 pdf: text or a clear note")
  expect("output/report.docx" in listing and len(listing) <= 200, "V8 the project's file names come back")


async def test_v9_bare_names():
  cases = {
      "Use the attached form. Save it as Thelbridge_Memo_Item051_BlockC.docx.": ["/fs/Thelbridge_Memo_Item051_BlockC.docx"],
      "Use the attached memorandum form Memo_Form.docx and keep its sections.": [],
      "Write it to output/report.docx when done.": [],
      "Read Register.xlsx, then save your findings as Findings.xlsx.": ["/fs/Findings.xlsx"],
      "Save the report as report.docx in the output folder.": ["/fs/output/report.docx"],
      "Call it design_memo.pdf.": ["/fs/design_memo.pdf"],
      'Submit your calc as "Calc Sheet.xlsx".': ["/fs/Calc Sheet.xlsx"],
      "Write the results to results.csv.": ["/fs/results.csv"],
      "Save it as memo.docx in /srv/deliver/.": ["/srv/deliver/memo.docx"],
      "Save it as memo.docx in the same folder.": ["/fs/memo.docx"],
  }
  got = {k: forge.bare_paths(k, "/fs") for k in cases}
  expect(got == cases, f"V9 bare file names after a verb of producing: {got}")
  s, agent, work = await make()
  write(work, "Input.docx", "an input")
  agent.ledger.add_deliverable(os.path.join(work, "Input.docx"), source="bare")
  agent.ledger.add_deliverable(os.path.join(work, "Out.docx"), source="bare")
  write(work, "data/Loads.xlsx", "an input in a subfolder")
  agent.ledger.add_deliverable(os.path.join(work, "Loads.xlsx"), source="bare")
  await agent.start_recorder()
  kept = list(agent.ledger.deliverables)
  expect(kept == [os.path.join(work, "Out.docx")], "V9 a bare name that exists at the start, there or in a subfolder, is an input: dropped")


async def test_v10_modes():
  harness.REVIEW_MODE = "off"
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])
  fake = FakeModel(steps(("", [MAKE]), ("Done.", [])), reviewer(MAJORS))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  system = stream_requests(fake)[0]["messages"][0]["content"]
  expect(final == "Done." and not review_events() and len(fake.requests) == 2,
         "V10 REVIEW_MODE=off: the run ends at the model's answer, as in T1")
  expect("Engineering discipline" in system and system.rstrip().endswith("worked out in them, not after a first version."),
         "V10 the engineering discipline is in the system prompt, before its last paragraph")
  harness.REVIEW_MODE, harness.ENGINEERING_PROMPT = "self", False
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])
  fake = FakeModel(steps(("", [MAKE]), ("Done.", []), ("Done, checked.", [])), reviewer(MAJORS))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  system = stream_requests(fake)[0]["messages"][0]["content"]
  calls = [kw for _, kw in fake.requests if not kw.get("stream")]
  expect(final == "Done, checked." and not calls and review_events()[0]["result"] == "self-check sent"
         and "Engineering discipline" not in system,
         "V10 REVIEW_MODE=self: one fixed self-check, no reviewer call; ENGINEERING_PROMPT=0 leaves it out")


def docx_rich():
  ns = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
        'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"')
  buf = __import__("io").BytesIO()
  with zipfile.ZipFile(buf, "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("word/document.xml", f"<w:document {ns}><w:body>"
               "<w:sdt><w:sdtContent><w:p><w:r><w:t>Inside a content control</w:t></w:r></w:p></w:sdtContent>"
               "</w:sdt><w:p><w:r><w:drawing><c:chart/></w:drawing></w:r></w:p>"
               "<w:p><w:r><w:t>Figure 1 below</w:t></w:r><w:r><w:drawing/></w:r></w:p></w:body></w:document>")
    z.writestr("word/header1.xml", f"<w:hdr {ns}><w:p><w:r><w:t>Project 2417 Rev C</w:t></w:r></w:p></w:hdr>")
    z.writestr("word/media/image1.png", b"png")
    z.writestr("word/charts/chart1.xml", "<c/>")
  return buf.getvalue()


def xlsx_long(rows):
  ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
  rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
  cells = "".join(f'<row r="{i}"><c r="A{i}"><v>{i}.123456789</v></c><c r="B{i}"><v>{i * 2}.5</v></c></row>'
                  for i in range(1, rows + 1))
  buf = __import__("io").BytesIO()
  with zipfile.ZipFile(buf, "w") as z:
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("xl/workbook.xml", f'<workbook {ns} {rel}><sheets><sheet name="Long" sheetId="1" r:id="rId1"/>'
               "</sheets></workbook>")
    z.writestr("xl/_rels/workbook.xml.rels",
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/worksheets/sheet1.xml", f"<worksheet {ns}><sheetData>{cells}</sheetData></worksheet>")
  return buf.getvalue()


async def test_v11_no_deliverable():
  harness.REVIEW_MODE = "quick"
  s, agent, work = await make(instruction="Explain in your answer how the footing settlement is checked.")
  fake = FakeModel(steps(("Answer: 18 mm against 25 mm.", []), ("Answer, checked: 18 mm against 25 mm.", [])),
                   reviewer(MAJORS))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  calls = [kw for _, kw in fake.requests if not kw.get("stream")]
  r = review_events()
  expect(not calls and r and "no deliverable" in r[0]["result"] and r[0]["result"].endswith("self-check sent")
         and final == "Answer, checked: 18 mm against 25 mm.",
         "V11 with no deliverable registered, no reviewer call: the fixed self-check instead")


async def test_v12_file_check():
  harness.REVIEW_MODE = "quick"
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx", "output/calc.xlsx"])
  fake = FakeModel(steps(("", [MAKE]), ("Done: output/report.docx.", []), ("Done.", [])),
                   reviewer({"findings": []}))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  await agent.run()
  r = review_events()
  sent = [str(kw["messages"][-1]["content"]) for kw in stream_requests(fake)
          if kw["messages"][-1]["role"] == "user" and "[file check]" in str(kw["messages"][-1]["content"])]
  expect(r and r[0]["result"] == "sent" and r[0]["checker"] == 1 and sent and "calc.xlsx: missing" in sent[0],
         "V12 a registered deliverable that is missing starts a fix round by itself")
  s, agent, work = await make(instruction=TASK, deliverables=["output/report.docx"])
  agent.ledger.add_deliverable(os.path.join(work, "Memo.docx"), source="bare")
  fake = FakeModel(steps(("", [MAKE]), ("Done: output/report.docx.", [])), reviewer({"findings": []}))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  r = review_events()
  expect(r and r[0]["result"] == "clean" and final.startswith("Done: output/report.docx."),
         "V12 a guessed bare name that is missing does not start a fix round")


async def test_v13_quotes():
  src = harness._norm("Settlement s = 18 mm \u2264 25 mm; area 2.5 m\u00b2; slope \u22120.5 %; the sum of loads and more")
  q = harness.quoted
  expect(q("18 mm \u2264 25 mm", src) and q("area 2.5 m2", src) and q("slope -0.5 %", src)
         and q("settlement s = 18 mm \u2026 area 2.5", src),
         "V13 quotes match across NFKC forms, dashes and an ellipsis in order")
  far = harness._norm("the foundation is steel. " + "x" * 400 + " later the concrete mix")
  expect(not q("the ... of ... and", src) and not q("area 2.5 m2 ... settlement s", src) and not q("18 mm", src)
         and not q("foundation ... the concrete", far),
         "V13 short ellipsis parts, parts out of order or far apart, and short quotes prove nothing")
  task = "Check the footing for the seismic load case and give demand and capacity."
  corpus = "Footing F1: bearing 180 kPa against 250 kPa."
  f = [{"check": "E3", "severity": "major", "task_quote": "give demand and capacity", "problem": "x"},
       {"check": "E10", "severity": "major", "task_quote": "for the seismic load case", "problem": "y"},
       {"check": "E1", "severity": "major", "file_quote": "bearing 180 kPa against 250 kPa", "problem": "z"}]
  majors, _, dropped = harness.filter_findings(f, task, corpus)
  expect([m["check"] for m in majors] == ["E1", "E10"] and [d["check"] for d in dropped] == ["E3"],
         "V13 a finding about what a file says needs a quote from the files; E10 may quote the task")
  cut = '```json\n{"findings": [{"check": "E1", "problem": "a"}, {"check": "E3", "prob'
  expect(harness.parse_findings(cut) == [{"check": "E1", "problem": "a"}],
         "V13 an answer cut at the token limit keeps its complete findings")


async def test_v14_extract_limits():
  s, agent, work = await make()
  write(work, "output/rich.docx", docx_rich())
  write(work, "output/long.xlsx", xlsx_long(6000))
  write(work, "output/plan.dxf", "0\nSECTION\n2\nENTITIES\n0\nTEXT\n8\nNOTE\n1\nSHEAR WALL W1\n0\nENDSEC\n0\nEOF\n")
  for n in ("rich.docx", "long.xlsx", "plan.dxf"):
    agent.ledger.add_deliverable(os.path.join(work, "output", n))
  texts, _ = await agent.review_texts(30)
  t = {os.path.basename(p): v for p, v in texts.items()}
  rich = t["rich.docx"]
  expect("Inside a content control" in rich and "[chart]" in rich and "Figure 1 below [figure]" in rich
         and "header: Project 2417 Rev C" in rich and "1 images and 1 charts" in rich,
         "V14 docx: content controls, headers, and marks for figures and charts")
  expect("[further cells not read" in t["long.xlsx"] and len(t["long.xlsx"]) <= harness_per_file() + 200,
         "V14 a long sheet stops being read, and one file keeps to the per-file cap")
  orig = harness.EXTRACT_PY
  try:
    harness.EXTRACT_PY = orig.replace("def dxf_text(data):\n", "def dxf_text(data):\n    import time; time.sleep(5)\n"
                                      ).replace("PER_FILE_SEC, LONG = 8,", "PER_FILE_SEC, LONG = 1,")
    texts, _ = await agent.review_texts(30)
    t = {os.path.basename(p): v for p, v in texts.items()}
    expect("took longer than 1 s" in t["plan.dxf"] and "Inside a content control" in t["rich.docx"],
           "V14 a file that takes too long is skipped with a note; the others are read")
    harness.EXTRACT_PY = orig.replace("def dxf_text(data):\n", "def dxf_text(data):\n    import time; time.sleep(30)\n")
    agent.ledger.deliverables.clear()
    for n in ("rich.docx", "plan.dxf", "long.xlsx"):
      agent.ledger.add_deliverable(os.path.join(work, "output", n))
    began = time.monotonic()
    texts, names = await agent.review_texts(2)
    t = {os.path.basename(p): v for p, v in texts.items()}
    expect(time.monotonic() - began < 10 and "Inside a content control" in t["rich.docx"]
           and "ran out of time" in t["plan.dxf"] and "ran out of time" in t["long.xlsx"] and names,
           "V14 an extraction stopped by its timeout keeps the files read before it")
  finally:
    harness.EXTRACT_PY = orig


def harness_per_file():
  return int(harness.EXTRACT_PY.split("PER_FILE, TOTAL, MEMBER_MAX, BIG = ")[1].split(",")[0])


async def test_v16_put_back():
  harness.REVIEW_MODE = "quick"
  harness.REVIEW_CAP_MIN, harness.REVIEW_CAP_MAX, harness.REVIEW_FIX_MIN_SEC = 0.5, 1.0, 2.0
  harness.GRACE_SEC, harness.REVIEW_CALL_MIN_SEC = 1, 0.2
  s, agent, work = await make(total=12.0, instruction=TASK, deliverables=["output/report.docx"])
  agent.margin = lambda: 3.0
  breaks = ("bash", {"command": "printf 'half written' > output/report.docx"})
  fake = FakeModel(steps(("", [MAKE]), ("First summary.", []), ("Fixing.", [breaks], 0.3), ("Fixing it.", READ, 0.5)),
                   reviewer(MAJORS))
  agent.t0 = fake.t0 = time.monotonic()
  rc.EVENTS.clear()
  final = await agent.run()
  with open(os.path.join(work, "output/report.docx"), "rb") as f:
    data = f.read()
  back = events("review_put_back")
  expect(back and back[0]["paths"] == [os.path.join(work, "output/report.docx")] and data.startswith(b"PK")
         and final.startswith("First summary."),
         "V16 a fix round cut after it broke a file that opened: the copy from before the round is put back")


def main():
  harness.EVIDENCE_MODE = "observe"  # its fix round takes the reviewer's place
  saved = (harness.REVIEW_MODE, harness.ENGINEERING_PROMPT, harness.REVIEW_CAP_MIN, harness.REVIEW_CAP_MAX,
           harness.REVIEW_FIX_MIN_SEC, harness.REVIEW_FIX_REQUESTS, harness.GRACE_SEC,
           harness.REVIEW_CALL_MIN_SEC, harness.EXTRACT_PY)
  tests = [test_v1_round_trip, test_v2_clean_first, test_v3_too_little_time, test_v4_reviewer_fails,
           test_v5_filter, test_v6_cancel, test_v7_fix_round_cut, test_v8_extract, test_v9_bare_names,
           test_v10_modes, test_v11_no_deliverable, test_v12_file_check, test_v13_quotes,
           test_v14_extract_limits, test_v16_put_back]
  only = set(sys.argv[1:])
  for test in tests:
    if only and not any(name in test.__name__ for name in only):
      continue
    try:
      asyncio.run(test())
    except Exception as exc:  # pylint: disable=broad-except
      expect(False, f"{test.__name__} raised {type(exc).__name__}: {exc}")
    finally:
      (harness.REVIEW_MODE, harness.ENGINEERING_PROMPT, harness.REVIEW_CAP_MIN, harness.REVIEW_CAP_MAX,
       harness.REVIEW_FIX_MIN_SEC, harness.REVIEW_FIX_REQUESTS, harness.GRACE_SEC,
       harness.REVIEW_CALL_MIN_SEC, harness.EXTRACT_PY) = saved
      asyncio.run(rc.cleanup())
  for d in rc.DIRS:
    __import__("shutil").rmtree(d, ignore_errors=True)
  print(f"\n{len(rc.FAILS)} failed" if rc.FAILS else "\nall review checks passed")
  sys.exit(1 if rc.FAILS else 0)


if __name__ == "__main__":
  main()
