"""PURCHASE Cash is paid directly in DATABASE AG, not PAYMENT SUPPLIER."""
import pytest

from lib.custom_report import get_data_report
from lib.dates import today_iso
from lib.excel_rules import store_report
from lib.financial_operations import FinancialOperation
from lib.reporting import live_purchases
from routers.excel_reports import live_events
from tests.test_financial_safety import isolated, product, assert_clean


@pytest.mark.parametrize('method', ['cash', 'credit'])
async def test_purchase_method_preserves_total_and_only_credit_creates_debt(isolated, method):
    db, api, _, _ = isolated
    pid = await product(db, stock=5)
    await db.products.update_one({'id': pid}, {'$set': {'tax': 1, 'category': 'TIRE'}})
    await db.suppliers.insert_one({'id': 'supplier', 'name': 'Supplier'})
    response = await api.post('/stock-in', json={
        'payment_method': method, 'supplier_id': 'supplier', 'invoice_number': 'PURCHASE-1',
        'invoice_date': '2026-09-30', **({'due_date': '2099-01-01'} if method == 'credit' else {}),
        'items': [{'product_id': pid, 'qty': 1, 'cost_price': 10000},
                  {'product_id': pid, 'qty': 1, 'cost_price': 20000}],
    })
    assert response.status_code == 201, response.text
    record = response.json()
    assert record['payment_method'] == method and record['total_amount'] == 30000
    stored = await db.products.find_one({'id': pid})
    assert stored['stock'] == 7 and stored['cost_price'] == 20000
    if method == 'cash':
        assert record['payable_id'] is None and record['due_date'] is None
        assert await db.accounts_payable.count_documents({}) == 0
    else:
        debt = await db.accounts_payable.find_one({'id': record['payable_id']})
        assert debt['amount'] == debt['remaining'] == 30000
    # Both PURCHASE methods count in purchases and Get Data by invoice date.
    purchases = await live_purchases()
    assert sum(p['amount'] for p in purchases) == 30000
    report = await get_data_report('2026-09', 'purchases')
    assert report['total'] == 30000 and report['count'] == 2
    # Cash purchases reduce store capital (total_modal) via supplier_payment without inventing unpaid debt.
    events = await live_events()
    supplier_payments = [e for e in events if e['kind'] == 'supplier_payment']
    if method == 'cash':
        assert len(supplier_payments) == 1
        assert supplier_payments[0]['amount'] == 30000
        assert store_report(events, today_iso()[:7])['total_modal'] == -30000
    else:
        assert supplier_payments == []
    assert not [e for e in events if e['kind'] == 'expense']
    await assert_clean(db)


async def test_credit_purchase_requires_due_date(isolated):
    db, api, _, _ = isolated
    pid = await product(db)
    await db.suppliers.insert_one({'id': 'supplier', 'name': 'Supplier'})
    response = await api.post('/stock-in', json={
        'supplier_id': 'supplier', 'invoice_number': 'MISSING-DUE',
        'items': [{'product_id': pid, 'qty': 1, 'cost_price': 10000}],
    })
    assert response.status_code == 422
    assert await db.stock_in.count_documents({}) == 0
    await assert_clean(db)


async def test_cash_purchase_failure_rolls_back_stock_and_invoice(isolated, monkeypatch):
    db, api, _, _ = isolated
    pid = await product(db, stock=5)
    await db.suppliers.insert_one({'id': 'supplier', 'name': 'Supplier'})
    original_update = FinancialOperation.update
    async def fail_after_update(self, collection, *args, **kwargs):
        await original_update(self, collection, *args, **kwargs)
        raise RuntimeError('simulated cash purchase write failure')
    monkeypatch.setattr(FinancialOperation, 'update', fail_after_update)
    response = await api.post('/stock-in', json={
        'payment_method': 'cash', 'supplier_id': 'supplier', 'invoice_number': 'CASH-FAIL',
        'items': [{'product_id': pid, 'qty': 2, 'cost_price': 20000}],
    })
    assert response.status_code == 500
    stored = await db.products.find_one({'id': pid})
    assert stored['stock'] == 5 and stored['cost_price'] == 5000
    assert await db.stock_in.count_documents({}) == 0
    assert await db.accounts_payable.count_documents({}) == 0
    await assert_clean(db)
