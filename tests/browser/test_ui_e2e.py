"""End-to-end Playwright browser tests verifying UI, charts, responsive widths, dark mode, and admin panel."""

from pathlib import Path
import subprocess
import sys
import time
import uuid

from playwright.sync_api import sync_playwright
import pytest
import requests

BASE_DIR = Path(__file__).resolve().parent.parent.parent
SCREENSHOT_DIR = BASE_DIR / "docs" / "screenshots"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)


@pytest.fixture(scope="module")
def live_server_url():
    port = 8765
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        cwd=str(BASE_DIR),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        sess = requests.Session()
        sess.trust_env = False
        for _ in range(40):
            try:
                r = sess.get(f"{url}/health", timeout=1)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.35)
        else:
            raise RuntimeError("Live Uvicorn test server failed to start.")
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_browser_full_user_and_admin_flows(live_server_url):
    from app.core.security import hash_password
    from app.database import SessionLocal
    from app.models.auth import Role, User, UserRole
    from app.models.workspace import Watchlist

    uid = uuid.uuid4().hex[:8]
    admin_user = f"pw_admin_{uid}"
    admin_pwd = f"AdmPass@{uid}"
    db = SessionLocal()
    try:
        role = db.query(Role).filter(Role.name == "admin").first()
        u = User(
            username=admin_user,
            email=f"{admin_user}@example.com",
            full_name="Playwright Admin",
            password_hash=hash_password(admin_pwd),
            is_active=True,
            is_verified=True,
        )
        db.add(u)
        db.flush()
        db.add(UserRole(user_id=u.id, role_id=role.id))
        db.add(Watchlist(user_id=u.id, name="Admin Watchlist"))
        db.commit()
    finally:
        db.close()

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            context = browser.new_context(viewport={"width": 1440, "height": 900})
            page = context.new_page()

            console_errors = []
            page.on("pageerror", lambda err: console_errors.append(str(err)))

            # 1. Landing Page & Interactive Arbitrage Preview
            page.goto(live_server_url, wait_until="networkidle")
            assert "Transform Agricultural Data into" in page.content()
            page.wait_for_timeout(500)
            page.screenshot(path=str(SCREENSHOT_DIR / "01_landing_light.png"), full_page=False)

            # Toggle Dark Mode on landing page
            page.locator("[data-theme-toggle]").first.click()
            assert page.locator("html").get_attribute("data-theme") == "dark"
            page.screenshot(path=str(SCREENSHOT_DIR / "02_landing_dark.png"), full_page=False)
            page.locator("[data-theme-toggle]").first.click()

            # 2. Login Page & Authentication
            page.goto(f"{live_server_url}/login", wait_until="networkidle")
            page.fill("#loginIdentifier", admin_user)
            page.fill("#loginPassword", admin_pwd)
            page.click("#loginSubmitBtn")
            page.wait_for_url(f"{live_server_url}/dashboard", timeout=10000)
            page.wait_for_function(
                "() => document.getElementById('kpiCommodities') && document.getElementById('kpiCommodities').innerText !== '—'",
                timeout=15000,
            )
            page.wait_for_timeout(1200)
            assert page.locator("#kpiCommodities").inner_text() != "—"
            page.screenshot(path=str(SCREENSHOT_DIR / "03_dashboard.png"), full_page=False)

            # Sidebar Collapse, Hover-Expand, Hover Dropdown & Hidden Tech Links Check
            sidebar_hrefs = page.locator(".am-sidebar a[href]").evaluate_all("els => els.map(e => e.getAttribute('href'))")
            for hidden_href in ("/data-sources", "/data-quality", "/evaluation", "/methodology"):
                assert hidden_href not in sidebar_hrefs

            page.click("#sidebarToggleBtn")
            assert "sidebar-collapsed" in (page.locator("body").get_attribute("class") or "")
            page.locator(".am-sidebar").hover(position={"x": 30, "y": 120})
            page.wait_for_timeout(300)
            assert "sidebar-hover-expanded" in (page.locator("body").get_attribute("class") or "")
            assert page.locator(".am-sidebar").bounding_box()["width"] >= 240

            # Hover dropdown opens Markets & Prices submenu cleanly
            page.locator('[data-nav-group="markets"] .am-nav-group-toggle').hover()
            page.wait_for_timeout(300)
            assert "is-hover-open" in (page.locator('[data-nav-group="markets"]').get_attribute("class") or "")
            assert page.locator('.am-sidebar a[href="/prices"]').is_visible()

            # Removing cursor minimizes sidebar & closes hover dropdown
            page.mouse.move(600, 300)
            page.wait_for_timeout(300)
            assert "sidebar-hover-expanded" not in (page.locator("body").get_attribute("class") or "")
            assert "is-hover-open" not in (page.locator('[data-nav-group="markets"]').get_attribute("class") or "")
            assert "sidebar-collapsed" in (page.locator("body").get_attribute("class") or "")
            assert page.locator(".am-sidebar").bounding_box()["width"] <= 90
            page.click("#sidebarToggleBtn")

            # 3. Mandi Prices Explorer, Commodities Sparklines & Market Detail
            page.goto(f"{live_server_url}/prices", wait_until="networkidle")
            page.wait_for_timeout(900)
            assert page.locator("#pricesTableBody tr").count() > 0
            page.screenshot(path=str(SCREENSHOT_DIR / "04_mandi_prices.png"), full_page=False)

            page.goto(f"{live_server_url}/commodities", wait_until="networkidle")
            page.wait_for_timeout(800)
            assert page.locator("#commodityGrid svg").count() >= 10

            page.goto(f"{live_server_url}/markets/GJ-RAJ-01", wait_until="networkidle")
            page.wait_for_timeout(800)
            assert page.locator("#mktHistBody tr").count() > 0

            # 4. Arbitrage Analyzer & Transport
            page.goto(f"{live_server_url}/arbitrage", wait_until="networkidle")
            page.wait_for_timeout(800)
            assert "22.50%" in page.locator("#arbNetPct").inner_text()
            page.screenshot(path=str(SCREENSHOT_DIR / "05_arbitrage.png"), full_page=False)

            page.goto(f"{live_server_url}/transport", wait_until="networkidle")
            page.wait_for_timeout(700)
            assert page.locator("#trResTotalFreight").inner_text() != "—"

            # 5. NumPy Arbitrage Matrix
            page.goto(f"{live_server_url}/arbitrage-matrix", wait_until="networkidle")
            page.wait_for_timeout(1200)
            assert page.locator("#mxOppBody tr").count() > 0
            page.screenshot(path=str(SCREENSHOT_DIR / "06_arbitrage_matrix.png"), full_page=False)

            # 6. Price Volatility, Forecasting, Evaluation & Map
            page.goto(f"{live_server_url}/volatility", wait_until="networkidle")
            page.wait_for_timeout(900)
            assert page.locator("#volLatest").inner_text() != "—"

            page.goto(f"{live_server_url}/forecast", wait_until="networkidle")
            page.wait_for_timeout(1200)
            assert page.locator("#fcTableBody tr").count() > 0
            page.screenshot(path=str(SCREENSHOT_DIR / "07_forecasting.png"), full_page=False)

            page.goto(f"{live_server_url}/evaluation", wait_until="networkidle")
            page.wait_for_timeout(1100)
            assert page.locator("#mStdVal").inner_text() != "—"
            assert page.locator("#evModelChart .js-plotly-plot, #evModelChart .plot-container").count() > 0
            page.screenshot(path=str(SCREENSHOT_DIR / "08_evaluation_metrics.png"), full_page=False)

            page.goto(f"{live_server_url}/data-quality", wait_until="networkidle")
            page.wait_for_timeout(700)
            assert "Groundnut" in page.locator("#rxResultBox").inner_text()

            page.goto(f"{live_server_url}/data-sources", wait_until="networkidle")
            page.wait_for_timeout(500)
            assert "AGMARKNET" in page.content()

            page.goto(f"{live_server_url}/compare", wait_until="networkidle")
            page.wait_for_timeout(900)
            assert page.locator("#cmpTableBody tr").count() >= 2

            page.goto(f"{live_server_url}/map", wait_until="networkidle")
            page.wait_for_timeout(700)
            assert page.locator("#mandiLeafletMap").is_visible()

            # 7. Admin Panel, KPIs, User Creation Modal, Data Sources & Tabs
            page.goto(f"{live_server_url}/admin", wait_until="networkidle")
            page.wait_for_timeout(900)
            assert page.locator("#admUsersBody tr").count() > 0
            assert page.locator("#admKpiUsers").inner_text() != "—"
            page.screenshot(path=str(SCREENSHOT_DIR / "09_admin_panel.png"), full_page=False)
            page.click('button[data-bs-target="#tabMaster"]')
            page.wait_for_timeout(300)
            assert page.locator("#admCommBody tr").count() >= 20
            page.click('button[data-bs-target="#tabLogs"]')
            page.wait_for_timeout(300)
            assert page.locator("#admSourcesBody tr").count() >= 4

            # 8. Responsive Viewport Checks (360, 390, 768, 1024, 1440, 1920) & Mobile Drawer Interaction
            for w, h in [(360, 780), (390, 844), (768, 1024), (1024, 768), (1440, 900), (1920, 1080)]:
                page.set_viewport_size({"width": w, "height": h})
                page.goto(f"{live_server_url}/dashboard", wait_until="networkidle")
                page.wait_for_timeout(400)
                overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 4")
                assert not overflow, f"Horizontal overflow detected at {w}x{h}"

            # Verify phone drawer toggle + dropdown accordion at 360x780
            page.set_viewport_size({"width": 360, "height": 780})
            page.goto(f"{live_server_url}/dashboard", wait_until="networkidle")
            page.wait_for_timeout(300)
            page.click("#sidebarToggleBtn")
            page.wait_for_timeout(300)
            assert "sidebar-mobile-open" in (page.locator("body").get_attribute("class") or "")
            page.click('[data-nav-group="markets"] .am-nav-group-toggle')
            page.wait_for_timeout(300)
            assert page.locator('.am-sidebar a[href="/prices"]').is_visible()
            page.click("#mobileSidebarCloseBtn")
            page.wait_for_timeout(300)
            assert "sidebar-mobile-open" not in (page.locator("body").get_attribute("class") or "")

            assert len(console_errors) == 0, f"Uncaught JS errors: {console_errors}"
            browser.close()
    finally:
        db = SessionLocal()
        try:
            db.query(User).filter(User.username == admin_user).delete()
            db.commit()
        finally:
            db.close()
