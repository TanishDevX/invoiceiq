"""Dedicated background queue writer for pipeline stage events."""
from __future__ import annotations

import logging
import queue
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from sqlalchemy.orm import Session
from app.models import StageEvent

logger = logging.getLogger(__name__)

_SENTINEL = object()


class EventWriter:
    """Threaded FIFO background queue writer for StageEvents.
    
    Nodes enqueue events instantly without blocking on database I/O.
    In synchronous mode (used in SQLite unit tests), events are written directly inline.
    """

    def __init__(self, session_factory: Callable[[], Session], sync_mode: bool = False):
        self.session_factory = session_factory
        self.sync_mode = sync_mode
        self._queue: queue.Queue[Any] = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._stopped = False

        if not self.sync_mode:
            self._thread = threading.Thread(target=self._worker, daemon=True, name="EventWriterWorker")
            self._thread.start()

    def enqueue(
        self,
        invoice_id: str,
        stage: str,
        status: str,
        message: str,
        detail: Optional[dict[str, Any]] = None,
        seq: Optional[int] = None,
    ) -> None:
        item = {
            "invoice_id": invoice_id,
            "seq": seq,
            "stage": stage,
            "status": status,
            "message": message[:500] if message else "",
            "detail": detail or {},
            "now": datetime.now(timezone.utc),
        }
        if self.sync_mode:
            self._write_item(item)
        else:
            self._queue.put(item)

    def _worker(self) -> None:
        """Worker running on a dedicated raw DB-API autocommit connection."""
        from app.database import engine
        import json

        # Connect with isolation_level="AUTOCOMMIT" so each INSERT is a single round trip with no BEGIN/COMMIT
        raw_conn = None
        try:
            raw_conn = engine.connect().execution_options(isolation_level="AUTOCOMMIT")
        except Exception as e:
            logger.warning(f"Could not open autocommit connection for EventWriter: {e}")

        insert_sql = """
            INSERT INTO stage_events (id, invoice_id, seq, stage, status, message, detail, started_at, ended_at)
            VALUES (:id, :invoice_id, :seq, :stage, :status, :message, :detail, :started_at, :ended_at)
        """

        while True:
            try:
                item = self._queue.get()
                if item is _SENTINEL:
                    self._queue.task_done()
                    break

                if raw_conn is not None:
                    try:
                        from sqlalchemy import text
                        import uuid
                        now = item["now"]
                        status = item["status"]
                        raw_conn.execute(
                            text(insert_sql),
                            {
                                "id": str(uuid.uuid4()),
                                "invoice_id": item["invoice_id"],
                                "seq": item["seq"] if item["seq"] is not None else 1,
                                "stage": item["stage"],
                                "status": status,
                                "message": item["message"],
                                "detail": json.dumps(item["detail"]),
                                "started_at": now,
                                "ended_at": now if status != "running" else None,
                            },
                        )
                    except Exception as ex:
                        # Fallback to session
                        self._write_item(item)
                else:
                    self._write_item(item)
            except Exception as e:
                logger.warning(f"Error in EventWriter worker loop: {e}")
            finally:
                try:
                    self._queue.task_done()
                except Exception:
                    pass

        if raw_conn is not None:
            try:
                raw_conn.close()
            except Exception:
                pass

    def _write_item(self, item: dict[str, Any]) -> None:
        try:
            with self.session_factory() as session:
                now = item["now"]
                status = item["status"]
                event = StageEvent(
                    invoice_id=item["invoice_id"],
                    seq=item["seq"] if item["seq"] is not None else 1,
                    stage=item["stage"],
                    status=status,
                    message=item["message"],
                    detail=item["detail"],
                    started_at=now,
                    ended_at=now if status != "running" else None,
                )
                session.add(event)
                session.commit()
        except Exception as e:
            logger.warning(f"EventWriter failed to persist event for invoice {item.get('invoice_id')}: {e}")

    def flush(self, timeout: float = 10.0) -> bool:
        """Wait until all pending events in the queue have been written, bounded by timeout."""
        if not self.sync_mode and self._thread and self._thread.is_alive():
            import time
            deadline = time.monotonic() + timeout
            with self._queue.all_tasks_done:
                while self._queue.unfinished_tasks:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        logger.error(
                            "EventWriter.flush() timed out after %.1fs with %d unfinished task(s); continuing.",
                            timeout,
                            self._queue.unfinished_tasks,
                        )
                        return False
                    self._queue.all_tasks_done.wait(timeout=remaining)
        return True

    def close(self) -> None:
        """Flush and terminate the worker thread."""
        if not self.sync_mode and self._thread and self._thread.is_alive():
            self._queue.put(_SENTINEL)
            self._thread.join(timeout=5.0)
