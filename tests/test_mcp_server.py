"""Tests for the MCP server tools (Demo 3)."""

import pytest
from demos.demo_3_mcp.server import (
    get_latest_invoice_status,
    find_overdue_invoices,
    generate_invoice_report,
    track_payment,
    search_invoices_by_amount,
)


def test_mcp_get_latest_invoice_status():
    result = get_latest_invoice_status("alice@example.com")
    assert "INV-ALICE-9999" in result
    assert "OVERDUE" in result
    assert "18,750.00" in result


def test_mcp_find_overdue_invoices():
    result = find_overdue_invoices("alice@example.com")
    assert "overdue" in result.lower()


def test_mcp_generate_report():
    result = generate_invoice_report("alice@example.com", "all")
    assert "Invoice report" in result


def test_mcp_track_payment():
    result = track_payment("INV-BOB-9999")
    assert "42,500.00" in result


def test_mcp_search_by_amount():
    result = search_invoices_by_amount("alice@example.com", 10000, 50000)
    assert "invoice" in result.lower()


def test_mcp_not_found():
    result = get_latest_invoice_status("nobody@example.com")
    assert "No customer found" in result
