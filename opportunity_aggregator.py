from datetime import datetime, timedelta, timezone
import hashlib
import html
import json
import math
import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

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

VALID_LIFECYCLE_STATUSES = {
    "active",
    "expired",
    "closed",
    "unverified",
    "failed_verification",
}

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

TRACKING_QUERY_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content", "utm_id",
    "ref", "referrer", "source", "src", "fbclid", "gclid", "mc_cid", "mc_eid",
    "trk", "trackingid", "gh_src", "lever-source",
}

_NOISE_BRACKET_RE = re.compile(
    r"\s*[\(\[\{]\s*(?:"
    r"remote|hybrid|on[\s-]?site|onsite|wfh|work\s+from\s+home|"
    r"full[\s-]?time|part[\s-]?time|contract|urgent|immediate(?:\s+joiner|\s+start)?|"
    r"hiring\s+(?:now|immediately)|pan[\s-]?india|anywhere|worldwide"
    r")\s*[\)\]\}]",
    re.IGNORECASE,
)
_NOISE_SUFFIX_RE = re.compile(
    r"\s*[\-|—/]\s*(?:remote|wfh|work\s+from\s+home|immediate\s+joiner|hiring\s+now)\s*$",
    re.IGNORECASE,
)
_COMPANY_SUFFIX_RE = re.compile(
    r"\b(?:private\s+limited|pvt\s+ltd|pvt|limited|ltd|incorporated|inc|corporation|corp|llc|llp|gmbh|plc|co)\s*$",
    re.IGNORECASE,
)
_TITLE_CONFLICT_LEVELS = (
    {"i", "1", "jr", "junior", "associate", "entry", "intern", "trainee", "apprentice"},
    {"ii", "2", "mid"},
    {"iii", "3", "iv", "4", "sr", "senior", "lead", "staff", "principal", "manager", "director", "head"},
)
_TITLE_CONFLICT_TRACKS = (
    {"frontend", "front"},
    {"backend", "back"},
    {"fullstack", "full"},
    {"ios"},
    {"android"},
    {"devops", "sre"},
    {"data", "analytics"},
    {"ml", "machine", "ai"},
    {"qa", "testing", "sdet"},
    {"security", "infosec"},
    {"design", "ux", "ui"},
)
_GENERIC_STOPWORDS = {"and", "or", "for", "the", "with", "in", "at", "of", "to", "a", "an", "on"}


def strip_html(raw_html: str) -> str:
    if not raw_html:
        return ""
    text = html.unescape(str(raw_html))
    text = re.sub(r"<(br|p|div|li|h[1-6]|tr)[^>]*>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _clean_single_line(val) -> str:
    """Normalizes scalar title/company/location strings cleanly without HTML leakage."""
    if val is None or isinstance(val, (dict, list)):
        return ""
    text = strip_html(str(val))
    return re.sub(r"\s+", " ", text).strip()


def _safe_int_or_none(val) -> int | None:
    if val is None or val == "" or isinstance(val, bool):
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(num) or num < 0:
        return None
    return int(round(num))


def canonicalize_url(url: str) -> str:
    """
    Produces a scheme-agnostic canonical URL string for duplicate detection by
    stripping 'www.', trailing slashes, fragments, and common tracking parameters
    while retaining identifying requisition params (e.g. gh_jid, jid, jobId).
    """
    if not auth.is_safe_http_url(url):
        return ""
    try:
        parts = urlsplit(url.strip())
        host = (parts.netloc or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = re.sub(r"/{2,}", "/", parts.path or "/").rstrip("/")
        filtered_params = [
            (k, v)
            for k, v in parse_qsl(parts.query, keep_blank_values=False)
            if k.lower() not in TRACKING_QUERY_PARAMS and not k.lower().startswith("utm_")
        ]
        filtered_params.sort()
        query = urlencode(filtered_params)
        base = f"{host}{path}" if path else host
        return f"{base}?{query}" if query else base
    except Exception:
        return ""


def normalize_title_for_dedup(title: str) -> str:
    """
    Normalizes punctuation and purely decorative work-mode/urgency tags while
    preserving level numerals, seniority tokens, and functional specializations.
    """
    text = _clean_single_line(title).lower()
    if not text:
        return ""
    text = _NOISE_BRACKET_RE.sub(" ", text)
    text = _NOISE_SUFFIX_RE.sub("", text)
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_company_for_dedup(company_name: str) -> str:
    """Normalizes company names and strips trailing legal entity suffixes when safe."""
    text = _clean_single_line(company_name).lower()
    if not text:
        return ""
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    while True:
        stripped = _COMPANY_SUFFIX_RE.sub("", text).strip()
        if not stripped or stripped == text:
            break
        text = stripped
    return text


def normalize_location_for_dedup(location: str) -> str:
    """Canonicalizes known city spellings and collapses redundant hierarchy noise."""
    text = _clean_single_line(location).lower()
    if not text or text in ("not specified", "n/a", "na", "unknown"):
        return "not specified"
    text = text.replace("bangalore", "bengaluru").replace("gurgaon", "gurugram")
    text = text.replace("bombay", "mumbai").replace("calcutta", "kolkata").replace("madras", "chennai")
    text = re.sub(r"[^a-z0-9\s]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    city_hits = []
    for city in database.INDIA_CITY_ALIASES:
        if city in ("india", "bangalore", "gurgaon"):
            continue
        if re.search(r"\b" + re.escape(city) + r"\b", text):
            canon_city = "delhi" if city in ("new delhi", "ncr") else city
            if canon_city not in city_hits:
                city_hits.append(canon_city)
    if city_hits:
        return " ".join(sorted(city_hits))
    return text


def are_titles_compatible_for_url_dedup(title_a: str, title_b: str) -> bool:
    """
    Guards URL-based deduplication so genuinely different vacancies sharing a generic
    careers portal URL (e.g. '/careers') are never merged incorrectly.
    """
    na = normalize_title_for_dedup(title_a)
    nb = normalize_title_for_dedup(title_b)
    if not na or not nb:
        return False
    if na == nb:
        return True

    wa = {w for w in na.split() if w not in _GENERIC_STOPWORDS}
    wb = {w for w in nb.split() if w not in _GENERIC_STOPWORDS}
    if not wa or not wb:
        return False

    # Reject if titles explicitly sit in distinct seniority/level groups
    for group_idx, group_a in enumerate(_TITLE_CONFLICT_LEVELS):
        if wa & group_a:
            other_levels = set().union(*(_TITLE_CONFLICT_LEVELS[:group_idx] + _TITLE_CONFLICT_LEVELS[group_idx + 1:]))
            if wb & other_levels and not (wb & group_a):
                return False

    # Reject if titles point to disjoint engineering/functional tracks
    a_tracks = {idx for idx, tr in enumerate(_TITLE_CONFLICT_TRACKS) if wa & tr}
    b_tracks = {idx for idx, tr in enumerate(_TITLE_CONFLICT_TRACKS) if wb & tr}
    if a_tracks and b_tracks and a_tracks != b_tracks:
        return False

    jaccard = len(wa & wb) / len(wa | wb)
    return jaccard >= 0.65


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


_GRAD_YEAR_PATTERNS = (
    re.compile(
        r"(?:class of|batch of|graduating(?:\s+in)?|graduates?(?:\s+of)?|pass[\s-]?out(?:\s+year|\s+batch)?|passing\s+year|eligible\s+batch(?:es)?)\s*[:\-]?\s*((?:202\d|203\d)(?:\s*(?:,|/|&|\bor\b|\band\b|-|to)\s*(?:202\d|203\d))*)",
        re.IGNORECASE,
    ),
    re.compile(
        r"((?:202\d|203\d)(?:\s*(?:,|/|&|\bor\b|\band\b)\s*(?:202\d|203\d))*)\s*(?:batch|graduates?|passing\s+out|pass[\s-]?outs?)\b",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:b\.?\s*tech|b\.?\s*e\.?|mca|m\.?\s*tech)[^.\n]{0,40}\b(202\d|203\d)\b",
        re.IGNORECASE,
    ),
)
_PREF_SKILLS_SPLIT_RE = re.compile(
    r"(?:(?:^|\n)\s*(?:preferred(?:\s+(?:skills|qualifications|requirements|experience))?|nice\s+to\s+have|good\s+to\s+have|bonus(?:\s+(?:skills|points))?|optional\s+skills)\s*[:\-]?|(?:[.;]\s+)(?:preferred(?:\s+(?:skills|qualifications|requirements|experience))?|nice\s+to\s+have|good\s+to\s+have|bonus(?:\s+(?:skills|points))?|optional\s+skills)\s*:)\s*(.+)",
    re.IGNORECASE | re.DOTALL,
)
_YEAR_TOKEN_RE = re.compile(r"\b(20[23]\d)\b")


def extract_graduation_years(title: str = "", description: str = "") -> list[int]:
    """
    Extracts explicit graduation / batch year requirements from listing text.
    Returns [] when unknown/unspecified so missing requirements are never fabricated.
    """
    text = f"{title or ''} \n {(description or '')[:4000]}"
    if "202" not in text and "203" not in text:
        return []
    found = set()
    for pat in _GRAD_YEAR_PATTERNS:
        for m in pat.finditer(text):
            for y_str in _YEAR_TOKEN_RE.findall(m.group(1)):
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

    desc_low = description.lower()
    if not any(k in desc_low for k in ("preferred", "nice to have", "good to have", "bonus", "optional skills")):
        return skills_list, []

    pref_match = _PREF_SKILLS_SPLIT_RE.search(description)
    if not pref_match:
        return skills_list, []

    split_idx = pref_match.start()
    req_section = description[:split_idx][:4000]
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

    # Explicit numeric fields passed directly from connector (safely coerced)
    s_min_val = _safe_int_or_none(stipend_min)
    s_max_val = _safe_int_or_none(stipend_max)
    if s_min_val is not None or s_max_val is not None:
        s_min = s_min_val if s_min_val is not None else s_max_val
        s_max = s_max_val if s_max_val is not None else s_min_val
        sal_min_val = _safe_int_or_none(salary_min)
        sal_max_val = _safe_int_or_none(salary_max)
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
            "salary_min": sal_min_val,
            "salary_max": sal_max_val,
            "currency": detected_currency,
            "compensation_period": period or "monthly",
            "compensation_text": text or f"{detected_currency} {range_txt} / month",
        }

    sal_min_val = _safe_int_or_none(salary_min)
    sal_max_val = _safe_int_or_none(salary_max)
    if sal_min_val is not None or sal_max_val is not None:
        a_min = sal_min_val if sal_min_val is not None else sal_max_val
        a_max = sal_max_val if sal_max_val is not None else sal_min_val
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


def normalize_deadline_date(val) -> str | None:
    """Parses explicit deadline dates cleanly to YYYY-MM-DD without inventing missing deadlines."""
    if val is None or val == "" or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        iso_dl = normalize_iso_datetime(val)
        return iso_dl[:10] if iso_dl else None
    raw = str(val).strip()
    if not raw:
        return None
    iso_dl = normalize_iso_datetime(raw)
    if iso_dl:
        return iso_dl[:10]
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(raw[:24], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def compute_dedup_key(title: str, company_name: str, location: str, employment_type: str) -> str:
    norm_title = normalize_title_for_dedup(title)
    norm_company = normalize_company_for_dedup(company_name)
    norm_loc = normalize_location_for_dedup(location)
    emp = (employment_type or "Unknown").strip()
    raw = f"{norm_title}|{norm_company}|{norm_loc}|{emp}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def normalize_and_validate_opportunity(raw: dict) -> tuple[dict | None, str | None]:
    """Normalizes and validates a raw source record into the unified Opportunity schema."""
    if not isinstance(raw, dict):
        return None, "Malformed record: expected JSON object"

    title = _clean_single_line(raw.get("title"))
    company = _clean_single_line(raw.get("company_name"))
    raw_ext = raw.get("external_id")
    external_id = "" if isinstance(raw_ext, (dict, list)) else str(raw_ext or "").strip()
    source_id = _clean_single_line(raw.get("source_id"))
    source_name = _clean_single_line(raw.get("source_name"))
    original_url = _clean_single_line(raw.get("original_listing_url"))
    app_url = _clean_single_line(raw.get("application_url")) or original_url
    career_url = _clean_single_line(raw.get("company_career_url"))

    if not title or not company or not external_id or not source_id:
        return None, "Missing required title, company, external_id, or source_id"
    if not auth.is_safe_http_url(original_url) or not auth.is_safe_http_url(app_url):
        return None, "Invalid or unsafe listing/application URL"
    if career_url and not auth.is_safe_http_url(career_url):
        career_url = ""

    description = strip_html(raw.get("description") if isinstance(raw.get("description"), str) else "")
    responsibilities_raw = raw.get("responsibilities") if isinstance(raw.get("responsibilities"), str) else ""
    responsibilities = strip_html(responsibilities_raw) or extract_responsibilities(description)

    raw_emp = _clean_single_line(raw.get("employment_type"))
    if not raw_emp and description:
        m_emp = re.search(
            r"(?:^|\n)\s*(?:employment\s+type|job\s+type|commitment)\s*[:\-]\s*([^\n.;]{2,45})",
            description[:1500],
            re.IGNORECASE,
        )
        if m_emp:
            raw_emp = m_emp.group(1).strip()

    emp_type, orig_emp = normalize_employment_type(raw_emp, title)
    loc, loc_country = normalize_location(_clean_single_line(raw.get("location")))
    work_mode, orig_mode, geo_elig = normalize_work_mode(_clean_single_line(raw.get("work_mode")), loc, description)
    if raw.get("geo_eligibility") and isinstance(raw.get("geo_eligibility"), str):
        geo_elig = _clean_single_line(raw.get("geo_eligibility"))

    tags = [str(t).strip() for t in (raw.get("tags") or []) if isinstance(t, (str, int, float))] if isinstance(raw.get("tags"), list) else []
    domain = raw.get("domain") if raw.get("domain") in VALID_DOMAINS else classify_domain(title, tags, description)

    explicit_skills = raw.get("required_skills") if isinstance(raw.get("required_skills"), list) else []
    extracted_skills = parser_engine.extract_skills(f"{title} {' '.join(tags)} {description[:3000]}")
    skills = sorted(set([str(s).lower().strip() for s in explicit_skills if isinstance(s, str) and s.strip()] + extracted_skills))
    graduation_years = extract_graduation_years(title, description)

    comp = normalize_compensation(
        raw_text=_clean_single_line(raw.get("compensation_text")),
        stipend_min=raw.get("stipend_min"),
        stipend_max=raw.get("stipend_max"),
        salary_min=raw.get("salary_min"),
        salary_max=raw.get("salary_max"),
        currency=_clean_single_line(raw.get("currency")),
        period=_clean_single_line(raw.get("compensation_period")),
    )

    exp_label, exp_min, exp_max = normalize_experience(_clean_single_line(raw.get("experience_required")), title, description)

    posted_at = normalize_iso_datetime(raw.get("posted_at"))
    deadline = normalize_deadline_date(raw.get("deadline"))

    raw_status = _clean_single_line(raw.get("status")).lower()
    is_closed = bool(raw.get("is_closed")) or raw_status in ("closed", "filled", "inactive", "archived", "withdrawn")

    norm_title = normalize_title_for_dedup(title) or re.sub(r"\s+", " ", title.lower()).strip()
    dedup_key = compute_dedup_key(title, company, loc, emp_type)
    canon_list_url = canonicalize_url(original_url)
    canon_app_url = canonicalize_url(app_url)

    return {
        "external_id": external_id[:200],
        "dedup_key": dedup_key,
        "canonical_listing_url": canon_list_url[:1000],
        "canonical_application_url": canon_app_url[:1000],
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
        "graduation_years": graduation_years,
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
        "is_closed": is_closed,
    }, None


def _merge_provenance_entry(also_list: list, item: dict, verified_at: str) -> list:
    updated = []
    matched = False
    item_can_list = item.get("canonical_listing_url") or canonicalize_url(item.get("original_listing_url") or "")
    for entry in (also_list or []):
        if not isinstance(entry, dict):
            continue
        entry_copy = dict(entry)
        entry_can_url = canonicalize_url(entry_copy.get("original_listing_url") or "")
        if entry_copy.get("source_id") == item["source_id"] and (
            entry_can_url == item_can_list or entry_copy.get("external_id") == item["external_id"]
        ):
            entry_copy["source_name"] = item["source_name"]
            entry_copy["external_id"] = item["external_id"]
            entry_copy["original_listing_url"] = item["original_listing_url"]
            entry_copy["application_url"] = item["application_url"]
            entry_copy["last_verified_at"] = verified_at
            matched = True
        updated.append(entry_copy)
    if not matched:
        updated.append({
            "source_id": item["source_id"],
            "source_name": item["source_name"],
            "external_id": item["external_id"],
            "original_listing_url": item["original_listing_url"],
            "application_url": item["application_url"],
            "last_verified_at": verified_at,
        })
    return updated


def _enrich_missing_fields(existing: dict, item: dict) -> dict:
    """Fills strictly missing/unknown fields from a duplicate without erasing primary verified values."""
    exp_min = existing["experience_min_years"]
    exp_max = existing["experience_max_years"]
    exp_req = existing["experience_required"]
    if (not exp_req or exp_req == "Not specified") and item["experience_required"] != "Not specified":
        exp_req = item["experience_required"]
        exp_min = item["experience_min_years"]
        exp_max = item["experience_max_years"]

    use_item_comp = (
        existing["compensation_period"] == "unknown"
        and existing["stipend_min"] is None
        and existing["salary_min"] is None
        and item["compensation_period"] != "unknown"
    )
    return {
        "description": existing["description"] or item["description"],
        "responsibilities": existing["responsibilities"] or item["responsibilities"],
        "employment_type": item["employment_type"] if existing["employment_type"] == "Unknown" and item["employment_type"] != "Unknown" else existing["employment_type"],
        "work_mode": item["work_mode"] if existing["work_mode"] == "Not specified" and item["work_mode"] != "Not specified" else existing["work_mode"],
        "geo_eligibility": existing["geo_eligibility"] or item["geo_eligibility"],
        "domain": item["domain"] if existing["domain"] == "Other" and item["domain"] != "Other" else existing["domain"],
        "experience_required": exp_req,
        "experience_min_years": exp_min,
        "experience_max_years": exp_max,
        "deadline": existing["deadline"] or item["deadline"],
        "company_logo": existing["company_logo"] or item["company_logo"],
        "company_career_url": existing["company_career_url"] or item["company_career_url"],
        "stipend_min": item["stipend_min"] if use_item_comp else existing["stipend_min"],
        "stipend_max": item["stipend_max"] if use_item_comp else existing["stipend_max"],
        "salary_min": item["salary_min"] if use_item_comp else existing["salary_min"],
        "salary_max": item["salary_max"] if use_item_comp else existing["salary_max"],
        "currency": item["currency"] if use_item_comp else existing["currency"],
        "compensation_period": item["compensation_period"] if use_item_comp else existing["compensation_period"],
        "compensation_text": item["compensation_text"] if use_item_comp else existing["compensation_text"],
    }


def upsert_source_batch(
    source_id: str,
    raw_records: list,
    mark_missing_inactive: bool = False,
    complete_snapshot: bool = False,
) -> dict:
    """
    Validates, deduplicates, merges cross-source provenance, handles reposts,
    and persists normalized records cleanly in a transaction.
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today_str = now_iso[:10]

    fetched = len(raw_records) if isinstance(raw_records, list) else 0
    inserted = 0
    updated = 0
    rejected = 0
    seen_external_ids = set()

    conn = database.get_db()
    cursor = conn.cursor()

    try:
        for raw in (raw_records or []):
            item, err = normalize_and_validate_opportunity(raw)
            if err or not item:
                rejected += 1
                continue

            seen_external_ids.add(item["external_id"])
            is_expired = bool(item["deadline"] and item["deadline"] < today_str)
            if item["is_closed"]:
                is_active = 0
                lifecycle_status = "closed"
                verif_status = "closed"
            elif is_expired:
                is_active = 0
                lifecycle_status = "expired"
                verif_status = "expired"
            else:
                is_active = 1
                lifecycle_status = "active"
                verif_status = "verified"

            # 1. Exact platform + external_id match
            cursor.execute(
                "SELECT * FROM opportunities WHERE source_id = ? AND external_id = ?",
                (item["source_id"], item["external_id"]),
            )
            existing_same = cursor.fetchone()

            if existing_same:
                prev_row = dict(existing_same)
                was_inactive = (prev_row.get("is_active") == 0) or (prev_row.get("lifecycle_status") in ("expired", "closed"))
                is_repost = bool(was_inactive and is_active == 1)
                try:
                    prev_skills = json.loads(prev_row.get("required_skills") or "[]")
                except Exception:
                    prev_skills = []
                try:
                    prev_grad = json.loads(prev_row.get("graduation_years") or "[]")
                except Exception:
                    prev_grad = []
                merged_skills = sorted(set(prev_skills).union(set(item["required_skills"])))
                merged_grad = sorted(set(prev_grad).union(set(item["graduation_years"])))

                cursor.execute("""
                    UPDATE opportunities SET
                        dedup_key = ?, canonical_listing_url = ?, canonical_application_url = ?,
                        title = ?, normalized_title = ?, company_name = ?,
                        company_logo = COALESCE(NULLIF(?, ''), company_logo),
                        description = ?, responsibilities = ?,
                        employment_type = ?, original_employment_type = ?,
                        work_mode = ?, original_work_mode = ?,
                        location = ?, location_country = ?, geo_eligibility = ?,
                        domain = ?, required_skills = ?, graduation_years = ?,
                        stipend_min = ?, stipend_max = ?, salary_min = ?, salary_max = ?,
                        currency = ?, compensation_period = ?, compensation_text = ?,
                        experience_required = ?, experience_min_years = ?, experience_max_years = ?,
                        original_listing_url = ?, application_url = ?,
                        company_career_url = COALESCE(NULLIF(?, ''), company_career_url),
                        posted_at = COALESCE(?, posted_at), deadline = ?,
                        last_verified_at = ?, last_synced_at = ?,
                        missed_sync_count = 0, verification_failure_count = 0,
                        repost_count = COALESCE(repost_count, 0) + ?,
                        last_reposted_at = CASE WHEN ? THEN ? ELSE last_reposted_at END,
                        is_active = ?, lifecycle_status = ?, verification_status = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (
                    item["dedup_key"], item["canonical_listing_url"], item["canonical_application_url"],
                    item["title"], item["normalized_title"], item["company_name"],
                    item["company_logo"],
                    item["description"], item["responsibilities"],
                    item["employment_type"], item["original_employment_type"],
                    item["work_mode"], item["original_work_mode"],
                    item["location"], item["location_country"], item["geo_eligibility"],
                    item["domain"], json.dumps(merged_skills), json.dumps(merged_grad),
                    item["stipend_min"], item["stipend_max"], item["salary_min"], item["salary_max"],
                    item["currency"], item["compensation_period"], item["compensation_text"],
                    item["experience_required"], item["experience_min_years"], item["experience_max_years"],
                    item["original_listing_url"], item["application_url"],
                    item["company_career_url"],
                    item["posted_at"], item["deadline"],
                    now_iso, now_iso,
                    1 if is_repost else 0,
                    1 if is_repost else 0, now_iso,
                    is_active, lifecycle_status, verif_status,
                    prev_row["id"],
                ))
                updated += 1
                continue

            # 2. Canonical URL duplicate lookup (listing URL or application URL, with role/company compatibility guard)
            url_candidates = cursor.execute(
                """
                SELECT * FROM opportunities
                WHERE (canonical_application_url != '' AND (canonical_application_url = ? OR canonical_application_url = ?))
                   OR (canonical_listing_url != '' AND (canonical_listing_url = ? OR canonical_listing_url = ?))
                   OR original_listing_url = ? OR application_url = ?
                """,
                (
                    item["canonical_application_url"], item["canonical_listing_url"],
                    item["canonical_listing_url"], item["canonical_application_url"],
                    item["original_listing_url"], item["application_url"],
                ),
            ).fetchall()

            url_match = None
            item_comp_norm = normalize_company_for_dedup(item["company_name"])
            for cand_row in url_candidates:
                cand = dict(cand_row)
                cand_comp_norm = normalize_company_for_dedup(cand.get("company_name") or "")
                same_company = (
                    cand_comp_norm == item_comp_norm
                    or (len(min(cand_comp_norm, item_comp_norm)) >= 4 and (cand_comp_norm in item_comp_norm or item_comp_norm in cand_comp_norm))
                )
                if same_company and are_titles_compatible_for_url_dedup(cand.get("title") or "", item["title"]):
                    url_match = cand
                    break

            # 3. Cross-source canonical dedup_key lookup (or same-source closed/expired repost)
            dup_target = url_match
            if dup_target is None:
                dk_candidates = cursor.execute(
                    "SELECT * FROM opportunities WHERE dedup_key = ?",
                    (item["dedup_key"],),
                ).fetchall()
                for cand_row in dk_candidates:
                    cand = dict(cand_row)
                    if cand["source_id"] != item["source_id"]:
                        dup_target = cand
                        break
                    # Same source & same dedup_key: only treat as repost when prior row was expired/closed
                    if cand.get("is_active") == 0 or cand.get("lifecycle_status") in ("expired", "closed"):
                        dup_target = cand
                        break

            if dup_target is not None:
                try:
                    also_list = json.loads(dup_target.get("also_seen_on") or "[]")
                except Exception:
                    also_list = []
                if dup_target["source_id"] != item["source_id"]:
                    also_list = _merge_provenance_entry(also_list, item, now_iso)

                try:
                    existing_skills = json.loads(dup_target.get("required_skills") or "[]")
                except Exception:
                    existing_skills = []
                try:
                    existing_grad = json.loads(dup_target.get("graduation_years") or "[]")
                except Exception:
                    existing_grad = []
                merged_skills = sorted(set(existing_skills).union(set(item["required_skills"])))
                merged_grad = sorted(set(existing_grad).union(set(item["graduation_years"])))

                was_inactive = (dup_target.get("is_active") == 0) or (dup_target.get("lifecycle_status") in ("expired", "closed"))
                is_repost = bool(was_inactive and is_active == 1)
                enriched = _enrich_missing_fields(dup_target, item)

                new_ext_id = item["external_id"] if (is_repost and dup_target["source_id"] == item["source_id"]) else dup_target["external_id"]
                new_orig_url = item["original_listing_url"] if (is_repost and dup_target["source_id"] == item["source_id"]) else dup_target["original_listing_url"]
                new_app_url = item["application_url"] if (is_repost and dup_target["source_id"] == item["source_id"]) else dup_target["application_url"]
                new_can_list = item["canonical_listing_url"] if (is_repost and dup_target["source_id"] == item["source_id"]) else (dup_target.get("canonical_listing_url") or canonicalize_url(new_orig_url))
                new_can_app = item["canonical_application_url"] if (is_repost and dup_target["source_id"] == item["source_id"]) else (dup_target.get("canonical_application_url") or canonicalize_url(new_app_url))

                final_active = is_active if (dup_target["source_id"] == item["source_id"] or is_repost or is_active == 1) else dup_target["is_active"]
                final_lifecycle = lifecycle_status if (dup_target["source_id"] == item["source_id"] or is_repost or is_active == 1) else dup_target.get("lifecycle_status", "active")
                final_verif = verif_status if (dup_target["source_id"] == item["source_id"] or is_repost or is_active == 1) else dup_target.get("verification_status", "verified")

                cursor.execute("""
                    UPDATE opportunities SET
                        external_id = ?, original_listing_url = ?, application_url = ?,
                        canonical_listing_url = ?, canonical_application_url = ?,
                        also_seen_on = ?, required_skills = ?, graduation_years = ?,
                        description = ?, responsibilities = ?, employment_type = ?, work_mode = ?,
                        geo_eligibility = ?, domain = ?,
                        experience_required = ?, experience_min_years = ?, experience_max_years = ?,
                        stipend_min = ?, stipend_max = ?, salary_min = ?, salary_max = ?,
                        currency = ?, compensation_period = ?, compensation_text = ?,
                        company_logo = ?, company_career_url = ?,
                        posted_at = COALESCE(?, posted_at),
                        deadline = COALESCE(?, deadline),
                        last_verified_at = ?, last_synced_at = ?,
                        missed_sync_count = 0, verification_failure_count = 0,
                        repost_count = COALESCE(repost_count, 0) + ?,
                        last_reposted_at = CASE WHEN ? THEN ? ELSE last_reposted_at END,
                        is_active = ?, lifecycle_status = ?, verification_status = ?,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE id = ?
                """, (
                    new_ext_id, new_orig_url, new_app_url, new_can_list, new_can_app,
                    json.dumps(also_list), json.dumps(merged_skills), json.dumps(merged_grad),
                    enriched["description"], enriched["responsibilities"], enriched["employment_type"], enriched["work_mode"],
                    enriched["geo_eligibility"], enriched["domain"],
                    enriched["experience_required"], enriched["experience_min_years"], enriched["experience_max_years"],
                    enriched["stipend_min"], enriched["stipend_max"], enriched["salary_min"], enriched["salary_max"],
                    enriched["currency"], enriched["compensation_period"], enriched["compensation_text"],
                    enriched["company_logo"], enriched["company_career_url"],
                    item["posted_at"], item["deadline"] if is_repost else enriched["deadline"],
                    now_iso, now_iso,
                    1 if is_repost else 0,
                    1 if is_repost else 0, now_iso,
                    final_active, final_lifecycle, final_verif,
                    dup_target["id"],
                ))
                updated += 1
                continue

            # 4. Insert new distinct opportunity record
            cursor.execute("""
                INSERT INTO opportunities (
                    external_id, dedup_key, canonical_listing_url, canonical_application_url,
                    title, normalized_title, company_name, company_logo,
                    description, responsibilities, employment_type, original_employment_type,
                    work_mode, original_work_mode, location, location_country, geo_eligibility,
                    domain, required_skills, graduation_years,
                    stipend_min, stipend_max, salary_min, salary_max,
                    currency, compensation_period, compensation_text,
                    experience_required, experience_min_years, experience_max_years,
                    source_id, source_name, source_logo, original_listing_url,
                    application_url, company_career_url, also_seen_on,
                    posted_at, deadline, first_seen_at, last_verified_at, last_synced_at,
                    missed_sync_count, verification_failure_count, repost_count,
                    is_active, lifecycle_status, verification_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 0, 0, ?, ?, ?)
            """, (
                item["external_id"], item["dedup_key"], item["canonical_listing_url"], item["canonical_application_url"],
                item["title"], item["normalized_title"], item["company_name"], item["company_logo"],
                item["description"], item["responsibilities"], item["employment_type"], item["original_employment_type"],
                item["work_mode"], item["original_work_mode"], item["location"], item["location_country"], item["geo_eligibility"],
                item["domain"], json.dumps(item["required_skills"]), json.dumps(item["graduation_years"]),
                item["stipend_min"], item["stipend_max"], item["salary_min"], item["salary_max"],
                item["currency"], item["compensation_period"], item["compensation_text"],
                item["experience_required"], item["experience_min_years"], item["experience_max_years"],
                item["source_id"], item["source_name"], item["source_logo"], item["original_listing_url"],
                item["application_url"], item["company_career_url"], "[]",
                item["posted_at"], item["deadline"], now_iso, now_iso, now_iso,
                is_active, lifecycle_status, verif_status,
            ))
            inserted += 1

        # Reliable closure detection ONLY on authoritative untruncated snapshot success
        if (mark_missing_inactive or complete_snapshot) and seen_external_ids:
            placeholders = ", ".join(["?"] * len(seen_external_ids))
            if mark_missing_inactive:
                cursor.execute(f"""
                    UPDATE opportunities
                    SET is_active = 0, lifecycle_status = 'closed', verification_status = 'closed',
                        missed_sync_count = COALESCE(missed_sync_count, 0) + 1, updated_at = CURRENT_TIMESTAMP
                    WHERE source_id = ? AND is_active = 1 AND external_id NOT IN ({placeholders})
                """, [source_id] + list(seen_external_ids))
            else:
                cursor.execute(f"""
                    UPDATE opportunities
                    SET missed_sync_count = COALESCE(missed_sync_count, 0) + 1,
                        lifecycle_status = CASE WHEN COALESCE(missed_sync_count, 0) + 1 >= 2 THEN 'closed' ELSE 'unverified' END,
                        verification_status = CASE WHEN COALESCE(missed_sync_count, 0) + 1 >= 2 THEN 'closed' ELSE 'unverified' END,
                        is_active = CASE WHEN COALESCE(missed_sync_count, 0) + 1 >= 2 THEN 0 ELSE 1 END,
                        updated_at = CURRENT_TIMESTAMP
                    WHERE source_id = ? AND is_active = 1 AND external_id NOT IN ({placeholders})
                """, [source_id] + list(seen_external_ids))

        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()

    return {
        "fetched": fetched,
        "new": inserted,
        "updated": updated,
        "rejected": rejected,
    }


def record_source_verification_failure(source_id: str, reason: str = ""):
    """
    Records a transient upstream connector failure without closing valid listings.
    Only unverified or repeatedly failing active records transition to 'failed_verification'.
    """
    now = datetime.now(timezone.utc)
    reverify_cutoff = (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = database.get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE opportunities
        SET verification_failure_count = COALESCE(verification_failure_count, 0) + 1,
            lifecycle_status = CASE
                WHEN last_verified_at IS NULL OR last_verified_at < ? OR COALESCE(verification_failure_count, 0) + 1 >= 2
                THEN 'failed_verification'
                ELSE lifecycle_status
            END,
            verification_status = CASE
                WHEN last_verified_at IS NULL OR last_verified_at < ? OR COALESCE(verification_failure_count, 0) + 1 >= 2
                THEN 'failed_verification'
                ELSE verification_status
            END,
            updated_at = CURRENT_TIMESTAMP
        WHERE source_id = ? AND is_active = 1
    """, (reverify_cutoff, reverify_cutoff, source_id))
    conn.commit()
    conn.close()


def refresh_freshness_and_expirations():
    """Marks past-deadline records expired and unverified older records stale/unverified."""
    now = datetime.now(timezone.utc)
    today_str = now.strftime("%Y-%m-%d")
    stale_cutoff = (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

    conn = database.get_db()
    cursor = conn.cursor()
    cursor.execute("""
        UPDATE opportunities
        SET is_active = 0, lifecycle_status = 'expired', verification_status = 'expired',
            updated_at = CURRENT_TIMESTAMP
        WHERE is_active = 1 AND deadline IS NOT NULL AND deadline != '' AND deadline < ?
    """, (today_str,))
    cursor.execute("""
        UPDATE opportunities
        SET lifecycle_status = 'unverified', verification_status = 'stale',
            updated_at = CURRENT_TIMESTAMP
        WHERE is_active = 1
          AND lifecycle_status NOT IN ('failed_verification', 'closed', 'expired')
          AND (last_verified_at IS NULL OR last_verified_at < ?)
    """, (stale_cutoff,))
    conn.commit()
    conn.close()
