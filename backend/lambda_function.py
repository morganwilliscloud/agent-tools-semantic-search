"""
Lambda function backing AgentCore Gateway tools.

This single Lambda handles all accounting tools + filler tools from other
"departments" to make semantic search interesting. Gateway routes to the
right handler based on the tool name.

Deployed by: backend/deploy_gateway.py
"""

import json
import boto3
from decimal import Decimal

REGION = "us-east-1"
TABLE_PREFIX = "agent-tools-demo"

dynamodb = boto3.resource("dynamodb", region_name=REGION)
_customers = dynamodb.Table(f"{TABLE_PREFIX}-customers")
_invoices = dynamodb.Table(f"{TABLE_PREFIX}-invoices")
_payments = dynamodb.Table(f"{TABLE_PREFIX}-payments")


# --- DynamoDB helpers (inlined from demos/db.py) ---

def get_customer_by_email(email):
    resp = _customers.get_item(Key={"email": email})
    return resp.get("Item")


def list_invoices(customer_email, limit=100):
    resp = _invoices.query(
        KeyConditionExpression=boto3.dynamodb.conditions.Key("customer_email").eq(customer_email),
        Limit=limit,
    )
    return resp.get("Items", [])


def get_latest_invoice_for_customer(email):
    invoices = list_invoices(customer_email=email, limit=100)
    if not invoices:
        return None
    return max(invoices, key=lambda i: i.get("created_at", ""))


def get_overdue_invoices_for_customer(email, limit=10):
    invoices = list_invoices(customer_email=email, limit=100)
    overdue = [i for i in invoices if i.get("status") == "overdue"]
    overdue.sort(key=lambda i: i.get("due_at", ""), reverse=True)
    return overdue[:limit]


def get_payment_for_invoice(invoice_id):
    resp = _payments.query(
        KeyConditionExpression=boto3.dynamodb.conditions.Key("invoice_id").eq(invoice_id),
        Limit=1,
    )
    items = resp.get("Items", [])
    return items[0] if items else None


# --- Decimal serialization ---

def decimal_default(obj):
    if isinstance(obj, Decimal):
        return float(obj)
    raise TypeError


# --- Tool handlers ---

def handle_get_latest_invoice_status(args):
    email = args.get("email", "").lower().strip()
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


def handle_find_overdue_invoices(args):
    email = args.get("email", "").lower().strip()
    limit = int(args.get("limit", 10))
    customer = get_customer_by_email(email)
    if not customer:
        return f"No customer found with email '{email}'."

    overdue = get_overdue_invoices_for_customer(email, limit)
    if not overdue:
        return f"No overdue invoices for {customer['name']}."

    total = sum(float(i["amount"]) for i in overdue)
    lines = [f"{len(overdue)} overdue invoice(s) for {customer['name']} totaling {total:,.2f} NOK:\n"]
    for inv in overdue:
        lines.append(f"  - {inv['invoice_id']}: {float(inv['amount']):,.2f} NOK, due {inv['due_at'][:10]}")
    return "\n".join(lines)


def handle_generate_invoice_report(args):
    email = args.get("email", "").lower().strip()
    status = args.get("status", "all")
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
    return f"Invoice report for {customer['name']}{status_label}: {len(invoices)} invoice(s) totaling {total:,.2f} NOK"


def handle_track_payment(args):
    invoice_id = args.get("invoice_id", "")
    payment = get_payment_for_invoice(invoice_id)
    if payment:
        return (
            f"Payment for {invoice_id}: {float(payment['amount']):,.2f} {payment.get('currency', 'NOK')} "
            f"received on {payment['paid_at'][:10]} via {payment.get('method', 'unknown')}."
        )
    return f"No payment found for invoice {invoice_id}. Use get_latest_invoice_status to check the invoice status."


def handle_search_invoices_by_amount(args):
    email = args.get("email", "").lower().strip()
    min_amount = float(args.get("min_amount", 0))
    max_amount = float(args.get("max_amount", 999999999))
    status = args.get("status", "all")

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


# --- Filler tools (other departments — stubs for semantic search demo) ---

def handle_stub(tool_name, args):
    return f"[{tool_name}] This is a stub tool for demo purposes. Args received: {json.dumps(args, default=decimal_default)}"


# --- Router ---

TOOL_HANDLERS = {
    "get_latest_invoice_status": handle_get_latest_invoice_status,
    "find_overdue_invoices": handle_find_overdue_invoices,
    "generate_invoice_report": handle_generate_invoice_report,
    "track_payment": handle_track_payment,
    "search_invoices_by_amount": handle_search_invoices_by_amount,
    # Filler tools - stubs
    "list_employees": lambda args: handle_stub("list_employees", args),
    "get_employee_profile": lambda args: handle_stub("get_employee_profile", args),
    "submit_leave_request": lambda args: handle_stub("submit_leave_request", args),
    "book_meeting_room": lambda args: handle_stub("book_meeting_room", args),
    "get_office_capacity": lambda args: handle_stub("get_office_capacity", args),
    "submit_it_ticket": lambda args: handle_stub("submit_it_ticket", args),
    "check_ticket_status": lambda args: handle_stub("check_ticket_status", args),
    "get_project_timeline": lambda args: handle_stub("get_project_timeline", args),
    "list_active_projects": lambda args: handle_stub("list_active_projects", args),
    "get_budget_summary": lambda args: handle_stub("get_budget_summary", args),
}


def lambda_handler(event, context):
    """Route tool calls from AgentCore Gateway.

    Gateway passes:
    - event: The tool's input arguments (flat dict from inputSchema properties)
    - context.client_context.custom['bedrockAgentCoreToolName']: Full tool name
      in format "target_name___tool_name"
    """
    # Extract tool name from context (Gateway convention: target___tool)
    delimiter = "___"
    original_tool_name = context.client_context.custom.get("bedrockAgentCoreToolName", "")
    if delimiter in original_tool_name:
        tool_name = original_tool_name[original_tool_name.index(delimiter) + len(delimiter):]
    else:
        tool_name = original_tool_name

    # Event IS the arguments (Gateway passes inputSchema properties directly)
    arguments = event

    if isinstance(arguments, str):
        arguments = json.loads(arguments)

    handler = TOOL_HANDLERS.get(tool_name)
    if not handler:
        return {
            "statusCode": 400,
            "body": json.dumps({"error": f"Unknown tool: {tool_name}. Available: {list(TOOL_HANDLERS.keys())}"})
        }

    try:
        result = handler(arguments)
        return {
            "statusCode": 200,
            "body": json.dumps({"result": result}, default=decimal_default)
        }
    except Exception as e:
        return {
            "statusCode": 500,
            "body": json.dumps({"error": str(e)})
        }
