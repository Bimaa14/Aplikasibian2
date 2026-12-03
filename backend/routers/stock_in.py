"""Pembelian tunai/tempo: stok naik, modal diperbarui; tempo membuat hutang."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pymongo.errors import DuplicateKeyError

from lib.auth import require_user
from lib.db import db
from lib.dates import today_iso
from lib.debts import hydrate
from lib.financial_operations import FinancialOperation, financial_lock
from models.finance import AccountsPayable
from models.stock_in import StockIn, StockInCreate, StockInItem, StockInReturnInput, StockInUpdatePayment

router = APIRouter(prefix="/stock-in", tags=["stock-in"], dependencies=[Depends(require_user)])


def _norm_dt(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _to_model(doc: dict) -> StockIn:
    d = {k: v for k, v in doc.items() if k != "_id"}
    d["date"] = _norm_dt(d["date"])
    return StockIn(**d)


def _resolve_due(payment_method: str, base_date_str: str, due_date_str: Optional[str], credit_term_days: Optional[int]):
    if payment_method != "credit":
        return None, None
    if credit_term_days is not None:
        try:
            base_dt = date.fromisoformat(base_date_str)
        except ValueError:
            raise HTTPException(status_code=400, detail="Format tanggal faktur harus YYYY-MM-DD")
        return (base_dt + timedelta(days=credit_term_days)).isoformat(), credit_term_days
    if not due_date_str:
        raise HTTPException(422, "Tenor atau jatuh tempo wajib diisi untuk pembelian tempo")
    try:
        return date.fromisoformat(due_date_str).isoformat(), None
    except ValueError:
        raise HTTPException(status_code=400, detail="Format jatuh tempo harus YYYY-MM-DD")


@router.get("", response_model=List[StockIn])
async def list_stock_in():
    docs = await db.stock_in.find({}, {"_id": 0}).sort("date", -1).to_list(200)
    return [_to_model(d) for d in docs]


@router.post("", response_model=StockIn, status_code=201)
async def create_stock_in(body: StockInCreate):
    async with financial_lock:
        async with FinancialOperation("stock_in") as operation:
            return await _create_stock_in(body, operation)


async def _create_stock_in(body: StockInCreate, operation: FinancialOperation):
    supplier = await db.suppliers.find_one({"id": body.supplier_id}, {"_id": 0})
    if not supplier:
        raise HTTPException(status_code=404, detail="Distributor tidak ditemukan")

    date_key = today_iso()
    inv_date = body.invoice_date.isoformat() if body.invoice_date else date_key
    due, term_days = _resolve_due(body.payment_method, inv_date, body.due_date, body.credit_term_days)

    product_ids = list(dict.fromkeys(item.product_id for item in body.items))
    products = await db.products.find({"id": {"$in": product_ids}, "active": {"$ne": False}}, {"_id": 0}).to_list(None)
    by_id = {p["id"]: p for p in products}
    if len(by_id) != len(product_ids):
        raise HTTPException(status_code=400, detail="Ada produk yang tidak ditemukan")
    for pid, p in by_id.items():
        if p["type"] != "barang":
            raise HTTPException(status_code=400, detail=f"{p['name']} adalah jasa dan tidak punya stok")

    items: List[StockInItem] = []
    total = Decimal(0)
    movements = {}
    for line in body.items:
        pid = line.product_id
        p = by_id[pid]
        qty, cost = line.qty, line.cost_price
        subtotal = Decimal(str(cost)) * qty
        total += subtotal
        previous = movements.get(pid, {"qty": 0})
        stock_before = int(p.get("stock", 0)) + previous['qty']
        movements[pid] = {"qty": previous['qty'] + qty, "cost_price": cost}
        items.append(
            StockInItem(
                owner=p.get("owner"), tax=p.get("tax"), category=p.get("category"),
                product_id=pid,
                product_name=p["name"],
                sku=p["sku"],
                qty=qty,
                cost_price=cost,
                subtotal=float(subtotal),
                stock_before=stock_before,
                stock_after=stock_before + qty,
            )
        )

    total_amount = float(total)
    if total_amount <= 0:
        raise HTTPException(422, "Total pembelian harus lebih dari nol")

    now = datetime.now(timezone.utc)
    yymmdd = date_key.replace("-", "")[2:]
    base_seq = await db.stock_in.count_documents({"date_key": date_key})

    record = StockIn(
        payment_method=body.payment_method,
        invoice_date=inv_date,
        reference="",
        date=now,
        date_key=date_key,
        supplier_id=body.supplier_id,
        supplier_name=supplier["name"],
        invoice_number=body.invoice_number.strip(),
        due_date=due,
        credit_term_days=term_days,
        total_amount=total_amount,
        note=body.note.strip(),
        items=items,
    )
    doc = record.model_dump()
    payable = None
    if body.payment_method == 'credit':
        payable = AccountsPayable(
            supplier_id=body.supplier_id, supplier_name=supplier["name"],
            invoice_number=record.invoice_number, amount=total_amount,
            remaining=total_amount, issued_date=inv_date, due_date=due,
            note=record.note,
        )
        record.payable_id = payable.id
        doc["payable_id"] = payable.id
    for attempt in range(5):
        record.reference = f"SM-{yymmdd}-{base_seq + 1 + attempt:04d}"
        doc["reference"] = record.reference
        try:
            await operation.insert("stock_in", doc)
            break
        except DuplicateKeyError:
            continue
    else:
        raise HTTPException(status_code=500, detail="Gagal membuat nomor referensi stok masuk")

    for pid, movement in movements.items():
        await operation.update(
            "products", pid,
            {"$inc": {"stock": movement['qty']}, "$set": {"cost_price": movement['cost_price']}},
            condition={"type": "barang"},
        )

    if payable is not None:
        await operation.insert("accounts_payable", payable.model_dump())

    return record


@router.put("/{stock_in_id}/payment", response_model=StockIn)
async def update_stock_in_payment(stock_in_id: str, body: StockInUpdatePayment):
    async with financial_lock:
        async with FinancialOperation("stock_in_edit") as operation:
            return await _update_stock_in_payment(stock_in_id, body, operation)


async def _update_stock_in_payment(stock_in_id: str, body: StockInUpdatePayment, operation: FinancialOperation):
    doc = await db.stock_in.find_one({"id": stock_in_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Catatan stok masuk tidak ditemukan")
    if doc.get("import_source"):
        raise HTTPException(status_code=409, detail="Riwayat impor tidak dapat diubah metode pembayarannya")
    if doc.get("status") == "returned":
        raise HTTPException(status_code=409, detail="Pembelian yang sudah diretur tidak dapat diubah")

    inv_date = body.invoice_date.isoformat() if body.invoice_date else (doc.get("invoice_date") or doc["date_key"])
    inv_num = body.invoice_number.strip() if body.invoice_number is not None else doc["invoice_number"]
    note = body.note.strip() if body.note is not None else doc.get("note", "")
    due, term_days = _resolve_due(body.payment_method, inv_date, body.due_date, body.credit_term_days)

    old_method = doc.get("payment_method", "credit")
    payable_id = doc.get("payable_id")
    existing_payable = await db.accounts_payable.find_one({"id": payable_id}, {"_id": 0}) if payable_id else None

    if old_method == "cash" and body.payment_method == "credit":
        payable = AccountsPayable(
            supplier_id=doc["supplier_id"],
            supplier_name=doc["supplier_name"],
            invoice_number=inv_num,
            amount=doc["total_amount"],
            remaining=doc["total_amount"],
            issued_date=inv_date,
            due_date=due,
            note=note,
        )
        await operation.insert("accounts_payable", payable.model_dump())
        payable_id = payable.id
    elif old_method == "credit" and body.payment_method == "cash":
        if existing_payable:
            hydrated = hydrate(existing_payable)
            if hydrated["paid_amount"] > 0 or hydrated.get("payments"):
                raise HTTPException(
                    status_code=409,
                    detail="Pembelian tempo sudah memiliki catatan pembayaran hutang dan tidak dapat diubah ke tunai",
                )
            if existing_payable.get("status") != "void":
                await operation.update(
                    "accounts_payable",
                    existing_payable["id"],
                    {"$set": {"status": "void", "remaining": 0, "note": "Dialihkan ke pembelian tunai"}, "$inc": {"version": 1}},
                )
        payable_id = None
    elif body.payment_method == "credit":
        if existing_payable and existing_payable.get("status") != "void":
            await operation.update(
                "accounts_payable",
                existing_payable["id"],
                {
                    "$set": {
                        "due_date": due,
                        "invoice_number": inv_num,
                        "issued_date": inv_date,
                        "note": note,
                    },
                    "$inc": {"version": 1},
                },
            )
        elif not existing_payable:
            payable = AccountsPayable(
                supplier_id=doc["supplier_id"],
                supplier_name=doc["supplier_name"],
                invoice_number=inv_num,
                amount=doc["total_amount"],
                remaining=doc["total_amount"],
                issued_date=inv_date,
                due_date=due,
                note=note,
            )
            await operation.insert("accounts_payable", payable.model_dump())
            payable_id = payable.id

    updates = {
        "payment_method": body.payment_method,
        "due_date": due,
        "credit_term_days": term_days,
        "invoice_date": inv_date,
        "invoice_number": inv_num,
        "note": note,
        "payable_id": payable_id,
    }
    await operation.update("stock_in", stock_in_id, {"$set": updates})
    doc.update(updates)
    return _to_model(doc)


@router.post("/{stock_in_id}/return", response_model=StockIn)
async def return_stock_in(stock_in_id: str, body: Optional[StockInReturnInput] = None):
    async with financial_lock:
        async with FinancialOperation("stock_in_return") as operation:
            return await _return_stock_in(stock_in_id, body or StockInReturnInput(), operation)


async def _return_stock_in(stock_in_id: str, body: StockInReturnInput, operation: FinancialOperation):
    doc = await db.stock_in.find_one({"id": stock_in_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=404, detail="Catatan stok masuk tidak ditemukan")
    if doc.get("import_source"):
        raise HTTPException(status_code=409, detail="Riwayat impor tidak dapat diretur otomatis")
    if doc.get("status") == "returned":
        raise HTTPException(status_code=400, detail="Pembelian ini sudah diretur sebelumnya")

    payable_id = doc.get("payable_id")
    debt = await db.accounts_payable.find_one({"id": payable_id}, {"_id": 0}) if payable_id else None
    refund = hydrate(debt)["paid_amount"] if debt else (float(doc["total_amount"]) if doc.get("payment_method") == "cash" else 0.0)
    if refund > 0 and not body.refund_confirmed:
        raise HTTPException(
            status_code=422,
            detail=f"Konfirmasikan pengembalian dana Rp {refund:,.0f} dari distributor sebelum retur pembelian",
        )

    quantities = {}
    for item in doc.get("items", []):
        pid = item["product_id"]
        quantities[pid] = quantities.get(pid, 0) + int(item["qty"])

    for pid, qty in quantities.items():
        product_doc = await db.products.find_one({"id": pid}, {"_id": 0, "name": 1, "stock": 1})
        if not product_doc or int(product_doc.get("stock", 0)) < qty:
            name = product_doc.get("name", pid) if product_doc else pid
            raise HTTPException(
                status_code=409,
                detail=f"Stok {name} tidak mencukupi untuk retur pembelian (sebagian sudah terjual)",
            )
        await operation.update(
            "products",
            pid,
            {"$inc": {"stock": -qty}},
            condition={"stock": {"$gte": qty}, "type": "barang"},
        )

    ret_date = today_iso()
    updates = {
        "status": "returned",
        "returned_at": datetime.now(timezone.utc),
        "return_date": ret_date,
        "return_reason": body.reason.strip(),
        "refund_amount": refund,
    }
    await operation.update("stock_in", stock_in_id, {"$set": updates}, condition={"status": {"$ne": "returned"}})

    if debt and debt.get("status") != "void":
        await operation.update(
            "accounts_payable",
            debt["id"],
            {"$set": {"status": "void", "remaining": 0, "return_date": ret_date, "refund_amount": refund}, "$inc": {"version": 1}},
        )

    doc.update(updates)
    return _to_model(doc)
