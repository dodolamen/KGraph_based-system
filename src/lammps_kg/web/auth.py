"""Authentication UI - Login and Registration forms."""
import streamlit as st


def render_login_page(user_repo):
    """Render login/register page. Returns username if authenticated, None otherwise."""
    token = st.session_state.get('auth_token')
    if token:
        username = user_repo.validate_token(token)
        if username:
            st.session_state['username'] = username
            return username
        else:
            st.session_state.pop('auth_token', None)
            st.session_state.pop('username', None)

    _, center, _ = st.columns([1, 1.5, 1])
    with center:
        # Hero
        st.markdown("""
        <div style="text-align:center; margin:1.5rem 0 1rem 0;">
            <div style="
                display:inline-block; width:72px; height:72px;
                background: linear-gradient(135deg, #6366f1 0%, #a855f7 100%);
                border-radius: 20px; line-height:72px; font-size:2.2rem;
                margin-bottom:1rem;
                box-shadow: 0 8px 30px rgba(99,102,241,0.30); animation: heroFloat 3s ease-in-out infinite;
            ">🧊</div>
            <h1 style="font-size:2rem; font-weight:800; margin:0 0 0.2rem 0;
                       background: linear-gradient(135deg, #4f46e5 0%, #06b6d4 100%);
                       -webkit-background-clip:text; -webkit-text-fill-color:transparent;
                       background-clip:text;">
                LAMMPS 知识图谱系统
            </h1>
            <p style="color:#94a3b8; font-size:0.9rem; font-weight:450; margin:0;">
                分子动力学模拟 · 智能推理平台
            </p>
        </div>
        """, unsafe_allow_html=True)

        # Auth card area marker
        st.markdown('<div class="auth-area"></div>', unsafe_allow_html=True)

        tab1, tab2 = st.tabs(['🔑 登录', '📝 注册'])

        with tab1:
            with st.form('login_form'):
                username = st.text_input('用户名', placeholder='请输入用户名')
                password = st.text_input('密码', type='password', placeholder='请输入密码')
                submitted = st.form_submit_button('登 录', type='primary', use_container_width=True)
                if submitted:
                    if not username or not password:
                        st.error('请输入用户名和密码')
                    else:
                        success, msg, token = user_repo.login(username, password)
                        if success and token:
                            st.session_state['auth_token'] = token
                            st.session_state['username'] = username
                            st.success(msg)
                            st.rerun()
                        else:
                            st.error(msg)

        with tab2:
            with st.form('register_form'):
                new_user = st.text_input('用户名', placeholder='至少3个字符')
                new_email = st.text_input('邮箱 (可选)', placeholder='your@email.com')
                new_inst = st.text_input('单位 (可选)', placeholder='学校/机构名称')
                new_pw = st.text_input('密码', type='password', placeholder='至少6个字符')
                new_pw2 = st.text_input('确认密码', type='password', placeholder='再次输入密码')
                reg_submitted = st.form_submit_button('注 册', type='primary', use_container_width=True)
                if reg_submitted:
                    if not new_user or not new_pw:
                        st.error('用户名和密码不能为空')
                    elif new_pw != new_pw2:
                        st.error('两次密码不一致')
                    else:
                        success, msg = user_repo.register(new_user, new_pw, new_email, new_inst)
                        if success:
                            st.success(msg + '！请切换到登录页')
                        else:
                            st.error(msg)

    return None


def render_logout_button(user_repo):
    """Render logout button in sidebar."""
    if st.session_state.get('username'):
        b64 = user_repo.get_avatar_base64(st.session_state['username'])
        if b64:
            st.sidebar.markdown(
                f'<div style="text-align:center;margin-bottom:0.2rem;">'
                f'<img src="{b64}" style="width:48px;height:48px;border-radius:50%;'
                f'object-fit:cover;border:2px solid rgba(99,102,241,0.30);'
                f'box-shadow:0 2px 10px rgba(0,0,0,0.08);" /></div>',
                unsafe_allow_html=True
            )
        st.sidebar.markdown(f'👤 {st.session_state["username"]}')
        if st.sidebar.button('🚪 退出登录'):
            token = st.session_state.get('auth_token')
            if token:
                user_repo.logout(token)
            st.session_state.pop('auth_token', None)
            st.session_state.pop('username', None)
            st.rerun()
