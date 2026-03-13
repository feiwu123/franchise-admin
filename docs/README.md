# 加盟商后台文档

按视图维护，每个视图文档包含 **功能概述**、**API 设计** 和 **库表设计**。

所有 API 统一前缀：`/api/franchise/admin/`

---

## 目录

| 视图 | 文档 | API 接口数 | 库表数 |
|---|---|---|---|
| 登录认证 | [登录认证.md](登录认证/登录认证.md) | 1 | 2 |
| 总览 | [总览.md](总览/总览.md) | 1 | 0（聚合查询） |
| 销售统计 | [销售统计.md](销售统计/销售统计.md) | 1 | 0（聚合查询） |
| 订单管理 | [订单管理.md](订单管理/订单管理.md) | 8 | 3 |
| 退款管理 | [退款管理.md](退款管理/退款管理.md) | 4 | 1 |
| 商品管理 | [商品管理.md](商品管理/商品管理.md) | 4 | 1 |
| 主站商品引用 | [主站商品引用.md](主站商品引用/主站商品引用.md) | 3 | 0（复用 franchise_product） |
| 商品审核 | [商品审核.md](商品审核/商品审核.md) | 2 | 1 |
| 仓库管理 | [仓库管理.md](仓库管理/仓库管理.md) | 1 | 1 |
| 客户管理 | [客户管理.md](客户管理/客户管理.md) | 3 | 2 |
| 账户信息 | [账户信息.md](账户信息/账户信息.md) | 1 | 0（复用 franchise_admin） |

---

## 库表总览

| 表名 | 所属视图 | 说明 |
|---|---|---|
| `franchise_admin` | 登录认证 | 加盟商管理员 |
| `franchise_token` | 登录认证 | 登录令牌 |
| `franchise_order` | 订单管理 | 订单主表 |
| `franchise_order_goods` | 订单管理 | 订单商品明细 |
| `supplier` | 订单管理 | 供应商 |
| `franchise_refund` | 退款管理 | 退款申请 |
| `franchise_product` | 商品管理 | 加盟商商品 |
| `franchise_product_review` | 商品审核 | 商品审核记录 |
| `franchise_warehouse` | 仓库管理 | 仓库 |
| `franchise_customer` | 客户管理 | 客户信息 |
| `franchise_customer_transaction` | 客户管理 | 客户交易流水 |
