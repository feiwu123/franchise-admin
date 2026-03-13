from __future__ import annotations

import json
import os
import threading
import uuid
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from io import BytesIO
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import requests

from upstream import post_json


RULES_VERSION = 1
_SCAN_LOCK = threading.Lock()
_SCAN_JOBS: Dict[str, Dict[str, Any]] = {}
_LATEST_SCAN_JOB_ID = ""
_SCAN_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="tiktok-rules")
_TOKEN_REFRESH_LOCK = threading.Lock()
_TOKEN_REFRESH_CACHE: Dict[str, str] = {}
_TEMPLATE_SCAN_WORKERS = 2

_DEFAULT_FIELD_CATALOG: Dict[str, Any] = {
    "version": RULES_VERSION,
    "base_required_fields": [
        {
            "key": "cat_id",
            "label": "类目ID",
            "group": "base",
            "required": True,
            "description": "TikTok 末级类目 cat_id",
        },
        {
            "key": "sku",
            "label": "SKU",
            "group": "base",
            "required": True,
            "description": "系统会同时映射到 goods_sn / sku_sn",
        },
        {
            "key": "goods_name",
            "label": "商品名称",
            "group": "base",
            "required": True,
            "description": "用于商品标题，也可生成简述/详情默认值",
        },
        {
            "key": "price",
            "label": "售价",
            "group": "base",
            "required": True,
            "description": "单规格或默认 SKU 售价",
        },
        {
            "key": "stock",
            "label": "库存",
            "group": "base",
            "required": True,
            "description": "单规格或默认 SKU 库存",
        },
        {
            "key": "identifier_code",
            "label": "商品识别码",
            "group": "base",
            "required": True,
            "description": "GTIN/EAN/UPC/ISBN/JAN 合规编码，系统可自动推断类型",
        },
        {
            "key": "image_bind_key",
            "label": "图片绑定键",
            "group": "base",
            "required": True,
            "description": "通常与 SKU 一致，用于匹配压缩包中的图片",
        },
    ],
    "common_field_defaults": {
        "goods_brief": {
            "key": "goods_brief",
            "strategy": "copy_goods_name",
            "description": "默认复制 goods_name",
        },
        "goods_desc": {
            "key": "goods_desc",
            "strategy": "html_from_goods_name",
            "description": "默认用 goods_name 生成简易 HTML 详情",
        },
        "weight": {"key": "weight", "strategy": "constant", "value": "500", "description": "默认包裹重量"},
        "unit": {"key": "unit", "strategy": "constant", "value": "GRAM", "description": "默认重量单位"},
        "wide": {"key": "wide", "strategy": "constant", "value": "10", "description": "默认包裹宽度(cm)"},
        "high": {"key": "high", "strategy": "constant", "value": "10", "description": "默认包裹高度(cm)"},
        "length": {"key": "length", "strategy": "constant", "value": "10", "description": "默认包裹长度(cm)"},
        "sku_identifier_type": {
            "key": "sku_identifier_type",
            "strategy": "infer_from_identifier_code",
            "description": "根据 identifier_code 自动推断 GTIN/EAN/UPC/ISBN/JAN",
        },
    },
    "safe_enum_defaults": {
        "color": {
            "aliases": ["color", "colour", "颜色", "色"],
            "preferred_values": ["black", "white", "multicolor", "multi color", "assorted", "other"],
        },
        "size": {
            "aliases": ["size", "尺寸", "尺码", "码数"],
            "preferred_values": ["one size", "onesize", "one-size", "free size", "free", "os", "均码"],
        },
        "gender": {
            "aliases": ["gender", "性别", "适用性别"],
            "preferred_values": ["unisex"],
        },
        "age_group": {
            "aliases": ["age", "age group", "年龄", "年龄段"],
            "preferred_values": ["adult"],
        },
    },
}


_DEFAULT_SAFE_TEXT_DEFAULTS: Dict[str, Any] = {
    "color": {
        "aliases": ["color", "colour", "\u989c\u8272", "\u8272"],
        "default_value": "\u6df7\u53d1",
    },
    "size": {
        "aliases": ["size", "tama\u00f1o", "tamano", "talla", "\u5c3a\u5bf8", "\u5c3a\u7801", "\u7801\u6570"],
        "default_value": "\u5747\u7801",
    },
    "specification": {
        "aliases": ["specification", "spec", "especificaci\u00f3n", "especificacion", "\u89c4\u683c"],
        "default_value": "\u6807\u51c6\u6b3e",
    },
    "edition": {
        "aliases": ["edition", "edici\u00f3n", "edicion", "\u7248\u672c"],
        "default_value": "\u6807\u51c6\u7248",
    },
    "charging": {
        "aliases": ["charging", "charge", "charger", "usb", "\u5145\u7535", "\u5145\u7535\u65b9\u5f0f", "m\u00e9todo de carga", "metodo de carga", "modo de carga"],
        "default_value": "USB\u5145\u7535",
    },
    "with_without": {
        "aliases": ["with without", "with/without", "\u6709\u65e0", "\u662f\u5426"],
        "default_value": "\u65e0",
    },
}


def rules_root() -> Path:
    configured = os.getenv("TIKTOK_RULES_ROOT", "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parent / "tiktok_rules"


def manifest_path() -> Path:
    return rules_root() / "manifest.json"


def category_tree_path() -> Path:
    return rules_root() / "category_tree.json"


def category_paths_path() -> Path:
    return rules_root() / "category_paths.json"


def field_catalog_path() -> Path:
    return rules_root() / "field_catalog.json"


def profiles_dir() -> Path:
    return rules_root() / "profiles"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _normalize_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normalize_key(value: Any) -> str:
    text = _normalize_text(value).lower()
    return "".join(ch for ch in text if ch.isalnum())


def _bool_flag(value: Any) -> bool:
    if value in (True, 1, "1"):
        return True
    return _normalize_text(value).lower() == "true"


def _positive_int(value: Any) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return 0
    return number if number > 0 else 0


def _normalize_cat_id_list(values: Any) -> List[str]:
    if isinstance(values, str):
        raw_items = values.split(",")
    elif isinstance(values, list):
        raw_items = values
    else:
        raw_items = []
    result: List[str] = []
    seen = set()
    for raw in raw_items:
        cat_id = _normalize_text(raw)
        if not cat_id or cat_id in seen:
            continue
        seen.add(cat_id)
        result.append(cat_id)
    return result


def _read_json_file(path: Path, default: Any) -> Any:
    if not path.exists():
        return deepcopy(default)
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return deepcopy(default)
    if isinstance(default, dict) and not isinstance(data, dict):
        return deepcopy(default)
    if isinstance(default, list) and not isinstance(data, list):
        return deepcopy(default)
    return data


def _write_json_file(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{uuid.uuid4().hex}.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=False)
    os.replace(tmp, path)


def _strip_volatile_keys(value: Any, volatile_keys: set[str]) -> Any:
    if isinstance(value, dict):
        return {
            key: _strip_volatile_keys(item, volatile_keys)
            for key, item in value.items()
            if key not in volatile_keys
        }
    if isinstance(value, list):
        return [_strip_volatile_keys(item, volatile_keys) for item in value]
    return value


def _write_json_file_if_changed(path: Path, data: Any, *, volatile_keys: Iterable[str] | None = None) -> bool:
    volatile = {str(item).strip() for item in (volatile_keys or []) if str(item).strip()}
    existing = _read_json_file(path, None)
    if existing is not None:
        current = _strip_volatile_keys(existing, volatile)
        incoming = _strip_volatile_keys(data, volatile)
        if current == incoming:
            return False
    _write_json_file(path, data)
    return True


def _merge_dict_defaults(base: Any, override: Any) -> Any:
    if isinstance(base, dict) and isinstance(override, dict):
        merged = deepcopy(base)
        for key, value in override.items():
            if key in merged:
                merged[key] = _merge_dict_defaults(merged[key], value)
            else:
                merged[key] = deepcopy(value)
        return merged
    return deepcopy(override)


def ensure_rules_storage() -> None:
    rules_root().mkdir(parents=True, exist_ok=True)
    profiles_dir().mkdir(parents=True, exist_ok=True)
    if not manifest_path().exists():
        _write_json_file(
            manifest_path(),
            {
                "version": RULES_VERSION,
                "generated_at": None,
                "rule_mode": "project_snapshot",
                "status": "idle",
                "summary": {
                    "total_categories": 0,
                    "leaf_categories": 0,
                    "profiles": 0,
                    "supported_profiles": 0,
                    "restricted_profiles": 0,
                    "failures": 0,
                },
                "last_job_id": "",
                "last_status": "idle",
                "logs": [],
                "failures": [],
            },
        )
    if not category_tree_path().exists():
        _write_json_file(category_tree_path(), {"categories": []})
    if not category_paths_path().exists():
        _write_json_file(category_paths_path(), {"paths": []})
    if not field_catalog_path().exists():
        _write_json_file(field_catalog_path(), deepcopy(_DEFAULT_FIELD_CATALOG))


def load_manifest() -> Dict[str, Any]:
    ensure_rules_storage()
    return _read_json_file(manifest_path(), {})


def load_field_catalog() -> Dict[str, Any]:
    ensure_rules_storage()
    data = _read_json_file(field_catalog_path(), deepcopy(_DEFAULT_FIELD_CATALOG))
    if not isinstance(data, dict) or not data:
        data = deepcopy(_DEFAULT_FIELD_CATALOG)
    merged = _merge_dict_defaults(deepcopy(_DEFAULT_FIELD_CATALOG), data)
    merged["safe_text_defaults"] = _merge_dict_defaults(_DEFAULT_SAFE_TEXT_DEFAULTS, merged.get("safe_text_defaults") or {})
    _write_json_file_if_changed(field_catalog_path(), merged)
    return merged


def load_category_tree() -> Dict[str, Any]:
    ensure_rules_storage()
    return _read_json_file(category_tree_path(), {"categories": []})


def _preview_values(items: Any, keys: Iterable[str], limit: int = 3) -> List[str]:
    values: List[str] = []
    seen = set()
    for item in list(items or []):
        if len(values) >= limit:
            break
        text = ""
        if isinstance(item, dict):
            for key in keys:
                text = _normalize_text(item.get(key))
                if text:
                    break
        else:
            text = _normalize_text(item)
        if not text or text in seen:
            continue
        seen.add(text)
        values.append(text)
    return values


def _build_path_rule_summary(profile: Any) -> Dict[str, Any] | None:
    if not isinstance(profile, dict):
        return None
    cat_id = _normalize_text(profile.get("cat_id"))
    if not cat_id:
        return None
    user_required_fields = list(profile.get("user_required_fields") or [])
    system_autofill = profile.get("system_autofill") if isinstance(profile.get("system_autofill"), dict) else {}
    common_fields = list(system_autofill.get("common_fields") or [])
    product_attributes = list(system_autofill.get("product_attributes") or [])
    sales_attributes = list(system_autofill.get("sales_attributes") or [])
    brand_rule = profile.get("brand_rule") if isinstance(profile.get("brand_rule"), dict) else {}
    cert_rule = profile.get("cert_rule") if isinstance(profile.get("cert_rule"), dict) else {}
    sales_attr_rule = profile.get("sales_attr_rule") if isinstance(profile.get("sales_attr_rule"), dict) else {}
    sales_rule_attributes = list(sales_attr_rule.get("attributes") or [])
    brand_default_count = 1 if (_normalize_text(brand_rule.get("default_brand_id")) or _normalize_text(brand_rule.get("default_brand_name"))) else 0
    restricted_reasons = [_normalize_text(item) for item in (profile.get("restricted_reasons") or []) if _normalize_text(item)]
    return {
        "supported": bool(profile.get("supported_for_batch_v1")),
        "required_count": len(user_required_fields),
        "required_preview_labels": _preview_values(user_required_fields, ["label", "key"], limit=4),
        "sales_attr_count": len(sales_rule_attributes),
        "sales_attr_preview_names": _preview_values(sales_rule_attributes, ["name", "attr_name", "attr_id"], limit=3),
        "default_total_count": len(common_fields) + len(product_attributes) + len(sales_attributes) + brand_default_count,
        "common_default_count": len(common_fields),
        "product_default_count": len(product_attributes),
        "sales_default_count": len(sales_attributes),
        "brand_mode": _normalize_text(brand_rule.get("mode")),
        "brand_choice_count": len(brand_rule.get("choices") or []),
        "cert_required_count": len(cert_rule.get("required") or []),
        "restricted_reason_preview": restricted_reasons[0] if restricted_reasons else "",
    }


def load_category_paths() -> Dict[str, Any]:
    ensure_rules_storage()
    data = _read_json_file(category_paths_path(), {"paths": []})
    if not isinstance(data, dict):
        return {"paths": []}
    paths = list(data.get("paths") or [])
    changed = False
    for row in paths:
        if not isinstance(row, dict):
            continue
        cat_id = _normalize_text(row.get("cat_id"))
        if not cat_id:
            continue
        profile = load_profile(cat_id)
        summary = _build_path_rule_summary(profile) if profile else None
        if row.get("profile_exists") != bool(profile):
            row["profile_exists"] = bool(profile)
            changed = True
        supported = bool(profile.get("supported_for_batch_v1")) if profile else None
        if row.get("supported_for_batch_v1") != supported:
            row["supported_for_batch_v1"] = supported
            changed = True
        reasons = list(profile.get("restricted_reasons") or []) if profile else []
        if row.get("restricted_reasons") != reasons:
            row["restricted_reasons"] = reasons
            changed = True
        if row.get("rule_summary") != summary:
            row["rule_summary"] = summary
            changed = True
    if changed:
        payload = {
            "generated_at": data.get("generated_at"),
            "paths": paths,
            "scan_scope": data.get("scan_scope"),
        }
        _write_json_file_if_changed(category_paths_path(), payload, volatile_keys={"generated_at"})
        data = payload
    return data


def _build_category_paths_snapshot(categories: List[Dict[str, Any]], profiles: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    profile_map = {
        _normalize_text(profile.get("cat_id")): profile
        for profile in profiles
        if _normalize_text(profile.get("cat_id"))
    }
    path_rows: List[Dict[str, Any]] = []
    seen = set()
    for item in categories:
        if not isinstance(item, dict) or not item.get("is_leaf"):
            continue
        cat_id = _normalize_text(item.get("cat_id"))
        if not cat_id or cat_id in seen:
            continue
        seen.add(cat_id)
        profile = profile_map.get(cat_id)
        if not profile:
            profile = load_profile(cat_id) or {}
        path_rows.append(
            {
                "cat_id": cat_id,
                "cat_name": _normalize_text(item.get("cat_name")),
                "level": _positive_int(item.get("level")),
                "path_ids": list(item.get("path_ids") or []),
                "path": list(item.get("path") or []),
                "path_text": _normalize_text(item.get("path_text")),
                "supported_for_batch_v1": bool(profile.get("supported_for_batch_v1")) if profile else None,
                "restricted_reasons": list(profile.get("restricted_reasons") or []) if profile else [],
                "profile_exists": bool(profile),
                "rule_summary": _build_path_rule_summary(profile) if profile else None,
            }
        )
    path_rows.sort(key=lambda row: (tuple(row.get("path_ids") or []), row.get("cat_id") or ""))
    return path_rows


def _scan_stop_requested(job_id: str) -> bool:
    with _SCAN_LOCK:
        job = _SCAN_JOBS.get(job_id) or {}
        return bool(job.get("stop_requested"))


def _persist_scan_outputs(
    job_id: str,
    scope: Dict[str, Any],
    categories: List[Dict[str, Any]],
    leaves: List[Dict[str, Any]],
    profiles: List[Dict[str, Any]],
    failures: List[Dict[str, Any]],
    *,
    manifest_status: str,
    replace_tree: bool,
    profile_stats: Dict[str, Any] | None = None,
) -> Dict[str, Any]:
    if scope.get("full_scan") and replace_tree:
        _remove_stale_profiles(profile.get("cat_id") for profile in profiles)
        category_map = {item.get("cat_id"): item for item in categories if _normalize_text(item.get("cat_id"))}
    else:
        category_map = _load_existing_category_map()
        for item in categories:
            cat_id = _normalize_text(item.get("cat_id"))
            if cat_id:
                category_map[cat_id] = item
    category_list = list(category_map.values())
    tree_changed = _write_json_file_if_changed(
        category_tree_path(),
        {"generated_at": _now_iso(), "categories": category_list, "scan_scope": scope},
        volatile_keys={"generated_at"},
    )
    category_paths = _build_category_paths_snapshot(category_list, profiles)
    paths_changed = _write_json_file_if_changed(
        category_paths_path(),
        {"generated_at": _now_iso(), "paths": category_paths, "scan_scope": scope},
        volatile_keys={"generated_at"},
    )
    profile_stats = dict(profile_stats or {})
    persisted_profile_rows = [row for row in category_paths if row.get("profile_exists")]
    summary = {
        "total_categories": len(category_list),
        "leaf_categories": len(leaves),
        "leaf_paths": len(category_paths),
        "profiles": len(persisted_profile_rows),
        "supported_profiles": sum(1 for row in persisted_profile_rows if row.get("supported_for_batch_v1")),
        "restricted_profiles": sum(1 for row in persisted_profile_rows if not row.get("supported_for_batch_v1")),
        "failures": len(failures),
        "cat_ids": [_normalize_text(row.get("cat_id")) for row in persisted_profile_rows if _normalize_text(row.get("cat_id"))],
        "scan_mode": scope.get("mode") or "full",
        "new_profiles": _positive_int(profile_stats.get("new_profiles")),
        "changed_profiles": _positive_int(profile_stats.get("changed_profiles")),
        "unchanged_profiles": _positive_int(profile_stats.get("unchanged_profiles")),
        "tree_changed": bool(tree_changed),
        "paths_changed": bool(paths_changed),
    }
    job = get_scan_job(job_id) or {}
    logs = list(job.get("logs") or [])
    manifest_changed = _write_json_file_if_changed(
        manifest_path(),
        {
            "version": RULES_VERSION,
            "generated_at": _now_iso(),
            "rule_mode": "project_snapshot",
            "status": manifest_status,
            "summary": summary,
            "last_job_id": job_id,
            "last_status": manifest_status,
            "logs": logs[-80:],
            "failures": failures,
            "scan_scope": scope,
        },
        volatile_keys={"generated_at", "last_job_id"},
    )
    summary["manifest_changed"] = bool(manifest_changed)
    return summary


def _refresh_user_required_fields(profile: Dict[str, Any], field_catalog: Dict[str, Any]) -> bool:
    user_required_fields = list(profile.get("user_required_fields") or [])
    if not user_required_fields:
        return False
    changed = False
    base_field_map = {
        _normalize_text(field.get("key")): field
        for field in (field_catalog.get("base_required_fields") or [])
        if isinstance(field, dict) and _normalize_text(field.get("key"))
    }
    normalized_user_required_fields = []
    for raw_field in user_required_fields:
        field = dict(raw_field or {})
        key = _normalize_text(field.get("key"))
        base_field = base_field_map.get(key)
        if base_field:
            expected_label = _normalize_text(base_field.get("label"))
            expected_description = _normalize_text(base_field.get("description"))
            if expected_label and _normalize_text(field.get("label")) != expected_label:
                field["label"] = expected_label
                changed = True
            if expected_description and _normalize_text(field.get("description")) != expected_description:
                field["description"] = expected_description
                changed = True
        if key == "brand_id":
            expected_label = "品牌"
            expected_description = "类目未命中唯一默认品牌，请人工提供品牌 ID"
            if _normalize_text(field.get("label")) != expected_label:
                field["label"] = expected_label
                changed = True
            if _normalize_text(field.get("description")) != expected_description:
                field["description"] = expected_description
                changed = True
        normalized_user_required_fields.append(field)
    if profile.get("user_required_fields") != normalized_user_required_fields:
        profile["user_required_fields"] = normalized_user_required_fields
        changed = True
    return changed


def _refresh_profile_defaults(profile: Dict[str, Any], field_catalog: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
    if not isinstance(profile, dict) or not profile:
        return profile, False
    changed = False
    if _refresh_user_required_fields(profile, field_catalog):
        changed = True
    sales_rule = profile.get("sales_attr_rule") if isinstance(profile.get("sales_attr_rule"), dict) else {}
    attributes = list(sales_rule.get("attributes") or [])
    refreshed_attributes = []
    sales_restricted = []
    for raw_attribute in attributes:
        attribute = dict(raw_attribute or {})
        attr_name = _normalize_text(attribute.get("name")) or _normalize_text(attribute.get("attr_id"))
        attr_id = _normalize_text(attribute.get("attr_id"))
        cleaned_options = _sanitize_sales_attr_options(attribute)
        if attribute.get("options") != cleaned_options:
            attribute["options"] = cleaned_options
            changed = True
        current_default_id = _normalize_text(attribute.get("default_value_id"))
        current_default_name = _normalize_text(attribute.get("default_value_name"))
        current_source = _normalize_text(attribute.get("source"))
        picked, source = _pick_sales_attr_default(attr_name, cleaned_options, field_catalog)
        should_replace_default = (
            not current_default_id
            and not current_default_name
        ) or _is_placeholder_default_value(current_default_id) or _is_placeholder_default_value(current_default_name)
        if picked and current_source == "safe_text_default":
            expected_default_id = _normalize_text(picked.get("value_id") or picked.get("id") or picked.get("name"))
            expected_default_name = _normalize_text(picked.get("name") or picked.get("value") or picked.get("value_id"))
            if current_default_id != expected_default_id or current_default_name != expected_default_name:
                should_replace_default = True
        if picked and should_replace_default:
            attribute["default_value_id"] = _normalize_text(picked.get("value_id") or picked.get("id") or picked.get("name"))
            attribute["default_value_name"] = _normalize_text(picked.get("name") or picked.get("value") or picked.get("value_id"))
            attribute["source"] = source
            changed = True
        if not _normalize_text(attribute.get("default_value_id") or attribute.get("default_value_name")):
            sales_restricted.append(f"sales_attr_default_missing:{attr_name}")
        refreshed_attributes.append(attribute)
    expected_mode = "simple" if not refreshed_attributes else ("single_default_combo" if not sales_restricted else "restricted")
    expected_combo = [
        {
            "attr_id": attribute.get("attr_id"),
            "attr_name": attribute.get("name") or _normalize_text(attribute.get("attr_id")),
            "attr_value_id": attribute.get("default_value_id"),
            "attr_value_name": attribute.get("default_value_name"),
        }
        for attribute in refreshed_attributes
        if _normalize_text(attribute.get("default_value_id") or attribute.get("default_value_name"))
    ]
    if sales_rule.get("attributes") != refreshed_attributes:
        sales_rule["attributes"] = refreshed_attributes
        changed = True
    if sales_rule.get("mode") != expected_mode:
        sales_rule["mode"] = expected_mode
        changed = True
    if sales_rule.get("default_combo") != expected_combo:
        sales_rule["default_combo"] = expected_combo
        changed = True
    existing_reasons = [
        _normalize_text(reason)
        for reason in (profile.get("restricted_reasons") or [])
        if _normalize_text(reason) and not _normalize_text(reason).startswith("sales_attr_default_missing:")
    ]
    refreshed_reasons = existing_reasons + sales_restricted
    if profile.get("restricted_reasons") != refreshed_reasons:
        profile["restricted_reasons"] = refreshed_reasons
        changed = True
    supported = _infer_supported(refreshed_reasons)
    if bool(profile.get("supported_for_batch_v1")) != supported:
        profile["supported_for_batch_v1"] = supported
        changed = True
    system_autofill = profile.get("system_autofill") if isinstance(profile.get("system_autofill"), dict) else {}
    if system_autofill.get("sales_attributes") != expected_combo:
        system_autofill["sales_attributes"] = expected_combo
        changed = True
    sku_defaults = system_autofill.get("sku_defaults") if isinstance(system_autofill.get("sku_defaults"), dict) else {}
    expected_easyswitch = 0 if expected_mode == "simple" else 1
    if sku_defaults.get("mode") != expected_mode:
        sku_defaults["mode"] = expected_mode
        changed = True
    if sku_defaults.get("easyswitch") != expected_easyswitch:
        sku_defaults["easyswitch"] = expected_easyswitch
        changed = True
    if sku_defaults:
        system_autofill["sku_defaults"] = sku_defaults
    if system_autofill:
        profile["system_autofill"] = system_autofill
    profile["sales_attr_rule"] = sales_rule
    return profile, changed


def load_profile(cat_id: Any) -> Dict[str, Any] | None:
    ensure_rules_storage()
    cid = _normalize_text(cat_id)
    if not cid:
        return None
    path = profiles_dir() / f"{cid}.json"
    if not path.exists():
        return None
    profile = _read_json_file(path, None)
    if not isinstance(profile, dict) or not profile:
        return profile
    refreshed, changed = _refresh_profile_defaults(profile, load_field_catalog())
    if changed:
        _write_json_file_if_changed(path, refreshed)
    return refreshed


def _listify(raw: Any) -> List[Any]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
        except Exception:
            return []
        return _listify(parsed)
    if isinstance(raw, dict):
        if isinstance(raw.get("list"), list):
            return raw["list"]
        if isinstance(raw.get("values"), list):
            return raw["values"]
        return [value for value in raw.values() if value is not None]
    return []


def _normalize_value_candidates(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, list):
        list_candidates = raw
    elif isinstance(raw, dict):
        list_candidates = []
        for key in (
            "value_list",
            "valueList",
            "value_info_list",
            "valueInfoList",
            "values_list",
            "valuesList",
            "value_arr",
            "valueArr",
            "attribute_value_info_list",
            "attributeValueInfoList",
            "attr_value_list",
            "attrValueList",
            "attr_values",
            "attrValues",
            "property_value_list",
            "propertyValueList",
            "options",
            "option_list",
            "optionList",
            "items",
        ):
            found = raw.get(key)
            if isinstance(found, list) and found:
                list_candidates = found
                break
        if not list_candidates and any(key in raw for key in ("id", "vid", "value_id", "valueId", "valueID", "name", "label", "value", "title", "text")):
            list_candidates = [raw]
    else:
        list_candidates = _listify(raw)
    normalized: List[Dict[str, Any]] = []
    for item in list_candidates:
        if item is None:
            continue
        if isinstance(item, (str, int, float, bool)):
            label = _normalize_text(item)
            if not label:
                continue
            normalized.append({"value_id": label, "name": label, "selected": False})
            continue
        if not isinstance(item, dict):
            continue
        label = _normalize_text(
            item.get("name")
            or item.get("value")
            or item.get("label")
            or item.get("title")
            or item.get("text")
            or item.get("spec_value_val")
            or item.get("specValueVal")
            or item.get("value_val")
            or item.get("valueVal")
            or item.get("id")
            or item.get("vid")
            or item.get("value_id")
            or item.get("valueId")
            or item.get("valueID")
        )
        value_id = _normalize_text(
            item.get("value_id")
            or item.get("valueId")
            or item.get("valueID")
            or item.get("vid")
            or item.get("id")
            or label
        )
        if not label:
            continue
        normalized.append(
            {
                **item,
                "value_id": value_id or label,
                "name": label,
                "selected": _bool_flag(item.get("is_selected") or item.get("isSelected") or item.get("selected")),
            }
        )
    return normalized


def _normalize_product_attr(item: Dict[str, Any]) -> Dict[str, Any] | None:
    attr_id = _normalize_text(item.get("id") or item.get("attr_id") or item.get("attribute_id") or item.get("attrId"))
    name = _normalize_text(item.get("name") or item.get("attribute_name") or item.get("attribute_name_en") or attr_id)
    if not attr_id or not name:
        return None
    has_values = "values" in item or any(
        key in item
        for key in (
            "value_list",
            "valueList",
            "attr_values",
            "attrValueList",
            "option_list",
            "optionList",
            "items",
        )
    )
    values = _normalize_value_candidates(item) if has_values else []
    default_text = _normalize_text(
        item.get("default")
        or item.get("default_value")
        or item.get("defaultValue")
        or item.get("value_default")
        or item.get("valueDefault")
        or item.get("value")
    )
    return {
        "attr_id": attr_id,
        "name": name,
        "required": _bool_flag(item.get("is_requried") or item.get("is_required") or item.get("required")),
        "multiple": has_values and _bool_flag(item.get("is_multiple_selection") or item.get("multiple")),
        "has_values": has_values,
        "type": _normalize_text(item.get("type")),
        "values": values,
        "default_text": default_text,
    }


def _normalize_sales_attr(item: Dict[str, Any]) -> Dict[str, Any] | None:
    attr_id = _normalize_text(item.get("attribute_id") or item.get("attr_id") or item.get("id"))
    name = _normalize_text(item.get("attribute_name") or item.get("attribute_name_en") or item.get("name") or attr_id)
    if not attr_id or not name:
        return None
    values = _normalize_value_candidates(item)
    if not values:
        ids = _listify(
            item.get("spec_value_ids")
            or item.get("specValueIds")
            or item.get("value_ids")
            or item.get("valueIds")
            or item.get("ids")
        )
        labels = _listify(
            item.get("spec_value_vals")
            or item.get("specValueVals")
            or item.get("value_vals")
            or item.get("valueVals")
        )
        values = []
        for index in range(max(len(ids), len(labels))):
            value_id = _normalize_text(ids[index] if index < len(ids) else "")
            label = _normalize_text(labels[index] if index < len(labels) else value_id)
            if not value_id and not label:
                continue
            values.append({"value_id": value_id or label, "name": label or value_id, "selected": False})
    return {
        "attr_id": attr_id,
        "name": name,
        "required": True,
        "multiple": False,
        "values": values,
    }


def _normalize_brands(raw: Any) -> List[Dict[str, Any]]:
    if isinstance(raw, dict):
        brands = raw.get("brands") or raw.get("brand_list") or raw.get("brandList") or raw.get("list") or raw
    else:
        brands = raw
    list_brands = _listify(brands)
    normalized = []
    for item in list_brands:
        if item is None:
            continue
        if isinstance(item, (str, int, float, bool)):
            name = _normalize_text(item)
            if not name:
                continue
            normalized.append({"id": name, "name": name})
            continue
        if not isinstance(item, dict):
            continue
        brand_id = _normalize_text(item.get("id") or item.get("brand_id") or item.get("brandId"))
        name = _normalize_text(item.get("name") or item.get("brand_name") or item.get("brandName") or brand_id)
        if not brand_id and not name:
            continue
        normalized.append({**item, "id": brand_id or name, "name": name or brand_id})
    return normalized


def _normalize_certifications(raw: Any) -> List[Dict[str, Any]]:
    list_items = _listify(raw)
    normalized = []
    for item in list_items:
        if not isinstance(item, dict):
            continue
        cert_id = _normalize_text(
            item.get("id")
            or item.get("certification_id")
            or item.get("certificationId")
            or item.get("cert_id")
            or item.get("certId")
        )
        if not cert_id:
            continue
        normalized.append(
            {
                "id": cert_id,
                "name": _normalize_text(item.get("name") or item.get("certification_name") or item.get("certName") or cert_id),
                "required": _bool_flag(item.get("is_required") or item.get("required")),
                "details": _normalize_text(item.get("document_details") or item.get("documentDetails") or item.get("detail")),
            }
        )
    return normalized


def _match_safe_default(attr_name: str, values: Iterable[Dict[str, Any]], field_catalog: Dict[str, Any]) -> Dict[str, Any] | None:
    normalized_name = _normalize_key(attr_name)
    if not normalized_name:
        return None
    groups = field_catalog.get("safe_enum_defaults") or {}
    for group in groups.values():
        aliases = [_normalize_key(alias) for alias in group.get("aliases") or []]
        if not any(alias and alias in normalized_name for alias in aliases):
            continue
        preferences = [_normalize_key(value) for value in group.get("preferred_values") or []]
        by_key = {
            _normalize_key(candidate.get("name") or candidate.get("value") or candidate.get("value_id")): candidate
            for candidate in values
            if isinstance(candidate, dict)
        }
        for preference in preferences:
            hit = by_key.get(preference)
            if hit:
                return hit
    return None


def _pick_enum_default(attr_name: str, values: List[Dict[str, Any]], field_catalog: Dict[str, Any]) -> Tuple[Dict[str, Any] | None, str]:
    selected = [value for value in values if _bool_flag(value.get("selected"))]
    if len(selected) == 1:
        return selected[0], "template_selected"
    if len(values) == 1:
        return values[0], "single_candidate"
    safe_hit = _match_safe_default(attr_name, values, field_catalog)
    if safe_hit:
        return safe_hit, "safe_candidate"
    return None, ""


def _build_common_field_defaults(field_catalog: Dict[str, Any]) -> Dict[str, Any]:
    defaults = field_catalog.get("common_field_defaults")
    if isinstance(defaults, dict):
        return deepcopy(defaults)
    return {}


def _build_field_label_map(field_catalog: Dict[str, Any], profiles: List[Dict[str, Any]]) -> Dict[str, str]:
    label_map: Dict[str, str] = {}
    for field in field_catalog.get("base_required_fields") or []:
        key = _normalize_text(field.get("key"))
        if key:
            label_map[key] = _normalize_text(field.get("label")) or key
    for key, config in (field_catalog.get("common_field_defaults") or {}).items():
        normalized_key = _normalize_text(config.get("key") or key)
        if normalized_key and normalized_key not in label_map:
            label_map[normalized_key] = _normalize_text(config.get("label")) or normalized_key
    for profile in profiles:
        for field in profile.get("user_required_fields") or []:
            key = _normalize_text(field.get("key"))
            if key and key not in label_map:
                label_map[key] = _normalize_text(field.get("label")) or key
    return label_map


def _contract_common_defaults(profile: Dict[str, Any], label_map: Dict[str, str]) -> List[Dict[str, Any]]:
    items = []
    for key, config in (profile.get("system_autofill", {}).get("common_fields") or {}).items():
        normalized_key = _normalize_text(config.get("key") or key)
        if not normalized_key:
            continue
        items.append(
            {
                "key": normalized_key,
                "label": label_map.get(normalized_key) or normalized_key,
                "strategy": _normalize_text(config.get("strategy")),
                "value": _normalize_text(config.get("value")),
                "description": _normalize_text(config.get("description")),
            }
        )
    return items


def _contract_brand_summary(profile: Dict[str, Any]) -> Dict[str, Any]:
    brand_rule = profile.get("brand_rule") or {}
    return {
        "mode": _normalize_text(brand_rule.get("mode")) or "user_required",
        "default_brand_id": _normalize_text(brand_rule.get("default_brand_id")),
        "default_brand_name": _normalize_text(brand_rule.get("default_brand_name")),
        "choice_count": len(brand_rule.get("choices") or []),
    }


def _contract_profile_summary(profile: Dict[str, Any], label_map: Dict[str, str]) -> Dict[str, Any]:
    return {
        "cat_id": _normalize_text(profile.get("cat_id")),
        "path_text": _normalize_text(profile.get("path_text")),
        "supported_for_batch_v1": bool(profile.get("supported_for_batch_v1")),
        "restricted_reasons": list(profile.get("restricted_reasons") or []),
        "required_fields": deepcopy(profile.get("user_required_fields") or []),
        "system_autofill": {
            "common_fields": _contract_common_defaults(profile, label_map),
            "product_attributes": deepcopy(profile.get("system_autofill", {}).get("product_attributes") or []),
            "sales_attributes": deepcopy(profile.get("system_autofill", {}).get("sales_attributes") or []),
            "brand": _contract_brand_summary(profile),
            "sku_defaults": deepcopy(profile.get("system_autofill", {}).get("sku_defaults") or {}),
        },
    }


def _build_brand_rule(brands: List[Dict[str, Any]]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    normalized = [brand for brand in brands if _normalize_text(brand.get("id"))]
    brand_rule: Dict[str, Any] = {
        "mode": "user_required",
        "default_brand_id": "",
        "default_brand_name": "",
        "choices": normalized,
    }
    user_required: List[Dict[str, Any]] = []
    if len(normalized) == 1:
        brand = normalized[0]
        brand_rule.update(
            {
                "mode": "autofill_single",
                "default_brand_id": _normalize_text(brand.get("id")),
                "default_brand_name": _normalize_text(brand.get("name")),
            }
        )
        return brand_rule, user_required
    user_required.append(
        {
            "key": "brand_id",
            "label": "\u54c1\u724c",
            "group": "brand",
            "required": True,
            "source": "brand",
            "description": "\u7c7b\u76ee\u672a\u547d\u4e2d\u552f\u4e00\u9ed8\u8ba4\u54c1\u724c\uff0c\u8bf7\u4eba\u5de5\u63d0\u4f9b\u54c1\u724c ID",
            "options": [
                {"value": _normalize_text(brand.get("id")), "label": _normalize_text(brand.get("name"))}
                for brand in normalized[:200]
            ],
        }
    )
    return brand_rule, user_required


def _build_product_attr_rules(items: List[Dict[str, Any]], field_catalog: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    autofill = []
    user_required = []
    omitted = []
    for item in items:
        if not item:
            continue
        required = bool(item.get("required"))
        values = item.get("values") if isinstance(item.get("values"), list) else []
        attr_id = _normalize_text(item.get("attr_id"))
        attr_name = _normalize_text(item.get("name")) or attr_id
        if not required:
            omitted.append({"key": f"attr_{attr_id}", "label": attr_name, "source": "product_attr", "reason": "optional"})
            continue
        default_text = _normalize_text(item.get("default_text"))
        if default_text:
            autofill.append(
                {
                    "key": f"attr_{attr_id}",
                    "attr_id": attr_id,
                    "attr_name": attr_name,
                    "attr_value_id": default_text,
                    "attr_value_name": default_text,
                    "source": "template_default_text",
                }
            )
            continue
        if values:
            picked, source = _pick_enum_default(attr_name, values, field_catalog)
            if picked:
                autofill.append(
                    {
                        "key": f"attr_{attr_id}",
                        "attr_id": attr_id,
                        "attr_name": attr_name,
                        "attr_value_id": _normalize_text(picked.get("value_id") or picked.get("id") or picked.get("name")),
                        "attr_value_name": _normalize_text(picked.get("name") or picked.get("value") or picked.get("value_id")),
                        "source": source,
                    }
                )
                continue
            user_required.append(
                {
                    "key": f"attr_{attr_id}",
                    "label": attr_name,
                    "group": "product_attr",
                    "required": True,
                    "source": "product_attr",
                    "attr_id": attr_id,
                    "input_type": "enum",
                    "multiple": bool(item.get("multiple")),
                    "options": [
                        {
                            "value": _normalize_text(value.get("value_id") or value.get("id") or value.get("name")),
                            "label": _normalize_text(value.get("name") or value.get("value") or value.get("value_id")),
                        }
                        for value in values[:200]
                    ],
                }
            )
            continue
        user_required.append(
            {
                "key": f"attr_{attr_id}",
                "label": attr_name,
                "group": "product_attr",
                "required": True,
                "source": "product_attr",
                "attr_id": attr_id,
                "input_type": "text",
                "multiple": False,
            }
        )
    return autofill, user_required, omitted


def _sanitize_sales_attr_options(attribute: Dict[str, Any]) -> List[Dict[str, Any]]:
    options = attribute.get("options") if isinstance(attribute.get("options"), list) else []
    attr_id = _normalize_text(attribute.get("attr_id"))
    attr_name = _normalize_text(attribute.get("name"))
    placeholders = {
        _normalize_key(attr_id),
        _normalize_key(attr_name),
        _normalize_key(f"spxx_{attr_id}") if attr_id else "",
    }
    cleaned: List[Dict[str, Any]] = []
    seen = set()
    for item in options:
        if not isinstance(item, dict):
            continue
        value = _normalize_text(item.get("value") or item.get("value_id") or item.get("id"))
        label = _normalize_text(item.get("label") or item.get("name") or item.get("value") or item.get("value_id") or item.get("id"))
        if not value and not label:
            continue
        norm_value = _normalize_key(value)
        norm_label = _normalize_key(label)
        if norm_label in placeholders and (not norm_value or norm_value in placeholders):
            continue
        dedupe_key = (value, label)
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        cleaned.append({"value": value or label, "label": label or value})
    return cleaned


def _match_safe_text_default(attr_name: str, field_catalog: Dict[str, Any]) -> str:
    normalized_name = _normalize_key(attr_name)
    if not normalized_name:
        return ""
    groups = field_catalog.get("safe_text_defaults") or {}
    for group in groups.values():
        aliases = [_normalize_key(alias) for alias in group.get("aliases") or []]
        if any(alias and alias in normalized_name for alias in aliases):
            return _normalize_text(group.get("default_value"))
    return ""


def _is_placeholder_default_value(value: Any) -> bool:
    text = _normalize_text(value)
    return bool(text) and set(text) == {"?"}


def _pick_sales_attr_default(attr_name: str, values: List[Dict[str, Any]], field_catalog: Dict[str, Any]) -> Tuple[Dict[str, Any] | None, str]:
    if values:
        picked, source = _pick_enum_default(attr_name, values, field_catalog)
        if picked:
            return picked, source
    text_default = _match_safe_text_default(attr_name, field_catalog)
    if text_default:
        return {"value_id": text_default, "name": text_default}, "safe_text_default"
    return None, ""


def _build_sales_attr_rule(items: List[Dict[str, Any]], field_catalog: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
    if not items:
        return {"mode": "simple", "default_combo": [], "attributes": []}, []
    attributes = []
    restricted_reasons = []
    for item in items:
        attr_id = _normalize_text(item.get("attr_id"))
        attr_name = _normalize_text(item.get("name")) or attr_id
        raw_values = item.get("values") if isinstance(item.get("values"), list) else []
        values = _sanitize_sales_attr_options({"attr_id": attr_id, "name": attr_name, "options": raw_values})
        picked, source = _pick_sales_attr_default(attr_name, values, field_catalog)
        if not picked:
            restricted_reasons.append(f"sales_attr_default_missing:{attr_name}")
            attributes.append(
                {
                    "attr_id": attr_id,
                    "name": attr_name,
                    "default_value_id": "",
                    "default_value_name": "",
                    "source": "",
                    "options": values,
                }
            )
            continue
        attributes.append(
            {
                "attr_id": attr_id,
                "name": attr_name,
                "default_value_id": _normalize_text(picked.get("value_id") or picked.get("id") or picked.get("name")),
                "default_value_name": _normalize_text(picked.get("name") or picked.get("value") or picked.get("value_id")),
                "source": source,
                "options": values,
            }
        )
    return {
        "mode": "single_default_combo" if not restricted_reasons else "restricted",
        "default_combo": [
            {
                "attr_id": attribute.get("attr_id"),
                "attr_name": attribute.get("name"),
                "attr_value_id": attribute.get("default_value_id"),
                "attr_value_name": attribute.get("default_value_name"),
            }
            for attribute in attributes
            if _normalize_text(attribute.get("default_value_id"))
        ],
        "attributes": attributes,
    }, restricted_reasons


def _infer_supported(restricted_reasons: List[str]) -> bool:
    return not restricted_reasons


def _build_profile_for_category(category: Dict[str, Any], template_data: Dict[str, Any], field_catalog: Dict[str, Any]) -> Dict[str, Any]:
    raw_product_attrs = template_data.get("product_attr_arr") if isinstance(template_data, dict) else []
    raw_sales_attrs = template_data.get("pro_main_arr") if isinstance(template_data, dict) else []
    product_attrs = [item for item in (_normalize_product_attr(raw) for raw in _listify(raw_product_attrs)) if item]
    sales_attrs = [item for item in (_normalize_sales_attr(raw) for raw in _listify(raw_sales_attrs)) if item]
    product_autofill, product_user_required, product_omitted = _build_product_attr_rules(product_attrs, field_catalog)
    sales_attr_rule, sales_restricted = _build_sales_attr_rule(sales_attrs, field_catalog)
    brands = _normalize_brands(template_data.get("brands") if isinstance(template_data, dict) else [])
    brand_rule, brand_user_required = _build_brand_rule(brands)
    certifications = _normalize_certifications(template_data.get("certifications") if isinstance(template_data, dict) else [])
    required_certifications = [item for item in certifications if item.get("required")]
    restricted_reasons = list(sales_restricted)
    if required_certifications:
        restricted_reasons.extend(f"required_certification:{item.get('name') or item.get('id')}" for item in required_certifications)
    user_required_fields = deepcopy(field_catalog.get("base_required_fields") or [])
    user_required_fields.extend(product_user_required)
    user_required_fields.extend(brand_user_required)
    common_defaults = _build_common_field_defaults(field_catalog)
    return {
        "cat_id": _normalize_text(category.get("cat_id")),
        "path": list(category.get("path") or []),
        "path_text": _normalize_text(category.get("path_text")),
        "supported_for_batch_v1": _infer_supported(restricted_reasons),
        "restricted_reasons": restricted_reasons,
        "user_required_fields": user_required_fields,
        "system_autofill": {
            "common_fields": common_defaults,
            "product_attributes": product_autofill,
            "sales_attributes": sales_attr_rule.get("default_combo") or [],
            "sku_defaults": {
                "mode": sales_attr_rule.get("mode"),
                "easyswitch": 0 if sales_attr_rule.get("mode") == "simple" else 1,
                "identifier_type": {"strategy": "infer_from_identifier_code"},
            },
        },
        "omitted_fields": product_omitted,
        "brand_rule": brand_rule,
        "cert_rule": {"required": required_certifications, "all": certifications},
        "sales_attr_rule": sales_attr_rule,
    }


def _token_refresh_cache_key(user: Any, token: Any) -> str:
    return f"{_normalize_text(user)}::{_normalize_text(token)}"


def _get_cached_scan_token(user: Any, token: Any) -> str:
    key = _token_refresh_cache_key(user, token)
    if not key.strip(":"):
        return ""
    with _TOKEN_REFRESH_LOCK:
        return _TOKEN_REFRESH_CACHE.get(key, "")


def _cache_scan_token(user: Any, source_token: Any, resolved_token: Any) -> None:
    user_text = _normalize_text(user)
    source_text = _normalize_text(source_token)
    resolved_text = _normalize_text(resolved_token)
    if not user_text or not source_text or not resolved_text:
        return
    with _TOKEN_REFRESH_LOCK:
        _TOKEN_REFRESH_CACHE[_token_refresh_cache_key(user_text, source_text)] = resolved_text
        _TOKEN_REFRESH_CACHE[_token_refresh_cache_key(user_text, resolved_text)] = resolved_text


def _is_invalid_token_response(data: Dict[str, Any] | None) -> bool:
    if not isinstance(data, dict):
        return False
    code = _normalize_text(data.get("code"))
    msg = _normalize_text(data.get("msg")).lower()
    if code != "2":
        return False
    return "invalid token" in msg or "expired" in msg


def _exchange_password_for_token(user: Any, password: Any) -> str:
    user_text = _normalize_text(user)
    password_text = _normalize_text(password)
    if not user_text or not password_text:
        return ""
    api_root = (os.getenv("TOPM_API_ROOT", "") or "").strip().rstrip("/")
    if not api_root:
        base = (os.getenv("TOPM_BASE_URL", "https://topm.tech") or "").strip().rstrip("/")
        api_root = f"{base}/api"
    url = f"{api_root}/seller/token.php?action=get_token"
    connect_timeout, read_timeout = _scan_request_timeouts()
    try:
        resp = requests.post(url, data={"user": user_text, "pass": password_text}, timeout=(connect_timeout, read_timeout))
        data = resp.json()
    except (requests.RequestException, ValueError):
        return ""
    if _normalize_text(data.get("code")) != "0":
        return ""
    return _normalize_text((data.get("data") or {}).get("token"))


def _scan_request_timeouts() -> Tuple[float, float]:
    connect_timeout = float(os.getenv("TIKTOK_RULES_SCAN_CONNECT_TIMEOUT", "5") or 5)
    read_timeout = float(os.getenv("TIKTOK_RULES_SCAN_READ_TIMEOUT", "12") or 12)
    if connect_timeout <= 0:
        connect_timeout = 5.0
    if read_timeout <= 0:
        read_timeout = 12.0
    return connect_timeout, read_timeout


def _post_scan_json(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    connect_timeout, read_timeout = _scan_request_timeouts()
    try:
        _, data = post_json(
            "tiktok.php",
            action,
            payload,
            connect_timeout=connect_timeout,
            read_timeout=read_timeout,
        )
    except TypeError:
        _, data = post_json("tiktok.php", action, payload)
    return data if isinstance(data, dict) else {"code": "1", "msg": "invalid upstream payload", "data": {}}


def _scan_stop_response() -> Dict[str, Any]:
    return {"code": "499", "msg": "scan stop requested", "data": {}}


def _call_tiktok_upstream(action: str, payload: Dict[str, Any], *, job_id: str | None = None) -> Dict[str, Any]:
    if job_id and _scan_stop_requested(job_id):
        return _scan_stop_response()
    request_payload = dict(payload or {})
    user_text = _normalize_text(request_payload.get("user"))
    provided_token = _normalize_text(request_payload.get("token"))
    cached_token = _get_cached_scan_token(user_text, provided_token)
    if cached_token:
        request_payload["token"] = cached_token
    result = _post_scan_json(action, request_payload)
    if job_id and _scan_stop_requested(job_id):
        return _scan_stop_response()
    if not _is_invalid_token_response(result):
        return result
    if job_id and _scan_stop_requested(job_id):
        return _scan_stop_response()
    fresh_token = _exchange_password_for_token(user_text, provided_token)
    if not fresh_token:
        return result
    _cache_scan_token(user_text, provided_token, fresh_token)
    if job_id and _scan_stop_requested(job_id):
        return _scan_stop_response()
    retry_payload = dict(request_payload)
    retry_payload["token"] = fresh_token
    return _post_scan_json(action, retry_payload)


def _normalize_category_item(item: Dict[str, Any], parent: Dict[str, Any] | None) -> Dict[str, Any] | None:
    cat_id = _normalize_text(item.get("cat_id") or item.get("catId"))
    name = _normalize_text(item.get("cat_name") or item.get("catName") or cat_id)
    if not cat_id or not name:
        return None
    parent_path = list(parent.get("path") or []) if parent else []
    parent_ids = list(parent.get("path_ids") or []) if parent else []
    return {
        "cat_id": cat_id,
        "cat_name": name,
        "parent_id": _normalize_text(parent.get("cat_id")) if parent else "0",
        "path": parent_path + [name],
        "path_ids": parent_ids + [cat_id],
        "path_text": " > ".join(parent_path + [name]),
        "level": len(parent_path) + 1,
        "is_leaf": _bool_flag(item.get("is_leaf")),
        "product_type_id": _normalize_text(
            item.get("product_type_id")
            or item.get("productTypeId")
            or item.get("type_id")
            or item.get("typeId")
        ),
    }


def _remove_stale_profiles(valid_cat_ids: Iterable[str]) -> None:
    keep = {_normalize_text(cat_id) for cat_id in valid_cat_ids if _normalize_text(cat_id)}
    for path in profiles_dir().glob("*.json"):
        if path.stem not in keep:
            try:
                path.unlink()
            except OSError:
                continue


def _build_scan_scope(base_payload: Dict[str, Any]) -> Dict[str, Any]:
    root_cat_id = _normalize_text(base_payload.get("root_cat_id")) or "0"
    template_cat_ids = _normalize_cat_id_list(base_payload.get("template_cat_ids") or base_payload.get("cat_ids"))
    max_leaf_categories = _positive_int(base_payload.get("max_leaf_categories") or base_payload.get("max_leaves"))
    if template_cat_ids:
        mode = "targeted"
    elif root_cat_id != "0" or max_leaf_categories:
        mode = "smoke"
    else:
        mode = "full"
    return {
        "mode": mode,
        "root_cat_id": root_cat_id,
        "template_cat_ids": template_cat_ids,
        "max_leaf_categories": max_leaf_categories,
        "full_scan": mode == "full",
    }


def _load_existing_category_map() -> Dict[str, Dict[str, Any]]:
    data = load_category_tree()
    items = data.get("categories") if isinstance(data, dict) else []
    result: Dict[str, Dict[str, Any]] = {}
    for item in _listify(items):
        cat_id = _normalize_text(item.get("cat_id")) if isinstance(item, dict) else ""
        if not cat_id:
            continue
        result[cat_id] = item
    return result


def _make_scan_seed_leaf(cat_id: str) -> Dict[str, Any]:
    cid = _normalize_text(cat_id)
    return {
        "cat_id": cid,
        "cat_name": cid,
        "parent_id": "0",
        "path": [cid],
        "path_ids": [cid],
        "path_text": cid,
        "level": 1,
        "is_leaf": True,
        "product_type_id": "",
    }


def _create_scan_job(scope: Dict[str, Any] | None = None) -> Dict[str, Any]:
    global _LATEST_SCAN_JOB_ID
    job_id = uuid.uuid4().hex
    job = {
        "job_id": job_id,
        "status": "pending",
        "stage": "queued",
        "progress": 0,
        "done": 0,
        "total": 0,
        "error": "",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
        "summary": {},
        "failures": [],
        "logs": [],
        "stop_requested": False,
        "scope": deepcopy(scope or {}),
    }
    with _SCAN_LOCK:
        _SCAN_JOBS[job_id] = job
        _LATEST_SCAN_JOB_ID = job_id
    return deepcopy(job)


def _update_scan_job(job_id: str, **patch: Any) -> Dict[str, Any]:
    with _SCAN_LOCK:
        job = _SCAN_JOBS.get(job_id)
        if not job:
            job = {
                "job_id": job_id,
                "status": "pending",
                "stage": "queued",
                "progress": 0,
                "done": 0,
                "total": 0,
                "error": "",
                "created_at": _now_iso(),
                "updated_at": _now_iso(),
                "summary": {},
                "failures": [],
                "logs": [],
                "stop_requested": False,
                "scope": {},
            }
            _SCAN_JOBS[job_id] = job
        job.update(patch)
        job["updated_at"] = _now_iso()
        return deepcopy(job)


def _append_scan_log(job_id: str, message: str) -> None:
    with _SCAN_LOCK:
        job = _SCAN_JOBS.get(job_id)
        if not job:
            return
        logs = list(job.get("logs") or [])
        logs.append(f"{_now_iso()} {message}")
        if len(logs) > 300:
            logs = logs[-300:]
        job["logs"] = logs
        job["updated_at"] = _now_iso()


def get_scan_job(job_id: str | None = None) -> Dict[str, Any] | None:
    with _SCAN_LOCK:
        effective_id = _normalize_text(job_id) or _LATEST_SCAN_JOB_ID
        if not effective_id:
            return None
        job = _SCAN_JOBS.get(effective_id)
        return deepcopy(job) if job else None


def request_scan_stop(job_id: str | None = None) -> Dict[str, Any] | None:
    effective_id = _normalize_text(job_id)
    if not effective_id:
        current = get_scan_job()
        effective_id = _normalize_text(current.get("job_id")) if current else ""
    if not effective_id:
        return None
    job = get_scan_job(effective_id)
    if not job:
        return None
    status = _normalize_text(job.get("status"))
    if status in {"completed", "failed", "stopped"}:
        return job
    if status == "pending":
        _append_scan_log(effective_id, "scan stopped before execution")
        return _update_scan_job(
            effective_id,
            stop_requested=True,
            status="stopped",
            stage="stopped",
            progress=100,
            error="stopped by user",
        )
    _append_scan_log(effective_id, "stop requested by user; waiting for current upstream request to finish")
    return _update_scan_job(effective_id, stop_requested=True, status="stopping", stage="stopping")


def _scan_category_tree(base_payload: Dict[str, Any], job_id: str, scope: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], List[Dict[str, Any]]]:
    categories: Dict[str, Dict[str, Any]] = {}
    leaves: List[Dict[str, Any]] = []
    failures: List[Dict[str, Any]] = []
    template_cat_ids = _normalize_cat_id_list(scope.get("template_cat_ids"))
    if template_cat_ids:
        leaves = [_make_scan_seed_leaf(cat_id) for cat_id in template_cat_ids]
        categories = {leaf["cat_id"]: leaf for leaf in leaves}
        _append_scan_log(job_id, f"targeted scan: {len(leaves)} category ids")
        _update_scan_job(job_id, stage="scan_categories", total=len(leaves), done=len(leaves), progress=25)
        return list(categories.values()), leaves, failures

    root_cat_id = _normalize_text(scope.get("root_cat_id")) or "0"
    max_leaf_categories = _positive_int(scope.get("max_leaf_categories"))
    queue: List[Dict[str, Any] | None] = [None] if root_cat_id == "0" else [{
        "cat_id": root_cat_id,
        "cat_name": root_cat_id,
        "parent_id": "0",
        "path": [root_cat_id],
        "path_ids": [root_cat_id],
        "path_text": root_cat_id,
        "level": 1,
        "is_leaf": False,
        "product_type_id": "",
    }]
    seen = set()
    while queue:
        if _scan_stop_requested(job_id):
            _append_scan_log(job_id, "stop acknowledged during category scan")
            break
        if max_leaf_categories and len(leaves) >= max_leaf_categories:
            break
        parent = queue.pop(0)
        parent_id = _normalize_text(parent.get("cat_id")) if isinstance(parent, dict) else "0"
        payload = {**base_payload, "cat_id": parent_id}
        try:
            response = _call_tiktok_upstream("get_select_category_pro", payload, job_id=job_id)
        except requests.RequestException as exc:
            failures.append(
                {
                    "stage": "category_tree",
                    "cat_id": parent_id,
                    "path_text": _normalize_text(parent.get("path_text")) if isinstance(parent, dict) else "",
                    "msg": str(exc),
                }
            )
            _append_scan_log(job_id, f"category fetch failed: cat_id={parent_id} msg={str(exc)[:120]}")
            continue
        if _normalize_text(response.get("code")) == "499" or _scan_stop_requested(job_id):
            _append_scan_log(job_id, "stop acknowledged after category request")
            break
        children_raw = response.get("data", {}).get("list") if isinstance(response.get("data"), dict) else []
        children = [item for item in (_normalize_category_item(raw, parent) for raw in _listify(children_raw)) if item]
        if parent and not children:
            parent["is_leaf"] = True
            categories[parent["cat_id"]] = parent
            leaves.append(parent)
            _append_scan_log(job_id, f"leaf found: {parent.get('path_text') or parent.get('cat_id')}")
            continue
        for child in children:
            if _scan_stop_requested(job_id):
                _append_scan_log(job_id, "stop acknowledged during child expansion")
                break
            cat_id = child["cat_id"]
            if cat_id in seen:
                continue
            seen.add(cat_id)
            categories[cat_id] = child
            if child["is_leaf"]:
                leaves.append(child)
                if len(leaves) <= 20 or len(leaves) % 50 == 0:
                    _append_scan_log(job_id, f"leaf queued: {child.get('path_text') or child.get('cat_id')} (#{len(leaves)})")
                if max_leaf_categories and len(leaves) >= max_leaf_categories:
                    break
            else:
                queue.append(child)
        _update_scan_job(
            job_id,
            stage="scan_categories",
            total=max(len(seen), 1),
            done=len(categories),
            progress=min(45, 5 + len(categories)),
        )
    return list(categories.values()), leaves, failures


def _template_scan_progress(done: int, total: int) -> int:
    return min(95, 45 + int(done * 50 / max(total, 1)))


def _ordered_template_failures(template_failures: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [deepcopy(template_failures[index]) for index in sorted(template_failures)]


def _fetch_template_response(
    index: int,
    leaf: Dict[str, Any],
    *,
    base_payload: Dict[str, Any],
    job_id: str,
) -> Dict[str, Any]:
    cat_id = _normalize_text(leaf.get("cat_id"))
    path_text = _normalize_text(leaf.get("path_text")) or cat_id
    try:
        response = _call_tiktok_upstream(
            "getAttributeTemplate",
            {**base_payload, "cat_id": cat_id},
            job_id=job_id,
        )
        return {
            "index": index,
            "leaf": leaf,
            "cat_id": cat_id,
            "path_text": path_text,
            "response": response,
        }
    except requests.RequestException as exc:
        return {
            "index": index,
            "leaf": leaf,
            "cat_id": cat_id,
            "path_text": path_text,
            "error": str(exc),
        }


def _run_scan_job(job_id: str, base_payload: Dict[str, Any]) -> None:
    ensure_rules_storage()
    scope = _build_scan_scope(base_payload)
    if _scan_stop_requested(job_id):
        summary = _persist_scan_outputs(
            job_id,
            scope,
            [],
            [],
            [],
            [],
            manifest_status="stopped",
            replace_tree=False,
            profile_stats={"new_profiles": 0, "changed_profiles": 0, "unchanged_profiles": 0},
        )
        _update_scan_job(job_id, status="stopped", stage="stopped", progress=100, done=0, total=0, error="stopped by user", summary=summary, failures=[], scope=scope)
        return
    _update_scan_job(job_id, status="running", stage="scan_categories", progress=1, done=0, total=0, error="", scope=scope)
    _append_scan_log(job_id, f"scan started: mode={scope.get('mode') or 'full'}")
    try:
        field_catalog = load_field_catalog()
        categories, leaves, failures = _scan_category_tree(base_payload, job_id, scope)
        total_leaves = len(leaves)
        if _scan_stop_requested(job_id):
            _append_scan_log(job_id, "scan stopped after category stage")
            summary = _persist_scan_outputs(
                job_id,
                scope,
                categories,
                leaves,
                [],
                failures,
                manifest_status="stopped",
                replace_tree=False,
                profile_stats={"new_profiles": 0, "changed_profiles": 0, "unchanged_profiles": 0},
            )
            _update_scan_job(job_id, status="stopped", stage="stopped", progress=100, done=0, total=total_leaves, error="stopped by user", summary=summary, failures=failures, scope=scope)
            return
        _update_scan_job(job_id, stage="scan_templates", progress=45, done=0, total=total_leaves, failures=failures)
        profile_results: Dict[int, Dict[str, Any]] = {}
        template_failures: Dict[int, Dict[str, Any]] = {}
        profile_stats = {"new_profiles": 0, "changed_profiles": 0, "unchanged_profiles": 0}
        processed_templates = 0
        next_submit_index = 0
        stop_logged = False
        template_payload_base = {**base_payload, "goods_id": _normalize_text(base_payload.get("goods_id")) or "0"}
        with ThreadPoolExecutor(max_workers=_TEMPLATE_SCAN_WORKERS, thread_name_prefix="tiktok-rules-template") as template_executor:
            in_flight: Dict[Any, int] = {}
            while next_submit_index < total_leaves or in_flight:
                while (
                    next_submit_index < total_leaves
                    and len(in_flight) < _TEMPLATE_SCAN_WORKERS
                    and not _scan_stop_requested(job_id)
                ):
                    leaf = leaves[next_submit_index]
                    display_index = next_submit_index + 1
                    cat_id = _normalize_text(leaf.get("cat_id"))
                    path_text = _normalize_text(leaf.get("path_text")) or cat_id
                    if display_index <= 20 or display_index % 50 == 0:
                        _append_scan_log(job_id, f"template scanning: {path_text} ({display_index}/{max(total_leaves, 1)})")
                    future = template_executor.submit(
                        _fetch_template_response,
                        display_index,
                        leaf,
                        base_payload=template_payload_base,
                        job_id=job_id,
                    )
                    in_flight[future] = display_index
                    next_submit_index += 1
                if _scan_stop_requested(job_id) and not stop_logged:
                    _append_scan_log(job_id, "stop acknowledged during template scan")
                    stop_logged = True
                if not in_flight:
                    break
                done_futures, _ = wait(tuple(in_flight.keys()), timeout=0.1, return_when=FIRST_COMPLETED)
                if not done_futures:
                    continue
                for future in done_futures:
                    in_flight.pop(future, None)
                    result = future.result()
                    processed_templates += 1
                    index = int(result.get("index") or processed_templates)
                    leaf = result.get("leaf") if isinstance(result.get("leaf"), dict) else {}
                    cat_id = _normalize_text(result.get("cat_id")) or _normalize_text(leaf.get("cat_id"))
                    path_text = _normalize_text(result.get("path_text")) or _normalize_text(leaf.get("path_text")) or cat_id
                    ordered_failures = failures + _ordered_template_failures(template_failures)
                    if result.get("error"):
                        template_failures[index] = {
                            "stage": "template",
                            "cat_id": cat_id,
                            "path_text": _normalize_text(leaf.get("path_text")),
                            "msg": str(result.get("error")),
                        }
                        ordered_failures = failures + _ordered_template_failures(template_failures)
                        _append_scan_log(job_id, f"template failed: {path_text} msg={str(result.get('error'))[:120]}")
                        _update_scan_job(
                            job_id,
                            done=processed_templates,
                            total=total_leaves,
                            progress=_template_scan_progress(processed_templates, total_leaves),
                            failures=ordered_failures,
                        )
                        continue
                    template_response = result.get("response") if isinstance(result.get("response"), dict) else {}
                    if _normalize_text(template_response.get("code")) == "499" or _scan_stop_requested(job_id):
                        if not stop_logged:
                            _append_scan_log(job_id, "stop acknowledged after template request")
                            stop_logged = True
                        _update_scan_job(
                            job_id,
                            done=processed_templates,
                            total=total_leaves,
                            progress=_template_scan_progress(processed_templates, total_leaves),
                            failures=ordered_failures,
                        )
                        continue
                    if _normalize_text(template_response.get("code")) != "0":
                        template_failures[index] = {
                            "stage": "template",
                            "cat_id": cat_id,
                            "path_text": _normalize_text(leaf.get("path_text")),
                            "msg": _normalize_text(template_response.get("msg")) or "template fetch failed",
                        }
                        ordered_failures = failures + _ordered_template_failures(template_failures)
                        _append_scan_log(job_id, f"template rejected: {path_text} msg={_normalize_text(template_response.get('msg')) or 'template fetch failed'}")
                        _update_scan_job(
                            job_id,
                            done=processed_templates,
                            total=total_leaves,
                            progress=_template_scan_progress(processed_templates, total_leaves),
                            failures=ordered_failures,
                        )
                        continue
                    profile = _build_profile_for_category(leaf, template_response.get("data") or {}, field_catalog)
                    profile_results[index] = profile
                    profile_path = profiles_dir() / f"{cat_id}.json"
                    had_existing = profile_path.exists()
                    changed = _write_json_file_if_changed(profile_path, profile)
                    if not had_existing:
                        profile_stats["new_profiles"] += 1
                        if index <= 20 or index % 50 == 0:
                            _append_scan_log(job_id, f"profile created: {path_text}")
                    elif changed:
                        profile_stats["changed_profiles"] += 1
                        if index <= 20 or index % 50 == 0:
                            _append_scan_log(job_id, f"profile updated: {path_text}")
                    else:
                        profile_stats["unchanged_profiles"] += 1
                        if index <= 20 or index % 50 == 0:
                            _append_scan_log(job_id, f"profile unchanged: {path_text}")
                    _update_scan_job(
                        job_id,
                        done=processed_templates,
                        total=total_leaves,
                        progress=_template_scan_progress(processed_templates, total_leaves),
                        failures=ordered_failures,
                    )
        profiles = [profile_results[index] for index in range(1, total_leaves + 1) if profile_results.get(index)]
        failures = failures + _ordered_template_failures(template_failures)
        stopped = _scan_stop_requested(job_id)
        if stopped:
            _append_scan_log(job_id, f"scan stopped: saved {len(profiles)} profiles")
        else:
            _append_scan_log(
                job_id,
                "scan completed: "
                f"profiles={len(profiles)} new={profile_stats.get('new_profiles', 0)} "
                f"changed={profile_stats.get('changed_profiles', 0)} unchanged={profile_stats.get('unchanged_profiles', 0)}"
            )
        summary = _persist_scan_outputs(
            job_id,
            scope,
            categories,
            leaves,
            profiles,
            failures,
            manifest_status="stopped" if stopped else "ready",
            replace_tree=bool(scope.get("full_scan")) and not stopped,
            profile_stats=profile_stats,
        )
        if stopped:
            _update_scan_job(job_id, status="stopped", stage="stopped", progress=100, done=len(profiles), total=len(leaves), error="stopped by user", summary=summary, failures=failures, scope=scope)
            return
        _update_scan_job(job_id, status="completed", stage="done", progress=100, done=len(profiles), total=len(leaves), summary=summary, failures=failures, scope=scope)
    except Exception as exc:
        _append_scan_log(job_id, f"scan error: {str(exc)[:200]}")
        _update_scan_job(job_id, status="failed", stage="error", error=str(exc), progress=100)


def start_scan_job(base_payload: Dict[str, Any], *, sync: bool = False) -> Dict[str, Any]:
    scope = _build_scan_scope(base_payload)
    job = _create_scan_job(scope=scope)
    if sync:
        _run_scan_job(job["job_id"], dict(base_payload or {}))
        return get_scan_job(job["job_id"]) or job
    _SCAN_EXECUTOR.submit(_run_scan_job, job["job_id"], dict(base_payload or {}))
    return job


def ensure_profiles_for_cat_ids(cat_ids: Iterable[Any], *, user: Any = "", token: Any = "") -> Dict[str, Any]:
    requested_cat_ids = _normalize_cat_id_list(list(cat_ids or []))
    missing_before = [cat_id for cat_id in requested_cat_ids if not load_profile(cat_id)]
    result = {
        "requested_cat_ids": requested_cat_ids,
        "missing_before": missing_before,
        "hydrated_cat_ids": [],
        "still_missing": list(missing_before),
        "job_id": "",
        "status": "skipped",
        "failures": [],
        "skip_reason": "",
    }
    if not missing_before:
        result["status"] = "ready"
        return result

    user_text = _normalize_text(user)
    token_text = _normalize_text(token)
    if not user_text or not token_text:
        result["skip_reason"] = "missing_credentials"
        return result

    job = start_scan_job({"user": user_text, "token": token_text, "template_cat_ids": missing_before}, sync=True)
    result["job_id"] = _normalize_text(job.get("job_id"))
    result["status"] = _normalize_text(job.get("status")) or "completed"
    result["failures"] = deepcopy(job.get("failures") or [])

    hydrated_cat_ids = [cat_id for cat_id in missing_before if load_profile(cat_id)]
    still_missing = [cat_id for cat_id in missing_before if cat_id not in hydrated_cat_ids]
    result["hydrated_cat_ids"] = hydrated_cat_ids
    result["still_missing"] = still_missing
    return result


def build_excel_contract(cat_ids: Iterable[Any]) -> Dict[str, Any]:
    field_catalog = load_field_catalog()
    base_fields = deepcopy(field_catalog.get("base_required_fields") or [])
    selected_profiles = []
    missing = []
    restricted = []
    field_map = {field.get("key"): field for field in base_fields if _normalize_text(field.get("key"))}
    for cat_id in cat_ids:
        cid = _normalize_text(cat_id)
        if not cid:
            continue
        profile = load_profile(cid)
        if not profile:
            missing.append(cid)
            continue
        selected_profiles.append(profile)
        if not profile.get("supported_for_batch_v1"):
            restricted.append({"cat_id": cid, "path_text": profile.get("path_text") or "", "reasons": profile.get("restricted_reasons") or []})
        for field in profile.get("user_required_fields") or []:
            key = _normalize_text(field.get("key"))
            if key and key not in field_map:
                field_map[key] = field
    label_map = _build_field_label_map(field_catalog, selected_profiles)
    profile_summaries = [_contract_profile_summary(profile, label_map) for profile in selected_profiles]
    return {
        "supported_for_batch_v1": not restricted and not missing,
        "fields": list(field_map.values()),
        "cat_ids": [_normalize_text(profile.get("cat_id")) for profile in selected_profiles],
        "restricted": restricted,
        "missing_profiles": missing,
        "profiles": profile_summaries,
        "summary": {
            "field_count": len(field_map),
            "profile_count": len(selected_profiles),
            "supported_profiles": sum(1 for item in profile_summaries if item.get("supported_for_batch_v1")),
            "restricted_profiles": sum(1 for item in profile_summaries if not item.get("supported_for_batch_v1")),
        },
    }


def build_excel_template(cat_ids: Iterable[Any]) -> Tuple[BytesIO, Dict[str, Any]]:
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    contract = build_excel_contract(cat_ids)
    fields = list(contract.get("fields") or [])
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "template"

    key_row = []
    label_row = []
    desc_row = []
    sample_map = {
        "cat_id": "101",
        "sku": "SKU001",
        "goods_name": "Demo Product",
        "price": "19.90",
        "stock": "10",
        "identifier_code": "123456789012",
        "image_bind_key": "SKU001",
    }
    sample_row = []

    for field in fields:
        key = _normalize_text(field.get("key"))
        label = _normalize_text(field.get("label")) or key
        desc = _normalize_text(field.get("description"))
        required = bool(field.get("required"))
        key_row.append(key)
        label_row.append(f"{label}{' *' if required else ''}")
        desc_row.append(desc)
        sample_row.append(sample_map.get(key, ""))

    if key_row:
        sheet.append(key_row)
        sheet.append(label_row)
        sheet.append(desc_row)
        sheet.append(sample_row)
    else:
        sheet.append(["cat_id", "sku", "goods_name", "price", "stock", "identifier_code", "image_bind_key"])

    header_fill = PatternFill("solid", fgColor="1F2937")
    note_fill = PatternFill("solid", fgColor="F8FAFC")
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = header_fill
    if sheet.max_row >= 2:
        for cell in sheet[2]:
            cell.font = Font(bold=True)
            cell.fill = note_fill

    sheet.freeze_panes = "A2"
    for index, column_cells in enumerate(sheet.iter_cols(1, sheet.max_column), start=1):
        width = max(len(str(cell.value or "")) for cell in column_cells)
        sheet.column_dimensions[sheet.cell(row=1, column=index).column_letter].width = min(max(width + 2, 12), 36)

    readme = workbook.create_sheet("readme")
    readme.append(["item", "value"])
    readme.append(["fill_rule", "Only fill necessary fields; safe defaults are auto-filled by category rules."])
    readme.append(["image_rule", "Supports SKU001/main.jpg, SKU001.jpg, SKU001-1.jpg, SKU001_1.jpg."])
    readme.append(["template_rows", "Row1=field key, Row2=label, Row3=description, Row4=sample."])
    readme.append(["cat_ids", ", ".join(contract.get("cat_ids") or [])])
    restricted = contract.get("restricted") or []
    missing_profiles = contract.get("missing_profiles") or []
    readme.append([
        "restricted",
        " | ".join(
            f"{_normalize_text(item.get('cat_id'))}:{'/'.join([_normalize_text(reason) for reason in (item.get('reasons') or []) if _normalize_text(reason)])}"
            for item in restricted
        ),
    ])
    readme.append(["missing_profiles", ", ".join(_normalize_text(item) for item in missing_profiles if _normalize_text(item))])
    for cell in readme[1]:
        cell.font = Font(bold=True)
        cell.fill = note_fill
    readme.column_dimensions["A"].width = 20
    readme.column_dimensions["B"].width = 100

    categories = workbook.create_sheet("categories")
    categories.append(["cat_id", "path_text", "supported_for_batch_v1", "required_field_count", "restricted_reasons"])
    for profile in contract.get("profiles") or []:
        categories.append(
            [
                _normalize_text(profile.get("cat_id")),
                _normalize_text(profile.get("path_text")),
                "yes" if profile.get("supported_for_batch_v1") else "no",
                len(profile.get("required_fields") or []),
                " / ".join(_normalize_text(reason) for reason in (profile.get("restricted_reasons") or []) if _normalize_text(reason)),
            ]
        )
    for cell in categories[1]:
        cell.font = Font(bold=True)
        cell.fill = note_fill
    for key in ("A", "B", "C", "D", "E"):
        categories.column_dimensions[key].width = 24 if key != "B" else 48

    autofill = workbook.create_sheet("autofill")
    autofill.append(["cat_id", "section", "key", "label", "value", "strategy", "description"])
    for profile in contract.get("profiles") or []:
        cat_id = _normalize_text(profile.get("cat_id"))
        system_autofill = profile.get("system_autofill") or {}
        for item in system_autofill.get("common_fields") or []:
            autofill.append(
                [
                    cat_id,
                    "common_field",
                    _normalize_text(item.get("key")),
                    _normalize_text(item.get("label")),
                    _normalize_text(item.get("value")),
                    _normalize_text(item.get("strategy")),
                    _normalize_text(item.get("description")),
                ]
            )
        for item in system_autofill.get("product_attributes") or []:
            autofill.append(
                [
                    cat_id,
                    "product_attribute",
                    _normalize_text(item.get("key") or item.get("attr_id")),
                    _normalize_text(item.get("attr_name")),
                    _normalize_text(item.get("attr_value_name")),
                    _normalize_text(item.get("source")),
                    "",
                ]
            )
        for item in system_autofill.get("sales_attributes") or []:
            autofill.append(
                [
                    cat_id,
                    "sales_attribute",
                    _normalize_text(item.get("attr_id")),
                    _normalize_text(item.get("attr_name")),
                    _normalize_text(item.get("attr_value_name")),
                    "default_combo",
                    "",
                ]
            )
        brand = system_autofill.get("brand") or {}
        autofill.append(
            [
                cat_id,
                "brand",
                "brand_id",
                "brand",
                _normalize_text(brand.get("default_brand_name") or brand.get("default_brand_id")),
                _normalize_text(brand.get("mode")),
                "",
            ]
        )
    for cell in autofill[1]:
        cell.font = Font(bold=True)
        cell.fill = note_fill
    for key in ("A", "B", "C", "D", "E", "F", "G"):
        autofill.column_dimensions[key].width = 20 if key not in {"D", "E", "G"} else 32

    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return stream, contract


def latest_failures() -> List[Dict[str, Any]]:
    manifest = load_manifest()
    failures = manifest.get("failures")
    return failures if isinstance(failures, list) else []

