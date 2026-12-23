from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
import re

import auth
import database
import parser_engine

VALID_EMPLOYMENT_TYPES = {
    "Internship",
    "Full-time",
    "Part-time",
    "Contract",
    "Freelance",
    "Apprenticeship",
    "Fellowship",
    "Graduate Program",
    "Unknown",
}

VALID_WORK_MODES = {"Remote", "Hybrid", "On-site", "Not specified"}

VALID_DOMAINS = (
    "Software Engineering",
    "Data Science",
    "Data Analytics",
    "Machine Learning",
    "Artificial Intelligence",
    "Frontend Development",
    "Backend Development",
    "Full Stack Development",
    "Cloud Computing",
    "Cybersecurity",
    "DevOps",
    "UI/UX Design",
    "Product Management",
    "Business Analytics",
    "Research",
    "Other",
)

USD_TO_INR_APPROX = 84


def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = html.unescape(str(raw_html))
    text = re.sub(r"<(br|p|div|li|h[1-6]|tr)[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_responsibilities(text: str) -> str:
    if not text:
        return ""
    m = re.search(
        r"(?:responsibilities|what you(?:'ll| will) do|key duties|role overview)\s*[:\-]?\s*\n+(.{40,900})",
        text,
        re.IGNORECASE | re.DOTALL,
    )
    if m:
        snippet = m.group(1).strip()
        stop = re.search(r"\n\s*(?:requirements|qualifications|what we look for|benefits|skills)\b", snippet, re.IGNORECASE)
        if stop:
            snippet = snippet[:stop.start()].strip()
        return snippet[:700]
    return ""


def normalize_employment_type(raw_type: str, title: str = "") -> tuple[str, str]:
    """
    Normalizes source-specific employment labels strictly without conflating
    Internship, Part-time, Contract, Graduate Program, and Full-time.
    """
    orig = (raw_type or "").strip()
    low = orig.lower().replace("_", " ").replace("-", " ")
    title_low = (title or "").lower()

    # Check graduate programs FIRST so they are never classified as internships
    if any(k in low for k in ("graduate program", "new grad", "graduate trainee", "early career", "campus hire")):
        return "Graduate Program", orig
    if any(k in low for k in ("apprenticeship", "apprentice")):
        return "Apprenticeship", orig
    if any(k in low for k in ("fellowship", "fellow")):
        return "Fellowship", orig
    if any(k in low for k in ("intern", "internship", "co op", "coop", "industrial trainee")):
        return "Internship", orig
    if any(k in low for k in ("part time", "parttime")) or low == "pt":
        return "Part-time", orig
    if any(k in low for k in ("contract", "contractor", "temporary", "fixed term")):
        return "Contract", orig
    if any(k in low for k in ("freelance", "freelancer")):
        return "Freelance", orig
    if any(k in low for k in ("full time", "fulltime", "permanent", "regular", "fte")) or low == "ft":
        # Guard: if title explicitly says intern/part-time/apprentice while feed lazily tagged full-time
        if re.search(r"\b(intern|internship|co-op)\b", title_low):
            return "Internship", orig
        if re.search(r"\bpart[\s-]?time\b", title_low):
            return "Part-time", orig
        return "Full-time", orig

    # Title-based fallback ONLY when raw_type is absent/unknown
    if re.search(r"\b(graduate program|new grad|graduate trainee)\b", title_low):
        return "Graduate Program", orig
    if re.search(r"\bapprentice(ship)?\b", title_low):
        return "Apprenticeship", orig
    if re.search(r"\bfellow(ship)?\b", title_low):
        return "Fellowship", orig
    if re.search(r"\b(intern|internship|co-op)\b", title_low):
        return "Internship", orig
    if re.search(r"\bpart[\s-]?time\b", title_low):
        return "Part-time", orig
    if re.search(r"\bcontract(or)?\b", title_low):
        return "Contract", orig
    if re.search(r"\bfreelance(r)?\b", title_low):
        return "Freelance", orig

    return "Unknown", orig


def normalize_work_mode(raw_mode: str, location: str = "", description: str = "") -> tuple[str, str, str]:
    """
    Normalizes work arrangement (Remote / Hybrid / On-site / Not specified)
    separately from employment type while preserving geographic eligibility.
    """
    orig = (raw_mode or "").strip()
    low = orig.lower().replace("_", " ")
    loc_low = (location or "").lower()

    geo_eligibility = ""
    if location and ("remote" in loc_low or "anywhere" in loc_low or "worldwide" in loc_low):
        cleaned_geo = re.sub(r"\b(fully\s+)?remote\b", "", location, flags=re.IGNORECASE).strip(" -|(),/")
        if cleaned_geo:
            geo_eligibility = cleaned_geo
        elif "anywhere" in loc_low or "worldwide" in loc_low or "global" in loc_low:
            geo_eligibility = "Worldwide"

    if "hybrid" in low or "flexible" in low or "partial remote" in low:
        return "Hybrid", orig, geo_eligibility
    if any(k in low for k in ("remote", "work from home", "wfh", "telecommute", "distributed", "anywhere")):
        return "Remote", orig, geo_eligibility
    if any(k in low for k in ("on-site", "onsite", "on site", "in-office", "in office", "in-person", "office")):
        return "On-site", orig, ""

    # Check location field ONLY if explicit work_mode wasn't specified
    if "hybrid" in loc_low:
        return "Hybrid", orig, geo_eligibility
    if any(k in loc_low for k in ("remote", "work from home", "wfh", "anywhere")):
        return "Remote", orig, geo_eligibility
    if any(k in loc_low for k in ("on-site", "onsite", "in-office")):
        return "On-site", orig, ""

    # Check explicit phrasing in description header if still unknown
    desc_head = (description or "")[:600].lower()
    if re.search(r"\bhybrid\b", desc_head):
        return "Hybrid", orig, geo_eligibility
    if re.search(r"\b(work from home|100% remote|fully remote)\b", desc_head):
        return "Remote", orig, geo_eligibility
    if re.search(r"\b(on-site|onsite|in-office)\b", desc_head):
        return "On-site", orig, ""

    return "Not specified", orig, geo_eligibility


def classify_domain(title: str, tags: list = None, description: str = "") -> str:
    text = f"{title} {' '.join(tags or [])}".lower()
    full = f"{text} {(description or '')[:500].lower()}"

    rules = [
        ("Machine Learning", ("machine learning", "ml engineer", "deep learning", "computer vision", "pytorch", "tensorflow")),
        ("Artificial Intelligence", ("artificial intelligence", "ai engineer", "generative ai", "llm", "nlp", "rag", "langchain")),
        ("Data Science", ("data scientist", "data science", "predictive modeling", "statistical modeling")),
        ("Data Analytics", ("data analyst", "data analytics", "sql analyst", "bi analyst", "power bi", "tableau")),
        ("Business Analytics", ("business analyst", "business analytics", "product analyst")),
        ("Full Stack Development", ("full stack", "full-stack", "fullstack", "mern", "mean stack")),
        ("Frontend Development", ("frontend", "front-end", "front end", "react developer", "ui developer", "angular", "vue")),
        ("Backend Development", ("backend", "back-end", "back end", "api developer", "django", "spring boot", "golang", "node.js")),
        ("DevOps", ("devops", "sre", "site reliability", "kubernetes", "ci/cd", "terraform", "platform engineer")),
        ("Cloud Computing", ("cloud engineer", "cloud architect", "aws", "azure", "gcp")),
        ("Cybersecurity", ("cybersecurity", "security engineer", "infosec", "penetration", "soc analyst", "appsec")),
        ("UI/UX Design", ("ui/ux", "ux designer", "ui designer", "product designer", "figma")),
        ("Product Management", ("product manager", "product management", "associate product manager", "apm")),
        ("Research", ("research intern", "research fellow", "research associate", "r&d", "phd", "lab intern")),
        ("Software Engineering", ("software engineer", "software developer", "sde", "swe", "mobile developer", "android", "ios", "data engineer")),
    ]
    for domain, keywords in rules:
        if any(k in text for k in keywords):
            return domain
    for domain, keywords in rules:
        if any(k in full for k in keywords):
            return domain
    return "Other"


def normalize_experience(raw_exp: str = "", title: str = "", description: str = "") -> tuple[str, float | None, float | None]:
    combined = f"{raw_exp} {title}".lower()
    desc_window = f"{raw_exp} {(description or '')[:2500]}".lower()

    if any(k in combined for k in ("fresher", "entry level", "entry-level", "junior", "intern", "graduate", "no experience")):
        if "intern" in combined or "fresher" in combined or "no experience" in combined:
            return "Fresher", 0.0, 1.0
        return "0-1 years", 0.0, 1.0

    m = re.search(r"(\d+)\s*[-–to]+\s*(\d+)\s*\+?\s*(?:years|yrs)", desc_window)
    if m:
        lo, hi = float(m.group(1)), float(m.group(2))
        if hi <= 1:
            return "0-1 years", lo, hi
        if hi <= 2:
            return "1-2 years", lo, hi
        if hi <= 3:
            return "2-3 years", lo, hi
        return "3+ years", lo, hi

    m_single = re.search(r"(\d+)\s*\+?\s*(?:years|yrs)\s*(?:of\s*)?(?:experience|exp)?", desc_window)
    if m_single:
        yrs = float(m_single.group(1))
        if yrs == 0:
            return "Fresher", 0.0, 0.0
        if yrs <= 1:
            return "0-1 years", yrs, yrs
        if yrs <= 2:
            return "1-2 years", yrs, yrs
        if yrs <= 3:
            return "2-3 years", yrs, yrs
        return "3+ years", yrs, None

    return "Not specified", None, None


def extract_graduation_years(title: str = "", description: str = "") -> list[int]:
    """
    Extracts explicit graduation / batch year requirements from listing text.
    Returns [] when unknown/unspecified so missing requirements are never fabricated.
    """
    text = f"{title or ''} \n {description or ''}"
    found = set()
    patterns = (
        r"(?:class of|batch of|graduating(?:\s+in)?|graduates?(?:\s+of)?|pass[\s-]?out(?:\s+year|\s+batch)?|passing\s+year|eligible\s+batch(?:es)?)\s*[:\-]?\s*((?:202\d|203\d)(?:\s*(?:,|/|&|\bor\b|\band\b|-|to)\s*(?:202\d|203\d))*)",
        r"((?:202\d|203\d)(?:\s*(?:,|/|&|\bor\b|\band\b)\s*(?:202\d|203\d))*)\s*(?:batch|graduates?|passing\s+out|pass[\s-]?outs?)\b",
        r"(?:b\.?\s*tech|b\.?\s*e\.?|mca|m\.?\s*tech)[^.\n]{0,40}\b(202\d|203\d)\b",
    )
    for pat in patterns:
        for m in re.finditer(pat, text, re.IGNORECASE):
            for y_str in re.findall(r"\b(20[23]\d)\b", m.group(1)):
                yr = int(y_str)
                if 2020 <= yr <= 2035:
                    found.add(yr)
    return sorted(found)


def split_required_and_preferred_skills(description: str = "", all_skills: list = None) -> tuple[list[str], list[str]]:
    """
    Separates skills appearing exclusively in a 'Preferred / Nice to have / Bonus' section
    from required skills when section headings exist in the job description.
    """
    skills_list = sorted({str(s).lower().strip() for s in (all_skills or []) if str(s).strip()})
    if not skills_list or not description:
        return skills_list, []

    pref_match = re.search(
        r"(?:(?:^|\n)\s*(?:preferred(?:\s+(?:skills|qualifications|requirements|experience))?|nice\s+to\s+have|good\s+to\s+have|bonus(?:\s+(?:skills|points))?|optional\s+skills)\s*[:\-]?|(?:[.;]\s+)(?:preferred(?:\s+(?:skills|qualifications|requirements|experience))?|nice\s+to\s+have|good\s+to\s+have|bonus(?:\s+(?:skills|points))?|optional\s+skills)\s*:)\s*(.+)",
        description,
        re.IGNORECASE | re.DOTALL,
    )
    if not pref_match:
        return skills_list, []

    split_idx = pref_match.start()
    req_section = description[:split_idx]
    pref_section = pref_match.group(1)[:2000]

    req_extracted = set(parser_engine.extract_skills(req_section))
    pref_extracted = set(parser_engine.extract_skills(pref_section))

    preferred = sorted(s for s in pref_extracted if s in skills_list and s not in req_extracted)
    if not preferred:
        return skills_list, []
    required = sorted(s for s in skills_list if s not in preferred)
    return required, preferred


def normalize_compensation(
    raw_text: str = "",
    stipend_min=None,
    stipend_max=None,
    salary_min=None,
    salary_max=None,
    currency: str = "",
    period: str = "",
) -> dict:
    """
    Normalizes stipend/salary without ever guessing undisclosed compensation as unpaid.
    """
    text = (raw_text or "").strip()
    low = text.lower()

    if any(k in low for k in ("unpaid", "no stipend", "without stipend", "voluntary", "volunteer")):
        return {
            "stipend_min": 0,
            "stipend_max": 0,
            "salary_min": None,
            "salary_max": None,
            "currency": currency or "INR",
            "compensation_period": "unpaid",
            "compensation_text": text or "Unpaid",
        }

    detected_currency = currency.upper() if currency else ""
    if not detected_currency:
        if "₹" in text or "inr" in low or "lpa" in low or "rs" in low:
            detected_currency = "INR"
        elif "$" in text or "usd" in low:
            detected_currency = "USD"
        elif "€" in text or "eur" in low:
            detected_currency = "EUR"
        elif "£" in text or "gbp" in low:
            detected_currency = "GBP"
        else:
            detected_currency = "INR"

    # Explicit numeric fields passed directly from connector
    if stipend_min is not None or stipend_max is not None:
        s_min = int(stipend_min) if stipend_min is not None else int(stipend_max)
        s_max = int(stipend_max) if stipend_max is not None else int(stipend_min)
        if s_min == 0 and s_max == 0:
            return {
                "stipend_min": 0,
                "stipend_max": 0,
                "salary_min": None,
                "salary_max": None,
                "currency": detected_currency,
                "compensation_period": "unpaid",
                "compensation_text": text or "Unpaid",
            }
        range_txt = f"{s_min:,}" if s_min == s_max else f"{s_min:,} - {s_max:,}"
        return {
            "stipend_min": s_min,
            "stipend_max": s_max,
            "salary_min": salary_min,
            "salary_max": salary_max,
            "currency": detected_currency,
            "compensation_period": period or "monthly",
            "compensation_text": text or f"{detected_currency} {range_txt} / month",
        }

    if salary_min is not None or salary_max is not None:
        a_min = int(salary_min) if salary_min is not None else int(salary_max)
        a_max = int(salary_max) if salary_max is not None else int(salary_min)
        factor = USD_TO_INR_APPROX if detected_currency == "USD" else 1
        period_low = (period or "yearly").lower()
        range_txt = f"{a_min:,}" if a_min == a_max else f"{a_min:,} - {a_max:,}"
        if period_low == "hourly":
            m_min = int(a_min * 160 * factor)
            m_max = int(a_max * 160 * factor)
            return {
                "stipend_min": m_min,
                "stipend_max": m_max,
                "salary_min": None,
                "salary_max": None,
                "currency": detected_currency,
                "compensation_period": "hourly",
                "compensation_text": text or f"{detected_currency} {range_txt} / hour",
            }
        if period_low == "monthly":
            m_min = int(a_min * factor)
            m_max = int(a_max * factor)
            return {
                "stipend_min": m_min,
                "stipend_max": m_max,
                "salary_min": None,
                "salary_max": None,
                "currency": detected_currency,
                "compensation_period": "monthly",
                "compensation_text": text or f"{detected_currency} {range_txt} / month",
            }
        m_min = int((a_min * factor) / 12)
        m_max = int((a_max * factor) / 12)
        return {
            "stipend_min": m_min,
            "stipend_max": m_max,
            "salary_min": a_min,
            "salary_max": a_max,
            "currency": detected_currency,
            "compensation_period": "yearly",
            "compensation_text": text or f"{detected_currency} {range_txt} / year",
        }

    if not text:
        return {
            "stipend_min": None,
            "stipend_max": None,
            "salary_min": None,
            "salary_max": None,
            "currency": detected_currency,
            "compensation_period": "unknown",
            "compensation_text": "Not disclosed",
        }

    # Parse LPA (e.g., "6 - 10 LPA" or "8 LPA")
    lpa_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:[-–to]+\s*(\d+(?:\.\d+)?))?\s*lpa", low)
    if lpa_match:
        lo_lpa = float(lpa_match.group(1))
        hi_lpa = float(lpa_match.group(2) or lo_lpa)
        a_min = int(lo_lpa * 100000)
        a_max = int(hi_lpa * 100000)
        return {
            "stipend_min": int(a_min / 12),
            "stipend_max": int(a_max / 12),
            "salary_min": a_min,
            "salary_max": a_max,
            "currency": "INR",
            "compensation_period": "yearly",
            "compensation_text": text,
        }

    # Parse numeric range from text
    nums = []
    for match in re.finditer(r"(\d+(?:,\d{3})*(?:\.\d+)?)\s*(k)?", low):
        raw_num = match.group(1).replace(",", "")
        try:
            val = float(raw_num)
        except ValueError:
            continue
        if match.group(2):
            val *= 1000
        if val > 0:
            nums.append(int(val))

    if not nums:
        return {
            "stipend_min": None,
            "stipend_max": None,
            "salary_min": None,
            "salary_max": None,
            "currency": detected_currency,
            "compensation_period": "unknown",
            "compensation_text": text,
        }

    lo, hi = nums[0], (nums[1] if len(nums) > 1 and nums[1] >= nums[0] else nums[0])
    factor = USD_TO_INR_APPROX if detected_currency == "USD" else 1
    is_yearly = any(k in low for k in ("year", "yr", "annual", "pa", "p.a"))
    is_hourly = any(k in low for k in ("hour", "hr", "/hr"))

    if is_yearly or (hi >= 200000 and "month" not in low):
        return {
            "stipend_min": int((lo * factor) / 12),
            "stipend_max": int((hi * factor) / 12),
            "salary_min": lo,
            "salary_max": hi,
            "currency": detected_currency,
            "compensation_period": "yearly",
            "compensation_text": text,
        }
    if is_hourly:
        return {
            "stipend_min": int(lo * 160 * factor),
            "stipend_max": int(hi * 160 * factor),
            "salary_min": None,
            "salary_max": None,
            "currency": detected_currency,
            "compensation_period": "hourly",
            "compensation_text": text,
        }

    return {
        "stipend_min": int(lo * factor),
        "stipend_max": int(hi * factor),
        "salary_min": None,
        "salary_max": None,
        "currency": detected_currency,
        "compensation_period": "monthly",
        "compensation_text": text,
    }


def normalize_location(raw_location: str) -> tuple[str, str]:
    loc = (raw_location or "").strip()
    if not loc:
        return "Not specified", ""
    low = loc.lower()
    if "india" in low or any(city in low for city in database.INDIA_CITY_ALIASES if city != "india"):
        country = "India"
    elif any(k in low for k in ("united states", "usa", "san francisco", "new york", "seattle", "austin", "boston")):
        country = "USA"
    elif any(k in low for k in ("germany", "berlin", "munich", "europe", "uk", "london")):
        country = "Europe"
    elif any(k in low for k in ("worldwide", "anywhere", "global")):
        country = "Global"
    else:
        country = ""
    return loc, country


def normalize_iso_datetime(val) -> str | None:
    """Parses epoch ms/sec or ISO/RFC dates into UTC ISO-8601. Returns None if unavailable."""
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        ts = float(val)
        if ts > 1e12:
            ts = ts / 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        except Exception:
            return None
    s = str(val).strip()
    if not s:
        return None
    # Try ISO variants
    for fmt in (
        "%Y-%m-%dT%H:%M:%SZ",
        "%Y-%m-%dT%H:%M:%S.%fZ",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d",
    ):
        try:
            dt = datetime.strptime(s[:26], fmt).replace(tzinfo=timezone.utc)
            return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        pass
    # RFC-2822 RSS date
    try:
        from email.utils import parsedate_to_datetime
        dt = parsedate_to_datetime(s)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    except Exception:
        return None


def compute_dedup_key(title: str, company_name: str, location: str, employment_type: str) -> str:
    norm_title = re.sub(r"[^a-z0-9\s]", " ", (title or "").lower())
    norm_title = re.sub(r"\s+", " ", norm_title).strip()
    norm_company = re.sub(r"[^a-z0-9\s]", " ", (company_name or "").lower())
    norm_company = re.sub(r"\s+", " ", norm_company).strip()
    norm_loc = re.sub(r"[^a-z0-9\s]", " ", (location or "").lower())
    norm_loc = re.sub(r"\s+", " ", norm_loc).strip()
    raw = f"{norm_title}|{norm_company}|{norm_loc}|{employment_type}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def normalize_and_validate_opportunity(raw: dict) -> tuple[dict | None, str | None]:
    """Normalizes and validates a raw source record into the unified Opportunity schema."""
    title = (raw.get("title") or "").strip()
    company = (raw.get("company_name") or "").strip()
    external_id = str(raw.get("external_id") or "").strip()
    source_id = (raw.get("source_id") or "").strip()
    source_name = (raw.get("source_name") or "").strip()
    original_url = (raw.get("original_listing_url") or "").strip()
    app_url = (raw.get("application_url") or original_url).strip()
    career_url = (raw.get("company_career_url") or "").strip()

    if not title or not company or not external_id or not source_id:
        return None, "Missing required title, company, external_id, or source_id"
    if not auth.is_safe_http_url(original_url) or not auth.is_safe_http_url(app_url):
        return None, "Invalid or unsafe listing/application URL"
    if career_url and not auth.is_safe_http_url(career_url):
        career_url = ""

    description = strip_html(raw.get("description") or "")
    responsibilities = strip_html(raw.get("responsibilities") or "") or extract_responsibilities(description)

    emp_type, orig_emp = normalize_employment_type(raw.get("employment_type") or "", title)
    loc, loc_country = normalize_location(raw.get("location") or "")
    work_mode, orig_mode, geo_elig = normalize_work_mode(raw.get("work_mode") or "", loc, description)
    if raw.get("geo_eligibility"):
        geo_elig = str(raw.get("geo_eligibility")).strip()

    tags = raw.get("tags") if isinstance(raw.get("tags"), list) else []
    domain = raw.get("domain") if raw.get("domain") in VALID_DOMAINS else classify_domain(title, tags, description)

    explicit_skills = raw.get("required_skills") if isinstance(raw.get("required_skills"), list) else []
    extracted_skills = parser_engine.extract_skills(f"{title} {' '.join(tags)} {description[:3000]}")
    skills = sorted(set([str(s).lower().strip() for s in explicit_skills if str(s).strip()] + extracted_skills))

    comp = normalize_compensation(
        raw_text=raw.get("compensation_text") or "",
        stipend_min=raw.get("stipend_min"),
        stipend_max=raw.get("stipend_max"),
        salary_min=raw.get("salary_min"),
        salary_max=raw.get("salary_max"),
        currency=raw.get("currency") or "",
        period=raw.get("compensation_period") or "",
    )

    exp_label, exp_min, exp_max = normalize_experience(raw.get("experience_required") or "", title, description)

    posted_at = normalize_iso_datetime(raw.get("posted_at"))
    deadline_val = raw.get("deadline")
    deadline = None
    if isinstance(deadline_val, (int, float)):
        iso_dl = normalize_iso_datetime(deadline_val)
        if iso_dl:
            deadline = iso_dl[:10]
    else:
        deadline_raw = str(deadline_val or "").strip()
        if deadline_raw and re.match(r"^\d{4}-\d{2}-\d{2}", deadline_raw):
            deadline = deadline_raw[:10]

    norm_title = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", title.lower())).strip()
    dedup_key = compute_dedup_key(title, company, loc, emp_type)

    return {
        "external_id": external_id[:200],
        "dedup_key": dedup_key,
        "title": title[:200],
        "normalized_title": norm_title[:200],
        "company_name": company[:120],
        "company_logo": (raw.get("company_logo") or "")[:500] if auth.is_safe_http_url(raw.get("company_logo") or "") else "",
        "description": description[:12000],
        "responsibilities": responsibilities[:3000],
        "employment_type": emp_type,
        "original_employment_type": orig_emp[:100],
        "work_mode": work_mode,
        "original_work_mode": orig_mode[:100],
        "location": loc[:150],
        "location_country": loc_country[:80],
        "geo_eligibility": geo_elig[:120],
        "domain": domain,
        "required_skills": skills,
        "stipend_min": comp["stipend_min"],
        "stipend_max": comp["stipend_max"],
        "salary_min": comp["salary_min"],
        "salary_max": comp["salary_max"],
        "currency": comp["currency"][:10],
        "compensation_period": comp["compensation_period"],
        "compensation_text": comp["compensation_text"][:150],
        "experience_required": exp_label,
        "experience_min_years": exp_min,
        "experience_max_years": exp_max,
        "source_id": source_id,
        "source_name": source_name or source_id,
        "source_logo": (raw.get("source_logo") or "")[:500],
        "original_listing_url": original_url[:1000],
        "application_url": app_url[:1000],
        "company_career_url": career_url[:1000],
        "posted_at": posted_at,
        "deadline": deadline,
    }, None


def upsert_source_batch(source_id: str, raw_records: list, mark_missing_inactive: bool = False) -> dict:
    """
    Validates, deduplicates, and persists normalized records from a single source.
    Preserves cross-source provenance in `also_seen_on` without overwriting distinct roles.
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today_str = now_iso[:10]

    fetched = len(raw_records)
    inserted = 0
    updated = 0
    rejected = 0
    seen_external_ids = set()

    conn = database.get_db()
    cursor = conn.cursor()

    for raw in raw_records:
        item, err = normalize_and_validate_opportunity(raw)
        if err or not item:
            rejected += 1
            continue

        seen_external_ids.add(item["external_id"])
        is_expired = bool(item["deadline"] and item["deadline"] < today_str)
        is_active = 0 if is_expired else 1
        verif_status = "expired" if is_expired else "verified"

        # 1. Exact match within same source
        cursor.execute(
            "SELECT id FROM opportunities WHERE source_id = ? AND external_id = ?",
            (item["source_id"], item["external_id"]),
        )
        existing_same = cursor.fetchone()

        if existing_same:
            cursor.execute("""
                UPDATE opportunities SET
                    dedup_key = ?, title = ?, normalized_title = ?, company_name = ?,
                    company_logo = ?, description = ?, responsibilities = ?,
                    employment_type = ?, original_employment_type = ?,
                    work_mode = ?, original_work_mode = ?,
                    location = ?, location_country = ?, geo_eligibility = ?,
                    domain = ?, required_skills = ?,
                    stipend_min = ?, stipend_max = ?, salary_min = ?, salary_max = ?,
                    currency = ?, compensation_period = ?, compensation_text = ?,
                    experience_required = ?, experience_min_years = ?, experience_max_years = ?,
                    original_listing_url = ?, application_url = ?, company_career_url = ?,
                    posted_at = COALESCE(?, posted_at), deadline = ?,
                    last_verified_at = ?, last_synced_at = ?,
                    is_active = ?, verification_status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (
                item["dedup_key"], item["title"], item["normalized_title"], item["company_name"],
                item["company_logo"], item["description"], item["responsibilities"],
                item["employment_type"], item["original_employment_type"],
                item["work_mode"], item["original_work_mode"],
                item["location"], item["location_country"], item["geo_eligibility"],
                item["domain"], json.dumps(item["required_skills"]),
                item["stipend_min"], item["stipend_max"], item["salary_min"], item["salary_max"],
                item["currency"], item["compensation_period"], item["compensation_text"],
                item["experience_required"], item["experience_min_years"], item["experience_max_years"],
                item["original_listing_url"], item["application_url"], item["company_career_url"],
                item["posted_at"], item["deadline"],
                now_iso, now_iso, is_active, verif_status,
                existing_same["id"],
            ))
            updated += 1
            continue

        # 2. Cross-source duplicate detection (by dedup_key or identical listing URL)
        cursor.execute(
            "SELECT id, source_id, also_seen_on, required_skills FROM opportunities WHERE dedup_key = ? OR original_listing_url = ? LIMIT 1",
            (item["dedup_key"], item["original_listing_url"]),
        )
        cross_dup = cursor.fetchone()
        if cross_dup and cross_dup["source_id"] != item["source_id"]:
            try:
                also_list = json.loads(cross_dup["also_seen_on"] or "[]")
            except Exception:
                also_list = []
            if not any(e.get("source_id") == item["source_id"] for e in also_list):
                also_list.append({
                    "source_id": item["source_id"],
                    "source_name": item["source_name"],
                    "original_listing_url": item["original_listing_url"],
                })
            try:
                existing_skills = json.loads(cross_dup["required_skills"] or "[]")
            except Exception:
                existing_skills = []
            merged_skills = sorted(set(existing_skills).union(set(item["required_skills"])))
            cursor.execute("""
                UPDATE opportunities
                SET also_seen_on = ?, required_skills = ?, last_verified_at = ?, last_synced_at = ?,
                    is_active = ?, verification_status = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
            """, (json.dumps(also_list), json.dumps(merged_skills), now_iso, now_iso, is_active, verif_status, cross_dup["id"]))
            updated += 1
            continue

        # 3. Insert new opportunity record
        cursor.execute("""
            INSERT INTO opportunities (
                external_id, dedup_key, title, normalized_title, company_name, company_logo,
                description, responsibilities, employment_type, original_employment_type,
                work_mode, original_work_mode, location, location_country, geo_eligibility,
                domain, required_skills, stipend_min, stipend_max, salary_min, salary_max,
                currency, compensation_period, compensation_text,
                experience_required, experience_min_years, experience_max_years,
                source_id, source_name, source_logo, original_listing_url,
                application_url, company_career_url, also_seen_on,
                posted_at, deadline, first_seen_at, last_verified_at, last_synced_at,
                is_active, verification_status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            item["external_id"], item["dedup_key"], item["title"], item["normalized_title"],
            item["company_name"], item["company_logo"], item["description"], item["responsibilities"],
            item["employment_type"], item["original_employment_type"],
            item["work_mode"], item["original_work_mode"],
            item["location"], item["location_country"], item["geo_eligibility"],
            item["domain"], json.dumps(item["required_skills"]),
            item["stipend_min"], item["stipend_max"], item["salary_min"], item["salary_max"],
            item["currency"], item["compensation_period"], item["compensation_text"],
            item["experience_required"], item["experience_min_years"], item["experience_max_years"],
            item["source_id"], item["source_name"], item["source_logo"], item["original_listing_url"],
            item["application_url"], item["company_career_url"], "[]",
            item["posted_at"], item["deadline"], now_iso, now_iso, now_iso,
            is_active, verif_status,
        ))
        inserted += 1

    # Mark missing listings from this source as expired/stale if full snapshot succeeded
    if mark_missing_inactive and seen_external_ids:
        placeholders = ", ".join(["?"] * len(seen_external_ids))
        cursor.execute(f"""
            UPDATE opportunities
            SET is_active = 0, verification_status = 'expired', updated_at = CURRENT_TIMESTAMP
            WHERE source_id = ? AND is_active = 1 AND external_id NOT IN ({placeholders})
        """, [source_id] + list(seen_external_ids))

    conn.commit()
    conn.close()
    return {
        "fetched": fetched,
        "new": inserted,
        "updated": updated,
        "rejected": rejected,
    }


def refresh_freshness_and_expirations():
    """Marks past-deadline records expired and unverified older records stale."""
    now = datetime.now(timezone.utc)
    today_str = now.strftime("%Y-%m-%d")
    stale_cutoff = (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = database.get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE opportunities
        SET is_active = 0, verification_status = 'expired', updated_at = CURRENT_TIMESTAMP
        WHERE is_active = 1 AND deadline IS NOT NULL AND deadline != '' AND deadline < ?
    """, (today_str,))
    cursor.execute("""
        UPDATE opportunities
        SET verification_status = 'stale', updated_at = CURRENT_TIMESTAMP
        WHERE is_active = 1 AND last_verified_at IS NOT NULL AND last_verified_at < ?
    """, (stale_cutoff,))
    conn.commit()
    conn.close()
