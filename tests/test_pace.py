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
LOOK = ["cat inputs/soil_report.txt"]


class PaceTest(RunTest):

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
    shares = [0.10, 0.29, 0.31, 0.32, 0.45, 0.51, 0.55, 0.62, 0.62]
    self.spend(shares, *[LOOK] * len(shares), BOTH, DONE)
    self.assertEqual(self.told(r"\d+% of the budget for model calls is gone and .{0,40}"), {
        "31% of the budget for model calls is gone and you have not written any deliverable yet": 3,
        "45% of the budget for model calls is gone and you have not written any deliverable yet": 5,
        "51% of the budget for model calls is gone and these deliverables still do not exist: /": 6,
        "62% of the budget for model calls is gone and these deliverables still do not exist: /": 8})

  def test_no_demand_once_the_files_are_there(self):
    self.spend([0.10, 0.35, 0.55, 0.62, 0.72], BOTH, LOOK, LOOK, LOOK, LOOK, DONE)
    self.assertEqual(self.told(r"is gone and"), {})

  def test_the_backup_writer_starts_by_the_money(self):
    drafts = []

    def aside(body):
      drafts.append(len(self.model.bodies))
      return gateway(body, {"content": f"=== FILE: {self.path('output/memo.md')} ===\n{MEMO}\n=== END FILE ==="})

    slow = lambda body: gateway(body, calls("sleep 2.5"), finish="tool_calls")
    self.spend([0.10, 0.34], LOOK, slow, slow, BOTH, DONE, aside=aside)
    self.assertEqual(drafts[:1], [2], "after the answer that told of 34%, not after 0.33 of 1,200 seconds")
    self.assertEqual([e["which"] for e in rig.rescue_check.events("writer")][:1], ["W1"])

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

  def test_a_refused_writer_leaves_the_agent_its_calls(self):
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
