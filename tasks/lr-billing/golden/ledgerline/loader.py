"""Build an engine from a plain scenario dictionary (as kept in fixtures)."""

from .catalog import catalog_from_dict
from .coupons import CouponBook, coupon_from_dict
from .customers import CustomerBook, customer_from_dict, opening_credit
from .engine import BillingEngine
from .fx import RateTable
from .subscription import subscription_from_dict
from .taxrates import TaxTable


def load_scenario(data):
    catalog = catalog_from_dict(data)
    customers = CustomerBook()
    coupons = CouponBook()
    for raw in data.get("coupons", ()):
        coupons.add(coupon_from_dict(raw))
    rates = RateTable({tuple(k.split("/")): v for k, v in data.get("rates", {}).items()})
    table = TaxTable(seller_country=data.get("seller_country", "IE"))
    engine = BillingEngine(catalog, customers, coupons, table, rates)
    for raw in data.get("customers", ()):
        customer = customers.add(customer_from_dict(raw))
        credit = opening_credit(raw)
        if credit:
            engine.credits.add(customer.id, credit, "opening balance")
    for raw in data.get("subscriptions", ()):
        engine.add_subscription(subscription_from_dict(raw))
    for raw in data.get("usage", ()):
        engine.usage.record(raw["item"], raw["quantity"], raw["at"], raw.get("key"))
    return engine
