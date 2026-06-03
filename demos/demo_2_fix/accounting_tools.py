"""
Run: uv run python -m demos.demo_2_fix.accounting_tools
"""

import time
from typing import Literal
from strands import Agent, tool
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from demos.db import (
    get_customer_by_email,
    get_latest_invoice_for_customer,
    get_overdue_invoices_for_customer,
    get_payment_for_invoice,
    list_invoices,
)

console = Console()
call_log: list[dict] = []


def log_call(name: str, chars: int):
    call_log.append({"tool": name, "response_chars": chars, "est_tokens": chars // 4, "timestamp": time.time()})


# --- Outcome-oriented tools ---

@tool
def get_latest_invoice_status(email: str) -> str:
    """Get the status of a customer's most recent invoice.

    Handles the complete workflow: find customer, get latest invoice,
    check payment, and return a human-readable summary.

    Args:
        email: Customer email address (must be lowercase)

    Returns:
        Human-readable status like:
        "Invoice INV-ALICE-9999 for 18,750.00 NOK created 2026-03-20, due 2026-03-31. Status: OVERDUE."

    Example:
        get_latest_invoice_status("alice@example.com")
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

    result = (
        f"Customer: {customer['name']} ({customer['company']})\n"
        f"Invoice: {invoice['invoice_id']}\n"
        f"Description: {invoice.get('description', 'N/A')}\n"
        f"Amount: {float(invoice['amount']):,.2f} {invoice.get('currency', 'NOK')}\n"
        f"Created: {invoice['created_at'][:10]}\n"
        f"Due: {invoice['due_at'][:10]}\n"
        f"Status: {status_detail.get(invoice['status'], invoice['status'].upper())}"
    )
    log_call("get_latest_invoice_status", len(result))
    return result


@tool
def find_overdue_invoices(email: str, limit: int = 10) -> str:
    """Find all overdue invoices for a customer.

    Args:
        email: Customer email address
        limit: Maximum invoices to return (default 10)

    Returns:
        Summary with count, total amount, and list of overdue invoices.

    Example:
        find_overdue_invoices("alice@example.com")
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
        lines.append(f"  - {inv['invoice_id']}: {float(inv['amount']):,.2f} NOK, due {inv['due_at'][:10]} ({inv.get('description', '')})")

    result = "\n".join(lines)
    log_call("find_overdue_invoices", len(result))
    return result


@tool
def generate_invoice_report(
    email: str,
    status: Literal["all", "draft", "sent", "paid", "overdue"] = "all",
) -> str:
    """Generate a summary report of invoices for a customer.

    Args:
        email: Customer email address
        status: Filter by status (default "all")

    Returns:
        Summary with counts and totals per status.

    Example:
        generate_invoice_report("alice@example.com", "paid")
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
    status_label = f" ({status})" if status != "all" else ""

    result = f"Invoice report for {customer['name']}{status_label}: {len(invoices)} invoice(s) totaling {total:,.2f} NOK"
    log_call("generate_invoice_report", len(result))
    return result


@tool
def track_payment(invoice_id: str) -> str:
    """Track payment status for a specific invoice.

    Args:
        invoice_id: The invoice ID (e.g., "INV-ALICE-0001")

    Returns:
        Payment details or status if unpaid.

    Example:
        track_payment("INV-BOB-9999")
    """
    payment = get_payment_for_invoice(invoice_id)
    if payment:
        result = (
            f"Payment for {invoice_id}: {float(payment['amount']):,.2f} {payment.get('currency', 'NOK')} "
            f"received on {payment['paid_at'][:10]} via {payment.get('method', 'unknown')}."
        )
    else:
        result = f"No payment found for invoice {invoice_id}. Use get_latest_invoice_status(email) to check the invoice status."

    log_call("track_payment", len(result))
    return result


@tool
def search_invoices_by_amount(
    email: str,
    min_amount: float = 0,
    max_amount: float = 999999999,
    status: Literal["all", "draft", "sent", "paid", "overdue"] = "all",
) -> str:
    """Search invoices by amount range for a customer.

    Args:
        email: Customer email address
        min_amount: Minimum amount filter
        max_amount: Maximum amount filter
        status: Filter by status (default "all")

    Returns:
        List of matching invoices.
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

    result = "\n".join(lines)
    log_call("search_invoices_by_amount", len(result))
    return result


def show_results():
    console.print()
    table = Table(title="Tool Calls Made")
    table.add_column("#", style="dim")
    table.add_column("Tool", style="cyan")
    table.add_column("Response Size", justify="right", style="green")
    table.add_column("Est. Tokens", justify="right", style="green")

    total_chars = 0
    total_tokens = 0
    for i, call in enumerate(call_log):
        table.add_row(str(i + 1), call["tool"], f"{call['response_chars']:,} chars", f"{call['est_tokens']:,}")
        total_chars += call["response_chars"]
        total_tokens += call["est_tokens"]

    table.add_section()
    table.add_row("", "[bold]TOTAL[/bold]", f"[bold]{total_chars:,} chars[/bold]", f"[bold]{total_tokens:,} tokens[/bold]")
    console.print(table)

    console.print(f"\n  Tool calls: [green]{len(call_log)}[/green]")
    console.print(f"  Total response data: [green]{total_chars:,}[/green] characters")
    console.print(f"  Estimated tokens consumed: [green]{total_tokens:,}[/green]")


def main():
    console.print(Panel(
        "[bold]DEMO 2: Agent with Outcome-Oriented Tools[/bold]\n\n"
        "Same task: 'What is the status of the latest invoice for alice@example.com?'\n\n"
        "The agent has 5 tools (outcome-oriented).\n"
        "Watch: ONE call does it all.",
        title="The Fix",
        border_style="green",
    ))

    agent = Agent(
        model="us.anthropic.claude-sonnet-4-20250514-v1:0",
        tools=[
            get_latest_invoice_status,
            find_overdue_invoices,
            generate_invoice_report,
            track_payment,
            search_invoices_by_amount,
        ],
        system_prompt=(
            "You are an accounting assistant. You have 5 powerful tools that each complete "
            "a full workflow. Pick the right tool and let it do the work. "
            "Return the tool's response directly - don't try to orchestrate multiple calls "
            "unless the user explicitly asks for multiple things."
        ),
    )

    start = time.time()
    result = agent("What is the status of the latest invoice for alice@example.com? "
                    "Give me the full details including amount, dates, and payment status.")
    elapsed = time.time() - start

    console.print(Panel(f"[green]{result.message['content'][0]['text']}[/green]", title="Agent Response"))
    console.print(f"\n  Total wall time: [green]{elapsed:.2f}s[/green]")

    show_results()

    # Token usage from the model
    usage = result.metrics.accumulated_usage
    console.print(Panel("[bold green]MODEL TOKEN USAGE[/bold green]", expand=False))
    console.print(f"  Input tokens:  [green]{usage.get('inputTokens', 0):,}[/green]")
    console.print(f"  Output tokens: [green]{usage.get('outputTokens', 0):,}[/green]")
    console.print(f"  Total tokens:  [green]{usage.get('totalTokens', 0):,}[/green]")
    if usage.get("cacheReadInputTokens"):
        console.print(f"  Cache read:    [yellow]{usage['cacheReadInputTokens']:,}[/yellow]")
    if usage.get("cacheWriteInputTokens"):
        console.print(f"  Cache write:   [yellow]{usage['cacheWriteInputTokens']:,}[/yellow]")
    console.print()


if __name__ == "__main__":
    main()
