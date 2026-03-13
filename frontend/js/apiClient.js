import { API_BASE } from "./config.js?v=2026-03-10-1";
import { getAuth } from "./auth.js?v=2026-03-10-1";

let pendingRequests = 0;
const FALLBACK_RETRY_STATUS = new Set([404, 405, 501]);

function emitLoading() {
    if (typeof window === "undefined" || !window?.dispatchEvent) return;
    try {
        window.dispatchEvent(new CustomEvent("topm:loading", { detail: { pending: pendingRequests } }));
    } catch {
        // ignore
    }
}

async function withLoading(fn) {
    pendingRequests += 1;
    emitLoading();
    try {
        return await fn();
    } finally {
        pendingRequests = Math.max(0, pendingRequests - 1);
        emitLoading();
    }
}

function normalizeBase(base) {
    return String(base || "").trim().replace(/\/+$/, "");
}

function isLoopbackHost(hostname) {
    const host = String(hostname || "").trim().toLowerCase();
    return host === "127.0.0.1" || host === "localhost" || host === "::1";
}

function buildNonJsonMessage(base, status) {
    const code = Number(status || 0);
    try {
        const url = new URL(base);
        if (isLoopbackHost(url.hostname) && FALLBACK_RETRY_STATUS.has(code)) {
            return `本地后端接口不是当前版本（返回 HTTP ${code}），请重启当前项目后端后重试。`;
        }
    } catch {
        // ignore
    }
    return "Server did not return JSON.";
}

function getApiBaseCandidates() {
    const out = [];
    const primary = normalizeBase(API_BASE);

    if (primary && !out.includes(primary)) out.push(primary);

    try {
        if (typeof window !== "undefined" && window.location && isLoopbackHost(window.location.hostname)) {
            const protocol = window.location.protocol || "http:";
            for (const port of ["5052", "5000"]) {
                const b = normalizeBase(`${protocol}//127.0.0.1:${port}`);
                if (b && !out.includes(b)) out.push(b);
            }
        }
    } catch {
        // ignore
    }

    return out.length ? out : [normalizeBase(API_BASE)];
}

async function fetchWithFallback(path, init) {
    const apiPath = String(path || "").startsWith("/") ? String(path || "") : `/${String(path || "")}`;
    const bases = getApiBaseCandidates();
    let lastResp = null;
    let lastErr = null;

    for (let i = 0; i < bases.length; i += 1) {
        const base = normalizeBase(bases[i]);
        if (!base) continue;
        try {
            const resp = await fetch(`${base}${apiPath}`, init);
            lastResp = resp;
            if (i < bases.length - 1 && FALLBACK_RETRY_STATUS.has(Number(resp.status || 0))) {
                continue;
            }
            return resp;
        } catch (e) {
            lastErr = e;
            if (i >= bases.length - 1) throw e;
        }
    }

    if (lastResp) return lastResp;
    if (lastErr) throw lastErr;
    return fetch(`${normalizeBase(API_BASE)}${apiPath}`, init);
}

async function requestJsonWithFallback(path, init) {
    const apiPath = String(path || "").startsWith("/") ? String(path || "") : `/${String(path || "")}`;
    const bases = getApiBaseCandidates();
    let lastText = "";
    let lastResp = null;
    let lastErr = null;
    let lastNonJson = null;

    for (let i = 0; i < bases.length; i += 1) {
        const base = normalizeBase(bases[i]);
        if (!base) continue;

        try {
            const resp = await fetch(`${base}${apiPath}`, init);
            lastResp = resp;

            let text = "";
            try {
                text = await resp.text();
            } catch (e) {
                lastErr = e;
                if (i < bases.length - 1) continue;
                return { code: "1", msg: "Network error, unable to reach server.", data: { error: String(e) } };
            }

            try {
                return JSON.parse(text);
            } catch {
                lastText = text;
                lastNonJson = { raw: text, status: resp.status, base };
                if (i < bases.length - 1) continue;
                return {
                    code: "1",
                    msg: buildNonJsonMessage(base, resp.status),
                    data: { raw: text, status: resp.status, base },
                };
            }
        } catch (e) {
            lastErr = e;
            if (i < bases.length - 1) continue;
        }
    }

    if (lastNonJson) {
        return {
            code: "1",
            msg: buildNonJsonMessage(lastNonJson.base, lastNonJson.status),
            data: lastNonJson,
        };
    }

    if (lastErr) {
        return { code: "1", msg: "Network error, unable to reach server.", data: { error: String(lastErr) } };
    }

    return {
        code: "1",
        msg: buildNonJsonMessage(lastResp?.url || lastResp?.base || "", lastResp?.status),
        data: { raw: lastText, status: lastResp?.status },
    };
}

export async function postJson(path, body) {
    return withLoading(async () => {
        return requestJsonWithFallback(path, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
    });
}

export async function postJsonResponse(path, body) {
    return withLoading(async () => {
        return fetchWithFallback(path, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
        });
    });
}

export async function postUrlEncoded(path, body) {
    const params = new URLSearchParams();
    Object.entries(body || {}).forEach(([key, val]) => {
        if (val == null) return;
        if (Array.isArray(val) || (typeof val === "object" && val !== null)) {
            params.set(key, JSON.stringify(val));
            return;
        }
        params.set(key, String(val));
    });

    return withLoading(async () => {
        return requestJsonWithFallback(path, {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" },
            body: params.toString(),
        });
    });
}

export async function postAuthedJson(path, body) {
    const auth = getAuth();
    if (!auth?.user || !auth?.token) {
        return { code: "2", msg: "not logged in", data: {} };
    }

    return postJson(path, { user: auth.user, token: auth.token, ...(body || {}) });
}

export async function postAuthedFormData(path, formData) {
    const auth = getAuth();
    if (!auth?.user || !auth?.token) {
        return { code: "2", msg: "not logged in", data: {} };
    }

    formData.append("user", auth.user);
    formData.append("token", auth.token);

    return withLoading(async () => {
        return requestJsonWithFallback(path, {
            method: "POST",
            body: formData,
        });
    });
}

export async function postAuthedUrlEncoded(path, body) {
    const auth = getAuth();
    if (!auth?.user || !auth?.token) {
        return { code: "2", msg: "not logged in", data: {} };
    }

    const params = new URLSearchParams();
    params.set("user", auth.user);
    params.set("token", auth.token);
    Object.entries(body || {}).forEach(([key, val]) => {
        if (val == null) return;
        if (Array.isArray(val) || (typeof val === "object" && val !== null)) {
            params.set(key, JSON.stringify(val));
            return;
        }
        params.set(key, String(val));
    });

    return withLoading(async () => {
        return requestJsonWithFallback(path, {
            method: "POST",
            headers: { "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8" },
            body: params.toString(),
        });
    });
}
