# Phase 2 · Engineering controls / DEV protocol

Scope: one public development task. No hidden evaluation, submission or paid model call.
The comparison is exploratory. This is an implementation and recovery pilot, not
an estimate of generalization or proof of a causal effect.

## Question and frozen reference

Can a single-model harness recover after an unsuccessful action, produce an
inspectable package and satisfy the engineering checks? Which step still fails?

- Base: main 7af54e271c8be3ef20c42326a8ff322f82dadd54.
- Reference: Google Minimal, pilot/ple-task12-cpu bafa15873edf34a9f185b687e3ba50aa70d9962e,
  [repeat](https://github.com/narongdetpyou-ux/asomatic-forge-ple/actions/runs/49210927745).
  Measured 0/1, no ZIP, 33 s, 7,325 input and 108 output tokens.
  [First run](https://github.com/narongdetpyou-ux/asomatic-forge-ple/actions/runs/49210259249).
- PLE kit 5cf736f8b6e6f28eea71cae52de0c3bedaa88fa2, frame-extension-method
  in dataset cff3e546812e6528c2671ee3a513136254361d78.
  Require task digest a80d7477c8be2ad8b36c13a20f8f9c9a7e5d2d43b1f35ba8b4164477e7f04745.
- CPU llama.cpp b13171, Qwen2.5-1.5B-Instruct Q4_K_M, context 16384,
  seed 42, server temperature 0, 4 threads, one slot, 600 s total per agent,
  1536 maximum completion tokens per request. Report actual calls and tokens.
  Same ceiling does not imply equal compute or deterministic inference.
- One initial trial, one attempt. Keep each repair or repeat separate with
  its own commit, reason and outcome. No tuning against grader code or answers.
  Only the evaluator is given the task selection. The harness must generalize
  from the supplied instructions, available project files and task tools.

## Evidence, kept separate

1. Local synthetic tests: acceptance conditions cannot be weakened by a
   worker, missing or corrupt outputs cannot pass, a changed upstream fact
   invalidates downstream checks, unaffected checks survive, stale work
   cannot be restored as current, and a failed action or empty review cannot
   authorize a successful close. Run against a simulated protocol as well.
2. Technical delivery: the official evaluator must export a readable, nonempty
   ZIP containing work. Report independently from semantic checks. No filler
   files. No exported ZIP is a delivery failure.
3. Measured DEV outcome: report the official normalized task score as given,
   including zero. Without measured inference and a valid evaluation report,
   mark NOT EVALUATED. No custom engineering pass threshold. A positive delta
   on one development task would be a lead only.
4. Report time, token usage and counts of actions, rejections, reviews,
   invalidations and rollbacks. Do not publish task text, raw outputs, or secrets.
   Report CI, kit validation, task grade and competition readiness separately.

## Control design

Freeze the original instruction, sources, required paths and an acceptance
plan before writing. Identify interfaces between dependent deliverables,
record content versions, and check the assembled work. Invalidate affected
decisions on change. The worker cannot remove obligations, approve a review,
or publish by saying "done". Re-open outputs, distinguish objective tests
from model review, and keep the best recoverable evidence while time allows.
A protocol termination can report incomplete work. It is never a safety sign-off.

Future matched-budget work: compare Minimal, Google plan-verify, and this harness
with and without interface tracking and review on multiple tasks and models.
Keep DEV separate from independent confirmation. This pilot does not authorize it.
