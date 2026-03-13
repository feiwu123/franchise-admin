const STORAGE_KEY = "topm_franchise_auth";
const SESSION_KEY = "topm_franchise_auth_session_ok";

export function setAuth(auth) {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(auth));
}

export function getAuth() {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    try {
        return JSON.parse(raw);
    } catch {
        return null;
    }
}

export function markAuthSession() {
    try {
        sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
        // ignore
    }
}

export function hasAuthSession() {
    try {
        return sessionStorage.getItem(SESSION_KEY) === "1";
    } catch {
        return false;
    }
}

export function clearAuth() {
    localStorage.removeItem(STORAGE_KEY);
    try {
        sessionStorage.removeItem(SESSION_KEY);
    } catch {
        // ignore
    }
}
