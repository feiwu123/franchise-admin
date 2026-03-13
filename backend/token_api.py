import os
import logging
from typing import Any, Dict, Tuple

from flask import Blueprint, jsonify, request

from db import authenticate

token_bp = Blueprint("token", __name__)
logger = logging.getLogger(__name__)


def _extract_credentials() -> Tuple[str, str]:
    payload: Dict[str, Any]
    if request.is_json:
        payload = request.get_json(silent=True) or {}
    else:
        payload = request.form.to_dict() or {}

    user = (payload.get("user") or payload.get("username") or "").strip()
    password = (payload.get("pass") or payload.get("password") or "").strip()
    return user, password


@token_bp.post("/api/login")
def login():
    user, password = _extract_credentials()
    if not user or not password:
        return (
            jsonify({"code": "1", "msg": "missing user/pass", "data": {}}),
            200,
        )

    result = authenticate(user, password)
    if result is None:
        return (
            jsonify({"code": "1", "msg": "用户名或密码错误", "data": {}}),
            200,
        )

    return jsonify(result), 200


@token_bp.post("/api/token")
def token():
    return login()
