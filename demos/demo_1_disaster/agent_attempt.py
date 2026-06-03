"""
Demo 1b: An agent tries to use the traditional REST API.
Shows how an agent struggles with many granular endpoints.

Prerequisites: Start the bad API first:
  uv run uvicorn demos.demo_1_disaster.accounting_api:app --port 8001

Run: uv run python -m demos.demo_1_disaster.agent_attempt
"""

import json
import time
import httpx
from strands import Agent, tool
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()
API_BASE = "http://localhost:8001"

# Track token usage and API calls
call_log: list[dict] = []


def log_call(endpoint: str, response_size: int):
    call_log.append({
        "endpoint": endpoint,
        "response_chars": response_size,
        "est_tokens": response_size // 3,  # JSON averages ~3 chars/token
        "timestamp": time.time(),
    })


# --- Tools that mirror the REST API (the anti-pattern) ---
# 12 tools mirroring a typical enterprise REST API with opaque IDs

@tool
def list_customers(skip: int = 0, limit: int = 100) -> str:
    """List all customers with pagination.
    Returns JSON array of objects with customer_id, name, company.
    Note: email is not included — use get_customer_contacts for that."""
    resp = httpx.get(f"{API_BASE}/api/v1/customers", params={"skip": skip, "limit": limit})
    text = resp.text
    log_call("GET /customers", len(text))
    return text


@tool
def get_customer(customer_id: str) -> str:
    """Get a customer by their customer_id (e.g. CUST-a1b2c3d4).
    Returns customer_id, name, company."""
    resp = httpx.get(f"{API_BASE}/api/v1/customers/{customer_id}")
    text = resp.text
    log_call(f"GET /customers/{customer_id}", len(text))
    return text


@tool
def get_customer_contacts(customer_id: str) -> str:
    """Get contact details for a customer.
    Returns customer_id, email, phone."""
    resp = httpx.get(f"{API_BASE}/api/v1/customers/{customer_id}/contacts")
    text = resp.text
    log_call(f"GET /customers/{customer_id}/contacts", len(text))
    return text


@tool
def list_invoices(skip: int = 0, limit: int = 100) -> str:
    """List all invoices across all customers with pagination.
    Returns JSON array of invoice objects with invoice_id, customer_id,
    amount, currency, status, description, created_at, due_at.
    No filtering by customer is available."""
    resp = httpx.get(f"{API_BASE}/api/v1/invoices", params={"skip": skip, "limit": limit})
    text = resp.text
    log_call("GET /invoices", len(text))
    return text


@tool
def get_invoice(invoice_id: str) -> str:
    """Get a specific invoice by invoice_id.
    Returns invoice_id, customer_id, amount, currency, status, dates."""
    resp = httpx.get(f"{API_BASE}/api/v1/invoices/{invoice_id}")
    text = resp.text
    log_call(f"GET /invoices/{invoice_id}", len(text))
    return text


@tool
def get_invoice_status(invoice_id: str) -> str:
    """Get just the status of an invoice by invoice_id."""
    resp = httpx.get(f"{API_BASE}/api/v1/invoices/{invoice_id}/status")
    text = resp.text
    log_call(f"GET /invoices/{invoice_id}/status", len(text))
    return text


@tool
def get_invoice_amount(invoice_id: str) -> str:
    """Get just the amount and currency of an invoice."""
    resp = httpx.get(f"{API_BASE}/api/v1/invoices/{invoice_id}/amount")
    text = resp.text
    log_call(f"GET /invoices/{invoice_id}/amount", len(text))
    return text


@tool
def get_invoice_dates(invoice_id: str) -> str:
    """Get the created and due dates for an invoice."""
    resp = httpx.get(f"{API_BASE}/api/v1/invoices/{invoice_id}/dates")
    text = resp.text
    log_call(f"GET /invoices/{invoice_id}/dates", len(text))
    return text


@tool
def list_payments(skip: int = 0, limit: int = 100) -> str:
    """List all payments with pagination.
    No filtering by invoice is available.
    Returns JSON array of payment objects."""
    resp = httpx.get(f"{API_BASE}/api/v1/payments", params={"skip": skip, "limit": limit})
    text = resp.text
    log_call("GET /payments", len(text))
    return text


@tool
def get_payment(payment_id: str) -> str:
    """Get a specific payment by payment_id."""
    resp = httpx.get(f"{API_BASE}/api/v1/payments/{payment_id}")
    text = resp.text
    log_call(f"GET /payments/{payment_id}", len(text))
    return text


@tool
def get_outstanding_report() -> str:
    """Get outstanding invoices summary across all customers."""
    resp = httpx.get(f"{API_BASE}/api/v1/reports/outstanding")
    text = resp.text
    log_call("GET /reports/outstanding", len(text))
    return text


@tool
def get_overdue_report() -> str:
    """Get overdue invoices summary across all customers."""
    resp = httpx.get(f"{API_BASE}/api/v1/reports/overdue")
    text = resp.text
    log_call("GET /reports/overdue", len(text))
    return text


def show_results():
    console.print()
    console.print(Panel("[bold red]API CALL LOG - THE DAMAGE[/bold red]", expand=False))

    table = Table(title="API Calls Made")
    table.add_column("#", style="dim")
    table.add_column("Endpoint", style="cyan")
    table.add_column("Response Size", justify="right", style="yellow")
    table.add_column("Est. Tokens", justify="right", style="red")

    total_chars = 0
    total_tokens = 0
    for i, call in enumerate(call_log):
        table.add_row(
            str(i + 1),
            call["endpoint"],
            f"{call['response_chars']:,} chars",
            f"{call['est_tokens']:,}",
        )
        total_chars += call["response_chars"]
        total_tokens += call["est_tokens"]

    table.add_section()
    table.add_row("", "[bold]TOTAL[/bold]", f"[bold]{total_chars:,} chars[/bold]", f"[bold]{total_tokens:,} tokens[/bold]")
    console.print(table)

    elapsed = call_log[-1]["timestamp"] - call_log[0]["timestamp"] if len(call_log) > 1 else 0
    console.print(f"\n  API calls: [red]{len(call_log)}[/red]")
    console.print(f"  Total response data: [red]{total_chars:,}[/red] characters")
    console.print(f"  Estimated tokens consumed: [red]{total_tokens:,}[/red]")
    console.print(f"  Time for API calls: [red]{elapsed:.2f}s[/red]")
    console.print()


def main():
    console.print(Panel(
        "[bold]DEMO 1: Agent vs Traditional REST API[/bold]\n\n"
        "Task: 'What is the status of the latest invoice for alice@example.com?'\n\n"
        "The agent has 12 tools (mirroring REST endpoints).\n"
        "Watch how many calls it takes...",
        title="The Disaster",
        border_style="red",
    ))

    agent = Agent(
        model="us.anthropic.claude-sonnet-4-20250514-v1:0",
        tools=[
            list_customers,
            get_customer,
            get_customer_contacts,
            list_invoices,
            get_invoice,
            get_invoice_status,
            get_invoice_amount,
            get_invoice_dates,
            list_payments,
            get_payment,
            get_outstanding_report,
            get_overdue_report,
        ],
        system_prompt=(
            "You are an accounting assistant. Use the available API tools to answer questions. "
            "Be thorough and verify your answers."
        ),
    )

    start = time.time()
    result = agent("What is the status of the latest invoice for alice@example.com? "
                    "Give me the full details including amount, dates, and payment status.")
    elapsed = time.time() - start

    console.print(Panel(f"[green]{result.message['content'][0]['text']}[/green]", title="Agent Response"))
    console.print(f"\n  Total wall time: [red]{elapsed:.2f}s[/red]")

    show_results()

    # Token usage from the model
    usage = result.metrics.accumulated_usage
    console.print(Panel("[bold red]MODEL TOKEN USAGE[/bold red]", expand=False))
    console.print(f"  Input tokens:  [red]{usage.get('inputTokens', 0):,}[/red]")
    console.print(f"  Output tokens: [red]{usage.get('outputTokens', 0):,}[/red]")
    console.print(f"  Total tokens:  [red]{usage.get('totalTokens', 0):,}[/red]")
    if usage.get("cacheReadInputTokens"):
        console.print(f"  Cache read:    [yellow]{usage['cacheReadInputTokens']:,}[/yellow]")
    if usage.get("cacheWriteInputTokens"):
        console.print(f"  Cache write:   [yellow]{usage['cacheWriteInputTokens']:,}[/yellow]")
    console.print()


if __name__ == "__main__":
    main()
