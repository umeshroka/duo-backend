"""Checks for the job list and the @job registration helper."""

import pytest

from worker import jobs


@pytest.fixture
def empty_job_list(monkeypatch):
    """Swap in an empty job list for one test; the real one comes back afterwards."""
    monkeypatch.setattr(jobs, "JOBS", {})


def test_ping_is_registered():
    assert jobs.JOBS["ping"] is jobs.ping


def test_job_adds_function_under_its_name(empty_job_list):
    @jobs.job("example")
    def example():
        return "done"

    assert jobs.JOBS == {"example": example}
    # The function itself is unchanged, so it can still be called directly.
    assert example() == "done"


def test_two_jobs_with_the_same_name_are_refused(empty_job_list):
    @jobs.job("twice")
    def first():
        pass

    with pytest.raises(ValueError, match="Two jobs are called 'twice'"):

        @jobs.job("twice")
        def second():
            pass

    assert jobs.JOBS == {"twice": first}
