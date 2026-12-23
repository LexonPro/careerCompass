from datetime import datetime, timedelta, timezone
import inspect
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

RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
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


def _max_pages_env(default_pages: int = 3) -> int:
    try:
        val = int(os.environ.get("CAREER_COMPASS_SYNC_MAX_PAGES", str(default_pages)))
        return min(max(val, 1), 5)
    except ValueError:
        return default_pages


def _parse_retry_after(resp) -> float | None:
    headers = getattr(resp, "headers", None) or {}
    raw = headers.get("Retry-After") or headers.get("retry-after")
    if not raw:
        return None
    try:
        secs = float(str(raw).strip())
        if secs > 0:
            return min(secs, 10.0)
    except ValueError:
        pass
    return None


def _http_get_with_retry(
    url: str,
    params: dict = None,
    headers: dict = None,
    retries: int = 2,
    timeout: int = 12,
    enforce_safe_fetch: bool = False,
    max_bytes: int = 5 * 1024 * 1024,
    backoff_base: float = 0.6,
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
                content = getattr(resp, "content", b"") or b""
                if len(content) > max_bytes:
                    raise SourceConnectorError(f"Response from {safe_url_label} exceeded maximum allowed size.")
                return resp
            if resp.status_code in RETRYABLE_STATUS_CODES and attempt < retries:
                delay = _parse_retry_after(resp) or min(backoff_base * (2 ** attempt), 8.0)
                time.sleep(delay)
                continue
            raise SourceConnectorError(f"HTTP {resp.status_code} from {safe_url_label}")
        except SourceConnectorError:
            raise
        except Exception as e:
            last_err = e
            if attempt < retries:
                time.sleep(min(backoff_base * (2 ** attempt), 8.0))
                continue
            raise SourceConnectorError(_sanitize_error_text(f"Network error contacting {safe_url_label}: {e}")) from e
    raise SourceConnectorError(_sanitize_error_text(str(last_err or "Request failed")))


def _safe_json(resp, source_label: str):
    try:
        return resp.json()
    except Exception as e:
        raise SourceConnectorError(f"Invalid JSON payload from {source_label}: {_sanitize_error_text(str(e))}") from e


def _watermark_cutoff(since_iso: str | None, overlap_hours: int = 6) -> str | None:
    if not since_iso:
        return None
    norm = opportunity_aggregator.normalize_iso_datetime(since_iso)
    if not norm:
        return None
    try:
        dt = datetime.fromisoformat(norm.replace("Z", "+00:00")) - timedelta(hours=overlap_hours)
        return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return None


def _page_all_older_than_watermark(records: list[dict], watermark_iso: str | None) -> bool:
    if not watermark_iso or not records:
        return False
    dates = [opportunity_aggregator.normalize_iso_datetime(r.get("posted_at")) for r in records]
    valid_dates = [d for d in dates if d]
    if not valid_dates:
        return False
    return all(d <= watermark_iso for d in valid_dates)


# ==========================================
# AUTOMATED SOURCE CONNECTORS
# ==========================================

def fetch_remotive_records(since_iso: str = None, incremental: bool = True) -> dict:
    resp = _http_get_with_retry("https://remotive.com/api/remote-jobs", params={"limit": 100})
    payload = _safe_json(resp, "Remotive")
    jobs = payload.get("jobs") or []
    records = []
    for j in jobs:
        if not isinstance(j, dict):
            continue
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
    return {"records": records, "pages_fetched": 1, "complete_snapshot": False}


def fetch_arbeitnow_records(since_iso: str = None, incremental: bool = True, max_pages: int = None) -> dict:
    watermark = _watermark_cutoff(since_iso) if incremental else None
    cap_pages = min(max(int(max_pages or _max_pages_env(3)), 1), 5)
    records = []
    pages_fetched = 0

    for page in range(1, cap_pages + 1):
        if page > 1:
            time.sleep(0.2)
        resp = _http_get_with_retry(
            "https://www.arbeitnow.com/api/job-board-api",
            params={"page": page} if page > 1 else None,
        )
        payload = _safe_json(resp, "Arbeitnow")
        pages_fetched += 1
        jobs = payload.get("data") or []
        if not isinstance(jobs, list) or not jobs:
            break

        page_records = []
        for j in jobs:
            if not isinstance(j, dict):
                continue
            job_types = j.get("job_types") or []
            emp_raw = ", ".join(job_types) if isinstance(job_types, list) else str(job_types)
            is_remote = j.get("remote")
            work_mode = "Remote" if is_remote is True else ("On-site" if is_remote is False else "")
            page_records.append({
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
        records.extend(page_records)

        if watermark and _page_all_older_than_watermark(page_records, watermark):
            break
        links = payload.get("links") or {}
        if isinstance(links, dict) and "next" in links and not links.get("next"):
            break

    return {"records": records, "pages_fetched": max(pages_fetched, 1), "complete_snapshot": False}


def fetch_jobicy_records(since_iso: str = None, incremental: bool = True) -> dict:
    resp = _http_get_with_retry("https://jobicy.com/api/v2/remote-jobs", params={"count": 50})
    payload = _safe_json(resp, "Jobicy")
    jobs = payload.get("jobs") or []
    records = []
    for j in jobs:
        if not isinstance(j, dict):
            continue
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
            "salary_min": j.get("annualSalaryMin"),
            "salary_max": j.get("annualSalaryMax"),
            "currency": j.get("salaryCurrency") or "",
            "compensation_period": "yearly" if (j.get("annualSalaryMin") or j.get("annualSalaryMax")) else "",
            "experience_required": j.get("jobLevel") or "",
            "source_id": "jobicy",
            "source_name": "Jobicy",
            "source_logo": "https://jobicy.com/favicon.ico",
            "original_listing_url": j.get("url") or "",
            "application_url": j.get("url") or "",
            "posted_at": j.get("pubDate"),
            "deadline": j.get("expiryDate"),
        })
    return {"records": records, "pages_fetched": 1, "complete_snapshot": False}


def fetch_himalayas_records(since_iso: str = None, incremental: bool = True, max_pages: int = None) -> dict:
    watermark = _watermark_cutoff(since_iso) if incremental else None
    cap_pages = min(max(int(max_pages or _max_pages_env(3)), 1), 5)
    page_limit = 20
    records = []
    pages_fetched = 0

    for page in range(cap_pages):
        if page > 0:
            time.sleep(0.2)
        resp = _http_get_with_retry(
            "https://himalayas.app/jobs/api",
            params={"limit": page_limit, "offset": page * page_limit},
        )
        payload = _safe_json(resp, "Himalayas")
        pages_fetched += 1
        jobs = payload.get("jobs") or []
        if not isinstance(jobs, list) or not jobs:
            break

        page_records = []
        for j in jobs:
            if not isinstance(j, dict):
                continue
            locs = j.get("locationRestrictions") or []
            loc_str = ", ".join(locs[:3]) if isinstance(locs, list) and locs else "Remote (Worldwide)"
            seniority = j.get("seniority") or []
            exp_raw = ", ".join(seniority) if isinstance(seniority, list) else str(seniority)
            cats = (j.get("categories") or []) + (j.get("parentCategories") or [])
            app_url = j.get("applicationLink") or j.get("guid") or ""
            page_records.append({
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
        records.extend(page_records)

        if len(jobs) < page_limit or (watermark and _page_all_older_than_watermark(page_records, watermark)):
            break

    return {"records": records, "pages_fetched": max(pages_fetched, 1), "complete_snapshot": False}


def fetch_greenhouse_records(since_iso: str = None, incremental: bool = True) -> dict:
    boards = _parse_board_env("CAREER_COMPASS_GREENHOUSE_BOARDS", DEFAULT_GREENHOUSE_BOARDS)
    per_board_limit = 40
    records = []
    errors = []
    truncated = False

    for idx, (board_slug, display_name, career_url) in enumerate(boards):
        if idx > 0:
            time.sleep(0.15)  # polite per-source rate limit
        url = f"https://boards-api.greenhouse.io/v1/boards/{board_slug}/jobs"
        try:
            resp = _http_get_with_retry(
                url,
                params={"content": "true"},
                retries=1,
                timeout=15,
                max_bytes=16 * 1024 * 1024,
            )
            jobs = _safe_json(resp, f"Greenhouse:{board_slug}").get("jobs") or []
            if len(jobs) > per_board_limit:
                truncated = True
            tech_kws = ("engineer", "developer", "intern", "data", "software", "ml", "ai", "cloud", "devops", "security", "analyst", "product", "design")
            jobs_sorted = sorted(
                [j for j in jobs if isinstance(j, dict)],
                key=lambda x: (
                    1 if any(k in (x.get("title") or "").lower() for k in tech_kws) else 0,
                    x.get("updated_at") or "",
                ),
                reverse=True,
            )
            for j in jobs_sorted[:per_board_limit]:
                loc_name = (j.get("location") or {}).get("name") or ""
                depts = [d.get("name", "") for d in (j.get("departments") or []) if isinstance(d, dict) and d.get("name")]
                emp_meta = ""
                for md in (j.get("metadata") or []):
                    if isinstance(md, dict) and any(k in str(md.get("name") or "").lower() for k in ("employment", "type", "commitment")):
                        val = md.get("value")
                        if isinstance(val, str) and val.strip():
                            emp_meta = val.strip()
                            break
                job_url = j.get("absolute_url") or ""
                records.append({
                    "external_id": f"{board_slug}:{j.get('id')}",
                    "title": j.get("title") or "",
                    "company_name": display_name,
                    "description": j.get("content") or "",
                    "employment_type": emp_meta,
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
            errors.append(f"{board_slug}: {_sanitize_error_text(str(e))}")

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return {
        "records": records,
        "pages_fetched": len(boards),
        "complete_snapshot": (not errors and not truncated),
        "warnings": errors[:5],
    }


def fetch_lever_records(since_iso: str = None, incremental: bool = True) -> dict:
    boards = _parse_board_env("CAREER_COMPASS_LEVER_BOARDS", DEFAULT_LEVER_BOARDS)
    per_board_limit = 30
    records = []
    errors = []
    truncated = False

    for idx, (slug, display_name, career_url) in enumerate(boards):
        if idx > 0:
            time.sleep(0.15)
        url = f"https://api.lever.co/v0/postings/{slug}"
        try:
            resp = _http_get_with_retry(
                url,
                params={"mode": "json"},
                retries=1,
                timeout=15,
                max_bytes=16 * 1024 * 1024,
            )
            raw_list = _safe_json(resp, f"Lever:{slug}")
            postings = [p for p in raw_list if isinstance(p, dict)] if isinstance(raw_list, list) else []
            if len(postings) > per_board_limit:
                truncated = True
            tech_kws = ("engineer", "developer", "intern", "data", "software", "ml", "ai", "cloud", "devops", "security", "analyst", "product", "design")
            postings_sorted = sorted(
                postings,
                key=lambda p: (
                    1 if any(k in (p.get("text") or "").lower() for k in tech_kws) else 0,
                    p.get("createdAt") or 0,
                ),
                reverse=True,
            )
            for j in postings_sorted[:per_board_limit]:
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
            errors.append(f"{slug}: {_sanitize_error_text(str(e))}")

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return {
        "records": records,
        "pages_fetched": len(boards),
        "complete_snapshot": (not errors and not truncated),
        "warnings": errors[:5],
    }


def fetch_ashby_records(since_iso: str = None, incremental: bool = True) -> dict:
    boards = _parse_board_env("CAREER_COMPASS_ASHBY_BOARDS", DEFAULT_ASHBY_BOARDS)
    per_board_limit = 30
    records = []
    errors = []
    truncated = False

    for idx, (slug, display_name, career_url) in enumerate(boards):
        if idx > 0:
            time.sleep(0.15)
        url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
        try:
            resp = _http_get_with_retry(url, retries=1, timeout=10)
            raw_jobs = _safe_json(resp, f"Ashby:{slug}").get("jobs") or []
            listed_jobs = [j for j in raw_jobs if isinstance(j, dict) and j.get("isListed", True)]
            if len(listed_jobs) > per_board_limit:
                truncated = True
            listed_sorted = sorted(
                listed_jobs,
                key=lambda j: j.get("publishedAt") or "",
                reverse=True,
            )
            for j in listed_sorted[:per_board_limit]:
                is_remote = j.get("isRemote")
                workplace = j.get("workplaceType") or ("Remote" if is_remote is True else "")
                job_url = j.get("jobUrl") or ""
                apply_url = j.get("applyUrl") or job_url
                comp_text = ""
                comp_obj = j.get("compensation")
                if isinstance(comp_obj, dict):
                    comp_text = comp_obj.get("compensationTierSummary") or ""
                elif isinstance(comp_obj, str):
                    comp_text = comp_obj
                records.append({
                    "external_id": f"{slug}:{j.get('id') or job_url}",
                    "title": j.get("title") or "",
                    "company_name": display_name,
                    "description": j.get("descriptionPlain") or j.get("descriptionHtml") or "",
                    "employment_type": j.get("employmentType") or "",
                    "work_mode": workplace,
                    "location": j.get("location") or "",
                    "compensation_text": comp_text,
                    "tags": [t for t in (j.get("department"), j.get("team")) if t],
                    "source_id": "ashby",
                    "source_name": "Official Company Career Pages (Ashby)",
                    "source_logo": "https://www.ashbyhq.com/favicon.ico",
                    "original_listing_url": job_url,
                    "application_url": apply_url,
                    "company_career_url": career_url or f"https://jobs.ashbyhq.com/{slug}",
                    "posted_at": j.get("publishedAt"),
                })
        except Exception as e:
            errors.append(f"{slug}: {_sanitize_error_text(str(e))}")

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return {
        "records": records,
        "pages_fetched": len(boards),
        "complete_snapshot": (not errors and not truncated),
        "warnings": errors[:5],
    }


def fetch_unstop_records(since_iso: str = None, incremental: bool = True, max_pages: int = None) -> dict:
    url = "https://unstop.com/api/public/opportunity/search-result"
    watermark = _watermark_cutoff(since_iso) if incremental else None
    cap_pages = min(max(int(max_pages or _max_pages_env(2)), 1), 3)
    records = []
    errors = []
    pages_fetched = 0

    for opp_kind in ("internships", "jobs"):
        for page in range(1, cap_pages + 1):
            if pages_fetched > 0:
                time.sleep(0.2)
            try:
                resp = _http_get_with_retry(
                    url,
                    params={"opportunity": opp_kind, "per_page": 20, "page": page},
                    retries=1,
                    timeout=10,
                )
                payload = _safe_json(resp, f"Unstop:{opp_kind}")
                pages_fetched += 1
            except Exception as e:
                errors.append(f"{opp_kind}: {_sanitize_error_text(str(e))}")
                break

            items = ((payload.get("data") or {}).get("data")) or []
            if not isinstance(items, list) or not items:
                break

            page_records = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                org = (item.get("organisation") or {}).get("name") or item.get("company_name") or "Unstop Employer"
                logo = (item.get("organisation") or {}).get("logoUrl") or ""
                seo_url = item.get("seo_url") or ""
                full_url = seo_url if seo_url.startswith("http") else (f"https://unstop.com/{seo_url.lstrip('/')}" if seo_url else "")
                reg_end = (item.get("end_date") or "")[:10]
                job_det = item.get("jobDetail") or {}
                locs = job_det.get("locations") or []
                loc_str = ", ".join(locs) if isinstance(locs, list) else str(locs or "")
                work_type = job_det.get("workplace_type") or ""
                page_records.append({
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
            records.extend(page_records)
            if watermark and _page_all_older_than_watermark(page_records, watermark):
                break

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return {
        "records": records,
        "pages_fetched": max(pages_fetched, 1),
        "complete_snapshot": False,
        "warnings": errors[:3],
    }


def fetch_adzuna_records(since_iso: str = None, incremental: bool = True, max_pages: int = None) -> dict:
    app_id = os.environ.get("ADZUNA_APP_ID", "").strip()
    app_key = os.environ.get("ADZUNA_APP_KEY", "").strip()
    if not app_id or not app_key:
        raise SourceConnectorError("ADZUNA_APP_ID and ADZUNA_APP_KEY environment variables are not configured.")

    country = os.environ.get("ADZUNA_COUNTRY", "in").strip().lower() or "in"
    if not re.match(r"^[a-z]{2}$", country):
        raise SourceConnectorError("ADZUNA_COUNTRY must be a valid 2-letter ISO country code.")

    watermark = _watermark_cutoff(since_iso) if incremental else None
    cap_pages = min(max(int(max_pages or _max_pages_env(2)), 1), 3)
    records = []
    pages_fetched = 0

    for page in range(1, cap_pages + 1):
        if page > 1:
            time.sleep(0.25)
        resp = _http_get_with_retry(
            f"https://api.adzuna.com/v1/api/jobs/{country}/search/{page}",
            params={
                "app_id": app_id,
                "app_key": app_key,
                "results_per_page": 30,
                "what": "software developer data intern engineer",
            },
        )
        results = _safe_json(resp, "Adzuna").get("results") or []
        pages_fetched += 1
        if not isinstance(results, list) or not results:
            break

        page_records = []
        for r in results:
            if not isinstance(r, dict):
                continue
            page_records.append({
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
        records.extend(page_records)
        if watermark and _page_all_older_than_watermark(page_records, watermark):
            break

    return {"records": records, "pages_fetched": max(pages_fetched, 1), "complete_snapshot": False}


def fetch_jsearch_records(since_iso: str = None, incremental: bool = True) -> dict:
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
    items = _safe_json(resp, "JSearch").get("data") or []
    records = []
    for item in items:
        if not isinstance(item, dict):
            continue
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
    return {"records": records, "pages_fetched": 1, "complete_snapshot": False}


def _safe_parse_xml(xml_text: str) -> ET.Element:
    """Parses XML safely by rejecting DOCTYPE/ENTITY declarations (XXE defense)."""
    if re.search(r"<!(?:DOCTYPE|ENTITY)", xml_text, re.IGNORECASE):
        raise SourceConnectorError("Rejected RSS/Atom XML containing DOCTYPE or ENTITY declarations.")
    return ET.fromstring(xml_text)


def fetch_rss_records(since_iso: str = None, incremental: bool = True) -> dict:
    feeds_raw = os.environ.get("CAREER_COMPASS_RSS_FEEDS", "").strip()
    if not feeds_raw:
        raise SourceConnectorError("CAREER_COMPASS_RSS_FEEDS environment variable is not configured.")

    feed_urls = [u.strip() for u in feeds_raw.split(",") if u.strip()]
    records = []
    errors = []

    for feed_url in feed_urls:
        try:
            resp = _http_get_with_retry(
                feed_url,
                headers={"Accept": "application/rss+xml, application/atom+xml, application/xml"},
                enforce_safe_fetch=True,
            )
            root = _safe_parse_xml(resp.text)

            # Support RSS 2.0 (<channel>/<item>) and Atom (<entry>)
            items = root.findall(".//item")
            if items:
                for item in items[:40]:
                    title = (item.findtext("title") or "").strip()
                    link = (item.findtext("link") or "").strip()
                    guid = (item.findtext("guid") or link or title).strip()
                    desc = (item.findtext("description") or "").strip()
                    pub = (item.findtext("pubDate") or "").strip()
                    author = (
                        item.findtext("author")
                        or item.findtext("{http://purl.org/dc/elements/1.1/}creator")
                        or "University / Research Portal"
                    ).strip()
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
                for entry in entries[:40]:
                    title = (entry.findtext("atom:title", default="", namespaces=ns) or entry.findtext("title") or "").strip()
                    link_el = entry.find("atom:link", ns) or entry.find("link")
                    link = link_el.attrib.get("href", "").strip() if link_el is not None else ""
                    eid = (entry.findtext("atom:id", default="", namespaces=ns) or entry.findtext("id") or link or title).strip()
                    summary = (entry.findtext("atom:summary", default="", namespaces=ns) or entry.findtext("summary") or "").strip()
                    published = (
                        entry.findtext("atom:published", default="", namespaces=ns)
                        or entry.findtext("atom:updated", default="", namespaces=ns)
                        or entry.findtext("published")
                        or entry.findtext("updated")
                        or ""
                    ).strip()
                    author_el = entry.find("atom:author", ns) or entry.find("author")
                    author_name = (
                        author_el.findtext("atom:name", default="", namespaces=ns)
                        or author_el.findtext("name")
                        if author_el is not None
                        else ""
                    ) or "University / Research Institution"
                    records.append({
                        "external_id": eid,
                        "title": title,
                        "company_name": author_name.strip(),
                        "description": summary,
                        "domain": "Research",
                        "source_id": "university_research_rss",
                        "source_name": "University & Research Feeds (RSS/Atom)",
                        "original_listing_url": link,
                        "application_url": link,
                        "posted_at": published,
                    })
        except Exception as e:
            errors.append(_sanitize_error_text(str(e)))

    if not records and errors:
        raise SourceConnectorError("; ".join(errors[:3]))
    return {
        "records": records,
        "pages_fetched": len(feed_urls),
        "complete_snapshot": False,
        "warnings": errors[:3],
    }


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


def _invoke_connector(connector_fn, since_iso: str | None, incremental: bool) -> dict:
    """Calls a registered connector while keeping zero-arg mocks backward compatible."""
    try:
        sig = inspect.signature(connector_fn)
        params = sig.parameters
        kwargs = {}
        if "since_iso" in params:
            kwargs["since_iso"] = since_iso
        if "incremental" in params:
            kwargs["incremental"] = incremental
        result = connector_fn(**kwargs) if kwargs else connector_fn()
    except (ValueError, TypeError):
        result = connector_fn()

    if isinstance(result, dict):
        return {
            "records": result.get("records") or [],
            "pages_fetched": int(result.get("pages_fetched") or 1),
            "complete_snapshot": bool(result.get("complete_snapshot", False)),
            "warnings": result.get("warnings") or [],
        }
    return {
        "records": result if isinstance(result, list) else [],
        "pages_fetched": 1,
        "complete_snapshot": False,
        "warnings": [],
    }


def _newest_posted_cursor(raw_records: list[dict], existing_cursor: str | None, fallback_iso: str) -> str:
    best = existing_cursor or ""
    for rec in raw_records:
        if not isinstance(rec, dict):
            continue
        iso = opportunity_aggregator.normalize_iso_datetime(rec.get("posted_at"))
        if iso and iso > best:
            best = iso
    return best or fallback_iso


def sync_source(source_id: str, incremental: bool = True) -> dict:
    """Runs synchronization for a single source with retries, cursor tracking, logging, and failure isolation."""
    sources = {s["id"]: s for s in database.get_opportunity_sources(include_sensitive=True)}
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

    sync_mode = "incremental" if incremental else "full"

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
            INSERT INTO sync_logs (source_id, status, sync_mode, pages_fetched, error_message, finished_at)
            VALUES (?, 'skipped', ?, 0, ?, CURRENT_TIMESTAMP)
        """, (source_id, sync_mode, msg))
        conn.commit()
        conn.close()
        return {"source_id": source_id, "source_name": src["name"], "status": "not_configured", "error": msg}

    t0 = time.monotonic()
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    since_iso = (src.get("last_cursor") or src.get("last_success_at")) if incremental else None

    try:
        fetch_res = _invoke_connector(connector_fn, since_iso, incremental)
        raw_records = fetch_res["records"]
        pages_fetched = fetch_res["pages_fetched"]
        complete_snapshot = fetch_res["complete_snapshot"]
        warnings = fetch_res["warnings"]

        counts = opportunity_aggregator.upsert_source_batch(
            source_id,
            raw_records,
            mark_missing_inactive=False,
            complete_snapshot=complete_snapshot,
        )
        duration_ms = int((time.monotonic() - t0) * 1000)
        new_cursor = _newest_posted_cursor(raw_records, src.get("last_cursor"), now_iso)
        warn_text = _sanitize_error_text("; ".join(warnings))[:400] if warnings else None

        conn = database.get_db()
        conn.execute("""
            UPDATE opportunity_sources
            SET last_sync_status = 'success',
                last_synced_at = ?,
                last_success_at = ?,
                last_cursor = ?,
                consecutive_failures = 0,
                last_fetched_count = ?,
                last_new_count = ?,
                last_updated_count = ?,
                last_rejected_count = ?,
                last_error = ?
            WHERE id = ?
        """, (
            now_iso, now_iso, new_cursor,
            counts["fetched"], counts["new"], counts["updated"], counts["rejected"],
            warn_text, source_id,
        ))
        conn.execute("""
            INSERT INTO sync_logs (
                source_id, status, sync_mode, pages_fetched, records_fetched, records_new,
                records_updated, records_rejected, error_message, duration_ms, finished_at
            ) VALUES (?, 'success', ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            source_id, sync_mode, pages_fetched,
            counts["fetched"], counts["new"], counts["updated"], counts["rejected"],
            warn_text, duration_ms,
        ))
        conn.commit()
        conn.close()
        auth.metrics.record_event("sync_runs_total")

        return {
            "source_id": source_id,
            "source_name": src["name"],
            "status": "success",
            "sync_mode": sync_mode,
            "pages_fetched": pages_fetched,
            "warnings": warnings,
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
                consecutive_failures = COALESCE(consecutive_failures, 0) + 1,
                last_error = ?
            WHERE id = ?
        """, (now_iso, err_msg, source_id))
        conn.execute("""
            INSERT INTO sync_logs (
                source_id, status, sync_mode, pages_fetched, error_message, duration_ms, finished_at
            ) VALUES (?, 'failed', ?, 0, ?, ?, CURRENT_TIMESTAMP)
        """, (source_id, sync_mode, err_msg, duration_ms))
        conn.commit()
        conn.close()

        # Never close listings on transient failure; update verification status safely
        opportunity_aggregator.record_source_verification_failure(source_id, err_msg)
        auth.metrics.record_event("sync_runs_total")
        auth.metrics.record_event("sync_source_failures")

        return {
            "source_id": source_id,
            "source_name": src["name"],
            "status": "failed",
            "sync_mode": sync_mode,
            "duration_ms": duration_ms,
            "error": err_msg,
        }


def sync_all_sources(incremental: bool = True) -> dict:
    """Runs sync sequentially across all automated sources with failure isolation."""
    if not _SYNC_LOCK.acquire(blocking=False):
        return {"status": "busy", "message": "A synchronization job is already running."}

    try:
        sources = database.get_opportunity_sources(include_sensitive=True)
        results = []
        for src in sources:
            if not src.get("is_enabled"):
                continue
            if src["integration_mode"] == "external_search_only":
                continue
            res = sync_source(src["id"], incremental=incremental)
            results.append(res)

        opportunity_aggregator.refresh_freshness_and_expirations()
        return {
            "status": "completed",
            "sync_mode": "incremental" if incremental else "full",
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
