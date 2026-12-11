"""cProfile of 10 simultaneous matches (PF-06). Run from tests/:  python audit/tools/profile_matches.py"""
import asyncio, cProfile, pstats, random, sys, os, io
sys.argv = sys.argv[:1]
HERE = os.getcwd()
import runpy; runpy.run_path(os.path.join(HERE, "conftest.py")); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "audit"))
from harness import World
from test_audit_concurrency import start_matches
async def main():
    random.seed(1)
    w = World(); await w.setup()
    ms = await start_matches(w, 10, seed=1)
    await asyncio.gather(*(w.finish(mi, timeout=300) for mi, *_ in ms))
    return sum(len(mi.ball_log) for mi, *_ in ms)
pr = cProfile.Profile(); pr.enable(); balls = asyncio.run(main()); pr.disable()
s = io.StringIO(); st = pstats.Stats(pr, stream=s); st.sort_stats("tottime").print_stats(22)
print("balls", balls); print(s.getvalue()[:6000])
s = io.StringIO(); st = pstats.Stats(pr, stream=s); st.sort_stats("cumulative").print_stats("core[/\\\\]", 25); print(s.getvalue()[:7000])
