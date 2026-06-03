"""
Demo 3: MCP Server with outcome-oriented tools.
Same tools as Demo 2, but exposed as an MCP server that any client can use.

Run: uv run mcp run demos/demo_3_mcp/server.py
Test with: uv run mcp dev demos/demo_3_mcp/server.py
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from typing import Literal
from mcp.server.fastmcp import FastMCP
from demos.db import (
    get_customer_by_email,
    get_latest_invoice_for_customer,
    get_overdue_invoices_for_customer,
    get_payment_for_invoice,
    list_invoices,
)

mcp = FastMCP(
    "Accounting",
    instructions=(
        "This server provides accounting tools for invoice and payment management. "
        "Each tool completes a full workflow - pick the right tool and let it do the work. "
        "All emails should be lowercase. Tools return human-readable summaries."
    ),
)


@mcp.tool()
def get_latest_invoice_status(email: str) -> str:
    """Get the status of a customer's most recent invoice.

    Handles the full workflow: find customer, get latest invoice,
    check payment status, and return a formatted summary.

    Args:
        email: Customer email address (lowercase)

    Returns:
        Human-readable invoice status with amount, dates, and payment info.
    """
    email = email.lower().strip()
    customer = get_customer_by_email(email)
    if not customer:
        return f"No customer found with email '{email}'. Check the email and try again."

    invoice = get_latest_invoice_for_customer(email)
    if not invoice:
        return f"No invoices found for {customer['name']} ({email})."

    payment = get_payment_for_invoice(invoice["invoice_id"])

    status_detail = {
        "draft": "DRAFT (not yet sent to customer)",
        "sent": "SENT (awaiting payment)",
        "paid": f"PAID on {payment['paid_at'][:10]} via {payment.get('method', 'unknown')}" if payment else "PAID",
        "overdue": f"OVERDUE (was due {invoice['due_at'][:10]})",
    }

    return (
        f"Customer: {customer['name']} ({customer['company']})\n"
        f"Invoice: {invoice['invoice_id']}\n"
        f"Description: {invoice.get('description', 'N/A')}\n"
        f"Amount: {float(invoice['amount']):,.2f} {invoice.get('currency', 'NOK')}\n"
        f"Created: {invoice['created_at'][:10]}\n"
        f"Due: {invoice['due_at'][:10]}\n"
        f"Status: {status_detail.get(invoice['status'], invoice['status'].upper())}"
    )


@mcp.tool()
def find_overdue_invoices(email: str, limit: int = 10) -> str:
    """Find all overdue invoices for a customer.

    Args:
        email: Customer email address
        limit: Maximum invoices to return (default 10)

    Returns:
        Summary of overdue invoices with count and total amount.
    """
    email = email.lower().strip()
    customer = get_customer_by_email(email)
    if not customer:
        return f"No customer found with email '{email}'."

    overdue = get_overdue_invoices_for_customer(email, limit)
    if not overdue:
        return f"No overdue invoices for {customer['name']}."

    total = sum(float(i["amount"]) for i in overdue)
    lines = [f"{len(overdue)} overdue invoice(s) for {customer['name']} totaling {total:,.2f} NOK:\n"]
    for inv in overdue:
        lines.append(
            f"  - {inv['invoice_id']}: {float(inv['amount']):,.2f} NOK, "
            f"due {inv['due_at'][:10]} ({inv.get('description', '')})"
        )
    return "\n".join(lines)


@mcp.tool()
def generate_invoice_report(
    email: str,
    status: Literal["all", "draft", "sent", "paid", "overdue"] = "all",
) -> str:
    """Generate a summary report of invoices for a customer.

    Args:
        email: Customer email address
        status: Filter by invoice status (default "all")

    Returns:
        Report with invoice count and total amount.
    """
    email = email.lower().strip()
    customer = get_customer_by_email(email)
    if not customer:
        return f"No customer found with email '{email}'."

    invoices = list_invoices(customer_email=email, limit=100)
    if status != "all":
        invoices = [i for i in invoices if i["status"] == status]

    if not invoices:
        return f"No {status} invoices found for {customer['name']}."

    total = sum(float(i["amount"]) for i in invoices)
    label = f" ({status})" if status != "all" else ""
    return f"Invoice report for {customer['name']}{label}: {len(invoices)} invoice(s) totaling {total:,.2f} NOK"


@mcp.tool()
def track_payment(invoice_id: str) -> str:
    """Track payment status for a specific invoice.

    Args:
        invoice_id: The invoice ID (e.g., "INV-ALICE-0001")

    Returns:
        Payment details if paid, or status message if unpaid.
    """
    payment = get_payment_for_invoice(invoice_id)
    if payment:
        return (
            f"Payment for {invoice_id}: {float(payment['amount']):,.2f} {payment.get('currency', 'NOK')} "
            f"received on {payment['paid_at'][:10]} via {payment.get('method', 'unknown')}."
        )
    return f"No payment found for invoice {invoice_id}. Use get_latest_invoice_status(email) to check the invoice status."


@mcp.tool()
def search_invoices_by_amount(
    email: str,
    min_amount: float = 0,
    max_amount: float = 999999999,
    status: Literal["all", "draft", "sent", "paid", "overdue"] = "all",
) -> str:
    """Search invoices by amount range for a customer.

    Args:
        email: Customer email address
        min_amount: Minimum invoice amount
        max_amount: Maximum invoice amount
        status: Filter by status (default "all")

    Returns:
        List of matching invoices with amounts and statuses.
    """
    email = email.lower().strip()
    customer = get_customer_by_email(email)
    if not customer:
        return f"No customer found with email '{email}'."

    invoices = list_invoices(customer_email=email, limit=100)
    filtered = [
        i for i in invoices
        if min_amount <= float(i["amount"]) <= max_amount
        and (status == "all" or i["status"] == status)
    ]

    if not filtered:
        return f"No invoices matching criteria for {customer['name']}."

    lines = [f"Found {len(filtered)} invoice(s) for {customer['name']}:\n"]
    for inv in filtered[:20]:
        lines.append(f"  - {inv['invoice_id']}: {float(inv['amount']):,.2f} NOK, status: {inv['status']}")
    if len(filtered) > 20:
        lines.append(f"  ... and {len(filtered) - 20} more")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
