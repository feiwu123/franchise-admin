const page = document.body?.dataset?.page;
const BUILD_TAG = "2026-03-10-1";

async function bootstrap() {
    try {
        if (page === "login") {
            const mod = await import(`./pages/login.js?v=${BUILD_TAG}`);
            mod.initLoginPage?.();
            return;
        }
        if (page === "dashboard") {
            const mod = await import(`./pages/dashboard.js?v=${BUILD_TAG}`);
            mod.initDashboardPage?.();
            return;
        }
    } catch (err) {
        // Ensure page remains usable even if one route bundle fails to load.
        console.error("[app] bootstrap failed:", err);
    }
}

bootstrap();
