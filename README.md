# Asomatic Forge PLE

[Forge CI](https://github.com/narongdetpyou-ux/asomatic-forge-ple/actions) · [Competition guide](https://ple-bench.com/competition/guide) · [Official kit](https://github.com/google-research/ple)

This is the primary competition repository for Physical-Engineering’s Last Exam. It starts a separate SHA-1 history for 40-character submission identifiers. The [original SHA-256 history](https://github.com/narongdetpyou-ux/asomatic-forge/commit/175be54b5400bd31c6e2068f7de5df4ed2502374dce1abd4caf473411d1f2546) remains intact.

## Harness

`serve.py` is the competition harness. It builds on the official [`plan-verify`](https://github.com/google-research/ple/tree/main/sample_submissions/plan-verify) sample and carries a 14-role engineering team in three seats, each a separate conversation with the declared model:

1. **Planner** (project lead, document control, interface coordination, code identification) registers the documents and revisions, the deliverables, HARD and SOFT requirements, interfaces, and data gaps with stated assumptions, and names the governing disciplines.
2. **Worker** (structural, civil, electrical and mechanical engineers, with notes on cost, specifications, tests and codes) drafts every deliverable early, meets every HARD requirement, then optimizes the objective.
3. **Verifier** (independent reviewers) starts a fresh conversation with only the task, the plan and the worker's summary, and replies PASS or gaps tagged `[HOLD]`, `[NEED_INFO]` or `[REVIEW]`, which go back to the worker for up to two fix rounds.

The task's MCP tools (documents, spreadsheets, email, CAD) are offered to every seat; the planner and the verifier get only the tools that do not appear to change anything.

- Model: `google-cloud/gemma-4-26b`, set in `submission.yaml`. For local and GitHub Actions runs, `tools/aistudio_proxy.yaml` routes that name to `gemma-4-26b-a4b-it` on Google AI Studio with the `GEMINI_API_KEY` secret.
- GitHub Actions: the **PLE run** workflow runs either `kit check` or the chosen dev tasks with one attempt each, and uploads the results. Its `model` input picks `gpt-oss` (the default, and what label runs use: `google-cloud/gpt-oss-120b` served for local runs by `tools/openrouter_proxy.yaml` from the same open-weight model on OpenRouter, secret `OPENROUTER_API_KEY`, judged by Claude Opus 5.5 on OpenRouter, the leaderboard's judge model), `typhoon` or `gemma`. The `run-ple-smoke` label runs `roof-deck-design` for 10 minutes to check the pipeline. Label runs set `TRACE=1`; the run's trajectory leaves the runner only encrypted to `tools/trace_key.pub.pem` (printed to the job log and uploaded), and `tools/trace_metrics.py` computes the path metrics from it. Typhoon runs are for testing only: the runner switches `submission.yaml` to `openai-compatible/typhoon-v2.5-30b-a3b-instruct` for that run alone (a local commit that is never pushed), with the `TYPHOON_API_KEY_1` secret, and the kit never accepts such a run for submission. `gemma` runs use the declared model through AI Studio with the `GEMINI_API_KEY` secret. All live runs need `HF_TOKEN`. Pull requests check configuration without calling the model. A maintainer can explicitly start a pre-merge pilot on a same-repository PR by adding `run-ple-dev`. The `run-ple-preflight` label (or `mode: preflight`) runs capacity checks without any harness model calls: Google AI Studio's free-tier limits for Gemma 4 26B and the Gemini judge, then each task built and started with `PREFLIGHT_NOOP=1`, with peak RAM, swap and disk use recorded.
- `REASONING_EFFORT=off` makes `serve.py` leave `reasoning_effort` out of its requests, for a model or server that does not take it. `RESULT_CHARS` (default 20000) caps each tool result, for a small context window. Typhoon's API answers a full context, among other failures, with a bare 400 "An error occurred during model processing"; `serve.py` shortens the conversation on it, then retries as for a server error, and logs the conversation's size when it gives up. The same API takes at most 50 messages per request: `MAX_MESSAGES` (0, the default, means no limit), or a 422 that names the limit, makes `serve.py` fold the oldest steps into one note listing the calls they made. `TIME_CAP_SEC` gives the harness less time than the task's 6 hours, with the same shares for planning, work and checks; Typhoon test runs use 3600, so that they end and are graded within GitHub's 6-hour job limit.
- Offline check, without Docker or a model: `python3 tools/offline_check.py`, with the packages in `requirements.txt`.
- Trial runs, submission steps and the role mapping (Thai): [README.th.md](README.th.md).
- License: Apache 2.0, derived from [google-research/ple](https://github.com/google-research/ple); see [LICENSE](LICENSE).

## Checks

Use feature branches and review CI before merging. Forge CI does not build the harness or run tasks, so also run `python3 tools/offline_check.py` and the official `kit check` locally before merging. Verify the full identifier with `git rev-parse HEAD`. Submit only a verified competition commit, never a shortened identifier from the original repository.

CI checks repository files and validates official example configurations with the PLE kit. It does not call models, build a candidate harness, grade engineering tasks or certify submission readiness. Keep credentials and private inputs outside Git.

## Evaluation

Track model, judge, budget, revisions and failures. Keep the 29 public tasks separate from hidden evaluation. Before submission, select a license, implement the harness, run the official kit check, regenerate artifacts and verify them against the final revision.
