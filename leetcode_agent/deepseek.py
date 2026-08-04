from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass


class DeepSeekError(RuntimeError):
    pass


@dataclass
class DeepSeekClient:
    api_key: str
    base_url: str
    model: str
    timeout: int = 120

    def chat(self, messages: list[dict[str, str]], temperature: float = 0.3, max_tokens: int = 1800) -> str:
        if not self.api_key:
            raise DeepSeekError("尚未配置 DEEPSEEK_API_KEY，请先复制 .env.example 为 .env 并填入 API Key。")
        payload = json.dumps(
            {"model": self.model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens, "stream": False},
            ensure_ascii=False,
        ).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise DeepSeekError(f"DeepSeek API 返回 HTTP {exc.code}: {detail}") from exc
        except urllib.error.URLError as exc:
            raise DeepSeekError(f"无法连接 DeepSeek API: {exc.reason}") from exc
        except TimeoutError as exc:
            raise DeepSeekError("DeepSeek API 请求超时。") from exc
        try:
            return str(data["choices"][0]["message"]["content"]).strip()
        except (KeyError, IndexError, TypeError) as exc:
            raise DeepSeekError(f"DeepSeek API 返回格式异常: {data}") from exc
