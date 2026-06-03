"""Tests for the database layer - validates DynamoDB connectivity and seed data."""

import pytest
from demos.db import (
    get_customer_by_email,
    list_all_customers,
    list_invoices,
    get_latest_invoice_for_customer,
    get_overdue_invoices_for_customer,
    get_payment_for_invoice,
)


def test_list_customers():
    customers = list_all_customers(limit=10)
    assert len(customers) > 0
    assert "email" in customers[0]
    assert "name" in customers[0]


def test_get_customer_by_email():
    customer = get_customer_by_email("alice@example.com")
    assert customer is not None
    assert customer["name"] == "Alice Johansen"
    assert customer["company"] == "Acme Corp"


def test_get_customer_not_found():
    customer = get_customer_by_email("nobody@nowhere.com")
    assert customer is None


def test_list_invoices_for_customer():
    invoices = list_invoices(customer_email="alice@example.com")
    assert len(invoices) > 0
    assert all(i["customer_email"] == "alice@example.com" for i in invoices)


def test_get_latest_invoice():
    invoice = get_latest_invoice_for_customer("alice@example.com")
    assert invoice is not None
    assert invoice["invoice_id"] == "INV-ALICE-9999"
    assert invoice["status"] == "overdue"


def test_get_overdue_invoices():
    overdue = get_overdue_invoices_for_customer("alice@example.com")
    assert len(overdue) > 0
    assert all(i["status"] == "overdue" for i in overdue)


def test_get_payment_for_paid_invoice():
    payment = get_payment_for_invoice("INV-BOB-9999")
    assert payment is not None
    assert float(payment["amount"]) == 42500.0


def test_get_payment_not_found():
    payment = get_payment_for_invoice("INV-ALICE-9999")
    assert payment is None
