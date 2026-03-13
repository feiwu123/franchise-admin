"""
Local database layer for franchise-admin-module.

All public functions query the database via SQLAlchemy (database.py).
Existing callers (token_api, franchise_api, orders_api) require no changes —
the function signatures are 100 % backward-compatible.
"""

import json
import time
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import text

from database import get_connection, init_db

# Make sure DB is ready on import
init_db()


# ─── Helpers ──────────────────────────────────────────────────────────

def _row_to_dict(row) -> Optional[Dict[str, Any]]:
    if row is None:
        return None
    try:
        return dict(row._mapping)
    except AttributeError:
        return dict(row)


def _rows_to_list(rows) -> List[Dict[str, Any]]:
    return [_row_to_dict(r) for r in rows]


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# ══════════════════════════════════════════════════════════════════════
#  ORIGINAL PUBLIC API  (backward-compatible signatures)
# ══════════════════════════════════════════════════════════════════════

def authenticate(user: str, password: str) -> Optional[Dict[str, Any]]:
    """Verify credentials, return login response dict or None."""
    conn = get_connection()
    row = conn.execute(
        text("SELECT * FROM franchise_admin WHERE username = :user AND password_hash = :pw"),
        {"user": user, "pw": password},
    ).fetchone()
    if row is None:
        return None
    r = dict(row._mapping)
    return {
        "code": "0",
        "msg": "ok",
        "data": {
            "token": uuid.uuid4().hex,
            "user": r["username"],
            "name": r["name"],
            "franchise_id": r["franchise_id"],
            "region": r["region"],
            "expire": r["expire_date"],
            "time": int(time.time()),
        },
    }


def get_orders(
    franchise_id: str,
    status: Optional[str] = None,
    source: Optional[str] = None,
) -> List[Dict]:
    """Return orders for a franchise, with optional status / source filters."""
    conn = get_connection()
    sql = "SELECT * FROM franchise_order WHERE franchise_id = :fid"
    params: dict = {"fid": franchise_id}
    if status:
        status_map = {
            "pending": "order_status = 0",
            "shipped": "shipping_status = 1",
            "delivered": "shipping_status = 2",
        }
        if status in status_map:
            sql += f" AND {status_map[status]}"
        else:
            sql += " AND 1=0"
    if source:
        sql += " AND source = :source"
        params["source"] = source
    sql += " ORDER BY add_time DESC"
    rows = conn.execute(text(sql), params).fetchall()
    result = []
    for row in rows:
        d = dict(row._mapping)
        d.setdefault("id", d.get("order_sn", ""))
        d.setdefault("total_price", d.get("surplus", 0))
        d.setdefault("created_at", d.get("short_order_time", ""))
        d.setdefault("updated_at", d.get("updated_at", ""))
        result.append(d)
    return result


def get_products(status: Optional[str] = None) -> List[Dict]:
    """Return all products, optionally filtered by status."""
    conn = get_connection()
    if status:
        rows = conn.execute(
            text("SELECT * FROM franchise_product WHERE status = :st ORDER BY created_at DESC"),
            {"st": status},
        ).fetchall()
    else:
        rows = conn.execute(
            text("SELECT * FROM franchise_product ORDER BY created_at DESC")
        ).fetchall()
    result = []
    for row in rows:
        d = dict(row._mapping)
        d.setdefault("id", d.get("product_id", ""))
        result.append(d)
    return result


def get_statistics(franchise_id: str) -> Dict[str, Any]:
    """Compute statistics from live data in the database."""
    conn = get_connection()

    def _scalar(sql, params=None):
        row = conn.execute(text(sql), params or {}).fetchone()
        return row[0] if row and row[0] is not None else 0

    total_orders = _scalar(
        "SELECT COUNT(*) FROM franchise_order WHERE franchise_id = :fid",
        {"fid": franchise_id},
    )
    total_revenue = round(_scalar(
        "SELECT COALESCE(SUM(surplus), 0) FROM franchise_order WHERE franchise_id = :fid",
        {"fid": franchise_id},
    ), 2)
    pending_orders = _scalar(
        "SELECT COUNT(*) FROM franchise_order WHERE franchise_id = :fid AND order_status = 0",
        {"fid": franchise_id},
    )
    shipped_orders = _scalar(
        "SELECT COUNT(*) FROM franchise_order WHERE franchise_id = :fid AND shipping_status = 1",
        {"fid": franchise_id},
    )
    delivered_orders = _scalar(
        "SELECT COUNT(*) FROM franchise_order WHERE franchise_id = :fid AND shipping_status = 2",
        {"fid": franchise_id},
    )
    total_products = _scalar(
        "SELECT COUNT(*) FROM franchise_product WHERE franchise_id = :fid",
        {"fid": franchise_id},
    )

    now = datetime.now()
    month_start = now.strftime("%Y-%m-01 00:00:00")
    month_start_ts = int(time.mktime(time.strptime(month_start, "%Y-%m-%d %H:%M:%S")))
    month_orders = _scalar(
        "SELECT COUNT(*) FROM franchise_order WHERE franchise_id = :fid AND add_time >= :ts",
        {"fid": franchise_id, "ts": month_start_ts},
    )
    month_revenue = round(_scalar(
        "SELECT COALESCE(SUM(surplus), 0) FROM franchise_order WHERE franchise_id = :fid AND add_time >= :ts",
        {"fid": franchise_id, "ts": month_start_ts},
    ), 2)

    total_recharge = round(_scalar(
        "SELECT COALESCE(SUM(total_recharge), 0) FROM franchise_customer WHERE franchise_id = :fid",
        {"fid": franchise_id},
    ), 2)

    top_customers_rows = conn.execute(
        text("""SELECT name, order_count FROM franchise_customer
           WHERE franchise_id = :fid ORDER BY order_count DESC LIMIT 5"""),
        {"fid": franchise_id},
    ).fetchall()
    top_customers = [{"name": r._mapping["name"], "order_count": r._mapping["order_count"]} for r in top_customers_rows]

    top_products_rows = conn.execute(
        text("""SELECT og.goods_name AS name,
                  SUM(og.goods_number) AS sold_count,
                  ROUND(SUM(og.goods_price * og.goods_number), 2) AS revenue
           FROM franchise_order_goods og
           JOIN franchise_order o ON og.order_id = o.order_id
           WHERE o.franchise_id = :fid
           GROUP BY og.goods_name
           ORDER BY sold_count DESC LIMIT 5"""),
        {"fid": franchise_id},
    ).fetchall()
    top_products = [
        {"name": r._mapping["name"], "sold_count": r._mapping["sold_count"], "revenue": r._mapping["revenue"]}
        for r in top_products_rows
    ]

    return {
        "total_orders": total_orders,
        "total_revenue": total_revenue,
        "pending_orders": pending_orders,
        "shipped_orders": shipped_orders,
        "delivered_orders": delivered_orders,
        "total_products": total_products,
        "month_orders": month_orders,
        "month_revenue": month_revenue,
        "total_recharge": total_recharge,
        "top_customers": top_customers,
        "top_products": top_products,
    }


def get_user_info(user: str) -> Optional[Dict[str, Any]]:
    """Return user profile (excluding password)."""
    conn = get_connection()
    row = conn.execute(
        text("SELECT * FROM franchise_admin WHERE username = :user"),
        {"user": user},
    ).fetchone()
    if row is None:
        return None
    d = dict(row._mapping)
    d.pop("password_hash", None)
    d["id"] = d.get("franchise_id", "")
    d["user"] = d.get("username", "")
    d["pass"] = ""
    d["status"] = "active" if d.get("status", 1) == 1 else "inactive"
    return d


def get_customers(franchise_id: str) -> List[Dict]:
    """Return customers belonging to a franchise."""
    conn = get_connection()
    rows = conn.execute(
        text("SELECT * FROM franchise_customer WHERE franchise_id = :fid ORDER BY created_at DESC"),
        {"fid": franchise_id},
    ).fetchall()
    result = []
    for row in rows:
        d = dict(row._mapping)
        d["id"] = d.get("customer_id", "")
        result.append(d)
    return result


def get_warehouses(franchise_id: str) -> List[Dict]:
    """Return warehouses belonging to a franchise."""
    conn = get_connection()
    rows = conn.execute(
        text("SELECT * FROM franchise_warehouse WHERE franchise_id = :fid ORDER BY created_at DESC"),
        {"fid": franchise_id},
    ).fetchall()
    result = []
    for row in rows:
        d = dict(row._mapping)
        d["id"] = d.get("warehouse_id", "")
        result.append(d)
    return result


# ══════════════════════════════════════════════════════════════════════
#  NEW PUBLIC API — Refunds
# ══════════════════════════════════════════════════════════════════════

def get_refunds(franchise_id: str, status: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    sql = "SELECT * FROM franchise_refund WHERE franchise_id = :fid"
    params: dict = {"fid": franchise_id}
    if status:
        sql += " AND status = :st"
        params["st"] = status
    sql += " ORDER BY request_time DESC"
    return _rows_to_list(conn.execute(text(sql), params).fetchall())


def get_refund(refund_id: str) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    row = conn.execute(
        text("SELECT * FROM franchise_refund WHERE refund_id = :rid"),
        {"rid": refund_id},
    ).fetchone()
    return _row_to_dict(row)


def approve_refund(refund_id: str) -> bool:
    conn = get_connection()
    now = _now_str()
    result = conn.execute(
        text("""UPDATE franchise_refund SET status = 'refunded', process_time = :now
           WHERE refund_id = :rid AND status = 'pending_refund'"""),
        {"now": now, "rid": refund_id},
    )
    conn.commit()
    return result.rowcount > 0


def reject_refund(refund_id: str, reason: str = "") -> bool:
    conn = get_connection()
    now = _now_str()
    result = conn.execute(
        text("""UPDATE franchise_refund SET status = 'rejected', reject_reason = :reason,
           process_time = :now
           WHERE refund_id = :rid AND status = 'pending_refund'"""),
        {"reason": reason, "now": now, "rid": refund_id},
    )
    conn.commit()
    return result.rowcount > 0


# ══════════════════════════════════════════════════════════════════════
#  NEW PUBLIC API — Products CRUD
# ══════════════════════════════════════════════════════════════════════

def update_product(product_id: str, data: Dict[str, Any]) -> bool:
    conn = get_connection()
    allowed = {"name", "category", "warehouse", "price", "stock", "image", "sku"}
    fields = {k: v for k, v in data.items() if k in allowed}
    if not fields:
        return False
    set_clause = ", ".join(f"{k} = :{k}" for k in fields)
    fields["updated_at"] = _now_str()
    fields["pid"] = product_id
    result = conn.execute(
        text(f"UPDATE franchise_product SET {set_clause}, updated_at = :updated_at WHERE product_id = :pid"),
        fields,
    )
    conn.commit()
    return result.rowcount > 0


def toggle_product(product_id: str) -> Optional[str]:
    """Toggle on_sale / off_sale. Returns new status or None."""
    conn = get_connection()
    row = conn.execute(
        text("SELECT status FROM franchise_product WHERE product_id = :pid"),
        {"pid": product_id},
    ).fetchone()
    if row is None:
        return None
    new_status = "off_sale" if row._mapping["status"] == "on_sale" else "on_sale"
    conn.execute(
        text("UPDATE franchise_product SET status = :st, updated_at = :now WHERE product_id = :pid"),
        {"st": new_status, "now": _now_str(), "pid": product_id},
    )
    conn.commit()
    return new_status


def delete_product(product_id: str) -> bool:
    conn = get_connection()
    result = conn.execute(
        text("DELETE FROM franchise_product WHERE product_id = :pid"),
        {"pid": product_id},
    )
    conn.commit()
    return result.rowcount > 0


def set_custom_sku(franchise_id: str, product_id: str, custom_sku: str) -> Dict[str, Any]:
    """Set custom SKU for a main-site product. Returns {ok, msg}."""
    conn = get_connection()
    row = conn.execute(
        text("SELECT source FROM franchise_product WHERE product_id = :pid AND franchise_id = :fid"),
        {"pid": product_id, "fid": franchise_id},
    ).fetchone()
    if row is None:
        return {"ok": False, "msg": "商品不存在"}
    if row._mapping["source"] != "main":
        return {"ok": False, "msg": "仅主站商品可自定义货号"}
    conflict = conn.execute(
        text("""SELECT product_id FROM franchise_product
           WHERE franchise_id = :fid AND (sku = :sku OR custom_sku = :sku) AND product_id != :pid"""),
        {"fid": franchise_id, "sku": custom_sku, "pid": product_id},
    ).fetchone()
    if conflict:
        return {"ok": False, "msg": f"货号 {custom_sku} 已被商品 {conflict._mapping['product_id']} 使用"}
    conn.execute(
        text("UPDATE franchise_product SET custom_sku = :sku, updated_at = :now WHERE product_id = :pid"),
        {"sku": custom_sku, "now": _now_str(), "pid": product_id},
    )
    conn.commit()
    return {"ok": True, "msg": "ok"}


# ══════════════════════════════════════════════════════════════════════
#  NEW PUBLIC API — Product Reviews
# ══════════════════════════════════════════════════════════════════════

def get_reviews(franchise_id: str, status: Optional[str] = None) -> List[Dict]:
    conn = get_connection()
    sql = """
        SELECT r.*, p.name, p.sku, p.category, p.price, p.image
        FROM franchise_product_review r
        LEFT JOIN franchise_product p ON r.product_id = p.product_id
        WHERE r.franchise_id = :fid
    """
    params: dict = {"fid": franchise_id}
    if status:
        sql += " AND r.status = :st"
        params["st"] = status
    sql += " ORDER BY r.submit_time DESC"
    return _rows_to_list(conn.execute(text(sql), params).fetchall())


def resubmit_review(product_id: str) -> bool:
    conn = get_connection()
    now = _now_str()
    result = conn.execute(
        text("""UPDATE franchise_product_review
           SET status = 'pending', reject_reason = '', submit_time = :now, review_time = NULL
           WHERE product_id = :pid AND status = 'rejected'"""),
        {"now": now, "pid": product_id},
    )
    conn.commit()
    return result.rowcount > 0


# ══════════════════════════════════════════════════════════════════════
#  NEW PUBLIC API — Main Products (for reference/adoption)
# ══════════════════════════════════════════════════════════════════════


def _parse_platforms(value: Any) -> List[str]:
    if isinstance(value, list):
        return [str(v).strip() for v in value if str(v).strip()]
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return []
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            return [v.strip() for v in raw.split(",") if v.strip()]
        if isinstance(parsed, list):
            return [str(v).strip() for v in parsed if str(v).strip()]
    return []


def _row_to_main_product(row) -> Dict[str, Any]:
    d = dict(row._mapping) if hasattr(row, '_mapping') else dict(row)
    platforms = _parse_platforms(d.get("platforms_json"))
    return {
        "id": d.get("product_id"),
        "product_id": d.get("product_id"),
        "name": d.get("name") or "",
        "sku": d.get("sku") or "",
        "category": d.get("category") or "",
        "price": d.get("price") or 0,
        "image": d.get("image") or "",
        "platforms": platforms,
        "created_at": d.get("created_at") or "",
        "updated_at": d.get("updated_at") or "",
    }


def get_main_products(
    franchise_id: str,
    keyword: str = "",
    platform: str = "",
    page: int = 1,
    size: int = 20,
) -> Dict[str, Any]:
    """List main-site products with adoption status for the franchise."""
    conn = get_connection()
    adopted_rows = conn.execute(
        text("SELECT main_product_id FROM franchise_product WHERE franchise_id = :fid AND source = 'main'"),
        {"fid": franchise_id},
    ).fetchall()
    adopted_ids = {r._mapping["main_product_id"] for r in adopted_rows if r._mapping["main_product_id"]}

    rows = conn.execute(
        text("SELECT * FROM main_product ORDER BY updated_at DESC, id DESC")
    ).fetchall()
    items = [_row_to_main_product(r) for r in rows]

    if keyword:
        kw = keyword.lower()
        items = [
            p for p in items
            if kw in str(p.get("name") or "").lower() or kw in str(p.get("sku") or "").lower()
        ]
    if platform:
        pl = platform.strip().lower()
        items = [
            p for p in items
            if pl in [v.lower() for v in (p.get("platforms") or [])]
        ]

    total = len(items)
    page = max(1, int(page or 1))
    size = max(1, int(size or 20))
    start = (page - 1) * size
    page_items = items[start:start + size]
    for p in page_items:
        p["used"] = p.get("id") in adopted_ids
    return {"list": page_items, "total": total}


def get_adopted_main_product_ids(franchise_id: str) -> set[str]:
    """Return main_product_id values already adopted by the franchise."""
    conn = get_connection()
    rows = conn.execute(
        text("SELECT main_product_id FROM franchise_product WHERE franchise_id = :fid AND source = 'main'"),
        {"fid": franchise_id},
    ).fetchall()
    return {str(r._mapping["main_product_id"]) for r in rows if r._mapping.get("main_product_id")}


def adopt_product(franchise_id: str, product_id: str) -> Dict[str, Any]:
    """Add a main-site product to the franchise's product list."""
    conn = get_connection()
    existing = conn.execute(
        text("SELECT product_id FROM franchise_product WHERE franchise_id = :fid AND main_product_id = :mpid"),
        {"fid": franchise_id, "mpid": product_id},
    ).fetchone()
    if existing:
        return {"ok": False, "msg": "该商品已引用"}

    row = conn.execute(
        text("SELECT * FROM main_product WHERE product_id = :pid"),
        {"pid": product_id},
    ).fetchone()
    if not row:
        return {"ok": False, "msg": "主站商品不存在"}
    product = dict(row._mapping)
    new_pid = f"P-{uuid.uuid4().hex[:8].upper()}"
    conn.execute(
        text("""INSERT INTO franchise_product
            (product_id, franchise_id, sku, name, category, price, image,
             source, status, main_product_id, created_at)
           VALUES (:pid, :fid, :sku, :name, :cat, :price, :img,
                   'main', 'on_sale', :mpid, :now)"""),
        {
            "pid": new_pid, "fid": franchise_id,
            "sku": product.get("sku") or "", "name": product.get("name") or "",
            "cat": product.get("category") or "", "price": product.get("price") or 0,
            "img": product.get("image") or "",
            "mpid": product_id, "now": _now_str(),
        },
    )
    conn.commit()
    return {"ok": True, "msg": "ok", "product_id": new_pid}


def remove_product_ref(franchise_id: str, main_product_id: str) -> bool:
    """Remove a main-site product reference."""
    conn = get_connection()
    result = conn.execute(
        text("DELETE FROM franchise_product WHERE franchise_id = :fid AND main_product_id = :mpid AND source = 'main'"),
        {"fid": franchise_id, "mpid": main_product_id},
    )
    conn.commit()
    return result.rowcount > 0


# ══════════════════════════════════════════════════════════════════════
#  NEW PUBLIC API — Customer management
# ══════════════════════════════════════════════════════════════════════

def get_customer_detail(customer_id: str) -> Optional[Dict[str, Any]]:
    """Return customer info + recent transactions."""
    conn = get_connection()
    row = conn.execute(
        text("SELECT * FROM franchise_customer WHERE customer_id = :cid"),
        {"cid": customer_id},
    ).fetchone()
    if row is None:
        return None
    d = dict(row._mapping)
    d["id"] = d.get("customer_id", "")
    txn_rows = conn.execute(
        text("""SELECT * FROM franchise_customer_transaction
           WHERE customer_id = :cid ORDER BY created_at DESC LIMIT 50"""),
        {"cid": customer_id},
    ).fetchall()
    d["transactions"] = []
    for t in txn_rows:
        td = dict(t._mapping)
        td["time"] = td.pop("created_at", "")
        td["desc"] = td.pop("description", "")
        d["transactions"].append(td)
    return d


def adjust_balance(
    customer_id: str, amount: float, reason: str = "", operator: str = ""
) -> Dict[str, Any]:
    """Adjust customer balance. Positive = recharge, negative = deduct."""
    conn = get_connection()
    row = conn.execute(
        text("SELECT * FROM franchise_customer WHERE customer_id = :cid"),
        {"cid": customer_id},
    ).fetchone()
    if row is None:
        return {"ok": False, "msg": "客户不存在"}

    new_balance = round(row._mapping["balance"] + amount, 2)
    if new_balance < 0:
        return {"ok": False, "msg": "余额不足"}

    txn_type = "recharge" if amount > 0 else "deduct"
    desc = reason or ("余额充值" if amount > 0 else "人工扣款")

    conn.execute(
        text("UPDATE franchise_customer SET balance = :bal WHERE customer_id = :cid"),
        {"bal": new_balance, "cid": customer_id},
    )
    conn.execute(
        text("""INSERT INTO franchise_customer_transaction
            (customer_id, type, amount, balance_after, description, operator, created_at)
           VALUES (:cid, :typ, :amt, :bal, :desc, :op, :now)"""),
        {
            "cid": customer_id, "typ": txn_type, "amt": amount,
            "bal": new_balance, "desc": desc, "op": operator, "now": _now_str(),
        },
    )
    conn.commit()
    return {"ok": True, "msg": "ok", "new_balance": new_balance}
