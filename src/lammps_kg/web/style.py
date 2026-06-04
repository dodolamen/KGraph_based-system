"""Global UI Design System - Premium Modern Dark-Accented Glassmorphism."""
import streamlit as st


def inject_global_styles():
    """Inject global CSS design system for all pages."""
    st.markdown("""
<style>
/* ============================================================
   FONTS
   ============================================================ */
@import url('https://fonts.googleapis.com/css2?family=Inter:opsz,wght@14..32,300;14..32,400;14..32,500;14..32,600;14..32,700;14..32,800&display=swap');

/* ============================================================
   DESIGN TOKENS
   ============================================================ */
:root {
  --p: #6366f1;
  --p-dark: #4f46e5;
  --p-light: #a5b4fc;
  --accent: #06b6d4;
  --accent2: #8b5cf6;
  --success: #10b981;
  --warning: #f59e0b;
  --danger: #ef4444;
  --bg: #f0f2f8;
  --surface: rgba(255,255,255,0.82);
  --border: rgba(148,163,184,0.2);
  --text: #1e293b;
  --text2: #64748b;
  --text3: #94a3b8;
  --shadow-card: 0 2px 8px rgba(0,0,0,0.06), 0 1px 2px rgba(0,0,0,0.04);
  --shadow-card-hover: 0 8px 30px rgba(0,0,0,0.10), 0 2px 6px rgba(0,0,0,0.06);
  --shadow-btn: 0 4px 16px rgba(99,102,241,0.28);
  --shadow-btn-hover: 0 6px 28px rgba(99,102,241,0.40);
  --radius: 14px;
  --radius-sm: 10px;
  --radius-lg: 20px;
  --transition: 0.22s cubic-bezier(0.2, 0.0, 0, 1.0);
}

/* ============================================================
   GLOBAL APP BACKGROUND
   ============================================================ */
.stApp {
  background:
    radial-gradient(ellipse 90% 70%, rgba(99,102,241,0.28) 0%, transparent 50%) 15% 50% / 250% 250%,
    radial-gradient(ellipse 70% 60%, rgba(6,182,212,0.24) 0%, transparent 45%) 85% 25% / 250% 250%,
    radial-gradient(ellipse 80% 65%, rgba(139,92,246,0.22) 0%, transparent 50%) 50% 85% / 250% 250%,
    linear-gradient(175deg, #e0e4f0 0%, #e8ecf6 35%, #e0e4f0 65%, #ddd8f4 100%) !important;
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
  animation: bgDrift 12s ease-in-out infinite alternate;
}

/* Subtle animated mesh dots */
.stApp::before {
  content: '';
  position: fixed; inset: 0; z-index: 0;
  opacity: 0.35;
  animation: pulseGlow 6s ease-in-out infinite;
  background-image:
    radial-gradient(circle at 20% 30%, rgba(99,102,241,0.16) 1px, transparent 1px),
    radial-gradient(circle at 50% 60%, rgba(6,182,212,0.12) 0.8px, transparent 0.8px),
    radial-gradient(circle at 70% 20%, rgba(139,92,246,0.12) 0.9px, transparent 0.9px),
    radial-gradient(circle at 80% 55%, rgba(16,185,129,0.10) 0.7px, transparent 0.7px),
    radial-gradient(circle at 10% 70%, rgba(99,102,241,0.10) 0.8px, transparent 0.8px),
    radial-gradient(circle at 90% 80%, rgba(6,182,212,0.11) 0.9px, transparent 0.9px);
  background-size: 100px 100px, 120px 120px, 90px 90px, 110px 110px, 130px 130px, 80px 80px;
  pointer-events: none;
}

/* ============================================================
   TYPOGRAPHY
   ============================================================ */
h1 {
  font-weight: 750 !important;
  font-size: 1.8rem !important;
  letter-spacing: -0.03em !important;
  color: #1e293b !important;
  margin-bottom: 0.6rem !important;
}
h2 {
  font-weight: 650 !important;
  font-size: 1.35rem !important;
  color: #334155 !important;
  letter-spacing: -0.015em !important;
}
h3 {
  font-weight: 600 !important;
  font-size: 1.1rem !important;
  color: #475569 !important;
}

/* ============================================================
   SIDEBAR - Frosted Glass
   ============================================================ */
section[data-testid='stSidebar'] {
  background: linear-gradient(175deg, rgba(255,255,255,0.90) 0%, rgba(248,250,252,0.94) 100%) !important;
  backdrop-filter: blur(30px) saturate(1.6) !important;
  -webkit-backdrop-filter: blur(30px) saturate(1.6) !important;
  border-right: 1px solid rgba(148,163,184,0.15) !important;
  box-shadow: 4px 0 30px rgba(0,0,0,0.04) !important;
}
section[data-testid='stSidebar'] .st-emotion-cache-1cypcdb {
  background: transparent !important;
}
section[data-testid='stSidebar'] .stRadio > div {
  gap: 0.4rem;
}
section[data-testid='stSidebar'] .stRadio label {
  padding: 0.75rem 1.15rem !important;
  border-radius: var(--radius) !important;
  font-weight: 550 !important;
  font-size: 0.95rem !important;
  transition: all var(--transition) !important;
  cursor: pointer !important;
  border: 1px solid transparent !important;
}
section[data-testid='stSidebar'] .stRadio label:hover {
  background: rgba(99,102,241,0.10) !important;
  border-color: rgba(99,102,241,0.20) !important;
  color: var(--p) !important;
  transform: translateX(3px);
}
section[data-testid='stSidebar'] .stRadio [data-checked='true'] label {
  background: linear-gradient(135deg, rgba(99,102,241,0.14) 0%, rgba(139,92,246,0.10) 100%) !important;
  border-color: rgba(99,102,241,0.30) !important;
  color: var(--p) !important;
  font-weight: 650 !important;
}

/* ============================================================
   EXPANDER CARDS - Glass
   ============================================================ */
div[data-testid='stExpander'] {
  background: var(--surface) !important;
  backdrop-filter: blur(18px) saturate(1.4) !important;
  -webkit-backdrop-filter: blur(18px) saturate(1.4) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-lg) !important;
  box-shadow: var(--shadow-card) !important;
  margin-bottom: 0.75rem !important;
  transition: all var(--transition) !important;
  overflow: hidden !important;
}
div[data-testid='stExpander']:hover {
  box-shadow: var(--shadow-card-hover) !important;
  border-color: rgba(99,102,241,0.28) !important;
  transform: translateY(-2px);
}

/* ============================================================
   BUTTONS
   ============================================================ */
div.stButton > button {
  font-weight: 580 !important;
  letter-spacing: 0.015em !important;
  border-radius: var(--radius-sm) !important;
  padding: 0.5rem 1.3rem !important;
  font-size: 0.9rem !important;
  transition: all var(--transition) !important;
}
/* Primary */
div.stButton > button[kind='primary'] {
  background: linear-gradient(135deg, #6366f1 0%, #5b21b6 100%) !important;
  border: none !important;
  color: #fff !important;
  box-shadow: var(--shadow-btn) !important;
  font-weight: 600 !important;
}
div.stButton > button[kind='primary']:hover {
  transform: translateY(-3px) !important;
  box-shadow: var(--shadow-btn-hover) !important;
  background: linear-gradient(135deg, #4f46e5 0%, #6d28d9 100%) !important;
}
div.stButton > button[kind='primary']:active {
  transform: translateY(0) !important;
  box-shadow: var(--shadow-btn) !important;
}
/* Secondary */
div.stButton > button[kind='secondary'] {
  background: rgba(255,255,255,0.70) !important;
  border: 1px solid var(--border) !important;
  color: var(--text) !important;
}
div.stButton > button[kind='secondary']:hover {
  border-color: var(--p-light) !important;
  color: var(--p) !important;
  background: rgba(255,255,255,0.92) !important;
  box-shadow: 0 2px 10px rgba(99,102,241,0.12) !important;
}

/* ============================================================
   INPUTS & SELECTS
   ============================================================ */
.stTextInput input,
.stTextArea textarea {
  border-radius: var(--radius-sm) !important;
  border: 1.5px solid rgba(148,163,184,0.25) !important;
  background: rgba(255,255,255,0.72) !important;
  transition: all var(--transition) !important;
  padding: 0.55rem 0.85rem !important;
  font-size: 0.925rem !important;
}
.stTextInput input:focus,
.stTextArea textarea:focus {
  border-color: var(--p) !important;
  box-shadow: 0 0 0 4px rgba(99,102,241,0.12) !important;
  background: #fff !important;
  outline: none !important;
}
.stSelectbox > div[data-baseweb='select'] > div {
  border-radius: var(--radius-sm) !important;
  border: 1.5px solid rgba(148,163,184,0.25) !important;
  background: rgba(255,255,255,0.72) !important;
}

/* ============================================================
   METRIC CARDS
   ============================================================ */
div[data-testid='stMetric'] {
  background: var(--surface) !important;
  backdrop-filter: blur(14px) saturate(1.3) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius) !important;
  padding: 1.1rem 1.2rem !important;
  box-shadow: var(--shadow-card) !important;
  transition: all var(--transition) !important;
}
div[data-testid='stMetric']:hover {
  box-shadow: var(--shadow-card-hover) !important;
  transform: translateY(-2px);
}
div[data-testid='stMetric'] label {
  font-weight: 650 !important;
  color: var(--text2) !important;
  font-size: 0.72rem !important;
  text-transform: uppercase !important;
  letter-spacing: 0.07em !important;
}
div[data-testid='stMetric'] div[data-testid='stMetricValue'] {
  font-weight: 750 !important;
  font-size: 1.75rem !important;
  color: #1e293b !important;
}

/* ============================================================
   DATAFRAME / TABLE
   ============================================================ */
div[data-testid='stDataFrame'] {
  border-radius: var(--radius-sm) !important;
  overflow: hidden !important;
  box-shadow: var(--shadow-card) !important;
  border: 1px solid var(--border) !important;
}
div[data-testid='stDataFrame'] th {
  background: linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%) !important;
  font-weight: 650 !important;
  color: #475569 !important;
  font-size: 0.8rem !important;
  letter-spacing: 0.02em !important;
  text-transform: uppercase !important;
  padding: 0.6rem 0.9rem !important;
}
div[data-testid='stDataFrame'] td {
  font-size: 0.875rem !important;
  padding: 0.5rem 0.9rem !important;
}
div[data-testid='stDataFrame'] tr:hover td {
  background: rgba(99,102,241,0.03) !important;
}

/* ============================================================
   TABS
   ============================================================ */
.stTabs [data-baseweb='tab-list'] {
  gap: 0.5rem !important;
  background: transparent !important;
  border-bottom: 2px solid rgba(148,163,184,0.15) !important;
  padding-bottom: 0.25rem !important;
}
.stTabs [data-baseweb='tab'] {
  border-radius: var(--radius-sm) var(--radius-sm) 0 0 !important;
  font-weight: 550 !important;
  padding: 0.55rem 1.35rem !important;
  font-size: 0.9rem !important;
  transition: all var(--transition) !important;
  border: none !important;
  margin-bottom: -2px !important;
}
.stTabs [aria-selected='true'] {
  background: linear-gradient(180deg, rgba(99,102,241,0.08) 0%, transparent 100%) !important;
  color: var(--p) !important;
  border-bottom: 2px solid var(--p) !important;
  font-weight: 650 !important;
}
.stTabs [aria-selected='false']:hover {
  color: var(--p) !important;
  background: rgba(148,163,184,0.05) !important;
}

/* ============================================================
   CODE BLOCKS
   ============================================================ */
.stCodeBlock, .stCode, pre {
  border-radius: var(--radius-sm) !important;
  font-family: 'JetBrains Mono', 'Fira Code', 'Cascadia Code', monospace !important;
  font-size: 0.8rem !important;
  border: 1px solid rgba(148,163,184,0.15) !important;
}

/* ============================================================
   ALERTS
   ============================================================ */
div[data-testid='stAlert'] {
  border-radius: var(--radius-sm) !important;
  border: none !important;
  font-weight: 520 !important;
  box-shadow: var(--shadow-card) !important;
}

/* ============================================================
   SCROLLBAR
   ============================================================ */
::-webkit-scrollbar { width: 7px; height: 7px; }
::-webkit-scrollbar-track { background: transparent; }
::-webkit-scrollbar-thumb {
  background: rgba(148,163,184,0.35);
  border-radius: 10px;
  border: 2px solid transparent;
  background-clip: content-box;
}
::-webkit-scrollbar-thumb:hover { background: rgba(148,163,184,0.55); background-clip: content-box; }

/* ============================================================
   DIVIDER
   ============================================================ */
hr, .stDivider {
  border-color: rgba(148,163,184,0.18) !important;
  margin: 1.5rem 0 !important;
}

/* ============================================================
   CHECKBOX & RADIO
   ============================================================ */
.stCheckbox label span, [data-testid='stWidgetLabel'] {
  font-weight: 500 !important;
}

/* ============================================================
   FORM SUBMIT BUTTON (FULL-WIDTH)
   ============================================================ */
.stFormSubmitButton > button {
  width: 100% !important;
}

/* ============================================================
   AUTH CARD
   ============================================================ */
.auth-card {
  background: rgba(255,255,255,0.80) !important;
  backdrop-filter: blur(32px) saturate(1.6) !important;
  -webkit-backdrop-filter: blur(32px) saturate(1.6) !important;
  border: 1px solid rgba(255,255,255,0.60) !important;
  border-radius: 24px !important;
  padding: 2.5rem 2.2rem !important;
  box-shadow: 0 25px 70px rgba(0,0,0,0.10), 0 2px 6px rgba(0,0,0,0.04) !important;
}

/* ============================================================
   PROFILE CARD
   ============================================================ */
.profile-card {
  background: linear-gradient(145deg, #6366f1 0%, #7c3aed 40%, #a855f7 100%) !important;
  border-radius: 20px !important;
  padding: 2.4rem 1.6rem !important;
  text-align: center !important;
  color: #fff !important;
  box-shadow: 0 16px 48px rgba(99,102,241,0.32), 0 4px 12px rgba(139,92,246,0.20) !important;
  position: relative !important;
  overflow: hidden !important;
}
.profile-card::before {
  content: '';
  position: absolute; top: -50%; right: -30%;
  width: 200px; height: 200px;
  background: rgba(255,255,255,0.07);
  border-radius: 50%;
  pointer-events: none;
}

/* ============================================================
   GENERIC GLASS CARD
   ============================================================ */
.glass-card {
  background: var(--surface) !important;
  backdrop-filter: blur(18px) saturate(1.4) !important;
  -webkit-backdrop-filter: blur(18px) saturate(1.4) !important;
  border: 1px solid var(--border) !important;
  border-radius: var(--radius-lg) !important;
  padding: 1.6rem !important;
  box-shadow: var(--shadow-card) !important;
  transition: all var(--transition) !important;
}
.glass-card:hover { box-shadow: var(--shadow-card-hover) !important; }

/* ============================================================
   ANIMATIONS
   ============================================================ */
@keyframes fadeSlideUp {
  from { opacity: 0; transform: translateY(16px); }
  to   { opacity: 1; transform: translateY(0); }
}
.animate-in { animation: fadeSlideUp 0.45s cubic-bezier(0.16, 1, 0.3, 1) both; }

/* ============================================================
   STREAMLIT BRAND HIDE
   ============================================================ */
#MainMenu { visibility: hidden; }
footer { visibility: hidden; }
header[data-testid='stHeader'] { background: transparent !important; }

/* ============================================================
   DOWNLOAD BUTTON
   ============================================================ */
.stDownloadButton > button {
  border-radius: var(--radius-sm) !important;
  font-weight: 550 !important;
  transition: all var(--transition) !important;
}

/* ============================================================
   SLIDER
   ============================================================ */
div[data-testid='stSlider'] div[role='slider'] {
  background: var(--p) !important;
  border-color: var(--p) !important;
}

/* ============================================================
   AVATAR
   ============================================================ */
.avatar-img {
  transition: all var(--transition) !important;
}
.avatar-img:hover {
  transform: scale(1.05) !important;
  box-shadow: 0 4px 20px rgba(99,102,241,0.30) !important;
}
.avatar-placeholder {
  transition: all var(--transition) !important;
}
.avatar-placeholder:hover {
  transform: scale(1.05) !important;
}

/* ============================================================
   ANIMATED BACKGROUND
   ============================================================ */
@keyframes bgDrift {
  0%   { background-position: 10% 40%, 90% 20%, 40% 90%; }
  25%  { background-position: 80% 15%, 25% 75%, 75% 35%; }
  50%  { background-position: 60% 80%, 15% 50%, 85% 25%; }
  75%  { background-position: 30% 25%, 70% 30%, 20% 70%; }
  100% { background-position: 10% 40%, 90% 20%, 40% 90%; }
}
@keyframes pulseGlow {
  0%, 100% { opacity: 0.32; }
  50%      { opacity: 0.60; }
}
@keyframes heroFloat {
  0%, 100% { transform: translateY(0px); }
  50%      { transform: translateY(-6px); }
}
</style>
""", unsafe_allow_html=True)