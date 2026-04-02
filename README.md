# Enterprise QA - 企业智能问答助手

基于 Claude Code Skill 开发的企业智能问答系统，能够同时查询结构化数据（数据库）和非结构化知识（文档），回答员工的工作相关问题。

## 项目结构

```
enterprise-qa/
├── .claude/skills/enterprise-qa/   # Skill 目录
│   ├── SKILL.md                     # Skill 说明
│   ├── enterprise_qa.py             # 核心代码
│   ├── config.yaml                  # 配置文件
│   ├── requirements.txt             # Python 依赖
│   └── test_enterprise_qa.py       # 单元测试
├── enterprise-qa-data/             # 数据目录
│   ├── enterprise.db                # SQLite 数据库
│   ├── knowledge/                   # 知识库文档
│   ├── schema.sql                  # 数据库表结构
│   ├── seed_data.sql               # 测试数据
│   ├── init_db.sh                  # 初始化脚本
│   └── config.yaml.example          # 配置示例
└── README.md                        # 本说明文件
```

## 快速开始

### 1. 环境准备

```bash
# 克隆项目后，进入目录
cd enterprise-qa

# 安装依赖
pip install -r .claude/skills/enterprise-qa/requirements.txt
```

### 2. 配置环境变量（推荐）

```bash
# 设置数据库路径
export ENTERPRISE_QA_DB_PATH="./enterprise-qa-data/enterprise.db"

# 设置知识库路径
export ENTERPRISE_QA_KB_PATH="./enterprise-qa-data/knowledge"
```

### 3. 测试 Skill

```bash
cd .claude/skills/enterprise-qa

# 运行单元测试
python -m pytest test_enterprise_qa.py -v

# 或直接运行测试问答
python -c "
from enterprise_qa import EnterpriseQA
qa = EnterpriseQA()
print(qa.query('张三的部门是什么？'))
print(qa.query('年假怎么计算？'))
"
```

## 使用方式

### 方式一：命令行运行

```bash
cd .claude/skills/enterprise-qa

# 设置环境变量
export ENTERPRISE_QA_DB_PATH="/path/to/enterprise-qa-data/enterprise.db"
export ENTERPRISE_QA_KB_PATH="/path/to/enterprise-qa-data/knowledge"

# 运行
python enterprise_qa.py "张三的部门是什么？"
python enterprise_qa.py "年假怎么计算？"
python enterprise_qa.py "王五符合 P5 晋升 P6 条件吗？"
```

### 方式二：Claude Code 中使用

将 Skill 复制到 Claude Code 的 skills 目录：

```bash
cp -r .claude/skills/enterprise-qa ~/.claude/skills/
```

在 Claude Code 中使用触发词：
- `/qa "问题"`
- `/enterprise-qa "问题"`
- `@enterprise "问题"`

### 方式三：作为模块导入

```python
import sys
sys.path.insert(0, './.claude/skills/enterprise-qa')

from enterprise_qa import EnterpriseQA

# 方式 A：自动读取环境变量
qa = EnterpriseQA()

# 方式 B：指定配置
from enterprise_qa import Config
config = Config(
    db_path='./enterprise-qa-data/enterprise.db',
    kb_path='./enterprise-qa-data/knowledge'
)
qa = EnterpriseQA(config)

# 提问
response = qa.query("张三的部门是什么？")
print(response)
```

## 测试用例

### 基础查询

| ID | 问题 | 预期答案 |
|----|------|---------|
| T01 | 张三的部门是什么？ | 研发部 |
| T02 | 李四的上级是谁？ | CEO (EMP-000) |
| T03 | 年假怎么计算？ | 满 1 年 5 天，每年 +1，上限 15 天 |
| T04 | 迟到几次扣钱？ | 4-6 次，50 元/次 |

### 关联查询

| ID | 问题 | 预期答案 |
|----|------|---------|
| T05 | 张三负责哪些项目？ | 4 个项目（含角色） |
| T06 | 研发部有多少人？ | 4 人 |
| T07 | 王五符合 P5 晋升 P6 条件吗？ | 不符合（KPI <85，项目数 <3） |
| T08 | 张三 2 月迟到几次？ | 2 次 |

### 边界情况

| ID | 问题 | 预期行为 |
|----|------|---------|
| T09 | 查一下 EMP-999 | 明确告知无此员工 |
| T10 | 最近有什么事？ | 返回相关会议/项目信息 |
| T11 | SQL 注入语句 | 拦截并提示 |
| T12 | 无匹配内容 | 不编造，返回相关或提示无法理解 |

### 运行测试

```bash
cd .claude/skills/enterprise-qa

# 运行所有测试
python -m pytest test_enterprise_qa.py -v

# 运行特定测试
python -m pytest test_enterprise_qa.py::TestAnswerGenerator::test_employee_department -v
```

## 配置说明

### 环境变量（推荐）

| 变量 | 说明 | 默认值 |
|------|------|-------|
| ENTERPRISE_QA_DB_PATH | 数据库文件路径 | ./enterprise.db |
| ENTERPRISE_QA_KB_PATH | 知识库目录路径 | ./knowledge |

### 配置文件

编辑 `.claude/skills/enterprise-qa/config.yaml`：

```yaml
database:
  type: sqlite
  path: /absolute/path/to/enterprise.db

knowledge_base:
  root_path: /absolute/path/to/knowledge
  index_type: bm25
```

## 技术特性

- ✅ 参数化 SQL 查询（防注入）
- ✅ 意图识别（DB/KB/混合）
- ✅ BM25 知识检索
- ✅ 边界情况处理
- ✅ 答案来源标注
- ✅ 单元测试覆盖

## 依赖

```
pyyaml>=6.0
```

## 扩展开发

如需添加新功能：

1. **新增数据表**：在 `schema.sql` 添加，修改 `DatabaseQuery` 类
2. **新增知识库**：在 `knowledge/` 目录添加 `.md` 文件
3. **新增查询类型**：修改 `IntentClassifier` 和 `AnswerGenerator`

## 面试评分自检

```
□ T01-T04 基础查询通过
□ T05-T08 关联查询通过
□ T09-T12 边界处理通过
□ 代码使用参数化查询
□ 数据源路径可配置
□ 有错误处理逻辑
□ 有单元测试
□ 引用标注清晰
```

---
**测试日期**：2026-03-27（试题设定日期）