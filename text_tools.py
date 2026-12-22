# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Tools as text, for an endpoint that loses the model's tool calls.

Some endpoints pass on an empty answer where the model made a call: gpt-oss
writes some calls into its hidden reasoning, and they are dropped there. The
request then offers no tools. The model writes the command as a fenced block in
its answer, and sees earlier calls and results the same way. The harness keeps
the conversation in its usual form and converts it for each request only.
"""

from __future__ import annotations

import json
import re
from typing import Any

SHELL = ("bash", "sh", "shell")
PYTHON = ("python", "python3", "py")
MAX_BLOCKS = 5  # blocks run from one answer; the model has not seen a result in between
_OPEN = re.compile(r"^( {0,3})(`{3,}|~{3,})[ \t]*([\w+-]*)([^`\n]*)$")
_HEREDOC = re.compile(r"(?<!<)<<-?[ \t]*(?:(['\"])([^'\"\n]+)\1|\\?([A-Za-z_][\w.-]*))")
_THINK = re.compile(r"^\s*<think>.*?(?:</think>|$)", re.S)

OFFER = """

HOW TO RUN TOOLS HERE: this connection loses tool calls, so make none. Write the command in your answer instead, as \
one block:

```bash
ls -la
```

The harness runs it and its output is the next message. Everything said above about calling a tool means writing such \
a block. For a command that needs more than two minutes write ```bash timeout=600 as the first line. Read files with \
cat or python3, and write them with a heredoc (cat > notes.md <<'EOF'). When the command itself contains ``` lines, \
put four backticks around the block. These tools take a block with JSON:

```tool
{{"name": "check_deliverables", "arguments": {{}}}}
```

{tools}

Write one block per answer and wait for its output. An answer without a block ends the task."""


def offer(tools: list[dict[str, Any]]) -> str:
  """What the system message says about tools in text mode."""
  lines = []
  for tool in tools:
    f = tool["function"]
    if f["name"] in ("bash", "read_file", "write_file", "edit_file"):
      continue  # a bash block does these
    parameters = f.get("parameters") or {}
    lines.append(f"- {f['name']}: {' '.join(str(f.get('description') or '').split())[:300]} Arguments: "
                 + json.dumps(parameters.get("properties") or {}, ensure_ascii=False, separators=(",", ":"))[:1500])
  return OFFER.format(tools="\n".join(lines))


def _fenced(info: str, body: str) -> str:
  marks = "```"
  while re.search("^ {0,3}" + marks, body, re.M):
    marks += "`"
  return f"{marks}{info}\n{body.rstrip()}\n{marks}"


def block(name: str, arguments: str) -> str:
  """A call as the block that would make it."""
  try:
    args = json.loads(arguments or "{}")
  except ValueError:
    args = {}
  if name == "bash" and isinstance(args, dict) and args.get("command") and set(args) <= {"command", "timeout_sec"}:
    timeout = args.get("timeout_sec")
    return _fenced("bash" + (f" timeout={timeout}" if timeout else ""), str(args["command"]))
  return _fenced("tool", json.dumps({"name": name, "arguments": args}, ensure_ascii=False))


def as_text(messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> list[dict[str, Any]]:
  """The conversation with calls and results as text. The same conversation
  always gives the same text, so a cached prefix stays valid."""
  out: list[dict[str, Any]] = []
  names: dict[str, str] = {}
  for m in messages:
    role, content = m["role"], m.get("content") or ""
    if role == "system":
      out.append({"role": role, "content": content + offer(tools)})
      continue
    if role == "assistant":
      parts = [content] if content else []
      for call in m.get("tool_calls") or []:
        names[call["id"]] = call["function"]["name"]
        parts.append(block(call["function"]["name"], call["function"]["arguments"]))
      out.append({"role": role, "content": "\n\n".join(parts)})
      continue
    if role == "tool":
      role, content = "user", f"[output of {names.get(m['tool_call_id'], 'the tool')}]\n{content}"
    if out and out[-1]["role"] == role == "user":
      out[-1] = {"role": role, "content": out[-1]["content"] + "\n\n" + content}
    else:
      out.append({"role": role, "content": content})
  return out


def _blocks(text: str) -> list[tuple[int, int, str, str, str, bool, str]]:
  """The fenced blocks: (start, end, language, rest of the first line, body, closed,
  the end line that a heredoc in it lacks)."""
  lines = text.split("\n")
  starts, at = [], 0
  for line in lines:
    starts.append(at)
    at += len(line) + 1
  starts.append(len(text))
  out, i = [], 0
  while i < len(lines):
    m = _OPEN.match(lines[i])
    if not m:
      i += 1
      continue
    indent, mark, language = len(m[1]), m[2], m[3].lower()
    close = re.compile(r"^ {0,3}" + re.escape(mark[0]) + "{%d,}[ \t]*$" % len(mark))
    end, until, lacks = None, "", ""
    for k in range(i + 1, len(lines)):
      if until:  # a fence inside a heredoc belongs to the file it writes
        until = "" if lines[k].strip() == until else until
      elif close.match(lines[k]):
        end = k
        break
      elif language in SHELL:
        here = _HEREDOC.search(lines[k])
        word = here and (here[2] or here[3])
        if here and any(line.strip() == word for line in lines[k + 1:]):
          until = word
        elif here and (here[1] or word.isupper()):  # not a shift such as 1<<n
          lacks = lacks or word
    stop = len(lines) if end is None else end
    body = "\n".join(re.sub("^ {0,%d}" % indent, "", line) for line in lines[i + 1:stop])
    out.append((starts[i], starts[stop if end is None else stop + 1], language, m[4].strip(), body, end is not None, lacks))
    i = stop + 1
  return out


def _json_call(body: str, names: set[str]) -> tuple[str, dict[str, Any]] | None:
  """The tool and arguments a JSON body names, or None. Raises ValueError when it is not JSON."""
  value = json.loads(body, strict=False)
  if not isinstance(value, dict):
    return None
  name = str(value.get("name") or value.get("tool") or "").removeprefix("functions.")
  args = value.get("arguments", value.get("args", value.get("parameters", {})))
  if isinstance(args, str):
    args = json.loads(args or "{}", strict=False)
  return (name, args) if name in names and isinstance(args, dict) else None


def take_calls(text: str, names: set[str], cut: bool = False) -> tuple[str, list[dict[str, Any]]]:
  """The calls an answer writes as blocks, in order, and the text around them.

  Args:
    text: The answer.
    names: The tools there are.
    cut: The answer hit the output limit: an open block is not run.

  Returns:
    The rest of the text and the calls, each with a name and its arguments as
    JSON, or with an `error` for the model instead of being run.
  """
  text, calls, spans = _THINK.sub("", text.replace("\r\n", "\n"), count=1), [], []
  blocks = _blocks(text)
  shell = any(b[2] in SHELL + ("tool",) for b in blocks)
  stopped = False

  def add(span, name, args=None, error=""):
    spans.append(span)
    calls.append({"name": name, "arguments": json.dumps(args or {}, ensure_ascii=False), **({"error": error} if error else {})})

  for start, end, language, info, body, closed, lacks in blocks:
    span = (start, end)
    if language not in SHELL + PYTHON + ("tool", "json") or not body.strip():
      continue
    if stopped:  # it may be text of the file that the block before it was to write
      add(span, "bash", error="error: not run, because the block before it was not")
    elif cut and not closed and language != "json":
      add(span, "bash", error="error: the block was cut off at the output limit, so nothing was run. Write long files in"
                              " parts, one block per answer")
    elif lacks:
      stopped = True
      add(span, "bash", error=f"error: nothing was run: the heredoc has no end line {lacks!r} in its block. When the file"
                              " holds ``` lines, put four backticks around the block")
    elif language in SHELL:
      timeout = re.search(r"timeout\D{0,3}(\d{1,5})", info)
      add(span, "bash", {"command": body, **({"timeout_sec": int(timeout[1])} if timeout else {})})
    elif language in PYTHON and shell:
      add(span, "bash", error="error: a python block beside a bash block is not run. Run it in a bash block"
                              " (python3 - <<'EOF')")
    elif language in PYTHON:
      add(span, "bash", {"command": f"python3 - <<'FORGE_PYTHON'\n{body}\nFORGE_PYTHON"})
    elif language in ("tool", "json"):
      try:
        call = _json_call(body, names)
      except ValueError as exc:
        if language == "tool":
          add(span, "tool", error=f"error: the block is not valid JSON ({exc}); send it again")
        continue
      if call:
        add(span, *call)
      elif language == "tool":
        add(span, "tool", error="error: the block names no tool there is; use one of " + ", ".join(sorted(names)))
  if not calls and text.lstrip().startswith("{"):
    try:  # the bare JSON of a call
      call = _json_call(text, names)
      if call:
        add((0, len(text)), *call)
    except ValueError:
      pass
  if len(calls) > MAX_BLOCKS:
    for call in calls[MAX_BLOCKS:]:
      call["error"] = f"error: not run: an answer may hold {MAX_BLOCKS} blocks at most"
  rest, at = [], 0
  for start, end in spans:
    rest.append(text[at:start])
    at = end
  rest.append(text[at:])
  return "\n".join(part.strip() for part in rest if part.strip()), calls
