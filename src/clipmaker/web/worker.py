"""Background worker: runs queued jobs one at a time in a daemon thread."""

from __future__ import annotations

import queue
import threading
import traceback
from collections.abc import Callable

from .errors import friendly_error
from .store import JobStore

Report = Callable[[str, float, str], None]
Runner = Callable[[dict, Report], list[dict]]
EditReport = Callable[[float, str], None]
# clip_editor(job, clip index (1-based), edit request, report) -> fields to merge into the clip
ClipEditor = Callable[[dict, int, dict, EditReport], dict]


class JobWorker:
    def __init__(self, store: JobStore, runner: Runner, clip_editor: ClipEditor | None = None) -> None:
        self.store = store
        self.runner = runner
        self.clip_editor = clip_editor
        self._queue: queue.Queue[str | tuple[str, int] | None] = queue.Queue()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, name="clipmaker-worker", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        if self._thread is not None:
            self._queue.put(None)
            self._thread.join(timeout=5)
            self._thread = None

    def submit(self, job_id: str) -> None:
        self._queue.put(job_id)

    def submit_clip_edit(self, job_id: str, index: int) -> None:
        """Queue a single-clip re-render (shares the queue, so renders never overlap)."""
        self._queue.put((job_id, index))

    def wait_idle(self) -> None:
        self._queue.join()

    def _loop(self) -> None:
        while True:
            job_id = self._queue.get()
            try:
                if job_id is None:
                    return
                if isinstance(job_id, tuple):
                    self._run_clip_edit(*job_id)
                else:
                    self._run(job_id)
            finally:
                self._queue.task_done()

    def _run(self, job_id: str) -> None:
        job = self.store.get(job_id)
        if job is None:
            return
        self.store.mark_running(job_id)

        def report(stage: str, fraction: float, message: str = "") -> None:
            self.store.report(job_id, stage, fraction, message)

        try:
            clips = self.runner(job, report)
        except BaseException as exc:  # noqa: BLE001 - a failed job must never kill the worker
            traceback.print_exc()
            self.store.mark_failed(job_id, error_text(exc))
        else:
            self.store.mark_done(job_id, clips)

    def _run_clip_edit(self, job_id: str, index: int) -> None:
        job = self.store.get(job_id)
        if job is None or not 1 <= index <= len(job["clips"]):
            return
        request = (job["clips"][index - 1].get("edit") or {}).get("request")
        if request is None:
            return

        def report(fraction: float, message: str = "") -> None:
            self.store.report_clip_edit(job_id, index, fraction, message)

        try:
            if self.clip_editor is None:
                raise RuntimeError("Clip editing is not available on this server.")
            report(0.0, "Preparando la edición")
            fields = self.clip_editor(job, index, request, report)
        except BaseException as exc:  # noqa: BLE001 - a failed edit must never kill the worker
            traceback.print_exc()
            self.store.fail_clip_edit(job_id, index, error_text(exc))
        else:
            self.store.finish_clip_edit(job_id, index, fields)


def error_text(exc: BaseException) -> str:
    """Readable failure text: known provider errors, else the message plus ffmpeg's last stderr line."""
    detail = getattr(exc, "stderr", None)
    text = str(exc).strip() or exc.__class__.__name__
    friendly = friendly_error(exc)
    if friendly:
        return friendly
    if isinstance(detail, str) and detail.strip():
        return f"{text} — {detail.strip().splitlines()[-1]}"
    return text
