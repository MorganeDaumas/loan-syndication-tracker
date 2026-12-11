import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Loan Syndication Tracker", page_icon="🤝", layout="wide", initial_sidebar_state="collapsed")
st.markdown(
    """
    <style>
    header[data-testid="stHeader"], footer, [data-testid="stSidebar"], [data-testid="stToolbar"] {display: none !important;}
    .block-container, [data-testid="stMainBlockContainer"] {padding: 0 !important; max-width: 100% !important;}
    [data-testid="stAppViewContainer"], .stApp {background: #06080c;}
    iframe {height: 100vh !important; width: 100% !important; border: 0; display: block;}
    [data-testid="stVerticalBlock"] {gap: 0 !important;}
    </style>
    """,
    unsafe_allow_html=True,
)
components.iframe("terminal/", height=900, scrolling=True)
