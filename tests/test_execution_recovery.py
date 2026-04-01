import threading
from agentflow._execution import ProcessorExecutors


def test_run_sync_recovers_after_call_executor_shutdown():
    ProcessorExecutors._calls.shutdown(wait=True, cancel_futures=True)

    result = ProcessorExecutors.run_sync(lambda: "ok", timeout=1.0)

    assert result == "ok"


def test_submit_process_recovers_after_dispatch_executor_shutdown():
    ProcessorExecutors._dispatch.shutdown(wait=True, cancel_futures=True)
    completed = threading.Event()

    def mark_done() -> None:
        completed.set()

    ProcessorExecutors.submit_process(mark_done)

    assert completed.wait(timeout=2.0)
