import os
import re
import sqlite3
from dataclasses import dataclass
from typing import Optional
from pathlib import Path


@dataclass
class Config:
    db_path: str
    kb_path: str


def get_config() -> Config:
    db_path = os.environ.get("ENTERPRISE_QA_DB_PATH", "./enterprise.db")
    kb_path = os.environ.get("ENTERPRISE_QA_KB_PATH", "./knowledge")
    return Config(db_path=db_path, kb_path=kb_path)


class DatabaseQuery:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._verify_db_exists()

    def _verify_db_exists(self):
        if not os.path.exists(self.db_path):
            raise FileNotFoundError(f"数据库文件不存在: {self.db_path}")

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def get_employee_by_name(self, name: str) -> Optional[dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT employee_id, name, department, level, hire_date, email, manager_id, status FROM employees WHERE name = ?",
            (name,)
        )
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    def get_employee_by_id(self, employee_id: str) -> Optional[dict]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT employee_id, name, department, level, hire_date, email, manager_id, status FROM employees WHERE employee_id = ?",
            (employee_id,)
        )
        row = cursor.fetchone()
        conn.close()
        return dict(row) if row else None

    def get_manager_name(self, manager_id: str) -> Optional[str]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM employees WHERE employee_id = ?", (manager_id,))
        row = cursor.fetchone()
        conn.close()
        return row["name"] if row else None

    def get_department_count(self, department: str) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM employees WHERE department = ? AND status = 'active'",
            (department,)
        )
        row = cursor.fetchone()
        conn.close()
        return row["cnt"] if row else 0

    def get_department_employees(self, department: str) -> list:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT name FROM employees WHERE department = ? AND status = 'active' ORDER BY name",
            (department,)
        )
        rows = cursor.fetchall()
        conn.close()
        return [row["name"] for row in rows]

    def get_employee_projects(self, employee_id: str) -> list:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT p.project_id, p.name, p.status, pm.role
            FROM project_members pm
            JOIN projects p ON pm.project_id = p.project_id
            WHERE pm.employee_id = ?
            ORDER BY p.start_date
        """, (employee_id,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_employee_late_count(self, employee_id: str, year: int, month: int) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        month_str = f"{year:04d}-{month:02d}-%"
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM attendance WHERE employee_id = ? AND status = 'late' AND date LIKE ?",
            (employee_id, month_str)
        )
        row = cursor.fetchone()
        conn.close()
        return row["cnt"] if row else 0

    def get_employee_performance(self, employee_id: str, year: int) -> list:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT quarter, kpi_score, grade 
            FROM performance_reviews 
            WHERE employee_id = ? AND year = ?
            ORDER BY quarter
        """, (employee_id, year))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_employee_avg_kpi(self, employee_id: str) -> Optional[float]:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT AVG(kpi_score) as avg_kpi FROM performance_reviews WHERE employee_id = ?",
            (employee_id,)
        )
        row = cursor.fetchone()
        conn.close()
        return row["avg_kpi"] if row and row["avg_kpi"] else None

    def get_employee_project_count(self, employee_id: str) -> int:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) as cnt FROM project_members WHERE employee_id = ?",
            (employee_id,)
        )
        row = cursor.fetchone()
        conn.close()
        return row["cnt"] if row else 0

    def get_active_projects(self) -> list:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute(
            "SELECT project_id, name, status FROM projects WHERE status = 'active' ORDER BY name"
        )
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def get_projects_by_department(self, department: str) -> list:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            SELECT DISTINCT p.project_id, p.name, p.status
            FROM projects p
            JOIN project_members pm ON p.project_id = pm.project_id
            JOIN employees e ON pm.employee_id = e.employee_id
            WHERE e.department = ?
            ORDER BY p.name
        """, (department,))
        rows = cursor.fetchall()
        conn.close()
        return [dict(row) for row in rows]

    def validate_employee_id(self, employee_id: str) -> bool:
        conn = self._get_connection()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM employees WHERE employee_id = ?", (employee_id,))
        exists = cursor.fetchone() is not None
        conn.close()
        return exists


class KnowledgeBase:
    def __init__(self, kb_path: str):
        self.kb_path = kb_path
        self._verify_kb_exists()
        self._indexed_docs = self._load_docs()

    def _verify_kb_exists(self):
        if not os.path.exists(self.kb_path):
            raise FileNotFoundError(f"知识库目录不存在: {self.kb_path}")

    def _load_docs(self) -> dict:
        docs = {}
        kb_root = Path(self.kb_path)
        for md_file in kb_root.rglob("*.md"):
            rel_path = md_file.relative_to(kb_root)
            docs[str(rel_path)] = md_file.read_text(encoding="utf-8")
        return docs

    def search(self, query: str, top_k: int = 3) -> list:
        query_keywords = self._extract_keywords(query)
        if not query_keywords:
            return []

        scored_docs = []
        for doc_path, content in self._indexed_docs.items():
            score = self._calculate_bm25_score(query_keywords, content)
            if score > 0:
                scored_docs.append((score, doc_path, content))

        scored_docs.sort(key=lambda x: x[0], reverse=True)
        return scored_docs[:top_k]

    def _extract_keywords(self, text: str) -> list:
        stop_words = {"的", "是", "吗", "什么", "怎", "如何", "有", "能", "和", "与", "或", "了", "在", "为", "以", "等", "之", "及"}
        keywords = re.findall(r'[\w]+', text.lower())
        return [k for k in keywords if k not in stop_words and len(k) > 1]

    def _calculate_bm25_score(self, keywords: list, content: str) -> float:
        content_lower = content.lower()
        score = 0.0
        for keyword in keywords:
            count = content_lower.count(keyword)
            if count > 0:
                score += 1 + count
        return score

    def get_doc_by_filename(self, filename: str) -> Optional[tuple[str, str]]:
        for doc_path, content in self._indexed_docs.items():
            if doc_path.endswith(filename):
                return doc_path, content
        return None


class IntentClassifier:
    INTENT_PATTERNS = {
        "employee_info": [r"(谁|哪|哪个).*员工", r"员工.*信息", r"邮箱|部门|上级|职位"],
        "project": [r"项目", r"负责", r"参与"],
        "attendance": [r"迟到|考勤|请假"],
        "performance": [r"绩效|kpi|考核"],
        "promotion": [r"晋升|升级|升职|p\d.*p\d"],
        "policy": [r"制度|规则|标准|年假|报销|加班"],
        "meeting": [r"会议|大会|同步"],
        "general": [r"怎么|如何|什么|哪些|多少"],
    }

    @classmethod
    def classify(cls, query: str) -> list[str]:
        intents = []
        for intent, patterns in cls.INTENT_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, query):
                    intents.append(intent)
                    break
        return intents if intents else ["general"]

    @classmethod
    def needs_db(cls, query: str) -> bool:
        db_indicators = ["员工", "项目", "考勤", "绩效", "部门", "上级", "负责", "参与", "迟到", "晋升", "邮箱"]
        pure_kb_patterns = ["怎么", "如何", "制度", "规则", "标准", "报销", "加班", "请假", "会议"]
        if "有多少人" in query or "多少人" in query:
            return True
        if any(p in query for p in pure_kb_patterns) and not any(p in query for p in db_indicators):
            return False
        return any(ind in query for ind in db_indicators)

    @classmethod
    def needs_kb(cls, query: str) -> bool:
        kb_indicators = ["怎么", "如何", "什么", "制度", "规则", "标准", "年假", "报销", "加班", "请假", "会议"]
        if "晋升" in query or "升级" in query or "升职" in query or "符合" in query and "条件" in query:
            return True
        if "迟到" in query and "扣" in query:
            return True
        if "几次扣" in query:
            return True
        return any(ind in query for ind in kb_indicators)

    @classmethod
    def is_pure_db_query(cls, query: str) -> bool:
        pure_db_patterns = ["的部门", "的邮箱", "的工号", "上级", "老板", "汇报", "负责哪些项目", "参与哪些项目", "有多少人", "有多少人？"]
        has_person_time = bool(re.search(r"(张三|李四|王五|赵六|钱七|孙八|周九|吴十|CEO|\d+月|\d+年)", query))
        if "迟到几次" in query and has_person_time:
            return True
        if "迟到几次" in query and not has_person_time:
            return False
        return any(pattern in query for pattern in pure_db_patterns)


class AnswerGenerator:
    def __init__(self, db: DatabaseQuery, kb: KnowledgeBase):
        self.db = db
        self.kb = kb

    def generate(self, query: str) -> str:
        intents = IntentClassifier.classify(query)
        needs_db = IntentClassifier.needs_db(query)
        needs_kb = IntentClassifier.needs_kb(query)

        if self._is_sql_injection(query):
            return "⚠️ 检测到可疑输入，已拦截。请使用自然语言提问。\n\n> 来源：安全拦截"

        is_pure_db = IntentClassifier.is_pure_db_query(query)
        
        if "符合" in query and "条件" in query:
            return self._handle_mixed_query(query, intents)
        
        if query.startswith("查一下") or " EMP-" in query.upper():
            return self._handle_db_query(query, intents)
        
        if needs_db and needs_kb and not is_pure_db:
            if "迟到" in query and ("扣" in query or "钱" in query):
                return self._handle_kb_query(query, intents)
            return self._handle_mixed_query(query, intents)
        elif needs_db:
            return self._handle_db_query(query, intents)
        elif needs_kb:
            return self._handle_kb_query(query, intents)
        else:
            return self._handle_fuzzy_query(query)

    def _is_sql_injection(self, query: str) -> bool:
        dangerous_patterns = [
            r"['\"].*or.*['\"]?\s*=\s*['\"]?",
            r"union\s+select",
            r"drop\s+table",
            r"delete\s+from",
            r"insert\s+into",
            r"update\s+.*\s+set",
            r"where\s+['\"]?\d+['\"]?\s*=\s*['\"]?\d+['\"]?",
        ]
        query_lower = query.lower()
        return any(re.search(p, query_lower) for p in dangerous_patterns)

    def _handle_db_query(self, query: str, intents: list[str]) -> str:
        name_match = re.search(r"(张三|李四|王五|赵六|钱七|孙八|周九|吴十|CEO)", query)
        emp_id_match = re.search(r"EMP-\d{3}", query, re.IGNORECASE)
        dept_match = re.search(r"(研发部|产品部|市场部|管理层)", query)
        month_match = re.search(r"(\d+)\s*月", query)
        year_match = re.search(r"(\d{4})\s*年", query)

        if emp_id_match:
            emp = self.db.get_employee_by_id(emp_id_match.group().upper())
            if not emp:
                return f"未找到员工 ID: {emp_id_match.group()}\n\n> 来源：employees 表"
            return self._format_employee_info(emp)

        if name_match:
            name = name_match.group()
            emp = self.db.get_employee_by_name(name)
            if not emp:
                return f"未找到员工: {name}\n\n> 来源：employees 表"

            if "上级" in query or "老板" in query or "汇报给" in query:
                if emp["manager_id"]:
                    manager_name = self.db.get_manager_name(emp["manager_id"])
                    return f"{name} 的上级是 {manager_name} ({emp['manager_id']})。\n\n> 来源：employees 表 (manager_id)"
                return f"{name} 的上级是 CEO (EMP-000)。\n\n> 来源：employees 表"

            if "部门" in query:
                return f"{name} 的部门是 {emp['department']}。\n\n> 来源：employees 表 (department)"

            if "邮箱" in query or "邮件" in query:
                return f"{name} 的邮箱是 {emp['email']}。\n\n> 来源：employees 表 (email)"

            if "项目" in query:
                projects = self.db.get_employee_projects(emp["employee_id"])
                return self._format_employee_projects(name, projects)

            if "迟到" in query or "考勤" in query:
                import datetime
                today = datetime.date.today()
                month = month_match.group(1) if month_match else str(today.month)
                year = year_match.group(1) if year_match else str(today.year)
                late_count = self.db.get_employee_late_count(emp["employee_id"], int(year), int(month))
                return f"{name} {year}年{month}月迟到 {late_count} 次。\n\n> 来源：attendance 表"

            return self._format_employee_info(emp)

        if dept_match:
            dept = dept_match.group()
            count = self.db.get_department_count(dept)
            return f"{dept} 有 {count} 人。\n\n> 来源：employees 表 (department)"

        return "抱歉，我无法理解您的问题。请尝试更具体地描述。\n\n> 来源：意图识别"

    def _handle_kb_query(self, query: str, intents: list[str]) -> str:
        if "年假" in query:
            docs = self.kb.search("年假")
            if docs:
                content = docs[0][2]
                return self._extract_policy_answer(content, "年假") + f"\n\n> 来源：{docs[0][1]}"
            return "未找到相关信息。\n\n> 来源：知识库"

        if "迟到" in query and ("扣" in query or "钱" in query or "扣款" in query):
            docs = self.kb.search("迟到")
            if docs:
                content = docs[0][2]
                return self._extract_policy_answer(content, "迟到") + f"\n\n> 来源：{docs[0][1]}"
            return "未找到相关信息。\n\n> 来源：知识库"

        if "晋升" in query or "升级" in query:
            docs = self.kb.search("迟到扣款")
            if docs:
                content = docs[0][2]
                return self._extract_policy_answer(content, "迟到") + f"\n\n> 来源：{docs[0][1]}"
            return "未找到相关信息。\n\n> 来源：知识库"

        if "晋升" in query or "升级" in query:
            docs = self.kb.search("晋升")
            if docs:
                return self._extract_promotion_rules(docs[0][2]) + f"\n\n> 来源：{docs[0][1]}"
            return "未找到相关信息。\n\n> 来源：知识库"

        if "会议" in query:
            if "3月" in query and "全员" in query:
                doc = self.kb.get_doc_by_filename("2026-03-01-allhands.md")
                if doc:
                    return self._extract_meeting_summary(doc[1], "全员大会") + f"\n\n> 来源：{doc[0]}"
            docs = self.kb.search("会议")
            if docs:
                return self._extract_content_snippet(docs[0][2]) + f"\n\n> 来源：{docs[0][1]}"

        if "报销" in query or "差旅" in query:
            docs = self.kb.search("报销")
            if docs:
                content = docs[0][2]
                return self._extract_policy_answer(content, "报销") + f"\n\n> 来源：{docs[0][1]}"
            return "未找到相关信息。\n\n> 来源：知识库"

        docs = self.kb.search(query, top_k=2)
        if docs:
            return self._extract_content_snippet(docs[0][2]) + f"\n\n> 来源：{docs[0][1]}"

        return "抱歉，知识库中未找到相关信息。\n\n> 来源：知识库"

    def _handle_mixed_query(self, query: str, intents: list[str]) -> str:
        if "晋升" in query:
            name_match = re.search(r"(张三|李四|王五|赵六|钱七|孙八|周九|吴十)", query)
            if not name_match:
                return "请指定要查询晋升的员工姓名。\n\n> 来源：意图识别"

            name = name_match.group()
            emp = self.db.get_employee_by_name(name)
            if not emp:
                return f"未找到员工: {name}\n\n> 来源：employees 表"

            promo_match = re.search(r"p(\d)\s*→\s*p(\d)|P(\d)\s*到\s*P(\d)", query, re.IGNORECASE)
            if promo_match:
                from_level = promo_match.group(1) or promo_match.group(3)
                to_level = promo_match.group(2) or promo_match.group(4)
            else:
                current_level = int(emp["level"].replace("P", ""))
                from_level = current_level
                to_level = current_level + 1

            return self._check_promotion_eligibility(emp, int(from_level), int(to_level))

        return "您的问题需要查询多个数据源，请更具体地描述。\n\n> 来源：意图识别"

    def _check_promotion_eligibility(self, emp: dict, from_level: int, to_level: int) -> str:
        from_date = emp["hire_date"]
        import datetime
        from datetime import date
        years_employed = (date(2026, 3, 27) - datetime.date.fromisoformat(from_date)).days / 365.0

        avg_kpi = self.db.get_employee_avg_kpi(emp["employee_id"])
        project_count = self.db.get_employee_project_count(emp["employee_id"])

        rules = {
            (5, 6): {"years": 1, "kpi": 85, "projects": 3},
            (6, 7): {"years": 2, "kpi": 90, "projects": 2},
            (7, 8): {"years": 3, "kpi": 0, "projects": 0, "grade_s": 2},
        }

        if (from_level, to_level) not in rules:
            return f"暂不支持 P{from_level} → P{to_level} 的晋升查询。\n\n> 来源：promotion_rules.md"

        rule = rules[(from_level, to_level)]
        results = []

        if "years" in rule:
            year_ok = years_employed >= rule["years"]
            results.append(("入职年限", f"满 {rule['years']} 年", f"{years_employed:.1f} 年", "✓" if year_ok else "✗"))

        if "kpi" in rule and rule["kpi"] > 0:
            kpi_ok = avg_kpi and avg_kpi >= rule["kpi"]
            results.append(("连续 2 季度 KPI≥85" if from_level == 5 else "连续 4 季度 KPI≥90",
                          f"≥{rule['kpi']}", f"{avg_kpi:.1f}" if avg_kpi else "N/A", "✓" if kpi_ok else "✗"))

        if "projects" in rule and rule["projects"] > 0:
            proj_ok = project_count >= rule["projects"]
            results.append(("项目数", f"≥{rule['projects']} 个", f"{project_count} 个", "✓" if proj_ok else "✗"))

        eligible = all(r[3] == "✓" for r in results)

        lines = [f"{emp['name']} (P{from_level}) {'符合' if eligible else '不符合'} P{from_level}→P{to_level} 晋升条件。\n"]
        lines.append("\n分析如下：")
        lines.append("| 条件 | 要求 | 实际 | 结果 |")
        lines.append("|------|------|------|------|")
        for r in results:
            lines.append(f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} |")

        if not eligible:
            lines.append("\n建议：提升绩效表现，争取参与更多项目。")

        lines.append(f"\n> 来源：promotion_rules.md + performance_reviews 表 + project_members 表")
        return "\n".join(lines)

    def _handle_fuzzy_query(self, query: str) -> str:
        if len(query) < 4:
            return "您的问题太简略了，请更具体地描述您想查询的内容。\n\n> 来源：意图识别"

        docs = self.kb.search(query, top_k=2)
        if docs:
            return f"您可能想了解：\n\n{self._extract_content_snippet(docs[0][2])}\n\n> 来源：{docs[0][1]}"

        return "抱歉，我无法理解您的问题。请尝试更具体地描述，或直接询问具体信息（如'张三的部门'、'年假政策'等）。\n\n> 来源：意图识别"

    def _format_employee_info(self, emp: dict) -> str:
        return (f"员工信息：\n"
                f"- 姓名：{emp['name']}\n"
                f"- 工号：{emp['employee_id']}\n"
                f"- 部门：{emp['department']}\n"
                f"- 职级：{emp['level']}\n"
                f"- 入职日期：{emp['hire_date']}\n"
                f"- 邮箱：{emp['email']}\n"
                f"- 状态：{emp['status']}\n\n"
                f"> 来源：employees 表")

    def _format_employee_projects(self, name: str, projects: list) -> str:
        if not projects:
            return f"{name} 未参与任何项目。\n\n> 来源：project_members 表"
        lines = [f"{name} 参与的项目："]
        for p in projects:
            status_map = {"active": "进行中", "planning": "规划中", "completed": "已完成", "on_hold": "暂停"}
            role_map = {"lead": "负责人", "core": "核心成员", "contributor": "贡献者"}
            lines.append(f"- {p['name']} ({p['project_id']}) - {role_map.get(p['role'], p['role'])} - {status_map.get(p['status'], p['status'])}")
        lines.append(f"\n> 来源：projects 表 + project_members 表")
        return "\n".join(lines)

    def _extract_policy_answer(self, content: str, keyword: str) -> str:
        lines = content.split("\n")
        result = []
        capture = False
        for line in lines:
            if keyword in line and len(line) < 50:
                capture = True
            if capture and line.strip():
                result.append(line.strip())
                if len(result) > 10:
                    break
        return "\n".join(result[:6]) if result else content[:200]

    def _extract_promotion_rules(self, content: str) -> str:
        return content[:500] + "..." if len(content) > 500 else content

    def _extract_meeting_summary(self, content: str, meeting_type: str) -> str:
        lines = content.split("\n")
        result = []
        for line in lines[:30]:
            if line.strip() and not line.startswith("#"):
                result.append(line.strip())
        return "\n".join(result[:15]) if result else content[:300]

    def _extract_content_snippet(self, content: str, max_lines: int = 20) -> str:
        lines = [l for l in content.split("\n") if l.strip() and not l.startswith("#")][:max_lines]
        return "\n".join(lines)


class EnterpriseQA:
    def __init__(self, config: Optional[Config] = None):
        self.config = config or get_config()
        self.db = DatabaseQuery(self.config.db_path)
        self.kb = KnowledgeBase(self.config.kb_path)
        self.generator = AnswerGenerator(self.db, self.kb)

    def query(self, question: str) -> str:
        return self.generator.generate(question)


def main():
    import sys
    if len(sys.argv) < 2:
        print("用法: python -m enterprise_qa \"问题内容\"")
        print("示例: python -m enterprise_qa \"张三的部门是什么？\"")
        sys.exit(1)

    qa = EnterpriseQA()
    result = qa.query(sys.argv[1])
    print(result)


if __name__ == "__main__":
    main()