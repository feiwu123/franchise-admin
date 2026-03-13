from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from flask import Blueprint, jsonify, request
from sqlalchemy import text

from database import get_connection
from db import get_user_info

orders_bp = Blueprint("orders", __name__)


def _payload() -> Dict[str, Any]:
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form.to_dict() or {}


def _get_param(payload: Dict[str, Any], key: str) -> str:
    return str((payload or {}).get(key) or "").strip()


def _resolve_franchise_id(user: str) -> Optional[str]:
    info = get_user_info(user)
    if not info:
        return None
    return str(info.get("id") or "").strip() or None


def _money(value: Any) -> str:
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return "0.00"


def _format_time(value: Any) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    try:
        ts = int(value)
    except (TypeError, ValueError):
        return ""
    try:
        return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")
    except (OverflowError, OSError):
        return ""


def _parse_merge_time(raw: Any) -> int:
    if raw is None:
        return 0
    if isinstance(raw, (int, float)):
        return int(raw)
    t = str(raw).strip()
    if not t:
        return 0
    try:
        return int(float(t))
    except ValueError:
        return 0


def _parse_order_sns(text_val: str) -> List[str]:
    return [s.strip() for s in str(text_val or "").split(",") if s.strip()]


def _fetch_goods_map(conn, order_ids: List[str]) -> Dict[str, List[Dict[str, Any]]]:
    if not order_ids:
        return {}
    # Build dynamic IN clause with named params
    param_names = [f"oid_{i}" for i in range(len(order_ids))]
    placeholders = ", ".join(f":{n}" for n in param_names)
    params = {n: v for n, v in zip(param_names, order_ids)}
    rows = conn.execute(
        text(f"""SELECT og.*, s.name AS supplier_name
            FROM franchise_order_goods og
            LEFT JOIN supplier s ON og.supplier_id = s.id
            WHERE og.order_id IN ({placeholders})
            ORDER BY og.id ASC"""),
        params,
    ).fetchall()
    goods_map: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        r = dict(row._mapping)
        order_id = str(r.get("order_id") or "").strip()
        if not order_id:
            continue
        img = str(r.get("goods_img") or "").strip()
        item = {
            "goods_name": r.get("goods_name") or "",
            "goods_sn": r.get("goods_sn") or "",
            "goods_number": r.get("goods_number") or 0,
            "goods_price": r.get("goods_price") or 0,
            "goods_image": img,
            "goods_thumb": img,
            "ali_seller_sn": r.get("ali_seller_sn") or "",
            "supplier_name": r.get("supplier_name") or "",
            "url": "",
        }
        goods_map.setdefault(order_id, []).append(item)
    return goods_map


def _fetch_extras_map(conn, order_sns: List[str]) -> Dict[str, Dict[str, Any]]:
    if not order_sns:
        return {}
    param_names = [f"sn_{i}" for i in range(len(order_sns))]
    placeholders = ", ".join(f":{n}" for n in param_names)
    params = {n: v for n, v in zip(param_names, order_sns)}
    rows = conn.execute(
        text(f"SELECT * FROM franchise_order_extra WHERE order_sn IN ({placeholders})"),
        params,
    ).fetchall()
    return {str(r._mapping["order_sn"]): dict(r._mapping) for r in rows}


def _build_order_record(row: Dict[str, Any], goods_list: List[Dict[str, Any]], extra: Dict[str, Any] | None) -> Dict[str, Any]:
    record = dict(row or {})
    supplier_name = str(record.get("supplier_name") or record.get("supplier") or "").strip()
    if supplier_name:
        record["supplier_name"] = supplier_name
        record["supplier"] = supplier_name
    short_time = str(record.get("short_order_time") or "").strip()
    if not short_time:
        short_time = _format_time(record.get("add_time"))
    record["short_order_time"] = short_time
    record["add_time"] = short_time
    record["formated_add_time"] = short_time

    goods_amount = float(record.get("goods_amount") or 0)
    surplus = float(record.get("surplus") or 0)
    record["formated_goods_amount"] = _money(goods_amount)
    record["formated_surplus"] = _money(surplus)

    order_amount = record.get("order_amount")
    if order_amount is None or str(order_amount).strip() == "":
        order_amount = surplus if surplus else goods_amount
    record["order_amount"] = order_amount
    record["formated_order_amount"] = _money(order_amount)

    operation_fee = record.get("operation_fee")
    if operation_fee is None or str(operation_fee).strip() == "":
        operation_fee = max(round(surplus - goods_amount, 2), 0)
    record["operation_fee"] = operation_fee
    record["formated_operation_fee"] = _money(operation_fee)

    merge_raw = record.get("merge_time")
    if merge_raw is None or merge_raw == "":
        merge_raw = record.get("merge_order")
    record["merge_time"] = _parse_merge_time(merge_raw)

    record["goods_list"] = goods_list or []
    if not record.get("product_name") and record["goods_list"]:
        names = [g.get("goods_name") for g in record["goods_list"] if g.get("goods_name")]
        record["product_name"] = " + ".join(names)
    if not record.get("quantity") and record["goods_list"]:
        record["quantity"] = sum(int(g.get("goods_number") or 0) for g in record["goods_list"])

    record.setdefault("filePath", "")
    record.setdefault("remark", "")

    if extra:
        record["invoice_url"] = extra.get("invoice_url") or ""
        record["label_url"] = extra.get("label_url") or ""
        record["picking_url"] = extra.get("picking_url") or ""
        record["settlement_url"] = extra.get("settlement_url") or ""
        record["print_all_url"] = extra.get("print_all_url") or ""
        record["regenerate_url"] = extra.get("regenerate_url") or ""
        record["alibaba_pay_url"] = extra.get("alibaba_pay_url") or ""
        record["alibaba_file_url"] = extra.get("alibaba_file_url") or ""
        record["order_file_url"] = extra.get("order_file_url") or ""
        record["filePath"] = extra.get("label_url") or extra.get("invoice_url") or extra.get("order_file_url") or ""
        record["remark"] = extra.get("order_file_url") or ""
        if not record.get("pay_url"):
            record["pay_url"] = extra.get("alibaba_pay_url") or ""
    return record


def _load_orders(franchise_id: str) -> List[Dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute(
        text("""SELECT o.*, s.name AS supplier_name
           FROM franchise_order o
           LEFT JOIN supplier s ON o.supplier_id = s.id
           WHERE o.franchise_id = :fid ORDER BY o.add_time DESC"""),
        {"fid": franchise_id},
    ).fetchall()
    orders = [dict(r._mapping) for r in rows]
    order_ids = [str(o.get("order_id") or "").strip() for o in orders if str(o.get("order_id") or "").strip()]
    order_sns = [str(o.get("order_sn") or "").strip() for o in orders if str(o.get("order_sn") or "").strip()]
    goods_map = _fetch_goods_map(conn, order_ids)
    extras_map = _fetch_extras_map(conn, order_sns)
    result = []
    for o in orders:
        oid = str(o.get("order_id") or "").strip()
        sn = str(o.get("order_sn") or "").strip()
        result.append(_build_order_record(o, goods_map.get(oid, []), extras_map.get(sn)))
    return result


def _fetch_single_order(franchise_id: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    conn = get_connection()
    order_id = _get_param(payload, "order_id")
    order_sn = _get_param(payload, "order_sn")
    ali_order_sn = (
        _get_param(payload, "ali_order_sn")
        or _get_param(payload, "alibaba_order_sn")
        or _get_param(payload, "alibaba_order_no")
    )

    row = None
    if order_id:
        row = conn.execute(
            text("""SELECT o.*, s.name AS supplier_name
               FROM franchise_order o
               LEFT JOIN supplier s ON o.supplier_id = s.id
               WHERE o.franchise_id = :fid AND o.order_id = :oid LIMIT 1"""),
            {"fid": franchise_id, "oid": order_id},
        ).fetchone()
    if row is None and order_sn:
        row = conn.execute(
            text("""SELECT o.*, s.name AS supplier_name
               FROM franchise_order o
               LEFT JOIN supplier s ON o.supplier_id = s.id
               WHERE o.franchise_id = :fid AND o.order_sn = :sn LIMIT 1"""),
            {"fid": franchise_id, "sn": order_sn},
        ).fetchone()
    if row is None and ali_order_sn:
        row = conn.execute(
            text("""SELECT o.*, s.name AS supplier_name
               FROM franchise_order o
               LEFT JOIN supplier s ON o.supplier_id = s.id
               WHERE o.franchise_id = :fid AND o.ali_order_sn = :asn LIMIT 1"""),
            {"fid": franchise_id, "asn": ali_order_sn},
        ).fetchone()
    if row is None:
        return None

    order = dict(row._mapping)
    oid = str(order.get("order_id") or "").strip()
    sn = str(order.get("order_sn") or "").strip()
    goods_map = _fetch_goods_map(conn, [oid] if oid else [])
    extras_map = _fetch_extras_map(conn, [sn] if sn else [])
    return _build_order_record(order, goods_map.get(oid, []), extras_map.get(sn))


def _matches_keywords(order: Dict[str, Any], keywords: str) -> bool:
    if not keywords:
        return True
    needle = keywords.lower()
    haystack = [
        order.get("order_id"),
        order.get("order_sn"),
        order.get("customer_name"),
        order.get("product_name"),
        order.get("invoice_no"),
        order.get("ali_order_sn"),
    ]
    goods_list = order.get("goods_list") or []
    haystack.extend(g.get("goods_name") for g in goods_list)
    haystack.extend(g.get("goods_sn") for g in goods_list)
    return any(needle in str(value or "").lower() for value in haystack)


def _matches_merge(order: Dict[str, Any], merge: str) -> bool:
    if not merge or merge == "0":
        return True
    merged = bool(order.get("merge_time"))
    if merge == "1":
        return merged
    if merge == "2":
        return not merged
    return True


def _matches_composite_status(order: Dict[str, Any], code: str) -> bool:
    if not code or code == "1213":
        return True
    order_status = str(order.get("order_status") or "")
    shipping_status = str(order.get("shipping_status") or "")
    pay_status = str(order.get("pay_status") or "")
    third_status = str(order.get("third_order_status") or "")

    if code == "100":
        return pay_status == "0"
    if code in {"101", "1"}:
        return shipping_status == "0" and pay_status in {"1", "2"} and order_status == "1"
    if code == "102":
        return shipping_status == "2" or third_status == "5"
    if code in {"2", "4"}:
        return pay_status == "4" or order_status == "4"
    if code == "6":
        return third_status in {"41", "6"}
    return code in {order_status, shipping_status, pay_status, third_status}


def _matches_alibaba_status(order: Dict[str, Any], alibaba_status: str) -> bool:
    if not alibaba_status:
        return True
    return str(order.get("alibaba_order_status") or "").lower() == alibaba_status.lower()


def _resolve_order_sn(conn, franchise_id: str, payload: Dict[str, Any]) -> str:
    order_sn = _get_param(payload, "order_sn")
    if order_sn:
        return order_sn
    order_id = _get_param(payload, "order_id")
    if not order_id:
        return ""
    row = conn.execute(
        text("SELECT order_sn FROM franchise_order WHERE franchise_id = :fid AND order_id = :oid"),
        {"fid": franchise_id, "oid": order_id},
    ).fetchone()
    return str(row._mapping["order_sn"] if row else "").strip()


def _pick_batch_url(extras: Dict[str, Dict[str, Any]], field: str) -> str:
    urls = [str(e.get(field) or "").strip() for e in extras.values() if str(e.get(field) or "").strip()]
    if not urls:
        return ""
    uniq = {u for u in urls if u}
    if len(uniq) == 1:
        return uniq.pop()
    if len(urls) == 1:
        return urls[0]
    return ""


@orders_bp.post("/api/orders/lists")
def orders_lists():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    keywords = _get_param(payload, "keywords")
    merge = _get_param(payload, "merge")
    composite_status = _get_param(payload, "composite_status")
    alibaba_status = _get_param(payload, "alibaba_status")
    page = max(1, int(_get_param(payload, "page") or 1))
    size = max(1, min(200, int(_get_param(payload, "size") or 15)))

    orders = _load_orders(franchise_id)
    orders = [o for o in orders if _matches_keywords(o, keywords)]
    orders = [o for o in orders if _matches_merge(o, merge)]
    orders = [o for o in orders if _matches_composite_status(o, composite_status)]
    orders = [o for o in orders if _matches_alibaba_status(o, alibaba_status)]

    total = len(orders)
    start = (page - 1) * size
    end = start + size
    return jsonify({"code": "0", "msg": "ok", "data": {"num": total, "list": orders[start:end]}}), 200


@orders_bp.post("/api/orders/info")
def orders_info():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    order = _fetch_single_order(franchise_id, payload)
    if not order:
        return jsonify({"code": "1", "msg": "order not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": order}), 200


@orders_bp.post("/api/orders/alibabaInfo")
def orders_alibaba_info():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    order = _fetch_single_order(franchise_id, payload)
    if not order:
        return jsonify({"code": "1", "msg": "order not found", "data": {}}), 200

    goods_list = order.get("goods_list") or []
    products = []
    for item in goods_list:
        products.append(
            {
                "model_number": item.get("goods_sn"),
                "name": item.get("goods_name"),
                "product_image": item.get("goods_image"),
                "quantity": item.get("goods_number"),
                "unit": "pcs",
                "unit_price": {"amount": item.get("goods_price")},
            }
        )

    detail = {
        "trade_id": order.get("ali_order_sn") or order.get("order_sn") or "-",
        "trade_status": order.get("alibaba_order_status") or "",
        "format_date": order.get("short_order_time") or "",
        "buyer_full_name": order.get("customer_name") or "",
        "seller_full_name": order.get("supplier_name") or order.get("supplier") or "",
        "order_products": products,
        "product_total_amount": order.get("goods_amount") or 0,
        "shipment_fee": {"amount": order.get("operation_fee") or 0},
        "total_amount": order.get("surplus") or 0,
        "pay_url": order.get("pay_url") or order.get("alibaba_pay_url") or "",
        "remark": order.get("alibaba_file_url") or order.get("order_file_url") or "",
    }
    return jsonify({"code": "0", "msg": "ok", "data": detail}), 200


@orders_bp.post("/api/orders/regenerate")
def orders_regenerate():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    conn = get_connection()
    order_sn = _resolve_order_sn(conn, franchise_id, payload)
    if not order_sn:
        return jsonify({"code": "1", "msg": "missing order_sn", "data": {}}), 200
    extra = _fetch_extras_map(conn, [order_sn]).get(order_sn, {})
    url = str(extra.get("regenerate_url") or "").strip()
    if not url:
        return jsonify({"code": "1", "msg": "regenerate file not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {"url": url}}), 200


@orders_bp.post("/api/orders/invoiceView")
def orders_invoice_view():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    conn = get_connection()
    order_sn = _resolve_order_sn(conn, franchise_id, payload)
    if not order_sn:
        return jsonify({"code": "1", "msg": "missing order_sn", "data": {}}), 200
    extra = _fetch_extras_map(conn, [order_sn]).get(order_sn, {})
    url = (
        str(extra.get("label_url") or "").strip()
        or str(extra.get("invoice_url") or "").strip()
        or str(extra.get("order_file_url") or "").strip()
    )
    if not url:
        return jsonify({"code": "1", "msg": "invoice file not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {"url": url}}), 200


@orders_bp.post("/api/orders/print_all_pdf")
def orders_print_all_pdf():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    order_sns = _parse_order_sns(_get_param(payload, "order_sn"))
    if not order_sns:
        return jsonify({"code": "1", "msg": "missing order_sn", "data": {}}), 200

    conn = get_connection()
    extras = _fetch_extras_map(conn, order_sns)
    url = _pick_batch_url(extras, "print_all_url")
    if not url:
        return jsonify({"code": "1", "msg": "print file not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {"url": url}}), 200


@orders_bp.post("/api/orders/export_picking")
def orders_export_picking():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    order_sns = _parse_order_sns(_get_param(payload, "order_sn"))
    if not order_sns:
        return jsonify({"code": "1", "msg": "missing order_sn", "data": {}}), 200

    conn = get_connection()
    extras = _fetch_extras_map(conn, order_sns)
    url = _pick_batch_url(extras, "picking_url")
    if not url:
        return jsonify({"code": "1", "msg": "picking file not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {"url": url}}), 200


@orders_bp.post("/api/orders/export_settlement")
def orders_export_settlement():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    order_sns = _parse_order_sns(_get_param(payload, "order_sn"))
    if not order_sns:
        return jsonify({"code": "1", "msg": "missing order_sn", "data": {}}), 200

    conn = get_connection()
    extras = _fetch_extras_map(conn, order_sns)
    url = _pick_batch_url(extras, "settlement_url")
    if not url:
        return jsonify({"code": "1", "msg": "settlement file not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {"url": url}}), 200


@orders_bp.post("/api/orders/alibaba_all_pay")
def orders_alibaba_all_pay():
    payload = _payload()
    user = _get_param(payload, "user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200

    franchise_id = _resolve_franchise_id(user)
    if not franchise_id:
        return jsonify({"code": "1", "msg": "invalid user", "data": {}}), 200

    order_sns = _parse_order_sns(_get_param(payload, "order_sn"))
    if not order_sns:
        return jsonify({"code": "1", "msg": "missing order_sn", "data": {}}), 200

    conn = get_connection()
    extras = _fetch_extras_map(conn, order_sns)
    url = _pick_batch_url(extras, "alibaba_pay_url")
    if not url:
        return jsonify({"code": "1", "msg": "pay url not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {"pay_url": url}}), 200
