#!/usr/bin/env python3
import os
import time
import json
import smtplib
import argparse
import requests
from datetime import datetime, timezone
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# -------- Optional imports (Selenium) --------
SELENIUM_OK = False
try:
    from selenium import webdriver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.common.by import By
    from selenium.webdriver.support.ui import WebDriverWait
    from selenium.webdriver.support import expected_conditions as EC
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager
    SELENIUM_OK = True
except Exception as e:
    # Show the real reason if Selenium isn't available
    print(f"[Selenium import failed] {e}")
    webdriver = None

try:
    import yaml
except ImportError:
    yaml = None

STATE_FILE = "state.json"

def load_yaml(path):
    if yaml is None:
        raise RuntimeError("PyYAML is not installed. Run: pip install -r requirements.txt")
    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

def load_state(path):
    if not os.path.exists(path):
        return {"seen_ids": {}}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)

def save_state(path, state):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)

# ---------------- Greenhouse ----------------
def greenhouse_fetch(company_slug):
    url = f"https://boards-api.greenhouse.io/v1/boards/{company_slug}/jobs"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()
    jobs = []
    for j in data.get("jobs", []):
        jobs.append({
            "id": str(j.get("id")),
            "title": j.get("title", ""),
            "link": j.get("absolute_url", ""),
            "location": (j.get("location") or {}).get("name", ""),
            "company": company_slug
        })
    return jobs

# ---------------- Lever ----------------
def lever_fetch(company_slug):
    url = f"https://api.lever.co/v0/postings/{company_slug}?mode=json"
    r = requests.get(url, timeout=30)
    r.raise_for_status()
    data = r.json()
    jobs = []
    for j in data:
        jid = str(j.get("id") or j.get("postingId") or j.get("lever_id") or j.get("createdAt"))
        title = j.get("text", "")
        absolute_url = j.get("hostedUrl") or j.get("applyUrl") or ""
        location = ""
        if isinstance(j.get("categories"), dict):
            location = j["categories"].get("location", "") or ""
        jobs.append({
            "id": jid,
            "title": title,
            "link": absolute_url,
            "location": location,
            "company": company_slug
        })
    return jobs

# ---------------- Selenium (Generic URL) ----------------
def selenium_fetch(target):
    if not SELENIUM_OK:
        raise RuntimeError("Selenium not available. Please install deps and ensure Chrome is installed.")

    url = target["url"]
    company = target.get("company") or target.get("slug") or url
    selectors = target.get("selectors", {})

    # Defaults (can be overridden in config)
    card_sel = selectors.get("card", "a")
    title_sel = selectors.get("title")  # None => use link text
    link_attr = selectors.get("link_attr", "href")
    location_sel = selectors.get("location")  # optional

    # Headless Chrome
    chrome_options = Options()
    chrome_options.add_argument("--headless=new")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=chrome_options)

    try:
        driver.get(url)
        # Wait for cards; if custom selector fails, fallback to 'a'
        try:
            WebDriverWait(driver, 20).until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, card_sel))
            )
        except Exception:
            card_sel = "a"
            WebDriverWait(driver, 10).until(
                EC.presence_of_all_elements_located((By.CSS_SELECTOR, card_sel))
            )

        cards = driver.find_elements(By.CSS_SELECTOR, card_sel)
        jobs = []

        # Filters to keep only real job links (Amazon-specific allowlist included)
        allow_domains = ("amazon.jobs", "jobs.amazon.com")
        must_contain = ("/jobs/",)  # looks like a job posting
        deny_fragments = (
            "privacy", "candidate-privacy", "terms", "policy", "help",
            "transcript", "youtube", "youtu.be", "login", "signin", "logout"
        )

        for el in cards:
            try:
                href = (el.get_attribute(link_attr) or "").strip()
                if not href:
                    continue
                href_l = href.lower()
                if not href_l.startswith("http"):
                    continue

                # Domain allowlist + path must contain '/jobs/'
                if not any(d in href_l for d in allow_domains):
                    continue
                if not any(token in href_l for token in must_contain):
                    continue
                if any(bad in href_l for bad in deny_fragments):
                    continue

                # Title
                if title_sel:
                    try:
                        title = el.find_element(By.CSS_SELECTOR, title_sel).get_attribute("innerText").strip()
                    except Exception:
                        title = el.text.strip()
                else:
                    title = el.text.strip()

                if not title or len(title.split()) < 2:
                    continue

                # Location (optional)
                location = ""
                if location_sel:
                    try:
                        location = el.find_element(By.CSS_SELECTOR, location_sel).text.strip()
                    except Exception:
                        location = ""

                jid = href  # link as ID for Selenium targets
                jobs.append({
                    "id": jid,
                    "title": title,
                    "link": href,
                    "location": location,
                    "company": company
                })
            except Exception:
                continue

        # De-dupe by link
        return list({j["id"]: j for j in jobs}.values())
    finally:
        try:
            driver.quit()
        except Exception:
            pass

# ---------------- Filtering / Email ----------------
def filter_jobs(jobs, keywords):
    if not keywords:
        return jobs
    kws = [k.lower() for k in keywords]
    filtered = []
    for j in jobs:
        text = f"{j['title']} {j.get('location','')} {j.get('link','')}".lower()
        if any(k in text for k in kws):
            filtered.append(j)
    return filtered

def send_email(smtp_conf, jobs):
    if not jobs:
        return
    server = smtp_conf.get("server", "smtp.gmail.com")
    port = int(smtp_conf.get("port", 587))
    username = smtp_conf["username"]
    password = smtp_conf["password"]
    from_email = smtp_conf.get("from_email", username)
    to_emails = smtp_conf.get("to_emails")
    if isinstance(to_emails, str):
        to_emails = [to_emails]

    # Build body
    lines = []
    companies = sorted(set(j["company"] for j in jobs))
    subject = f"New job(s): {', '.join(companies)}"
    for i, j in enumerate(jobs, start=1):
        lines.append(f"{i}. {j['company']} — {j['title']}")
        if j.get("location"):
            lines.append(f"   Location: {j['location']}")
        if j.get("link"):
            lines.append(f"   {j['link']}")
        lines.append("")
    body = "\n".join(lines).strip()

    msg = MIMEMultipart()
    msg["From"] = from_email
    msg["To"] = ", ".join(to_emails)
    msg["Subject"] = subject
    msg.attach(MIMEText(body, "plain", "utf-8"))

    s = None
    try:
        s = smtplib.SMTP(server, port, timeout=30)
        s.ehlo(); s.starttls(); s.ehlo()
        s.login(username, password)
        s.sendmail(from_email, to_emails, msg.as_string())
        print(f"Email sent to {to_emails}.")
    finally:
        try:
            if s: s.quit()
        except Exception:
            pass

# ---------------- Orchestration ----------------
def poll_once(cfg, state_path):
    state = load_state(state_path)
    seen = state.get("seen_ids", {})  # { seen_key: { job_id: last_seen_iso } }
    resurface_days = int(cfg.get("resurface_days", 0))  # 0 = disabled
    now_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")

    all_new = []
    for target in cfg.get("targets", []):
        platform = target.get("platform")
        company = target.get("slug") or target.get("company") or target.get("url")

        try:
            if platform == "greenhouse":
                jobs = greenhouse_fetch(target["slug"])
            elif platform == "lever":
                jobs = lever_fetch(target["slug"])
            elif platform in ("selenium", "generic"):
                jobs = selenium_fetch(target)
            else:
                print(f"Skipping {company}: unknown platform {platform}")
                continue
        except Exception as e:
            print(f"Skipping {company} due to error: {e}")
            continue

        jobs = filter_jobs(jobs, target.get("keywords", []))
        seen_key = f"{platform}:{company}"
        raw_seen = seen.get(seen_key, {})

        # Backward compatibility: old state used a list; new uses dict {id: last_seen_iso}
        if isinstance(raw_seen, list):
            seen_map = {jid: now_iso for jid in raw_seen}
        else:
            seen_map = dict(raw_seen)

        new_jobs = []
        for j in jobs:
            jid = j["id"]
            last_seen = seen_map.get(jid)
            is_new = last_seen is None
            resurfaced = False
            if (not is_new) and resurface_days > 0:
                try:
                    last_dt = datetime.fromisoformat((last_seen or "").replace("Z", "+00:00"))
                    resurfaced = (datetime.now(timezone.utc) - last_dt).days >= resurface_days
                except Exception:
                    resurfaced = False

            if is_new or resurfaced:
                new_jobs.append(j)

            # update last_seen timestamp
            seen_map[jid] = now_iso

        if new_jobs:
            print(f"{company}: {len(new_jobs)} new/resurfaced job(s).")
            all_new.extend(new_jobs)

        seen[seen_key] = seen_map

    state["seen_ids"] = seen
    save_state(state_path, state)

    if all_new:
        send_email(cfg["smtp"], all_new)
    else:
        print("No new jobs.")

def main():
    p = argparse.ArgumentParser(description="Universal Job Notifier (Greenhouse/Lever/Selenium-Generic)")
    p.add_argument("--config", "-c", default="config.yaml", help="Path to YAML config")
    p.add_argument("--interval", "-i", type=int, default=0, help="Polling interval in minutes (0 = run once and exit)")
    args = p.parse_args()

    cfg = load_yaml(args.config)
    state_path = cfg.get("state_file", STATE_FILE)

    if args.interval <= 0:
        poll_once(cfg, state_path)
        return

    try:
        while True:
            poll_once(cfg, state_path)
            time.sleep(args.interval * 60)
    except KeyboardInterrupt:
        print("Stopped.")

if __name__ == "__main__":
    main()
