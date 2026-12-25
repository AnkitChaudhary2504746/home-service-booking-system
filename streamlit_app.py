"""Starts the booking page for customers, next to the backend:

streamlit run streamlit_app.py
"""

import streamlit as st

from customer_site.login_cookie import routes

app = st.App("customer_site/main.py", routes=routes)
