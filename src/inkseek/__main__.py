"""`python -m inkseek` runs the same command as the `inkseek` launcher."""

import sys

from inkseek.cli import run

sys.exit(run())
