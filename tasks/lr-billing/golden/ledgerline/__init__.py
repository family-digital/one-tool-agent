"""ledgerline: a small subscription billing engine.

The public entry points are :class:`ledgerline.engine.BillingEngine` and
:func:`ledgerline.loader.load_scenario`.  Everything is computed with
``decimal.Decimal``; floats are accepted at the edges and converted through
their string form.
"""

__version__ = "2.7.1"
