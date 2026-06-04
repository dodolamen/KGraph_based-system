"""Simulation Page: task submission, rule reasoning, script generation, molecule visualization."""
import json, os, glob, logging
from typing import Any, Dict, List, Optional

import streamlit as st
import pandas as pd

from ..utils import (ss_get, ss_set, safe_lower, auto_fill_parameters,
                      get_material_list, render_lammps_dump_ultimate)

logger = logging.getLogger(__name__)

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None
try:
    import jobs as jobs_module
except ImportError:
    jobs_module = None
try:
    from rules_engine import infer as rule_infer, validate_with_kg, recommend_with_kg
except ImportError:
    rule_infer = validate_with_kg = recommend_with_kg = None
try:
    from reasoning_engine import Neo4jKG, RuleEngine
    HAS_REASONER = True
except ImportError:
    Neo4jKG = RuleEngine = None
    HAS_REASONER = False


def _get_driver():
    if GraphDatabase is None:
        return None
    try:
        uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user = os.getenv("NEO4J_USER", "neo4j")
        pw = os.getenv("NEO4J_PASSWORD", "123456")
        driver = GraphDatabase.driver(uri, auth=(user, pw))
        driver.verify_connectivity()
        return driver
    except Exception as e:
        logger.warning(f"Neo4j connection failed: {e}")
        return None


def _get_reasoner():
    if not HAS_REASONER:
        return None
    try:
        uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        user = os.getenv("NEO4J_USER", "neo4j")
        pw = os.getenv("NEO4J_PASSWORD", "123456")
        kg = Neo4jKG(uri, user, pw)
        engine = RuleEngine(kg)
        return (kg, engine)
    except Exception as e:
        logger.warning(f"Reasoner init failed: {e}")
        return None


def _generate_script_fallback(material, ensemble, objective):
    from lammps_kg.services.reasoning import ReasoningService
    svc = ReasoningService()
    return svc.recommend(material, ensemble, objective)


def _save_to_history(material, ensemble, objective, script):
    """Save generated script to user simulation history."""
    try:
        username = st.session_state.get("username")
        repo = st.session_state.get("user_repo")
        if username and repo:
            repo.save_simulation(username, material, ensemble, objective, script)
    except Exception:
        pass


def render_simulation_page():
    st.header("🔬 仿真实验助手")

    driver = _get_driver()
    reasoner_pair = _get_reasoner()

    left, right = st.columns([0.48, 0.52], gap="large")

    with left:
        # ── 提交任务 ──
        st.subheader("📝 提交任务")
        pending = ss_get("cmds_text_from_draft")
        default_cmds = pending or ss_get("cmds_text", "run 100\nthermo 10")
        if pending:
            ss_set("cmds_text_from_draft", None)
            ss_set("cmds_text", pending)

        mat_options = get_material_list(driver)
        mat_default = ss_get("mat_text", "") or "Al"
        if mat_options:
            idx = next((i for i, n in enumerate(mat_options) if n == mat_default), 0)
            mat = st.selectbox("材料", options=mat_options, index=min(idx, len(mat_options) - 1))
            override = st.text_input("手动输入 (可选)", value="")
            mat = (override.strip() or mat).strip()
        else:
            mat = st.text_input("材料", value=mat_default)

        pot = st.text_input("势函数", value=ss_get("pot_text", ""))
        cmds = st.text_area("LAMMPS 命令", value=default_cmds, height=180, key="cmds_text")

        if st.button("提交仿真任务", type="primary"):
            if mat.strip() and cmds.strip():
                if jobs_module is not None:
                    try:
                        jid = jobs_module.submit_job(mat.strip(), pot.strip(), cmds.strip())
                        ss_set("selected_job_id", jid)
                        st.success(f"任务已提交: {jid}")
                        st.rerun()
                    except Exception as e:
                        st.error(f"任务提交失败: {e}")
                else:
                    st.error("jobs 模块未加载")
            else:
                st.warning("材料与命令不能为空")

        # ── 规则推荐 ──
        with st.expander("🧠 规则推荐", expanded=True):
            goal = st.text_input("仿真目标 (可选)", value="")
            if st.button("生成推荐"):
                if rule_infer is not None:
                    try:
                        rec = rule_infer(mat.strip(), goal.strip(), driver=driver)
                        ss_set("_last_rec", rec)
                        st.success("推荐已生成")
                    except Exception as e:
                        st.error(f"规则推理失败: {e}")
                else:
                    st.warning("rules_engine 未加载")
            rec = ss_get("_last_rec")
            if rec:
                st.json(rec)
                if st.button("应用到命令框"):
                    append = "\n".join(rec.get("commands", []))
                    ss_set("cmds_text_from_draft", (cmds + "\n" + append).strip())
                    st.rerun()
        # ── 脚本生成 (始终可见) ──
        st.divider()
        if reasoner_pair is not None:
            st.caption("🚀 Neo4j 知识图谱驱动脚本生成")
        else:
            st.caption("🚀 脚本生成 (rules.json)")

        mat_opts = get_material_list(driver) or ["Al"]
        kg_mat = st.selectbox("材料", options=mat_opts, index=next((i for i,n in enumerate(mat_opts) if n=="Al"), 0), key="kg_mat_sel")
        kg_ens = st.selectbox("系综", ["NVT", "NPT", "NVE"])
        kg_goal = st.text_input("仿真目标", value="Equilibration")

        if st.button("🚀 一键生成LAMMPS脚本", type="primary"):
            if reasoner_pair is not None:
                kg_obj, engine_obj = reasoner_pair
                try:
                    result = engine_obj.recommend(kg_mat, kg_goal.strip(), kg_ens, fill_examples=True)
                    ss_set("_kg_rec", result)
                    ss_set("_kg_source", "neo4j")
                    st.success("推理完成 (Neo4j)")
                except Exception as e:
                    st.error(f"Neo4j 推理失败: {e}")
                    st.info("降级到 rules.json...")
                    try:
                        result = _generate_script_fallback(kg_mat, kg_ens, kg_goal)
                        ss_set("_kg_rec", result)
                        ss_set("_kg_source", "fallback")
                        st.success("已生成 (rules.json)")
                    except Exception as e2:
                        st.error(f"降级也失败: {e2}")
            else:
                try:
                    result = _generate_script_fallback(kg_mat, kg_ens, kg_goal)
                    ss_set("_kg_rec", result)
                    ss_set("_kg_source", "fallback")
                    st.success("脚本已生成 (rules.json)")
                except Exception as e:
                    st.error(f"生成失败: {e}")

        result = ss_get("_kg_rec")
        if result:
            src_label = ss_get("_kg_source", "unknown")
            st.caption(f"数据源: {src_label}")
            if hasattr(result, "evidence"):
                st.json(getattr(result, "evidence", {}))
            for i, step in enumerate(getattr(result, "steps", []), 1):
                with st.expander(f"步骤 {i}: {step.module}"):
                    for cmd in step.commands:
                        st.code(cmd)
            script = getattr(result, "script_template", "")
            if script:
                st.text_area("生成脚本", script, height=200, key="gen_script")
                _save_to_history(kg_mat, kg_ens, kg_goal, script)

                if reasoner_pair is not None:
                    if st.button("🚀 多材料对比实验"):
                        kg_obj, engine_obj = reasoner_pair
                        try:
                            r2 = engine_obj.recommend(kg_mat, kg_goal.strip(), kg_ens, fill_examples=True)
                            s2 = auto_fill_parameters(getattr(r2, "script_template", ""),
                                                      {"temperature": "300", "run_steps": "10000"})
                            jid = jobs_module.submit_job(kg_mat, "", s2)
                            ss_set("batch_jobs", [{"material": kg_mat, "job_id": jid}])
                            st.success(f"已提交 {kg_mat} 任务: {jid}")
                        except Exception as e:
                            st.error(f"{kg_mat} 失败: {e}")

                col_a, col_b = st.columns(2)
                with col_a:
                    if st.button("写入命令框"):
                        ss_set("cmds_text_from_draft", script)
                        ss_set("mat_text", kg_mat)
                        st.rerun()
                with col_b:
                    st.download_button("下载脚本", script, file_name="in.lammps")

            # ── 推理路径可视化 ──`n            st.markdown('<div class=""glass-card"" style=""margin-top:1rem;"">', unsafe_allow_html=True)
            st.subheader("🧠 推理路径")
            enable_path = st.checkbox("显示推理路径图", value=True, key="path_viz")
            if enable_path:
                try:
                    from pyvis.network import Network

                    from ..utils import build_reasoning_graph
                    mat_name = kg_mat if kg_mat else "Al"
                    G = build_reasoning_graph(result, material=mat_name, ensemble=kg_ens, objective=kg_goal)
                    if G.number_of_nodes() > 0:
                        net = Network(height="600px", width="100%", directed=True, bgcolor="#0f172a", font_color="#e2e8f0")
                        net.from_nx(G)
                        # Configure node appearance
                        for node in net.nodes:
                            color = node.get("color", "#90a4ae")
                            node["color"] = {
                                "background": color,
                                "border": "#ffffff",
                                "highlight": {"background": color, "border": "#ffffff"}
                            }
                            node["font"] = {"size": 14, "color": "#e2e8f0", "face": "Microsoft YaHei, sans-serif"}
                            node["borderWidth"] = 2
                            # Size from G node attrs
                            size = node.get("size", 16)
                            node["size"] = size
                            node["shapeProperties"] = {"borderRadius": 6}
                        # Configure edges
                        for edge in net.edges:
                            edge["arrows"] = {"to": {"enabled": True, "scaleFactor": 0.8}}
                            edge["smooth"] = {"type": "curvedCW", "roundness": 0.2}
                        # Physics for better layout
                        net.set_options("""
                        {
                            "physics": {
                                "barnesHut": {
                                    "gravitationalConstant": -3000,
                                    "centralGravity": 0.3,
                                    "springLength": 180,
                                    "springConstant": 0.04,
                                    "damping": 0.3
                                },
                                "stabilization": {"iterations": 150}
                            },
                            "layout": {
                                "hierarchical": {
                                    "enabled": false
                                }
                            },
                            "interaction": {
                                "hover": true,
                                "tooltipDelay": 100
                            },
                            "nodes": {
                                "borderWidth": 2,
                                "borderWidthSelected": 3
                            },
                            "edges": {
                                "color": {"inherit": false, "color": "#64748b", "highlight": "#e2e8f0"},
                                "smooth": {"type": "curvedCW", "roundness": 0.2}
                            }
                        }
                        """)
                        st.components.v1.html(net.generate_html(), height=620)
                    else:
                        st.info("无推理步骤可展示")
                except Exception as e:
                    st.warning(f"可视化失败: {e}")

    # ================================================================
    # RIGHT: 任务列表/详情 + 分子可视化
    # ================================================================
    with right:
        st.subheader("📋 任务列表 / 详情")

        if jobs_module is not None and hasattr(jobs_module, "jobs") and jobs_module.jobs:
            dfj = pd.DataFrame(list(jobs_module.jobs.values()))
            for col in ["material", "potential", "status", "id"]:
                if col not in dfj.columns:
                    dfj[col] = ""

            top1, top2, _ = st.columns([0.34, 0.33, 0.33])
            with top1:
                kw = st.text_input("关键词过滤", key="job_kw")
            with top2:
                statuses = sorted(set(j.get("status", "") for j in jobs_module.jobs.values()))
                status_sel = st.multiselect("状态", options=[s for s in statuses if s], key="status_sel")

            if kw.strip():
                kwl = kw.strip().lower()
                mask = dfj["material"].astype(str).str.lower().str.contains(kwl, na=False)
                if "potential" in dfj.columns:
                    mask |= dfj["potential"].astype(str).str.lower().str.contains(kwl, na=False)
                dfj = dfj[mask]
            if status_sel:
                dfj = dfj[dfj["status"].astype(str).isin(status_sel)]

            show_cols = [c for c in ["id", "material", "potential", "status"] if c in dfj.columns]
            st.dataframe(dfj[show_cols], width="stretch", hide_index=True)

            job_ids = dfj["id"].astype(str).tolist()
            if job_ids:
                sel_id = ss_get("selected_job_id")
                default_idx = job_ids.index(sel_id) if sel_id in job_ids else 0
                sel = st.selectbox("查看任务", options=job_ids, index=default_idx, key="job_sel")
                ss_set("selected_job_id", sel)
                job = jobs_module.jobs.get(sel)
                if job:
                    d1, d2 = st.columns([0.55, 0.45])
                    with d1:
                        st.code(json.dumps({k: v for k, v in job.items() if k != "energy"},
                                           ensure_ascii=False, indent=2), language="json")
                    with d2:
                        tail = st.slider("日志行数", 50, 1000, 200, 50, key="tail_lines")
                        log_val = job.get("log") or ""
                        if isinstance(log_val, str) and os.path.exists(log_val):
                            try:
                                with open(log_val, "r", encoding="utf-8", errors="ignore") as f:
                                    lines = f.read().splitlines()
                                st.text_area("日志 (末尾)", "\n".join(lines[-tail:]), height=260)
                            except Exception:
                                st.info("日志读取失败")
                        elif log_val:
                            st.text_area("日志", str(log_val), height=260)
                        else:
                            st.caption("暂无日志")

                    if job.get("energy"):
                        try:
                            df_en = pd.DataFrame(job["energy"], columns=["step", "energy"])
                            st.line_chart(df_en.set_index("step"))
                        except Exception:
                            pass

                    batch = ss_get("batch_jobs", [])
                    if batch:
                        st.subheader("📊 多材料对比图表")
                        energy_data = []
                        for item in batch:
                            jid = item["job_id"]
                            mat_name = item["material"]
                            bj = jobs_module.jobs.get(jid)
                            if bj and bj.get("energy"):
                                df_e = pd.DataFrame(bj["energy"], columns=["step", "energy"])
                                df_e["material"] = mat_name
                                energy_data.append(df_e)
                        if energy_data:
                            df_all = pd.concat(energy_data)
                            df_pivot = df_all.pivot(index="step", columns="material", values="energy")
                            st.line_chart(df_pivot)

                            st.subheader("📈 稳定性分析")
                            analysis = []
                            for item in batch:
                                jid = item["job_id"]
                                mat_name = item["material"]
                                bj = jobs_module.jobs.get(jid)
                                if bj and bj.get("energy"):
                                    energies = [e[1] for e in bj["energy"]]
                                    if len(energies) > 10:
                                        analysis.append({
                                            "material": mat_name,
                                            "final_energy": energies[-1],
                                            "stability(std)": pd.Series(energies).std()
                                        })
                            if analysis:
                                df_a = pd.DataFrame(analysis)
                                st.dataframe(df_a, width="stretch", hide_index=True)
                                best = df_a.sort_values("stability(std)").iloc[0]
                                st.success(f"🏆 最稳定材料: {best['material']}")

                    if job.get("status") == "done":
                        st.subheader("🧬 分子结构可视化")
                        enable_mol = st.checkbox("显示3D分子结构", value=True, key="mol_viz")
                        if enable_mol:
                            run_dir = os.path.join("job_runs", job["id"])
                            dump_files = glob.glob(os.path.join(run_dir, "dump.*.lammpstrj"))
                            dump_files += glob.glob(os.path.join(run_dir, "dump.lammpstrj"))
                            if dump_files:
                                st.success(f"已加载: {os.path.basename(dump_files[0])}")
                                render_lammps_dump_ultimate(dump_files[0], material=job.get("material"))
                            else:
                                st.info("未找到轨迹文件")
        else:
            st.info("暂无任务，提交仿真开始使用")
