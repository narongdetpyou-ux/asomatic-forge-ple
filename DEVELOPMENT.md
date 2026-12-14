# Asomatic Forge PLE · Phase 2

Development branch. See [the protocol](PHASE2.md) for comparison limits.
This is not a competition entry or a professional engineering approval.

## Run

Use Python 3.12. Install dependencies in a clean environment, then run
the synthetic tests from the repository root.

    python -m pip install -r requirements.txt
    python -m unittest -v test_forge

From the upstream [PLE kit](https://github.com/google-research/ple/tree/5cf736f8b6e6f28eea71cae52de0c3bedaa88fa2)
run `python -m kit validate /path/to/asomatic-forge-ple`. This checks configuration only.
The sponsored model field is provisional. The public task pilot uses a local
CPU server via the evaluator's WebSocket URL mode, without producing a submission.
Do not expose the server to an untrusted client or execute model-generated code
on the host. Use the official isolated task container.

## Responsibility and evidence

- Planning freezes the original brief, target, member names, requirement quotes
  and dependency edges. Extraction is heuristic. Short quotes are anchors,
  not proof of complete requirement coverage.
- The project inventory hashes selected input formats. A new input version
  blocks reuse of the previous checkpoint. Up to 256 files are considered.
- Computation requests are evaluated by the task container. Production follows
  dependency order. Cycles form a joint reconciliation pass. The model can
  produce file contents, not assign itself approval.
- After each write, reread the real artifact and compare bytes. Inspect archives,
  headers, CSV shape, JSON syntax, plus declared ID and same-unit numeric links.
  Changed components revoke downstream evidence, then checks run again.
  No inferred conversions or general-purpose CAD or physical solver is included.
- Review is a new request to the same model, without the worker's conversation.
  This is separation of responsibility, not statistically independent review.
  The register binds the review to the contract, source and assembled bytes.
  An internal PASS covers only the implemented checks. Official grading is separate.
- Recovery prefers a reviewed, complete checkpoint to partial work. It never
  substitutes an old source revision. Three production passes and 64 model
  calls are engineering caps. A final time reserve is kept for readback.
  Partial work is reported honestly and may receive a zero from the grader.

## Limits

This version focuses on one file or one ZIP with explicitly named members.
Unknown contract items, clipped excerpts, incomplete file visibility, coincident
errors from one model, and missing dependencies are live risks. The source scan
does not cover all formats or app state. MCP support is limited to lookups.
Full 29-task testing, paid APIs, hidden evaluation and submission are out of scope.

## Third party

taskbridge.py is an unmodified copy of Google's sample_submissions/minimal/taskbridge.py
at the kit commit above. Copyright 2026 Google LLC, Apache-2.0, see GOOGLE-LICENSE.
Project license selection remains with the repository owner.

## CI and local protocol check

The general CI job runs the suite at the repository root. From a pinned kit
checkout, with the dependencies above plus PyYAML and python-dotenv installed:

    PYTHONPATH="$PWD" python /path/to/asomatic-forge-ple/protocol_probe.py

This starts the actual server and a loopback HTTP model fixture. The official
kit validates WebSocket messages. A temporary directory holds synthetic input
and output files. The result only establishes protocol compatibility for this
scenario. No LLM inference, Docker grading, or evidence from a hidden task is
involved. The CPU pilot runs separately with its own restricted workflow.
