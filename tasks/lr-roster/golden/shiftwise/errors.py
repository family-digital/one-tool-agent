"""Exceptions raised by shiftwise."""


class ShiftwiseError(Exception):
    """Base class."""


class DataError(ShiftwiseError):
    """Input data is malformed; the message names the record and the field."""


class RosterError(ShiftwiseError):
    """An operation on a roster is not possible."""
