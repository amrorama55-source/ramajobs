import csv
import json
import os
import re
import smtplib
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

# ==============================================================================
# CONFIGURATION & CV PROFILE (Rama Khaled Amro)
# ==============================================================================
BASE_DIR = Path(__file__).resolve().parent
SEEN_FILE = BASE_DIR / "seen_jobs.json"
CSV_FILE = BASE_DIR / "matched_jobs.csv"
JSON_FILE = BASE_DIR / "matched_jobs.json"

MIN_MATCH_SCORE = int(os.getenv("MIN_MATCH_SCORE", "90"))
USER_AGENT = "RemoteJobRadar/1.0 (+https://github.com/remote-job-radar)"

# Email settings (set via GitHub Secrets or environment variables)
EMAIL_SENDER = os.getenv("EMAIL_SENDER", "")
EMAIL_PASSWORD = os.getenv("EMAIL_PASSWORD", "")
EMAIL_RECEIVER = os.getenv("EMAIL_RECEIVER", "amrorama55@gmail.com")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))

# Optional Telegram settings
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "")

# Hard-exclude jobs that require phone calls or restrict to non-Jordan regions
CALL_EXCLUSIONS = [
    "phone support",
    "call center",
    "call centre",
    "cold calling",
    "inbound calls",
    "outbound calls",
    "voice support",
    "telemarketing",
    "telephone",
    "sales calls",
    "phone-based",
]

LOCATION_EXCLUSIONS = [
    "us only",
    "usa only",
    "u.s. only",
    "united states only",
    "must reside in the us",
    "must be located in the us",
    "authorized to work in the us",
    "uk only",
    "united kingdom only",
    "canada only",
    "eu only",
    "european union only",
    "within europe",
    "europe only",
    "germany only",
    "australia only",
    "us citizens only",
    "latam",
    "latin america",
    "north america only",
    "americas only",
]

ROLE_EXCLUSIONS = [
    "software engineer",
    "full stack",
    "fullstack",
    "full-stack",
    "frontend",
    "front-end",
    "backend",
    "back-end",
    "devops",
    "site reliability",
    "mobile developer",
    "ios developer",
    "android developer",
    "cloud architect",
    "data engineer",
    "machine learning engineer",
    "ml engineer",
    "cybersecurity",
    "embedded",
    "senior ",
    "sr. ",
    "sr ",
    "principal ",
    "staff ",
    "director",
    "vp ",
    "vice president",
    "head of",
    "chief ",
]

# Weighted skill keywords from Rama's CV
CORE_SKILLS: dict[str, int] = {
    # AI & Data Evaluation (Highest fit)
    "ai trainer": 25,
    "ai evaluator": 25,
    "content evaluator": 25,
    "data labeling": 22,
    "data annotation": 22,
    "prompt engineering": 20,
    "fact-checking": 20,
    "fact checking": 20,
    "rubric": 18,
    "llm": 18,
    "rlhf": 22,
    "audio evaluation": 22,
    "transcript": 16,
    "linguist": 20,
    "arabic": 25,
    "bilingual": 18,
    # QA, Moderation & Operations
    "quality assurance": 18,
    "qa ": 14,
    "content moderation": 20,
    "trust and safety": 18,
    "remote operations": 18,
    "saas operations": 16,
    "back office": 16,
    "back-office": 16,
    "data entry": 18,
    "chat support": 18,
    "email support": 18,
    "non-voice": 22,
    "non voice": 22,
    "customer support": 14,
    "customer service": 14,
    "logistics": 12,
    "shipment": 10,
    "documentation": 10,
}

JORDAN_FRIENDLY_TERMS = [
    "worldwide",
    "anywhere",
    "global",
    "emea",
    "mena",
    "middle east",
    "jordan",
    "amman",
    "arabic",
    "remote",
]


def fetch_json(url: str, timeout: int = 20) -> Any:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def fetch_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def clean_html(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", text).strip()


def score_job(title: str, description: str, location: str) -> tuple[int, list[str], str]:
    """Return (score 0-100, matched_skills, exclusion_reason)."""
    title_lower = (title or "").lower()
    loc_lower = (location or "").lower()
    combined = f"{title} {description} {location}".lower()

    for term in ROLE_EXCLUSIONS:
        if term in title_lower:
            return 0, [], f"Excluded (role): {term}"

    for term in CALL_EXCLUSIONS:
        if term in combined:
            return 0, [], f"Excluded (calls): {term}"

    for term in LOCATION_EXCLUSIONS:
        if term in combined:
            return 0, [], f"Excluded (location): {term}"

    # Require Jordan/MENA/Worldwide/Anywhere if location is specified as a restricted country/region
    allowed_loc_terms = ["worldwide", "anywhere", "global", "jordan", "amman", "mena", "middle east", "arab", "remote"]
    blocked_exact_locs = ["usa", "us", "united states", "uk", "united kingdom", "canada", "europe", "eu", "germany", "france", "spain", "india", "australia", "brazil", "mexico", "poland"]
    if loc_lower:
        is_allowed = any(t in loc_lower for t in ["worldwide", "anywhere", "global", "jordan", "amman", "mena", "middle east"])
        if not is_allowed and (loc_lower in blocked_exact_locs or any(b in loc_lower.split(",") for b in blocked_exact_locs) or "europe" in loc_lower):
            return 0, [], f"Excluded (location): {location}"

    score = 0
    matched: list[str] = []

    for skill, weight in CORE_SKILLS.items():
        if skill in combined:
            score += weight
            matched.append(skill.strip())

    # Bonus for Jordan / MENA / Worldwide remote
    loc_lower = (location or "").lower()
    if any(t in loc_lower or t in combined for t in ["worldwide", "anywhere", "jordan", "mena", "middle east"]):
        score += 15
    elif "remote" in loc_lower or "remote" in title.lower():
        score += 8

    # Cap at 100
    score = min(score, 100)
    return score, matched, ""


# ==============================================================================
# JOB SOURCES
# ==============================================================================
def get_remotive_jobs() -> list[dict[str, str]]:
    jobs = []
    try:
        data = fetch_json("https://remotive.com/api/remote-jobs?limit=100")
        for item in data.get("jobs", []):
            jobs.append({
                "id": f"remotive-{item.get('id')}",
                "title": item.get("title", ""),
                "company": item.get("company_name", ""),
                "location": item.get("candidate_required_location", "Remote"),
                "url": item.get("url", ""),
                "description": clean_html(item.get("description", "")),
                "source": "Remotive",
            })
    except Exception as e:
        print(f"[WARN] Remotive failed: {e}")
    return jobs


def get_remoteok_jobs() -> list[dict[str, str]]:
    jobs = []
    try:
        data = fetch_json("https://remoteok.com/api")
        for item in data[1:101]:  # first element is metadata
            if not isinstance(item, dict):
                continue
            jobs.append({
                "id": f"remoteok-{item.get('id')}",
                "title": item.get("position", ""),
                "company": item.get("company", ""),
                "location": item.get("location", "Remote"),
                "url": item.get("url", ""),
                "description": clean_html(item.get("description", "")),
                "source": "RemoteOK",
            })
    except Exception as e:
        print(f"[WARN] RemoteOK failed: {e}")
    return jobs


def get_jobicy_jobs() -> list[dict[str, str]]:
    jobs = []
    try:
        data = fetch_json("https://jobicy.com/api/v2/remote-jobs?count=50")
        for item in data.get("jobs", []):
            jobs.append({
                "id": f"jobicy-{item.get('id')}",
                "title": item.get("jobTitle", ""),
                "company": item.get("companyName", ""),
                "location": item.get("jobGeo", "Remote"),
                "url": item.get("url", ""),
                "description": clean_html(item.get("jobDescription", "")),
                "source": "Jobicy",
            })
    except Exception as e:
        print(f"[WARN] Jobicy failed: {e}")
    return jobs


def get_himalayas_jobs() -> list[dict[str, str]]:
    jobs = []
    try:
        data = fetch_json("https://himalayas.app/jobs/api?limit=50")
        for item in data.get("jobs", []):
            locs = ", ".join(item.get("locationRestrictions") or []) or "Worldwide"
            jobs.append({
                "id": f"himalayas-{item.get('guid', item.get('title'))}",
                "title": item.get("title", ""),
                "company": item.get("companyName", ""),
                "location": locs,
                "url": item.get("applicationLink", ""),
                "description": clean_html(item.get("description", "")),
                "source": "Himalayas",
            })
    except Exception as e:
        print(f"[WARN] Himalayas failed: {e}")
    return jobs


def get_weworkremotely_jobs() -> list[dict[str, str]]:
    jobs = []
    try:
        xml_text = fetch_text("https://weworkremotely.com/remote-jobs.rss")
        root = ET.fromstring(xml_text)
        for item in root.findall("./channel/item")[:60]:
            title = item.findtext("title", "")
            link = item.findtext("link", "")
            desc = clean_html(item.findtext("description", ""))
            jobs.append({
                "id": f"wwr-{link}",
                "title": title,
                "company": title.split(":")[0].strip() if ":" in title else "WeWorkRemotely",
                "location": "Remote",
                "url": link,
                "description": desc,
                "source": "WeWorkRemotely",
            })
    except Exception as e:
        print(f"[WARN] WeWorkRemotely failed: {e}")
    return jobs


# ==============================================================================
# NOTIFICATIONS
# ==============================================================================
def send_email(matched_jobs: list[dict[str, Any]]) -> None:
    if not (EMAIL_SENDER and EMAIL_PASSWORD and EMAIL_RECEIVER):
        print("[INFO] Email credentials not set; skipping email notification.")
        return

    subject = f"🎯 {len(matched_jobs)} New High-Match Remote Jobs (90%+) - Apply Now!"
    rows_html = ""
    for job in matched_jobs:
        skills_str = ", ".join(job["matched_skills"][:6])
        rows_html += f"""
        <div style="border:1px solid #e2e8f0; border-radius:8px; padding:14px; margin-bottom:12px; font-family:Arial,sans-serif;">
            <div style="font-size:16px; font-weight:bold; color:#0f172a;">
                [{job['score']}% Match] {job['title']}
            </div>
            <div style="color:#475569; font-size:14px; margin:4px 0;">
                🏢 <b>{job['company']}</b> | 🌍 {job['location']} | 📌 {job['source']}
            </div>
            <div style="color:#0369a1; font-size:13px; margin:6px 0;">
                ✅ Matched Skills: {skills_str}
            </div>
            <a href="{job['url']}" style="display:inline-block; background:#2563eb; color:#fff; padding:8px 14px; text-decoration:none; border-radius:5px; font-size:13px; margin-top:4px;">
                Apply Now →
            </a>
        </div>
        """

    html_body = f"""
    <html>
      <body style="background:#f8fafc; padding:20px; font-family:Arial,sans-serif;">
        <h2 style="color:#1e293b;">🚀 Remote Job Radar — New Matches for Rama</h2>
        <p style="color:#475569;">Filtered for: <b>Remote / Jordan-eligible</b>, <b>No Phone Calls</b>, <b>Score ≥ {MIN_MATCH_SCORE}%</b>.</p>
        {rows_html}
      </body>
    </html>
    """

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = EMAIL_SENDER
    msg["To"] = EMAIL_RECEIVER
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
        server.login(EMAIL_SENDER, EMAIL_PASSWORD)
        server.sendmail(EMAIL_SENDER, EMAIL_RECEIVER, msg.as_string())
    print(f"[OK] Sent email alert to {EMAIL_RECEIVER} with {len(matched_jobs)} jobs.")


def send_telegram(matched_jobs: list[dict[str, Any]]) -> None:
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID):
        return
    for job in matched_jobs[:10]:
        text = (
            f"🎯 *{job['score']}% Match* — {job['title']}\n"
            f"🏢 {job['company']} | 🌍 {job['location']}\n"
            f"🔗 {job['url']}"
        )
        payload = json.dumps({
            "chat_id": TELEGRAM_CHAT_ID,
            "text": text,
            "parse_mode": "Markdown",
        }).encode("utf-8")
        req = urllib.request.Request(
            f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
        )
        try:
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:
            print(f"[WARN] Telegram failed: {e}")


# ==============================================================================
# MAIN
# ==============================================================================
def load_seen() -> set[str]:
    if SEEN_FILE.exists():
        try:
            return set(json.loads(SEEN_FILE.read_text(encoding="utf-8")))
        except Exception:
            return set()
    return set()


def save_seen(seen: set[str]) -> None:
    SEEN_FILE.write_text(json.dumps(sorted(seen), indent=2), encoding="utf-8")


def append_csv(matched_jobs: list[dict[str, Any]]) -> None:
    file_exists = CSV_FILE.exists()
    with CSV_FILE.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(["date_utc", "score", "title", "company", "location", "source", "matched_skills", "url"])
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
        for job in matched_jobs:
            writer.writerow([
                now,
                job["score"],
                job["title"],
                job["company"],
                job["location"],
                job["source"],
                ", ".join(job["matched_skills"]),
                job["url"],
            ])


def append_json(matched_jobs: list[dict[str, Any]]) -> None:
    existing: list[dict[str, Any]] = []
    if JSON_FILE.exists():
        try:
            existing = json.loads(JSON_FILE.read_text(encoding="utf-8"))
        except Exception:
            existing = []
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    for job in matched_jobs:
        existing.insert(0, {
            "date_utc": now,
            "score": job["score"],
            "title": job["title"],
            "company": job["company"],
            "location": job["location"],
            "source": job["source"],
            "matched_skills": job["matched_skills"],
            "url": job["url"],
        })
    # Keep latest 300 jobs
    JSON_FILE.write_text(json.dumps(existing[:300], ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> None:
    seen = load_seen()
    all_jobs: list[dict[str, str]] = []
    all_jobs.extend(get_remotive_jobs())
    all_jobs.extend(get_remoteok_jobs())
    all_jobs.extend(get_jobicy_jobs())
    all_jobs.extend(get_himalayas_jobs())
    all_jobs.extend(get_weworkremotely_jobs())

    print(f"[INFO] Fetched {len(all_jobs)} total jobs across sources.")

    new_matches: list[dict[str, Any]] = []
    for job in all_jobs:
        jid = job["id"]
        if jid in seen:
            continue
        seen.add(jid)

        score, matched_skills, _ = score_job(job["title"], job["description"], job["location"])
        if score >= MIN_MATCH_SCORE:
            new_matches.append({
                **job,
                "score": score,
                "matched_skills": matched_skills,
            })

    new_matches.sort(key=lambda x: x["score"], reverse=True)
    print(f"[INFO] Found {len(new_matches)} new jobs with score >= {MIN_MATCH_SCORE}%.")

    save_seen(seen)
    if new_matches:
        append_csv(new_matches)
        append_json(new_matches)
        send_email(new_matches)
        send_telegram(new_matches)


if __name__ == "__main__":
    main()
