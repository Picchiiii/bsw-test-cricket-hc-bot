"""QA audit tests (December 2026 audit). See docs/TESTING_GUIDE.md.

These tests are OPT-IN: they only run when BSW_AUDIT=1 is set, so the normal `cd tests && python -m pytest -q`
run (which must stay green) is unchanged. Several audit tests are written to assert the CORRECT behaviour and
currently FAIL because they reproduce open bugs (see docs/BUG_FIX_PRIORITY.md); once a bug is fixed the test
becomes its regression test.

Run:  cd tests && BSW_AUDIT=1 python -m pytest -q audit
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TESTS = os.path.dirname(HERE)

# Re-use the main test set-up (fake discord first on sys.path, test config, SQLite, webhooks blanked) even when
# pytest is pointed at this folder directly and would not load tests/conftest.py on its own.
runpy.run_path(os.path.join(TESTS, "conftest.py"))
if TESTS not in sys.path:
    sys.path.insert(0, TESTS)

if os.getenv("BSW_AUDIT") != "1":
    collect_ignore_glob = ["test_*.py"]
