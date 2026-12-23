# Duo worker (services/worker)

Background jobs in Python: data collection, cleaning, and later model training
and inference. Each job has a name and is run from the command line. For now
there is one job, `ping`, which prints `pong` to show the worker runs.

## Set up (once)

From this folder (`services/worker`):

```
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

## Run a job

```
python -m worker --list     # show every job name
python -m worker ping       # prints: pong
```

The command ends with exit code 0 if the job finished, 1 if it failed (the
error is printed) and 2 if the command was wrong (for example an unknown job).

## Add a job

In `worker/jobs.py` (or a new file imported there), write a function with no
arguments and put `@job("your-job-name")` on the line above it.

## Run the tests

```
pytest
```

No database or credentials are needed.
