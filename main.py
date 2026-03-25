import json
import os
import smtplib
import yaml
import requests

from bs4 import BeautifulSoup
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

# ─────────────────────────────────────────────
# FILTRES — calés sur le profil d'Alexis
# ─────────────────────────────────────────────

# Titres recherchés : FDE, Solutions Engineer, Software Dev
TITLE_KEYWORDS = [
    "forward deployed",
    "solutions engineer", "solution engineer",
    "software engineer", "software developer",
    "fullstack", "full stack", "full-stack",
    "backend engineer", "frontend engineer",
    "developer", "développeur",
    "product engineer",
    "technical", "implementation engineer",
    "integration engineer",
    "presales engineer", "pre-sales engineer",
    "customer engineer", "field engineer",
]

# Localisations acceptées
LOCATION_KEYWORDS = [
    "paris", "île-de-france", "ile-de-france", "idf",
    "remote", "télétravail", "hybrid", "hybride",
    "france",
]

# Contrats acceptés
CONTRACT_KEYWORDS = [
    "cdi", "permanent", "full-time", "full time",
    "indefinite", "regular",
]

# Mots-clés qui augmentent la note bonus (Greentech/BCorp)
BONUS_KEYWORDS = [
    "green", "climate", "carbon", "sustainability",
    "bcorp", "b corp", "impact", "esg",
]

# Mots qui indiquent trop de séniorité — on exclut
EXCLUDE_SENIORITY = [
    "vp ", "vice president", "director", "head of",
    "chief", "principal", "staff engineer",
    "senior staff", "distinguished",
    "(10+", "10+ years", "15+ years",
]

SEEN_JOBS_FILE = Path("seen_jobs.json")
COMPANIES_FILE = Path("companies.yaml")

GMAIL_USER     = os.environ["GMAIL_USER"]
GMAIL_PASSWORD = os.environ["GMAIL_APP_PASSWORD"]
RECIPIENT      = os.environ.get("RECIPIENT_EMAIL", GMAIL_USER)

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )
}

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def load_seen_jobs() -> set:
    if SEEN_JOBS_FILE.exists():
        return set(json.loads(SEEN_JOBS_FILE.read_text()))
    return set()


def save_seen_jobs(seen: set) -> None:
    SEEN_JOBS_FILE.write_text(json.dumps(sorted(seen), indent=2))


def load_companies() -> list:
    return yaml.safe_load(COMPANIES_FILE.read_text())["companies"]


def score_job(title: str, context: str) -> dict:
    """
    Retourne {"relevant": bool, "bonus": bool}
    - relevant : offre qui passe les filtres de base
    - bonus    : tag Greentech/BCorp détecté
    """
    text = (title + " " + context).lower()

    # Doit matcher un titre cible
    if not any(kw in text for kw in TITLE_KEYWORDS):
        return {"relevant": False, "bonus": False}

    # Exclure seniors / execs
    if any(kw in text for kw in EXCLUDE_SENIORITY):
        return {"relevant": False, "bonus": False}

    # Localisation : OK si absent ou si Paris/IDF/remote
    loc_signals = ["paris", "london", "berlin", "amsterdam",
                   "lyon", "bordeaux", "marseille", "toulouse",
                   "lille", "remote", "télétravail"]
    loc_present = any(s in text for s in loc_signals)
    if loc_present and not any(kw in text for kw in LOCATION_KEYWORDS):
        return {"relevant": False, "bonus": False}

    # Contrat : OK si absent ou si CDI
    contract_signals = ["cdi", "cdd", "stage", "alternance",
                        "freelance", "contract", "internship", "interim"]
    contract_present = any(s in text for s in contract_signals)
    if contract_present and not any(kw in text for kw in CONTRACT_KEYWORDS):
        return {"relevant": False, "bonus": False}

    bonus = any(kw in text for kw in BONUS_KEYWORDS)
    return {"relevant": True, "bonus": bonus}


# ─────────────────────────────────────────────
# SCRAPERS PAR ATS
# ─────────────────────────────────────────────

def scrape_lever(company: dict) -> list[dict]:
    url  = company["careers_url"]
    name = company["name"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"[WARN] {name}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    jobs = []
    for p in soup.select(".posting"):
        title_el    = p.select_one(".posting-title h5")
        location_el = p.select_one(".sort-by-location")
        commit_el   = p.select_one(".commitment")
        link_el     = p.select_one("a.posting-title")

        title    = title_el.get_text(strip=True)    if title_el    else ""
        location = location_el.get_text(strip=True) if location_el else ""
        contract = commit_el.get_text(strip=True)   if commit_el   else ""
        link     = link_el["href"]                  if link_el     else url

        result = score_job(title, f"{title} {location} {contract}")
        if result["relevant"]:
            jobs.append({
                "company":  name,
                "title":    title,
                "location": location,
                "contract": contract,
                "url":      link,
                "bonus":    result["bonus"],
                "id":       f"{name}::{title}::{location}",
            })
    return jobs


def scrape_greenhouse(company: dict) -> list[dict]:
    url  = company["careers_url"]
    name = company["name"]
    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"[WARN] {name}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    jobs = []
    for item in soup.select(".posting"):
        title_el    = item.select_one(".posting-title, h2.posting-name")
        location_el = item.select_one(".location")
        link_el     = item.select_one("a")

        title    = title_el.get_text(strip=True)    if title_el    else ""
        location = location_el.get_text(strip=True) if location_el else ""
        href     = link_el["href"]                  if link_el     else url
        link     = href if href.startswith("http") else f"https://boards.greenhouse.io{href}"

        result = score_job(title, f"{title} {location}")
        if result["relevant"]:
            jobs.append({
                "company":  name,
                "title":    title,
                "location": location,
                "contract": "CDI",
                "url":      link,
                "bonus":    result["bonus"],
                "id":       f"{name}::{title}::{location}",
            })
    return jobs


def scrape_generic(company: dict) -> list[dict]:
    url      = company["careers_url"]
    name     = company["name"]
    selector = company.get("selector", "h3, h2, .job-title")

    try:
        resp = requests.get(url, headers=HEADERS, timeout=15)
        resp.raise_for_status()
    except Exception as e:
        print(f"[WARN] {name}: {e}")
        return []

    soup = BeautifulSoup(resp.text, "html.parser")
    jobs = []
    seen_titles: set = set()

    for el in soup.select(selector):
        title = el.get_text(strip=True)
        if not title or len(title) < 4 or title in seen_titles:
            continue
        seen_titles.add(title)

        parent_a = el.find_parent("a") or el.find("a")
        link = url
        if parent_a and parent_a.get("href"):
            href = parent_a["href"]
            link = href if href.startswith("http") else f"{url.rstrip('/')}/{href.lstrip('/')}"

        result = score_job(title, title)
        if result["relevant"]:
            jobs.append({
                "company":  name,
                "title":    title,
                "location": "",
                "contract": "",
                "url":      link,
                "bonus":    result["bonus"],
                "id":       f"{name}::{title}",
            })
    return jobs


def scrape_company(company: dict) -> list[dict]:
    ats = company.get("ats", "custom")
    if ats == "lever":
        jobs = scrape_lever(company)
    elif ats == "greenhouse":
        jobs = scrape_greenhouse(company)
    else:
        jobs = scrape_generic(company)

    print(f"[OK] {company['name']}: {len(jobs)} offre(s) pertinente(s)")
    return jobs


# ─────────────────────────────────────────────
# EMAIL — digest HTML
# ─────────────────────────────────────────────

def build_html(new_jobs: list[dict]) -> str:
    now = datetime.now().strftime("%d/%m/%Y %H:%M")

    # Trier : bonus Greentech/BCorp en premier
    sorted_jobs = sorted(new_jobs, key=lambda j: (not j.get("bonus"), j["company"]))

    rows = ""
    for j in sorted_jobs:
        loc_html      = f"<span style='color:#888;font-size:12px'> · {j['location']}</span>" if j.get("location") else ""
        contract_html = (
            f"<span style='background:#e8f5e9;color:#2e7d32;padding:2px 7px;"
            f"border-radius:4px;font-size:11px;margin-left:8px'>{j['contract']}</span>"
        ) if j.get("contract") else ""
        bonus_badge = (
            "<span style='background:#f0fdf4;color:#15803d;padding:2px 7px;"
            "border-radius:4px;font-size:11px;margin-left:6px'>🌱 Greentech/BCorp</span>"
        ) if j.get("bonus") else ""

        rows += f"""
        <tr>
          <td style='padding:14px 20px;border-bottom:1px solid #f0f0f0'>
            <div style='font-weight:600;color:#111;font-size:14px'>
              <a href='{j["url"]}' style='color:#111;text-decoration:none'>{j["title"]}</a>
              {contract_html}{bonus_badge}
            </div>
            <div style='margin-top:3px;font-size:12px;color:#888'>
              {j["company"]}{loc_html}
            </div>
          </td>
        </tr>"""

    bonus_count = sum(1 for j in new_jobs if j.get("bonus"))
    bonus_note  = f" · dont {bonus_count} Greentech/BCorp 🌱" if bonus_count else ""

    return f"""
    <html><body style='font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f7f7f5;margin:0;padding:24px 0'>
      <div style='max-width:580px;margin:0 auto;background:#fff;border-radius:14px;overflow:hidden;
                  box-shadow:0 2px 16px rgba(0,0,0,.07)'>
        <div style='background:#0f172a;padding:22px 28px'>
          <div style='font-size:11px;color:#64748b;letter-spacing:.08em;text-transform:uppercase;margin-bottom:4px'>Job Digest · Alexis</div>
          <h1 style='color:#fff;margin:0;font-size:18px;font-weight:600'>
            {len(new_jobs)} nouvelle(s) offre(s)
          </h1>
          <p style='color:#94a3b8;margin:4px 0 0;font-size:12px'>{now}{bonus_note}</p>
        </div>
        <div style='padding:4px 0'>
          <table style='width:100%;border-collapse:collapse'>{rows}</table>
        </div>
        <div style='padding:14px 28px;font-size:11px;color:#ccc;text-align:center'>
          job-bot · GitHub Actions · Profil : FDE · SE · SWE · Paris/IDF · CDI
        </div>
      </div>
    </body></html>"""


def send_email(new_jobs: list[dict]) -> None:
    html = build_html(new_jobs)
    now  = datetime.now().strftime("%d/%m %H:%M")

    bonus_count = sum(1 for j in new_jobs if j.get("bonus"))
    bonus_tag   = f" 🌱×{bonus_count}" if bonus_count else ""

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"[Job Bot] {len(new_jobs)} offre(s){bonus_tag} — {now}"
    msg["From"]    = GMAIL_USER
    msg["To"]      = RECIPIENT
    msg.attach(MIMEText(html, "html"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
        server.login(GMAIL_USER, GMAIL_PASSWORD)
        server.sendmail(GMAIL_USER, RECIPIENT, msg.as_string())

    print(f"[OK] Email envoyé → {RECIPIENT} ({len(new_jobs)} offre(s))")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    seen      = load_seen_jobs()
    companies = load_companies()
    new_jobs  = []

    for company in companies:
        jobs = scrape_company(company)
        for job in jobs:
            if job["id"] not in seen:
                new_jobs.append(job)
                seen.add(job["id"])

    save_seen_jobs(seen)

    bonus_count = sum(1 for j in new_jobs if j.get("bonus"))
    print(f"\n→ {len(new_jobs)} nouvelle(s) offre(s) "
          f"({bonus_count} Greentech/BCorp)")

    if new_jobs:
        send_email(new_jobs)
    else:
        print("Aucune nouvelle offre. Pas d'email envoyé.")


if __name__ == "__main__":
    main()
