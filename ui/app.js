"use strict";
/* CivilsPrep.ai front end. All calls go to Python in-process via window.pywebview.api. */

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
let api = null;
let state = { settings: {}, docs: [], models: [] };

// ---------- safe rendering ----------
function esc(t) {
  return String(t ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
/** Very small markdown: headings, bullets, bold, citations. Input is escaped first. */
function md(text, scope) {
  const lines = esc(text).split(/\n/);
  let html = "", inList = false;
  for (let line of lines) {
    line = line.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>")
               .replace(/\[(\d{1,2})\]/g, `<span class="cite" data-scope="${scope || ""}" data-n="$1">$1</span>`);
    const bullet = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)/);
    const head = line.match(/^#{1,4}\s+(.*)/);
    if (bullet) { if (!inList) { html += "<ul>"; inList = true; } html += `<li>${bullet[1]}</li>`; continue; }
    if (inList) { html += "</ul>"; inList = false; }
    if (head) html += `<h2>${head[1]}</h2>`;
    else if (line.trim()) html += `<p>${line}</p>`;
  }
  if (inList) html += "</ul>";
  return html;
}
function sourcesHtml(sources, scope) {
  if (!sources || !sources.length) return "";
  return `<h2>Sources</h2><div class="sources">` + sources.map(s => `
    <div class="source" id="${scope}-src-${s.n}">
      <b data-doc="${s.doc_id}">[${s.n}] ${esc(s.doc_name)}${s.page ? `, p. ${s.page}` : ""}${s.heading ? ` · ${esc(s.heading)}` : ""}</b>
      <div class="muted">${esc(s.snippet)}…</div>
    </div>`).join("") + "</div>";
}
function toast(msg, isError = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = isError ? "error" : "";
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), isError ? 7000 : 3500);
}
function setProgress(el, message, frac) {
  el.classList.remove("hidden");
  el.classList.toggle("indeterminate", frac == null);
  $(".bar", el).style.width = frac == null ? "" : `${Math.round(frac * 100)}%`;
  $("span", el).textContent = message || "Working…";
}

// ---------- background tasks ----------
async function runTask(start, { button, progress } = {}) {
  if (button) button.disabled = true;
  try {
    const { task_id } = await start();
    while (true) {
      await new Promise(r => setTimeout(r, 600));
      const t = await api.task(task_id);
      if (progress) setProgress(progress, t.message, t.progress);
      if (t.status === "done") return t.result;
      if (t.status === "error") throw new Error(t.error || "Something went wrong");
    }
  } finally {
    if (button) button.disabled = false;
    if (progress) progress.classList.add("hidden");
  }
}
function thinking(el, msg) { el.innerHTML = `<div class="card muted">⏳ ${esc(msg)}</div>`; }

// ---------- navigation ----------
function showTab(name) {
  $$("nav button").forEach(b => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach(t => t.classList.toggle("active", t.id === `tab-${name}`));
}

// ---------- status & settings ----------
const P = () => state.providers[$("#set-provider").value] || {};
const LOCAL_URL = /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])([:/]|$)/;
function isCloud(provider, base) {
  if (provider === "openai_compatible") return !LOCAL_URL.test(base || "");
  return !!(state.providers[provider] || {}).cloud;
}
async function refreshStatus() {
  const s = await api.status();
  state.ollamaModels = s.ollama_models || [];
  const el = $("#status");
  if (!s.ok) { el.className = "status bad"; el.textContent = s.problems[0]; }
  else if (s.online) { el.className = "status online"; el.textContent = `Online · ${s.label.replace(" (online)", "")} · ${state.settings.chat_model}`; }
  else { el.className = "status ok"; el.textContent = `Ready offline · ${state.settings.chat_model}`; }
  $("#privacy").textContent = s.online
    ? "☁ Online mode: questions and matching passages go to the provider you chose."
    : "🔒 100% offline. Your documents never leave this computer.";
  renderInstalled();
}
function chip(name, active, attr = "data-model") {
  return `<button class="chip${active ? " active" : ""}" ${attr}="${esc(name)}">${esc(name)}</button>`;
}
function renderInstalled() {
  const list = state.ollamaModels || [];
  $("#installed-list").innerHTML = list.length
    ? list.map(m => chip(m, m === $("#set-chat").value)).join("")
    : '<span class="muted">None yet. Install Ollama, then download a model below.</span>';
  const installed = n => list.some(m => m === n || m === `${n}:latest`);
  $("#model-list").innerHTML = (state.recommended || []).map(m => `
    <div class="model"><b class="grow">${esc(m.name)}</b><span class="pill">${esc(m.ram)} RAM</span>
      <span class="muted">${esc(m.note)}</span>
      ${installed(m.name) ? '<span class="pill ok">installed</span>' : `<button class="link" data-pick="${esc(m.name)}">Choose</button>`}
    </div>`).join("");
}
function onProviderChange(fromUser) {
  const id = $("#set-provider").value, p = P();
  const base = $("#set-base").value;
  const cloud = isCloud(id, base);
  $("#cloud-box").classList.toggle("hidden", !cloud);
  $("#offline-note").classList.toggle("hidden", cloud);
  $("#cloud-name").textContent = id === "openai_compatible" ? base : p.label.replace(" (online)", "");
  $("#custom-box").classList.toggle("hidden", id !== "openai_compatible");
  $("#key-box").classList.toggle("hidden", !(p.needs_key || id === "openai_compatible"));
  $("#btn-key-get").classList.toggle("hidden", !p.key_url);
  $("#key-state").textContent = state.keys[id] ? "key saved" : "no key";
  $("#key-state").className = state.keys[id] ? "pill ok" : "pill";
  const ollama = id === "ollama";
  $("#installed-box").classList.toggle("hidden", !ollama);
  $("#curated-box").classList.toggle("hidden", !ollama);
  $("#btn-pull").classList.toggle("hidden", !ollama);
  $("#remote-box").classList.add("hidden");
  $("#model-options").innerHTML = (p.suggested || []).map(m => `<option value="${esc(m)}">`).join("");
  if (fromUser) $("#set-chat").value = (p.suggested || [])[0] || (ollama ? "llama3.2:3b" : "");
}
function onEmbedProviderChange(fromUser) {
  const id = $("#set-embed-provider").value, p = state.providers[id] || {};
  const sugg = id === "ollama" ? state.embedModels.map(m => m.name) : (p.embed_suggested || []);
  $("#embed-options").innerHTML = sugg.map(m => `<option value="${esc(m)}">`).join("");
  $("#btn-pull-embed").classList.toggle("hidden", id !== "ollama");
  if (fromUser) $("#set-embed").value = sugg[0] || "";
}
function fillSettings() {
  const s = state.settings;
  $("#set-provider").innerHTML = Object.entries(state.providers)
    .map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("");
  $("#set-embed-provider").innerHTML = Object.entries(state.providers).filter(([, v]) => v.embed)
    .map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("");
  $("#set-provider").value = s.provider;
  $("#set-embed-provider").value = s.embed_provider;
  $("#set-base").value = s.custom_base_url;
  $("#set-consent").checked = s.cloud_consent;
  $("#set-chat").value = s.chat_model;
  $("#set-embed").value = s.embed_model;
  $("#set-cpu").checked = s.cpu_only;
  $("#set-ocr").checked = s.ocr;
  $("#set-hindi").checked = s.ocr_hindi;
  $("#set-topk").value = s.top_k;
  $("#set-ctx").value = String(s.num_ctx);
  $("#set-reranker").innerHTML = '<option value="">Off</option>' + Object.entries(state.rerankers)
    .map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("");
  $("#set-reranker").value = s.reranker;
  $("#set-mq").checked = s.multi_query;
  onRerankerChange();
  $("#folder").textContent = s.study_folder || "Not chosen yet";
  onProviderChange(false);
  onEmbedProviderChange(false);
}
async function saveSettings() {
  const provider = $("#set-provider").value;
  const embedProvider = $("#set-embed-provider").value;
  const base = $("#set-base").value.trim();
  const needsConsent = isCloud(provider, base) || isCloud(embedProvider, base);
  if (needsConsent && !$("#set-consent").checked) {
    toast("Tick 'I understand' to use an online service, or choose Ollama to stay offline.", true);
    return false;
  }
  const res = await api.save_settings({
    provider, embed_provider: embedProvider, custom_base_url: base,
    cloud_consent: $("#set-consent").checked,
    chat_model: $("#set-chat").value.trim(),
    embed_model: $("#set-embed").value.trim(),
    cpu_only: $("#set-cpu").checked,
    ocr: $("#set-ocr").checked,
    ocr_hindi: $("#set-hindi").checked,
    top_k: parseInt($("#set-topk").value, 10) || 6,
    reranker: $("#set-reranker").value,
    multi_query: $("#set-mq").checked,
    num_ctx: parseInt($("#set-ctx").value, 10),
  });
  if (!res.ok) { toast(res.error, true); return false; }
  const embedChanged = res.settings.embed_model !== state.settings.embed_model
    || res.settings.embed_provider !== state.settings.embed_provider;
  state.settings = res.settings;
  toast(embedChanged ? "Saved. You changed the search model: click 'Index my documents' to rebuild." : "Settings saved");
  refreshStatus();
  return true;
}
async function saveKey(remove = false) {
  const id = $("#set-provider").value;
  const key = remove ? "" : $("#set-key").value.trim();
  if (!remove && !key) return toast("Paste your key first.", true);
  const r = await api.set_key(id, key);
  $("#set-key").value = "";
  if (!r.ok) return toast(r.error, true);
  state.keys = r.keys;
  onProviderChange(false);
  toast(remove ? "Key removed" : "Key saved on this computer");
}
async function loadModels() {
  const id = $("#set-provider").value;
  if (id === "ollama") { await refreshStatus(); return toast("Showing the models installed on this PC."); }
  const btn = $("#btn-load-models");
  btn.disabled = true;
  try {
    if (!(await saveSettings())) return;  // the provider must be saved (with consent) before we ask it
    const r = await api.list_models(id);
    if (!r.ok) return toast(r.error, true);
    $("#remote-box").classList.remove("hidden");
    $("#remote-list").innerHTML = r.models.length ? r.models.map(m => chip(m, m === $("#set-chat").value)).join("")
      : '<span class="muted">The provider returned no models.</span>';
    $("#model-options").innerHTML = r.models.map(m => `<option value="${esc(m)}">`).join("");
  } finally { btn.disabled = false; }
}
function onRerankerChange() {
  const r = state.rerankers[$("#set-reranker").value];
  $("#btn-rr").classList.toggle("hidden", !r || r.installed);
  $("#rr-state").textContent = !r ? "off" : r.installed ? "installed" : "not downloaded";
  $("#rr-state").className = r && r.installed ? "pill ok" : "pill";
}
async function downloadReranker() {
  const name = $("#set-reranker").value;
  try {
    await runTask(() => api.download_reranker(name), { button: $("#btn-rr"), progress: $("#pull-progress") });
    state.rerankers[name].installed = true;
    state.settings.reranker = name;
    onRerankerChange();
    toast("Reranker ready. It works offline from now on.");
  } catch (e) { toast(e.message, true); }
}
async function pull(name) {
  if (!name) return;
  try {
    await runTask(() => api.pull_model(name), { progress: $("#pull-progress") });
    toast(`${name} is ready`);
  } catch (e) { toast(e.message, true); }
  refreshStatus();
}

// ---------- library ----------
async function refreshDocs() {
  state.docs = await api.documents();
  $("#doc-count").textContent = `(${state.docs.length})`;
  $("#doc-table tbody").innerHTML = state.docs.length ? state.docs.map(d => `
    <tr><td>${esc(d.name)}</td><td>${d.sections}</td><td>${d.chunks}</td>
    <td><button class="link" data-open="${esc(d.path)}">Open</button></td></tr>`).join("")
    : `<tr><td colspan="4" class="muted">No documents yet. Choose a folder and click "Index my documents".</td></tr>`;
  const opts = state.docs.map(d => `<option value="${d.id}">${esc(d.name)}</option>`).join("");
  $$(".doc-select").forEach(sel => {
    const keepAll = sel.id !== "sum-doc";
    const prev = sel.value;
    sel.innerHTML = (keepAll ? '<option value="">All documents</option>' : "") + opts;
    if ([...sel.options].some(o => o.value === prev)) sel.value = prev;
  });
}
async function index(rebuild = false) {
  if (!state.settings.study_folder) return toast("Choose your study folder first.", true);
  try {
    const r = await runTask(() => api.index(rebuild), { button: $("#btn-index"), progress: $("#index-progress") });
    const failed = r.failed.map(f => `<li>${esc(f.file)}: ${esc(f.reason)}</li>`).join("");
    const skipped = (r.skipped || []).slice(0, 50).map(f => `<li>${esc(f.file)}: ${esc(f.reason)}</li>`).join("");
    $("#index-result").innerHTML = `<div class="card">✅ ${r.added} new or changed, ${r.unchanged} unchanged.
      Library: ${r.documents} documents, ${r.chunks} chunks.
      ${failed ? `<div class="warn">Could not read:</div><ul class="warn">${failed}</ul>
      ` : ""}
      ${skipped ? `<details><summary>${r.skipped.length} file(s) skipped</summary><ul class="muted">${skipped}</ul></details>` : ""}</div>`;
  } catch (e) { toast(e.message, true); }
  refreshDocs();
}

// ---------- ask ----------
async function ask() {
  const q = $("#ask-q").value.trim();
  if (!q) return;
  const out = $("#ask-out");
  thinking(out, "Searching your documents and writing an answer… (on CPU this can take 30-90 seconds)");
  try {
    const docId = $("#ask-doc").value ? parseInt($("#ask-doc").value, 10) : null;
    const r = await runTask(() => api.ask(q, docId), { button: $("#btn-ask") });
    out.innerHTML = `<div class="card"><div class="answer">${md(r.answer, "ask")}</div>
      ${r.warnings.map(w => `<div class="warn">⚠ ${esc(w)}</div>`).join("")}
      ${sourcesHtml(r.sources, "ask")}</div>`;
  } catch (e) { out.innerHTML = ""; toast(e.message, true); }
}

// ---------- summary ----------
async function summarize() {
  const id = $("#sum-doc").value;
  if (!id) return toast("Index a document first.", true);
  const out = $("#sum-out");
  out.innerHTML = "";
  try {
    const r = await runTask(() => api.summarize(parseInt(id, 10), $("#sum-style").value),
      { button: $("#btn-sum"), progress: $("#sum-progress") });
    out.innerHTML = `<div class="card"><h2>${esc(r.document)}</h2><div class="answer">${md(r.summary)}</div>
      <div class="muted">Built from ${r.parts} part(s) of the document.</div>
      <div class="row"><span class="grow"></span><button class="secondary" id="btn-copy-sum">Copy notes</button></div></div>`;
    $("#btn-copy-sum").onclick = () => navigator.clipboard.writeText(r.summary).then(() => toast("Copied"));
  } catch (e) { toast(e.message, true); }
}

// ---------- MCQ ----------
async function mcq() {
  const out = $("#mcq-out");
  thinking(out, "Writing questions from your documents…");
  try {
    const docId = $("#mcq-doc").value ? parseInt($("#mcq-doc").value, 10) : null;
    const r = await runTask(() => api.mcqs($("#mcq-topic").value, docId,
      parseInt($("#mcq-n").value, 10), $("#mcq-level").value), { button: $("#btn-mcq") });
    let answered = 0, correct = 0;
    out.innerHTML = `<div class="card"><div class="row"><h2 class="grow">Quiz</h2><b id="mcq-score">0 / ${r.questions.length}</b></div>` +
      r.questions.map((q, i) => `<div class="mcq" data-i="${i}"><b>Q${i + 1}. ${md(q.question)}</b>
        ${q.options.map((o, j) => `<button class="opt" data-j="${j}">${"ABCD"[j]}. ${esc(o)}</button>`).join("")}
        <div class="why hidden">${md(q.explanation, "mcq")}</div></div>`).join("") +
      sourcesHtml(r.sources, "mcq") + "</div>";
    $$(".mcq", out).forEach(box => {
      const q = r.questions[box.dataset.i];
      $$(".opt", box).forEach(btn => btn.onclick = () => {
        if (box.dataset.done) return;
        box.dataset.done = "1";
        const j = parseInt(btn.dataset.j, 10);
        $$(".opt", box)[q.answer].classList.add("right");
        if (j !== q.answer) btn.classList.add("wrong"); else correct++;
        answered++;
        $(".why", box).classList.remove("hidden");
        $("#mcq-score").textContent = `${correct} / ${r.questions.length}` + (answered === r.questions.length ? " 🎉" : "");
      });
    });
  } catch (e) { out.innerHTML = ""; toast(e.message, true); }
}

// ---------- answer writing ----------
let timer = null, seconds = 0;
function toggleTimer() {
  if (timer) { clearInterval(timer); timer = null; $("#btn-timer").textContent = "Start timer"; return; }
  seconds = 0;
  $("#btn-timer").textContent = "Stop timer";
  timer = setInterval(() => {
    seconds++;
    const m = String(Math.floor(seconds / 60)).padStart(2, "0"), s = String(seconds % 60).padStart(2, "0");
    $("#timer").textContent = `⏱ ${m}:${s}`;
  }, 1000);
}
function countWords() {
  const n = $("#ans-text").value.trim().split(/\s+/).filter(Boolean).length;
  const limit = parseInt($("#ans-words").value, 10);
  $("#ans-count").textContent = `${n} / ${limit} words`;
  $("#ans-count").style.color = n > limit * 1.1 ? "var(--bad)" : "";
}
async function genQuestion() {
  const topic = $("#ans-topic").value.trim();
  if (!topic) return toast("Type a topic first.", true);
  try {
    const r = await runTask(() => api.practice_question(topic, parseInt($("#ans-words").value, 10)), { button: $("#btn-genq") });
    $("#ans-q").value = r.question;
  } catch (e) { toast(e.message, true); }
}
async function evaluate() {
  const q = $("#ans-q").value.trim(), a = $("#ans-text").value.trim();
  if (!q) return toast("Add a question first.", true);
  const out = $("#ans-out");
  thinking(out, "Evaluating your answer like a UPSC examiner…");
  const list = (title, items) => items && items.length ? `<h2>${title}</h2><ul>${items.map(x => `<li>${md(x, "ans").replace(/^<p>|<\/p>$/g, "")}</li>`).join("")}</ul>` : "";
  try {
    const r = await runTask(() => api.evaluate(q, a, parseInt($("#ans-words").value, 10)), { button: $("#btn-eval") });
    out.innerHTML = `<div class="card"><div class="row"><span class="score">${r.score ?? "?"} / ${r.out_of}</span>
      <span class="muted grow">${r.word_count} words (limit ${r.word_limit})${timer || seconds ? ` · time ${$("#timer").textContent.slice(2)}` : ""}</span></div>
      ${list("👍 Strengths", r.strengths)}${list("🔧 Improve", r.improvements)}
      ${list("🧩 Missing points", r.missing_points)}${list("🗺 Model outline", r.model_outline)}
      ${sourcesHtml(r.sources, "ans")}
      <div class="muted">AI feedback is a practice aid, not an official score.</div></div>`;
  } catch (e) { out.innerHTML = ""; toast(e.message, true); }
}

// ---------- wiring ----------
function wire() {
  $$("nav button").forEach(b => b.onclick = () => showTab(b.dataset.tab));
  $("#btn-folder").onclick = async () => {
    const r = await api.choose_folder();
    if (r.ok) { state.settings.study_folder = r.folder; fillSettings(); }
  };
  $("#btn-index").onclick = () => index(false);
  $("#btn-rebuild").onclick = () => index(true);
  $("#btn-ask").onclick = ask;
  $("#ask-q").addEventListener("keydown", e => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) ask(); });
  $("#btn-sum").onclick = summarize;
  $("#btn-mcq").onclick = mcq;
  $("#btn-genq").onclick = genQuestion;
  $("#btn-eval").onclick = evaluate;
  $("#btn-timer").onclick = toggleTimer;
  $("#ans-text").addEventListener("input", countWords);
  $("#ans-words").addEventListener("change", countWords);
  $("#btn-save").onclick = saveSettings;
  $("#btn-pull").onclick = () => pull($("#set-chat").value.trim());
  $("#btn-pull-embed").onclick = () => pull($("#set-embed").value.trim());
  $("#set-provider").onchange = () => onProviderChange(true);
  $("#set-embed-provider").onchange = () => onEmbedProviderChange(true);
  $("#set-base").oninput = () => onProviderChange(false);
  $("#btn-key").onclick = () => saveKey(false);
  $("#btn-key-del").onclick = () => saveKey(true);
  $("#btn-key-get").onclick = () => api.open_url(P().key_url);
  $("#btn-load-models").onclick = loadModels;
  $("#set-reranker").onchange = onRerankerChange;
  $("#btn-rr").onclick = downloadReranker;
  document.body.addEventListener("click", e => {
    const t = e.target;
    if (t.dataset.open) api.open_path(t.dataset.open).then(r => r.ok || toast(r.error, true));
    if (t.dataset.model) {
      $("#set-chat").value = t.dataset.model;
      $$(".chip").forEach(c => c.classList.toggle("active", c === t));
      toast("Click 'Save settings' to use this model.");
    }
    if (t.dataset.pick) { $("#set-chat").value = t.dataset.pick; toast("Click 'Download (Ollama)', then 'Save settings'."); }
    if (t.dataset.url) { e.preventDefault(); api.open_url(t.dataset.url); }
    if (t.classList.contains("cite")) {
      const src = document.getElementById(`${t.dataset.scope}-src-${t.dataset.n}`);
      if (src) { src.scrollIntoView({ behavior: "smooth", block: "center" }); src.classList.add("flash"); setTimeout(() => src.classList.remove("flash"), 1500); }
    }
    if (t.dataset.doc) {
      const d = state.docs.find(x => String(x.id) === t.dataset.doc);
      if (d) api.open_path(d.path);
    }
  });
}

async function init() {
  api = window.pywebview.api;
  wire();
  const info = await api.info();
  state.settings = info.settings;
  state.recommended = info.recommended_models;
  state.embedModels = info.embed_models;
  state.providers = info.providers;
  state.keys = info.keys;
  state.rerankers = info.rerankers;
  $("#key-enc").textContent = info.key_encrypted ? ", encrypted with your Windows login" : " in a file only your user account can read";
  $("#tess-state").textContent = info.tools.tesseract ? "Tesseract found" : "Tesseract not installed";
  $("#file-types").textContent = "Supported: " + info.file_types.join(" ");
  $("#version").textContent = `v${info.version}`;
  $("#data-dir").textContent = info.data_dir;
  fillSettings();
  await refreshDocs();
  refreshStatus();
  setInterval(refreshStatus, 30000);
  if (!info.library.documents) showTab("library");
}
window.addEventListener("pywebviewready", init);
