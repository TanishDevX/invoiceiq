"""Measure Neon latency and query profiles before and after optimization."""
from __future__ import annotations

import statistics
import time
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import event, text
from sqlalchemy.engine import Engine

from app.database import SessionLocal, engine
from app.models import Invoice, StageEvent
from app.pipeline.runner import run_pipeline

# 1. Measure raw SELECT 1 RTT (median of 10)
def measure_rtt():
    times = []
    with SessionLocal() as s:
        for _ in range(10):
            t0 = time.perf_counter()
            s.execute(text("SELECT 1")).scalar()
            t1 = time.perf_counter()
            times.append((t1 - t0) * 1000.0)
    return statistics.median(times), times

# 2. Query profiling listener
class QueryProfiler:
    def __init__(self):
        self.statements = []
        self.active_stage = None
        self.stage_stats = {}  # stage -> {"queries": int, "db_time_ms": float}

    def start_stage(self, stage: str):
        self.active_stage = stage
        if stage not in self.stage_stats:
            self.stage_stats[stage] = {"queries": 0, "db_time_ms": 0.0}

    def before_cursor_execute(self, conn, cursor, statement, parameters, context, executemany):
        conn.info.setdefault('query_start_time', []).append(time.perf_counter())

    def after_cursor_execute(self, conn, cursor, statement, parameters, context, executemany):
        total = (time.perf_counter() - conn.info['query_start_time'].pop()) * 1000.0
        stage = self.active_stage or "other"
        if stage not in self.stage_stats:
            self.stage_stats[stage] = {"queries": 0, "db_time_ms": 0.0}
        self.stage_stats[stage]["queries"] += 1
        self.stage_stats[stage]["db_time_ms"] += total


if __name__ == "__main__":
    median_rtt, all_rtt = measure_rtt()
    print(f"Neon SELECT 1 RTT (median of 10): {median_rtt:.1f}ms")
    print(f"Raw RTTs: {[round(x, 1) for x in all_rtt]}")

    sample_01 = Path(__file__).resolve().parent.parent / "samples" / "01_inv_northwind_clean.pdf"
    if not sample_01.exists():
        print("Sample 01 not found at:", sample_01)
        exit(1)

    file_bytes = sample_01.read_bytes()

    # Create an invoice in DB
    with SessionLocal() as s:
        inv = Invoice(
            filename="01_clean_po_match.pdf",
            file_bytes=file_bytes,
            status="queued",
            created_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

    profiler = QueryProfiler()
    event.listen(Engine, "before_cursor_execute", profiler.before_cursor_execute)
    event.listen(Engine, "after_cursor_execute", profiler.after_cursor_execute)

    t_start = time.perf_counter()
    run_pipeline(inv_id)
    t_end = time.perf_counter()

    event.remove(Engine, "before_cursor_execute", profiler.before_cursor_execute)
    event.remove(Engine, "after_cursor_execute", profiler.after_cursor_execute)

    total_wall_ms = (t_end - t_start) * 1000.0

    with SessionLocal() as s:
        events = s.query(StageEvent).filter(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq).all()
        invoice = s.get(Invoice, inv_id)

    print(f"\n--- Invoice {inv_id} Profile ---")
    print(f"Total pipeline wall time: {total_wall_ms:.1f}ms")
    print(f"Decision: {invoice.decision}, Final Status: {invoice.final_status}")
    print("\nStage Events:")
    total_db_queries = sum(v["queries"] for v in profiler.stage_stats.values())
    total_db_time = sum(v["db_time_ms"] for v in profiler.stage_stats.values())
    print(f"{'Seq':<4} {'Stage':<18} {'Status':<10} {'Started':<26} {'Ended':<26} {'Msg':<30}")
    for e in events:
        s_str = e.started_at.isoformat() if e.started_at else "-"
        e_str = e.ended_at.isoformat() if e.ended_at else "-"
        print(f"{e.seq:<4} {e.stage:<18} {e.status:<10} {s_str:<26} {e_str:<26} {e.message[:30]:<30}")

    print("\nDB Profiler Aggregates:")
    for stage, stat in profiler.stage_stats.items():
        print(f"  Stage {stage:<18}: {stat['queries']:>3} queries, {stat['db_time_ms']:>8.1f}ms DB time")
    print(f"Total DB: {total_db_queries} queries, {total_db_time:.1f}ms DB time")
