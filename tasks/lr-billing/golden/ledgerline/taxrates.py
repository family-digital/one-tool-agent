"""Tax jurisdictions known to the engine."""

from dataclasses import dataclass
from decimal import Decimal

from .errors import TaxError


@dataclass(frozen=True)
class TaxComponent:
    name: str
    rate: Decimal
    compound: bool = False


def _c(name, rate, compound=False):
    return TaxComponent(name, Decimal(rate), compound)


DEFAULT_JURISDICTIONS = {
    ("US", "CA"): (_c("CA sales tax", "0.0725"),),
    ("US", "NY"): (_c("NY state tax", "0.04"), _c("NYC local tax", "0.045")),
    ("US", "OR"): (),
    ("US", "TX"): (_c("TX sales tax", "0.0625"),),
    ("CA", "QC"): (_c("GST", "0.05"), _c("QST", "0.09975")),
    ("CA", "ON"): (_c("HST", "0.13"),),
    ("CA", "AB"): (_c("GST", "0.05"),),
    ("IE", None): (_c("VAT", "0.23"),),
    ("DE", None): (_c("VAT", "0.19"),),
    ("FR", None): (_c("VAT", "0.20"),),
    ("NL", None): (_c("VAT", "0.21"),),
    ("SE", None): (_c("VAT", "0.25"),),
    ("GB", None): (_c("VAT", "0.20"),),
    ("CH", None): (_c("VAT", "0.081"),),
    ("JP", None): (_c("Consumption tax", "0.10"),),
    ("KW", None): (),
}

EU_COUNTRIES = frozenset({"AT", "BE", "DE", "DK", "ES", "FI", "FR", "IE", "IT", "NL", "PL", "PT", "SE"})


class TaxTable:
    def __init__(self, jurisdictions=None, seller_country="IE"):
        self._table = dict(DEFAULT_JURISDICTIONS if jurisdictions is None else jurisdictions)
        self.seller_country = seller_country.upper()

    def set(self, country, region, components):
        self._table[(country.upper(), region)] = tuple(components)

    def components(self, country, region=None):
        country = country.upper()
        if (country, region) in self._table:
            return self._table[(country, region)]
        if (country, None) in self._table:
            return self._table[(country, None)]
        raise TaxError(f"no tax jurisdiction for {country}/{region}")
