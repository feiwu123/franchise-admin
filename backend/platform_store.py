from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List

from sqlalchemy import text

from database import get_connection

DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"
_LOCK = threading.RLock()

PLATFORM_INDEX = {"shein": 0, "tiktok": 1, "temu": 2}
INDEX_PLATFORM = {value: key for key, value in PLATFORM_INDEX.items()}


def _response(code: str = "0", msg: str = "ok", data: Any = None) -> Dict[str, Any]:
    return {"code": str(code), "msg": msg, "data": {} if data is None else data}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _platform_name(platform: Any) -> str:
    if isinstance(platform, str):
        value = platform.strip().lower()
        if value in PLATFORM_INDEX:
            return value
        if value.isdigit():
            return INDEX_PLATFORM.get(int(value), "shein")
    if isinstance(platform, int):
        return INDEX_PLATFORM.get(platform, "shein")
    return "shein"


def _need_auth(payload: Dict[str, Any]) -> Dict[str, Any] | None:
    if not str((payload or {}).get("user") or "").strip() or not str((payload or {}).get("token") or "").strip():
        return _response("2", "token invalid", {})
    return None


def _resolve_fid(payload: Dict[str, Any]) -> str:
    """Resolve franchise_id from user field in payload."""
    user = str((payload or {}).get("user") or "").strip()
    if not user:
        return ""
    conn = get_connection()
    row = conn.execute(
        text("SELECT franchise_id FROM franchise_admin WHERE username = :user OR franchise_id = :user"),
        {"user": user},
    ).fetchone()
    return str(row._mapping["franchise_id"]) if row else user


def _parse_json(value: Any) -> Any:
    if isinstance(value, (list, dict)):
        return value
    if isinstance(value, str):
        raw = value.strip()
        if raw and raw[0] in "[{":
            try:
                return json.loads(raw)
            except json.JSONDecodeError:
                return None
    return None


def _first_url(value: Any) -> str:
    if isinstance(value, str):
        raw = value.strip()
        parsed = _parse_json(raw)
        if parsed is not None:
            return _first_url(parsed)
        return raw if raw.startswith("http") else ""
    if isinstance(value, dict):
        for key in ("img_url", "url", "uri", "imgUrl", "image"):
            candidate = str(value.get(key) or "").strip()
            if candidate:
                return candidate
        for item in value.values():
            candidate = _first_url(item)
            if candidate:
                return candidate
        return ""
    if isinstance(value, list):
        for item in value:
            candidate = _first_url(item)
            if candidate:
                return candidate
    return ""


def _first_price(info: Dict[str, Any]) -> str:
    for key in ("formated_shop_price", "shop_price", "product_price", "price"):
        value = (info or {}).get(key)
        if value is None:
            continue
        parsed = _parse_json(value)
        if isinstance(parsed, list) and parsed:
            first = parsed[0]
            if isinstance(first, dict):
                return str(first.get("product_price") or first.get("price") or "0").strip() or "0"
            return str(first).strip() or "0"
        t = str(value).strip()
        if t:
            return t
    products = _parse_json((info or {}).get("products")) or (info or {}).get("products") or []
    if isinstance(products, list) and products:
        first = products[0] or {}
        return str(first.get("product_price") or first.get("price") or "0").strip() or "0"
    return "0"


def _safe_json_dump(data: Any) -> str:
    try:
        return json.dumps(data, ensure_ascii=False)
    except TypeError:
        return json.dumps(data, ensure_ascii=False, default=str)


def _clean_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in (payload or {}).items() if k not in {"user", "token"}}


def _normalize_on_sale(value: Any) -> str:
    if value in (1, "1", True):
        return "1"
    if value in (0, "0", False):
        return "0"
    t = str(value or "").strip()
    return t if t in {"0", "1"} else "0"


def _normalize_review(value: Any) -> str:
    t = str(value or "").strip()
    return t if t else "3"


def _build_goods_fields(info: Dict[str, Any], goods_id: str, platform: str) -> Dict[str, str]:
    goods_name = str(info.get("goods_name") or info.get("name") or f"{platform.title()} 商品").strip()
    goods_sn = str(info.get("goods_sn") or info.get("sku") or goods_id).strip()
    thumb = str(info.get("goods_thumb") or info.get("goods_image") or "").strip()
    if not thumb:
        thumb = _first_url(info)
    image = str(info.get("goods_image") or "").strip() or thumb
    on_sale = _normalize_on_sale(info.get("is_on_sale"))
    review = _normalize_review(info.get("review_status"))
    return {
        "goods_name": goods_name,
        "goods_sn": goods_sn,
        "goods_thumb": thumb,
        "goods_image": image,
        "is_on_sale": on_sale,
        "review_status": review,
    }


def _row_to_record(row) -> Dict[str, Any]:
    # Accept both dict and SA Row
    if hasattr(row, '_mapping'):
        row = dict(row._mapping)
    info = _parse_json(row.get("info_json")) or {}
    goods_id = str(row.get("goods_id") or "")
    platform = str(row.get("platform") or "")
    fields = _build_goods_fields({**info, "goods_name": row.get("goods_name"), "goods_sn": row.get("goods_sn"),
                                  "goods_thumb": row.get("goods_thumb"), "goods_image": row.get("goods_image"),
                                  "is_on_sale": row.get("is_on_sale"), "review_status": row.get("review_status")},
                                 goods_id, platform or "goods")
    price = _first_price(info)
    created = str(row.get("created_at") or "")
    url = _first_url(info.get("url") or info.get("goods_url") or info)
    return {
        "id": goods_id,
        "goods_id": goods_id,
        "goods_name": fields["goods_name"],
        "goods_sn": fields["goods_sn"],
        "goods_thumb": fields["goods_thumb"],
        "goods_image": fields["goods_image"],
        "is_on_sale": fields["is_on_sale"],
        "review_status": fields["review_status"],
        "shop_price": price,
        "formated_shop_price": price,
        "add_time": created,
        "formated_add_time": created,
        "platform": platform,
        "url": url,
        "info": info,
    }


def _generate_goods_id(platform: str) -> str:
    prefix = {"shein": "SH", "tiktok": "TT", "temu": "TM"}.get(platform, "GD")
    return f"{prefix}-{uuid.uuid4().hex[:8].upper()}"


def list_platform_goods(platform: Any, keywords: str = "", franchise_id: str = "") -> List[Dict[str, Any]]:
    name = _platform_name(platform)
    conn = get_connection()
    if keywords:
        like = f"%{str(keywords).strip()}%"
        rows = conn.execute(
            text("""SELECT * FROM platform_goods
               WHERE platform = :plat AND franchise_id = :fid
               AND (goods_id LIKE :kw OR goods_sn LIKE :kw OR goods_name LIKE :kw)
               ORDER BY updated_at DESC, id DESC"""),
            {"plat": name, "fid": franchise_id, "kw": like},
        ).fetchall()
    else:
        rows = conn.execute(
            text("""SELECT * FROM platform_goods
               WHERE platform = :plat AND franchise_id = :fid
               ORDER BY updated_at DESC, id DESC"""),
            {"plat": name, "fid": franchise_id},
        ).fetchall()
    return [_row_to_record(r) for r in rows]


def get_platform_goods(platform: Any, goods_id: Any, franchise_id: str = "") -> Dict[str, Any] | None:
    name = _platform_name(platform)
    conn = get_connection()
    row = conn.execute(
        text("SELECT * FROM platform_goods WHERE platform = :plat AND goods_id = :gid AND franchise_id = :fid"),
        {"plat": name, "gid": str(goods_id or "").strip(), "fid": franchise_id},
    ).fetchone()
    return _row_to_record(row) if row else None


def upsert_platform_goods(platform: Any, payload: Dict[str, Any], franchise_id: str = "") -> Dict[str, Any]:
    name = _platform_name(platform)
    payload = _clean_payload(payload or {})
    goods_id = str(payload.get("goods_id") or payload.get("id") or "").strip()
    if not goods_id or goods_id == "0":
        goods_id = _generate_goods_id(name)

    conn = get_connection()
    existing = conn.execute(
        text("SELECT * FROM platform_goods WHERE platform = :plat AND goods_id = :gid AND franchise_id = :fid"),
        {"plat": name, "gid": goods_id, "fid": franchise_id},
    ).fetchone()
    if existing:
        info = _parse_json(existing._mapping["info_json"]) or {}
    else:
        info = {}
    info.update(payload)
    info["goods_id"] = goods_id

    fields = _build_goods_fields(info, goods_id, name)
    now = _now()
    info_json = _safe_json_dump(info)

    if existing:
        conn.execute(
            text("""UPDATE platform_goods
               SET goods_name = :gname, goods_sn = :gsn, goods_thumb = :gthumb, goods_image = :gimg,
                   is_on_sale = :onsale, review_status = :review, updated_at = :now, info_json = :info
               WHERE platform = :plat AND goods_id = :gid AND franchise_id = :fid"""),
            {
                "gname": fields["goods_name"], "gsn": fields["goods_sn"],
                "gthumb": fields["goods_thumb"], "gimg": fields["goods_image"],
                "onsale": fields["is_on_sale"], "review": fields["review_status"],
                "now": now, "info": info_json,
                "plat": name, "gid": goods_id, "fid": franchise_id,
            },
        )
    else:
        conn.execute(
            text("""INSERT INTO platform_goods
               (franchise_id, platform, goods_id, goods_name, goods_sn, goods_thumb, goods_image,
                is_on_sale, review_status, created_at, updated_at, info_json)
               VALUES (:fid, :plat, :gid, :gname, :gsn, :gthumb, :gimg,
                       :onsale, :review, :created, :updated, :info)"""),
            {
                "fid": franchise_id, "plat": name, "gid": goods_id,
                "gname": fields["goods_name"], "gsn": fields["goods_sn"],
                "gthumb": fields["goods_thumb"], "gimg": fields["goods_image"],
                "onsale": fields["is_on_sale"], "review": fields["review_status"],
                "created": now, "updated": now, "info": info_json,
            },
        )
    conn.commit()
    return get_platform_goods(name, goods_id, franchise_id) or {"goods_id": goods_id}


def toggle_goods_on_sale(goods_id: Any, value: Any, franchise_id: str = "") -> Dict[str, Any] | None:
    target = str(goods_id or "").strip()
    next_value = _normalize_on_sale(value)
    conn = get_connection()
    row = conn.execute(
        text("SELECT * FROM platform_goods WHERE goods_id = :gid AND franchise_id = :fid ORDER BY id DESC LIMIT 1"),
        {"gid": target, "fid": franchise_id},
    ).fetchone()
    if not row:
        return None
    row_dict = dict(row._mapping)
    info = _parse_json(row_dict.get("info_json")) or {}
    info["is_on_sale"] = next_value
    now = _now()
    conn.execute(
        text("""UPDATE platform_goods
           SET is_on_sale = :onsale, updated_at = :now, info_json = :info
           WHERE id = :rid"""),
        {"onsale": next_value, "now": now, "info": _safe_json_dump(info), "rid": row_dict["id"]},
    )
    conn.commit()
    row_dict["is_on_sale"] = next_value
    row_dict["updated_at"] = now
    row_dict["info_json"] = _safe_json_dump(info)
    return _row_to_record(row_dict)


def goods_list_response(payload: Dict[str, Any]) -> Dict[str, Any]:
    auth_error = _need_auth(payload or {})
    if auth_error:
        return auth_error
    fid = _resolve_fid(payload)
    try:
        index = int((payload or {}).get("is_tiktok") or 0)
    except Exception:
        index = 0
    try:
        page = max(1, int((payload or {}).get("page") or 1))
    except Exception:
        page = 1
    try:
        size = max(1, int((payload or {}).get("size") or 15))
    except Exception:
        size = 15
    keywords = str((payload or {}).get("keywords") or (payload or {}).get("goods_sn") or (payload or {}).get("goods_name") or "").strip()
    rows = list_platform_goods(index, keywords, franchise_id=fid)
    total = len(rows)
    start = (page - 1) * size
    return _response(
        data={
            "list": rows[start:start + size],
            "num": str(total),
            "page": page,
            "size": size,
            "is_tiktok": index,
            "keywords": keywords,
        }
    )


def goods_toggle_on_sale_response(payload: Dict[str, Any]) -> Dict[str, Any]:
    auth_error = _need_auth(payload or {})
    if auth_error:
        return auth_error
    fid = _resolve_fid(payload)
    item = toggle_goods_on_sale((payload or {}).get("id") or (payload or {}).get("goods_id"), (payload or {}).get("val"), franchise_id=fid)
    if not item:
        return _response("1", "goods not found", {})
    return _response(data={"id": item["goods_id"], "goods_id": item["goods_id"], "is_on_sale": item["is_on_sale"]})


def export_rows(index: int, franchise_id: str = "") -> List[Dict[str, Any]]:
    return list_platform_goods(index, franchise_id=franchise_id)


def _list_categories(platform: str, parent_id: Any) -> List[Dict[str, Any]]:
    parent = str(parent_id or "0").strip() or "0"
    conn = get_connection()
    rows = conn.execute(
        text("SELECT * FROM platform_category WHERE platform = :plat AND parent_id = :pid ORDER BY id ASC"),
        {"plat": platform, "pid": parent},
    ).fetchall()
    items: List[Dict[str, Any]] = []
    for row in rows:
        r = dict(row._mapping)
        cat_id = str(r.get("cat_id") or "").strip()
        if not cat_id:
            continue
        is_leaf = r.get("is_leaf")
        if is_leaf in (None, ""):
            child = conn.execute(
                text("SELECT 1 FROM platform_category WHERE platform = :plat AND parent_id = :pid LIMIT 1"),
                {"plat": platform, "pid": cat_id},
            ).fetchone()
            is_leaf = 0 if child else 1
        items.append(
            {
                "cat_id": cat_id,
                "cat_name": str(r.get("cat_name") or "").strip(),
                "is_leaf": "1" if int(is_leaf or 0) == 1 else "0",
                "parent": str(r.get("parent_id") or "0"),
                "cat_path_text": str(r.get("cat_path_text") or ""),
            }
        )
    return items


def _load_template(platform: str, cat_id: str) -> Dict[str, Any] | None:
    conn = get_connection()
    row = conn.execute(
        text("SELECT template_json FROM platform_template WHERE platform = :plat AND cat_id = :cid"),
        {"plat": platform, "cid": cat_id},
    ).fetchone()
    if not row:
        return None
    try:
        return json.loads(row._mapping["template_json"])
    except json.JSONDecodeError:
        return None


def _list_brands(platform: str, keyword: str = "", franchise_id: str = "") -> List[Dict[str, Any]]:
    conn = get_connection()
    if keyword:
        like = f"%{keyword}%"
        rows = conn.execute(
            text("""SELECT * FROM platform_brand
               WHERE platform = :plat AND franchise_id = :fid AND (name LIKE :kw OR brand_id LIKE :kw)
               ORDER BY created_at DESC"""),
            {"plat": platform, "fid": franchise_id, "kw": like},
        ).fetchall()
    else:
        rows = conn.execute(
            text("""SELECT * FROM platform_brand
               WHERE platform = :plat AND franchise_id = :fid
               ORDER BY created_at DESC"""),
            {"plat": platform, "fid": franchise_id},
        ).fetchall()
    return [
        {
            "id": str(r._mapping["brand_id"]),
            "name": str(r._mapping["name"]),
            "authorized_status": str(r._mapping.get("authorized_status") or ""),
        }
        for r in rows
    ]


def _list_warehouses(platform: str, franchise_id: str = "") -> List[Dict[str, Any]]:
    conn = get_connection()
    rows = conn.execute(
        text("""SELECT * FROM platform_warehouse
           WHERE platform = :plat AND franchise_id = :fid
           ORDER BY created_at DESC"""),
        {"plat": platform, "fid": franchise_id},
    ).fetchall()
    return [{"id": str(r._mapping["warehouse_id"]), "name": str(r._mapping["name"])} for r in rows]


def platform_action(platform: Any, action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    auth_error = _need_auth(payload or {})
    if auth_error:
        return auth_error
    name = _platform_name(platform)
    fid = _resolve_fid(payload)

    if action == "get_select_category_pro":
        parent_id = (
            payload.get("cat_id")
            or payload.get("catId")
            or payload.get("parent_id")
            or payload.get("parentId")
            or "0"
        )
        return _response(data={"list": _list_categories(name, parent_id)})

    if action == "getAttributeTemplate":
        cat_id = str(payload.get("type_id") or payload.get("cat_id") or payload.get("catId") or "").strip()
        if not cat_id:
            return _response("1", "missing cat_id", {})
        template = _load_template(name, cat_id)
        if template is None:
            return _response("1", "template not found", {})
        return _response(data=template)

    if action == "info":
        item = get_platform_goods(name, (payload or {}).get("goods_id") or (payload or {}).get("id"), franchise_id=fid)
        if not item:
            return _response("1", "goods not found", {})
        info = item.get("info") or {}
        return _response(data={"info": info} if name == "temu" else {"data": info})

    if action in {"insert", "update"}:
        item = upsert_platform_goods(name, payload or {}, franchise_id=fid)
        return _response(data={"goods_id": item["goods_id"], "id": item["goods_id"], "data": item.get("info") or {}})

    if action in {"remove_shein_img", "remove_duplicates"}:
        return _response(data={"removed": 0} if action == "remove_duplicates" else {})

    if action == "insert_attr_input":
        return _response(data={"goods_attr_id": f"attr-{uuid.uuid4().hex[:10]}"})

    if action == "getWarehouseList":
        return _response(data={"list": _list_warehouses(name, franchise_id=fid)})

    if action == "searchBrand":
        needle = str((payload or {}).get("name") or "").strip()
        return _response(data={"brands": _list_brands(name, needle, franchise_id=fid)})

    if action == "createBrand":
        name_text = str((payload or {}).get("name") or "").strip()
        if not name_text:
            return _response("1", "missing brand name", {})
        brand_id = f"brand-{uuid.uuid4().hex[:8]}"
        conn = get_connection()
        conn.execute(
            text("""INSERT INTO platform_brand
               (franchise_id, platform, brand_id, name, authorized_status, created_at, updated_at)
               VALUES (:fid, :plat, :bid, :bname, 'authorized', :now1, :now2)"""),
            {"fid": fid, "plat": name, "bid": brand_id, "bname": name_text, "now1": _now(), "now2": _now()},
        )
        conn.commit()
        return _response(msg="品牌创建成功", data={"brand_id": brand_id, "id": brand_id, "name": name_text, "authorized_status": "authorized"})

    return _response()


def platform_upload(
    platform: Any,
    action: str,
    filename: str = "upload",
    content: bytes | None = None,
    content_type: str | None = None,
    use_case: str = "",
    image_type: str = "",
) -> Dict[str, Any]:
    if content is None:
        return _response("1", "missing file content", {})
    name = _platform_name(platform)
    ext = Path(str(filename or "upload")).suffix.lower() or ".jpg"
    day = datetime.now().strftime("%Y%m%d")
    with _LOCK:
        root = DATA_DIR / name / day
        root.mkdir(parents=True, exist_ok=True)
        safe_name = f"{uuid.uuid4().hex}{ext}"
        path = root / safe_name
        path.write_bytes(content)
    url = f"/data/uploads/{name}/{day}/{safe_name}"
    data = {"url": url, "uri": url, "img_url": url, "name": str(filename or "upload"), "file_name": str(filename or "upload")}
    if use_case:
        data["use_case"] = use_case
    if image_type:
        data["image_type"] = image_type
    if ext == ".pdf":
        data["file_type"] = "pdf"
        data["mime_type"] = "application/pdf"
    if content_type:
        data["content_type"] = content_type
    return _response(msg="ok", data=data)
