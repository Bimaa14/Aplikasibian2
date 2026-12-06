"""End-to-end tests for Oil Tempo (credit) receivable payment routing:
1. Pure OIL Tempo checkout (DP + installment payments via cash & transfer) routes 100% of
   payments into oil revenue/benefit (`oil_revenue`, `oil_benefit`, `books/monthly.oli`,
   `reports/monthly.oil_revenue`, `excel/reports.inputs.oli`) and 0 into non-oil `receivable_payments`.
2. Mixed TIRE + OIL Tempo checkout splits payments proportionally between non-oil `receivable_payments`
   and `oil_revenue`, never makes daily `modal` negative on small partial payments, and reverses cleanly on return.
3. Manual receivable created with `category="OIL"` routes payments to `oil_revenue` instead of `receivable_payments`.
"""
import uuid
from datetime import date, timedelta
from lib.dates import today_iso
from tests.test_financial_safety import isolated, product, checkout, assert_clean


async def test_pure_oil_tempo_checkout_and_installment_routes_to_oil(isolated):
    db, api, user, _ = isolated
    user["role"] = "admin"
    today = today_iso()
    month = today[:7]

    cust_id = "cust-oli-1"
    await db.customers.insert_one({"id": cust_id, "name": "Pelanggan Oli Tempo", "phone": "08123", "address": "Majalaya"})

    oil_pid = await product(db, stock=20, price=100000)
    await db.products.update_one(
        {"id": oil_pid},
        {"$set": {"name": "Shell Helix HX7 10W-40", "cost_price": 75000, "category": "OIL", "owner": "bian"}},
    )

    # Checkout 2 bottles of Oli on Tempo: total = 200.000, cost = 150.000, margin = 50.000, DP = 40.000 cash
    tx_res = await api.post("/transactions", json=checkout(
        oil_pid,
        items=[{"product_id": oil_pid, "qty": 2}],
        payment_method="credit",
        customer_id=cust_id,
        credit_term_days=14,
        down_payment_amount=40000,
        down_payment_method="cash",
    ))
    assert tx_res.status_code == 201, tx_res.text
    tx = tx_res.json()
    assert tx["total_amount"] == 200000

    ar = await db.accounts_receivable.find_one({"transaction_id": tx["id"]})
    assert ar is not None
    assert ar["remaining"] == 160000

    # After DP = 40.000: must enter oil_revenue (40.000) and oil_benefit (40.000, capped by payment), NOT receivable_payments
    daily_dp = (await api.get("/books/daily", params={"date": today})).json()
    assert daily_dp["receivable_payments"] == 0
    assert daily_dp["receivable_profit"] == 0
    assert daily_dp["oil_revenue"] == 40000
    assert daily_dp["oil_benefit"] == 40000
    assert daily_dp["net_cash"] == 0

    # Pay remaining 160.000 via Transfer BCA
    pay_res = await api.post(f"/receivables/{ar['id']}/pay", json={
        "amount": 160000,
        "payment_date": today,
        "method": "transfer_bca",
        "note": "Pelunasan oli tempo",
        "request_id": f"req-{uuid.uuid4()}",
    })
    assert pay_res.status_code == 200, pay_res.text
    assert pay_res.json()["status"] == "paid"

    # Daily report: 100% in oil_revenue (200.000) & oil_benefit (50.000), 0 in non-oil receivable_payments & transfer_payments
    daily_paid = (await api.get("/books/daily", params={"date": today})).json()
    assert daily_paid["receivable_payments"] == 0
    assert daily_paid["receivable_profit"] == 0
    assert daily_paid["transfer_payments"] == 0
    assert daily_paid["net_cash"] == 0
    assert daily_paid["modal"] == 0
    assert daily_paid["laba"] == 0
    assert daily_paid["oil_revenue"] == 200000
    assert daily_paid["oil_benefit"] == 50000

    # Books monthly: oli == 200.000, omzet (REPORT tanpa oli) == 0
    books_m = (await api.get("/books/monthly", params={"month": month})).json()
    assert books_m["oli"] == 200000
    assert books_m["omzet"] == 0
    assert books_m["store"]["pendapatan"] == 0
    assert books_m["store"]["laba"] == 0

    # Reports monthly: oil_revenue == 200.000, receivables_paid (non-oil) == 0
    rep_m = (await api.get("/reports/monthly", params={"month": month})).json()
    assert rep_m["oil_revenue"] == 200000
    assert rep_m["receivables_paid"] == 0
    assert rep_m["revenue_total"] == 0

    # Excel live report: B7 (oli) == 200.000, B8 (total_pendapatan termasuk oli) == 200.000
    excel_m = (await api.get("/excel/reports", params={"month": month, "origin": "live"})).json()
    assert excel_m["inputs"]["oli"] == 200000
    assert excel_m["store"]["pendapatan"] == 0
    assert excel_m["september"]["total_pendapatan"] == 200000

    # Dashboard gross_profit excludes oil
    dash = (await api.get("/dashboard")).json()
    assert dash["gross_profit"] == 0
    await assert_clean(db)


async def test_mixed_tire_and_oil_tempo_splits_proportionally_and_reverses_on_return(isolated):
    db, api, user, _ = isolated
    user["role"] = "admin"
    today = today_iso()
    month = today[:7]

    cust_id = "cust-mix-oli"
    await db.customers.insert_one({"id": cust_id, "name": "Pelanggan Ban & Oli", "phone": "", "address": ""})

    tire_pid = await product(db, stock=10, price=300000)
    await db.products.update_one(
        {"id": tire_pid},
        {"$set": {"name": "Ban Dunlop", "cost_price": 240000, "category": "TIRE", "owner": "bian"}},
    )
    oil_pid = await product(db, stock=10, price=100000)
    await db.products.update_one(
        {"id": oil_pid},
        {"$set": {"name": "Oli Mesin", "cost_price": 75000, "category": "OIL", "owner": "bian"}},
    )

    # Total = 400.000 (75% tire = 300.000 with 60.000 margin; 25% oil = 100.000 with 25.000 margin)
    tx_res = await api.post("/transactions", json=checkout(
        tire_pid,
        items=[{"product_id": tire_pid, "qty": 1}, {"product_id": oil_pid, "qty": 1}],
        payment_method="credit",
        customer_id=cust_id,
        credit_term_days=30,
    ))
    assert tx_res.status_code == 201, tx_res.text
    tx = tx_res.json()
    ar = await db.accounts_receivable.find_one({"transaction_id": tx["id"]})

    # Small first installment = 40.000 cash -> 30.000 tire + 10.000 oil
    # Non-oil profit capped at 30.000 (deferred 10.000) so daily modal is 0 (never negative)
    p1 = await api.post(f"/receivables/{ar['id']}/pay", json={
        "amount": 40000,
        "payment_date": today,
        "method": "cash",
        "request_id": f"req-{uuid.uuid4()}",
    })
    assert p1.status_code == 200, p1.text

    d1 = (await api.get("/books/daily", params={"date": today})).json()
    assert d1["receivable_payments"] == 30000
    assert d1["receivable_profit"] == 30000
    assert d1["modal"] == 0
    assert d1["oil_revenue"] == 10000
    assert d1["oil_benefit"] == 10000

    # Second installment = 360.000 via transfer_bca -> 270.000 tire + 90.000 oil
    p2 = await api.post(f"/receivables/{ar['id']}/pay", json={
        "amount": 360000,
        "payment_date": today,
        "method": "transfer_bca",
        "request_id": f"req-{uuid.uuid4()}",
    })
    assert p2.status_code == 200, p2.text

    d2 = (await api.get("/books/daily", params={"date": today})).json()
    assert d2["receivable_payments"] == 300000
    assert d2["receivable_profit"] == 60000
    assert d2["transfer_payments"] == 270000
    assert d2["net_cash"] == 30000  # 40k cash (30k non-oil) + 360k transfer (270k non-oil - 270k transfer)
    assert d2["oil_revenue"] == 100000
    assert d2["oil_benefit"] == 25000

    books_m = (await api.get("/books/monthly", params={"month": month})).json()
    assert books_m["store"]["pendapatan"] == 300000
    assert books_m["store"]["modal"] == 240000
    assert books_m["store"]["laba"] == 60000
    assert books_m["oli"] == 100000

    # Return the transaction -> reverses both non-oil and oil payments on return date
    ret = await api.post(f"/transactions/{tx['id']}/return", json={"reason": "Batal beli", "refund_confirmed": True})
    assert ret.status_code == 200, ret.text

    d_ret = (await api.get("/books/daily", params={"date": today})).json()
    assert d_ret["receivable_payments"] == 0
    assert d_ret["receivable_profit"] == 0
    assert d_ret["oil_revenue"] == 0
    assert d_ret["oil_benefit"] == 0
    assert d_ret["transfer_payments"] == 0

    books_ret = (await api.get("/books/monthly", params={"month": month})).json()
    assert books_ret["oli"] == 0
    assert books_ret["omzet"] == 0
    await assert_clean(db)


async def test_manual_oil_receivable_routes_to_oil_revenue(isolated):
    db, api, user, _ = isolated
    user["role"] = "admin"
    today = today_iso()
    due = (date.fromisoformat(today) + timedelta(days=14)).isoformat()

    res = await api.post("/receivables", json={
        "customer_name": "Bengkel Mitra Oli",
        "invoice_number": "INV-OLI-MANUAL-01",
        "amount": 150000,
        "issued_date": today,
        "due_date": due,
        "note": "Piutang oli manual",
        "category": "OIL",
    })
    assert res.status_code == 201, res.text
    ar = res.json()
    assert ar["category"] == "OIL"

    pay_res = await api.post(f"/receivables/{ar['id']}/pay", json={
        "amount": 150000,
        "payment_date": today,
        "method": "cash",
        "profit_amount": 30000,
        "request_id": f"req-{uuid.uuid4()}",
    })
    assert pay_res.status_code == 200, pay_res.text

    daily = (await api.get("/books/daily", params={"date": today})).json()
    assert daily["receivable_payments"] == 0
    assert daily["oil_revenue"] == 150000
    assert daily["oil_benefit"] == 30000
    await assert_clean(db)
