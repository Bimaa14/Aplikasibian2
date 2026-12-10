"""Tests for monthly daily_breakdown (Laporan Pendapatan <Bulan>) and CSV export."""
import pytest
from routers import books


@pytest.mark.asyncio
async def test_monthly_daily_breakdown_and_csv_sums(monkeypatch):
    events = [
        dict(date="2026-11-01", kind="cash_sale", amount=1000000, profit=200000, fee=0, category="TIRE", owner="bian"),
        dict(date="2026-11-01", kind="cash_sale", amount=300000, profit=150000, fee=150000, category="SERVICE", owner="bian"),
        dict(date="2026-11-01", kind="cash_sale", amount=250000, profit=50000, fee=0, category="OIL", owner="bian"),
        dict(date="2026-11-15", kind="credit_payment", amount=500000, profit=100000, owner="ibu"),
        dict(date="2026-11-15", kind="credit_payment", amount=120000, profit=30000, category="OIL", owner="ibu"),
        dict(date="2026-10-31", kind="cash_sale", amount=999999, profit=100000, fee=0, category="TIRE"),
    ]

    async def fake_live_events():
        return events

    async def fake_sales_report(month, **_kwargs):
        return dict(
            tax_amount=0,
            tax_base=0,
            full_tax_base=0,
            tax_summary_row_limit=0,
            tax_eligible_line_count=0,
            unassigned_tax_net=0,
        )

    async def fake_asset_snapshot():
        return (0, 0, 0, "snapshot")

    async def fake_owner_summary(month, evs):
        return []

    monkeypatch.setattr(books, "live_events", fake_live_events)
    monkeypatch.setattr(books, "sales_report", fake_sales_report)
    monkeypatch.setattr(books, "_asset_snapshot", fake_asset_snapshot)
    monkeypatch.setattr(books, "_owner_summary", fake_owner_summary)

    r = await books._monthly_data("2026-11")
    days = r["daily_breakdown"]
    assert len(days) == 30
    assert days[0]["date"] == "2026-11-01"
    assert days[-1]["date"] == "2026-11-30"

    day1 = days[0]
    assert day1["modal"] == 800000
    assert day1["laba"] == 200000
    assert day1["spooring"] == 150000
    assert day1["total"] == 1150000
    assert day1["oli"] == 250000

    day15 = days[14]
    assert day15["modal"] == 400000
    assert day15["laba"] == 100000
    assert day15["spooring"] == 0
    assert day15["total"] == 500000
    assert day15["oli"] == 120000

    assert sum(d["modal"] for d in days) == r["store"]["modal"]
    assert sum(d["laba"] for d in days) == r["store"]["laba"]
    assert sum(d["spooring"] for d in days) == r["store"]["spooring"]
    assert sum(d["total"] for d in days) == r["omzet"]
    assert sum(d["oli"] for d in days) == r["oli"]
    assert r["omzet_bruto"] == r["omzet"] + r["oli"]

    resp = await books.monthly_csv("2026-11")
    csv_text = "".join([chunk async for chunk in resp.body_iterator])
    assert "Laporan Pendapatan November 2026" in csv_text
    assert "01/11/2026,800000,200000,150000,1150000,250000" in csv_text
    assert "Total,1200000,300000,150000,1650000,370000" in csv_text
