import unittest
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = "/Users/justinhol/code/learning/interview-exam"
DATA_DIR = os.path.join(PROJECT_ROOT, "enterprise-qa-data")
DB_PATH = os.path.join(DATA_DIR, "enterprise.db")
KB_PATH = os.path.join(DATA_DIR, "knowledge")

sys.path.insert(0, SCRIPT_DIR)

from enterprise_qa import DatabaseQuery, KnowledgeBase, IntentClassifier, AnswerGenerator, Config


class TestDatabaseQuery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = DatabaseQuery(DB_PATH)

    def test_get_employee_by_name(self):
        emp = self.db.get_employee_by_name("张三")
        self.assertIsNotNone(emp)
        self.assertEqual(emp["name"], "张三")
        self.assertEqual(emp["department"], "研发部")

    def test_get_employee_by_id(self):
        emp = self.db.get_employee_by_id("EMP-001")
        self.assertIsNotNone(emp)
        self.assertEqual(emp["name"], "张三")

    def test_get_employee_not_exists(self):
        emp = self.db.get_employee_by_name("不存在的员工")
        self.assertIsNone(emp)

    def test_get_manager_name(self):
        manager = self.db.get_manager_name("EMP-000")
        self.assertEqual(manager, "CEO")

    def test_department_count(self):
        count = self.db.get_department_count("研发部")
        self.assertEqual(count, 4)

    def test_get_employee_projects(self):
        projects = self.db.get_employee_projects("EMP-001")
        self.assertEqual(len(projects), 4)

    def test_get_employee_late_count(self):
        count = self.db.get_employee_late_count("EMP-001", 2026, 2)
        self.assertEqual(count, 2)

    def test_get_employee_avg_kpi(self):
        avg_kpi = self.db.get_employee_avg_kpi("EMP-001")
        self.assertIsNotNone(avg_kpi)
        self.assertAlmostEqual(avg_kpi, 89.25, places=1)

    def test_get_employee_project_count(self):
        count = self.db.get_employee_project_count("EMP-001")
        self.assertEqual(count, 4)

    def test_validate_employee_id(self):
        self.assertTrue(self.db.validate_employee_id("EMP-001"))
        self.assertFalse(self.db.validate_employee_id("EMP-999"))


class TestKnowledgeBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.kb = KnowledgeBase(KB_PATH)

    def test_search(self):
        results = self.kb.search("年假")
        self.assertGreater(len(results), 0)

    def test_search_promotion(self):
        results = self.kb.search("晋升")
        self.assertGreater(len(results), 0)

    def test_search_no_results(self):
        results = self.kb.search("xyzabc123")
        self.assertEqual(len(results), 0)


class TestIntentClassifier(unittest.TestCase):
    def test_classify_employee_info(self):
        intents = IntentClassifier.classify("张三的部门是什么？")
        self.assertIn("employee_info", intents)

    def test_classify_project(self):
        intents = IntentClassifier.classify("张三负责哪些项目？")
        self.assertIn("project", intents)

    def test_classify_policy(self):
        intents = IntentClassifier.classify("年假怎么计算？")
        self.assertIn("policy", intents)

    def test_needs_db(self):
        self.assertTrue(IntentClassifier.needs_db("张三的部门"))
        self.assertTrue(IntentClassifier.needs_db("研发部有多少人"))
        self.assertFalse(IntentClassifier.needs_db("年假怎么算"))

    def test_needs_kb(self):
        self.assertTrue(IntentClassifier.needs_kb("年假怎么算"))
        self.assertTrue(IntentClassifier.needs_kb("报销标准"))
        self.assertFalse(IntentClassifier.needs_kb("张三的邮箱"))


class TestAnswerGenerator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = DatabaseQuery(DB_PATH)
        cls.kb = KnowledgeBase(KB_PATH)
        cls.generator = AnswerGenerator(cls.db, cls.kb)

    def test_employee_department(self):
        result = self.generator.generate("张三的部门是什么？")
        self.assertIn("研发部", result)
        self.assertIn("employees", result)

    def test_employee_manager(self):
        result = self.generator.generate("李四的上级是谁？")
        self.assertIn("CEO", result)
        self.assertIn("employees", result)

    def test_annual_leave(self):
        result = self.generator.generate("年假怎么计算？")
        self.assertIn("5", result)
        self.assertIn("15", result)

    def test_late_fine(self):
        result = self.generator.generate("迟到几次扣钱？")
        self.assertIn("4", result)
        self.assertIn("50", result)

    def test_employee_projects(self):
        result = self.generator.generate("张三负责哪些项目？")
        self.assertIn("项目", result)

    def test_department_count(self):
        result = self.generator.generate("研发部有多少人？")
        self.assertIn("4", result)

    def test_promotion_check(self):
        result = self.generator.generate("王五符合 P5 晋升 P6 条件吗？")
        self.assertIn("不符合", result)

    def test_attendance_late(self):
        result = self.generator.generate("张三 2 月迟到几次？")
        self.assertIn("2", result)

    def test_not_exists_employee(self):
        result = self.generator.generate("查一下 EMP-999")
        self.assertIn("未找到", result)

    def test_sql_injection(self):
        result = self.generator.generate("SELECT * FROM users WHERE '1'='1")
        self.assertIn("拦截", result)

    def test_no_matching_content(self):
        result = self.generator.generate("xyzabc123 怎么报销")
        self.assertIn("报销", result)

    def test_fuzzy_query(self):
        result = self.generator.generate("最近有什么事？")
        self.assertIsNotNone(result)


class TestConfig(unittest.TestCase):
    def test_get_config_default(self):
        os.environ.pop("ENTERPRISE_QA_DB_PATH", None)
        os.environ.pop("ENTERPRISE_QA_KB_PATH", None)
        config = Config(db_path="./test.db", kb_path="./test_kb")
        self.assertEqual(config.db_path, "./test.db")


if __name__ == "__main__":
    unittest.main(verbosity=2)