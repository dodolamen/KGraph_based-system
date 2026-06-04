"""Admin Page - user management and system overview (admin only)."""
import streamlit as st
import pandas as pd
import os, json


def render_admin_page(user_repo):
    username = st.session_state.get("username")
    if not username or not user_repo.is_admin(username):
        st.error("权限不足，仅管理员可访问")
        return

    st.header("⚙️ 系统管理")

    # ── System Overview ──
    st.subheader("📊 系统概览")
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("用户总数", user_repo.get_user_count())
    with c2:
        jobs_file = "jobs.json"
        if os.path.exists(jobs_file):
            with open(jobs_file, "r", encoding="utf-8") as f:
                jobs = json.load(f)
            st.metric("仿真任务", len(jobs) if isinstance(jobs, dict) else 0)
        else:
            st.metric("仿真任务", 0)
    with c3:
        triples_file = "triples.json"
        if os.path.exists(triples_file):
            with open(triples_file, "r", encoding="utf-8") as f:
                triples = json.load(f)
            st.metric("三元组数", len(triples) if isinstance(triples, list) else 0)
        else:
            st.metric("三元组数", 0)
    with c4:
        from neo4j import GraphDatabase
        try:
            uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
            user = os.getenv("NEO4J_USER", "neo4j")
            pw = os.getenv("NEO4J_PASSWORD", "123456")
            d = GraphDatabase.driver(uri, auth=(user, pw))
            d.verify_connectivity()
            with d.session() as s:
                cnt = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
            st.metric("Neo4j节点", cnt)
            d.close()
        except Exception:
            st.metric("Neo4j节点", "-")

    st.divider()

    # ── User Management ──
    st.subheader("👥 用户管理")
    users = user_repo.list_users()
    if users:
        df = pd.DataFrame(users)
        df.rename(columns={
            "username": "用户名", "email": "邮箱", "institution": "单位",
            "role": "角色", "created_at": "注册时间", "last_login": "最后登录",
            "login_count": "登录次数"
        }, inplace=True)
        df["注册时间"] = df["注册时间"].str[:10]
        df["最后登录"] = df["最后登录"].fillna("-").str[:16]
        st.dataframe(df, width="stretch", hide_index=True)

        st.subheader("🗑️ 删除用户")
        non_admin = [u["username"] for u in users if u["role"] != "admin"]
        if non_admin:
            target = st.selectbox("选择要删除的用户", non_admin)
            if st.button("删除用户", type="secondary"):
                if user_repo.delete_user(target):
                    st.success(f"用户 {target} 已删除")
                    st.rerun()
                else:
                    st.error("删除失败")
        else:
            st.info("没有可删除的普通用户")
    else:
        st.info("暂无用户")

    st.divider()
    st.subheader("🔧 系统配置")
    st.json({
        "python_path": os.sys.executable,
        "project_root": os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "..")),
        "neo4j_uri": os.getenv("NEO4J_URI", "-"),
        "llm_model": os.getenv("DEEPSEEK_API_KEY", "")[:8] + "***" if os.getenv("DEEPSEEK_API_KEY") else "未设置",
    })
