import threading
import uuid

from fastapi import HTTPException

from . import report
from .schemas import PeriodInput


class ReportJobs:
    """Estado em memória do relatório assíncrono.

    Sobreviver a um reinício da aplicação está fora do contrato, então não há fila.
    """

    def __init__(self):
        self._jobs: dict[str, dict] = {}
        self._lock = threading.Lock()

    def start(self, period: PeriodInput, source, gateway, capability: str) -> str:
        total = len(source.in_period(period.start, period.end))
        job_id = uuid.uuid4().hex[:8]
        with self._lock:
            self._jobs[job_id] = {
                "state": "pending",
                "done": 0,
                "total": total,
                "reason": None,
                "result": None,
            }
        threading.Thread(
            target=self._run,
            args=(job_id, period, source, gateway, capability),
            daemon=True,
        ).start()
        return job_id

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            return dict(job)

    def _run(self, job_id: str, period: PeriodInput, source, gateway, capability: str) -> None:
        with self._lock:
            self._jobs[job_id]["state"] = "running"

        def on_progress(done: int, total: int) -> None:
            with self._lock:
                self._jobs[job_id]["done"] = done
                self._jobs[job_id]["total"] = total

        try:
            result = report.topics(
                period,
                source,
                gateway,
                capability,
                timeout=70,
                on_progress=on_progress,
            )
        except HTTPException as exc:
            reason = exc.detail if isinstance(exc.detail, str) else "Relatório de temas indisponível"
            with self._lock:
                self._jobs[job_id]["state"] = "failed"
                self._jobs[job_id]["reason"] = reason
            return
        with self._lock:
            self._jobs[job_id]["state"] = "done"
            self._jobs[job_id]["result"] = result
