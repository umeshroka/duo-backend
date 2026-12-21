"""The command line: `python -m worker <job name>` runs that job.

    python -m worker --list     show every job name
    python -m worker ping       run the 'ping' job

Exit codes (what the shell, Railway or CI sees when the command ends):
    0  the job finished
    1  the job started but failed (the error is printed)
    2  the command was wrong, e.g. an unknown job name
"""

import argparse
import sys
import traceback

from worker.jobs import JOBS


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m worker",
        description="Run one Duo background job by name.",
    )
    parser.add_argument("job", nargs="?", help="name of the job to run")
    parser.add_argument("--list", action="store_true", help="list every job name and stop")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the command line and return its exit code (0, 1 or 2)."""
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list:
        for name in sorted(JOBS):
            print(name)
        return 0

    if args.job is None:
        parser.print_usage(sys.stderr)
        print("Give a job name, or --list to see them.", file=sys.stderr)
        return 2

    func = JOBS.get(args.job)
    if func is None:
        known = ", ".join(sorted(JOBS))
        print(f"Unknown job {args.job!r}. Known jobs: {known}", file=sys.stderr)
        return 2

    try:
        func()
    except Exception:
        print(f"Job {args.job!r} failed:", file=sys.stderr)
        traceback.print_exc()
        return 1
    return 0
