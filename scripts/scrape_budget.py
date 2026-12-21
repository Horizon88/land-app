"""Wall-clock limits for the single-threaded POSIX scraper CLIs."""
from contextlib import contextmanager
import signal
import time


class RunDeadline(SystemExit):
    """The publication reserve has also been consumed."""


class BudgetExpired(Exception):
    """Stop the crawl even if the socket keeps receiving occasional bytes."""


@contextmanager
def interrupt_after(seconds, error=BudgetExpired):
    """Interrupt blocking calls. A requests timeout only bounds socket inactivity."""
    if seconds is None:
        yield
        return
    if seconds <= 0:
        raise error

    def expired(signum, frame):
        raise error

    # A shorter crawl/sweep timer can run inside the overall CLI timer.
    previous, interval = signal.getitimer(signal.ITIMER_REAL)
    if previous and previous <= seconds:
        yield
        return
    started = time.perf_counter()
    handler = signal.signal(signal.SIGALRM, expired)
    try:
        signal.setitimer(signal.ITIMER_REAL, max(seconds, 1e-6))
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, handler)
        if previous:
            remaining = previous - (time.perf_counter() - started)
            signal.setitimer(signal.ITIMER_REAL, max(remaining, 1e-6), interval)


def interrupt_at(deadline):
    return interrupt_after(None if deadline is None else deadline - time.monotonic())


@contextmanager
def run_budget(minutes, *, reserve=20):
    """Leave time for publication and backstop lock waits and the enrichment subprocess."""
    started = time.monotonic()
    if minutes is None:
        yield started, None
        return
    seconds = minutes * 60
    deadline = started + seconds
    # Allow for interpreter startup/exit when the scheduler uses the same limit.
    hard = seconds - min(1, seconds / 10)
    with interrupt_after(hard, RunDeadline("Run deadline reached before completion")):
        yield started, deadline - min(reserve, seconds / 3)
