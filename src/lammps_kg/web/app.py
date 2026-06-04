# LAMMPS KG Web Application entry point
import sys, os

from dotenv import load_dotenv
_project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
load_dotenv(os.path.join(_project_root, '.env'))

_src_dir = os.path.join(_project_root, 'src')
for _p in (_src_dir, _project_root):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import streamlit as st

# set_page_config MUST be the first Streamlit call
st.set_page_config(page_title='LAMMPS 知识图谱仿真推理系统', page_icon='🧊', layout='wide')

from lammps_kg.data.user_repo import UserRepository
from lammps_kg.web.auth import render_login_page, render_logout_button
from lammps_kg.web.style import inject_global_styles

inject_global_styles()

# Initialize user repo
if 'user_repo' not in st.session_state:
    st.session_state['user_repo'] = UserRepository()
    st.session_state['user_repo'].ensure_admin()
user_repo = st.session_state['user_repo']

# Auth gate
username = render_login_page(user_repo)
if username is None:
    st.stop()

# Authenticated
render_logout_button(user_repo)

is_admin = user_repo.is_admin(username)

st.sidebar.title('🧊 LAMMPS KG')
nav_items = ['📚 知识查询', '🔩 仿真实验', '👤 个人主页']
if is_admin:
    nav_items.append('⚙️ 系统管理')
page = st.sidebar.radio('导航', nav_items)

if page == '📚 知识查询':
    from lammps_kg.web.views.knowledge import render_knowledge_page
    render_knowledge_page()
elif page == '🔩 仿真实验':
    from lammps_kg.web.views.simulation import render_simulation_page
    render_simulation_page()
elif page == '👤 个人主页':
    from lammps_kg.web.views.profile import render_profile_page
    render_profile_page(user_repo)
elif page == '⚙️ 系统管理':
    from lammps_kg.web.views.admin import render_admin_page
    render_admin_page(user_repo)