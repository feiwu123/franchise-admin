
from typing import Any, Dict

import requests
from flask import Blueprint, jsonify, request, send_file

from platform_store import platform_action
from platforms.tiktok_rules_service import (
    build_excel_contract,
    build_excel_template,
    ensure_profiles_for_cat_ids,
    get_scan_job,
    latest_failures,
    load_category_paths,
    load_category_tree,
    load_manifest,
    load_profile,
    request_scan_stop,
    start_scan_job,
)
from platforms.tiktok_batch_service import get_batch_job, start_batch_job, validate_batch_files
from upstream import post_json, post_multipart

tiktok_bp = Blueprint("tiktok", __name__)


def _json_payload() -> Dict[str, Any]:
    return request.get_json(silent=True) or {}


def _form_flag(name: str, default: bool = False) -> bool:
    value = str(request.form.get(name) or "").strip().lower()
    if not value:
        return default
    if value in {"1", "true", "yes", "y", "on"}:
        return True
    if value in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _proxy_upstream(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    try:
        _, data = post_json("tiktok.php", action, payload)
        return data
    except requests.RequestException:
        return {"code": "1", "msg": "upstream request failed", "data": {}}


def _proxy_local(action: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    return platform_action("tiktok", action, payload)


@tiktok_bp.post("/api/tiktok/get_select_category_pro")
def tiktok_get_select_category_pro():
    payload = _json_payload()
    return jsonify(_proxy_upstream("get_select_category_pro", payload)), 200


@tiktok_bp.post("/api/tiktok/getAttributeTemplate")
def tiktok_get_attribute_template():
    payload = _json_payload()
    return jsonify(_proxy_upstream("getAttributeTemplate", payload)), 200


@tiktok_bp.post("/api/tiktok/getWarehouseList")
def tiktok_get_warehouse_list():
    payload = _json_payload()
    return jsonify(_proxy_upstream("getWarehouseList", payload)), 200


@tiktok_bp.post("/api/tiktok/searchBrand")
def tiktok_search_brand():
    payload = _json_payload()
    return jsonify(_proxy_upstream("searchBrand", payload)), 200


@tiktok_bp.post("/api/tiktok/createBrand")
def tiktok_create_brand():
    payload = _json_payload()
    return jsonify(_proxy_upstream("createBrand", payload)), 200


@tiktok_bp.post("/api/tiktok/insert_attr_input")
def tiktok_insert_attr_input():
    payload = _json_payload()
    return jsonify(_proxy_upstream("insert_attr_input", payload)), 200


@tiktok_bp.post("/api/tiktok/insert")
def tiktok_insert():
    payload = _json_payload()
    return jsonify(_proxy_local("insert", payload)), 200




@tiktok_bp.post("/api/tiktok/update")
def tiktok_update():
    payload = _json_payload()
    return jsonify(_proxy_local("update", payload)), 200


@tiktok_bp.post("/api/tiktok/info")
def tiktok_info():
    payload = _json_payload()
    local = _proxy_local("info", payload)
    if str(local.get("code") or "") == "0":
        return jsonify(local), 200
    return jsonify(_proxy_upstream("info", payload)), 200


def _upload_file(action: str):
    user = (request.form.get("user") or "").strip()
    token = (request.form.get("token") or "").strip()
    if not user or not token:
        return jsonify({"code": "2", "msg": "token invalid", "data": {}}), 200
    f = request.files.get("file")
    if not f:
        return jsonify({"code": "1", "msg": "missing file", "data": {}}), 200
    fields: Dict[str, Any] = {"user": user, "token": token}
    use_case = request.form.get("use_case")
    if use_case:
        fields["use_case"] = use_case
    try:
        _, data = post_multipart(
            "tiktok.php",
            action,
            fields,
            "file",
            f.filename or "upload",
            f.read(),
            f.mimetype,
        )
        return jsonify(data), 200
    except requests.RequestException:
        return jsonify({"code": "1", "msg": "upstream request failed", "data": {}}), 200


@tiktok_bp.post("/api/tiktok/upload_goods_img")
def tiktok_upload_goods_img():
    return _upload_file("upload_goods_img")


@tiktok_bp.post("/api/tiktok/upload_attrs_img")
def tiktok_upload_attrs_img():
    return _upload_file("upload_attrs_img")


@tiktok_bp.post("/api/tiktok/upload_tiktok_img")
def tiktok_upload_tiktok_img():
    return _upload_file("upload_tiktok_img")

@tiktok_bp.post("/api/tiktok/rules/scan/start")
def tiktok_rules_scan_start():
    payload = _json_payload()
    sync = str(payload.pop("sync", "")).strip().lower() in {"1", "true", "yes", "y"}
    job = start_scan_job(payload, sync=sync)
    data = {
        "job_id": job.get("job_id", ""),
        "status": job.get("status", "pending"),
        "stage": job.get("stage", "queued"),
        "progress": job.get("progress", 0),
        "done": job.get("done", 0),
        "total": job.get("total", 0),
        "summary": job.get("summary", {}),
        "scope": job.get("scope", {}),
    }
    return jsonify({"code": "0", "msg": "success", "data": data}), 200


@tiktok_bp.post("/api/tiktok/rules/scan/status")
def tiktok_rules_scan_status():
    payload = _json_payload()
    job = get_scan_job(payload.get("job_id"))
    if not job:
        manifest = load_manifest()
        return jsonify({"code": "0", "msg": "success", "data": {"job": None, "manifest": manifest}}), 200
    return jsonify({"code": "0", "msg": "success", "data": job}), 200


@tiktok_bp.post("/api/tiktok/rules/scan/stop")
def tiktok_rules_scan_stop():
    payload = _json_payload()
    job = request_scan_stop(payload.get("job_id"))
    if not job:
        return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "success", "data": job}), 200


@tiktok_bp.route("/api/tiktok/rules/scan/paths", methods=["GET", "POST"])
def tiktok_rules_scan_paths():
    data = load_category_paths()
    manifest = load_manifest()
    tree = load_category_tree()
    paths = data.get("paths", []) if isinstance(data, dict) else []
    summary = dict((manifest.get("summary") or {})) if isinstance(manifest, dict) else {}
    summary.update({
        "total_categories": len(tree.get("categories", [])) if isinstance(tree, dict) else 0,
        "leaf_categories": len(paths),
        "profiles": sum(1 for row in paths if isinstance(row, dict) and row.get("profile_exists")),
        "supported_profiles": sum(1 for row in paths if isinstance(row, dict) and row.get("supported_for_batch_v1")),
        "restricted_profiles": sum(1 for row in paths if isinstance(row, dict) and row.get("profile_exists") and not row.get("supported_for_batch_v1")),
    })
    return jsonify({"code": "0", "msg": "success", "data": {
        "paths": paths,
        "summary": summary,
        "generated_at": data.get("generated_at"),
    }}), 200


@tiktok_bp.post("/api/tiktok/rules/scan/failures")
def tiktok_rules_scan_failures():
    payload = _json_payload()
    job = get_scan_job(payload.get("job_id"))
    failures = job.get("failures", []) if job else latest_failures()
    return jsonify({"code": "0", "msg": "success", "data": {"failures": failures}}), 200


@tiktok_bp.post("/api/tiktok/rules/category/profile")
def tiktok_rules_category_profile():
    payload = _json_payload()
    cat_id = payload.get("cat_id")
    profile = load_profile(cat_id)
    scan = None
    if not profile and cat_id not in (None, ""):
        scan = ensure_profiles_for_cat_ids([cat_id], user=payload.get("user"), token=payload.get("token"))
        profile = load_profile(cat_id)
    if not profile:
        data = {"scan": scan} if scan else {}
        return jsonify({"code": "1", "msg": "category profile not found", "data": data}), 200
    data = dict(profile)
    if scan:
        data["scan"] = scan
    return jsonify({"code": "0", "msg": "success", "data": data}), 200


@tiktok_bp.post("/api/tiktok/rules/excel_contract")
def tiktok_rules_excel_contract():
    payload = _json_payload()
    cat_ids = payload.get("cat_ids")
    if not isinstance(cat_ids, list):
        single = payload.get("cat_id")
        cat_ids = [single] if single not in (None, "") else []
    scan = ensure_profiles_for_cat_ids(cat_ids, user=payload.get("user"), token=payload.get("token"))
    contract = build_excel_contract(cat_ids)
    contract["scan"] = scan
    return jsonify({"code": "0", "msg": "success", "data": contract}), 200


@tiktok_bp.post("/api/tiktok/rules/excel_template")
def tiktok_rules_excel_template():
    payload = _json_payload()
    cat_ids = payload.get("cat_ids")
    if not isinstance(cat_ids, list):
        single = payload.get("cat_id")
        cat_ids = [single] if single not in (None, "") else []
    ensure_profiles_for_cat_ids(cat_ids, user=payload.get("user"), token=payload.get("token"))
    stream, contract = build_excel_template(cat_ids)
    cat_id_list = [str(item).strip() for item in (contract.get("cat_ids") or []) if str(item).strip()]
    suffix = "_".join(cat_id_list[:3]) if cat_id_list else "base"
    filename = f"tiktok_batch_template_{suffix}.xlsx"
    return send_file(
        stream,
        as_attachment=True,
        download_name=filename,
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )


@tiktok_bp.post("/api/tiktok/batch/validate")
def tiktok_batch_validate():
    user = (request.form.get("user") or "").strip()
    token = (request.form.get("token") or "").strip()
    if not user or not token:
        return jsonify({"code": "2", "msg": "token invalid", "data": {}}), 200
    excel = request.files.get("excel")
    if not excel:
        return jsonify({"code": "1", "msg": "missing excel file", "data": {}}), 200
    images_zip = request.files.get("images_zip")
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_root = Path(tmp_dir)
        excel_path = tmp_root / (excel.filename or "batch.xlsx")
        excel_path.write_bytes(excel.read())
        zip_path = None
        if images_zip:
            zip_path = tmp_root / (images_zip.filename or "images.zip")
            zip_path.write_bytes(images_zip.read())
        data = validate_batch_files(excel_path, zip_path, user=user, token=token)
    return jsonify({"code": "0", "msg": "success", "data": data}), 200


@tiktok_bp.post("/api/tiktok/batch/start")
def tiktok_batch_start():
    user = (request.form.get("user") or "").strip()
    token = (request.form.get("token") or "").strip()
    if not user or not token:
        return jsonify({"code": "2", "msg": "token invalid", "data": {}}), 200
    excel = request.files.get("excel")
    if not excel:
        return jsonify({"code": "1", "msg": "missing excel file", "data": {}}), 200
    images_zip = request.files.get("images_zip")
    sync = _form_flag("sync", default=False)
    dry_run = _form_flag("dry_run", default=True)
    confirm_submit = _form_flag("confirm_submit", default=False)
    if not dry_run and not confirm_submit:
        return jsonify({"code": "1", "msg": "real submit requires confirm_submit=1", "data": {}}), 200
    try:
        job = start_batch_job(
            user,
            token,
            excel.filename or "batch.xlsx",
            excel.read(),
            images_zip.filename if images_zip else "",
            images_zip.read() if images_zip else b"",
            dry_run=dry_run,
            confirm_submit=confirm_submit,
            sync=sync,
        )
    except ValueError as exc:
        return jsonify({"code": "1", "msg": str(exc), "data": {}}), 200
    return jsonify({"code": "0", "msg": "success", "data": job}), 200


@tiktok_bp.post("/api/tiktok/batch/status")
def tiktok_batch_status():
    payload = _json_payload()
    user = (payload.get("user") or "").strip()
    token = (payload.get("token") or "").strip()
    if not user or not token:
        return jsonify({"code": "2", "msg": "token invalid", "data": {}}), 200
    job_id = (payload.get("job_id") or "").strip()
    if not job_id:
        return jsonify({"code": "1", "msg": "missing job_id", "data": {}}), 200
    job = get_batch_job(job_id)
    if not job:
        return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    if str(job.get("user") or "").strip() != user or str(job.get("token") or "").strip() != token:
        return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "success", "data": job}), 200

