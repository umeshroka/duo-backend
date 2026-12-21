"""Checks for the worker command line: running jobs by name and its exit codes."""

import subprocess
import sys
from pathlib import Path

import pytest

from worker import cli
from worker.jobs import JOBS

WORKER_DIR = Path(__file__).resolve().parent.parent


@pytest.fixture
def temporary_job(monkeypatch):
    """Add a job for one test only; monkeypatch removes it afterwards."""

    def add(name, func):
        monkeypatch.setitem(JOBS, name, func)

    return add


def test_ping_runs_and_prints_pong(capsys):
    assert cli.main(["ping"]) == 0
    assert capsys.readouterr().out == "pong\n"


def test_list_shows_job_names_in_order(capsys, temporary_job):
    temporary_job("aaa-first", lambda: None)
    assert cli.main(["--list"]) == 0
    names = capsys.readouterr().out.splitlines()
    assert names == sorted(JOBS)
    assert "ping" in names and "aaa-first" in names


def test_unknown_job_is_exit_code_2_and_names_known_jobs(capsys):
    assert cli.main(["no-such-job"]) == 2
    err = capsys.readouterr().err
    assert "Unknown job 'no-such-job'" in err
    assert "ping" in err


def test_no_job_name_is_exit_code_2(capsys):
    assert cli.main([]) == 2
    assert "Give a job name" in capsys.readouterr().err


def test_failing_job_is_exit_code_1_with_the_error(capsys, temporary_job):
    def broken():
        raise RuntimeError("something went wrong")

    temporary_job("broken", broken)
    assert cli.main(["broken"]) == 1
    err = capsys.readouterr().err
    assert "Job 'broken' failed" in err
    assert "something went wrong" in err


def test_job_runs_exactly_once(temporary_job):
    calls = []
    temporary_job("counter", lambda: calls.append("ran"))
    assert cli.main(["counter"]) == 0
    assert calls == ["ran"]


def test_python_dash_m_worker_runs_ping():
    # The real command, as Railway or a person would type it.
    result = subprocess.run(
        [sys.executable, "-m", "worker", "ping"],
        cwd=WORKER_DIR,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0
    assert result.stdout == "pong\n"


def test_python_dash_m_worker_unknown_job_exit_code():
    result = subprocess.run(
        [sys.executable, "-m", "worker", "no-such-job"],
        cwd=WORKER_DIR,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 2
