import { getAuth, clearAuth, hasAuthSession } from "../js/auth.js?v=2026-03-10-1";
import { postAuthedJson } from "../js/apiClient.js?v=2026-03-10-1";
import { showModal, showConfirm, showPrompt } from "../js/modal.js?v=2026-03-10-1";
import { copyToClipboard, ensureImageViewer, openExternalUrl } from "./dashboard-shared.js?v=2026-03-10-1";
import { setupOrdersList } from "./dashboard-orders.js?v=2026-03-10-1";
import { setupShein } from "./dashboard-shein.js?v=2026-03-10-1";
import { setupTikTok } from "./dashboard-tiktok.js?v=2026-03-10-1";
import { setupTemu } from "./dashboard-temu.js?v=2026-03-10-1";

/* ── Route / View helpers ── */
const VIEW_IDS = [
    "overview", "statistics", "orders", "refunds",
    "upload-shein", "upload-tiktok", "upload-temu",
    "main-products", "review",
    "warehouse", "customers", "profile",
];

const VIEW_TITLES = {
    overview: "总览",
    statistics: "销售统计",
    orders: "订单管理",
    refunds: "退款管理",
    "upload-shein": "Shein",
    "upload-tiktok": "TikTok",
    "upload-temu": "TEMU",
    "main-products": "主站商品引用",
    review: "商品审核",
    warehouse: "仓库管理",
    customers: "客户管理",
    profile: "账户信息",
};

function showView(id) {
    VIEW_IDS.forEach((v) => {
        const el = document.getElementById(`view-${v}`);
        if (!el) return;
        if (v === id) {
            el.classList.remove("hidden");
            el.classList.add("panel-enter");
        } else {
            el.classList.add("hidden");
            el.classList.remove("panel-enter");
        }
    });

    // Update active nav
    document.querySelectorAll("[data-nav]").forEach((a) => {
        a.classList.toggle("active", a.dataset.nav === id);
    });

    // Update title
    const titleEl = document.getElementById("page-title");
    if (titleEl) titleEl.textContent = VIEW_TITLES[id] || id;
}

function routeFromHash() {
    const raw = (window.location.hash || "").replace(/^#/, "");
    const hash = raw.split("?")[0];
    if (hash === "products") return "upload-shein";
    return VIEW_IDS.includes(hash) ? hash : "overview";
}

/* ── Escape HTML ── */
function esc(s) {
    const d = document.createElement("div");
    d.textContent = String(s ?? "");
    return d.innerHTML;
}

/* ── Toast notification ── */
function showToast(msg, type = "success") {
    const existing = document.getElementById("toast-notify");
    if (existing) existing.remove();
    const colors = { success: "bg-emerald-500", error: "bg-red-500", info: "bg-accent", warning: "bg-amber-500" };
    const toast = document.createElement("div");
    toast.id = "toast-notify";
    toast.className = `fixed top-4 right-4 z-[9999] ${colors[type] || colors.info} text-white px-5 py-3 rounded-xl shadow-lg text-sm font-semibold flex items-center gap-2`;
    toast.innerHTML = `<i class="fas fa-${type === 'success' ? 'check-circle' : type === 'error' ? 'exclamation-circle' : type === 'warning' ? 'exclamation-triangle' : 'info-circle'}"></i> ${esc(msg)}`;
    document.body.appendChild(toast);
    setTimeout(() => { toast.style.opacity = "0"; toast.style.transition = "opacity 0.3s"; setTimeout(() => toast.remove(), 300); }, 2500);
}

function statusBadge(status, label) {
    const colors = {
        pending: "bg-amber-50 text-amber-700 border-amber-200",
        shipped: "bg-blue-50 text-blue-700 border-blue-200",
        delivered: "bg-emerald-50 text-emerald-700 border-emerald-200",
        refunded: "bg-red-50 text-red-700 border-red-200",
        on_sale: "bg-emerald-50 text-emerald-700 border-emerald-200",
        off_sale: "bg-slate-100 text-slate-500 border-slate-200",
        out_of_stock: "bg-red-50 text-red-600 border-red-200",
        approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
        pending_review: "bg-amber-50 text-amber-700 border-amber-200",
        rejected: "bg-red-50 text-red-600 border-red-200",
    };
    const cls = colors[status] || "bg-slate-100 text-slate-500 border-slate-200";
    return `<span class="inline-flex items-center text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${cls}">${esc(label || status)}</span>`;
}

const STATUS_LABELS = {
    pending: "待处理", shipped: "已发货", delivered: "已完成", refunded: "已退款",
    on_sale: "在售", off_sale: "已下架", out_of_stock: "缺货",
};

function sourceBadge(source) {
    if (source === "main") return `<span class="inline-flex items-center text-[10px] font-bold px-2 py-0.5 rounded-full bg-indigo-50 text-indigo-600 border border-indigo-200">主站</span>`;
    return `<span class="inline-flex items-center text-[10px] font-bold px-2 py-0.5 rounded-full bg-teal-50 text-teal-600 border border-teal-200">加盟</span>`;
}

/* ── Load overview stats ── */
async function loadOverview(auth) {
    const res = await postAuthedJson("/api/franchise/statistics", {});
    if (String(res?.code) !== "0") return;
    const d = res.data;
    const $ = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    $("stat-month-orders", d.month_orders ?? "-");
    $("stat-month-revenue", `¥${(d.month_revenue ?? 0).toLocaleString()}`);
    $("stat-pending", d.pending_orders ?? "-");
    $("stat-products", d.total_products ?? "-");
    $("stat-total-orders", d.total_orders ?? "-");
    $("stat-total-revenue", `¥${(d.total_revenue ?? 0).toLocaleString()}`);
    $("stat-shipped", d.shipped_orders ?? "-");
    $("stat-delivered", d.delivered_orders ?? "-");
    $("overview-name", auth.name || "-");
    $("overview-region", auth.region || "-");
    $("overview-user", auth.user || "-");
    $("overview-expire", auth.expire || "-");
}

/* ── Load statistics ── */
async function loadStatistics() {
    const res = await postAuthedJson("/api/franchise/statistics", {});
    if (String(res?.code) !== "0") return;
    const d = res.data;
    const $ = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = v; };
    $("stats-total-sales", `¥${(d.total_revenue ?? 0).toLocaleString()}`);
    $("stats-total-recharge", `¥${(d.total_recharge ?? 0).toLocaleString()}`);
    $("stats-total-orders-count", d.total_orders ?? "-");

    // Top customers
    const topC = d.top_customers || [];
    const tcEl = document.getElementById("stats-top-customers");
    if (tcEl) {
        if (!topC.length) { tcEl.innerHTML = `<div class="text-sm text-slate-400">暂无数据</div>`; }
        else {
            tcEl.innerHTML = topC.map((c, i) => `
        <div class="flex items-center justify-between px-3 py-2 rounded-xl border border-slate-200/60 bg-white/80">
          <div class="flex items-center gap-2">
            <span class="w-5 h-5 rounded-full bg-accent/10 text-accent text-[10px] font-bold flex items-center justify-center">${i + 1}</span>
            <span class="text-sm font-semibold text-slate-700">${esc(c.name)}</span>
          </div>
          <span class="text-xs font-bold text-slate-500">${c.order_count} 单</span>
        </div>`).join("");
        }
    }

    // Hot products
    const topP = d.top_products || [];
    const tpEl = document.getElementById("stats-hot-products");
    if (tpEl) {
        if (!topP.length) { tpEl.innerHTML = `<div class="text-sm text-slate-400">暂无数据</div>`; }
        else {
            tpEl.innerHTML = topP.map((p, i) => `
        <div class="flex items-center justify-between px-3 py-2 rounded-xl border border-slate-200/60 bg-white/80">
          <div class="flex items-center gap-2">
            <span class="w-5 h-5 rounded-full bg-violet-100 text-violet-600 text-[10px] font-bold flex items-center justify-center">${i + 1}</span>
            <span class="text-sm font-semibold text-slate-700">${esc(p.name)}</span>
          </div>
          <span class="text-xs font-bold text-slate-500">${p.sold_count} 件 / ¥${(p.revenue ?? 0).toLocaleString()}</span>
        </div>`).join("");
        }
    }
}

/* ── Load orders ── */
async function loadOrders() {
    const status = document.getElementById("orders-filter")?.value || "";
    const source = document.getElementById("orders-source-filter")?.value || "";
    const res = await postAuthedJson("/api/franchise/orders", { status: status || undefined, source: source || undefined });
    const tbody = document.getElementById("orders-tbody");
    const countEl = document.getElementById("orders-count");
    if (!tbody) return;

    if (String(res?.code) !== "0" || !res.data?.orders?.length) {
        tbody.innerHTML = `<tr><td colspan="10" class="px-5 py-12 text-center text-slate-400 text-sm">暂无订单</td></tr>`;
        if (countEl) countEl.textContent = "共 0 条";
        return;
    }

    const orders = res.data.orders;
    if (countEl) countEl.textContent = `共 ${orders.length} 条`;
    tbody.innerHTML = orders.map((o) => `
    <tr class="orders-row">
      <td class="px-5 py-3"><input type="checkbox" class="order-check rounded" data-id="${esc(o.id)}"></td>
      <td class="px-5 py-3 text-xs font-mono font-semibold text-slate-600">${esc(o.id)}</td>
      <td class="px-5 py-3 text-sm font-semibold">${esc(o.customer_name)}</td>
      <td class="px-5 py-3 text-sm">${esc(o.product_name)}</td>
      <td class="px-5 py-3 text-center">${sourceBadge(o.source || "franchise")}</td>
      <td class="px-5 py-3 text-center text-sm">${o.quantity}</td>
      <td class="px-5 py-3 text-right text-sm font-bold">¥${(o.total_price ?? 0).toFixed(2)}</td>
      <td class="px-5 py-3 text-center">${statusBadge(o.status, STATUS_LABELS[o.status] || o.status)}</td>
      <td class="px-5 py-3 text-xs text-slate-400">${esc(o.created_at)}</td>
      <td class="px-5 py-3 text-center">
        <button class="text-xs ${o.status === 'refunded' ? 'text-slate-300 cursor-default' : 'text-accent hover:underline'} font-semibold order-refund-btn" data-id="${esc(o.id)}" ${o.status === 'refunded' ? 'disabled' : ''}>
          ${o.status === 'refunded' ? '已退' : '退款'}
        </button>
      </td>
    </tr>`).join("");
}

/* ── Load products ── */
async function loadProducts() {
    const res = await postAuthedJson("/api/franchise/products", {});
    const tbody = document.getElementById("products-tbody");
    const countEl = document.getElementById("products-count");
    if (!tbody) return;

    if (String(res?.code) !== "0" || !res.data?.products?.length) {
        tbody.innerHTML = `<tr><td colspan="11" class="px-5 py-12 text-center text-slate-400 text-sm">暂无商品</td></tr>`;
        if (countEl) countEl.textContent = "共 0 件";
    }

    const products = res.data.products;
    if (countEl) countEl.textContent = `共 ${products.length} 件`;
    tbody.innerHTML = products.map((p) => {
        const isMain = (p.source || "franchise") === "main";
        const customSkuHtml = isMain
            ? `<div class="mt-1"><button class="product-custom-sku-btn text-[10px] text-indigo-500 hover:text-indigo-700 font-semibold transition-colors" data-id="${esc(p.id)}" data-sku="${esc(p.sku || p.id)}" title="主站商品：货号可能冲突，点击自定义"><i class="fas fa-pen-to-square mr-0.5"></i>自定义货号</button></div>`
            : "";
        return `
    <tr class="table-row-hover">
      <td class="px-5 py-3"><input type="checkbox" class="product-check rounded" data-id="${esc(p.id)}"></td>
      <td class="px-5 py-3 text-center">
        ${p.image ? `<img src="${esc(p.image)}" class="product-thumb" alt="${esc(p.name)}" onerror="this.style.display='none'">` : `<div class="product-thumb flex items-center justify-center"><i class="fas fa-image text-slate-300 text-[14px]"></i></div>`}
      </td>
      <td class="px-5 py-3">
        <div class="text-xs font-mono font-semibold text-slate-600">${esc(p.sku || p.id)}</div>
        ${customSkuHtml}
      </td>
      <td class="px-5 py-3 text-sm font-semibold">${esc(p.name)}</td>
      <td class="px-5 py-3 text-sm text-slate-500">${esc(p.category)}</td>
      <td class="px-5 py-3 text-sm text-slate-500">${esc(p.warehouse || "-")}</td>
      <td class="px-5 py-3 text-right text-sm font-bold">¥${(p.price ?? 0).toFixed(2)}</td>
      <td class="px-5 py-3 text-center text-sm">${p.stock ?? 0}</td>
      <td class="px-5 py-3 text-center">${sourceBadge(p.source || "franchise")}</td>
      <td class="px-5 py-3 text-center">${statusBadge(p.status, STATUS_LABELS[p.status] || p.status)}</td>
      <td class="px-5 py-3 text-center">
        <div class="flex items-center justify-center gap-1.5">
          <button class="text-xs text-accent hover:underline font-semibold product-edit-btn" data-id="${esc(p.id)}" data-name="${esc(p.name)}" title="编辑"><i class="fas fa-pen text-[10px]"></i></button>
          <button class="text-xs ${p.status === 'on_sale' ? 'text-amber-500' : 'text-emerald-500'} hover:underline font-semibold product-toggle-btn" data-id="${esc(p.id)}" title="${p.status === 'on_sale' ? '下架' : '上架'}">
            <i class="fas ${p.status === 'on_sale' ? 'fa-eye-slash' : 'fa-eye'} text-[10px]"></i>
          </button>
          <button class="text-xs text-red-400 hover:underline font-semibold product-delete-btn" data-id="${esc(p.id)}" title="删除"><i class="fas fa-trash-alt text-[10px]"></i></button>
        </div>
      </td>
    </tr>`;
    }).join("");
}

/* ── Customer data — loaded from API ── */
let _cachedCustomers = [];

const TX_TYPE_STYLE = {
    recharge: { icon: "fa-arrow-up", color: "text-emerald-600", bg: "bg-emerald-50", border: "border-emerald-200", label: "充值" },
    order: { icon: "fa-shopping-bag", color: "text-blue-600", bg: "bg-blue-50", border: "border-blue-200", label: "消费" },
    refund: { icon: "fa-undo", color: "text-amber-600", bg: "bg-amber-50", border: "border-amber-200", label: "退款" },
    deduct: { icon: "fa-minus", color: "text-red-500", bg: "bg-red-50", border: "border-red-200", label: "扣款" },
};

/* ── Load customers (API-driven) ── */
async function loadCustomers() {
    try {
        const res = await postAuthedJson("/api/franchise/customers", {});
        if (String(res?.code) === "0" && Array.isArray(res.data?.customers)) {
            _cachedCustomers = res.data.customers;
        } else {
            _cachedCustomers = [];
        }
    } catch { _cachedCustomers = []; }
    renderCustomerStats(_cachedCustomers);
    renderCustomerTable(_cachedCustomers);
    const detailPanel = document.getElementById("customer-detail-panel");
    if (detailPanel) detailPanel.classList.add("hidden");
}

function renderCustomerStats(customers) {
    const el = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
    const totalCustomers = customers.length;
    const totalBalance = customers.reduce((s, c) => s + (c.balance ?? 0), 0);
    const totalSpent = customers.reduce((s, c) => s + (c.total_spent ?? 0), 0);
    el("cust-stat-total", totalCustomers);
    el("cust-stat-balance", `¥${totalBalance.toLocaleString("zh-CN", { minimumFractionDigits: 2 })}`);
    el("cust-stat-spent", `¥${totalSpent.toLocaleString("zh-CN", { minimumFractionDigits: 2 })}`);
}

function renderCustomerTable(customers) {
    const tbody = document.getElementById("customers-tbody");
    if (!tbody) return;

    if (!customers.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="px-5 py-12 text-center text-slate-400 text-sm"><i class="fas fa-users-slash mr-2"></i>暂无客户</td></tr>`;
    }

    tbody.innerHTML = customers.map((c) => `
    <tr class="table-row-hover" data-customer-id="${esc(c.id || c.customer_id)}">
      <td class="px-5 py-3">
        <div class="flex items-center gap-3">
          <div class="w-8 h-8 rounded-full bg-gradient-to-br from-accent/20 to-secondary/20 flex items-center justify-center flex-shrink-0">
            <span class="text-xs font-black text-accent">${esc(c.name?.charAt(0) || '?')}</span>
          </div>
          <div>
            <div class="text-sm font-bold text-slate-800">${esc(c.name)}</div>
            <div class="text-[10px] text-slate-400">${esc(c.email)}</div>
          </div>
        </div>
      </td>
      <td class="px-5 py-3 text-xs text-slate-500">${esc(c.phone || '-')}</td>
      <td class="px-5 py-3 text-right">
        <div class="text-sm font-extrabold ${c.balance > 0 ? 'text-emerald-600' : 'text-slate-400'}">¥${(c.balance ?? 0).toFixed(2)}</div>
        <div class="text-[10px] text-slate-400">累计消费 ¥${(c.total_spent ?? 0).toLocaleString()}</div>
      </td>
      <td class="px-5 py-3 text-center text-sm font-semibold text-slate-600">${c.order_count ?? 0}</td>
      <td class="px-5 py-3 text-xs text-slate-400">${esc(c.created_at)}</td>
      <td class="px-5 py-3 text-center">
        <div class="flex items-center justify-center gap-1.5">
          <button class="customer-detail-btn text-sm text-accent font-semibold hover:underline px-1.5 py-1" data-id="${esc(c.id || c.customer_id)}" title="查看明细"><i class="fas fa-eye text-xs"></i></button>
          <button class="customer-balance-btn text-sm text-emerald-600 font-semibold hover:underline px-1.5 py-1" data-id="${esc(c.id || c.customer_id)}" title="调整余额"><i class="fas fa-wallet text-xs"></i></button>
        </div>
      </td>
    </tr>`).join("");
}

async function showCustomerDetail(customerId) {
    const panel = document.getElementById("customer-detail-panel");
    const body = document.getElementById("customer-detail-body");
    if (!panel || !body) return;
    let c = null;
    try {
        const res = await postAuthedJson("/api/franchise/customers/detail", { customer_id: customerId });
        if (String(res?.code) === "0" && res.data) c = res.data;
    } catch { /* ignore */ }
    if (!c) { c = _cachedCustomers.find(x => (x.id || x.customer_id) === customerId); }
    if (!c) return;

    const txRows = (c.transactions || []).map(tx => {
        const s = TX_TYPE_STYLE[tx.type] || TX_TYPE_STYLE.order;
        const amountStr = tx.amount >= 0 ? `+¥${tx.amount.toFixed(2)}` : `-¥${Math.abs(tx.amount).toFixed(2)}`;
        const amountColor = tx.amount >= 0 ? 'text-emerald-600' : 'text-red-500';
        return `
        <div class="flex items-start gap-3 py-3 border-b border-slate-50 last:border-0">
            <div class="w-7 h-7 rounded-full ${s.bg} flex items-center justify-center flex-shrink-0 mt-0.5">
                <i class="fas ${s.icon} text-[10px] ${s.color}"></i>
            </div>
            <div class="flex-1 min-w-0">
                <div class="flex items-center justify-between gap-2">
                    <div class="text-xs font-semibold text-slate-700">${esc(tx.desc)}</div>
                    <div class="text-sm font-bold ${amountColor} whitespace-nowrap">${amountStr}</div>
                </div>
                <div class="flex items-center gap-2 mt-0.5">
                    <span class="inline-flex items-center text-[10px] font-bold px-2 py-0.5 rounded-full border ${s.bg} ${s.color} ${s.border}">${s.label}</span>
                    <span class="text-[10px] text-slate-400">${esc(tx.time)}</span>
                    ${tx.order_id ? `<span class="text-[10px] text-slate-400 font-mono">${esc(tx.order_id)}</span>` : ''}
                </div>
            </div>
        </div>`;
    }).join("");

    body.innerHTML = `
        <!-- Customer Header -->
        <div class="flex items-center gap-4 mb-4">
            <div class="w-14 h-14 rounded-2xl bg-gradient-to-br from-accent/20 to-secondary/20 flex items-center justify-center">
                <span class="text-xl font-black text-accent">${esc(c.name?.charAt(0) || '?')}</span>
            </div>
            <div>
                <div class="text-base font-black text-slate-800">${esc(c.name)}</div>
                <div class="text-xs text-slate-400 mt-0.5">${esc(c.email)} · ${esc(c.phone || '-')}</div>
                <div class="text-[10px] text-slate-400 mt-0.5"><i class="far fa-calendar mr-1"></i>注册于 ${esc(c.created_at)}</div>
            </div>
        </div>
        <!-- Balance & Stats -->
        <div class="grid grid-cols-3 gap-3 mb-4">
            <div class="bg-gradient-to-br from-emerald-50 to-emerald-100/50 border border-emerald-200/60 rounded-xl p-3">
                <div class="text-[10px] text-emerald-600 font-bold uppercase">当前余额</div>
                <div class="text-lg font-black text-emerald-700 mt-1">¥${(c.balance ?? 0).toFixed(2)}</div>
            </div>
            <div class="bg-gradient-to-br from-blue-50 to-blue-100/50 border border-blue-200/60 rounded-xl p-3">
                <div class="text-[10px] text-blue-600 font-bold uppercase">累计消费</div>
                <div class="text-lg font-black text-blue-700 mt-1">¥${(c.total_spent ?? 0).toLocaleString()}</div>
            </div>
            <div class="bg-gradient-to-br from-violet-50 to-violet-100/50 border border-violet-200/60 rounded-xl p-3">
                <div class="text-[10px] text-violet-600 font-bold uppercase">订单数</div>
                <div class="text-lg font-black text-violet-700 mt-1">${c.order_count ?? 0}</div>
            </div>
        </div>
        <!-- Transaction History -->
        <div class="bg-slate-50/60 rounded-xl p-4">
            <div class="text-xs font-extrabold text-slate-500 mb-3"><i class="fas fa-history mr-1"></i>交易明细</div>
            ${txRows || '<div class="text-xs text-slate-400 text-center py-4">暂无交易记录</div>'}
        </div>
        <!-- Actions -->
        <div class="flex items-center gap-2 pt-3">
            <button class="customer-balance-btn text-sm bg-emerald-500 text-white px-5 py-2.5 rounded-xl font-bold hover:bg-emerald-600 transition" data-id="${esc(c.id || c.customer_id)}">
                <i class="fas fa-wallet mr-1"></i>调整余额
            </button>
        </div>
    `;

    panel.classList.remove("hidden");
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ── Load profile ── */
async function loadProfile() {
    const res = await postAuthedJson("/api/franchise/profile", {});
    const el = document.getElementById("profile-info");
    if (!el) return;

    if (String(res?.code) !== "0") {
        el.innerHTML = `<div class="text-sm text-slate-400">加载失败</div>`;
    }
    const d = res.data;
    const row = (label, val) => `
    <div class="flex justify-between items-center py-2 border-b border-slate-100 last:border-0">
      <span class="text-sm text-slate-500">${label}</span>
      <span class="text-sm font-bold text-slate-800">${esc(val || "-")}</span>
    </div>`;

    el.innerHTML = [
        row("加盟商ID", d.id),
        row("名称", d.name),
        row("账号", d.user),
        row("区域", d.region),
        row("联系电话", d.contact_phone),
        row("邮箱", d.contact_email),
        row("加盟日期", d.join_date),
        row("到期日期", d.expire_date),
        row("状态", d.status === "active" ? "活跃" : d.status),
    ].join("");
}

/* ── Refund management — API-driven ── */
let _cachedRefunds = [];


const REFUND_STATUS_LABELS = { pending_refund: "待处理", refunded: "已退款", rejected_refund: "已拒绝", rejected: "已拒绝", withdrawn: "已撤回" };
const REFUND_STATUS_COLORS = {
    pending_refund: "bg-amber-50 text-amber-700 border-amber-200",
    refunded: "bg-emerald-50 text-emerald-700 border-emerald-200",
    rejected_refund: "bg-red-50 text-red-600 border-red-200",
    rejected: "bg-red-50 text-red-600 border-red-200",
    withdrawn: "bg-slate-50 text-slate-500 border-slate-200",
};
const REFUND_TYPE_LABELS = { full: "全额退款", partial: "部分退款" };
const REFUND_TYPE_COLORS = { full: "bg-blue-50 text-blue-600 border-blue-200", partial: "bg-purple-50 text-purple-600 border-purple-200" };

async function loadRefunds() {
    try {
        const res = await postAuthedJson("/api/franchise/refunds/lists", {});
        if (String(res?.code) === "0" && Array.isArray(res.data?.list)) {
            _cachedRefunds = res.data.list.map(r => ({
                ref_id: r.refund_id || r.ref_id,
                order_id: r.order_id,
                customer: r.customer_name || r.customer,
                product: r.product || '',
                image: '',
                amount: r.amount,
                type: r.type,
                reason: r.reason || '',
                status: r.status,
                apply_time: r.request_time || r.apply_time,
                process_time: r.process_time || '',
                reject_reason: r.reject_reason || '',
            }));
        }
    } catch { /* ignore */ }
    renderRefundStats();
    renderRefundTable();
}

function renderRefundStats() {
    const pending = _cachedRefunds.filter(r => r.status === "pending_refund").length;
    const completed = _cachedRefunds.filter(r => r.status === "refunded").length;
    const rejected = _cachedRefunds.filter(r => r.status === "rejected_refund" || r.status === "rejected").length;
    const total = _cachedRefunds.filter(r => r.status === "refunded").reduce((s, r) => s + r.amount, 0);
    const el = (id, v) => { const e = document.getElementById(id); if (e) e.textContent = v; };
    el("refund-stat-pending", pending);
    el("refund-stat-completed", completed);
    el("refund-stat-rejected", rejected);
    el("refund-stat-total", `¥${total.toFixed(2)}`);
}

function renderRefundTable() {
    const tbody = document.getElementById("refunds-tbody");
    const summaryEl = document.getElementById("refund-summary");
    if (!tbody) return;

    const statusFilter = document.getElementById("refund-status-filter")?.value || "";
    const keyword = (document.getElementById("refund-keyword")?.value || "").trim().toLowerCase();

    let filtered = _cachedRefunds;
    if (statusFilter) filtered = filtered.filter(r => r.status === statusFilter);
    if (keyword) filtered = filtered.filter(r =>
        (r.ref_id || '').toLowerCase().includes(keyword) || (r.customer || '').includes(keyword) || (r.order_id || '').toLowerCase().includes(keyword) || (r.product || '').includes(keyword)
    );

    if (!filtered.length) {
        tbody.innerHTML = `<tr><td colspan="10" class="px-5 py-12 text-center text-slate-400 text-sm"><i class="fas fa-inbox mr-2"></i>暂无退款记录${keyword ? '（无搜索结果）' : ''}</td></tr>`;
        if (summaryEl) summaryEl.textContent = "共 0 条";
    }

    tbody.innerHTML = filtered.map(r => `
    <tr class="orders-row ${r.status === 'pending_refund' ? 'bg-amber-50/30' : ''}" data-ref="${esc(r.ref_id)}">
      <td class="px-5 py-3">
        <div class="flex items-center gap-2.5">
          ${r.image ? `<img src="${esc(r.image)}" class="w-9 h-9 rounded-lg object-cover border border-slate-100 flex-shrink-0" alt="${esc(r.product)}">` : `<div class="w-9 h-9 rounded-lg bg-slate-100 flex items-center justify-center flex-shrink-0"><i class="fas fa-image text-slate-300 text-xs"></i></div>`}
          <div>
            <div class="text-xs font-mono font-semibold text-slate-600">${esc(r.ref_id)}</div>
            <div class="text-[10px] text-slate-400 truncate max-w-[100px]" title="${esc(r.product)}">${esc(r.product)}</div>
          </div>
        </div>
      </td>
      <td class="px-5 py-3 text-xs font-mono text-slate-500">${esc(r.order_id)}</td>
      <td class="px-5 py-3 text-sm font-semibold">${esc(r.customer)}</td>
      <td class="px-5 py-3 text-xs text-slate-600 max-w-[120px] truncate" title="${esc(r.product)}">${esc(r.product)}</td>
      <td class="px-5 py-3 text-right text-sm font-bold text-red-500">-¥${r.amount.toFixed(2)}</td>
      <td class="px-5 py-3 text-center"><span class="inline-flex items-center text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${REFUND_TYPE_COLORS[r.type] || ''}">${REFUND_TYPE_LABELS[r.type] || r.type}</span></td>
      <td class="px-5 py-3 text-xs text-slate-500 max-w-[150px] truncate" title="${esc(r.reason)}">${esc(r.reason)}</td>
      <td class="px-5 py-3 text-center">${statusBadge(r.status, REFUND_STATUS_LABELS[r.status])}</td>
      <td class="px-5 py-3 text-xs text-slate-400">${esc(r.apply_time)}</td>
      <td class="px-5 py-3 text-center">
        <div class="flex items-center justify-center gap-1.5">
          <button class="refund-detail-btn text-sm text-accent font-semibold hover:underline px-1.5 py-1" data-ref="${esc(r.ref_id)}" title="查看详情"><i class="fas fa-eye text-xs"></i></button>
          ${r.status === 'pending_refund' ? `
            <button class="refund-approve-btn text-sm text-emerald-600 font-semibold hover:underline px-1.5 py-1" data-ref="${esc(r.ref_id)}" title="同意退款"><i class="fas fa-check text-xs"></i></button>
            <button class="refund-reject-btn text-sm text-red-500 font-semibold hover:underline px-1.5 py-1" data-ref="${esc(r.ref_id)}" title="拒绝退款"><i class="fas fa-times text-xs"></i></button>
          ` : ''}
          ${(r.status === 'pending_refund' || r.status === 'refunded') ? `
            <button class="refund-withdraw-btn text-sm text-slate-400 font-semibold hover:underline hover:text-slate-600 px-1.5 py-1" data-ref="${esc(r.ref_id)}" title="撤回退款"><i class="fas fa-undo text-xs"></i></button>
          ` : ''}
        </div>
      </td>
    </tr>`).join("");

    if (summaryEl) summaryEl.textContent = `共 ${filtered.length} 条${keyword || statusFilter ? ` (全部 ${_cachedRefunds.length})` : ''}`;
}

function showRefundDetail(refId) {
    const r = _cachedRefunds.find(x => x.ref_id === refId);
    if (!r) return;
    const panel = document.getElementById("refund-detail-panel");
    const idEl = document.getElementById("refund-detail-id");
    const body = document.getElementById("refund-detail-body");
    if (!panel || !body) return;

    if (idEl) idEl.textContent = r.ref_id;

    const row = (label, value, cls = "") => `<div class="flex justify-between py-2 border-b border-slate-50 last:border-0"><span class="text-xs text-slate-400 font-semibold">${label}</span><span class="text-xs font-bold ${cls || 'text-slate-700'}">${esc(value || "-")}</span></div>`;

    body.innerHTML = `
        <!-- Product thumbnail + Info Grid -->
        ${r.image ? `
        <div class="flex items-center gap-4 mb-1">
            <img src="${esc(r.image)}" class="w-16 h-16 rounded-xl object-cover border border-slate-100 shadow-sm" alt="${esc(r.product)}">
            <div>
                <div class="text-sm font-bold text-slate-800">${esc(r.product)}</div>
                <div class="text-xs text-slate-400 mt-0.5">${esc(r.ref_id)} · ${esc(r.customer)}</div>
                <div class="mt-1">${statusBadge(r.status, REFUND_STATUS_LABELS[r.status])}</div>
            </div>
        </div>
        ` : ''}
        <div class="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div class="space-y-1 bg-slate-50/60 rounded-xl p-4">
                <div class="text-xs font-extrabold text-slate-500 mb-2"><i class="fas fa-file-invoice mr-1"></i>退款信息</div>
                ${row("退款单号", r.ref_id)}
                ${row("关联订单", r.order_id)}
                ${row("退款金额", `-¥${r.amount.toFixed(2)}`, "text-red-500")}
                ${row("退款类型", REFUND_TYPE_LABELS[r.type] || r.type)}
                ${row("当前状态", REFUND_STATUS_LABELS[r.status] || r.status)}
            </div>
            <div class="space-y-1 bg-slate-50/60 rounded-xl p-4">
                <div class="text-xs font-extrabold text-slate-500 mb-2"><i class="fas fa-user mr-1"></i>客户 & 商品</div>
                ${row("客户姓名", r.customer)}
                ${row("退款商品", r.product)}
                ${row("退款原因", r.reason)}
                ${r.reject_reason ? row("拒绝原因", r.reject_reason, "text-red-500") : ""}
            </div>
        </div>
        <!-- Timeline -->
        <div class="bg-slate-50/60 rounded-xl p-4">
            <div class="text-xs font-extrabold text-slate-500 mb-3"><i class="fas fa-clock mr-1"></i>处理时间线</div>
            <div class="space-y-3">
                <div class="flex items-start gap-3">
                    <div class="w-6 h-6 rounded-full bg-amber-100 flex items-center justify-center flex-shrink-0 mt-0.5"><i class="fas fa-paper-plane text-[9px] text-amber-600"></i></div>
                    <div><div class="text-xs font-bold text-slate-700">客户提交退款申请</div><div class="text-[11px] text-slate-400">${esc(r.apply_time)}</div></div>
                </div>
                ${r.process_time ? `
                <div class="flex items-start gap-3">
                    <div class="w-6 h-6 rounded-full ${r.status === 'refunded' ? 'bg-emerald-100' : r.status === 'withdrawn' ? 'bg-slate-100' : 'bg-red-100'} flex items-center justify-center flex-shrink-0 mt-0.5">
                        <i class="fas ${r.status === 'refunded' ? 'fa-check text-emerald-600' : r.status === 'withdrawn' ? 'fa-undo text-slate-500' : 'fa-times text-red-500'} text-[9px]"></i>
                    </div>
                    <div><div class="text-xs font-bold text-slate-700">${r.status === 'refunded' ? '退款已完成，金额退回客户余额' : r.status === 'withdrawn' ? '退款申请已撤回' : '退款已拒绝'}</div><div class="text-[11px] text-slate-400">${esc(r.process_time)}</div>
                    ${r.reject_reason ? `<div class="text-[11px] text-red-400 mt-0.5">原因：${esc(r.reject_reason)}</div>` : ''}</div>
                </div>
                ` : `
                <div class="flex items-start gap-3">
                    <div class="w-6 h-6 rounded-full bg-slate-100 flex items-center justify-center flex-shrink-0 mt-0.5 animate-pulse"><i class="fas fa-hourglass-half text-[9px] text-slate-400"></i></div>
                    <div><div class="text-xs font-bold text-amber-600">等待商家处理...</div><div class="text-[11px] text-slate-400">处理中</div></div>
                </div>
                `}
            </div>
        </div>
        <!-- Actions for pending / refunded -->
        ${r.status === 'pending_refund' ? `
        <div class="flex items-center gap-2 pt-2">
            <button class="refund-approve-btn text-sm bg-emerald-500 text-white px-5 py-2.5 rounded-xl font-bold hover:bg-emerald-600 transition" data-ref="${esc(r.ref_id)}">
                <i class="fas fa-check mr-1"></i>同意退款
            </button>
            <button class="refund-reject-btn text-sm bg-red-500 text-white px-5 py-2.5 rounded-xl font-bold hover:bg-red-600 transition" data-ref="${esc(r.ref_id)}">
                <i class="fas fa-times mr-1"></i>拒绝退款
            </button>
            <button class="refund-withdraw-btn text-sm bg-slate-100 text-slate-500 px-5 py-2.5 rounded-xl font-bold hover:bg-slate-200 hover:text-slate-700 transition border border-slate-200" data-ref="${esc(r.ref_id)}">
                <i class="fas fa-undo mr-1"></i>撤回退款
            </button>
        </div>
        ` : r.status === 'refunded' ? `
        <div class="flex items-center gap-2 pt-2">
            <button class="refund-withdraw-btn text-sm bg-slate-100 text-slate-500 px-5 py-2.5 rounded-xl font-bold hover:bg-slate-200 hover:text-slate-700 transition border border-slate-200" data-ref="${esc(r.ref_id)}">
                <i class="fas fa-undo mr-1"></i>撤回退款
            </button>
        </div>
        ` : ''}
    `;

    panel.classList.remove("hidden");
    panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ── Main site products — loaded from API ── */
let _cachedMainProducts = [];
let _mainProductsPage = 1;
let _mainProductsSize = 10;
let _mainProductsTotal = 0;


let _cachedReviews = [];


const REVIEW_STATUS_STYLE = {
    pending: "bg-amber-50 text-amber-700 border-amber-200",
    approved: "bg-emerald-50 text-emerald-700 border-emerald-200",
    rejected: "bg-rose-50 text-rose-700 border-rose-200",
};
const REVIEW_STATUS_TEXT = { pending: "待审核", approved: "已通过", rejected: "已拒绝" };


function renderMainProducts(products, totalCount = 0) {
    const tbody = document.getElementById("main-products-tbody");
    const totalEl = document.getElementById("main-products-total");
    const usedEl = document.getElementById("main-products-used");
    const summaryEl = document.getElementById("main-products-summary");
    if (!tbody) return;

    const list = Array.isArray(products) ? products : [];
    _mainProductsTotal = Number.isFinite(Number(totalCount)) ? Number(totalCount) : list.length;
    if (totalEl) totalEl.textContent = String(_mainProductsTotal || list.length);
    if (usedEl) usedEl.textContent = "0";
    if (summaryEl) summaryEl.textContent = `共 ${list.length} 条`;
    const pageEl = document.getElementById("main-products-page");
    const prevBtn = document.getElementById("main-products-prev");
    const nextBtn = document.getElementById("main-products-next");
    const totalPages = Math.max(1, Math.ceil((_mainProductsTotal || list.length) / Math.max(1, _mainProductsSize)));
    if (_mainProductsPage > totalPages) _mainProductsPage = totalPages;
    if (_mainProductsPage < 1) _mainProductsPage = 1;
    if (pageEl) pageEl.textContent = `${_mainProductsPage} / ${totalPages}`;
    if (prevBtn) prevBtn.disabled = _mainProductsPage <= 1;
    if (nextBtn) nextBtn.disabled = _mainProductsPage >= totalPages;

    if (!list.length) {
        tbody.innerHTML = '<tr><td colspan="8" class="px-5 py-12 text-center text-sm text-slate-400"><i class="far fa-folder-open mr-2"></i>暂无匹配商品</td></tr>';
    }

    tbody.innerHTML = list.map((p, idx) => {
        const border = idx === list.length - 1 ? "" : "border-b border-slate-50";
        const statusBadge = String(p?.is_on_sale) === "1"
            ? '<span class="inline-flex items-center text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-600 border border-emerald-200">在售</span>'
            : '<span class="inline-flex items-center text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-100 text-slate-500 border border-slate-200">下架</span>';
        const priceText = p?.formated_shop_price ? String(p.formated_shop_price) : "-";
        const cateList = Array.isArray(p?.desc_infor?.cate_lists) ? p.desc_infor.cate_lists : [];
        const categoryText = cateList.map(c => c?.category_name).filter(Boolean).join("/") || "-";
        const webTypeRaw = p?.desc_infor?.web_site_type;
        const webTypeMap = { 0: "Shein", 1: "TikTok", 2: "TEMU", shein: "Shein", tiktok: "TikTok", temu: "TEMU" };
        const platformText = webTypeMap[webTypeRaw] || (webTypeRaw !== undefined && webTypeRaw !== null && String(webTypeRaw).trim() !== "" ? String(webTypeRaw) : "-");
        const idVal = p?.goods_id || p?.id || p?.goods_sn || "";
        const nameVal = p?.goods_name || "";
        return `
        <tr class="table-row-hover ${border} transition">
            <td class="px-5 py-3">
                <div class="w-12 h-12 rounded-xl bg-slate-100 flex-shrink-0 overflow-hidden border border-slate-200">
                    <img src="${esc(p?.goods_thumb || "")}" class="w-full h-full object-cover" onerror="this.parentElement.innerHTML='<div class=\\'flex items-center justify-center h-full text-slate-300\\'><i class=\\'fas fa-image text-lg\\'></i></div>'" />
                </div>
            </td>
            <td class="px-5 py-3">
                <div class="text-sm font-bold text-slate-800 truncate max-w-[220px]" title="${esc(nameVal)}">${esc(nameVal)}</div>
            </td>
            <td class="px-5 py-3">
                <div class="text-xs font-mono text-slate-500">${esc(p?.goods_sn || "-")}</div>
            </td>
            <td class="px-5 py-3">
                <div class="text-xs text-slate-500">${esc(categoryText)}</div>
            </td>
            <td class="px-5 py-3 text-right">
                <span class="text-sm font-black text-red-500">${esc(priceText)}</span>
            </td>
            <td class="px-5 py-3 text-center">
                <div class="text-xs text-slate-500">${esc(platformText)}</div>
            </td>
            <td class="px-5 py-3 text-center">${statusBadge}</td>
            <td class="px-5 py-3 text-center">
                <div class="flex items-center justify-center gap-1.5">
                    <button class="main-product-use-btn inline-flex items-center gap-1 text-xs font-bold text-white bg-accent rounded-lg px-2.5 py-1.5 hover:opacity-90 transition" data-id="${esc(idVal)}" data-name="${esc(nameVal)}">
                        <i class="fas fa-plus text-[10px]"></i>引用
                    </button>

                </div>
            </td>
        </tr>`;
    }).join("");
}

async function loadMainProducts() {
    const keyword = (document.getElementById("main-products-keyword")?.value || "").trim();
    const platformRaw = (document.getElementById("main-products-platform-filter")?.value || "").trim();
    const platformMap = { shein: 0, tiktok: 1, temu: 2 };
    const platformId = platformRaw !== "" && Object.prototype.hasOwnProperty.call(platformMap, platformRaw) ? platformMap[platformRaw] : undefined;
    try {
        const res = await postAuthedJson("/api/franchise/main_products/lists", { keyword, platform_id: platformId, page: _mainProductsPage, size: _mainProductsSize });
        if (String(res?.code) === "0" && res.data) {
            _cachedMainProducts = res.data.list || [];
            if (Number.isFinite(Number(res.data.num))) _mainProductsTotal = Number(res.data.num);
            if (Number.isFinite(Number(res.data.size))) _mainProductsSize = Math.max(1, Number(res.data.size));
            renderMainProducts(_cachedMainProducts, _mainProductsTotal);
            return;
        }
    } catch { /* ignore */ }
    renderMainProducts([], 0);
}

/* ── Load review (API-driven) ── */
async function loadReview() {
    const el = document.getElementById("review-list");
    if (!el) return;
    const statusFilter = document.getElementById("review-status-filter")?.value || "";
    try {
        const res = await postAuthedJson("/api/franchise/review/lists", { status: statusFilter || undefined });
        if (String(res?.code) === "0" && Array.isArray(res.data?.list)) {
            _cachedReviews = res.data.list;
        }
    } catch { /* ignore */ }

    let filtered = _cachedReviews;
    if (statusFilter) filtered = filtered.filter(p => p.status === statusFilter);

    if (!filtered.length) {
        el.innerHTML = '<div class="text-sm text-slate-400 py-8 text-center"><i class="far fa-folder-open mr-2"></i>暂无待审核商品</div>';
    }

    el.innerHTML = filtered.map(p => `
        <div class="border border-slate-200/60 rounded-xl p-4 flex items-start gap-4 hover:border-accent/30 transition-colors">
            <div class="w-16 h-16 rounded-xl bg-slate-50 overflow-hidden flex-shrink-0">
                ${p.image ? `<img src="${esc(p.image)}" class="w-full h-full object-cover" />` : '<div class="flex items-center justify-center h-full text-slate-300"><i class="fas fa-image text-xl"></i></div>'}
            </div>
            <div class="flex-1 min-w-0">
                <div class="flex items-start justify-between gap-2">
                    <div class="min-w-0">
                        <div class="text-sm font-bold text-slate-800 truncate">${esc(p.name)}</div>
                        <div class="text-xs text-slate-400 mt-0.5">${esc(p.sku)} · ${esc(p.category)} · ¥${(p.price ?? 0).toFixed(2)}</div>
                        <div class="text-[11px] text-slate-400 mt-1"><i class="far fa-clock mr-1"></i>${esc(p.submit_time)}</div>
                        ${p.status === "rejected" && p.reject_reason ? `<div class="text-[11px] text-rose-500 mt-1 bg-rose-50 px-2 py-1 rounded-lg"><i class="fas fa-exclamation-circle mr-1"></i>${esc(p.reject_reason)}</div>` : ""}
                    </div>
                    <div class="flex items-center gap-2 flex-shrink-0">
                        ${statusBadge(REVIEW_STATUS_TEXT[p.status] || p.status, REVIEW_STATUS_STYLE[p.status] || "")}
                        ${p.status === "pending" ? `
                            <button class="text-xs font-semibold text-emerald-600 border border-emerald-200 bg-emerald-50 rounded-lg px-3 py-1.5 hover:bg-emerald-100 review-approve-btn" data-id="${esc(p.product_id || p.id)}" data-name="${esc(p.name)}">
                                <i class="fas fa-check mr-1"></i>通过
                            </button>
                            <button class="text-xs font-semibold text-red-500 border border-red-200 bg-red-50 rounded-lg px-3 py-1.5 hover:bg-red-100 review-reject-btn" data-id="${esc(p.product_id || p.id)}" data-name="${esc(p.name)}">
                                <i class="fas fa-times mr-1"></i>拒绝
                            </button>
                        ` : ""}
                    </div>
                </div>
            </div>
        </div>`).join("");
}

/* ── Load warehouses (API only) ── */
const WH_TYPE_LABELS = { self: "自有仓", main: "主站仓" };
const WH_TYPE_COLORS = { self: "bg-blue-50 text-blue-600 border-blue-200", main: "bg-purple-50 text-purple-600 border-purple-200" };

async function loadWarehouses() {
    let warehouses = [];
    try {
        const res = await postAuthedJson("/api/franchise/warehouses", {});
        if (String(res?.code) === "0" && res.data?.warehouses?.length) {
            warehouses = res.data.warehouses;
        }
    } catch { /* ignore */ }

    const sel = document.getElementById("upload-warehouse");
    const wList = document.getElementById("warehouse-list");
    if (sel) {
        sel.innerHTML = `<option value="">请选择仓库</option>` +
            warehouses.map(w => `<option value="${esc(w.name)}">${esc(w.name)}</option>`).join("");
    }
    if (wList) {
        if (!warehouses.length) {
            wList.innerHTML = `<div class="text-sm text-slate-400 py-8 text-center"><i class="fas fa-inbox mr-2"></i>暂无仓库，点击右上角"新增仓库"添加</div>`;
        } else {
            wList.innerHTML = warehouses.map(w => `
                <div class="border border-slate-100 rounded-xl p-4 flex items-center justify-between hover:shadow-sm hover:border-slate-200 transition-all group" data-wh-id="${esc(w.id || '')}">
                    <div class="flex items-center gap-3">
                        <div class="w-10 h-10 rounded-xl ${w.type === 'main' ? 'bg-purple-50' : 'bg-blue-50'} flex items-center justify-center flex-shrink-0">
                            <i class="fas fa-warehouse text-sm ${w.type === 'main' ? 'text-purple-500' : 'text-blue-500'}"></i>
                        </div>
                        <div>
                            <div class="flex items-center gap-2">
                                <span class="text-sm font-bold text-slate-800">${esc(w.name)}</span>
                                <span class="inline-flex text-[10px] font-bold px-2 py-0.5 rounded-full border ${WH_TYPE_COLORS[w.type] || WH_TYPE_COLORS.self}">${WH_TYPE_LABELS[w.type] || '自有仓'}</span>
                                ${w.item_count ? `<span class="text-[10px] text-slate-400 font-medium">${w.item_count} 件商品</span>` : ''}
                            </div>
                            <div class="text-xs text-slate-400 mt-0.5">${esc(w.address || '')}</div>
                            <div class="text-xs text-slate-400">${esc(w.contact || '')} · ${esc(w.phone || '')}</div>
                        </div>
                    </div>
                    <div class="flex gap-2 opacity-60 group-hover:opacity-100 transition-opacity">
                        <button class="text-xs text-accent hover:underline font-semibold wh-edit-btn px-2 py-1 rounded-lg hover:bg-blue-50 transition" data-name="${esc(w.name)}"><i class="fas fa-pen text-[10px] mr-1"></i>编辑</button>
                        <button class="text-xs text-red-400 hover:underline font-semibold wh-delete-btn px-2 py-1 rounded-lg hover:bg-red-50 transition" data-name="${esc(w.name)}"><i class="fas fa-trash text-[10px] mr-1"></i>删除</button>
                    </div>
                </div>`).join("");
        }
    }
}


/* ── Main init ── */
export function initDashboardPage() {
    const auth = getAuth();
    if (!auth?.user || !auth?.token || !hasAuthSession()) {
        clearAuth();
        window.location.href = "./login.html";
    }
    const useSellerOrdersUI = Boolean(document.getElementById("orders-refresh") && document.getElementById("orders-size"));

    const showCopyBubble = (x, y, ok, text) => {
        try {
            const el = document.createElement("div");
            el.style.position = "fixed";
            el.style.left = `${Math.max(8, Math.min(window.innerWidth - 8, Number(x) || 0))}px`;
            el.style.top = `${Math.max(8, Math.min(window.innerHeight - 8, Number(y) || 0))}px`;
            el.style.transform = "translate(-10%, -120%)";
            el.style.zIndex = "9999";
            el.className =
                "px-3 py-2 rounded-2xl shadow-soft border text-xs font-semibold backdrop-blur bg-white/95 " +
                (ok ? "border-emerald-200 text-emerald-700" : "border-rose-200 text-rose-700");
            el.innerHTML = `${ok ? '<i class="fas fa-check mr-1"></i>已复制' : '<i class="fas fa-circle-xmark mr-1"></i>复制失败'}${text ? `：${esc(String(text).slice(0, 60))}` : ""}`;
            document.body.appendChild(el);
            setTimeout(() => el.remove(), 1200);
        } catch {
            // ignore
        }
    };

    document.addEventListener("click", (e) => {
        const imgBtn = e.target?.closest?.("[data-view-image]");
        if (imgBtn) {
            const url = imgBtn.dataset.viewImage;
            if (url) {
                ensureImageViewer().open(url);
            }
        }

        const copyBtn = e.target?.closest?.("[data-copy-text]");
        if (copyBtn) {
            const v = String(copyBtn.dataset.copyText || "").trim();
            if (!v) return;
            (async () => {
                const ok = await copyToClipboard(v);
                showCopyBubble(e.clientX, e.clientY, ok, v);
            })();
        }

        const openBtn = e.target?.closest?.("[data-open-url]");
        if (openBtn) {
            const url = openBtn.dataset.openUrl;
            if (!url) return;
            openExternalUrl(url);
        }
    });

    // Fill user info
    const profileName = document.getElementById("profile-name");
    const profileId = document.getElementById("profile-id");
    const headerUser = document.getElementById("header-user");
    if (profileName) profileName.textContent = auth.name || auth.user || "-";
    if (profileId) profileId.textContent = `ID: ${auth.franchise_id || auth.user || "-"}`;
    if (headerUser) headerUser.textContent = auth.name || auth.user || "-";

    // Logout
    document.getElementById("dash-logout")?.addEventListener("click", () => {
        clearAuth();
        window.location.href = "./login.html";
    });

    // Mobile sidebar toggle
    const sidebar = document.getElementById("sidebar");
    document.getElementById("sidebar-toggle")?.addEventListener("click", () => {
        sidebar?.classList.toggle("open");
    });

    // Routing
    const navigate = () => {
        const rawHash = (window.location.hash || "").replace(/^#/, "").split("?")[0];
        if (rawHash === "products") {
            window.location.hash = "#upload-shein";
        }
        const view = routeFromHash();
        showView(view);
        // Lazy load data
        if (view === "overview") loadOverview(auth);
        if (view === "statistics") loadStatistics();
        if (view === "orders" && !useSellerOrdersUI) loadOrders();
        if (view === "refunds") loadRefunds();
        if (view === "upload-tiktok" || view === "upload-shein" || view === "upload-temu") { /* platform upload already setup */ }
        if (view === "main-products") loadMainProducts();
        if (view === "review") loadReview();
        if (view === "customers") loadCustomers();
        if (view === "profile") loadProfile();
        if (view === "warehouse") loadWarehouses();
        // Close mobile sidebar
        sidebar?.classList.remove("open");
    };

    window.addEventListener("hashchange", navigate);
    navigate();

    if (useSellerOrdersUI) {
        setupOrdersList(auth.user);
    } else {
        document.getElementById("orders-filter")?.addEventListener("change", loadOrders);
        document.getElementById("orders-source-filter")?.addEventListener("change", loadOrders);
    }

    // ── REFUND: search, filter, reset, close detail, export ──
    document.getElementById("refund-search-btn")?.addEventListener("click", () => renderRefundTable());
    document.getElementById("refund-status-filter")?.addEventListener("change", () => renderRefundTable());
    document.getElementById("refund-keyword")?.addEventListener("keydown", (e) => { if (e.key === "Enter") renderRefundTable(); });
    document.getElementById("refund-reset-btn")?.addEventListener("click", () => {
        const kw = document.getElementById("refund-keyword");
        const sf = document.getElementById("refund-status-filter");
        if (kw) kw.value = "";
        if (sf) sf.value = "";
        renderRefundTable();
    });
    document.getElementById("refund-detail-close")?.addEventListener("click", () => {
        document.getElementById("refund-detail-panel")?.classList.add("hidden");
    });
    document.getElementById("refund-export-btn")?.addEventListener("click", () => {
        showToast("退款数据导出中...", "info");
        setTimeout(() => showToast("退款数据已导出"), 1200);
    });

    // ── MAIN PRODUCTS: search, filter, reset ──
    const mpSearch = () => {
        const sizeInput = document.getElementById("main-products-size");
        const sizeVal = parseInt(sizeInput?.value || "", 10);
        if (Number.isFinite(sizeVal) && sizeVal > 0) _mainProductsSize = sizeVal;
        _mainProductsPage = 1;
        loadMainProducts();
    };
    document.getElementById("main-products-search-btn")?.addEventListener("click", mpSearch);
    document.getElementById("main-products-keyword")?.addEventListener("keydown", (e) => { if (e.key === "Enter") mpSearch(); });
    document.getElementById("main-products-reset-btn")?.addEventListener("click", () => {
        const kw = document.getElementById("main-products-keyword");
        const pf = document.getElementById("main-products-platform-filter");
        const sizeInput = document.getElementById("main-products-size");
        if (kw) kw.value = "";
        if (pf) pf.value = "";
        const sizeVal = parseInt(sizeInput?.value || "", 10);
        if (Number.isFinite(sizeVal) && sizeVal > 0) _mainProductsSize = sizeVal;
        _mainProductsPage = 1;
        loadMainProducts();
    });
    document.getElementById("main-products-refresh-btn")?.addEventListener("click", () => loadMainProducts());
    document.getElementById("main-products-prev")?.addEventListener("click", () => {
        if (_mainProductsPage > 1) {
            _mainProductsPage -= 1;
            loadMainProducts();
        }
    });
    document.getElementById("main-products-next")?.addEventListener("click", () => {
        const totalPages = Math.max(1, Math.ceil((_mainProductsTotal || 0) / Math.max(1, _mainProductsSize)));
        if (_mainProductsPage < totalPages) {
            _mainProductsPage += 1;
            loadMainProducts();
        }
    });
    document.getElementById("main-products-page-go")?.addEventListener("click", () => {
        const pageInput = document.getElementById("main-products-page-input");
        const val = parseInt(pageInput?.value || "", 10);
        const totalPages = Math.max(1, Math.ceil((_mainProductsTotal || 0) / Math.max(1, _mainProductsSize)));
        if (Number.isFinite(val) && val > 0) {
            _mainProductsPage = Math.min(Math.max(1, val), totalPages);
            loadMainProducts();
        }
    });
    document.getElementById("main-products-size")?.addEventListener("change", () => {
        const sizeInput = document.getElementById("main-products-size");
        const sizeVal = parseInt(sizeInput?.value || "", 10);
        if (Number.isFinite(sizeVal) && sizeVal > 0) {
            _mainProductsSize = sizeVal;
            _mainProductsPage = 1;
            loadMainProducts();
        }
    });

    // ── MAIN PRODUCTS: delegated card actions ──
    document.getElementById("main-products-tbody")?.addEventListener("click", (e) => {
        const useBtn = e.target.closest(".main-product-use-btn");
        if (useBtn) {
            showToast(`已引用「${useBtn.dataset.name}」到商品库`, "success");
        }
        const editBtn = e.target.closest(".main-product-edit-btn");
        if (editBtn) {
            showToast(`正在打开「${editBtn.dataset.name}」编辑页面...`, "info");
        }
    });

    // ── REVIEW: filter ──
    document.getElementById("review-status-filter")?.addEventListener("change", () => loadReview());

    // ── REVIEW: delegated actions ──
    document.getElementById("review-list")?.addEventListener("click", (e) => {
        const approveBtn = e.target.closest(".review-approve-btn");
        if (approveBtn) {
            showToast(`已通过「${approveBtn.dataset.name}」审核`, "success");
        }
        const rejectBtn = e.target.closest(".review-reject-btn");
        if (rejectBtn) {
            showToast(`已拒绝「${rejectBtn.dataset.name}」`, "error");
        }
    });

    // ── REFUND: delegated table actions (detail / approve / reject) ──
    document.getElementById("refunds-tbody")?.addEventListener("click", async (e) => {
        const detailBtn = e.target.closest(".refund-detail-btn");
        if (detailBtn) {
            showRefundDetail(detailBtn.dataset.ref);
        }
        const approveBtn = e.target.closest(".refund-approve-btn");
        if (approveBtn) {
            const refId = approveBtn.dataset.ref;
            const _ok = await showConfirm({ title: "确认操作", message: `确认同意退款 ${refId}？退款金额将退回客户余额。` }); if (!_ok) return;
            const res = await postAuthedJson("/api/franchise/refunds/approve", { refund_id: refId });
            if (String(res?.code) === "0") {
                await loadRefunds();
                showToast(`退款 ${refId} 已同意`);
            } else {
                showToast(res?.msg || "操作失败", "error");
            }
        }
        const rejectBtn = e.target.closest(".refund-reject-btn");
        if (rejectBtn) {
            const refId = rejectBtn.dataset.ref;
            const reason = await showPrompt({ title: "请输入", message: `拒绝退款 ${refId}\n请输入拒绝原因：` });
            if (reason === null) return;
            const res = await postAuthedJson("/api/franchise/refunds/reject", { refund_id: refId, reason: reason || "商家拒绝" });
            if (String(res?.code) === "0") {
                await loadRefunds();
                showToast(`退款 ${refId} 已拒绝`, "warning");
            } else {
                showToast(res?.msg || "操作失败", "error");
            }
        }
        const withdrawBtn = e.target.closest(".refund-withdraw-btn");
        if (withdrawBtn) {
            const refId = withdrawBtn.dataset.ref;
            const _ok = await showConfirm({ title: "确认撤回", message: `确认撤回退款申请 ${refId}？撤回后该退款将不再处理。` }); if (!_ok) return;
            const r = _cachedRefunds.find(x => x.ref_id === refId);
            if (r) { r.status = "withdrawn"; r.process_time = new Date().toLocaleString("zh-CN"); }
            renderRefundStats();
            renderRefundTable();
            showToast(`退款 ${refId} 已撤回`);
        }
    });

    // ── REFUND DETAIL PANEL: delegated approve/reject buttons ──
    document.getElementById("refund-detail-body")?.addEventListener("click", async (e) => {
        const approveBtn = e.target.closest(".refund-approve-btn");
        if (approveBtn) {
            const refId = approveBtn.dataset.ref;
            const _ok = await showConfirm({ title: "确认操作", message: `确认同意退款 ${refId}？` }); if (!_ok) return;
            const res2 = await postAuthedJson("/api/franchise/refunds/approve", { refund_id: refId });
            if (String(res2?.code) === "0") {
                await loadRefunds();
                showRefundDetail(refId);
                showToast(`退款 ${refId} 已同意`);
            } else {
                showToast(res2?.msg || "操作失败", "error");
            }
        }
        const rejectBtn = e.target.closest(".refund-reject-btn");
        if (rejectBtn) {
            const refId = rejectBtn.dataset.ref;
            const reason = await showPrompt({ title: "请输入", message: `拒绝退款 ${refId}\n请输入拒绝原因：` });
            if (reason === null) return;
            const res3 = await postAuthedJson("/api/franchise/refunds/reject", { refund_id: refId, reason: reason || "商家拒绝" });
            if (String(res3?.code) === "0") {
                await loadRefunds();
                showRefundDetail(refId);
                showToast(`退款 ${refId} 已拒绝`, "warning");
            } else {
                showToast(res3?.msg || "操作失败", "error");
            }
        }
        const withdrawBtn = e.target.closest(".refund-withdraw-btn");
        if (withdrawBtn) {
            const refId = withdrawBtn.dataset.ref;
            const _ok = await showConfirm({ title: "确认撤回", message: `确认撤回退款申请 ${refId}？` }); if (!_ok) return;
            const r2 = _cachedRefunds.find(x => x.ref_id === refId);
            if (r2) { r2.status = "withdrawn"; r2.process_time = new Date().toLocaleString("zh-CN"); }
            renderRefundStats();
            renderRefundTable();
            showRefundDetail(refId);
            showToast(`退款 ${refId} 已撤回`);
        }
    });


    // Select-all checkboxes
    if (!useSellerOrdersUI) {
        document.getElementById("orders-select-all")?.addEventListener("change", (e) => {
            document.querySelectorAll(".order-check").forEach((cb) => { cb.checked = e.target.checked; });
            document.getElementById("orders-batch-refund").disabled = !e.target.checked;
        });
    }
    document.getElementById("products-select-all")?.addEventListener("change", (e) => {
        document.querySelectorAll(".product-check").forEach((cb) => { cb.checked = e.target.checked; });
        const has = e.target.checked;
        document.getElementById("products-batch-on").disabled = !has;
        document.getElementById("products-batch-off").disabled = !has;
        document.getElementById("products-batch-delete").disabled = !has;
    });

    // Delegated checkbox change for enabling batch buttons
    if (!useSellerOrdersUI) {
        document.getElementById("orders-tbody")?.addEventListener("change", () => {
            const any = document.querySelectorAll(".order-check:checked").length > 0;
            document.getElementById("orders-batch-refund").disabled = !any;
        });
    }
    document.getElementById("products-tbody")?.addEventListener("change", () => {
        const any = document.querySelectorAll(".product-check:checked").length > 0;
        document.getElementById("products-batch-on").disabled = !any;
        document.getElementById("products-batch-off").disabled = !any;
        document.getElementById("products-batch-delete").disabled = !any;
    });

    // ── ORDER: single refund (delegated) ──
    if (!useSellerOrdersUI) {
        document.getElementById("orders-tbody")?.addEventListener("click", async (e) => {
            const btn = e.target.closest(".order-refund-btn");
            if (!btn) return;
            const id = btn.dataset.id;
            if (btn.disabled) return;
            const _ok = await showConfirm({ title: "确认操作", message: `确认退款订单 ${id}？退款将退回到客户加盟商余额。` }); if (!_ok) return;
            // Update UI locally
            const row = btn.closest("tr");
            if (row) {
                const statusCell = row.querySelector("td:nth-child(8)");
                if (statusCell) statusCell.innerHTML = statusBadge("refunded", "已退款");
                btn.disabled = true;
                btn.className = "text-xs text-slate-300 font-semibold";
                btn.textContent = "已退";
            }
            showToast(`订单 ${id} 退款成功`);
        });
    }

    // ── ORDER: batch refund ──
    if (!useSellerOrdersUI) {
        document.getElementById("orders-batch-refund")?.addEventListener("click", async () => {
            const checked = document.querySelectorAll(".order-check:checked");
            if (!checked.length) return;
            const ids = Array.from(checked).map(cb => cb.dataset.id);
            const _ok = await showConfirm({ title: "确认操作", message: `确认批量退款 ${ids.length} 个订单？` }); if (!_ok) return;
            checked.forEach(cb => {
                const row = cb.closest("tr");
                if (row) {
                    const statusCell = row.querySelector("td:nth-child(8)");
                    if (statusCell) statusCell.innerHTML = statusBadge("refunded", "已退款");
                    const refundBtn = row.querySelector(".order-refund-btn");
                    if (refundBtn) { refundBtn.disabled = true; refundBtn.className = "text-xs text-slate-300 font-semibold"; refundBtn.textContent = "已退"; }
                }
                cb.checked = false;
            });
            document.getElementById("orders-select-all").checked = false;
            document.getElementById("orders-batch-refund").disabled = true;
            showToast(`已批量退款 ${ids.length} 个订单`);
        });
    }

    // ── PRODUCT: single toggle on/off (delegated) ──
    document.getElementById("products-tbody")?.addEventListener("click", async (e) => {
        const editBtn = e.target.closest(".product-edit-btn");
        if (editBtn) {
            const id = editBtn.dataset.id;
            const name = editBtn.dataset.name;
            const newName = await showPrompt({ title: "请输入", message: `编辑商品「${name}」\n请输入新名称（留空保持不变）：`, defaultValue: name });
            if (newName === null) return;
            if (newName.trim()) {
                const row = editBtn.closest("tr");
                const nameCell = row?.querySelector("td:nth-child(4)");
                if (nameCell) nameCell.textContent = newName;
                editBtn.dataset.name = newName;
            }
            showToast(`商品「${newName || name}」已更新`);
        }

        const toggleBtn = e.target.closest(".product-toggle-btn");
        if (toggleBtn) {
            const id = toggleBtn.dataset.id;
            const row = toggleBtn.closest("tr");
            const isOnSale = toggleBtn.querySelector(".fa-eye-slash");
            if (isOnSale) {
                // Currently on_sale -> take off
                const _ok = await showConfirm({ title: "确认操作", message: `确认下架商品 ${id}？` }); if (!_ok) return;
                toggleBtn.innerHTML = `<i class="fas fa-eye text-[10px]"></i>`;
                toggleBtn.title = "上架";
                toggleBtn.className = "text-xs text-emerald-500 hover:underline font-semibold product-toggle-btn";
                toggleBtn.dataset.id = id;
                const statusCell = row?.querySelector("td:nth-child(10)");
                if (statusCell) statusCell.innerHTML = statusBadge("off_sale", "已下架");
                showToast(`商品 ${id} 已下架`);
            } else {
                // off -> on
                const _ok = await showConfirm({ title: "确认操作", message: `确认上架商品 ${id}？` }); if (!_ok) return;
                toggleBtn.innerHTML = `<i class="fas fa-eye-slash text-[10px]"></i>`;
                toggleBtn.title = "下架";
                toggleBtn.className = "text-xs text-amber-500 hover:underline font-semibold product-toggle-btn";
                toggleBtn.dataset.id = id;
                const statusCell = row?.querySelector("td:nth-child(10)");
                if (statusCell) statusCell.innerHTML = statusBadge("on_sale", "在售");
                showToast(`商品 ${id} 已上架`);
            }
        }

        const deleteBtn = e.target.closest(".product-delete-btn");
        if (deleteBtn) {
            const id = deleteBtn.dataset.id;
            const _ok = await showConfirm({ title: "确认操作", message: `确认删除商品 ${id}？此操作不可恢复。` }); if (!_ok) return;
            const row = deleteBtn.closest("tr");
            if (row) { row.style.opacity = "0"; row.style.transition = "opacity 0.3s"; setTimeout(() => row.remove(), 300); }
            showToast(`商品 ${id} 已删除`);
        }

        const customSkuBtn = e.target.closest(".product-custom-sku-btn");
        if (customSkuBtn) {
            const id = customSkuBtn.dataset.id;
            const currentSku = customSkuBtn.dataset.sku || "";
            const newSku = await showPrompt({ title: "自定义货号", message: `主站商品货号可能与您现有商品冲突\n当前货号：${currentSku}\n请输入新的自定义货号：`, defaultValue: currentSku });
            if (newSku === null || !newSku.trim()) return;
            // Check conflict (compare with visible product rows)
            const allSkus = Array.from(document.querySelectorAll("#products-tbody tr td:nth-child(3) .text-xs")).map(el => el.textContent.trim());
            const conflict = allSkus.filter(s => s === newSku.trim()).length > 0 && newSku.trim() !== currentSku;
            if (conflict) {
                showToast(`货号「${newSku.trim()}」已被其他商品使用,请更换`, "error");
            }
            // Update SKU display
            const row = customSkuBtn.closest("tr");
            const skuEl = row?.querySelector("td:nth-child(3) .text-xs");
            if (skuEl) skuEl.textContent = newSku.trim();
            customSkuBtn.dataset.sku = newSku.trim();
            customSkuBtn.innerHTML = `<i class="fas fa-check mr-0.5"></i>已自定义`;
            customSkuBtn.className = "text-[10px] text-emerald-600 font-semibold cursor-default";
            showToast(`商品 ${id} 货号已更新为「${newSku.trim()}」`);
        }
    });

    // ── PRODUCT: batch operations ──
    document.getElementById("products-batch-on")?.addEventListener("click", async () => {
        const checked = document.querySelectorAll(".product-check:checked");
        if (!checked.length) return;
        const _ok = await showConfirm({ title: "确认操作", message: `确认批量上架 ${checked.length} 个商品？` }); if (!_ok) return;
        checked.forEach(cb => {
            const row = cb.closest("tr");
            const statusCell = row?.querySelector("td:nth-child(10)");
            if (statusCell) statusCell.innerHTML = statusBadge("on_sale", "在售");
            cb.checked = false;
        });
        document.getElementById("products-select-all").checked = false;
        ["products-batch-on", "products-batch-off", "products-batch-delete"].forEach(id => { const b = document.getElementById(id); if (b) b.disabled = true; });
        showToast(`已批量上架 ${checked.length} 个商品`);
    });
    document.getElementById("products-batch-off")?.addEventListener("click", async () => {
        const checked = document.querySelectorAll(".product-check:checked");
        if (!checked.length) return;
        const _ok = await showConfirm({ title: "确认操作", message: `确认批量下架 ${checked.length} 个商品？` }); if (!_ok) return;
        checked.forEach(cb => {
            const row = cb.closest("tr");
            const statusCell = row?.querySelector("td:nth-child(10)");
            if (statusCell) statusCell.innerHTML = statusBadge("off_sale", "已下架");
            cb.checked = false;
        });
        document.getElementById("products-select-all").checked = false;
        ["products-batch-on", "products-batch-off", "products-batch-delete"].forEach(id => { const b = document.getElementById(id); if (b) b.disabled = true; });
        showToast(`已批量下架 ${checked.length} 个商品`);
    });
    document.getElementById("products-batch-delete")?.addEventListener("click", async () => {
        const checked = document.querySelectorAll(".product-check:checked");
        if (!checked.length) return;
        const _ok = await showConfirm({ title: "确认操作", message: `确认批量删除 ${checked.length} 个商品？此操作不可恢复。` }); if (!_ok) return;
        checked.forEach(cb => {
            const row = cb.closest("tr");
            if (row) { row.style.opacity = "0"; row.style.transition = "opacity 0.3s"; setTimeout(() => row.remove(), 300); }
        });
        document.getElementById("products-select-all").checked = false;
        ["products-batch-on", "products-batch-off", "products-batch-delete"].forEach(id => { const b = document.getElementById(id); if (b) b.disabled = true; });
        showToast(`已批量删除 ${checked.length} 个商品`);
    });

    // ── CUSTOMER: delegated actions (detail, balance, close) ──
    const custContainer = document.getElementById("view-customers");
    custContainer?.addEventListener("click", async (e) => {
        const detailBtn = e.target.closest(".customer-detail-btn");
        if (detailBtn) {
            showCustomerDetail(detailBtn.dataset.id);
        }
        const balanceBtn = e.target.closest(".customer-balance-btn");
        if (balanceBtn) {
            const id = balanceBtn.dataset.id;
            const c = _cachedCustomers.find(x => (x.id || x.customer_id) === id);
            const amount = await showPrompt({ title: "调整余额", message: `调整客户「${c?.name || id}」的余额\n正数为充值，负数为扣款\n请输入金额：` });
            if (amount === null || amount.trim() === "") return;
            const num = parseFloat(amount);
            if (isNaN(num)) { showToast("请输入有效的数字", "error"); return; }
            const res = await postAuthedJson("/api/franchise/customers/adjust_balance", {
                customer_id: id, amount: num, reason: num >= 0 ? "余额充值" : "人工扣款"
            });
            if (String(res?.code) === "0") {
                await loadCustomers();
                const detailPanel = document.getElementById("customer-detail-panel");
                if (detailPanel && !detailPanel.classList.contains("hidden")) showCustomerDetail(id);
                showToast(`客户「${c?.name || id}」余额已${num >= 0 ? '充值' : '扣款'} ¥${Math.abs(num).toFixed(2)}`);
            } else {
                showToast(res?.msg || "操作失败", "error");
            }
        }
    });
    document.getElementById("customer-detail-close")?.addEventListener("click", () => {
        document.getElementById("customer-detail-panel")?.classList.add("hidden");
    });

    // ── WAREHOUSE: add ──
    document.getElementById("warehouse-add-btn")?.addEventListener("click", async () => {
        const name = await showPrompt({ title: "请输入", message: "请输入新仓库名称：" });
        if (!name || !name.trim()) return;
        const address = await showPrompt({ title: "请输入", message: "请输入仓库地址：" });
        const contact = await showPrompt({ title: "请输入", message: "请输入联系人：" });
        const phone = await showPrompt({ title: "请输入", message: "请输入联系电话：" });
        const wList = document.getElementById("warehouse-list");
        if (wList) {
            const card = document.createElement("div");
            card.className = "border border-slate-200/60 rounded-xl p-4 flex items-center justify-between";
            card.dataset.whId = "W-NEW-" + Date.now();
            card.innerHTML = `
                <div>
                    <div class="text-sm font-bold text-slate-800">${esc(name)}</div>
                    <div class="text-xs text-slate-400 mt-1">${esc(address)}</div>
                    <div class="text-xs text-slate-400">${esc(contact)} · ${esc(phone)}</div>
                </div>
                <div class="flex gap-2">
                    <button class="text-xs text-accent hover:underline font-semibold wh-edit-btn" data-name="${esc(name)}">编辑</button>
                    <button class="text-xs text-red-400 hover:underline font-semibold wh-delete-btn" data-name="${esc(name)}">删除</button>
                </div>`;
            wList.appendChild(card);
        }
        showToast(`仓库「${name}」已添加`);
    });

    // ── WAREHOUSE: edit/delete (delegated) ──
    document.getElementById("warehouse-list")?.addEventListener("click", async (e) => {
        const editBtn = e.target.closest(".wh-edit-btn");
        if (editBtn) {
            const name = editBtn.dataset.name;
            const newName = await showPrompt({ title: "请输入", message: `编辑仓库「${name}」\n请输入新名称（留空保持不变）：`, defaultValue: name });
            if (newName === null) return;
            const card = editBtn.closest(".border");
            if (card && newName.trim()) {
                card.querySelector(".font-bold").textContent = newName;
                editBtn.dataset.name = newName;
                card.querySelector(".wh-delete-btn").dataset.name = newName;
            }
            showToast(`仓库信息已更新`);
        }
        const deleteBtn = e.target.closest(".wh-delete-btn");
        if (deleteBtn) {
            const name = deleteBtn.dataset.name;
            const _ok = await showConfirm({ title: "确认操作", message: `确认删除仓库「${name}」？` }); if (!_ok) return;
            const card = deleteBtn.closest(".border");
            if (card) { card.style.opacity = "0"; card.style.transition = "opacity 0.3s"; setTimeout(() => card.remove(), 300); }
            showToast(`仓库「${name}」已删除`);
        }
    });

    // ── MAIN PRODUCTS: use / edit (delegated) ──
    document.getElementById("main-products-tbody")?.addEventListener("click", async (e) => {
        const useBtn = e.target.closest(".main-product-use-btn");
        if (useBtn) {
            const name = useBtn.dataset.name;
            const _ok = await showConfirm({ title: "确认操作", message: `确认直接引用主站商品「${name}」到您的加盟商店铺？` }); if (!_ok) return;
            useBtn.innerHTML = `<i class="fas fa-check mr-1"></i>已引用`;
            useBtn.disabled = true;
            useBtn.className = "text-xs font-semibold text-emerald-600 border border-emerald-200 bg-emerald-50 rounded-lg px-3 py-1.5 cursor-default";
            showToast(`已引用「${name}」`);
        }
        const editBtn = e.target.closest(".main-product-edit-btn");
        if (editBtn) {
            const name = editBtn.dataset.name;
            const newPrice = await showPrompt({ title: "请输入", message: `修改「${name}」后上架\n请输入新售价（USD）：` });
            if (newPrice === null) return;
            showToast(`「${name}」已修改价格为 $${newPrice} 并上架`);
            editBtn.innerHTML = `<i class="fas fa-check mr-1"></i>已上架`;
            editBtn.disabled = true;
            editBtn.className = "text-xs font-semibold text-emerald-600 border border-emerald-200 bg-emerald-50 rounded-lg px-3 py-1.5 cursor-default";
        }
    });

    // ── REVIEW: approve / reject (delegated) ──
    document.getElementById("review-list")?.addEventListener("click", async (e) => {
        const approveBtn = e.target.closest(".review-approve-btn");
        if (approveBtn) {
            const name = approveBtn.dataset.name;
            const _ok = await showConfirm({ title: "确认操作", message: `确认通过商品「${name}」的审核？` }); if (!_ok) return;
            const card = approveBtn.closest(".border");
            approveBtn.remove();
            card?.querySelector(".review-reject-btn")?.remove();
            // Update badge
            const badge = card?.querySelector(".inline-flex");
            if (badge) { badge.className = "inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-emerald-50 text-emerald-600"; badge.textContent = "已通过"; }
            showToast(`「${name}」审核通过`);
        }
        const rejectBtn = e.target.closest(".review-reject-btn");
        if (rejectBtn) {
            const name = rejectBtn.dataset.name;
            const reason = await showPrompt({ title: "请输入", message: `拒绝商品「${name}」\n请输入拒绝原因：` });
            if (reason === null) return;
            const card = rejectBtn.closest(".border");
            rejectBtn.remove();
            card?.querySelector(".review-approve-btn")?.remove();
            const badge = card?.querySelector(".inline-flex");
            if (badge) { badge.className = "inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-extrabold bg-red-50 text-red-600"; badge.textContent = "已拒绝"; }
            showToast(`「${name}」已拒绝：${reason}`, "warning");
        }
    });

    setupShein();
    setupTikTok();
    setupTemu();
}














