# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
"""How the harness plans when the budget for its model calls goes faster than its
time: in the dev runs of 22 Dec 2026 a task's money was gone after 500 to 640 of
its 1,200 seconds, and two of five tasks ended without a finished file. Made-up
data, a scripted model, loopback only."""

import re
import unittest
from unittest import mock

import rig
from test_blank_answers import calls, gateway
from test_evidence_run import DONE, MEMO, TABLE, RunTest, save

import harness  # pylint: disable=g-bad-import-order

httpx, openai = rig.rescue_check.httpx, harness.openai
BOTH = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.057"))]
LOOK, READ = ["cat inputs/soil_report.txt"], ["cat inputs/soil_report.txt inputs/survey_log.txt"]


class PaceRun(RunTest):

  def spend(self, shares, *turns, **more):
    """A run whose n-th answer says that this share of the money is gone; the last share holds from then on."""
    told, start = [], rig.kaggle_proxy.Proxy.tell

    def tell(proxy, rid):
      del proxy, rid
      told.append(shares[min(len(told), len(shares) - 1)])
      return {} if told[-1] is None else {harness.SPENT_HEADER: f"{told[-1]:.3f}"}

    self.assertEqual(start(None, "x"), {}, "most endpoints say nothing of money")
    with mock.patch.object(rig.kaggle_proxy.Proxy, "tell", tell):
      return self.play(*turns, **more)

  def told(self, pattern):
    """The harness's messages that fit, once each, with the number of answers before."""
    out = {}
    for n, body in enumerate(self.model.bodies):
      for m in body["messages"]:
        if m["role"] != "system" and (found := re.search(pattern, str(m.get("content")))):
          out.setdefault(found[0], n)
    return out


class IssueTest(PaceRun):
  """The last gate: what is still open in the files is said while there is money for one more command."""

  OPEN = save("output/memo.md", MEMO + "\nThe drift at grid B is [OPEN: the survey of grid B].\n")
  CLOSED = save("output/memo.md", MEMO + "\nThe drift at grid B was not measured.\n")

  def gate(self):
    [(told, n)] = self.told(r"(?s)\[harness\] ISSUE phase: .*?with your summary\.").items()
    return told.replace(self.work, "/app"), n

  def test_it_names_the_open_points(self):
    self.spend([0.1, 0.2, 0.9], READ, [self.OPEN, BOTH[1]], LOOK, [self.CLOSED], DONE)
    told, n = self.gate()
    self.assertEqual(n, 3)
    self.assertRegex(told, r"stop new work\. These points are still open in the saved files\. Settle them now with one or two commands, or say in the file what is"
                           r" open:\n- /app/output/memo\.md still says OPEN in 1 place \(the survey of grid B\).*\nThen make sure every deliverable is complete")
    self.assertEqual([e["points"] for e in rig.rescue_check.events("issue")], [1])

  def test_it_is_short_when_nothing_is_open(self):
    self.spend([0.1, 0.2, 0.9], READ, BOTH, LOOK, DONE)
    self.assertIn("stop new work. Make sure every deliverable is complete and saved, update the ledger facts", self.gate()[0])
    self.assertEqual(rig.rescue_check.events("issue"), [])

  def test_a_draft_of_the_harness_is_named(self):
    with mock.patch.object(harness.forge, "unrevised", lambda d: d.path.endswith("table.csv")):
      self.spend([0.1, 0.2, 0.9], READ, BOTH, LOOK, DONE)
    self.assertIn("- /app/output/table.csv is still the draft that the harness made from your text\nThen make sure", self.gate()[0])


class PaceTest(PaceRun):

  def test_what_is_left_is_said_after_each_result(self):
    self.spend([0.0, 0.12, 0.31], LOOK, LOOK, BOTH, DONE)
    self.assertEqual(self.told(r"\n\[.* left\]"), {
        "\n[19 minutes left]": 1, "\n[19 minutes and 88% of the budget for model calls left]": 2,
        "\n[19 minutes and 69% of the budget for model calls left]": 3})
    self.assertEqual([e["spent"] for e in rig.rescue_check.events("call")][:4], [0.0, 0.12, 0.31, 0.31])

  def test_without_a_word_of_money_only_the_clock_counts(self):
    self.spend([None], LOOK, LOOK, BOTH, DONE)
    self.assertEqual(self.told(r"\n\[.* left\]"), {"\n[19 minutes left]": 1})
    self.assertEqual(self.told(r"is gone"), {})

  def test_the_files_are_asked_for_by_the_money(self):
    shares = [0.10, 0.29, 0.31, 0.32, 0.36, 0.37, 0.38, 0.39, 0.40, 0.51, 0.55, 0.62, 0.62]
    with mock.patch.object(harness, "BY_TEXT_MAX", 0):
      self.spend(shares, *[LOOK] * len(shares), BOTH, DONE)
    self.assertEqual(self.told(r"\d+% of the budget for model calls is gone and (?:\w+ )+\w+"), {
        "31% of the budget for model calls is gone and you have not written any deliverable yet": 3,
        "36% of the budget for model calls is gone and you have not written any deliverable yet": 5,
        "37% of the budget for model calls is gone and none of the deliverables exists yet": 6,
        "51% of the budget for model calls is gone and these deliverables still do not exist": 10,
        "62% of the budget for model calls is gone and these deliverables still do not exist": 12})

  def test_no_demand_once_the_files_are_there(self):
    self.spend([0.10, 0.35, 0.55, 0.62, 0.72], BOTH, LOOK, LOOK, LOOK, LOOK, DONE)
    self.assertEqual(self.told(r"is gone and"), {})

  def test_no_fix_round_without_the_money_for_it(self):
    wrong = [save("output/memo.md", MEMO), save("output/table.csv", TABLE.format("0.896"))]
    self.assertTrue(self.spend([0.10, 0.95], LOOK, wrong, DONE, "never asked").startswith(DONE))
    self.assertEqual((len(self.model.bodies), self.notes()), (3, []))
    self.assertIn("too little of the budget for model calls is left", rig.rescue_check.events("review")[0]["result"])
    self.spend([0.10, 0.50], LOOK, wrong, DONE, BOTH, DONE)
    self.assertEqual(len(self.notes()), 1, "with half of it left there is one")
    self.assertIn("and 50% of the budget for model calls are left", self.notes()[0])

  def test_the_tokens_of_all_calls_have_a_limit_too(self):
    # each made-up answer reports 108 tokens
    self.spend([None], LOOK, LOOK, BOTH, DONE, TOKENS_CAP=1080)
    self.assertEqual(self.told(r"\n\[.* left\]"), {
        f"\n[19 minutes and {n}% of the budget for model calls left]": k for k, n in ((1, 90), (2, 80), (3, 70))})


  def test_a_share_that_falls_again_is_believed(self):
    self.spend([0.10, 0.80, 0.40, 0.41], LOOK, LOOK, LOOK, BOTH, DONE)
    self.assertEqual(list(self.told(r"\d+% of the budget for model calls left")), [
        f"{n}% of the budget for model calls left" for n in (90, 20, 60, 59)])

  def test_nothing_leaves_the_conversation_in_the_last_quarter_of_the_money(self):
    long = ["head -c 3000 /dev/zero | tr '\\0' x"]
    for share, cut in ((0.60, True), (0.76, False)):
      with self.subTest(share):
        self.spend([0.10, share], *[long] * 12, BOTH, DONE, COMPACT_AT_TOKENS=60, NOTES_AT=1e6, KEEP_RECENT_RESULTS=4)
        self.assertEqual("removed to save context" in self.said(self.model.bodies[-1]), cut)


class FirstVersionTest(PaceRun):
  """A model that goes on without a file has to write the first version from the
  conversation it is in: with a call, and then as the text of its answer."""

  EARLY = [0.10, 0.31, 0.32, 0.33, 0.34, 0.35, 0.36, 0.37]  # the share of the money that is gone after each answer

  def blocks(self, *files):
    """An answer that holds the files as blocks."""
    return lambda body: gateway(body, {"content": "Here they are.\n" + "\n".join(
        f"=== {kind} {self.path(rel)} ===\n{text}\n=== END {kind[:-1]} ===" for kind, rel, text in files)})

  def test_passed_over_it_writes_them_as_text(self):
    memo = "# Memo\n\nBeam B1: utilisation [OPEN: needs the survey log].\n"
    answer = self.spend(self.EARLY, *[READ] * 7, self.blocks(("FILE:", "output/memo.md", memo), ("FILE:", "output/table.csv", TABLE.format("0.896"))),
                        BOTH, DONE)
    asked = [b.get("tool_choice") for b in self.model.bodies]
    self.assertEqual(asked, ["auto"] * 7 + ["none"] + ["auto"] * 2, "one answer without a call, after five calls past the reminder")
    self.assertEqual([e["which"] for e in rig.rescue_check.events("nudge")], ["first", "second", "now", "text"])
    last = self.model.bodies[7]["messages"][-1]
    self.assertEqual(last["role"], "user")
    self.assertTrue(last["content"].startswith("[harness] 36% of the budget for model calls is gone and none of the deliverables exists yet. No tool can"))
    self.assertIn("[OPEN: what it still needs]", last["content"])
    told = self.model.bodies[8]["messages"][-1]["content"]
    self.assertTrue(told.startswith("[harness] Written from your answer: "))
    self.assertIn("work out what still says OPEN", told)
    self.assertEqual(rig.rescue_check.events("by_text")[0]["failed"], {})
    self.assertEqual((self.read("output/memo.md"), self.read("output/table.csv")), (MEMO, TABLE.format("0.057")), "then its own files replace them")
    self.assertEqual(answer, DONE)

  def test_a_reminder_that_is_followed_is_the_only_one(self):
    self.spend(self.EARLY, READ, READ, BOTH, READ, READ, READ, READ, READ, DONE)
    self.assertEqual([e["which"] for e in rig.rescue_check.events("nudge")], ["first"])
    self.assertNotIn("none", [b.get("tool_choice") for b in self.model.bodies])

  def test_one_file_of_two_is_enough(self):
    self.spend(self.EARLY, READ, READ, [save("output/memo.md", MEMO)], *[READ] * 6, BOTH, DONE)
    self.assertEqual([e["which"] for e in rig.rescue_check.events("nudge")], ["first"])

  def test_a_first_version_that_stays_is_not_called_finished(self):
    first = self.blocks(("FILE:", "output/memo.md", MEMO), ("FILE:", "output/table.csv", TABLE.format("0.057")))
    answer = self.spend(self.EARLY, *[READ] * 7, first, DONE, DONE)
    note, = self.notes()
    self.assertIn("memo.md has this problem: it is still the first version, written before the work was done", note)
    self.assertIn("memo.md: deliverable [NOT FINISHED (it is still the first version, written before the work was done)]", answer)
    self.assertNotIn("[complete]", answer)

  def test_half_a_character_in_the_answer(self):
    self.spend(self.EARLY, *[READ] * 7, self.blocks(("FILE:", "output/memo.md", MEMO + "\nhalf of one \ud83d here"), ("FILE:", "output/table.csv", TABLE.format("0.057"))),
               DONE, DONE)
    self.assertEqual(self.read("output/memo.md"), MEMO + "\nhalf of one ? here")
    self.assertEqual(rig.rescue_check.events("by_text")[0]["failed"], {})

  def test_a_script_is_run_and_what_fails_is_said(self):
    good = f"open({'output/table.csv'!r}, 'w').write({TABLE.format('0.057')!r})\n"
    self.spend(self.EARLY, *[READ] * 7, self.blocks(("SCRIPT:", "output/table.csv", good), ("SCRIPT:", "output/memo.md", "print('no'); raise SystemExit(3)")),
               BOTH, DONE)
    self.assertEqual(self.read("calc/first_table_csv.py"), good)
    self.assertIn("Not written: /app/output/memo.md: is missing; exit code 3\\nno", self.said(self.model.bodies[8]))
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.057"))

  def test_a_script_that_makes_both_files(self):
    good = f"open('output/table.csv', 'w').write({TABLE.format('0.057')!r})\nopen('output/memo.md', 'w').write({MEMO!r})\n"
    self.spend(self.EARLY, *[READ] * 7, self.blocks(("SCRIPT:", "output/table.csv", good), ("SCRIPT:", "output/memo.md", good)), BOTH, DONE)
    self.assertEqual(rig.rescue_check.events("by_text")[0]["written"], [self.path("output/table.csv"), self.path("output/memo.md")])

  def test_a_file_that_is_there_stays(self):
    late = [f"cp inputs/soil_report.txt {'output/table.csv'}"]
    said = []

    def first(body):
      with open(self.path("output/memo.md"), "w", encoding="utf-8") as f:
        f.write("made meanwhile")  # by a process that the model left running
      said.append(1)
      return self.blocks(("FILE:", "output/memo.md", "other words"))(body)
    self.spend(self.EARLY, *[READ] * 7, first, late, DONE, DONE)
    self.assertEqual((said, self.read("output/memo.md")), ([1], "made meanwhile"))
    self.assertIn("a file is there already: it was left as it is", self.said(self.model.bodies[8]))

  def test_no_block_and_twice_at_most(self):
    self.spend([0.10] + [round(0.31 + n / 1000, 3) for n in range(40)], *[READ] * 7, "I would rather read on.", *[READ] * 20, BOTH, DONE)
    asked = [n for n, b in enumerate(self.model.bodies) if b.get("tool_choice") == "none"]
    self.assertEqual(len(asked), 2)
    self.assertIn("There was no FILE or SCRIPT block in your answer, so nothing was written. Write the files with your next call.",
                  self.said(self.model.bodies[8]))

  def test_a_call_in_place_of_the_blocks_is_run(self):
    self.spend(self.EARLY, *[READ] * 7, BOTH, DONE)
    self.assertEqual(self.read("output/memo.md"), MEMO)
    self.assertEqual([b.get("tool_choice") for b in self.model.bodies][7:], ["none", "auto"])

  def test_blocks_cut_off_go_on(self):
    whole = f"=== FILE: %s ===\n{MEMO}\n=== END FILE ==="
    cut = len(whole) // 2
    self.spend(self.EARLY, *[READ] * 7, lambda body: gateway(body, {"content": (whole % self.path("output/memo.md"))[:cut]}, finish="length"),
               lambda body: gateway(body, {"content": (whole % self.path("output/memo.md"))[cut:]}), BOTH, DONE)
    self.assertEqual([b.get("tool_choice") for b in self.model.bodies][7:10], ["none", "none", "auto"])
    self.assertEqual(rig.rescue_check.events("by_text")[0]["written"], [self.path("output/memo.md")])

  def test_long_calls_count_by_the_share_of_the_run(self):
    self.spend([0.10, 0.31, 0.40, 0.48, 0.49], *[READ] * 4, self.blocks(("FILE:", "output/memo.md", MEMO)), BOTH, DONE)
    self.assertEqual([e["which"] for e in rig.rescue_check.events("nudge")], ["first", "second", "now", "text"])

  def test_a_file_saved_elsewhere_counts(self):
    elsewhere = [f"mkdir -p report && printf 'B1 passes at 0.82. %.0s' 1 2 3 4 > report/memo.md"]
    self.spend(self.EARLY, READ, elsewhere, *[READ] * 7, DONE, DONE, task="Check beam B1 from the files in inputs/. Save the memo as memo.md.")
    self.assertEqual([e["which"] for e in rig.rescue_check.events("nudge") if e["which"] in ("now", "text")], [])


def refusal(share=None):
  request = httpx.Request("POST", "http://127.0.0.1/v1/chat/completions")
  headers = {} if share is None else {harness.SPENT_HEADER: str(share)}
  return openai.APIStatusError("refused", response=httpx.Response(402, request=request, headers=headers), body=None)


class RefusedTest(unittest.TestCase):
  """What HTTP 402 says of the calls that follow."""

  def setUp(self):
    self.agent = harness.Agent(rig.session("made-up task")[0])
    self.agent.money = 0.55

  def state(self):
    return self.agent.spent, self.agent.output_ceiling, self.agent.output_limit(), bool(self.agent.budget_stop)

  def test_one_dear_call_gets_less_to_answer_and_the_next_one_does_not(self):
    self.agent.no_money(refusal(0.70))
    self.assertEqual(self.state(), (0.70, 32_000, 10_000, False))
    self.agent.max_output = 10_000
    self.agent.no_money(refusal(0.70))
    self.assertEqual(self.state(), (0.70, 32_000, 4_000, False))

  def test_without_money_for_others_it_holds_from_then_on(self):
    for share in (1.0, None):
      with self.subTest(share):
        self.setUp()
        self.agent.no_money(refusal(share))
        self.agent.output_once = None  # after an answer
        self.assertEqual(self.state(), (1.0, 10_000, 10_000, False))

  def test_the_end(self):
    self.agent.max_output = 4_000
    with self.assertRaises(harness.BudgetStop):
      self.agent.no_money(refusal(1.0))
    self.assertTrue(self.agent.budget_stop)

  def test_a_refused_reviewer_leaves_the_agent_its_calls(self):
    for share, spent in ((0.60, 0.60), (None, 1.0)):
      with self.subTest(share), self.assertRaises(harness.BudgetStop):
        self.agent.no_money(refusal(share), aside=True)
      self.assertEqual(self.state(), (spent, 32_000, 32_000, False))

  def test_other_errors_are_not_its_business(self):
    self.agent.no_money(openai.APIStatusError("busy", response=httpx.Response(503, request=httpx.Request("POST", "http://x")), body=None))
    self.assertEqual(self.state(), (0.55, 32_000, 32_000, False))


class LessOutputTest(RunTest):
  """What a call may cost depends on its output limit, so the last of the money
  goes further with a lower one."""

  def limits(self):
    return [body.get("max_completion_tokens") for body in self.model.bodies]

  def play_within(self, tokens, *turns, **more):
    start = rig.kaggle_proxy.Ledger.__init__
    with mock.patch.object(rig.kaggle_proxy.Ledger, "__init__",
                           lambda ledger, *args, **limits: start(ledger, *args, **{**limits, "max_tokens": tokens})):
      return self.play(*turns, **more)

  def test_it_goes_on_with_less_to_answer_and_says_so(self):
    big = {"prompt_tokens": 9_000, "completion_tokens": 9_000, "total_tokens": 18_000}
    turn = lambda body: gateway(body, calls(*LOOK), finish="tool_calls", usage=big)
    self.assertEqual(self.play_within(100_000, turn, turn, turn, BOTH, DONE), DONE)
    limits = self.limits()
    self.assertEqual((limits, sorted(set(limits))), (sorted(limits, reverse=True), [10_000, 32_000]))
    last = [m["content"] for m in self.model.bodies[-1]["messages"] if "nearly gone" in str(m.get("content"))]
    self.assertEqual(len(last), 1, "told once")
    self.assertIn("under 10000 tokens", last[0])
    self.assertEqual(self.read("output/table.csv"), TABLE.format("0.057"))
    self.assertEqual(rig.rescue_check.events("budget_stop"), [])
    self.assertEqual(self.notes(), [], "no fix round after that")


if __name__ == "__main__":
  unittest.main()
