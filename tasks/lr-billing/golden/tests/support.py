"""Shared fixtures for the ledgerline tests."""

from datetime import date
from decimal import Decimal

from ledgerline.catalog import catalog_from_dict
from ledgerline.coupons import CouponBook, coupon_from_dict
from ledgerline.customers import Customer, CustomerBook
from ledgerline.engine import BillingEngine
from ledgerline.fx import RateTable
from ledgerline.subscription import subscription_from_dict
from ledgerline.taxrates import TaxTable

D = Decimal

CATALOG = {
    "products": [
        {"id": "basic", "name": "Basic"},
        {"id": "seats", "name": "Seats"},
        {"id": "calls", "name": "Calls"},
        {"id": "gb", "name": "Storage"},
        {"id": "eu", "name": "EU plan"},
        {"id": "course", "name": "Course", "tax_code": "exempt"},
        {"id": "yearly", "name": "Yearly"},
    ],
    "prices": [
        {"id": "basic-usd", "product": "basic", "currency": "USD", "unit_amount": "20.00"},
        {"id": "basic-plus-usd", "product": "basic", "currency": "USD", "unit_amount": "35.00"},
        {
            "id": "seats-usd",
            "product": "seats",
            "currency": "USD",
            "scheme": "graduated",
            "tiers": [
                {"up_to": 5, "unit_amount": "10.00"},
                {"up_to": 20, "unit_amount": "8.00", "flat_amount": "15.00"},
                {"up_to": None, "unit_amount": "6.00"},
            ],
        },
        {
            "id": "seats-vol-usd",
            "product": "seats",
            "currency": "USD",
            "scheme": "volume",
            "tiers": [
                {"up_to": 5, "unit_amount": "10.00"},
                {"up_to": 20, "unit_amount": "8.00", "flat_amount": "15.00"},
                {"up_to": None, "unit_amount": "6.00", "flat_amount": "30.00"},
            ],
        },
        {
            "id": "calls-usd",
            "product": "calls",
            "currency": "USD",
            "scheme": "package",
            "package_size": 100,
            "package_amount": "1.50",
            "usage_type": "metered",
        },
        {
            "id": "gb-usd",
            "product": "gb",
            "currency": "USD",
            "unit_amount": "0.10",
            "usage_type": "metered",
            "aggregate": "max",
        },
        {"id": "eu-eur", "product": "eu", "currency": "EUR", "unit_amount": "119.00", "tax_behavior": "inclusive"},
        {"id": "eu-net-eur", "product": "eu", "currency": "EUR", "unit_amount": "100.00"},
        {"id": "course-usd", "product": "course", "currency": "USD", "unit_amount": "80.00"},
        {"id": "yearly-usd", "product": "yearly", "currency": "USD", "unit_amount": "1200.00", "interval": "year"},
    ],
}

COUPONS = [
    {"id": "P10", "percent_off": 10, "duration": "forever"},
    {"id": "P25ONCE", "percent_off": 25, "duration": "once"},
    {"id": "P50X3", "percent_off": 50, "duration": "repeating", "duration_in_periods": 3},
    {"id": "A5", "amount_off": "5.00", "currency": "USD", "duration": "forever"},
    {"id": "SEATS20", "percent_off": 20, "duration": "forever", "applies_to": ["seats"]},
]


def catalog():
    return catalog_from_dict(CATALOG)


def coupons():
    book = CouponBook()
    for raw in COUPONS:
        book.add(coupon_from_dict(raw))
    return book


def customer(cid="c1", currency="USD", country="US", region="OR", **kw):
    return Customer(cid, cid.upper(), currency, country, region, **kw)


def engine(*customers, rates=None):
    book = CustomerBook()
    for c in customers or (customer(),):
        book.add(c)
    return BillingEngine(catalog(), book, coupons(), TaxTable(), rates or RateTable({("EUR", "USD"): "1.10"}))


def sub(sid="s1", customer_id="c1", anchor="2025-01-01", items=None, **extra):
    raw = {"id": sid, "customer": customer_id, "anchor": anchor, "items": items or [{"id": "i1", "price": "basic-usd"}]}
    raw.update(extra)
    return subscription_from_dict(raw)


def d(text):
    return date.fromisoformat(text)
