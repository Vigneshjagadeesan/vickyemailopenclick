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
            state["screenshot"] = page.screenshot(type="jpeg", quality=60)
    except Exception:
        pass

def block_heavy_resources(route):
    if route.request.resource_type in ["image", "media"]:
        route.abort()
    else:
        route.continue_()

def get_mail_locator(page, provider):
    if provider in ["Yahoo", "AOL"]:
        selectors = [
            'a[data-test-id="message-list-item"]',
            'li[data-test-id="message-list-item"]',
            'div[data-test-id="virtual-list"] a[role="article"]',
            'table[role="grid"] tr[role="row"]',
            'div[role="main"] a[href*="/d/folders/"]'
        ]
        for sel in selectors:
            loc = page.locator(sel)
            if loc.count() > 0:
                return loc
        return page.locator('a[data-test-id="message-list-item"]')
    else:
        return page.locator('div[role="option"], div[data-convid]')

def click_inside_mail(page, context, provider):
    try:
        if provider in ["Yahoo", "AOL"]:
            links = page.locator('div[data-test-id="message-view-body-content"] a[href^="http"], div[role="main"] a[href^="http"]')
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
            add_log(f"Launching desktop browser for {provider}...")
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
                viewport={"width": 1366, "height": 768}
            )
            page = context.new_page()
            page.route("**/*", block_heavy_resources)

            if provider in ["Yahoo", "AOL"]:
                # Direct Mail login URL use pandrom (login mudinjathum direct-a mail open aagum)
                login_url = (
                    "https://login.yahoo.com/?.src=ym&.done=https%3A%2F%2Fmail.yahoo.com%2F"
                    if provider == "Yahoo"
                    else "https://login.aol.com/?.src=ym&.done=https%3A%2F%2Fmail.aol.com%2F"
                )
                
                page.goto(login_url, wait_until="domcontentloaded", timeout=30000)
                time.sleep(2)
                safe_screenshot(page)

                email_box = page.locator('input[name="username"], input[id="login-username"]')
                email_box.wait_for(timeout=15000)
                email_box.fill(email)
                page.locator('input[id="login-signin"], button[id="login-signin"]').click()
                add_log("Email entered, waiting for password screen...")
                time.sleep(3)
                safe_screenshot(page)

                pass_box = page.locator('input[name="password"], input[id="login-passwd"]')
                pass_box.wait_for(timeout=15000)
                pass_box.fill(password)
                page.locator('button[id="login-signin"], button[name="verifyPassword"]').click()
                
                add_log("Password submitted! Waiting for session redirect...")
                # Login page-la irunthu automatic-a redirect aagura varaikum wait pandrom
                try:
                    page.wait_for_url(lambda url: "login." not in url, timeout=20000)
                except Exception:
                    pass
                time.sleep(4)
                safe_screenshot(page)

                # Innum home page-la iruntha, R pakkathula irukura Mail icon-a click pannum
                if "mail." not in page.url:
                    add_log("Clicking Mail icon near profile...")
                    mail_icon = page.locator('a[id="ybarMailLink"], a[href*="mail.yahoo.com"], a[href*="mail.aol.com"]').first
                    if mail_icon.count() > 0:
                        mail_icon.click(force=True)
                    else:
                        page.goto("https://mail.yahoo.com/" if provider == "Yahoo" else "https://mail.aol.com/")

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
                time.sleep(3)
                try:
                    page.locator('input[id="idBtn_Back"], button[id="declineButton"]').click(timeout=5000)
                except Exception:
                    pass
                
                add_log("Login submitted! Opening Outlook Inbox...")
                time.sleep(4)
                page.goto("https://outlook.live.com/mail/0/", wait_until="domcontentloaded", timeout=30000)

            add_log("Waiting 8s for inbox messages to render...")
            time.sleep(8)
            safe_screenshot(page)

            mail_count = 0
            while state["is_running"]:
                mails = get_mail_locator(page, provider)
                total = mails.count()

                if total > 0 and mail_count < total:
                    if not state["is_running"]:
                        break

                    add_log(f"Found {total} mails. Opening mail #{mail_count + 1}...")
                    mails.nth(mail_count).click(force=True)
                    mail_count += 1
                    time.sleep(3)
                    safe_screenshot(page)

                    if mode == "Open & Click" and state["is_running"]:
                        click_inside_mail(page, context, provider)
                        time.sleep(1.5)

                    if get_mail_locator(page, provider).count() == 0:
                        page.go_back(wait_until="domcontentloaded")
                        time.sleep(2)
                else:
                    add_log(f"Scanning inbox (Current URL: {page.url[:38]}...)")
                    safe_screenshot(page)
                    time.sleep(4)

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
