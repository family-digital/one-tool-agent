"""Plain-text invoices."""

from .formatting import format_amount, format_percent


def render_invoice(inv, customer):
    cur = inv.currency
    out = [
        f"INVOICE {inv.number or '(draft)'}",
        f"Customer: {customer.name} ({customer.id})",
        f"Date: {inv.date}  Due: {inv.due_date}",
        f"Period: {inv.period_start} to {inv.period_end}",
    ]
    for line in inv.lines:
        out.append(f"  {line.description:<48} {format_amount(line.amount, cur):>14}")
        if line.discount:
            out.append(f"    discount{'':<40} {format_amount(-line.discount, cur):>14}")
    out.append(f"Subtotal {format_amount(inv.subtotal, cur):>14}")
    for d in inv.discounts:
        out.append(f"Discount ({d.coupon_id}) {format_amount(-d.amount, cur):>14}")
    for name, amount in inv.tax_summary():
        out.append(f"{name} {format_amount(amount, cur):>14}")
    out.append(f"Total {format_amount(inv.total, cur):>14}")
    if inv.credit_applied:
        out.append(f"Credit applied {format_amount(-inv.credit_applied, cur):>14}")
    out.append(f"Amount due {format_amount(inv.amount_due, cur):>14}")
    out.extend(inv.notes)
    return "\n".join(out)


def describe_rate(component):
    return f"{component.name} {format_percent(component.rate)}"
