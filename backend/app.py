"""
Franchise admin module lightweight proxy API + static frontend server.

This app mirrors the seller-module pattern: a single Flask app serves both:
- Static frontend from ../frontend
- Proxy API routes under /api/*
"""

import logging
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from dotenv import load_dotenv
from flask import Flask, request
from flask_cors import CORS

from database import init_db
from token_api import token_bp
from franchise_api import franchise_bp
from goods.goods_api import goods_bp
from orders.orders_api import orders_bp
from platforms.shein_api import shein_bp
from platforms.temu_api import temu_bp
from platforms.tiktok_api import tiktok_bp


def _parse_cors_origins(value: str):
    raw = (value or "").strip()
    if not raw or raw == "*":
        return "*"
    origins = [o.strip() for o in raw.split(",") if o.strip()]
    return origins or "*"


def create_app() -> Flask:
    load_dotenv()

    base_dir = os.path.dirname(os.path.abspath(__file__))
    frontend_dir = os.path.abspath(os.path.join(base_dir, "..", "frontend"))
    data_dir = os.path.abspath(os.path.join(base_dir, "..", "data"))

    app = Flask(__name__, static_folder=frontend_dir, static_url_path="")
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    app.logger.setLevel(logging.INFO)

    # Initialize SQLite database (create tables + admin account on first run)
    init_db()

    # Serve data directory (images, etc.) at /data/
    from flask import send_from_directory

    @app.route("/data/<path:filename>")
    def serve_data(filename):
        return send_from_directory(data_dir, filename)

    CORS(
        app,
        resources={r"/api/*": {"origins": _parse_cors_origins(os.getenv("CORS_ORIGINS", "*"))}},
        supports_credentials=False,
    )

    app.register_blueprint(token_bp)
    app.register_blueprint(franchise_bp)
    app.register_blueprint(orders_bp)
    app.register_blueprint(goods_bp)
    app.register_blueprint(tiktok_bp)
    app.register_blueprint(shein_bp)
    app.register_blueprint(temu_bp)

    @app.get("/api/health")
    def health():
        return {"ok": True}

    @app.get("/")
    def index():
        return app.send_static_file("login.html")

    @app.after_request
    def _no_cache_static_assets(resp):
        path = request.path if request else ""
        if path and (path.endswith(".html") or path.endswith(".js") or path.endswith(".css")):
            resp.headers["Cache-Control"] = "no-store"
        return resp

    return app


app = create_app()


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5052"))
    debug = os.getenv("DEBUG", "").strip().lower() in {"1", "true", "yes", "y"}
    app.run(host="0.0.0.0", port=port, debug=debug)

