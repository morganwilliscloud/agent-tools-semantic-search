"""
Side-by-side comparison: Bad vs Good tool design.
Runs both approaches and shows the metrics difference.

This does NOT call the LLM - it directly invokes tools to show
the data/token efficiency. Use the full agent demos for the live LLM demo.

Run: uv run python -m demos.comparison
"""

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich import box
import json
import time

from demos.db import (
    list_all_customers,
    get_customer_by_email,
    list_invoices,
    list_payments,
    get_latest_invoice_for_customer,
    get_payment_for_invoice,
)

console = Console()

# Mirrors the accounting_api.py opaque ID generation
import hashlib
def _customer_id(email: str) -> str:
    return "CUST-" + hashlib.md5(email.encode()).hexdigest()[:8]


def simulate_bad_approach():
    """Simulate what an agent does with the traditional REST API.

    Models the realistic path with opaque customer IDs and no filters:
    the agent must list all customers (no emails shown), guess or scan
    for alice, list ALL invoices (no customer filter), list ALL payments.
    """
    steps = []

    # Step 1: Agent loads all 12 tool descriptions
    tool_descriptions = """
    list_customers(skip: int = 0, limit: int = 100) -> str
      List all customers with pagination.
      Returns JSON array of objects with customer_id, name, company.
      Note: email is not included - use get_customer_contacts for that.

    get_customer(customer_id: str) -> str
      Get a customer by their customer_id (e.g. CUST-a1b2c3d4).
      Returns customer_id, name, company.

    get_customer_contacts(customer_id: str) -> str
      Get contact details for a customer.
      Returns customer_id, email, phone.

    list_invoices(skip: int = 0, limit: int = 100) -> str
      List all invoices across all customers with pagination.
      Returns JSON array of invoice objects with invoice_id, customer_id,
      amount, currency, status, description, created_at, due_at.
      No filtering by customer is available.

    get_invoice(invoice_id: str) -> str
      Get a specific invoice by invoice_id.
      Returns invoice_id, customer_id, amount, currency, status, dates.

    get_invoice_status(invoice_id: str) -> str
      Get just the status of an invoice by invoice_id.

    get_invoice_amount(invoice_id: str) -> str
      Get just the amount and currency of an invoice.

    get_invoice_dates(invoice_id: str) -> str
      Get the created and due dates for an invoice.

    list_payments(skip: int = 0, limit: int = 100) -> str
      List all payments with pagination.
      No filtering by invoice is available.
      Returns JSON array of payment objects.

    get_payment(payment_id: str) -> str
      Get a specific payment by payment_id.

    get_outstanding_report() -> str
      Get outstanding invoices summary across all customers.

    get_overdue_report() -> str
      Get overdue invoices summary across all customers.
    """
    steps.append(("Load 12 tool descriptions", len(tool_descriptions)))

    # Step 2: List all customers - gets IDs, names, companies but NO emails
    customers = list_all_customers(limit=100)
    # API returns customer_id, name, company (no email)
    api_customers = [
        {"customer_id": _customer_id(c["email"]), "name": c["name"], "company": c["company"]}
        for c in customers
    ]
    customers_json = json.dumps(api_customers)
    steps.append((f"GET /customers → {len(api_customers)} customers (no emails!)", len(customers_json)))

    # Step 3: Agent spots "Alice Johansen" / "Acme Corp", gets her contacts
    alice_id = _customer_id("alice@example.com")
    contacts_json = json.dumps({"customer_id": alice_id, "email": "alice@example.com", "phone": None})
    steps.append((f"GET /customers/{alice_id}/contacts → confirms email", len(contacts_json)))

    # Step 4: List ALL invoices (no customer filter!) - this is the big hit
    all_invoices = list_invoices(limit=500)
    # API enriches with customer_id instead of customer_email
    api_invoices = []
    for inv in all_invoices:
        enriched = {**inv}
        email = enriched.pop("customer_email", None)
        if email:
            enriched["customer_id"] = _customer_id(email)
        api_invoices.append(enriched)
    invoices_json = json.dumps(api_invoices)
    steps.append((f"GET /invoices → ALL {len(api_invoices)} invoices returned", len(invoices_json)))

    # Step 5: Agent filters for alice's customer_id, finds latest, gets details
    alice_invoices = [i for i in api_invoices if i.get("customer_id") == alice_id]
    if alice_invoices:
        latest = max(alice_invoices, key=lambda x: x.get("created_at", ""))
        inv_json = json.dumps(latest)
        steps.append((f"GET /invoices/{latest['invoice_id']} → verify details", len(inv_json)))

    # Step 6: List ALL payments (no filter!) - another big scan
    all_payments = list_payments(limit=500)
    payments_json = json.dumps(all_payments)
    steps.append((f"GET /payments → ALL {len(all_payments)} payments returned", len(payments_json)))

    return steps


def simulate_good_approach():
    """Simulate what an agent does with outcome-oriented tools."""
    steps = []

    # Step 1: Agent loads 5 tool descriptions (much shorter)
    tool_descriptions = """
    get_latest_invoice_status(email: str) -> str
      Get the status of a customer's most recent invoice.

    find_overdue_invoices(email: str, limit: int = 10) -> str
      Find all overdue invoices for a customer.

    generate_invoice_report(email: str, status: Literal["all","draft","sent","paid","overdue"] = "all") -> str
      Generate a summary report of invoices for a customer.

    track_payment(invoice_id: str) -> str
      Track payment status for a specific invoice.

    search_invoices_by_amount(email: str, min_amount: float = 0, max_amount: float = 999999999, status: ...) -> str
      Search invoices by amount range for a customer.
    """
    steps.append(("Load 5 tool descriptions", len(tool_descriptions)))

    # Step 2: ONE tool call does everything
    customer = get_customer_by_email("alice@example.com")
    invoice = get_latest_invoice_for_customer("alice@example.com")
    payment = get_payment_for_invoice(invoice["invoice_id"])

    status_detail = {
        "draft": "DRAFT (not yet sent)",
        "sent": "SENT (awaiting payment)",
        "paid": f"PAID on {payment['paid_at'][:10]}" if payment else "PAID",
        "overdue": f"OVERDUE (was due {invoice['due_at'][:10]})",
    }

    result = (
        f"Customer: {customer['name']} ({customer['company']})\n"
        f"Invoice: {invoice['invoice_id']}\n"
        f"Description: {invoice.get('description', 'N/A')}\n"
        f"Amount: {float(invoice['amount']):,.2f} {invoice.get('currency', 'NOK')}\n"
        f"Created: {invoice['created_at'][:10]}\n"
        f"Due: {invoice['due_at'][:10]}\n"
        f"Status: {status_detail.get(invoice['status'], invoice['status'])}"
    )
    steps.append(("get_latest_invoice_status('alice@example.com')", len(result)))

    return steps, result


def main():
    console.print()
    console.print(Panel(
        "[bold]SIDE-BY-SIDE COMPARISON[/bold]\n\n"
        "Task: 'What's the status of the latest invoice for alice@example.com?'\n"
        "Same data. Same question. Different tool design.",
        title="Bad vs Good Tool Design",
        border_style="blue",
    ))

    # Run bad approach
    console.print("\n[bold red]--- BAD: Traditional REST API Tools ---[/bold red]\n")
    start = time.time()
    bad_steps = simulate_bad_approach()
    bad_time = time.time() - start

    bad_table = Table(title="Traditional API: Steps Required", box=box.SIMPLE)
    bad_table.add_column("#", style="dim", width=3)
    bad_table.add_column("Step", style="red")
    bad_table.add_column("Data Size", justify="right")

    bad_total = 0
    for i, (desc, size) in enumerate(bad_steps):
        bad_table.add_row(str(i + 1), desc, f"{size:,} chars")
        bad_total += size
    bad_table.add_section()
    bad_table.add_row("", "[bold]TOTAL[/bold]", f"[bold red]{bad_total:,} chars[/bold red]")
    console.print(bad_table)
    console.print(f"\n  [red]API round-trips: {len(bad_steps) - 1}[/red]")
    console.print(f"  [red]Time for DB calls: {bad_time:.2f}s[/red]")

    # Run good approach
    console.print("\n[bold green]--- GOOD: Outcome-Oriented Tools ---[/bold green]\n")
    start = time.time()
    good_steps, result = simulate_good_approach()
    good_time = time.time() - start

    good_table = Table(title="Outcome-Oriented: Steps Required", box=box.SIMPLE)
    good_table.add_column("#", style="dim", width=3)
    good_table.add_column("Step", style="green")
    good_table.add_column("Data Size", justify="right")

    good_total = 0
    for i, (desc, size) in enumerate(good_steps):
        good_table.add_row(str(i + 1), desc, f"{size:,} chars")
        good_total += size
    good_table.add_section()
    good_table.add_row("", "[bold]TOTAL[/bold]", f"[bold green]{good_total:,} chars[/bold green]")
    console.print(good_table)

    console.print(Panel(f"[green]{result}[/green]", title="Result (Good Approach)"))

    # Token budget visualization
    # Token estimation: JSON data averages ~3.0 chars/token, prose ~3.5 chars/token.
    # Tool descriptions are a mix, ~3.2 chars/token.
    console.print()
    budget = 200_000

    # Separate tool description chars from response data chars
    bad_tool_desc_chars = bad_steps[0][1] if bad_steps else 0
    bad_response_chars = sum(s[1] for s in bad_steps[1:])
    bad_tool_tokens = round(bad_tool_desc_chars / 3.2)
    bad_data_tokens = round(bad_response_chars / 3.0)

    good_tool_desc_chars = good_steps[0][1] if good_steps else 0
    good_response_chars = sum(s[1] for s in good_steps[1:])
    good_tool_tokens = round(good_tool_desc_chars / 3.2)
    good_data_tokens = round(good_response_chars / 3.0)

    # Reasoning overhead: ~60 tokens per tool call (bad), ~100 tokens for single call (good)
    bad_reasoning = (len(bad_steps) - 1) * 60
    good_reasoning = 100

    bad_total_tokens = bad_tool_tokens + bad_data_tokens + bad_reasoning
    good_total_tokens = good_tool_tokens + good_data_tokens + good_reasoning

    bad_pct = bad_total_tokens / budget * 100
    good_pct = good_total_tokens / budget * 100

    console.print(Panel(
        f"Context Budget: {budget:,} tokens\n\n"
        f"[bold]Token estimation[/bold] (JSON ~3.0 chars/token, schemas ~3.2 chars/token):\n\n"
        f"Bad approach:\n"
        f"  Tool definitions: [red]~{bad_tool_tokens:,} tokens[/red]\n"
        f"  Response data:    [red]~{bad_data_tokens:,} tokens[/red]\n"
        f"  Agent reasoning:  [red]~{bad_reasoning:,} tokens[/red] ({len(bad_steps) - 1} calls x ~60 tokens)\n"
        f"  Total context:    [bold red]~{bad_total_tokens:,} tokens ({bad_pct:.1f}% of budget)[/bold red]\n\n"
        f"Good approach:\n"
        f"  Tool definitions: [green]~{good_tool_tokens:,} tokens[/green]\n"
        f"  Response data:    [green]~{good_data_tokens:,} tokens[/green]\n"
        f"  Agent reasoning:  [green]~{good_reasoning:,} tokens[/green] (1 call)\n"
        f"  Total context:    [bold green]~{good_total_tokens:,} tokens ({good_pct:.1f}% of budget)[/bold green]",
        title="Token Budget Impact",
        border_style="yellow",
    ))

    # Final comparison
    console.print()
    data_ratio = bad_response_chars / good_response_chars if good_response_chars > 0 else 0
    token_ratio = bad_data_tokens / good_data_tokens if good_data_tokens > 0 else 0
    total_ratio = bad_total_tokens / good_total_tokens if good_total_tokens > 0 else 0

    comp = Table(title="FINAL COMPARISON", box=box.DOUBLE_EDGE)
    comp.add_column("Metric", style="bold")
    comp.add_column("Granular Design", style="red", justify="right")
    comp.add_column("Workflow Design", style="green", justify="right")
    comp.add_column("Improvement", style="cyan", justify="right")

    comp.add_row("Tool calls", str(len(bad_steps) - 1), str(len(good_steps) - 1),
                 f"{len(bad_steps) - 1 - (len(good_steps) - 1)} fewer calls")
    comp.add_row("Data transferred", f"{bad_response_chars:,} chars", f"{good_response_chars:,} chars",
                 f"{data_ratio:.0f}x less data")
    comp.add_row("Data tokens", f"~{bad_data_tokens:,}", f"~{good_data_tokens:,}",
                 f"{token_ratio:.0f}x fewer")
    comp.add_row("Total context consumed", f"~{bad_total_tokens:,}", f"~{good_total_tokens:,}",
                 f"{total_ratio:.0f}x less")
    comp.add_row("API round-trips", str(len(bad_steps) - 1), "1", "Single call")
    comp.add_row("Correct first try", "Maybe", "Always", "Reliable")

    console.print(comp)
    console.print()


if __name__ == "__main__":
    main()
