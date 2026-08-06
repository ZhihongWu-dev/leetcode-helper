const API = "http://127.0.0.1:8765";
const EXPECTED_SERVICE_VERSION = chrome.runtime.getManifest().version;
const connection = document.querySelector("#connection");
const summary = document.querySelector("#summary");
const saveButton = document.querySelector("#save");
const analyzeButton = document.querySelector("#analyze");
const result = document.querySelector("#result");
let savedProblemId = null;

function show(text, isError = false) {
  result.hidden = false;
  result.textContent = text;
  result.className = isError ? "error" : "";
}

async function request(path, options = {}) {
  const response = await fetch(`${API}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}

async function checkService() {
  try {
    const health = await request("/api/health");
    if (health.version !== EXPECTED_SERVICE_VERSION) throw new Error("version mismatch");
    connection.textContent = health.apiKeyConfigured ? `${health.model} · v${health.version}` : `v${health.version} · 未配 Key`;
    connection.classList.add("ok");
  } catch (error) {
    connection.textContent = error.message === "version mismatch" ? "扩展与后台版本不一致，请重启后台" : "本地服务未启动";
    connection.classList.add("error");
  }
}

saveButton.addEventListener("click", async () => {
  saveButton.disabled = true;
  show("正在读取当前题目和代码…");
  try {
    const capture = await chrome.runtime.sendMessage({ type: "CAPTURE_ACTIVE_PROBLEM" });
    if (capture.error) throw new Error(capture.error);
    if (!capture.title) throw new Error("没有识别到题目标题，请确认当前是题目页");
    const data = await request("/api/problems/save", {
      method: "POST",
      body: JSON.stringify(capture)
    });
    savedProblemId = data.problemId;
    analyzeButton.disabled = false;
    summary.textContent = `${capture.platform} · ${capture.title}`;
    show(`${data.message}\n代码长度：${capture.code?.length || 0} 字符\n题目编号：${data.problemId}`);
  } catch (error) {
    show(error.message, true);
  } finally {
    saveButton.disabled = false;
  }
});

analyzeButton.addEventListener("click", async () => {
  if (!savedProblemId) return;
  analyzeButton.disabled = true;
  show("DeepSeek 正在分析当前进度…");
  try {
    const data = await request(`/api/problems/${savedProblemId}/analyze`, { method: "POST", body: "{}" });
    show(`[${data.model}]\n${data.analysis}`);
  } catch (error) {
    show(error.message, true);
  } finally {
    analyzeButton.disabled = false;
  }
});

checkService();
