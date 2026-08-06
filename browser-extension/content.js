function firstText(selectors) {
  for (const selector of selectors) {
    const node = document.querySelector(selector);
    const text = node?.innerText?.trim();
    if (text) return text;
  }
  return "";
}

const EXPECTED_SERVICE_VERSION = chrome.runtime.getManifest().version;

function statementImages(selectors) {
  const container = selectors.map((selector) => document.querySelector(selector)).find(Boolean);
  if (!container) return [];
  return [...container.querySelectorAll("img")].map((image) => ({
    src: image.currentSrc || image.src || "",
    alt: image.alt?.trim() || "题目配图"
  })).filter((image, index, all) => image.src && all.findIndex((item) => item.src === image.src) === index);
}

function readLeetCode() {
  const title = firstText([
    "[data-cy='question-title']",
    "a[href*='/problems/'][class*='text-title']",
    "div[class*='text-title-large']"
  ]) || document.title.replace(/\s*[-|].*LeetCode.*$/i, "").trim();
  const statement = firstText([
    "[data-track-load='description_content']",
    "[data-cy='question-content']",
    "div[class*='elfjS']"
  ]);
  const images = statementImages(["[data-track-load='description_content']", "[data-cy='question-content']", "div[class*='elfjS']"]);
  let language = firstText([
    "button[id*='headlessui-listbox-button']",
    "button[class*='rounded'][class*='items-center']",
    "[data-cy='lang-select']",
    "[class*='lang-select']",
    "[class*='language-select']"
  ]);
  if (!language) {
    const known = ["Python3", "Python", "C++", "Java", "JavaScript", "TypeScript", "C", "C#", "Go", "Rust", "Kotlin", "Swift", "PHP", "Ruby"];
    const visibleTexts = [...document.querySelectorAll("button, [role='button']")]
      .map((node) => node.innerText?.trim())
      .filter(Boolean);
    language = visibleTexts.find((text) => known.includes(text)) || "";
  }
  const submissionStatus = firstText([
    "[data-e2e-locator='submission-result']",
    "div[class*='text-green-s']",
    "div[class*='text-red-s']"
  ]);
  return { platform: location.hostname === "leetcode.cn" ? "LeetCode CN" : "LeetCode", title, statement, statementImages: images, language, submissionStatus };
}

function readNowCoder() {
  const title = firstText([".question-title", ".subject-title", "h1", "h2"])
    || document.title.replace(/_牛客网.*/, "").trim();
  const statement = firstText([".question-main", ".subject-question", ".question-content", ".nc-post-content"]);
  const images = statementImages([".question-main", ".subject-question", ".question-content", ".nc-post-content"]);
  const language = firstText([".language-select", ".select-value", "[class*='language']"]);
  const submissionStatus = firstText([".result-status", ".judge-result", "[class*='accepted']"]);
  return { platform: "牛客", title, statement, statementImages: images, language, submissionStatus };
}

chrome.runtime.onMessage.addListener((message, _sender, sendResponse) => {
  if (message?.type !== "READ_PROBLEM_PAGE") return;
  const host = location.hostname;
  if (host.includes("leetcode")) sendResponse(readLeetCode());
  else if (host.includes("nowcoder")) sendResponse(readNowCoder());
  else sendResponse({ error: "当前页面暂不支持。请打开 LeetCode 或牛客题目页。" });
});

function callExtension(message) {
  return new Promise((resolve, reject) => {
    chrome.runtime.sendMessage(message, (response) => {
      const runtimeError = chrome.runtime.lastError;
      if (runtimeError) reject(new Error(runtimeError.message));
      else if (response?.error) reject(new Error(response.error));
      else resolve(response);
    });
  });
}

function createHelperPanel() {
  if (document.querySelector("#leetcode-helper-root")) return;
  const root = document.createElement("div");
  root.id = "leetcode-helper-root";
  root.innerHTML = `
    <button class="lh-launch" title="打开 LeetCode Helper"><span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M13.2 2 5 13.1h6.1L10.8 22 19 10.9h-6.1L13.2 2Z"/></svg></span></button>
    <aside class="lh-panel" hidden>
      <header><strong>LeetCode Helper</strong><button class="lh-close" aria-label="关闭">×</button></header>
      <section class="lh-service-card">
        <div><span class="lh-dot"></span><span class="lh-status">正在检查后台服务…</span></div>
        <button class="lh-recheck">重新检测</button>
      </section>
      <section class="lh-offline-help" hidden>
        <strong>后台程序尚未运行</strong>
        <p>它负责安全保存 API Key、调用 DeepSeek 和管理你的收藏题目。</p>
        <p>请双击项目中的 <code>start-helper.vbs</code>，然后点击“重新检测”。</p>
        <button class="lh-copy-command">复制启动命令</button>
      </section>
      <section class="lh-problem-card">
        <span class="lh-eyebrow">当前题目</span>
        <strong class="lh-problem-title">正在读取页面…</strong>
        <div class="lh-problem-meta">等待识别题目和代码</div>
      </section>
      <div class="lh-actions">
        <button data-action="save" class="lh-favorite"><b>☆ 收藏该题</b><span>记录题目、当前代码和学习过程</span></button>
      </div>
      <section class="lh-coach-card">
        <div class="lh-coach-tabs">
          <button data-module="approach">思路讲解</button>
          <button data-module="key-code">关键代码</button>
          <button data-module="pseudocode">伪代码</button>
          <button data-module="full-code">完整代码</button>
        </div>
        <div class="lh-result">先确认上方已经识别当前题目和代码，然后按步骤操作。</div>
      </section>
      <button class="lh-library">打开我的收藏 <span>↗</span></button>
    </aside>`;
  document.documentElement.appendChild(root);

  const launch = root.querySelector(".lh-launch");
  const panel = root.querySelector(".lh-panel");
  const status = root.querySelector(".lh-status");
  const serviceCard = root.querySelector(".lh-service-card");
  const offlineHelp = root.querySelector(".lh-offline-help");
  const result = root.querySelector(".lh-result");
  const problemTitle = root.querySelector(".lh-problem-title");
  const problemMeta = root.querySelector(".lh-problem-meta");
  const buttons = [...root.querySelectorAll("[data-action], [data-module]")];
  let problemId = null;
  let serviceOnline = false;
  let codeReadable = false;

  function setBusy(busy) {
    buttons.forEach((button) => {
      const needsCode = Boolean(button.dataset.module);
      button.disabled = busy || !serviceOnline || (needsCode && !codeReadable);
    });
  }

  function show(text, error = false) {
    result.textContent = text;
    result.classList.toggle("lh-error", error);
  }

  function markdownHtml(markdown) {
    const escaped = String(markdown || "").replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
    const blocks = [];
    let html = escaped.replace(/```([^\n]*)\n([\s\S]*?)```/g, (_, language, code) => {
      const token = `@@CODEBLOCK${blocks.length}@@`;
      blocks.push(`<pre><code data-language="${language.trim()}">${code.replace(/^\n|\n$/g, "")}</code></pre>`);
      return token;
    });
    html = html
      .replace(/^### (.+)$/gm, "<h3>$1</h3>")
      .replace(/^## (.+)$/gm, "<h2>$1</h2>")
      .replace(/^# (.+)$/gm, "<h1>$1</h1>")
      .replace(/^&gt; (.+)$/gm, "<blockquote>$1</blockquote>")
      .replace(/^[-*] (.+)$/gm, "<li>$1</li>")
      .replace(/(?:<li>.*<\/li>\n?)+/g, (items) => `<ul>${items}</ul>`)
      .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
      .replace(/`([^`\n]+)`/g, "<code>$1</code>")
      .replace(/^(?!<h|<ul|<li|<pre|<blockquote|@@)(.+)$/gm, "<p>$1</p>")
      .replace(/\n{2,}/g, "");
    blocks.forEach((block, index) => { html = html.replace(`<p>@@CODEBLOCK${index}@@</p>`, block).replace(`@@CODEBLOCK${index}@@`, block); });
    return html;
  }

  function showMarkdown(text) {
    result.innerHTML = markdownHtml(text);
    result.classList.remove("lh-error");
  }

  async function health() {
    try {
      const data = await callExtension({ type: "API_REQUEST", path: "/api/health", method: "GET" });
      if (data.version !== EXPECTED_SERVICE_VERSION) {
        throw new Error(`版本不一致：扩展 v${EXPECTED_SERVICE_VERSION}，后台 v${data.version || "未知"}。请重启后台服务。`);
      }
      serviceOnline = true;
      status.textContent = data.apiKeyConfigured ? `后台已连接 · ${data.model}` : "后台已连接 · API Key 未配置";
      serviceCard.className = "lh-service-card lh-online";
      offlineHelp.hidden = true;
    } catch (_) {
      serviceOnline = false;
      status.textContent = "后台服务未连接";
      serviceCard.className = "lh-service-card lh-offline";
      offlineHelp.hidden = false;
    }
    setBusy(false);
  }

  async function previewPage() {
    try {
      const capture = await callExtension({ type: "CAPTURE_ACTIVE_PROBLEM" });
      problemTitle.textContent = capture.title || "没有识别到题目名称";
      const codeLength = capture.code?.length || 0;
      codeReadable = codeLength > 0;
      problemMeta.textContent = `${capture.platform || "未知平台"} · ${capture.language || "语言未识别"} · 已读取 ${codeLength} 个代码字符`;
      problemMeta.classList.toggle("lh-warning", codeLength === 0);
      if (codeLength === 0) {
        show("暂时没有读取到编辑器代码。请在代码区输入内容后重新打开面板；在读取成功前，分析和提示功能会保持禁用。", true);
      }
      setBusy(false);
    } catch (error) {
      problemTitle.textContent = "页面读取失败";
      problemMeta.textContent = error.message;
      problemMeta.classList.add("lh-warning");
    }
  }

  async function captureAndSave() {
    const capture = await callExtension({ type: "CAPTURE_ACTIVE_PROBLEM" });
    if (!capture.title) throw new Error("没有识别到题目标题，请确认当前是题目详情页");
    const saved = await callExtension({
      type: "API_REQUEST", path: "/api/problems/save", method: "POST", body: capture
    });
    problemId = saved.problemId;
    return { capture, saved };
  }

  async function captureWithCode() {
    const saved = await captureAndSave();
    if (!saved.capture.code?.trim()) {
      throw new Error("没有读取到当前编辑器代码，已停止 AI 分析，避免使用旧快照或产生误导。请刷新页面后重试。");
    }
    return saved;
  }

  launch.addEventListener("click", () => {
    panel.hidden = !panel.hidden;
    if (!panel.hidden) {
      health();
      previewPage();
    }
  });
  root.querySelector(".lh-close").addEventListener("click", () => { panel.hidden = true; });
  root.querySelector(".lh-recheck").addEventListener("click", health);
  root.querySelector(".lh-copy-command").addEventListener("click", async () => {
    const command = 'cd "C:\\VS_workspace\\Leetcode helper" && python agent.py --serve';
    try {
      await navigator.clipboard.writeText(command);
      show("启动命令已复制。你可以粘贴到 PowerShell 中运行。")
    } catch (_) {
      show(command);
    }
  });
  root.querySelector(".lh-library").addEventListener("click", () => {
    window.open("http://127.0.0.1:8765/dashboard", "_blank", "noopener");
  });

  root.querySelector("[data-action='save']").addEventListener("click", async () => {
    setBusy(true);
    show("正在读取题目和编辑器代码…");
    try {
      const { capture, saved } = await captureAndSave();
      show(`已收藏\n\n题目：${capture.title}\n当前代码：${capture.code?.length || 0} 个字符\n以后可以在本地收藏库中回顾。`);
      previewPage();
    } catch (error) { show(error.message, true); }
    finally { setBusy(false); }
  });

  root.querySelectorAll("[data-module]").forEach((button) => {
    button.addEventListener("click", async () => {
      root.querySelectorAll("[data-module]").forEach((item) => item.classList.toggle("lh-active", item === button));
      setBusy(true);
      const moduleLabel = button.textContent.trim();
      show(`正在生成${moduleLabel}…`);
      try {
        await captureWithCode();
        const data = await callExtension({
          type: "API_REQUEST",
          path: `/api/problems/${problemId}/coach`,
          method: "POST",
          body: { module: button.dataset.module }
        });
        if (!data.content?.trim()) throw new Error("模型没有返回有效内容，本次结果未保存，请重新生成。");
        showMarkdown(data.content);
      } catch (error) { show(error.message, true); }
      finally { setBusy(false); }
    });
  });
}

createHelperPanel();
