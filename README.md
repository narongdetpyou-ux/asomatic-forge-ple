# Asomatic Forge PLE

[Forge CI](https://github.com/narongdetpyou-ux/asomatic-forge-ple/actions) · [Competition guide](https://ple-bench.com/competition/guide) · [Official kit](https://github.com/google-research/ple)

This is the primary competition repository for Physical-Engineering’s Last Exam. It starts a separate SHA-1 history for 40-character submission identifiers. The [original SHA-256 history](https://github.com/narongdetpyou-ux/asomatic-forge/commit/175be54b5400bd31c6e2068f7de5df4ed2502374dce1abd4caf473411d1f2546) remains intact.

## Harness

Rebuilt in December 2026 on the official [`custom-openai`](https://github.com/google-research/ple/tree/main/sample_submissions/custom-openai) sample (streaming, deadline-aware retries, compaction, `mcp_find`/`mcp_call`). Plan: `designs/build_plan_v2.md` in the project library.

- `serve.py` starts the server; `harness.py` is the agent loop; `forge.py` holds the parts that never call a model; `text_tools.py` writes tool calls as text for endpoints that lose them (`TOOL_FORM=text` does so from the first request) and reads calls that arrive in gpt-oss's own markup or several to an answer. `evidence.py` takes the requirements from the task's own words, follows which project files the commands really read, and compares both with the saved files; `quantities.py` reads numbers, their units and what they are about; `crosscheck.py` compares a table with the other tables and with what the text says of its rows. `pictures.py` makes a picture for the model out of a drawing, a scan, a PDF page or a picture inside an office file, whole or one region of it, in a process of its own. None of them calls a model.
- `container/` holds two programs that the harness puts into the task container for the model: `recalc` computes the formulas of a workbook and saves the values beside them, `apply_patch` changes text files as a patch says, all of it or nothing.
- **One agent, one clock.** Phases Scope → Gather → Basis → Compute → Check → Issue share the task's time. Gates at 0.06T (deliverables registered), 0.30T (real draft of every deliverable), 0.50T (rescue), 0.65T (check) and 0.88T (issue). They go by the clock or by the budget for model calls, whichever is used up faster: the tokens of `TOKENS_CAP`, or the money where the endpoint says with each answer how much of the task's is gone (the header `x-budget-spent`, which the dev gateway sends). The model reads what is left of both after each tool result, and is asked again and again from 0.50 on for a deliverable that does not exist.
- **Documents first, pictures on request.** The conversation begins with the text of the project's documents, as much as fits into 60,000 characters (`OPENING_PACK`, `0` leaves it out), because each file opened later takes a model call of its own. `view_image` shows the model what has no text (`VIEW_IMAGES=0` leaves it out; an endpoint that refuses pictures loses the tool by itself).
- **Ledger.** The model records deliverables, requirements, facts, input digests and text drafts with `ledger_update`. The ledger is re-injected after compaction and used to finish.
- **Checker.** `check_deliverables` reads each deliverable and flags missing, empty, invalid zip/Office/PDF/JSON/DXF, placeholder text, or a copy of an input.
- **Evidence checks.** `EVIDENCE_MODE=repair` (the default) sends the model one message with at most 8 findings when it answers, in place of the review and the self-check. The changed files are compared again; what is still open goes into the final message unless the task fixes the answer's form. An answer that says the files are corrected while none of them has changed goes back once. Before all that, work handed in with next to none of the project's documents opened goes back once with their text, as much as fits, and a second time if no file changed after it. `observe` only writes the findings to the trace, `off` leaves the checks out. What code cannot decide is `not_checked`, never passed.
- **Guard.** At the deadline, missing deliverables are written from ledger drafts and the final message is built from the ledger and checker without a model call.
- **Cost.** Reasoning effort is set explicitly (`medium`; `high` for review), tool output is clipped to 8k characters, `PAUSE_MAX_SEC` is 600, and `TIME_CAP_SEC` is 1200 for the dev runs (the commit that is submitted gets the second stage's time). Over 60k prompt tokens, old tool results leave the conversation all at once and only when that takes out a third of it: each change of its beginning loses the provider's cache, and the first version did that for one result after the other (`INPUT_POLICY=baseline` still does). From 90k the model's own notes replace the older turns. That request keeps the tools on offer, since without them Gemini read the whole prompt anew, and asks for text alone. When the answer is empty or calls a tool, the model is asked once more, with the turns as text and no tools on offer.
- Model: `google-cloud/gemini-3.8-flash`. Offline checks: `python3 tools/offline_check.py` and `python3 -m unittest discover -s tests`.
- License: Apache 2.0, derived from [google-research/ple](https://github.com/google-research/ple); see [LICENSE](LICENSE).

## Checks

Use feature branches and review CI before merging. Forge CI does not build the harness or run tasks, so also run `python3 tools/offline_check.py` and the official `kit check` locally before merging. Verify the full identifier with `git rev-parse HEAD`. Submit only a verified competition commit, never a shortened identifier from the original repository.

CI checks repository files and validates official example configurations with the PLE kit. It does not call models, build a candidate harness, grade engineering tasks or certify submission readiness. Keep credentials and private inputs outside Git.

## Evaluation

The dev runs go through `.github/workflows/ple-run.yml`, started by a label on the pull request, one task at a time, with the files as they are committed:

- `run-ple-budget-live` runs on Gemini under one budget for all 29 tasks. `tools/dev_budget_gateway.py` is the only way out for the harness and the judge, and lets a request out once the task's account (`tools/dev_budget.py`) covers the most it can cost. The account goes from job to job as an artifact. It bounds what is accepted under the prices it was given; it is no proof of what the provider bills. Each request tells Google not to log it (`store: false`). This label runs the first task alone.
- `run-ple-budget-rest` goes on with the tasks that have not run, one after the other. The queue stops by itself when an answer never came, the provider takes no more calls, most of a task's money went to calls of unknown outcome, or two tasks in a row were not graded. The same label goes on from there.
- `run-ple-budget` rehearses the same path with two tasks on a mock and reads no key.

`tools/dev_campaign.py report <folder of runs>` says which tasks are measured, missing, there twice or from another version, and keeps rehearsals apart. It gives each task's cost as billed and at the competition's locked prices.

Track model, judge, budget, revisions and failures. Keep the 29 public tasks separate from hidden evaluation. Before submission, set the second stage's model and time, run the official kit check, regenerate artifacts and verify them against the final revision.
