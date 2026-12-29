# Copyright 2026 Asomatic Forge contributors. Apache License 2.0.
# Derived from sample_submissions/custom-openai in google-research/ple
# (Copyright 2026 Google LLC, Apache License 2.0; see LICENSE).
"""Entry point: serves the harness in harness.py over the PLE serve protocol."""

import harness
import taskbridge

if __name__ == "__main__":
  taskbridge.run(harness.solve)
