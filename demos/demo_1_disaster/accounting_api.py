"""
Demo 1: Traditional REST API - The "200 endpoints" problem.
This is what most developers build: operation-oriented, granular, "RESTful".

Realistic enterprise design: opaque customer IDs, no cross-resource filters,
separate endpoints for every field. Passes any API review, terrible for agents.

Run: uv run uvicorn demos.demo_1_disaster.accounting_api:app --port 8001
"""

import hashlib
from typing import Optional
from fastapi import FastAPI, HTTPException
from demos.db import (
    list_all_customers,
    get_customer_by_email,
    list_invoices,
    get_invoice,
    list_payments,
    get_payment,
)

app = FastAPI(
    title="Accounting API",
    description="Enterprise accounting API v1",
    version="1.0.0",
)


# --- Internal: opaque customer ID mapping ---
# Realistic enterprise pattern: internal IDs that aren't the email

def _customer_id(email: str) -> str:
    """Generate a deterministic opaque customer ID from email."""
    return "CUST-" + hashlib.md5(email.encode()).hexdigest()[:8]


def _enrich_customer(customer: dict) -> dict:
    """Add customer_id to a customer record."""
    return {"customer_id": _customer_id(customer["email"]), **customer}


def _enrich_invoice(invoice: dict) -> dict:
    """Replace customer_email with customer_id in invoice records."""
    enriched = {**invoice}
    email = enriched.pop("customer_email", None)
    if email:
        enriched["customer_id"] = _customer_id(email)
    return enriched


def _resolve_customer_id(customer_id: str) -> str | None:
    """Resolve a customer_id back to an email (expensive scan)."""
    customers = list_all_customers(limit=500)
    for c in customers:
        if _customer_id(c["email"]) == customer_id:
            return c["email"]
    return None


# --- Customer endpoints ---

@app.get("/api/v1/customers")
def api_list_customers(skip: int = 0, limit: int = 100):
    """List all customers with pagination. Returns customer_id, name, company."""
    customers = list_all_customers(limit=limit + skip)
    # Return customer_id but NOT email — agent must use /contacts for that
    return [
        {"customer_id": _customer_id(c["email"]), "name": c["name"], "company": c["company"]}
        for c in customers[skip:]
    ]


@app.get("/api/v1/customers/{customer_id}")
def api_get_customer(customer_id: str):
    """Get a customer by customer_id. Returns customer_id, name, company."""
    email = _resolve_customer_id(customer_id)
    if not email:
        raise HTTPException(404, "Customer not found")
    customer = get_customer_by_email(email)
    return {"customer_id": customer_id, "name": customer["name"], "company": customer["company"]}


@app.get("/api/v1/customers/{customer_id}/contacts")
def api_get_customer_contacts(customer_id: str):
    """Get contact details for a customer. Returns email, phone."""
    email = _resolve_customer_id(customer_id)
    if not email:
        raise HTTPException(404, "Customer not found")
    return {"customer_id": customer_id, "email": email, "phone": None}


@app.get("/api/v1/customers/{customer_id}/name")
def api_get_customer_name(customer_id: str):
    """Get customer display name."""
    email = _resolve_customer_id(customer_id)
    if not email:
        raise HTTPException(404, "Customer not found")
    customer = get_customer_by_email(email)
    return {"name": customer["name"]}


@app.get("/api/v1/customers/{customer_id}/company")
def api_get_customer_company(customer_id: str):
    """Get customer company name."""
    email = _resolve_customer_id(customer_id)
    if not email:
        raise HTTPException(404, "Customer not found")
    customer = get_customer_by_email(email)
    return {"company": customer["company"]}


# --- Invoice endpoints ---

@app.get("/api/v1/invoices")
def api_list_invoices(skip: int = 0, limit: int = 100):
    """List all invoices across all customers. No filtering available.
    Returns invoice_id, customer_id, amount, currency, status, dates."""
    all_invoices = list_invoices(limit=500)
    enriched = [_enrich_invoice(inv) for inv in all_invoices]
    return enriched[skip:skip + limit]


@app.get("/api/v1/invoices/{invoice_id}")
def api_get_invoice(invoice_id: str):
    """Get a specific invoice by invoice_id.
    Note: requires knowing the exact invoice_id."""
    # We need to scan since we only have invoice_id, not customer_email
    all_invoices = list_invoices(limit=500)
    for inv in all_invoices:
        if inv["invoice_id"] == invoice_id:
            return _enrich_invoice(inv)
    raise HTTPException(404, "Invoice not found")


@app.get("/api/v1/invoices/{invoice_id}/status")
def api_get_invoice_status(invoice_id: str):
    """Get just the status of an invoice."""
    all_invoices = list_invoices(limit=500)
    for inv in all_invoices:
        if inv["invoice_id"] == invoice_id:
            return {"invoice_id": invoice_id, "status": inv["status"]}
    raise HTTPException(404, "Invoice not found")


@app.get("/api/v1/invoices/{invoice_id}/amount")
def api_get_invoice_amount(invoice_id: str):
    """Get just the amount of an invoice."""
    all_invoices = list_invoices(limit=500)
    for inv in all_invoices:
        if inv["invoice_id"] == invoice_id:
            return {"invoice_id": invoice_id, "amount": inv["amount"], "currency": inv["currency"]}
    raise HTTPException(404, "Invoice not found")


@app.get("/api/v1/invoices/{invoice_id}/dates")
def api_get_invoice_dates(invoice_id: str):
    """Get created and due dates for an invoice."""
    all_invoices = list_invoices(limit=500)
    for inv in all_invoices:
        if inv["invoice_id"] == invoice_id:
            return {
                "invoice_id": invoice_id,
                "created_at": inv["created_at"],
                "due_at": inv["due_at"],
            }
    raise HTTPException(404, "Invoice not found")


# --- Payment endpoints ---

@app.get("/api/v1/payments")
def api_list_payments(skip: int = 0, limit: int = 100):
    """List all payments. No filtering available."""
    all_payments = list_payments(limit=500)
    return all_payments[skip:skip + limit]


@app.get("/api/v1/payments/{payment_id}")
def api_get_payment_by_id(payment_id: str):
    """Get a specific payment by payment_id."""
    all_payments = list_payments(limit=500)
    for p in all_payments:
        if p["payment_id"] == payment_id:
            return p
    raise HTTPException(404, "Payment not found")


# --- Report endpoints ---

@app.get("/api/v1/reports/outstanding")
def api_outstanding_report():
    """Get outstanding invoices summary (no customer filter)."""
    all_invoices = list_invoices(limit=500)
    outstanding = [i for i in all_invoices if i["status"] in ("sent", "overdue")]
    total = sum(float(i["amount"]) for i in outstanding)
    return {"count": len(outstanding), "total_amount": total, "currency": "NOK"}


@app.get("/api/v1/reports/overdue")
def api_overdue_report():
    """Get overdue invoices summary (no customer filter)."""
    all_invoices = list_invoices(limit=500)
    overdue = [i for i in all_invoices if i["status"] == "overdue"]
    total = sum(float(i["amount"]) for i in overdue)
    return {"count": len(overdue), "total_amount": total, "currency": "NOK"}


@app.get("/api/v1/reports/revenue")
def api_revenue_report():
    """Get total revenue from paid invoices."""
    all_payments = list_payments(limit=500)
    total = sum(float(p["amount"]) for p in all_payments)
    return {"total_revenue": total, "payment_count": len(all_payments), "currency": "NOK"}


# Health check
@app.get("/health")
def health():
    return {"status": "healthy"}
