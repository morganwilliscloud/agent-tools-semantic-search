"""Tests for the outcome-oriented tools (Demo 2)."""

import pytest
from demos.demo_2_fix.accounting_tools import (
    get_latest_invoice_status,
    find_overdue_invoices,
    generate_invoice_report,
    track_payment,
    search_invoices_by_amount,
)


def test_get_latest_invoice_status_alice():
    result = get_latest_invoice_status._tool_func(email="alice@example.com")
    assert "INV-ALICE-9999" in result
    assert "OVERDUE" in result
    assert "18,750.00" in result
    assert "Alice Johansen" in result


def test_get_latest_invoice_status_bob():
    result = get_latest_invoice_status._tool_func(email="bob@nordictech.no")
    assert "Bob Eriksen" in result
    assert "NordicTech" in result
    assert "INV-BOB-" in result


def test_get_latest_invoice_status_not_found():
    result = get_latest_invoice_status._tool_func(email="nobody@example.com")
    assert "No customer found" in result


def test_get_latest_invoice_case_insensitive():
    result = get_latest_invoice_status._tool_func(email="ALICE@EXAMPLE.COM")
    assert "INV-ALICE-9999" in result


def test_find_overdue_invoices():
    result = find_overdue_invoices._tool_func(email="alice@example.com")
    assert "overdue" in result.lower()
    assert "NOK" in result


def test_find_overdue_invoices_none():
    # Bob's latest is paid, but may have some overdue
    result = find_overdue_invoices._tool_func(email="nobody@example.com")
    assert "No customer found" in result


def test_generate_invoice_report():
    result = generate_invoice_report._tool_func(email="alice@example.com", status="all")
    assert "Invoice report" in result
    assert "Alice" in result


def test_generate_invoice_report_filtered():
    result = generate_invoice_report._tool_func(email="alice@example.com", status="overdue")
    assert "overdue" in result.lower()


def test_track_payment_found():
    result = track_payment._tool_func(invoice_id="INV-BOB-9999")
    assert "42,500.00" in result
    assert "bank_transfer" in result


def test_track_payment_not_found():
    result = track_payment._tool_func(invoice_id="INV-ALICE-9999")
    assert "No payment found" in result


def test_search_invoices_by_amount():
    result = search_invoices_by_amount._tool_func(
        email="alice@example.com", min_amount=10000, max_amount=50000
    )
    assert "invoice" in result.lower()
