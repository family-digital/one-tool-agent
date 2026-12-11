"""Assemble the draft invoice of one billing period (SPEC.md section 9)."""

from decimal import Decimal

from .discounts import apply_discounts
from .invoice import Invoice, InvoiceLine
from .pricing import price_amount
from .proration import proration_lines
from .tax import apply_tax


class InvoiceBuilder:
    def __init__(self, catalog, coupons, tax_table, usage_log):
        self.catalog = catalog
        self.coupons = coupons
        self.tax_table = tax_table
        self.usage = usage_log

    def currency_of(self, sub):
        return self.catalog.price(sub.items[0].price_id).currency

    def recurring_lines(self, sub, period):
        trial = sub.in_trial(period)
        lines = []
        for item in sub.items_at(period.start):
            price = self.catalog.price(item.price_id)
            if price.metered:
                continue
            product = self.catalog.product(price.product_id)
            amount = Decimal(0) if trial else price_amount(price, item.quantity)
            description = f"{product.name} × {item.quantity}"
            if trial:
                description += " (trial)"
            lines.append(
                InvoiceLine(
                    kind="recurring",
                    description=description,
                    product_id=product.id,
                    item_id=item.id,
                    price_id=price.id,
                    quantity=Decimal(item.quantity),
                    amount=amount,
                    period_start=period.start,
                    period_end=period.end,
                    tax_behavior=price.tax_behavior,
                )
            )
        return lines

    def usage_lines(self, sub, period, schedule):
        if period.index == 0:
            return []
        previous = schedule.period(period.index - 1)
        lines = []
        for item in sub.items_at(previous.start):
            price = self.catalog.price(item.price_id)
            if not price.metered:
                continue
            product = self.catalog.product(price.product_id)
            quantity = self.usage.aggregate(item.id, previous.start, previous.end, price.aggregate)
            lines.append(
                InvoiceLine(
                    kind="usage",
                    description=f"Usage: {product.name} ({quantity})",
                    product_id=product.id,
                    item_id=item.id,
                    price_id=price.id,
                    quantity=quantity,
                    amount=price_amount(price, quantity),
                    period_start=previous.start,
                    period_end=previous.end,
                    tax_behavior=price.tax_behavior,
                )
            )
        return lines

    def prorations(self, sub, period, schedule):
        if period.index == 0:
            return []
        previous = schedule.period(period.index - 1)
        return proration_lines(sub, previous, self.catalog)

    def build(self, sub, customer, period, schedule):
        currency = self.currency_of(sub)
        lines = self.recurring_lines(sub, period)
        lines += self.usage_lines(sub, period, schedule)
        lines += self.prorations(sub, period, schedule)
        coupons = self.coupons.active(sub, period.index)
        discounts = apply_discounts(lines, coupons, currency)
        note = apply_tax(lines, customer, self.tax_table, self.catalog, currency)
        invoice = Invoice(
            customer_id=customer.id,
            subscription_id=sub.id,
            currency=currency,
            period_index=period.index,
            period_start=period.start,
            period_end=period.end,
            lines=lines,
            discounts=discounts,
        )
        if note:
            invoice.notes.append(note)
        return invoice
