from pathlib import Path
from tempfile import TemporaryDirectory
from datetime import date, timedelta
import unittest

from leetcode_agent.config import Settings
from leetcode_agent.server import AgentService


class FakeClient:
    def __init__(self):
        self.messages = None
        self.max_tokens = None
        self.call_count = 0

    def chat(self, messages, temperature=0.3, max_tokens=1800):
        self.call_count += 1
        self.messages = messages
        self.max_tokens = max_tokens
        return ("先检查两个链表长度差是否计算正确，并依次说明状态定义、转移过程、边界条件、复杂度分析以及容易写错的实现细节。"
                "回答需要完整覆盖用户选择的辅导模块，并确保代码块和列表都完整闭合。\n[回答完毕]")


class ContinuingFakeClient:
    def __init__(self):
        self.call_count = 0

    def chat(self, messages, temperature=0.3, max_tokens=1800):
        self.call_count += 1
        return "第一部分尚未结束，" if self.call_count == 1 else ("这里继续补充状态定义、递归关系、边界条件和复杂度分析，"
                "并确保最终解释形成完整结论而不是停在半句话。所有示例和代码块也已经完整闭合，"
                "最后还会说明常见错误、验证方式以及可以直接执行的下一步。\n[回答完毕]")


class AgentServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        settings = Settings(
            api_key="test-key",
            base_url="https://api.deepseek.com",
            model="deepseek-v4-flash",
            timeout=5,
            database_path=Path(self.temp_dir.name) / "service.db",
        )
        self.service = AgentService(settings)
        self.fake_client = FakeClient()
        self.service.client = self.fake_client
        saved = self.service.save_capture({
            "title": "链表相交",
            "platform": "LeetCode CN",
            "url": "https://leetcode.cn/problems/intersection-of-two-linked-lists-lcci/",
            "language": "Python",
            "statement": "找到两个链表的相交节点",
            "code": "def getIntersectionNode(a, b):\n    pass",
        })
        self.problem_id = saved["problemId"]

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_analyze_uses_latest_code(self):
        result = self.service.analyze(self.problem_id)
        self.assertEqual(result["model"], "deepseek-v4-flash")
        self.assertIn("getIntersectionNode", self.fake_client.messages[-1]["content"])

    def test_hint_escalates_and_persists_level(self):
        first = self.service.hint(self.problem_id)
        second = self.service.hint(self.problem_id)
        self.assertEqual(first["hintLevel"], 1)
        self.assertEqual(second["hintLevel"], 2)
        self.assertEqual(self.service.db.get_problem(self.problem_id).hint_level, 2)

    def test_empty_code_is_not_analyzed(self):
        saved = self.service.save_capture({
            "title": "空代码测试",
            "platform": "LeetCode CN",
            "url": "https://leetcode.cn/problems/empty-code-test/",
            "code": "",
        })
        with self.assertRaisesRegex(ValueError, "没有读取到代码"):
            self.service.analyze(saved["problemId"])

    def test_four_coaching_modules_use_latest_code(self):
        for module in ("approach", "key-code", "pseudocode", "full-code"):
            result = self.service.coach(self.problem_id, module)
            self.assertEqual(result["module"], module)
            self.assertIn("getIntersectionNode", self.fake_client.messages[-1]["content"])
            self.assertGreaterEqual(self.fake_client.max_tokens, 5000)
            self.assertIn("控制在", self.fake_client.messages[-1]["content"])
        calls = self.fake_client.call_count
        cached = self.service.coach(self.problem_id, "approach")
        self.assertTrue(cached["cached"])
        self.assertEqual(self.fake_client.call_count, calls)

    def test_pseudocode_uses_new_format_cache_version(self):
        self.service.coach(self.problem_id, "pseudocode")
        self.assertIn("只能放在一个 ```text", self.fake_client.messages[-1]["content"])
        self.assertIsNotNone(self.service.db.get_coach_output(self.problem_id, "v4:pseudocode"))
        self.assertIsNone(self.service.db.get_coach_output(self.problem_id, "v3:pseudocode"))

    def test_coaching_continues_until_completion_marker(self):
        client = ContinuingFakeClient()
        self.service.client = client
        result = self.service.coach(self.problem_id, "approach")
        self.assertEqual(client.call_count, 2)
        self.assertIn("这里继续补充", result["content"])
        self.assertNotIn("[回答完毕]", result["content"])

    def test_recap_returns_recorded_metrics_and_is_cached(self):
        first = self.service.recap(self.problem_id)
        second = self.service.recap(self.problem_id)
        self.assertEqual(first["metrics"]["record_count"], 1)
        self.assertEqual(first["metrics"]["submission_count"], 0)
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])

    def test_review_flow_updates_next_date(self):
        scheduled = self.service.schedule_review(self.problem_id)
        self.assertTrue(scheduled["nextReview"])
        reviewed = self.service.record_review(self.problem_id, {
            "score": 2, "hintUsed": True, "notes": "断链位置不熟",
        })
        self.assertEqual(reviewed["nextReview"], (date.today() + timedelta(days=4)).isoformat())
        detail = self.service.db.problem_detail(self.problem_id)
        self.assertEqual(detail["reviews"][0]["notes"], "断链位置不熟")


if __name__ == "__main__":
    unittest.main()
