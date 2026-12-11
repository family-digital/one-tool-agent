"""shiftwise: staff rostering and pay for shift-based sites.

Load a dataset with :func:`shiftwise.loader.load_dataset`, build a roster
with :func:`shiftwise.solver.greedy.solve`, check it with
:func:`shiftwise.validate.validate_roster` and pay it with
:func:`shiftwise.pay.payslip.payroll`.
"""

__version__ = "1.12.0"
