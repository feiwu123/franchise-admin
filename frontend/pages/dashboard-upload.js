/**
 * Three-platform upload module — replicates seller-module upload logic
 * Each platform (TikTok/SHEIN/Temu) has: list view + upload wizard (5 steps)
 */
import { postAuthedJson } from "../js/apiClient.js";
import { showModal, showConfirm, showPrompt } from "../js/modal.js";

const esc = (s) => { const d = document.createElement("div"); d.textContent = String(s ?? ""); return d.innerHTML; };

/* ── Platform product data ── */
const PLATFORM_PRODUCTS = {
    tiktok: [
        { id: "TK-10001", name: "街头潮流卫衣", sku: "TK-SW-001", image: "https://picsum.photos/seed/tk1/60", status: "on_sale", review: "approved", price: 45.99, created: "2026-03-01 10:00" },
        { id: "TK-10002", name: "复古牛仔夹克", sku: "TK-JK-002", image: "https://picsum.photos/seed/tk2/60", status: "on_sale", review: "approved", price: 79.99, created: "2026-03-02 14:20" },
        { id: "TK-10003", name: "休闲运动外套", sku: "TK-CT-003", image: "https://picsum.photos/seed/tk3/60", status: "off_sale", review: "pending", price: 59.50, created: "2026-03-03 09:15" },
        { id: "TK-10004", name: "简约纯棉短裤", sku: "TK-SH-004", image: "https://picsum.photos/seed/tk4/60", status: "on_sale", review: "approved", price: 22.99, created: "2026-03-04 11:30" },
        { id: "TK-10005", name: "经典圆领T恤", sku: "TK-TS-005", image: "https://picsum.photos/seed/tk5/60", status: "on_sale", review: "approved", price: 15.99, created: "2026-03-05 16:00" },
    ],
    shein: [
        { id: "SH-20001", name: "碎花雪纺连衣裙", sku: "SH-DR-001", image: "https://picsum.photos/seed/sh1/60", status: "on_sale", review: "approved", price: 35.99, created: "2026-02-28 09:00" },
        { id: "SH-20002", name: "蕾丝拼接半裙", sku: "SH-SK-002", image: "https://picsum.photos/seed/sh2/60", status: "on_sale", review: "approved", price: 28.50, created: "2026-03-01 11:00" },
        { id: "SH-20003", name: "法式方领上衣", sku: "SH-TP-003", image: "https://picsum.photos/seed/sh3/60", status: "off_sale", review: "rejected", price: 24.99, created: "2026-03-02 13:45" },
        { id: "SH-20004", name: "高腰阔腿裤", sku: "SH-PT-004", image: "https://picsum.photos/seed/sh4/60", status: "on_sale", review: "approved", price: 32.99, created: "2026-03-03 15:20" },
        { id: "SH-20005", name: "珍珠装饰项链", sku: "SH-NC-005", image: "https://picsum.photos/seed/sh5/60", status: "on_sale", review: "pending", price: 12.99, created: "2026-03-05 10:30" },
        { id: "SH-20006", name: "复古印花丝巾", sku: "SH-SC-006", image: "https://picsum.photos/seed/sh6/60", status: "on_sale", review: "approved", price: 18.50, created: "2026-03-06 08:00" },
    ],
    temu: [
        { id: "TM-30001", name: "无线蓝牙耳机", sku: "TM-EP-001", image: "https://picsum.photos/seed/tm1/60", status: "on_sale", review: "approved", price: 29.99, created: "2026-02-27 14:00" },
        { id: "TM-30002", name: "智能手环计步器", sku: "TM-WB-002", image: "https://picsum.photos/seed/tm2/60", status: "on_sale", review: "approved", price: 19.99, created: "2026-02-28 16:30" },
        { id: "TM-30003", name: "便携式充电宝", sku: "TM-PB-003", image: "https://picsum.photos/seed/tm3/60", status: "off_sale", review: "approved", price: 25.50, created: "2026-03-01 10:00" },
        { id: "TM-30004", name: "创意多功能收纳盒", sku: "TM-BX-004", image: "https://picsum.photos/seed/tm4/60", status: "on_sale", review: "pending", price: 8.99, created: "2026-03-03 09:00" },
        { id: "TM-30005", name: "LED化妆镜", sku: "TM-MR-005", image: "https://picsum.photos/seed/tm5/60", status: "on_sale", review: "approved", price: 14.99, created: "2026-03-04 12:15" },
        { id: "TM-30006", name: "硅胶厨房锅垫", sku: "TM-KT-006", image: "https://picsum.photos/seed/tm6/60", status: "on_sale", review: "approved", price: 6.99, created: "2026-03-05 07:45" },
        { id: "TM-30007", name: "旅行折叠水杯", sku: "TM-CP-007", image: "https://picsum.photos/seed/tm7/60", status: "on_sale", review: "approved", price: 11.50, created: "2026-03-06 14:00" },
    ],
};

/* ── Category tree (shared across platforms) ── */
const CATEGORIES = {
    clothing: {
        label: "服装 / Clothing", children: {
            tops: { label: "上装 / Tops", children: { tshirt: "T恤", shirt: "衬衫", sweater: "毛衣", hoodie: "卫衣" } },
            bottoms: { label: "下装 / Bottoms", children: { pants: "长裤", shorts: "短裤", skirt: "裙子" } },
            dresses: { label: "连衣裙 / Dresses", children: { casual: "休闲裙", formal: "正装裙", maxi: "长裙" } },
            outerwear: { label: "外套 / Outerwear", children: { jacket: "夹克", coat: "大衣", blazer: "西装" } },
        }
    },
    shoes: {
        label: "鞋类 / Shoes", children: {
            sneakers: { label: "运动鞋 / Sneakers", children: { running: "跑鞋", casual_shoe: "休闲鞋", basketball: "篮球鞋" } },
            boots: { label: "靴子 / Boots", children: { ankle: "短靴", knee: "长靴", chelsea: "切尔西靴" } },
            sandals: { label: "凉鞋 / Sandals", children: { flat: "平底凉鞋", heeled: "高跟凉鞋" } },
        }
    },
    bags: {
        label: "箱包 / Bags", children: {
            handbag: { label: "手提包 / Handbags", children: { tote: "托特包", clutch: "手拿包", crossbody: "斜挎包" } },
            backpack: { label: "背包 / Backpacks", children: { casual_bp: "休闲背包", travel: "旅行包", laptop: "电脑包" } },
        }
    },
    electronics: {
        label: "电子产品 / Electronics", children: {
            audio: { label: "音频 / Audio", children: { earbuds: "耳机", speaker: "音箱", headphone: "头戴式" } },
            wearable: { label: "穿戴 / Wearable", children: { smartwatch: "手表", band: "手环", glasses: "眼镜" } },
            accessories_elec: { label: "配件 / Accessories", children: { charger: "充电器", cable: "数据线", case_p: "手机壳" } },
        }
    },
    home: {
        label: "家居 / Home", children: {
            kitchen: { label: "厨房 / Kitchen", children: { cookware: "锅具", utensil: "餐具", storage: "收纳" } },
            decor: { label: "装饰 / Decor", children: { candle: "蜡烛", frame: "相框", vase: "花瓶" } },
        }
    },
};

/* ── Template attributes generated from category ── */
const TEMPLATE_ATTRS = {
    clothing: [
        { name: "材质", required: true, type: "select", options: ["棉", "涤纶", "棉涤混纺", "亚麻", "丝绸", "羊毛"] },
        { name: "季节", required: true, type: "select", options: ["春季", "夏季", "秋季", "冬季", "四季"] },
        { name: "风格", required: false, type: "select", options: ["休闲", "运动", "商务", "街头", "复古", "简约"] },
        { name: "版型", required: false, type: "select", options: ["修身", "宽松", "常规", "Oversize"] },
        { name: "厚度", required: false, type: "select", options: ["薄款", "常规", "加厚"] },
    ],
    shoes: [
        { name: "鞋面材质", required: true, type: "select", options: ["皮革", "帆布", "网面", "合成革", "PU"] },
        { name: "鞋底材质", required: true, type: "select", options: ["橡胶", "EVA", "TPR", "发泡"] },
        { name: "闭合方式", required: false, type: "select", options: ["系带", "套脚", "魔术贴", "拉链"] },
    ],
    bags: [
        { name: "材质", required: true, type: "select", options: ["真皮", "PU皮", "帆布", "尼龙", "涤纶"] },
        { name: "容量", required: false, type: "select", options: ["小号", "中号", "大号"] },
    ],
    electronics: [
        { name: "连接方式", required: true, type: "select", options: ["蓝牙", "有线", "WiFi", "USB"] },
        { name: "电池容量", required: false, type: "text", placeholder: "mAh" },
        { name: "保修期", required: false, type: "select", options: ["6个月", "12个月", "24个月"] },
    ],
    home: [
        { name: "材质", required: true, type: "select", options: ["塑料", "不锈钢", "玻璃", "木质", "硅胶", "陶瓷"] },
        { name: "适用场景", required: false, type: "select", options: ["卧室", "客厅", "厨房", "浴室", "户外"] },
    ],
};

const PLATFORM_CONFIG = {
    tiktok: { icon: "fab fa-tiktok", label: "TikTok", color: "slate-900", accentBg: "bg-slate-900", accentHover: "hover:bg-slate-800" },
    shein: { icon: "fas fa-bag-shopping", label: "SHEIN", color: "slate-700", accentBg: "bg-slate-700", accentHover: "hover:bg-slate-600" },
    temu: { icon: "fas fa-store", label: "Temu", color: "orange-600", accentBg: "bg-orange-600", accentHover: "hover:bg-orange-500" },
};

const REVIEW_LABELS = { approved: "已通过", pending: "审核中", rejected: "已拒绝" };
const REVIEW_COLORS = { approved: "bg-emerald-50 text-emerald-700 border-emerald-200", pending: "bg-amber-50 text-amber-700 border-amber-200", rejected: "bg-red-50 text-red-600 border-red-200" };
const STATUS_LABELS = { on_sale: "在售", off_sale: "已下架" };
const STATUS_COLORS = { on_sale: "bg-emerald-50 text-emerald-700 border-emerald-200", off_sale: "bg-slate-100 text-slate-500 border-slate-200" };

function badge(status, labels, colors) {
    const label = labels[status] || status;
    const cls = colors[status] || "bg-slate-100 text-slate-500 border-slate-200";
    return `<span class="inline-flex items-center text-[11px] font-bold px-2.5 py-0.5 rounded-full border ${cls}">${esc(label)}</span>`;
}

/* ── Existing SKU codes for conflict check ── */
const EXISTING_SKUS = new Set([
    "FRA-T001", "FRA-S001", "FRA-W001", "MAIN-B001", "MAIN-D001",
    ...Object.values(PLATFORM_PRODUCTS).flatMap(arr => arr.map(p => p.sku)),
]);

/* ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━ */

export function setupPlatformUpload(platform) {
    const cfg = PLATFORM_CONFIG[platform];
    if (!cfg) return;

    const listWrap = document.getElementById(`${platform}-list-wrap`);
    const uploadWrap = document.getElementById(`${platform}-upload-wrap`);
    if (!listWrap || !uploadWrap) return;

    const products = [...(PLATFORM_PRODUCTS[platform] || [])];
    let searchKeyword = "";

    // ── List view rendering ──
    function renderList() {
        const tbody = listWrap.querySelector(`#${platform}-goods-tbody`);
        const summary = listWrap.querySelector(`#${platform}-goods-summary`);
        if (!tbody) return;

        let filtered = products;
        if (searchKeyword) {
            const kw = searchKeyword.toLowerCase();
            filtered = products.filter(p =>
                p.id.toLowerCase().includes(kw) || p.name.toLowerCase().includes(kw) || p.sku.toLowerCase().includes(kw)
            );
        }

        if (!filtered.length) {
            tbody.innerHTML = `<tr><td colspan="8" class="px-6 py-12 text-center text-sm text-slate-400"><i class="fas fa-box-open mr-2"></i>暂无商品${searchKeyword ? '（无搜索结果）' : ''}</td></tr>`;
            if (summary) summary.textContent = "共 0 件";
            return;
        }

        tbody.innerHTML = filtered.map(p => `
            <tr class="table-row-hover transition border-b border-slate-50">
                <td class="px-6 py-3 text-xs font-mono font-semibold text-slate-500">${esc(p.id)}</td>
                <td class="px-6 py-3">
                    <div class="flex items-center gap-3">
                        <img src="${esc(p.image)}" class="product-thumb" alt="${esc(p.name)}" onerror="this.style.display='none'">
                        <span class="text-sm font-semibold text-slate-800">${esc(p.name)}</span>
                    </div>
                </td>
                <td class="px-6 py-3 text-xs font-mono text-slate-500">${esc(p.sku)}</td>
                <td class="px-6 py-3 text-center">${badge(p.status, STATUS_LABELS, STATUS_COLORS)}</td>
                <td class="px-6 py-3 text-center">${badge(p.review, REVIEW_LABELS, REVIEW_COLORS)}</td>
                <td class="px-6 py-3 text-right text-sm font-bold">$${p.price.toFixed(2)}</td>
                <td class="px-6 py-3 text-xs text-slate-400">${esc(p.created)}</td>
                <td class="px-6 py-3 text-right">
                    <div class="flex items-center justify-end gap-1.5">
                        <button class="text-xs text-accent hover:underline font-semibold plat-edit-btn" data-id="${esc(p.id)}" title="编辑"><i class="fas fa-pen text-[10px]"></i></button>
                        <button class="text-xs ${p.status === 'on_sale' ? 'text-amber-500' : 'text-emerald-500'} hover:underline font-semibold plat-toggle-btn" data-id="${esc(p.id)}" title="${p.status === 'on_sale' ? '下架' : '上架'}">
                            <i class="fas ${p.status === 'on_sale' ? 'fa-eye-slash' : 'fa-eye'} text-[10px]"></i>
                        </button>
                        <button class="text-xs text-red-400 hover:underline font-semibold plat-delete-btn" data-id="${esc(p.id)}" title="删除"><i class="fas fa-trash-alt text-[10px]"></i></button>
                    </div>
                </td>
            </tr>
        `).join("");

        if (summary) summary.textContent = `共 ${filtered.length} 件${searchKeyword ? ` (全部 ${products.length})` : ''}`;
    }

    // ── List view event bindings ──
    const searchInput = listWrap.querySelector(`#${platform}-goods-keywords`);
    const searchBtn = listWrap.querySelector(`#${platform}-goods-refresh`);
    const goUploadBtn = listWrap.querySelector(`#${platform}-go-upload`);

    searchBtn?.addEventListener("click", () => {
        searchKeyword = searchInput?.value?.trim() || "";
        renderList();
    });
    searchInput?.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { searchKeyword = searchInput.value.trim(); renderList(); }
    });

    // Delegated list actions
    listWrap.querySelector(`#${platform}-goods-tbody`)?.addEventListener("click", async (e) => {
        const editBtn = e.target.closest(".plat-edit-btn");
        if (editBtn) {
            const id = editBtn.dataset.id;
            const p = products.find(x => x.id === id);
            if (!p) return;
            const newName = await showPrompt({ title: `编辑商品`, message: `修改「${p.name}」的商品名称：`, defaultValue: p.name });
            if (newName === null) return;
            if (newName.trim()) p.name = newName.trim();
            renderList();
            showToast(`商品「${p.name}」已更新`);
            return;
        }

        const toggleBtn = e.target.closest(".plat-toggle-btn");
        if (toggleBtn) {
            const id = toggleBtn.dataset.id;
            const p = products.find(x => x.id === id);
            if (!p) return;
            const action = p.status === "on_sale" ? "下架" : "上架";
            const ok = await showConfirm({ title: `${action}商品`, message: `确认${action}「${p.name}」？`, type: p.status === "on_sale" ? "warning" : "info" });
            if (!ok) return;
            p.status = p.status === "on_sale" ? "off_sale" : "on_sale";
            renderList();
            showToast(`商品已${action}`);
            return;
        }

        const deleteBtn = e.target.closest(".plat-delete-btn");
        if (deleteBtn) {
            const id = deleteBtn.dataset.id;
            const p = products.find(x => x.id === id);
            if (!p) return;
            const ok = await showConfirm({ title: "删除商品", message: `确认删除「${p.name}」？此操作不可恢复。`, type: "danger", confirmText: "删除" });
            if (!ok) return;
            const idx = products.indexOf(p);
            if (idx >= 0) products.splice(idx, 1);
            renderList();
            showToast(`商品已删除`, "error");
            return;
        }
    });

    // ── View switching ──
    function setSubView(mode) {
        const isList = mode !== "upload";
        listWrap.hidden = !isList; listWrap.classList.toggle("hidden", !isList);
        uploadWrap.hidden = isList; uploadWrap.classList.toggle("hidden", isList);
    }

    goUploadBtn?.addEventListener("click", () => setSubView("upload"));
    uploadWrap.querySelector(`#${platform}-back-to-list`)?.addEventListener("click", () => { setSubView("list"); renderList(); });

    // ── Upload wizard state ──
    let currentStep = 1;
    const TOTAL_STEPS = 5;
    let selectedCatPath = [];

    function syncStepUI() {
        uploadWrap.querySelectorAll(`.upload-step-dot-${platform}`).forEach(dot => {
            const s = parseInt(dot.dataset.step);
            dot.classList.toggle("active", s === currentStep);
            dot.classList.toggle("done", s < currentStep);
            if (s < currentStep) dot.innerHTML = `<i class="fas fa-check text-[10px]"></i>`;
            else dot.textContent = String(s);
        });
        uploadWrap.querySelectorAll(`.upload-step-connector-${platform}`).forEach((c, i) => {
            c.classList.toggle("done", i + 1 < currentStep);
        });
        uploadWrap.querySelectorAll(`.upload-panel-${platform}`).forEach(p => {
            const show = parseInt(p.dataset.step) === currentStep;
            p.hidden = !show;
            p.classList.toggle("hidden", !show);
        });
        // Update step nav button states
        const prev = uploadWrap.querySelector(`#${platform}-step-prev`);
        const next = uploadWrap.querySelector(`#${platform}-step-next`);
        if (prev) prev.disabled = currentStep === 1;
        if (next) {
            if (currentStep === TOTAL_STEPS) {
                next.innerHTML = `<i class="fas fa-paper-plane mr-1"></i>提交`;
                next.className = next.className.replace(/bg-accent/g, "").replace(/bg-emerald-500/g, "") + " bg-emerald-500";
            } else {
                next.innerHTML = `下一步<i class="fas fa-arrow-right ml-1"></i>`;
                next.className = next.className.replace(/bg-emerald-500/g, "").replace(/bg-accent/g, "") + " bg-accent";
            }
        }
        // Build summary on step 5
        if (currentStep === TOTAL_STEPS) buildSummary();
        // Load template attrs on step 2
        if (currentStep === 2) loadTemplateAttrs();
    }

    function goStep(s) {
        currentStep = Math.max(1, Math.min(TOTAL_STEPS, s));
        syncStepUI();
    }

    // Next / Prev / Reset
    uploadWrap.querySelector(`#${platform}-step-next`)?.addEventListener("click", async () => {
        if (currentStep < TOTAL_STEPS) { goStep(currentStep + 1); }
        else {
            // Submit
            const ok = await showConfirm({ title: "确认提交", message: `确认将商品提交到 ${cfg.label} 平台？\n提交后可在商品列表中查看审核状态。`, confirmText: "提交" });
            if (!ok) return;
            const resultEl = uploadWrap.querySelector(`#${platform}-submit-result`);
            if (resultEl) {
                resultEl.classList.remove("hidden");
                resultEl.textContent = JSON.stringify({
                    code: "0", msg: "模拟提交成功",
                    data: {
                        platform,
                        name: uploadWrap.querySelector(`#${platform}-goods-name`)?.value || "",
                        sku: uploadWrap.querySelector(`#${platform}-sku-code`)?.value || "",
                        id: `${platform.toUpperCase()}-${Date.now().toString(36).toUpperCase()}`,
                    }
                }, null, 2);
            }
            await showModal({ title: "提交成功", message: `商品已成功提交到 ${cfg.label} 平台！\n系统将自动跳转到商品列表。`, type: "success" });
            // Add to list
            const name = uploadWrap.querySelector(`#${platform}-goods-name`)?.value || "新商品";
            const sku = uploadWrap.querySelector(`#${platform}-sku-code`)?.value || `SKU-${Date.now().toString(36)}`;
            products.unshift({
                id: `${platform.toUpperCase()}-${Date.now().toString(36).toUpperCase()}`,
                name, sku,
                image: "https://picsum.photos/seed/" + Date.now() + "/60",
                status: "off_sale", review: "pending",
                price: parseFloat(uploadWrap.querySelector(`#${platform}-price`)?.value) || 0,
                created: new Date().toISOString().replace("T", " ").slice(0, 16),
            });
            resetUpload();
            setSubView("list");
            renderList();
        }
    });
    uploadWrap.querySelector(`#${platform}-step-prev`)?.addEventListener("click", () => {
        if (currentStep > 1) goStep(currentStep - 1);
    });
    uploadWrap.querySelector(`#${platform}-reset`)?.addEventListener("click", async () => {
        const ok = await showConfirm({ title: "重置表单", message: "确认重置所有已填写的内容？", type: "warning" });
        if (ok) resetUpload();
    });

    function resetUpload() {
        currentStep = 1;
        selectedCatPath = [];
        uploadWrap.querySelectorAll("input:not([type=file]), textarea, select").forEach(el => el.value = "");
        const skelNames = [`${platform}-sku-grid`, `${platform}-submit-result`, `${platform}-template-fields`];
        skelNames.forEach(id => {
            const el = uploadWrap.querySelector(`#${id}`);
            if (el) { el.innerHTML = ""; el.classList.add("hidden"); }
        });
        // Reset image previews
        uploadWrap.querySelectorAll(".upload-img-preview").forEach(c => {
            const labels = c.querySelectorAll("label");
            c.innerHTML = "";
            if (labels.length) c.appendChild(labels[0]);
        });
        const skuCheck = uploadWrap.querySelector(`#${platform}-sku-check`);
        if (skuCheck) skuCheck.classList.add("hidden");
        syncStepUI();
    }

    // ── Category cascading ──
    const cat1 = uploadWrap.querySelector(`#${platform}-cat-1`);
    const cat2 = uploadWrap.querySelector(`#${platform}-cat-2`);
    const cat3 = uploadWrap.querySelector(`#${platform}-cat-3`);
    const catHint = uploadWrap.querySelector(`#${platform}-cat-hint`);

    if (cat1) {
        cat1.innerHTML = `<option value="">请选择</option>` +
            Object.entries(CATEGORIES).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join("");
    }

    cat1?.addEventListener("change", () => {
        const val = cat1.value;
        if (cat2) { cat2.disabled = !val; cat2.innerHTML = `<option value="">请选择</option>`; }
        if (cat3) { cat3.disabled = true; cat3.innerHTML = `<option value="">请先选择二级</option>`; }
        catHint?.classList.add("hidden");
        selectedCatPath = val ? [val] : [];
        if (!val) return;
        const children = CATEGORIES[val]?.children || {};
        if (cat2) cat2.innerHTML = `<option value="">请选择</option>` + Object.entries(children).map(([k, v]) => `<option value="${k}">${v.label}</option>`).join("");
    });
    cat2?.addEventListener("change", () => {
        const val = cat2.value;
        if (cat3) { cat3.disabled = !val; cat3.innerHTML = `<option value="">请先选择二级</option>`; }
        catHint?.classList.add("hidden");
        selectedCatPath = cat1.value ? [cat1.value, val].filter(Boolean) : [];
        if (!val || !cat1.value) return;
        const children = CATEGORIES[cat1.value]?.children?.[val]?.children || {};
        if (cat3) cat3.innerHTML = `<option value="">请选择</option>` + Object.entries(children).map(([k, v]) => `<option value="${k}">${typeof v === "string" ? v : v.label}</option>`).join("");
    });
    cat3?.addEventListener("change", () => {
        selectedCatPath = [cat1?.value, cat2?.value, cat3?.value].filter(Boolean);
        if (cat3.value) { catHint?.classList.remove("hidden"); catHint.innerHTML = `<i class="fas fa-check-circle mr-1"></i>已选择叶子类目`; }
        else catHint?.classList.add("hidden");
    });

    // ── Template attribute loading ──
    function loadTemplateAttrs() {
        const container = uploadWrap.querySelector(`#${platform}-template-fields`);
        const block = uploadWrap.querySelector(`#${platform}-attr-template`);
        if (!container || !block) return;
        const rootCat = selectedCatPath[0] || "";
        const attrs = TEMPLATE_ATTRS[rootCat];
        if (!attrs || !attrs.length) {
            block.classList.add("hidden");
            container.innerHTML = "";
            return;
        }
        block.classList.remove("hidden");
        container.innerHTML = attrs.map((attr, i) => `
            <div>
                <label class="text-xs font-bold text-slate-500 mb-1 block">${esc(attr.name)} ${attr.required ? '<span class="text-red-400">*</span>' : ''}</label>
                ${attr.type === "select"
                ? `<select id="${platform}-tpl-attr-${i}" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white">
                        <option value="">请选择</option>
                        ${attr.options.map(o => `<option value="${esc(o)}">${esc(o)}</option>`).join("")}
                    </select>`
                : `<input id="${platform}-tpl-attr-${i}" type="text" class="w-full px-3 py-2 rounded-xl border border-slate-200 text-sm bg-white" placeholder="${esc(attr.placeholder || '')}">`
            }
            </div>`).join("");
    }

    // ── SKU conflict check ──
    const skuInput = uploadWrap.querySelector(`#${platform}-sku-code`);
    const skuCheck = uploadWrap.querySelector(`#${platform}-sku-check`);
    skuInput?.addEventListener("blur", () => {
        const val = skuInput.value.trim();
        if (!skuCheck || !val) { if (skuCheck) skuCheck.classList.add("hidden"); return; }
        skuCheck.classList.remove("hidden");
        if (EXISTING_SKUS.has(val)) {
            skuCheck.className = "text-xs mt-1 text-red-500 font-bold";
            skuCheck.innerHTML = `<i class="fas fa-exclamation-circle mr-1"></i>货号冲突：该货号已存在`;
        } else {
            skuCheck.className = "text-xs mt-1 text-emerald-500 font-bold";
            skuCheck.innerHTML = `<i class="fas fa-check-circle mr-1"></i>货号可用`;
        }
    });

    // ── SKU grid generation ──
    uploadWrap.querySelector(`#${platform}-gen-sku`)?.addEventListener("click", () => {
        const colors = (uploadWrap.querySelector(`#${platform}-colors`)?.value || "").split(",").map(s => s.trim()).filter(Boolean);
        const sizes = (uploadWrap.querySelector(`#${platform}-sizes`)?.value || "").split(",").map(s => s.trim()).filter(Boolean);
        const grid = uploadWrap.querySelector(`#${platform}-sku-grid`);
        if (!grid) return;
        if (!colors.length && !sizes.length) { grid.innerHTML = `<div class="text-xs text-slate-400 py-2">请先输入颜色或尺码</div>`; return; }

        const combos = [];
        if (colors.length && sizes.length) { for (const c of colors) for (const s of sizes) combos.push({ color: c, size: s }); }
        else if (colors.length) { for (const c of colors) combos.push({ color: c, size: "-" }); }
        else { for (const s of sizes) combos.push({ color: "-", size: s }); }

        const skuBase = uploadWrap.querySelector(`#${platform}-sku-code`)?.value || "SKU";
        grid.innerHTML = `
            <table class="w-full text-sm border-collapse">
                <thead><tr class="text-[11px] text-slate-400 border-b border-slate-100 bg-slate-50">
                    <th class="px-3 py-2 text-left">颜色</th>
                    <th class="px-3 py-2 text-left">尺码</th>
                    <th class="px-3 py-2 text-left">SKU</th>
                    <th class="px-3 py-2 text-right">价格</th>
                    <th class="px-3 py-2 text-right">库存</th>
                </tr></thead>
                <tbody>${combos.map((c, i) => `
                    <tr class="border-b border-slate-50">
                        <td class="px-3 py-2 text-xs">${esc(c.color)}</td>
                        <td class="px-3 py-2 text-xs">${esc(c.size)}</td>
                        <td class="px-3 py-2 text-xs font-mono">${esc(skuBase)}-${String(i + 1).padStart(2, "0")}</td>
                        <td class="px-3 py-2"><input type="number" step="0.01" class="w-20 px-2 py-1 rounded border border-slate-200 text-xs text-right" placeholder="0.00"></td>
                        <td class="px-3 py-2"><input type="number" class="w-16 px-2 py-1 rounded border border-slate-200 text-xs text-right" placeholder="0"></td>
                    </tr>`).join("")}
                </tbody>
            </table>
            <div class="text-[10px] text-slate-400 mt-2">共 ${combos.length} 个 SKU 变体</div>`;
    });

    // ── Image upload preview ──
    function setupImagePreview(inputId, containerId) {
        const input = uploadWrap.querySelector(`#${inputId}`);
        const container = uploadWrap.querySelector(`#${containerId}`);
        if (!input || !container) return;
        input.addEventListener("change", (e) => {
            for (const file of e.target.files) {
                const reader = new FileReader();
                reader.onload = (ev) => {
                    const wrapper = document.createElement("div");
                    wrapper.className = "relative";
                    wrapper.innerHTML = `
                        <img src="${ev.target.result}" class="w-16 h-16 rounded-lg object-cover border border-slate-200">
                        <button type="button" class="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-red-500 text-white text-[8px] flex items-center justify-center hover:bg-red-600 img-remove-btn">
                            <i class="fas fa-times"></i>
                        </button>`;
                    wrapper.querySelector(".img-remove-btn").addEventListener("click", () => wrapper.remove());
                    container.insertBefore(wrapper, container.querySelector("label"));
                };
                reader.readAsDataURL(file);
            }
        });
    }
    setupImagePreview(`${platform}-main-img-input`, `${platform}-main-images`);
    setupImagePreview(`${platform}-detail-img-input`, `${platform}-detail-images`);

    // ── Build summary on step 5 ──
    function buildSummary() {
        const el = uploadWrap.querySelector(`#${platform}-summary`);
        if (!el) return;
        const row = (l, v) => `<div class="flex justify-between py-1.5 border-b border-slate-50 last:border-0"><span class="text-xs text-slate-400">${l}</span><span class="text-xs font-bold text-slate-700">${esc(v || "-")}</span></div>`;
        el.innerHTML = [
            row("目标平台", cfg.label),
            row("商品名称", uploadWrap.querySelector(`#${platform}-goods-name`)?.value),
            row("货号", uploadWrap.querySelector(`#${platform}-sku-code`)?.value),
            row("品牌", uploadWrap.querySelector(`#${platform}-brand`)?.value),
            row("仓库", uploadWrap.querySelector(`#${platform}-warehouse`)?.value || uploadWrap.querySelector(`#${platform}-warehouse`)?.selectedOptions?.[0]?.text),
            row("售价", uploadWrap.querySelector(`#${platform}-price`)?.value ? `$${uploadWrap.querySelector(`#${platform}-price`).value}` : "-"),
            row("库存", uploadWrap.querySelector(`#${platform}-stock`)?.value),
            row("颜色", uploadWrap.querySelector(`#${platform}-colors`)?.value),
            row("尺码", uploadWrap.querySelector(`#${platform}-sizes`)?.value),
        ].join("");
    }

    // ── Load warehouse options ──
    async function loadWarehouses() {
        const sel = uploadWrap.querySelector(`#${platform}-warehouse`);
        if (!sel) return;
        try {
            const res = await postAuthedJson("/api/franchise/warehouses", {});
            if (String(res?.code) === "0" && res.data?.warehouses) {
                sel.innerHTML = `<option value="">请选择仓库</option>` +
                    res.data.warehouses.map(w => `<option value="${esc(w.name)}">${esc(w.name)}</option>`).join("");
            }
        } catch { /* ignore */ }
    }
    loadWarehouses();

    // Initial render
    renderList();
    syncStepUI();
    setSubView("list");
}

/* ── Toast (reuse if exists, else create) ── */
function showToast(msg, type = "success") {
    const existing = document.getElementById("toast-notify");
    if (existing) existing.remove();
    const colors = { success: "bg-emerald-500", error: "bg-red-500", info: "bg-accent", warning: "bg-amber-500" };
    const toast = document.createElement("div");
    toast.id = "toast-notify";
    toast.className = `fixed top-4 right-4 z-[9999] ${colors[type] || colors.info} text-white px-5 py-3 rounded-xl shadow-lg text-sm font-semibold flex items-center gap-2`;
    const icons = { success: "fa-check-circle", error: "fa-exclamation-circle", warning: "fa-exclamation-triangle", info: "fa-info-circle" };
    toast.innerHTML = `<i class="fas ${icons[type] || icons.info}"></i> ${esc(msg)}`;
    document.body.appendChild(toast);
    setTimeout(() => { toast.style.opacity = "0"; toast.style.transition = "opacity 0.3s"; setTimeout(() => toast.remove(), 300); }, 2500);
}
