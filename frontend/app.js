/* Nutritional Insights – Phase 3 front end.
 * 1. Shows login/register until the user has a valid session token.
 * 2. After login, loads charts (precomputed, cached server-side), recipes with
 *    search / diet filter / pagination, clusters, and cache/security status.
 */
(function () {
  "use strict";

  const API = ((window.APP_CONFIG && window.APP_CONFIG.API_BASE) || "").replace(/\/$/, "");
  const TOKEN_KEY = "ni_token";
  const NONCE_KEY = "ni_oauth_nonce";
  const COLORS = ["#2563eb", "#16a34a", "#f59e0b", "#dc2626", "#7c3aed", "#0891b2", "#db2777", "#65a30d"];

  const $ = (id) => document.getElementById(id);
  const charts = {};
  const state = { page: 1, diets: [] };

  // ------------------------------------------------------------------ helpers
  function esc(value) {
    return String(value ?? "").replace(/[&<>"']/g, (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  const fmt = (n, d = 1) => (n == null ? "–" : Number(n).toLocaleString(undefined, { maximumFractionDigits: d }));
  const cap = (s) => ({ github: "GitHub", dash: "DASH" }[String(s).toLowerCase()] || String(s).replace(/\b\w/g, (c) => c.toUpperCase()));

  function toast(msg) {
    const t = $("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => t.classList.add("hidden"), 3500);
  }

  function token() {
    try { return sessionStorage.getItem(TOKEN_KEY); } catch (e) { return null; }
  }
  function setToken(t) {
    try { t ? sessionStorage.setItem(TOKEN_KEY, t) : sessionStorage.removeItem(TOKEN_KEY); } catch (e) { /* ignore */ }
  }

  async function api(path, { method = "GET", body, auth = true } = {}) {
    const headers = { Accept: "application/json" };
    if (body) headers["Content-Type"] = "application/json";
    if (auth && token()) headers.Authorization = "Bearer " + token();
    const started = performance.now();
    const res = await fetch(API + "/api/" + path, { method, headers, body: body ? JSON.stringify(body) : undefined });
    const data = await res.json().catch(() => ({}));
    const meta = {
      status: res.status,
      cache: res.headers.get("X-Cache"),
      source: res.headers.get("X-Data-Source"),
      serverMs: res.headers.get("X-Response-Time-ms"),
      totalMs: (performance.now() - started).toFixed(0),
    };
    if (res.status === 401 && auth) { logout("Your session has expired. Please log in again."); }
    if (!res.ok) { const err = new Error(data.error || "Request failed (" + res.status + ")"); err.meta = meta; throw err; }
    return { data, meta };
  }

  function showApiInfo(label, meta) {
    const parts = [label, meta.status + " OK"];
    if (meta.cache) parts.push("cache " + meta.cache);
    if (meta.source) parts.push("source: " + meta.source);
    if (meta.serverMs) parts.push("server " + meta.serverMs + " ms");
    parts.push("round-trip " + meta.totalMs + " ms");
    $("apiInfo").textContent = parts.join(" · ");
  }

  // --------------------------------------------------------------------- auth
  function showAuthError(msg) {
    const box = $("authError");
    box.textContent = msg || "";
    box.classList.toggle("hidden", !msg);
  }

  function switchTab(which) {
    const login = which === "login";
    $("tabLogin").classList.toggle("tab-active", login);
    $("tabRegister").classList.toggle("tab-active", !login);
    $("loginForm").classList.toggle("hidden", !login);
    $("registerForm").classList.toggle("hidden", login);
    showAuthError("");
  }

  async function onLogin(e) {
    e.preventDefault();
    const f = e.target;
    const btn = f.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      const { data } = await api("auth/login", { method: "POST", auth: false,
        body: { email: f.email.value, password: f.password.value } });
      f.reset();
      startSession(data.token);
    } catch (err) { showAuthError(err.message); }
    finally { btn.disabled = false; }
  }

  async function onRegister(e) {
    e.preventDefault();
    const f = e.target;
    if (f.password.value !== f.confirm.value) return showAuthError("Passwords do not match.");
    const btn = f.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      const { data } = await api("auth/register", { method: "POST", auth: false,
        body: { name: f.name.value, email: f.email.value, password: f.password.value } });
      f.reset();
      startSession(data.token);
      toast("Account created. Welcome!");
    } catch (err) { showAuthError(err.message); }
    finally { btn.disabled = false; }
  }

  function startOAuth(provider) {
    const nonce = crypto.getRandomValues(new Uint32Array(4)).join("-");
    try { sessionStorage.setItem(NONCE_KEY, nonce); } catch (e) { /* ignore */ }
    window.location.href = API + "/api/auth/" + provider + "/login?nonce=" + encodeURIComponent(nonce);
  }

  async function loadProviders() {
    let enabled = [];
    try { enabled = (await api("auth/providers", { auth: false })).data.providers || []; } catch (e) { /* ignore */ }
    const missing = [];
    document.querySelectorAll(".oauth-btn").forEach((b) => {
      const ok = enabled.includes(b.dataset.provider);
      b.disabled = !ok;
      b.title = ok ? "" : "Not configured on the server";
      if (!ok) missing.push(cap(b.dataset.provider));
    });
    const note = $("oauthNote");
    note.textContent = missing.length ? missing.join(" and ") + " login needs client credentials in the Function App settings." : "";
    note.classList.toggle("hidden", !missing.length);
  }

  /** Handles the redirect back from /api/auth/{provider}/callback (#token=..&nonce=..). */
  function consumeOAuthRedirect() {
    if (!location.hash || location.hash.length < 2) return;
    const params = new URLSearchParams(location.hash.slice(1));
    history.replaceState(null, "", location.pathname + location.search);
    if (params.get("error")) { showAuthError("Third-party login failed: " + params.get("error").replace(/_/g, " ")); return; }
    const t = params.get("token");
    if (!t) return;
    let expected = null;
    try { expected = sessionStorage.getItem(NONCE_KEY); sessionStorage.removeItem(NONCE_KEY); } catch (e) { /* ignore */ }
    if (!expected || expected !== params.get("nonce")) { showAuthError("Login could not be verified. Please try again."); return; }
    setToken(t);
  }

  function startSession(t) {
    setToken(t);
    boot();
  }

  function logout(message) {
    setToken(null);
    Object.values(charts).forEach((c) => c.destroy());
    Object.keys(charts).forEach((k) => delete charts[k]);
    $("dashboardView").classList.add("hidden");
    $("userBox").classList.add("hidden");
    $("authView").classList.remove("hidden");
    switchTab("login");
    if (message) showAuthError(message);
    loadProviders();
  }

  // ---------------------------------------------------------------- dashboard
  function renderSummary(ins) {
    const s = ins.summary;
    const items = [["Recipes", fmt(s.total_recipes, 0)], ["Diet types", s.diet_types],
      ["Cuisines", s.cuisines], ["Avg calories / recipe", fmt(s.avg_calories, 0)]];
    $("summary").innerHTML = items.map(([k, v]) => `<div class="stat"><div class="v">${esc(v)}</div><div class="k">${esc(k)}</div></div>`).join("");
    $("versionInfo").textContent = "Data version " + String(ins.version).slice(0, 12) + " · computed " + new Date(ins.computed_at).toLocaleString();
  }

  function makeChart(id, config) {
    if (charts[id]) charts[id].destroy();
    charts[id] = new Chart($(id), config);
  }

  function renderCharts(ins) {
    const labels = ins.bar.labels.map(cap);
    makeChart("barChart", {
      type: "bar",
      data: { labels, datasets: [
        { label: "Protein", data: ins.bar.protein, backgroundColor: COLORS[0] },
        { label: "Carbs", data: ins.bar.carbs, backgroundColor: COLORS[1] },
        { label: "Fat", data: ins.bar.fat, backgroundColor: COLORS[2] }] },
      options: { maintainAspectRatio: false, plugins: { legend: { labels: { boxWidth: 10 } } }, scales: { y: { title: { display: true, text: "grams" } } } },
    });

    const byDiet = {};
    ins.scatter.forEach((p) => (byDiet[p.diet] = byDiet[p.diet] || []).push(p));
    makeChart("scatterPlot", {
      type: "scatter",
      data: { datasets: Object.keys(byDiet).sort().map((d, i) => ({ label: cap(d), data: byDiet[d], pointRadius: 2.5, backgroundColor: COLORS[i % COLORS.length] })) },
      options: { maintainAspectRatio: false, plugins: { legend: { labels: { boxWidth: 8 } },
        tooltip: { callbacks: { label: (c) => `${c.raw.name}: ${c.raw.x}g protein, ${c.raw.y}g carbs` } } },
        scales: { x: { title: { display: true, text: "Protein (g)" } }, y: { title: { display: true, text: "Carbs (g)" } } } },
    });

    makeChart("pieChart", {
      type: "pie",
      data: { labels, datasets: [{ data: ins.pie.counts, backgroundColor: COLORS }] },
      options: { maintainAspectRatio: false, plugins: { legend: { position: "right", labels: { boxWidth: 10 } } } },
    });

    renderHeatmap(ins.heatmap);
  }

  function heatColor(v) {
    // -1 → blue, 0 → white, 1 → red
    const a = Math.min(1, Math.abs(v));
    const [r, g, b] = v >= 0 ? [220, 38, 38] : [37, 99, 235];
    const mix = (c) => Math.round(255 + (c - 255) * a);
    return `rgb(${mix(r)},${mix(g)},${mix(b)})`;
  }

  function renderHeatmap(h) {
    const n = h.labels.length;
    const el = $("heatmap");
    el.style.gridTemplateColumns = `4.5rem repeat(${n}, 1fr)`;
    let html = "<div></div>" + h.labels.map((l) => `<div class="lbl">${esc(l)}</div>`).join("");
    h.matrix.forEach((row, i) => {
      html += `<div class="lbl">${esc(h.labels[i])}</div>`;
      row.forEach((v, j) => {
        html += `<div class="cell" style="background:${heatColor(v)};color:${Math.abs(v) > 0.6 ? "#fff" : "#111"}" title="${esc(h.labels[i])} vs ${esc(h.labels[j])}: ${v}">${Number(v).toFixed(2)}</div>`;
      });
    });
    el.innerHTML = html;
  }

  async function loadInsights(showInfo) {
    try {
      const { data, meta } = await api("insights");
      fillSelect($("dietSelect"), data.diets, "All Diet Types");
      fillSelect($("cuisineSelect"), data.cuisines, "All Cuisines");
      renderSummary(data);
      if (window.Chart) renderCharts(data);
      else { renderHeatmap(data.heatmap); toast("Chart library could not be loaded (check your network)."); }
      if (showInfo) showApiInfo("GET /api/insights", meta);
    } catch (err) {
      $("summary").innerHTML = `<div class="stat col-span-2 lg:col-span-4 text-red-700">${esc(err.message)}</div>`;
      if (showInfo) toast(err.message);
    }
  }

  function fillSelect(sel, values, allLabel) {
    const current = sel.value;
    sel.innerHTML = `<option value="all">${esc(allLabel)}</option>` + values.map((v) => `<option value="${esc(v)}">${esc(cap(v))}</option>`).join("");
    if ([...sel.options].some((o) => o.value === current)) sel.value = current;
  }

  // ------------------------------------------------- recipes + pagination
  async function loadRecipes(page, showInfo) {
    state.page = page || 1;
    const params = new URLSearchParams({
      q: $("searchInput").value.trim(), diet: $("dietSelect").value, cuisine: $("cuisineSelect").value,
      sort: $("sortSelect").value, page_size: $("pageSizeSelect").value, page: state.page,
    });
    const tbody = $("recipeRows");
    tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-gray-500">Loading…</td></tr>`;
    try {
      const { data, meta } = await api("recipes?" + params.toString());
      state.page = data.page;
      if (!data.items.length) {
        tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-gray-500">No recipes match your search.</td></tr>`;
      } else {
        tbody.innerHTML = data.items.map((r) => `<tr class="border-t hover:bg-gray-50">
          <td class="p-3">${esc(r.recipe_name)}</td><td class="p-3">${esc(cap(r.diet_type))}</td><td class="p-3">${esc(cap(r.cuisine_type))}</td>
          <td class="p-3 text-right">${fmt(r.protein)}</td><td class="p-3 text-right">${fmt(r.carbs)}</td>
          <td class="p-3 text-right">${fmt(r.fat)}</td><td class="p-3 text-right">${fmt(r.calories, 0)}</td></tr>`).join("");
      }
      const from = data.total ? (data.page - 1) * data.page_size + 1 : 0;
      const to = Math.min(data.total, data.page * data.page_size);
      $("resultInfo").textContent = `Showing ${from}–${to} of ${data.total.toLocaleString()} recipes · page ${data.page} of ${data.total_pages}`;
      renderPagination(data);
      if (showInfo) showApiInfo("GET /api/recipes", meta);
    } catch (err) {
      tbody.innerHTML = `<tr><td colspan="7" class="p-4 text-center text-red-700">${esc(err.message)}</td></tr>`;
    }
  }

  function pageList(current, total) {
    const pages = new Set([1, total, current, current - 1, current + 1, current - 2, current + 2]);
    const sorted = [...pages].filter((p) => p >= 1 && p <= total).sort((a, b) => a - b);
    const out = [];
    sorted.forEach((p, i) => { if (i && p - sorted[i - 1] > 1) out.push("…"); out.push(p); });
    return out;
  }

  function renderPagination(data) {
    const nav = $("pagination");
    const btn = (label, page, { disabled = false, active = false } = {}) =>
      `<button class="page-btn${active ? " active" : ""}" data-page="${page}" ${disabled ? "disabled" : ""} ${active ? 'aria-current="page"' : ""}>${label}</button>`;
    let html = btn("Previous", data.page - 1, { disabled: !data.has_prev });
    pageList(data.page, data.total_pages).forEach((p) => {
      html += p === "…" ? `<span class="px-2 py-1 text-gray-500">…</span>` : btn(p, p, { active: p === data.page });
    });
    html += btn("Next", data.page + 1, { disabled: !data.has_next });
    nav.innerHTML = html;
  }

  // --------------------------------------------------------------- clusters
  async function loadClusters() {
    try {
      const { data, meta } = await api("clusters");
      showApiInfo("GET /api/clusters", meta);
      $("clusterCards").innerHTML = data.clusters.map((c, i) => {
        const diets = Object.entries(c.diet_breakdown).map(([d, n]) => `${esc(cap(d))}: ${n}`).join(", ");
        return `<div class="bg-white p-4 shadow-lg rounded-lg border-t-4" style="border-color:${COLORS[(i + 4) % COLORS.length]}">
          <h3 class="font-semibold">${esc(c.label)} <span class="text-gray-500 font-normal">(${c.size} recipes)</span></h3>
          <p class="text-sm mt-1">Centroid: <b>${fmt(c.centroid.protein)}</b>g protein · <b>${fmt(c.centroid.carbs)}</b>g carbs · <b>${fmt(c.centroid.fat)}</b>g fat</p>
          <p class="text-xs text-gray-600 mt-2">${diets}</p>
          <p class="text-xs text-gray-500 mt-2">e.g. ${c.examples.slice(0, 3).map(esc).join("; ")}</p></div>`;
      }).join("");
    } catch (err) { toast(err.message); }
  }

  // ------------------------------------------------------ status + security
  async function loadStatus() {
    try {
      const { data } = await api("status");
      const d = data.dataset;
      const stats = [["Times processed", d.processed_count ?? 0], ["Duplicate triggers skipped", d.skipped_count ?? 0],
        ["Rows (raw → clean)", `${fmt(d.rows_raw, 0)} → ${fmt(d.rows_clean, 0)}`],
        ["Memory cache hits / misses", `${data.memory_cache.hits} / ${data.memory_cache.misses}`]];
      $("processingStats").innerHTML = stats.map(([k, v]) => `<div class="bg-gray-50 rounded p-3"><div class="text-lg font-semibold">${esc(v)}</div><div class="text-xs text-gray-500">${esc(k)}</div></div>`).join("");
      $("runRows").innerHTML = data.runs.map((r) => `<tr class="border-t">
        <td class="p-2 whitespace-nowrap">${esc(new Date(r.at).toLocaleString())}</td>
        <td class="p-2"><span class="badge badge-${esc(r.action)}">${esc(r.action)}</span></td>
        <td class="p-2 font-mono">${esc(r.version)}</td>
        <td class="p-2">${r.rows_raw != null ? `${fmt(r.rows_raw, 0)} → ${fmt(r.rows_clean, 0)}` : esc(r.reason || "")}</td>
        <td class="p-2">${r.clean_ms != null ? `${r.clean_ms} / ${r.calc_ms}` : "–"}</td>
        <td class="p-2 text-xs">${esc(r.source)}</td></tr>`).join("") || `<tr><td colspan="6" class="p-2 text-gray-500">No runs yet.</td></tr>`;

      const s = data.security;
      const rows = [["Database encryption", s.database_encryption], ["Passwords", s.password_storage],
        ["Personal data", s.pii_encryption], ["Sessions", s.session], ["Transport", s.transport],
        ["Third-party login", s.oauth_providers.length ? s.oauth_providers.map(cap).join(", ") : "Not configured"]];
      $("securityList").innerHTML = rows.map(([k, v]) => `<div><dt class="inline font-semibold text-gray-700">${esc(k)}:</dt> <dd class="inline text-green-700">${esc(v)}</dd></div>`).join("");
    } catch (err) { /* status is informational */ }
  }

  // ------------------------------------------------------------------- boot
  async function boot() {
    if (!token()) return logout();
    try {
      const { data } = await api("auth/me");
      $("userName").textContent = data.user.name;
      $("userAvatar").textContent = (data.user.name || "?").trim().charAt(0).toUpperCase();
      $("userProvider").textContent = data.provider === "password" ? "Email login" : cap(data.provider) + " login";
    } catch (err) { return; /* api() already logged out on 401 */ }
    $("authView").classList.add("hidden");
    $("dashboardView").classList.remove("hidden");
    $("userBox").classList.remove("hidden");
    $("userBox").classList.add("flex");
    await loadInsights(false);
    loadRecipes(1, false);
    loadStatus();
  }

  function wire() {
    $("tabLogin").addEventListener("click", () => switchTab("login"));
    $("tabRegister").addEventListener("click", () => switchTab("register"));
    $("loginForm").addEventListener("submit", onLogin);
    $("registerForm").addEventListener("submit", onRegister);
    document.querySelectorAll(".oauth-btn").forEach((b) => b.addEventListener("click", () => startOAuth(b.dataset.provider)));
    $("logoutBtn").addEventListener("click", () => { logout(); toast("You have been logged out."); });

    $("filterForm").addEventListener("submit", (e) => { e.preventDefault(); loadRecipes(1, true); });
    ["dietSelect", "cuisineSelect", "sortSelect", "pageSizeSelect"].forEach((id) => $(id).addEventListener("change", () => loadRecipes(1, true)));
    let debounce;
    $("searchInput").addEventListener("input", () => { clearTimeout(debounce); debounce = setTimeout(() => loadRecipes(1, true), 350); });
    $("resetFilters").addEventListener("click", () => { $("filterForm").reset(); loadRecipes(1, true); });
    $("pagination").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-page]");
      if (b && !b.disabled) loadRecipes(Number(b.dataset.page), true);
    });

    $("btnInsights").addEventListener("click", async () => { await loadInsights(true); loadStatus(); });
    $("btnRecipes").addEventListener("click", () => { loadRecipes(state.page, true); $("filterForm").scrollIntoView({ behavior: "smooth" }); });
    $("btnClusters").addEventListener("click", loadClusters);
    $("btnStatus").addEventListener("click", loadStatus);
  }

  wire();
  consumeOAuthRedirect();
  boot();
})();
