import os
import subprocess
import streamlit as st
import threading
import time
from playwright.sync_api import sync_playwright

@st.cache_resource
def install_playwright_browser():
    subprocess.run(["playwright", "install", "chromium"], check=False)

install_playwright_browser()

st.set_page_config(page_title="Mail Box Automator", page_icon="📧", layout="centered")

@st.cache_resource
def get_shared_state():
    return {
        "is_running": False,
        "status": "Ready to start",
        "logs": [],
        "screenshot": None
    }

state = get_shared_state()

def add_log(msg):
    state["status"] = msg
    state["logs"].append(f"[{time.strftime('%H:%M:%S')}] {msg}")
    if len(state["logs"]) > 20:
        state["logs"].pop(0)

def safe_screenshot(page):
    try:
        if not page.is_closed():
            state["screenshot"] = page.screenshot(type="jpeg", quality=50)
    except Exception:
        pass

def block_heavy_resources(route):
    # RAM save panna images, media, fonts ellam block pandrom
    if route.request.resource_type in ["image", "media", "font"]:
        route.abort()
    else:
        route.continue_()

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
    browser = None
    try:
        with sync_playwright() as p:
            add_log(f"Launching ultra-light browser for {provider}...")
            browser = p.chromium.launch(
                headless=headless_mode,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--disable-extensions",
                    "--single-process",
                    "--no-zygote",
                    "--disable-blink-features=AutomationControlled"
                ]
            )
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
                viewport={"width": 1024, "height": 600}
            )
            page = context.new_page()
            # Heavy images/ads block panni memory crash-a thadukkum
            page.route("**/*", block_heavy_resources)

            if provider in ["Yahoo", "AOL"]:
                login_url = "https://login.yahoo.com/" if provider == "Yahoo" else "https://login.aol.com/"
                mail_url = "https://mail.yahoo.com/" if provider == "Yahoo" else "https://mail.aol.com/"
                
                page.goto(login_url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(2)
                safe_screenshot(page)

                email_box = page.locator('input[name="username"], input[id="login-username"]')
                email_box.wait_for(timeout=15000)
                email_box.fill(email)
                email_box.press("Enter")
                add_log("Email entered, waiting for password screen...")
                time.sleep(3)
                safe_screenshot(page)

                pass_box = page.locator('input[name="password"], input[id="login-passwd"]')
                pass_box.wait_for(timeout=15000)
                pass_box.fill(password)
                pass_box.press("Enter")
                
                add_log("Login submitted! Opening Mail Box...")
                time.sleep(5)
                page.goto(mail_url, wait_until="domcontentloaded", timeout=30000)

            elif provider == "Outlook":
                page.goto("https://login.live.com/", wait_until="domcontentloaded", timeout=30000)
                time.sleep(2)
                safe_screenshot(page)

                email_box = page.locator('input[type="email"]')
                email_box.wait_for(timeout=15000)
                email_box.fill(email)
                email_box.press("Enter")
                add_log("Email entered, waiting for password screen...")
                time.sleep(3)
                safe_screenshot(page)

                pass_box = page.locator('input[type="password"]')
                pass_box.wait_for(timeout=15000)
                pass_box.fill(password)
                pass_box.press("Enter")
                time.sleep(2)
                try:
                    page.locator('input[id="idBtn_Back"], button[id="declineButton"]').click(timeout=5000)
                except Exception:
                    pass
                
                add_log("Login submitted! Opening Outlook Mail Box...")
                time.sleep(4)
                page.goto("https://outlook.live.com/mail/0/", wait_until="domcontentloaded", timeout=30000)

            add_log("Waiting for inbox messages to load...")
            time.sleep(6)
            safe_screenshot(page)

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
                    safe_screenshot(page)

                    if mode == "Open & Click" and state["is_running"]:
                        click_inside_mail(page, context, provider)
                        time.sleep(1.5)
                else:
                    add_log("Waiting for mails or all visible mails done...")
                    safe_screenshot(page)
                    time.sleep(3)

            if browser:
                browser.close()
            add_log("Automation stopped.")
    except Exception as e:
        add_log(f"Error: {str(e)[:150]}")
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

headless_mode = st.checkbox("Run in Background (Headless Mode - Enable for Cloud)", value=True)

btn_col1, btn_col2 = st.columns(2)

with btn_col1:
    if st.button("▶️ START", use_container_width=True, disabled=state["is_running"], type="primary"):
        if not email or not password:
            st.warning("Email and Password rendum enter pannunga da!")
        else:
            state["is_running"] = True
            state["logs"] = []
            state["screenshot"] = None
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

if state["logs"]:
    st.code("\n".join(state["logs"]), language="text")

if state["screenshot"]:
    st.image(state["screenshot"], caption="Live Browser View", use_container_width=True)

if state["is_running"]:
    time.sleep(2)
    st.rerun()
