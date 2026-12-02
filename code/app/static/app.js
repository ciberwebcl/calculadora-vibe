/* ==========================================================================
   CalcVibe · lógica de interfaz
   Todo cálculo se resuelve en el servidor (FastAPI). El cliente solo arma
   la expresión, la muestra bonita y pinta la respuesta.
   ========================================================================== */

(() => {
  "use strict";

  const API = "/api/v1";
  const state = {
    expr: "",
    angle: "deg",
    ans: 0,
    justEvaluated: false,
    busy: false,
    lastError: null,
  };

  const $ = (sel) => document.querySelector(sel);
  const el = {
    expression: $("#expression"),
    result: $("#result"),
    preview: $("#preview"),
    display: $("#display"),
    error: $("#displayError"),
    modeTag: $("#modeTag"),
    sciPad: $("#sciPad"),
    sciToggle: $("#sciToggle"),
    copyBtn: $("#copyBtn"),
    history: $("#history"),
    clearHistory: $("#clearHistory"),
    toast: $("#toast"),
    status: $("#apiStatus"),
    statusText: $("#apiStatusText"),
    latency: $("#latency"),
    payload: $("#payload"),
    requestLog: $("#requestLog"),
    pipelineHost: $("#pipelineHost"),
    pipelineDomain: $("#pipelineDomain"),
    pipelineDot: $("#pipelineDot"),
  };

  /* ------------------------------------------------------------------ */
  /* Formato                                                            */
  /* ------------------------------------------------------------------ */

  const PRETTY = [
    ["factorial(", "fact("],
    ["sqrt(", "√("],
    ["asin(", "sen⁻¹("],
    ["acos(", "cos⁻¹("],
    ["atan(", "tan⁻¹("],
    ["sin(", "sen("],
    ["cos(", "cos("],
    ["tan(", "tan("],
    ["ans", "ANS"],
    ["pi", "π"],
    ["/100", "%"],
    ["/", "÷"],
    ["*", "×"],
    ["-", "−"],
  ];

  const MULTI_TOKENS = [
    "factorial(", "sqrt(", "asin(", "acos(", "atan(",
    "sin(", "cos(", "tan(", "log2(", "log(", "exp(", "ln(",
    "ans", "pi", "^2",
  ];

  function pretty(expr) {
    if (!expr) return "0";
    let out = expr;
    for (const [from, to] of PRETTY) out = out.split(from).join(to);
    return out;
  }

  function tokenizeTail(expr) {
    for (const token of MULTI_TOKENS) {
      if (expr.endsWith(token)) return token;
    }
    return expr.slice(-1);
  }

  /* ------------------------------------------------------------------ */
  /* Panel de API                                                       */
  /* ------------------------------------------------------------------ */

  function logRequest(method, path, status, body) {
    el.requestLog.querySelector(".method").textContent = method;
    el.requestLog.querySelector(".method").dataset.method = method;
    el.requestLog.querySelector(".path").textContent = path;
    const code = el.requestLog.querySelector(".code");
    code.textContent = status || "—";
    code.dataset.code = String(status || "");
    if (!body) {
      el.payload.textContent = "";
      return;
    }
    const keys = ["expression", "result_text", "angle", "elapsed_ms", "status", "version", "uptime_seconds", "evaluations", "code", "message"];
    const compact = {};
    for (const key of keys) if (key in body) compact[key] = body[key];
    el.payload.textContent = JSON.stringify(Object.keys(compact).length ? compact : body, null, 2).slice(0, 400);
  }

  async function request(method, path, payload) {
    const started = performance.now();
    let res, data;
    try {
      res = await fetch(API + path, {
        method,
        headers: payload ? { "Content-Type": "application/json" } : undefined,
        body: payload ? JSON.stringify(payload) : undefined,
      });
    } catch (err) {
      logRequest(method, path, 0, { error: "sin conexión con la API" });
      throw new Error("No puedo contactar la API. Revisa tu conexión.");
    }
    const ms = Math.round(performance.now() - started);
    el.latency.textContent = `${ms} ms`;
    try {
      data = await res.json();
    } catch {
      data = null;
    }
    logRequest(method, path, res.status, data);
    if (!res.ok) {
      const detail = data && data.detail;
      const message = typeof detail === "string" ? detail : detail && detail.message;
      throw new Error(message || "La API rechazó la operación.");
    }
    return data;
  }

  /* ------------------------------------------------------------------ */
  /* Pintado                                                            */
  /* ------------------------------------------------------------------ */

  function render() {
    el.expression.innerHTML = "";
    el.expression.appendChild(document.createTextNode(pretty(state.expr) || "0"));
    if (!state.justEvaluated && !state.lastError) {
      const caret = document.createElement("span");
      caret.className = "caret";
      el.expression.appendChild(caret);
    }
    el.modeTag.textContent = state.angle.toUpperCase();
  }

  function showLoading() {
    el.result.classList.add("is-live");
    el.result.classList.remove("is-error");
    el.result.textContent = "…";
    el.copyBtn.hidden = false;
  }

  function showResult(text, { live = false } = {}) {
    el.result.textContent = text;
    el.result.classList.toggle("is-live", live);
    el.result.classList.remove("is-error");
    el.copyBtn.hidden = false;
    el.error.hidden = true;
    state.lastError = null;
    render();
  }

  function showError(message) {
    state.lastError = message;
    el.result.textContent = "Error";
    el.result.classList.add("is-error");
    el.result.classList.remove("is-live");
    el.copyBtn.hidden = true;
    el.error.textContent = message;
    el.error.hidden = false;
    el.preview.textContent = "";
    render();
  }

  function toast(message) {
    el.toast.textContent = message;
    el.toast.classList.add("is-on");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => el.toast.classList.remove("is-on"), 1600);
  }

  /* ------------------------------------------------------------------ */
  /* Expresión                                                          */
  /* ------------------------------------------------------------------ */

  const OPERATORS = new Set(["+", "-", "*", "/", "%", "^"]);

  function insert(token) {
    if (state.lastError) {
      state.expr = "";
      state.lastError = null;
      el.result.textContent = "0";
      el.result.classList.remove("is-error", "is-live");
    }
    if (state.justEvaluated) {
      if (token === "^" || token === "^2" || OPERATORS.has(token)) {
        state.expr = String(state.ans);
      } else {
        state.expr = "";
      }
      state.justEvaluated = false;
    }

    const last = state.expr.slice(-1);
    const isDigit = /[0-9]/.test(token);

    // un operador no puede seguir a otro: se reemplaza
    if ((OPERATORS.has(token) || token === "^2") && (OPERATORS.has(last) || last === "(")) {
      state.expr = state.expr.replace(/[+\-*/%^]+$/, "");
    }

    // un punto decimal por número
    if (token === ".") {
      const tail = state.expr.match(/[0-9.]*$/)[0];
      if (tail.includes(".")) return;
      if (!tail) token = "0.";
    }

    // el cero inicial no se repite
    if (isDigit && /(^|[+\-*/%^(])0$/.test(state.expr) && token !== ".") {
      state.expr = state.expr.slice(0, -1);
    }

    // tras un ")" un número necesita operador
    if (isDigit && last === ")") state.expr += "*";

    state.expr += token;
    afterChange();
  }

  function backspace() {
    if (state.lastError) {
      clearAll();
      return;
    }
    if (state.justEvaluated) {
      state.expr = String(state.ans);
      state.justEvaluated = false;
    }
    if (!state.expr) return;
    state.expr = state.expr.slice(0, -tokenizeTail(state.expr).length);
    afterChange();
  }

  function clearAll() {
    state.expr = "";
    state.ans = 0;
    state.justEvaluated = false;
    state.lastError = null;
    el.result.textContent = "0";
    el.result.classList.remove("is-error", "is-live");
    el.preview.textContent = "";
    el.error.hidden = true;
    render();
  }

  function negate() {
    if (state.justEvaluated) {
      state.expr = String(state.ans);
      state.justEvaluated = false;
    }
    if (!state.expr) {
      state.expr = "-";
      afterChange();
      return;
    }
    const match = state.expr.match(/(\d*\.?\d+)$/);
    if (match) {
      const start = state.expr.length - match[1].length;
      const before = state.expr.slice(0, start);
      if (before.endsWith("-") && !before.endsWith("*-") && !before.endsWith("/-")) {
        state.expr = before.slice(0, -1) + match[1];
      } else {
        state.expr = before + "-" + match[1];
      }
    } else {
      state.expr = state.expr.startsWith("-(") ? state.expr.slice(2, -1) : `-(${state.expr})`;
    }
    afterChange();
  }

  /* ------------------------------------------------------------------ */
  /* Evaluación                                                         */
  /* ------------------------------------------------------------------ */

  function balanced(expr) {
    let depth = 0;
    for (const ch of expr) {
      if (ch === "(") depth++;
      if (ch === ")") depth--;
      if (depth < 0) return expr;
    }
    return expr + ")".repeat(depth);
  }

  let previewTimer = null;
  function afterChange() {
    render();
    el.error.hidden = true;
    state.lastError = null;
    el.result.classList.remove("is-error");
    if (!state.expr) {
      el.result.textContent = "0";
      el.preview.textContent = "";
      return;
    }
    clearTimeout(previewTimer);
    el.preview.textContent = "";
    previewTimer = setTimeout(preview, 320);
  }

  async function preview() {
    const expr = balanced(state.expr);
    if (!expr || /[+\-*/%^(]$/.test(expr)) return;
    try {
      const data = await request("POST", "/evaluate", { expression: expr, angle: state.angle, ans: state.ans });
      if (state.expr && !state.justEvaluated) {
        el.preview.innerHTML = "";
        el.preview.append("= ");
        const strong = document.createElement("strong");
        strong.textContent = data.result_text;
        el.preview.appendChild(strong);
      }
    } catch {
      el.preview.textContent = "";
    }
  }

  async function equals() {
    if (state.busy) return;
    if (!state.expr) return;
    const expr = balanced(state.expr);
    state.busy = true;
    showLoading();
    try {
      const data = await request("POST", "/evaluate", { expression: expr, angle: state.angle, ans: state.ans });
      state.ans = data.result;
      state.expr = expr;
      state.justEvaluated = true;
      el.preview.textContent = "";
      showResult(data.result_text);
      el.expression.innerHTML = "";
      el.expression.appendChild(document.createTextNode(pretty(data.expression)));
      pushHistory({ raw: expr, expression: pretty(data.expression), result_text: data.result_text, angle: data.angle });
    } catch (err) {
      showError(err.message);
    } finally {
      state.busy = false;
    }
  }

  /* ------------------------------------------------------------------ */
  /* Historial                                                          */
  /* ------------------------------------------------------------------ */

  const historyItems = [];

  function pushHistory(item) {
    historyItems.unshift(item);
    if (historyItems.length > 30) historyItems.pop();
    renderHistory();
  }

  function renderHistory() {
    el.history.innerHTML = "";
    if (!historyItems.length) {
      const li = document.createElement("li");
      li.className = "empty";
      li.textContent = "Tus operaciones aparecerán aquí.";
      el.history.appendChild(li);
      return;
    }
    for (const item of historyItems) {
      const li = document.createElement("li");
      const expr = document.createElement("span");
      expr.className = "h-expr";
      expr.textContent = item.expression;
      const res = document.createElement("span");
      res.className = "h-res";
      res.textContent = "= " + item.result_text;
      li.append(expr, res);
      li.title = "Reutilizar esta operación";
      li.addEventListener("click", () => {
        state.expr = item.raw;
        state.justEvaluated = false;
        afterChange();
      });
      el.history.appendChild(li);
    }
  }

  async function loadHistory() {
    try {
      const items = await request("GET", "/history?limit=20");
      historyItems.length = 0;
      for (const item of items) {
        historyItems.push({
          raw: item.expression,
          expression: pretty(item.expression),
          result_text: item.result_text,
          angle: item.angle,
        });
      }
      renderHistory();
    } catch {
      renderHistory();
    }
  }

  async function clearHistory() {
    try {
      await request("DELETE", "/history");
    } catch {
      /* el historial local se limpia igual */
    }
    historyItems.length = 0;
    renderHistory();
    toast("Historial vaciado");
  }

  /* ------------------------------------------------------------------ */
  /* Salud de la API                                                    */
  /* ------------------------------------------------------------------ */

  async function ping() {
    el.status.dataset.state = "waiting";
    el.statusText.textContent = "Conectando API…";
    const started = performance.now();
    try {
      const res = await fetch(API + "/health", { cache: "no-store" });
      if (!res.ok) throw new Error("bad status");
      const data = await res.json();
      const ms = Math.round(performance.now() - started);
      el.status.dataset.state = "ok";
      el.statusText.textContent = "API en línea";
      el.latency.textContent = `${ms} ms`;
      logRequest("GET", "/api/v1/health", 200, {
        status: data.status,
        version: data.version,
        uptime_seconds: data.uptime_seconds,
        evaluations: data.evaluations,
      });
    } catch {
      el.status.dataset.state = "down";
      el.statusText.textContent = "API sin conexión";
    }
  }

  /* ------------------------------------------------------------------ */
  /* Eventos                                                            */
  /* ------------------------------------------------------------------ */

  document.querySelectorAll("[data-token]").forEach((btn) => {
    btn.addEventListener("click", () => insert(btn.dataset.token));
  });

  document.querySelectorAll("[data-action]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const action = btn.dataset.action;
      if (action === "clear") clearAll();
      if (action === "backspace") backspace();
      if (action === "equals") equals();
      if (action === "negate") negate();
    });
  });

  document.querySelectorAll(".seg-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.angle = btn.dataset.angle;
      document.querySelectorAll(".seg-btn").forEach((b) => b.classList.toggle("is-active", b === btn));
      render();
      if (state.expr) preview();
      toast(`Modo ${state.angle.toUpperCase()}`);
    });
  });

  el.sciToggle.addEventListener("click", () => {
    const hidden = !el.sciPad.hidden;
    el.sciPad.hidden = hidden;
    el.sciToggle.setAttribute("aria-pressed", String(!hidden));
  });

  el.copyBtn.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(el.result.textContent);
      toast("Resultado copiado");
    } catch {
      toast("No pude copiar");
    }
  });

  el.result.addEventListener("click", () => el.copyBtn.click());
  el.clearHistory.addEventListener("click", clearHistory);

  document.addEventListener("keydown", (event) => {
    const key = event.key;
    if (event.ctrlKey || event.metaKey || event.altKey) return;
    if (key >= "0" && key <= "9") { event.preventDefault(); insert(key); return; }
    const map = { "+": "+", "-": "-", "*": "*", "x": "*", "X": "*", "/": "/", "%": "%", "^": "^", "(": "(", ")": ")", ".": ".", ",": "." };
    if (map[key]) { event.preventDefault(); insert(map[key]); return; }
    if (key === "Enter" || key === "=") { event.preventDefault(); equals(); return; }
    if (key === "Backspace") { event.preventDefault(); backspace(); return; }
    if (key === "Escape" || key === "Delete") { event.preventDefault(); clearAll(); return; }
    if (key.toLowerCase() === "p") { event.preventDefault(); insert("pi"); }
  });

  document.querySelectorAll(".key").forEach((btn) => {
    btn.addEventListener("pointerdown", () => btn.classList.add("is-pressed"));
    btn.addEventListener("pointerup", () => btn.classList.remove("is-pressed"));
    btn.addEventListener("pointerleave", () => btn.classList.remove("is-pressed"));
  });

  /* ------------------------------------------------------------------ */
  /* Arranque                                                           */
  /* ------------------------------------------------------------------ */

  render();
  ping();
  loadHistory();
  setInterval(ping, 45000);

  // estado del dominio según dónde se esté sirviendo la app
  const host = location.hostname;
  el.pipelineHost.textContent = host;
  if (host === "calculadora.ciberweb.cloud") {
    el.pipelineDot.classList.remove("wait");
    el.pipelineDot.classList.add("ok");
    el.pipelineDot.setAttribute("aria-label", "activo");
    el.pipelineDomain.textContent = "activo · TLS";
  } else {
    el.pipelineDomain.textContent = "pendiente de DNS";
  }
})();
