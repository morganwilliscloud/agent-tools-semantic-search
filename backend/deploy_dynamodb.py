"""
Deploy DynamoDB tables and seed data for the presentation demos.
Run: uv run python backend/deploy_dynamodb.py
"""

import boto3
import time
import json
from datetime import datetime, timedelta
import random

REGION = "us-east-1"
TABLE_PREFIX = "agent-tools-demo"

dynamodb = boto3.resource("dynamodb", region_name=REGION)
client = boto3.client("dynamodb", region_name=REGION)


def table_exists(name: str) -> bool:
    try:
        client.describe_table(TableName=name)
        return True
    except client.exceptions.ResourceNotFoundException:
        return False


def create_tables():
    tables = {
        f"{TABLE_PREFIX}-customers": {
            "KeySchema": [{"AttributeName": "email", "KeyType": "HASH"}],
            "AttributeDefinitions": [{"AttributeName": "email", "AttributeType": "S"}],
        },
        f"{TABLE_PREFIX}-invoices": {
            "KeySchema": [
                {"AttributeName": "customer_email", "KeyType": "HASH"},
                {"AttributeName": "invoice_id", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "customer_email", "AttributeType": "S"},
                {"AttributeName": "invoice_id", "AttributeType": "S"},
            ],
        },
        f"{TABLE_PREFIX}-payments": {
            "KeySchema": [
                {"AttributeName": "invoice_id", "KeyType": "HASH"},
                {"AttributeName": "payment_id", "KeyType": "RANGE"},
            ],
            "AttributeDefinitions": [
                {"AttributeName": "invoice_id", "AttributeType": "S"},
                {"AttributeName": "payment_id", "AttributeType": "S"},
            ],
        },
    }

    for name, schema in tables.items():
        if table_exists(name):
            print(f"  Table {name} already exists, skipping")
            continue
        print(f"  Creating table {name}...")
        dynamodb.create_table(
            TableName=name,
            BillingMode="PAY_PER_REQUEST",
            **schema,
        )

    # Wait for tables to be active
    for name in tables:
        print(f"  Waiting for {name} to be active...")
        waiter = client.get_waiter("table_exists")
        waiter.wait(TableName=name)
    print("  All tables active.")


def seed_data():
    customers_table = dynamodb.Table(f"{TABLE_PREFIX}-customers")
    invoices_table = dynamodb.Table(f"{TABLE_PREFIX}-invoices")
    payments_table = dynamodb.Table(f"{TABLE_PREFIX}-payments")

    # Seed customers - enough to make the "list all" response painful
    customers = [
        {"email": "alice@example.com", "name": "Alice Johansen", "company": "Acme Corp"},
        {"email": "bob@nordictech.no", "name": "Bob Eriksen", "company": "NordicTech AS"},
        {"email": "carol@fjordconsult.se", "name": "Carol Lindberg", "company": "Fjord Catering AB"},
        {"email": "dave@oslo-energy.no", "name": "Dave Hansen", "company": "Oslo Energy AS"},
        {"email": "eva@stockholm-design.se", "name": "Eva Bergstrom", "company": "Stockholm Design AB"},
    ]
    # Add 45 more customers to make the "list all customers" response bloated
    for i in range(1, 46):
        customers.append({
            "email": f"user{i:03d}@example.com",
            "name": f"Test User {i:03d}",
            "company": f"Company {i:03d} AS",
        })

    statuses = ["draft", "sent", "paid", "overdue"]
    base_date = datetime(2025, 1, 1)

    print("  Seeding customers...")
    with customers_table.batch_writer() as batch:
        for c in customers:
            batch.put_item(Item=c)

    print("  Seeding invoices and payments...")
    invoice_count = 0
    payment_count = 0

    for customer in customers:
        email = customer["email"]
        # Main demo customers get many invoices; filler customers get a few
        is_main = email in ("alice@example.com", "bob@nordictech.no", "carol@fjordconsult.se",
                            "dave@oslo-energy.no", "eva@stockholm-design.se")
        num_invoices = random.randint(20, 35) if is_main else random.randint(3, 8)

        for j in range(num_invoices):
            inv_date = base_date + timedelta(days=j * 12 + random.randint(0, 10))
            due_date = inv_date + timedelta(days=30)
            amount = round(random.uniform(500, 25000), 2)
            status = random.choice(statuses)
            invoice_id = f"INV-{email.split('@')[0].upper()}-{j+1:04d}"

            invoice = {
                "customer_email": email,
                "invoice_id": invoice_id,
                "amount": str(amount),
                "currency": "NOK",
                "status": status,
                "description": f"Pizza Grandiosa delivery - {inv_date.strftime('%B %Y')}",
                "created_at": inv_date.isoformat(),
                "due_at": due_date.isoformat(),
            }
            invoices_table.put_item(Item=invoice)
            invoice_count += 1

            # Create payment for paid invoices
            if status == "paid":
                pay_date = inv_date + timedelta(days=random.randint(5, 25))
                payment = {
                    "invoice_id": invoice_id,
                    "payment_id": f"PAY-{invoice_id}",
                    "amount": str(amount),
                    "currency": "NOK",
                    "paid_at": pay_date.isoformat(),
                    "method": random.choice(["bank_transfer", "credit_card", "vipps"]),
                }
                payments_table.put_item(Item=payment)
                payment_count += 1

    # Make sure alice has a clear "latest" invoice that's overdue for the demo
    latest_invoice = {
        "customer_email": "alice@example.com",
        "invoice_id": "INV-ALICE-9999",
        "amount": "18750.00",
        "currency": "NOK",
        "status": "overdue",
        "description": "Q1 2026 Pizza Grandiosa Bulk Order",
        "created_at": "2026-03-20T00:00:00",
        "due_at": "2026-03-31T00:00:00",
    }
    invoices_table.put_item(Item=latest_invoice)
    invoice_count += 1

    # And a recent paid one for bob
    bob_invoice = {
        "customer_email": "bob@nordictech.no",
        "invoice_id": "INV-BOB-9999",
        "amount": "42500.00",
        "currency": "NOK",
        "status": "paid",
        "description": "Annual Grandiosa Festival Catering",
        "created_at": "2026-03-20T00:00:00",
        "due_at": "2026-04-20T00:00:00",
    }
    invoices_table.put_item(Item=bob_invoice)
    payments_table.put_item(Item={
        "invoice_id": "INV-BOB-9999",
        "payment_id": "PAY-INV-BOB-9999",
        "amount": "42500.00",
        "currency": "NOK",
        "paid_at": "2026-03-10T00:00:00",
        "method": "bank_transfer",
    })
    invoice_count += 1
    payment_count += 1

    print(f"  Seeded {len(customers)} customers, {invoice_count} invoices, {payment_count} payments")


def main():
    print("\n=== Deploying Demo Infrastructure ===\n")
    print("[1/2] Creating DynamoDB tables...")
    create_tables()
    print("\n[2/2] Seeding demo data...")
    seed_data()
    print("\n=== Deployment complete! ===\n")
    print(f"Tables created in {REGION}:")
    print(f"  - {TABLE_PREFIX}-customers")
    print(f"  - {TABLE_PREFIX}-invoices")
    print(f"  - {TABLE_PREFIX}-payments")
    print(f"\nTo tear down: uv run python backend/teardown_dynamodb.py")


if __name__ == "__main__":
    main()
