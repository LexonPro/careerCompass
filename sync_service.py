from datetime import datetime, timezone
import os
import re
import threading
import time
from urllib.parse import urlsplit, urlunsplit
import xml.etree.ElementTree as ET

import requests

import auth
import database
import opportunity_aggregator

DEFAULT_USER_AGENT = "CareerCompass/2.0 (+https://github.com/careerCompass; educational-aggregator)"

DEFAULT_GREENHOUSE_BOARDS = [
    ("stripe", "Stripe", "https://stripe.com/jobs"),
    ("databricks", "Databricks", "https://www.databricks.com/company/careers"),
    ("gitlab", "GitLab", "https://about.gitlab.com/jobs"),
    ("postman", "Postman", "https://www.postman.com/company/careers"),
    ("groww", "Groww", "https://groww.in/careers"),
]

DEFAULT_LEVER_BOARDS = [
    ("meesho", "Meesho", "https://www.meesho.io/careers"),
    ("cred", "CRED", "https://careers.cred.club"),
    ("paytm", "Paytm", "https://paytm.com/careers"),
    ("palantir", "Palantir", "https://www.palantir.com/careers"),
    ("zoox", "Zoox", "https://zoox.com/careers"),
]

DEFAULT_ASHBY_BOARDS = [
    ("linear", "Linear", "https://linear.app/careers"),
    ("ramp", "Ramp", "https://ramp.com/careers"),
]

_SYNC_LOCK = threading.Lock()
_SCHEDULER_STARTED = False


class SourceConnectorError(Exception):
    """Raised when an automated connector cannot reach or parse its upstream API."""


def _sanitize_error_text(text: str) -> str:
    """Strips query parameters and common credential tokens from error strings."""
    cleaned = re.sub(r"https?://[^\s'\"]+", lambda m: urlunsplit((*urlsplit(m.group(0))[:3], "", "")), str(text or ""))
    cleaned = re.sub(r"(?i)(app_id|app_key|api_key|key|token|secret)=[^\s&'\"]+", r"\1=[REDACTED]", cleaned)
    return cleaned[:400]


def _parse_board_env(env_var: str, defaults: list) -> list[tuple[str, str, str]]:
    raw = os.environ.get(env_var, "").strip()
    if not raw:
        return defaults
    boards = []
    for token in raw.split(","):
        slug = token.strip()
        if slug and re.match(r"^[a-zA-Z0-9._-]{1,64}$", slug):
            boards.append((slug, slug.replace("-", " ").title(), ""))
    return boards or defaults


def _http_get_with_retry(
    url: str,
    params: dict = None,
    headers: dict = None,
    retries: int = 2,
    timeout: int = 12,
    enforce_safe_fetch: bool = False,
    max_bytes: int = 5 * 1024 * 1024,
):
    if enforce_safe_fetch and not auth.is_safe_external_fetch_url(url):
        raise SourceConnectorError("Rejected unsafe or private external feed URL.")

    merged_headers = {"User-Agent": DEFAULT_USER_AGENT, "Accept": "application/json"}
    if headers:
        merged_headers.update(headers)

    safe_url_label = urlunsplit((*urlsplit(url)[:3], "", ""))
    last_err = None
    for attempt in range(retries + 1):
        try:
            resp = requests.get(
                url,
                params=params,
                headers=merged_headers,
                timeout=timeout,
                allow_redirects=not enforce_safe_fetch,
            )
            if resp.status_code == 200:
                if len(resp.content) > max_bytes:
                    raise SourceConnectorError(f"Response from {safe_url_label} exceeded maximum allowed size.")
                return resp
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(0.6 * (attempt + 1))
                continue
            raise SourceConnectorError(f"HTTP {resp.status_code} from {safe_url_label}")
        except SourceConnectorError:
            raise
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            raise SourceConnectorError(_sanitize_error_text(f"Network error contacting {safe_url_label}: {e}")) from e
    raise SourceConnectorError(_sanitize_error_text(str(last_err or "Request failed")))


# ==========================================
# AUTOMATED SOURCE CONNECTORS
# ==========================================

def fetch_remotive_records() -> list[dict]:
    resp = _http_get_with_retry("https://remotive.com/api/remote-jobs", params={"limit": 50})
    payload = resp.json()
    jobs = payload.get("jobs") or []
    records = []
    for j in jobs:
        records.append({
            "external_id": str(j.get("id") or j.get("url") or ""),
            "title": j.get("title") or "",
            "company_name": j.get("company_name") or "",
            "company_logo": j.get("company_logo") or "",
            "description": j.get("description") or "",
            "employment_type": j.get("job_type") or "",
            "work_mode": "Remote",
            "location": j.get("candidate_required_location") or "Remote",
            "geo_eligibility": j.get("candidate_required_location") or "",
            "tags": j.get("tags") or [],
            "compensation_text": j.get("salary") or "",
            "currency": "USD" if "$" in (j.get("salary") or "") else "",
            "source_id": "remotive",
            "source_name": "Remotive",
            "source_logo": "https://remotive.com/favicon.ico",
            "original_listing_url": j.get("url") or "",
            "application_url": j.get("url") or "",
            "posted_at": j.get("publication_date"),
        })
    return records


def fetch_arbeitnow_records() -> list[dict]:
    resp = _http_get_with_retry("https://www.arbeitnow.com/api/job-board-api")
    payload = resp.json()
    jobs = payload.get("data") or []
    records = []
    for j in jobs[:60]:
        job_types = j.get("job_types") or []
        emp_raw = ", ".join(job_types) if isinstance(job_types, list) else str(job_types)
        is_remote = j.get("remote")
        work_mode = "Remote" if is_remote is True else ("On-site" if is_remote is False else "")
        records.append({
            "external_id": str(j.get("slug") or j.get("url") or ""),
            "title": j.get("title") or "",
            "company_name": j.get("company_name") or "",
            "description": j.get("description") or "",
            "employment_type": emp_raw,
            "work_mode": work_mode,
            "location": j.get("location") or ("Remote" if is_remote else ""),
            "tags": j.get("tags") or [],
            "source_id": "arbeitnow",
            "source_name": "Arbeitnow",
            "source_logo": "https://www.arbeitnow.com/favicon.ico",
            "original_listing_url": j.get("url") or "",
            "application_url": j.get("url") or "",
            "posted_at": j.get("created_at"),
        })
    return records


def fetch_jobicy_records() -> list[dict]:
    resp = _http_get_with_retry("https://jobicy.com/api/v2/remote-jobs", params={"count": 30})
    payload = resp.json()
    jobs = payload.get("jobs") or []
    records = []
    for j in jobs:
        j_types = j.get("jobType") or []
        emp_raw = ", ".join(j_types) if isinstance(j_types, list) else str(j_types)
        industries = j.get("jobIndustry") or []
        tags = industries if isinstance(industries, list) else [str(industries)]
        records.append({
            "external_id": str(j.get("id") or j.get("url") or ""),
            "title": j.get("jobTitle") or "",
            "company_name": j.get("companyName") or "",
            "company_logo": j.get("companyLogo") or "",
            "description": j.get("jobDescription") or j.get("jobExcerpt") or "",
            "employment_type": emp_raw,
            "work_mode": "Remote",
            "location": j.get("jobGeo") or "Remote",
            "geo_eligibility": j.get("jobGeo") or "",
            "tags": tags,
            "experience_required": j.get("jobLevel") or "",
            "source_id": "jobicy",
            "source_name": "Jobicy",
            "source_logo": "https://jobicy.com/favicon.ico",
            "original_listing_url": j.get("url") or "",
            "application_url": j.get("url") or "",
            "posted_at": j.get("pubDate"),
            "deadline": j.get("expiryDate"),
        })
    return records


def fetch_himalayas_records() -> list[dict]:
    resp = _http_get_with_retry("https://himalayas.app/jobs/api", params={"limit": 30})
    payload = resp.json()
    jobs = payload.get("jobs") or []
    records = []
    for j in jobs:
        locs = j.get("locationRestrictions") or []
        loc_str = ", ".join(locs[:3]) if isinstance(locs, list) and locs else "Remote (Worldwide)"
        seniority = j.get("seniority") or []
        exp_raw = ", ".join(seniority) if isinstance(seniority, list) else str(seniority)
        cats = (j.get("categories") or []) + (j.get("parentCategories") or [])
        app_url = j.get("applicationLink") or j.get("guid") or ""
        records.append({
            "external_id": str(j.get("guid") or app_url),
            "title": j.get("title") or "",
            "company_name": j.get("companyName") or "",
            "company_logo": j.get("companyLogo") or "",
            "description": j.get("description") or j.get("excerpt") or "",
            "employment_type": j.get("employmentType") or "",
            "work_mode": "Remote",
            "location": loc_str,
            "geo_eligibility": ", ".join(locs) if isinstance(locs, list) and locs else "Worldwide",
            "tags": cats,
            "salary_min": j.get("minSalary"),
            "salary_max": j.get("maxSalary"),
            "currency": j.get("currency") or "USD",
            "compensation_period": j.get("salaryPeriod") or "yearly",
            "experience_required": exp_raw,
            "source_id": "himalayas",
            "source_name": "Himalayas",
            "source_logo": "https://himalayas.app/favicon.ico",
            "original_listing_url": j.get("guid") or app_url,
            "application_url": app_url,
            "posted_at": j.get("pubDate"),
            "deadline": j.get("expiryDate"),
        })
    return records


def fetch_greenhouse_records() -> list[dict]:
    boards = _parse_board_env("CAREER_COMPASS_GREENHOUSE_BOARDS", DEFAULT_GREENHOUSE_BOARDS)
    records = []
    errors = []
    for idx, (board_slug, display_name, career_url) in enumerate(boards):
        if idx > 0:
            time.sleep(0.15)  # polite per-source rate limit
        url = f"https://boards-api.greenhouse.io/v1/boards/{board_slug}/jobs"
        try:
            resp = _http_get_with_retry(url, params={"content": "true"}, retries=1, timeout=10)
            jobs = resp.json().get("jobs") or []
            # Prioritize tech/engineering/intern/data roles and most recently updated
            tech_kws = ("engineer", "developer", "intern", "data", "software", "ml", "ai", "cloud", "devops", "security", "analyst", "product", "design")
            jobs_sorted = sorted(
                jobs,
                key=lambda x: (
                    1 if any(k in (x.get("title") or "").lower() for k in tech_kws) else 0,
                    x.get("updated_at") or "",
                ),
                reverse=True,
            )
            for j in jobs_sorted[:30]:
                loc_name = (j.get("location") or {}).get("name") or ""
                depts = [d.get("name", "") for d in (j.get("departments") or []) if d.get("name")]
                job_url = j.get("absolute_url") or ""
                records.append({
                    "external_id": f"{board_slug}:{j.get('id')}",
                    "title": j.get("title") or "",
                    "company_name": display_name,
                    "description": j.get("content") or "",
                    "employment_type": "",
                    "work_mode": "",
                    "location": loc_name,
                    "tags": depts,
                    "source_id": "greenhouse",
                    "source_name": "Official Company Career Pages (Greenhouse)",
                    "source_logo": "https://www.greenhouse.com/favicon.ico",
                    "original_listing_url": job_url,
                    "application_url": job_url,
                    "company_career_url": career_url or f"https://boards.greenhouse.io/{board_slug}",
                    "posted_at": j.get("updated_at") or j.get("first_published"),
                })
        except Exception as e:
            errors.append(f"{board_slug}: {e}")

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return records


def fetch_lever_records() -> list[dict]:
    boards = _parse_board_env("CAREER_COMPASS_LEVER_BOARDS", DEFAULT_LEVER_BOARDS)
    records = []
    errors = []
    for idx, (slug, display_name, career_url) in enumerate(boards):
        if idx > 0:
            time.sleep(0.15)
        url = f"https://api.lever.co/v0/postings/{slug}"
        try:
            resp = _http_get_with_retry(url, params={"mode": "json"}, retries=1, timeout=10)
            postings = resp.json() if isinstance(resp.json(), list) else []
            for j in postings[:25]:
                cats = j.get("categories") or {}
                records.append({
                    "external_id": f"{slug}:{j.get('id')}",
                    "title": j.get("text") or "",
                    "company_name": display_name,
                    "description": j.get("descriptionPlain") or j.get("description") or "",
                    "employment_type": cats.get("commitment") or "",
                    "work_mode": j.get("workplaceType") or "",
                    "location": cats.get("location") or "",
                    "tags": [t for t in (cats.get("team"), cats.get("department")) if t],
                    "source_id": "lever",
                    "source_name": "Official Company Career Pages (Lever)",
                    "source_logo": "https://www.lever.co/favicon.ico",
                    "original_listing_url": j.get("hostedUrl") or "",
                    "application_url": j.get("applyUrl") or j.get("hostedUrl") or "",
                    "company_career_url": career_url or f"https://jobs.lever.co/{slug}",
                    "posted_at": j.get("createdAt"),
                })
        except Exception as e:
            errors.append(f"{slug}: {e}")

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return records


def fetch_ashby_records() -> list[dict]:
    boards = _parse_board_env("CAREER_COMPASS_ASHBY_BOARDS", DEFAULT_ASHBY_BOARDS)
    records = []
    errors = []
    for idx, (slug, display_name, career_url) in enumerate(boards):
        if idx > 0:
            time.sleep(0.15)
        url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
        try:
            resp = _http_get_with_retry(url, retries=1, timeout=10)
            jobs = resp.json().get("jobs") or []
            for j in jobs[:25]:
                is_remote = j.get("isRemote")
                workplace = j.get("workplaceType") or ("Remote" if is_remote is True else "")
                job_url = j.get("jobUrl") or ""
                apply_url = j.get("applyUrl") or job_url
                records.append({
                    "external_id": f"{slug}:{j.get('id') or job_url}",
                    "title": j.get("title") or "",
                    "company_name": display_name,
                    "description": j.get("descriptionPlain") or j.get("descriptionHtml") or "",
                    "employment_type": j.get("employmentType") or "",
                    "work_mode": workplace,
                    "location": j.get("location") or "",
                    "tags": [j.get("department") or "", j.get("team") or ""],
                    "source_id": "ashby",
                    "source_name": "Official Company Career Pages (Ashby)",
                    "source_logo": "https://www.ashbyhq.com/favicon.ico",
                    "original_listing_url": job_url,
                    "application_url": apply_url,
                    "company_career_url": career_url or f"https://jobs.ashbyhq.com/{slug}",
                    "posted_at": j.get("publishedAt"),
                })
        except Exception as e:
            errors.append(f"{slug}: {e}")

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return records


def fetch_unstop_records() -> list[dict]:
    url = "https://unstop.com/api/public/opportunity/search-result"
    records = []
    for opp_kind in ("internships", "jobs"):
        resp = _http_get_with_retry(
            url,
            params={"opportunity": opp_kind, "per_page": 20, "page": 1},
            retries=1,
            timeout=10,
        )
        payload = resp.json()
        items = ((payload.get("data") or {}).get("data")) or []
        for item in items:
            org = (item.get("organisation") or {}).get("name") or item.get("company_name") or "Unstop Employer"
            logo = (item.get("organisation") or {}).get("logoUrl") or ""
            seo_url = item.get("seo_url") or ""
            full_url = seo_url if seo_url.startswith("http") else (f"https://unstop.com/{seo_url.lstrip('/')}" if seo_url else "")
            reg_end = (item.get("end_date") or "")[:10]
            job_det = item.get("jobDetail") or {}
            locs = job_det.get("locations") or []
            loc_str = ", ".join(locs) if isinstance(locs, list) else str(locs or "")
            work_type = job_det.get("workplace_type") or ""
            records.append({
                "external_id": str(item.get("id") or full_url),
                "title": item.get("title") or "",
                "company_name": org,
                "company_logo": logo,
                "description": item.get("details") or item.get("title") or "",
                "employment_type": "Internship" if opp_kind == "internships" else (job_det.get("timing") or "Full-time"),
                "work_mode": work_type,
                "location": loc_str or "India",
                "stipend_min": job_det.get("min_salary"),
                "stipend_max": job_det.get("max_salary"),
                "currency": "INR",
                "source_id": "unstop",
                "source_name": "Unstop",
                "source_logo": "https://unstop.com/favicon.ico",
                "original_listing_url": full_url,
                "application_url": full_url,
                "posted_at": item.get("start_date") or item.get("updated_at"),
                "deadline": reg_end or None,
            })
    return records


def fetch_adzuna_records() -> list[dict]:
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        raise SourceConnectorError("ADZUNA_APP_ID and ADZUNA_APP_KEY environment variables are not configured.")

    country = os.environ.get("ADZUNA_COUNTRY", "in").strip().lower() or "in"
    if not re.match(r"^[a-z]{2}$", country):
        raise SourceConnectorError("ADZUNA_COUNTRY must be a valid 2-letter ISO country code.")
    resp = _http_get_with_retry(
        f"https://api.adzuna.com/v1/api/jobs/{country}/search/1",
        params={
            "app_id": app_id,
            "app_key": app_key,
            "results_per_page": 30,
            "what": "software developer data intern engineer",
        },
    )
    results = resp.json().get("results") or []
    records = []
    for r in results:
        records.append({
            "external_id": str(r.get("id") or r.get("redirect_url") or ""),
            "title": r.get("title") or "",
            "company_name": (r.get("company") or {}).get("display_name") or "",
            "description": r.get("description") or "",
            "employment_type": r.get("contract_time") or r.get("contract_type") or "",
            "location": (r.get("location") or {}).get("display_name") or "",
            "salary_min": r.get("salary_min"),
            "salary_max": r.get("salary_max"),
            "currency": "INR" if country == "in" else "USD",
            "source_id": "adzuna",
            "source_name": "Adzuna India",
            "source_logo": "https://www.adzuna.in/favicon.ico",
            "original_listing_url": r.get("redirect_url") or "",
            "application_url": r.get("redirect_url") or "",
            "posted_at": r.get("created"),
        })
    return records


def fetch_jsearch_records() -> list[dict]:
    api_key = os.environ.get("RAPIDAPI_JSEARCH_KEY", "").strip()
    if not api_key:
        raise SourceConnectorError("RAPIDAPI_JSEARCH_KEY environment variable is not configured.")

    resp = _http_get_with_retry(
        "https://jsearch.p.rapidapi.com/search",
        params={"query": "software engineer intern data analyst in India", "num_pages": "1"},
        headers={
            "X-RapidAPI-Key": api_key,
            "X-RapidAPI-Host": "jsearch.p.rapidapi.com",
        },
    )
    items = resp.json().get("data") or []
    records = []
    for item in items:
        city = item.get("job_city") or ""
        country = item.get("job_country") or ""
        loc = ", ".join(p for p in (city, country) if p)
        records.append({
            "external_id": str(item.get("job_id") or item.get("job_apply_link") or ""),
            "title": item.get("job_title") or "",
            "company_name": item.get("employer_name") or "",
            "company_logo": item.get("employer_logo") or "",
            "description": item.get("job_description") or "",
            "employment_type": item.get("job_employment_type") or "",
            "work_mode": "Remote" if item.get("job_is_remote") else "On-site",
            "location": loc,
            "salary_min": item.get("job_min_salary"),
            "salary_max": item.get("job_max_salary"),
            "currency": item.get("job_salary_currency") or "",
            "compensation_period": (item.get("job_salary_period") or "").lower(),
            "source_id": "jsearch",
            "source_name": "JSearch (Partner Aggregator)",
            "original_listing_url": item.get("job_google_link") or item.get("job_apply_link") or "",
            "application_url": item.get("job_apply_link") or "",
            "posted_at": item.get("job_posted_at_datetime_utc"),
            "deadline": (item.get("job_offer_expiration_datetime_utc") or "")[:10] or None,
        })
    return records


def _safe_parse_xml(xml_text: str) -> ET.Element:
    """Parses XML safely by rejecting DOCTYPE/ENTITY declarations (XXE defense)."""
    if re.search(r"<!(?:DOCTYPE|ENTITY)", xml_text, re.IGNORECASE):
        raise SourceConnectorError("Rejected RSS/Atom XML containing DOCTYPE or ENTITY declarations.")
    return ET.fromstring(xml_text)


def fetch_rss_records() -> list[dict]:
    feeds_raw = os.environ.get("CAREER_COMPASS_RSS_FEEDS", "").strip()
    if not feeds_raw:
        raise SourceConnectorError("CAREER_COMPASS_RSS_FEEDS environment variable is not configured.")

    records = []
    for feed_url in [u.strip() for u in feeds_raw.split(",") if u.strip()]:
        resp = _http_get_with_retry(
            feed_url,
            headers={"Accept": "application/rss+xml, application/atom+xml, application/xml"},
            enforce_safe_fetch=True,
        )
        root = _safe_parse_xml(resp.text)

        # Support RSS 2.0 (<channel>/<item>) and Atom (<entry>)
        items = root.findall(".//item")
        if items:
            for item in items[:30]:
                title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                guid = (item.findtext("guid") or link or title).strip()
                desc = (item.findtext("description") or "").strip()
                pub = (item.findtext("pubDate") or "").strip()
                author = (item.findtext("author") or "University / Research Portal").strip()
                records.append({
                    "external_id": guid,
                    "title": title,
                    "company_name": author,
                    "description": desc,
                    "domain": "Research",
                    "source_id": "university_research_rss",
                    "source_name": "University & Research Feeds (RSS/Atom)",
                    "original_listing_url": link,
                    "application_url": link,
                    "posted_at": pub,
                })
        else:
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            entries = root.findall(".//atom:entry", ns) or root.findall(".//entry")
            for entry in entries[:30]:
                title = (entry.findtext("atom:title", default="", namespaces=ns) or entry.findtext("title") or "").strip()
                link_el = entry.find("atom:link", ns) or entry.find("link")
                link = link_el.attrib.get("href", "").strip() if link_el is not None else ""
                eid = (entry.findtext("atom:id", default="", namespaces=ns) or entry.findtext("id") or link or title).strip()
                summary = (entry.findtext("atom:summary", default="", namespaces=ns) or entry.findtext("summary") or "").strip()
                updated = (entry.findtext("atom:updated", default="", namespaces=ns) or entry.findtext("updated") or "").strip()
                records.append({
                    "external_id": eid,
                    "title": title,
                    "company_name": "University / Research Institution",
                    "description": summary,
                    "domain": "Research",
                    "source_id": "university_research_rss",
                    "source_name": "University & Research Feeds (RSS/Atom)",
                    "original_listing_url": link,
                    "application_url": link,
                    "posted_at": updated,
                })
    return records


CONNECTOR_REGISTRY = {
    "remotive": fetch_remotive_records,
    "arbeitnow": fetch_arbeitnow_records,
    "jobicy": fetch_jobicy_records,
    "himalayas": fetch_himalayas_records,
    "greenhouse": fetch_greenhouse_records,
    "lever": fetch_lever_records,
    "ashby": fetch_ashby_records,
    "unstop": fetch_unstop_records,
    "adzuna": fetch_adzuna_records,
    "jsearch": fetch_jsearch_records,
    "university_research_rss": fetch_rss_records,
}


def sync_source(source_id: str) -> dict:
    """Runs synchronization for a single source with logging and failure isolation."""
    sources = {s["id"]: s for s in database.get_opportunity_sources()}
    src = sources.get(source_id)
    if not src:
        return {"source_id": source_id, "status": "not_found", "error": "Unknown source ID"}

    if src["integration_mode"] == "external_search_only":
        return {
            "source_id": source_id,
            "source_name": src["name"],
            "status": "external_only",
            "message": "Source is external-search-only; no automated scraping performed.",
        }

    connector_fn = CONNECTOR_REGISTRY.get(source_id)
    if not connector_fn:
        return {"source_id": source_id, "status": "failed", "error": "No connector registered"}

    # Check required env vars for configurable sources cleanly
    req_vars = src.get("requires_env_vars") or []
    missing_vars = [v for v in req_vars if not os.environ.get(v, "").strip()]
    if missing_vars:
        msg = f"Missing configuration: {', '.join(missing_vars)}"
        conn = database.get_db()
        conn.execute("""
            UPDATE opportunity_sources
            SET last_sync_status = 'not_configured', last_synced_at = ?, last_error = ?
            WHERE id = ?
        """, (datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), msg, source_id))
        conn.execute("""
            INSERT INTO sync_logs (source_id, status, error_message, finished_at)
            VALUES (?, 'skipped', ?, CURRENT_TIMESTAMP)
        """, (source_id, msg))
        conn.commit()
        conn.close()
        return {"source_id": source_id, "source_name": src["name"], "status": "not_configured", "error": msg}

    t0 = time.monotonic()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    try:
        raw_records = connector_fn()
        counts = opportunity_aggregator.upsert_source_batch(
            source_id,
            raw_records,
            mark_missing_inactive=False,
        )
        duration_ms = int((time.monotonic() - t0) * 1000)

        conn = database.get_db()
        conn.execute("""
            UPDATE opportunity_sources
            SET last_sync_status = 'success',
                last_synced_at = ?,
                last_success_at = ?,
                last_fetched_count = ?,
                last_new_count = ?,
                last_updated_count = ?,
                last_rejected_count = ?,
                last_error = NULL
            WHERE id = ?
        """, (now_iso, now_iso, counts["fetched"], counts["new"], counts["updated"], counts["rejected"], source_id))
        conn.execute("""
            INSERT INTO sync_logs (
                source_id, status, records_fetched, records_new, records_updated,
                records_rejected, duration_ms, finished_at
            ) VALUES (?, 'success', ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (source_id, counts["fetched"], counts["new"], counts["updated"], counts["rejected"], duration_ms))
        conn.commit()
        conn.close()

        return {
            "source_id": source_id,
            "source_name": src["name"],
            "status": "success",
            "duration_ms": duration_ms,
            **counts,
        }
    except Exception as e:
        duration_ms = int((time.monotonic() - t0) * 1000)
        err_msg = _sanitize_error_text(str(e))[:500]
        conn = database.get_db()
        conn.execute("""
            UPDATE opportunity_sources
            SET last_sync_status = 'failed',
                last_synced_at = ?,
                last_error = ?
            WHERE id = ?
        """, (now_iso, err_msg, source_id))
        conn.execute("""
            INSERT INTO sync_logs (
                source_id, status, error_message, duration_ms, finished_at
            ) VALUES (?, 'failed', ?, ?, CURRENT_TIMESTAMP)
        """, (source_id, err_msg, duration_ms))
        conn.commit()
        conn.close()
        return {
            "source_id": source_id,
            "source_name": src["name"],
            "status": "failed",
            "duration_ms": duration_ms,
            "error": err_msg,
        }


def sync_all_sources() -> dict:
    """Runs sync sequentially across all automated sources with failure isolation."""
    if not _SYNC_LOCK.acquire(blocking=False):
        return {"status": "busy", "message": "A synchronization job is already running."}

    try:
        sources = database.get_opportunity_sources()
        results = []
        for src in sources:
            if not src.get("is_enabled"):
                continue
            if src["integration_mode"] == "external_search_only":
                continue
            res = sync_source(src["id"])
            results.append(res)

        opportunity_aggregator.refresh_freshness_and_expirations()
        return {
            "status": "completed",
            "results": results,
            "summary": {
                "succeeded": sum(1 for r in results if r.get("status") == "success"),
                "failed": sum(1 for r in results if r.get("status") == "failed"),
                "not_configured": sum(1 for r in results if r.get("status") == "not_configured"),
                "total_new": sum(r.get("new", 0) for r in results),
                "total_updated": sum(r.get("updated", 0) for r in results),
            },
        }
    finally:
        _SYNC_LOCK.release()


def start_background_scheduler():
    """Starts an optional periodic background sync thread when enabled."""
    global _SCHEDULER_STARTED
    if _SCHEDULER_STARTED:
        return
    if os.environ.get("CAREER_COMPASS_DISABLE_SCHEDULER", "0") == "1":
        return

    try:
        interval_minutes = int(os.environ.get("CAREER_COMPASS_AUTO_SYNC_MINUTES", "360"))
    except ValueError:
        interval_minutes = 360
    if interval_minutes <= 0:
        return

    _SCHEDULER_STARTED = True

    def _worker():
        # Wait briefly after app boot so startup stays fast, then sync if empty
        time.sleep(3)
        try:
            status = database.get_sync_status()
            if status.get("active_opportunities", 0) == 0:
                sync_all_sources()
        except Exception:
            pass
        while True:
            time.sleep(interval_minutes * 60)
            try:
                sync_all_sources()
            except Exception:
                pass

    t = threading.Thread(target=_worker, daemon=True, name="opportunity-sync-scheduler")
    t.start()
