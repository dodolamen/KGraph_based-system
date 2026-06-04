"""Profile Page - user dashboard with avatar, simulation history and stats."""
import streamlit as st
import pandas as pd
from datetime import datetime
from PIL import Image
import io


def _avatar_html(user_repo, username: str, size: int = 120) -> str:
    """Generate avatar HTML: show image if available, else gradient emoji."""
    b64 = user_repo.get_avatar_base64(username)
    if b64:
        return f'''<img src="{b64}" class="avatar-img"
                     style="width:{size}px;height:{size}px;border-radius:50%;
                            object-fit:cover;border:3px solid rgba(255,255,255,0.5);
                            box-shadow:0 4px 16px rgba(0,0,0,0.15);" />'''
    else:
        return f'''<div class="avatar-placeholder"
                     style="width:{size}px;height:{size}px;border-radius:50%;
                            background:linear-gradient(135deg,#6366f1,#a855f7);
                            display:inline-flex;align-items:center;justify-content:center;
                            font-size:{size*0.45}px;
                            box-shadow:0 4px 16px rgba(99,102,241,0.25);">
                     🧊</div>'''


def render_profile_page(user_repo):
    username = st.session_state.get("username")
    if not username:
        st.warning("请先登录")
        return

    profile = user_repo.get_profile(username)
    if not profile:
        st.error("用户信息获取失败")
        return

    st.header("👤 个人主页")

    # ── Profile Card with Avatar ──
    col1, col2 = st.columns([1, 2])
    with col1:
        avatar_html = _avatar_html(user_repo, username, 130)
        card_html = f"""
        <div class="profile-card" style="margin-bottom:0;display:flex;flex-direction:column;align-items:center;gap:1rem;">
            {avatar_html}
            <div style="font-size:1.4rem;font-weight:700;letter-spacing:-0.01em;">{profile["username"]}</div>
            <div style="display:inline-block;padding:0.25rem 1.05rem;
                        background:rgba(255,255,255,0.22);border-radius:20px;
                        font-size:0.75rem;font-weight:600;letter-spacing:0.08em;">
                {profile.get("role", "user").upper()}</div>
        </div>
        """
        st.markdown(card_html, unsafe_allow_html=True)

    with col2:
        st.subheader("📋 账户信息")
        info_cols = st.columns(2)
        with info_cols[0]:
            st.metric("登录次数", profile.get("login_count", 0))
            st.metric("邮箱", profile.get("email") or "未设置")
        with info_cols[1]:
            st.metric("注册时间", (profile.get("created_at") or "-")[:10])
            st.metric("单位", profile.get("institution") or "未设置")
        if profile.get("last_login"):
            st.caption(f"上次登录: {profile['last_login']}")
        with st.expander("📷 更换头像", expanded=False):
            uploaded_file = st.file_uploader(
                "上传新头像", type=["png", "jpg", "jpeg", "gif", "webp"],
                help="支持 PNG/JPG/GIF/WebP，自动裁剪为正方形", key="avatar_upload")
            if uploaded_file is not None:
                try:
                    img = Image.open(uploaded_file).convert("RGB")
                    w, h = img.size
                    s = min(w, h)
                    left = (w - s) // 2
                    top = (h - s) // 2
                    img = img.crop((left, top, left + s, top + s))
                    img = img.resize((256, 256), Image.LANCZOS)
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    if user_repo.set_avatar(username, buf.getvalue()):
                        st.success("头像更新成功！")
                        st.rerun()
                    else:
                        st.error("头像保存失败")
                except Exception as e:
                    st.error(f"图片处理失败: {e}")

    st.divider()

    # ── Simulation History ──
    st.subheader("📐 仿真历史")
    history = user_repo.get_simulation_history(username, limit=20)
    if history:
        df = pd.DataFrame(history)
        df.rename(columns={
            "material": "材料", "ensemble": "系综",
            "objective": "目标", "created_at": "时间"
        }, inplace=True)
        st.dataframe(df[["材料", "系综", "目标", "时间"]], width="stretch", hide_index=True)

        selected_idx = st.selectbox("查看仿真详情", range(len(history)),
                                     format_func=lambda i: f"{history[i].get('material','?')} - {history[i].get('ensemble','?')} ({history[i].get('created_at','')[:10]})")
        if selected_idx is not None:
            cmd = history[selected_idx].get("commands", "")
            if cmd:
                st.code(cmd, language="bash")
    else:
        st.info("暂无仿真记录，去仿真实验页开始你的第一次模拟吧！")

    st.divider()

    # ── System Stats ──
    st.subheader("📈 系统统计")
    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        st.metric("系统用户数", user_repo.get_user_count())
    with sc2:
        st.metric("我的仿真数", len(history))
    with sc3:
        import json, os
        jobs = json.load(open("jobs.json", "r", encoding="utf-8")) if os.path.exists("jobs.json") else {}
        st.metric("全局任务数", len(jobs) if isinstance(jobs, dict) else 0)