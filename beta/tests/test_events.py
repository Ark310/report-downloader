import queue

from report_downloader.events import (
    LogEvent,
    LogLevel,
    ProgressEvent,
    SummaryEvent,
    StopRequested,
    drain,
)


def test_log_event_fields():
    e = LogEvent(level=LogLevel.INFO, message="hello")
    assert e.level == LogLevel.INFO
    assert e.message == "hello"


def test_progress_event_fields():
    e = ProgressEvent(current=2, total=5, label="Beta Inc")
    assert (e.current, e.total, e.label) == (2, 5, "Beta Inc")


def test_summary_event_fields():
    e = SummaryEvent(successes=["A"], failures=[("B", "not found")])
    assert e.successes == ["A"]
    assert e.failures == [("B", "not found")]


def test_stop_requested_is_exception():
    assert issubclass(StopRequested, Exception)


def test_drain_returns_all_pending_events_and_leaves_queue_empty():
    q: queue.Queue = queue.Queue()
    q.put(LogEvent(level=LogLevel.INFO, message="a"))
    q.put(LogEvent(level=LogLevel.ERROR, message="b"))
    items = drain(q)
    assert len(items) == 2
    assert q.empty()


def test_drain_on_empty_queue_returns_empty_list():
    q: queue.Queue = queue.Queue()
    assert drain(q) == []
