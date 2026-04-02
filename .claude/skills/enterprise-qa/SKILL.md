# 企业智能问答助手 Skill

## 触发词
- `/qa`
- `/enterprise-qa`
- `@enterprise`

## 描述
企业智能问答助手，能够同时查询结构化数据（员工信息、项目记录、考勤数据等）和非结构化知识（公司制度、技术文档、会议纪要等），回答员工的各种工作相关问题。

## 功能特点
- 纯数据库查询：员工信息、项目、考勤、绩效等
- 纯知识库查询：制度文档、FAQ、会议纪要等
- 混合查询：需要同时查询数据库和知识库（如晋升条件判断）
- 安全的数据查询：参数化 SQL，防止注入
- 答案可追溯：标注数据来源

## 使用示例
```
/qa "张三的部门是什么？"
/qa "年假怎么计算？"
/qa "王五符合 P5 晋升 P6 条件吗？"
/qa "研发部有多少人？"
/qa "张三 2 月迟到几次？"
```

## 配置
通过环境变量配置数据源：
- `ENTERPRISE_QA_DB_PATH`: 数据库路径（默认: ./enterprise.db）
- `ENTERPRISE_QA_KB_PATH`: 知识库路径（默认: ./knowledge）

## 数据源
- **数据库**：`enterprise-qa-data/enterprise.db` (SQLite)
- **知识库**：`enterprise-qa-data/knowledge/`

## 测试
```bash
cd .claude/skills/enterprise-qa
python -m pytest test_enterprise_qa.py -v
```

## 依赖
- Python 3.10+
- pyyaml