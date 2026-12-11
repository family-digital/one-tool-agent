"""Tax on invoice lines (SPEC.md section 8)."""

from .errors import TaxError
from .money import round_money
from .taxrates import EU_COUNTRIES

REVERSE_CHARGE_NOTE = "Reverse charge: VAT to be accounted for by the recipient"
EXEMPT_NOTE = "Customer is tax exempt"


def is_reverse_charge(customer, seller_country):
    return (
        customer.is_business
        and customer.country != seller_country
        and customer.country in EU_COUNTRIES
        and seller_country in EU_COUNTRIES
    )


def line_taxes(taxable, components, behavior, currency):
    """[(name, amount)] for one line, each tax rounded on its own."""
    if not components:
        return []
    if behavior == "inclusive":
        if len(components) != 1:
            raise TaxError("tax-inclusive prices need a jurisdiction with exactly one tax")
        comp = components[0]
        return [(comp.name, round_money(taxable * comp.rate / (1 + comp.rate), currency))]
    taxes = []
    for comp in components:
        base = taxable
        if comp.compound:
            base = taxable + sum((amount for _, amount in taxes), 0)
        taxes.append((comp.name, round_money(base * comp.rate, currency)))
    return taxes


def customer_components(customer, table):
    """Tax components for a customer and the note the invoice should carry."""
    if customer.tax_exempt:
        return (), EXEMPT_NOTE
    if is_reverse_charge(customer, table.seller_country):
        return (), REVERSE_CHARGE_NOTE
    return table.components(customer.country, customer.region), None


def apply_tax(lines, customer, table, catalog, currency):
    """Fill ``line.taxes`` for every line; returns the invoice note, if any."""
    components, note = customer_components(customer, table)
    for line in lines:
        product = catalog.product(line.product_id)
        comps = () if product.tax_code == "exempt" else components
        line.taxes = line_taxes(line.taxable, comps, line.tax_behavior, currency)
    return note
