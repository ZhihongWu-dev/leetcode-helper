const state = { problems: [], selected: null, detail: null, recap: null, tab: "process" };
const list = document.querySelector("#problem-list");
const detail = document.querySelector("#detail");
const search = document.querySelector("#search");
const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
const formatTime = (value) => value ? new Date(value).toLocaleString("zh-CN", {month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"}) : "暂无";
async function api(path, options = {}) { const response = await fetch(path, options); const data = await response.json(); if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`); return data; }
function renderList() {
  const term = search.value.trim().toLowerCase();
  const rows = state.problems.filter((p) => [p.title,p.platform,p.language].join(" ").toLowerCase().includes(term));
  if (!rows.length) { list.innerHTML = '<div class="empty">没有匹配的收藏题目</div>'; return; }
  list.innerHTML = rows.map((p) => `<button class="problem-item ${p.id===state.selected?"active":""}" data-id="${p.id}"><strong>${escapeHtml(p.title)}</strong><div class="meta"><span class="pill orange">${escapeHtml(p.platform||"本地")}</span><span>${escapeHtml(p.language||"语言未知")}</span><span>· ${p.snapshot_count} 条记录</span></div></button>`).join("");
  list.querySelectorAll("[data-id]").forEach((button) => button.addEventListener("click", () => selectProblem(Number(button.dataset.id))));
}
function recapMarkup() {
  if (!state.recap) return '<section class="recap-card"><div class="recap-head"><span class="eyebrow">本题回顾</span><h3>正在整理你的学习过程…</h3></div></section>';
  if (state.recap.error) return `<section class="recap-card"><div class="recap-head"><span class="eyebrow">本题回顾</span><h3>暂时无法生成</h3></div><p class="recap-text">${escapeHtml(state.recap.error)}</p></section>`;
  const metrics = state.recap.metrics || {}; const submissions = metrics.submission_count ? `${metrics.submission_count} 次` : "未识别";
  return `<section class="recap-card"><div class="recap-head"><span class="eyebrow">本题回顾</span><h3>重新开始前，先用一分钟找回思路</h3></div><div class="recap-facts"><div><b>${metrics.elapsed_minutes || 0} 分钟</b><span>记录用时</span></div><div><b>${submissions}</b><span>提交次数</span></div><div><b>${metrics.record_count || 0} 条</b><span>学习记录</span></div></div><div class="recap-text">${escapeHtml(state.recap.recap || "暂无回顾内容")}</div></section>`;
}
function renderDetail() {
  const data = state.detail; if (!data) return; const p = data.problem; const assistantMessages = data.messages.filter((m) => m.role !== "user");
  const tabs = [{id:"process",label:`学习过程 ${data.snapshots.length}`},{id:"messages",label:`对话记录 ${assistantMessages.length}`},{id:"reviews",label:`复习记录 ${data.reviews.length}`}];
  detail.innerHTML = `<div class="detail-head"><div><span class="eyebrow">${escapeHtml(p.platform||"算法题")}</span><h2>${escapeHtml(p.title)}</h2><p>${escapeHtml(p.language||"语言未知")} · 下次复习 ${escapeHtml(p.next_review||"未安排")}</p></div>${p.url?`<a class="open-link" href="${escapeHtml(p.url)}" target="_blank">打开原题 ↗</a>`:""}</div>${recapMarkup()}<div class="tabs">${tabs.map(t=>`<button data-tab="${t.id}" class="${state.tab===t.id?"active":""}">${t.label}</button>`).join("")}</div><div id="tab-content"></div>`;
  detail.querySelectorAll("[data-tab]").forEach((button)=>button.addEventListener("click",()=>{state.tab=button.dataset.tab;renderDetail()}));
  const target = detail.querySelector("#tab-content");
  if (state.tab === "process") target.innerHTML = data.snapshots.length ? data.snapshots.map((s,i)=>`<article class="card"><div class="card-head"><strong>学习记录 ${data.snapshots.length-i}</strong><small>${formatTime(s.captured_at)} · ${escapeHtml(s.language||"语言未知")} · ${s.code.length} 字符</small></div><pre><code>${escapeHtml(s.code||"（当时未读取到代码）")}</code></pre></article>`).join("") : '<div class="empty">还没有学习过程记录</div>';
  if (state.tab === "messages") target.innerHTML = assistantMessages.length ? assistantMessages.map(m=>`<div class="message"><small>${escapeHtml(m.mode)} · ${formatTime(m.created_at)}</small><br>${escapeHtml(m.content)}</div>`).join("") : '<div class="empty">还没有 AI 对话记录</div>';
  if (state.tab === "reviews") target.innerHTML = data.reviews.length ? `<div class="card">${data.reviews.map(r=>`<div class="review-row"><span>${formatTime(r.reviewed_at)} · 回忆评分 ${r.recall_score}/3</span><span>下次 ${escapeHtml(r.next_review)}</span></div>`).join("")}</div>` : '<div class="empty">还没有复习记录</div>';
}
async function selectProblem(id) {
  state.selected = id; state.tab = "process"; state.recap = null; renderList(); detail.innerHTML = '<div class="welcome"><p>正在读取学习记录…</p></div>';
  try { state.detail = await api(`/api/problems/${id}`); renderDetail(); try { state.recap = await api(`/api/problems/${id}/recap`, {method:"POST",headers:{"Content-Type":"application/json"},body:"{}"}); } catch (error) { state.recap = {error:error.message}; } renderDetail(); }
  catch (error) { detail.innerHTML = `<div class="welcome"><p>读取失败：${escapeHtml(error.message)}</p></div>`; }
}
async function init() {
  try { const [health, library, due] = await Promise.all([api("/api/health"),api("/api/problems"),api("/api/reviews/due")]); const service = document.querySelector("#service"); service.classList.add("online"); service.innerHTML = `<i></i>${escapeHtml(health.model)} · 本地运行`; state.problems = library.problems; document.querySelector("#problem-count").textContent = state.problems.length; document.querySelector("#snapshot-count").textContent = state.problems.reduce((sum,p)=>sum+p.snapshot_count,0); document.querySelector("#due-count").textContent = due.problems.length; renderList(); }
  catch (error) { list.innerHTML = `<div class="empty">读取失败：${escapeHtml(error.message)}</div>`; }
}
search.addEventListener("input", renderList); init();
