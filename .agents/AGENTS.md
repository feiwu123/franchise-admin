# Repository Guidelines

## 🚨 Database Schema Freeze Policy (Highest Priority)

> **This rule is the HIGHEST PRIORITY constraint for all database-related operations. No exceptions.**

This project has been deployed to production. All database table structures are **frozen** as of the go-live date. The following rules apply to ALL agents and contributors:

### Core Rules

1. **Existing tables are IMMUTABLE**
   - Once a table schema is finalized and deployed, it is **permanently locked**.
   - You **MUST NOT** add, modify, rename, or delete any column in an existing table.
   - You **MUST NOT** drop or rename any existing table.
   - You **MUST NOT** alter indexes, constraints, or default values on existing tables.

2. **All schema changes MUST be incremental (additive only)**
   - If a new field is needed, you **MUST create a new extension table** instead of modifying the existing table.
   - The new extension table should reference the original table via a foreign key or logical key relationship.
   - Naming convention for extension tables: `{original_table_name}_ext_{feature_description}` (e.g., `orders_ext_delivery_tracking`).

3. **New tables are allowed**
   - You may freely create entirely new tables for new features.
   - New tables must follow the project's existing naming and coding conventions.

4. **Migration scripts must be additive**
   - All Alembic / migration scripts must only contain `CREATE TABLE` or `CREATE INDEX` operations.
   - Migration scripts **MUST NOT** contain `ALTER TABLE`, `DROP TABLE`, `DROP COLUMN`, or any destructive DDL.

### Examples

```
# ❌ FORBIDDEN — Adding a column to an existing table
ALTER TABLE orders ADD COLUMN delivery_status VARCHAR(50);

# ✅ CORRECT — Creating a new extension table
CREATE TABLE orders_ext_delivery (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL,       -- references orders.id
    delivery_status VARCHAR(50),
    tracking_number VARCHAR(100),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (order_id) REFERENCES orders(id)
);
```

### Rationale

- Prevents breaking changes to production data and downstream consumers.
- Ensures backward compatibility with existing APIs and reports.
- Enables safe, rollback-friendly deployments.

---

## Project Structure & Module Organization
- `frontend/`: Static dashboard/login HTML, modular JS with `app.js` plus `js/`, `components/`, `pages/`, `styles/`, `utils/`, `public/` assets.
- `backend/`: Flask proxy and APIs with feature modules under `goods/` and `orders/`.
- `docs/`: Feature documentation organized by module; update when behavior or UI shifts.
- `data/`: Runtime data including SQLite databases and product images.

## Build, Test, and Development Commands
- Create env and install: `cd backend && python -m venv venv && venv\Scripts\activate` (Win) or `source venv/bin/activate` (Unix), then `pip install -r requirements.txt`.
- Run backend: `python app.py` -> Flask on :5000.
- Serve frontend: from `frontend/` run `python -m http.server 8080` and open `http://localhost:8080/login.html`.

## Coding Style & Naming Conventions
- Python: PEP8, 4-space indents, snake_case; add docstrings to public endpoints; prefer `logging` to `print`.
- JavaScript: ES6 modules/classes, camelCase, `const`/`let` plus template literals; keep modules small.
- HTML/CSS: kebab-case for IDs/classes; place shared styles in `styles/`; keep inline styles minimal.
- SQL / Database: snake_case for table and column names; always include `created_at` timestamp on new tables.

## Commit & Pull Request Guidelines
- Conventional Commits: `feat:`, `fix(scope):`, `docs:`, `refactor:`, `test:`, `chore:`.
- PRs must describe motivation, key changes, testing performed, and affected endpoints/pages.
