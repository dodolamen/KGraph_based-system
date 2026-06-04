"""Knowledge Page: QA, entity browsing, triple querying, Neo4j graph visualization."""
import json, os, re, logging
from typing import Any, Dict, List, Optional

import streamlit as st
import pandas as pd

from ..utils import ss_get, ss_set, safe_lower, filter_df, df_download_button

logger = logging.getLogger(__name__)

try:
    from neo4j import GraphDatabase
except ImportError:
    GraphDatabase = None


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


def _safe_neo4j_query(query_func, _driver, *args, **kwargs):
    driver = st.session_state.get("_kg_driver")
    if driver is None:
        return []
    try:
        return query_func(_driver, *args, **kwargs)
    except Exception as e:
        logger.warning(f"Neo4j 查询失败: {e}")
        return []


@st.cache_data(show_spinner=False, ttl=10)
def _load_neo4j_entities(limit=2000):
    driver = st.session_state.get("_kg_driver")
    if driver is None:
        return []
    q = "MATCH (n) RETURN coalesce(n.name, n.text, elementId(n)) AS name, head(labels(n)) AS type ORDER BY name LIMIT $limit"
    try:
        with driver.session() as s:
            return [{"name": r.get("name"), "type": r.get("type") or ""} for r in s.run(q, limit=int(limit))]
    except Exception as e:
        logger.warning(f"load_neo4j_entities failed: {e}")
        return []


@st.cache_data(show_spinner=False, ttl=10)
def _load_neo4j_triples(limit=5000):
    driver = st.session_state.get("_kg_driver")
    if driver is None:
        return []
    q = """
        MATCH (s)-[r]->(o)
        RETURN coalesce(s.name, s.text, elementId(s)) AS subject,
               type(r) AS predicate,
               coalesce(o.name, o.text, elementId(o)) AS object
        ORDER BY predicate, subject, object LIMIT $limit
    """
    try:
        with driver.session() as s:
            return [{"subject": r.get("subject"), "predicate": r.get("predicate"), "object": r.get("object")}
                    for r in s.run(q, limit=int(limit))]
    except Exception as e:
        logger.warning(f"load_neo4j_triples failed: {e}")
        return []


@st.cache_data(show_spinner=False, ttl=30)
def _load_neo4j_predicates(limit=500):
    driver = st.session_state.get("_kg_driver")
    if driver is None:
        return []
    q = "MATCH ()-[r]->() RETURN DISTINCT type(r) AS p ORDER BY p LIMIT $limit"
    try:
        with driver.session() as s:
            return [r.get("p") for r in s.run(q, limit=int(limit)) if r.get("p")]
    except Exception as e:
        logger.warning(f"load_neo4j_predicates failed: {e}")
        return []


def render_knowledge_page():
    st.header("📚 知识图谱查询")

    if '_kg_driver' not in st.session_state:
        st.session_state['_kg_driver'] = _get_driver()
    driver = st.session_state['_kg_driver']
    if driver:
        try:
            driver.verify_connectivity()
        except Exception:
            st.session_state['_kg_driver'] = _get_driver()
            driver = st.session_state['_kg_driver']

    src = st.radio("数据源", ["Neo4j", "本地JSON"], index=0 if driver else 1, horizontal=True, key="kg_src")

    # Stats row
    if driver and src == "Neo4j":
        try:
            with driver.session() as s:
                node_count = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
                rel_count = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
            c1, c2 = st.columns(2)
            c1.metric("节点总数", node_count)
            c2.metric("关系总数", rel_count)
        except Exception:
            pass

    tab1, tab2, tab3 = st.tabs(["🔍 快速搜索", "📋 浏览与查询", "🌐 图谱可视化"])

    # ── Tab 1: QA Search ──
    with tab1:
        query = st.text_input("输入实体或命令名称", key="qa_query")
        if st.button("搜索", type="primary", key="qa_btn") and query.strip():
            try:
                from qa_engine import QA
                qa = QA(driver)
                results = qa.answer(query.strip())
                if results:
                    st.markdown(f"**搜索结果: {query}**")
                    if isinstance(results, list):
                        for r in results[:10]:
                            st.markdown(f"- {r}")
                    else:
                        st.write(results)
                else:
                    st.info("未找到结果")
            except ImportError:
                st.warning("QA引擎未加载")
            except Exception as e:
                st.error(f"搜索失败: {e}")

    # ── Tab 2: Entity Browser + Relation Query + Triple Browser ──
    with tab2:
        st.subheader("🔗 关系查询")
        if src == "Neo4j" and driver:
            pred_options = [""] + _load_neo4j_predicates()
            c1, c2, c3 = st.columns(3)
            with c1:
                pred_sel = st.selectbox("谓词", options=pred_options, key="pred_neo4j")
            with c2:
                subj = st.text_input("主语 (可选)", key="subj_neo4j")
            with c3:
                obj = st.text_input("宾语 (可选)", key="obj_neo4j")
            if st.button("执行查询", type="primary", key="exec_neo4j"):
                try:
                    triples = _load_neo4j_triples(limit=2000)
                    df = pd.DataFrame(triples)
                    if pred_sel and "predicate" in df.columns:
                        df = df[df["predicate"].str.contains(pred_sel, case=False, na=False)]
                    if subj.strip() and "subject" in df.columns:
                        df = df[df["subject"].str.contains(subj.strip(), case=False, na=False)]
                    if obj.strip() and "object" in df.columns:
                        df = df[df["object"].str.contains(obj.strip(), case=False, na=False)]
                    st.dataframe(df.head(200), width="stretch", hide_index=True)
                    st.caption(f"{len(df)} triples matched")
                    df_download_button(df, "triples_neo4j.csv")
                except Exception as e:
                    st.error(f"查询失败: {e}")
        else:
            st.info("Neo4j 未连接，配置 NEO4J_URI/USER/PASSWORD 并启动 Neo4j")

        st.divider()

        st.subheader("📋 实体浏览器")
        if src == "Neo4j" and driver:
            entities = _load_neo4j_entities(limit=500)
        else:
            entities = []
        if entities:
            df_e = pd.DataFrame(entities)
            et = st.text_input("实体名筛选", key="entity_filter")
            if et.strip():
                df_e = df_e[df_e["name"].str.contains(et.strip(), case=False, na=False)]
            st.dataframe(df_e, width="stretch", hide_index=True)
            st.caption(f"显示 {len(df_e)} 个实体 (前 {len(entities) if not et.strip() else '筛选后'})")
        else:
            st.info("无实体数据")

        st.divider()

        st.subheader("📊 三元组浏览")
        if src == "Neo4j" and driver:
            triples = _load_neo4j_triples(limit=5000)
        else:
            triples = []
        if triples:
            df_t = pd.DataFrame(triples)
            cs, cp, co = st.columns(3)
            with cs:
                sf = st.text_input("主语筛选", key="triple_s")
            with cp:
                pf = st.text_input("谓词筛选", key="triple_p")
            with co:
                of = st.text_input("宾语筛选", key="triple_o")
            df_f = df_t.copy()
            if sf.strip():
                df_f = filter_df(df_f, "subject", sf)
            if pf.strip():
                df_f = filter_df(df_f, "predicate", pf)
            if of.strip():
                df_f = filter_df(df_f, "object", of)
            st.dataframe(df_f.head(300), width="stretch", hide_index=True)
            st.caption(f"{len(df_f)} / {len(df_t)} triples")
            df_download_button(df_f, "triples_filtered.csv")

    # ── Tab 3: Graph Visualization ──
    with tab3:
        if src == "Neo4j" and driver:
            center_name = st.text_input("中心节点名称", key="center_node")
            c1, c2, c3 = st.columns(3)
            with c1:
                max_edges = st.slider("最大边数", 10, 500, 100, 10, key="max_edges")
            with c2:
                enable_viz = st.checkbox("启用可视化", value=True, key="enable_viz")
            with c3:
                undirected = st.checkbox("无向图", value=True, key="undirected")

            if st.button("生成图谱", type="primary", key="gen_graph") and center_name.strip():
                try:
                    import networkx as nx
                    q = """
                        MATCH (n)-[r]-(m)
                        WHERE n.name = $center OR n.text = $center
                        RETURN n, r, m LIMIT $limit
                    """
                    params = {"center": center_name.strip(), "limit": int(max_edges)}

                    with driver.session() as s:
                        records = list(s.run(q, **params))

                    if not records:
                        st.warning("No nodes/relations found in Neo4j.")
                    else:
                        G = nx.Graph() if undirected else nx.DiGraph()
                        for rec in records:
                            n, m, r = rec["n"], rec["m"], rec["r"]
                            nid = n.element_id if hasattr(n, "element_id") else id(n)
                            mid = m.element_id if hasattr(m, "element_id") else id(m)
                            n_name = (n.get("name") or n.get("text") or str(nid)) if hasattr(n, "get") else str(nid)
                            m_name = (m.get("name") or m.get("text") or str(mid)) if hasattr(m, "get") else str(mid)
                            n_label = ":".join(list(n.labels)) if hasattr(n, "labels") else "Node"
                            m_label = ":".join(list(m.labels)) if hasattr(m, "labels") else "Node"
                            rel_type = r.type if hasattr(r, "type") else "REL"
                            G.add_node(nid, label=str(n_name), type=n_label)
                            G.add_node(mid, label=str(m_name), type=m_label)
                            G.add_edge(nid, mid, title=rel_type)

                        node_count = G.number_of_nodes()
                        edge_count = G.number_of_edges()

                        if not enable_viz or node_count > 800:
                            st.success(f"图谱统计: {node_count} 节点, {edge_count} 边")
                            if node_count > 800:
                                st.warning("节点过多，降低最大边数后再试")
                        else:
                            from pyvis.network import Network
                            LABEL_STYLES = {
                                "Material": {"color": "#7e57c2", "border": "#5e35b1", "shape": "dot", "size": 22},
                                "Potential": {"color": "#26a69a", "border": "#00897b", "shape": "diamond", "size": 20},
                                "Parameter": {"color": "#42a5f5", "border": "#1e88e5", "shape": "box", "size": 18},
                                "LAMMPS_Command": {"color": "#66bb6a", "border": "#43a047", "shape": "box", "size": 16},
                                "Rule": {"color": "#ffa726", "border": "#f57c00", "shape": "star", "size": 24},
                            }
                            DEFAULT = {"color": "#90a4ae", "border": "#607d8b", "shape": "dot", "size": 16}
                            net = Network(height="500px", directed=not undirected)
                            net.from_nx(G)
                            for node in net.nodes:
                                nt = node.get("type", "")
                                style = DEFAULT
                                for k, v in LABEL_STYLES.items():
                                    if k in nt:
                                        style = v
                                        break
                                node.update(style)
                            st.components.v1.html(net.generate_html(), height=520)
                except ImportError as e:
                    st.warning(f"缺少依赖: {e}.")
                except Exception as e:
                    st.error(f"图谱生成失败: {e}")
        else:
            st.info("图谱可视化需要 Neo4j 连接")

