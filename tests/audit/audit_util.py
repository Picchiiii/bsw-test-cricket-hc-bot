"""Helpers for the audit tests: extra guilds, measurement (CPU, memory, event-loop lag, tasks) and evidence files."""
import asyncio
import gc
import json
import os
import statistics
import time
import tracemalloc

import discord

from harness import Player

try:
    import psutil
except Exception:          # psutil is optional: measurements are then reported as None
    psutil = None

EVIDENCE_DIR = os.getenv("BSW_AUDIT_OUT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")


def save_evidence(name: str, data) -> str:
    os.makedirs(EVIDENCE_DIR, exist_ok=True)
    path = os.path.join(EVIDENCE_DIR, f"{name}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    return path


def new_guild(world, name):
    """A second (third, …) server the bot is in."""
    g = discord.Guild(name)
    world.bot.guilds.append(g)
    return g


def channel_in(world, guild, name):
    """World.channel(), but in another guild."""
    old = world.guild
    world.guild = guild
    try:
        return world.channel(name)
    finally:
        world.guild = old


def players_in(world, guild, names, strategy=None):
    old = world.guild
    world.guild = guild
    try:
        return [Player(world, n, strategy=strategy) for n in names]
    finally:
        world.guild = old


class LoopLag:
    """Event-loop responsiveness, sampled every `interval` seconds without busy-waiting.

    * queue_ms: time from loop.call_soon() to the callback running = how long any ready coroutine (a ball, a
      button press) waits behind other work. This is the number that matters for players.
    * timer_late_ms: how late a sleep(interval) wakes up (perf_counter). On Windows asyncio fires timers up to the
      clock resolution (~15.6 ms) EARLY, so small values here are clipped to 0; large values are still meaningful.
    """

    def __init__(self, interval=0.05):
        self.interval = interval
        self.queue = []
        self.late = []
        self._task = None

    async def _run(self):
        loop = asyncio.get_running_loop()
        while True:
            t0 = time.perf_counter()
            await asyncio.sleep(self.interval)
            self.late.append(max(0.0, time.perf_counter() - t0 - self.interval))
            fut = loop.create_future()
            t1 = time.perf_counter()
            loop.call_soon(fut.set_result, None)
            await fut
            self.queue.append(time.perf_counter() - t1)

    def start(self):
        self._task = asyncio.create_task(self._run())

    async def stop(self):
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass

    @staticmethod
    def _stats(values):
        s = sorted(values) or [0.0]
        p = lambda q: s[min(len(s) - 1, int(len(s) * q))]
        return {"mean_ms": round(statistics.mean(s) * 1000, 2), "p95_ms": round(p(0.95) * 1000, 2),
                "p99_ms": round(p(0.99) * 1000, 2), "max_ms": round(s[-1] * 1000, 2)}

    def summary(self):
        return {"samples": len(self.queue), "queue_ms": self._stats(self.queue), "timer_late_ms": self._stats(self.late)}


class Meter:
    """Wall time, process CPU time, RSS and Python heap (tracemalloc) around a block of work."""

    def __init__(self, trace_heap=False):
        self.proc = psutil.Process() if psutil else None
        self.trace_heap = trace_heap      # tracemalloc slows Python down a lot: only for memory-focused runs

    def _rss(self):
        return self.proc.memory_info().rss if self.proc else None

    def _cpu(self):
        if not self.proc:
            return None
        t = self.proc.cpu_times()
        return t.user + t.system

    def start(self):
        gc.collect()
        self.t0 = time.perf_counter()
        self.cpu0 = self._cpu()
        self.rss0 = self._rss()
        if self.trace_heap:
            tracemalloc.start()
        self.heap0 = tracemalloc.get_traced_memory()[0] if self.trace_heap else 0
        self.tasks0 = len(asyncio.all_tasks())

    def stop(self):
        wall = time.perf_counter() - self.t0
        heap_now, heap_peak = tracemalloc.get_traced_memory() if self.trace_heap else (0, 0)
        if self.trace_heap:
            tracemalloc.stop()
        gc.collect()
        cpu = self._cpu()
        rss = self._rss()
        return {
            "wall_s": round(wall, 2),
            "cpu_s": round(cpu - self.cpu0, 2) if cpu is not None else None,
            "cpu_pct_of_one_core": round((cpu - self.cpu0) / wall * 100, 1) if cpu is not None and wall else None,
            "rss_start_mb": round(self.rss0 / 2**20, 1) if self.rss0 else None,
            "rss_end_mb": round(rss / 2**20, 1) if rss else None,
            "heap_growth_mb": round((heap_now - self.heap0) / 2**20, 2) if self.trace_heap else None,
            "heap_peak_mb": round(heap_peak / 2**20, 2) if self.trace_heap else None,
            "tasks_start": self.tasks0,
            "tasks_end": len(asyncio.all_tasks()),
        }


def ball_count(mi) -> int:
    return len(mi.ball_log)
