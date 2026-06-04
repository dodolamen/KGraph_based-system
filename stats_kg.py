# -*- coding: utf-8 -*-
"""LAMMPS 知识图谱规模统计 / python stats_kg.py"""
import json, os, sys
from collections import Counter, defaultdict
from io import StringIO

BASE = os.path.dirname(os.path.abspath(__file__))

def load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def main():
    buf = StringIO()
    w = buf.write

    w("=" * 65 + "\n")
    w("  LAMMPS 知识图谱规模统计\n")
    w("=" * 65 + "\n")

    # ============================================================
    # 数据源 1: lammps_final_all.json (LLM抽取)
    # ============================================================
    extract = load_json(os.path.join(BASE, "final_results", "lammps_final_all.json"))

    entities_by_class = defaultdict(set)
    for module_name, items in extract.items():
        for e in items:
            if e.get("class") == "Relationship":
                continue
            text = (e.get("text") or "").strip()
            if text:
                entities_by_class[e["class"]].add(text.lower())

    total_dedup = sum(len(v) for v in entities_by_class.values())

    # 关系统计
    rel_counter = Counter()
    for module_name, items in extract.items():
        for e in items:
            if e.get("class") != "Relationship":
                continue
            attrs = e.get("attributes", {}) or {}
            rt = attrs.get("relation_type", "unknown")
            rel_counter[rt] += 1
    total_rels = sum(rel_counter.values())

    # ============================================================
    # 数据源 2: triples.json (三元组)
    # ============================================================
    triples = []
    if os.path.exists(os.path.join(BASE, "triples.json")):
        triples = load_json(os.path.join(BASE, "triples.json"))

    # triples 实体统计（subject + object 去重）
    triple_subjects = set()
    triple_objects = set()
    triple_predicates = Counter()
    for t in triples:
        subj = (t.get("subject") or "").strip().lower()
        obj = (t.get("object") or "").strip().lower()
        pred = (t.get("predicate") or "").strip().lower()
        if subj:
            triple_subjects.add(subj)
        if obj:
            triple_objects.add(obj)
        if pred:
            triple_predicates[pred] += 1
    triple_entities = triple_subjects | triple_objects

    # ============================================================
    # 数据源 3: 增强数据
    # ============================================================
    ap_count = 0
    if os.path.exists(os.path.join(BASE, "augmented_potentials.json")):
        ap_count = len(load_json(os.path.join(BASE, "augmented_potentials.json")))

    ar_nodes = ar_rels = 0
    if os.path.exists(os.path.join(BASE, "augmented_rules.json")):
        ar = load_json(os.path.join(BASE, "augmented_rules.json"))
        ar_nodes = len(ar.get("nodes", []))
        ar_rels = len(ar.get("relationships", []))

    ms_mat = ms_rules = 0
    if os.path.exists(os.path.join(BASE, "materials_seed.json")):
        ms = load_json(os.path.join(BASE, "materials_seed.json"))
        ms_mat = len(ms.get("materials", []))
        ms_rules = len(ms.get("rules", []))

    rs_rules = rs_steps = rs_map = 0
    if os.path.exists(os.path.join(BASE, "rules_seed.json")):
        rs = load_json(os.path.join(BASE, "rules_seed.json"))
        rs_rules = len(rs.get("rules", []))
        rs_steps = len(rs.get("step_templates", []))
        rs_map = len(rs.get("rule_to_steps", []))

    total_enhanced = ap_count + ms_mat + ms_rules + rs_rules + rs_steps + rs_map

    # ============================================================
    # 输出报告
    # ============================================================

    # -- 一、实体规模 --
    w("\n" + "─" * 65 + "\n")
    w("  一、实体规模（基于 LLM 抽取，去重后）\n")
    w("─" * 65 + "\n")
    w(f"  {'实体类别':<24} {'数量':>6} {'占比':>8}\n")
    w(f"  {'─'*24} {'─'*6} {'─'*8}\n")

    for cls in sorted(entities_by_class.keys(), key=lambda c: len(entities_by_class[c]), reverse=True):
        cnt = len(entities_by_class[cls])
        pct = cnt / total_dedup * 100
        w(f"  {cls:<24} {cnt:>6} {pct:>7.1f}%\n")
    w(f"  {'─'*24} {'─'*6} {'─'*8}\n")
    w(f"  {'合计':<24} {total_dedup:>6} {'100.0':>7}%\n")

    # -- 二、三元组维度 --
    w("\n" + "─" * 65 + "\n")
    w("  二、三元组维度（triples.json）\n")
    w("─" * 65 + "\n")
    w(f"  三元组总数:     {len(triples)}\n")
    w(f"  独立主体 (subject): {len(triple_subjects)}\n")
    w(f"  独立客体 (object):  {len(triple_objects)}\n")
    w(f"  独立实体 (S ∪ O):   {len(triple_entities)}\n")
    w(f"\n  谓词分布:\n")
    pred_labels = {
        "belongs_to_module": "BelongsToModule",
        "used_with": "UsedWith",
        "requires": "Requires",
        "related_to": "RelatedTo",
        "has_parameter": "HasParameter",
        "part_of": "PartOf",
        "controls": "Controls",
        "leads_to": "LeadsTo",
        "has_step": "HasStep",
        "is_material": "IsMaterial",
    }
    for pred, cnt in triple_predicates.most_common():
        label = pred_labels.get(pred, pred)
        w(f"    {label}: {cnt}\n")

    # -- 三、关系统计（来自抽取） --
    w("\n" + "─" * 65 + "\n")
    w("  三、抽取关系统计（lammps_final_all.json）\n")
    w("─" * 65 + "\n")
    for rt, cnt in rel_counter.most_common():
        label = pred_labels.get(rt, rt)
        pct = cnt / total_rels * 100
        w(f"  {label:<24} {cnt:>6}  ({pct:.1f}%)\n")
    w(f"  {'─'*24} {'─'*6}\n")
    w(f"  {'合计':<24} {total_rels:>6}\n")

    # -- 四、增强知识 --
    w("\n" + "─" * 65 + "\n")
    w("  四、增强知识\n")
    w("─" * 65 + "\n")
    w(f"  OpenKIM 势函数增强 (augmented_potentials.json): {ap_count} 条\n")
    w(f"  规则模板节点 (augmented_rules.json):              {ar_nodes} 条\n")
    w(f"  规则模板关系 (augmented_rules.json):              {ar_rels} 条\n")
    w(f"  材料种子 (materials_seed.json):                   {ms_mat} 种\n")
    w(f"  材料先验规则 (materials_seed.json):               {ms_rules} 条\n")
    w(f"  推理规则 (rules_seed.json):                       {rs_rules} 条\n")
    w(f"  步骤模板 (rules_seed.json):                       {rs_steps} 条\n")
    w(f"  规则映射 (rules_seed.json):                       {rs_map} 条\n")
    w(f"  {'─'*40}\n")
    w(f"  增强知识合计: {total_enhanced} 条\n")

    # -- 五、图谱总规模 --
    total_nodes = total_dedup + ar_nodes + ms_mat
    total_edges = total_rels + ar_rels + ms_rules + rs_rules + rs_map

    w("\n" + "─" * 65 + "\n")
    w("  五、图谱总规模估算\n")
    w("─" * 65 + "\n")
    w(f"  抽取实体 (去重):    {total_dedup:>6}\n")
    w(f"  增强节点:           {ar_nodes + ms_mat:>6}\n")
    w(f"  估算总节点:         {total_nodes:>6}\n")
    w(f"\n")
    w(f"  抽取关系:           {total_rels:>6}\n")
    w(f"  增强关系:           {ar_rels + ms_rules + rs_rules + rs_map:>6}\n")
    w(f"  估算总边:           {total_edges:>6}\n")

    # -- 六、论文摘要 --
    w("\n" + "=" * 65 + "\n")
    w("  六、论文可用摘要\n")
    w("=" * 65 + "\n")

    cmd_cnt = len(entities_by_class.get("LAMMPS_Command", set()))
    mat_cnt = len(entities_by_class.get("Material", set()))
    pot_cnt = len(entities_by_class.get("Potential", set()))
    par_cnt = len(entities_by_class.get("Parameter", set()))
    other_cnt = total_dedup - cmd_cnt - mat_cnt - pot_cnt - par_cnt

    requires_cnt = rel_counter.get("requires", 0)
    usedwith_cnt = rel_counter.get("used_with", 0)
    btm_cnt = rel_counter.get("belongs_to_module", 0)
    haspar_cnt = rel_counter.get("has_parameter", 0)
    rto_cnt = rel_counter.get("related_to", 0)

    w(f"""
经实验统计，本次构建的LAMMPS知识图谱规模如下：
实体总数 {total_dedup} 个（去重后），其中 Command 类 {cmd_cnt} 个、
Material 类 {mat_cnt} 个、Potential 类 {pot_cnt} 个、Parameter 类 {par_cnt} 个、
其他类（Ensemble/Module/Objective/Package）{other_cnt} 个；
关系总数 {total_rels} 组，其中 Requires 关系 {requires_cnt} 组、
UsedWith 关系 {usedwith_cnt} 组、BelongsToModule 关系 {btm_cnt} 组、
HasParameter 关系 {haspar_cnt} 组、RelatedTo 关系 {rto_cnt} 组；
增强知识总数 {total_enhanced} 条，其中 OpenKIM 势函数增强 {ap_count} 条、
LAMMPS 规则模板增强 {ar_nodes + ar_rels + rs_steps + rs_map} 条
（含 augmented_rules {ar_nodes + ar_rels} 条 + rules_seed {rs_steps + rs_map} 条）；
图谱估算节点总数 {total_nodes} 个，边总数 {total_edges} 条，
涵盖LAMMPS模拟全流程的核心知识，能够充分满足后续规则推理引擎的知识查询与推理需求。
""")

    result = buf.getvalue()
    print(result)

    # 保存
    report_path = os.path.join(BASE, "stats_kg_report.txt")
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(result)
    print(f"\n报告已保存至: {report_path}")

if __name__ == "__main__":
    main()