# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""An answer that holds several commands: those that only read all run, one that
writes waits until the model has seen what the files say, and nothing runs behind
a command that failed. On 22 Dec 2026 a limit of five blocks refused 75 of them."""

import json
import unittest
from unittest import mock

import rig
from test_blank_answers import calls, gateway
from test_evidence_run import DONE, MEMO, TABLE, RunTest, save

import harness  # pylint: disable=g-bad-import-order
import text_tools  # pylint: disable=g-bad-import-order

READS = r"""
ls -la /app | head -20
cat a.md b.md
cat inputs/*.csv | sort -u | wc -l
cd /app/inputs && for f in *.txt; do echo "== $f"; head -n 40 "$f"; done
sed -n '1,200p' site/plan.csv
grep -rn "load factor" /app/inputs 2>/dev/null | head
find . -type f -name '*.pdf' -exec pdfinfo {} \;
find /app -maxdepth 2 | xargs ls -d
pdftotext -layout spec.pdf - | sed -n '1,80p'
unzip -l package.zip
unzip -p package.zip notes.md | head
tar -tzf data.tgz
tar tf data.tar
jq '.beams[] | .span' model.json
awk -F, '{s+=$3} END {print s}' loads.csv
python3 -c "import json; print(json.load(open('a.json'))['x'])"
python3 -m json.tool a.json
timeout 20 cat big.log 2>&1 | tail -5
ls /app/output 2>/dev/null || true
# what is there
if [ -f a.txt ]; then cat a.txt; else echo none; fi
wc -c $(ls *.md)
bash -lc "cat a.md | head"
python3 --version; which soffice
diff <(sort a.csv) <(sort b.csv)
""".strip().split("\n") + [
    "python3 - <<'PY'\nimport csv\nrows = list(csv.reader(open('a.csv')))\nprint(rows[:5], len(rows))\nPY",
    "python3 - << 'EOF'\nimport openpyxl\nwb = openpyxl.load_workbook('a.xlsx', data_only=True)\nfor ws in wb: print(ws.title, ws.dimensions)\nEOF",
    "cat <<'EOF'\nrm -rf is only named here\nEOF",
    "python3 - <<'PY'\nimport pandas as pd, sys\ndf = pd.read_csv('a.csv')\nprint(df.to_string())\nsys.stdout.write(str(df.shape))\nPY"]

CHANGES = r"""
echo hello > a.txt
cat a.md >> b.md
ls | tee list.txt
sed -i 's/a/b/' a.md
sed -ni.bak p a.md
rm a.md
mkdir -p out
cp a b && ls
ls; make
python3 build.py
python3 -c "open('a.txt', 'w').write('x')"
python3 -m pip install x
find . -name '*.tmp' -delete
find . -exec rm {} \;
ls *.tmp | xargs rm
unzip package.zip
tar xzf data.tgz
sort -o a.csv a.csv
awk '{print > "out.txt"}' a.csv
echo $(touch a)
echo `touch a`
bash -c "echo x > a"
recalc a.xlsx
curl -O http://127.0.0.1/a
git init
echo "unbalanced
""".strip().split("\n") + [
    "python3 - <<'PY'\nfrom pathlib import Path\nPath('a.md').write_text('x')\nPY",
    "python3 - <<'PY'\nimport openpyxl\nwb = openpyxl.Workbook()\nwb.save('a.xlsx')\nPY",
    "python3 - <<'PY'\nimport json\njson.dump({}, open('a.json', 'w'))\nPY",
    "python3 - <<'PY'\nimport pandas as pd\npd.DataFrame().to_csv('a.csv')\nPY",
    "python3 - <<'PY'\nimport os\nos.system('make')\nPY",
    "cat > a.md <<'EOF'\ntext\nEOF",
    "apply_patch <<'PATCH'\n*** Begin Patch\n*** Delete File: a.md\n*** End Patch\nPATCH"]


class OnlyReadsTest(unittest.TestCase):

  def test_commands_that_show_something(self):
    for command in READS:
      with self.subTest(command):
        self.assertTrue(text_tools.only_reads(command))

  def test_commands_that_may_change_something(self):
    for command in CHANGES:
      with self.subTest(command):
        self.assertFalse(text_tools.only_reads(command))


class BatchTest(unittest.TestCase):

  def go(self, *commands, unread=(), wait=True, fails=(), prints=10):
    """Runs an answer's commands. `unread` tells how many project files are unread
    after each command that ran. Returns for each "ran" or why it did not."""
    left, out = [9, *unread], []  # the last number stays
    batch = text_tools.Batch(lambda: left[0], wait)
    for command in commands:
      args = {"command": command}
      why = batch.refused("bash", args)
      if not why:
        left[:] = left[1:] or left
        batch.ran("bash", args, f"exit code {int(command in fails)}\n" + "x" * prints)
      out.append(why or "ran")
    self.waited = batch.waited
    return out

  def test_a_command_waits_for_the_files_read_before_it(self):
    self.assertEqual(self.go("cat a", "cat b", "make", "make check", "cat c", unread=(8, 7)),
                     ["ran", "ran", text_tools.Batch.WAIT, text_tools.Batch.AFTER, text_tools.Batch.AFTER])
    self.assertTrue(self.waited)

  def test_what_shows_no_new_file_holds_nothing_up(self):
    self.assertEqual(self.go("ls", "cat old.md", "make", "cat out.md", "make check"), ["ran"] * 5)
    self.assertFalse(self.waited)

  def test_the_wait_comes_once(self):
    self.assertEqual(self.go("cat a", "make", unread=(8,), wait=False), ["ran", "ran"])

  def test_a_script_that_opens_files_itself_holds_nothing_up(self):
    self.assertEqual(self.go("cat > build.py <<'E'\nopen('a')\nE", "python3 build.py", unread=(8,)), ["ran", "ran"])

  def test_nothing_runs_behind_a_command_that_failed(self):
    self.assertEqual(self.go("make", "make check", "cat log", fails=("make",)), ["ran", text_tools.Batch.FAILED, text_tools.Batch.FAILED])
    self.assertEqual(self.go("grep x a", "make", fails=("grep x a",)), ["ran", "ran"], "a search without a hit is no failure")

  def test_how_much_runs(self):
    most = text_tools.MAX_BLOCKS
    self.assertEqual([w == "ran" for w in self.go(*(f"make s{i}" for i in range(most + 2)))], [True] * most + [False] * 2)
    reads = [w == "ran" for w in self.go(*(f"cat f{i}" for i in range(text_tools.MAX_READS + 2)))]
    self.assertEqual(reads, [True] * text_tools.MAX_READS + [False] * 2)
    long = self.go("cat a", "cat b", "cat c", prints=text_tools.MAX_READ_CHARS // 2)
    self.assertEqual([w == "ran" for w in long], [True, True, False])

  def test_other_tools(self):
    batch = text_tools.Batch(lambda: 0)
    self.assertTrue(batch.reading("read_file", {"path": "a"}) and batch.reading("check_deliverables", {}))
    self.assertFalse(batch.reading("write_file", {"path": "a", "content": ""}) or batch.reading("edit_file", {}))


class AnswerTest(RunTest):
  """The same in a run where the model writes its commands as text."""

  def answer(self, *commands, end=""):
    return lambda body: gateway(body, {"content": "\n".join(f"````bash\n{c}\n````" for c in commands) + end})

  def results(self, body):
    return [m["content"] for m in body["messages"] if m["role"] == "user" and "[output of" in m["content"]]

  def play(self, *turns, **more):
    return super().play(*turns, mode=more.pop("mode", "observe"), FORM_FIRST=2, **more)

  def test_all_that_is_read_then_what_was_written_unseen(self):
    """As in the run of 22 Dec: listings, files and the build script in one answer."""
    write = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]
    reads = ["ls -R inputs", "head -3 inputs/soil_report.txt", "cat inputs/survey_log.txt", "pwd", "date", "whoami", "uname"]
    answer = self.play(self.answer(*reads, *write), self.answer(*write), DONE)
    first = "\n".join(self.results(self.model.bodies[1]))
    self.assertIn("Depth 1 ft", first)
    self.assertIn("Point P39", first)
    self.assertEqual((first.count("before you saw the output above"), first.count("the block before it was not")), (1, 1))
    self.assertEqual((answer, len(self.model.bodies), self.read("output/table.csv")), (DONE, 3, TABLE.format("0.057")))

  def test_a_model_that_goes_on_like_this_is_not_held_up_twice(self):
    self.play(self.answer("cat inputs/soil_report.txt", "echo one > output/memo.md"),
              self.answer("cat inputs/survey_log.txt", "echo two > output/memo.md"), DONE)
    self.assertEqual(self.read("output/memo.md"), "two\n")

  def test_calls_that_are_no_text_run_as_before(self):
    with mock.patch.object(harness, "FORM_FIRST", 0):
      RunTest.play(self, lambda body: gateway(body, calls("cat inputs/soil_report.txt", save("output/memo.md", MEMO)), finish="tool_calls"),
                   DONE, mode="observe")
    self.assertEqual(self.read("output/memo.md").strip(), MEMO.strip())

  def test_a_command_that_was_not_run_proves_no_reading(self):
    self.play(self.answer("ls inputs"), self.answer("cat inputs/soil_report.txt", "cat inputs/survey_log.txt > output/memo.md"), DONE)
    self.assertEqual(self.looks()["answer"]["sources"], {"extracted": 1, "listed": 1}, self.results(self.model.bodies[1]))

  def test_the_name_of_a_tool_as_a_command(self):
    self.play(self.answer("check_deliverables"), DONE)
    self.assertIn("memo.md", "\n".join(self.results(self.model.bodies[1])))
    self.assertNotIn("command not found", json.dumps(self.model.bodies[1]["messages"]))


if __name__ == "__main__":
  unittest.main()
