import { clearAuth, getAuth } from "./auth.js";
import { API_BASE } from "./config.js";

const POLL_INTERVAL_MS = 1200;
const DOWNLOAD_RETRY_TIMES = 10;
const DOWNLOAD_RETRY_INTERVAL_MS = 500;
const FALLBACK_RETRY_STATUS = new Set([404, 405, 501]);

function sleep(ms) {
  const waitMs = Math.max(0, Number(ms) || 0);
  return new Promise((resolve) => window.setTimeout(resolve, waitMs));
}

function parseFilenameFromDisposition(disposition) {
  const raw = String(disposition || "").trim();
  if (!raw) return "";

  const utfMatch = raw.match(/filename\*\s*=\s*UTF-8''([^;]+)/i);
  if (utfMatch && utfMatch[1]) {
    try {
      return decodeURIComponent(utfMatch[1].trim());
    } catch {
      return utfMatch[1].trim();
    }
  }

  const basicMatch = raw.match(/filename\s*=\s*"?([^";]+)"?/i);
  return basicMatch && basicMatch[1] ? String(basicMatch[1]).trim() : "";
}

function normalizeBase(base) {
  return String(base || "").trim().replace(/\/+$/, "");
}

function isLoopbackHost(hostname) {
  const host = String(hostname || "").trim().toLowerCase();
  return host === "127.0.0.1" || host === "localhost" || host === "::1";
}

function getApiBaseCandidates() {
  const bases = [];
  const primary = normalizeBase(API_BASE);

  try {
    if (typeof window !== "undefined" && window.location && isLoopbackHost(window.location.hostname)) {
      const protocol = window.location.protocol || "http:";
      for (const port of ["5000", "5052"]) {
        const local = normalizeBase(`${protocol}//127.0.0.1:${port}`);
        if (local && !bases.includes(local)) bases.push(local);
      }
    }
  } catch {
    // ignore
  }

  if (primary && !bases.includes(primary)) bases.push(primary);
  return bases.length ? bases : [normalizeBase(API_BASE)];
}

async function postWithFallback(path, payload) {
  const apiPath = String(path || "").startsWith("/") ? String(path || "") : `/${String(path || "")}`;
  const bases = getApiBaseCandidates();
  let lastResp = null;
  let lastErr = null;

  for (let i = 0; i < bases.length; i += 1) {
    const base = normalizeBase(bases[i]);
    if (!base) continue;

    try {
      const resp = await fetch(`${base}${apiPath}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload || {}),
      });
      lastResp = resp;
      if (i < bases.length - 1 && FALLBACK_RETRY_STATUS.has(Number(resp.status || 0))) {
        continue;
      }
      return resp;
    } catch (err) {
      lastErr = err;
      if (i >= bases.length - 1) throw err;
    }
  }

  if (lastResp) return lastResp;
  if (lastErr) throw lastErr;
  return fetch(`${normalizeBase(API_BASE)}${apiPath}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload || {}),
  });
}

async function postJson(path, payload) {
  const resp = await postWithFallback(path, payload);
  const text = await resp.text();
  try {
    return JSON.parse(text);
  } catch {
    return {
      code: "1",
      msg: `Server returned invalid JSON (HTTP ${resp.status}).`,
      data: { raw: text, status: resp.status },
    };
  }
}

export function bindGoodsExportXlsx(opts = {}) {
  const button = opts.button || null;
  const cancelButton = opts.cancelButton || null;
  const progressWrap = opts.progressWrap || null;
  const progressBar = opts.progressBar || null;
  const progressText = opts.progressText || null;
  const summaryEl = opts.summaryEl || null;
  const isTiktok = Number(opts.isTiktok || 0);
  const platformName = String(opts.platformName || "goods").trim() || "goods";

  if (!button) return;

  const buttonDefaultHtml = button.innerHTML || "导出 XLSX";
  const cancelDefaultHtml = cancelButton?.innerHTML || '<i class="fas fa-ban mr-1"></i>终止导出';
  let pollTimer = 0;
  let runningJobId = "";
  let busy = false;
  let cancelPending = false;
  let cancelRequestedBeforeJobReady = false;

  const currentProgress = () => {
    const raw = String(progressBar?.style?.width || "").replace("%", "").trim();
    const num = Number(raw || 0);
    return Number.isFinite(num) ? Math.max(0, Math.min(100, num)) : 0;
  };

  const setCancelState = (state) => {
    if (!cancelButton) return;
    const mode = String(state || "idle");

    if (mode === "idle") {
      cancelPending = false;
      cancelButton.disabled = true;
      cancelButton.hidden = true;
      cancelButton.classList.add("hidden");
      cancelButton.innerHTML = cancelDefaultHtml;
      return;
    }

    cancelButton.hidden = false;
    cancelButton.classList.remove("hidden");

    if (mode === "cancelling") {
      cancelPending = true;
      cancelButton.disabled = true;
      cancelButton.innerHTML = '<i class="fas fa-circle-notch fa-spin mr-1"></i>终止中...';
      return;
    }

    cancelPending = false;
    cancelButton.disabled = false;
    cancelButton.innerHTML = cancelDefaultHtml;
  };

  const stopPolling = () => {
    if (!pollTimer) return;
    try {
      window.clearTimeout(pollTimer);
    } catch {
      // ignore
    }
    pollTimer = 0;
  };

  const setBusy = (on) => {
    busy = Boolean(on);
    button.disabled = busy;
    if (busy) {
      button.innerHTML = '<i class="fas fa-circle-notch fa-spin mr-1"></i>导出中...';
      setCancelState(cancelPending ? "cancelling" : "running");
      return;
    }

    button.innerHTML = buttonDefaultHtml;
    setCancelState("idle");
  };

  const setProgress = (percent, text, status = "running") => {
    const p = Math.max(0, Math.min(100, Number(percent) || 0));
    const msg = String(text || "").trim();

    if (progressWrap) {
      progressWrap.hidden = false;
      progressWrap.classList.remove("hidden");
      if (!progressWrap.classList.contains("export-progress-wrap")) {
        progressWrap.classList.add("export-progress-wrap");
      }
      progressWrap.classList.remove("border-rose-200", "bg-rose-50");
      progressWrap.classList.remove("border-emerald-200", "bg-emerald-50");
      progressWrap.classList.remove("border-amber-200", "bg-amber-50");
      progressWrap.classList.remove("border-slate-300", "bg-slate-100");

      if (status === "failed") {
        progressWrap.classList.add("border-rose-200", "bg-rose-50");
      } else if (status === "done") {
        progressWrap.classList.add("border-emerald-200", "bg-emerald-50");
      } else if (status === "cancelling") {
        progressWrap.classList.add("border-amber-200", "bg-amber-50");
      } else if (status === "cancelled") {
        progressWrap.classList.add("border-slate-300", "bg-slate-100");
      }
    }

    if (progressBar) {
      progressBar.style.width = `${p}%`;
      progressBar.classList.remove("bg-rose-500", "bg-emerald-500", "bg-amber-500", "bg-slate-500", "bg-accent");
      progressBar.classList.remove("export-bar-animated", "export-bar-pulse", "export-bar-done");

      if (status === "failed") {
        progressBar.classList.add("bg-rose-500");
      } else if (status === "done") {
        progressBar.classList.add("bg-emerald-500", "export-bar-done");
      } else if (status === "cancelling") {
        progressBar.classList.add("bg-amber-500", "export-bar-animated");
      } else if (status === "cancelled") {
        progressBar.classList.add("bg-slate-500");
      } else {
        progressBar.classList.add("bg-accent", "export-bar-pulse");
      }
    }

    if (progressText) {
      progressText.textContent = msg || `${p}%`;
      if (!progressText.classList.contains("export-progress-text")) {
        progressText.classList.add("export-progress-text");
      }
    }

    if (summaryEl && msg) summaryEl.textContent = msg;
  };

  const ensureAuth = () => {
    const auth = getAuth();
    if (!auth?.user || !auth?.token) {
      clearAuth();
      window.location.href = "./login.html";
      return null;
    }
    return auth;
  };

  const triggerDownload = (blob, fallbackName, disposition) => {
    const filename = parseFilenameFromDisposition(disposition) || String(fallbackName || `${platformName}_goods_export.xlsx`);
    const blobUrl = window.URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = filename;
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(() => {
      try {
        window.URL.revokeObjectURL(blobUrl);
      } catch {
        // ignore
      }
    }, 5000);
  };

  const downloadFile = async (jobId, fallbackName) => {
    const auth = ensureAuth();
    if (!auth) return false;

    for (let i = 0; i < DOWNLOAD_RETRY_TIMES; i += 1) {
      const resp = await postWithFallback("/api/goods/export_xlsx/file", {
        user: auth.user,
        token: auth.token,
        job_id: jobId,
      });
      const ct = String(resp.headers.get("content-type") || "").toLowerCase();

      if (ct.includes("application/json")) {
        const text = await resp.text();
        let json = null;
        try {
          json = JSON.parse(text);
        } catch {
          json = null;
        }

        if (String(json?.code) === "2") {
          clearAuth();
          window.location.href = "./login.html";
          return false;
        }

        const msg = String(json?.msg || "");
        const status = String(json?.data?.status || "");
        const retriable =
          String(json?.code) === "1" &&
          (msg === "export not ready" ||
            msg === "job not found" ||
            status === "pending" ||
            status === "running" ||
            status === "cancelling");

        if (retriable && i < DOWNLOAD_RETRY_TIMES - 1) {
          setProgress(99, "文件同步中，正在重试下载...", "done");
          await sleep(DOWNLOAD_RETRY_INTERVAL_MS);
          continue;
        }

        throw new Error(String(json?.msg || "下载失败"));
      }

      const blob = await resp.blob();
      triggerDownload(blob, fallbackName, resp.headers.get("content-disposition"));
      return true;
    }

    throw new Error("下载失败");
  };

  const finish = (ok) => {
    stopPolling();
    runningJobId = "";
    cancelPending = false;
    cancelRequestedBeforeJobReady = false;
    setBusy(false);

    if (ok && progressWrap) {
      window.setTimeout(() => {
        if (busy) return;
        progressWrap.hidden = true;
        progressWrap.classList.add("hidden");
      }, 2500);
    }
  };

  const poll = async () => {
    if (!runningJobId) return;
    const auth = ensureAuth();
    if (!auth) {
      finish(false);
      return;
    }

    try {
      const res = await postJson("/api/goods/export_xlsx/status", {
        user: auth.user,
        token: auth.token,
        job_id: runningJobId,
      });

      if (String(res?.code) === "2") {
        clearAuth();
        window.location.href = "./login.html";
        finish(false);
        return;
      }

      if (String(res?.code) !== "0") {
        const msg = String(res?.msg || "状态查询失败");
        if (msg === "job not found" && busy) {
          pollTimer = window.setTimeout(poll, POLL_INTERVAL_MS);
          return;
        }
        setProgress(100, msg, "failed");
        finish(false);
        return;
      }

      const data = res?.data || {};
      const status = String(data?.status || "running");
      const done = Number(data?.done || 0);
      const total = Number(data?.total || 0);
      const stage = String(data?.stage || "导出中");
      const progress = Number(data?.progress || 0);
      const label = total > 0 ? `${stage} ${done}/${total}` : stage;

      if (status === "cancelling") {
        cancelPending = true;
        setCancelState("cancelling");
      } else if ((status === "pending" || status === "running") && !cancelPending) {
        setCancelState("running");
      }

      setProgress(progress, label, status);

      if (status === "done") {
        setProgress(100, "导出完成，正在下载文件...", "done");
        await downloadFile(runningJobId, data?.file_name);
        setProgress(100, "导出完成", "done");
        finish(true);
        return;
      }

      if (status === "failed") {
        setProgress(100, String(data?.error || "导出失败"), "failed");
        finish(false);
        return;
      }

      if (status === "cancelled") {
        setProgress(100, String(data?.error || "导出已终止"), "cancelled");
        finish(false);
        return;
      }

      pollTimer = window.setTimeout(poll, POLL_INTERVAL_MS);
    } catch (err) {
      setProgress(100, `导出任务异常：${String(err?.message || err || "unknown error")}`, "failed");
      finish(false);
    }
  };

  const sendCancelRequest = async () => {
    if (!busy || !runningJobId) return;

    const auth = ensureAuth();
    if (!auth) {
      finish(false);
      return;
    }

    cancelPending = true;
    cancelRequestedBeforeJobReady = false;
    setCancelState("cancelling");
    setProgress(Math.max(2, currentProgress()), "正在终止导出任务...", "cancelling");

    try {
      const res = await postJson("/api/goods/export_xlsx/cancel", {
        user: auth.user,
        token: auth.token,
        job_id: runningJobId,
      });

      if (String(res?.code) === "2") {
        clearAuth();
        window.location.href = "./login.html";
        finish(false);
        return;
      }

      if (String(res?.code) !== "0") {
        cancelPending = false;
        setCancelState("running");
        setProgress(Math.max(2, currentProgress()), String(res?.msg || "终止请求失败"), "running");
        return;
      }

      const data = res?.data || {};
      const status = String(data?.status || "cancelling");
      if (status === "cancelled") {
        setProgress(100, String(data?.error || "导出已终止"), "cancelled");
        finish(false);
        return;
      }

      setCancelState("cancelling");
      setProgress(Math.max(2, Number(data?.progress || currentProgress())), String(data?.stage || "终止中"), "cancelling");
    } catch (err) {
      cancelPending = false;
      setCancelState("running");
      setProgress(Math.max(2, currentProgress()), `终止请求异常：${String(err?.message || err || "unknown error")}`, "running");
    }
  };

  const requestCancel = async () => {
    if (!busy || cancelPending) return;

    if (!runningJobId) {
      cancelPending = true;
      cancelRequestedBeforeJobReady = true;
      setCancelState("cancelling");
      setProgress(Math.max(2, currentProgress()), "正在终止导出任务，等待任务初始化...", "cancelling");
      return;
    }

    await sendCancelRequest();
  };

  const start = async () => {
    if (busy) return;

    const auth = ensureAuth();
    if (!auth) return;

    setBusy(true);
    setProgress(1, "已提交导出任务，等待后台启动...", "running");

    try {
      const res = await postJson("/api/goods/export_xlsx/start", {
        user: auth.user,
        token: auth.token,
        is_tiktok: isTiktok,
      });

      if (String(res?.code) === "2") {
        clearAuth();
        window.location.href = "./login.html";
        finish(false);
        return;
      }

      if (String(res?.code) !== "0") {
        setProgress(100, String(res?.msg || "导出任务创建失败"), "failed");
        finish(false);
        return;
      }

      runningJobId = String(res?.data?.job_id || "").trim();
      if (!runningJobId) {
        setProgress(100, "未获取到任务ID", "failed");
        finish(false);
        return;
      }

      if (cancelRequestedBeforeJobReady || cancelPending) {
        await sendCancelRequest();
        if (!runningJobId) return;
      }

      poll();
    } catch (err) {
      setProgress(100, `导出任务创建异常：${String(err?.message || err || "unknown error")}`, "failed");
      finish(false);
    }
  };

  button.addEventListener("click", start);
  if (cancelButton) cancelButton.addEventListener("click", requestCancel);
  setCancelState("idle");
  window.addEventListener("beforeunload", stopPolling);
}
