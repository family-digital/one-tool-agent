"""Probes: fixed calls into ledgerline whose values are reported.

``run_probes()`` imports ledgerline afresh on every call (it drops any
``ledgerline`` modules already in ``sys.modules``), runs every probe and
returns ``{probe name: value}``.  A probe that raises is reported as
``"ERROR: <exception type>: <message>"``.  Running this file prints one
``name = value`` line per probe.
"""

import importlib
import os
import sys

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

PRODUCTS = [
    {"id": "pro", "name": "Pro plan"},
    {"id": "seats", "name": "Team seats"},
    {"id": "api", "name": "API calls"},
    {"id": "storage", "name": "Storage GB"},
    {"id": "support", "name": "Priority support"},
    {"id": "workshop", "name": "Onboarding workshop", "tax_code": "exempt"},
    {"id": "eu-biz", "name": "Business (EU)"},
    {"id": "eu-team", "name": "Team (EU)"},
    {"id": "starter", "name": "Starter"},
    {"id": "enterprise", "name": "Enterprise"},
]

PRICES = [
    {"id": "pro-usd", "product": "pro", "currency": "USD", "unit_amount": "49.00"},
    {"id": "pro-cad", "product": "pro", "currency": "CAD", "unit_amount": "65.00"},
    {
        "id": "seats-usd",
        "product": "seats",
        "currency": "USD",
        "scheme": "graduated",
        "tiers": [
            {"up_to": 10, "unit_amount": "12.00"},
            {"up_to": 50, "unit_amount": "9.50", "flat_amount": "25.00"},
            {"up_to": None, "unit_amount": "7.00", "flat_amount": "40.00"},
        ],
    },
    {
        "id": "api-usd",
        "product": "api",
        "currency": "USD",
        "scheme": "graduated",
        "usage_type": "metered",
        "aggregate": "sum",
        "tiers": [
            {"up_to": 10000, "unit_amount": "0.002"},
            {"up_to": 100000, "unit_amount": "0.0015", "flat_amount": "5.00"},
            {"up_to": None, "unit_amount": "0.001", "flat_amount": "20.00"},
        ],
    },
    {
        "id": "storage-usd",
        "product": "storage",
        "currency": "USD",
        "scheme": "volume",
        "usage_type": "metered",
        "aggregate": "max",
        "tiers": [
            {"up_to": 100, "unit_amount": "0.30"},
            {"up_to": 1000, "unit_amount": "0.25", "flat_amount": "10.00"},
            {"up_to": None, "unit_amount": "0.20", "flat_amount": "60.00"},
        ],
    },
    {"id": "support-usd", "product": "support", "currency": "USD", "unit_amount": "150.00"},
    {"id": "workshop-usd", "product": "workshop", "currency": "USD", "unit_amount": "300.00"},
    {"id": "eu-biz-eur", "product": "eu-biz", "currency": "EUR", "unit_amount": "119.00", "tax_behavior": "inclusive"},
    {"id": "eu-team-eur", "product": "eu-team", "currency": "EUR", "unit_amount": "79.95"},
    {"id": "eu-team-lite-eur", "product": "eu-team", "currency": "EUR", "unit_amount": "29.95"},
    {"id": "starter-jpy", "product": "starter", "currency": "JPY", "unit_amount": "4980"},
    {"id": "enterprise-usd", "product": "enterprise", "currency": "USD", "unit_amount": "12000.00", "interval": "year"},
    {"id": "packs-usd", "product": "api", "currency": "USD", "scheme": "package", "package_size": 1000, "package_amount": "2.50"},
]

COUPONS = [
    {"id": "LAUNCH20", "percent_off": 20, "duration": "repeating", "duration_in_periods": 3},
    {"id": "SORRY500", "amount_off": "500.00", "currency": "USD", "duration": "once", "applies_to": ["pro"]},
    {"id": "LOYAL10", "percent_off": 10, "duration": "forever"},
    {"id": "SEATS15", "percent_off": 15, "duration": "forever", "applies_to": ["seats"]},
    {"id": "WELCOME", "percent_off": "12.5", "duration": "repeating", "duration_in_periods": 2},
    {"id": "EUR40", "amount_off": "40.00", "currency": "EUR", "duration": "repeating", "duration_in_periods": 2},
]

RATES = {"EUR/USD": "1.0850", "USD/JPY": "151.27", "USD/CAD": "1.3725", "GBP/USD": "1.2710"}

CUSTOMERS = [
    {"id": "acme", "name": "Acme Robotics", "currency": "USD", "country": "US", "region": "CA", "invoice_prefix": "ACM"},
    {"id": "nova", "name": "Nova Health", "currency": "USD", "country": "US", "region": "NY", "net_terms": 15},
    {"id": "haus", "name": "Haus Weber", "currency": "EUR", "country": "DE"},
    {"id": "lumen", "name": "Lumen SAS", "currency": "EUR", "country": "FR", "vat_id": "FR00123456789"},
    {"id": "maple", "name": "Maple & Co", "currency": "CAD", "country": "CA", "region": "QC", "invoice_prefix": "MPL"},
    {"id": "sakura", "name": "Sakura KK", "currency": "JPY", "country": "JP"},
    {"id": "civic", "name": "Civic Works", "currency": "USD", "country": "US", "region": "TX", "tax_exempt": True},
]


def _scenario(customers, subscriptions, usage=()):
    return {
        "products": PRODUCTS,
        "prices": PRICES,
        "coupons": COUPONS,
        "rates": RATES,
        "seller_country": "IE",
        "customers": [c for c in CUSTOMERS if c["id"] in customers],
        "subscriptions": list(subscriptions),
        "usage": list(usage),
    }


ACME_SUB = {
    "id": "sub-acme",
    "customer": "acme",
    "anchor": "2025-01-31",
    "items": [
        {"id": "acme-pro", "price": "pro-usd"},
        {"id": "acme-seats", "price": "seats-usd", "quantity": 12},
        {"id": "acme-api", "price": "api-usd"},
    ],
    "changes": [{"item": "acme-seats", "effective": "2025-03-10", "quantity": 55}],
    "coupons": [{"coupon": "LAUNCH20", "period": 0}, {"coupon": "SORRY500", "period": 4}],
}

ACME_USAGE = [
    {"item": "acme-api", "quantity": 4000, "at": "2025-02-03T10:00:00", "key": "a-1"},
    {"item": "acme-api", "quantity": 3500, "at": "2025-02-10T09:30:00", "key": "a-2"},
    {"item": "acme-api", "quantity": 9000, "at": "2025-02-10T09:31:00", "key": "a-2"},
    {"item": "acme-api", "quantity": 2600, "at": "2025-02-27T23:59:00", "key": "a-3"},
    {"item": "acme-api", "quantity": 1200, "at": "2025-02-28T00:00:00", "key": "a-4"},
    {"item": "acme-api", "quantity": 52000, "at": "2025-03-15T08:00:00", "key": "a-5"},
    {"item": "acme-api", "quantity": 1000, "at": "2025-03-30T12:00:00", "key": "a-6"},
    {"item": "acme-api", "quantity": 800, "at": "2025-03-31T00:00:00", "key": "a-7"},
    {"item": "acme-api", "quantity": 9000, "at": "2025-04-12T16:20:00", "key": "a-8"},
    {"item": "acme-api", "quantity": 1000, "at": "2025-04-12T16:21:00", "key": "a-8"},
    {"item": "acme-api", "quantity": 120000, "at": "2025-05-30T00:00:00", "key": "a-9"},
]

NOVA_SUB = {
    "id": "sub-nova",
    "customer": "nova",
    "anchor": "2025-01-15",
    "items": [
        {"id": "nova-pro", "price": "pro-usd", "quantity": 4},
        {"id": "nova-support", "price": "support-usd"},
        {"id": "nova-storage", "price": "storage-usd"},
    ],
}

NOVA_USAGE = [
    {"item": "nova-storage", "quantity": 120, "at": "2025-01-20T10:00:00", "key": "s-1"},
    {"item": "nova-storage", "quantity": 340, "at": "2025-02-01T10:00:00", "key": "s-2"},
    {"item": "nova-storage", "quantity": 90, "at": "2025-02-14T23:00:00", "key": "s-3"},
    {"item": "nova-storage", "quantity": 1500, "at": "2025-02-15T00:00:00", "key": "s-4"},
    {"item": "nova-storage", "quantity": 600, "at": "2025-02-15T00:05:00", "key": "s-4"},
    {"item": "nova-storage", "quantity": 800, "at": "2025-03-01T00:00:00", "key": "s-5"},
    {"item": "nova-storage", "quantity": 1000, "at": "2025-03-20T00:00:00", "key": "s-6"},
    {"item": "nova-storage", "quantity": 100, "at": "2025-04-15T00:00:00", "key": "s-7"},
]


def _fresh():
    for name in [m for m in sys.modules if m == "ledgerline" or m.startswith("ledgerline.")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    return importlib.import_module("ledgerline")


def _mods():
    from ledgerline import aging, catalog, dates, formatting, loader, mrr, pricing, revenue, schedule

    return {
        "aging": aging,
        "catalog": catalog,
        "dates": dates,
        "formatting": formatting,
        "loader": loader,
        "mrr": mrr,
        "pricing": pricing,
        "revenue": revenue,
        "schedule": schedule,
    }


def _d(text):
    from datetime import date

    return date.fromisoformat(text)


def probe_tier_quotes():
    m = _mods()
    cat = m["catalog"].catalog_from_dict({"products": PRODUCTS, "prices": PRICES})
    parts = []
    for price_id, quantities in (("seats-usd", (10, 50, 51)), ("storage-usd", (100, 1000, 1001)), ("packs-usd", (0, 1000, 2001))):
        price = cat.price(price_id)
        cells = ",".join(f"{q}:{m['formatting'].format_plain(m['pricing'].price_amount(price, q), 'USD')}" for q in quantities)
        parts.append(f"{price_id}[{cells}]")
    return " ".join(parts)


def probe_api_usage():
    m = _mods()
    engine = m["loader"].load_scenario(_scenario(["acme"], [ACME_SUB], ACME_USAGE))
    engine.run(_d("2025-06-30"))
    out = []
    for inv in engine.invoices_for("acme"):
        for line in inv.lines_of("usage"):
            out.append(f"{inv.period_start}:{line.quantity}={m['formatting'].format_plain(line.amount, 'USD')}")
    return "; ".join(out)


def probe_acme_proration():
    m = _mods()
    engine = m["loader"].load_scenario(_scenario(["acme"], [ACME_SUB], ACME_USAGE))
    engine.run(_d("2025-05-31"))
    out = []
    for inv in engine.invoices_for("acme"):
        for line in inv.lines_of("proration"):
            out.append(m["formatting"].format_plain(line.amount, "USD"))
    return ",".join(out)


def probe_acme_totals():
    m = _mods()
    engine = m["loader"].load_scenario(_scenario(["acme"], [ACME_SUB], ACME_USAGE))
    engine.run(_d("2025-07-15"))
    return ",".join(m["formatting"].format_plain(inv.total, "USD") for inv in engine.invoices_for("acme"))


def probe_haus_inclusive():
    m = _mods()
    haus = {
        "id": "sub-haus",
        "customer": "haus",
        "anchor": "2025-02-01",
        "items": [{"id": "haus-biz", "price": "eu-biz-eur", "quantity": 3}],
        "coupons": [{"coupon": "LOYAL10", "period": 1}],
    }
    engine = m["loader"].load_scenario(_scenario(["haus"], [haus]))
    engine.run(_d("2025-04-01"))
    out = []
    for inv in engine.invoices_for("haus"):
        fp = m["formatting"].format_plain
        out.append(f"{fp(inv.total, 'EUR')}/{fp(inv.tax_total, 'EUR')}/{fp(inv.net_total, 'EUR')}")
    return " ".join(out)


def probe_nova_numbers():
    m = _mods()
    simple = dict(NOVA_SUB, items=[{"id": "nova-pro", "price": "pro-usd", "quantity": 4}])
    other = {
        "id": "sub-civic",
        "customer": "civic",
        "anchor": "2025-03-03",
        "items": [{"id": "civic-pro", "price": "pro-usd"}],
    }
    engine = m["loader"].load_scenario(_scenario(["nova", "civic"], [simple, other]))
    engine.run(_d("2026-02-20"))
    picked = [inv for inv in engine.invoices_for("nova") if inv.date >= _d("2025-10-01")]
    return " ".join(f"{inv.number}@{inv.due_date}" for inv in picked)


def probe_aging():
    m = _mods()
    simple = dict(NOVA_SUB, items=[{"id": "nova-pro", "price": "pro-usd", "quantity": 4}])
    engine = m["loader"].load_scenario(_scenario(["nova"], [simple]))
    engine.run(_d("2025-09-30"))
    engine.pay("nova", "300.00", _d("2025-03-02"))
    engine.pay("nova", "250.00", _d("2025-06-01"))
    engine.pay("nova", "180.00", _d("2025-08-20"))
    report = m["aging"].aging_report(engine.invoices, _d("2025-10-01"))
    return m["aging"].format_aging(report)


def probe_maple_quebec():
    m = _mods()
    maple = {
        "id": "sub-maple",
        "customer": "maple",
        "anchor": "2025-03-05",
        "trial_end": "2025-04-05",
        "items": [{"id": "maple-pro", "price": "pro-cad", "quantity": 3}],
        "coupons": [{"coupon": "WELCOME", "period": 0}],
    }
    engine = m["loader"].load_scenario(_scenario(["maple"], [maple]))
    engine.run(_d("2025-06-10"))
    fp = m["formatting"].format_plain
    return " ".join(f"{inv.number}:{fp(inv.total, 'CAD')}" for inv in engine.invoices_for("maple"))


def probe_revenue():
    m = _mods()
    lumen = {
        "id": "sub-lumen",
        "customer": "lumen",
        "anchor": "2025-01-15",
        "items": [{"id": "lumen-team", "price": "eu-team-eur", "quantity": 7}],
        "changes": [{"item": "lumen-team", "effective": "2025-03-01", "price": "eu-team-lite-eur", "quantity": 4}],
    }
    engine = m["loader"].load_scenario(_scenario(["lumen"], [lumen]))
    engine.run(_d("2025-04-30"))
    buckets = m["revenue"].recognize(engine.invoices, "EUR")
    fp = m["formatting"].format_plain
    return " ".join(f"{y}-{mo:02d}:{fp(amt, 'EUR')}" for (y, mo), amt in buckets.items())


def probe_mrr():
    m = _mods()
    subs = [
        dict(ACME_SUB, items=[{"id": "acme-pro", "price": "pro-usd"}, {"id": "acme-seats", "price": "seats-usd", "quantity": 50}],
             changes=[], coupons=[{"coupon": "SEATS15", "period": 0}]),
        {"id": "sub-civic", "customer": "civic", "anchor": "2025-01-01", "items": [{"id": "civic-ent", "price": "enterprise-usd"}]},
        {"id": "sub-sakura", "customer": "sakura", "anchor": "2025-02-20", "items": [{"id": "sakura-st", "price": "starter-jpy", "quantity": 3}]},
        {"id": "sub-maple", "customer": "maple", "anchor": "2025-03-05", "trial_end": "2025-04-05",
         "items": [{"id": "maple-pro", "price": "pro-cad", "quantity": 10}]},
    ]
    engine = m["loader"].load_scenario(_scenario(["acme", "civic", "sakura", "maple"], subs))
    as_of = _d("2025-04-10")
    total = m["mrr"].mrr_report(engine.subscriptions.values(), engine.catalog, engine.coupons, engine.rates, as_of)
    return m["formatting"].format_plain(total, "USD")


def probe_lumen_credit():
    m = _mods()
    lumen = {
        "id": "sub-lumen",
        "customer": "lumen",
        "anchor": "2025-01-17",
        "items": [{"id": "lumen-team", "price": "eu-team-eur", "quantity": 7}],
        "changes": [{"item": "lumen-team", "effective": "2025-02-04", "price": "eu-team-lite-eur", "quantity": 1}],
        "coupons": [{"coupon": "EUR40", "period": 2}],
    }
    engine = m["loader"].load_scenario(_scenario(["lumen"], [lumen]))
    engine.run(_d("2025-05-31"))
    fp = m["formatting"].format_plain
    out = [f"{fp(i.total, 'EUR')}|{fp(i.credit_applied, 'EUR')}|{fp(i.amount_due, 'EUR')}" for i in engine.invoices_for("lumen")]
    out.append(f"credit={fp(engine.credit_balance('lumen'), 'EUR')}")
    return " ".join(out)


PROBES = {
    "tier_quotes": probe_tier_quotes,
    "api_usage": probe_api_usage,
    "acme_proration": probe_acme_proration,
    "acme_totals": probe_acme_totals,
    "haus_inclusive": probe_haus_inclusive,
    "nova_numbers": probe_nova_numbers,
    "aging": probe_aging,
    "maple_quebec": probe_maple_quebec,
    "revenue": probe_revenue,
    "mrr": probe_mrr,
    "lumen_credit": probe_lumen_credit,
}


def run_probes():
    _fresh()
    results = {}
    for name, fn in PROBES.items():
        try:
            results[name] = fn()
        except Exception as exc:  # reported, not raised: one probe must not hide the others
            results[name] = f"ERROR: {type(exc).__name__}: {exc}"
    return results


if __name__ == "__main__":
    for key, value in run_probes().items():
        print(f"{key} = {value}")
