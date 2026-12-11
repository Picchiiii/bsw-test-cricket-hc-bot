"""Measure how Store.flush waits (PF-05). Run from tests/:  BSW_AUDIT=1 python audit/tools/flush_probe.py <output folder>"""
import asyncio, random, sys, os, time, json, statistics
HERE = os.getcwd()
import runpy; runpy.run_path(os.path.join(HERE, "conftest.py")); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "audit"))
print("python", sys.version.split()[0], "monotonic clock:", time.get_clock_info("monotonic"))
from harness import World
from test_audit_concurrency import start_matches
from core.backend import persistence
waits, spins = [], []
orig_flush = persistence.Store.flush
orig_sleep = asyncio.sleep
async def timed_flush(self, mi):
    t0 = time.perf_counter(); n = [0]
    async def counting_sleep(d, *a):
        n[0] += 1
        return await orig_sleep(d, *a)
    persistence.asyncio.sleep = counting_sleep
    try:
        return await orig_flush(self, mi)
    finally:
        persistence.asyncio.sleep = orig_sleep
        waits.append(time.perf_counter() - t0); spins.append(n[0])
persistence.Store.flush = timed_flush
async def main():
    random.seed(1); w = World(); await w.setup()
    ms = await start_matches(w, 5, seed=1)
    await asyncio.gather(*(w.finish(mi, timeout=300) for mi, *_ in ms))
asyncio.run(main())
out = {"flush_calls": len(waits), "wait_ms_median": round(statistics.median(waits)*1000,1), "wait_ms_max": round(max(waits)*1000,1),
       "poll_iterations_median": statistics.median(spins), "poll_iterations_max": max(spins),
       "polls_per_second_while_waiting": round(sum(spins)/sum(waits),0)}
print(out); json.dump(out, open(os.path.join(sys.argv[1], "perf_flush_polling.json"), "w"), indent=2)
