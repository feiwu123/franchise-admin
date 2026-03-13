"""
Database layer for franchise-admin-module.

Uses SQLAlchemy Core so the same codebase works with SQLite, MySQL, or PostgreSQL.
Switch database by setting the DATABASE_URL environment variable:
    SQLite  (default): sqlite:///data/db/franchise.db
    MySQL:             mysql+pymysql://user:pass@host:3306/franchise_db
    PostgreSQL:        postgresql+psycopg2://user:pass@host:5432/franchise_db
"""

import hashlib
import os
import threading

import sqlalchemy as sa
from sqlalchemy import (
    Column, Integer, Text, Float, Index,
    MetaData, Table, create_engine, text,
)

# ─── Engine ───────────────────────────────────────────────────────────

# Build an absolute default path based on this file's location
_BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_DB_FILE = os.path.join(_BASE_DIR, "data", "db", "franchise.db")
os.makedirs(os.path.dirname(_DB_FILE), exist_ok=True)
_DEFAULT_URL = f"sqlite:///{_DB_FILE.replace(os.sep, '/')}"
DATABASE_URL = os.environ.get("DATABASE_URL", _DEFAULT_URL)

_engine_kwargs = {}
if DATABASE_URL.startswith("sqlite"):
    _engine_kwargs["connect_args"] = {"check_same_thread": False}
    _engine_kwargs["pool_pre_ping"] = True
else:
    _engine_kwargs["pool_size"] = 10
    _engine_kwargs["pool_recycle"] = 3600
    _engine_kwargs["pool_pre_ping"] = True

engine = create_engine(DATABASE_URL, echo=False, **_engine_kwargs)
metadata = MetaData()


# ─── Table declarations ──────────────────────────────────────────────

franchise_admin = Table("franchise_admin", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("franchise_id", Text, unique=True, nullable=False),
    Column("username", Text, unique=True, nullable=False),
    Column("password_hash", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("region", Text, server_default=""),
    Column("status", Integer, server_default="1"),
    Column("contact_phone", Text, server_default=""),
    Column("contact_email", Text, server_default=""),
    Column("join_date", Text, server_default=""),
    Column("expire_date", Text, server_default=""),
    Column("created_at", Text, server_default=sa.func.now()),
    Column("updated_at", Text, server_default=sa.func.now()),
)

franchise_token = Table("franchise_token", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("franchise_id", Text, nullable=False),
    Column("token", Text, unique=True, nullable=False),
    Column("expire_at", Text, nullable=False),
    Column("created_at", Text, server_default=sa.func.now()),
    Column("ip", Text, server_default=""),
    Column("user_agent", Text, server_default=""),
)

supplier = Table("supplier", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("franchise_id", Text, nullable=False, server_default=""),
    Column("name", Text, nullable=False),
    Column("contact", Text, server_default=""),
    Column("phone", Text, server_default=""),
    Column("status", Integer, server_default="1"),
    Column("created_at", Text, server_default=sa.func.now()),
)

franchise_order = Table("franchise_order", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("order_id", Text, unique=True, nullable=False),
    Column("order_sn", Text, unique=True, nullable=False),
    Column("franchise_id", Text, nullable=False),
    Column("extension_code", Text, nullable=False, server_default=""),
    Column("supplier_id", Integer),
    Column("order_status", Integer, server_default="0"),
    Column("shipping_status", Integer, server_default="0"),
    Column("pay_status", Integer, server_default="0"),
    Column("third_order_status", Text, server_default=""),
    Column("goods_amount", Float, server_default="0"),
    Column("surplus", Float, server_default="0"),
    Column("invoice_no", Text, server_default=""),
    Column("ali_order_sn", Text, server_default=""),
    Column("alibaba_order_status", Text, server_default=""),
    Column("pay_url", Text, server_default=""),
    Column("merge_order", Text, server_default=""),
    Column("add_time", Integer, nullable=False),
    Column("short_order_time", Text, server_default=""),
    Column("customer_name", Text, server_default=""),
    Column("product_name", Text, server_default=""),
    Column("quantity", Integer, server_default="1"),
    Column("source", Text, server_default=""),
    Column("created_at", Text, server_default=sa.func.now()),
    Column("updated_at", Text, server_default=sa.func.now()),
)

franchise_order_goods = Table("franchise_order_goods", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("order_id", Text, nullable=False),
    Column("goods_name", Text, nullable=False),
    Column("goods_sn", Text, server_default=""),
    Column("goods_number", Integer, server_default="1"),
    Column("goods_img", Text, server_default=""),
    Column("goods_price", Float, server_default="0"),
    Column("ali_seller_sn", Text, server_default=""),
    Column("supplier_id", Integer),
)

franchise_refund = Table("franchise_refund", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("refund_id", Text, unique=True, nullable=False),
    Column("order_id", Text, nullable=False),
    Column("franchise_id", Text, nullable=False),
    Column("customer_name", Text, server_default=""),
    Column("amount", Float, nullable=False),
    Column("type", Text, nullable=False, server_default="full"),
    Column("status", Text, server_default="pending_refund"),
    Column("reason", Text, server_default=""),
    Column("reject_reason", Text, server_default=""),
    Column("request_time", Text, server_default=sa.func.now()),
    Column("process_time", Text),
)

franchise_product = Table("franchise_product", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("product_id", Text, unique=True, nullable=False),
    Column("franchise_id", Text, nullable=False),
    Column("sku", Text, nullable=False),
    Column("custom_sku", Text, server_default=""),
    Column("name", Text, nullable=False),
    Column("category", Text, server_default=""),
    Column("warehouse", Text, server_default=""),
    Column("price", Float, server_default="0"),
    Column("stock", Integer, server_default="0"),
    Column("image", Text, server_default=""),
    Column("source", Text, nullable=False, server_default="franchise"),
    Column("status", Text, server_default="on_sale"),
    Column("main_product_id", Text, server_default=""),
    Column("created_at", Text, server_default=sa.func.now()),
    Column("updated_at", Text, server_default=sa.func.now()),
)

franchise_product_review = Table("franchise_product_review", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("product_id", Text, nullable=False),
    Column("franchise_id", Text, nullable=False),
    Column("status", Text, server_default="pending"),
    Column("reject_reason", Text, server_default=""),
    Column("submit_time", Text, server_default=sa.func.now()),
    Column("review_time", Text),
    Column("reviewer_id", Integer),
)

franchise_warehouse = Table("franchise_warehouse", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("warehouse_id", Text, unique=True, nullable=False),
    Column("franchise_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("type", Text, nullable=False, server_default="self"),
    Column("address", Text, server_default=""),
    Column("contact", Text, server_default=""),
    Column("phone", Text, server_default=""),
    Column("status", Integer, server_default="1"),
    Column("created_at", Text, server_default=sa.func.now()),
)

franchise_customer = Table("franchise_customer", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("customer_id", Text, unique=True, nullable=False),
    Column("franchise_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("email", Text, server_default=""),
    Column("phone", Text, server_default=""),
    Column("balance", Float, server_default="0"),
    Column("total_spent", Float, server_default="0"),
    Column("total_recharge", Float, server_default="0"),
    Column("order_count", Integer, server_default="0"),
    Column("created_at", Text, server_default=sa.func.now()),
)

franchise_customer_transaction = Table("franchise_customer_transaction", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("customer_id", Text, nullable=False),
    Column("type", Text, nullable=False),
    Column("amount", Float, nullable=False),
    Column("balance_after", Float, server_default="0"),
    Column("description", Text, server_default=""),
    Column("order_id", Text, server_default=""),
    Column("operator", Text, server_default=""),
    Column("created_at", Text, server_default=sa.func.now()),
)

platform_goods = Table("platform_goods", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("franchise_id", Text, nullable=False, server_default=""),
    Column("platform", Text, nullable=False),
    Column("goods_id", Text, nullable=False),
    Column("goods_name", Text, server_default=""),
    Column("goods_sn", Text, server_default=""),
    Column("goods_thumb", Text, server_default=""),
    Column("goods_image", Text, server_default=""),
    Column("is_on_sale", Text, server_default="1"),
    Column("review_status", Text, server_default="3"),
    Column("created_at", Text, server_default=sa.func.now()),
    Column("updated_at", Text, server_default=sa.func.now()),
    Column("info_json", Text, server_default=""),
)

platform_brand = Table("platform_brand", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("franchise_id", Text, nullable=False, server_default=""),
    Column("platform", Text, nullable=False),
    Column("brand_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("authorized_status", Text, server_default=""),
    Column("created_at", Text, server_default=sa.func.now()),
    Column("updated_at", Text, server_default=sa.func.now()),
)

platform_warehouse_t = Table("platform_warehouse", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("franchise_id", Text, nullable=False, server_default=""),
    Column("platform", Text, nullable=False),
    Column("warehouse_id", Text, nullable=False),
    Column("name", Text, nullable=False),
    Column("created_at", Text, server_default=sa.func.now()),
)

platform_category = Table("platform_category", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("platform", Text, nullable=False),
    Column("cat_id", Text, nullable=False),
    Column("parent_id", Text, server_default="0"),
    Column("cat_name", Text, nullable=False),
    Column("is_leaf", Integer, server_default="0"),
    Column("cat_path_text", Text, server_default=""),
    Column("extra_json", Text, server_default=""),
)

platform_template = Table("platform_template", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("platform", Text, nullable=False),
    Column("cat_id", Text, nullable=False),
    Column("template_json", Text, nullable=False),
    Column("updated_at", Text, server_default=sa.func.now()),
)

main_product = Table("main_product", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("franchise_id", Text, nullable=False, server_default=""),
    Column("product_id", Text, unique=True, nullable=False),
    Column("name", Text, nullable=False),
    Column("sku", Text, nullable=False),
    Column("category", Text, server_default=""),
    Column("price", Float, server_default="0"),
    Column("image", Text, server_default=""),
    Column("platforms_json", Text, server_default="[]"),
    Column("created_at", Text, server_default=sa.func.now()),
    Column("updated_at", Text, server_default=sa.func.now()),
)

franchise_order_extra = Table("franchise_order_extra", metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("order_sn", Text, unique=True, nullable=False),
    Column("invoice_url", Text, server_default=""),
    Column("picking_url", Text, server_default=""),
    Column("settlement_url", Text, server_default=""),
    Column("print_all_url", Text, server_default=""),
    Column("regenerate_url", Text, server_default=""),
    Column("alibaba_pay_url", Text, server_default=""),
    Column("alibaba_file_url", Text, server_default=""),
    Column("label_url", Text, server_default=""),
    Column("order_file_url", Text, server_default=""),
    Column("updated_at", Text, server_default=sa.func.now()),
)


# ─── Connection helper ────────────────────────────────────────────────

# Thread-local storage for backward-compat connection reuse
_local = threading.local()


def get_connection():
    """Return a SQLAlchemy Connection for the current thread.

    The connection stays open for the lifetime of the thread, matching
    the old sqlite3 behavior. For web requests Flask already manages
    thread scope.
    """
    conn = getattr(_local, "conn", None)
    if conn is None or conn.closed:
        _local.conn = engine.connect()
        # For SQLite, enable row-dict access via Row._mapping
    return _local.conn


# ─── Init ─────────────────────────────────────────────────────────────

def init_db():
    """Create all tables and seed the default admin account."""
    metadata.create_all(engine)
    _seed_admin()


def _seed_admin():
    """Ensure at least one admin account exists."""
    with engine.connect() as conn:
        row = conn.execute(text("SELECT COUNT(*) AS cnt FROM franchise_admin")).fetchone()
        if row[0] > 0:
            return
        pw_hash = hashlib.sha256("admin123".encode()).hexdigest()
        conn.execute(text(
            """INSERT INTO franchise_admin
               (franchise_id, username, password_hash, name, region, status, join_date)
               VALUES (:fid, :user, :pw, :name, :region, 1, :jdate)"""
        ), {
            "fid": "FRA-DEMO-001", "user": "admin", "pw": pw_hash,
            "name": "演示加盟商", "region": "华东区",
            "jdate": "2026-03-11",
        })
        conn.commit()


# Auto-init on import
init_db()
