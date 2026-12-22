# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""Calls that arrive as text in gpt-oss's own markup, and answers that stop before
the files are there. Over Kaggle on 22 Dec 2026 the markup came as the text of
the answer once a request offered no tools, and the harness took it for the final
answer. The shapes are that run's and OpenAI's harmony format; paths and data are
made up, the model is scripted, loopback only."""

import json
import os
import re
import subprocess
import sys
import time
import unittest
from unittest import mock

import rig
from rig import Rig
from test_blank_answers import calls, DONE, gateway, MEMO, NAMES, TASK

import harness  # pylint: disable=g-bad-import-order
import kaggle_proxy  # pylint: disable=g-bad-import-order
import text_tools  # pylint: disable=g-bad-import-order

SEEN = "<|start|>assistant<|channel|>commentary to=tool code<|message|>%s\n<|call|>"  # what Kaggle passed on
FINAL = "<|start|>assistant<|channel|>final<|message|>%s<|return|>"


def seen(command, name="bash"):
  return SEEN % json.dumps({"name": name, "arguments": {"command": command}})


def results(body):
  """How many results the model has got, in either form of the conversation."""
  return sum(m["role"] == "tool" for m in body["messages"]) + sum(
      str(m.get("content")).count("[output of ") for m in body["messages"] if m["role"] != "system")


class ReaderTest(unittest.TestCase):

  def take(self, text, literal=False, **more):
    rest, found = text_tools.take_calls(text, NAMES, **more)
    if not literal:
      self.assertNotRegex(rest + json.dumps(found), r"<\|(start|channel|constrain|message|end|call|return)\|>")
    return rest, [(c["name"], json.loads(c["arguments"])) if "error" not in c else c["error"] for c in found]

  def one(self, text, **more):
    rest, found = self.take(text, **more)
    self.assertEqual((rest, len(found)), ("", 1), text)
    return found[0]

  def test_the_shape_that_kaggle_passed_on(self):
    body = '{"name": "read_file", "arguments": {"path": "/app/templates/record.json"}}'
    self.assertEqual(self.one(SEEN % body), ("read_file", {"path": "/app/templates/record.json"}))
    self.assertEqual(self.one(seen("ls -la /app")), ("bash", {"command": "ls -la /app"}))

  def test_the_documented_shapes(self):
    ls = ("bash", {"command": "ls"})
    for text in (
        '<|channel|>commentary to=functions.bash <|constrain|>json<|message|>{"command":"ls"}<|call|>',
        '<|start|>assistant to=functions.bash<|channel|>commentary <|constrain|>json<|message|>{"command":"ls"}<|call|>',
        '<|start|>assistant<|channel|>analysis to=functions.bash code<|message|>{"command":"ls"}<|call|>',
        '<|channel|>commentary <|constrain|>json to=functions.bash<|message|>{"command":"ls"}<|call|>',
        '<|channel|>commentary to=functions.bash<|message|>{"command":"ls"}',  # the stop token does not always come through
        '<|channel|>commentary to=functions.bash<|message|>{"command":"ls"}<|end|>',
        # marks taken off on the way, all of them or the first
        'assistantcommentary to=functions.bash json{"command":"ls"}',
        'commentary to=functions.bash code{"command":"ls"}',
        'commentary to=functions.bash code<|message|>{"command":"ls"}<|call|>',
        'assistantcommentary to=functions.bash code<|message|>{"command":"ls"}',
    ):
      with self.subTest(text):
        self.assertEqual(self.one(text), ls)

  def test_thinking_is_dropped_and_words_beside_a_call_are_kept(self):
    rest, found = self.take(
        "<|channel|>analysis<|message|>The user wants a memo.<|end|><|start|>assistant<|channel|>commentary<|message|>I list"
        " the files first.<|end|>" + seen("ls"))
    self.assertEqual((rest, found), ("I list the files first.", [("bash", {"command": "ls"})]))
    self.assertEqual(self.take("<|channel|>analysis<|message|>Only thinking.<|end|>"), ("", []))
    self.assertEqual(self.take("<|channel|>analysis<|message|>Thinking.<|end|>" + FINAL % DONE), (DONE, []))
    self.assertEqual(self.take(FINAL % "Run it:\n```bash\nls\n```"), ("Run it:", [("bash", {"command": "ls"})]))

  def test_a_tools_answer_that_the_model_made_up_is_no_text(self):
    made_up = '<|start|>functions.bash to=assistant<|channel|>commentary<|message|>{"output":"all fine"}<|end|>'
    self.assertEqual(self.take(seen("ls") + made_up + FINAL % DONE), (DONE, [("bash", {"command": "ls"})]))

  def test_wrappers_and_other_names_for_the_same_tools(self):
    call = '<|channel|>commentary to=%s code<|message|>%s<|call|>'
    ls = ("bash", {"command": "ls"})
    for to, body, expected in (
        ("tool", '{"tool": "bash", "args": {"command": "ls"}}', ls),
        ("tool.call", '{"name": "functions.bash", "parameters": {"command": "ls"}}', ls),
        ("function", '{"name": "bash", "arguments": "{\\"command\\": \\"ls\\"}"}', ls),
        ("functions.bash", '{"name": "bash", "arguments": {"command": "ls"}}', ls),
        ("tool", '{"name": "tool.call", "arguments": {"name": "bash", "arguments": {"command": "ls"}}}', ls),
        ("tool", '{"name": "read_file", "path": "/app/a.md"}', ("read_file", {"path": "/app/a.md"})),
        ("tool", '{"command": "ls"}', ls),
        ("json", '```json\n{"command": "ls"}\n```', ls),
        ("bash", "ls", ls),
        ("functions.shell", '{"cmd": "ls"}', ls),
        ("container.exec", '{"cmd": ["bash", "-lc", "ls"]}', ls),
        ("container.exec", '{"cmd": ["ls", "-la", "/a b"]}', ("bash", {"command": "ls -la '/a b'"})),
        ("shell", '{"command": "ls", "timeout": 90}', ("bash", {"command": "ls", "timeout_sec": 90})),
        ("shell", '{"command": ["bash", "-c", "ls"], "timeout": 90000}', ("bash", {"command": "ls", "timeout_sec": 90})),
        ("bash", "[ -d /app ] && ls", ("bash", {"command": "[ -d /app ] && ls"})),
        ("tool", '{"path": "/app/a.md"}', ("read_file", {"path": "/app/a.md"})),
        ("repo_browser.open_file", '{"path": "/app/a.md", "line_start": 1}', ("read_file", {"path": "/app/a.md"})),
        ("tool", '{"path": "/app/a.md", "content": "x"}', ("write_file", {"path": "/app/a.md", "content": "x"})),
        ("tool", '{"path": "a", "old_text": "x", "new_text": "y"}', ("edit_file", {"path": "a", "old_text": "x", "new_text": "y"})),
        ("functions.ledger_update", '{"facts": ["R = 4.2 kN"]}', ("ledger_update", {"facts": ["R = 4.2 kN"]})),
        ("tool", '{"name": "check_deliverables"}', ("check_deliverables", {})),
        ("functions.check_deliverables", "", ("check_deliverables", {})),
    ):
      with self.subTest(to=to, body=body):
        self.assertEqual(self.one(call % (to, body)), expected)
    # the call mark tells that it is one, also without a recipient
    self.assertEqual(self.take('<|channel|>commentary code<|message|>{"command": "ls"}<|call|>'), ("", [ls]))

  def test_a_tools_own_argument_called_name_is_no_wrapper(self):
    _, found = text_tools.take_calls('<|channel|>commentary to=functions.lookup<|message|>{"name": "ASCE 7"}<|call|>',
                                     NAMES | {"lookup"})
    self.assertEqual(found, [{"name": "lookup", "arguments": '{"name": "ASCE 7"}'}])

  def test_what_stands_beside_such_a_call_is_not_run(self):
    self.assertEqual(self.take(FINAL % "Like so:\n```bash\nrm a\n```" + seen("ls")),
                     ("Like so:\n```bash\nrm a\n```", [("bash", {"command": "ls"})]))
    shown = '{"name": "bash", "arguments": {"command": "rm a"}}'
    self.assertEqual(self.take(FINAL % shown, blocks=False), (shown, []))
    self.assertEqual(self.take(FINAL % shown), ("", [("bash", {"command": "rm a"})]))

  def test_blocks_glued_together_are_read_one_by_one(self):
    # as on 22 December: several messages came as one text, with no line end where one stops and the next begins
    bash, tool = lambda command: f"```bash\n{command}\n```", lambda call: f"```tool\n{json.dumps(call)}\n```"
    ls, cat = ("bash", {"command": "ls /app"}), ("bash", {"command": "cat /app/a.md"})
    self.assertEqual(self.take(
        "I look first." + bash("ls /app") + tool({"name": "bash", "arguments": {"cmd": "ls /app"}}) + bash("cat /app/a.md")
        + tool({"name": "read_file", "arguments": {"path": "/app/b.md"}}) + "The package `a.zip` has been created."),
                     ("I look first.", [ls, cat, ("read_file", {"path": "/app/b.md"})]))
    self.assertEqual(self.take(bash("ls /app") + bash("cat /app/a.md") + "\n" + SEEN % ""), ("", [ls, cat]))
    # a mark within a script is the script's
    script = 'python3 - <<\'PY\'\ntext = """\n```bash\nls\n```\n"""\nPY'
    self.assertEqual(self.take(bash(script) + tool({"name": "check_deliverables", "arguments": {}}) + "Done."),
                     ("", [("bash", {"command": script}), ("check_deliverables", {})]))
    code = 'print("""\n```text of the file\n```bash is a shell\n""")'
    self.assertEqual(self.take(f"```python\n{code}\n```"),
                     ("", [("bash", {"command": f"python3 - <<'FORGE_PYTHON'\n{code}\nFORGE_PYTHON"})]))

  def test_prose_behind_a_python_block(self):
    ran = lambda code: ("bash", {"command": f"python3 - <<'FORGE_PYTHON'\n{code}\nFORGE_PYTHON"})
    for code in ("print(1)", 'text = """# Memo\n```Load of the wall\n4.2 kip\n"""\nprint(text)'):
      with self.subTest(code):
        self.assertEqual(self.take(f"```python\n{code}\n```Now the next one.```python\nprint(2)\n```"), ("", [ran(code), ran("print(2)")]))

  def test_a_block_quoted_in_a_sentence_is_no_call(self):
    for said in ('Both files are saved. The call I used was ```json\n{"name": "write_file", "arguments": {"path": "memo.md", "content": "..."}}\n```',
                 "All is done. To clear it run ```bash\nrm -rf output\n```"):
      with self.subTest(said[:40]):
        self.assertEqual(self.take(said), (said, []))

  def test_the_start_of_a_block_in_a_written_text_is_no_end(self):
    text = "# Memo\n```text\nload 4.2 kip"
    call = '```tool\n{"name": "write_file", "arguments": {"path": "a.md", "content": "%s"}}\n```'
    self.assertEqual(self.take(call % text), ("", [("write_file", {"path": "a.md", "content": text})]))
    self.assertEqual(self.take(call % "x" + "Saved it."), ("", [("write_file", {"path": "a.md", "content": "x"})]))
    whole = "# Memo\n```text\nload 4.2 kip\n```"
    self.assertEqual(self.take(call % whole), ("", [("write_file", {"path": "a.md", "content": whole})]))
    script = f'echo "{whole}" > a.md\nls'
    self.assertEqual(self.take(f"```bash\n{script}\n```"), ("", [("bash", {"command": script})]))

  def test_a_call_that_names_no_tool(self):
    ls = ("bash", {"command": "ls -R /app"})
    block, spoken = "```bash\nls -R /app\n```", '```tool\n{"name": "check_deliverables", "arguments": {}}\n```'
    for to in ("", " to=tool code", " to=functions code"):
      call = f"<|start|>assistant<|channel|>commentary{to}<|message|>%s<|call|>"
      with self.subTest(to):
        self.assertEqual(self.take(call % block), ("", [ls]))
        self.assertEqual(self.take(call % "ls -R /app"), ("", [ls]))
        self.assertEqual(self.take(call % spoken), ("", [("check_deliverables", {})]))
        self.assertEqual(self.take(FINAL % block + call % "ls -R /app"), ("", [ls]), "shown first, then sent off")
        self.assertIn("names no tool", self.one(call % "I will now read the files."))
        self.assertEqual(self.take(call % ""), ("", []), "what is left of a lost call is an empty answer")

  def test_the_same_call_twice_in_a_row_is_one(self):
    ls, make = ("bash", {"command": "ls"}), ("bash", {"command": "make"})
    text = "\n".join(f"```bash\n{c}\n```" for c in ("ls", "ls", "make", "ls", "ls", "ls"))
    self.assertEqual(self.take(text), ("", [ls, make, ls]))
    text = "\n".join(f"```bash\n{c}\n```" for c in ("ls", "pwd", "ls", "make", "pwd", "ls", "make"))
    self.assertEqual([args["command"] for _, args in self.take(text)[1]], ["ls", "pwd", "make", "pwd", "ls", "make"],
                     "nothing is read twice before something may have changed")
    self.assertEqual(self.take(seen("ls") + seen("ls") + seen("make")), ("", [ls, make]))

  def test_python_code_runs_through_the_shell(self):
    code = "import math\nprint(math.pi)"
    ran = ("bash", {"command": f"python3 - <<'FORGE_PYTHON'\n{code}\nFORGE_PYTHON"})
    self.assertEqual(self.one(f"<|channel|>analysis to=python code<|message|>{code}<|call|>"), ran)
    self.assertEqual(self.one("<|channel|>commentary to=functions.python<|message|>" + json.dumps({"code": code}) + "<|call|>"), ran)

  def test_a_folder_given_beside_the_command_is_used(self):
    _, args = self.one('<|channel|>commentary to=container.exec code<|message|>'
                       + json.dumps({"cmd": ["bash", "-lc", "cat <<'EOF'\n$PWD\nEOF\npwd"], "workdir": "/tmp"}) + "<|call|>")
    self.assertEqual(subprocess.run(["bash", "-c", args["command"]], capture_output=True, text=True, check=True).stdout,
                     "$PWD\n/tmp\n")

  def test_messages_without_an_end_mark_stay_apart(self):
    self.assertEqual(self.take("<|channel|>commentary<|message|>I list them.<|channel|>commentary to=functions.bash"
                               '<|message|>{"command":"ls"}<|start|>assistant<|channel|>final<|message|>Listed.'),
                     ("I list them.\n\nListed.", [("bash", {"command": "ls"})]))
    self.assertEqual(self.take("<|start|>assistant to=functions.bash<|start|>assistant<|channel|>final<|message|>Done."),
                     ("Done.", []), "a header that never became a message")
    stripped = 'commentary to=functions.bash json{"command":"echo commentary to=tool {}"} Listed.'
    self.assertEqual(self.take(stripped), ("Listed.", [("bash", {"command": "echo commentary to=tool {}"})]))

  def test_a_mark_inside_a_command_belongs_to_the_command(self):
    call = "<|channel|>commentary to=bash code<|message|>%s<|call|>"
    for command in ("cat > n.md <<'EOF'\nTokens: <|end|> closes, <|start|> opens.\nEOF", "rm -f build/<|end|>*",
                    "sed -i 's/<|message|>//' a.txt", "grep -c '<|call|>' log.txt", "echo <|end|>", "ls '<|channel|>' <|constrain|>x"):
      with self.subTest(command):
        self.assertEqual(self.take(call % command, literal=True), ("", [("bash", {"command": command})]))
        as_json = SEEN % json.dumps({"name": "bash", "arguments": {"command": command}})
        self.assertEqual(self.take(as_json, literal=True), ("", [("bash", {"command": command})]))
        block = f"```bash\n{command}\n```"
        for text in (block, FINAL % block):  # also from a model that knows no such markup
          self.assertEqual(self.take(text, literal=True), ("", [("bash", {"command": command})]))
    bare = 'commentary to=functions.bash json{"command": "echo \\"<|message|>\\""}'  # the only mark is the command's
    self.assertEqual(self.take(bare, literal=True), ("", [("bash", {"command": 'echo "<|message|>"'})]))
    for text in ("The token <|end|> closes a message and <|start|> opens one.", "It ends with <|return|>.",
                 "Between messages stand <|end|><|start|> and nothing else.", "<|channel|> opens the name of a channel."):
      self.assertEqual(self.take(text, literal=True), (text, []))
      self.assertEqual((text_tools.plain(text), text_tools.marked(text)), (text, False))

  def test_a_channel_by_another_name(self):
    self.assertEqual(self.take("<|start|>assistant<|channel|>comment to=functions.bash<|message|>ls<|call|>"),
                     ("", [("bash", {"command": "ls"})]))
    self.assertEqual(self.take("<|channel|>answer<|message|>Done.<|return|>"), ("Done.", []))
    self.assertEqual(self.take("<|message|>Done.<|return|>"), ("Done.", []))

  def test_marks_that_are_missing_or_too_many(self):
    for text in ("assistant<|channel|>final<|message|>Done.", "Done.<|return|>", "<|channel|>final<|message|>Done.<|end|><|return|>",
                 " \n<|start|>assistant<|channel|>final<|message|>Done.<|return|>\n", "<|channel|>final<|message|>Done.<|end|>assistant"):
      with self.subTest(text):
        self.assertEqual(self.take(text), ("Done.", []))
        self.assertEqual(text_tools.plain(text), "Done.")
    self.assertEqual(self.take("<|channel|>commentary<|message|>One.<|end|><|end|><|start|>assistant<|channel|>final<|message|>Two."),
                     ("One.\n\nTwo.", []))
    self.assertEqual(self.take('I look first.<|channel|>commentary to=functions.bash<|message|>{"command":"ls"}<|call|>'),
                     ("I look first.", [("bash", {"command": "ls"})]))

  def test_a_time_limit_that_makes_no_sense_is_left_out(self):
    for value, kept in (("1e999", None), ("NaN", None), ("-5", None), ("true", None), ('"90"', None), ("0", None), ("0.2", 1),
                        ("3600", 3600), ("600000", 600)):
      _, args = self.one('<|channel|>commentary to=bash<|message|>{"command": "ls", "timeout": %s}<|call|>' % value)
      self.assertEqual(args, {"command": "ls", **({"timeout_sec": kept} if kept else {})}, value)

  def test_several_calls_in_one_answer(self):
    both = [("bash", {"command": "ls"}), ("bash", {"command": "pwd"})]
    one, two = '{"name": "bash", "arguments": {"command": "ls"}}', '{"name": "bash", "arguments": {"command": "pwd"}}'
    parallel = {"tool_uses": [{"recipient_name": "functions.bash", "parameters": {"command": c}} for c in ("ls", "pwd")]}
    for text in (seen("ls") + seen("pwd"), SEEN % f"{one}\n{two}", SEEN % f"[{one}, {two}]", SEEN % f"{one},\n{two};",
                 '<|channel|>commentary to=shell<|message|>{"command": "ls"}{"command": "pwd"}<|call|>',
                 f"<|channel|>commentary to=multi_tool_use.parallel <|constrain|>json<|message|>{json.dumps(parallel)}<|call|>"):
      with self.subTest(text):
        self.assertEqual(self.take(text), ("", both))
    self.assertIn("more behind the first call", self.one(SEEN % f"{one} and {two}"))
    self.assertEqual(self.one('<|channel|>commentary to=shell<|message|>{"commands": ["cd /app", "ls -la"]}<|call|>'),
                     ("bash", {"command": "cd /app\nls -la"}))
    self.assertEqual(len(self.take("".join(seen(f"make step{i}") for i in range(7)))[1]), 7, "how many of them run: test_batch.py")

  def test_a_backslash_that_json_does_not_know_is_kept(self):
    command = r"echo \$HOME | grep -E '\d+\.\d' \\ \"x\"" + "\n"
    broken = SEEN % ('{"name": "bash", "arguments": {"command": "echo \\$HOME | grep -E \'\\d+\\.\\d\' \\\\\\\\ \\\\\\"x\\\\\\"\\n"}}')
    self.assertEqual(self.one(broken), ("bash", {"command": command}))
    self.assertEqual(self.one(SEEN % r'{"command": "python3 - <<PY\nimport re\nnumber = r\"\d\"\nPY"}'),
                     ("bash", {"command": 'python3 - <<PY\nimport re\nnumber = r"\\d"\nPY'}))
    # could be meant in two ways: the model has to say it again
    for command in (r"echo \'x\'", r"echo '$\nabla \cdot E$' > a.md", r"echo '$\nu \cdot 2$' > a.md",
                    r"grep -E '\bkN\b\s+\d' a.txt", r"echo '\alpha \times 2' > a.tex", r"echo \upsilon"):
      error = self.one(SEEN % ('{"name": "bash", "arguments": {"command": "%s"}}' % command))
      self.assertIn("not valid JSON", error)
      self.assertIn("```bash block", error)
    self.assertNotIn("block", self.one(SEEN % r'{"command": "\d\t"}', blocks=False), "with native calls no block is run")

  def test_what_cannot_be_run_is_told_to_the_model(self):
    call = "<|channel|>commentary to=%s code<|message|>%s<|call|>"
    for to, body, words in (
        ("browser.search", '{"query": "ASCE 7"}', "no tool named 'browser.search'"),
        ("repo_browser.print_tree", '{"path": "/app"}', "no tool named"),
        ("tool", '{"name": "read_files", "arguments": {}}', "no tool named 'read_files'"),
        ("tool", '{"name": "bash", "arguments": {"command": "ls"}', "not valid JSON"),
        ("tool", '{"name": "bash", "arguments": "{\\"command\\": "}', "not valid JSON"),
        ("functions.read_file", "/app/a.md", "must be a JSON object"),
        ("functions.bash", "", "no command"),
        ("python", "", "no code"),
        ("tool", '{"path": ""}', "no tool named"),
    ):
      with self.subTest(to=to, body=body):
        error = self.one(call % (to, body))
        self.assertIsInstance(error, str)
        self.assertIn(words, error)
        self.assertTrue(error.startswith("error: nothing was run"), error)
    _, found = text_tools.take_calls(call % ("browser.search", '{"query": "ASCE 7"}'), NAMES)
    self.assertEqual((found[0]["name"], found[0]["arguments"]), ("browser_search", '{"query": "ASCE 7"}'),
                     "a name that an endpoint takes back")

  def test_a_call_cut_off_at_the_output_limit_is_not_run(self):
    whole = seen("touch wrong")
    self.assertIn("cut off", self.one(whole[:-20], cut=True))
    self.assertEqual(self.one(whole, cut=True), ("bash", {"command": "touch wrong"}), "it ended in time")
    self.assertIn("not valid JSON", self.one(whole[:-20]))

  def test_text_without_markup_stays_as_it_is(self):
    for text in ("The load path is to=the wall {see 2.1}.", "a <b> c", "Use <|x|> here", "", "commentary to=x {y}"):
      self.assertEqual(self.take(text), (text, []))
      self.assertEqual(text_tools.plain(text), text)
      self.assertFalse(text_tools.marked(text))

  def test_a_long_run_of_marks_takes_no_time(self):
    began = time.monotonic()
    for text in ("<|start|>assistant<|channel|>" * 20000, "<|channel|>commentary to=x" * 20000, "to=" * 50000,
                 "commentary to=a{" * 20000, SEEN % ("{" * 50000), SEEN % ("[" * 50000), "\\" * 100001,
                 "```json\n" + "[" * 50000 + "\n```", '{"name":' * 50000, "commentary to=a" + " " * 100000,
                 "<|channel|>final<|message|>" + "<|end|>x" * 30000, SEEN % ("{} " * 30000), SEEN % ('{"a' * 30000)):
      text_tools.take_calls(text, NAMES)
      text_tools.plain(text)
    self.assertLess(time.monotonic() - began, 5)


class RunTest(unittest.TestCase):

  def play(self, script, task=TASK, first=0, review="off", name="output/memo.md", total=1200.0, **patches):
    s, work = rig.session(task, total)
    self.path = os.path.join(work, name)
    r = Rig(script(self.path))
    self.addCleanup(r.close)
    rig.OUTSIDE.clear()
    rig.rescue_check.EVENTS.clear()

    async def no_pause(agent, seconds):
      del agent, seconds

    with mock.patch.object(harness, "REVIEW_MODE", review), mock.patch.object(harness, "FORM_FIRST", first), \
         mock.patch.multiple(harness.Agent, pause=no_pause, **patches):
      answer = r.drive(lambda: harness.Agent(s).run())
    self.assertEqual(rig.OUTSIDE, [])
    self.bodies = [c["body"] for c in r.mock.chats]
    self.assertNotIn("<|", json.dumps([b["messages"] for b in self.bodies]) + answer, "the markup never goes back")
    self.nudges = rig.rescue_check.events("unfinished")
    return answer

  def written(self):
    with open(self.path, encoding="utf-8") as f:
      return f.read()

  def steps(self, path):
    return ["ls -la", f"cat > {path} <<'EOF'\n{MEMO}EOF", f"cat {path}"]

  def follow(self, commands, say=lambda command: seen(command), final=FINAL % DONE):
    """A model that makes one call per answer in the markup, then ends."""
    def answers(body, n):
      del n
      done = results(body)
      return gateway(body, {"content": say(commands[done]) if done < len(commands) else final})
    return answers

  def test_a_run_in_the_shape_of_kaggle(self):
    for first in range(len(harness.FORMS)):  # in every form of the request
      with self.subTest(harness.FORMS[first][0]):
        self.assertEqual(self.play(lambda path: self.follow(self.steps(path)), first=first), DONE)
        self.assertEqual(self.written(), MEMO)
        self.assertEqual(len(self.bodies), 4)
        self.assertEqual([bool(b.get("tools")) for b in self.bodies], [not harness.FORMS[first][2]] * 4)
        self.assertEqual({e.get("markup") for e in rig.rescue_check.events("call")}, {True})
        self.assertEqual(self.nudges, [])

  def test_lost_calls_then_the_markup_as_on_22_december(self):
    def script(path):
      told = self.follow(self.steps(path))
      return lambda body, n: gateway(body) if body.get("tools") else told(body, n)

    self.assertEqual(self.play(script), DONE)
    self.assertEqual(self.written(), MEMO)
    said = "\n".join(str(m["content"]) for m in self.bodies[-1]["messages"] if m["role"] == "assistant")
    self.assertIn("```bash\nls -la\n```", said, "its own call comes back as a block")

  def test_an_answer_that_cannot_be_read_is_recorded(self):
    with mock.patch.object(harness, "trace") as trace:
      self.assertEqual(self.play(lambda path: lambda body, n: gateway(
          body, {"content": SEEN % "Now the files." if n == 1 else seen(f"echo B1 > {path}") if n == 2 else FINAL % DONE})), DONE)
    events = [c.kwargs for c in trace.call_args_list if c.args[0] == "unread_call"]
    self.assertEqual([("Now the files." in e["text"], len(e["errors"])) for e in events], [(True, 1)])

  def test_a_summary_written_before_the_output_is_not_the_answer(self):
    def script(path):
      return lambda body, n: gateway(
          body, {"content": f"I write it.```bash\necho B1 > {path}\n```The memo is complete and checked." if n == 1 else DONE})

    self.assertEqual(self.play(script, first=len(harness.FORMS) - 1), DONE)
    self.assertEqual((self.written(), len(self.bodies)), ("B1\n", 2))
    self.assertIn("I write it.", str(self.bodies[-1]["messages"]))
    self.assertNotIn("complete and checked", str(self.bodies[-1]["messages"]))

  def test_a_block_beside_the_markup_is_run_in_the_text_form_only(self):
    def script(path):
      return self.follow([f"echo B1 > {path}"], final=FINAL % f"{DONE}\n```bash\nrm {path}\n```")

    self.assertEqual(self.play(script), f"{DONE}\n```bash\nrm {self.path}\n```")
    self.assertTrue(os.path.exists(self.path), "with native calls a block in the summary is only text")

  def test_a_native_call_goes_before_one_in_the_text(self):
    def script(path):
      def answers(body, n):
        if n == 1:
          return rig.events({"content": seen(f"echo wrong > {path}")}, {"tool_calls": [
              {"index": 0, **calls(f"echo B1 > {path}")["tool_calls"][0]}]}, finish="tool_calls")
        return gateway(body, {"content": DONE})
      return answers

    self.assertEqual(self.play(script), DONE)
    self.assertEqual(self.written(), "B1\n")

  def test_a_summary_that_repeats_a_call_ends_the_run(self):
    def script(path):
      return lambda body, n: gateway(body, {"content": seen(f"echo B1 > {path}") if n == 1 else
                                            f"<|channel|>commentary<|message|>{DONE}<|end|>" + seen("echo recheck")})

    kept = []
    finish = harness.Agent.finish

    async def noted(agent, why, answered=False):
      kept.append(agent.messages[-1])
      return await finish(agent, why, answered)

    self.assertEqual(self.play(script, first=2, finish=noted), DONE)
    self.assertEqual(len(self.bodies), 4)
    self.assertEqual(kept, [{"role": "assistant", "content": DONE}], "without the call and its markup")

  def test_an_answer_in_two_parts(self):
    def script(path):
      def answers(body, n):
        parts = {1: ("The memo is", "length"), 2: (None, "stop"), 3: (" planned.", "stop"), 4: (" Not yet.", "stop"),
                 5: (seen(f"echo B1 > {path}"), "stop")}
        content, finish = parts.get(n, (DONE, "stop"))
        return gateway(body, {"content": content}, finish=finish)
      return answers

    stops = []
    unfinished = harness.Agent.unfinished

    async def noted(agent, text):
      stops.append(text)
      return await unfinished(agent, text)

    self.assertEqual(self.play(script, unfinished=noted), DONE, "the parts end with the note")
    self.assertEqual(stops, ["The memo is planned.", "Not yet.", DONE])

  def test_the_closing_summary_makes_no_call(self):
    r = Rig(lambda body, n: gateway(body, {"content": seen("ls") if n % 2 else FINAL % DONE}))
    self.addCleanup(r.close)

    async def turn(form):
      agent = harness.Agent(rig.session(TASK)[0])
      agent.messages, agent.form = [{"role": "user", "content": "made-up"}], form
      replies = [await agent.complete(tool_choice="none", head="") for _ in range(2)]
      return [(reply.text, len(reply.calls)) for reply in replies]

    for form in (0, 2):
      self.assertEqual(r.drive(lambda form=form: turn(form)), [("", 0), (DONE, 0)])

  def test_the_reviewer_and_the_writer_are_read_without_the_markup(self):
    r = Rig(lambda body, n: gateway(body, {"content": "<|channel|>analysis<|message|>Hm.<|end|>" + FINAL % '{"findings": []}'}))
    self.addCleanup(r.close)

    async def both():
      agent = harness.Agent(rig.session(TASK)[0])
      agent.messages = [{"role": "user", "content": "made-up"}]
      return await agent.review_call("system", "prompt", 20), await agent.writer_call([], "")

    self.assertEqual(r.drive(both), ('{"findings": []}',) * 2)
    r.mock.script = lambda body, n: gateway(body, {"content": SEEN % '{"findings": []}'})
    self.assertEqual([harness.parse_findings(text) for text in r.drive(both)], [[], []], "a review sent as a call is read too")

  def test_the_form_to_begin_with(self):
    for name, first in (("text", 2), ("", 0), ("nonsense", 0)):
      said = subprocess.run([sys.executable, "-c", "import harness; print(harness.FORM_FIRST)"], cwd=rig.ROOT, check=True,
                            env={**os.environ, "TOOL_FORM": name}, capture_output=True, text=True).stdout
      self.assertEqual(said, f"{first}\n")
    with mock.patch.object(harness, "FORM_FIRST", 2):
      self.assertEqual(harness.Agent(rig.session(TASK)[0]).form, 2)
      with mock.patch.object(harness, "RESPONSES_MODELS", ("gpt-oss",)), mock.patch.object(harness, "MODEL", "gpt-oss-120b"):
        self.assertEqual(harness.Agent(rig.session(TASK)[0]).form, 0, "the Responses API has no such form")

  def test_the_mock_rehearses_the_text_form_too(self):
    for first in (0, 2):
      self.play(lambda path: kaggle_proxy.rehearse, first=first)
      self.assertIn("MOCK rehearsal", self.written())
      self.assertEqual(len(self.bodies), 2)

  # --- a stop before the files are there ----------------------------------------

  def test_a_plan_is_not_the_end(self):
    def script(path):
      def answers(body, n):
        if n == 1:
          return gateway(body, {"content": "I will read the drawings and then write the memo."})
        if results(body) < 1:
          return gateway(body, calls(f"cat > {path} <<'EOF'\n{MEMO}EOF"), finish="tool_calls")
        return gateway(body, {"content": DONE})
      return answers

    self.assertEqual(self.play(script), DONE)
    self.assertEqual(self.written(), MEMO)
    self.assertEqual([(e["n"], e["paths"]) for e in self.nudges], [(1, [self.path])])
    note = self.bodies[1]["messages"][-1]
    self.assertEqual(note["role"], "user")
    self.assertRegex(note["content"], re.escape(f"missing or empty: {self.path}. About ") + r"(19|20) minutes")

  def test_a_model_that_will_not_go_on_is_asked_twice(self):
    long = "The memo needs a load that the task does not give, so I wrote none. " * 3
    answer = self.play(lambda path: lambda body, n: gateway(body, {"content": long if n == 1 else f"No. ({n})"}))
    self.assertEqual(len(self.bodies), 3)
    self.assertTrue(answer.startswith(f"No. (3)\n\nNo. (2)\n\n{long.strip()}"), "nothing it said is lost")
    self.assertIn("Repairs made by the agent harness", answer)

  def test_the_same_answer_again_is_not_said_twice(self):
    answer = self.play(lambda path: lambda body, n: gateway(body, {"content": {1: "No load is given.", 2: "No load"}.get(
        n, "I wrote nothing: No load is given.")}))
    self.assertTrue(answer.startswith("I wrote nothing: No load is given.\n\nDeliverables:"), answer)
    answer = self.play(lambda path: lambda body, n: gateway(body, {"content": ["No load is given.", "No load", "is given."][n - 1]}))
    self.assertTrue(answer.startswith("No load is given.\n\nDeliverables:"), answer)

  def test_the_note_goes_out_a_limited_number_of_times(self):
    def answers(body, n):
      return gateway(body, calls("echo next"), finish="tool_calls") if n % 2 else gateway(body, {"content": f"Step {n}."})

    answer = self.play(lambda path: answers)
    self.assertEqual(len(self.nudges), harness.UNFINISHED_MAX)
    self.assertEqual(len(self.bodies), 2 * harness.UNFINISHED_MAX + 2)
    self.assertTrue(answer.startswith(f"Step {2 * harness.UNFINISHED_MAX + 2}."), "after a call the newer answer stands")

  def test_no_note_without_a_missing_file_or_without_time(self):
    done = lambda path: lambda body, n: gateway(body, {"content": DONE})
    self.assertEqual(self.play(done, task="Say whether beam B1 passes."), DONE)
    self.assertEqual(len(self.bodies), 1)
    self.play(done, total=harness.REVIEW_FIX_MIN_SEC + 10)
    self.assertEqual((len(self.bodies), self.nudges), (1, []))

  def test_no_note_once_no_call_can_be_paid(self):
    s, _ = rig.session(TASK)
    r = Rig()
    self.addCleanup(r.close)

    async def notes():
      agent = harness.Agent(s)
      agent.total_time = 1200
      agent.ledger.add_deliverable("/app/output/memo.md")
      first = await agent.unfinished("a plan")
      agent.budget_stop = "used up"
      return first, await agent.unfinished("a plan")

    first, second = r.drive(notes)
    self.assertIn("/app/output/memo.md", first)
    self.assertEqual(second, "")

  def test_an_empty_file_is_not_there_yet(self):
    def script(path):
      told = [f": > {path}", None, f"echo B1 > {path}", None]
      return lambda body, n: gateway(body, {"content": seen(told[n - 1]) if told[n - 1] else DONE})

    self.assertEqual(self.play(script), DONE)
    self.assertEqual((len(self.nudges), self.written()), (1, "B1\n"))

  def test_a_name_without_a_folder_may_be_saved_elsewhere(self):
    task = "Write the beam memo and save it as memo.md."
    for name, asked in (("output/memo.md", 0), ("output/other.md", 2)):
      with self.subTest(name):
        def script(path, name=name):
          return self.follow([f"cd {os.path.dirname(os.path.dirname(path))} && echo B1 > {name}"], final=DONE)

        self.play(script, task=task, name=name)
        self.assertEqual(len(self.nudges), asked)

  def test_the_note_comes_before_the_reviewer(self):
    asked = []

    async def quick_review(agent, until):
      del until
      asked.append(os.path.exists(next(iter(agent.ledger.deliverables))))
      return None, {"result": "clean"}

    def script(path):
      def answers(body, n):
        return gateway(body, {"content": DONE if n != 2 else seen(f"echo B1 > {path}")})
      return answers

    self.assertEqual(self.play(script, review="quick", quick_review=quick_review), DONE)
    self.assertEqual((asked, len(self.nudges)), ([True], 1), "it reads files that are there")


if __name__ == "__main__":
  unittest.main()
