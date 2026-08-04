const API = "http://127.0.0.1:8765";

async function readEditorCode(tabId) {
  const results = await chrome.scripting.executeScript({
    target: { tabId },
    world: "MAIN",
    func: () => {
      try {
        const models = globalThis.monaco?.editor?.getModels?.() || [];
        if (models.length) {
          const model = models.reduce((best, item) =>
            item.getValue().length > best.getValue().length ? item : best
          );
          return model.getValue();
        }
      } catch (_) {}
      const codeMirror = document.querySelector(".cm-editor .cm-content");
      if (codeMirror?.innerText?.trim()) return codeMirror.innerText;
      const monacoLines = [...document.querySelectorAll(".monaco-editor .view-lines .view-line")]
        .map((node) => node.innerText || node.textContent || "")
        .filter((line) => line.trim().length > 0);
      if (monacoLines.length) return monacoLines.join("\n");
      const aceLayer = document.querySelector(".ace_editor .ace_text-layer");
      if (aceLayer?.innerText?.trim()) return aceLayer.innerText;
      const editors = [...document.querySelectorAll("textarea")]
        .map((node) => node.value || "")
        .filter(Boolean);
      return editors.sort((a, b) => b.length - a.length)[0] || "";
    }
  });
  return results?.[0]?.result || "";
}

function inferLanguage(code, reported) {
  if (reported?.trim()) return reported.trim();
  const source = code || "";
  if (/\bdef\s+\w+\s*\(|\bself\b|from typing import/.test(source)) return "Python3";
  if (/\bpublic:\s*|vector<|#include\s*</.test(source)) return "C++";
  if (/\bpublic class\b|List<Integer>|\bstatic void main\b/.test(source)) return "Java";
  if (/function\s+\w+\s*\(|\bconst\s+\w+\s*=|=>/.test(source)) return "JavaScript";
  if (/func\s+\w+\s*\(|package main/.test(source)) return "Go";
  return "";
}

async function captureTab(tab) {
  if (!tab?.id) throw new Error("没有找到当前题目标签页");
  const page = await chrome.tabs.sendMessage(tab.id, { type: "READ_PROBLEM_PAGE" });
  if (page?.error) throw new Error(page.error);
  const code = await readEditorCode(tab.id);
  return { ...page, code, language: inferLanguage(code, page.language), url: tab.url || page.url };
}

async function apiRequest(path, method = "GET", body = null) {
  const options = { method, headers: { "Content-Type": "application/json" } };
  if (body !== null) options.body = JSON.stringify(body);
  const response = await fetch(`${API}${path}`, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `本地服务返回 HTTP ${response.status}`);
  return data;
}

chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
  (async () => {
    if (message?.type === "CAPTURE_ACTIVE_PROBLEM") {
      const tab = sender.tab || (await chrome.tabs.query({ active: true, currentWindow: true }))[0];
      return await captureTab(tab);
    }
    if (message?.type === "API_REQUEST") {
      return await apiRequest(message.path, message.method, message.body ?? null);
    }
    throw new Error("未知的扩展请求");
  })()
    .then((data) => sendResponse(data))
    .catch((error) => sendResponse({ error: error.message }));
  return true;
});
