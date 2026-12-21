"""The list of jobs the worker knows how to run, by name.

A job is a plain function that takes no arguments. Putting `@job("name")`
on the line above it adds it to the JOBS list under that name, so the
command line can find it. Data collection, cleaning and model jobs will be
added here (or in their own files) in later backlog items.
"""

from collections.abc import Callable

# Every known job: name -> the function that does the work.
JOBS: dict[str, Callable[[], None]] = {}


def job(name: str) -> Callable[[Callable[[], None]], Callable[[], None]]:
    """Register the function below it as a job called `name`."""

    def register(func: Callable[[], None]) -> Callable[[], None]:
        if name in JOBS:
            raise ValueError(f"Two jobs are called {name!r}; job names must be unique.")
        JOBS[name] = func
        return func

    return register


@job("ping")
def ping() -> None:
    """Print 'pong': a harmless job to check the worker starts and runs.

    Touches no database or network, so it never needs credentials.
    """
    print("pong")
