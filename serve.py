# Copyright 2026 PLE harness authors.
# Licensed under the Apache License, Version 2.0 (see LICENSE).
#
# Portions derived from the PLE Competition Kit sample harnesses
# (sample_submissions/minimal and sample_submissions/plan-verify),
# Copyright 2026 Google LLC, Apache License 2.0.

"""Entry point: starts the WebSocket server the evaluator connects to.

The real agent logic lives in `harness.solve`. Keeping this file tiny makes the
`serve` command in `submission.yaml` stable while the harness evolves.
"""

import harness
import taskbridge

if __name__ == "__main__":
  taskbridge.run(harness.solve)
