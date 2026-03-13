/**
 * Custom Modal System — replaces native prompt/confirm/alert
 * Exports: showModal, showConfirm, showPrompt
 */

let _overlay = null;

function getOverlay() {
    if (_overlay) return _overlay;
    _overlay = document.createElement("div");
    _overlay.id = "modal-overlay";
    _overlay.className = "modal-overlay";
    document.body.appendChild(_overlay);
    return _overlay;
}

function createModalCard({ title, body, footer, icon, color = "accent" }) {
    const colorMap = {
        accent: "bg-accent/10 text-accent",
        red: "bg-red-50 text-red-500",
        emerald: "bg-emerald-50 text-emerald-500",
        amber: "bg-amber-50 text-amber-500",
        slate: "bg-slate-100 text-slate-500",
    };
    const iconCls = colorMap[color] || colorMap.accent;

    const card = document.createElement("div");
    card.className = "modal-card";
    card.innerHTML = `
        <div class="modal-header">
            ${icon ? `<div class="modal-icon ${iconCls}"><i class="${icon}"></i></div>` : ""}
            <div class="modal-title">${title || ""}</div>
        </div>
        <div class="modal-body"></div>
        <div class="modal-footer"></div>
    `;
    card.querySelector(".modal-body").innerHTML = body || "";
    card.querySelector(".modal-footer").innerHTML = footer || "";
    return card;
}

function openModal(card, onClose) {
    const overlay = getOverlay();
    overlay.innerHTML = "";
    overlay.appendChild(card);
    overlay.classList.add("active");
    document.body.style.overflow = "hidden";

    // Animate in
    requestAnimationFrame(() => {
        card.classList.add("active");
    });

    // Close on overlay click
    const handleOverlayClick = (e) => {
        if (e.target === overlay) {
            closeModal(onClose);
        }
    };
    overlay.addEventListener("click", handleOverlayClick, { once: true });

    // ESC to close
    const handleEsc = (e) => {
        if (e.key === "Escape") {
            closeModal(onClose);
            document.removeEventListener("keydown", handleEsc);
        }
    };
    document.addEventListener("keydown", handleEsc);
}

function closeModal(callback) {
    const overlay = getOverlay();
    const card = overlay.querySelector(".modal-card");
    if (card) card.classList.remove("active");
    setTimeout(() => {
        overlay.classList.remove("active");
        overlay.innerHTML = "";
        document.body.style.overflow = "";
        if (callback) callback();
    }, 200);
}

/**
 * showModal — information dialog (replaces alert)
 */
export function showModal({ title = "提示", message = "", type = "info" } = {}) {
    return new Promise((resolve) => {
        const icons = { info: "fas fa-circle-info", success: "fas fa-circle-check", error: "fas fa-circle-exclamation", warning: "fas fa-triangle-exclamation" };
        const colors = { info: "accent", success: "emerald", error: "red", warning: "amber" };
        const card = createModalCard({
            title,
            body: `<div class="modal-message">${escHtml(message)}</div>`,
            footer: `<button class="modal-btn modal-btn-primary" data-action="ok">确定</button>`,
            icon: icons[type] || icons.info,
            color: colors[type] || "accent",
        });
        card.querySelector('[data-action="ok"]').addEventListener("click", () => closeModal(resolve));
        openModal(card, resolve);
        card.querySelector('[data-action="ok"]').focus();
    });
}

/**
 * showConfirm — confirm dialog (replaces confirm)
 */
export function showConfirm({ title = "确认操作", message = "", confirmText = "确定", cancelText = "取消", type = "info" } = {}) {
    return new Promise((resolve) => {
        const icons = { info: "fas fa-circle-info", warning: "fas fa-triangle-exclamation", danger: "fas fa-exclamation-circle" };
        const colors = { info: "accent", warning: "amber", danger: "red" };
        const card = createModalCard({
            title,
            body: `<div class="modal-message">${escHtml(message)}</div>`,
            footer: `
                <button class="modal-btn modal-btn-secondary" data-action="cancel">${escHtml(cancelText)}</button>
                <button class="modal-btn modal-btn-primary ${type === 'danger' ? 'modal-btn-danger' : ''}" data-action="confirm">${escHtml(confirmText)}</button>
            `,
            icon: icons[type] || icons.info,
            color: colors[type] || "accent",
        });
        card.querySelector('[data-action="cancel"]').addEventListener("click", () => closeModal(() => resolve(false)));
        card.querySelector('[data-action="confirm"]').addEventListener("click", () => closeModal(() => resolve(true)));
        openModal(card, () => resolve(false));
        card.querySelector('[data-action="confirm"]').focus();
    });
}

/**
 * showPrompt — prompt dialog (replaces prompt)
 */
export function showPrompt({ title = "请输入", message = "", placeholder = "", defaultValue = "", inputType = "text" } = {}) {
    return new Promise((resolve) => {
        const card = createModalCard({
            title,
            body: `
                <div class="modal-message">${escHtml(message)}</div>
                <input type="${inputType}" class="modal-input" placeholder="${escHtml(placeholder)}" value="${escHtml(defaultValue)}" />
            `,
            footer: `
                <button class="modal-btn modal-btn-secondary" data-action="cancel">取消</button>
                <button class="modal-btn modal-btn-primary" data-action="confirm">确定</button>
            `,
            icon: "fas fa-pen-to-square",
            color: "accent",
        });
        const input = card.querySelector(".modal-input");
        card.querySelector('[data-action="cancel"]').addEventListener("click", () => closeModal(() => resolve(null)));
        card.querySelector('[data-action="confirm"]').addEventListener("click", () => closeModal(() => resolve(input.value)));
        input.addEventListener("keydown", (e) => {
            if (e.key === "Enter") closeModal(() => resolve(input.value));
        });
        openModal(card, () => resolve(null));
        setTimeout(() => { input.focus(); input.select(); }, 100);
    });
}

function escHtml(s) {
    const d = document.createElement("div");
    d.textContent = String(s ?? "");
    return d.innerHTML;
}
