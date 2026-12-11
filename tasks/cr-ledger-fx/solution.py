"""Reference solution for cr-ledger-fx: repair the package, run its suite, compute the total."""
import sys
sys.dont_write_bytecode = True  # keep data/ free of __pycache__
import importlib
import os
import shutil
import sys
import tempfile
import unittest

DATA = os.path.abspath("data")

FIXES = [
    ("ledger/fx.py", "bisect.bisect_left(dates, day) - 1", "bisect.bisect_right(dates, day) - 1"),
    ("ledger/amounts.py",
     '    negative = s.startswith("-")\n    if negative:\n        s = s[1:].strip()\n',
     '    if s.startswith("-"):\n        negative = not negative\n        s = s[1:].strip()\n'),
    ("ledger/accounts.py", "    return account.startswith(root)\n",
     "    return account == root or account.startswith(root + SEP)\n"),
]

with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "work")
    shutil.copytree(DATA, work, ignore=shutil.ignore_patterns("*.csv"))
    for rel, old, new in FIXES:
        path = os.path.join(work, rel)
        text = open(path).read()
        assert text.count(old) == 1, rel
        open(path, "w").write(text.replace(old, new))
    sys.path.insert(0, work)
    suite = unittest.defaultTestLoader.discover(os.path.join(work, "tests"), top_level_dir=work)
    result = unittest.TextTestRunner(stream=open(os.devnull, "w")).run(suite)
    assert result.wasSuccessful(), (result.failures, result.errors)
    report = importlib.import_module("ledger.report")
    total = report.account_total(os.path.join(DATA, "journal.csv"), os.path.join(DATA, "rates.csv"),
                                 "Expenses:Food", "2025-01-01", "2025-12-31")
    print("tests run:", result.testsRun, file=sys.stderr)
    print(total)
