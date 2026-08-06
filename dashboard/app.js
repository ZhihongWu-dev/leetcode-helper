const state = { problems: [], due: [], listMode: "all", selected: null, detail: null, recap: null, coachCache: {} };
const list = document.querySelector("#problem-list");
const detail = document.querySelector("#detail");
const search = document.querySelector("#search");
let coachHeightObserver = null;
const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
const formatTime = (value) => value ? new Date(value).toLocaleString("zh-CN", {month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"}) : "暂无";

function renderMarkdown(value = "") {
  const source = String(value).replace(/\r\n?/g, "\n"); const blocks = [];
  const protectedSource = source.replace(/```([^\n]*)\n([\s\S]*?)```/g, (_, language, code) => { const token = `@@CODE_BLOCK_${blocks.length}@@`; blocks.push(`<pre><code class="language-${escapeHtml(language.trim())}">${escapeHtml(code.replace(/\n$/, ""))}</code></pre>`); return token; });
  const inline = (text) => escapeHtml(text).replace(/^([^：:<]{1,20}[：:])/, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/\*([^*]+)\*/g, "<em>$1</em>");
  const html = []; let listType = null; const closeList = () => { if (listType) { html.push(`</${listType}>`); listType = null; } };
  for (const line of protectedSource.split("\n")) {
    const trimmed=line.trim(), heading=trimmed.match(/^(#{1,4})\s+(.+)$/), unordered=trimmed.match(/^[-*]\s+(.+)$/), ordered=trimmed.match(/^\d+[.)]\s+(.+)$/);
    if (/^@@CODE_BLOCK_\d+@@$/.test(trimmed)) { closeList(); html.push(trimmed); }
    else if (heading) { closeList(); const level=Math.min(heading[1].length+2,6); html.push(`<h${level}>${inline(heading[2])}</h${level}>`); }
    else if (unordered || ordered) { const wanted=unordered?"ul":"ol"; if(listType!==wanted){closeList();listType=wanted;html.push(`<${wanted}>`);} html.push(`<li>${inline((unordered||ordered)[1])}</li>`); }
    else if (!trimmed) closeList(); else { closeList(); html.push(`<p>${inline(trimmed)}</p>`); }
  }
  closeList(); return html.join("").replace(/@@CODE_BLOCK_(\d+)@@/g, (_, index) => blocks[Number(index)] || "");
}

async function api(path, options = {}) { const response=await fetch(path,options); const data=await response.json(); if(!response.ok) throw new Error(data.error||`HTTP ${response.status}`); return data; }

function setListMode(mode) {
  state.listMode=mode; document.querySelectorAll("[data-list-mode]").forEach((button)=>button.classList.toggle("active",button.dataset.listMode===mode));
  document.querySelector(".headline h1").textContent=mode==="due"?"今日待复习":"收藏题目";
  document.querySelector(".headline p").textContent=mode==="due"?"包含今天到期和此前尚未完成的题目。":"回到做过的题，快速找回当时的思路和卡点。"; renderList();
}

function renderList() {
  const term=search.value.trim().toLowerCase(); const source=state.listMode==="due"?state.due:state.problems;
  const rows=source.filter((p)=>[p.title,p.platform,p.language].join(" ").toLowerCase().includes(term));
  if(!rows.length){list.innerHTML=`<div class="empty">${state.listMode==="due"?"今天没有待复习题目":"没有匹配的收藏题目"}</div>`;return;}
  list.innerHTML=rows.map((p)=>`<button class="problem-item ${p.id===state.selected?"active":""}" data-id="${p.id}"><strong>${escapeHtml(p.title)}</strong><div class="meta"><span class="pill orange">${escapeHtml(p.platform||"本地")}</span><span>${escapeHtml(p.language||"语言未知")}</span>${state.listMode==="due"?`<span class="due-label">应复习 ${escapeHtml(p.next_review)}</span>`:""}</div></button>`).join("");
  list.querySelectorAll("[data-id]").forEach((button)=>button.addEventListener("click",()=>selectProblem(Number(button.dataset.id))));
}

function recapMarkup() {
  if(!state.recap) return '<section class="recap-card"><div class="recap-head"><span class="eyebrow">本题回顾</span><h3>正在整理你的学习过程…</h3></div></section>';
  if(state.recap.error) return `<section class="recap-card"><div class="recap-head"><span class="eyebrow">本题回顾</span><h3>暂时无法生成</h3></div><p class="recap-text">${escapeHtml(state.recap.error)}</p></section>`;
  const metrics=state.recap.metrics||{}, submissions=metrics.submission_count?`${metrics.submission_count} 次`:"未识别";
  return `<section class="recap-card"><div class="recap-head"><span class="eyebrow">本题回顾</span><h3>重新开始前，先用一分钟找回思路</h3></div><div class="recap-facts"><div><b>${metrics.elapsed_minutes||0} 分钟</b><span>学习跨度</span></div><div><b>${submissions}</b><span>提交次数</span></div></div><div class="recap-text markdown-body">${renderMarkdown(state.recap.recap||"暂无回顾内容")}</div></section>`;
}

function statementMarkup(problem) {
  let images=[]; try{images=JSON.parse(problem.statement_images||"[]");}catch(_){}
  const safeImages=Array.isArray(images)?images.filter((item)=>/^https?:\/\//i.test(item?.src||"")):[];
  const normalizedStatement=String(problem.statement||"").replace(/\r\n?/g,"\n").replace(/\n[ \t]+/g,"\n").replace(/\n{3,}/g,"\n\n").trim();
  const body=normalizedStatement?`<div class="statement-text">${normalizedStatement.split(/\n\n+/).map((paragraph)=>`<p>${escapeHtml(paragraph).replace(/\n/g,"<br>")}</p>`).join("")}</div>`:'<div class="empty">尚未保存题目正文，请回到原题页重新收藏一次。</div>';
  const gallery=safeImages.length?`<div class="statement-images">${safeImages.map((item)=>`<figure><img src="${escapeHtml(item.src)}" alt="${escapeHtml(item.alt||"题目配图")}" loading="lazy"><figcaption>${escapeHtml(item.alt||"题目配图")}</figcaption></figure>`).join("")}</div>`:"";
  const modules=[['approach','思路讲解'],['key-code','关键代码'],['pseudocode','伪代码'],['full-code','完整代码']];
  return `<section class="statement-card"><div class="problem-pane"><div class="statement-head"><span class="eyebrow">原题内容</span><h3>${escapeHtml(problem.title)}</h3></div>${body}${gallery}</div><aside class="coach-pane"><div class="coach-tabs">${modules.map(([id,label])=>`<button data-coach="${id}">${label}</button>`).join("")}</div><div id="coach-result" class="coach-result markdown-body"><div class="coach-placeholder"><strong>选择一种提示层级</strong><span>结果会在这里以 Markdown 格式显示。</span></div></div></aside></section>`;
}

function reviewMarkup(data) {
  const due=state.due.some((item)=>item.id===data.problem.id); const history=data.reviews.length?`<div class="review-history"><h3>历史复习</h3>${data.reviews.map((r)=>`<div class="review-row"><span>${formatTime(r.reviewed_at)} · 掌握度 ${r.recall_score}/3${r.notes?` · ${escapeHtml(r.notes)}`:""}</span><span>下次 ${escapeHtml(r.next_review)}</span></div>`).join("")}</div>`:"";
  const unscheduled=!data.problem.next_review;
  return `<section class="review-card"><div><span class="eyebrow">间隔复习</span><h3>${due?"完成今天的复习":"复习计划"}</h3><p>${due?"先独立回忆思路，再按真实掌握程度评分。":unscheduled?"这道题尚未加入复习计划。":"下一次复习："+escapeHtml(data.problem.next_review)}</p></div>${due?`<form id="review-form"><div class="score-options">${[[0,'完全不会'],[1,'有印象'],[2,'基本掌握'],[3,'独立完成']].map(([score,label])=>`<label><input type="radio" name="score" value="${score}" required><span><b>${score}</b>${label}</span></label>`).join("")}</div><label class="review-note">本次卡点（选填）<textarea name="notes" rows="2" placeholder="例如：仍会忘记断链位置"></textarea></label><label class="hint-check"><input type="checkbox" name="hintUsed"> 本次使用了提示</label><button class="review-submit" type="submit">完成复习并安排下次</button><div id="review-status"></div></form>`:unscheduled?'<button id="schedule-review" class="review-submit">加入计划，明天首次复习</button><span id="review-status"></span>':""}${history}</section>`;
}

function bindCoachButtons() {
  detail.querySelectorAll("[data-coach]").forEach((button)=>button.addEventListener("click",async()=>{
    const result=detail.querySelector("#coach-result"); detail.querySelectorAll("[data-coach]").forEach((item)=>item.classList.toggle("active",item===button));
    if(state.coachCache[button.dataset.coach]){result.innerHTML=renderMarkdown(state.coachCache[button.dataset.coach]);return;}
    result.innerHTML='<div class="coach-placeholder">正在生成，请稍候…</div>';
    try { const data=await api(`/api/problems/${state.selected}/coach`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({module:button.dataset.coach})}); state.coachCache[button.dataset.coach]=data.content;result.innerHTML=renderMarkdown(state.coachCache[button.dataset.coach]); }
    catch(error){result.innerHTML=`<div class="coach-error">${escapeHtml(error.message)}</div>`;}
  }));
}

function syncCoachHeight() {
  if (coachHeightObserver) coachHeightObserver.disconnect();
  const problemPane=detail.querySelector(".problem-pane"), coachPane=detail.querySelector(".coach-pane");
  if(!problemPane||!coachPane)return;
  const applyHeight=()=>{coachPane.style.height=`${Math.ceil(problemPane.getBoundingClientRect().height)}px`;};
  requestAnimationFrame(applyHeight);
  if("ResizeObserver" in window){coachHeightObserver=new ResizeObserver(applyHeight);coachHeightObserver.observe(problemPane);}
}

function bindReviewForm() {
  const schedule=detail.querySelector("#schedule-review");
  if(schedule)schedule.addEventListener("click",async()=>{const status=detail.querySelector("#review-status");schedule.disabled=true;status.textContent="正在安排…";try{const response=await api(`/api/problems/${state.selected}/review/schedule`,{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});status.textContent=`首次复习已安排在 ${response.nextReview}`;await refreshData();state.detail=await api(`/api/problems/${state.selected}`);renderDetail();}catch(error){status.textContent=`安排失败：${error.message}`;schedule.disabled=false;}});
  const form=detail.querySelector("#review-form"); if(!form)return;
  form.addEventListener("submit",async(event)=>{event.preventDefault(); const status=form.querySelector("#review-status"), data=new FormData(form), button=form.querySelector("button[type='submit']"); button.disabled=true; status.textContent="正在保存…";
    try { const response=await api(`/api/problems/${state.selected}/review`,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({score:Number(data.get("score")),hintUsed:data.get("hintUsed")==="on",notes:data.get("notes")||""})}); status.textContent=`已完成，下次复习：${response.nextReview}`; await refreshData(); state.detail=await api(`/api/problems/${state.selected}`); renderDetail(); }
    catch(error){status.textContent=`保存失败：${error.message}`;button.disabled=false;}
  });
}

function renderDetail() {
  const data=state.detail;if(!data)return;const p=data.problem;
  state.coachCache={};data.messages.filter((message)=>message.role==="assistant"&&(message.mode?.startsWith("coach-v3-")||message.mode==="coach-v4-pseudocode")).forEach((message)=>{const module=message.mode.replace(/^coach-v\d+-/,"");if(module==="pseudocode"&&message.mode!=="coach-v4-pseudocode")return;if(!state.coachCache[module])state.coachCache[module]=message.content;});
  detail.innerHTML=`<div class="detail-head"><div><span class="eyebrow">${escapeHtml(p.platform||"算法题")}</span><h2>${escapeHtml(p.title)}</h2><p>${escapeHtml(p.language||"语言未知")} · 下次复习 ${escapeHtml(p.next_review||"未安排")}</p></div>${p.url?`<a class="open-link" href="${escapeHtml(p.url)}" target="_blank">打开原题 ↗</a>`:""}</div>${statementMarkup(p)}${recapMarkup()}${reviewMarkup(data)}`;
  bindCoachButtons();bindReviewForm();syncCoachHeight();
}

async function selectProblem(id) {
  state.selected=id;state.recap=null;renderList();detail.innerHTML='<div class="welcome"><p>正在读取题目内容…</p></div>';
  try{state.detail=await api(`/api/problems/${id}`);renderDetail();try{state.recap=await api(`/api/problems/${id}/recap`,{method:"POST",headers:{"Content-Type":"application/json"},body:"{}"});}catch(error){state.recap={error:error.message};}renderDetail();}catch(error){detail.innerHTML=`<div class="welcome"><p>读取失败：${escapeHtml(error.message)}</p></div>`;}
}

async function refreshData(){const [library,due]=await Promise.all([api("/api/problems"),api("/api/reviews/due")]);state.problems=library.problems;state.due=due.problems;document.querySelector("#problem-count").textContent=state.problems.length;document.querySelector("#due-count").textContent=state.due.length;renderList();}
async function init(){try{const health=await api("/api/health");const service=document.querySelector("#service");service.classList.add("online");service.innerHTML=`<i></i>${escapeHtml(health.model)} · v${escapeHtml(health.version||"未知")}`;await refreshData();}catch(error){list.innerHTML=`<div class="empty">读取失败：${escapeHtml(error.message)}</div>`;}}
search.addEventListener("input",renderList);document.querySelectorAll("[data-list-mode]").forEach((button)=>button.addEventListener("click",()=>setListMode(button.dataset.listMode)));init();
