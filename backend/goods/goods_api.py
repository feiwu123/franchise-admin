from __future__ import annotations

import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Dict

from flask import Blueprint, jsonify, request, send_file
from openpyxl import Workbook
from openpyxl.styles import Font

from platform_store import export_rows, goods_list_response, goods_toggle_on_sale_response

goods_bp = Blueprint("goods", __name__)
_EXPORTS: Dict[str, Dict[str, Any]] = {}
_LOCK = threading.RLock()


def _json_payload() -> Dict[str, Any]:
    return request.get_json(silent=True) or {}


def _platform_name(index: int) -> str:
    return {0: "Shein", 1: "TikTok", 2: "TEMU"}.get(int(index or 0), "Goods")


def _job_view(job: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "job_id": str(job.get("job_id") or ""),
        "status": str(job.get("status") or "done"),
        "stage": str(job.get("stage") or "导出完成"),
        "progress": int(job.get("progress") or 100),
        "done": int(job.get("done") or 0),
        "total": int(job.get("total") or 0),
        "error": str(job.get("error") or ""),
        "file_name": str(job.get("file_name") or ""),
        "platform": str(job.get("platform") or "Goods"),
        "cancellable": False,
    }


def _make_xlsx(rows, platform_name: str) -> tuple[str, str]:
    wb = Workbook()
    ws = wb.active
    ws.title = platform_name
    headers = ["平台", "商品ID", "商品名称", "SKU", "在售", "审核", "售价", "录入时间"]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True)
    for row in rows:
        ws.append([
            platform_name,
            str(row.get("goods_id") or ""),
            str(row.get("goods_name") or ""),
            str(row.get("goods_sn") or ""),
            str(row.get("is_on_sale") or ""),
            str(row.get("review_status") or ""),
            str(row.get("formated_shop_price") or row.get("shop_price") or ""),
            str(row.get("formated_add_time") or row.get("add_time") or ""),
        ])
    fd, path = tempfile.mkstemp(prefix="topm-goods-export-", suffix=".xlsx")
    Path(path).unlink(missing_ok=True)
    wb.save(path)
    return path, f"{platform_name.lower()}-goods-export.xlsx"


@goods_bp.post("/api/goods/lists")
def goods_lists():
    """Return local goods list matching seller-module structure."""
    return jsonify(goods_list_response(_json_payload())), 200


@goods_bp.post("/api/goods/toggle_on_sale")
def goods_toggle_on_sale():
    """Toggle local sale status."""
    return jsonify(goods_toggle_on_sale_response(_json_payload())), 200


@goods_bp.post("/api/goods/export_xlsx/start")
def goods_export_xlsx_start():
    """Create a XLSX export job immediately."""
    payload = _json_payload()
    auth = goods_list_response({**payload, "page": 1, "size": 1})
    if str(auth.get("code") or "") != "0":
        return jsonify(auth), 200
    try:
        index = int(payload.get("is_tiktok") or 0)
    except Exception:
        index = 0
    rows = export_rows(index)
    platform_name = _platform_name(index)
    file_path, file_name = _make_xlsx(rows, platform_name)
    job = {
        "job_id": uuid.uuid4().hex,
        "status": "done",
        "stage": "导出完成",
        "progress": 100,
        "done": len(rows),
        "total": len(rows),
        "error": "",
        "file_path": file_path,
        "file_name": file_name,
        "platform": platform_name,
        "user": payload.get("user"),
        "token": payload.get("token"),
    }
    with _LOCK:
        _EXPORTS[job["job_id"]] = job
    return jsonify({"code": "0", "msg": "ok", "data": _job_view(job)}), 200


@goods_bp.post("/api/goods/export_xlsx/status")
def goods_export_xlsx_status():
    """Return export status."""
    payload = _json_payload()
    job_id = str(payload.get("job_id") or "").strip()
    with _LOCK:
        job = _EXPORTS.get(job_id)
    if not job:
        return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    if str(job.get("user") or "") != str(payload.get("user") or "") or str(job.get("token") or "") != str(payload.get("token") or ""):
        return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "ok", "data": _job_view(job)}), 200


@goods_bp.post("/api/goods/export_xlsx/cancel")
def goods_export_xlsx_cancel():
    """Best-effort cancel for exports."""
    payload = _json_payload()
    job_id = str(payload.get("job_id") or "").strip()
    with _LOCK:
        job = _EXPORTS.get(job_id)
        if not job:
            return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
        if str(job.get("user") or "") != str(payload.get("user") or "") or str(job.get("token") or "") != str(payload.get("token") or ""):
            return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    return jsonify({"code": "0", "msg": "cancel requested", "data": _job_view(job)}), 200


@goods_bp.post("/api/goods/export_xlsx/file")
def goods_export_xlsx_file():
    """Download generated XLSX file."""
    payload = _json_payload()
    job_id = str(payload.get("job_id") or "").strip()
    with _LOCK:
        job = _EXPORTS.get(job_id)
    if not job:
        return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    if str(job.get("user") or "") != str(payload.get("user") or "") or str(job.get("token") or "") != str(payload.get("token") or ""):
        return jsonify({"code": "1", "msg": "job not found", "data": {}}), 200
    path = str(job.get("file_path") or "").strip()
    if not path or not Path(path).is_file():
        return jsonify({"code": "1", "msg": "file expired", "data": _job_view(job)}), 200
    return send_file(path, as_attachment=True, download_name=str(job.get("file_name") or "goods-export.xlsx"), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

