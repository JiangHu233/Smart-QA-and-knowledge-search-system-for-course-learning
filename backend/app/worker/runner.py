from __future__ import annotations

import threading
from dataclasses import dataclass

from app.common.config import get_settings
from app.common.logging import get_logger
from app.worker.tasks import process_next_pending

logger = get_logger(__name__)


@dataclass
class WorkerRuntime:
    thread: threading.Thread
    stop_event: threading.Event
    enabled: bool = True

    @property
    def is_running(self) -> bool:
        return self.enabled and self.thread.is_alive()


def _loop(stop_event: threading.Event) -> None:
    settings = get_settings()
    interval = settings.worker_poll_interval_seconds
    logger.info("解析 Worker 已启动（轮询间隔 %.1fs）", interval)
    while not stop_event.is_set():
        try:
            processed = process_next_pending()
            if not processed:
                stop_event.wait(interval)
        except Exception:  # noqa: BLE001 - Worker 不得因单次异常退出
            logger.exception("Worker 轮询异常，将按间隔重试")
            stop_event.wait(interval)
    logger.info("解析 Worker 已停止")


def start_worker() -> WorkerRuntime:
    settings = get_settings()
    if not settings.worker_enabled:
        thread = threading.Thread(target=lambda: None, daemon=True)
        return WorkerRuntime(thread=thread, stop_event=threading.Event(), enabled=False)

    stop_event = threading.Event()
    thread = threading.Thread(
        target=_loop,
        args=(stop_event,),
        name="material-parse-worker",
        daemon=True,
    )
    thread.start()
    return WorkerRuntime(thread=thread, stop_event=stop_event, enabled=True)


def stop_worker(runtime: WorkerRuntime | None, timeout: float = 5.0) -> None:
    if runtime is None or not runtime.enabled:
        return
    runtime.stop_event.set()
    runtime.thread.join(timeout=timeout)
