"""
Franchise admin API routes.

All endpoints use the local SQLite database via db.py.
"""

import logging
from concurrent.futures import ThreadPoolExecutor, as_completed

from flask import Blueprint, jsonify, request

from db import (
    get_orders, get_products, get_statistics, get_user_info,
    get_customers, get_warehouses,
    # ─── Refunds ───
    get_refunds, get_refund, approve_refund, reject_refund,
    # ─── Products CRUD ───
    update_product, toggle_product, delete_product, set_custom_sku,
    # ─── Reviews ───
    get_reviews, resubmit_review,
    # ─── Main products ───
    get_main_products, adopt_product, remove_product_ref, get_adopted_main_product_ids,
    # ─── Customer detail ───
    get_customer_detail, adjust_balance,
)
from upstream import post_topm_public

franchise_bp = Blueprint("franchise", __name__)
logger = logging.getLogger(__name__)


# ─── Helpers ──────────────────────────────────────────────────────────

def _get_param(key: str) -> str:
    """Extract a parameter from JSON body or form data."""
    if request.is_json:
        payload = request.get_json(silent=True) or {}
    else:
        payload = request.form.to_dict() or {}
    return (payload.get(key) or "").strip()


def _get_payload() -> dict:
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form.to_dict() or {}


def _get_franchise_id(user: str):
    """Resolve franchise_id from user account."""
    user_info = get_user_info(user)
    if not user_info:
        return None, jsonify({"code": "1", "msg": "user not found", "data": {}}), 200
    return user_info["id"], None, None


# ═════════════════════════════════════════════════════════════════════
#  ORIGINAL ROUTES (backward-compatible)
# ═════════════════════════════════════════════════════════════════════

# ─── Dashboard Statistics ─────────────────────────────────────────────

@franchise_bp.post("/api/franchise/statistics")
def statistics():
    user = _get_param("user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    stats = get_statistics(fid)
    return jsonify({"code": "0", "msg": "ok", "data": stats}), 200


# ─── Orders ───────────────────────────────────────────────────────────

@franchise_bp.post("/api/franchise/orders")
def orders():
    user = _get_param("user")
    status = _get_param("status") or None
    source = _get_param("source") or None
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    order_list = get_orders(fid, status=status, source=source)
    return jsonify({"code": "0", "msg": "ok", "data": {"orders": order_list, "total": len(order_list)}}), 200


# ─── Products ─────────────────────────────────────────────────────────

@franchise_bp.post("/api/franchise/products")
def products():
    status = _get_param("status") or None
    product_list = get_products(status=status)
    return jsonify({"code": "0", "msg": "ok", "data": {"products": product_list, "total": len(product_list)}}), 200


# ─── Customers ────────────────────────────────────────────────────────

@franchise_bp.post("/api/franchise/customers")
def customers():
    user = _get_param("user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    customer_list = get_customers(fid)
    return jsonify({"code": "0", "msg": "ok", "data": {"customers": customer_list, "total": len(customer_list)}}), 200


# ─── Warehouses ───────────────────────────────────────────────────────

@franchise_bp.post("/api/franchise/warehouses")
def warehouses():
    user = _get_param("user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    warehouse_list = get_warehouses(fid)
    return jsonify({"code": "0", "msg": "ok", "data": {"warehouses": warehouse_list, "total": len(warehouse_list)}}), 200


# ─── User Profile ─────────────────────────────────────────────────────

@franchise_bp.post("/api/franchise/profile")
def profile():
    user = _get_param("user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    user_info = get_user_info(user)
    if not user_info:
        return jsonify({"code": "1", "msg": "user not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": user_info}), 200


# ═════════════════════════════════════════════════════════════════════
#  NEW ROUTES — Refund Management (退款管理)
# ═════════════════════════════════════════════════════════════════════

@franchise_bp.post("/api/franchise/refunds/lists")
def refund_lists():
    user = _get_param("user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    status = _get_param("status") or None
    refund_list = get_refunds(fid, status=status)
    return jsonify({"code": "0", "msg": "ok", "data": {"list": refund_list, "total": len(refund_list)}}), 200


@franchise_bp.post("/api/franchise/refunds/info")
def refund_info():
    refund_id = _get_param("refund_id")
    if not refund_id:
        return jsonify({"code": "1", "msg": "missing refund_id", "data": {}}), 200
    detail = get_refund(refund_id)
    if not detail:
        return jsonify({"code": "1", "msg": "refund not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": detail}), 200


@franchise_bp.post("/api/franchise/refunds/approve")
def refund_approve():
    refund_id = _get_param("refund_id")
    if not refund_id:
        return jsonify({"code": "1", "msg": "missing refund_id", "data": {}}), 200
    ok = approve_refund(refund_id)
    if not ok:
        return jsonify({"code": "1", "msg": "操作失败（退款单不存在或状态不允许）", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {}}), 200


@franchise_bp.post("/api/franchise/refunds/reject")
def refund_reject():
    refund_id = _get_param("refund_id")
    reason = _get_param("reason")
    if not refund_id:
        return jsonify({"code": "1", "msg": "missing refund_id", "data": {}}), 200
    ok = reject_refund(refund_id, reason)
    if not ok:
        return jsonify({"code": "1", "msg": "操作失败", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {}}), 200


# ═════════════════════════════════════════════════════════════════════
#  NEW ROUTES — Products CRUD (商品管理扩展)
# ═════════════════════════════════════════════════════════════════════

@franchise_bp.post("/api/franchise/products/update")
def product_update():
    payload = _get_payload()
    product_id = (payload.get("product_id") or "").strip()
    if not product_id:
        return jsonify({"code": "1", "msg": "missing product_id", "data": {}}), 200
    ok = update_product(product_id, payload)
    if not ok:
        return jsonify({"code": "1", "msg": "更新失败", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {}}), 200


@franchise_bp.post("/api/franchise/products/toggle")
def product_toggle():
    product_id = _get_param("product_id")
    if not product_id:
        return jsonify({"code": "1", "msg": "missing product_id", "data": {}}), 200
    new_status = toggle_product(product_id)
    if new_status is None:
        return jsonify({"code": "1", "msg": "商品不存在", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {"status": new_status}}), 200


@franchise_bp.post("/api/franchise/products/delete")
def product_delete():
    product_id = _get_param("product_id")
    if not product_id:
        return jsonify({"code": "1", "msg": "missing product_id", "data": {}}), 200
    ok = delete_product(product_id)
    if not ok:
        return jsonify({"code": "1", "msg": "商品不存在", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {}}), 200


@franchise_bp.post("/api/franchise/products/custom_sku")
def product_custom_sku():
    user = _get_param("user")
    product_id = _get_param("product_id")
    custom = _get_param("custom_sku")
    if not user or not product_id or not custom:
        return jsonify({"code": "1", "msg": "missing required fields", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    result = set_custom_sku(fid, product_id, custom)
    code_val = "0" if result["ok"] else "1"
    return jsonify({"code": code_val, "msg": result["msg"], "data": {}}), 200


# ═════════════════════════════════════════════════════════════════════
#  NEW ROUTES — Product Reviews (商品审核)
# ═════════════════════════════════════════════════════════════════════

@franchise_bp.post("/api/franchise/review/lists")
def review_lists():
    user = _get_param("user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    status = _get_param("status") or None
    review_list = get_reviews(fid, status=status)
    return jsonify({"code": "0", "msg": "ok", "data": {"list": review_list, "total": len(review_list)}}), 200


@franchise_bp.post("/api/franchise/review/resubmit")
def review_resubmit():
    product_id = _get_param("product_id")
    if not product_id:
        return jsonify({"code": "1", "msg": "missing product_id", "data": {}}), 200
    ok = resubmit_review(product_id)
    if not ok:
        return jsonify({"code": "1", "msg": "操作失败（商品不存在或状态不允许）", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {}}), 200


# ═════════════════════════════════════════════════════════════════════
#  NEW ROUTES — Main Products (主站商品引用)
# ═════════════════════════════════════════════════════════════════════

@franchise_bp.post("/api/franchise/main_products/lists")
def main_products_lists():
    user = _get_param("user")
    if not user:
        return jsonify({"code": "1", "msg": "missing user", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    payload = _get_payload()
    keyword = (payload.get("keyword") or "").strip()
    platform = (payload.get("platform") or "").strip()
    platform_id_raw = payload.get("platform_id")
    page = int(payload.get("page") or 1)
    size = int(payload.get("size") or 10)
    page = max(1, page)
    size = max(1, size)

    platform_map = {"shein": 0, "tiktok": 1, "temu": 2}
    platform_id = None
    if platform_id_raw is not None and str(platform_id_raw).strip() != "":
        try:
            platform_id = int(platform_id_raw)
        except (TypeError, ValueError):
            platform_id = None
    if platform_id is None and platform:
        platform_id = platform_map.get(platform.lower())
    upstream_payload = {
        "page": page,
        "size": size,
        "lang": (payload.get("lang") or "zh_cn").strip() or "zh_cn",
    }
    if keyword:
        upstream_payload["keywords"] = keyword
    if platform_id is not None:
        upstream_payload["platform_id"] = platform_id

    try:
        _, upstream_data = post_topm_public("goods.php", "lists", upstream_payload)
        if str(upstream_data.get("code")) == "0":
            data = upstream_data.get("data") or {}
            items = data.get("list") or []
            if isinstance(items, list) and items:
                def fetch_detail(item):
                    goods_id = item.get("goods_id") or item.get("id") or item.get("goodsId")
                    if not goods_id:
                        return None
                    try:
                        _, detail_res = post_topm_public("goods.php", "info", {"goods_id": goods_id})
                    except Exception:
                        return None
                    if str(detail_res.get("code")) != "0":
                        return None
                    detail = detail_res.get("data") or detail_res.get("info") or detail_res.get("goods")
                    if isinstance(detail, dict):
                        return goods_id, detail
                    return None

                with ThreadPoolExecutor(max_workers=6) as pool:
                    futures = [pool.submit(fetch_detail, item) for item in items]
                    detail_map = {}
                    for fut in as_completed(futures):
                        result = fut.result()
                        if not result:
                            continue
                        gid, detail = result
                        detail_map[gid] = detail

                for item in items:
                    gid = item.get("goods_id") or item.get("id") or item.get("goodsId")
                    detail = detail_map.get(gid)
                    if detail:
                        item["desc_infor"] = detail

                data["list"] = items
                upstream_data["data"] = data
            return jsonify(upstream_data), 200
    except Exception as exc:
        logger.warning("main_products_lists upstream failed: %s", exc)

    # Upstream failed or returned non-zero code: return empty list (no local fallback).
    return jsonify({"code": "0", "msg": "ok", "data": {"list": [], "total": 0}}), 200


@franchise_bp.post("/api/franchise/main_products/adopt")
def main_products_adopt():
    user = _get_param("user")
    product_id = _get_param("product_id")
    if not user or not product_id:
        return jsonify({"code": "1", "msg": "missing required fields", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    result = adopt_product(fid, product_id)
    code_val = "0" if result["ok"] else "1"
    return jsonify({"code": code_val, "msg": result["msg"], "data": result}), 200


@franchise_bp.post("/api/franchise/main_products/remove")
def main_products_remove():
    user = _get_param("user")
    product_id = _get_param("product_id")
    if not user or not product_id:
        return jsonify({"code": "1", "msg": "missing required fields", "data": {}}), 200
    fid, err, code = _get_franchise_id(user)
    if err:
        return err, code
    ok = remove_product_ref(fid, product_id)
    if not ok:
        return jsonify({"code": "1", "msg": "未找到该引用商品", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": {}}), 200


# ═════════════════════════════════════════════════════════════════════
#  NEW ROUTES — Customers extended (客户管理扩展)
# ═════════════════════════════════════════════════════════════════════

@franchise_bp.post("/api/franchise/customers/detail")
def customer_detail():
    customer_id = _get_param("customer_id")
    if not customer_id:
        return jsonify({"code": "1", "msg": "missing customer_id", "data": {}}), 200
    detail = get_customer_detail(customer_id)
    if not detail:
        return jsonify({"code": "1", "msg": "客户不存在", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": detail}), 200


@franchise_bp.post("/api/franchise/customers/adjust_balance")
def customer_adjust_balance():
    payload = _get_payload()
    customer_id = (payload.get("customer_id") or "").strip()
    try:
        amount = float(payload.get("amount") or 0)
    except (TypeError, ValueError):
        return jsonify({"code": "1", "msg": "invalid amount", "data": {}}), 200
    reason = (payload.get("reason") or "").strip()
    user = (payload.get("user") or "").strip()
    if not customer_id or amount == 0:
        return jsonify({"code": "1", "msg": "missing customer_id or amount", "data": {}}), 200
    result = adjust_balance(customer_id, amount, reason, operator=user)
    code_val = "0" if result["ok"] else "1"
    return jsonify({"code": code_val, "msg": result["msg"], "data": result}), 200
