$path = "C:\Users\73984\Desktop\franchise\franchise-admin-module\frontend\pages\dashboard-core.js"
$text = Get-Content -Raw $path

$insertHelpers = @'
    const pickFirst = (...vals) => {
        for (const v of vals) {
            if (v == null) continue;+            const s = String(v).trim();+            if (s !== "") return v;+        }
        return "";+    };+    const toArray = (v) => {
        if (Array.isArray(v)) return v.filter(Boolean);+        if (typeof v === "string") {
            const raw = v.trim();+            if (!raw) return [];+            if (raw.startsWith("[")) {
                try {
                    const parsed = JSON.parse(raw);+                    return Array.isArray(parsed) ? parsed.filter(Boolean) : [];+                } catch {
                    return [];+                }
            }
            return raw.split(",").map((s) => s.trim()).filter(Boolean);+        }
        return [];+    };+    const normalizePlatform = (v) => {
        if (v == null) return "";+        const str = String(v).trim().toLowerCase();+        if (str === "0") return "shein";+        if (str === "1") return "tiktok";+        if (str === "2") return "temu";+        return str;+    };+    const platformHint = (document.getElementById("main-products-platform-filter")?.value || "").trim().toLowerCase();+    const normalizeMainProduct = (p) => {
        const id = pickFirst(
            p?.id, p?.product_id, p?.productId, p?.goods_id, p?.goodsId, p?.item_id, p?.itemId
        );+        const name = pickFirst(
            p?.name, p?.goods_name, p?.goodsName, p?.title, p?.goods_title, p?.goodsTitle
        );+        const sku = pickFirst(
            p?.sku, p?.goods_sn, p?.goodsSn, p?.product_sn, p?.productSn
        );+        const category = pickFirst(
            p?.category, p?.cat_name, p?.catName, p?.category_name, p?.categoryName, p?.cate_name
        );+        const price = pickFirst(
            p?.price, p?.shop_price, p?.shopPrice, p?.sale_price, p?.salePrice,
            p?.min_price, p?.minPrice, p?.market_price, p?.marketPrice
        );+        const image = pickFirst(
            p?.image, p?.goods_thumb, p?.goodsThumb, p?.goods_img, p?.goodsImg, p?.thumb, p?.cover
        );+        const used = ["used", "is_used", "used_flag", "adopted", "is_adopted"].some((k) => {
            const v = p?.[k];+            return v === true || String(v) === "1";+        });+
        let platforms = toArray(
            p?.platforms || p?.platform || p?.platforms_list || p?.platform_list || p?.platformList || p?.platformsList
        );+        if (!platforms.length) {
            const pid = pickFirst(p?.platform_id, p?.platformId, p?.platformID);+            if (pid !== "") platforms = [pid];+        }
        platforms = platforms.map(normalizePlatform).filter(Boolean);+        if (!platforms.length && platformHint) platforms = [platformHint];+
        return { id, name, sku, category, price, image, platforms, used };+    };+'@

$fmtPattern = '(?s)(\\s*const fmtNum = \\(v, digits\\) => \\{.*?\\n\\s*\\};\\n)'
$text = [regex]::Replace(
    $text,
    $fmtPattern,
    { param($m) $m.Groups[1].Value + $insertHelpers },
    [System.Text.RegularExpressions.RegexOptions]::Singleline
)

$text = $text -replace 'const filtered = products;', 'const filtered = products.map(normalizeMainProduct);'

$text = $text -replace 'const platformBadges = p\\.platforms\\.length',
'const platforms = Array.isArray(p.platforms) ? p.platforms : [];\n        const platformBadges = platforms.length'

$text = $text -replace 'return `', 'const canUse = Boolean(String(p.id || \"\").trim());`n        return `'

$text = $text -replace 'class=\"main-product-use-btn ([^\"]*)\" data-id=',
'class=\"main-product-use-btn $1 ${canUse ? \"\" : \"opacity-50 cursor-not-allowed\"}\" data-id='
$text = $text -replace 'class=\"main-product-edit-btn ([^\"]*)\" data-id=',
'class=\"main-product-edit-btn $1 ${canUse ? \"\" : \"opacity-50 cursor-not-allowed\"}\" data-id='
$text = $text -replace 'data-name=\"\\$\\{esc\\(p\\.name\\)\\}\\\">',
'data-name=\"${esc(p.name)}\" ${canUse ? \"\" : \"disabled\"}>'

$loadPattern = '(?s)if \\(String\\(res\\?\\.code\\) === \"0\" && res\\.data\\) \\{.*?return;\\n\\s*\\}'
$loadReplacement = @'
if (String(res?.code) === "0") {
            const data = res?.data || {};+            const list = Array.isArray(data?.list)
                ? data.list
                : Array.isArray(data?.data)
                    ? data.data
                    : Array.isArray(data?.goods_list)
                        ? data.goods_list
                        : Array.isArray(data)
                            ? data
                            : [];+            const total = Number(data?.total ? data?.num ? data?.total_num ? data?.count ? list.length) || list.length || 0;+            _cachedMainProducts = list;+            _mainProductsTotal = total;+            renderMainProducts(_cachedMainProducts, _mainProductsTotal);+            updateMainProductsPager();+            return;+        }
'@
$text = [regex]::Replace(
    $text,
    $loadPattern,
    { $loadReplacement },
    [System.Text.RegularExpressions.RegexOptions]::Singleline
)

Set-Content -Path $path -Value $text -NoNewline
