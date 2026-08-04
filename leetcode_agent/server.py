from __future__ import annotations

import json
import re
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .config import Settings
from .database import Database
from .deepseek import DeepSeekClient, DeepSeekError
from .prompts import SYSTEM_PROMPT, problem_context


HOST = "127.0.0.1"
PORT = 8765
DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "dashboard"


class AgentService:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.db = Database(settings.database_path)
        self.client = DeepSeekClient(settings.api_key, settings.base_url, settings.model, settings.timeout)

    def save_capture(self, payload: dict) -> dict:
        title = str(payload.get("title", "")).strip()
        url = str(payload.get("url", "")).strip()
        if not title or not url:
            raise ValueError("缺少题目名称或页面 URL")
        problem_id, snapshot_id = self.db.save_browser_capture(
            title=title,
            platform=str(payload.get("platform", "browser")),
            url=url,
            language=str(payload.get("language", "")),
            statement=str(payload.get("statement", "")),
            code=str(payload.get("code", "")),
            submission_status=str(payload.get("submissionStatus", "")),
        )
        return {"problemId": problem_id, "snapshotId": snapshot_id, "message": "题目和当前代码已保存"}

    def analyze(self, problem_id: int) -> dict:
        problem = self.db.get_problem(problem_id)
        snapshot = self.db.latest_snapshot(problem_id)
        if not problem or not snapshot:
            raise ValueError("没有找到题目或代码快照")
        if not str(snapshot.get("code", "")).strip():
            raise ValueError("当前快照没有读取到代码，已停止分析以避免误导")
        request = f"""请判断学习者目前写到哪里、已经完成了什么、最可能卡在哪里。
不要给完整答案，只提供一个下一步建议或不超过 L1 的提示。

当前代码：
```{snapshot['language']}
{snapshot['code']}
```

页面提交状态：{snapshot['submission_status'] or '未知'}
"""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": problem_context(problem, "browser-progress")},
            {"role": "user", "content": request},
        ]
        answer = self.client.chat(messages)
        self.db.add_message(problem_id, "browser-progress", "user", request)
        self.db.add_message(problem_id, "browser-progress", "assistant", answer)
        return {"problemId": problem_id, "analysis": answer, "model": self.settings.model}

    def hint(self, problem_id: int, requested_level: int | None = None) -> dict:
        problem = self.db.get_problem(problem_id)
        snapshot = self.db.latest_snapshot(problem_id)
        if not problem or not snapshot:
            raise ValueError("没有找到题目或代码快照")
        if not str(snapshot.get("code", "")).strip():
            raise ValueError("当前快照没有读取到代码，已停止生成提示以避免误导")
        level = requested_level if requested_level is not None else problem.hint_level + 1
        level = max(1, min(4, int(level)))
        self.db.set_hint_level(problem_id, level)
        request = f"""学习者请求 L{level} 提示。请结合当前代码只给这个等级的提示，不要越级。
L1 只能提问、指出反例或约束观察；L2 可以指出算法模式或数据结构；
L3 可以给状态、不变量或关键转移；L4 可以给伪代码和完整思路，但默认仍不输出完整可运行代码。

当前代码：
```{snapshot['language']}
{snapshot['code']}
```
"""
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": problem_context(problem, "browser-hint")},
            *self.db.conversation(problem_id, "browser-hint", limit=10),
            {"role": "user", "content": request},
        ]
        answer = self.client.chat(messages)
        self.db.add_message(problem_id, "browser-hint", "user", request)
        self.db.add_message(problem_id, "browser-hint", "assistant", answer)
        return {"problemId": problem_id, "hint": answer, "hintLevel": level, "model": self.settings.model}

    def coach(self, problem_id: int, module: str) -> dict:
        modules = {
            "approach": ("思路讲解", "用 Markdown 完整解释建模、核心洞察、推理顺序、边界和复杂度；不要输出伪代码或完整代码。必须自然结束，不要省略后半部分。", 1600),
            "key-code": ("关键代码点拨", "用 Markdown 展示关键代码片段，说明应该接在哪里以及为什么；不要给完整实现。必须完整回答并自然结束。", 1800),
            "pseudocode": ("伪代码展示", "用 Markdown 给出完整的语言无关伪代码，标注边界处理与复杂度。必须完整回答并自然结束。", 2000),
            "full-code": ("完整代码展示", "用户已明确请求完整代码。用 Markdown 给出当前语言的完整可提交实现，逐段解释复杂度和关键边界。不得省略代码或截断结尾。", 3000),
        }
        if module not in modules:
            raise ValueError("未知的辅导模块")
        problem = self.db.get_problem(problem_id)
        snapshot = self.db.latest_snapshot(problem_id)
        if not problem or not snapshot:
            raise ValueError("没有找到题目或代码记录")
        if not str(snapshot.get("code", "")).strip():
            raise ValueError("当前记录没有读取到代码，已停止辅导以避免误导")
        label, instruction, max_tokens = modules[module]
        request = f"""用户选择了“{label}”模块。
{instruction}

当前代码：
```{snapshot['language']}
{snapshot['code'][:7000]}
```
"""
        mode = f"coach-{module}"
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "system", "content": problem_context(problem, mode)},
            *self.db.conversation(problem_id, mode, limit=4),
            {"role": "user", "content": request},
        ]
        answer = self.client.chat(messages, temperature=0.2, max_tokens=max_tokens)
        self.db.add_message(problem_id, mode, "user", request)
        self.db.add_message(problem_id, mode, "assistant", answer)
        return {"problemId": problem_id, "module": module, "label": label, "content": answer, "model": self.settings.model}

    def recap(self, problem_id: int) -> dict:
        detail = self.db.problem_detail(problem_id)
        if not detail:
            raise ValueError("题目不存在")
        metrics = self.db.activity_metrics(problem_id)
        latest_id = int(metrics.get("latest_snapshot_id") or 0)
        cached = self.db.get_cached_recap(problem_id, latest_id) if latest_id else None
        if cached:
            return {"problemId": problem_id, "metrics": metrics, "recap": cached, "cached": True}
        snapshots = detail["snapshots"]
        first_code = snapshots[-1]["code"] if snapshots else ""
        latest_code = snapshots[0]["code"] if snapshots else ""
        assistant_notes = [m["content"] for m in detail["messages"] if m["role"] == "assistant"][:8]
        known_statuses = [item["submission_status"] for item in metrics["statuses"]]
        factual = (
            f"可观测记录：约 {metrics['elapsed_minutes']} 分钟；"
            f"保存记录 {metrics['record_count']} 次；"
            f"识别到提交 {metrics['submission_count']} 次；提交状态：{known_statuses or '未识别'}。"
        )
        prompt = f"""请为学习者生成一次简洁、诚实的算法题回顾。事实数字必须严格使用下方可观测记录；
没有数据时明确写“未识别”，不要把保存次数当成提交次数。
依次包含：主要卡点、可能原因、改进建议、下次注意点。不要重新讲完整答案。

题目：{detail['problem']['title']}
{factual}

最初代码：
```
{first_code[:10000]}
```
最近代码：
```
{latest_code[:10000]}
```
历史 AI 反馈：
{chr(10).join(assistant_notes)[:12000] or '暂无'}
"""
        qualitative = self.client.chat([
            {"role": "system", "content": "你是算法学习复盘教练，只根据提供的证据总结，不编造提交、错误或耗时。"},
            {"role": "user", "content": prompt},
        ])
        recap_text = f"{factual}\n\n{qualitative}"
        if latest_id:
            self.db.save_recap(problem_id, latest_id, recap_text)
        return {"problemId": problem_id, "metrics": metrics, "recap": recap_text, "cached": False}


def make_handler(service: AgentService):
    class Handler(BaseHTTPRequestHandler):
        server_version = "LeetCodeHelper/0.2"

        def _origin(self) -> str:
            origin = self.headers.get("Origin", "")
            return origin if origin.startswith("chrome-extension://") else ""

        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            origin = self._origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.end_headers()
            self.wfile.write(body)

        def _send_file(self, path: Path, content_type: str) -> None:
            if not path.is_file():
                self._send(404, {"error": "Not found"})
                return
            body = path.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            origin = self._origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Vary", "Origin")
            self.end_headers()

        def do_GET(self) -> None:
            path = urlparse(self.path).path
            if path in ("/dashboard", "/dashboard/"):
                self._send_file(DASHBOARD_DIR / "index.html", "text/html; charset=utf-8")
            elif path == "/dashboard/app.css":
                self._send_file(DASHBOARD_DIR / "app.css", "text/css; charset=utf-8")
            elif path == "/dashboard/recap.css":
                self._send_file(DASHBOARD_DIR / "recap.css", "text/css; charset=utf-8")
            elif path == "/dashboard/app.js":
                self._send_file(DASHBOARD_DIR / "app.js", "text/javascript; charset=utf-8")
            elif path == "/api/health":
                self._send(200, {
                    "ok": True,
                    "model": service.settings.model,
                    "apiKeyConfigured": bool(service.settings.api_key),
                })
            elif path == "/api/reviews/due":
                self._send(200, {"problems": [p.__dict__ for p in service.db.due_problems()]})
            elif path == "/api/problems":
                self._send(200, {"problems": service.db.library_problems()})
            else:
                detail_match = re.fullmatch(r"/api/problems/(\d+)", path)
                if detail_match:
                    detail = service.db.problem_detail(int(detail_match.group(1)))
                    self._send(200, detail) if detail else self._send(404, {"error": "题目不存在"})
                else:
                    self._send(404, {"error": "Not found"})

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
                payload = json.loads(self.rfile.read(length).decode("utf-8")) if length else {}
                path = urlparse(self.path).path
                if path == "/api/problems/save":
                    result = service.save_capture(payload)
                else:
                    analyze_match = re.fullmatch(r"/api/problems/(\d+)/analyze", path)
                    hint_match = re.fullmatch(r"/api/problems/(\d+)/hint", path)
                    coach_match = re.fullmatch(r"/api/problems/(\d+)/coach", path)
                    recap_match = re.fullmatch(r"/api/problems/(\d+)/recap", path)
                    if analyze_match:
                        result = service.analyze(int(analyze_match.group(1)))
                    elif hint_match:
                        requested = payload.get("level")
                        result = service.hint(
                            int(hint_match.group(1)),
                            int(requested) if requested is not None else None,
                        )
                    elif coach_match:
                        result = service.coach(int(coach_match.group(1)), str(payload.get("module", "")))
                    elif recap_match:
                        result = service.recap(int(recap_match.group(1)))
                    else:
                        self._send(404, {"error": "Not found"})
                        return
                self._send(200, result)
            except (ValueError, json.JSONDecodeError) as exc:
                self._send(400, {"error": str(exc)})
            except DeepSeekError as exc:
                self._send(502, {"error": str(exc)})
            except Exception as exc:
                self._send(500, {"error": f"本地服务错误: {exc}"})

        def log_message(self, format: str, *args) -> None:
            print(f"[browser] {self.address_string()} - {format % args}")

    return Handler


def run_server(settings: Settings, host: str = HOST, port: int = PORT) -> None:
    service = AgentService(settings)
    server = ThreadingHTTPServer((host, port), make_handler(service))
    print(f"LeetCode Helper 本地服务: http://{host}:{port}")
    print(f"模型: {settings.model} | API Key: {'已配置' if settings.api_key else '未配置'}")
    print("服务运行中；按 Ctrl+C 停止。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n服务已停止。")
    finally:
        server.server_close()
