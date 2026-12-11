"""Errors."""


class PlanError(Exception):
    """Bad input data or a request that cannot be planned.

    The message names the record and the field that is wrong.
    """
