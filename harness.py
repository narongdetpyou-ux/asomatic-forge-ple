# Copyright 2026 Google LLC (custom-openai sample); modified 2026 by Asomatic Forge contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Tool-calling harness for any OpenAI-compatible model endpoint.

Connects to `MODEL_BASE_URL` using `MODEL_API_KEY` and `MODEL_NAME`. The model
works in the task container through built-in tools (`bash`, `read_file`,
`write_file`, `edit_file`, and `view_image` where the model takes pictures) plus
the task's own MCP tools, and finishes when it provides a complete answer without
calling a tool. That answer becomes the final message. Calls go to the Chat
Completions API, or to the Responses API for OpenAI's GPT-6 models
(`RESPONSES_MODELS`).

Optional environment variables, with a default for the dev runs' model and one for Claude
and Gemini 4: `TIME_CAP_SEC` (`1200`, `18000`), `REASONING_EFFORT` (`medium`, `high` for
Claude and `xhigh` for Gemini 4), `MAX_OUTPUT_TOKENS` (`32000`, `64000`) and
`COMPACT_AT_TOKENS` (`100000`, `160000`). The same default for every model have
`INPUT_POLICY` (default `compact`), `OPENING_PACK` (default `60000`), `TOKENS_CAP` (default
`100000000`) and `VIEW_IMAGES` (default `1`, for gpt-oss `0`).
"""

from __future__ import annotations

import asyncio
import base64
import collections
import dataclasses
import hashlib
import json
import math
import os
import posixpath
import re
import secrets
import shlex
import sys
import time
import types
import unicodedata
from typing import Any

import openai
import bim
import evidence
import forge
import guards
import owncheck
import pictures
import reader
import taskbridge
import text_tools

MODEL = os.environ.get("MODEL_NAME", "")
# The dev runs take place on Gemini 3.8 Flash, with 20 minutes a task. The second stage
# allows a task six hours, on a larger model: Claude or one of the Gemini 4 family. There
# the harness takes five of them, reasons more, and waits longer for a provider that is
# overloaded. All of that is chosen by the model, so that one version of these files
# serves both.
CLAUDE = "claude" in MODEL.lower()
GEMINI_4 = bool(re.search(r"gemini-(?:[4-9]|[1-9]\d|helium)", MODEL.lower()))
LARGE = CLAUDE or GEMINI_4
# Set explicitly: the gateway's default is the model's highest level, which costs the
# most. Gemini 4 gets just that, by name: every score that the organizers publish for it
# was reached with it (ple-bench.com/leaderboard, read 28 Dec 2026), and the gateway makes
# `high` of it for a model that knows no `xhigh`. The fresh-context reviewer uses
# REVIEW_EFFORT (quick level: REVIEW_QUICK_EFFORT).
EFFORT = os.environ.get("REASONING_EFFORT") or ("xhigh" if GEMINI_4 else "high" if CLAUDE else "medium")
REVIEW_EFFORT = os.environ.get("REVIEW_EFFORT") or "high"
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS") or (64_000 if LARGE else 32_000))  # of one answer, the reasoning included; Gemini 4 takes 65,536
# The quick review's reviewer call: a lower level, since "high" timed out (95 s).
REVIEW_QUICK_EFFORT = os.environ.get("REVIEW_QUICK_EFFORT") or "medium"
# The review after an early answer (designs/reviewer_plan_v3.md, quick level).
# REVIEW_MODE: full (the full level falls back to quick until it exists),
# quick, self (a fixed self-check message, no model call) or off.
REVIEW_MODE = (os.environ.get("REVIEW_MODE") or "full").strip().lower()
REVIEW_ROUNDS = int(os.environ.get("REVIEW_ROUNDS") or 2)
REVIEW_CAP_MIN, REVIEW_CAP_MAX = 60.0, 120.0  # the reviewer gets 0.08T within these
REVIEW_FIX_MIN_SEC = 120.0  # the least time a fix round needs after the review
REVIEW_CALL_MIN_SEC = 10.0  # the least time worth a reviewer call
PUT_BACK_SEC = 15.0  # kept at the end for putting back a file a fix round broke
REVIEW_FIX_REQUESTS = 120 if LARGE else 40  # model requests in a fix round before it must answer
# Fix rounds in a run (EVIDENCE_MODE=repair), at most. The first has all open points; a
# further one follows only while the agent's own check counts fewer misses after each.
FIX_ROUNDS = 3
REVIEW_MAJORS = 8  # major findings sent back, at most
REVIEW_TOKENS = 24000
ENGINEERING_PROMPT = (os.environ.get("ENGINEERING_PROMPT") or "1") != "0"
# The checks of the task, the files read and the files saved (evidence.py): "off",
# "observe" (they only trace what they find) or "repair" (they may ask for one fix
# round, in place of the reviewer and the self-check). They never call a model,
# and the money guard (BudgetStop) does not depend on them.
EVIDENCE_MODE = (os.environ.get("EVIDENCE_MODE") or "repair").strip().lower()
EVIDENCE_LOOK_SEC = 45.0  # the most time one comparison may take
# Each new version of a file is checked by code at once, and what is new goes out with
# the result of the command that made it. In the 17 live runs of 23 Dec 2026 the first
# file came after 58% of the money, and the check at the end changed a file in one.
VERSION_SEC, VERSION_SHARE = 20.0, 0.05  # the most time one such check may take, and all of them of the run
# the agent's own check of its files (owncheck.py): the time that one run of it gets, at least, as a
# share of the task's time, and at most; and what all of them may take of the task's time
OWN_SEC, OWN_SHARE = (60.0, 0.01, 300.0), 0.08
# The second reader (reader.py): one model call in a fresh context that holds the saved
# files against the project's documents, at the first answer or from READER_AT of the
# run on. The live runs lost most where a PASS in a record was believed and where a
# package broke its own rules, which no check by code can see. "0" switches it off.
SECOND_READER = (os.environ.get("SECOND_READER") or "1") != "0"
READER_AT, READER_UNTIL = 0.65, 0.80
READER_SEC = (60.0, 0.12, 1200.0)  # the call's time: at least, as a share of the run, at most
READER_EFFORT = os.environ.get("READER_EFFORT") or EFFORT
READER_TOKENS = 64_000 if LARGE else 24_000  # of its answer with the reasoning; half of it once half of the money is gone
EVIDENCE_SOURCES = 200  # project files read for it, at most
# In "repair" a run that hands in its work without having opened the project's
# files gets their text instead, and works on (reading_note).
READ_ROUNDS = 2  # such messages in a run, the second one only when no file changed after the first
READ_PACK, READ_FILE, READ_FORM = 60_000, 8_000, 2_500  # characters printed in all, of one file, of a file to fill in
SOURCE_LIMITS = "60000,3000000,120000"  # characters taken out of one project file, of all, and where reading one stops
# The conversation begins with the text of the project's documents, as much as fits:
# opened one by one, each takes a model call of its own with the whole conversation
# sent again. In 5 dev runs of 22 Dec 2026 no answer held more than one tool call, and
# up to 62 of 109 went to reading. OPENING_PACK=0 leaves it out.
OPENING_PACK = int(os.environ.get("OPENING_PACK") or READ_PACK)
OPENING_SEC = 30.0  # the most time for taking the text out
# Our own cap on a task's time, within the evaluator's agent_timeout_sec, and
# the longest one command may block.
TIME_CAP_SEC = int(os.environ.get("TIME_CAP_SEC") or (18_000 if LARGE else 1_200))
PAUSE_MAX_SEC = int(os.environ.get("PAUSE_MAX_SEC", "600"))
# One JSON line per event in the harness's own log, which tools/trace_metrics.py
# reads; TRACE=0 leaves them out. The files of a run say which settings it had.
TRACE = os.environ.get("TRACE") != "0"
TRACE_CHARS = 1500
_TRACE = {"start": time.monotonic(), "seat": "scope"}


def squeezed(text: str) -> str:
  """A text without the room that a page's layout takes."""
  return re.sub(r"\n\s*\n", "\n", re.sub(r"[ \t]{3,}", "  ", text)).strip()


def clipped(value: Any, limit: int = TRACE_CHARS) -> str:
  text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
  return text if len(text) <= limit else f"{text[:limit]}...[{len(text) - limit} more]"


def trace(event: str, **fields: Any) -> None:
  """Prints one trace event as a JSON line unless TRACE=0; never raises."""
  if not TRACE:
    return
  try:
    record = {"ev": event, "t": round(time.monotonic() - _TRACE["start"], 2),
              "seat": _TRACE["seat"], **fields}
    print("TRACE " + json.dumps(record, ensure_ascii=False, default=str), flush=True)
  except Exception:  # pylint: disable=broad-except
    pass


def set_phase(ledger: Any, phase: str) -> None:
  if ledger.phase != phase:
    ledger.phase = phase
    _TRACE["seat"] = phase
    trace("stage", phase=phase)


# What a run may use up beside its time: tokens, those from a cache included (the
# second stage allows a task so many), and money where the endpoint tells with each
# answer how much of it is gone, as tools/dev_budget_gateway.py does. The run plans
# by whichever goes faster (Agent.used).
TOKENS_CAP = int(os.environ.get("TOKENS_CAP") or 100_000_000)
SPENT_HEADER = "x-budget-spent"
# Output limits to go on with, one after the other, once a call was refused for want
# of money (HTTP 402): what a call may cost depends on its output limit.
LESS_OUTPUT = (10_000, 4_000)
# Phase gates as fractions of the run (one shared clock, or the budget: Agent.used).
SCOPE_BY, DRAFT_BY, RESCUE_AT, REVIEW_AT, FIX_UNTIL = 0.06, 0.30, 0.50, 0.65, 0.88
# OpenAI's GPT-6 models only support function tools combined with
# reasoning_effort on the Responses API. Other models also switch to
# /v1/responses if /v1/chat/completions returns a 400 directing them there.
RESPONSES_MODELS = ("gpt-6",)
RESPONSES_ONLY = re.compile(
    r"/v1/responses|not supported.{0,80} in /v1/chat/completions"
)
# Claude reuses a cached prompt prefix only where a request marks one
# (marked()); other models cache on their own.
CACHE_MARK = CLAUDE
# 60,000 until 23 Dec 2026. In the 17 live runs of that day the documents then left the
# conversation in the middle of the work, and what was written after that held
# quotations and names that stand in none of them; the notes and what they broke of
# the cache took 15% of the money. Claude and Gemini 4 Neon read what is cached for a
# twentieth of the price, and Claude loses its earlier reasoning with every cut.
COMPACT_AT_TOKENS = int(os.environ.get("COMPACT_AT_TOKENS") or (160_000 if LARGE else 100_000))
# When old tool results leave the conversation. Whatever a provider has cached of it
# is lost from there on, and the next call pays the full price for the rest, about
# ten times the cached one. In a run of 19 Dec 2026, 11 of 94 calls did so to be rid
# of a single result each, for two fifths of what the run cost. "compact" waits until
# a cut takes out CUT_GAIN of the conversation; "baseline" cuts on each turn past the
# limit; "observe" does as baseline and traces what compact would do.
INPUT_POLICY = (os.environ.get("INPUT_POLICY") or "compact").strip().lower()
CUT_GAIN = 1 / 3
NOTES_AT = 1.5  # times the limit: from there notes replace the older turns when a cut would not pay
# From this share of the money on nothing leaves the conversation: the full price of
# what stays is no longer earned back, and a dev gateway that sets aside the most a
# call can cost may refuse it.
CUT_UNTIL = 0.75
NOTES_LEAST = 800  # characters: a shorter text beside a tool call is no note, only its announcement
NOTES_AGAIN = 1.25  # times the prompt: after a call for notes that gave none, the next one waits until then
NOTES_SEC = 600 if LARGE else 120
NOTES_TOKENS = 16_000  # for notes that are asked for in a message of their own
NOTES_CHARS = 150_000  # of the turns in that message
TOOL_RESULT_CHARS = 8_000
# Pictures (pictures.py). gpt-oss reads text only; any other model gets view_image
# until its endpoint refuses a picture. VIEW_IMAGES=0 leaves the tool out.
VIEW_IMAGES = (os.environ.get("VIEW_IMAGES") or ("0" if "gpt-oss" in MODEL.lower() else "1")) != "0"
PICTURES_TURN = 8  # pictures after one answer's calls
PICTURES_KEPT = 40  # in the conversation, before its older half leaves
PICTURE_BYTES = (18 if CLAUDE else 12) << 20  # the same for all of them together; Google Cloud takes 30 MB in one request to Claude
PICTURE_TOKENS = 4_000 if CLAUDE else 1_500  # about what one takes of the prompt
PICTURE_FILE = 64 << 20  # the largest file that is fetched to show a picture from it
MODELS_SHARE = 0.05  # of the run: the time for opening building models (bim.py) after the agent's commands
# MCP tools are offered as functions up to this many characters of JSON in all
DIRECT_MCP_CHARS = 40_000
# functions one request may offer (OpenAI's limit), the built-in four included
MAX_TOOLS = 128
KEEP_RECENT_RESULTS = 12
# D3: the finish keeps 20 s plus the budgets of the rescue stages that have
# work now (forge.pending_budget). A call still streaming at the cut line may
# finish within GRACE_SEC and its tools get LATE_TOOLS_SEC, but only while the
# kit's own deadline leaves the rescue its time.
GRACE_SEC = 90
LATE_TOOLS_SEC = 30
TEXT_DIR = forge.FORGE_DIR + "/text"  # the text of the project's documents, for the agent to read
# D2: a reminder at DRAFT_BY, a second one at REMIND2_AT. When the model passes them over,
# its own next call has to write the files, and after that its answer itself is taken as
# the files (WRITE_NOW, WRITE_BLOCKS). Until 23 Dec 2026 a writer in the background drafted
# them instead. It saw the task, the ledger and the last results, 1,900 to 6,700 tokens
# where the conversation held about 90,000: in one of 17 live runs such a draft, with
# made-up amounts, was what was handed in.
REMIND2_AT = 0.315
ASK_AGAIN = 0.10  # of the run: between two demands for a deliverable that does not exist
PASSED_OVER, NOT_WRITTEN = 3, 5  # model calls since the first reminder until WRITE_NOW, and until WRITE_BLOCKS
PASSED_SHARE = 0.08  # of the run: as long at most, each, for a model whose calls take long
BY_TEXT_MAX = 2  # answers of that kind in a run
WRITE_NOW = ("[harness] {gone} is gone and none of the deliverables exists yet: {paths}. Do not read on: write their first version"
             " with your next call, from what you have read and computed so far. {open} Then go on with the work and write them again.")
WRITE_OPEN = ("Where a value is not worked out yet, write [OPEN: what it still needs] in its place, never a made-up or provisional"
              " number.")
WRITE_BLOCKS = """[harness] {gone} is gone and none of the deliverables exists yet. No tool can be called now: this answer itself is \
taken as the files, and you go on with the work after it. Answer only with blocks in this exact form, one for each of these: {paths}
=== FILE: /absolute/path ===
<the complete content>
=== END FILE ===
For .md .txt .csv .json and other text formats give the file's exact content. For .docx and .pdf give Markdown, and for .xlsx \
one table row per line with cells separated by |: the harness converts them. For any other format, or where the layout matters, \
give a Python 3 script instead that writes the file at that path:
=== SCRIPT: /absolute/path ===
<the script>
=== END SCRIPT ===
Take every value from what you have read and computed in this conversation. {open}"""
RETRY_WAITS = (5, 15, 30, 60, 120) + ((300,) * 8 if LARGE else ())  # in seconds; 44 minutes in all on a large model
# How answers are asked for: name, as one piece rather than a stream, with the
# tools as text. The next form is tried when answers arrive empty (Agent.blank).
FORMS = (("stream", False, False), ("whole", True, False), ("text", False, True), ("text, whole", True, True))
# The form to begin with, for an endpoint known to lose calls: a name from FORMS.
FORM_FIRST = next((i for i, f in enumerate(FORMS) if f[0] == os.environ.get("TOOL_FORM")), 0)
BLANKS_MAX = 8  # empty answers in a row before the run ends without the model
UNFINISHED_MAX = 8  # answers sent back in a run because files that the task names are not there
UNFINISHED_NOTE = ("[harness] You stopped, but these files are missing or empty: {paths}. About {left} are left. Go"
                   " on with the next step now: read what you still need, then write each file. If the task does not ask for"
                   " one of them, or it cannot be made, say so in your summary. Answer without a call only when you are done.")
# In 12 runs of a small model on 23 Dec 2026 it stopped after 27 to 185 of 1,200 seconds: papers of a title and
# headings, tables of one row. It had written "I cannot realistically model everything in the time remaining".
HOLLOW_MAX = 3  # answers sent back in a run because the files hold next to nothing, each after a change of the files
HOLLOW_NOTE = ("[harness] You stopped, but most of the work is not in the files yet:\n{points}\nAbout {left} are left. Use them: work these"
               " parts out from the documents and write them into the files, every item and every section that the task asks for. Then answer"
               " again with your complete summary; where one of these points is right as it is, say why in it.")
UNRUN = "{name} has not been run since it was last changed: run it the way the task says, and look at what it makes"
PROGRAMS = (".py", ".sh", ".js", ".r", ".jl", ".m")
# what a model says that it does next, unlike the "let me highlight" of a finished answer
_STEPS = (r"(?:re-?|double-?\s?|cross-?\s?)?(?:check|verify|validate|run|read|write|build|calculate|compute|open|create|generate|test|examine|plot|draw(?!\s+(?:your|the reader|attention)))(?:ing)?|confirm|execute|look|see|view|inspect"
          r"|review|analy[sz]e|investigate|explore|search|find|locate|list|extract|parse|load|get|gather|collect|pull|fetch|work|figure|determine|identify|define|design|draft|produce"
          r"|make(?!\s+(?:it\s+|this\s+)?(?:clear|plain|explicit|an?\s+(?:note|remark)|one\s+(?:note|remark|point)))|tabulate|append|insert|attach|fill|expand|extend"
          r"|prepare|model|implement|add(?!\s+(?:that|one|an?)\b)|update|fix|correct|adjust|refine|improve|complete|finish|finali[sz]e|save|export|package|zip|copy|set(?!\s+(?:out|forth))|start|begin|proceed|continue"
          r"|move|go|try|use|(?:re-?)?do|take|convert|compare|count|measure|map|print|install|think|plan|assemble|compile|edit|modify|revise|replace|remove|clean|put|dig|scan|render|(?:re-?)?(?:format|organi[sz]e|arrange|structure)"
          r"|combine|merge|reconcile|trace|evaluate|size|select|choose|pick|apply|address|handle|resolve|solve|perform|conduct|ensure|iterate|optimi[sz]e|simulate|study")
# what waits for somebody else, "once you confirm" or "if required.", and not "once the numbers are in" or "let me check if the supply is enough"
_IF = r"(?<!check )(?<!see )(?<!verify )(?<!determine )(?<!test )(?<!confirm )(?<!examine )(?<!find out )if"
_BY_OTHERS = r"(?:confirmed|approved|provided|received|issued|available|requested|instructed|directed|authori[sz]ed|clarified|agreed|answered)"
_WHEN_OTHERS = (r"(?:once|unless|as soon as|until|when|after|" + _IF + r")\s+(?:(?:the\s+|your\s+|an?\s+)?(?:you|owner|client|reviewer|contractor|architect|engineer|authority|utility|vendor"
                r"|supplier|manufacturer|surveyor|lab(?:oratory)?|others?|someone)\b|(?:we|I)\s+(?:receive|hear|get\s+(?:your|the\s+\w+['\u2019]s))\b|" + _BY_OTHERS + r"\b"
                r"|[^\n.]{0,80}?\b(?:(?:is|are|was|were|be|been|gets?)\s+(?:\w+\s+)?" + _BY_OTHERS + r"|arrives?|arrived|responds?|responded|approval|confirmation|authori[sz]ation"
                r"|clarification|objections?|instructions?)\b)"
                r"|" + _IF + r"\s+(?:no\b|(?:needed|required|requested|necessary|desired)\b(?=\s*(?:[.,;:)]|\Z)))")
# an answer that ends with what its writer does next: "I am now proceeding with the analysis.", "Next, I'll check the loads:"
GOES_ON = re.compile(r"(?:\A|\n|(?<=[.!?:*)])\s)[\s*#>-]{0,12}(?:(?P<step>now|next|then|first)[,:]?\s+|(?:so|ok(?:ay)?|great|good|finally)[,.!]?\s+)?"
                     r"(?:I(?:\s+am|['\u2019]m)\s+(?:now\s+|currently\s+)?(?:proceeding|moving on|continuing|starting|beginning|about to|going to)\b"
                     r"|I(?:\s+will|['\u2019]ll)\s+(?:now|next|then|continue(?!\s+to\s+(?:assume|use|treat|regard|hold|rely|recommend|carry|monitor))|proceed|start|begin)\b|(?(step)I(?:\s+will|['\u2019]ll|\s+need to|\s+have to)\b|(?!))"
                     r"|let(?:\s+me|\s+us|['\u2019]s)\s+(?:(?:now|next|first|then|also|just|quickly|briefly|carefully|start by|begin by)\s+){0,3}(?:" + _STEPS + r")\b)"
                     r"(?=(?:(?![.!?]\s)[^\n:]){0,240}:?\Z)(?:[^\n:]{0,240}:|(?![^\n]{0,240}\b(?:" + _WHEN_OTHERS + r")))", re.I)  # what ends with ":" has its step still to come
GOES_ON_NOTE = ("[harness] Your answer says what you do next, but it came without a tool call, and such an answer ends the run. About {left} are"
                " left: go on now with a tool call. Answer without one only when you are done.")
PACE = 10  # the last steps that tell how many more the time and the budget are enough for
LAST_CALLS = ("[harness] The budget for model calls is nearly gone: only a few short answers are left, each under {limit} tokens. If a"
              " deliverable is missing or not finished, complete it now with one command, from what you have worked out; say in it what is"
              " still open. Otherwise answer now with your summary of what you delivered and the key results.")
BLANK_NOTE = ("[harness] Your last answer arrived empty: neither text nor a tool call came through. If it was a tool call,"
              " make it again. If the task is done, answer with your summary of the deliverables.")
BLANK_LONG_NOTE = ("[harness] Your last answer reached the output limit while you were still thinking, so nothing came"
                   " through. Think less and take one small step: make one tool call now.")
BLANK_TEXT_NOTE = ("[harness] Your last answer arrived empty: this connection loses tool calls, so nothing was run and no file was"
                   " changed. Write the command again, in the answer itself as a ```bash block, as the system message says at its"
                   " end. Only when the work is saved in the files, answer with your summary of the deliverables and no block.")
READ_NOTE = """[harness] Not accepted yet: you finished {opened} of the project's {of} documents, so the values in your \
work are guesses, and guessed values are graded as wrong. The harness has taken the text out of the documents: the most \
telling ones are printed below{folder}.
Do the work again from them, in several steps:
1. Read what is printed below. List each value, rule and condition you need, with its document and clause. Use the latest \
revision, and only what applies to this task.
2. Open the other files you need before you compute.
3. Compute every result with a script from those values, and save every deliverable again. Where the task gives a template, \
start from it and keep its keys, sheets and layers. Leave no value that comes neither from a document nor from your \
calculation.
{time}Go on with a command now, and answer with your summary only when all of this is done.
"""
OPENING_NOTE = """[harness] The text of the project's documents, so that you need not open them one by one. A script took it out: \
pictures, drawings and layout are not in it, so open a file itself where these matter. A long document is printed only in \
part{folder}."""
IN_FOLDER = f", and those that are not plain text can be read as text in {TEXT_DIR} with cat or grep -n"
FEWER_NOTE = """[harness] {script} counted {before} in the saved files before this round, and {now} now{other}. Still open: {shown}
Go on with these in the same way: work each out from its own inputs, correct the script that writes the files and run it, and leave \
alone what already passes. About {left} are left. Answer again with your summary when no miss is left; where one cannot be met, say \
which and why, in the file and in your summary."""
UNCHANGED_NOTE = """[harness] Not accepted yet: the saved files say exactly what they said when these points were sent, so no \
correction that your answer names is in them. Still open:
{points}
For each point: go back to the source it is about, then correct the script that writes the file and run it, or change the file \
itself with a short script. Print the changed lines from the saved file, to see that they are there, and pack the archive again \
if the task asks for one. Where a point is mistaken, leave the file and say why. {time}Answer again with your summary only when \
that is done."""
UNCHANGED_END = "The saved files were not changed after these points were found; a correction named above that is not in the files was not made."
READ_AGAIN = ("[harness] Not accepted yet: no saved file has changed since you were given the project's documents. {time}Take the"
              " values from the documents above, compute the results with a script and save every deliverable again. If your"
              " work already rests on these documents, say for each main value which document and clause it comes from.")
# How endpoints word an error saying the conversation no longer fits (xAI's:
# "maximum prompt length is N but the request contains M tokens"). OpenAI's
# error for too many tools ("'tools': array too long") does not match.
CONTEXT_FULL = re.compile(
    r"context.?(length|window|size|limit)|maximum context|too many"
    r" tokens|prompt is too long|maximum prompt length"
    r"|(input|prompt|request|messages?)\b[^.]{0,40}(too long|exceed)"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
# How endpoints word an error about a picture, or about any content but text.
PICTURE_REFUSED = re.compile(
    r"\bimages?\b|image_url|input_image|picture|\bvision\b|multi.?modal|inline.?data|\bmedia|valid string|must be a string"
    r"|content.{0,20}\btypes?\b", re.I)
# How Claude's endpoint words an error about a thinking block that came back, and
# about the way a request asks for thinking.
THINKING_REFUSED = re.compile(
    r"thinking[`'\"]? blocks?\b|\bsignature\b.{0,40}\bthinking\b|different conversation", re.I)
THINKING_CONFIG = re.compile(r"thinking\.type|budget_tokens|thinking\.(?:enabled|adaptive)", re.I)
# The context window and the prompt's share of it, as vLLM, OpenAI, Anthropic,
# Gemini and xAI word them in such an error.
WINDOW_RE = re.compile(
    r"maximum context length (?:is |of )?(\d+)"
    r"|context (?:window|length|size)(?: limit)?(?: is| of)? (\d+)"
    r"|tokens? > (\d+) maximum|maximum number of tokens allowed \((\d+)\)"
    r"|maximum prompt length is (\d+)",
    re.I,
)
PROMPT_RE = re.compile(
    r"(\d+) input tokens|(\d+) in the messages|prompt is too long: (\d+)"
    r"|input token count \((\d+)\)|request contains (\d+) tokens",
    re.I,
)
MIN_OUTPUT = 1024  # the fewest output tokens to ask for
# characters an unread tool result keeps, however full the context
UNREAD_KEEP = 600
# tokens left free in the window, since tokenizers count a little differently
CONTEXT_MARGIN = 1024
# How endpoints word an error refusing a parameter or value outright, unlike one
# that names a smaller maximum.
UNSUPPORTED = re.compile(
    r"unsupported|unrecogni[sz]ed|unknown|not supported|does not support|not"
    r" (allowed|permitted)"
    r"|extra (inputs|fields)|unexpected",
    re.I,
)
# The standard fields of a streamed tool call, of its function, and of a reply's
# delta. Any other field an endpoint sends goes back with the message: Gemini
# refuses a tool call without its thought signature, which comes in the call's
# extra_content.
CALL_FIELDS = {"index", "id", "type", "function"}
FUNCTION_FIELDS = {"name", "arguments"}
DELTA_FIELDS = {
    "role",
    "content",
    "tool_calls",
    "function_call",
    "refusal",
    "audio",
    "annotations",
    "reasoning_content",
    "reasoning",
}

client = openai.AsyncOpenAI(
    base_url=os.environ.get("MODEL_BASE_URL"),
    api_key=os.environ.get("MODEL_API_KEY") or "none",
    max_retries=0,
    timeout=1750 if LARGE else 900,  # the gateway may send nothing while a large model thinks, and gives up after 1800
)

SYSTEM = """You are an expert engineer working on a task in a Linux container. Your tools act inside it: bash (it \
starts in {workdir}), read_file, {view}write_file and edit_file. The container has no internet access.{mcp}

How to work:
- Read the whole task, then look at the files you were given before choosing an approach.{look}
- What belongs to the task is in {workdir}, or where the task or a message says. Do not search the rest of the \
machine: it can take minutes, and tests, graders or reference answers are not yours to look for.
- Work in small, verified steps. Compute numbers with code rather than by hand, and check units.
- When the task says how the result is checked (a time limit, a format, a test), check it that way yourself.
- Write each deliverable exactly where, under the name and in the format the task asks for. Write it early, then \
improve it.
- Produce office and binary formats (docx, xlsx, pdf, ...) with code, such as python3 and the libraries in the \
container, so they are real files of that format.
- Before you finish, open every deliverable again and check that it is complete and readable.
- You have about {minutes} minutes in total and a limited budget for model calls; what is left of them is shown after \
the results of your tools. Each answer of yours sends the whole conversation again, and that is what costs most: put \
all calls that do not depend on each other into one answer, for example to read several files or look at several pictures.
- Nobody answers questions or approves a step during the run. Where something is unclear, take the reading that the \
documents support best, state it in the deliverable, and go on.

Work like a licensed engineer, in phases: Scope (list every deliverable, its path and format, and the hard \
requirements) -> Gather (read the inputs once) -> Basis (codes, criteria, assumptions) -> Compute (scripts in \
calc/ that write their results to JSON; numbers in deliverables come from those results) -> Check -> Issue.
- Build each non-text deliverable (docx, xlsx, pdf, pptx, zip, CAD, ...) with a script, such as \
calc/build_report.py, and register its command as the deliverable's build in ledger_update: if the file is missing \
or broken at the deadline, the harness reruns that command.
- Keep the ledger current with ledger_update: register deliverables and requirements first, then record a one-line \
digest of each input you read, and key results and assumptions as facts. The ledger is kept when old turns are \
removed, and it is used to finish the task if time runs out.
- Have a real first draft of every deliverable on disk by {draft_min} minutes. check_deliverables shows which are \
missing, empty, invalid or still contain placeholder text.

When the work is done, answer without calling a tool: a short summary of what you delivered (the path of each file) \
and the key results. That answer is graded together with your files, and it ends the run: give it only when every item \
and every section that the task asks for is worked out in them, not after a first version."""

# The parts of the system message for a model that can look at pictures.
LOOK = """
- Look at drawings, scans, photos and PDF pages that give no text with view_image, first whole, then region by region to \
read small text, dimensions and symbols. Do not decode pixels or build an OCR with scripts. Look at the PDFs, drawings \
and charts you make as well."""
# Goes into the system message once the commands of container/ are there.
MADE_WITH_CODE = "container, so they are real files of that format."
CONTAINER_TOOLS = """
- Two more commands are in the container: apply_patch changes text files as a patch says (*** Begin Patch ...), and \
recalc FILE.xlsx computes the formulas of a workbook, saves their values in it and lists those that give an error. A \
workbook made with code holds no values, so run recalc on it each time you have saved it."""
# Python modules that agents reach for: which of them there are goes into the system message as well
MODULES = ("openpyxl", "xlsxwriter", "docx", "pptx", "reportlab", "fitz", "pypdf", "pdfplumber", "numpy", "scipy", "pandas", "matplotlib", "PIL", "ezdxf",
           "ifcopenshell", "shapely", "networkx", "sympy", "lxml", "yaml")

ENGINEERING = """

Engineering discipline:
- Give every quantity with its units, and convert units explicitly in code.
- Where the task involves design or verification checks, include a checks table: item, code and clause, load \
combination, demand, capacity, ratio, result.
- Use the latest revision of each input; when documents disagree, record the conflict, the reading you took and why.
- State the assumptions that govern a result.
- Check each key result against a rough independent estimate (order of magnitude and sign).
- One quantity has one value in all files: take it from the calculation at full precision and round only where it is \
printed. Totals and counts come from formulas or from the script, never typed in.

An honest record:
- Never fill a gap with something made up. Write [OPEN: what it needs] where a value, a date or a result is not known \
yet, and close it later. What the documents do not give at all, the deliverable says so.
- Never sign, seal, approve or record a review, a test or a site visit for anybody. Leave that place blank and say who \
has to fill it. Leave out names, licence numbers and dates that no document gives.
- Quote only words that you have in front of you, exactly, with their document and clause.
- A PASS, an OK or a signature in a document is a claim. Before the work rests on it, hold it against the words that \
define it: which quantity, where, at what moment and for how long, in which state, and what it depends on then.

Two short records go with the work. A program looks up each quote in the document that its line names and tells you \
which are not there.
- calc/inputs.csv with the columns quantity,value,unit,document,quote: a line for each value you take from a document, \
written before you compute with it. The quote is the few exact words around the value. A value that no document gives \
has OPEN as its value, or ASSUMED as its document.
- calc/conditions.csv with the columns verdict,requirement,document,evidence,evidence_document,holds, when a deliverable \
says that something passes, complies or is ready: a line for each condition of that verdict. The requirement and the \
evidence are exact words of their documents, and holds is yes, no or OPEN. A deliverable says that something passes only \
when every line of it says yes.

A design with many items, such as a schedule, a layout or a model whose parts each have to meet requirements:
- Look first for what the task says of how the result is judged. Where an item counts only when it meets every hard \
requirement, one that is missed costs the item most of its worth, and one that is not on your list counts as not applied.
- Before you size or choose anything, go through each governing document from beginning to end, with its notes, tables and \
addenda, and list every binding requirement: document, clause, value, unit and the items it binds.
- Write calc/check.py early. It opens the saved deliverables, not the data they were made from, holds every item against \
every requirement by the documents' own method, prints a line for each miss (item, requirement, value, limit) and ends with \
MISSES <number>, and TOTAL <value> where the task wants something as low as possible. It is run for you whenever the files \
change, and you see what it prints.
- First bring the misses to zero. Then lower the total, and keep a change only while the misses stay at zero."""

REVIEW_SYSTEM = """You are an independent senior engineer reviewing another engineer's deliverables before \
they are issued. You see the task, the text extracted from each deliverable, the engineer's summary and the names \
of the project files. You do not see the project documents, so never judge a value against them. Images \
and charts are not extracted: a [figure] or [chart] mark shows where each one is, so never report one as \
missing where a mark shows it, and do not judge their content.

Check, in this order of importance:
E8 Requirements: every item the task asks for is present.
E3 Demand and capacity: each check shows demand, capacity, their ratio and the result, and the ratio agrees with \
the numbers.
E9 Consistency: the same quantity has the same value in every file, table and the summary.
E1 Units: every quantity has units, and conversions are right.
E7 Magnitude and sign: key numbers are plausible in size and sign, under the conventions the deliverable states.
E10 Criteria and load cases: every load case and limit state the task or the deliverable's own criteria require \
is checked (strength and serviceability), and safety factors are applied once.
E2 Basis: each check names the code, its edition and the clause or equation, and the load combination.
E6 Assumptions: the assumptions that govern a result are stated.

Report only gaps you can show. Each finding quotes, word for word, text you can see: for a missing item, the \
task's words that ask for it (task_quote); otherwise the deliverable's words (file_quote), with the numbers if you \
redid the arithmetic. Text marked as truncated is not missing. Mark a finding major only if you would refuse to \
issue the deliverable because of it.

Answer with JSON only, in this form:
{"findings": [{"check": "E8", "severity": "major", "file": "<path>", "where": "<section, table or cell>", \
"task_quote": "<exact words>", "file_quote": "<exact words>", "problem": "<what is wrong>", "fix": "<what to \
change>"}], "summary": "<one line>"}
Use an empty findings list when nothing needs fixing."""

REVIEW_RULES = (
    "Rules: fix each gap in the deliverable files themselves (edit the script that builds a file and run it again,"
    " or edit the file in place) and keep all other content as it is. Before you change a number the reviewer"
    " questions, recompute it with code from the project documents; if the reviewer is wrong, keep your value and"
    " say why in one line of your summary. Do not add anything the task did not ask for, and do not remove correct"
    " content or sections. About {left} are left. When you are done, answer again with your summary.")

SELF_CHECK = (
    "[harness] About {left} are left. Before you finish: re-read the task and list every item it asks"
    " for; open each deliverable and check it against that list, and check units, each demand against its"
    " capacity, the revisions you used and your assumptions. Fix any gap in the files themselves (edit the script"
    " that builds a file and run it again, or edit the file in place) and keep all other content as it is. Do not"
    " add anything the task did not ask for. Then answer again with your summary.")

# the reviewer's checks, most important first (E4 revisions and E5 document
# conflicts need the documents, which the quick level does not see)
REVIEW_ORDER = ("E8", "E3", "E9", "E1", "E7", "E10", "E2", "E6")
# checks about what a deliverable says: their quote must come from the files
FILE_QUOTE_CHECKS = ("E1", "E2", "E3", "E6", "E7", "E9")
QUOTE_GAP = 300  # the most characters an ellipsis may stand for


def parse_findings(text: str) -> list[dict[str, Any]] | None:
  """The reviewer's findings from its JSON answer, or None when it is not JSON."""
  body = (text or "").strip()
  fence = re.search(r"```(?:json)?\s*(.*?)```", body, re.S)
  if fence:
    body = fence.group(1).strip()
  candidates = [body]
  start, end = body.find("{"), body.rfind("}")
  if 0 <= start < end:
    candidates.append(body[start : end + 1])
  for candidate in candidates:
    try:
      data = json.loads(candidate)
    except ValueError:
      continue
    items = data.get("findings") if isinstance(data, dict) else data if isinstance(data, list) else None
    if isinstance(items, list):
      return [f for f in items if isinstance(f, dict)]
  # an answer cut at the token limit: the findings that are complete
  start = re.search(r'"findings"\s*:\s*\[', body)
  items, at, decoder = [], start.end() if start else 0, json.JSONDecoder()
  while start:
    while at < len(body) and body[at] in " \t\r\n,":
      at += 1
    try:
      item, at = decoder.raw_decode(body, at)
    except ValueError:
      break
    if isinstance(item, dict):
      items.append(item)
  return items or None


_SAME = {ord(c): "'" for c in "\u2018\u2019\u201a\u201b\u2032"}
_SAME.update({ord(c): '"' for c in "\u201c\u201d\u201e\u201f"})
_SAME.update({ord(c): "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"})


def _norm(text: Any) -> str:
  text = unicodedata.normalize("NFKC", str(text or "")).translate(_SAME)
  return " ".join(text.split()).lower()


def quoted(quote: Any, source: str) -> bool:
  """True when the quote, or each part of it around an ellipsis, is in the
  normalised source, in order and at most QUOTE_GAP characters apart. It
  proves something only with 8 characters in one part and 4 in each."""
  parts = [p.strip() for p in re.split(r"\.\.\.|\u2026", _norm(quote)) if p.strip()]
  if not parts or max(map(len, parts)) < 8 or min(map(len, parts)) < 4:
    return False
  start = source.find(parts[0])
  while start >= 0:
    at, near = start + len(parts[0]), True
    for p in parts[1:]:
      found = source.find(p, at)
      if found < 0 or found - at > QUOTE_GAP:
        near = False
        break
      at = found + len(p)
    if near:
      return True
    start = source.find(parts[0], start + 1)
  return False


def filter_findings(findings: list[dict[str, Any]], task: str, corpus: str
                    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
  """Keeps findings whose quotes are really in the task or the deliverables.

  Returns (majors to send, minors, dropped). A missing item (E8) must quote the
  task, a finding about what a file says (FILE_QUOTE_CHECKS) the files, and E10
  either. Majors are ranked by
  REVIEW_ORDER; basis and assumption findings (E2, E6) take at most two places.
  """
  task_n, corpus_n = _norm(task), _norm(corpus)
  majors, minors, dropped = [], [], []
  for f in findings:
    code = str(f.get("check", "")).upper().strip()
    if code not in REVIEW_ORDER or not str(f.get("problem", "")).strip():
      dropped.append(f)
      continue
    in_task, in_files = quoted(f.get("task_quote"), task_n), quoted(f.get("file_quote"), corpus_n)
    if not (in_task if code == "E8" else in_files if code in FILE_QUOTE_CHECKS else in_task or in_files):
      dropped.append(f)
      continue
    f["check"] = code
    (majors if str(f.get("severity", "")).lower() == "major" else minors).append(f)
  majors.sort(key=lambda f: REVIEW_ORDER.index(f["check"]))
  kept, basis = [], 0
  for f in majors:
    if f["check"] in ("E2", "E6"):
      basis += 1
    if (f["check"] in ("E2", "E6") and basis > 2) or len(kept) >= REVIEW_MAJORS:
      minors.append(f)
    else:
      kept.append(f)
  return kept, minors[:6], dropped


# Text of the deliverables for the reviewer, by a standard-library script run in
# the task container; it writes only its JSON under /tmp/.forge.
EXTRACT_PY = r'''
import html, importlib.machinery, io, json, os, re, signal, subprocess, sys, tarfile, types, zipfile
from xml.etree import ElementTree as ET

PER_FILE, TOTAL, MEMBER_MAX, BIG = 40000, 100000, 20 * 1024 * 1024, 50 * 1024 * 1024
PER_FILE_SEC, LONG = 8, 80000  # seconds per file; text past LONG is not read
MEMBERS = 300  # members of one archive that are read
if os.environ.get("FORGE_EXTRACT"):
    PER_FILE, TOTAL, LONG = map(int, os.environ["FORGE_EXTRACT"].split(","))
TEXT = (".md", ".txt", ".csv", ".tsv", ".json", ".geojson", ".xml", ".html", ".htm", ".yaml", ".yml",
        ".py", ".tex", ".log", ".ini", ".cfg", ".toml", ".svg")
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"


def clip(text, cap):
    if len(text) <= cap:
        return text
    if cap < 1000:
        return "[not shown: the review text limit is reached]"
    head = int(cap * 0.75)
    tail = cap - head
    return (text[:head] + "\n[truncated: kept the first %d and the last %d of %d characters]\n"
            % (head, tail, len(text)) + text[-tail:])


def part(z, name):
    if z.getinfo(name).file_size > MEMBER_MAX:
        raise ValueError("%s is larger than %d MB" % (name, MEMBER_MAX // 1048576))
    return z.read(name)


def media(z):
    names = z.namelist()
    images = sum(1 for n in names if re.search(r"/media/[^/]+$", n))
    charts = sum(1 for n in names if re.search(r"/charts/chart[^/]*\.xml$", n))
    if not images and not charts:
        return ""
    return "[the file holds %d images and %d charts; their content is not extracted]" % (images, charts)


def para(p, line="\n"):
    t = ""
    for x in p.iter():
        if x.tag in (W + "t", M + "t"):
            t += x.text or ""
        elif x.tag == W + "tab" and not x.attrib:  # with attributes it sets a tab stop
            t += " "
        elif x.tag in (W + "br", W + "cr"):
            t += line
    t = t.strip()
    marks = ""
    for r in p.iter(W + "r"):
        if any(e.tag in (W + "drawing", W + "pict") for e in r):
            marks += " [chart]" if any(e.tag == C + "chart" for e in r.iter()) else " [figure]"
    t = (t + marks) if t.strip() else marks.strip()
    style = p.find(W + "pPr/" + W + "pStyle")
    s = (style.get(W + "val") or "").lower() if style is not None else ""
    level = re.search(r"\d", s)
    return "#" * (min(6, int(level.group())) if level else 1) + " " + t if t and (s.startswith("heading") or s == "title") else t


def blocks(parent, out, size):
    for child in parent:
        if size[0] > LONG:
            if not out or not out[-1].startswith("[further text"):
                out.append("[further text not read: the document is long]")
            return
        if child.tag in (W + "sdt", W + "sdtContent", W + "customXml", W + "smartTag"):
            blocks(child, out, size)
            continue
        if child.tag == W + "p":
            t = para(child)
        elif child.tag == W + "tbl":
            t = "\n".join("| " + " | ".join(" ".join(para(p, " ") for p in tc.iter(W + "p")).strip()
                                            for tc in tr.findall(W + "tc")) + " |"
                          for tr in child.findall(W + "tr"))
        else:
            continue
        if t.strip():
            out.append(t)
            size[0] += len(t)


def loose(xml, name, err):
    """Text by pattern from XML that does not parse, with a visible warning."""
    lines = []
    for chunk in re.split(r"</(?:w|a):p>", xml.decode("utf-8", "replace")):
        t = "".join(re.findall(r"<(?:w|a):t(?:\s[^>]*)?>([^<]*)</(?:w|a):t>", chunk))
        if t.strip():
            lines.append(html.unescape(t))
    return ("[warning: %s is not well-formed XML (%s); Word may not open it; text read by pattern]\n"
            % (name, err) + "\n".join(lines))


def docx_text(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    xml = part(z, "word/document.xml")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as e:
        return loose(xml, "word/document.xml", e)
    body = root.find(W + "body")
    out, size = [], [0]
    blocks(body if body is not None else root, out, size)
    extra = []
    for n in sorted(z.namelist()):
        m = re.match(r"word/(header|footer|footnotes|endnotes)\d*\.xml$", n)
        if not m:
            continue
        try:
            t = " / ".join(x for x in (para(p, " ") for p in ET.fromstring(part(z, n)).iter(W + "p")) if x.strip())
        except (ET.ParseError, ValueError):
            continue
        if t:
            extra.append("%s: %s" % (m.group(1), t[:2000]))
    if extra:
        out += ["## Headers, footers and notes"] + extra
    note = media(z)
    return "\n".join(([note] if note else []) + out)


TOOLS = {}


def calculated(data):
    """What a workbook's formulas give, where a reader of the saved values should know it."""
    try:
        if not TOOLS:
            loader = importlib.machinery.SourceFileLoader("recalc", os.environ["FORGE_RECALC"])
            TOOLS["recalc"] = types.ModuleType(loader.name)
            loader.exec_module(TOOLS["recalc"])
        return ["[calculated, %s: %s]" % (k, " ".join(v.split())) for k, v in sorted(TOOLS["recalc"].doubts(data).items())]
    except Exception:
        return []


def xlsx_text(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    names = set(z.namelist())
    shared = []
    if "xl/sharedStrings.xml" in names:
        for si in ET.fromstring(part(z, "xl/sharedStrings.xml")).findall(S + "si"):
            shared.append("".join(t.text or "" for t in si.iter(S + "t")))
    rels = {}
    if "xl/_rels/workbook.xml.rels" in names:
        for rel in ET.fromstring(part(z, "xl/_rels/workbook.xml.rels")):
            rels[rel.get("Id")] = rel.get("Target") or ""
    sheets = ET.fromstring(part(z, "xl/workbook.xml")).find(S + "sheets")
    out, unsaved, size = [], 0, 0
    for sh in (list(sheets) if sheets is not None else []):
        target = rels.get(sh.get(R + "id"), "")
        path = target.lstrip("/") if target.startswith("/") else "xl/" + target
        if path not in names:
            continue
        if size > LONG:
            out.append("[sheet %s not read: the workbook is long]" % (sh.get("name") or "?"))
            continue
        out.append("## Sheet: " + (sh.get("name") or "?"))
        rows, cut = {}, False
        for c in ET.fromstring(part(z, path)).iter(S + "c"):
            kind, f, v = c.get("t", "n"), c.find(S + "f"), c.find(S + "v")
            value = v.text if v is not None else None
            if kind == "str" and v is not None:
                value = v.text or ""  # a formula whose saved result is an empty text
            if kind == "s" and value is not None:
                try:
                    value = shared[int(value)]
                except (ValueError, IndexError):
                    pass
            elif kind == "inlineStr":
                value = "".join(x.text or "" for x in c.iter(S + "t"))
            formula = f.text if f is not None and f.text else None
            if formula and value is None:
                unsaved += 1
            if value is None and not formula:
                continue
            m = re.match(r"([A-Z]+)(\d+)", c.get("r") or "")
            col, row = (m.group(1), int(m.group(2))) if m else ("?", 0)
            cell = "%s=%s" % (col, "" if value is None else value)
            if formula:
                cell += " [=%s%s]" % (formula, "" if value is not None else ", no saved value")
            elif kind == "e":
                cell += " [error value]"
            rows.setdefault(row, []).append(cell)
            size += len(cell) + 2
            if size > LONG:
                cut = True
                break
        for row in sorted(rows):
            out.append("R%d: %s" % (row, "; ".join(rows[row])))
        if cut:
            out.append("[further cells not read: the sheet is long]")
    if unsaved:
        out.insert(0, "[warning: %d formula cells have no saved value; a reader that does not recalculate"
                      " sees them empty]" % unsaved)
    out = calculated(data) + out
    note = media(z)
    return "\n".join(([note] if note else []) + out)


def pptx_text(data):
    z = zipfile.ZipFile(io.BytesIO(data))
    slides = sorted((n for n in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", n)),
                    key=lambda n: int(re.findall(r"\d+", n)[-1]))
    out, size = [], 0
    for n in slides:
        if size > LONG:
            out.append("[further slides not read]")
            break
        texts = [t.text for t in ET.fromstring(part(z, n)).iter(A + "t") if t.text]
        out += ["## " + n.split("/")[-1]] + texts
        size += sum(len(t) for t in texts)
    note = media(z)
    return "\n".join(([note] if note else []) + out)


def pdf_text(path):
    try:
        r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=20)
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.decode("utf-8", "replace")
    except Exception:
        pass
    try:
        import fitz
        with fitz.open(path) as doc:
            return "\n".join("--- page %d ---\n%s" % (i + 1, p.get_text()) for i, p in enumerate(doc))
    except Exception:
        pass
    try:
        import pypdf
        pages = pypdf.PdfReader(path).pages
        return "\n".join("--- page %d ---\n%s" % (i + 1, p.extract_text() or "") for i, p in enumerate(pages))
    except Exception:
        pass
    return "[no PDF text reader in this container, or the PDF has no text layer]"


def dxf_text(data):
    if data[:18] == b"AutoCAD Binary DXF":
        return "[binary DXF, not extracted]"
    lines = data.decode("utf-8", "replace").splitlines()
    layers, counts, texts, entity = set(), {}, [], None
    for i in range(0, len(lines) - 1, 2):
        code, value = lines[i].strip(), lines[i + 1].rstrip("\r")
        if code == "0":
            entity = value.strip()
        elif code == "2" and entity == "LAYER":
            layers.add(value.strip())
        elif code == "8" and entity not in (None, "LAYER"):
            key = (entity, value.strip())
            counts[key] = counts.get(key, 0) + 1
        elif code in ("1", "3") and entity in ("TEXT", "MTEXT", "ATTRIB", "ATTDEF", "DIMENSION"):
            texts.append(value)
    out = ["Layers: " + ", ".join(sorted(layers)),
           "Entities by type and layer: " + ", ".join("%s/%s: %d" % (e, l, n) for (e, l), n in sorted(counts.items())),
           "Texts:"]
    return "\n".join(out + texts)


def archive_text(members, depth):
    out, budget = [], 100 * 1024 * 1024
    for n, (name, size, read) in enumerate(members):
        head = "### member: %s (%d bytes)" % (name, size)
        if n >= 2000:
            out.append("[further members not read: the archive holds %d]" % len(members))
            break
        if size > MEMBER_MAX or size > budget or n >= MEMBERS:
            out.append(head + "\n[not extracted: %s]" % ("too many members" if n >= MEMBERS else "too large"))
            continue
        budget -= size
        try:
            body = extract(name, read(), depth + 1)
        except Exception as exc:
            body = "[could not read: %s]" % exc.__class__.__name__
        out.append(head + "\n" + body)
    return "\n".join(out)


def keep(folder, path, workdir, text):
    """A copy of a document's text for the agent, unless the file is text itself."""
    if path.lower().endswith(TEXT) or text.startswith("["):
        return
    to = os.path.join(folder, os.path.relpath(path, workdir).replace("../", "") + ".txt")
    os.makedirs(os.path.dirname(to), exist_ok=True)
    with open(to, "w", encoding="utf-8", errors="replace") as f:
        f.write(text[:2000000])


def extract(name, data, depth=0):
    low = name.lower()
    if low.endswith((".zip", ".tar.gz", ".tgz")) and depth >= 2:
        return "[nested archive not extracted]"
    if low.endswith(".zip"):
        z = zipfile.ZipFile(io.BytesIO(data))
        return archive_text([(i.filename, i.file_size, (lambda i=i: z.read(i)))
                             for i in z.infolist() if not i.is_dir()], depth)
    if low.endswith((".tar.gz", ".tgz")):
        t = tarfile.open(fileobj=io.BytesIO(data), mode="r:gz")
        return archive_text([(m.name, m.size, (lambda m=m: t.extractfile(m).read()))
                             for m in t.getmembers() if m.isfile()], depth)
    if low.endswith(".docx"):
        return docx_text(data)
    if low.endswith((".xlsx", ".xlsm")):
        return xlsx_text(data)
    if low.endswith(".pptx"):
        return pptx_text(data)
    if low.endswith(".pdf"):
        tmp = "/tmp/.forge/extract_%d.pdf" % os.getpid()
        with open(tmp, "wb") as f:
            f.write(data)
        return pdf_text(tmp)
    if low.endswith(".dxf"):
        return dxf_text(data)
    if low.endswith(TEXT):
        return data.decode("utf-8", "replace")
    try:
        if b"\0" not in data[:8192]:
            return data.decode("utf-8")
    except UnicodeDecodeError:
        pass
    return "[binary file, %d bytes, not extracted]" % len(data)


class TooSlow(BaseException):
    pass


def too_slow(signum, frame):
    raise TooSlow()


def save(out_path, result):
    with open(out_path + ".part", "w", encoding="utf-8", errors="replace") as f:
        json.dump(result, f, ensure_ascii=False)
    os.replace(out_path + ".part", out_path)


def main():
    out_path, workdir, paths = sys.argv[1], sys.argv[2], sys.argv[3:]
    result = {"files": {}, "list": []}
    for root, dirs, files in os.walk(workdir):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if len(result["list"]) < 200:
                result["list"].append(os.path.relpath(os.path.join(root, name), workdir))
        if len(result["list"]) >= 200:
            break
    save(out_path, result)
    signal.signal(signal.SIGALRM, too_slow)
    remaining = TOTAL
    for p in paths:
        signal.setitimer(signal.ITIMER_REAL, PER_FILE_SEC)
        try:
            if not os.path.exists(p):
                text = "[missing: the file does not exist]"
            elif os.path.getsize(p) > BIG:
                text = "[not extracted: larger than 50 MB]"
            elif p.lower().endswith(".pdf"):
                text = pdf_text(p)
            else:
                with open(p, "rb") as f:
                    text = extract(p, f.read())
        except TooSlow:
            text = "[not extracted: reading it took longer than %g s]" % PER_FILE_SEC
        except Exception as exc:
            text = "[could not read: %s: %s]" % (exc.__class__.__name__, str(exc)[:200])
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
        if os.environ.get("FORGE_COPIES"):
            try:
                keep(os.environ["FORGE_COPIES"], p, workdir, text)
            except OSError:
                pass
        text = clip(text, max(0, min(PER_FILE, remaining)))
        remaining -= len(text)
        result["files"][p] = text
        save(out_path, result)


main()
'''


# file types that the script above reads as they are: no copy of their text is needed
PLAIN_TYPES = tuple(re.findall(r"\.\w+", re.search(r"^TEXT = \((.+?)\)$", EXTRACT_PY, re.M | re.S)[1]))
# project files whose text the script above cannot give
NO_TEXT_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".tif", ".tiff", ".bmp", ".webp", ".ico", ".mp4", ".mov", ".mp3", ".wav", ".dwg",
                 ".rvt", ".exe", ".dll", ".so", ".bin", ".pyc", ".ttf", ".otf", ".woff", ".gz", ".7z", ".rar", ".parquet", ".pkl", ".npy")

MCP_DIRECT = """

The task also offers its own tools (the functions named <server>__<tool>)."""

MCP_CATALOG = """

The task also offers its own tools, listed below by server. Call mcp_find to see a tool's parameters, then mcp_call \
to run it.
{catalog}"""

SUMMARY_PROMPT = """The conversation is getting long, so the earlier turns will be removed. Write notes that let you \
continue without them: what the task requires, what you found in the files, every file you created or changed (with \
its path and state), the numbers and decisions so far, and what remains to do. Be specific. Copy names, numbers with their \
units, dates and clauses exactly, each with its document: whatever is not in the notes has to be read again before it is \
used or quoted."""
NOTES_PROMPT = """Below is the log of your work on a task: the task, what you wrote, your tool calls and their outputs. \
Long parts are shortened.

%s

End of the log. """ + SUMMARY_PROMPT + """ Answer with the notes alone: no tool can be called here."""


def tool(
    name: str, description: str, required: list[str], **properties: Any
) -> dict[str, Any]:
  """Builds an OpenAI function-tool definition dictionary.

  Args:
    name: Tool function name.
    description: Human-readable tool description.
    required: List of required parameter names.
    **properties: Parameter JSON Schema definitions keyed by parameter name.

  Returns:
    An OpenAI function-tool specification dictionary.
  """
  return {
      "type": "function",
      "function": {
          "name": name,
          "description": description,
          "parameters": {
              "type": "object",
              "properties": properties,
              # an empty list is left out: some endpoints refuse it
              **({"required": required} if required else {}),
          },
      },
  }


TOOLS = [
    tool(
        "bash",
        "Run a bash command in the task container and return its exit code and"
        " output. Each call starts a new shell in the working directory: only"
        " files persist between calls.",
        ["command"],
        command={"type": "string"},
        timeout_sec={
            "type": "integer",
            "description": (
                "Stop the command after this many seconds (default 120)."
            ),
        },
    ),
    tool(
        "read_file",
        "Read a text file from the task container.",
        ["path"],
        path={"type": "string"},
    ),
    tool(
        "write_file",
        "Create or overwrite a file in the task container; parent directories"
        " are created.",
        ["path", "content"],
        path={"type": "string"},
        content={"type": "string"},
        append={
            "type": "boolean",
            "description": (
                "Add to the end of the file instead (write a large file in"
                " parts)."
            ),
        },
    ),
    tool(
        "edit_file",
        "Replace exact text in a file. old_text must occur exactly once unless"
        " replace_all is true.",
        ["path", "old_text", "new_text"],
        path={"type": "string"},
        old_text={"type": "string"},
        new_text={"type": "string"},
        replace_all={"type": "boolean"},
    ),
]
VIEW_TOOL = tool(
    "view_image",
    "Look at a picture file (PNG, JPEG, TIFF, ...: a drawing, a scan, a photo, a"
    " chart), at one page of a PDF, or at a picture inside a .docx, .xlsx or .pptx."
    f" It comes right after the results of your calls, scaled down to {pictures.LONG} pixels where its long side is longer."
    " For small text, dimensions or counting symbols, view one region at a time.",
    ["path"],
    path={"type": "string"},
    page={
        "type": "integer",
        "description": (
            "Page of the PDF or TIFF, or the number of the picture inside an"
            " office file (default 1)."
        ),
    },
    region={
        "type": "array",
        "items": {"type": "number"},
        "description": (
            "The part to show enlarged: [left, top, right, bottom] in percent of"
            " the whole picture, such as [50, 0, 100, 40]."
        ),
    },
)
FORGE_TOOLS = [
    tool(
        "ledger_update",
        "Record task state that must survive: deliverables (path and what),"
        " requirements, facts (key results and assumptions), read (input path"
        " and a one-line digest), drafts (path and full text of a text deliverable"
        " that cannot be written to its file yet).",
        [],
        deliverables={
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "what": {"type": "string"},
                    "build": {
                        "type": "string",
                        "description": "Shell command that builds this file",
                    },
                },
                "required": ["path"],
            },
        },
        requirements={"type": "array", "items": {"type": "string"}},
        facts={"type": "array", "items": {"type": "string"}},
        read={
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "digest": {"type": "string"},
                },
                "required": ["path", "digest"],
            },
        },
        drafts={
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "path": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["path", "text"],
            },
        },
    ),
    tool(
        "check_deliverables",
        "Check every registered deliverable: present, non-empty, valid format,"
        " no template text left, not a copy of an input.",
        [],
        note={"type": "string", "description": "Optional; ignored."},
    ),
]
MCP_TOOLS = [
    tool(
        "mcp_find",
        "Show the description and parameters of the task's own tools that match"
        " a query.",
        ["query"],
        query={
            "type": "string",
            "description": "A tool name, or words describing what you need.",
        },
    ),
    tool(
        "mcp_call",
        "Run one of the task's own tools.",
        ["tool", "arguments"],
        tool={"type": "string", "description": "The tool's name as listed."},
        arguments={"type": "object"},
    ),
]


def clip(text: str, limit: int = TOOL_RESULT_CHARS) -> str:
  """Truncates `text` in the middle if it exceeds `limit` characters.

  Args:
    text: String to clip.
    limit: Maximum character length before truncation.

  Returns:
    The original string if within `limit`, or a middle-truncated string.
  """
  if len(text) <= limit:
    return text
  head = limit * 2 // 3
  return (
      f"{text[:head]}\n[... {len(text) - limit} characters cut"
      f" ...]\n{text[-(limit - head):]}"
  )


def parse_arguments(call: dict[str, Any]) -> dict[str, Any] | str:
  """Parses a tool call's arguments into a dict or returns an error string.

  Rewrites `call["arguments"]` as canonical JSON (`"{}"` when invalid) because
  endpoints reject conversations containing malformed tool-call arguments.

  Args:
    call: Tool-call dictionary with an `arguments` JSON string field.

  Returns:
    The parsed arguments dictionary, or an error string for the model.
  """

  def reject(constant):
    raise ValueError(f"{constant} is not valid JSON")

  if call.get("error"):  # a call written as text that cannot be run
    return call["error"]
  try:
    args = json.loads(call["arguments"] or "{}", parse_constant=reject)
    if not isinstance(args, dict):
      raise ValueError("the arguments must be a JSON object")
    call["arguments"] = (
        json.dumps(args, ensure_ascii=False)
        .encode("utf-8", "replace")
        .decode("utf-8")
    )
    return args
  except ValueError as exc:
    call["arguments"] = "{}"
    return (
        f"error: the arguments are not a valid JSON object ({exc}); send the"
        " call again"
    )


def unique_name(name: str, taken: Any) -> str:
  """Truncates `name` to 64 chars and appends `_2`, `_3`, ... if in `taken`.

  Args:
    name: Desired function name.
    taken: Collection or mapping of already-used function names.

  Returns:
    A unique function name of at most 64 characters.
  """
  candidate, n = name[:64], 1
  while candidate in taken:
    n += 1
    candidate = f"{name[:63 - len(str(n))]}_{n}"
  return candidate


def work_log(turns: list[dict[str, Any]]) -> str:
  """The turns without the system prompt as one text of at most `NOTES_CHARS`
  characters. Its long parts are clipped, all at the same length."""

  def shown(call: dict[str, Any], most: int) -> str:
    name, text = call["function"]["name"], call["function"]["arguments"]
    try:
      text = "\n".join(str(v) for v in json.loads(text).values())
    except (ValueError, AttributeError):
      pass
    return f"[call of {name}]\n{clip(text, most)}"

  text = ""
  for most in (8_000, 4_000, 2_000, 1_000):
    parts = []
    for m in turns:
      if m["role"] != "system":
        said = [clip(m["content"], most)] if m.get("content") else []
        said += [shown(call, most) for call in m.get("tool_calls") or []]
        parts.append("\n".join([{"assistant": "[you]", "tool": "[output]"}.get(m["role"], f"[{m['role']}]"), *said]))
    text = "\n\n".join(parts)
    if len(text) <= NOTES_CHARS:
      return text
  return clip(text, NOTES_CHARS - 100)


def visible(text: str) -> str:
  """Strips `<think>...</think>` reasoning blocks and gpt-oss's markup from `text`.

  Args:
    text: Assistant response content string.

  Returns:
    The trimmed response text with inline `<think>` blocks removed.
  """
  return text_tools.plain(re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.S)).strip()


def extra_fields(part: Any, known: set[str]) -> dict[str, Any]:
  """Extracts non-null extra fields from a streamed SDK object `part`.

  The OpenAI SDK stores undeclared provider fields in `part.model_extra`.

  Args:
    part: Streamed Pydantic model object (delta, tool call, or function).
    known: Set of standard field names to exclude.

  Returns:
    Dictionary of extra fields not in `known` whose values are not `None`.
  """
  fields = getattr(part, "model_extra", None) or {}
  return {k: v for k, v in fields.items() if k not in known and v is not None}


def merged(old: Any, new: Any, key: str = "") -> Any:
  """Merges a single delta's extra field value `new` into `old`.

  Merges dictionaries key-by-key, concatenates lists, and replaces scalars.
  Delegates `thinking_blocks` lists to `thinking_blocks()`.

  Args:
    old: Accumulated field value so far.
    new: Incoming delta field value.
    key: Field name being merged.

  Returns:
    The merged field value.
  """
  if key == "thinking_blocks" and isinstance(new, list):
    return thinking_blocks(old if isinstance(old, list) else [], new)
  if isinstance(old, dict) and isinstance(new, dict):
    return {**old, **{k: merged(old.get(k), v, k) for k, v in new.items()}}
  if isinstance(old, list) and isinstance(new, list):
    return old + new
  return new


def thinking_blocks(
    blocks: list[dict[str, Any]], new: list[Any]
) -> list[dict[str, Any]]:
  """Accumulates streamed Claude `thinking_blocks` deltas.

  Joins consecutive deltas into the current block until a `signature` closes it;
  redacted blocks (containing `data`) arrive whole and are kept separate.

  Args:
    blocks: Existing list of accumulated thinking blocks.
    new: New list of thinking block deltas from the stream chunk.

  Returns:
    Updated list of thinking block dictionaries.
  """
  out = [dict(b) for b in blocks]
  for b in new:
    if not isinstance(b, dict):
      continue
    last = out[-1] if out else None
    if (
        last is None
        or last.get("signature")
        or last.get("data")
        or b.get("data")
        or last.get("type") != b.get("type")
    ):
      out.append(dict(b))
      continue
    last["thinking"] = (last.get("thinking") or "") + (b.get("thinking") or "")
    if b.get("signature"):
      last["signature"] = b["signature"]
  return out


def signed(block: Any) -> bool:
  """Returns whether `block` has a `signature` or redacted `data` field.

  Args:
    block: Candidate thinking block dictionary.

  Returns:
    `True` if Claude will accept `block` in a subsequent turn, else `False`.
  """
  return isinstance(block, dict) and bool(
      block.get("signature") or block.get("data")
  )


def drop_thinking(
    message: dict[str, Any], unless: Any = lambda block: False
) -> dict[str, Any]:
  """Filters `thinking_blocks` in `message`, keeping blocks matching `unless`.

  Args:
    message: Assistant message dictionary to modify in place.
    unless: Predicate `unless(block)` returning `True` for blocks to keep.

  Returns:
    The modified `message` dictionary.
  """
  if isinstance(message.get("thinking_blocks"), list):
    message["thinking_blocks"] = [
        b for b in message["thinking_blocks"] if unless(b)
    ]
  fields = message.get("provider_specific_fields")
  if isinstance(fields, dict) and isinstance(
      fields.get("thinking_blocks"), list
  ):
    message["provider_specific_fields"] = {
        **fields,
        "thinking_blocks": [b for b in fields["thinking_blocks"] if unless(b)],
    }
  return message


def thoughts(message: dict[str, Any]) -> list[dict[str, Any]]:
  """The signed thinking blocks of one of Claude's answers, in their order."""
  held = message.get("thinking_blocks") or (message.get("provider_specific_fields") or {}).get("thinking_blocks")
  return [b for b in held or [] if signed(b)]


def seal(block: dict[str, Any]) -> str:
  """What tells one thinking block from every other."""
  return block.get("signature") or block["data"]


def bound(messages: list[dict[str, Any]], tools: list[dict[str, Any]], made: dict[str, tuple[str, str]]) -> tuple[str, str]:
  """Takes out the thinking blocks of Claude's that no longer fit the conversation.

  Since Opus 5.5 a block is valid only behind what it was made behind: the same
  tools, the same messages, and the same thinking block before it. When one of them
  changed (a tool result cut to save context, notes in the place of old turns), the
  request can be refused, and its next one as well. The answer keeps its text and
  its calls without them; blocks made before the change, and after it, stay.

  Args:
    messages: The conversation as it is about to go out. Blocks leave it here for good.
    tools: The tools on offer.
    made: What each answer's thinking was made behind, by its first block's `seal`.

  Returns:
    What the thinking of the answer to come will be made behind.
  """
  before, last, dropped = hashlib.sha256(json.dumps(tools, sort_keys=True).encode()), "", 0
  for m in messages:
    if run := thoughts(m):
      if made.get(seal(run[0])) == (before.hexdigest(), last):
        last = seal(run[-1])
      else:
        drop_thinking(m)
        dropped += len(run)
    rest = {k: v for k, v in m.items() if k not in ("thinking_blocks", "provider_specific_fields", "reasoning_content")}
    before.update(json.dumps(rest, sort_keys=True).encode())
  if dropped:
    trace("thinking_dropped", blocks=dropped, kept=sum(len(thoughts(m)) for m in messages))
  return before.hexdigest(), last


def pictured(messages: list[dict[str, Any]], album: dict[int, pictures.Picture]) -> list[dict[str, Any]]:
  """The messages as they go out: the pictures that a message names follow its text."""
  if not any(m.get("pictures") for m in messages):
    return messages
  out = []
  for m in messages:
    if "pictures" in m:
      m = dict(m)
      parts = [{"type": "image_url", "image_url": {"url": album[n].url}} for n in m.pop("pictures")]
      m["content"] = [{"type": "text", "text": m["content"]}, *parts]
    out.append(m)
  return out


def marked(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
  """Returns the messages a Chat Completions call sends.

  For Claude, this is a copy whose system prompt and newest message carry
  `cache_control`, so every turn reads the conversation so far from the cache
  instead of paying for all of it again. So does the message that was the newest
  one call ago: Claude looks for a cached prefix at most 20 blocks back, and an
  answer with ten calls and their results is longer. A tool's result goes out in
  one and the same form with a mark and without. The stored conversation stays as
  it is.

  Args:
    messages: The conversation so far.

  Returns:
    `messages` itself for other models, or the marked copy for Claude.
  """
  if not CACHE_MARK:
    return messages
  out = [
      {**m, "content": [{"type": "text", "text": m["content"]}]}
      if m["role"] == "tool" and isinstance(m["content"], str) and m["content"].strip() else m
      for m in messages
  ]
  answered = max((n for n, m in enumerate(out) if m["role"] == "assistant"), default=1)
  for i in {0, answered - 1, len(out) - 1}:
    m, content = out[i], out[i].get("content")
    if isinstance(content, str) and content:
      out[i] = {
          **m,
          "content": [{
              "type": "text",
              "text": content,
              "cache_control": {"type": "ephemeral"},
          }],
      }
    elif isinstance(content, list) and content:  # a text and its pictures
      out[i] = {**m, "content": [*content[:-1], {**content[-1], "cache_control": {"type": "ephemeral"}}]}
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


def response_input(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
  """Converts Chat Completions messages into Responses API input items.

  Assistant turns produced by the Responses API are replayed using their saved
  output items (including encrypted reasoning). Each function call takes its id
  and name from the turn's stored tool call, and its arguments as
  `parse_arguments` rewrote them.

  Args:
    messages: Conversation messages in Chat Completions format.

  Returns:
    The `input` list for a Responses API call.
  """
  items = []
  for m in messages:
    if m["role"] == "tool":
      items.append({
          "type": "function_call_output",
          "call_id": m["tool_call_id"],
          "output": m["content"],
      })
    elif m["role"] != "assistant":
      content = m["content"]
      if isinstance(content, list):  # a text and its pictures
        content = [{"type": "input_text", "text": p["text"]} if p["type"] == "text"
                   else {"type": "input_image", "image_url": p["image_url"]["url"]} for p in content]
      items.append({"role": m["role"], "content": content})
    elif "output_items" in m:
      calls = iter(m.get("tool_calls") or [])
      for item in m["output_items"]:
        call = None
        if item.get("type") == "function_call":
          call = next(calls, None)
        if call:
          item = {
              **item,
              "call_id": call["id"],
              "name": call["function"]["name"],
              "arguments": call["function"]["arguments"],
          }
        items.append(item)
    else:
      if m.get("content"):
        items.append({"role": "assistant", "content": m["content"]})
      items += [
          {
              "type": "function_call",
              "call_id": c["id"],
              "name": c["function"]["name"],
              "arguments": c["function"]["arguments"],
          }
          for c in m.get("tool_calls") or []
      ]
  return items


def chat_usage(usage: Any) -> Any:
  """Returns Responses API `usage` in the shape `record` and `report` read.

  Args:
    usage: A Responses API usage object, or None.

  Returns:
    An object with `prompt_tokens`, `completion_tokens` and
    `prompt_tokens_details.cached_tokens`, as Chat Completions reports them, or
    None.
  """
  if usage is None:
    return None
  details = getattr(usage, "input_tokens_details", None)
  return types.SimpleNamespace(
      prompt_tokens=usage.input_tokens or 0,
      completion_tokens=usage.output_tokens or 0,
      prompt_tokens_details=types.SimpleNamespace(
          cached_tokens=getattr(details, "cached_tokens", 0) or 0
      ),
  )


class MCPServer(taskbridge.MCPClient):
  """Client wrapper for a single task MCP server and its discovered tools."""

  def __init__(self, session: taskbridge.Session, spec: dict[str, Any]):
    super().__init__(session, spec["url"], client="custom-harness")
    self.name = spec["name"]
    self.tools: list[dict[str, Any]] = []
    self.pictures: list[str] = []  # those of the last answer, as base64

  async def start(self) -> None:
    """Initializes the MCP session and fetches the server's tool list."""
    await self.initialize()
    self.tools = await self.list_tools()

  async def call(self, name: str, arguments: dict[str, Any]) -> str:
    """Calls tool `name` on the MCP server and formats the result as text.

    Args:
      name: Unprefixed MCP tool name on this server.
      arguments: Tool input arguments dictionary.

    Returns:
      Formatted text output (prefixed with `error: ` if `isError` is set).
    """
    self.pictures = []
    result = await self.call_tool(name, arguments)
    parts = []
    content = (
        result.get("content") if isinstance(result.get("content"), list) else []
    )
    for item in content:
      kind = item.get("type") if isinstance(item, dict) else None
      if kind == "text":
        parts.append(str(item.get("text", "")))
      elif kind == "resource":
        parts.append(json.dumps(item.get("resource"))[:TOOL_RESULT_CHARS])
      elif kind == "resource_link":  # its uri, name and mimeType
        parts.append(json.dumps(item)[:TOOL_RESULT_CHARS])
      elif kind == "image" and isinstance(item.get("data"), str):
        self.pictures.append(item["data"])  # Agent.mcp_pictures says what became of it
      else:
        parts.append(f"[{kind or 'unknown'} content not shown]")
    if not parts and not self.pictures and result.get("structuredContent") is not None:
      parts.append(json.dumps(result["structuredContent"]))
    text = "\n".join(parts) or ("" if self.pictures else "(no content)")
    return f"error: {text}" if result.get("isError") else text


class Reply:
  """Accumulates a streamed chat-completion response and its tool calls."""

  def __init__(self):
    self.text, self.reasoning, self.calls, self.usage, self.finish = (
        "",
        "",
        {},
        None,
        None,
    )
    self.extra = {}  # fields beyond DELTA_FIELDS, sent back with the message
    self.written = ""  # the text with its blocks, when calls were taken from it
    self.marked = False  # it came in gpt-oss's own markup
    self._by_index, self._by_id, self._last = {}, {}, None

  def add_call(self, part: Any) -> None:
    """Adds one streamed tool-call delta to the accumulated calls.

    Groups deltas by `index`, or by `id` when an endpoint omits or reuses
    `index`. Deltas with neither continue the most recent call unless
    `_another_call` detects a new call boundary. Preserves provider-specific
    extra fields on both the call and its `function`.

    Args:
      part: Streamed tool-call delta object from a completion chunk.
    """
    index, call_id = (
        getattr(part, "index", None),
        getattr(part, "id", None) or "",
    )
    function = getattr(part, "function", None)
    name = (getattr(function, "name", None) or "") if function else ""
    key = self._by_index.get(index) if index is not None else None
    if (
        key is not None
        and call_id
        and self.calls[key]["id"] not in ("", call_id)
    ):
      key = None
    if (
        key is not None
        and not call_id
        and name
        and self._another_call(self.calls[key], name)
    ):
      key = None
    if key is None and call_id:
      key = self._by_id.get(call_id)
    if (
        key is None
        and index is None
        and not call_id
        and self._last is not None
        and not (name and self._another_call(self.calls[self._last], name))
    ):
      key = self._last
    if key is None:
      key = len(self.calls)
      self.calls[key] = {
          "id": "",
          "name": "",
          "arguments": "",
          "extra": {},
          "function_extra": {},
      }
    if index is not None:
      self._by_index[index] = key
    if call_id:
      self._by_id[call_id] = key
    call = self.calls[key]
    call["id"] = call["id"] or call_id
    call["name"] = call["name"] or name
    call["arguments"] += (
        (getattr(function, "arguments", None) or "") if function else ""
    )
    call["extra"] = merged(call["extra"], extra_fields(part, CALL_FIELDS))
    if function:
      call["function_extra"] = merged(
          call["function_extra"], extra_fields(function, FUNCTION_FIELDS)
      )
    self._last = key

  @staticmethod
  def _another_call(call: dict[str, Any], name: str) -> bool:
    """Checks whether a nameless-ID delta for `name` starts a new tool call.

    Returns `True` when `call` already has a function name and either `name`
    differs or `call["arguments"]` is already a complete JSON object.

    Args:
      call: Currently accumulating tool-call dictionary.
      name: Function name on the incoming delta.

    Returns:
      `True` if the delta begins a separate tool call, else `False`.
    """
    if not call["name"]:
      return False
    if name != call["name"]:
      return True
    try:
      return isinstance(json.loads(call["arguments"]), dict)
    except ValueError:
      return False

  def message(self) -> dict[str, Any]:
    """Builds the assistant message dict for the conversation history.

    Preserves provider-specific fields while stripping unsigned thinking blocks
    that Claude would reject.

    Returns:
      The formatted assistant message dictionary.
    """
    # Claude refuses a text of nothing but white space, also one that it wrote itself
    message = {**self.extra, "role": "assistant", "content": self.text if self.text.strip() else None}
    if self.calls:
      message["tool_calls"] = [
          {
              **c["extra"],
              "id": c["id"],
              "type": "function",
              "function": {
                  **c["function_extra"],
                  "name": c["name"],
                  "arguments": c["arguments"],
              },
          }
          for c in self.calls.values()
      ]
    if self.reasoning:
      message["reasoning_content"] = self.reasoning
    return drop_thinking(message, unless=signed)


class OutOfTime(Exception):  # pylint: disable=g-bad-exception-name
  """Raised when retrying a failed model call would exceed the time budget."""


class BudgetStop(Exception):  # pylint: disable=g-bad-exception-name
  """Raised when a model call is refused with HTTP 402: no more can be paid for.

  The runner's budget gate answers this way before it sends anything (dev runs
  only), and so does a provider without credit. No later call can pass, so none
  is tried: the run ends with the files and notes there are.
  """


class CutOff(asyncio.TimeoutError):  # pylint: disable=g-bad-exception-name
  """Raised when a streamed reply is cut off by its per-call deadline.

  `reply` holds what had streamed by then; its visible text is kept as notes.
  """

  def __init__(self, reply: Any = None):
    super().__init__("cut off at the call's deadline")
    self.reply = reply


class StreamBadRequest(openai.OpenAIError):  # pylint: disable=g-bad-exception-name
  """Raised when an SSE stream reports a non-retryable bad request error.

  OpenAI streams report errors via `type` and `code` strings (such as
  `invalid_request_error` or `context_length_exceeded`) instead of an HTTP 400
  status. Treating them as 400-equivalent allows `remedy()` to adjust the
  request rather than retrying it unchanged.
  """


# `type` or `code` values of an in-stream error that mark a bad request
BAD_REQUEST = frozenset({
    "invalid_request_error",
    "context_length_exceeded",
    "invalid_value",
    "invalid_prompt",
})


def stream_error(error: Any) -> openai.OpenAIError:
  """Classifies an in-stream error object as a bad request or a truncated stream.

  Args:
    error: Error object or dict reported inside an SSE stream.

  Returns:
    `StreamBadRequest` if the error type, code, or message indicates an invalid
    request or context overflow; otherwise `StreamCut` so the call is retried.
  """
  def field(name: str) -> Any:
    if isinstance(error, dict):
      return error.get(name)
    return getattr(error, name, None)

  message = str(field("message") or "")
  named = {field("type"), field("code")} & BAD_REQUEST
  if named or CONTEXT_FULL.search(message):
    return StreamBadRequest(message)
  return StreamCut(f"the stream reported an error: {message}")


class StreamCut(openai.OpenAIError):  # pylint: disable=g-bad-exception-name
  """Raised when an SSE stream ends before reporting a finish reason.

  Indicates a dropped connection, proxy timeout, or transient in-stream error.
  The partial response is discarded and the call is retried.
  """


class Unreadable(StreamCut):  # pylint: disable=g-bad-exception-name
  """Raised when an answer holds a piece that is not JSON or has a shape no
  endpoint should send. It is asked for once more, not five times: the next
  answer probably has the same shape."""


class Agent:
  """Manages the conversation, tool execution, and context compaction loop."""

  def __init__(self, session: taskbridge.Session):
    self.session = session
    self.sees = VIEW_IMAGES  # whether pictures go to the model; no, once refused
    self.tools = list(TOOLS) + [VIEW_TOOL] * self.sees + list(FORGE_TOOLS)
    self.album: dict[int, pictures.Picture] = {}  # the pictures that the messages name in "pictures"
    self.fresh: list[pictures.Picture] = []  # those the last calls asked for
    self.shown = 0  # how many went into the conversation so far
    self.pictures_taken = False  # whether the endpoint ever answered a call with one
    self.ledger = forge.Ledger(workdir=session.workdir or "/")
    self.gates_passed: set[str] = set()
    self.total_time: float | None = None
    self.mcp: dict[str, tuple[MCPServer, dict[str, Any]]] = {}
    self.messages: list[dict[str, Any]] = []
    self.opened: dict[str, Any] | None = None  # the message with the project's documents
    self.prompt_tokens = 0
    # Each call asks for output_limit(): output_ceiling (MAX_OUTPUT_TOKENS,
    # lowered by shrink_output when the endpoint refuses that many), or less
    # when the context window has less room beside the prompt.
    self.output_ceiling = MAX_OUTPUT_TOKENS
    self.context_window: int | None = None  # learned from a context-full error
    self.max_output = self.output_ceiling  # the limit the last call asked for
    self.output_once: int | None = None  # a lower limit for the next call alone
    # max_tokens once an endpoint refuses this one
    self.token_limit = "max_completion_tokens"
    # empty once an endpoint refuses it
    self.effort = {"reasoning_effort": EFFORT}
    # whether the model's reasoning goes back with its messages; no, once refused
    self.keep_reasoning = True
    self.thought_behind: dict[str, tuple[str, str]] = {}  # what Claude's thinking blocks were made behind: bound()
    self.thinking_refused = 0  # calls that Claude's endpoint refused for a thinking block
    # whether calls go to the Responses API rather than Chat Completions
    self.responses = MODEL.lower().startswith(RESPONSES_MODELS)
    self.t0 = time.monotonic()
    self.tokens = 0  # that all model calls took
    self.money = 0.0  # the share of the money for them that is gone, where the endpoint says so
    self.ask_at = RESCUE_AT  # the share of the run from which on missing deliverables are asked for
    # D2: reminders waiting to go out as their own user message, notes for the
    # next tool result, and where a sent reminder sits (merged into the tool
    # result if the endpoint refuses a user message there)
    self.pending_user: list[str] = []
    self.harness_notes: list[str] = []
    self.models_told: dict[str, str] = {}  # what the agent heard last about a building model
    self.changed: set[str] = set()  # deliverables that were made or changed since the last check of versions
    self.versions_sec = 0.0  # what those checks took
    self.own = owncheck.OwnCheck()  # the agent's own check of its files
    self.own_sec = 0.0  # what running it took
    self.records_at: dict[str, tuple[str, str]] = {}  # a record of the agent -> (its path, its version) when it was read
    self.read_at = ""  # when the second reader read the files: "run" or "answer"
    self.models_sec = 0.0  # that opening them took
    self.reminder_at: int | None = None
    self.user_msgs_ok = True
    self.first_remind = 0.0  # share of the time when the first reminder went out
    # the review after an early answer
    self.review_rounds = 0
    self.review_next = False  # the last round sent major findings back
    self.review_answer: str | None = None  # the model's summary before the round
    self.review_sigs: dict[str, str | None] = {}
    self.before: dict[str, str] | None = None  # what the deliverables said when the fix round began
    self.told_unchanged = False
    self.missed: int | None = None  # misses that the agent's own check counted when the fix round began
    self.missed_by = 0  # which version of the check that was
    self.fix_requests: int | None = None  # model requests since the review message
    self.self_checked = False
    self.prefix: dict[str, str] = {}  # deliverable -> its copy from before a fix round
    self.passed = 0  # model calls since the first reminder without a file
    self.write_now = False  # WRITE_NOW went out
    self.by_text = False  # the next answer is taken as the files (WRITE_BLOCKS)
    self.by_texts = 0  # how many were asked for
    self.evidence: evidence.Evidence | None = None  # None when off, or when it failed at the start
    self.texts: dict[str, tuple[str, str]] = {}  # file -> (version, the text a script extracted)
    self.at_start: set[str] = set()  # the project's own files
    self.commands: list[str] = []  # the commands of container/ that are installed
    self.budget_stop = ""  # why no more model calls can be made (HTTP 402)
    self.notes_apart = False  # ask for notes in a message of their own
    self.notes_after = 0.0  # no call for notes below this prompt size
    self.form = 0 if self.responses else FORM_FIRST  # how answers are asked for: an index into FORMS
    self.blanks = 0  # empty answers in a row
    self.recent: list[bool] = []  # which answers in this form were empty
    self.blocks: list[tuple[str, str]] = []  # what the last answer ran as text
    self.repeats = 0  # how often in a row it was the same
    self.waited = False  # whether a command of the last answer had to wait for what the answer read
    self.stops = 0  # answers sent back because files were not there
    self.idle_stops = 0  # those in a row without a call in between
    self.stop_text = ""  # the answer sent back last
    self.hollows = 0  # answers sent back because the files held next to nothing
    self.hollow_files: dict[str, str] = {}  # what the files said at the last of them
    self.ran: dict[str, str | None] = {}  # deliverables that are programs: their version when a command ran them last
    self.pace: collections.deque[tuple[float, float]] = collections.deque(maxlen=PACE + 1)  # time and share of the budget at each of the last steps
    self.reads = 0  # messages with the text of project files that were never opened
    self.read_sigs: dict[str, str] = {}  # the saved files at the first of them
    # after a reply that ended in the grace time, its tools may run until this
    self.tools_until: float | None = None

  async def run(self) -> str:
    """Runs the agent tool-calling loop until the task is complete.

    Returns:
      The final summary message produced by the agent.
    """
    mcp = await self.connect_mcp()
    if self.sees:
      can = await pictures.proved()
      trace("pictures", **can)
      if can["png"] != "ok":
        self.stop_pictures()
    trace("ifc", at="start", opens=await bim.proved())
    left = self.session.time_left()
    system = SYSTEM.format(
        workdir=self.session.workdir,
        mcp=mcp,
        view="view_image, " if self.sees else "",
        look=LOOK if self.sees else "",
        minutes=int(left / 60) if left else "unlimited",
        draft_min=int(left * DRAFT_BY / 60) if left else 20,
    )
    if ENGINEERING_PROMPT:
      system = system.replace("\n\nWhen the work is done", ENGINEERING + "\n\nWhen the work is done", 1)
    self.messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": self.session.instruction},
    ]
    self.total_time = left
    self.t0 = time.monotonic()
    self.start_evidence()
    for path in forge.scope_paths(self.session.instruction):
      self.ledger.add_deliverable(path, source="scope")
    if self.repairs():
      # names without a full path as well, also beside full paths
      for path, quote in evidence.deliverables(self.session.instruction, self.session.workdir or "/"):
        self.ledger.add_deliverable(path, source="path" if "/" in quote.strip("./") else "bare")
    elif not self.ledger.deliverables:
      # "Save it as X.docx" with no folder: the working folder
      for path in forge.bare_paths(self.session.instruction, self.session.workdir):
        self.ledger.add_deliverable(path, source="bare")
    await self.start_recorder()
    await self.install_commands()
    await self.list_files(first=True)
    if self.ledger.deliverables:
      self.messages[-1]["content"] += (
          "\n\n[harness] Paths this task appears to ask you to produce: "
          + ", ".join(self.ledger.deliverables)
          + ". Confirm or correct them with ledger_update."
      )
    self.messages[-1]["content"] += self.picture_files()
    if text := await self.opening():
      self.opened = {"role": "user", "content": text}
      self.messages.append(self.opened)
    try:
      return await self.loop()
    except (BudgetStop, openai.OpenAIError) as exc:
      if len(self.messages) <= 2 + bool(self.opened) or not (self.ledger.deliverables or self.session.final_message):
        raise  # there is nothing to hand in, and the run must not look finished
      await self.session.log(f"the run ends early: {type(exc).__name__}: {str(exc)[:300]}")
      return await self.finish(
          "The budget for model calls is used up." if isinstance(exc, BudgetStop)
          else "The model does not answer any more.")

  async def loop(self) -> str:
    """The tool-calling loop. Returns the final answer."""
    head = ""  # the text of an answer cut off at the output limit
    while True:
      forge.stop_if_cancelled(self.session)
      to_cut, to_grace = self.lines()
      if to_cut is not None and to_cut <= 0:
        return await self.finish("Time is almost up.")
      asked, left = time.monotonic(), self.session.time_left()
      try:
        reply = await self.complete(
            tool_choice="none" if self.by_text else "auto",
            head=head,
            reserve=None if to_grace is None else left - to_grace,
            start_reserve=None if to_cut is None else left - to_cut,
        )
      except OutOfTime:
        return await self.finish(
            "Time is almost up, and the model is not answering."
        )
      # what it streamed is the answer if the summary call fails too
      except CutOff as cut:
        await self.salvage(cut.reply, head)
        return await self.finish("Time is almost up.")
      self.reminder_at = None
      by_text, self.by_text = self.by_text, False
      if self.fix_requests is not None:
        self.fix_requests += 1
        if self.fix_requests == REVIEW_FIX_REQUESTS:
          self.harness_notes.append(
              "[harness] The time for review fixes is over: save your files now and answer with"
              " your summary.")
        elif self.fix_requests >= REVIEW_FIX_REQUESTS + 5:
          return await self.finish("The review fix round ran out of requests.")
      late = to_cut is not None and time.monotonic() >= asked + to_cut
      if late:
        self.late_tools(time.monotonic() - asked - to_cut, reply)
      if FORMS[self.form][2] and reply.calls and await self.repeated(reply):
        reply.calls, reply.text = {}, reply.written
      if reply.finish == "content_filter" and not reply.calls:
        reply.text = ""  # the start of an answer that was stopped is none: ask again, without it
      arguments = [parse_arguments(call) for call in reply.calls.values()]
      if reply.text.strip() or reply.calls:
        # A turn with neither (its output went to hidden reasoning, or a content
        # filter stopped it) is not sent back: endpoints refuse an assistant
        # message with null content and no tool calls.
        self.messages.append(reply.message())
        if not self.keep_reasoning:
          self.messages[-1].pop("reasoning_content", None)
      text = visible(head + reply.text)
      if text and not by_text:
        self.session.final_message = text
        self.ledger.note_text(text)
      self.recent.append(not reply.calls and not visible(reply.text))
      if not self.recent[-1]:
        self.blanks = 0
      if not reply.calls:
        if late:
          return await self.finish("Time is almost up.", answered=bool(visible(reply.text)))
        if visible(reply.text) and reply.finish == "length":
          # cut off at the output limit: ask for the rest
          head, self.by_text = head + reply.text, by_text
          self.messages.append({
              "role": "user",
              "content": (
                  f"Your reply was cut off at the {self.max_output}-token"
                  " output limit. Continue where it stopped"
                  + (", with nothing before it." if by_text else
                     ", and put long content in files with write_file rather than in a reply.")
              ),
          })
          continue
        empty = self.recent[-1]
        if by_text and not empty:
          head = ""
          self.messages.append({"role": "user", "content": await self.take_blocks(text)})
          continue
        note = await (self.blank(reply) if empty else self.unfinished(text))
        if note:
          head = head if empty else ""
          if self.messages[-1].get("content") != note:
            self.messages.append({"role": "user", "content": note})
          continue
        if text and await self.review():
          head, self.blanks, self.recent = "", 0, []
          continue
        if self.recent[-1]:
          # its last words stand; after a fix round finish() takes the summary from before it
          return await self.finish("The model's answers arrive empty.",
                                   answered=bool(self.session.final_message) and not self.review_answer)
        return await self.finish("The model answered.", answered=True)
      head, self.idle_stops = "", 0
      self.pace.append((time.monotonic(), self.spent))
      # only calls written as text come with nothing seen in between; others are the model's to run side by side
      batch = text_tools.Batch(self.unread_files, wait=not self.waited) if FORMS[self.form][2] else None
      for call, args in zip(reply.calls.values(), arguments):
        forge.stop_if_cancelled(self.session)
        if late and time.monotonic() >= self.tools_until:
          # every call gets its result, or a later summary call is refused
          trace("cutoff", kind="tool_skipped", name=call["name"])
          self.messages.append(
              {"role": "tool", "tool_call_id": call["id"], "content": "not run: the time is up"})
          continue
        started = time.monotonic()
        refused = batch.refused(call["name"], args) if batch and isinstance(args, dict) else ""
        result = refused or (
            await self.run_tool(call["name"], args)
            if isinstance(args, dict)
            else args
        )
        trace("tool", name=call["name"], args=clipped(call.get("arguments") or "", 400),
              dur_s=round(time.monotonic() - started, 2), result_chars=len(result),
              result=clipped(result, 800))
        if reply.finish == "length" and isinstance(args, str):
          result += (
              f" Your reply hit the {self.max_output}-token output limit; write"
              " large files in parts."
          )
        self.messages.append(
            {"role": "tool", "tool_call_id": call["id"], "content": result}
        )
        if not refused:
          self.saw(call["name"], args, result)
          if batch and isinstance(args, dict):
            batch.ran(call["name"], args, result)
      self.waited = bool(batch and batch.waited)
      if late:
        return await self.finish("Time is almost up.")
      if self.session.time_left() is not None:
        self.messages[-1]["content"] += f"\n[{self.what_is_left()} left]"
      await self.check_version()
      await self.own_check()
      await self.read_midway()
      gate = await self.gates()
      if gate:
        self.messages[-1]["content"] += "\n" + gate
      self.send_pictures()
      self.send_user_notes()
      if self.prompt_tokens > self.compact_at():
        await self.compact()

  async def blank(self, reply: Reply) -> str:
    """After an answer with neither text nor a call: the message that asks again,
    or "" when the run may end.

    The model may be done. More often its call was lost on the way: some
    endpoints drop a call that gpt-oss writes into its hidden reasoning. So the
    form of the request changes step by step (FORMS): the same again, then not
    streamed, then with the tools as text in the answer, which nothing drops.
    """
    self.blanks += 1
    tokens = getattr(reply.usage, "completion_tokens", None)
    trace("blank", n=self.blanks, form=FORMS[self.form][0], finish=reply.finish, completion_tokens=tokens)
    # Once nothing can drop a call any more, and the files are in order, it is done:
    # unless it thinks at length each time, as for a call that is lost.
    if (self.blanks > BLANKS_MAX or self.blanks > (2 if (tokens or 0) < 300 else 5) and (FORMS[self.form][2] or self.responses)
        and await self.in_order("blank")):
      return ""
    if not tokens:  # the model wrote nothing: give the endpoint a moment
      to_cut, _ = self.lines()
      await self.pause(max(0.0, min(30, 2 ** self.blanks, 30 if to_cut is None else to_cut - 5)))
    if reply.finish == "length":
      return BLANK_LONG_NOTE
    if (self.blanks % 2 == 0 or sum(self.recent[-8:]) >= 3) and not self.responses and not (FORMS[self.form][2] and reply.marked):
      self.next_form()
      await self.session.log(f"answers arrive empty: asking in the form {FORMS[self.form][0]!r}")
    return BLANK_TEXT_NOTE if FORMS[self.form][2] else BLANK_NOTE

  async def unfinished(self, text: str) -> str:
    """When the model stops early while files that the task names are not there, or
    with words on what it does next: the message that sends it back to work, or ""
    when its answer may stand."""
    goes_on, before = GOES_ON.search(text.rstrip()), self.stop_text
    both = lambda new: before if new in before else new if before in new else f"{new}\n\n{before}"
    if self.idle_stops:  # it did nothing since, so what it said before still holds as well
      self.session.final_message = both(text)
    left = self.plan_left()
    if (self.stops >= UNFINISHED_MAX or self.idle_stops >= 2 or self.budget_stop or not self.ledger.deliverables
        or left is not None and left < REVIEW_FIX_MIN_SEC + self.margin()):
      return ""
    report = await self.checked("stop")
    gone = [p for p, v in report.items() if v and v[0] in ("missing", "empty")]
    guessed = [p for p in gone if self.ledger.deliverables[p].source in ("bare", "path")]
    if guessed:  # a name without its folder: it may be saved elsewhere, rightly
      there = await self.named(guessed)
      gone = [p for p in gone if p not in guessed or posixpath.basename(p) not in there]
    if not gone and not goes_on:
      return ""
    said = text if gone else text[:goes_on.start()].rstrip()  # not the words on a step that it then takes
    self.stops, self.idle_stops, self.stop_text = self.stops + 1, self.idle_stops + 1, both(said) if self.idle_stops else said
    trace("unfinished", n=self.stops, idle=self.idle_stops, paths=gone, goes_on=bool(goes_on))
    return UNFINISHED_NOTE.format(paths=", ".join(gone), left=self.what_is_left()) if gone else GOES_ON_NOTE.format(left=self.what_is_left())

  def hollow(self) -> str:
    """The message for a model that stops with files that are as good as missing: papers
    of headings, tables of one row, a program that nobody ran. "" when there are none,
    or when no file has changed since the last such message."""
    points = self.evidence.hollow() + [UNRUN.format(name=posixpath.basename(p)) for p, d in self.ledger.deliverables.items()
                                       if self.ledger.stat_ok and p.lower().endswith(PROGRAMS) and d.sig and self.ran.get(p) != d.sig]
    files = self.contents()
    if not points or self.hollows >= HOLLOW_MAX or self.hollows and files == self.hollow_files:
      return ""
    self.hollows, self.hollow_files = self.hollows + 1, files
    trace("hollow", n=self.hollows, points=[clipped(p, 200) for p in points])
    return HOLLOW_NOTE.format(points="\n".join(f"- {p}" for p in points[:8]), left=self.what_is_left())

  async def take_model(self, command: str) -> None:
    """A building model shows what the program that makes it is worth. When a deliverable
    is such a program and nobody named its model as a file to hand in, the first one
    that a command leaves in the work folder is looked at like the others."""
    if self.evidence is None or not bim.SPOKEN.search(self.session.instruction) or any(p.lower().endswith(bim.TYPES) for p in self.ledger.deliverables):
      return
    now = await self.list_files()
    path = max((p for p in now if p.lower().endswith(bim.TYPES) and p not in self.at_start), key=lambda p: float(now[p].split("|")[1]), default="")
    if path:
      self.ledger.add_deliverable(path, "what the program makes", source="made")
      await self.recorded([path], {}, await forge.stat_paths(self.session, [path]) or {}, command)

  def note_run(self, command: str, sigs: dict[str, Any]) -> bool:
    """Notes which of the deliverables that are programs a command ran, and in which version. Returns whether it ran one."""
    ran = False
    for path in self.ledger.deliverables:
      name, stem = re.escape(posixpath.basename(path)), re.escape(posixpath.splitext(posixpath.basename(path))[0])
      if path.lower().endswith(PROGRAMS) and re.search(
          rf"(?m)\b(?:python[\d.]*|pytest|bash|sh|source|node|Rscript|octave|julia)(?=\s)(?!\s+-m\s+py_compile)[^\n;|&]{{0,300}}?(?<![\w.-]){name}(?![\w.-])"
          rf"|\bpython[\d.]*\s[^\n;|&]{{0,99}}?-m\s+(?:\w+\.)*{stem}\b|(?:^[ \t]*|\bpython[\d.]*\s[^\n;|&]{{0,99}}?-c\s+[\"'](?:[^\n\"']{{0,300}}?[;\s])??)(?:from\s+(?:\w+\.)*{stem}\s+import|import\s[^\n#]{{0,300}}?\b{stem}\b|from\s+[\w.]+\s+import\s[^\n#]{{0,300}}?\b{stem}\b)"
          rf"|\brun_path\([^\n)]{{0,300}}?{name}|(?:^|[;&|(])[ \t]*[\w.${{}}~/-]*/{name}(?![\w.-])", command):
        self.ran[path], ran = sigs.get(path), True
    return ran

  async def in_order(self, at: str) -> bool:
    """Whether there are registered deliverables and none has a problem."""
    report = await self.checked(at)
    return bool(report) and not any(report.values())

  async def repeated(self, reply: Reply) -> bool:
    """Whether an answer with blocks is the final one: a summary that shows a
    command comes back the same each time the harness runs that command."""
    blocks = [(c["name"], c["arguments"]) for c in reply.calls.values()]
    self.repeats, self.blocks = self.repeats + 1 if blocks == self.blocks else 0, blocks
    if self.repeats:
      self.harness_notes.append("[harness] That was the same block as in your last answer. If the task is done, answer with"
                                " your summary and no block.")
    words = len(visible(text_tools.around(reply.written)))
    return self.repeats >= 5 and words >= 80 or self.repeats >= 2 and words > 0 and await self.in_order("repeat")

  def next_form(self) -> None:
    """Asks for the next answers in another way, one step along FORMS."""
    if self.form + 1 < len(FORMS):
      self.form, self.recent = self.form + 1, []
      trace("form", to=FORMS[self.form][0])

  async def checked(self, at: str, seconds: float = bim.SECONDS) -> dict[str, list[str]]:
    report = await forge.check(self.session, self.ledger)
    for path in [p for p, v in report.items() if v[:1] == ["missing"] and self.ledger.deliverables[p].source == "made"]:
      del report[path], self.ledger.deliverables[path]  # the program has been tried, and nobody asked for its model
    await self.check_models(report, time.monotonic() + seconds)
    for path, problems in report.items():
      if path in self.ledger.deliverables and not (problems and problems[0].startswith("unreadable")):
        self.ledger.deliverables[path].state = (
            "missing" if problems[:1] == ["missing"] else "broken" if forge.broken(problems) else "ok")
        if not problems and forge.unrevised(self.ledger.deliverables[path]):
          problems.append(forge.UNREVISED)
    trace("deliverables", at=at, declared=len(report),
          items=[["present" if not v else ("missing" if v[0] == "missing" else "problem"),
                  p, "; ".join(v) or "ok"] for p, v in report.items()])
    return report

  async def check_models(self, report: dict[str, list[str]], until: float) -> None:
    """Adds what a program finds wrong in the building models (IFC) among the
    deliverables to their problems. Solids that run into each other are a problem
    only where the task speaks of that. After `until` no model is opened, but
    what is known of one counts."""
    for path, problems in report.items():
      if not path.lower().endswith(bim.TYPES):
        continue
      if self.evidence is not None:
        self.evidence.reports.pop(path, None)
        self.evidence.stubs.pop(path, None)
      if forge.broken(problems) or problems and problems[0].startswith("unreadable"):
        continue
      try:
        found = await bim.look(await self.session.read_file(path), until - time.monotonic())
        if self.evidence is not None:
          self.evidence.reports[path] = found.overview(posixpath.basename(path))
          if said := found.stub():
            self.evidence.stubs[path] = said
      except Exception as exc:  # pylint: disable=broad-except
        forge.stop_if_cancelled(self.session, exc)
        continue
      problems += found.faults
      if found.overlaps and bim.NO_CLASH.search(self.session.instruction):
        problems.append("solids run into each other: " + "; ".join(found.overlaps))

  async def tell_model(self, path: str) -> None:
    """After a command that changed a building model: what a program finds in it
    comes with the command's result, each time that it says something new."""
    if not path.lower().endswith(bim.TYPES) or self.total_time and self.models_sec > MODELS_SHARE * self.total_time:
      return
    began, room = time.monotonic(), self.tool_room()
    try:
      state, data, faults = await forge.look(self.session, path, self.ledger.input_hashes)
      if data is None:
        return
      found = bim.Report() if state == "broken" else await bim.look(data, bim.SECONDS if room is None else room - 5)
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      trace("ifc", at="command", path=path, error=f"{type(exc).__name__}: {str(exc)[:200]}")
      return
    self.models_sec += time.monotonic() - began
    text = dataclasses.replace(found, faults=faults + found.faults).words(posixpath.basename(path))
    new = bool(text) and text != self.models_told.get(path)
    trace("ifc", at="command", path=path, dur_s=round(time.monotonic() - began, 2), about=found.about, faults=len(faults + found.faults),
          overlaps=len(found.overlaps), error=found.error, told=new)
    if new:
      self.models_told[path] = text
      self.harness_notes.append("[harness] " + text)

  async def gates(self) -> str:
    """Applies the phase gates as the run is used up; returns a note or ''.

    Reminders go out as their own user message (send_user_notes). No gate
    writes or runs anything in the container: repairs wait for the end.
    """
    note = list(self.harness_notes)
    self.harness_notes.clear()
    if self.session.time_left() is None or not self.total_time:
      return "\n".join(note)
    used = self.used()
    if self.spent >= 1:
      self.last_calls()
    if used >= SCOPE_BY and "scope" not in self.gates_passed:
      self.gates_passed.add("scope")
      set_phase(self.ledger, "gather")
      if not self.ledger.deliverables:
        note.append("[harness] Scope time is over and no deliverable is registered."
                    " Register every deliverable with ledger_update now.")
    if used >= DRAFT_BY and "draft" not in self.gates_passed:
      self.gates_passed.add("draft")
      set_phase(self.ledger, "compute")
      self.first_remind = used
      self.remind("first")
    elif ("draft" in self.gates_passed and "remind2" not in self.gates_passed
          and used >= max(REMIND2_AT, self.first_remind + (REMIND2_AT - DRAFT_BY))):
      self.gates_passed.add("remind2")
      self.remind("second")
    if used >= self.ask_at:
      self.gates_passed.add("rescue")
      self.ask_at = used + ASK_AGAIN
      report = await self.checked("half")
      missing = [p for p, v in report.items() if v and v[0] in ("missing", "empty")]
      if missing or not report:
        self.pending_user.append(
            f"[harness] {round(100 * used)}% of {self.faster()} is gone and these deliverables still do not exist: "
            + (", ".join(missing) or "none registered") + ". A file that does not exist scores nothing. Stop reading and"
            f" write each one with your next calls, with every part it has to have. {WRITE_OPEN} Then finish them with what is left.")
    if used >= REVIEW_AT and "review" not in self.gates_passed:
      self.gates_passed.add("review")
      set_phase(self.ledger, "check")
      if not self.review_rounds:  # a review round brings its own instructions
        note.append("[harness] CHECK phase: " + (f"bring the misses of {owncheck.SCRIPT} to zero first. Then run" if self.own.there else "run")
                    + " check_deliverables, recompute the key numbers from calc/ and compare them with each deliverable.")
    if used >= FIX_UNTIL and "issue" not in self.gates_passed:
      self.gates_passed.add("issue")
      set_phase(self.ledger, "issue")
      open_ = self.evidence.standing_points() if self.repairs() else []
      open_ += [f"{p} is still the draft that the harness made from your text" for p, d in self.ledger.deliverables.items() if forge.unrevised(d)]
      note.append("[harness] ISSUE phase: stop new work. " + (
          "These points are still open in the saved files. Settle them now with one or two commands, or say in the file what is open:\n"
          + "\n".join(f"- {p}" for p in open_) + "\nThen make" if open_ else "Make") + " sure every deliverable"
          " is complete and saved, update the ledger facts, then answer"
          " with your summary.")
      if open_:
        trace("issue", points=len(open_), text=clipped("\n".join(open_), 1200))
    await self.press(used)
    return "\n".join(note)

  def remind(self, which: str) -> None:
    """D2: a reminder naming each deliverable and the tool call that writes it,
    sent only while the model itself has written none."""
    if any(d.model_t is not None for d in self.ledger.deliverables.values()):
      return
    lines = []
    for path in self.ledger.deliverables:
      if path.lower().endswith(forge.TEXT_TYPES):
        how = f"write_file {path}"
      else:
        stem = re.sub(r"\W+", "_", posixpath.basename(path).split(".")[0]) or "deliverable"
        how = f"write_file calc/build_{stem}.py that writes {path}, then run it with bash"
      lines.append(f"- {path}: {how}")
    self.pending_user.append(
        f"[harness] {round(100 * self.used())}% of {self.faster()} is gone and you have not written any deliverable"
        " yet. Write a first draft of each one now, even if incomplete, then improve it:\n"
        + ("\n".join(lines) or "- register every deliverable with ledger_update, then write each one")
        + f"\n{WRITE_OPEN}")
    trace("nudge", which=which, paths=list(self.ledger.deliverables))

  async def press(self, used: float) -> None:
    """When the model goes on without a file after the first reminder: asks for the
    files with its next call, and in the end as the text of its answer."""
    if ("draft" not in self.gates_passed or "last" in self.gates_passed or not self.ledger.deliverables
        or any(d.model_t is not None or d.seen is not None for d in self.ledger.deliverables.values())):
      return
    self.passed += 1
    calls, share = self.passed - 1, used - self.first_remind  # the reminder itself goes out with this call's results
    text = calls >= NOT_WRITTEN * (1 + self.by_texts) or share >= 2 * PASSED_SHARE * (1 + self.by_texts)
    if not text and (self.write_now or calls < PASSED_OVER and share < PASSED_SHARE) or text and self.by_texts >= BY_TEXT_MAX:
      return
    guessed = [p for p, d in self.ledger.deliverables.items() if d.source in ("bare", "path")]
    if guessed and {posixpath.basename(p) for p in guessed} & await self.named(guessed):
      return  # a name without its folder: it is saved elsewhere, rightly
    self.write_now, self.by_text = True, text
    self.by_texts += text
    # it goes out alone: another reminder beside it would ask for something else
    self.pending_user = [(WRITE_BLOCKS if text else WRITE_NOW).format(
        gone=f"{round(100 * used)}% of {self.faster()}", paths=", ".join(self.ledger.deliverables), open=WRITE_OPEN)]
    trace("nudge", which="text" if text else "now", calls=calls)

  async def take_blocks(self, text: str) -> str:
    """Writes the files that an answer to WRITE_BLOCKS holds, never over a file that
    is there, and returns what to tell the model."""
    files, scripts = forge.parse_drafts(text, self.ledger)
    written, failed, calc = [], {}, self.path("calc")
    folders = sorted({posixpath.dirname(p) for p in files} | ({calc} if scripts else set()))
    await forge.run(self.session, "mkdir -p " + " ".join(map(shlex.quote, folders or [calc])), 10)
    there = {p for p in [*files, *scripts] if await forge.exists(self.session, p) is not False}
    for path in dict.fromkeys([*files, *scripts]):
      if path in there:
        failed[path] = "a file is there already: it was left as it is"
        continue
      made = ""
      if path in scripts:
        script = f"{calc}/first_{re.sub(r'[^A-Za-z0-9]+', '_', posixpath.basename(path))}.py"
        for name, args in (("write_file", {"path": script, "content": scripts[path]}), ("bash", {"command": f"python3 {shlex.quote(script)}"})):
          made = await self.run_tool(name, args)
          self.saw(name, args, made)
      elif (data := forge.draft_bytes(path, files[path])) is None:
        failed[path] = "this format needs a SCRIPT block"
        continue
      else:
        try:
          await self.session.write_file(path, data)
          await self.after_write(path)
        except taskbridge.TaskError as exc:
          made = str(exc)
      forge.stop_if_cancelled(self.session)
      state, data, _ = await forge.look(self.session, path, self.ledger.input_hashes)
      if state == "ok":
        written.append(path)
        if path in self.ledger.deliverables:
          self.ledger.deliverables[path].first = hashlib.sha256(data or b"").hexdigest()
      else:
        failed[path] = f"is {state}; {clip(made, 1500)}" if made else f"is {state}"
    trace("by_text", n=self.by_texts, chars=len(text), written=written, failed=failed)
    return ("[harness] " + ("" if files or scripts else "There was no FILE or SCRIPT block in your answer, so nothing was written. ")
            + ("Written from your answer: " + ", ".join(written) + ". This is a first version, and it is not finished: go on with the work now,"
               " work out what still says OPEN, and write the files again from your results. " if written else "")
            + "".join(f"Not written: {p}: {why}. " for p, why in failed.items())
            + ("" if written else "Write the files with your next call.")).strip()

  def send_user_notes(self) -> None:
    """Sends reminders as their own user message, or appends them to the tool
    result once the endpoint has refused a user message there."""
    if not self.pending_user:
      return
    text, self.pending_user = "\n\n".join(self.pending_user), []
    if self.user_msgs_ok and self.messages[-1].get("role") == "tool":
      self.messages.append({"role": "user", "content": text})
      self.reminder_at = len(self.messages) - 1
    else:
      self.messages[-1]["content"] += "\n" + text

  async def finish(self, why: str, answered: bool = False) -> str:
    """Ends the run: the rescue repairs deliverables, then the final message.

    Without registered deliverables the model writes the summary, unless it
    has answered already. After a kit cancel nothing runs: it propagates.
    """
    forge.stop_if_cancelled(self.session)
    if self.review_rounds:
      self.review_effect()
      if not answered and self.review_answer:
        # cut off during a fix round: the model's own last summary goes out
        self.session.final_message, answered = self.review_answer, True
      await self.put_back()
    if not self.ledger.deliverables:
      answer = self.session.final_message if answered else await self.model_finish(why)
      await self.look("end", self.end_room(), last=True)
      return answer
    budget = forge.pending_budget(self.ledger) + 10
    hard = self.hard_left()
    if hard is not None:
      budget = min(budget, hard - 8)
    started = time.monotonic()
    try:
      report, actions = await forge.rescue(
          self.session, self.ledger, max(3.0, budget), self.session.instruction,
          self.notes_text(), trace)
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      await self.session.log(f"rescue failed: {type(exc).__name__}: {exc}")
      return self.session.final_message
    trace("rescue", why=why, dur_s=round(time.monotonic() - started, 2),
          budget_s=round(budget, 1), actions=actions)
    model_text = self.session.final_message or ""
    fresh = await self.look("end", self.end_room(), last=True)
    if self.repairs() and self.evidence.fixed_format and model_text:
      return model_text  # the task fixes the answer's form: nothing is added to it
    # points of an older look may be of files that have changed since: they are not told
    points = self.evidence.open_points(end=True) if self.repairs() and fresh else []
    points = "\n\nPoints the harness still finds open in the saved files:\n- " + "\n- ".join(points) if points else ""
    if points and self.before is not None and self.contents() == self.before:
      points += "\n" + UNCHANGED_END
    if answered and model_text and not actions and not any(report.values()) and not any(map(forge.unrevised, self.ledger.deliverables.values())):
      self.session.final_message = model_text + points
      return self.session.final_message  # the model's own answer when all is in order
    note = ("Repairs made by the agent harness at the end: " + "; ".join(actions) + ".") if actions else ""
    text = forge.final_message(self.ledger, report, note)
    if model_text:
      text = (model_text if answered else model_text[:4000]) + "\n\n" + text
    self.session.final_message = text + points
    return self.session.final_message

  # --- evidence: the task, the files read and the files saved (evidence.py) ----

  def repairs(self) -> bool:
    """Whether the evidence checks may ask the model for a fix round."""
    return self.evidence is not None and EVIDENCE_MODE == "repair"

  def start_evidence(self) -> None:
    if EVIDENCE_MODE == "off":
      return
    try:
      self.evidence = evidence.Evidence(self.session.instruction, self.session.workdir or "/")
    except Exception as exc:  # pylint: disable=broad-except
      trace("evidence", at="start", error=f"{type(exc).__name__}: {clipped(str(exc), 200)}")

  async def list_files(self, first: bool = False) -> dict[str, str]:
    """The files in the work folder with size and time; never of the whole machine."""
    root = (self.session.workdir or "/").rstrip("/") or evidence.base_folder(self.session.instruction, "/")
    if self.evidence is None or root in ("", "/"):
      return {}
    result = await forge.run(
        self.session, f"find {shlex.quote(root)} -xdev \\( -name '.?*' -o -name node_modules -o -name __pycache__ \\) -prune"
        " -o -type f -printf '%p|%s|%T@\\n' 2>/dev/null | head -2000", 15)
    found = {}
    for line in ((result or {}).get("output") or "").splitlines():
      path, _, sig = line.partition("|")
      if path.startswith("/") and re.fullmatch(r"\d+\|[\d.]+", sig):
        found[path] = sig
    if first:
      self.at_start = set(found) - set(self.ledger.deliverables)
    self.evidence.sources.list({p: sig for p, sig in found.items() if p in self.at_start}, self.ledger.deliverables)
    return found

  def picture_files(self) -> str:
    """A line about the project's files that are pictures, or ""."""
    root = (self.session.workdir or "/").rstrip("/") + "/"
    found = sorted(p.removeprefix(root) for p in self.at_start if p.lower().endswith(pictures.TYPES))
    if not found or not self.sees:
      return ""
    return (f"\n\n[harness] {len(found)} of the project's files are pictures: " + ", ".join(found[:30])
            + (", ..." if len(found) > 30 else "") + ". Look at them with view_image.")

  def saw(self, name: str, args: Any, result: str) -> None:
    """Notes what a tool's output showed the model: the proof that a file was read."""
    if self.evidence is None or not isinstance(args, dict):  # arguments that could not be read are no dict
      return
    said = str(args.get("command") or args.get("path") or "")
    self.changed.update(name for name in guards.RECORDS if name in said)
    self.own.saw(said, result, name)
    if name == "write_file" and str(args.get("path")).lower().endswith(evidence.SCRIPTS):  # a script may read the files that it names
      name = "bash" if str(args["path"]).lower().endswith(evidence.SHELLS) else "script"
      args, result = {"command": args.get("content")}, ""
    if name in ("write_file", "edit_file", "ledger_update"):
      return
    try:
      what = (args.get("command") if name in ("bash", "script") else self.path(str(args.get("path"))) if name in ("read_file", "view_image")
              else json.dumps(args))
      self.evidence.sources.saw(str(what or ""), result, name)
      if name == "view_image" and not result.startswith("error") and what.lower().endswith((*pictures.TYPES, ".pdf")):
        self.evidence.sources.printed.add(what)  # the model saw it itself
    except Exception as exc:  # pylint: disable=broad-except
      trace("evidence", at="tool", error=f"{type(exc).__name__}: {clipped(str(exc), 200)}")

  def unread_files(self) -> int:
    """How many of the project's files no command has opened so far."""
    try:
      return self.evidence.sources.unopened() if self.evidence is not None else 0
    except Exception as exc:  # pylint: disable=broad-except
      trace("evidence", at="count", error=f"{type(exc).__name__}: {clipped(str(exc), 200)}")
      return 0

  def look_room(self, also: float = 0.0) -> float:
    """The time a comparison may take and still leave a fix round, and what is
    needed `also`, their time."""
    left = self.plan_left()
    return EVIDENCE_LOOK_SEC if left is None else min(EVIDENCE_LOOK_SEC, left - REVIEW_FIX_MIN_SEC - self.margin() - also)

  def end_room(self) -> float:
    """The time the last comparison may take before the final message goes out."""
    hard = self.hard_left()
    return 15.0 if hard is None else min(15.0, hard - 25)

  async def look(self, at: str, seconds: float, last: bool = False) -> bool:
    """Compares the saved files with the task and with what was read, within
    `seconds`. Reads a file again only when it changed. Returns whether the
    findings are of the files as they are now.

    It changes no file, and a failure here costs the check, never the run.
    """
    if self.evidence is None or seconds < 5:
      return False
    began = time.monotonic()
    room = lambda: seconds - (time.monotonic() - began)
    try:
      quick = at == "version"  # what was read of the project's files is compared later
      now = await self.list_files()
      if self.repairs() and not last:
        self.take_from_folders(now)
      await self.read_records(now)
      report = await self.checked("evidence", 0 if last else room() - 8)
      sigs = await forge.stat_paths(self.session, list(report)) or {}
      stale = [p for p in sigs if p not in self.texts or self.texts[p][0] != sigs[p]]
      if stale:
        texts, _ = await self.extracted(stale, max(3.0, min(15.0, room())), "200000,600000,400000", calculate=True)
        self.texts.update({p: (sigs[p], texts[p]) for p in stale})
      files = {p: self.texts[p][1] for p in sigs}
      refs = self.evidence.sources.refs
      new = [p for p, ref in refs.items() if (p not in self.texts or self.texts[p][0] != ref.sig) and not p.lower().endswith(NO_TEXT_TYPES)]
      if new and not last and not quick and room() > 8:
        said = self.session.instruction + "\n" + "\n".join(files.values())
        new.sort(key=lambda p: (posixpath.basename(p) not in said, int(refs[p].sig.split("|")[0])))
        texts, _ = await self.extracted(new[:EVIDENCE_SOURCES], room() - 4, SOURCE_LIMITS,
                                        TEXT_DIR if self.repairs() else "")
        self.texts.update({p: (refs[p].sig, t) for p, t in texts.items() if not t.startswith("[not extracted: the text")})
      if not quick:
        await self.aside(self.evidence.sources.read, {p: self.texts[p][1] for p in refs if p in self.texts}, wait=max(3.0, room()))
      guessed = {p for p, d in self.ledger.deliverables.items() if d.source in ("bare", "path")}
      final = "" if at in ("version", "whole") else self.session.final_message or ""  # what it says between two commands is no answer
      await self.aside(self.evidence.check, files, report, final, sigs, guessed, quick, wait=max(3.0, room()))
      told = self.evidence.summary()
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      trace("evidence", at=at, mode=EVIDENCE_MODE, dur_s=round(time.monotonic() - began, 2),
            error=f"{type(exc).__name__}: {clipped(str(exc), 300)}")
      return False
    trace("evidence", at=at, mode=EVIDENCE_MODE, dur_s=round(time.monotonic() - began, 2), **told)
    return True

  async def read_records(self, now: dict[str, str]) -> None:
    """The agent's own records of its inputs and conditions, where they changed. Its
    calc/ may be in the project's folder rather than in the working folder."""
    for name in guards.RECORDS:
      path = max((p for p in now if p.endswith("/" + name) and p not in self.at_start), key=lambda p: float(now[p].split("|")[1]), default="")
      if not path:
        self.records_at.pop(name, None)
        self.evidence.records.pop(name, None)
      elif self.records_at.get(name) != (path, now[path]) and int(now[path].split("|")[0]) < 1 << 20:
        self.evidence.records[name] = (await self.session.read_file(path)).decode("utf-8", "replace")
        self.records_at[name] = path, now[path]

  async def check_version(self) -> None:
    """After commands that made or changed a deliverable: what code finds in it now,
    as a note with their result. From REVIEW_AT on also what is still missing."""
    whole = self.used() >= REVIEW_AT and any(d.model_t is not None for d in self.ledger.deliverables.values())
    if not self.changed and not (whole and "whole" not in self.gates_passed) or not self.repairs():
      return
    room = self.tool_room()
    seconds = VERSION_SEC if room is None else min(VERSION_SEC, room - REVIEW_FIX_MIN_SEC)
    if seconds < 5 or self.total_time and self.versions_sec > VERSION_SHARE * self.total_time:
      return
    self.changed.clear()
    if whole:
      self.gates_passed.add("whole")
    began = time.monotonic()
    fresh = await self.look("whole" if whole else "version", seconds)
    self.versions_sec += time.monotonic() - began
    try:
      note = self.evidence.news(whole) if fresh else ""
    except Exception as exc:  # pylint: disable=broad-except
      trace("evidence", at="news", error=f"{type(exc).__name__}: {clipped(str(exc), 300)}")
      return
    if note:
      trace("news", points=note.count("\n- "), chars=len(note), text=clipped(note, 1500))
      self.harness_notes.append(note)

  async def own_check(self) -> None:
    """Runs the check that the agent wrote for its files (owncheck.py), once one of them
    or the script has changed. Its count goes back with the command's result."""
    if not self.repairs():
      return
    self.take_own()  # the agent may have run it itself, or changed a file since
    room, total = self.tool_room(), self.total_time or 0.0
    if not self.own.there:
      if (not self.own.asked and self.used() < REVIEW_AT and any(d.model_t is not None and p.lower().endswith(owncheck.TABLES) and not forge.unrevised(d)
                                                                 for p, d in self.ledger.deliverables.items())):
        self.own.asked = True
        self.harness_notes.append(owncheck.ASK)
      return
    seconds = min(OWN_SEC[2], max(OWN_SEC[0], OWN_SEC[1] * total))
    if room is not None:
      seconds = min(seconds, room - REVIEW_FIX_MIN_SEC)
    if not self.own.due or self.own.slow or seconds < 5 or total and self.own_sec > OWN_SHARE * total:
      return
    began, token, paths = time.monotonic(), secrets.token_hex(8), list(self.ledger.deliverables)
    command = owncheck.command(self.session.workdir or "/", int(seconds), forge.START_MARK)
    wrapped = forge.wrap(command, paths, token) if self.ledger.stat_ok else None
    result = await forge.run(self.session, wrapped or f"FORGE_RUN={token} {forge.WITH_BIN} bash -c {shlex.quote(command)}", seconds + 15)
    output, pre, post = forge.unwrap((result or {}).get("output") or "", token)
    self.own_sec += time.monotonic() - began
    run = owncheck.read(output, int(seconds))
    changed = [p for p in paths if pre is not None and post is not None and pre.get(p) != post.get(p)]
    if changed:
      await self.recorded(paths, pre, post, f"python3 {owncheck.SCRIPT}")
    note = self.own.take(run, ", ".join(map(posixpath.basename, changed[:4])))
    self.take_own()
    trace("own", dur_s=round(time.monotonic() - began, 2), there=run.there, misses=run.misses, total=run.total, failed=run.failed, text=clipped(run.text, 600),
          changed=changed)
    if note:
      self.harness_notes.append(note)

  def take_own(self) -> None:
    """What the agent's own check still finds joins the points that are open."""
    self.evidence.take_own(self.own.open())

  async def read_midway(self) -> None:
    """The second reader for a model that is still at work from READER_AT on: its
    points come while there is time to act on them. For half of that time it waits for
    a building model that shows nothing yet."""
    if (not SECOND_READER or self.read_at or "reader" in self.gates_passed or not self.repairs() or not READER_AT <= self.used() < READER_UNTIL
        or self.evidence.stubs and self.used() < (READER_AT + READER_UNTIL) / 2
        or self.fix_requests is not None or not any(d.model_t is not None and not forge.unrevised(d) for d in self.ledger.deliverables.values())):
      return
    self.gates_passed.add("reader")
    if await self.look("reader", self.look_room()) and await self.read_over("run"):
      self.pending_user.append(self.evidence.reading(self.what_is_left()))

  async def read_over(self, at: str) -> bool:
    """The second reader (reader.py), once a run: a fresh model call holds the saved
    files against the task and the project's documents. What of it stands the check
    by code joins the findings. Returns whether there is something to tell; a failure
    costs the points, never the run."""
    left = self.plan_left()
    cap = max(READER_SEC[0], min(READER_SEC[2], READER_SEC[1] * (self.total_time or math.inf)))
    files = {p: self.evidence.reports.get(p) or self.texts[p][1] for p in self.ledger.deliverables
             if p in self.texts and not evidence.no_text(self.texts[p][1])}  # a program's words on a building model say more than its lines
    if (not SECOND_READER or self.read_at or self.budget_stop or self.responses or not files
        or left is not None and left < cap + REVIEW_FIX_MIN_SEC + self.margin()):
      return False
    self.read_at, began, info = at, time.monotonic(), {}
    root = (self.session.workdir or "/").rstrip("/") + "/"
    try:
      refs = sorted(self.evidence.sources.documents(), key=lambda ref: (not ref.cited_in, ref.unread(), -ref.score, ref.path))
      docs = {ref.path.removeprefix(root): squeezed(self.texts[ref.path][1]) for ref in refs if ref.path in self.texts}
      docs.update({p.removeprefix(root): "" for p in self.evidence.sources.refs if p not in self.evidence.sources.readable})
      scarce = self.spent > 0.5
      prompt = await asyncio.to_thread(reader.prompt, self.session.instruction, self.session.final_message if at == "answer" else "",
                                       docs, files, reader.DOCS * 3 // 5 if scarce else reader.DOCS)
      info = {"chars": len(prompt), "documents": len(docs), "files": len(files)}
      # In two of the last four live runs the whole answer was thought, up to its limit:
      # then the same is asked once more, with little reasoning, in the time that is left.
      for level, more in ((READER_EFFORT, ""), ("low", "\n" + reader.AGAIN)):
        wait = cap - (time.monotonic() - began)
        if more and wait < cap / 4:
          break
        text = await self.review_call(reader.SYSTEM, prompt + more, wait, level, READER_TOKENS // 2 if scarce else READER_TOKENS)
        said = reader.read(text)
        if said is not None:
          break
        info["again"] = True
      cut = [path for path, share in reader.shares(files).items() if share < len(files[path])]
      info.update({"result": "its answer is not JSON", "answer": clipped(text, 300)} if said is None else self.evidence.take_reading(*said, cut))
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      info["result"] = f"failed: {type(exc).__name__}: {clipped(str(exc), 300)}"
    trace("reader", at=at, dur_s=round(time.monotonic() - began, 2), **info)
    return bool(self.evidence.second())

  def take_from_folders(self, now: dict[str, str]) -> None:
    """Files the agent saved in a folder the task wants files in are deliverables."""
    folders = [r.file.rstrip("/") + "/" for r in self.evidence.requirements if r.kind == "folder"]
    new = [p for p in now if p not in self.at_start and p not in self.ledger.deliverables and p.startswith(tuple(folders))]
    for path in new[:12] if folders else []:
      self.ledger.add_deliverable(path, source="folder")

  async def aside(self, work: Any, *args: Any, wait: float) -> Any:
    """Runs code that only computes in a thread; a kit cancel does not wait for it."""
    task = asyncio.ensure_future(asyncio.to_thread(work, *args))
    flag = getattr(self.session, "cancelled", None)
    waiter = asyncio.ensure_future(flag.wait()) if flag is not None else None
    try:
      await asyncio.wait([t for t in (task, waiter) if t is not None], timeout=wait, return_when=asyncio.FIRST_COMPLETED)
    finally:
      if waiter is not None:
        waiter.cancel()
      if not task.done():
        task.cancel()
        self.evidence.stop()  # a thread cannot be ended from outside: it ends itself at its next step
    forge.stop_if_cancelled(self.session)
    if task.cancelled() or not task.done():
      raise TimeoutError(f"the comparison took longer than {wait:.0f} s")
    return task.result()

  def reading_note(self) -> str:
    """The message for a model that hands in its work without having opened the
    project's files: their text, as much as fits, and where the rest is. "" when
    it opened enough, or has the text already and changed its files since."""
    time_left = f"About {self.what_is_left()} are left. "
    sigs = {p: self.texts[p][0] for p in self.ledger.deliverables if p in self.texts}
    if self.reads:
      if self.reads >= READ_ROUNDS or sigs != self.read_sigs:
        return ""
      self.reads += 1
      trace("reading", n=self.reads, unchanged=len(sigs))
      return READ_AGAIN.format(time=time_left)
    refs = self.evidence.first_reads()
    if not refs:
      return ""
    docs = self.evidence.sources.documents()
    opened = sum(not ref.unread() for ref in docs)
    parts, rest = self.printed(refs, READ_PACK)
    if not parts:
      return ""
    self.reads, self.read_sigs = 1, sigs
    trace("reading", n=1, opened=opened, of=len(docs), printed=len(parts), chars=sum(map(len, parts)), rest=len(rest))
    return (READ_NOTE.format(opened="without opening any" if not opened else f"after opening only {opened}", of=len(docs),
                             folder=self.text_folder(), time=time_left)
            + "\n" + "\n\n".join(parts) + ("\n\n=== not printed ===\n" + "\n".join(rest[:80]) if rest else ""))

  def text_folder(self) -> str:
    """Words on the folder with the documents' texts; "" when all are plain text, which has no copy there."""
    sources = self.evidence.sources
    return IN_FOLDER if any(p in sources.readable and not p.lower().endswith(PLAIN_TYPES) for p in sources.refs) else ""

  def printed(self, refs: list[evidence.SourceRef], room: int) -> tuple[list[str], list[str]]:
    """(the text of project files for a message, up to `room` characters in all;
    the names of those that did not fit or have none)."""
    docs = self.evidence.sources.documents()
    root = (self.session.workdir or "/").rstrip("/") + "/"
    room, parts, rest = min(room, 2 * self.compact_at()), [], []
    for ref in refs:
      text, name = squeezed(self.texts.get(ref.path, ("", ""))[1]), ref.path.removeprefix(root)
      part = text[:min(room, READ_FILE if ref in docs else READ_FORM)]
      if len(part) < min(len(text), 500) or not text:  # no room for a part that says something
        rest.append(name)
        continue
      room -= len(part)
      whole = ref.path if name.lower().endswith(PLAIN_TYPES) else f"{TEXT_DIR}/{name}.txt"
      parts.append(f"=== {name}" + (f" (the first {len(part)} of {len(text)} characters; all of it: cat {shlex.quote(whole)})"
                                    if len(part) < len(text) else "") + f" ===\n{part}")
      self.evidence.sources.printed.add(ref.path)
    return parts, rest

  async def opening(self) -> str:
    """The message with the text of the project's documents that follows the task,
    those that have most of the task's words first. "" when there is none."""
    if self.evidence is None or not OPENING_PACK:
      return ""
    began, refs = time.monotonic(), self.evidence.sources.refs
    paths = sorted((p for p in refs if not p.lower().endswith(NO_TEXT_TYPES)), key=lambda p: int(refs[p].sig.split("|")[0]))
    if not paths:
      return ""
    try:
      texts, _ = await self.extracted(paths[:EVIDENCE_SOURCES], OPENING_SEC, SOURCE_LIMITS, TEXT_DIR)
      self.texts.update({p: (refs[p].sig, t) for p, t in texts.items() if not t.startswith("[not extracted: the text")})
      await self.aside(self.evidence.sources.read, texts, wait=15)
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      trace("opening", error=f"{type(exc).__name__}: {clipped(str(exc), 300)}")
      return ""
    found = [ref for ref in refs.values() if ref.path in self.evidence.sources.readable and ref.how != evidence.TASK_TEXT]
    parts, rest = self.printed(sorted(found, key=lambda ref: (-ref.score, ref.path)), OPENING_PACK)
    if not parts:
      return ""
    blank = [p for p in paths if p not in self.evidence.sources.readable and p.lower().endswith((".pdf", ".docx", ".pptx"))]
    root = (self.session.workdir or "/").rstrip("/") + "/"
    trace("opening", dur_s=round(time.monotonic() - began, 2), files=len(paths), printed=len(parts), chars=sum(map(len, parts)),
          rest=len(rest), no_text=len(blank))
    return (OPENING_NOTE.format(folder=self.text_folder()) + "\n\n" + "\n\n".join(parts)
            + ("\n\n=== not printed, there is no room ===\n" + "\n".join(rest[:80]) if rest else "")
            + ("\n\n=== no text in them" + (": look at them with view_image" if self.sees else "") + " ===\n"
               + "\n".join(p.removeprefix(root) for p in blank[:80]) if blank else ""))

  async def evidence_round(self) -> bool:
    """The fix round of EVIDENCE_MODE=repair, in place of the reviewer and the
    self-check, when the model has answered. Returns True when its message went out
    and the loop goes on.

    After it only the changed files and the new summary are compared again. What is
    still open is reported; it goes back only while the agent's own check counts
    fewer misses each time, up to FIX_ROUNDS in all.
    """
    self.ledger.review = ""
    if self.review_rounds:
      self.review_effect()
      return await self.look("after the fix", self.look_room() + REVIEW_FIX_MIN_SEC / 2) and (self.sent_back() or self.unchanged() or await self.fewer())
    fresh = await self.look("answer", self.look_room())
    left, need = self.plan_left(), REVIEW_FIX_MIN_SEC + self.margin()
    why = ("no model call is left" if self.budget_stop else f"too little of {self.faster()} is left" if left is not None and left < need
           else "the comparison did not finish" if not fresh else "")
    note = ""
    if not why and (left is None or left >= 2 * need):
      try:
        note = self.reading_note()
      except Exception as exc:  # pylint: disable=broad-except
        trace("reading", error=f"{type(exc).__name__}: {clipped(str(exc), 300)}")  # costs the note, never the run
    if note:
      self.messages.append({"role": "user", "content": note})
      set_phase(self.ledger, "gather")
      return True
    if not why and self.sent_back():
      return True
    if not why and (note := self.own.lower(self.used(), self.what_is_left())):
      trace("lower", round=len(self.own.rounds), total=self.own.rounds[-1])
      self.messages.append({"role": "user", "content": note})
      set_phase(self.ledger, "compute")
      return True
    if not why:
      await self.read_over("answer")
      left = self.plan_left()
      why = ("no model call is left" if self.budget_stop else f"too little of {self.faster()} is left after the second reader"
             if left is not None and left < need else "")
    # files that it left as they were when told that they hold next to nothing: it has said why
    told = evidence.HOLLOW if self.hollows and self.contents() == self.hollow_files else ()
    message = "" if why else self.evidence.message(self.what_is_left(), without=told)
    trace("review", round=1, mode="evidence", items=len(self.evidence.sent) if message else 0,
          result=f"skipped: {why or 'nothing to fix'}" if not message else "sent")
    if not message:
      return False
    self.review_rounds, self.review_next, self.fix_requests = 1, False, 0
    self.review_answer = self.session.final_message or None
    self.review_sigs = {p: d.sig for p, d in self.ledger.deliverables.items()}
    self.gates_passed.add("review")
    set_phase(self.ledger, "check")
    await self.keep_prefix()
    self.ledger.review = message.rsplit("\n", 1)[0][:2500]
    self.before, (self.missed, _), self.missed_by = self.contents(), self.own.open() or (None, ""), self.own.version
    self.messages.append({"role": "user", "content": message})
    return True

  async def fewer(self) -> bool:
    """After a fix round that left fewer misses in the agent's own check than it began
    with: whether the loop goes on with the rest of them."""
    left, (now, shown) = self.plan_left(), self.own.open() or (None, "")
    if (self.review_rounds >= FIX_ROUNDS or not now or not self.missed or now >= self.missed or self.budget_stop
        or left is not None and left < REVIEW_FIX_MIN_SEC + self.margin()):
      return False
    misses = lambda n: f"{n} miss{'es' * (n != 1)}"
    other = "" if self.missed_by == self.own.version else ", but it is another script by now"
    note = FEWER_NOTE.format(script=owncheck.SCRIPT, before=misses(self.missed), now=misses(now), other=other, shown=shown, left=self.what_is_left())
    self.review_rounds, self.missed, self.missed_by, self.fix_requests = self.review_rounds + 1, now, self.own.version, 0
    trace("review", round=self.review_rounds, mode="evidence", items=now, result="sent: fewer misses")
    self.review_sigs, self.before = {p: d.sig for p, d in self.ledger.deliverables.items()}, self.contents()
    await self.keep_prefix()
    self.messages.append({"role": "user", "content": note})
    return True

  def sent_back(self) -> bool:
    """Whether the model goes on because its files hold next to nothing."""
    left = self.plan_left()
    if self.budget_stop or left is not None and left < REVIEW_FIX_MIN_SEC + self.margin() or not (note := self.hollow()):
      return False
    self.messages.append({"role": "user", "content": note})
    self.fix_requests = 0 if self.review_rounds else None
    set_phase(self.ledger, "compute")
    return True

  def contents(self) -> dict[str, str]:
    """What each deliverable says: its text, or its size and time where not all of the text could be read."""
    out = {}
    for path in self.ledger.deliverables:
      sig, text = self.texts.get(path, ("", ""))
      out[path] = text if text and not evidence.partly_read(text) else sig
    return out

  def unchanged(self) -> bool:
    """Within the fix round, once: whether the model says that it is done though no
    file says anything new. Then it is told so, and the loop goes on."""
    left, points = self.plan_left(), self.evidence.open_points(second=True)
    if (self.told_unchanged or not points or self.contents() != self.before or self.budget_stop
        or left is not None and left < REVIEW_FIX_MIN_SEC + self.margin()):
      return False
    self.told_unchanged, self.fix_requests = True, 0
    trace("review", round=1, mode="evidence", items=len(points), result="sent back: no file has changed")
    self.messages.append({"role": "user", "content": UNCHANGED_NOTE.format(
        points="\n".join(f"- {p}" for p in points), time=f"About {self.what_is_left()} are left. ")})
    return True

  # --- the review after an early answer (designs/reviewer_plan_v3.md) ----------

  async def keep_prefix(self) -> None:
    """Before a fix round: copies each deliverable that opens now (outside the
    work folder), so that put_back can restore one the round breaks."""
    try:
      await self.checked("review_keep")
      keep = {p: f"{forge.FORGE_DIR}/prefix/{secrets.token_hex(4)}_{posixpath.basename(p)}"
              for p, d in self.ledger.deliverables.items() if d.state == "ok"}
      if not keep:
        return
      q = shlex.quote
      cmd = f"mkdir -p {q(forge.FORGE_DIR + '/prefix')}; " + "; ".join(
          f"[ \"$(stat -c %s -- {q(p)} 2>/dev/null || echo 0)\" -le 52428800 ] && cp -p -- {q(p)} {q(b)}"
          f" && echo {q('FORGE_KEPT ' + b)}" for p, b in keep.items())
      output = ((await forge.run(self.session, cmd, 30)) or {}).get("output") or ""
      # a copy that did not finish is never used
      self.prefix.update({p: b for p, b in keep.items() if f"FORGE_KEPT {b}" in output})
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      await self.session.log(f"review copy failed: {type(exc).__name__}: {exc}")

  async def put_back(self) -> None:
    """At the end of a run with a fix round: a deliverable that opened before
    the round and is broken or missing now gets that copy back. A file that
    opens is never replaced."""
    hard = self.hard_left()
    if not self.prefix or (hard is not None and hard < PUT_BACK_SEC + 15):
      return
    try:
      await self.checked("review_end")
      back = {p: b for p, b in self.prefix.items()
              if p in self.ledger.deliverables and self.ledger.deliverables[p].state in ("missing", "broken")}
      if not back:
        return
      q = shlex.quote
      cmd = " ; ".join(f"mkdir -p {q(posixpath.dirname(p))} && cp -p -- {q(b)} {q(p)} && echo {q('FORGE_BACK ' + p)}"
                       for p, b in back.items())
      room = 20.0 if hard is None else min(20.0, hard - 20)
      output = ((await forge.run(self.session, cmd, room)) or {}).get("output") or ""
      trace("review_put_back", paths=[p for p in back if f"FORGE_BACK {p}" in output], tried=list(back))
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      await self.session.log(f"review put-back failed: {type(exc).__name__}: {exc}")

  def review_effect(self) -> list[str]:
    """Traces which deliverables changed since the review began; returns them."""
    changed = [p for p, d in self.ledger.deliverables.items()
               if d.sig is None or d.sig != self.review_sigs.get(p)]
    trace("review_effect", round=self.review_rounds, changed=changed,
          states={p: d.state for p, d in self.ledger.deliverables.items()})
    return changed

  async def review(self) -> bool:
    """When the model answers with time left, checks its work before the end.

    A reviewer in a fresh model call sees the task, the text of the
    deliverables and the summary, never the work history, and lists gaps with
    quotes. The quotes that are really there, the major findings first, go back
    to the model for a fix round. Without a usable review the model gets a fixed
    self-check once. Returns True when a message went out and the loop goes on.
    """
    if self.repairs():
      return await self.evidence_round()
    if not self.review_rounds:
      await self.look("answer", self.look_room(REVIEW_CAP_MAX))
    self.ledger.review = ""  # an answer ends the fix round
    mode = REVIEW_MODE if REVIEW_MODE in ("full", "quick", "self") else "off"
    if mode == "off" or self.responses or not self.total_time or self.budget_stop:
      return False
    n = self.review_rounds + 1
    if n > REVIEW_ROUNDS:
      return False
    if self.review_rounds:
      changed = self.review_effect()
      if not self.review_next or not changed:
        trace("review", round=n, mode=mode, result="skipped: " + (
            "the last round had no major finding" if not self.review_next else "no deliverable changed"))
        return False
    left = self.plan_left()
    cap = 0.0 if mode == "self" else min(REVIEW_CAP_MAX, max(REVIEW_CAP_MIN, 0.08 * self.total_time))
    need = cap + REVIEW_FIX_MIN_SEC + self.margin()
    if left is None or left < need:
      trace("review", round=n, mode=mode, result="skipped: too little time",
            left_s=None if left is None else round(left), need_s=round(need))
      return False
    self.review_rounds, self.review_next = n, False
    self.review_answer = self.session.final_message or None
    self.review_sigs = {p: d.sig for p, d in self.ledger.deliverables.items()}
    self.gates_passed.add("review")
    set_phase(self.ledger, "check")
    started = time.monotonic()
    message, info = None, {"level": "self" if mode == "self" else "quick"}
    if mode != "self":
      try:
        message, more = await self.quick_review(started + cap)
        info.update(more)
      except Exception as exc:  # pylint: disable=broad-except
        forge.stop_if_cancelled(self.session, exc)
        info["result"] = f"failed: {type(exc).__name__}: {clipped(str(exc), 200)}"
    if message is None and (info.get("result") == "clean" or self.budget_stop):
      # nothing to fix, or no model call left to fix it with: the answer stands
      trace("review", round=n, mode=mode, dur_s=round(time.monotonic() - started, 2), **info)
      return False
    from_reviewer = message is not None
    if message is None:
      # self mode, or the reviewer failed: the fixed self-check, once a run
      left = self.plan_left()
      if self.self_checked or left is None or left < REVIEW_FIX_MIN_SEC + self.margin():
        info["result"] = (info.get("result") or "self") + "; no self-check (sent already, or too late)"
        trace("review", round=n, mode=mode, dur_s=round(time.monotonic() - started, 2), **info)
        return False
      self.self_checked = True
      message = SELF_CHECK.format(left=self.what_is_left())
      info["result"] = (info["result"] + "; self-check sent") if info.get("result") else "self-check sent"
    else:
      self.review_next = True
    await self.keep_prefix()
    # the findings, without the rules; the self-check stays out of the ledger
    self.ledger.review = message.rsplit("\n", 1)[0][:2500] if from_reviewer else ""
    self.messages.append({"role": "user", "content": message})
    self.fix_requests = 0
    trace("review", round=n, mode=mode, dur_s=round(time.monotonic() - started, 2), **info)
    return True

  async def quick_review(self, until: float) -> tuple[str | None, dict[str, Any]]:
    """The quick level: one model call without tools, by the monotonic time
    `until`. Returns the message for the model (None when there is nothing
    major to fix, or the review failed) and what to trace."""
    if not self.ledger.deliverables:
      # the reviewer would see no file and call every item missing
      return None, {"result": "no reviewer: no deliverable is registered"}
    began = time.monotonic()
    texts, names = await self.review_texts(max(5.0, min(40.0, until - began - 20)))
    info: dict[str, Any] = {"extract_s": round(time.monotonic() - began, 2),
                            "chars": sum(len(t) for t in texts.values())}
    report = await self.checked("review")
    checker = [f"{p}: {'; '.join(v)}" for p, v in report.items()
               if v and not v[0].startswith("unreadable")
               # a guessed bare name may be saved elsewhere, rightly
               and not (v[0] == "missing" and getattr(self.ledger.deliverables.get(p), "source", "") == "bare")
               ][:8]
    budget = until - time.monotonic()
    if budget < REVIEW_CALL_MIN_SEC:
      info["result"] = "failed: no time left for the reviewer call"
      return None, info
    try:
      text = await self.review_call(REVIEW_SYSTEM, self.review_prompt(texts, names), budget)
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      # keep extract_s and chars in the trace; review() then sends the self-check
      info["result"] = f"failed: {type(exc).__name__}: {clipped(str(exc), 200)}"
      return None, info
    findings = parse_findings(text)
    if findings is None:
      info.update(result="failed: the reviewer's answer is not JSON", answer=clipped(text, 300))
      return None, info
    corpus = "\n".join(texts.values()) + "\n" + (self.session.final_message or "")
    majors, minors, dropped = filter_findings(findings, self.session.instruction, corpus)
    info.update(findings=len(findings), kept_major=len(majors), kept_minor=len(minors),
                dropped=len(dropped), checker=len(checker),
                items=[clipped(f"{f.get('check')} {f.get('severity')}: {f.get('problem')}", 200)
                       for f in majors + minors][:12],
                dropped_items=[clipped(f"{f.get('check')}: {f.get('problem')}", 120) for f in dropped][:6])
    if not majors and not checker:
      info["result"] = "clean"
      return None, info
    info["result"] = "sent"
    return self.review_message(majors, minors, checker), info

  async def review_texts(self, timeout: float) -> tuple[dict[str, str], list[str]]:
    """The text of each deliverable and the project's file names."""
    files, names = await self.extracted(list(self.ledger.deliverables), timeout)
    for p in self.ledger.deliverables:
      files.setdefault(p, "[not extracted: the text extraction ran out of time]")
    return files, names

  async def extracted(self, paths: list[str], timeout: float, limits: str = "", copies: str = "",
                      calculate: bool = False) -> tuple[dict[str, str], list[str]]:
    """The text of `paths` as far as `timeout` allows, and the project's file names,
    from a standard-library script in the container (it writes only under /tmp).
    `limits`: characters of one file, of all files, and where reading one stops.
    `copies`: a folder that gets the text of each document as a file.
    `calculate`: workbooks' formulas are calculated, and their errors told."""
    q, tag = shlex.quote, secrets.token_hex(4)
    script, out = f"{forge.FORGE_DIR}/extract_{tag}.py", f"{forge.FORGE_DIR}/extract_{tag}.json"
    cmd = (f"mkdir -p {q(forge.FORGE_DIR)} && cat > {q(script)} <<'FORGE_EXTRACT_{tag}'\n{EXTRACT_PY}\n"
           f"FORGE_EXTRACT_{tag}\n" + (f"FORGE_EXTRACT={limits} " if limits else "") + (f"FORGE_COPIES={q(copies)} " if copies else "")
           + (f"FORGE_RECALC={forge.BIN}/recalc " if calculate and self.commands else "") + f"timeout -k 2 {max(1, int(timeout))} python3 {q(script)} {q(out)}"
           f" {q(self.session.workdir)} " + " ".join(q(p) for p in paths))
    result = await forge.run(self.session, cmd, timeout + 5)
    try:
      data = json.loads((await self.session.read_file(out)).decode("utf-8", "replace"))
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      raise RuntimeError("text extraction failed: "
                         + clipped((result or {}).get("output") or "", 300)) from exc
    return dict(data.get("files") or {}), list(data.get("list") or [])

  def review_prompt(self, texts: dict[str, str], names: list[str]) -> str:
    parts = ["Task:", self.session.instruction[:20000], "",
             "The engineer's summary:", (self.session.final_message or "(none)")[:6000], "",
             "Project files (names only):", "\n".join(names[:200]) or "(none)", "",
             "Deliverables (text extracted by a script: tables are flattened; '[truncated ...]', '[further"
             " ... not read ...]' and '[not extracted ...]' mark text that is not shown, so never report that"
             " text as missing):"]
    if not texts:
      parts.append("(no deliverable file is registered: review the summary against the task)")
    for path, text in texts.items():
      parts += ["", f"### {path}", text]
    return "\n".join(parts)

  async def review_call(self, system: str, prompt: str, budget: float, level: str = REVIEW_QUICK_EFFORT, limit: int = REVIEW_TOKENS) -> str:
    """One model call without tools; stops at the budget or a kit cancel."""
    self.may_call()
    began = time.monotonic()
    effort = self.asking(level)
    call = asyncio.ensure_future(client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        **effort,
        **{self.token_limit: limit},
    ))
    flag = getattr(self.session, "cancelled", None)
    waiter = asyncio.ensure_future(flag.wait()) if flag is not None else None
    try:
      await asyncio.wait([t for t in (call, waiter) if t is not None], timeout=max(0.0, budget),
                         return_when=asyncio.FIRST_COMPLETED)
    finally:
      if waiter is not None:
        waiter.cancel()
    if not call.done():
      call.cancel()
      try:
        await asyncio.wait_for(call, 0.2)
      except (asyncio.CancelledError, Exception):  # pylint: disable=broad-except
        pass
      forge.stop_if_cancelled(self.session)
      raise TimeoutError(f"the reviewer did not answer within {budget:.0f} s")
    try:
      response = call.result()
    except openai.APIStatusError as exc:
      self.no_money(exc, aside=True)
      raise
    took = await self.report(getattr(response, "usage", None))
    choice = response.choices[0] if response.choices else None
    text = (getattr(choice.message, "content", None) or "") if choice else ""
    text = text_tools.plain(text) or text  # also what it wraps as a call
    trace("call", reviewer=True, dur_s=round(time.monotonic() - began, 2), **took,
          finish=getattr(choice, "finish_reason", None), content=clipped(text, 600))
    return text

  def review_message(self, majors: list[dict[str, Any]], minors: list[dict[str, Any]],
                     checker: list[str]) -> str:
    lines = ["[harness] An independent reviewer read the task and your deliverables (it saw neither the"
             " project documents nor your work). Fix these gaps, most important first:"]
    k = 0
    for item in checker:
      k += 1
      lines.append(f"{k}. [file check] {item}")
    for f in majors:
      k += 1
      where = ", ".join(str(x) for x in (f.get("file"), f.get("where")) if x)
      line = f"{k}. [{f['check']}] " + (f"{where}: " if where else "") + str(f.get("problem", "")).strip()
      if f.get("task_quote"):
        line += f' The task says: "{str(f["task_quote"])[:300]}".'
      if f.get("file_quote"):
        line += f' Your file says: "{str(f["file_quote"])[:300]}".'
      if f.get("fix"):
        line += " Suggested fix: " + str(f["fix"])[:400]
      lines.append(line)
    if minors:
      lines.append("Minor, only if time allows: "
                   + " | ".join(str(f.get("problem", ""))[:200] for f in minors))
    lines.append(REVIEW_RULES.format(left=self.what_is_left()))
    return "\n".join(lines)

  def elapsed(self) -> float:
    return time.monotonic() - self.t0

  @property
  def spent(self) -> float:
    """The share of the budget for model calls that is gone: of the tokens or the money."""
    return max(self.money, min(1.0, self.tokens / TOKENS_CAP))

  def used(self) -> float:
    """The share of the run that is gone: of its time, or of the budget for its
    model calls when that goes faster."""
    left = self.session.time_left()
    return max(self.spent, 1 - left / self.total_time if left is not None and self.total_time else 0.0)

  def faster(self) -> str:
    """What goes faster, for a message."""
    return "the budget for model calls" if self.used() == self.spent > 0 else "the time"

  def plan_left(self) -> float | None:
    """Seconds left to plan more work with: those on the clock, or fewer when the
    budget for model calls goes faster. None when the run has no limit."""
    left = self.session.time_left()
    return left if left is None or not self.total_time else min(left, (1 - self.spent) * self.total_time)

  def what_is_left(self) -> str:
    """What is left of the time and of the budget for model calls, for a message."""
    left = self.session.time_left()
    said = ["many minutes" if left is None else f"{max(1, int(left // 60))} minutes"]
    if self.spent >= 0.01:
      said.append(f"{max(1, round(100 * (1 - self.spent)))}% of the budget for model calls")
    steps = self.steps_left()
    return " and ".join(said) + (f" (about {steps} more steps at your pace)" if steps else "")

  def steps_left(self) -> int:
    """How many more steps like the last ones the time and the budget are enough
    for, to one digit; 0 when that cannot be told yet. A model has no feeling for
    how much work a time is."""
    left = self.session.time_left()
    if left is None or len(self.pace) < PACE / 2:
      return 0
    (began, had), (now, has), n = self.pace[0], self.pace[-1], len(self.pace) - 1
    many = min(max(left, 0.0) / max((now - began) / n, 0.5), (1 - has) / ((has - had) / n) if has > had else math.inf)
    return int(float(f"{many:.0e}"))

  def hear(self, answer: Any) -> bool:
    """Notes how much of the money for model calls is gone, where the endpoint
    says so with an answer or an error. Returns whether it does; most do not."""
    headers = getattr(getattr(answer, "response", None), "headers", None)
    try:
      self.money = min(1.0, float(headers[SPENT_HEADER]))
    except (KeyError, TypeError, ValueError):
      return False
    return True

  def margin(self) -> float:
    """Seconds kept for the finish: 20 s plus the rescue stages with work now."""
    if not self.ledger.deliverables:
      return 45.0  # the model writes the summary
    return 20.0 + forge.pending_budget(self.ledger) + (PUT_BACK_SEC if self.prefix else 0.0)

  def hard_left(self) -> float | None:
    """Seconds to the kit's own deadline (not our cap), or None."""
    hard = getattr(self.session, "hard_deadline", None)
    return None if hard is None else hard - time.monotonic()

  def lines(self) -> tuple[float | None, float | None]:
    """Seconds from now to L, after which no model call starts, and to G, until
    which a call still streaming at L may finish: G = min(L + GRACE_SEC, hard -
    margin - 20 s), and no grace when that is not after L."""
    left = self.session.time_left()
    if left is None:
      return None, None
    margin = self.margin()
    to_cut = left - margin
    to_grace = to_cut + GRACE_SEC
    hard = self.hard_left()
    if hard is not None:
      to_grace = min(to_grace, hard - margin - 20)
    return to_cut, max(to_cut, to_grace)

  def tool_room(self) -> float | None:
    """Seconds a command may run: to L, or after a late reply to tools_until."""
    if self.tools_until is not None:
      return self.tools_until - time.monotonic()
    return self.lines()[0]

  def late_tools(self, over: float, reply: Reply) -> None:
    """A reply that ended in the grace time: its tools may run LATE_TOOLS_SEC,
    and end while the kit's own deadline still leaves the rescue its time."""
    room = float(LATE_TOOLS_SEC)
    hard = self.hard_left()
    if hard is not None:
      room = min(room, hard - self.margin() - 5)
    self.tools_until = time.monotonic() + max(0.0, room)
    trace("cutoff", kind="finished_in_grace", grace_used_s=round(over, 2),
          tools=[c.get("name") for c in reply.calls.values()], tools_room_s=round(max(0.0, room), 1))

  async def salvage(self, reply: Reply | None, head: str) -> None:
    """A reply cut at the end of the grace time: its visible text is kept as
    notes, and a write call that had arrived whole still runs."""
    if reply is None:
      return
    text = visible(head + reply.text)
    self.ledger.note_text(text)
    ran = []
    for call in reply.calls.values():
      args = parse_arguments(call)
      if isinstance(args, dict) and call.get("name") in ("write_file", "edit_file"):
        try:
          await asyncio.wait_for(self.run_tool(call["name"], args), 10)
          ran.append(call["name"])
        except asyncio.TimeoutError:
          pass
    trace("cutoff", kind="cut", text_chars=len(text), calls=len(reply.calls), ran=ran)

  def notes_text(self) -> str:
    """The model's longer texts, its last answer and the ledger facts."""
    parts = list(self.ledger.notes)
    final = (self.session.final_message or "").strip()
    if final and not any(final in n for n in parts):
      parts.append(final)
    if self.ledger.facts:
      parts.append("Key results and assumptions:\n" + "\n".join(f"- {f}" for f in self.ledger.facts))
    return "\n\n".join(parts).strip()

  async def start_recorder(self) -> None:
    """Marks the start, checks stat, and notes which deliverables exist already."""
    self.ledger.t0 = self.t0
    await forge.mark_start(self.session, self.ledger)
    paths = list(self.ledger.deliverables)
    stats = await forge.stat_paths(self.session, paths) if self.ledger.stat_ok and paths else None
    for path in paths:
      d = self.ledger.deliverables[path]
      if d.source in ("bare", "path") and (stats is None or stats.get(path)):
        # a file there at the start is an input, never a deliverable
        del self.ledger.deliverables[path]
        trace("bare_dropped", path=path, exists=stats is not None)
        continue
      if stats is not None:
        d.sig = stats.get(path, "")
        if not d.sig:
          d.state = "missing"
          continue
      await forge.remember(self.session, self.ledger, path, "start", 0.0)
    bare = [p for p, d in self.ledger.deliverables.items() if d.source == "bare"]
    if bare:
      # the same name anywhere in the work folder at the start: an input
      seen = await self.named(bare)
      for path in bare:
        if posixpath.basename(path) in seen:
          del self.ledger.deliverables[path]
          trace("bare_dropped", path=path, exists=True, elsewhere=True)
    trace("recorder", stat_ok=self.ledger.stat_ok,
          deliverables={p: d.state for p, d in self.ledger.deliverables.items()})

  async def install_commands(self) -> None:
    """Puts the commands of container/ where the agent's commands find them. Without them the run goes on as it is."""
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "container")
    modules: list[str] = []
    try:
      names = sorted(name[:-3] for name in os.listdir(folder) if name.endswith(".py"))
      for name in names:
        with open(os.path.join(folder, name + ".py"), encoding="utf-8") as f:
          await self.session.write_file(f"{forge.BIN}/{name}", f.read())
      await self.session.write_file(f"{forge.SITE}/sitecustomize.py", forge.SITE_CODE)
      ask = f"import importlib.util as u; print('__FORGE_MODULES', *[m for m in {' '.join(MODULES)!r}.split() if u.find_spec(m)])"
      result = await forge.run(self.session, f"cd {forge.BIN} && chmod 755 {' '.join(names)} && "
                               + " && ".join(f"./{name} --help >/dev/null" for name in names) + " && echo __FORGE_TOOLS; "
                               + f"python3 -c {shlex.quote(ask)}", 20)
      output = (result or {}).get("output") or ""
      self.commands = names if "__FORGE_TOOLS" in output else []
      found = re.search(r"(?m)^__FORGE_MODULES(.*)$", output)
      modules = found[1].split() if found else []
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      await self.session.log(f"the container's commands could not be installed: {type(exc).__name__}: {str(exc)[:200]}")
    trace("commands", installed=self.commands, modules=modules)
    more = CONTAINER_TOOLS if self.commands else ""
    if modules:
      none = [m for m in MODULES if m not in modules]
      more += f"\n- Of the usual modules, Python has {', '.join(modules)} here" + (f", and it has no {', '.join(none)}." if none else ".")
    if more:
      self.messages[0]["content"] = self.messages[0]["content"].replace(MADE_WITH_CODE, MADE_WITH_CODE + more, 1)
    if self.commands:
      if self.evidence is not None:
        self.evidence.recalc = "recalc"

  async def named(self, paths: list[str]) -> set[str]:
    """Which of these file names there are anywhere in the work folder."""
    q = shlex.quote
    names = " -o ".join("-name " + q(re.sub(r"([*?\[\\])", r"\\\1", posixpath.basename(p))) for p in paths)
    result = await forge.run(self.session, f"find {q(self.session.workdir)} -maxdepth 4 \\( {names} \\)"
                             " -print 2>/dev/null | head -100", 15)
    return {posixpath.basename(x.strip()) for x in ((result or {}).get("output") or "").splitlines()}

  def seen_trace(self, path: str, by: str, record: dict[str, Any]) -> None:
    share = round(self.elapsed() / self.total_time, 3) if self.total_time else None
    trace("deliverable_seen", path=path, by=by, share=share, quality=record.get("quality"),
          bytes=record.get("bytes"))

  async def recorded(self, paths: list[str], pre: dict[str, str] | None,
                     post: dict[str, str], command: str) -> None:
    """Notes which deliverables a command made or changed; keeps those that open."""
    by_cmd, background = self.ledger.observe(paths, pre, post, command)
    now = self.elapsed()
    for path in dict.fromkeys(by_cmd + background):
      d = self.ledger.deliverables[path]
      record: dict[str, Any] = {"state": "missing"}
      if post.get(path):
        if d.model_t is None:
          d.model_t = now
        record = await forge.remember(self.session, self.ledger, path, "model", now)
      trace("autobuild" if path in by_cmd else "background_change", path=path,
            cmds=len(d.cmds), good_upto=d.good_upto, state=d.state, kept=d.good is not None,
            command=clipped(command, 300) if path in by_cmd else None)
      if record.get("first"):
        self.seen_trace(path, "model", record)
      if post.get(path):
        self.changed.add(path)
      self.own.changed()
      await self.tell_model(path)

  async def after_write(self, path: str) -> None:
    """After write_file or edit_file on a deliverable: its content is kept,
    and no command is needed to make it again."""
    path = self.ledger.norm(path)
    d = self.ledger.deliverables.get(path)
    if d is None:
      return
    d.cmds, d.good_upto, d.sig = [], 0, None
    now = self.elapsed()
    if d.model_t is None:
      d.model_t = now
    record = await forge.remember(self.session, self.ledger, path, "model", now)
    trace("autobuild", path=path, tool="write_file", state=d.state, kept=d.good is not None)
    self.changed.add(path)
    self.own.changed()
    if record.get("first"):
      self.seen_trace(path, "model", record)
    await self.tell_model(path)

  async def pause(self, seconds: float) -> None:
    """Sleeps, but stops at once when the kit cancels the task."""
    flag = getattr(self.session, "cancelled", None)
    if flag is None:
      await asyncio.sleep(seconds)
      return
    try:
      await asyncio.wait_for(flag.wait(), seconds)
    except asyncio.TimeoutError:
      return
    raise taskbridge.Cancelled()

  async def model_finish(self, why: str) -> str:
    """Prompts the model for a final summary without tools when time is up.

    Args:
      why: Reason string prepended to the wrap-up prompt.

    Returns:
      The final summary text, falling back to `self.session.final_message`.
    """
    self.messages.append({
        "role": "user",
        "content": (
            f"{why} Stop working now and answer with your final "
            "summary: what you delivered, where, and the key results."
        ),
    })
    left = self.session.time_left()
    # the summary call gets taskbridge.time_share(left, 30) seconds, and at
    # least 5
    reserve = (
        0 if left is None else left - max(5, taskbridge.time_share(left, 30))
    )
    try:
      text = visible(
          (
              await self.complete(tool_choice="none", reserve=reserve, head="")
          ).text
      )
    except (BudgetStop, CutOff, openai.OpenAIError, OutOfTime):
      text = ""
    return text or self.session.final_message

  async def connect_mcp(self) -> str:
    """Connects to the task's MCP servers and registers their tools.

    Exposes a small set of MCP tools directly as OpenAI functions; for larger
    tool sets, lists their names in the system prompt and exposes `mcp_find`
    and `mcp_call`.

    Returns:
      The system-prompt section describing the available MCP tools.
    """
    for spec in self.session.mcp_servers:
      server = MCPServer(self.session, spec)
      try:
        await server.start()
      except (taskbridge.TaskError, RuntimeError, ValueError) as exc:
        await self.session.log(f"MCP server {server.name} unavailable: {exc}")
        continue
      for t in server.tools:
        name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{server.name}__{t['name']}")
        self.mcp[unique_name(name, self.mcp)] = (server, t)
      await self.session.log(
          f"MCP server {server.name}: {len(server.tools)} tools"
      )
    if not self.mcp:
      return ""
    functions = [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": (t.get("description") or t["name"])[:1024],
                "parameters": (
                    {
                        k: v
                        for k, v in (t.get("inputSchema") or {}).items()
                        if k != "$schema"
                    }
                    or {"type": "object", "properties": {}}
                ),
            },
        }
        for name, (_, t) in self.mcp.items()
    ]
    if (
        len(json.dumps(functions)) <= DIRECT_MCP_CHARS
        and len(self.tools) + len(functions) <= MAX_TOOLS
    ):
      self.tools += functions
      return MCP_DIRECT
    self.tools += MCP_TOOLS
    servers: dict[str, list[str]] = {}
    for name, (server, _) in self.mcp.items():
      servers.setdefault(server.name, []).append(name)
    return MCP_CATALOG.format(
        catalog="\n".join(
            f"{s}: {', '.join(names)}" for s, names in servers.items()
        )
    )

  def find_mcp(self, query: str) -> str:
    """Finds MCP tools matching `query` and formats their schemas.

    Returns as many matching tool schemas as fit within `TOOL_RESULT_CHARS`
    (always at least one, without truncating any individual schema).

    Args:
      query: Tool name or search keywords.

    Returns:
      Formatted descriptions and JSON parameter schemas of matching tools.
    """
    words = [w for w in re.split(r"[^a-z0-9]+", query.lower()) if w]

    def score(item):
      name, (_, t) = item
      text = f"{name} {t.get('description') or ''}".lower()
      return (
          (query == name) * 100
          + sum(w in name.lower() for w in words) * 3
          + sum(w in text for w in words)
      )

    best = [
        item
        for item in sorted(self.mcp.items(), key=score, reverse=True)[:8]
        if score(item) > 0
    ]
    if not best:
      return (
          f"no tool matches {query!r}; the names are listed in the system"
          " prompt"
      )
    found = [
        f"{name}: {(t.get('description') or '')[:400]}\nparameters:"
        f" {json.dumps(t.get('inputSchema') or {})}"
        for name, (_, t) in best
    ]
    while len(found) > 1 and len("\n\n".join(found)) > TOOL_RESULT_CHARS:
      found.pop()
    return "\n\n".join(found)

  def may_call(self) -> None:
    """Raises BudgetStop once a model call was refused with HTTP 402."""
    if self.budget_stop:
      raise BudgetStop(self.budget_stop)

  def no_money(self, exc: openai.APIStatusError, aside: bool = False) -> None:
    """After an HTTP 402; returns at once for other errors.

    What is left may still cover the call with a lower output limit: then the
    next one is set (LESS_OUTPUT) for the call to be made again. It holds for this
    call alone when the endpoint says that there is money for others like the last
    ones: a prompt whose beginning has changed costs more than they did. Otherwise
    it holds from now on. With no lower limit left the run gets no more calls:
    raises BudgetStop. So does a refused call `aside`, of the reviewer, but the
    agent may still try its own.
    """
    if exc.status_code != 402:
      return
    if not self.hear(exc):
      self.money = 1.0
    if aside:
      raise BudgetStop(clipped(str(exc), 300)) from exc
    if less := [n for n in LESS_OUTPUT if n < self.max_output]:
      self.output_once = less[0]
      if self.spent >= 1:
        self.output_ceiling = less[0]
      trace("less_output", limit=less[0], spent=round(self.spent, 3), message=clipped(str(exc), 300))
      return
    self.budget_stop = clipped(str(exc), 300)
    trace("budget_stop", message=self.budget_stop)
    raise BudgetStop(self.budget_stop) from exc

  def last_calls(self) -> None:
    """Tells the model, once, that its budget is nearly gone."""
    if "last" in self.gates_passed:
      return
    self.gates_passed |= {"last", "scope", "draft", "remind2", "review", "issue"}
    self.ask_at = 2.0  # this is the last demand
    set_phase(self.ledger, "issue")
    self.pending_user.append(LAST_CALLS.format(limit=min(self.output_ceiling, LESS_OUTPUT[0])))

  async def complete(
      self,
      tool_choice: str = "auto",
      reserve: float | None = None,
      head: str | None = None,
      start_reserve: float | None = None,
  ) -> Reply:
    """Streams one model completion with retries and context-limit recovery.

    Stops streaming `reserve` seconds before the task deadline. Automatically
    adapts token limit parameters, shrinks output ceilings, or compacts the
    conversation when the endpoint reports a context-length error.

    Args:
      tool_choice: OpenAI `tool_choice` value (`"auto"` or `"none"`).
      reserve: Seconds before the task deadline at which to cut off the call.
      start_reserve: Seconds before the deadline after which no retry starts
        (default: `reserve`).
      head: Prefix text from a prior length-truncated reply, if continuing.

    Returns:
      The completed `Reply` object.

    Raises:
      OutOfTime: If a transient error occurs and there is not enough time left
        to wait and retry.
      CutOff: If the response is still streaming when `reserve` is reached.
      BudgetStop: If the call is refused with HTTP 402.
      openai.APIError: If a non-retryable API error occurs or retries are
        exhausted.
      StreamCut: If every stream, retries included, ends without a finish
        reason.
    """
    reserve = self.margin() if reserve is None else reserve
    start_reserve = reserve if start_reserve is None else start_reserve
    waits, unreadable = iter(RETRY_WAITS), 0
    while True:
      try:
        began = time.monotonic()
        reply = await self.stream(self.messages, tool_choice, reserve, head)
        if reply.finish is None:
          raise StreamCut("the stream ended without a finish reason")
        self.pictures_taken, self.output_once = self.pictures_taken or bool(self.album), None
        await self.record(reply)
        usage = reply.usage
        details = getattr(usage, "prompt_tokens_details", None)
        trace("call", dur_s=round(time.monotonic() - began, 2), messages=len(self.messages),
              prompt_tokens=getattr(usage, "prompt_tokens", None),
              completion_tokens=getattr(usage, "completion_tokens", None),
              cached_tokens=getattr(details, "cached_tokens", None),
              finish=reply.finish, wrap_up=tool_choice == "none", spent=round(self.spent, 3),
              **({"form": FORMS[self.form][0]} if self.form else {}),
              **({"pictures": len(self.album)} if self.album else {}),
              **({"markup": True} if reply.marked else {}),
              content=clipped(reply.text or ""),
              tool_calls=[{"name": c.get("name"), "args": clipped(c.get("arguments") or "", 400)}
                          for c in reply.calls.values()])
        return reply
      except openai.APIStatusError as exc:
        trace("error", status=exc.status_code, message=clipped(str(exc), 400))
        if exc.status_code == 402:  # stream() lets one through when less output may fit
          if tool_choice != "none" and self.spent >= 1:
            self.last_calls()
            self.send_user_notes()
          continue
        if exc.status_code in (400, 422) and await self.remedy(str(exc)):
          continue
        if not (exc.status_code in (408, 409, 429) or exc.status_code >= 500):
          raise
        failure = exc
      except StreamBadRequest as exc:
        if await self.remedy(str(exc)):
          continue
        raise
      # a connection error, a timeout, or a stream that errored or ended early
      except (openai.APIError, StreamCut) as exc:
        failure = exc
      unreadable += isinstance(failure, Unreadable)
      wait = next(waits, None) if unreadable < 2 else None
      if wait is None:
        trace("gave_up")
        raise failure
      if FORMS[self.form][0] == "whole" and (isinstance(failure, openai.APIConnectionError)
                                             or getattr(failure, "status_code", 0) in (408, 504, 524)):
        self.next_form()  # a gateway may not wait for a long answer in one piece
      trace("retry", wait_s=wait)
      left = self.session.time_left()
      if left is not None and left - wait < start_reserve:
        await self.session.log(
            f"model call failed ({str(failure)[:300]}); no time left to wait"
            f" {wait}s"
        )
        raise OutOfTime(str(failure)[:300]) from failure
      await self.session.log(
          f"model call failed ({str(failure)[:300]}); again in {wait}s"
      )
      await self.pause(wait)

  async def remedy(self, error: str) -> bool:
    """Adjusts request parameters for the next call after a bad request.

    Args:
      error: The error message returned by a 400 response or stream failure.

    Returns:
      True if the request parameters were adjusted and the call can be retried.
    """
    if self.forget_thinking(error):
      return True
    if (self.reminder_at is not None and self.reminder_at == len(self.messages) - 1
        and len(self.messages) > 1 and self.messages[-2].get("role") == "tool"
        and not CONTEXT_FULL.search(error)):
      # The endpoint refused a user message right after tool results: put the
      # reminders inside the tool result from now on.
      note = self.messages.pop()
      self.messages[-1]["content"] += "\n" + note["content"]
      self.reminder_at, self.user_msgs_ok = None, False
      trace("nudge", fallback="appended to the tool result", error=clipped(error, 200))
      return True
    if not CONTEXT_FULL.search(error) and PICTURE_REFUSED.search(error) and self.without_pictures(error):
      return True
    if CONTEXT_FULL.search(error):
      # The conversation does not fit. Try in this order:
      # 1. fewer output tokens, when the error shows that alone makes room
      #    (restored as the prompt shrinks);
      # 2. compact() what the model has already read;
      # 3. fewer output tokens anyway, when the error did not give the
      #    prompt's size;
      # 4. cut_unread(), the tool results the model has not read yet;
      # 5. the project's documents at the start, which it can open itself.
      sent, measured = self.max_output, self.learn_context(error)
      if (
          measured
          and self.room() >= MIN_OUTPUT
          and self.output_limit() < sent
      ):
        return True
      return bool(
          await self.compact(force=True)
          or (not measured and self.output_limit() < sent)
          or self.cut_unread()
          or self.without_opening()
      )
    return (
        self.use_responses(error)
        or self.use_max_tokens(error)
        or self.other_effort(error)
        or self.drop_effort(error)
        or self.drop_reasoning(error)
        or self.shrink_output(error)
        or self.without_pictures(error, newest=True)
    )

  def without_opening(self) -> bool:
    """Takes the text of the project's documents out of the conversation when it
    does not fit. Returns whether it was there."""
    if not any(m is self.opened for m in self.messages):
      return False
    self.messages = [m for m in self.messages if m is not self.opened]
    self.opened = None
    self.prompt_tokens = self.estimate_prompt_tokens()
    trace("opening", removed=True)
    return True

  def without_pictures(self, error: str, newest: bool = False) -> bool:
    """After a refused call with pictures in it: takes out those that no call was
    answered with yet. When none ever was, the endpoint takes no pictures at all,
    and the tool goes too.

    Args:
      error: The error message.
      newest: Whether the error does not speak of pictures: then only those of
        the last message may be at fault.

    Returns:
      Whether pictures were taken out, so that the call can be made again.
    """
    holders = [m for m in self.messages if m.get("pictures")]
    if not holders or (newest or self.pictures_taken) and holders[-1] is not self.messages[-1]:
      return False
    if self.pictures_taken or newest:
      return bool(self.put_away(holders[-1:], f"the model's endpoint refused it: {clipped(error, 120)}"))
    self.stop_pictures()
    return bool(self.put_away(holders, "this model's endpoint takes no pictures; read the file with a script instead"))

  def stop_pictures(self) -> None:
    self.sees = False
    self.tools = [t for t in self.tools if t is not VIEW_TOOL]

  def use_responses(self, error: str) -> bool:
    """Switches to the Responses API if a Chat Completions 400 points there.

    Args:
      error: Error message string from a 400 `APIStatusError`.

    Returns:
      `True` if calls now go to the Responses API.
    """
    if self.responses or not RESPONSES_ONLY.search(error):
      return False
    self.responses = True
    return True

  def use_max_tokens(self, error: str) -> bool:
    """Switches to `max_tokens` if `error` rejects `max_completion_tokens`.

    Args:
      error: Error message string from a 400 `APIStatusError`.

    Returns:
      `True` if the token limit parameter was switched to `max_tokens`.
    """
    if (
        self.token_limit != "max_completion_tokens"
        or "max_completion_tokens" not in error
        or not UNSUPPORTED.search(error)
    ):
      return False
    self.token_limit = "max_tokens"
    return True

  def drop_effort(self, error: str) -> bool:
    """Stops sending `reasoning_effort` once an endpoint refuses it.

    A model without reasoning, or a server that does not know the parameter,
    answers `400` naming it (`reasoning.effort` on the Responses API, and
    `thinking_level`, which it becomes on the way to Gemini). `xhigh` first gives
    way to `high`: with none named, the gateway may ask for `xhigh` itself.

    Args:
      error: Error message string from a 400 `APIStatusError`.

    Returns:
      `True` if `reasoning_effort` was being sent and is now lower or dropped.
    """
    if not self.effort or not re.search(
        r"output_config|thinking\.|effort" if "extra_body" in self.effort else r"reasoning[._]effort|thinking_?level", error, re.I):
      return False
    trace("effort_dropped", effort=str(self.effort)[:120])
    self.effort = {"reasoning_effort": "high"} if self.effort.get("reasoning_effort") == "xhigh" else {}
    return True

  def asking(self, level: str) -> dict[str, Any]:
    """The fields that ask for this reasoning effort: none once an endpoint refused
    them, the lower one in place of a refused `xhigh`, and Claude's own after
    `other_effort`."""
    if "extra_body" in self.effort:
      return {"extra_body": {"thinking": {"type": "adaptive"}, "output_config": {"effort": level}}}
    return {"reasoning_effort": self.effort["reasoning_effort"] if level == "xhigh" else level} if self.effort else {}

  def other_effort(self, error: str) -> bool:
    """Names the effort in Claude's own fields once its endpoint refuses what the
    gateway made of `reasoning_effort` (a thinking budget, which Opus 5.5 does not
    take). Returns whether that is new."""
    if not CACHE_MARK or not THINKING_CONFIG.search(error) or "reasoning_effort" not in self.effort:
      return False
    self.effort = {"extra_body": {}}
    self.effort = self.asking(EFFORT)
    trace("effort_renamed", effort=EFFORT)
    return True

  def forget_thinking(self, error: str) -> bool:
    """After a call that Claude's endpoint refused for a thinking block: takes all of
    them out of the conversation, which is always allowed, and from the second time
    on those to come as well. Returns whether there were any."""
    if not THINKING_REFUSED.search(error):
      return False
    held = [m for m in self.messages if thoughts(m)]
    for m in held:
      drop_thinking(m)
    self.thinking_refused += bool(held)
    trace("thinking_forgotten", messages=len(held), times=self.thinking_refused)
    return bool(held)

  def drop_reasoning(self, error: str) -> bool:
    """Stops sending the model's earlier reasoning back once an endpoint
    refuses that field of a message. Returns True when some was dropped."""
    if "reasoning_content" not in error:
      return False
    dropped = [m.pop("reasoning_content") for m in self.messages if "reasoning_content" in m]
    self.keep_reasoning = False
    trace("reasoning_dropped", messages=len(dropped))
    return bool(dropped)

  def shrink_output(self, error: str) -> bool:
    """Lowers `output_ceiling` when `error` indicates a smaller output limit.

    Args:
      error: Error message string from a 400 `APIStatusError`.

    Returns:
      `True` if `output_ceiling` was reduced, else `False`.
    """
    if UNSUPPORTED.search(error):
      return False
    limit = re.search(r"(\d+)\s*\(exclusive\)", error)
    stated = re.search(
        r"at most (\d+)|(\d+), which is the maximum|maximum (?:allowed"
        r" )?(?:number of )?(?:output|"
        r"completion) tokens (?:is |of )?(\d+)",
        error,
        re.I,
    )
    if limit:
      new = int(limit.group(1)) - 1
    elif stated:
      new = int(next(g for g in stated.groups() if g))
    elif re.search(
        r"max_?(completion_)?tokens|maxOutputTokens|output tokens", error, re.I
    ):
      new = self.max_output // 2
    else:
      return False
    if new >= self.max_output or new < MIN_OUTPUT:
      return False
    self.output_ceiling = new
    return True

  def learn_context(self, error: str) -> bool:
    """Extracts context window and prompt token counts from `error`.

    Args:
      error: Error message string from a context-length `APIStatusError`.

    Returns:
      `True` if both `context_window` and `prompt_tokens` are now known.
    """
    window, prompt = WINDOW_RE.search(error), PROMPT_RE.search(error)
    if window:
      self.context_window = int(next(g for g in window.groups() if g))
    if prompt:
      self.prompt_tokens = int(next(g for g in prompt.groups() if g))
    return bool(prompt and self.context_window)

  def room(self) -> int | None:
    """Returns remaining output token capacity in the known context window.

    Returns:
      Available tokens beside the prompt, or `None` if the window size is
      unknown.
    """
    return (
        self.context_window - self.prompt_tokens - CONTEXT_MARGIN
        if self.context_window
        else None
    )

  def output_limit(self) -> int:
    """Computes the max output tokens to request on the next completion call.

    Returns:
      `output_ceiling`, or `output_once` when that is lower, clamped down to
      `room()` when known (never below `MIN_OUTPUT`).
    """
    room, most = self.room(), min(self.output_ceiling, self.output_once or self.output_ceiling)
    return most if room is None else max(MIN_OUTPUT, min(most, room))

  def compact_at(self) -> int:
    """Returns the prompt token threshold at which to trigger compaction.

    Returns:
      `COMPACT_AT_TOKENS`, or a lower threshold when the known context window
      requires more room for output.
    """
    if not self.context_window:
      return COMPACT_AT_TOKENS
    room = min(self.output_ceiling, self.context_window // 2)
    return max(
        self.context_window // 4,
        min(COMPACT_AT_TOKENS, self.context_window - room - CONTEXT_MARGIN),
    )

  def notes_at(self) -> float:
    """Returns the prompt size from which notes replace the older turns even
    though a cut would not pay, within the known context window."""
    most = NOTES_AT * self.compact_at()
    if not self.context_window:
      return most
    room = min(self.output_ceiling, self.context_window // 2)
    return max(self.compact_at(), min(most, self.context_window - room - CONTEXT_MARGIN))

  def estimate_prompt_tokens(self) -> int:
    """Estimates prompt token count at four JSON characters per token.

    Skips `output_items`, which repeat a Responses API turn's text and calls
    plus encrypted reasoning whose length does not track its token count.

    Returns:
      Estimated number of tokens in `self.messages`.
    """
    return (
        sum(
            len(json.dumps({k: v for k, v in m.items() if k != "output_items"}))
            for m in self.messages
        )
        // 4
        + PICTURE_TOKENS * sum(len(m.get("pictures") or []) for m in self.messages)
    )

  async def stream(
      self,
      messages: list[dict[str, Any]],
      tool_choice: str,
      reserve: float,
      head: str | None = None,
      apart: bool = False,
  ) -> Reply:
    """Streams a single chat completion call up to `reserve` seconds before end.

    If `head` is provided and the stream is cut off or cancelled, updates
    `self.session.final_message` with `visible(head + reply.text)`.

    Args:
      messages: Conversation message list to send.
      tool_choice: OpenAI `tool_choice` setting (`"auto"` or `"none"`).
      reserve: Seconds to hold back before the session deadline.
      head: Prefix text from an earlier truncated response, or `None`.
      apart: Whether `messages` are a question of their own: it goes out
        without tools, with low effort and at most `NOTES_TOKENS` to answer.

    Returns:
      The accumulated `Reply` instance.

    Raises:
      CutOff: If the stream times out at `left - reserve`.
      asyncio.CancelledError: If the task is cancelled during streaming.
    """
    self.may_call()
    left = self.session.time_left()
    self.max_output = min(self.output_limit(), NOTES_TOKENS) if apart else self.output_limit()
    effort = self.asking("low") if apart else self.effort
    tools = [] if apart else self.tools
    reply = Reply()

    async def read():
      try:
        await (self.respond(reply, messages, tool_choice, tools, effort) if self.responses else chat())
      except (AttributeError, LookupError, TypeError, ValueError) as exc:
        raise Unreadable(f"the answer could not be read: {type(exc).__name__}: {exc}") from exc

    _, in_one_piece, as_text = FORMS[self.form]

    def take(part):
      """Adds a streamed delta, or the message of an answer in one piece."""
      late = bool(reply.text.strip() or reply.calls)
      reply.text += part.content or ""
      reply.reasoning += (
          getattr(part, "reasoning_content", None)
          or getattr(part, "reasoning", None)
          or ""
      )
      extra = extra_fields(part, DELTA_FIELDS)
      # thinking behind a text or a call would go back in front of it, and be refused there
      reply.extra = merged(reply.extra, drop_thinking(extra) if late else extra)
      for call in part.tool_calls or []:
        reply.add_call(call)

    async def chat():
      sent = text_tools.as_text(messages, tools) if as_text else messages
      behind = bound(sent, [] if as_text else tools, self.thought_behind) if CACHE_MARK else None
      sent = pictured(sent, self.album)
      asked = client.chat.completions.create(
          model=MODEL,
          messages=marked(sent),
          stream=not in_one_piece,
          **({} if as_text or not tools else {"tools": tools, "tool_choice": tool_choice}),
          **({} if in_one_piece else {"stream_options": {"include_usage": True}}),
          **effort,
          **{self.token_limit: self.max_output},
      )
      if in_one_piece:
        answer = await asked
        take(answer.choices[0].message)
        if len(thoughts(reply.extra)) > 1:
          drop_thinking(reply.extra)  # one of them may have come behind a text or a call: nothing tells
        reply.usage, reply.finish = answer.usage, answer.choices[0].finish_reason or "stop"
        self.remember(reply, behind)
        return
      answer = await asked
      self.hear(answer)
      async for chunk in answer:
        reply.usage = chunk.usage or reply.usage
        if not chunk.choices:
          continue
        reply.finish = chunk.choices[0].finish_reason or reply.finish
        # Kaggle's gateway sends a piece without a delta for each hidden token
        if chunk.choices[0].delta is not None:
          take(chunk.choices[0].delta)
      self.remember(reply, behind)

    task = asyncio.ensure_future(read())
    flag = getattr(self.session, "cancelled", None)
    stop = asyncio.ensure_future(flag.wait()) if flag is not None else None
    try:
      try:
        done, _ = await asyncio.wait(
            [t for t in (task, stop) if t is not None],
            timeout=None if left is None else max(0.0, left - reserve),
            return_when=asyncio.FIRST_COMPLETED,
        )
      finally:
        if stop is not None:
          stop.cancel()
        if not task.done():
          task.cancel()
          await asyncio.wait({task}, timeout=0.2)  # let the stream close
      if task not in done:
        # the kit cancelled the task (stop at once), or the call's time is up
        if flag is not None and flag.is_set():
          raise taskbridge.Cancelled()
        raise asyncio.TimeoutError()
      task.result()  # the stream's own error, if any
    except (asyncio.TimeoutError, asyncio.CancelledError, taskbridge.Cancelled) as exc:
      if head is not None:
        self.session.final_message = (
            visible(head + reply.text) or self.session.final_message
        )
      if isinstance(exc, (asyncio.CancelledError, taskbridge.Cancelled)):
        raise
      raise CutOff(reply) from None
    except openai.APIError as exc:
      if isinstance(exc, openai.APIStatusError):
        self.no_money(exc)
      # the SDK raises an error sent inside a chat stream as an APIError
      said = {
          "message": getattr(exc, "message", None) or str(exc),
          "type": getattr(exc, "type", None),
          "code": getattr(exc, "code", None),
      }
      if isinstance(exc, openai.APIStatusError) or isinstance(
          stream_error(said), StreamCut
      ):
        raise
      raise StreamBadRequest(said["message"]) from exc
    reply.marked = text_tools.marked(reply.text)
    if tool_choice != "none" and (as_text or reply.marked and not reply.calls):
      rest, calls = text_tools.take_calls(
          reply.text, {t["function"]["name"] for t in self.tools}, cut=reply.finish == "length", blocks=as_text)
      if any(call.get("error") for call in calls):
        trace("unread_call", errors=[clipped(c["error"], 200) for c in calls if c.get("error")], text=clipped(reply.text, 3000))
      if calls:
        reply.written, reply.text = text_tools.plain(reply.text), rest
        reply.calls = {n: {"id": "", "extra": {}, "function_extra": {}, **call} for n, call in enumerate(calls)}
    reply.text = text_tools.plain(reply.text)  # the markup never goes back to the model
    for n, call in reply.calls.items():
      call["id"] = call["id"] or f"call_{n}_{len(self.messages)}"
      # some open models leak chat-template tokens into it
      call["name"] = call["name"].split("<|")[0].strip()
    return reply

  def remember(self, reply: Reply, behind: tuple[str, str] | None) -> None:
    """Keeps what an answer's thinking was made behind, for `bound`."""
    if self.thinking_refused > 1:
      drop_thinking(reply.extra)
    elif behind and (run := thoughts(reply.extra)):
      self.thought_behind[seal(run[0])] = behind

  async def respond(
      self, reply: Reply, messages: list[dict[str, Any]], tool_choice: str,
      tools: list[dict[str, Any]], effort: dict[str, str],
  ) -> None:
    """Streams a single Responses API call into `reply`.

    Keeps the conversation in Chat Completions format and converts it on each
    call via `response_input`. Because `store=False`, each response's output
    items (including encrypted reasoning) are saved and echoed back on
    subsequent turns. If the stream ends before `response.completed` or
    `response.incomplete`, `reply.finish` remains `None` so the call is retried.

    Args:
      reply: The `Reply` to populate as events arrive.
      messages: Conversation message list to send.
      tool_choice: `"auto"` or `"none"`.
      tools: The function tools on offer.
      effort: `{"reasoning_effort": ...}`, or empty.

    Raises:
      StreamCut: If the stream reports a transient error.
      StreamBadRequest: If the stream reports a non-retryable bad request.
    """
    stream = await client.responses.create(
        model=MODEL,
        input=response_input(pictured(messages, self.album)),
        tools=[
            {"type": "function", **t["function"], "strict": False}
            for t in tools
        ],
        tool_choice=tool_choice,
        stream=True,
        store=False,
        include=["reasoning.encrypted_content"],
        max_output_tokens=self.max_output,
        **({"reasoning": {"effort": effort["reasoning_effort"]}} if effort else {}),
    )
    async for event in stream:
      kind = getattr(event, "type", "")
      if kind == "response.output_text.delta":
        reply.text += event.delta or ""
      elif kind in ("error", "response.failed"):
        raise stream_error(
            getattr(getattr(event, "response", None), "error", None) or event
        )
      elif kind in ("response.completed", "response.incomplete"):
        done = event.response
        items = [i.model_dump(exclude_none=True) for i in done.output or []]
        reply.extra = {"output_items": items}
        reply.text = "".join(
            part.get("text", "")
            for item in items
            if item.get("type") == "message"
            for part in item.get("content") or []
            if part.get("type") == "output_text"
        )
        for item in items:
          if item.get("type") == "function_call":
            reply.calls[len(reply.calls)] = {
                "id": item.get("call_id") or "",
                "name": item.get("name") or "",
                "arguments": item.get("arguments") or "",
                "extra": {},
                "function_extra": {},
            }
        reply.usage = chat_usage(done.usage)
        reason = getattr(done.incomplete_details, "reason", None)
        if kind == "response.completed":
          reply.finish = "tool_calls" if reply.calls else "stop"
        else:
          reply.finish = reason if reason == "content_filter" else "length"

  async def record(self, reply: Reply) -> None:
    """Updates `prompt_tokens` from `reply` and reports token usage.

    Args:
      reply: Completed `Reply` from `stream()`.
    """
    if reply.usage is None:
      self.prompt_tokens = self.estimate_prompt_tokens()
      return
    self.prompt_tokens = reply.usage.prompt_tokens or 0
    await self.report(reply.usage)

  async def report(self, usage: Any) -> dict[str, Any]:
    """Counts what a model call took and reports it to the evaluator's session.

    Args:
      usage: The `usage` of the endpoint's answer, or `None`.

    Returns:
      The same as fields for a trace.
    """
    prompt, completion = getattr(usage, "prompt_tokens", None), getattr(usage, "completion_tokens", None)
    cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None)
    self.tokens += (prompt or 0) + (completion or 0)
    report = getattr(self.session, "usage", None)
    if usage is not None and report is not None:
      await report(MODEL, prompt or 0, completion or 0, cached or 0)
    return {"prompt_tokens": prompt, "completion_tokens": completion, "cached_tokens": cached,
            **({"spent": round(self.spent, 3)} if self.spent else {})}

  async def run_tool(self, name: str, args: dict[str, Any]) -> str:
    """Dispatches a tool call by `name` and returns its clipped text output.

    Args:
      name: Tool function name (`bash`, `read_file`, `write_file`, `edit_file`,
        `mcp_find`, `mcp_call`, or a direct MCP tool name).
      args: Parsed tool arguments dictionary.

    Returns:
      The tool output or error string.
    """
    await self.session.log(f"{name} {json.dumps(args)[:400]}")
    try:
      if name == "mcp_call":
        name, args = str(args.get("tool", "")), args.get("arguments") or {}
        args = json.loads(args) if isinstance(args, str) else args
        if name not in self.mcp:
          return f"error: no tool named {name!r}; use mcp_find"
      if name in self.mcp:
        server, t = self.mcp[name]
        said = await server.call(t["name"], args)
        return clip(said + await self.mcp_pictures(server, name))
      if name == "mcp_find":
        return self.find_mcp(str(args.get("query", "")))
      if name == "ledger_update":
        return self.ledger.update(args)
      if name == "check_deliverables":
        room = self.tool_room()
        return forge.render_check(await self.checked("tool", bim.SECONDS if room is None else room - 5))
      handler = {
          "bash": self.bash,
          "read_file": self.read_file,
          "view_image": self.view_image,
          "write_file": self.write_file,
          "edit_file": self.edit_file,
      }.get(name)
      return (
          clip(await handler(**args))
          if handler
          else f"error: there is no tool named {name}"
      )
    except taskbridge.TaskError as exc:
      forge.stop_if_cancelled(self.session, exc)
      return f"error: {exc}"
    except (
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        RuntimeError,
    ) as exc:
      return f"error: {type(exc).__name__}: {exc}"

  def path(self, path: str) -> str:
    """Resolves `path` relative to `self.session.workdir` if not absolute.

    Args:
      path: Absolute or workdir-relative file path.

    Returns:
      The resolved container path string.
    """
    return (
        path
        if path.startswith("/")
        else posixpath.join(self.session.workdir, path)
    )

  async def bash(self, command: str, timeout_sec: int = 120) -> str:
    """Executes `command` with bash in the task container.

    Once stat works there, the command runs wrapped (forge.wrap): the output
    and exit code are the command's own, and the harness learns which
    deliverables it made or changed, and keeps those that open.

    Args:
      command: Shell command string to run.
      timeout_sec: Timeout in seconds, cut to end before the time kept for the
        finish.

    Returns:
      Formatted exit code and command output string.
    """
    cap = min(int(self.session.limits.get("exec_timeout_sec") or 600), PAUSE_MAX_SEC)
    room = self.tool_room()
    if room is not None:
      cap = min(cap, max(1, int(room)))
    timeout = taskbridge.positive_int(timeout_sec, 120, cap)
    paths = list(self.ledger.deliverables)
    token = secrets.token_hex(8)
    wrapped = forge.wrap(command, paths, token) if self.ledger.stat_ok else None
    pre = post = None
    if self.ledger.stat_ok and wrapped is None and paths:
      pre = await forge.stat_paths(self.session, paths)
    result = await self.session.exec(wrapped or command, timeout)
    output = result.get("output") or ""
    if wrapped is not None:
      if f"__FORGE_{token}_NOREAD" in output:  # nothing ran: run it as it is
        self.ledger.stat_ok = False
        trace("recorder", stat_ok=False, why="the wrapper could not read the command back")
        return await self.bash(command, timeout_sec)
      self.ledger.wrapped = True
      output, pre, post = forge.unwrap(output, token)
    if self.ledger.stat_ok and paths:
      if post is None:
        post = await forge.stat_paths(self.session, paths)
      if post is not None:
        await self.recorded(paths, pre, post, command)
        if self.note_run(command, post):
          await self.take_model(command)
    note = " (timed out)" if result.get("timed_out") else ""
    return (
        "exit code"
        f" {result['exit_code']}{note}\n{output or '(no output)'}"
    )

  async def read_file(self, path: str) -> str:
    """Reads a UTF-8 text file from `path` in the task container.

    Args:
      path: File path inside the task container.

    Returns:
      Decoded file contents, or a notice if the file is binary or empty.
    """
    data = await self.session.read_file(self.path(path))
    if self.path(path) not in self.ledger.deliverables:
      self.ledger.input_hashes.add(forge.hashlib.sha256(data).hexdigest())
    if b"\0" in data[:8192]:
      look = self.sees and path.lower().endswith((*pictures.TYPES, ".pdf"))
      return (
          f"{path} is a binary file ({len(data)} bytes); "
          + ("look at it with view_image, or " if look else "")
          + "inspect it with bash (python3, unzip -l, ...)"
      )
    return data.decode("utf-8", "replace") or "(empty file)"

  async def whole_file(self, path: str) -> bytes:
    """The bytes of a file in the container, in parts when one read does not
    return all of it."""
    result = await self.session.read_result(path)
    if not result.get("ok"):
      raise taskbridge.TaskError(result.get("error"))
    data = base64.b64decode(result["content_b64"])
    size, step = int(result.get("size") or 0), len(data)
    if not result.get("truncated"):
      return data
    if size > PICTURE_FILE or not step:
      raise taskbridge.TaskError(f"{path} has {size >> 20} MB, too many to show")
    part = f"{forge.FORGE_DIR}/part_{secrets.token_hex(6)}"
    q = shlex.quote
    try:
      while len(data) < size:
        done = await forge.run(self.session, f"tail -c +{len(data) + 1} {q(path)} | head -c {step} > {part}", 30)
        more = await self.session.read_file(part) if done and done.get("exit_code") == 0 else b""
        if not more:
          raise taskbridge.TaskError(f"{path} could not be read whole")
        data += more
    finally:
      await forge.run(self.session, f"rm -f {part}", 10)
    return data

  async def view_image(self, path: str, page: Any = 1, region: Any = None) -> str:
    """Shows the model a picture: a picture file, a page of a PDF or a picture
    inside an office file, whole or one region of it.

    Args:
      path: File path inside the task container.
      page: Page of the file, or the number of the picture inside it, from 1.
      region: [left, top, right, bottom] in percent, or None for the whole.

    Returns:
      What the picture shows and that it follows, or an error. The picture
      goes out after the results of all calls (send_pictures).
    """
    if not self.sees:
      return "error: no pictures can be shown here; read the file with a script"
    if len(self.fresh) >= PICTURES_TURN:
      return f"error: {PICTURES_TURN} pictures come after this turn already; look at them first, then ask for more"
    began = time.monotonic()
    try:
      picture = await pictures.view(await self.whole_file(self.path(path)), path, page, region)
    except pictures.Unshown as exc:
      trace("picture", path=path, page=page, region=region, error=str(exc))
      return f"error: {path} cannot be shown: {exc}"
    trace("picture", path=path, page=page, region=region, size=picture.size, kind=picture.mime, chars=len(picture.data),
          dur_s=round(time.monotonic() - began, 2))
    if any(picture.data == p.data for p in [*self.album.values(), *self.fresh]):
      return f"{picture.about}. You have this very picture already, further up."
    self.fresh.append(picture)
    return f"{picture.about}. The picture comes right after the results of your calls."

  async def mcp_pictures(self, server: MCPServer, name: str) -> str:
    """Takes over the pictures in an MCP tool's answer; says so in its text."""
    said = []
    for data in server.pictures if self.sees else []:
      try:
        if len(self.fresh) >= PICTURES_TURN:
          raise pictures.Unshown("too many pictures in one turn")
        self.fresh.append(await pictures.view(base64.b64decode(data), f"from {name}"))
        said.append("[a picture, which comes right after the results of your calls]")
      except (pictures.Unshown, ValueError) as exc:
        said.append(f"[a picture that cannot be shown: {exc}]")
    if server.pictures and not self.sees:
      said.append("[image content not shown]")
    return "\n" * bool(said) + "\n".join(said)

  def send_pictures(self) -> None:
    """Puts the pictures that the last calls asked for behind their results, as a
    message of their own: a tool's result can hold only text at many endpoints."""
    if not self.fresh:
      return
    numbers = range(self.shown + 1, self.shown + len(self.fresh) + 1)
    self.album.update(zip(numbers, self.fresh))
    self.messages.append({
        "role": "user",
        "content": "[harness] What you asked to see, in this order:\n"
                   + "\n".join(f"Picture {n}: {self.album[n].about}" for n in numbers),
        "pictures": list(numbers),
    })
    self.shown, self.fresh = self.shown + len(self.fresh), []
    with_some = [m for m in self.messages if m.get("pictures")]
    room = [PICTURES_KEPT, PICTURE_BYTES]
    if len(self.album) <= room[0] and sum(len(p.data) for p in self.album.values()) <= room[1]:
      return
    # the older ones leave together: whatever a provider has cached behind them is lost
    for m in with_some[:-1]:
      self.put_away([m])
      if len(self.album) <= room[0] // 2 and sum(len(p.data) for p in self.album.values()) <= room[1] // 2:
        break

  def put_away(self, messages: list[dict[str, Any]], why: str = "removed to save context; call view_image again if needed") -> int:
    """Takes the pictures out of these messages. What they showed stays in words.
    Returns how many it took."""
    count = 0
    for m in messages:
      for n in m.pop("pictures", None) or []:
        self.album.pop(n, None)
        count += 1
      m["content"] += f"\n[... {why} ...]"
    if count:
      trace("pictures_put_away", count=count, why=why, left=len(self.album))
    return count

  async def write_file(
      self, path: str, content: str, append: bool = False
  ) -> str:
    """Writes or appends `content` to `path` in the task container.

    Args:
      path: Destination file path inside the task container.
      content: Text content to write.
      append: Whether to append to the file instead of overwriting.

    Returns:
      Confirmation string with the resulting file size in bytes.
    """
    size = await self.session.write_file(
        self.path(path), content, append=bool(append)
    )
    await self.after_write(self.path(path))
    return f"{path} now holds {size} bytes"

  async def edit_file(
      self, path: str, old_text: str, new_text: str, replace_all: bool = False
  ) -> str:
    """Replaces `old_text` with `new_text` in `path` inside the task container.

    Args:
      path: Target file path inside the task container.
      old_text: Substring to search for.
      new_text: Replacement string.
      replace_all: Whether to replace all occurrences instead of requiring one.

    Returns:
      Confirmation string or an error message if `old_text` is missing or
      ambiguous.
    """
    text = (await self.session.read_file(self.path(path))).decode("utf-8")
    count = text.count(old_text) if old_text else 0
    if count == 0:
      return f"error: old_text was not found in {path}"
    if count > 1 and not replace_all:
      return (
          f"error: old_text occurs {count} times in {path}; add context to make"
          " it unique, or set replace_all"
      )
    await self.session.write_file(
        self.path(path),
        text.replace(old_text, new_text, -1 if replace_all else 1),
    )
    await self.after_write(self.path(path))
    return f"replaced {count if replace_all else 1} occurrence(s) in {path}"

  def unread(self) -> list[dict[str, Any]]:
    """Returns tool result messages appended after the last assistant turn.

    Returns:
      List of unread `"tool"` role message dictionaries.
    """
    last = max(
        (n for n, m in enumerate(self.messages) if m["role"] == "assistant"),
        default=0,
    )
    return [m for m in self.messages[last:] if m["role"] == "tool"]

  async def compact(self, force: bool = False) -> bool:
    """Compacts conversation history without modifying unread tool results.

    First truncates older read tool outputs (keeping `KEEP_RECENT_RESULTS`
    unless `force` is `True`), all at once and only when that pays
    (`INPUT_POLICY`). If that is insufficient, summarizes older turns
    via a model call. Claude's thinking blocks behind the first change leave with
    the next call: `bound`.

    Args:
      force: Whether compaction was triggered by a context-full error.

    Returns:
      `True` if any tool results were truncated or turns were summarized.
    """
    unread = {id(m) for m in self.unread()}
    results = [
        (n, m) for n, m in enumerate(self.messages) if m["role"] == "tool"
    ]
    # with `force`, the endpoint's own count of the prompt wins when it is
    # larger: the estimate can run low
    cuts, size = [], max(
        self.estimate_prompt_tokens(), self.prompt_tokens if force else 0
    )
    early = results if force else results[:-KEEP_RECENT_RESULTS]
    old = [
        (n, m) for n, m in early
        if len(m["content"]) > 600 and id(m) not in unread
    ]
    # the pictures that came with these results
    last = max((n for n, m in early if id(m) not in unread), default=0)
    seen = [m for m in self.messages[:last + 2] if m.get("pictures")]
    if not force and INPUT_POLICY != "baseline":
      gain = sum(len(m["content"]) - 400 for _, m in old) // 4 + PICTURE_TOKENS * sum(len(m["pictures"]) for m in seen)
      # until the files have a first version the documents stay in view, up to the notes
      begun = self.prompt_tokens > self.notes_at() or any(d.model_t is not None for d in self.ledger.deliverables.values())
      plan = ("late" if self.money >= CUT_UNTIL else "cut" if begun and gain >= CUT_GAIN * size
              else "notes" if self.prompt_tokens > max(self.notes_at(), self.notes_after) else "wait")
      trace("input", plan=plan, prompt_tokens=self.prompt_tokens, estimate=size, gain=gain, results=len(old))
      if INPUT_POLICY != "observe":
        if plan in ("wait", "late"):
          return False
        old, seen = (old, seen) if plan == "cut" else ([], [])
    size -= PICTURE_TOKENS * self.put_away(seen)
    for n, m in old:
      if force and self.context_window and size <= self.compact_at():
        break
      size -= (len(m["content"]) - 400) // 4
      m["content"] = (
          m["content"][:400]
          + "\n[... removed to save context; run the tool again if needed"
          " ...]"
      )
      cuts.append(n)
    if cuts or seen:
      await self.session.log(f"context: cut {len(cuts)} old tool results and the pictures of {len(seen)} turns")
      self.prompt_tokens = self.estimate_prompt_tokens()
      if (
          not force
          or not self.context_window
          or self.prompt_tokens <= self.compact_at()
      ):
        return True
    cut = len(self.messages) - 6
    # the kept turns must not start with tool results whose call was replaced by
    # the notes
    while cut > 3 and self.messages[cut]["role"] == "tool":
      cut -= 1
    if cut < 10:  # too few turns to be worth a notes call
      return bool(cuts or seen)
    text = await self.take_notes(self.messages[:cut])
    if not text:
      await self.session.log("context: no notes, so the turns are kept")
      self.notes_after = self.prompt_tokens * NOTES_AGAIN
      return bool(cuts or seen)
    # the documents of the opening stay, and with them what the provider has cached
    keep = 3 if self.opened and self.messages[2] is self.opened and not force else 2
    self.messages = (
        self.messages[:keep]
        + [{
            "role": "user",
            "content": (
                "Your notes on the work so far (earlier "
                "turns were removed to save context):\n"
                + text
                + (f"\n\nThe text of the project's documents can be read in {TEXT_DIR}, with cat or grep -n." if TEXT_DIR in (self.opened or {}).get("content", "") else "")
                + "\n\n"
                + self.ledger.render()
            ),
        }]
        + self.messages[cut:]
    )
    named = {n for m in self.messages for n in m.get("pictures") or []}
    self.album = {n: p for n, p in self.album.items() if n in named}
    await self.session.log(f"context: replaced {cut - keep} messages with notes")
    self.prompt_tokens = self.estimate_prompt_tokens()
    return True

  async def take_notes(self, turns: list[dict[str, Any]]) -> str:
    """Returns the model's notes on `turns`, or "" when it gave none.

    The question goes behind the turns, which the provider has in its cache, with
    the tools still on offer: Gemini renders a prompt without them when no call
    is allowed, and then finds nothing of it there (5 of 5 such calls in the runs
    of 22 Dec 2026, a tenfold price). A model that has only called tools may
    answer with another call, or with nothing. From then on it gets the turns as
    the text of one message instead, and no tools.
    """
    while True:
      apart, left, began = self.notes_apart, self.session.time_left(), time.monotonic()
      reserve = self.margin() if left is None else max(self.margin(), left - NOTES_SEC)
      try:
        if apart:
          reply = await self.stream([{"role": "user", "content": NOTES_PROMPT % work_log(turns)}], "none", reserve, apart=True)
        else:
          reply = await self.stream([*turns, {"role": "user", "content": SUMMARY_PROMPT + " Answer with the notes alone, as text: call no"
                                     " tool now."}], "none" if FORMS[self.form][2] else "auto", reserve)
      except (openai.APIError, StreamBadRequest, StreamCut, asyncio.TimeoutError) as exc:
        await self.session.log(f"context: notes failed ({str(exc)[:200] or 'out of time'})")
        return ""
      took = await self.report(reply.usage)
      trace("call", notes=True, apart=apart, dur_s=round(time.monotonic() - began, 2), **took,
            finish=reply.finish, calls=len(reply.calls), content=clipped(reply.text, 600))
      if reply.finish is None:
        await self.session.log("context: the notes were cut short")
        return ""
      if (text := visible(reply.text)) and (not reply.calls or len(text) >= NOTES_LEAST):
        return text + ("\n[the notes were cut off at the output limit]" if reply.finish == "length" else "")
      await self.session.log("context: the notes came back empty" if not text else "context: a tool call came back, not the notes")
      if apart:
        return ""
      self.notes_apart = True

  def cut_unread(self) -> bool:
    """Truncates unread tool results as a last resort when context is full.

    Clips each unread tool output exceeding `2 * UNREAD_KEEP` to an equal share
    of the remaining context window (or halves it when the window size is
    unknown).

    Returns:
      `True` if at least one unread tool result was shortened, else `False`.
    """
    unread = [m for m in self.unread() if len(m["content"]) > 2 * UNREAD_KEEP]
    if not unread:
      return False
    share = None
    if self.context_window:
      rest = (
          self.estimate_prompt_tokens()
          - sum(len(m["content"]) for m in unread) // 4
      )
      share = (self.compact_at() - rest) * 4 // len(unread)
    for m in unread:
      size = len(m["content"])
      # a share within 100 characters of the size would barely shrink it
      keep = size // 2 if share is None or share >= size - 100 else share
      m["content"] = clip(m["content"], max(UNREAD_KEEP, keep))
    self.prompt_tokens = self.estimate_prompt_tokens()
    return True


async def solve(session: taskbridge.Session) -> str:
  """Runs `Agent` on `session` and returns the final answer.

  Args:
    session: Active task session.

  Returns:
    The final summary string returned by the agent.
  """
  print(
      f"task: workdir {session.workdir}, model {MODEL},"
      f" {len(session.mcp_servers)} MCP server(s)",
      file=sys.stderr,
  )
  # D3: three separate lines. The kit's own deadline (hard) is kept apart, our
  # cap (soft) only shortens session.deadline, and a kit cancel stops it all.
  session.hard_deadline = session.deadline
  if session.deadline is not None:
    session.deadline = min(session.deadline, time.monotonic() + TIME_CAP_SEC)
  else:
    session.deadline = time.monotonic() + TIME_CAP_SEC
  _TRACE.update(start=time.monotonic(), seat="scope")
  trace("start", model=MODEL, budget_s=session.time_left(), time_cap_s=TIME_CAP_SEC,
        hard_s=None if session.hard_deadline is None else round(session.hard_deadline - time.monotonic()),
        workdir=session.workdir, effort=EFFORT, evidence=EVIDENCE_MODE, input=INPUT_POLICY, review=REVIEW_MODE,
        compact_at=COMPACT_AT_TOKENS, opening=OPENING_PACK, pictures=VIEW_IMAGES, tokens_cap=TOKENS_CAP)
  try:
    answer = await Agent(session).run()
  except BaseException as exc:
    trace("end", error=clipped(f"{type(exc).__name__}: {exc}", 400))
    raise
  trace("end", answer_chars=len(answer or ""))
  return answer


if __name__ == "__main__":
  taskbridge.run(solve)
