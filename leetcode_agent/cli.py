from __future__ import annotations

import argparse
import sys

from .config import Settings
from .database import Database, Problem
from .deepseek import DeepSeekClient, DeepSeekError
from .prompts import SYSTEM_PROMPT, problem_context


def ask(label: str, optional: bool = True) -> str:
    suffix = "（可留空）" if optional else ""
    while True:
        value = input(f"{label}{suffix}: ").strip()
        if value or optional:
            return value


def print_problem(problem: Problem) -> None:
    due = problem.next_review or "未安排"
    print(f"[{problem.id}] {problem.title} | {problem.platform or '-'} | {problem.language or '-'} | 下次复习: {due}")


class App:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.db = Database(settings.database_path)
        self.client = DeepSeekClient(
            settings.api_key, settings.base_url, settings.model, settings.timeout
        )

    def run(self) -> None:
        print("\nLeetCode DeepSeek 学习 Agent")
        print(f"模型: {self.settings.model} | 数据库: {self.settings.database_path}")
        if not self.settings.api_key:
            print("提示：API Key 尚未配置；题库功能可用，AI 对话将在配置后启用。")
        while True:
            print("\n1. 新题辅导  2. 今日复习  3. 继续/复盘旧题  4. 查看题库  0. 退出")
            choice = input("请选择: ").strip()
            if choice == "1":
                self.new_problem()
            elif choice == "2":
                self.review_due()
            elif choice == "3":
                self.resume_problem()
            elif choice == "4":
                self.list_problems()
            elif choice == "0":
                print("学习记录已保存在本地。")
                return
            else:
                print("请输入 0–4。")

    def new_problem(self) -> None:
        print("\n新建题目")
        title = ask("题目名称", optional=False)
        platform = ask("平台（LeetCode/牛客等）")
        url = ask("题目链接")
        language = ask("编程语言")
        statement = ask("题目描述或关键约束")
        thoughts = ask("你目前的思路/卡点")
        problem_id = self.db.add_problem(title, platform, url, language, statement, thoughts)
        problem = self.db.get_problem(problem_id)
        print(f"已建立题目 #{problem_id}。输入 /help 查看对话命令。")
        if problem:
            self.chat_loop(problem, "solve")

    def list_problems(self) -> list[Problem]:
        problems = self.db.list_problems()
        if not problems:
            print("题库还是空的。")
            return []
        print()
        for problem in problems:
            print_problem(problem)
        return problems

    def choose_problem(self, problems: list[Problem]) -> Problem | None:
        if not problems:
            return None
        raw = input("输入题目编号（回车取消）: ").strip()
        if not raw:
            return None
        if not raw.isdigit():
            print("题目编号必须是数字。")
            return None
        selected = self.db.get_problem(int(raw))
        if not selected or selected.id not in {p.id for p in problems}:
            print("没有找到该题目。")
            return None
        return selected

    def resume_problem(self) -> None:
        problem = self.choose_problem(self.list_problems())
        if problem:
            self.chat_loop(problem, "review")

    def review_due(self) -> None:
        problems = self.db.due_problems()
        if not problems:
            print("今天没有到期的复习题。")
            return
        print(f"今天有 {len(problems)} 道待复习：")
        for problem in problems:
            print_problem(problem)
        problem = self.choose_problem(problems)
        if not problem:
            return
        self.chat_loop(problem, "recall")
        self.finish_review(problem)

    def chat_loop(self, problem: Problem, mode: str) -> None:
        print("\n命令：/hint 提升提示等级，/schedule 安排明日复习，/done 结束，/help 帮助")
        while True:
            user_text = input("\n你: ").strip()
            if not user_text:
                continue
            if user_text == "/done":
                return
            if user_text == "/help":
                print("直接输入你的思路或问题；/hint 请求下一层提示；/schedule 安排明日复习；/done 返回菜单。")
                continue
            if user_text == "/schedule":
                next_date = self.db.schedule_first_review(problem.id)
                print(f"已安排在 {next_date} 复习。")
                continue
            if user_text == "/hint":
                next_level = min(problem.hint_level + 1, 4)
                self.db.set_hint_level(problem.id, next_level)
                problem = self.db.get_problem(problem.id) or problem
                user_text = f"我仍然卡住了。请只给 L{next_level} 提示，不要超过该等级。"

            self.db.add_message(problem.id, mode, "user", user_text)
            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "system", "content": problem_context(problem, mode)},
                *self.db.conversation(problem.id, mode),
            ]
            try:
                answer = self.client.chat(messages)
            except DeepSeekError as exc:
                print(f"\n错误：{exc}")
                continue
            self.db.add_message(problem.id, mode, "assistant", answer)
            print(f"\n教练: {answer}")

    def finish_review(self, problem: Problem) -> None:
        raw = input("\n本次回忆评分 0–3（回车暂不记录）: ").strip()
        if not raw:
            return
        if raw not in {"0", "1", "2", "3"}:
            print("评分无效，本次未记录。")
            return
        notes = ask("这次主要忘了什么")
        current = self.db.get_problem(problem.id) or problem
        next_date = self.db.record_review(problem.id, int(raw), current.hint_level, notes)
        print(f"复习结果已保存，下次复习：{next_date}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local DeepSeek algorithm learning agent")
    parser.add_argument("--check", action="store_true", help="检查配置和数据库后退出")
    parser.add_argument("--serve", action="store_true", help="启动浏览器扩展使用的本地服务")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        settings = Settings.from_env()
    except (ValueError, OSError) as exc:
        print(f"配置错误：{exc}", file=sys.stderr)
        return 2
    app = App(settings)
    if args.serve:
        from .server import run_server

        run_server(settings)
        return 0
    if args.check:
        print(f"Python: {sys.version.split()[0]}")
        print(f"数据库: {settings.database_path}（可用）")
        print(f"DeepSeek API Key: {'已配置' if settings.api_key else '未配置'}")
        print(f"模型: {settings.model}")
        return 0
    try:
        app.run()
    except KeyboardInterrupt:
        print("\n已退出，学习记录已保存。")
    return 0
