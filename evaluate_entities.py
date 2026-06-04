# -*- coding: utf-8 -*-
"""
LAMMPS 知识图谱 - 实体抽取质量评估工具
=============================================
用法：
  步骤1a: python evaluate_entities.py sample       # 生成实体标注CSV
  步骤1b: python evaluate_entities.py rel_sample    # 生成关系标注CSV
  步骤2:  人工编辑 evaluate_labels.csv / evaluate_rel_labels.csv
  步骤3a: python evaluate_entities.py report        # 实体评估报告
  步骤3b: python evaluate_entities.py rel_report    # 关系评估报告
"""
import json
import csv
import random
import sys
import os
from collections import Counter, defaultdict
from typing import Dict, List, Tuple

DATA_PATH = os.path.join("final_results", "lammps_final_all.json")
LABEL_PATH = "evaluate_labels.csv"
REPORT_PATH = "evaluate_report.txt"
REL_LABEL_PATH = "evaluate_rel_labels.csv"
REL_REPORT_PATH = "evaluate_rel_report.txt"
SAMPLE_SIZE = 300
REL_SAMPLE_SIZE = 250
SEED = 42

# ============================================================
# 核心 LAMMPS 命令参考清单（用于实体召回率计算）
# ============================================================
REFERENCE_ENTITIES = {
    "module1_初始化与建模": {
        "LAMMPS_Command": [
            "units", "atom_style", "boundary", "lattice", "region",
            "create_box", "create_atoms", "read_data", "read_restart",
            "mass", "replicate", "delete_atoms", "group",
            "dimension", "processors", "newton", "comm_style",
            "neighbor", "neigh_modify", "atom_modify",
            "set", "change_box", "displace_atoms", "velocity",
            "reset_timestep", "timestep", "echo", "log",
            "label", "jump", "next", "variable",
            "include", "shell", "if", "print", "quit",
        ],
        "Parameter": [
            "units metal", "units real", "units si", "units cgs", "units lj",
            "atom_style atomic", "atom_style charge", "atom_style full",
            "atom_style molecular",
        ],
        "Ensemble": [],
        "Potential": [],
        "Material": [],
    },
    "module2_力场设置": {
        "LAMMPS_Command": [
            "pair_style", "pair_coeff", "pair_modify",
            "bond_style", "bond_coeff", "bond_write",
            "angle_style", "angle_coeff", "angle_write",
            "dihedral_style", "dihedral_coeff", "dihedral_write",
            "improper_style", "improper_coeff",
            "kspace_style", "kspace_modify",
            "dielectric", "pair_write",
            "special_bonds",
        ],
        "Potential": [
            "Lennard-Jones", "EAM", "EAM/Alloy", "EAM/FS",
            "Stillinger-Weber", "Tersoff", "REBO", "AIREBO",
            "COMB", "COMB3", "ReaxFF", "Buckingham",
            "Coulomb", "Morse", "Born-Mayer-Huggins",
            "Embedded Atom Method", "Modified Embedded Atom Method",
            "Finnis-Sinclair", "Sutton-Chen",
            "DREIDING", "OPLS", "AMBER", "CHARMM", "COMPASS",
        ],
        "Parameter": [
            "cutoff", "sigma", "epsilon",
        ],
        "Ensemble": [],
        "Material": [],
    },
    "module3_模拟过程控制": {
        "LAMMPS_Command": [
            "fix", "fix nvt", "fix npt", "fix nve",
            "fix nph", "fix langevin", "fix temp/rescale",
            "fix temp/berendsen", "fix temp/csvr",
            "fix press/berendsen", "fix deform",
            "unfix", "fix_modify",
            "compute", "compute temp", "compute pressure",
            "compute pe", "compute ke",
            "thermo", "thermo_style", "thermo_modify",
            "thermo_extract",
            "run", "run_style", "minimize",
            "min_style", "min_modify",
            "velocity", "temperature",
            "reset_timestep", "timestep",
            "dump", "dump_modify", "undump",
            "restart", "write_restart", "read_restart",
        ],
        "Ensemble": [
            "NVT", "NPT", "NVE", "NPH",
            "canonical", "isothermal-isobaric", "microcanonical",
        ],
        "Parameter": [
            "temperature", "pressure", "timestep",
            "tdamp", "pdamp", "temp", "press",
        ],
        "Potential": [],
        "Material": [],
    },
    "module4_分析与输出": {
        "LAMMPS_Command": [
            "dump", "dump image", "dump movie", "dump netcdf",
            "dump_modify", "undump",
            "compute", "compute reduce", "compute chunk/atom",
            "compute coord/atom", "compute rdf", "compute msd",
            "compute vacf", "compute displacement/atom",
            "fix ave/time", "fix ave/atom", "fix ave/correlate",
            "fix ave/histo", "fix ave/chunk",
            "thermo", "thermo_style", "thermo_modify",
            "log",
            "rerun", "write_data", "write_dump",
            "write_restart", "read_dump",
            "variable", "equal", "atom",
            "print", "if",
        ],
        "Parameter": [
            "dump_frequency", "thermo_frequency",
        ],
        "Ensemble": [],
        "Potential": [],
        "Material": [],
    },
}

# ============================================================
# 参考关系清单（用于关系召回率计算）
# 格式: (module, source_entity, relation_type, target_entity)
# ============================================================
REFERENCE_RELATIONS = [
    # --- module1: 初始化与建模 ---
    ("module1_初始化与建模", "units", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "atom_style", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "lattice", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "region", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "create_box", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "create_atoms", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "mass", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "read_data", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "boundary", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "neighbor", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "neigh_modify", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "velocity", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "group", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "dimension", "belongs_to_module", "初始化与建模"),
    ("module1_初始化与建模", "region", "used_with", "create_box"),
    ("module1_初始化与建模", "create_box", "used_with", "create_atoms"),
    ("module1_初始化与建模", "lattice", "used_with", "create_atoms"),
    # --- module2: 力场设置 ---
    ("module2_力场设置", "pair_style", "belongs_to_module", "力场设置"),
    ("module2_力场设置", "pair_coeff", "belongs_to_module", "力场设置"),
    ("module2_力场设置", "pair_modify", "belongs_to_module", "力场设置"),
    ("module2_力场设置", "bond_style", "belongs_to_module", "力场设置"),
    ("module2_力场设置", "angle_style", "belongs_to_module", "力场设置"),
    ("module2_力场设置", "dihedral_style", "belongs_to_module", "力场设置"),
    ("module2_力场设置", "kspace_style", "belongs_to_module", "力场设置"),
    ("module2_力场设置", "pair_style", "requires", "pair_coeff"),
    ("module2_力场设置", "pair_style", "requires", "cutoff"),
    ("module2_力场设置", "Lennard-Jones", "used_with", "pair_style lj/cut"),
    ("module2_力场设置", "EAM", "used_with", "pair_style eam"),
    ("module2_力场设置", "EAM/Alloy", "used_with", "pair_style eam/alloy"),
    ("module2_力场设置", "Stillinger-Weber", "used_with", "pair_style sw"),
    ("module2_力场设置", "Tersoff", "used_with", "pair_style tersoff"),
    ("module2_力场设置", "ReaxFF", "used_with", "pair_style reaxff"),
    # --- module3: 模拟过程控制 ---
    ("module3_模拟过程控制", "fix nvt", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "fix npt", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "fix nve", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "fix langevin", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "thermo", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "thermo_style", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "run", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "timestep", "belongs_to_module", "模拟过程控制"),
    ("module3_模拟过程控制", "NVT", "controls", "fix nvt"),
    ("module3_模拟过程控制", "NPT", "controls", "fix npt"),
    ("module3_模拟过程控制", "NVE", "controls", "fix nve"),
    ("module3_模拟过程控制", "fix nvt", "requires", "temperature"),
    ("module3_模拟过程控制", "fix nvt", "requires", "timestep"),
    ("module3_模拟过程控制", "fix npt", "requires", "pressure"),
    ("module3_模拟过程控制", "fix npt", "requires", "temperature"),
    ("module3_模拟过程控制", "run", "requires", "timestep"),
    ("module3_模拟过程控制", "thermo", "requires", "thermo_style"),
    # --- module4: 分析与输出 ---
    ("module4_分析与输出", "dump", "belongs_to_module", "分析与输出"),
    ("module4_分析与输出", "dump_modify", "belongs_to_module", "分析与输出"),
    ("module4_分析与输出", "compute rdf", "belongs_to_module", "分析与输出"),
    ("module4_分析与输出", "compute msd", "belongs_to_module", "分析与输出"),
    ("module4_分析与输出", "compute", "belongs_to_module", "分析与输出"),
    ("module4_分析与输出", "thermo", "belongs_to_module", "分析与输出"),
    ("module4_分析与输出", "log", "belongs_to_module", "分析与输出"),
    ("module4_分析与输出", "dump", "used_with", "dump_modify"),
    ("module4_分析与输出", "dump", "requires", "dump_frequency"),
    ("module4_分析与输出", "thermo", "requires", "thermo_frequency"),
    # --- Cross-module ---
    ("module2_力场设置", "pair_style", "related_to", "Potential"),
    ("module2_力场设置", "pair_coeff", "related_to", "Material"),
    ("module3_模拟过程控制", "fix nvt", "related_to", "Ensemble"),
]



def _read_csv_safe(filepath):
    """????CSV????? UTF-8 / GBK ??"""
    rows = []
    for enc in ["utf-8-sig", "utf-8", "gbk", "gb18030"]:
        try:
            with open(filepath, "r", encoding=enc, newline="") as f:
                reader = csv.DictReader(f)
                rows = list(reader)
                if rows:
                    return rows
        except (UnicodeDecodeError, Exception):
            continue
    # Last resort: errors='replace'
    with open(filepath, "r", encoding="utf-8", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    return rows

def load_data():
    with open(DATA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def is_core_entity(e: dict) -> bool:
    return e.get("class", "") != "Relationship"


# ============================================================
# 实体评估
# ============================================================

def cmd_sample():
    """步骤1a: 分层随机抽样，生成实体标注CSV"""
    data = load_data()
    random.seed(SEED)

    all_entities = []
    for module_name, entities in data.items():
        for e in entities:
            if is_core_entity(e):
                all_entities.append((module_name, e))

    strata = defaultdict(list)
    for module_name, e in all_entities:
        key = (module_name, e["class"])
        strata[key].append((module_name, e))

    total_core = len(all_entities)
    sampled = []
    for key, items in strata.items():
        n = max(1, int(SAMPLE_SIZE * len(items) / total_core))
        n = min(n, len(items))
        sampled.extend(random.sample(items, n))

    if len(sampled) > SAMPLE_SIZE:
        sampled = random.sample(sampled, SAMPLE_SIZE)

    with open(LABEL_PATH, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "module", "class", "entity_text", "description",
                         "is_correct", "correct_class", "notes"])
        for i, (module_name, e) in enumerate(sampled, 1):
            attrs = e.get("attributes", {}) or {}
            desc = (attrs.get("description") or "")[:120]
            writer.writerow([
                i, module_name, e["class"], e.get("text", ""),
                desc, "", "", ""
            ])

    class_dist = Counter(e["class"] for _, e in sampled)
    print(f"[OK] 从 {total_core} 个核心实体中抽样 {len(sampled)} 个")
    print(f"输出文件: {LABEL_PATH}")
    print(f"\n抽样分布:")
    for cls, cnt in class_dist.most_common():
        print(f"  {cls}: {cnt}")
    print(f"\n请编辑 {LABEL_PATH}，在 is_correct 列填入 1/0")
    print(f"完成后运行: python evaluate_entities.py report")


def _build_golden_set() -> Dict[str, set]:
    golden = {}
    for module, classes in REFERENCE_ENTITIES.items():
        golden[module] = {}
        for cls, entities in classes.items():
            golden[module][cls] = set(
                e.lower().strip() for e in entities if e
            )
    return golden


def cmd_report():
    """步骤3a: 实体评估报告"""
    if not os.path.exists(LABEL_PATH):
        print(f"[X] 标注文件不存在: {LABEL_PATH}")
        print("请先运行: python evaluate_entities.py sample")
        return

    rows = _read_csv_safe(LABEL_PATH)
    for row in rows:
        row["is_correct"] = row.get("is_correct", "").strip()
        row["correct_class"] = row.get("correct_class", "").strip()

    labeled = [r for r in rows if r["is_correct"] in ("0", "1")]
    if not labeled:
        print(f"[X] 未找到任何标注（is_correct 列需填写 0 或 1）")
        return

    # 精确率
    precision_stats = defaultdict(lambda: {"correct": 0, "total": 0})
    for r in labeled:
        cls = r["class"]
        is_ok = (r["is_correct"] == "1")
        precision_stats[cls]["total"] += 1
        if is_ok:
            precision_stats[cls]["correct"] += 1

    # 召回率
    golden = _build_golden_set()
    extracted_entities = load_data()
    extracted_index = defaultdict(lambda: defaultdict(set))
    for module_name, entities in extracted_entities.items():
        for e in entities:
            if is_core_entity(e):
                text = (e.get("text") or "").lower().strip()
                if text:
                    extracted_index[module_name][e["class"]].add(text)

    recall_stats = defaultdict(lambda: {"found": 0, "total": 0})
    missing_examples = defaultdict(list)

    for module, classes in REFERENCE_ENTITIES.items():
        ext_module = extracted_index.get(module, {})
        for cls, ref_entities in classes.items():
            ext_set = ext_module.get(cls, set())
            key = f"{module}|{cls}"
            for ref_ent in ref_entities:
                recall_stats[key]["total"] += 1
                if ref_ent in ext_set:
                    recall_stats[key]["found"] += 1
                else:
                    found_fuzzy = False
                    for ext_ent in ext_set:
                        if ref_ent in ext_ent or ext_ent in ref_ent:
                            recall_stats[key]["found"] += 1
                            found_fuzzy = True
                            break
                    if not found_fuzzy and len(missing_examples[key]) < 5:
                        missing_examples[key].append(ref_ent)

    # 汇总
    lines = []
    lines.append("=" * 65)
    lines.append("  LAMMPS 知识图谱 - 实体抽取质量评估报告")
    lines.append("=" * 65)
    lines.append(f"\n标注样本数: {len(labeled)} / {len(rows)}")

    lines.append("\n" + "─" * 65)
    lines.append("  一、实体精确率 (Precision)")
    lines.append("─" * 65)
    lines.append(f"  {'实体类别':<22} {'正确':>6} {'总数':>6} {'精确率':>8}")
    lines.append(f"  {'─'*22} {'─'*6} {'─'*6} {'─'*8}")

    total_correct = sum(s["correct"] for s in precision_stats.values())
    total_labeled = sum(s["total"] for s in precision_stats.values())
    for cls in sorted(precision_stats.keys()):
        s = precision_stats[cls]
        pct = s["correct"] / s["total"] * 100 if s["total"] else 0
        lines.append(f"  {cls:<22} {s['correct']:>6} {s['total']:>6} {pct:>7.1f}%")
    overall_p = total_correct / total_labeled * 100 if total_labeled else 0
    lines.append(f"  {'─'*22} {'─'*6} {'─'*6} {'─'*8}")
    lines.append(f"  {'总计':<22} {total_correct:>6} {total_labeled:>6} {overall_p:>7.1f}%")

    lines.append("\n" + "─" * 65)
    lines.append("  二、实体召回率 (Recall)")
    lines.append("─" * 65)
    lines.append(f"  {'模块 | 类别':<35} {'找到':>6} {'参考':>6} {'召回率':>8}")
    lines.append(f"  {'─'*35} {'─'*6} {'─'*6} {'─'*8}")

    total_found = 0
    total_ref = 0
    for key in sorted(recall_stats.keys()):
        s = recall_stats[key]
        if s["total"] == 0:
            continue
        pct = s["found"] / s["total"] * 100
        lines.append(f"  {key[:35]:<35} {s['found']:>6} {s['total']:>6} {pct:>7.1f}%")
        total_found += s["found"]
        total_ref += s["total"]
    overall_r = total_found / total_ref * 100 if total_ref else 0
    lines.append(f"  {'─'*35} {'─'*6} {'─'*6} {'─'*8}")
    lines.append(f"  {'总计':<35} {total_found:>6} {total_ref:>6} {overall_r:>7.1f}%")

    f1 = 2 * overall_p * overall_r / (overall_p + overall_r) if (overall_p + overall_r) > 0 else 0
    lines.append("\n" + "─" * 65)
    lines.append("  三、F1 综合得分")
    lines.append("─" * 65)
    lines.append(f"  精确率 P = {overall_p:.1f}%")
    lines.append(f"  召回率 R = {overall_r:.1f}%")
    lines.append(f"  F1 得分 = {f1:.1f}%")

    if missing_examples:
        lines.append("\n" + "─" * 65)
        lines.append("  四、未召回实体示例（前5个）")
        lines.append("─" * 65)
        for key in sorted(missing_examples.keys()):
            if missing_examples[key]:
                lines.append(f"  [{key}]: {', '.join(missing_examples[key])}")

    lines.append("\n" + "=" * 65)

    report = "\n".join(lines)
    print(report)
    with open(REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\n报告已保存至: {REPORT_PATH}")


# ============================================================
# 关系评估
# ============================================================

def cmd_rel_sample():
    """步骤1b: 分层随机抽样，生成关系标注CSV"""
    data = load_data()
    random.seed(SEED)

    all_relations = []
    for module_name, entities in data.items():
        for e in entities:
            if e.get("class") == "Relationship":
                attrs = e.get("attributes", {}) or {}
                if attrs.get("source_entity") and attrs.get("target_entity") and attrs.get("relation_type"):
                    all_relations.append((module_name, attrs))

    # 按 relation_type 分层抽样
    strata = defaultdict(list)
    for module_name, attrs in all_relations:
        key = attrs["relation_type"]
        strata[key].append((module_name, attrs))

    total = len(all_relations)
    sampled = []
    for key, items in strata.items():
        n = max(1, int(REL_SAMPLE_SIZE * len(items) / total))
        n = min(n, len(items))
        sampled.extend(random.sample(items, n))

    if len(sampled) > REL_SAMPLE_SIZE:
        sampled = random.sample(sampled, REL_SAMPLE_SIZE)

    with open(REL_LABEL_PATH, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "module", "relation_type", "source_entity",
                         "target_entity", "is_correct", "correct_relation", "notes"])
        for i, (module_name, attrs) in enumerate(sampled, 1):
            writer.writerow([
                i, module_name, attrs["relation_type"],
                attrs["source_entity"], attrs["target_entity"],
                "", "", ""
            ])

    rtype_dist = Counter(attrs["relation_type"] for _, attrs in sampled)
    print(f"[OK] 从 {total} 条关系中抽样 {len(sampled)} 条")
    print(f"输出文件: {REL_LABEL_PATH}")
    print(f"\n抽样分布:")
    for rt, cnt in rtype_dist.most_common():
        print(f"  {rt}: {cnt}")
    print(f"\n请编辑 {REL_LABEL_PATH}，在 is_correct 列填入 1/0")
    print(f"如关系类型错误，在 correct_relation 列填入正确类型")
    print(f"完成后运行: python evaluate_entities.py rel_report")


def cmd_rel_report():
    """步骤3b: 关系评估报告"""
    if not os.path.exists(REL_LABEL_PATH):
        print(f"[X] 标注文件不存在: {REL_LABEL_PATH}")
        print("请先运行: python evaluate_entities.py rel_sample")
        return

    rows = _read_csv_safe(REL_LABEL_PATH)
    for row in rows:
        row["is_correct"] = row.get("is_correct", "").strip()
        row["correct_relation"] = row.get("correct_relation", "").strip()

    labeled = [r for r in rows if r["is_correct"] in ("0", "1")]
    if not labeled:
        print(f"[X] 未找到任何标注（is_correct 列需填写 0 或 1）")
        return

    # ---- 精确率 ----
    precision_stats = defaultdict(lambda: {"correct": 0, "total": 0})
    false_positives = []
    for r in labeled:
        rt = r["relation_type"]
        is_ok = (r["is_correct"] == "1")
        precision_stats[rt]["total"] += 1
        if is_ok:
            precision_stats[rt]["correct"] += 1
        else:
            false_positives.append(
                f"{r['source_entity']} --{rt}--> {r['target_entity']} [{r['module']}]"
            )

    # ---- 召回率 ----
    # 构建已抽取关系索引
    data = load_data()
    extracted_rels = set()
    for module_name, entities in data.items():
        for e in entities:
            if e.get("class") == "Relationship":
                attrs = e.get("attributes", {}) or {}
                src = (attrs.get("source_entity") or "").lower().strip()
                rel = (attrs.get("relation_type") or "").lower().strip()
                tgt = (attrs.get("target_entity") or "").lower().strip()
                if src and rel and tgt:
                    extracted_rels.add((module_name, src, rel, tgt))

    recall_stats = defaultdict(lambda: {"found": 0, "total": 0})
    missing_rels = []

    for ref in REFERENCE_RELATIONS:
        ref_module, ref_src, ref_rel, ref_tgt = ref
        ref_src = ref_src.lower().strip()
        ref_rel = ref_rel.lower().strip()
        ref_tgt = ref_tgt.lower().strip()
        key = ref_rel
        recall_stats[key]["total"] += 1

        # 精确匹配
        if (ref_module, ref_src, ref_rel, ref_tgt) in extracted_rels:
            recall_stats[key]["found"] += 1
        else:
            # 模糊匹配：子串包含
            found = False
            for ext_mod, ext_src, ext_rel, ext_tgt in extracted_rels:
                if ext_rel == ref_rel:
                    if (ref_src in ext_src or ext_src in ref_src) and \
                       (ref_tgt in ext_tgt or ext_tgt in ref_tgt):
                        recall_stats[key]["found"] += 1
                        found = True
                        break
            if not found:
                missing_rels.append(f"{ref_src} --{ref_rel}--> {ref_tgt} [{ref_module}]")

    # ---- 汇总输出 ----
    lines = []
    lines.append("=" * 70)
    lines.append("  LAMMPS 知识图谱 - 关系抽取质量评估报告")
    lines.append("=" * 70)
    lines.append(f"\n标注样本数: {len(labeled)} / {len(rows)}")

    # 精确率
    lines.append("\n" + "─" * 70)
    lines.append("  一、关系精确率 (Precision)")
    lines.append("─" * 70)
    lines.append(f"  {'关系类型':<22} {'正确':>6} {'总数':>6} {'精确率':>8}  {'占全量%':>8}")
    lines.append(f"  {'─'*22} {'─'*6} {'─'*6} {'─'*8}  {'─'*8}")

    total_correct = sum(s["correct"] for s in precision_stats.values())
    total_labeled = sum(s["total"] for s in precision_stats.values())
    for rt in sorted(precision_stats.keys()):
        s = precision_stats[rt]
        pct = s["correct"] / s["total"] * 100 if s["total"] else 0
        share = s["total"] / total_labeled * 100 if total_labeled else 0
        lines.append(f"  {rt:<22} {s['correct']:>6} {s['total']:>6} {pct:>7.1f}%  {share:>7.1f}%")
    overall_p = total_correct / total_labeled * 100 if total_labeled else 0
    lines.append(f"  {'─'*22} {'─'*6} {'─'*6} {'─'*8}  {'─'*8}")
    lines.append(f"  {'总计':<22} {total_correct:>6} {total_labeled:>6} {overall_p:>7.1f}%")

    # 召回率
    lines.append("\n" + "─" * 70)
    lines.append("  二、关系召回率 (Recall)")
    lines.append("─" * 70)
    lines.append(f"  {'关系类型':<22} {'找到':>6} {'参考':>6} {'召回率':>8}")
    lines.append(f"  {'─'*22} {'─'*6} {'─'*6} {'─'*8}")

    total_found = 0
    total_ref = 0
    for rt in sorted(recall_stats.keys()):
        s = recall_stats[rt]
        if s["total"] == 0:
            continue
        pct = s["found"] / s["total"] * 100
        lines.append(f"  {rt:<22} {s['found']:>6} {s['total']:>6} {pct:>7.1f}%")
        total_found += s["found"]
        total_ref += s["total"]
    overall_rr = total_found / total_ref * 100 if total_ref else 0
    lines.append(f"  {'─'*22} {'─'*6} {'─'*6} {'─'*8}")
    lines.append(f"  {'总计':<22} {total_found:>6} {total_ref:>6} {overall_rr:>7.1f}%")

    # F1
    f1_rel = 2 * overall_p * overall_rr / (overall_p + overall_rr) if (overall_p + overall_rr) > 0 else 0
    lines.append("\n" + "─" * 70)
    lines.append("  三、关系 F1 综合得分")
    lines.append("─" * 70)
    lines.append(f"  精确率 P = {overall_p:.1f}%")
    lines.append(f"  召回率 R = {overall_rr:.1f}%")
    lines.append(f"  F1 得分 = {f1_rel:.1f}%")

    # 误报示例
    if false_positives:
        lines.append("\n" + "─" * 70)
        lines.append(f"  四、误报关系示例（前10个）")
        lines.append("─" * 70)
        for fp in false_positives[:10]:
            lines.append(f"  [X] {fp}")

    # 未召回示例
    if missing_rels:
        lines.append("\n" + "─" * 70)
        lines.append(f"  五、未召回关系示例（前15个）")
        lines.append("─" * 70)
        for mr in missing_rels[:15]:
            lines.append(f"  [-] {mr}")

    # 对比
    lines.append("\n" + "─" * 70)
    lines.append("  六、实体 vs 关系对比")
    lines.append("─" * 70)
    if os.path.exists(REPORT_PATH):
        with open(REPORT_PATH, "r", encoding="utf-8") as f:
            ent_report = f.read()
        import re
        ent_f1_match = re.search(r'F1 得分 = ([\d.]+)%', ent_report)
        ent_f1 = float(ent_f1_match.group(1)) if ent_f1_match else None
        lines.append(f"  实体 F1: {ent_f1:.1f}%" if ent_f1 else "  实体 F1: 未计算（请先运行 report）")
    lines.append(f"  关系 F1: {f1_rel:.1f}%")
    if ent_f1:
        diff = f1_rel - ent_f1
        lines.append(f"  差异: {diff:+.1f}% {'(关系优于实体)' if diff > 0 else '(实体优于关系)'}")

    lines.append("\n" + "=" * 70)

    report = "\n".join(lines)
    print(report)
    with open(REL_REPORT_PATH, "w", encoding="utf-8") as f:
        f.write(report)
    print(f"\n报告已保存至: {REL_REPORT_PATH}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "sample":
        cmd_sample()
    elif cmd == "report":
        cmd_report()
    elif cmd == "rel_sample":
        cmd_rel_sample()
    elif cmd == "rel_report":
        cmd_rel_report()
    else:
        print(__doc__)