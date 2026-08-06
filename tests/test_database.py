from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from leetcode_agent.database import Database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = TemporaryDirectory()
        self.db = Database(Path(self.temp_dir.name) / "test.db")

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_problem_and_conversation_roundtrip(self):
        problem_id = self.db.add_problem("Two Sum", "LeetCode", language="Python", learner_thoughts="暴力枚举")
        self.db.add_message(problem_id, "solve", "user", "怎么优化？")
        problem = self.db.get_problem(problem_id)
        self.assertEqual(problem.title, "Two Sum")
        self.assertEqual(self.db.conversation(problem_id, "solve"), [{"role": "user", "content": "怎么优化？"}])

    def test_review_schedule(self):
        problem_id = self.db.add_problem("Binary Search")
        next_review = self.db.record_review(problem_id, score=2, hint_used=1)
        self.assertEqual(next_review, (date.today() + timedelta(days=4)).isoformat())
        self.assertEqual(self.db.get_problem(problem_id).next_review, next_review)

    def test_due_problem(self):
        problem_id = self.db.add_problem("DFS")
        self.db.schedule_first_review(problem_id, days=0)
        self.assertEqual([p.id for p in self.db.due_problems()], [problem_id])

    def test_browser_capture_updates_problem_and_adds_snapshots(self):
        first_id, first_snapshot = self.db.save_browser_capture(
            title="Two Sum", platform="LeetCode", url="https://leetcode.com/problems/two-sum/",
            language="Python", statement="Find two numbers", code="class Solution: pass",
            statement_images=[{"src": "https://assets.leetcode.com/example.png", "alt": "Example"}],
        )
        second_id, second_snapshot = self.db.save_browser_capture(
            title="1. Two Sum", platform="LeetCode", url="https://leetcode.com/problems/two-sum/",
            language="Python", statement="Find two numbers", code="class Solution:\n    def twoSum(self): pass",
        )
        self.assertEqual(first_id, second_id)
        self.assertGreater(second_snapshot, first_snapshot)
        self.assertIn("twoSum", self.db.latest_snapshot(first_id)["code"])
        self.assertIn("example.png", self.db.problem_detail(first_id)["problem"]["statement_images"])

    def test_library_and_problem_detail(self):
        problem_id, _ = self.db.save_browser_capture(
            title="Rotate List", platform="LeetCode CN", url="https://leetcode.cn/problems/rotate-list/",
            language="Python3", statement="Rotate", code="def rotateRight(): pass",
        )
        library = self.db.library_problems()
        detail = self.db.problem_detail(problem_id)
        self.assertEqual(library[0]["snapshot_count"], 1)
        self.assertEqual(detail["problem"]["title"], "Rotate List")
        self.assertEqual(detail["snapshots"][0]["language"], "Python3")


if __name__ == "__main__":
    unittest.main()
