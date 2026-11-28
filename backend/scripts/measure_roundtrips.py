"""Detailed breakdown of round trips, statements, commits, and per-stage timings on Neon."""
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

class RoundTripProfiler:
    def __init__(self):
        self.statement_count = 0
        self.commit_count = 0
        self.rollback_count = 0
        self.begin_count = 0

    def before_cursor_execute(self, conn, cursor, statement, parameters, context, executemany):
        self.statement_count += 1

    def on_commit(self, conn):
        self.commit_count += 1

    def on_rollback(self, conn):
        self.rollback_count += 1

    def on_begin(self, conn):
        self.begin_count += 1


if __name__ == "__main__":
    # 1. SELECT 1 median
    rtt_samples = []
    with SessionLocal() as s:
        for _ in range(10):
            t0 = time.perf_counter()
            s.execute(text("SELECT 1")).scalar()
            t1 = time.perf_counter()
            rtt_samples.append((t1 - t0) * 1000.0)
    median_rtt = statistics.median(rtt_samples)
    print(f"Neon SELECT 1 RTT (median of 10): {median_rtt:.1f}ms")

    sample_01 = Path(__file__).resolve().parent.parent / "samples" / "01_inv_northwind_clean.pdf"
    file_bytes = sample_01.read_bytes()

    with SessionLocal() as s:
        inv = Invoice(
            filename="01_inv_northwind_clean.pdf",
            file_bytes=file_bytes,
            status="queued",
            created_at=datetime.now(timezone.utc),
        )
        s.add(inv)
        s.commit()
        inv_id = inv.id

    profiler = RoundTripProfiler()
    event.listen(Engine, "before_cursor_execute", profiler.before_cursor_execute)
    event.listen(Engine, "commit", profiler.on_commit)
    event.listen(Engine, "rollback", profiler.on_rollback)
    event.listen(Engine, "begin", profiler.on_begin)

    t_start = time.perf_counter()
    res = run_pipeline(inv_id)
    t_end = time.perf_counter()

    event.remove(Engine, "before_cursor_execute", profiler.before_cursor_execute)
    event.remove(Engine, "commit", profiler.on_commit)
    event.remove(Engine, "rollback", profiler.on_rollback)
    event.remove(Engine, "begin", profiler.on_begin)

    total_wall_ms = (t_end - t_start) * 1000.0

    with SessionLocal() as s:
        events = s.query(StageEvent).filter(StageEvent.invoice_id == inv_id).order_by(StageEvent.seq).all()
        inv_row = s.get(Invoice, inv_id)

    total_round_trips = profiler.statement_count + profiler.commit_count

    print(f"\n--- Round Trip Counts ---")
    print(f"SQL Statements: {profiler.statement_count}")
    print(f"COMMITs:        {profiler.commit_count}")
    print(f"BEGINs:         {profiler.begin_count}")
    print(f"Total Round-Trips (Statements + Commits): {total_round_trips}")
    print(f"Total Wall Time: {total_wall_ms:.1f}ms")

    print(f"\n--- Per-Stage Timings (from Event Timestamps) ---")
    print(f"{'Stage':<20} {'Status':<10} {'Start':<28} {'End':<28} {'Duration (ms)':<15}")
    stage_durations = {}
    stage_events = {}
    for ev in events:
        stage_events.setdefault(ev.stage, []).append(ev)

    for stage_name, ev_list in stage_events.items():
        if len(ev_list) == 2:
            run_ev, end_ev = ev_list[0], ev_list[1]
            dur_ms = (end_ev.ended_at - run_ev.started_at).total_seconds() * 1000.0 if (end_ev.ended_at and run_ev.started_at) else 0.0
            s_str = run_ev.started_at.isoformat() if run_ev.started_at else "-"
            e_str = end_ev.ended_at.isoformat() if end_ev.ended_at else "-"
            print(f"{stage_name:<20} {end_ev.status:<10} {s_str:<28} {e_str:<28} {dur_ms:<15.1f}")
        elif len(ev_list) == 1:
            ev = ev_list[0]
            s_str = ev.started_at.isoformat() if ev.started_at else "-"
            e_str = ev.ended_at.isoformat() if ev.ended_at else "-"
            dur_ms = (ev.ended_at - ev.started_at).total_seconds() * 1000.0 if (ev.ended_at and ev.started_at) else 0.0
            print(f"{stage_name:<20} {ev.status:<10} {s_str:<28} {e_str:<28} {dur_ms:<15.1f}")
