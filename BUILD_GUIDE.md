# LAMMPS-KG 完整构建手册：从零到系统上线

> 涵盖全流程：环境搭建、数据预处理、知识抽取、图谱构建、规则增强、Web部署
> **毕业设计操作指南**

---

## 阶段总览

| 阶段 | 内容 | 产出 |
|------|------|------|
| 1. 环境搭建 | 安装依赖、配置数据库、设置API Key | 可运行环境 |
| 2. 文档预处理 | PDF拆分、四模块分类、段落清洗 | filtered_files/ |
| 3. 实体关系抽取 | LLM批量抽取 | triples.json |
| 4. 知识图谱构建 | Neo4j导入 | 2978节点 + 3951关系 |
| 5. 知识增强 | 材料种子 + 势函数映射 + 规则模板 | augmented_*.json |
| 6. 推理引擎配置 | 规则验证 + 脚本生成测试 | 可推理引擎 |
| 7. Web应用部署 | Streamlit启动 | 全功能上线 |

---

## 阶段1：环境搭建

### 1.1 创建虚拟环境

`ash
cd E:\\lammps_kg_final
python -m venv .venv
.venv\\Scripts\\activate
`

### 1.2 安装Python依赖

`ash
pip install streamlit neo4j pandas networkx pyvis py3Dmol python-dotenv pillow tqdm requests
`

### 1.3 安装并启动Neo4j

1. 下载 Neo4j Community Edition: https://neo4j.com/download/
2. 安装后启动Neo4j服务，默认地址 olt://localhost:7687
3. 浏览器打开 http://localhost:7474 按提示设置密码

### 1.4 配置环境变量 .env

在项目根目录创建 .env 文件，内容如下：

`
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password_here
DEEPSEEK_API_KEY=your_api_key_here
`

### 1.5 验证环境

`ash
# 验证 Neo4j 连接
python -c "from neo4j import GraphDatabase; d=GraphDatabase.driver("bolt://localhost:7687",auth=("neo4j","password")); d.verify_connectivity(); print("Neo4j OK")"

# 验证 Streamlit
python -c "import streamlit; print("Streamlit version:", streamlit.__version__)"
`
---

## 阶段2：文档预处理

> 将LAMMPS手册PDF拆分为四个模块的清洗后文本

### 运行预处理（四模块拆分+清洗）

`ash
python -c "from lammps_kg.services.preprocessing import PreprocessingService; svc=PreprocessingService(input_dir="./split_files", output_dir="./filtered_files"); svc.run()"
`

**输出目录 ./filtered_files/ 包含四个模块的清洗文本：**

| 模块目录 | 包含内容 |
|----------|----------|
| 初始化与建模/ | atom_style, lattice, create_atoms, read_data |
| 力场设置/ | pair_style, bond_style, kspace_style |
| 模拟过程控制/ | fix nvt/npt/nve, run, timestep |
| 分析与输出/ | compute, dump, thermo |

---

## 阶段3：实体关系抽取

> 使用LLM(DeepSeek)从模块文本中抽取实体和关系

### 3.1 批量实体抽取

`ash
python -m lammps_kg.cli.extract --modules-dir ./filtered_files --output-dir ./final_results
`

### 3.2 仅重新生成 triples.json（不调用LLM）

`ash
python -m lammps_kg.cli.extract --triples-only
`

### 3.3 质量评估

`ash
# 生成评估样本
python -m lammps_kg.cli.evaluate sample       # 实体评估样本CSV
python -m lammps_kg.cli.evaluate rel_sample   # 关系评估样本CSV

# 生成评估报告
python -m lammps_kg.cli.evaluate report       # 实体评估报告
python -m lammps_kg.cli.evaluate rel_report   # 关系评估报告

# KG级别综合评估（8指标）
python -m lammps_kg.cli.evaluate kg

# 快速统计
python -m lammps_kg.cli.evaluate stats
`

**输出文件：**

| 文件 | 说明 |
|------|------|
| inal_results/*.json | 各模块抽取的实体+关系 |
| 	riples.json | 合并后的知识三元组（主语-谓词-宾语） |
---

## 阶段4：知识图谱构建（Neo4j导入）

### 4.1 导入三元组到Neo4j

`ash
python -c "from lammps_kg.data.neo4j_repo import Neo4jRepository; import json; repo=Neo4jRepository(); repo.import_triples(json.load(open("triples.json","r",encoding="utf-8"))); print("Import done!"); print(repo.get_stats())"
`

### 4.2 验证图谱（在Neo4j Browser中执行）

打开 http://localhost:7474 ，执行以下Cypher：

`cypher
// 查看节点分布
MATCH (n) RETURN labels(n) AS type, count(n) AS cnt ORDER BY cnt DESC

// 查看关系分布
MATCH ()-[r]->() RETURN type(r) AS rel, count(r) AS cnt ORDER BY cnt DESC

// 总数统计
MATCH (n) RETURN count(n)   // 预期: 2978
MATCH ()-[r]->() RETURN count(r)   // 预期: 3951
`

**预期结果：** 2,978 节点 | 3,951 关系

---

## 阶段5：知识增强

> 种子数据注入：补充21种材料的势函数映射和规则模板

### 运行增强管道

`ash
python -c "from lammps_kg.services.augmentation import AugmentationService; AugmentationService().run_full_pipeline()"
`

**输出文件：**

| 文件 | 说明 |
|------|------|
| ugmented_potentials.json | 21种材料的势函数映射（Al/Cu/Fe/Ni/Au/Ag/Pt/W/Mo/Co/Ti/Cr/Zn/Mg/Pb/Ta/V等） |
| ugmented_rules.json | 增强后的完整规则集 |
| graph.json | QA引擎精简图谱（123实体） |
| ull_graph.json | 完整图谱数据 |
---

## 阶段6：推理引擎配置与测试

### 6.1 验证规则文件

`ash
python -c "import json; print("rules.json:", len(json.load(open("rules.json","r",encoding="utf-8"))))"
python -c "import json; print("augmented_rules.json:", len(json.load(open("augmented_rules.json","r",encoding="utf-8"))))"
`

### 6.2 命令行测试脚本生成

`ash
# Al + NVT 系综
python -m lammps_kg.cli.reason --material Al --ensemble NVT --out test_Al_NVT.lammps

# Cu + NPT 系综
python -m lammps_kg.cli.reason --material Cu --ensemble NPT --out test_Cu_NPT.lammps

# Fe + NVE 系综
python -m lammps_kg.cli.reason --material Fe --ensemble NVE --out test_Fe_NVE.lammps
`

> **重要：不同系综生成不同脚本！**
> 
> - NVT 系综 -> 生成 ix nvt 命令，恒温恒容模拟
> - NPT 系综 -> 生成 ix npt 命令，恒温恒压模拟
> - NVE 系综 -> 生成 ix nve 命令，微正则系综模拟

### 6.3 测试问答引擎

`ash
python -c "from qa_engine import QAEngine; qa=QAEngine(); print(qa.search("Cu的势函数"))"
python -c "from qa_engine import QAEngine; qa=QAEngine(); print(qa.search("eam势函数"))"
`

---

## 阶段7：Web应用部署

### 7.1 初始化用户数据库（自动创建管理员）

`ash
python -c "from lammps_kg.data.user_repo import UserRepository; u=UserRepository(); u.ensure_admin(); print("Default admin account ready"); print(u.list_users())"
`

### 7.2 启动Web应用

`ash
# 标准启动（默认端口8501）
streamlit run src/lammps_kg/web/app.py

# 如端口被占用，指定其他端口
streamlit run src/lammps_kg/web/app.py --server.port 8502
`

浏览器访问：**http://localhost:8501**

### 7.3 默认账号

| 账号 | 密码 | 角色 |
|------|------|------|
| admin | admin123 | 管理员（系统自动创建） |
| （自行注册） | — | 普通用户 |

### 7.4 Web界面功能一览

| 页面 | URL锚点 | 功能 |
|------|---------|------|
| 登录/注册 | /auth | 用户认证（SHA256+salt加密） |
| 知识图谱浏览 | /knowledge | 实体列表/关系查询/QA搜索/图谱可视化 |
| 仿真实验 | /simulation | 脚本生成/任务提交/3D分子可视化/推理路径 |
| 个人主页 | /profile | 头像上传/个人信息/仿真历史 |
| 管理员 | /admin | 用户管理/API配置 |
---

## 更新与维护命令

### 重新导入知识图谱（清空旧数据后重导）

`ash
python -c "from lammps_kg.data.neo4j_repo import Neo4jRepository; import json; r=Neo4jRepository(); r.clear_all(); r.import_triples(json.load(open("triples.json","r",encoding="utf-8"))); print("Re-import:", r.get_stats())"
`

### 重新运行全量增强

`ash
python -c "from lammps_kg.services.augmentation import AugmentationService; AugmentationService().run_full_pipeline()"
`

### 重建QA搜索索引

`ash
python -c "from qa_engine import QAEngine; QAEngine().rebuild_index()"
`

---

## 一键完整构建脚本

将以下内容保存为 uild_all.ps1，在项目根目录右键选择 使用PowerShell运行：

`powershell
# ====== LAMMPS-KG 一键构建脚本 ======
.venv\Scripts\activate

Write-Host "=== Stage 1: Preprocessing ===" -ForegroundColor Cyan
python -c "from lammps_kg.services.preprocessing import PreprocessingService; PreprocessingService().run()"

Write-Host "=== Stage 2: Extraction ===" -ForegroundColor Cyan
python -m lammps_kg.cli.extract --modules-dir ./filtered_files --output-dir ./final_results

Write-Host "=== Stage 3: Neo4j Import ===" -ForegroundColor Cyan
python -c "from lammps_kg.data.neo4j_repo import Neo4jRepository; import json; r=Neo4jRepository(); r.import_triples(json.load(open("triples.json","r",encoding="utf-8"))); print("OK")"

Write-Host "=== Stage 4: Augmentation ===" -ForegroundColor Cyan
python -c "from lammps_kg.services.augmentation import AugmentationService; AugmentationService().run_full_pipeline()"

Write-Host "=== Stage 5: User DB ===" -ForegroundColor Cyan
python -c "from lammps_kg.data.user_repo import UserRepository; UserRepository().ensure_admin()"

Write-Host ""
Write-Host "============================================" -ForegroundColor Green
Write-Host "  All Done! Start with:" -ForegroundColor Green
Write-Host "  streamlit run src/lammps_kg/web/app.py" -ForegroundColor Yellow
Write-Host "============================================" -ForegroundColor Green
`

---

## 技术架构速览

`
用户浏览器 (http://localhost:8501)
       |
       v
+------------------+     +-------------------+
|  Streamlit Web   |     |   推理引擎层        |
|  app.py + views/ |<--->| reasoning_engine.py|
|  (5个功能页面)    |     | rules_engine.py    |
+--------+---------+     | qa_engine.py       |
         |               +--------+----------+
         |                        |
         v                        v
+------------------+     +-------------------+
|   数据访问层       |     |   业务服务层        |
| user_repo(SQLite) |     | preprocessing.py  |
| neo4j_repo(Neo4j) |     | extraction.py     |
| file_repo(FS)     |     | augmentation.py   |
+--------+----------+     | llm_client.py     |
         |                +-------------------+
         v
+------------------+
|   数据存储层       |
| Neo4j: 2978节点   |
| SQLite: users.db  |
+------------------+
`

### 核心数据流

**仿真脚本生成：** 选材料 -> reasoning_engine查势函数映射 -> 选系综 -> 拼装LAMMPS脚本 -> 显示/提交

**知识查询：** 输入问题 -> qa_engine分词 -> Neo4j+graph.json双路搜索 -> 返回结果+pyvis可视化

**图谱构建：** PDF -> preprocessing(四模块拆分) -> extraction(LLM抽取) -> augmentation(增强) -> Neo4j(导入)
---

## 常见问题速查

| 问题 | 解决方法 |
|------|----------|
| ModuleNotFoundError: No module named "lammps_kg" | 确保在项目根目录（E:\\lammps_kg_final）执行，且虚拟环境已激活 .venv\\Scripts\\activate |
| Neo4j认证失败 (AuthError) | 检查 .env 中密码是否正确，确保Neo4j服务已启动 |
| LLM API调用失败 | 检查 DEEPSEEK_API_KEY 是否有效，网络是否通畅 |
| Streamlit端口被占用 | 换端口：streamlit run src/lammps_kg/web/app.py --server.port 8502 |
| 知识图谱查询无结果 | Neo4j Browser执行 MATCH (n) RETURN count(n) 确认有数据 |
| 页面动态效果不显示 | 浏览器按 Ctrl+F5 强制刷新清除缓存 |
| use_container_width 已废弃警告 | Streamlit新版API，不影响功能，可用 width="stretch" 替代 |
| id is deprecated 警告 | Neo4j新版改用 elementId，不影响功能 |
| 生成的脚本分子模型歪斜 | 非map中的材料默认使用 metal fcc 4.05 通用势函数 |
| Python找不到模块但已安装 | 确认 .venv 已激活，用 pip list 检查包列表 |

---

## 系统关键数据

| 指标 | 数值 |
|------|------|
| 知识图谱节点数 | 2,978 |
| 知识图谱关系数 | 3,951 |
| 支持材料种类 | 21种 |
| 支持系综类型 | NVE / NVT / NPT |
| Python源文件 | 34个 |
| Web功能页面 | 5个（登录/知识/仿真/个人/管理） |
| 用户数据库 | SQLite (SHA256+salt加密) |
| 知识图谱数据库 | Neo4j Community Edition |
| LLM后端 | DeepSeek API |

---

*生成日期: 2026-05-27 | LAMMPS-KG 毕业设计项目*