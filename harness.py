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
works in the task container through four built-in tools (`bash`, `read_file`,
`write_file`, `edit_file`) plus the task's own MCP tools, and finishes when it
provides a complete answer without calling a tool. That answer becomes the final
message. Calls go to the Chat Completions API, or to the Responses API for
OpenAI's GPT-6 models (`RESPONSES_MODELS`).

Optional environment variables: `MAX_OUTPUT_TOKENS` (default `32000`),
`COMPACT_AT_TOKENS` (default `150000`), and `REASONING_EFFORT` (default `max`
for Claude, GLM, GPT-6 and DeepSeek-V4, `high` for other models).
"""

from __future__ import annotations

import asyncio
import json
import os
import posixpath
import re
import secrets
import shlex
import sys
import time
import types
from typing import Any

import openai
import forge
import taskbridge

MODEL = os.environ.get("MODEL_NAME", "")
# The model's highest reasoning level: max for Claude, GLM, GPT-6 and
# DeepSeek-V4, high for the others (Gemini refuses max). REASONING_EFFORT
# overrides it.
MAX_EFFORT_MODELS = ("claude", "glm", "gpt-6", "deepseek-v4")
# Set explicitly: the gateway's default is the model's highest level, which costs
# the most. The fresh-context reviewer uses REVIEW_EFFORT.
EFFORT = os.environ.get("REASONING_EFFORT") or "medium"
REVIEW_EFFORT = os.environ.get("REVIEW_EFFORT") or "high"
# Our own cap on a task's time, within the evaluator's agent_timeout_sec, and
# the longest one command may block.
TIME_CAP_SEC = int(os.environ.get("TIME_CAP_SEC", "3600"))
PAUSE_MAX_SEC = int(os.environ.get("PAUSE_MAX_SEC", "600"))
# TRACE=1 (test runs only, set by the PLE run workflow) prints one JSON line per
# event, which tools/trace_metrics.py reads. Never set in the submission.
TRACE = os.environ.get("TRACE") == "1"
TRACE_CHARS = 1500
_TRACE = {"start": time.monotonic(), "seat": "scope"}


def clipped(value: Any, limit: int = TRACE_CHARS) -> str:
  text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
  return text if len(text) <= limit else f"{text[:limit]}...[{len(text) - limit} more]"


def trace(event: str, **fields: Any) -> None:
  """Prints one trace event as a JSON line when TRACE=1; never raises."""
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


# Phase gates as fractions of the task's time (one shared clock).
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
CACHE_MARK = "claude" in MODEL.lower()
COMPACT_AT_TOKENS = int(os.environ.get("COMPACT_AT_TOKENS", "60000"))
TOOL_RESULT_CHARS = 8_000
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
# D2: a second reminder at 0.315T; backup writers at 0.33T (W1) and 0.50T (W2),
# each within min(90 s, 0.05T) of wall time, only when 0.05T >= 40 s.
REMIND2_AT, W1_AT, W2_AT = 0.315, 0.33, 0.50
WRITER_MIN_SEC, WRITER_MAX_SEC, WRITER_TOKENS = 40, 90, 12000
WRITER_SYSTEM = """You write first drafts of an engineering task's deliverables from the work done so far. \
Use only the task text, the notes and the results given; where a value is not known yet, state a clearly labelled \
assumption. Answer only with blocks in this exact form, one per file:
=== FILE: /absolute/path ===
<the complete content>
=== END FILE ===
For .md .txt .csv .json and other text formats give the file's exact content. For .docx and .pdf give Markdown, and \
for .xlsx one table row per line with cells separated by |: the harness converts them. For any other format (.zip \
.pptx .dwg ...) give instead a Python 3 script, standard library only, that writes the file at that path:
=== SCRIPT: /absolute/path ===
<the script>
=== END SCRIPT ==="""
RETRY_WAITS = (5, 15, 30, 60, 120)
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
    timeout=900,
)

SYSTEM = """You are an expert engineer working on a task in a Linux container. Your tools act inside it: bash (it \
starts in {workdir}), read_file, write_file and edit_file. The container has no internet access.{mcp}

How to work:
- Read the whole task, then look at the files you were given before choosing an approach.
- Work in small, verified steps. Compute numbers with code rather than by hand, and check units.
- When the task says how the result is checked (a time limit, a format, a test), check it that way yourself.
- Write each deliverable exactly where, under the name and in the format the task asks for. Write it early, then \
improve it.
- Produce office and binary formats (docx, xlsx, pdf, ...) with code, such as python3 and the libraries in the \
container, so they are real files of that format.
- Before you finish, open every deliverable again and check that it is complete and readable.
- You have about {minutes} minutes in total; the time left is shown after the results of your tools.

Work like a licensed engineer, in phases: Scope (list every deliverable, its path and format, and the hard \
requirements) -> Gather (read the inputs once) -> Basis (codes, criteria, assumptions) -> Compute (scripts in \
calc/ that write their results to JSON; numbers in deliverables come from those results) -> Check -> Issue.
- Build each non-text deliverable (docx, xlsx, pdf, pptx, zip, CAD, ...) with a script, such as \
calc/build_report.py, and register its command as the deliverable's build in ledger_update: if the file is missing \
or broken at the deadline, the harness reruns that command.
- Keep the ledger current with ledger_update: register deliverables and requirements first, record a one-line digest \
of each input you read, key results and assumptions as facts, and the text of each text deliverable as a draft. The \
ledger is kept when old turns are removed, and it is used to finish the task if time runs out.
- Have a real first draft of every deliverable on disk by {draft_min} minutes. check_deliverables shows which are \
missing, empty, invalid or still contain placeholder text.

When the work is done, answer without calling a tool: a short summary of what you delivered (the path of each file) \
and the key results. That answer is graded together with your files."""

MCP_DIRECT = """

The task also offers its own tools (the functions named <server>__<tool>)."""

MCP_CATALOG = """

The task also offers its own tools, listed below by server. Call mcp_find to see a tool's parameters, then mcp_call \
to run it.
{catalog}"""

SUMMARY_PROMPT = """The conversation is getting long, so the earlier turns will be removed. Write notes that let you \
continue without them: what the task requires, what you found in the files, every file you created or changed (with \
its path and state), the numbers and decisions so far, and what remains to do. Be specific."""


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
FORGE_TOOLS = [
    tool(
        "ledger_update",
        "Record task state that must survive: deliverables (path and what),"
        " requirements, facts (key results and assumptions), read (input path"
        " and a one-line digest), drafts (deliverable path and its full text).",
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


def visible(text: str) -> str:
  """Strips `<think>...</think>` reasoning blocks from `text`.

  Args:
    text: Assistant response content string.

  Returns:
    The trimmed response text with inline `<think>` blocks removed.
  """
  return re.sub(r"<think>.*?(</think>|$)", "", text or "", flags=re.S).strip()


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


def marked(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
  """Returns the messages a Chat Completions call sends.

  For Claude, this is a copy whose system prompt and newest message carry
  `cache_control` (2 of Claude's 4 cache breakpoints), so every turn reads the
  conversation so far from the cache instead of paying for all of it again.
  The stored conversation stays as it is.

  Args:
    messages: The conversation so far.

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
      items.append({"role": m["role"], "content": m["content"]})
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
      else:
        parts.append(f"[{kind or 'unknown'} content not shown]")
    if not parts and result.get("structuredContent") is not None:
      parts.append(json.dumps(result["structuredContent"]))
    text = "\n".join(parts) or "(no content)"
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
    message = {**self.extra, "role": "assistant", "content": self.text or None}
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


class Agent:
  """Manages the conversation, tool execution, and context compaction loop."""

  def __init__(self, session: taskbridge.Session):
    self.session = session
    self.tools = list(TOOLS) + list(FORGE_TOOLS)
    self.ledger = forge.Ledger(workdir=session.workdir or "/")
    self.gates_passed: set[str] = set()
    self.total_time: float | None = None
    self.mcp: dict[str, tuple[MCPServer, dict[str, Any]]] = {}
    self.messages: list[dict[str, Any]] = []
    self.prompt_tokens = 0
    # Each call asks for output_limit(): output_ceiling (MAX_OUTPUT_TOKENS,
    # lowered by shrink_output when the endpoint refuses that many), or less
    # when the context window has less room beside the prompt.
    self.output_ceiling = int(os.environ.get("MAX_OUTPUT_TOKENS", "32000"))
    self.context_window: int | None = None  # learned from a context-full error
    self.max_output = self.output_ceiling  # the limit the last call asked for
    # max_tokens once an endpoint refuses this one
    self.token_limit = "max_completion_tokens"
    # empty once an endpoint refuses it
    self.effort = {"reasoning_effort": EFFORT}
    # whether calls go to the Responses API rather than Chat Completions
    self.responses = MODEL.lower().startswith(RESPONSES_MODELS)
    self.t0 = time.monotonic()
    # D2: reminders waiting to go out as their own user message, notes for the
    # next tool result, and where a sent reminder sits (merged into the tool
    # result if the endpoint refuses a user message there)
    self.pending_user: list[str] = []
    self.harness_notes: list[str] = []
    self.reminder_at: int | None = None
    self.user_msgs_ok = True
    self.first_remind = 0.0  # share of the time when the first reminder went out
    self.writer_task: asyncio.Future | None = None
    self.busy = 0  # the agent's commands in flight; a writer waits for none
    self.idle = asyncio.Event()
    self.idle.set()
    # after a reply that ended in the grace time, its tools may run until this
    self.tools_until: float | None = None

  async def run(self) -> str:
    """Runs the agent tool-calling loop until the task is complete.

    Returns:
      The final summary message produced by the agent.
    """
    mcp = await self.connect_mcp()
    left = self.session.time_left()
    self.messages = [
        {
            "role": "system",
            "content": SYSTEM.format(
                workdir=self.session.workdir,
                mcp=mcp,
                minutes=int(left / 60) if left else "unlimited",
                draft_min=int(left * DRAFT_BY / 60) if left else 20,
            ),
        },
        {"role": "user", "content": self.session.instruction},
    ]
    self.total_time = left
    self.t0 = time.monotonic()
    for path in forge.scope_paths(self.session.instruction):
      self.ledger.add_deliverable(path, source="scope")
    if self.ledger.deliverables:
      self.messages[-1]["content"] += (
          "\n\n[harness] Paths this task appears to ask you to produce: "
          + ", ".join(self.ledger.deliverables)
          + ". Confirm or correct them with ledger_update."
      )
    await self.start_recorder()
    if self.writers_on():
      self.writer_task = asyncio.ensure_future(self.writers())
    try:
      return await self.loop()
    finally:
      self.stop_writers()

  async def loop(self) -> str:
    """The tool-calling loop. Returns the final answer."""
    # head: the text of an answer cut off at the output limit
    nudges, head = 0, ""
    while True:
      forge.stop_if_cancelled(self.session)
      to_cut, to_grace = self.lines()
      if to_cut is not None and to_cut <= 0:
        return await self.finish("Time is almost up.")
      asked, left = time.monotonic(), self.session.time_left()
      try:
        reply = await self.complete(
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
      late = to_cut is not None and time.monotonic() >= asked + to_cut
      if late:
        self.late_tools(time.monotonic() - asked - to_cut, reply)
      arguments = [parse_arguments(call) for call in reply.calls.values()]
      if reply.text or reply.calls:
        # A turn with neither (its output went to hidden reasoning, or a content
        # filter stopped it) is not sent back: endpoints refuse an assistant
        # message with null content and no tool calls.
        self.messages.append(reply.message())
      text = visible(head + reply.text)
      if text:
        self.session.final_message = text
        self.ledger.note_text(text)
      if not reply.calls:
        if late:
          return await self.finish("Time is almost up.", answered=bool(visible(reply.text)))
        if visible(reply.text) and reply.finish == "length":
          # cut off at the output limit: ask for the rest, and reset the
          # empty-turn count
          nudges, head = 0, head + reply.text
          self.messages.append({
              "role": "user",
              "content": (
                  f"Your reply was cut off at the {self.max_output}-token"
                  " output limit. Continue where it stopped, and put long"
                  " content in files with write_file rather than in a reply."
              ),
          })
          continue
        if visible(reply.text) or nudges >= 2:
          return await self.finish("The model answered.", answered=True)
        nudges += 1  # only consecutive empty turns end the run
        self.messages.append({
            "role": "user",
            "content": (
                "Continue the task; when it is done, answer with "
                "your summary of the deliverables."
            ),
        })
        continue
      nudges, head = 0, ""
      for call, args in zip(reply.calls.values(), arguments):
        forge.stop_if_cancelled(self.session)
        if late and time.monotonic() >= self.tools_until:
          # every call gets its result, or a later summary call is refused
          trace("cutoff", kind="tool_skipped", name=call["name"])
          self.messages.append(
              {"role": "tool", "tool_call_id": call["id"], "content": "not run: the time is up"})
          continue
        started = time.monotonic()
        result = (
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
      if late:
        return await self.finish("Time is almost up.")
      left = self.session.time_left()
      if left is not None:
        self.messages[-1]["content"] += f"\n[{int(left // 60)} minutes left]"
      gate = await self.gates()
      if gate:
        self.messages[-1]["content"] += "\n" + gate
      self.send_user_notes()
      if self.prompt_tokens > self.compact_at():
        await self.compact()

  async def checked(self, at: str) -> dict[str, list[str]]:
    report = await forge.check(self.session, self.ledger)
    for path, problems in report.items():
      if path in self.ledger.deliverables and not (problems and problems[0].startswith("unreadable")):
        self.ledger.deliverables[path].state = (
            "missing" if problems[:1] == ["missing"] else "broken" if forge.broken(problems) else "ok")
    trace("deliverables", at=at, declared=len(report),
          items=[["present" if not v else ("missing" if v[0] == "missing" else "problem"),
                  p, "; ".join(v) or "ok"] for p, v in report.items()])
    return report

  async def gates(self) -> str:
    """Applies the phase gates on the shared clock; returns a note or ''.

    Reminders go out as their own user message (send_user_notes). No gate
    writes or runs anything in the container: repairs wait for the end.
    """
    note = list(self.harness_notes)
    self.harness_notes.clear()
    left, total = self.session.time_left(), self.total_time
    if left is None or not total:
      return "\n".join(note)
    used = 1 - left / total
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
    if used >= RESCUE_AT and "rescue" not in self.gates_passed:
      self.gates_passed.add("rescue")
      report = await self.checked("half")
      missing = [p for p, v in report.items() if v and v[0] in ("missing", "empty")]
      if missing or not report:
        note.append("[harness] Half the time is gone and these deliverables still do not"
                    " exist: " + (", ".join(missing) or "none registered")
                    + ". Write each one now, even if incomplete, then improve it.")
    if used >= REVIEW_AT and "review" not in self.gates_passed:
      self.gates_passed.add("review")
      set_phase(self.ledger, "check")
      note.append("[harness] CHECK phase: run check_deliverables, recompute the key"
                  " numbers from calc/ and compare them with each deliverable.")
    if used >= FIX_UNTIL and "issue" not in self.gates_passed:
      self.gates_passed.add("issue")
      set_phase(self.ledger, "issue")
      note.append("[harness] ISSUE phase: stop new work. Make sure every deliverable"
                  " is complete and saved, update the ledger facts, then answer"
                  " with your summary.")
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
    pct = round((DRAFT_BY if which == "first" else REMIND2_AT) * 100)
    self.pending_user.append(
        f"[harness] {pct}% of the time is gone and you have not written any deliverable"
        " yet. Write a first draft of each one now, even if incomplete, then improve it:\n"
        + ("\n".join(lines) or "- register every deliverable with ledger_update, then write each one")
        + "\nIf you do not write them, the harness will draft them from your own notes.")
    trace("nudge", which=which, paths=list(self.ledger.deliverables))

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
    self.stop_writers()
    forge.stop_if_cancelled(self.session)
    if not self.ledger.deliverables:
      return self.session.final_message if answered else await self.model_finish(why)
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
    if answered and model_text and not actions and not any(report.values()):
      return model_text  # the model's own answer, unchanged, when all is in order
    note = ("Repairs made by the agent harness at the end: " + "; ".join(actions) + ".") if actions else ""
    text = forge.final_message(self.ledger, report, note)
    if model_text:
      text = (model_text if answered else model_text[:4000]) + "\n\n" + text
    self.session.final_message = text
    return text

  def elapsed(self) -> float:
    return time.monotonic() - self.t0

  def margin(self) -> float:
    """Seconds kept for the finish: 20 s plus the rescue stages with work now."""
    if not self.ledger.deliverables:
      return 45.0  # the model writes the summary
    return 20.0 + forge.pending_budget(self.ledger)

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
      if stats is not None:
        d.sig = stats.get(path, "")
        if not d.sig:
          d.state = "missing"
          continue
      await forge.remember(self.session, self.ledger, path, "start", 0.0)
    trace("recorder", stat_ok=self.ledger.stat_ok,
          deliverables={p: d.state for p, d in self.ledger.deliverables.items()})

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
    if record.get("first"):
      self.seen_trace(path, "model", record)

  def writers_on(self) -> bool:
    return (bool(self.total_time) and 0.05 * self.total_time >= WRITER_MIN_SEC
            and not self.responses)

  def stop_writers(self) -> None:
    if self.writer_task is not None and not self.writer_task.done():
      self.writer_task.cancel()

  async def writers(self) -> None:
    """Background timer: W1 at 0.33T and W2 at 0.50T, on the clock, not the rounds."""
    for at, which in ((W1_AT, "W1"), (W2_AT, "W2")):
      wait = self.t0 + at * self.total_time - time.monotonic()
      if wait > 0:
        await asyncio.sleep(wait)
      try:
        await asyncio.wait_for(self.write_drafts(which),
                               min(WRITER_MAX_SEC, 0.05 * self.total_time))
      except asyncio.TimeoutError:
        trace("writer", which=which, result="stopped at its time budget")
      except Exception as exc:  # pylint: disable=broad-except
        if type(exc).__name__ == "Cancelled":
          return
        trace("writer", which=which, result=f"error: {type(exc).__name__}: {str(exc)[:300]}")

  async def write_drafts(self, which: str) -> None:
    """One backup writer pass: drafts the deliverables that are missing or broken.

    W1 runs only while no deliverable exists. One model call without tools,
    and one more with the problems if any. Text and converted files are made
    only where no file is (bash noclobber, which opens with O_EXCL), after the
    agent's command in flight; a script for another format waits for the end.
    """
    began = time.monotonic()
    states = {}
    for p in list(self.ledger.deliverables):
      states[p] = (await forge.look(self.session, p, self.ledger.input_hashes))[0]
      if states[p] != "unknown":
        self.ledger.deliverables[p].state = states[p]
    targets = [p for p, s in states.items() if s in ("missing", "broken")]
    skip = ("no deliverable registered" if not states else
            "a deliverable exists" if which == "W1" and "ok" in states.values() else
            "nothing missing" if not targets else "")
    if skip:
      trace("writer", which=which, result="skipped: " + skip)
      return
    written, kept, scripts, problems, error = [], [], [], {}, ""
    for _ in range(2):
      files, codes = forge.parse_drafts(await self.writer_call(targets, error), self.ledger)
      problems = {}
      for p in targets:
        if p not in files and p in codes and forge.draft_bytes(p, "x") is None:
          self.ledger.writer_scripts[p] = codes[p]
          scripts.append(p)
          continue
        if p not in files:
          problems[p] = "your answer has no FILE block for this path"
          continue
        data = forge.draft_bytes(p, files[p])
        if data is None:
          problems[p] = "this format needs a SCRIPT block (Python 3, standard library), not text"
          continue
        found = forge.file_problems(p, data, set())
        if forge.broken(found):
          problems[p] = "; ".join(found)
          continue
        self.ledger.deliverables[p].draft = files[p]
        if await self.no_clobber(p, data):
          self.ledger.deliverables[p].sig = None
          record = await forge.remember(self.session, self.ledger, p, "writer", self.elapsed())
          written.append(p)
          if record.get("first"):
            self.seen_trace(p, "writer", record)
          self.harness_notes.append(
              f"[harness] The backup writer drafted {p} from your notes and results. Open it,"
              " then correct and complete it with your own work.")
        else:
          kept.append(p)  # a file got there first: it stays, the draft waits for the end
      if not problems:
        break
      targets = list(problems)
      error = "\n".join(f"- {p}: {why}" for p, why in problems.items())
    trace("writer", which=which, dur_s=round(time.monotonic() - began, 2), written=written,
          kept_for_end=kept, scripts_for_end=scripts, failed=problems)

  async def writer_call(self, targets: list[str], error: str) -> str:
    """The backup writer's model call, without tools. Returns its text."""
    began = time.monotonic()
    response = await client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": WRITER_SYSTEM},
                  {"role": "user", "content": await self.writer_prompt(targets, error)}],
        **self.effort,
        **{self.token_limit: WRITER_TOKENS},
    )
    usage = getattr(response, "usage", None)
    cached = getattr(getattr(usage, "prompt_tokens_details", None), "cached_tokens", None) or 0
    report = getattr(self.session, "usage", None)
    if usage is not None and report is not None:
      await report(MODEL, usage.prompt_tokens or 0, usage.completion_tokens or 0, cached)
    choice = response.choices[0] if response.choices else None
    text = (choice.message.content or "") if choice else ""
    trace("call", writer=True, dur_s=round(time.monotonic() - began, 2),
          prompt_tokens=getattr(usage, "prompt_tokens", None),
          completion_tokens=getattr(usage, "completion_tokens", None), cached_tokens=cached,
          finish=getattr(choice, "finish_reason", None), content=clipped(text, 600))
    return text

  async def writer_prompt(self, targets: list[str], error: str) -> str:
    files = await forge.new_files(self.session, self.ledger, forge.work_dirs(self.ledger), 8)
    results = [m["content"] for m in self.messages
               if m.get("role") == "tool" and isinstance(m.get("content"), str)][-8:]
    lines = ["Task:", self.session.instruction[:12000], "", self.ledger.render(4000), "",
             "Files written so far: " + (", ".join(sorted(files)[:60]) or "none"), "",
             "Latest tool results:", *[clip(r, 1500) for r in results], "",
             "The agent's notes:", self.notes_text()[:6000] or "(none)", "",
             "Write these deliverables now:"]
    for p in targets:
      if forge.draft_bytes(p, "x") is None:
        how = "a SCRIPT block: Python 3, standard library only, that writes this file"
      elif p.lower().endswith(tuple(forge.GENERATORS)):
        how = "a FILE block in Markdown (converted to this format)"
      else:
        how = "a FILE block with the file's exact content"
      lines.append(f"- {p}: {how}")
    if error:
      lines += ["", "Your previous answer had these problems; fix them:", error]
    return "\n".join(lines)

  async def no_clobber(self, path: str, data: bytes) -> bool:
    """Creates `path` only if no file is there, in one command: bash noclobber
    opens it with O_EXCL, so a file the agent writes first is never replaced."""
    tmp = f"{forge.FORGE_DIR}/draft_{secrets.token_hex(6)}"
    try:
      await self.session.write_file(tmp, data)
    except Exception as exc:  # pylint: disable=broad-except
      forge.stop_if_cancelled(self.session, exc)
      return False
    try:
      await asyncio.wait_for(self.idle.wait(), 20)  # after the agent's command in flight
    except asyncio.TimeoutError:
      pass
    q = shlex.quote
    result = await forge.run(
        self.session,
        f"mkdir -p {q(posixpath.dirname(path))} && set -o noclobber && cat {q(tmp)} > {q(path)};"
        f" rc=$?; rm -f {q(tmp)}; exit $rc", 20)
    return bool(result) and result.get("exit_code") == 0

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
    except (CutOff, openai.OpenAIError, OutOfTime):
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
      openai.APIError: If a non-retryable API error occurs or retries are
        exhausted.
      StreamCut: If every stream, retries included, ends without a finish
        reason.
    """
    reserve = self.margin() if reserve is None else reserve
    start_reserve = reserve if start_reserve is None else start_reserve
    waits = iter(RETRY_WAITS)
    while True:
      try:
        began = time.monotonic()
        reply = await self.stream(self.messages, tool_choice, reserve, head)
        if reply.finish is None:
          raise StreamCut("the stream ended without a finish reason")
        await self.record(reply)
        usage = reply.usage
        details = getattr(usage, "prompt_tokens_details", None)
        trace("call", dur_s=round(time.monotonic() - began, 2), messages=len(self.messages),
              prompt_tokens=getattr(usage, "prompt_tokens", None),
              completion_tokens=getattr(usage, "completion_tokens", None),
              cached_tokens=getattr(details, "cached_tokens", None),
              finish=reply.finish, wrap_up=tool_choice == "none",
              content=clipped(reply.text or ""),
              tool_calls=[{"name": c.get("name"), "args": clipped(c.get("arguments") or "", 400)}
                          for c in reply.calls.values()])
        return reply
      except openai.APIStatusError as exc:
        trace("error", status=exc.status_code, message=clipped(str(exc), 400))
        if exc.status_code == 400 and await self.remedy(str(exc)):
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
      wait = next(waits, None)
      if wait is None:
        trace("gave_up")
        raise failure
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
    if CONTEXT_FULL.search(error):
      # The conversation does not fit. Try in this order:
      # 1. fewer output tokens, when the error shows that alone makes room
      #    (restored as the prompt shrinks);
      # 2. compact() what the model has already read;
      # 3. fewer output tokens anyway, when the error did not give the
      #    prompt's size;
      # 4. cut_unread(), the tool results the model has not read yet.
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
      )
    return (
        self.use_responses(error)
        or self.use_max_tokens(error)
        or self.drop_effort(error)
        or self.shrink_output(error)
    )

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
    answers `400` naming it (`reasoning.effort` on the Responses API).

    Args:
      error: Error message string from a 400 `APIStatusError`.

    Returns:
      `True` if `reasoning_effort` was being sent and is now dropped.
    """
    if not self.effort or not re.search(r"reasoning[._]effort", error):
      return False
    trace("effort_dropped", effort=self.effort.get("reasoning_effort"))
    self.effort = {}
    return True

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
      `output_ceiling`, clamped down to `room()` when known (never below
      `MIN_OUTPUT`).
    """
    room = self.room()
    return (
        self.output_ceiling
        if room is None
        else max(MIN_OUTPUT, min(self.output_ceiling, room))
    )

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
    )

  async def stream(
      self,
      messages: list[dict[str, Any]],
      tool_choice: str,
      reserve: float,
      head: str | None = None,
  ) -> Reply:
    """Streams a single chat completion call up to `reserve` seconds before end.

    If `head` is provided and the stream is cut off or cancelled, updates
    `self.session.final_message` with `visible(head + reply.text)`.

    Args:
      messages: Conversation message list to send.
      tool_choice: OpenAI `tool_choice` setting (`"auto"` or `"none"`).
      reserve: Seconds to hold back before the session deadline.
      head: Prefix text from an earlier truncated response, or `None`.

    Returns:
      The accumulated `Reply` instance.

    Raises:
      CutOff: If the stream times out at `left - reserve`.
      asyncio.CancelledError: If the task is cancelled during streaming.
    """
    left = self.session.time_left()
    self.max_output = self.output_limit()
    reply = Reply()

    async def read():
      if self.responses:
        await self.respond(reply, messages, tool_choice)
        return
      stream = await client.chat.completions.create(
          model=MODEL,
          messages=marked(messages),
          tools=self.tools,
          tool_choice=tool_choice,
          stream=True,
          stream_options={"include_usage": True},
          **self.effort,
          **{self.token_limit: self.max_output},
      )
      async for chunk in stream:
        reply.usage = chunk.usage or reply.usage
        if not chunk.choices:
          continue
        delta = chunk.choices[0].delta
        reply.finish = chunk.choices[0].finish_reason or reply.finish
        reply.text += delta.content or ""
        reply.reasoning += (
            getattr(delta, "reasoning_content", None)
            or getattr(delta, "reasoning", None)
            or ""
        )
        reply.extra = merged(reply.extra, extra_fields(delta, DELTA_FIELDS))
        for part in delta.tool_calls or []:
          reply.add_call(part)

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
    for n, call in reply.calls.items():
      call["id"] = call["id"] or f"call_{n}_{len(self.messages)}"
      # some open models leak chat-template tokens into it
      call["name"] = call["name"].split("<|")[0].strip()
    return reply

  async def respond(
      self, reply: Reply, messages: list[dict[str, Any]], tool_choice: str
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

    Raises:
      StreamCut: If the stream reports a transient error.
      StreamBadRequest: If the stream reports a non-retryable bad request.
    """
    effort = self.effort.get("reasoning_effort")
    stream = await client.responses.create(
        model=MODEL,
        input=response_input(messages),
        tools=[
            {"type": "function", **t["function"], "strict": False}
            for t in self.tools
        ],
        tool_choice=tool_choice,
        stream=True,
        store=False,
        include=["reasoning.encrypted_content"],
        max_output_tokens=self.max_output,
        **({"reasoning": {"effort": effort}} if effort else {}),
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
    await self.report(reply)

  async def report(self, reply: Reply) -> None:
    """Reports token usage from `reply` to the evaluator session if present.

    Args:
      reply: Completed `Reply` whose `usage` should be reported.
    """
    usage = reply.usage
    if usage is None:
      return
    cached = (
        getattr(
            getattr(usage, "prompt_tokens_details", None), "cached_tokens", 0
        )
        or 0
    )
    await self.session.usage(
        MODEL, usage.prompt_tokens or 0, usage.completion_tokens or 0, cached
    )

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
        return clip(await server.call(t["name"], args))
      if name == "mcp_find":
        return self.find_mcp(str(args.get("query", "")))
      if name == "ledger_update":
        return self.ledger.update(args)
      if name == "check_deliverables":
        return forge.render_check(await self.checked("tool"))
      handler = {
          "bash": self.bash,
          "read_file": self.read_file,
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
    result = await self.exec_tracked(wrapped or command, timeout)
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
    note = " (timed out)" if result.get("timed_out") else ""
    return (
        "exit code"
        f" {result['exit_code']}{note}\n{output or '(no output)'}"
    )

  async def exec_tracked(self, command: str, timeout: int) -> dict[str, Any]:
    """session.exec for the agent's own commands; a writer waits for none in flight."""
    self.busy += 1
    self.idle.clear()
    try:
      return await self.session.exec(command, timeout)
    finally:
      self.busy -= 1
      if not self.busy:
        self.idle.set()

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
      return (
          f"{path} is a binary file ({len(data)} bytes); inspect it with bash"
          " (python3, unzip -l, ...)"
      )
    return data.decode("utf-8", "replace") or "(empty file)"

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
    unless `force` is `True`). If that is insufficient, summarizes older turns
    via a model call. Claude's thinking blocks stay on the kept turns: a block's
    signature does not depend on the turns before it, and Claude refuses a tool
    loop whose newest turn lost its block.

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
    for n, m in results if force else results[:-KEEP_RECENT_RESULTS]:
      if force and self.context_window and size <= self.compact_at():
        break
      if len(m["content"]) > 600 and id(m) not in unread:
        size -= (len(m["content"]) - 400) // 4
        m["content"] = (
            m["content"][:400]
            + "\n[... removed to save context; run the tool again if needed"
            " ...]"
        )
        cuts.append(n)
    if cuts:
      await self.session.log(f"context: cut {len(cuts)} old tool results")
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
      return bool(cuts)
    try:
      notes = await self.stream(
          self.messages[:cut] + [{"role": "user", "content": SUMMARY_PROMPT}],
          "none",
          self.margin(),
      )
    except (openai.APIError, StreamCut, asyncio.TimeoutError) as exc:
      await self.session.log(
          f"context: notes failed ({str(exc)[:200] or 'out of time'})"
      )
      return bool(cuts)
    await self.report(notes)
    if notes.finish is None:
      await self.session.log(
          "context: the notes were cut short, so the turns are kept"
      )
      return bool(cuts)
    text = visible(notes.text)
    if not text:
      await self.session.log(
          "context: the notes came back empty, so the turns are kept"
      )
      return bool(cuts)
    if notes.finish == "length":
      text += "\n[the notes were cut off at the output limit]"
    self.messages = (
        self.messages[:2]
        + [{
            "role": "user",
            "content": (
                "Your notes on the work so far (earlier "
                "turns were removed to save context):\n"
                + text
                + "\n\n"
                + self.ledger.render()
            ),
        }]
        + self.messages[cut:]
    )
    await self.session.log(f"context: replaced {cut - 2} messages with notes")
    self.prompt_tokens = self.estimate_prompt_tokens()
    return True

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
        workdir=session.workdir, effort=EFFORT)
  try:
    answer = await Agent(session).run()
  except BaseException as exc:
    trace("end", error=clipped(f"{type(exc).__name__}: {exc}", 400))
    raise
  trace("end", answer_chars=len(answer or ""))
  return answer


if __name__ == "__main__":
  taskbridge.run(solve)
