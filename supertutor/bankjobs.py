"""Whole-PDF question-bank imports that run in the background.

A book can be hundreds of pages, far more than one HTTP request should wait for. ``ImportJobs.start`` returns at
once; the parse runs as a task and the job's progress and results are polled. Per-batch results are cached by
``parse_bank_pdf``, so a cancelled or interrupted import resumes where it stopped.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
from pathlib import Path
import shutil
import threading
import uuid

from supertutor.bank import BankStore
from supertutor.bankimport import BankImportPreview, parse_bank_pdf
from supertutor.cbexport import import_cb_export
from supertutor.llm import LlmUnavailable, DeepNotConfirmed

logger = logging.getLogger(__name__)


@dataclass
class ImportJob:
    id: str
    filename: str
    state: str = "running"  # running | done | error | cancelled
    done: int = 0
    total: int = 0
    error: str | None = None
    found: int = 0
    #: Set for College Board exports, which are read in code and added to the bank as they are read.
    added: int | None = None
    stop: threading.Event = field(default_factory=threading.Event)
    preview: BankImportPreview = field(default_factory=BankImportPreview)
    task: asyncio.Task | None = None


class ImportJobs:
    def __init__(self) -> None:
        self._jobs: dict[str, ImportJob] = {}

    def start(
        self,
        pdf: Path,
        llm,
        *,
        confirmed_deep: bool,
        db_path: Path,
        filename: str,
        cleanup: Path | None = None,
        cb_store: BankStore | None = None,
    ) -> ImportJob:
        job = ImportJob(id=uuid.uuid4().hex, filename=filename)
        self._jobs[job.id] = job

        def on_progress(done: int, total: int, preview: BankImportPreview) -> None:
            job.done, job.total, job.preview, job.found = done, total, preview, len(preview.questions)

        def on_cb_progress(done: int, total: int, added: int) -> None:
            job.done, job.total, job.found = done, total, added

        async def run() -> None:
            try:
                if cb_store is not None:
                    result = await asyncio.to_thread(
                        import_cb_export, pdf, cb_store, progress=on_cb_progress, cancel=job.stop
                    )
                    job.added, job.found = result.added, result.added
                    job.preview = BankImportPreview(questions=[], problems=result.problems)
                    job.state = "cancelled" if job.stop.is_set() else "done"
                else:
                    job.preview = await parse_bank_pdf(
                        pdf, llm, confirmed_deep=confirmed_deep, db_path=db_path, progress=on_progress
                    )
                    job.found = len(job.preview.questions)
                    job.state = "done"
            except asyncio.CancelledError:
                job.state = "cancelled"
            except (LlmUnavailable, DeepNotConfirmed) as exc:
                job.state, job.error = "error", getattr(exc, "hint", None) or str(exc)
            except Exception as exc:  # noqa: BLE001 - surface any failure on the job instead of losing it
                logger.exception("bank import failed")
                job.state, job.error = "error", "Could not read this PDF. It may be damaged, password-protected or not really a PDF. Try exporting it again."  # details are in the log
            finally:
                if cleanup:
                    shutil.rmtree(cleanup, ignore_errors=True)

        job.task = asyncio.get_running_loop().create_task(run())
        return job

    def get(self, job_id: str) -> ImportJob:
        return self._jobs[job_id]

    def cancel(self, job_id: str) -> None:
        job = self._jobs[job_id]
        if job.task and not job.task.done():
            job.state = "cancelled"
            job.stop.set()
            job.task.cancel()
