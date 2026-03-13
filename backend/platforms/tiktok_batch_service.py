from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import threading
import uuid
import zipfile
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import requests
from openpyxl import load_workbook

from platforms.tiktok_rules_service import ensure_profiles_for_cat_ids, load_profile
from upstream import post_json, post_multipart


_BATCH_LOCK = threading.Lock()
_BATCH_JOBS: Dict[str, Dict[str, Any]] = {}


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _text(value: Any) -> str:
    return str(value or "").strip()


def _normalize_header(value: Any) -> str:
    return _text(value).strip()


def _batch_root() -> Path:
    root = Path(tempfile.gettempdir()) / "topm_tiktok_batch"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _job_dir(job_id: str) -> Path:
    path = _batch_root() / job_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _job_meta_path(job_id: str) -> Path:
    return _job_dir(job_id) / "job.json"


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + f".{uuid.uuid4().hex}.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def _read_json(path: Path) -> Dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def _update_job(job_id: str, **patch: Any) -> Dict[str, Any]:
    with _BATCH_LOCK:
        job = _BATCH_JOBS.get(job_id)
        if not job:
            existing = _read_json(_job_meta_path(job_id)) or {}
            job = existing if isinstance(existing, dict) else {}
            if not job:
                job = {"job_id": job_id, "created_at": _now_iso()}
            _BATCH_JOBS[job_id] = job
        job.update(patch)
        job["updated_at"] = _now_iso()
        _write_json(_job_meta_path(job_id), job)
        return deepcopy(job)


def get_batch_job(job_id: str) -> Dict[str, Any] | None:
    jid = _text(job_id)
    if not jid:
        return None
    with _BATCH_LOCK:
        job = _BATCH_JOBS.get(jid)
        if job:
            return deepcopy(job)
    loaded = _read_json(_job_meta_path(jid))
    if loaded:
        with _BATCH_LOCK:
            _BATCH_JOBS[jid] = loaded
        return deepcopy(loaded)
    return None


def _save_upload(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        f.write(payload)


def _parse_xlsx(path: Path) -> List[Dict[str, Any]]:
    workbook = load_workbook(filename=path, data_only=True, read_only=True)
    try:
        sheet = workbook[workbook.sheetnames[0]]
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            return []
        headers = [_normalize_header(cell) for cell in rows[0]]
        normalized_rows: List[Dict[str, Any]] = []
        for index, row in enumerate(rows[1:], start=2):
            data = {}
            non_empty = False
            for col_index, header in enumerate(headers):
                if not header:
                    continue
                value = row[col_index] if col_index < len(row) else ""
                text_value = _text(value)
                if text_value:
                    non_empty = True
                data[header] = text_value
            if not non_empty:
                continue
            normalized_rows.append({"line": index, "data": data})
        return normalized_rows
    finally:
        workbook.close()


def _collect_row_cat_ids(rows: List[Dict[str, Any]]) -> List[str]:
    cat_ids = []
    seen = set()
    for row in rows:
        data = dict(row.get("data") or {})
        cat_id = _text(data.get("cat_id"))
        if not cat_id or cat_id in seen:
            continue
        seen.add(cat_id)
        cat_ids.append(cat_id)
    return cat_ids


def _safe_extract_zip(path: Path, target_dir: Path) -> None:
    target_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in Path(name).parts:
                continue
            dest = target_dir / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as src, dest.open("wb") as dst:
                shutil.copyfileobj(src, dst)


def _is_image_path(path: Path) -> bool:
    return path.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}


def _build_image_index(extracted_dir: Path) -> Dict[str, List[Path]]:
    index: Dict[str, List[Path]] = {}
    if not extracted_dir.exists():
        return index
    for file_path in sorted(extracted_dir.rglob("*")):
        if not file_path.is_file() or not _is_image_path(file_path):
            continue
        relative_parts = file_path.relative_to(extracted_dir).parts
        candidates = set()
        if len(relative_parts) >= 2:
            candidates.add(_text(relative_parts[0]))
        stem = file_path.stem
        candidates.add(_text(stem))
        for sep in ("_", "-", " "):
            if sep in stem:
                candidates.add(_text(stem.split(sep, 1)[0]))
        for candidate in candidates:
            if not candidate:
                continue
            index.setdefault(candidate, []).append(file_path)
    for key in list(index.keys()):
        index[key] = sorted(index[key], key=lambda item: item.name.lower())
    return index


def _normalize_identifier_code(raw: Any) -> str:
    text = _text(raw).replace(" ", "").replace("-", "")
    fullwidth = str.maketrans("０１２３４５６７８９", "0123456789")
    return text.translate(fullwidth).upper()


def infer_identifier_type(raw_code: Any) -> str:
    code = _normalize_identifier_code(raw_code)
    if not code:
        return ""
    if code.isdigit() and len(code) == 14:
        return "GTIN"
    if code.isdigit() and len(code) in {8, 13, 14}:
        return "EAN"
    if code.isdigit() and len(code) == 12:
        return "UPC"
    if (code.isdigit() and len(code) == 13) or (len(code) == 10 and code[:-1].isdigit() and code.endswith("X")):
        return "ISBN"
    if code.isdigit() and len(code) in {8, 13}:
        return "JAN"
    return ""


def _call_tiktok_json(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    _, data = post_json("tiktok.php", action, payload)
    return data if isinstance(data, dict) else {"code": "1", "msg": "invalid upstream response", "data": {}}


def _call_tiktok_upload(action: str, fields: Dict[str, Any], file_path: Path) -> Dict[str, Any]:
    content_type = "image/jpeg"
    suffix = file_path.suffix.lower()
    if suffix == ".png":
        content_type = "image/png"
    elif suffix == ".gif":
        content_type = "image/gif"
    elif suffix == ".webp":
        content_type = "image/webp"
    elif suffix == ".bmp":
        content_type = "image/bmp"
    _, data = post_multipart(
        "tiktok.php",
        action,
        fields,
        "file",
        file_path.name,
        file_path.read_bytes(),
        content_type,
    )
    return data if isinstance(data, dict) else {"code": "1", "msg": "invalid upstream response", "data": {}}


def _option_match(option: Dict[str, Any], raw_value: Any) -> bool:
    target = _text(raw_value)
    if not target:
        return False
    return target in {_text(option.get("value")), _text(option.get("label"))}


def _resolve_field_value(field: Dict[str, Any], raw_value: Any) -> Tuple[str, str] | None:
    value = _text(raw_value)
    if not value:
        return None
    options = field.get("options") if isinstance(field.get("options"), list) else []
    if not options:
        return value, value
    for option in options:
        if isinstance(option, dict) and _option_match(option, value):
            return _text(option.get("value")), _text(option.get("label")) or _text(option.get("value"))
    return None


def _resolve_common_defaults(profile: Dict[str, Any], row_data: Dict[str, Any]) -> Dict[str, str]:
    defaults = profile.get("system_autofill", {}).get("common_fields", {})
    goods_name = _text(row_data.get("goods_name"))
    resolved: Dict[str, str] = {}
    for key, meta in defaults.items():
        if _text(row_data.get(key)):
            resolved[key] = _text(row_data.get(key))
            continue
        if not isinstance(meta, dict):
            continue
        strategy = _text(meta.get("strategy"))
        if strategy == "copy_goods_name":
            resolved[key] = goods_name
        elif strategy == "html_from_goods_name":
            resolved[key] = f"<p>{goods_name}</p>" if goods_name else ""
        elif strategy == "constant":
            resolved[key] = _text(meta.get("value"))
    return resolved


def _build_product_attributes(profile: Dict[str, Any], row_data: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[str]]:
    attrs = []
    issues = []
    for item in profile.get("system_autofill", {}).get("product_attributes", []) or []:
        attr_id = _text(item.get("attr_id"))
        value_id = _text(item.get("attr_value_id"))
        value_name = _text(item.get("attr_value_name"))
        if not attr_id or not value_name:
            continue
        attrs.append(
            {
                "attrId": int(attr_id) if attr_id.isdigit() else attr_id,
                "attr_value_id": value_id,
                "attr_value_name": value_name,
            }
        )
    for field in profile.get("user_required_fields") or []:
        if _text(field.get("source")) != "product_attr":
            continue
        key = _text(field.get("key"))
        raw_value = row_data.get(key)
        if not _text(raw_value):
            issues.append(f"missing:{key}")
            continue
        attr_id = _text(field.get("attr_id"))
        input_type = _text(field.get("input_type"))
        if input_type == "enum":
            resolved = _resolve_field_value(field, raw_value)
            if not resolved:
                issues.append(f"invalid_option:{key}")
                continue
            value_id, value_name = resolved
        else:
            value_id = "0"
            value_name = _text(raw_value)
        attrs.append(
            {
                "attrId": int(attr_id) if attr_id.isdigit() else attr_id,
                "attr_value_id": value_id,
                "attr_value_name": value_name,
            }
        )
    return attrs, issues


def _select_brand(profile: Dict[str, Any], row_data: Dict[str, Any]) -> Tuple[str, List[str]]:
    issues = []
    brand_rule = profile.get("brand_rule") or {}
    brand_id = ""
    if _text(brand_rule.get("mode")) == "autofill_single":
        brand_id = _text(brand_rule.get("default_brand_id"))
    if not brand_id:
        brand_id = _text(row_data.get("brand_id"))
    if not brand_id:
        issues.append("missing:brand_id")
    return brand_id, issues


def _build_sales_payload(
    user: str,
    token: str,
    profile: Dict[str, Any],
    row_data: Dict[str, Any],
    *,
    dry_run: bool = False,
) -> Tuple[Dict[str, Any], List[str]]:
    sales_rule = profile.get("sales_attr_rule") or {}
    mode = _text(sales_rule.get("mode"))
    sku = _text(row_data.get("sku"))
    stock = _text(row_data.get("stock"))
    price = _text(row_data.get("price"))
    identifier_code = _normalize_identifier_code(row_data.get("identifier_code"))
    identifier_type = infer_identifier_type(identifier_code)
    issues = []
    if not identifier_type:
        issues.append("invalid:identifier_code")
    if mode == "simple":
        return {
            "easyswitch": 0,
            "sku_stock": stock,
            "sku_price": price,
            "sku_identifier_type": identifier_type,
            "sku_identifier_code": identifier_code,
            "sku_sn": sku,
            "attr_images": {},
        }, issues
    if mode != "single_default_combo":
        issues.append("unsupported:sales_attr_rule")
        return {}, issues
    combo = []
    for index, item in enumerate(sales_rule.get("default_combo") or [], start=1):
        attr_id = _text(item.get("attr_id"))
        attr_name = _text(item.get("attr_name"))
        value_name = _text(item.get("attr_value_name"))
        if not attr_id or not value_name:
            issues.append(f"invalid:sales_attr:{attr_name or attr_id}")
            continue
        if dry_run:
            goods_attr_id = _text(item.get("goods_attr_id")) or f"dry_run_attr_{attr_id}_{index}"
        else:
            response = _call_tiktok_json(
                "insert_attr_input",
                {
                    "user": user,
                    "token": token,
                    "goods_id": "0",
                    "attr_value": value_name,
                    "type_name": attr_name,
                    "type_id": attr_id,
                },
            )
            if _text(response.get("code")) != "0":
                issues.append(f"insert_attr_input_failed:{attr_name}")
                continue
            goods_attr_id = _text(response.get("data", {}).get("goods_attr_id"))
        if not goods_attr_id:
            issues.append(f"missing_goods_attr_id:{attr_name}")
            continue
        combo.append(goods_attr_id)
    if issues:
        return {}, issues
    goods_attr = ",".join(sorted(set(combo)))
    return {
        "easyswitch": 1,
        "goods_attr": [goods_attr],
        "product_sn": [sku],
        "product_number": [stock],
        "product_price": [price],
        "tiktok_identifier_type": [identifier_type],
        "tiktok_identifier_code": [identifier_code],
        "attr_images": {},
    }, issues


def _upload_goods_images(
    user: str,
    token: str,
    image_paths: List[Path],
    *,
    dry_run: bool = False,
) -> Tuple[List[Dict[str, Any]], List[str]]:
    uploaded = []
    issues = []
    for image_path in image_paths:
        if dry_run:
            uploaded.append(
                {
                    "img_url": f"dry-run://{image_path.name}",
                    "uri": f"dry-run://{image_path.name}",
                    "name": image_path.name,
                }
            )
            continue
        response = _call_tiktok_upload(
            "upload_goods_img",
            {"user": user, "token": token, "use_case": "MAIN_IMAGE"},
            image_path,
        )
        if _text(response.get("code")) != "0":
            issues.append(f"image_upload_failed:{image_path.name}")
            continue
        payload = response.get("data")
        if not isinstance(payload, dict) or not payload:
            issues.append(f"image_upload_invalid:{image_path.name}")
            continue
        uploaded.append(payload)
    return uploaded, issues


def _build_payload(
    user: str,
    token: str,
    row_data: Dict[str, Any],
    profile: Dict[str, Any],
    image_paths: List[Path],
    *,
    dry_run: bool = False,
) -> Tuple[Dict[str, Any] | None, List[str]]:
    issues: List[str] = []
    goods_name = _text(row_data.get("goods_name"))
    sku = _text(row_data.get("sku"))
    cat_id = _text(row_data.get("cat_id"))
    common_defaults = _resolve_common_defaults(profile, row_data)
    product_attributes, attr_issues = _build_product_attributes(profile, row_data)
    issues.extend(attr_issues)
    brand_id, brand_issues = _select_brand(profile, row_data)
    issues.extend(brand_issues)
    sales_payload, sales_issues = _build_sales_payload(user, token, profile, row_data, dry_run=dry_run)
    issues.extend(sales_issues)
    goods_images, image_issues = _upload_goods_images(user, token, image_paths, dry_run=dry_run)
    issues.extend(image_issues)
    if issues:
        return None, issues
    payload: Dict[str, Any] = {
        "user": user,
        "token": token,
        "goods_name": goods_name,
        "goods_sn": sku,
        "cat_id": cat_id,
        "brandName": brand_id,
        "tiktok_brand_id": brand_id,
        "goods_brief": _text(row_data.get("goods_brief")) or _text(common_defaults.get("goods_brief")),
        "goods_desc": _text(row_data.get("goods_desc")) or _text(common_defaults.get("goods_desc")),
        "weight": _text(row_data.get("weight")) or _text(common_defaults.get("weight")),
        "unit": _text(row_data.get("unit")) or _text(common_defaults.get("unit")),
        "wide": _text(row_data.get("wide")) or _text(common_defaults.get("wide")),
        "high": _text(row_data.get("high")) or _text(common_defaults.get("high")),
        "length": _text(row_data.get("length")) or _text(common_defaults.get("length")),
        "tiktok_product_attributes": json.dumps(product_attributes, ensure_ascii=False),
        "goods_img_json": json.dumps(goods_images, ensure_ascii=False),
    }
    payload.update(sales_payload)
    return payload, []


def _validate_rows(rows: List[Dict[str, Any]], image_index: Dict[str, List[Path]]) -> List[Dict[str, Any]]:
    validated = []
    for row in rows:
        data = dict(row.get("data") or {})
        line = int(row.get("line") or 0)
        cat_id = _text(data.get("cat_id"))
        sku = _text(data.get("sku"))
        bind_key = _text(data.get("image_bind_key")) or sku
        profile = load_profile(cat_id)
        issues = []
        if not cat_id:
            issues.append("missing:cat_id")
        if not sku:
            issues.append("missing:sku")
        if not _text(data.get("goods_name")):
            issues.append("missing:goods_name")
        if not _text(data.get("price")):
            issues.append("missing:price")
        if not _text(data.get("stock")):
            issues.append("missing:stock")
        if not _text(data.get("identifier_code")):
            issues.append("missing:identifier_code")
        if not bind_key:
            issues.append("missing:image_bind_key")
        if not profile:
            issues.append("missing_profile")
        elif not profile.get("supported_for_batch_v1"):
            issues.extend(profile.get("restricted_reasons") or ["restricted_profile"])
        else:
            for field in profile.get("user_required_fields") or []:
                key = _text(field.get("key"))
                if key and not _text(data.get(key)):
                    issues.append(f"missing:{key}")
        images = image_index.get(bind_key) or []
        if not images:
            issues.append("missing:images")
        validated.append(
            {
                "line": line,
                "data": data,
                "cat_id": cat_id,
                "sku": sku,
                "image_bind_key": bind_key,
                "image_count": len(images),
                "ok": len(issues) == 0,
                "issues": issues,
            }
        )
    return validated


def _public_job(job: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "job_id": _text(job.get("job_id")),
        "status": _text(job.get("status")),
        "stage": _text(job.get("stage")),
        "dry_run": bool(job.get("dry_run", True)),
        "confirm_submit": bool(job.get("confirm_submit")),
        "progress": int(job.get("progress") or 0),
        "done": int(job.get("done") or 0),
        "total": int(job.get("total") or 0),
        "error": _text(job.get("error")),
        "created_at": job.get("created_at"),
        "updated_at": job.get("updated_at"),
        "summary": deepcopy(job.get("summary") or {}),
        "scan": deepcopy(job.get("scan") or {}),
        "logs": list(job.get("logs") or []),
        "rows": list(job.get("rows") or []),
    }


def _append_log(job_id: str, message: str) -> None:
    job = get_batch_job(job_id) or {}
    logs = list(job.get("logs") or [])
    logs.append(f"{_now_iso()} {message}")
    if len(logs) > 200:
        logs = logs[-200:]
    _update_job(job_id, logs=logs)


def _run_job(job_id: str) -> None:
    job = get_batch_job(job_id) or {}
    user = _text(job.get("user"))
    token = _text(job.get("token"))
    dry_run = bool(job.get("dry_run", True))
    excel_path = Path(_text(job.get("excel_path")))
    zip_path = Path(_text(job.get("images_zip_path"))) if _text(job.get("images_zip_path")) else None
    extracted_dir = _job_dir(job_id) / "images"
    _update_job(job_id, status="running", stage="parsing", progress=5, error="")
    try:
        rows = _parse_xlsx(excel_path)
        scan = ensure_profiles_for_cat_ids(_collect_row_cat_ids(rows), user=user, token=token)
        if zip_path and zip_path.exists():
            _safe_extract_zip(zip_path, extracted_dir)
        image_index = _build_image_index(extracted_dir)
        validated_rows = _validate_rows(rows, image_index)
        valid_rows = [row for row in validated_rows if row.get("ok")]
        if scan.get("hydrated_cat_ids"):
            _append_log(job_id, f"hydrated profiles: {', '.join(scan.get('hydrated_cat_ids') or [])}")
        elif scan.get("still_missing"):
            _append_log(job_id, f"still missing profiles: {', '.join(scan.get('still_missing') or [])}")
        _update_job(job_id, rows=validated_rows, total=len(validated_rows), done=0, progress=15, stage="validated", scan=scan)
        if not valid_rows:
            _update_job(
                job_id,
                status="failed",
                stage="validated",
                progress=100,
                error="no valid rows",
                summary={"ok": 0, "fail": len(validated_rows)},
                scan=scan,
            )
            return
        ok_count = 0
        fail_count = 0
        result_rows = []
        for index, row in enumerate(validated_rows, start=1):
            line = int(row.get("line") or 0)
            data = dict(row.get("data") or {})
            bind_key = _text(row.get("image_bind_key"))
            if not row.get("ok"):
                fail_count += 1
                result_rows.append({**row, "status": "fail", "msg": ", ".join(row.get("issues") or [])})
                continue
            profile = load_profile(row.get("cat_id")) or {}
            images = image_index.get(bind_key) or []
            payload, issues = _build_payload(user, token, data, profile, images, dry_run=dry_run)
            if issues or not payload:
                fail_count += 1
                msg = ", ".join(issues or ["payload_build_failed"])
                result_rows.append({**row, "status": "fail", "msg": msg})
                _append_log(job_id, f"fail line={line} sku={_text(data.get('sku'))} msg={msg}")
            else:
                if dry_run:
                    ok_count += 1
                    response = {"code": "0", "msg": "dry_run", "data": {"mode": "dry_run"}}
                    result_rows.append({**row, "status": "dry_run", "msg": "dry_run", "response": response})
                    _append_log(job_id, f"dry-run line={line} sku={_text(data.get('sku'))}")
                else:
                    response = _call_tiktok_json("insert", payload)
                    if _text(response.get("code")) == "0":
                        ok_count += 1
                        result_rows.append({**row, "status": "ok", "msg": "ok", "response": response})
                        _append_log(job_id, f"ok line={line} sku={_text(data.get('sku'))}")
                    else:
                        fail_count += 1
                        msg = _text(response.get("msg")) or "insert_failed"
                        result_rows.append({**row, "status": "fail", "msg": msg, "response": response})
                        _append_log(job_id, f"fail line={line} sku={_text(data.get('sku'))} msg={msg}")
            progress = 15 + int(index * 85 / max(len(validated_rows), 1))
            _update_job(job_id, stage="running", progress=min(99, progress), done=index, total=len(validated_rows), rows=result_rows)
        _update_job(
            job_id,
            status="completed",
            stage="done",
            progress=100,
            done=len(validated_rows),
            total=len(validated_rows),
            rows=result_rows,
            summary={"ok": ok_count, "fail": fail_count, "mode": "dry_run" if dry_run else "submit"},
            scan=scan,
        )
    except Exception as exc:
        _append_log(job_id, f"error {exc}")
        _update_job(job_id, status="failed", stage="error", progress=100, error=str(exc))


def start_batch_job(
    user: str,
    token: str,
    excel_name: str,
    excel_bytes: bytes,
    images_zip_name: str,
    images_zip_bytes: bytes,
    *,
    dry_run: bool = True,
    confirm_submit: bool = False,
    sync: bool = False,
) -> Dict[str, Any]:
    if not dry_run and not confirm_submit:
        raise ValueError("confirm_submit required when dry_run is disabled")
    job_id = uuid.uuid4().hex
    job_dir = _job_dir(job_id)
    excel_path = job_dir / (excel_name or "batch.xlsx")
    zip_path = job_dir / (images_zip_name or "images.zip") if images_zip_bytes else None
    _save_upload(excel_path, excel_bytes)
    if zip_path and images_zip_bytes:
        _save_upload(zip_path, images_zip_bytes)
    job = {
        "job_id": job_id,
        "user": user,
        "token": token,
        "status": "pending",
        "stage": "queued",
        "progress": 0,
        "done": 0,
        "total": 0,
        "error": "",
        "summary": {},
        "scan": {},
        "logs": [],
        "rows": [],
        "dry_run": bool(dry_run),
        "confirm_submit": bool(confirm_submit),
        "excel_path": str(excel_path),
        "images_zip_path": str(zip_path) if zip_path else "",
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }
    job_patch = dict(job)
    job_patch.pop("job_id", None)
    _update_job(job_id, **job_patch)
    if sync:
        _run_job(job_id)
        return _public_job(get_batch_job(job_id) or job)
    thread = threading.Thread(target=_run_job, args=(job_id,), daemon=True, name=f"tiktok-batch-{job_id[:8]}")
    thread.start()
    return _public_job(job)


def validate_batch_files(excel_path: Path, images_zip_path: Path | None = None, *, user: str = "", token: str = "") -> Dict[str, Any]:
    rows = _parse_xlsx(excel_path)
    scan = ensure_profiles_for_cat_ids(_collect_row_cat_ids(rows), user=user, token=token)
    extracted_dir = excel_path.parent / "validate_images"
    if extracted_dir.exists():
        shutil.rmtree(extracted_dir, ignore_errors=True)
    if images_zip_path and images_zip_path.exists():
        _safe_extract_zip(images_zip_path, extracted_dir)
    image_index = _build_image_index(extracted_dir)
    validated = _validate_rows(rows, image_index)
    return {
        "rows": validated,
        "summary": {
            "total": len(validated),
            "ok": sum(1 for row in validated if row.get("ok")),
            "fail": sum(1 for row in validated if not row.get("ok")),
        },
        "scan": scan,
    }
