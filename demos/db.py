"""
Shared database access layer for the demo accounting system.
Reads from DynamoDB tables deployed by backend/deploy_dynamodb.py.
"""

import boto3
from decimal import Decimal

REGION = "us-east-1"
TABLE_PREFIX = "agent-tools-demo"

_dynamodb = boto3.resource("dynamodb", region_name=REGION)
_customers = _dynamodb.Table(f"{TABLE_PREFIX}-customers")
_invoices = _dynamodb.Table(f"{TABLE_PREFIX}-invoices")
_payments = _dynamodb.Table(f"{TABLE_PREFIX}-payments")


def _decimal_to_float(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: _decimal_to_float(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_decimal_to_float(i) for i in obj]
    return obj


# --- Raw operations (used by the "bad" API) ---

def list_all_customers(limit: int = 100) -> list[dict]:
    resp = _customers.scan(Limit=limit)
    return _decimal_to_float(resp["Items"])


def get_customer_by_email(email: str) -> dict | None:
    resp = _customers.get_item(Key={"email": email})
    item = resp.get("Item")
    return _decimal_to_float(item) if item else None


def list_invoices(customer_email: str | None = None, limit: int = 100) -> list[dict]:
    if customer_email:
        resp = _invoices.query(
            KeyConditionExpression=boto3.dynamodb.conditions.Key("customer_email").eq(customer_email),
            Limit=limit,
        )
    else:
        resp = _invoices.scan(Limit=limit)
    return _decimal_to_float(resp["Items"])


def get_invoice(customer_email: str, invoice_id: str) -> dict | None:
    resp = _invoices.get_item(Key={"customer_email": customer_email, "invoice_id": invoice_id})
    item = resp.get("Item")
    return _decimal_to_float(item) if item else None


def list_payments(invoice_id: str | None = None, limit: int = 100) -> list[dict]:
    if invoice_id:
        resp = _payments.query(
            KeyConditionExpression=boto3.dynamodb.conditions.Key("invoice_id").eq(invoice_id),
            Limit=limit,
        )
    else:
        resp = _payments.scan(Limit=limit)
    return _decimal_to_float(resp["Items"])


def get_payment(invoice_id: str, payment_id: str) -> dict | None:
    resp = _payments.get_item(Key={"invoice_id": invoice_id, "payment_id": payment_id})
    item = resp.get("Item")
    return _decimal_to_float(item) if item else None


# --- High-level operations (used by the "good" tools) ---

def get_latest_invoice_for_customer(email: str) -> dict | None:
    invoices = list_invoices(customer_email=email, limit=100)
    if not invoices:
        return None
    return max(invoices, key=lambda x: x.get("created_at", ""))


def get_overdue_invoices_for_customer(email: str, limit: int = 10) -> list[dict]:
    invoices = list_invoices(customer_email=email, limit=100)
    overdue = [i for i in invoices if i.get("status") == "overdue"]
    overdue.sort(key=lambda x: x.get("due_at", ""), reverse=True)
    return overdue[:limit]


def get_payment_for_invoice(invoice_id: str) -> dict | None:
    payments = list_payments(invoice_id=invoice_id, limit=1)
    return payments[0] if payments else None
