# Copyright 2026 Google LLC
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
#
# Modified in 2026 for the asomatic-forge entry: role prompts adapted from a
# 14-role engineering review team, discipline routing, the task's MCP tools
# (adapted from the custom-openai sample), and tagged verifier findings. The
# unmodified original is sample_submissions/plan-verify in google-research/ple.

"""asomatic-forge: a plan-work-verify harness that carries a 14-role team.

Each task runs through three seats, each a separate conversation with the same
declared model:

1. Planner (project lead and document control): registers the documents and
   their revisions, the deliverables, HARD and SOFT requirements, interfaces
   between disciplines and data gaps with stated assumptions, and ends with
   the disciplines that govern the work.
2. Worker (the discipline engineers, with the team's notes on cost,
   specifications, tests and codes): produces the deliverables; its answer
   becomes the final message.
3. Verifier (the independent reviewers): starts a fresh conversation with only
   the task, the plan and the worker's summary, and replies PASS or a list of
   gaps tagged [HOLD], [NEED_INFO] or [REVIEW]. The gaps go back to the worker
   for up to `MAX_FIX_ROUNDS` fix rounds while sufficient time remains.

All three seats get the task's own MCP tools (documents, spreadsheets, email,
CAD) when the task has them; the planner and the verifier get only those that
do not appear to change anything, and are told not to modify any file.
"""

import asyncio
import contextvars
import json
import os
import re
import shlex
import time

import openai
import taskbridge

MODEL = os.environ["MODEL_NAME"]
# The model's highest reasoning level: max for Claude, GLM, GPT-6 and
# DeepSeek-V4, high for the others (Gemini refuses max). REASONING_EFFORT
# overrides it; REASONING_EFFORT=off leaves the field out of each request, for
# a model or server that does not take it.
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
EFFORT = os.environ.get("REASONING_EFFORT") or (
    "max" if any(m in MODEL.lower() for m in MAX_EFFORT_MODELS) else "high"
)
REASONING = {} if EFFORT == "off" else {"reasoning_effort": EFFORT}
# a fix round wraps up this long before the time limit, and a wrap-up call may
# take as long
WRAP_UP_SEC = 240
WRAP_UP = {
    "role": "user",
    "content": "Time is up for this step. Stop and reply with your answer.",
}
# a longer tool result loses its middle; lower it for a small context window
RESULT_CHARS = int(os.environ.get("RESULT_CHARS", "20000"))
# Seconds between retries once the SDK's own quick retries are exhausted.
RETRY_WAITS = (5, 15, 30, 60, 120)
# How endpoints word a 400 saying the conversation no longer fits the context
# window: Claude, OpenAI and vLLM, Gemini, xAI.
CONTEXT_FULL = re.compile(
    r"context.?(length|window)|prompt is too long|maximum prompt length"
    r"|exceed[^.]{0,40}(token|context)",
    re.I,
)
# Typhoon's API answers any failure inside its model server, a full context
# included, with this 400 alone. The conversation is shortened as for a full
# context; with nothing left to cut, the call is retried as for a server error.
OPAQUE_400 = re.compile(r"error occurred during model processing", re.I)
# OpenRouter holds the largest possible cost of each paid request until a short
# while after it ends, and answers 402 when a new request's hold does not fit in
# the account's in-flight budget (small for new or low-balance accounts). This
# is not a lack of credit: it clears once the holds settle, after the answer's
# Retry-After.
IN_FLIGHT = re.compile(
    r"in_flight_budget_exhausted|openrouter_in_flight_budget"
    r"|given your current in-flight requests",
    re.I,
)
RETRY_AFTER = re.compile(r"retry-after\W{1,6}(\d+)", re.I)
IN_FLIGHT_WAIT = 120  # seconds, when the answer names no Retry-After
# A test run (TIME_CAP_SEC) may stop its clock while it waits out that 402, for
# up to this many seconds in all (unset or 0: waits count against the time
# limit), so that its steps keep the working time they would have on a server
# without the hold. The task's own time limit is never passed.
PAUSE_MAX_SEC = float(os.environ.get("PAUSE_MAX_SEC") or 0)
_PAUSE = {"used": 0.0, "hard": None}  # seconds paused; the task's own deadline
CUT_KEEP = 1000  # characters a tool result keeps once the context is full
# Most servers take any number of messages in a request; Typhoon's API takes
# at most 50. With MAX_MESSAGES set (0: no limit), or once the API names its
# limit, the oldest steps are folded into one note so that a request fits.
MAX_MESSAGES = int(os.environ.get("MAX_MESSAGES", "0"))
TOO_MANY = re.compile(r"at most (\d+) items", re.I)
FOLD_NOTE = (
    "Earlier steps were removed to keep this conversation within the model"
    " API's message limit. What they did (their results are gone; run a tool"
    " again if you need its output):"
)
FOLD_CHARS = 6000  # the note keeps its newest lines within this length
# times in a row an empty or cut-off reply gets a "continue" before the run
# stops
MAX_NUDGES = 3
# lower it for a small context window
MAX_OUTPUT_TOKENS = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
# Claude caches a prompt prefix only when marked with cache_control. Each call
# marks the system prompt and the latest message (using 2 of Claude's 4 cache
# breakpoints) so each turn reads the prior conversation from cache. Other
# providers cache automatically without markers.
CACHE_MARK = "claude" in MODEL.lower()
# A test run can give the harness less time than the task allows, in seconds;
# unset or 0 keeps the task's own limit. The shares below apply to the cap.
TIME_CAP_SEC = float(os.environ.get("TIME_CAP_SEC") or 0)
# PREFLIGHT_NOOP=1 (capacity checks only) connects to the task's MCP apps and
# answers at once, without calling any model.
PREFLIGHT_NOOP = os.environ.get("PREFLIGHT_NOOP") == "1"
# TRACE=1 (test runs only) prints one JSON line per event to the harness's
# output: stages, model calls, tool runs, errors and context changes, so that
# the path a run took can be reviewed afterwards.
TRACE = os.environ.get("TRACE") == "1"
TRACE_CHARS = 1500  # characters of a message or tool result that an event keeps
# the planner wraps up once it has used this share of the task's time
PLAN_SHARE = 0.1
# the worker wraps up when this share is left, to keep time for checking and
# fixing
CHECK_SHARE = 0.25
# a check or a fix round starts only with this long to work before its own
# wrap-up
MIN_STEP_SEC = 120
MAX_FIX_ROUNDS = 2
# The task's MCP tools are offered as functions while their definitions fit in
# this many characters of JSON and MAX_TOOLS functions in all; beyond that,
# through mcp_find and mcp_call.
DIRECT_MCP_CHARS = 40_000
MAX_TOOLS = 128
# First words of MCP tool names that change something. The planner and the
# verifier do not get these tools unless their server marks them read-only.
CHANGING = frozenset(
    "add append apply archive copy create delete draft edit export forward"
    " import insert mark modify move patch post put remove rename reply"
    " replace reset save send set submit update upload write".split()
)
DISCIPLINES = ("structural", "civil", "electrical", "mechanical")
# words on the plan's DISCIPLINES line that name each discipline
DISCIPLINE_WORDS = {
    "structural": ("struct",),
    "civil": ("civil", "geotech", "site", "survey", "drainage"),
    "electrical": ("electr", "power"),
    "mechanical": ("mechan", "hvac", "plumb", "fire", "piping", "thermal"),
}

# The evaluator sets OPENAI_BASE_URL and OPENAI_API_KEY for every model.
# The SDK handles quick retries; recover() handles longer backoffs. Because
# calls are non-streaming, a max-effort response can take over 15 minutes
# before any bytes arrive, so the timeout matches the egress proxy's 30-minute
# idle limit.
client = openai.AsyncOpenAI(max_retries=5, timeout=1800)

# Planner: the team's project lead (AG-ORCH-PM), document control (AG-DCC),
# interface coordination (AG-INT-MEP, AG-BIM-COORD) and code identification
# (AG-COMP-LAW).
PLANNER = """You are the planning lead of an engineering team (structural, civil, electrical and mechanical). \
Another engineer will carry out your plan in a Linux container with no internet access. Inspect the task's files and \
messages with your tools (bash starts in {workdir}), but do not create, change, send or delete anything.{mcp}

Then reply with the plan, under these headings:
1. Documents: every file or message that matters, with its revision, date and status. Where a document exists in \
more than one version, the latest governs unless the task says otherwise; name the superseded ones. List every place \
where documents disagree (values, units, revisions, scope changes in emails) and which one governs.
2. Deliverables: each one with its exact path, its format, and every part the task asks for.
3. Requirements: the codes, standards and editions the files name, and the design criteria. Mark each one HARD \
(safety, feasibility, code limits: must not be violated) or SOFT. Name the objective, if there is one (such as \
lowest cost or life-cycle cost), and where its prices and rates come from.
4. Interfaces: where one discipline's result feeds another (loads to structure, equipment loads to electrical, \
levels and clearances shared between services).
5. Gaps: what is still missing after searching every file and tool, and the conservative assumption to use for each, \
with its basis. Nobody can answer questions during the task, so never plan to stop or wait.
6. Method and checks: how to compute each result, and how to verify it against each HARD requirement.

End with one line per deliverable giving its exact path as the task states it (a folder path ends with /), then one \
line naming the disciplines that govern the work, chosen from structural, civil, electrical and mechanical, for \
example:
DELIVERABLE: /work/output/design_report.docx
DELIVERABLE: /work/output/drawings/
DISCIPLINES: electrical, mechanical"""

# Worker: the discipline engineers (AG-STR, AG-CIV, AG-ENV, AG-ELE, AG-MEC)
# with the team's notes on cost (AG-PLAN-QS), specifications (AG-PROC), tests
# (AG-QA-HSE, AG-CX-TC) and codes (AG-COMP-LAW).
WORKER = """You are an expert engineer on a multidisciplinary team, working on a task in a Linux container with no \
internet access. Your tools act inside it, and bash starts in {workdir}. A plan for the task follows it; use it, and \
correct it where the files show it is wrong.{mcp}

How the team works:
- You produce the deliverables yourself. Nobody can answer questions or approve anything during the task, so a \
question, a hold or a request for more information earns nothing. Where documents conflict, use the governing one \
(normally the latest revision) and say why in the deliverable. Where data is missing after a full search, adopt a \
conservative assumption, state its basis, and carry on.
- Write a complete first draft of every deliverable early, exactly at the path and in the format the task asks, then \
improve it. Files already written still count if time runs out. The harness checks each path on the plan's \
DELIVERABLE lines when your time is up.
- Compute with code, not by hand. Keep units explicit, and convert units only with a stated factor.
- Meet every HARD requirement first. Only then optimize the objective (for example cost), with prices and rates from \
the task's files, never invented ones. Report the margin to each governing limit.
- Make each deliverable stand on its own for review by a licensed engineer: inputs with their sources (file, sheet or \
page, revision), assumptions, method, results, and a clear conclusion or recommendation. Present it as a draft for \
that review, but do not withhold a conclusion.
- Produce office and binary formats (docx, xlsx, pdf, ifc, ...) with code, so they are real files of that format, \
then open each one again to check it.

Notes for this task's disciplines:
{briefs}

When you are done, reply without calling a tool: a short summary of each deliverable and its path, the key results \
and governing checks with their margins, the documents and revisions used, and the main assumptions. That summary is \
graded together with your files."""

# Verifier: the team's independent reviewers (AG-QA-HSE, AG-COMP-LAW,
# AG-CX-TC). It sees only the task, the plan and the worker's summary.
VERIFIER = """You are the independent checker of an engineering team; you did not do this work. You get the task, \
the plan, the engineer's summary of what was delivered, and the harness's own check of the deliverables' paths. Open \
every deliverable with your tools (bash starts in \
{workdir}) and check it against the task and the source documents, but do not create, change, send or delete \
anything.{mcp}

Check, in this order:
1. Each deliverable exists at the exact path, in the asked format, and opens.
2. Every part the task asks for is there.
3. Every HARD requirement: recompute the governing numbers from the source documents and compare each with its \
limit. One violation is enough to fail the item.
4. Inputs come from the governing revision, with units and sources stated.
5. Assumptions have a stated basis, and the conclusion follows from the results.
6. Where there is an objective (such as cost), whether a clearly better compliant option was missed.

Notes for this task's disciplines:
{briefs}

If everything holds, reply with the single word PASS and nothing else. Otherwise reply with a numbered list of the \
gaps, most serious first, each starting with a tag:
[HOLD] a HARD requirement is violated, or a deliverable is missing, unreadable, or at the wrong path or format;
[NEED_INFO] a part the task asks for is missing, or a value has no stated source or assumption;
[REVIEW] a smaller error or an improvement.
Make each gap specific enough to fix: the file, the place in it, what you found, and what it should be."""

# Files a summary names, relative or absolute, by common deliverable extensions
CLAIMED = re.compile(
    r"(?<![\w/.-])((?:/|\.{1,2}/)?[\w.-]+(?:/[\w.-]+)*"
    r"\.(?:zip|docx?|pdf|xlsx?|csv|json|md|txt|py|dxf|dwg|ifc|png|jpe?g|svg|html|xml|ya?ml|tex))"
    r"(?![\w/-])",
    re.I,
)
# The plan's DELIVERABLE lines (cycle AF-PLE-C02, R1): the harness checks these
# paths itself, whatever the summary says
DECLARED = re.compile(r"^\W*DELIVERABLE:\s*(.+?)\s*$", re.M)
MAX_CHECKED = 40  # paths one deliverables check looks at
SAVE_STEP = """The harness cannot find these deliverables, or they are empty:
{missing}
Save each one now at its exact path from the work you have, even if it is not finished; if your summary names a \
file wrongly, correct the summary instead. Then reply with your full summary."""

FIX = """An independent checker opened your files and found these gaps:
{verdict}

Fix every [HOLD] item first, then the [NEED_INFO] items, then [REVIEW] if time allows. Update the files in place, \
open them again to check, then reply with your updated summary."""

MCP_DIRECT = """

The task also offers its own tools for its project applications (the functions named <server>__<tool>). Use them \
to read documents, spreadsheets, email and drawings that are not plain files."""

MCP_CATALOG = """

The task also offers its own tools for its project applications, listed below by server. Call mcp_find to see a \
tool's parameters, then mcp_call to run it.
{catalog}"""

# Discipline notes, from the team's analysis roles: AG-STR, AG-CIV with
# AG-ENV, AG-ELE, and AG-MEC with AG-INT-MEP's routing clearances.
BRIEFS = {
    "structural": (
        "Trace every load from its source document (geotechnical report,"
        " equipment weights, architectural and code loads) to each member."
        " Show the load combinations and the wind, seismic and snow (including"
        " drift) derivations that apply, diaphragm and shear-wall forces,"
        " member and connection checks, and deflection or vibration limits."
        " Check openings and equipment pads against the structure. For"
        " temporary works and construction sequencing, give the loads and"
        " checks for each stage."
    ),
    "civil": (
        "Confirm units, the coordinate system and the vertical datum before"
        " combining survey, grading and foundation data. Check setbacks,"
        " buffers and easements, access, grading and drainage (slopes, invert"
        " levels, capacities), utility connections and earthwork. For"
        " foundations, check bearing and settlement against the stated"
        " criteria. For water, wastewater and stormwater, keep peak rates with"
        " their units and sources; a blank value is unknown, not zero."
    ),
    "electrical": (
        "Match equipment tags across mechanical schedules, load schedules,"
        " single-line diagrams and specifications. Keep kW and kVA apart and"
        " convert only with a stated power factor. Size conductors for"
        " ampacity with every derating that applies (ambient, grouping, duct"
        " bank, conduit fill) and check voltage drop against the stated limit;"
        " check protective devices and short-circuit ratings where given. For"
        " utility interconnection, energization, witness testing and"
        " permission to operate, follow the utility's and the project's"
        " written requirements step by step, and state what is satisfied and"
        " what is outstanding."
    ),
    "mechanical": (
        "Check each piece of equipment by its tag: capacity at the design"
        " condition, clearances and maintenance access, the weight and"
        " vibration passed to structure, and the electrical load passed to"
        " electrical. For piping and hydraulics, check flow, velocity,"
        " pressure drop and pump duty; for cooling, the heat balance and the"
        " control sequence. For routing, keep the required clearances to"
        " structure and other services at a common reference level. For"
        " simulation or test validation, compare model settings and results"
        " with the test data and say, with numbers, whether they are adequate."
    ),
}
# Notes every task gets, from AG-PLAN-QS, AG-PROC, AG-QA-HSE with AG-CX-TC,
# and AG-COMP-LAW.
COMMON = (
    "Cost and quantities: take quantities from drawings, models or schedules,"
    " and prices only from the task's files. Separate confirmed costs from"
    " estimates. For life-cycle cost, state the horizon, discount rate,"
    " escalation and energy prices used.",
    "Specifications and submittals: compare item by item and cite both"
    " documents. A requirement the submittal does not address is not met.",
    "Tests and acceptance: compare each result with its specified criterion,"
    " location by location. Keep test levels in order (factory, installation,"
    " pre-functional, functional, integrated), with their witnesses and hold"
    " points.",
    "Codes: cite codes and clauses from the documents provided and never"
    " invent a clause number. Where a requirement's source is unclear, say so"
    " and apply the more conservative reading.",
)


def tool(name, description, **params):
  """Builds an OpenAI function-tool definition dictionary.

  Args:
    name: Tool function name.
    description: Human-readable tool description.
    **params: Parameter names mapped to their JSON Schema type strings.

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
              "properties": {k: {"type": v} for k, v in params.items()},
              "required": list(params),
          },
      },
  }


TOOLS = [
    tool(
        "bash",
        "Run a bash command (120 s limit) and return its exit code and output.",
        command="string",
    ),
    tool("read_file", "Read a text file.", path="string"),
    tool(
        "write_file",
        "Create or overwrite a file; parent folders are created.",
        path="string",
        content="string",
    ),
]
READ_ONLY = TOOLS[:2]
MCP_TOOLS = [
    tool(
        "mcp_find",
        "Show the description and parameters of the task's own tools that"
        " match a query (a tool name, or words describing what you need).",
        query="string",
    ),
    tool(
        "mcp_call",
        "Run one of the task's own tools, by its listed name, with its"
        " arguments as a JSON object.",
        tool="string",
        arguments="object",
    ),
]


def clip(text):
  """Truncates `text` in the middle if it exceeds `RESULT_CHARS` characters.

  Args:
    text: Tool output string to clip.

  Returns:
    The original string if within `RESULT_CHARS`, or a middle-truncated string.
  """
  if len(text) <= RESULT_CHARS:
    return text
  half = RESULT_CHARS // 2
  return (
      f"{text[:half]}\n[... {len(text) - RESULT_CHARS} characters cut"
      f" ...]\n{text[-half:]}"
  )


def marked(messages):
  """Returns the messages a model call sends.

  For Claude, this is a copy whose system prompt and newest message carry
  `cache_control`. The stored conversation stays as it is, so each turn marks
  its own newest message.

  Args:
    messages: The conversation so far, in OpenAI chat format.

  Returns:
    `messages` itself for other models, or the marked copy for Claude.
  """
  if not CACHE_MARK:
    return messages
  out = list(messages)
  for i in {0, len(out) - 1}:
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
    else:
      out[i] = {**m, "cache_control": {"type": "ephemeral"}}
  return out


class MCPServer(taskbridge.MCPClient):
  """One of the task's MCP servers and the tools it lists."""

  def __init__(self, session, spec):
    super().__init__(session, spec["url"], client="asomatic-forge")
    self.name = str(spec.get("name") or "apps")
    self.tools = []

  async def start(self):
    """Initializes the MCP session and fetches the server's tool list."""
    await self.initialize()
    self.tools = await self.list_tools()

  async def call(self, name, arguments):
    """Calls tool `name` on the server and formats the result as text.

    Args:
      name: The tool's name on this server.
      arguments: The tool's arguments.

    Returns:
      The result as text, prefixed with `error: ` when the tool reports one.
    """
    result = await self.call_tool(name, arguments)
    content = result.get("content")
    parts = []
    for item in content if isinstance(content, list) else []:
      kind = item.get("type") if isinstance(item, dict) else None
      if kind == "text":
        parts.append(str(item.get("text", "")))
      elif kind == "resource":
        parts.append(json.dumps(item.get("resource"))[:RESULT_CHARS])
      elif kind == "resource_link":  # its uri, name and mimeType
        parts.append(json.dumps(item)[:RESULT_CHARS])
      else:
        parts.append(f"[{kind or 'unknown'} content not shown]")
    if not parts and result.get("structuredContent") is not None:
      parts.append(json.dumps(result["structuredContent"]))
    text = "\n".join(parts) or "(no content)"
    return f"error: {text}" if result.get("isError") else text


def unique_name(name, taken):
  """Truncates `name` to 64 characters and appends `_2`, `_3`, ... if taken.

  Args:
    name: Desired function name.
    taken: Collection or mapping of the names already used.

  Returns:
    A unique function name of at most 64 characters.
  """
  candidate, n = name[:64], 1
  while candidate in taken:
    n += 1
    candidate = f"{name[:63 - len(str(n))]}_{n}"
  return candidate


def changes_things(spec):
  """Tells whether an MCP tool appears to change something.

  Trusts the server's `readOnlyHint` and `destructiveHint` annotations when
  given; otherwise judges by the first word of the tool's name.

  Args:
    spec: The tool's definition from the server.

  Returns:
    `True` when the tool should be kept from the planner and the verifier.
  """
  notes = spec.get("annotations")
  notes = notes if isinstance(notes, dict) else {}
  if notes.get("readOnlyHint") is True:
    return False
  if notes.get("readOnlyHint") is False or notes.get("destructiveHint") is True:
    return True
  words = re.findall(
      r"[a-z]+", re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", spec["name"]).lower()
  )
  return bool(words) and words[0] in CHANGING


async def connect_mcp(session):
  """Connects to the task's MCP servers and collects their tools.

  Args:
    session: Active `taskbridge.Session` for the task.

  Returns:
    A dictionary mapping each tool's function name (`<server>__<tool>`) to its
    server and definition; empty when the task has no MCP servers.
  """
  found = {}
  for spec in session.mcp_servers:
    try:
      server = MCPServer(session, spec)
      await server.start()
    except (
        taskbridge.TaskError,
        RuntimeError,
        ValueError,
        KeyError,
        TypeError,
    ) as exc:
      await session.log(f"MCP server {spec.get('name')} unavailable: {exc}")
      continue
    for t in server.tools:
      name = re.sub(r"[^A-Za-z0-9_-]", "_", f"{server.name}__{t['name']}")
      found[unique_name(name, found)] = (server, t)
    await session.log(f"MCP server {server.name}: {len(server.tools)} tools")
  return found


def toolset(base, mcp, read_only):
  """Builds one seat's tools, its open MCP tools, and its prompt note.

  The MCP tools are offered as functions while they are few and small enough;
  otherwise they are listed by name in the prompt and reached through
  `mcp_find` and `mcp_call`.

  Args:
    base: The seat's built-in tool definitions.
    mcp: All of the task's MCP tools, from `connect_mcp`.
    read_only: Whether to leave out tools that appear to change something.

  Returns:
    A tuple of the tool definitions, the MCP tools the seat may call, and the
    text that describes them in the seat's system prompt.
  """
  open_tools = {
      name: entry
      for name, entry in mcp.items()
      if not (read_only and changes_things(entry[1]))
  }
  if not open_tools:
    return list(base), {}, ""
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
      for name, (_, t) in open_tools.items()
  ]
  if (
      len(json.dumps(functions)) <= DIRECT_MCP_CHARS
      and len(base) + len(functions) <= MAX_TOOLS
  ):
    return list(base) + functions, open_tools, MCP_DIRECT
  servers = {}
  for name, (server, _) in open_tools.items():
    servers.setdefault(server.name, []).append(name)
  catalog = "\n".join(f"{s}: {', '.join(n)}" for s, n in servers.items())
  return (
      list(base) + MCP_TOOLS,
      open_tools,
      MCP_CATALOG.format(catalog=catalog),
  )


def find_mcp(mcp, query):
  """Describes the MCP tools in `mcp` that best match `query`.

  Args:
    mcp: The MCP tools the seat may call, by function name.
    query: A tool name, or words describing the tool.

  Returns:
    The descriptions and parameter schemas of up to eight matching tools, as
    many as fit in `RESULT_CHARS` (always at least one).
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
      for item in sorted(mcp.items(), key=score, reverse=True)[:8]
      if score(item) > 0
  ]
  if not best:
    return (
        f"no tool matches {query!r}; the names are listed in your"
        " instructions"
    )
  found, size = [], 0
  for name, (_, t) in best:
    entry = (
        f"{name}: {(t.get('description') or '')[:400]}\nparameters:"
        f" {json.dumps(t.get('inputSchema') or {})}"
    )
    if found and size + len(entry) > RESULT_CHARS:
      break
    found.append(entry)
    size += len(entry) + 2
  return "\n\n".join(found)


_SEAT = contextvars.ContextVar("seat", default="-")  # the seat being traced
_TRACE_START = [time.monotonic()]  # reset when a task starts


def clipped(value, limit=TRACE_CHARS):
  """Returns `value` as text, cut to `limit` characters with a count of the rest."""
  if isinstance(value, str):
    text = value
  else:
    text = json.dumps(value, ensure_ascii=False, default=str)
  return text if len(text) <= limit else f"{text[:limit]}...[{len(text) - limit} more]"


def trace(event, **fields):
  """Prints one trace event as a JSON line when TRACE=1; never raises."""
  if not TRACE:
    return
  try:
    record = {
        "ev": event,
        "t": round(time.monotonic() - _TRACE_START[0], 2),
        "seat": _SEAT.get(),
        **fields,
    }
    print("TRACE " + json.dumps(record, ensure_ascii=False, default=str), flush=True)
  except Exception:  # a trace must never stop a run
    pass


async def run_tool(session, fn, mcp):
  """Executes a single tool call in the task container and returns its output.

  Rewrites `fn["arguments"]` as canonical JSON (or `"{}"` if invalid) so the
  conversation history remains valid for strict endpoints. Any tool failure is
  returned as an error string for the model.

  Args:
    session: Active `taskbridge.Session` connected to the task container.
    fn: Function-call dictionary containing `name` and `arguments`.
    mcp: The MCP tools this seat may call, by function name.

  Returns:
    The clipped tool output or error string to send back to the model.
  """
  name = fn["name"]
  try:
    args = json.loads(fn["arguments"] or "{}")
    if not isinstance(args, dict):
      raise TypeError("not a JSON object")
    fn["arguments"] = json.dumps(args, allow_nan=False)
  except (TypeError, ValueError) as exc:
    fn["arguments"] = "{}"
    return (
        f"error: the arguments are not a JSON object ({exc}); send the call"
        " again"
    )
  try:
    if name == "mcp_call":
      name, args = str(args.get("tool", "")), args.get("arguments") or {}
      if isinstance(args, str):
        args = json.loads(args)
      if not isinstance(args, dict):
        return "error: mcp_call takes the tool's arguments as a JSON object"
      if name not in mcp:
        return f"error: no tool named {name!r} is open to you; use mcp_find"
    if name in mcp:
      server, t = mcp[name]
      return clip(await server.call(t["name"], args))
    if name == "mcp_find":
      return find_mcp(mcp, str(args.get("query", "")))
    if name == "bash":
      result = await session.exec(args["command"])
      return clip(f"exit code {result['exit_code']}\n{result['output']}")
    if name == "read_file":
      return clip(
          (await session.read_file(args["path"])).decode("utf-8", "replace")
      )
    if name == "write_file":
      return (
          f"wrote {await session.write_file(args['path'], args['content'])}"
          f" bytes to {args['path']}"
      )
    return f"error: there is no tool named {name}"
  # ValueError: content with an unpaired surrogate, or bad JSON arguments;
  # RuntimeError: an MCP server's error
  except (taskbridge.TaskError, KeyError, ValueError, RuntimeError) as exc:
    return f"error: {type(exc).__name__}: {exc}"


async def check_deliverables(session, declared, summary, at):
  """Checks the declared deliverables and the files `summary` names in the container.

  Absolute paths are tested as given; relative ones are looked for under the
  working directory, at any depth, since a summary may name them from a task
  folder. A folder counts as present when it holds a non-empty file.

  Args:
    session: Active `taskbridge.Session` for the task.
    declared: Paths from the plan's DELIVERABLE lines.
    summary: The worker's latest summary.
    at: The moment of the check, for the trace.

  Returns:
    `(state, path, detail)` for each path, declared ones first; the state is
    "present", "empty" or "missing".
  """
  named = [m.group(1) for m in CLAIMED.finditer(summary or "")]
  paths = list(dict.fromkeys([*declared, *named]))[:MAX_CHECKED]
  if not paths:
    return []
  lines = []
  for path in paths:
    quoted = shlex.quote(path)
    if path.startswith("/"):
      find = f'f={quoted}; [ -e "$f" ] || f='
    else:
      pattern = shlex.quote("*/" + path.lstrip("./").rstrip("/"))
      find = f"f=$(find . -maxdepth 8 -path {pattern} 2>/dev/null | head -n 1)"
    lines.append(
        f'{find}; if [ -z "$f" ]; then s=missing; d=-; elif [ -d "$f" ]; then'
        f' n=$(find "$f" -type f -size +0 2>/dev/null | wc -l);'
        f' if [ "$n" -gt 0 ]; then s=present; else s=empty; fi; d="$n files";'
        f' elif [ -s "$f" ]; then s=present; d="$(stat -c %s "$f") bytes";'
        f" else s=empty; d='0 bytes'; fi; printf '%s\\t%s\\t%s\\n' \"$s\" {quoted} \"$d\""
    )
  out = await run_tool(
      session, {"name": "bash", "arguments": json.dumps({"command": "\n".join(lines)})}, {}
  )
  found = {}
  for line in str(out).splitlines():
    parts = line.split("\t")
    if len(parts) == 3 and parts[1] in paths:
      found[parts[1]] = (parts[0], parts[2])
  items = []
  for path in paths:
    state, detail = found.get(path, ("missing", "-"))
    items.append((state, path, detail))
  trace("deliverables", at=at, declared=len(declared), items=[list(i) for i in items])
  return items


def listing_block(items):
  """Formats a deliverables check for the verifier and for the answer."""
  if not items:
    return ""
  return "## Deliverables as the harness found them\n" + "\n".join(
      f"- {p}: {s}" + ("" if d == "-" else f" ({d})") for s, p, d in items
  )


async def recover(session, messages, exc, waits, until):
  """Handles a failed model call and returns whether to retry.

  On a 400 context-overflow error, shortens the oldest tool results. On a rate
  limit, server error, or connection drop, sleeps for the next interval in
  `RETRY_WAITS` (capped at the step's wrap-up deadline). `OPAQUE_400` gets both,
  shortening first. OpenRouter's in-flight 402 (`IN_FLIGHT`) waits for its
  Retry-After, however often it comes. A test run with `PAUSE_MAX_SEC` stops
  its clock during in-flight and rate-limit waits (`pause`). Errors are logged
  rather than added to the conversation, and an error that ends the step is
  logged with the conversation's size.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: The conversation, shortened in place when the context is full.
    exc: The `openai.APIError` the call raised.
    waits: Iterator over the remaining intervals in `RETRY_WAITS`.
    until: Seconds before the time limit at which the step wraps up.

  Returns:
    `True` to retry the call, `False` to re-raise.
  """
  global MAX_MESSAGES
  status = getattr(exc, "status_code", None)  # None: no HTTP answer
  message = str(exc)
  if status == 402 and IN_FLIGHT.search(message):
    found = RETRY_AFTER.search(message)
    wait = float(found.group(1)) if found else IN_FLIGHT_WAIT
    paused = pause(session, wait)
    left = session.time_left()
    if not paused and left is not None and left > until:
      wait = min(wait, left - until)
    trace("throttle", status=402, wait_s=round(wait), paused=paused,
          paused_total_s=round(_PAUSE["used"]))
    await session.log(
        f"the model API's in-flight budget is full; again in {wait:.0f} s"
        + (" (the test run's clock is stopped meanwhile)" if paused else "")
    )
    await asyncio.sleep(wait)
    return True
  if status in (403, 429) and (
      "generate_content_free_tier_requests" in message
      or "GenerateRequestsPerDayPerProjectPerModel-FreeTier" in message
  ):
    # A daily cap will not clear during a short retry backoff.
    return await give_up(session, messages, message)
  cap = TOO_MANY.search(message) if status == 422 and "messages" in message else None
  if cap:  # the API names its message limit
    limit = max(4, int(cap.group(1)) - 2)
    if MAX_MESSAGES <= 0 or MAX_MESSAGES > limit:
      MAX_MESSAGES = limit
    if fold(messages):
      await session.log(f"the API takes at most {cap.group(1)} messages: folded old steps")
      return True
    return await give_up(session, messages, message)
  opaque = status == 400 and bool(OPAQUE_400.search(message))
  if status == 400 and (opaque or CONTEXT_FULL.search(message)):
    if await shorten(session, messages):
      return True
    if not opaque:
      return await give_up(session, messages, message)
  wait = next(waits, None)
  if wait is None or not (
      opaque or status is None or status in (408, 409, 429) or status >= 500
  ):
    return await give_up(session, messages, message)
  # a rate limit is the test server's, not the task's: a test run may stop
  # its clock meanwhile, as for the in-flight budget
  paused = status == 429 and pause(session, wait)
  left = session.time_left()
  if not paused and left is not None and left > until:
    wait = min(wait, left - until)
  if paused:
    trace("throttle", status=429, wait_s=round(wait), paused=True,
          paused_total_s=round(_PAUSE["used"]))
  await session.log(
      f"model call failed ({str(exc)[:200]}); again in {wait:.0f} s"
      + (" (the test run's clock is stopped meanwhile)" if paused else "")
  )
  await asyncio.sleep(wait)
  return True


def pause(session, wait):
  """Moves a test run's deadline `wait` seconds later, if `PAUSE_MAX_SEC` allows.

  Args:
    session: Active `taskbridge.Session` for the task.
    wait: Seconds the run is about to wait for the model API.

  Returns:
    Whether the deadline moved, so that the wait does not count.
  """
  if TIME_CAP_SEC <= 0 or PAUSE_MAX_SEC <= 0 or session.deadline is None:
    return False
  later = session.deadline + wait
  if _PAUSE["used"] + wait > PAUSE_MAX_SEC or (
      _PAUSE["hard"] is not None and later > _PAUSE["hard"]
  ):
    return False
  session.deadline = later
  _PAUSE["used"] += wait
  return True


async def give_up(session, messages, message):
  """Logs a model error that ends the step, and returns `False`.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: The conversation the failed call sent.
    message: The error's text.

  Returns:
    `False`, for `recover` to return.
  """
  size = sum(len(json.dumps(m, ensure_ascii=False, default=str)) for m in messages)
  await session.log(
      f"model call failed for good ({message[:300]}); the conversation has"
      f" {len(messages)} messages, {size} characters"
  )
  return False


def one_line(text, limit):
  """Returns `text` on one line, cut to `limit` characters."""
  text = " ".join(str(text).split())
  return text if len(text) <= limit else text[: limit - 3] + "..."


def describe(message):
  """Returns the note lines that stand for a folded message."""
  role = message.get("role")
  if role == "tool":
    return []
  content = message.get("content") or ""
  if not isinstance(content, str):  # a list of content parts
    content = " ".join(
        str(part.get("text", "")) for part in content if isinstance(part, dict)
    )
  if role != "assistant":
    return [f"- message: {one_line(content, 200)}"] if content.strip() else []
  lines = [f"- you wrote: {one_line(content, 300)}"] if content.strip() else []
  for call in message.get("tool_calls") or []:
    fn = call.get("function") or {}
    lines.append(
        f"- you called {fn.get('name')} {one_line(fn.get('arguments') or '', 200)}"
    )
  return lines


def fold(messages):
  """Folds the oldest steps into one note while `messages` is over the limit.

  Keeps the system prompt, the first user message and the latest step. A step
  is an assistant turn with the tool results that answer it, or one other
  message. The note is a user message right after the first one, and lists
  the removed calls and replies.

  Args:
    messages: The conversation, modified in place.

  Returns:
    How many messages were removed.
  """
  if MAX_MESSAGES <= 0 or len(messages) <= MAX_MESSAGES:
    return 0
  start, lines = 2, []
  if len(messages) > 2 and str(messages[2].get("content") or "").startswith(
      FOLD_NOTE
  ):
    start, lines = 3, messages[2]["content"][len(FOLD_NOTE) :].split("\n")[1:]
  steps, n = [], start
  while n < len(messages):
    end = n + 1
    if messages[n].get("role") == "assistant" and messages[n].get("tool_calls"):
      while end < len(messages) and messages[end].get("role") == "tool":
        end += 1
    steps.append((n, end))
    n = end
  target = MAX_MESSAGES if start == 3 else MAX_MESSAGES - 1  # room for the note
  cut = start
  for first, end in steps[:-1]:  # the latest step stays
    if len(messages) - (cut - start) <= target:
      break
    for message in messages[first:end]:
      lines.extend(describe(message))
    cut = end
  if cut == start:
    return 0
  body = "\n".join(lines)
  if len(body) > FOLD_CHARS:
    body = "- ...\n" + body[-FOLD_CHARS:].split("\n", 1)[-1]
  del messages[start:cut]
  note = {"role": "user", "content": f"{FOLD_NOTE}\n{body}"}
  if start == 3:
    messages[2] = note
  else:
    messages.insert(2, note)
  return cut - start


async def shorten(session, messages):
  """Truncates the older half of long tool results to `CUT_KEEP` characters.

  Repeated calls truncate progressively newer results. Claude's thinking blocks
  are kept intact because each block's signature is self-contained and Claude
  rejects tool loops if the latest assistant turn loses its thinking block.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: The conversation, modified in place.

  Returns:
    Whether any tool result was truncated.
  """
  long = [
      n
      for n, m in enumerate(messages)
      if m["role"] == "tool" and len(m["content"]) > 2 * CUT_KEEP
  ]
  if not long:
    return False
  cut = long[: max(1, len(long) // 2)]
  for n in cut:
    messages[n]["content"] = (
        messages[n]["content"][:CUT_KEEP]
        + "\n[... cut to save context; run the tool again if needed]"
    )
  await session.log(f"context full: cut {len(cut)} old tool results")
  trace("shorten", cut=len(cut))
  return True


def conversation(system, session, prompt, **fields):
  """Creates the initial `[system, user]` message list for a seat.

  Args:
    system: System prompt template containing `{workdir}` and any `fields`.
    session: Active `taskbridge.Session` providing `workdir`.
    prompt: Initial user message content.
    **fields: Other values the template names, such as `mcp` and `briefs`.

  Returns:
    A two-element list of OpenAI chat message dictionaries.
  """
  return [
      {
          "role": "system",
          "content": system.format(workdir=session.workdir, **fields),
      },
      {"role": "user", "content": prompt},
  ]


async def agent(session, messages, tools, until, final=False, mcp=None):
  """Runs the tool-calling loop on `messages` until the model answers.

  Prompts the model to wrap up immediately once fewer than `until` seconds
  remain on the task clock. When `final` is `True`, updates
  `session.final_message` with each non-empty response.

  Args:
    session: Active `taskbridge.Session` for the task.
    messages: Mutable conversation history list.
    tools: List of OpenAI tool definitions available to this seat.
    until: Remaining task time threshold (in seconds) at which this step wraps
      up.
    final: Whether to record responses in `session.final_message`.
    mcp: The MCP tools this seat may call, by function name.

  Returns:
    The final text response produced by this agent step.
  """
  mcp = mcp or {}
  # head: the start of an answer cut off at the output limit
  nudges, head, waits, step = 0, "", iter(RETRY_WAITS), 0
  while True:
    left = session.time_left()  # None when the task has no time limit
    wrap_up = left is not None and left < until
    if wrap_up and messages[-1:] != [WRAP_UP]:  # asked once, also on a retry
      messages.append(dict(WRAP_UP))
      trace("wrap_up", left_s=round(left))
    # A call still running when the wrap-up starts is stopped. The wrap-up call
    # itself gets at most WRAP_UP_SEC and stops at the time limit; if it takes
    # longer, the step returns head, its answer so far.
    if left is None:
      timeout = None
    elif wrap_up:
      timeout = min(WRAP_UP_SEC, left)
    else:
      timeout = left - until
    removed = fold(messages)
    if removed:
      trace("fold", removed=removed, messages=len(messages))
      await session.log(f"folded old steps to stay within {MAX_MESSAGES} messages")
    step, began = step + 1, time.monotonic()
    try:
      reply = await asyncio.wait_for(
          client.chat.completions.create(
              model=MODEL,
              messages=marked(messages),
              tools=tools,
              tool_choice="none" if wrap_up else "auto",
              **REASONING,
              max_completion_tokens=MAX_OUTPUT_TOKENS,
          ),
          timeout,
      )
    except asyncio.TimeoutError:
      trace("timeout", step=step, wrap_up=wrap_up)
      if wrap_up:
        return head
      continue
    except openai.APIError as exc:
      trace("error", step=step, status=getattr(exc, "status_code", None),
            message=clipped(str(exc), 400))
      if await recover(session, messages, exc, waits, until):
        trace("retry", step=step)
        continue
      trace("gave_up", step=step)
      raise
    waits = iter(RETRY_WAITS)
    if reply.usage:
      details = getattr(reply.usage, "prompt_tokens_details", None)
      await session.usage(
          MODEL,
          reply.usage.prompt_tokens,
          reply.usage.completion_tokens,
          getattr(details, "cached_tokens", 0) or 0,
      )
    message, cut = (
        reply.choices[0].message,
        reply.choices[0].finish_reason == "length",
    )
    if TRACE:
      usage = reply.usage
      details = getattr(usage, "prompt_tokens_details", None) if usage else None
      trace(
          "call",
          step=step,
          dur_s=round(time.monotonic() - began, 2),
          messages=len(messages),
          chars=sum(len(json.dumps(m, ensure_ascii=False, default=str)) for m in messages),
          prompt_tokens=getattr(usage, "prompt_tokens", None),
          completion_tokens=getattr(usage, "completion_tokens", None),
          cached_tokens=getattr(details, "cached_tokens", None),
          finish=reply.choices[0].finish_reason,
          wrap_up=wrap_up,
          content=clipped(message.content or ""),
          tool_calls=[
              {"name": c.function.name, "args": clipped(c.function.arguments or "", 400)}
              for c in message.tool_calls or []
          ],
      )
    text = head + (message.content or "")
    if final and text:
      session.final_message = text
    # sent back as returned: Gemini refuses a tool call without its thought
    # signature
    turn = message.model_dump(exclude_none=True)
    if wrap_up or not message.tool_calls:
      turn.pop("tool_calls", None)  # calls made at the wrap-up are not run
      if message.content:
        # a fix round, or the request to go on after a cut-off reply, continues
        # from this answer
        messages.append(turn)
      if wrap_up or (message.content and not cut) or nudges == MAX_NUDGES:
        return text
      nudges, head = nudges + 1, text
      trace("nudge", step=step, cut=cut)
      messages.append({
          "role": "user",
          "content": (
              "Your reply was cut off; continue where it stopped."
              if cut
              else "Continue, and finish with your answer."
          ),
      })
      continue
    nudges, head = 0, ""
    messages.append(turn)
    for call in turn["tool_calls"]:
      await session.log(
          f"{call['function']['name']} {call['function']['arguments'][:200]}"
      )
      started = time.monotonic()
      content = await run_tool(session, call["function"], mcp)
      trace(
          "tool",
          step=step,
          name=call["function"]["name"],
          args=clipped(call["function"]["arguments"] or "", 400),
          dur_s=round(time.monotonic() - started, 2),
          result_chars=len(content),
          result=clipped(content, 800),
      )
      messages.append(
          {"role": "tool", "tool_call_id": call["id"], "content": content}
      )
    if left is not None:
      messages[-1]["content"] += (
          f"\n[{int((session.time_left() - until) // 60)} minutes left for this"
          " step]"
      )


def disciplines(plan):
  """Reads the disciplines from the plan's last DISCIPLINES line.

  Args:
    plan: The planner's reply.

  Returns:
    The disciplines named there, in a fixed order, or all four when the line
    is missing or names none of them.
  """
  lines = re.findall(r"^\W*DISCIPLINES?\b[^:\n]*:(.*)$", plan or "", re.I | re.M)
  text = lines[-1].lower() if lines else ""
  named = [d for d in DISCIPLINES if any(w in text for w in DISCIPLINE_WORDS[d])]
  return named or list(DISCIPLINES)


def briefs(names):
  """Lists the notes for the disciplines in `names` and the team's common notes.

  Args:
    names: Disciplines from `disciplines`.

  Returns:
    The notes as a bulleted list.
  """
  return "\n".join(
      [f"- {d.capitalize()}: {BRIEFS[d]}" for d in names]
      + [f"- {note}" for note in COMMON]
  )


def passed(verdict):
  """Tells whether the verifier named no gaps.

  Args:
    verdict: The verifier's reply.

  Returns:
    `True` for PASS alone in any letter case (Markdown emphasis and a full stop
    aside), or for an empty reply.
  """
  return verdict.strip("*_. \r\n\t").upper() in ("", "PASS")


async def solve(session):
  """Runs the team on `session`, tracing the task's start and end (TRACE=1).

  Args:
    session: Active `taskbridge.Session` for the task.

  Returns:
    The final summary message from the worker.
  """
  _TRACE_START[0] = time.monotonic()
  _SEAT.set("-")
  try:
    answer = await run_team(session)
  except BaseException as exc:
    trace("end", error=clipped(f"{type(exc).__name__}: {exc}", 400))
    raise
  trace("end", answer_chars=len(answer or ""))
  return answer


async def run_team(session):
  """Executes the planner, worker, and verifier loop for `session`.

  Args:
    session: Active `taskbridge.Session` for the task.

  Returns:
    The final summary message from the worker.
  """
  if PREFLIGHT_NOOP:
    mcp = await connect_mcp(session)
    await session.log(f"preflight: no model calls; {len(mcp)} MCP tools offered")
    return "Preflight run for capacity checks: no work was done."
  _PAUSE["used"], _PAUSE["hard"] = 0.0, session.deadline
  if TIME_CAP_SEC > 0:  # every later time_left() counts down to the cap
    cap = time.monotonic() + TIME_CAP_SEC
    session.deadline = cap if session.deadline is None else min(session.deadline, cap)
  total = session.time_left()
  trace("start", model=MODEL, budget_s=total, time_cap_s=TIME_CAP_SEC, workdir=session.workdir,
        max_output_tokens=MAX_OUTPUT_TOKENS, result_chars=RESULT_CHARS,
        max_messages=MAX_MESSAGES, effort=EFFORT, pause_max_s=PAUSE_MAX_SEC)

  def until(share):
    """Computes the remaining seconds when `share` of total task time is left.

    Args:
      share: Fraction of total task time remaining (`0.0` to `1.0`).

    Returns:
      Remaining seconds threshold, or `0` if the task has no time limit.
    """
    return 0 if total is None else total * share

  # In a short budget the fixed step minimum and wrap-up allowance shrink to
  # 5 % of it each, so that the check still follows the work (cycle AF-PLE-C01,
  # R2: at 1,200 s a 41 s wrap-up left 258 s, below the 270 s the check needed).
  min_step = MIN_STEP_SEC if total is None else min(MIN_STEP_SEC, 0.05 * total)
  reserve = 0 if total is None else min(WRAP_UP_SEC, 0.05 * total)
  # R2 (cycle AF-PLE-C02): times counted back from the check. The check needs
  # check_start seconds left to begin; a save step wraps up a wrap-up allowance
  # before that; the worker wraps up early enough to leave a save step one step
  # and its wrap-up. A fix round, like the wrap-up, scales with the budget.
  check_start = until(CHECK_SHARE / 2) + min_step
  save_until = check_start + reserve
  work_until = max(until(CHECK_SHARE) + reserve, save_until + min_step + reserve)
  fix_until = WRAP_UP_SEC if total is None else reserve

  def time_for(wrap_up):
    """Checks whether at least the step minimum remains before `wrap_up`.

    Args:
      wrap_up: Remaining seconds threshold at which the next step wraps up.

    Returns:
      `True` if there is no deadline or at least `min_step` before `wrap_up`.
    """
    left = session.time_left()
    return left is None or left - wrap_up >= min_step

  task = session.instruction
  mcp = await connect_mcp(session)
  look_tools, look_mcp, look_note = toolset(READ_ONLY, mcp, read_only=True)
  work_tools, work_mcp, work_note = toolset(TOOLS, mcp, read_only=False)
  _SEAT.set("planner")
  trace("stage", mcp_tools=len(mcp))
  plan = await agent(
      session,
      conversation(PLANNER, session, task, mcp=look_note),
      look_tools,
      until(1 - PLAN_SHARE),
      mcp=look_mcp,
  )
  await session.log(f"plan: {plan[:1000]}")
  named = disciplines(plan)
  notes = briefs(named)
  await session.log(f"disciplines: {', '.join(named)}")
  trace("plan", chars=len(plan or ""), disciplines=named, text=clipped(plan or ""))
  _SEAT.set("worker")
  trace("stage")
  work = conversation(
      WORKER,
      session,
      f"{task}\n\n## Plan\n{plan}",
      mcp=work_note,
      briefs=notes,
  )
  declared = [p.strip("*`'\" ") for p in DECLARED.findall(plan or "")]
  declared = list(dict.fromkeys(p for p in declared if p))[:MAX_CHECKED]
  # the worker wraps up early enough that its last call leaves a save step and
  # the check their time
  summary = await agent(
      session, work, work_tools, work_until, final=True, mcp=work_mcp
  )
  trace("summary", chars=len(summary or ""), text=clipped(summary or ""))
  # R1: the harness checks the plan's declared deliverables and the files the
  # summary names itself, even when the summary is empty, and gives the worker
  # one save step for any that are missing
  items = await check_deliverables(session, declared, summary, "worker")
  missing = [p for s, p, _ in items if s != "present"]
  left = session.time_left()
  if missing and (left is None or left - save_until >= min_step / 2):
    work.append({"role": "user", "content": SAVE_STEP.format(
        missing="\n".join(f"- {p}" for p in missing))})
    _SEAT.set("fixer")
    trace("stage", round=0)
    # at most a step and a wrap-up allowance, and never into the check's time
    save_at = save_until if left is None else max(save_until, left - min_step - reserve)
    summary = (
        await agent(session, work, work_tools, save_at, final=True, mcp=work_mcp)
        or summary
    )
    trace("summary", round=0, chars=len(summary or ""), text=clipped(summary or ""))
    items = await check_deliverables(session, declared, summary, "save")
    missing = [p for s, p, _ in items if s != "present"]
  for check in range(1, MAX_FIX_ROUNDS + 1):
    check_until = until(CHECK_SHARE / 2)
    if not time_for(check_until):
      left = session.time_left()
      # R2: while a deliverable is missing the check is not skipped; it gets a
      # short look if half a step still fits before the deadline
      if not missing or left is None or left <= min_step / 2:
        trace("skip_check", round=check, left_s=left, missing=len(missing))
        break
      check_until = left - min_step / 2
    _SEAT.set("verifier")
    trace("stage", round=check)
    review = (
        f"## Task\n{task}\n\n## Plan\n{plan}\n\n## The engineer's"
        f" summary\n{summary}"
    )
    if items:
      review += "\n\n" + listing_block(items)
    verdict = await agent(
        session,
        conversation(VERIFIER, session, review, mcp=look_note, briefs=notes),
        look_tools,
        check_until,
        mcp=look_mcp,
    )
    await session.log(f"verifier: {verdict[:1000]}")
    trace("verdict", round=check, passed=passed(verdict), text=clipped(verdict))
    if passed(verdict) or not time_for(fix_until):
      break
    work.append({"role": "user", "content": FIX.format(verdict=verdict)})
    _SEAT.set("fixer")
    trace("stage", round=check)
    summary = (
        await agent(
            session, work, work_tools, fix_until, final=True, mcp=work_mcp
        )
        or summary
    )
    trace("summary", round=check, chars=len(summary or ""), text=clipped(summary or ""))
    items = await check_deliverables(session, declared, summary, f"fix {check}")
    missing = [p for s, p, _ in items if s != "present"]
  answer = summary or session.final_message or ""
  # R1: the answer carries the harness's own listing of the deliverables as
  # they are at the end
  left = session.time_left()
  if items and (left is None or left > 1):
    items = await check_deliverables(session, declared, answer, "end")
  block = listing_block(items)
  return f"{answer.rstrip()}\n\n{block}" if answer and block else answer or block


if __name__ == "__main__":
  taskbridge.run(solve)
