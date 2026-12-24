# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Tools as text, for an endpoint that loses the model's tool calls.

Some endpoints pass on an empty answer where the model made a call: gpt-oss
writes some calls into its hidden reasoning, and they are dropped there. The
request then offers no tools. The model writes the command as a fenced block in
its answer, and sees earlier calls and results the same way. The harness keeps
the conversation in its usual form and converts it for each request only.

Without tools such an endpoint passes on gpt-oss's own markup as text, so a call
written in that markup is read here as well:
<|channel|>commentary to=tool code<|message|>{"name": ...}<|call|>
"""

from __future__ import annotations

import ast
import json
import re
import shlex
import textwrap
from typing import Any, Callable

SHELL = ("bash", "sh", "shell")
PYTHON = ("python", "python3", "py")
MAX_BLOCKS = 5  # blocks run from one answer, beside those that only read; the model has not seen a result in between
MAX_READS, MAX_READ_CHARS = 30, 60_000  # blocks that only read run from one answer, and what they may print in all
_OPEN = re.compile(r"^( {0,3})(`{3,}|~{3,})[ \t]*([\w+-]*)([^`\n]*)$")
_RUN = SHELL + PYTHON + ("tool", "json")  # the languages of blocks that are calls
_OPEN_BEHIND = re.compile(r"^(.*[^`\s])(`{3,}(?:" + "|".join(_RUN) + r")(?:[ \t][^`\n]*)?)$")  # with no space between: glued, not quoted
_HEREDOC = re.compile(r"(?<!<)<<-?[ \t]*(?:(['\"])([^'\"\n]+)\1|\\?([A-Za-z_][\w.-]*))")
_THINK = re.compile(r"^\s*<think>.*?(?:</think>|$)", re.S)
# gpt-oss's markup (harmony): <|start|>role<|channel|>name to=recipient <|constrain|>type<|message|>text<|end|>
_MARK = re.compile(r"<\|(start|channel|constrain|message|end|call|return)\|>")
# the same where a server dropped the marks: commentary to=functions.bash json{"command": ...}
_BARE_CALL = re.compile(r"(?:assistant)?(?:commentary|analysis)\s*to=([\w.\-]+)\s*(?:(?:json|code)\s*)?(?=\{)")
# how a command starts that was sent off without the name of a tool
_COMMAND = re.compile(
    r"(?:\s*#[^\n]*\n)*\s*(?:\w+=\S*\s+)*(?:ls|cat|cd|pwd|find|grep|rg|head|tail|sed|awk|mkdir|cp|mv|rm|touch|echo|printf|python3?|pip3?|unzip|zip|tar"
    r"|file|wc|sort|diff|tree|stat|du|pdf\w+|libreoffice|soffice|jq|strings|export|set|bash|sh|for|if)(?=[\s;]|$)")
# what follows these marks where they are the markup's, and not text about it
_ROLE = re.compile(r"\s*(?:assistant|user|system|developer|tool|python|browser|functions?\.)")
_CHANNEL = re.compile(r"\s*(?:analysis|commentary|final)\b")
_FIRST = re.compile(r"\s*(?:assistant)?((?:analysis|commentary|final)\b[^{\n]*)")
_LATEX_N = re.compile(r"\\n(?:abla|u|eq?|ot|i|onumber|ewline|ewcommand|oindent|ormalsize|olimits)\b")
_PREFIX = re.compile(r"^(?:functions?|tools?|default_api)\.(?=.)", re.I)
_NOBODY = ("", "tool", "tools", "function", "functions", "code", "commentary")  # recipients that say nothing
_JSON = re.compile(r"[{\[]\s*[\"{\[\]}]")
_SHELL_NAMES = SHELL + ("terminal", "exec", "execute", "cmd", "command", "container.exec", "container.run", "local_shell", "zsh")
_PYTHON_NAMES = PYTHON + ("ipython", "jupyter", "code_interpreter")

# Commands that show something and change nothing, as long as their output goes to no file.
_SHOWS = frozenset("""ls cat head tail wc stat file du df tree sort uniq cut tr diff cmp comm strings xxd od hexdump jq grep egrep
    fgrep rg pdfinfo pdffonts zipinfo echo printf pwd cd date which type test [ [[ true false : basename dirname realpath readlink
    md5sum sha1sum sha256sum cksum nl column paste seq less more printenv uname whoami id for do done if then else elif fi while
    read in export set unset sleep""".split())
_LEADS = frozenset("do then else elif if while until ! { } time nice sudo env command stdbuf -oL".split())  # the command comes after them
_PY_CHANGES = re.compile(
    r"""\bopen\s*\((?:(?:[^()]|\((?:[^()]|\([^()]*\))*\))*,)?\s*(?:mode\s*=\s*)?['"][rbt]*[wax+][bt+]*['"]"""
    r"""|\.(?:save|saveas|write_text|write_bytes|writelines|writestr|writerows?|writeheader|savefig|mkdir|touch|unlink|rmdir|rename"""
    r"""|extract|extractall|tofile|output|export\w*|to_(?!string|dict|list|numpy|records|markdown|datetime|frame)\w+)\s*\("""
    r"""|(?<!stdout)(?<!stderr)\.write\s*\("""
    r"""|\.dump\s*\(|\b(?:shutil|subprocess|runpy)\b|\bos\.(?!path\b|listdir\b|walk\b|environ\b|getcwd\b|stat\b|scandir\b|sep\b)"""
    r"""|ZipFile\s*\(.*['"][wax]['"]|\b(?:exec|eval|__import__)\s*\(""")


def only_reads(command: str) -> bool:
  """Whether a shell command only shows things. In doubt it does not."""
  lines, kept, codes, i = command.split("\n"), [], [], 0
  while i < len(lines):
    line, i = lines[i], i + 1
    if line.lstrip().startswith("#"):
      continue
    kept.append(line)
    for here in _HEREDOC.finditer(line):
      start, word = i, here[2] or here[3]
      while i < len(lines) and lines[i].strip() != word:
        i += 1
      codes.append("\n".join(lines[start:i]))
      i += 1
  text = "\n".join(kept)
  if "`" in text:
    return False
  while inner := re.search(r"\$\(([^()]*)\)", text):  # what a substitution runs
    if not only_reads(inner[1]):
      return False
    text = text[:inner.start()] + "x" + text[inner.end():]
  lexer = shlex.shlex(text, posix=True, punctuation_chars=";&|<>()\n")
  lexer.whitespace, lexer.whitespace_split, lexer.commenters = " \t\r", True, ""
  try:
    tokens = list(lexer)
  except ValueError:
    return False
  words: list[str] = []
  todo, skip = [words], False
  for token, after in zip(tokens, tokens[1:] + [""]):
    if skip:
      skip = False
    elif set(token) <= set(";&|<>()\n") and token:
      if ">" in token:
        if after not in ("/dev/null", "/dev/stdout", "/dev/stderr") and not (token.endswith("&") and re.fullmatch(r"\d|-", after)):
          return False
        skip = True
      elif "<" in token:
        skip = "(" not in token
      else:
        words = []
        todo.append(words)
    else:
      words.append(token)
  return all(_shows(words, codes) for words in todo)


def _shows(words: list[str], codes: list[str]) -> bool:
  """The same for one simple command; `codes` are the heredocs of the whole."""
  while words and (words[0] in _LEADS or re.match(r"\w+=", words[0]) or words[0] == "timeout"):
    words = words[2 if words[0] == "timeout" else 1:]
  if not words:
    return True
  name, args = words[0].rsplit("/", 1)[-1], words[1:]
  flags = [a for a in args if a.startswith("-")]
  if name in _SHOWS:
    return not (name == "sort" and any(f.startswith(("-o", "--output")) for f in flags))
  if name == "sed":
    return not any(re.match(r"-[a-zA-Z]*i|--in-place", f) for f in flags)
  if name in ("awk", "gawk", "mawk"):
    return not any(re.search(r">|system\s*\(|\|\s*\"", a) for a in args)
  if name == "find":
    run = [args[i + 1:i + 2] for i, a in enumerate(args) if a in ("-exec", "-execdir")]
    return not {"-delete", "-ok", "-okdir", "-fprint", "-fprintf", "-fls"} & set(args) and all(r and r[0] in _SHOWS for r in run)
  if name == "xargs":
    return any(a in _SHOWS for a in args) and not {"rm", "mv", "cp", "sh", "bash", "python3", "tee"} & set(args)
  if name == "unzip":
    return any(re.fullmatch(r"-[a-zA-Z]*[lpvtZc][a-zA-Z]*", f) for f in flags)
  if name == "tar":
    return bool(args) and re.fullmatch(r"-?[a-zA-Z]*t[a-zA-Z]*|--list", args[0]) is not None
  if name in ("pdftotext", "pdftohtml"):
    return args[-1:] == ["-"]
  if name in SHELL and any(re.fullmatch(r"-\w*c", f) for f in flags) and len(args) > 1:
    return only_reads(args[-1])
  if name in PYTHON:
    if args[:1] in (["-V"], ["--version"]) or args[:2] == ["-m", "json.tool"] and len(args) < 4:
      return True
    code = args[1:2] if args[:1] == ["-c"] else codes if args in ([], ["-"]) and codes else []
    return bool(code) and not any(_PY_CHANGES.search(c) for c in code)
  return False


class Batch:
  """What runs of an answer that holds several calls.

  The model wrote them all before it saw any output. So what only reads runs,
  many at once. A command that does more waits when a call before it shows a
  project file for the first time: it was written without knowing the file. And
  behind a command that failed, no other runs.
  """

  WAIT = ("error: not run: you wrote this command before you saw the output above, which shows project files for the first time."
          " Read it, then send the command again with the values that the files really give")
  FAILED = "error: not run, because the command before it failed. Put that right first"
  AFTER = "error: not run, because the block before it was not"

  def __init__(self, unread: Callable[[], int], wait: bool = True):
    """`unread` counts the project files never opened so far. Without `wait`
    nothing waits: twice in a row would keep a model from working at all."""
    self.unread, self.wait, self.left = unread, wait, unread()
    self.reads = self.acts = self.chars = 0
    self.new = False  # whether a call that only reads has opened a project file for the first time
    self.waited, self.stop = False, ""

  @staticmethod
  def reading(name: str, args: Any) -> bool:
    if name == "bash":
      return isinstance(args, dict) and only_reads(str(args.get("command") or ""))
    return name in ("read_file", "check_deliverables", "ledger_update")

  def refused(self, name: str, args: Any) -> str:
    """Why the next call does not run, or ""."""
    if self.stop:
      return self.stop
    if self.reading(name, args):
      if self.reads >= MAX_READS or self.chars >= MAX_READ_CHARS:
        return "error: not run: the output above is long already. Read it, then ask for this again"
      return ""
    if self.wait and self.new:
      self.waited, self.stop = True, self.AFTER
      return self.WAIT
    if self.acts >= MAX_BLOCKS:
      return f"error: not run: an answer may hold {MAX_BLOCKS} blocks at most, beside those that only read"
    return ""

  def ran(self, name: str, args: Any, result: str) -> None:
    before, self.left = self.left, self.unread()
    if self.reading(name, args):
      self.reads, self.chars, self.new = self.reads + 1, self.chars + len(result), self.new or self.left < before
      return
    self.acts += 1
    if result.startswith("exit code ") and not result.startswith("exit code 0\n"):
      self.stop = self.FAILED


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

Write the block in the answer itself and not in your reasoning, then stop and wait for its output: what you write behind \
a block is dropped. One answer may hold several blocks that only read files. A block that writes files gets an answer of its \
own, after you have seen what the files say. An answer without a block ends the task."""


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
    named = m.get("pictures") or []  # see harness.pictured
    if out and out[-1]["role"] == role == "user":
      content, named = out[-1]["content"] + "\n\n" + content, [*(out.pop().get("pictures") or []), *named]
    out.append({"role": role, "content": content, **({"pictures": named} if named else {})})
  return out


def _blocks(text: str) -> list[tuple[int, int, str, str, str, bool, str]]:
  """The fenced blocks: (start, end, language, rest of the first line, body, closed,
  the end line that a heredoc in it lacks).

  Kaggle passes several messages of gpt-oss on as one text with no line end in
  between, so what follows a block's end can stand on the same line."""
  lines = text.split("\n")
  starts, at = [], 0
  for line in lines:
    starts.append(at)
    at += len(line) + 1
  starts.append(len(text))

  def split(k, at):  # one line as two
    lines[k:k + 1] = [lines[k][:at], lines[k][at:]]
    starts.insert(k + 1, starts[k] + at)

  out, i = [], 0
  while i < len(lines):
    if behind := _OPEN_BEHIND.match(lines[i]):
      split(i, len(behind[1]))
      i += 1
    m = _OPEN.match(lines[i])
    if not m:
      i += 1
      continue
    indent, mark, language = len(m[1]), m[2], m[3].lower()
    close = re.compile(r"^ {0,3}" + re.escape(mark[0]) + "{%d,}[ \t]*$" % len(mark))
    # the end and the next block's start in one line; or the end and prose, as no line of a command or of JSON starts so
    # (a lone word behind the mark starts a block in the text that a command writes, and a quote or bracket ends that text)
    known, tick = "(?:" + "|".join(_RUN) + r")\b", re.escape(mark[0])
    glued = re.compile(r"^ {0,3}" + re.escape(mark) + "(?:(?=" + tick + "{3,}" + known + r")|(?!" + tick + r"|[\"'\\)\]}]|\s*" + known
                       + r"|[a-z][\w+-]*\s*$)(?=\s*(\S)))")
    end, until, lacks, k = None, "", "", i
    while (k := k + 1) < len(lines):
      if until:  # a fence inside a heredoc belongs to the file it writes
        until = "" if lines[k].strip() == until else until
      elif close.match(lines[k]):
        end = k
        break
      elif language in _RUN and (first := glued.match(lines[k])) and (
          language not in PYTHON or not first[1] or _is_python("\n".join(lines[i + 1:k]))):
        split(k, first.end())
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


def _is_python(code: str) -> bool:
  """Whether code is whole as it stands: what follows it is then not in a string of it."""
  try:
    ast.parse(textwrap.dedent(code))
  except (SyntaxError, ValueError, RecursionError, MemoryError):
    return False
  return True


def around(text: str) -> str:
  """An answer without its blocks that are calls."""
  rest, at = [], 0
  for start, end, language, *_ in _blocks(text):
    if language in _RUN:
      rest.append(text[at:start].strip())
      at = end
  return "\n".join(part for part in rest + [text[at:].strip()] if part)


def native(text: str) -> tuple[list[tuple[str, str, bool]], str]:
  """Reads an answer in gpt-oss's own markup.

  Returns the calls, each as (recipient, body, whether its end came through),
  and the text for the reader. The hidden reasoning is in neither.
  """
  calls, shown, seen = _messages(text)
  return (calls, shown) if seen else _bare_calls(text)


def marked(text: str) -> bool:
  """Whether an answer came in gpt-oss's own markup."""
  return _messages(text)[2]


def plain(text: str) -> str:
  """An answer without gpt-oss's markup, its hidden reasoning and its calls."""
  _, shown, seen = _messages(text)
  return shown if seen else text


def _messages(text: str) -> tuple[list[tuple[str, str, bool]], str, bool]:
  """The calls and the shown text of the messages, and whether there are any.

  A mark that cannot be one where it stands is text: a command may name them.
  """
  parts = _MARK.split(text or "")  # text, mark, text, mark, text ...
  calls, shown, seen = [], [parts[0]], False
  header, body = None, None  # of the message being read: what its header says, the pieces of its text
  if re.fullmatch(r"\s*(?:assistant\s*)?", parts[0]):
    header, shown = {}, []
  elif parts[1:2] == ["message"] and (first := _FIRST.fullmatch(parts[0])):
    header, shown = _header({}, "channel", first[1]), []  # its first marks were taken off

  def close(ended=False):  # the message that ends here
    if body is None or header.get("role", "assistant") != "assistant":
      return  # a header alone, or a tool's answer that the model made up
    said, to = "".join(body), header.get("to", "")
    if to not in ("", "assistant", "user", "all") or header.get("called"):
      calls.append((to, said, ended))
    elif header.get("channel") != "analysis":
      shown.append(said)

  for i in range(1, len(parts), 2):
    mark, piece, later = parts[i], parts[i + 1], parts[i + 2:i + 3]
    if mark in ("start", "channel"):
      odd = (mark == "channel" and header is not None and body is None and piece.strip()
             and later[:1] in (["message"], ["constrain"]))  # a channel by another name
      if real := bool((_ROLE if mark == "start" else _CHANNEL).match(piece) or odd):
        if mark == "start" or header is None or body is not None:
          close()
          header, body = {}, None
        _header(header, mark, piece)
    elif mark == "constrain":
      if real := bool(header) and body is None:
        _header(header, mark, piece)
    elif mark == "message":
      if real := header is not None and body is None:
        body = [piece]
    else:  # nothing but the next message follows an end; a command's own mark is followed by the rest of it
      blank = re.fullmatch(r"\s*(?:assistant\s*)?", piece) is not None
      if body is None:
        real = blank and (seen or not later)  # one mark too many, or all that is left of the markup
      elif real := blank and (not later or later[0] in ("start", "channel") or not header.get("to")):
        header["called"] = mark == "call"
        close(ended=True)
        header, body = {}, None
    seen = seen or real
    if not real:
      (shown if body is None else body).append(f"<|{mark}|>{piece}")
  close()
  return calls, "\n\n".join(part.strip() for part in shown if part.strip()), seen


def _header(header: dict[str, Any], mark: str, piece: str) -> dict[str, Any]:
  """Adds what a piece of a header says: the role, the channel, the recipient."""
  if to := re.search(r"\bto=([^\s<]+)", piece):
    header["to"] = to[1]
  if mark in ("start", "channel"):
    header["role" if mark == "start" else mark] = piece.split()[0]
  return header


def _value(text: str, at: int = 0) -> tuple[Any, int]:
  """The JSON value at `at` and where it ends. Raises ValueError when there is none."""
  try:
    return json.JSONDecoder(strict=False).raw_decode(text, at)
  except RecursionError:
    raise ValueError("it is nested too deeply") from None


def _bare_calls(text: str) -> tuple[list[tuple[str, str, bool]], str]:
  """The same for an answer whose marks were taken off on the way."""
  calls, rest, at = [], [], 0
  for m in _BARE_CALL.finditer(text):
    if m.start() < at:
      continue
    try:
      _, end = _value(text, m.end())
    except ValueError:
      continue
    calls.append((m[1], text[m.end():end], True))
    rest.append(text[at:m.start()])
    at = end
  return calls, "".join(rest + [text[at:]]).strip() if calls else text


def _values(text: str) -> list[Any]:
  """The JSON values in the body of a call: one, or several behind each other."""
  # A shell's \$ or a pattern's \d whose backslash was not doubled for JSON. Not where the body holds
  # what may be another one (\b, \t, \nabla), nor for \', which could be meant either way.
  single = re.findall(r"\\(.)", text, re.S)
  if set(single) - set("\"\\/bfnrtu'") and not set(single) & set("bfrt") and not _LATEX_N.search(text):
    text = re.sub(r"\\(?:([\"\\/nu'])|)", lambda m: m[0] if m[1] else r"\\", text)
  out, at = [], 0
  while at < len(text) and text[at] in "{[":
    value, at = _value(text, at)
    value = value.get("tool_uses", value) if isinstance(value, dict) else value
    several = isinstance(value, list) and value and all(isinstance(v, dict) for v in value)
    out += value if several else [value]
    at = re.compile(r"[\s,;]*").match(text, at).end()
  if re.search(r"\{\s*\"", text[at:]):
    raise ValueError("there is more behind the first call")
  return out


def _shell(value: Any) -> dict[str, Any] | None:
  """The arguments of the bash tool from what models give a shell."""
  extra = value if isinstance(value, dict) else {}
  for key in ("command", "cmd", "commands", "script", "code", "input"):
    if isinstance(value, dict) and value.get(key):
      value = value[key]
      if key == "commands" and isinstance(value, list) and all(isinstance(v, str) for v in value):
        value = "\n".join(value)
  if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
    lead = value[0].rsplit("/", 1)[-1]
    value = value[-1] if lead in SHELL and len(value) > 2 and re.fullmatch(r"-\w*c", value[-2]) else shlex.join(value)
  if not isinstance(value, str) or not value.strip():
    return None
  if isinstance(extra.get("workdir"), str) and extra["workdir"]:
    value = f"cd {shlex.quote(extra['workdir'])} && {{ {value}\n}}"
  out: dict[str, Any] = {"command": value}
  wait = next((extra[k] for k in ("timeout_sec", "timeout", "timeout_ms") if type(extra.get(k)) in (int, float)), 0)
  if 0 < wait < 1e9:
    out["timeout_sec"] = max(1, int(wait / 1000 if wait > 3600 else wait))  # some give milliseconds
  return out


def _python(code: str) -> dict[str, Any]:
  return {"command": f"python3 - <<'FORGE_PYTHON'\n{code}\nFORGE_PYTHON"}


def _unfenced(body: str) -> str:
  """A body without the one fence around it."""
  return re.sub(r"\A\s*```\w*\n|\n```\s*\Z", "", body).strip()


def _loose_call(body: str) -> tuple[str, dict[str, Any], str]:
  """A call that names no tool and holds no block: a command alone, or nothing to run."""
  if _COMMAND.match(body):
    return "bash", {"command": body}, ""
  return "tool", {}, "error: nothing was run: the call names no tool. Write the command as a ```bash block in your answer"


def _native_calls(to: str, body: str, names: set[str], hint: str = "") -> list[tuple[str, dict[str, Any], str]]:
  """What a call in gpt-oss's markup asks for: tools with their arguments, and
  an error for the model where nothing can be run."""
  text = _unfenced(body)
  if not _JSON.match(text):  # plain code
    return [_native_call(to, None, text, names)]
  try:
    return [_native_call(to, value, "", names) for value in _values(text)]
  except ValueError as exc:
    return [(_PREFIX.sub("", to), {}, f"error: nothing was run: the call is not valid JSON ({exc}). Send it again.{hint}")]


def _native_call(to: str, value: Any, code: str, names: set[str]) -> tuple[str, dict[str, Any], str]:
  """One call: `value` is its JSON, or None when the body is plain `code`."""
  name = _PREFIX.sub("", to)
  for _ in range(3):  # {"name": "bash", "arguments": {...}}, however deep
    inner = value.get("name") or value.get("tool") or value.get("recipient_name") if isinstance(value, dict) else None
    key = next((k for k in ("arguments", "args", "parameters", "input") if isinstance(value, dict) and k in value), "")
    if not isinstance(inner, str) or name in names and not key:
      break
    name = _PREFIX.sub("", inner)
    value = value[key] if key else {k: v for k, v in value.items() if v is not inner}
    if isinstance(value, str) and value.strip()[:1] == "{":
      try:
        value, _ = _value(value.strip())
      except ValueError as exc:
        return name, {}, f"error: nothing was run: the arguments are not valid JSON ({exc}); send the call again"
  low, given = name.lower(), value if isinstance(value, dict) else {}
  if low in _SHELL_NAMES:
    args = _shell(value if value is not None else code)
    return ("bash", args, "") if args else (name, given, "error: nothing was run: the call holds no command")
  if low in _PYTHON_NAMES and name not in names:
    code = next((given[k] for k in ("code", "script", "input", "source") if isinstance(given.get(k), str)),
                value if isinstance(value, str) else code)
    return ("bash", _python(code), "") if code.strip() else (name, given, "error: nothing was run: the call holds no code")
  if name in names:
    if isinstance(value, dict) or value is None and not code:
      return name, given, ""
    return name, {}, "error: nothing was run: the arguments must be a JSON object; send the call again"
  if low in ("ls", "cat", "head", "tail", "tree", "find") and isinstance(given.get("path"), str):
    return "bash", {"command": f"{low} {shlex.quote(given['path'])}"}, ""
  if given.get("command") or given.get("cmd"):  # an unknown name: the arguments say what it is
    if args := _shell(given):
      return "bash", args, ""
  reads = re.search(r"open|read|view|cat|file|^(?:tool|function|call|code|json|)s?$", low)
  for tool, keys in (("edit_file", {"path", "old_text", "new_text"}), ("write_file", {"path", "content"}), ("read_file", {"path"})):
    if keys <= set(given) and tool in names and (tool != "read_file" or reads and given["path"]):
      return tool, {k: given[k] for k in keys}, ""
  return name, given, f"error: nothing was run: there is no tool named {name!r} here; use one of " + ", ".join(sorted(names))


def _json_call(body: str, names: set[str]) -> tuple[str, dict[str, Any], str] | None:
  """The call a JSON body holds, or None when it names no tool. Raises ValueError when it is not JSON."""
  value = json.loads(body, strict=False)
  if not isinstance(value, dict):
    return None
  name = _PREFIX.sub("", str(value.get("name") or value.get("tool") or ""))
  if name not in names and name.lower() not in _SHELL_NAMES + _PYTHON_NAMES:
    return None
  return _native_call("", value, "", names)


def take_calls(text: str, names: set[str], cut: bool = False, blocks: bool = True) -> tuple[str, list[dict[str, Any]]]:
  """The calls an answer writes as blocks or in gpt-oss's markup, in order, and
  the text around them.

  Args:
    text: The answer.
    names: The tools there are.
    cut: The answer hit the output limit: an open block is not run.
    blocks: Whether blocks are calls, and not only gpt-oss's markup.

  Returns:
    The text before the first call, and the calls, each with a name and its
    arguments as JSON, or with an `error` for the model instead of being run.
  """
  text, calls, spans = _THINK.sub("", text.replace("\r\n", "\n"), count=1), [], []
  own, text = native(text)
  sent = []  # (name, arguments, error) of the calls in the markup
  loose = []  # what was sent off as a call that names no tool, and is no JSON: mostly a block, or a command alone
  for to, body, ended in own:
    if cut and not ended:
      sent.append(("tool", {}, "error: the call was cut off at the output limit, so nothing was run. Write long files in parts"))
    elif blocks and _PREFIX.sub("", to).lower() in _NOBODY and not _JSON.match(_unfenced(body)):
      loose.append(body.strip())
    else:
      sent += _native_calls(to, body, names, " A ```bash block needs no escapes." if blocks else "")
  if not all(error for _, _, error in sent):
    loose = []  # a block beside a call that runs only shows what the call does
  elif any(b[2] in _RUN for part in (text, *loose) for b in _blocks(part)):
    text, sent, loose = "\n\n".join(part for part in (text, *loose) if part), [], []
  elif blocks:  # an endpoint that drops the hidden reasoning leaves nothing of a call written there: that is an empty answer
    sent = sent or [_loose_call(part) for part in loose if part]
  fenced = _blocks(text) if blocks and not sent else []
  shell = any(b[2] in SHELL + ("tool",) for b in fenced)
  stopped = False

  def add(span, name, args=None, error=""):
    spans.append(span)
    calls.append({"name": name, "arguments": json.dumps(args or {}, ensure_ascii=False), **({"error": error} if error else {})})

  for name, args, error in sent:
    # an endpoint takes no other name back in the conversation
    add((0, 0), re.sub(r"[^\w-]", "_", name, flags=re.A)[:64] or "tool", args, error)
  for start, end, language, info, body, closed, lacks in fenced:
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
    elif language in SHELL and body.strip() in names:
      add(span, body.strip())
    elif language in SHELL:
      timeout = re.search(r"timeout\D{0,3}(\d{1,5})", info)
      add(span, "bash", {"command": body, **({"timeout_sec": int(timeout[1])} if timeout else {})})
    elif language in PYTHON and shell:
      add(span, "bash", error="error: a python block beside a bash block is not run. Run it in a bash block"
                              " (python3 - <<'EOF')")
    elif language in PYTHON:
      add(span, "bash", _python(body))
    elif language in ("tool", "json"):
      try:
        call = _json_call(body, names)
      except (ValueError, RecursionError) as exc:
        if language == "tool" and _COMMAND.match(body):
          add(span, "bash", {"command": body})
        elif language == "tool":
          add(span, "tool", error=f"error: the block is not valid JSON ({exc}); send it again")
        continue
      if call:
        add(span, *call)
      elif language == "tool":
        add(span, "tool", error="error: the block names no tool there is; use one of " + ", ".join(sorted(names)))
  if blocks and not calls and text.lstrip().startswith("{"):
    try:  # the bare JSON of a call
      call = _json_call(text, names)
      if call:
        add((0, len(text)), *call)
    except (ValueError, RecursionError):
      pass
  # the same call twice in a row, as a bash block and as a tool block, is one; and nothing is read twice without a change in between
  once: list[dict[str, Any]] = []
  shown: list[dict[str, Any]] = []
  for call in calls:
    if "error" not in call:
      if call in once[-1:] or call in shown:
        continue
      shown = shown + [call] if Batch.reading(call["name"], json.loads(call["arguments"])) else []
    once.append(call)
  calls = once
  # what stands behind the first block was written without its output ("the files have been created"), so it is not kept
  return (text[:spans[0][0]] if fenced and spans else "" if spans and spans[0][1] else text).strip(), calls
