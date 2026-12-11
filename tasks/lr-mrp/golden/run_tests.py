"""Run the unittest suite in-process.

    import run_tests; result = run_tests.run_tests()

The package and the tests are imported afresh on every call, so edits made
since the last run are picked up.  Pass ``pattern`` to run one file, e.g.
``run_tests(pattern="test_netting.py")``.
"""

import importlib
import io
import os
import sys
import unittest

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
PACKAGE = "plantwise"


def _purge():
    for name in list(sys.modules):
        if name in (PACKAGE, "tests") or name.startswith(PACKAGE + ".") or name.startswith("tests."):
            del sys.modules[name]
    importlib.invalidate_caches()


def run_tests(pattern="test*.py", verbosity=1):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    _purge()
    suite = unittest.defaultTestLoader.discover(os.path.join(HERE, "tests"), pattern=pattern, top_level_dir=HERE)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=verbosity).run(suite)
    print(stream.getvalue())
    return result


if __name__ == "__main__":
    outcome = run_tests()
    sys.exit(0 if outcome.wasSuccessful() else 1)
