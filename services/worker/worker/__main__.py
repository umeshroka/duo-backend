"""Lets `python -m worker ...` start the command line in cli.py."""

import sys

from worker.cli import main

sys.exit(main())
