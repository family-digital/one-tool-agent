"""Exception hierarchy for ledgerline."""


class LedgerlineError(Exception):
    """Base class for every error raised by the package."""


class CurrencyMismatch(LedgerlineError):
    """Two amounts in different currencies were combined."""


class UnknownCurrency(LedgerlineError):
    """A currency code is not in the currency table."""


class PricingError(LedgerlineError):
    """A price cannot be evaluated for the given quantity."""


class CatalogError(LedgerlineError):
    """The product catalog is inconsistent."""


class TaxError(LedgerlineError):
    """Tax cannot be computed for a line."""


class SubscriptionError(LedgerlineError):
    """A subscription or one of its changes is invalid."""


class PaymentError(LedgerlineError):
    """A payment cannot be applied."""


class FxError(LedgerlineError):
    """No exchange rate is known for a currency pair."""
