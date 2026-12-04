import os
import subprocess
import streamlit as st
import threading
import time
from playwright.sync_api import sync_playwright

# Streamlit Cloud server-la Chromium browser illana auto-install pannum
@st.cache_resource
def install_playwright_browser():
    subprocess.run(["playwright", "install", "chromium"], check=False)

install_playwright_browser()

st.set_page_config(page_title="Mail Box Automator", page_icon="📧", layout="centered")

# Shared state across threads
if "bot_state" not in st.session_state:
    st.session_state.bot_state = {
        "is_running": False,
        "status": "Ready to start",
        "logs": []
    }

state = st.session_state.bot_state

def add_log(msg):
    state["status"] = msg
    state["logs"].append(f"[{time.strftime('%H:%M:%S')}] {msg}")
    if len(state["logs"]) > 20:
        state["logs"].pop(0)

def click_inside_mail(page, context, provider):
    try:
        if provider in ["Yahoo", "AOL"]:
            links = page.locator('div[data-test-id="message-view-body-content"] a[href^="http"]')
        else:
            links = page.locator('div[role="document"] a[href^="http"]')

        if links.count() > 0:
            add_log("Clicking link inside mail...")
            with context.expect_page(timeout=5000) as new_page_info:
                links.first.click(force=True)
            new_tab = new_page_info.value
            new_tab.wait_for_load_state("domcontentloaded", timeout=8000)
            time.sleep(2)
            new_tab.close()
        else:
            add_log("No clickable link found in this mail.")
    except Exception:
        time.sleep(2)

def run_automation(provider, email, password, mode, headless_mode):
    try:
        with sync_playwright() as p:
            add_log(f"Launching browser for {provider}...")
            browser = p.chromium.launch(headless=headless_mode)
            context = browser.new_context()
            page = context.new_page()

            # Login Flow
            if provider == "Yahoo":
                page.goto("https://login.yahoo.com/")
                page.fill('input[name="username"]', email)
                page.click('input[name="signin"]')
                page.wait_for_selector('input[name="password"]', timeout=15000)
                page.fill('input[name="password"]', password)
                page.click('button[name="verifyPassword"]')

            elif provider == "AOL":
                page.goto("https://login.aol.com/")
                page.fill('input[name="username"]', email)
                page.click('input[name="signin"]')
                page.wait_for_selector('input[name="password"]', timeout=15000)
                page.fill('input[name="password"]', password)
                page.click('button[name="verifyPassword"]')

            elif provider == "Outlook":
                page.goto("https://login.live.com/")
                page.fill('input[type="email"]', email)
                page.click('input[type="submit"]')
                page.wait_for_selector('input[type="password"]', timeout=15000)
                page.fill('input[type="password"]', password)
                page.click('input[type="submit"]')
                try:
                    page.wait_for_selector('input[id="idBtn_Back"]', timeout=5000)
                    page.click('input[id="idBtn_Back"]')
                except:
                    pass

            add_log("Logged in! Waiting for inbox to load...")
            time.sleep(5)

            mail_count = 0
            while state["is_running"]:
                if provider in ["Yahoo", "AOL"]:
                    mails = page.locator('a[data-test-id="message-list-item"]')
                else:
                    mails = page.locator('div[role="option"]')

                total = mails.count()
                if total > 0 and mail_count < total:
                    if not state["is_running"]:
                        break

                    mails.nth(mail_count).click()
                    mail_count += 1
                    add_log(f"Opened mail #{mail_count} ({mode})")
                    time.sleep(2.5)

                    if mode == "Open & Click" and state["is_running"]:
                        click_inside_mail(page, context, provider)
                        time.sleep(1.5)
                else:
                    add_log("All visible mails processed. Waiting...")
                    time.sleep(3)

            browser.close()
            add_log("Automation stopped.")
    except Exception as e:
        add_log(f"Error: {str(e)[:120]}")
    finally:
        state["is_running"] = False

# --- STREAMLIT UI ---
st.title("📧 Mail Box Automator")

col1, col2 = st.columns(2)
with col1:
    provider = st.selectbox("Select Mail Provider", ["Yahoo", "AOL", "Outlook"])
with col2:
    mode = st.radio("Action Mode", ["Open Only", "Open & Click"], horizontal=True)

email = st.text_input("Email ID", placeholder="example@yahoo.com")
password = st.text_input("Password", type="password", placeholder="••••••••")

# Cloud-la default-a True irukura maari vachiruken
headless_mode = st.checkbox("Run in Background (Headless Mode - Enable for Cloud)", value=True)

btn_col1, btn_col2 = st.columns(2)

with btn_col1:
    if st.button("▶️ START", use_container_width=True, disabled=state["is_running"], type="primary"):
        if not email or not password:
            st.warning("Email and Password rendum enter pannunga da!")
        else:
            state["is_running"] = True
            state["logs"] = []
            add_log("Starting automation...")
            t = threading.Thread(
                target=run_automation,
                args=(provider, email, password, mode, headless_mode),
                daemon=True
            )
            t.start()
            st.rerun()

with btn_col2:
    if st.button("⏹️ STOP", use_container_width=True, disabled=not state["is_running"]):
        state["is_running"] = False
        add_log("Stopping... Current step mudinjathum ninnudum.")
        st.rerun()

st.divider()
st.subheader(f"Status: {state['status']}")

# Live logs display
if state["logs"]:
    st.code("\n".join(state["logs"]), language="text")

# Auto-refresh UI every 2 seconds while running
if state["is_running"]:
    time.sleep(2)
    st.rerun()
