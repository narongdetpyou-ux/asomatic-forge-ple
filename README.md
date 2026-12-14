# Asomatic Forge PLE

[Forge CI](https://github.com/narongdetpyou-ux/asomatic-forge-ple/actions) · [Competition guide](https://ple-bench.com/competition/guide) · [Official kit](https://github.com/google-research/ple)

This is the primary competition repository for Physical-Engineering’s Last Exam. It starts a separate SHA-1 history for 40-character submission identifiers. The [original SHA-256 history](https://github.com/narongdetpyou-ux/asomatic-forge/commit/175be54b5400bd31c6e2068f7de5df4ed2502374dce1abd4caf473411d1f2546) remains intact.

## Checks

Use feature branches and review CI before merging. Verify the full identifier with `git rev-parse HEAD`. Submit only a verified competition commit, never a shortened identifier from the original repository.

CI checks repository files and validates official example configurations with the PLE kit. It does not call models, build a candidate harness, grade engineering tasks or certify submission readiness. Keep credentials and private inputs outside Git.

## Evaluation

Track model, judge, budget, revisions and failures. Keep the 29 public tasks separate from hidden evaluation. Before submission, select a license, implement the harness, run the official kit check, regenerate artifacts and verify them against the final revision.
