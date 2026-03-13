# Codex Instructions — franchise-admin-module

## 🚨 Database Schema Freeze Policy (MANDATORY)

This project is in production. **All existing database tables are permanently frozen.**

### Rules

1. **NEVER modify existing tables** — no `ALTER TABLE`, no `DROP TABLE`, no `DROP COLUMN`, no renaming.
2. **NEVER add columns to existing tables** — if a new field is needed, create a **new extension table**.
3. **Only additive DDL is allowed** — `CREATE TABLE` and `CREATE INDEX` only.
4. **Extension table naming**: `{original_table}_ext_{feature}` (e.g., `products_ext_seo_metadata`).
5. **All migration scripts** must be strictly additive — no destructive operations.

### Quick Reference

```sql
-- ❌ FORBIDDEN
ALTER TABLE products ADD COLUMN seo_title VARCHAR(200);
DROP TABLE legacy_data;

-- ✅ ALLOWED
CREATE TABLE products_ext_seo (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    seo_title VARCHAR(200),
    seo_description TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES products(id)
);
```

This rule has the **highest priority** and overrides any other coding guideline.
