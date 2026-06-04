# LAMMPS 知识图谱仿真推理系统

> 基于知识图谱的分子动力学模拟智能辅助平台  
> **毕业设计代码说明** | 2026-05-27

---

## 📁 项目结构总览（一站式功能→代码索引）

```
E:\lammps_kg_final\
├── .env                                    # 环境变量（API Key / Neo4j连接）
├── README.md                               # ← 本文件
│
├── src\lammps_kg\                          # ★ 主代码包
│   ├── __init__.py
│   │
│   ├── config\                             # 【配置层】
│   │   ├── settings.py                     # 所有配置：路径/Neo4j/LLM/日志
│   │   └── __init__.py
│   │
│   ├── common\                             # 【公共层】
│   │   ├── constants.py                    # 实体/关系/模块常量定义
│   │   ├── types.py                        # Pydantic 数据模型
│   │   ├── logging.py                      # 统一日志配置
│   │   └── __init__.py
│   │
│   ├── data\                               # 【数据访问层 ─ 数据库CRUD】
│   │   ├── user_repo.py                    # SQLite用户系统（注册/登录/头像/权限）
│   │   ├── neo4j_repo.py                   # Neo4j知识图谱读写（导入/查询）
│   │   ├── file_repo.py                    # 文件系统数据管理
│   │   └── __init__.py
│   │
│   ├── services\                           # 【业务服务层 ─ 核心算法】
│   │   ├── preprocessing.py                # 文档预处理（四模块拆分清洗）
│   │   ├── extraction.py                   # LLM实体关系抽取
│   │   ├── augmentation.py                 # 知识增强（材料+规则种子注入）
│   │   ├── reasoning.py                    # 推理服务（基于rules.json的脚本生成）
│   │   ├── evaluation.py                   # 知识图谱质量评估
│   │   ├── llm_client.py                   # DeepSeek API封装（重试/超时）
│   │   └── __init__.py
│   │
│   ├── cli\                                # 【命令行层】
│   │   ├── extract.py                      # 命令行：预处理+抽取
│   │   ├── reason.py                       # 命令行：规则推理+脚本生成
│   │   ├── evaluate.py                     # 命令行：图谱评估
│   │   └── __init__.py
│   │
│   ├── domain\                             # 【领域层（预留）】
│   │   └── __init__.py
│   │
│   └── web\                                # ★★★【Web前端层 ─ 用户界面】
│       ├── app.py                          # ★ 主入口：路由 + 登录门控 + 页面分发
│       ├── auth.py                         # ★ 登录/注册页面UI + 侧边栏头像
│       ├── style.py                        # ★ 全局CSS（玻璃拟态/动画/配色）
│       ├── utils.py                        # Web通用工具（3D可视化/图谱绘制/参数填充）
│       ├── __init__.py
│       │
│       ├── components\                     # 可复用组件（预留）
│       │   └── __init__.py
│       │
│       └── views\                          # ★ 各功能页面
│           ├── knowledge.py                # ★ 知识图谱浏览/查询/可视化
│           ├── simulation.py               # ★ 仿真实验（脚本生成+任务提交+分子可视化）
│           ├── profile.py                  # ★ 个人主页（头像上传/仿真历史）
│           ├── admin.py                    # ★ 管理员页面（用户管理/API配置）
│           └── __init__.py
│
├── reasoning_engine.py                     # ★ 核心推理引擎（材料映射+脚本生成）
├── rules_engine.py                         # ★ 规则引擎（规则匹配+推荐）
├── qa_engine.py                            # ★ 问答引擎（Neo4j+graph.json搜索）
├── jobs.py                                 # ★ 仿真任务管理（提交/监控/结果）
├── Batch_entity_extraction.py              # 批量实体关系抽取脚本
├── evaluate_entities.py                    # 实体抽取质量评估
├── stats_kg.py                             # 知识图谱统计工具
├── validate_experiments.py                 # 实验验证脚本
│
├── triples.json                            # 知识图谱三元组（主数据）
├── rules.json / rules_ai.json              # 推理规则
├── augmented_rules.json                    # 增强规则集
├── augmented_potentials.json               # 材料-势函数映射
├── graph.json / full_graph.json            # QA精简图谱/完整图谱
├── materials_seed.json / rules_seed.json   # 种子数据
├── jobs.json                               # 仿真任务持久化
├── users.db                                # SQLite用户数据库
├── lammps_script_template.txt              # LAMMPS脚本模板
│
├── data\                                   # 运行时数据目录
│   ├── avatars\                            # 用户头像文件
│   └── processed\                          # 预处理结果
│
└── lib\                                    # 前端JS库
    └── vis-9.1.2\                          # vis-network图谱渲染
```

---

## 🔗 功能 → 代码 快速索引（毕设答辩用）

### 一、用户认证系统
| 功能 | 前端文件 | 后端逻辑 |
|------|----------|----------|
| 登录/注册页面 | `src/lammps_kg/web/auth.py` | `src/lammps_kg/data/user_repo.py` (register/login) |
| 登录门控(未登录拦截) | `src/lammps_kg/web/app.py` 第20-35行 | `user_repo.py` (validate_token) |
| 密码加密 | — | `user_repo.py` — SHA256 + salt |
| 角色权限(管理员/普通用户) | `views/admin.py` | `user_repo.py` (is_admin/ensure_admin) |
| 侧边栏头像显示 | `src/lammps_kg/web/auth.py` | `user_repo.py` (get_avatar_base64) |

### 二、知识图谱浏览与查询
| 功能 | 前端文件 | 后端逻辑 |
|------|----------|----------|
| 实体列表浏览 | `src/lammps_kg/web/views/knowledge.py` | Neo4j Cypher: MATCH (n) RETURN ... |
| 三元组关系查询 | `src/lammps_kg/web/views/knowledge.py` | Neo4j Cypher: MATCH (s)-[r]->(o) RETURN ... |
| QA搜索(自然语言) | `src/lammps_kg/web/views/knowledge.py` | `qa_engine.py` (Neo4j + graph.json 双路搜索) |
| 图谱可视化(pyvis) | `src/lammps_kg/web/views/knowledge.py` | `utils.py` — networkx构建 + pyvis渲染 |
| Neo4j连接管理 | `src/lammps_kg/data/neo4j_repo.py` | `config/settings.py` (NEO4J_URI) |

### 三、仿真实验（脚本生成+任务提交）
| 功能 | 前端文件 | 后端逻辑 |
|------|----------|----------|
| 材料选择(单选) | `src/lammps_kg/web/views/simulation.py` | — |
| 系综选择(NVE/NVT/NPT) | `src/lammps_kg/web/views/simulation.py` | — |
| 规则推荐 | `src/lammps_kg/web/views/simulation.py` | `rules_engine.py` |
| 一键生成LAMMPS脚本 | `src/lammps_kg/web/views/simulation.py` | **`reasoning_engine.py`** (核心: 材料→势函数→系综→脚本) |
| 生成脚本自动填入命令框 | `src/lammps_kg/web/views/simulation.py` | — |
| 任务提交/运行 | `src/lammps_kg/web/views/simulation.py` | `jobs.py` |
| 3D分子可视化 | `src/lammps_kg/web/views/simulation.py` | `utils.py` — render_lammps_dump_ultimate (py3Dmol) |
| 推理路径可视化 | `src/lammps_kg/web/views/simulation.py` | `utils.py` — networkx有向图 |
| 能量曲线 | `src/lammps_kg/web/views/simulation.py` | Streamlit line_chart |

### 四、个人主页
| 功能 | 前端文件 | 后端逻辑 |
|------|----------|----------|
| 个人信息卡片 | `src/lammps_kg/web/views/profile.py` | `user_repo.py` (get_profile) |
| 头像上传/裁剪 | `src/lammps_kg/web/views/profile.py` | `user_repo.py` (set_avatar) + PIL |
| 仿真历史记录 | `src/lammps_kg/web/views/profile.py` | `user_repo.py` (get_simulation_history) |

### 五、管理员页面
| 功能 | 前端文件 | 后端逻辑 |
|------|----------|----------|
| 用户列表查看 | `src/lammps_kg/web/views/admin.py` | `user_repo.py` (list_users) |
| 删除用户 | `src/lammps_kg/web/views/admin.py` | `user_repo.py` (delete_user) |
| API Key配置(隐藏) | `src/lammps_kg/web/views/admin.py` | `config/settings.py` |

### 六、全局UI设计系统
| 功能 | 文件 |
|------|------|
| 全局CSS(玻璃拟态/毛玻璃效果) | `src/lammps_kg/web/style.py` |
| 动态背景(渐变漂移+光晕+浮动动画) | `src/lammps_kg/web/style.py` |
| 卡片/按钮/输入框统一样式 | `src/lammps_kg/web/style.py` |
| 响应式布局 | `src/lammps_kg/web/style.py` |
| 侧边栏品牌标识 | `src/lammps_kg/web/auth.py` |

### 七、知识图谱构建流水线（数据处理）
| 阶段 | 核心文件 | 说明 |
|------|----------|------|
| ① 文档预处理 | `src/lammps_kg/services/preprocessing.py` | PDF→四模块拆分→清洗 |
| ② 实体关系抽取 | `src/lammps_kg/services/extraction.py` | LLM(DeepSeek)批量抽取 |
| ③ 知识增强 | `src/lammps_kg/services/augmentation.py` | 材料/规则种子注入 |
| ④ Neo4j导入 | `src/lammps_kg/data/neo4j_repo.py` | 批量写入Cypher |
| ⑤ 质量评估 | `src/lammps_kg/services/evaluation.py` | 实体/关系去重与校验 |

---

## 🏗️ 系统架构图

```
┌─────────────────────────────────────────────────────────┐
│                    用户浏览器                              │
│         http://localhost:8501                            │
└────────────────────┬────────────────────────────────────┘
                     │
                     ▼
┌─────────────────────────────────────────────────────────┐
│               Web 前端层 (Streamlit)                      │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐  │
│  │ 登录注册  │ │ 知识查询  │ │ 仿真实验  │ │ 个人主页  │  │
│  │ auth.py  │ │knowledge │ │simulation│ │profile.py│  │
│  └──────────┘ │   .py    │ │   .py    │ └──────────┘  │
│               └──────────┘ └──────────┘                │
│                    ┌──────────┐                         │
│                    │ 管理员     │                         │
│                    │ admin.py │                         │
│                    └──────────┘                         │
│              全局样式: style.py                           │
└────────┬──────────────┬──────────────┬─────────────────┘
         │              │              │
         ▼              ▼              ▼
┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│  推理引擎层   │ │  业务服务层   │ │  数据访问层   │
│             │ │             │ │             │
│ reasoning   │ │ extraction  │ │ user_repo   │
│ _engine.py  │ │ augmen...   │ │ neo4j_repo  │
│ rules_      │ │ preproc...  │ │ file_repo   │
│ engine.py   │ │ evaluation  │ │             │
│ qa_engine   │ │ llm_client  │ │             │
│   .py       │ │ reasoning   │ │             │
│             │ │   .py       │ │             │
└──────┬──────┘ └──────┬──────┘ └──────┬──────┘
       │               │               │
       └───────────────┼───────────────┘
                       ▼
┌─────────────────────────────────────────────────────────┐
│                  数据存储层                              │
│  ┌──────────────┐         ┌──────────────┐              │
│  │  Neo4j 图数据库 │       │  SQLite      │              │
│  │  2978 节点     │       │  users.db    │              │
│  │  3951 关系     │       │  用户/头像    │              │
│  └──────────────┘         └──────────────┘              │
└─────────────────────────────────────────────────────────┘
```

---

## 🔑 关键数据流

### 流1：用户仿真脚本生成
```
用户在页面选 [材料=Al] + [系综=NVT]
        │
        ▼
reasoning_engine.py
  ① 查 MATERIAL_POTENTIAL_MAP → "eam Al 3.615"
  ② 查系综规则 → "fix nvt" + thermostat参数
  ③ 拼装LAMMPS脚本模板 → 完整脚本
        │
        ▼
显示在页面上 → 用户确认 → jobs.py 提交任务
```

### 流2：知识图谱查询
```
用户输入"Cu的势函数是什么"
        │
        ▼
qa_engine.py
  ① 分词 → 关键字提取
  ② 并行搜索：
     ├── graph.json (123条精简图谱)
     └── Neo4j (2978节点, 3951关系)
  ③ 结果汇总 → 排序 → 返回
        │
        ▼
前端渲染搜索结果 + pyvis可视化图谱
```

---

## 🚀 启动方式

```bash
# 1. 激活虚拟环境
.venv\Scripts\activate

# 2. 确保 Neo4j 已启动（bolt://localhost:7687）

# 3. 启动 Web 应用
streamlit run src/lammps_kg/web/app.py
```

| 账号 | 密码 | 角色 |
|------|------|------|
| admin | admin123 | 管理员 |
| (自行注册) | — | 普通用户 |

---

## 📊 核心数据统计

| 指标 | 数值 |
|------|------|
| 知识图谱节点 | 2,978 |
| 知识图谱关系 | 3,951 |
| 支持材料 | 21种 (Al/Cu/Fe/Ni/Au/Ag/Pt/W/Mo/Co/Ti/Cr/Zn/Mg/Pb/Ta/V 等) |
| 支持系综 | NVE / NVT / NPT |
| Python源文件 | 34个 |
| 代码行数 | ~5,000+ |

---

## 📋 源文件完整清单（共34个核心文件）

### 配置层 (2)
- `src/lammps_kg/config/settings.py` — 全局配置
- `src/lammps_kg/config/__init__.py`

### 公共层 (4)
- `src/lammps_kg/common/constants.py` — 常量定义
- `src/lammps_kg/common/types.py` — 数据模型
- `src/lammps_kg/common/logging.py` — 日志
- `src/lammps_kg/common/__init__.py`

### 数据访问层 (4)
- `src/lammps_kg/data/user_repo.py` — 用户CRUD
- `src/lammps_kg/data/neo4j_repo.py` — 图谱CRUD
- `src/lammps_kg/data/file_repo.py` — 文件CRUD
- `src/lammps_kg/data/__init__.py`

### 业务服务层 (7)
- `src/lammps_kg/services/preprocessing.py` — 文档预处理
- `src/lammps_kg/services/extraction.py` — 实体抽取
- `src/lammps_kg/services/augmentation.py` — 知识增强
- `src/lammps_kg/services/reasoning.py` — 推理服务
- `src/lammps_kg/services/evaluation.py` — 质量评估
- `src/lammps_kg/services/llm_client.py` — LLM客户端
- `src/lammps_kg/services/__init__.py`

### 推理引擎 (3个根目录)
- `reasoning_engine.py` — 核心推理（材料→势函数→脚本）
- `rules_engine.py` — 规则引擎
- `qa_engine.py` — 问答引擎

### 任务管理 (1)
- `jobs.py` — 仿真任务管理

### CLI命令行 (4)
- `src/lammps_kg/cli/extract.py` — 抽取命令
- `src/lammps_kg/cli/reason.py` — 推理命令
- `src/lammps_kg/cli/evaluate.py` — 评估命令
- `src/lammps_kg/cli/__init__.py`

### Web前端 (9)
- `src/lammps_kg/web/app.py` — 主入口+路由
- `src/lammps_kg/web/auth.py` — 登录注册
- `src/lammps_kg/web/style.py` — 全局样式
- `src/lammps_kg/web/utils.py` — 可视化工具
- `src/lammps_kg/web/views/knowledge.py` — 知识图谱页
- `src/lammps_kg/web/views/simulation.py` — 仿真实验页
- `src/lammps_kg/web/views/profile.py` — 个人主页
- `src/lammps_kg/web/views/admin.py` — 管理员页
- `src/lammps_kg/web/__init__.py`

---

*毕业设计项目 — 基于知识图谱的LAMMPS模拟推理系统设计与实现*
