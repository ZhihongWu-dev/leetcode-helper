from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from leetcode_agent.config import Settings
from leetcode_agent.server import AgentService


class FakeClient:
    def __init__(self):
        self.messages = None

    def chat(self, messages, temperature=0.3, max_tokens=1800):
        self.messages = messages
        return "先检查两个链表长度差是否计算正确。"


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

    def test_recap_returns_recorded_metrics_and_is_cached(self):
        first = self.service.recap(self.problem_id)
        second = self.service.recap(self.problem_id)
        self.assertEqual(first["metrics"]["record_count"], 1)
        self.assertEqual(first["metrics"]["submission_count"], 0)
        self.assertFalse(first["cached"])
        self.assertTrue(second["cached"])


if __name__ == "__main__":
    unittest.main()
