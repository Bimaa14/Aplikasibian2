"""End-to-end tests for Dec-03 revisions:
1. StockIn tenor input (`credit_term_days`) and computed `due_date`.
2. StockIn edit (`cash` <-> `credit`) and return (`retur`) with stock & payable & modal reconciliation.
3. Cash StockIn purchases reduce store `total_modal` (`Saldo modal setelah distributor`).
4. Overpaid non-cash transfers record full transfer received and reduce net cash by the cash change.
"""
import uuid
from datetime import date, timedelta
from lib.dates import today_iso
from lib.reporting import live_purchases
from tests.test_financial_safety import isolated, product, checkout, assert_clean


async def test_stock_in_tenor_cash_modal_reduction_edit_and_return(isolated):
    db, api, user, _ = isolated
    user["role"] = "admin"
    pid = await product(db, stock=10, price=500000)
    await db.products.update_one({"id": pid}, {"$set": {"cost_price": 400000, "category": "TIRE", "owner": "bian"}})
    await db.suppliers.insert_one({"id": "sup-1", "name": "PT Bridgestone"})
    today = today_iso()
    month = today[:7]

    # Seed revenue first via POS cash sale: Rp 1.000.000 (2 units * 500k, modal = 2 * 400k = 800k, laba = 200k)
    sale = await api.post("/transactions", json=checkout(
        pid, items=[{"product_id": pid, "qty": 2}], payment_method="cash", cash_received=1000000,
    ))
    assert sale.status_code == 201, sale.text
    assert (await db.products.find_one({"id": pid}))["stock"] == 8

    # Before stock-in, monthly total_modal == 800.000
    m0 = (await api.get("/books/monthly", params={"month": month})).json()
    assert m0["store"]["modal"] == 800000
    assert m0["store"]["total_modal"] == 800000

    # 1. Create StockIn with cash = Rp 500.000 (2 units * 250k) -> reduces total_modal to 300.000
    si_res = await api.post("/stock-in", json={
        "payment_method": "cash",
        "supplier_id": "sup-1",
        "invoice_number": "SM-CASH-01",
        "invoice_date": today,
        "items": [{"product_id": pid, "qty": 2, "cost_price": 250000}],
        "note": "Beli tunai dari uang modal sebelumnya",
    })
    assert si_res.status_code == 201, si_res.text
    si = si_res.json()
    assert si["payment_method"] == "cash"
    assert si["total_amount"] == 500000
    assert (await db.products.find_one({"id": pid}))["stock"] == 10

    m1 = (await api.get("/books/monthly", params={"month": month})).json()
    assert m1["distributor_payment"] == 500000
    assert m1["store"]["total_modal"] == 300000

    # 2. Edit StockIn from cash -> credit with 21-day tenor
    edit_res = await api.put(f"/stock-in/{si['id']}/payment", json={
        "payment_method": "credit",
        "credit_term_days": 21,
        "invoice_number": "SM-TEMPO-01",
        "invoice_date": today,
        "note": "Diubah ke tempo 21 hari",
    })
    assert edit_res.status_code == 200, edit_res.text
    edited = edit_res.json()
    expected_due = (date.fromisoformat(today) + timedelta(days=21)).isoformat()
    assert edited["payment_method"] == "credit"
    assert edited["credit_term_days"] == 21
    assert edited["due_date"] == expected_due
    assert edited["payable_id"] is not None

    payable = await db.accounts_payable.find_one({"id": edited["payable_id"]})
    assert payable["amount"] == payable["remaining"] == 500000
    assert payable["due_date"] == expected_due

    # Switching to tempo restores total_modal back to 800.000 until payable is paid
    m2 = (await api.get("/books/monthly", params={"month": month})).json()
    assert m2["distributor_payment"] == 0
    assert m2["store"]["total_modal"] == 800000

    # Pay partial Rp 200.000 on payable, then verify credit -> cash edit is blocked (409)
    await api.post(f"/payables/{payable['id']}/pay", json={
        "request_id": str(uuid.uuid4()),
        "amount": 200000,
        "payment_date": today,
        "method": "cash",
    })
    blocked_edit = await api.put(f"/stock-in/{si['id']}/payment", json={"payment_method": "cash"})
    assert blocked_edit.status_code == 409

    # 3. Create another cash StockIn via tenor-less cash, switch credit StockIn with 0 payments -> cash, and test Return
    si2_res = await api.post("/stock-in", json={
        "payment_method": "credit",
        "supplier_id": "sup-1",
        "invoice_number": "SM-TENOR-02",
        "invoice_date": today,
        "credit_term_days": 14,
        "items": [{"product_id": pid, "qty": 3, "cost_price": 100000}],
    })
    assert si2_res.status_code == 201, si2_res.text
    si2 = si2_res.json()
    assert si2["due_date"] == (date.fromisoformat(today) + timedelta(days=14)).isoformat()
    assert (await db.products.find_one({"id": pid}))["stock"] == 13

    # Switch si2 credit (0 paid) -> cash
    si2_cash = (await api.put(f"/stock-in/{si2['id']}/payment", json={"payment_method": "cash"})).json()
    assert si2_cash["payment_method"] == "cash"
    assert (await db.accounts_payable.find_one({"id": si2["payable_id"]}))["status"] == "void"

    # Return si2: requires refund_confirmed because payment_method == cash (refund = 300.000)
    need_confirm = await api.post(f"/stock-in/{si2['id']}/return", json={"reason": "Barang cacat"})
    assert need_confirm.status_code == 422

    ret_ok = await api.post(f"/stock-in/{si2['id']}/return", json={"reason": "Barang cacat", "refund_confirmed": True})
    assert ret_ok.status_code == 200, ret_ok.text
    returned = ret_ok.json()
    assert returned["status"] == "returned"
    assert returned["refund_amount"] == 300000
    assert (await db.products.find_one({"id": pid}))["stock"] == 10
    # Total modal reflects only the 200k paid on si, si2 cash purchase + return net to 0
    m3 = (await api.get("/books/monthly", params={"month": month})).json()
    assert m3["distributor_payment"] == 200000
    assert m3["store"]["total_modal"] == 600000
    assert sum(p["qty"] for p in await live_purchases()) == 2
    await assert_clean(db)


async def test_overpaid_transfer_counts_full_transfer_and_reduces_net_cash_by_change(isolated):
    db, api, user, _ = isolated
    user["role"] = "admin"
    p1 = await product(db, stock=10, price=1545000)
    p2 = await product(db, stock=10, price=955000)

    # Pembeli 1: tagihan 1.545.000 bayar transfer_bca Rp 1.600.000 (kembalian cash Rp 55.000)
    r1 = await api.post("/transactions", json=checkout(
        p1,
        payment_method="transfer_bca",
        cash_received=1600000,
    ))
    assert r1.status_code == 201, r1.text
    assert r1.json()["change_amount"] == 55000

    # Pembeli 2: tagihan 955.000 bayar cash Rp 955.000
    r2 = await api.post("/transactions", json=checkout(
        p2,
        payment_method="cash",
        cash_received=955000,
    ))
    assert r2.status_code == 201, r2.text

    daily = (await api.get("/books/daily", params={"date": today_iso()})).json()
    assert daily["cash_sales"] == 2500000
    assert daily["transfer_payments"] == 1600000
    assert daily["transfer_breakdown"]["transfer_bca"] == 1600000
    assert daily["net_cash"] == 900000
    await assert_clean(db)
