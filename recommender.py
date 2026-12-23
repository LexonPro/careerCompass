from datetime import datetime, timezone
import re

import database
import opportunity_aggregator


ROLE_TO_DOMAINS = {
    "Data Engineer": ["Data Analytics", "Software Engineering", "Cloud Computing"],
    "Full Stack Developer": ["Full Stack Development", "Frontend Development", "Backend Development", "Software Engineering"],
    "Software Development Engineer (SDE)": ["Software Engineering", "Backend Development"],
    "Data Scientist": ["Data Science", "Data Analytics", "Machine Learning"],
    "AI/ML Engineer": ["Machine Learning", "Artificial Intelligence", "Data Science", "Research"],
    "DevOps Engineer": ["DevOps", "Cloud Computing", "Software Engineering"],
}

ROLE_SYNONYMS = {
    "data engineer": ("data engineer", "etl engineer", "analytics engineer", "data pipeline engineer", "big data engineer"),
    "full stack developer": ("full stack", "fullstack", "full-stack", "mean stack", "mern stack"),
    "software development engineer (sde)": ("software development engineer", "sde", "software engineer", "software developer", "swe", "application developer"),
    "data scientist": ("data scientist", "data science", "applied scientist", "decision scientist"),
    "ai/ml engineer": ("ai/ml", "ai engineer", "ml engineer", "machine learning engineer", "deep learning engineer", "nlp engineer", "llm engineer", "generative ai engineer"),
    "devops engineer": ("devops", "site reliability", "sre", "platform engineer", "infrastructure engineer", "cloudops"),
}

GENERIC_ROLE_TOKENS = {
    "engineer", "developer", "intern", "internship", "associate", "junior", "jr",
    "senior", "sr", "staff", "principal", "lead", "manager", "management",
    "specialist", "consultant", "trainee", "fellow", "program", "apprentice",
    "graduate", "grad", "software", "engineering", "development", "systems",
    "services", "i", "ii", "iii", "iv",
}

INCOMPATIBLE_SPECIALIZATIONS = {
    "backend": {"frontend", "ui", "ux", "sales", "marketing", "hr"},
    "frontend": {"backend", "devops", "embedded", "firmware", "sales", "hr"},
    "devops": {"sales", "marketing", "ui", "ux", "hr", "finance"},
    "data": {"sales", "marketing", "mechanical", "civil", "electrical", "hr"},
}

REGION_MARKERS = {
    "usa": ("united states", "u.s.", "usa", "us only", "north america", "california", "new york", "san francisco", "seattle", "austin", "boston"),
    "europe": ("europe", "eu only", "emea", "germany", "poland", "france", "uk", "united kingdom", "london", "berlin", "munich", "netherlands"),
    "canada": ("canada", "toronto", "vancouver", "montreal"),
    "australia": ("australia", "sydney", "melbourne"),
    "latam": ("latam", "latin america", "brazil", "mexico"),
}

WORLDWIDE_MARKERS = ("worldwide", "anywhere", "global", "everywhere", "all countries")
SENIOR_TITLE_RE = re.compile(r"\b(?:senior|sr\.?|staff|principal|director|vp|head\s+of|engineering\s+manager|lead)\b", re.IGNORECASE)


def _normalize_text(text: str) -> str:
    cleaned = re.sub(r"[^a-z0-9\s]", " ", (text or "").lower())
    return re.sub(r"\s+", " ", cleaned).strip()


def _candidate_experience_years(profile: dict) -> float:
    raw_yrs = profile.get("experience_years")
    try:
        yrs = float(raw_yrs) if raw_yrs is not None and raw_yrs != "" else 0.0
    except (TypeError, ValueError):
        yrs = 0.0
    if yrs > 0:
        return yrs

    level_defaults = {
        "fresher": 0.0,
        "0-1 years": 0.5,
        "1-2 years": 1.5,
        "2-3 years": 2.5,
        "3+ years": 4.0,
    }
    return level_defaults.get((profile.get("experience_level") or "Fresher").strip().lower(), 0.0)


def _location_matches_token(opp_loc_text: str, opp_country: str, pref_token: str) -> bool:
    """Checks whether an opportunity location matches a single user location preference."""
    pref = pref_token.strip().lower()
    loc = opp_loc_text.lower()
    country = opp_country.lower()

    if pref == "india":
        return country == "india" or "india" in loc or any(a in loc for a in database.INDIA_CITY_ALIASES)
    if pref in ("delhi ncr", "delhi"):
        return any(a in loc for a in database.DELHI_NCR_ALIASES)
    if pref == "bengaluru":
        return "bengaluru" in loc or "bangalore" in loc
    if pref == "gurugram":
        return "gurugram" in loc or "gurgaon" in loc
    if pref in WORLDWIDE_MARKERS:
        return any(m in loc for m in WORLDWIDE_MARKERS) or country == "global"
    return bool(re.search(r"\b" + re.escape(pref) + r"\b", loc)) or pref == country


def _detect_opp_region(loc_text: str, country: str) -> str:
    """Returns canonical region key when location clearly targets a specific non-India geography."""
    combined = f"{loc_text} {country}".lower()
    if country.lower() == "india" or "india" in combined or any(c in combined for c in database.INDIA_CITY_ALIASES if c != "india"):
        return "india"
    for region, markers in REGION_MARKERS.items():
        if any(re.search(r"\b" + re.escape(m) + r"\b", combined) for m in markers):
            return region
    if any(w in combined for w in WORLDWIDE_MARKERS) or country.lower() == "global":
        return "global"
    return ""


def _check_location_eligibility(opp: dict, pref_locations: list[str], pref_work_modes: set[str], unverified_notes: list[str]) -> tuple[bool, list[str], bool]:
    """
    Validates location and remote geo-eligibility without assuming every Remote job is global.
    Returns (is_eligible, rejection_reasons, matched_location_preference).
    """
    if not pref_locations:
        return True, [], False

    opp_mode = (opp.get("work_mode") or "Not specified").strip()
    opp_loc = (opp.get("location") or "Not specified").strip()
    opp_country = (opp.get("location_country") or "").strip()
    geo_elig = (opp.get("geo_eligibility") or "").strip()
    combined_loc = f"{opp_loc} {geo_elig}".strip()

    pref_lows = [p.lower().strip() for p in pref_locations if p.strip()]
    wants_remote = "remote" in pref_lows
    geo_prefs = [p for p in pref_lows if p not in ("remote", *WORLDWIDE_MARKERS)]

    if opp_mode.lower() == "remote":
        # Check worldwide/global grant first
        if any(w in combined_loc.lower() for w in WORLDWIDE_MARKERS) or opp_country.lower() == "global":
            return True, [], True

        # Exact geographic preference match (e.g., geo="India" and candidate wants "India")
        if geo_prefs and any(_location_matches_token(combined_loc, opp_country, g) for g in geo_prefs):
            return True, [], True

        # Detect explicit restrictive region excluding candidate's geography
        opp_region = _detect_opp_region(combined_loc, opp_country)
        cand_in_india = any(g in ("india", *database.INDIA_CITY_ALIASES) for g in geo_prefs)
        if geo_prefs and opp_region and opp_region != "global":
            if (cand_in_india and opp_region != "india") or (not cand_in_india and not any(_location_matches_token(combined_loc, opp_country, g) for g in geo_prefs)):
                restrict_label = geo_elig or opp_loc
                return False, [f"Remote geographic restriction ({restrict_label}) excludes preferred locations ({', '.join(pref_locations)})"], False

        # No explicit geo restriction stated
        unverified_notes.append("Remote geographic eligibility not specified by listing")
        return True, [], bool(wants_remote or "remote" in pref_work_modes)

    # Non-remote (On-site / Hybrid / Not specified)
    if opp_loc.lower() in ("not specified", "") and not opp_country:
        unverified_notes.append("Work location not specified by listing")
        return True, [], False

    if geo_prefs:
        if any(_location_matches_token(combined_loc, opp_country, g) for g in geo_prefs):
            return True, [], True
        return False, [f"Location '{opp_loc}' does not match preferred locations ({', '.join(pref_locations)})"], False

    # Candidate only specified "Remote" in preferred_locations against explicitly On-site job
    if wants_remote and opp_mode.lower() == "on-site":
        return False, ["On-site opportunity does not match Remote location preference"], False

    return True, [], False


def evaluate_eligibility(opp: dict, profile: dict, today_str: str = None) -> dict:
    """
    Performs hard eligibility checks BEFORE ranking, cleanly separating:
    - 'eligible': known requirements checked and satisfied
    - 'eligible_unverified': no known conflict, though some requirements are unspecified
    - 'ineligible': known mandatory requirement excludes candidate
    """
    today_str = today_str or datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rejections = []
    unverified_notes = []
    matched_prefs = {"employment_type": False, "work_mode": False, "location": False, "experience": False}

    # 1. Active status, lifecycle & deadline check
    verif_status = (opp.get("verification_status") or "").lower()
    lifecycle_status = (opp.get("lifecycle_status") or "").lower()
    if (
        not opp.get("is_active", True)
        or verif_status in ("expired", "closed")
        or lifecycle_status in ("expired", "closed")
    ):
        rejections.append("Opportunity is inactive, closed, or expired")
    if lifecycle_status == "failed_verification" or verif_status == "failed_verification":
        unverified_notes.append("Upstream source temporarily failed re-verification; confirm listing is still open")
    elif lifecycle_status == "unverified" or verif_status in ("stale", "unverified"):
        unverified_notes.append("Listing has not been re-verified recently; confirm open status before applying")
    deadline = (opp.get("deadline") or "").strip()[:10]
    if deadline and deadline < today_str:
        rejections.append(f"Application deadline passed ({deadline})")

    # 2. Graduation-year eligibility check (use populated DB field, else fast fallback extract)
    if opp.get("graduation_years") and isinstance(opp.get("graduation_years"), list):
        req_grad_years = sorted({int(y) for y in opp["graduation_years"] if str(y).isdigit()})
    else:
        req_grad_years = opportunity_aggregator.extract_graduation_years(
            opp.get("title") or "", opp.get("description") or ""
        )
    cand_grad_raw = profile.get("graduation_year")
    cand_grad = int(cand_grad_raw) if cand_grad_raw not in (None, "") else None
    if req_grad_years:
        if cand_grad is not None:
            if cand_grad not in req_grad_years:
                rejections.append(
                    f"Requires graduation year {', '.join(map(str, req_grad_years))}; profile specifies {cand_grad}"
                )
        else:
            unverified_notes.append(
                f"Listing targets graduation batch {', '.join(map(str, req_grad_years))}; graduation year not set in profile"
            )
    else:
        unverified_notes.append("Graduation year requirement not specified by listing")

    # 3. Employment type preference check
    pref_emps = [str(e).strip() for e in (profile.get("preferred_employment_types") or []) if str(e).strip()]
    pref_emp_set = {e.lower() for e in pref_emps}
    opp_emp = (opp.get("employment_type") or "Unknown").strip()
    opp_emp_low = opp_emp.lower()
    if pref_emp_set:
        if opp_emp_low in ("unknown", "not specified", ""):
            unverified_notes.append("Employment type not specified by listing")
        elif opp_emp_low not in pref_emp_set:
            rejections.append(f"Employment type '{opp_emp}' does not match preference ({', '.join(pref_emps)})")
        else:
            matched_prefs["employment_type"] = True

    # 4. Work mode preference check
    pref_modes = [str(m).strip() for m in (profile.get("preferred_work_modes") or []) if str(m).strip()]
    pref_mode_set = {m.lower() for m in pref_modes}
    opp_mode = (opp.get("work_mode") or "Not specified").strip()
    opp_mode_low = opp_mode.lower()
    if pref_mode_set:
        if opp_mode_low in ("not specified", ""):
            unverified_notes.append("Work arrangement not specified by listing")
        elif opp_mode_low not in pref_mode_set:
            rejections.append(f"Work mode '{opp_mode}' does not match preference ({', '.join(pref_modes)})")
        else:
            matched_prefs["work_mode"] = True

    # 5. Required experience check
    cand_exp = _candidate_experience_years(profile)
    exp_label = (opp.get("experience_required") or "Not specified").strip()
    exp_min = opp.get("experience_min_years")
    exp_max = opp.get("experience_max_years")
    if exp_label == "Not specified" and exp_min is None and opp.get("description"):
        exp_label, exp_min, exp_max = opportunity_aggregator.normalize_experience(
            "", opp.get("title") or "", opp.get("description") or ""
        )

    if exp_min is not None:
        if cand_exp < float(exp_min):
            rejections.append(
                f"Requires {exp_label} ({float(exp_min):g}+ yrs experience); profile specifies {cand_exp:g} yrs"
            )
        elif exp_max is not None and float(exp_max) <= 1.0 and cand_exp >= 3.0 and opp_emp_low in ("internship", "apprenticeship"):
            rejections.append(
                f"Entry-level {opp_emp} capped at {float(exp_max):g} yr; profile specifies {cand_exp:g} yrs"
            )
        else:
            matched_prefs["experience"] = True
    elif exp_label == "3+ years" and cand_exp < 3.0:
        rejections.append(f"Requires 3+ years of experience; profile specifies {cand_exp:g} yrs")
    elif exp_label == "Not specified":
        if cand_exp < 1.5 and SENIOR_TITLE_RE.search(opp.get("title") or ""):
            rejections.append("Title indicates senior/leadership level incompatible with <=1 year experience")
        else:
            unverified_notes.append("Experience requirement not specified by listing")
    else:
        matched_prefs["experience"] = True

    # 6. Location & Remote geography check
    pref_locs = [str(l).strip() for l in (profile.get("preferred_locations") or []) if str(l).strip()]
    loc_ok, loc_rejects, loc_matched = _check_location_eligibility(opp, pref_locs, pref_mode_set, unverified_notes)
    if not loc_ok:
        rejections.extend(loc_rejects)
    matched_prefs["location"] = loc_matched

    if rejections:
        return {
            "is_eligible": False,
            "eligibility_status": "ineligible",
            "rejection_reasons": rejections,
            "eligibility_notes": rejections,
            "matched_prefs": matched_prefs,
            "required_graduation_years": req_grad_years,
        }

    status = "eligible_unverified" if unverified_notes else "eligible"
    notes = unverified_notes if unverified_notes else ["Meets verified eligibility criteria"]
    return {
        "is_eligible": True,
        "eligibility_status": status,
        "rejection_reasons": [],
        "eligibility_notes": notes,
        "matched_prefs": matched_prefs,
        "required_graduation_years": req_grad_years,
    }


ENGINEERING_FUNCTIONS = {"engineer", "developer", "sde", "swe"}
SCIENTIST_FUNCTIONS = {"scientist", "researcher"}
ANALYST_FUNCTIONS = {"analyst", "analytics"}


def _role_function_group(words: set[str]) -> str:
    if words & ENGINEERING_FUNCTIONS:
        return "eng"
    if words & SCIENTIST_FUNCTIONS:
        return "sci"
    if words & ANALYST_FUNCTIONS:
        return "ana"
    return "other"


def _score_role_match(pref_roles: list[str], title: str, domain: str) -> tuple[float, str, str]:
    """
    Computes role similarity without rewarding isolated generic title words like 'engineer'.
    Distinguishes strong multi-token/phrase alignment from weak single-qualifier overlap.
    Returns (score [0..22], relevance_level, explanation).
    """
    if not pref_roles:
        return 0.0, "unspecified", "No target role specified in profile"

    title_norm = _normalize_text(title)
    title_words = set(title_norm.split())
    title_func = _role_function_group(title_words)
    best_score = 0.0
    best_level = "none"
    best_msg = "No direct role title match"

    for role in pref_roles:
        role_low = role.lower().strip()
        role_no_parens = re.sub(r"\([^)]*\)", "", role_low).strip()
        role_norm = _normalize_text(role_no_parens)
        if not role_norm:
            continue

        # 1. Exact phrase or canonical role synonym match
        synonyms = ROLE_SYNONYMS.get(role_low, (role_norm,))
        if any(re.search(r"\b" + re.escape(syn) + r"\b", title_low_raw) for title_low_raw in (title.lower(), title_norm) for syn in synonyms):
            return 22.0, "strong", f"Strong role match with {role}"

        # 2. Meaningful non-generic qualifier matching with conflict & function guards
        role_words = set(role_norm.split())
        role_func = _role_function_group(role_words)
        role_specific = {w for w in role_words if w not in GENERIC_ROLE_TOKENS and len(w) > 1}
        title_specific = {w for w in title_words if w not in GENERIC_ROLE_TOKENS and len(w) > 1}
        overlap = role_specific & title_specific

        has_conflict = any(
            title_words & INCOMPATIBLE_SPECIALIZATIONS.get(tok, set())
            for tok in role_specific
        )
        if has_conflict:
            continue

        if overlap:
            same_func = (role_func == title_func) or (role_func == "other") or (title_func == "other")
            ratio = len(overlap) / max(len(role_specific), 1)
            if (len(overlap) >= 2 and same_func) or (ratio >= 0.99 and len(role_specific) >= 1 and same_func and role_func != "other"):
                cand_score = 18.0
                cand_level = "strong"
                cand_msg = f"Strong role alignment with {role} ({', '.join(sorted(overlap))})"
            else:
                cand_score = 7.0
                cand_level = "weak"
                cand_msg = f"Partial role keyword overlap with {role} ({', '.join(sorted(overlap))})"

            if cand_score > best_score:
                best_score, best_level, best_msg = cand_score, cand_level, cand_msg

    return best_score, best_level, best_msg


def _freshness_points(posted_at: str | None) -> tuple[float, str | None]:
    if not posted_at:
        return 0.0, None
    try:
        dt = datetime.fromisoformat(str(posted_at).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        age_days = max((datetime.now(timezone.utc) - dt).days, 0)
        if age_days <= 7:
            return 3.0, "Recently posted (within 7 days)"
        if age_days <= 15:
            return 2.0, "Posted within 15 days"
        if age_days <= 30:
            return 1.0, None
    except Exception:
        pass
    return 0.0, None


def _build_dedup_signature(opp: dict) -> str:
    if opp.get("dedup_key"):
        return str(opp["dedup_key"])
    norm_title = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (opp.get("title") or "").lower())).strip()
    norm_comp = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (opp.get("company_name") or "").lower())).strip()
    emp = (opp.get("employment_type") or "Unknown").strip().lower()
    return f"{norm_title}|{norm_comp}|{emp}"


def compute_recommendations(profile: dict, limit: int = 12) -> dict:
    """
    Retrieves active candidate opportunities beyond legacy fixed caps, filters strictly by
    known eligibility constraints before ranking, computes a transparent 0-100 relevance score,
    deduplicates listings, and returns explainable match breakdowns.
    """
    profile = profile or {}
    resume_skills = {str(s).lower().strip() for s in (profile.get("resume_skills") or []) if str(s).strip()}
    pref_domains = {str(d).lower().strip() for d in (profile.get("preferred_domains") or []) if str(d).strip()}
    pref_roles = [str(r).strip() for r in (profile.get("preferred_roles") or []) if str(r).strip()]

    inferred_domains = set(pref_domains)
    for role in pref_roles:
        for d in ROLE_TO_DOMAINS.get(role, []):
            inferred_domains.add(d.lower())

    candidates = database.query_recommendation_candidates(profile, batch_size=250, max_scan=10000)
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    eligible_scored = []
    filtered_out_count = 0
    filtered_sample = []

    for opp in candidates:
        elig = evaluate_eligibility(opp, profile, today_str=today_str)
        if not elig["is_eligible"]:
            filtered_out_count += 1
            if len(filtered_sample) < 5:
                filtered_sample.append({
                    "id": opp.get("id"),
                    "title": opp.get("title"),
                    "reasons": elig["rejection_reasons"],
                })
            continue

        # Split extracted skills conservatively into required vs preferred when section headings exist
        raw_skills = [str(s).lower().strip() for s in (opp.get("required_skills") or []) if str(s).strip()]
        req_list, pref_list = opportunity_aggregator.split_required_and_preferred_skills(
            opp.get("description") or "", raw_skills
        )
        req_set = set(req_list)
        pref_set = set(pref_list)

        matching_req = sorted(resume_skills & req_set)
        matching_pref = sorted(resume_skills & pref_set)
        matching_skills = sorted(set(matching_req) | set(matching_pref))
        missing_required = sorted(req_set - resume_skills)
        skills_specified = bool(req_set or pref_set)

        # 1. Skills component (0 - 45 points)
        req_score = 0.0
        if req_set and matching_req:
            coverage = len(matching_req) / len(req_set)
            depth = min(len(matching_req) / 4.0, 1.0)
            req_score = 38.0 * (0.65 * coverage + 0.35 * depth)
        pref_skill_score = (7.0 * (len(matching_pref) / len(pref_set))) if (pref_set and matching_pref) else 0.0
        skill_points = round(req_score + pref_skill_score, 1)

        # 2. Role similarity component (0 - 22 points)
        opp_domain = (opp.get("domain") or "Other").strip()
        role_points, role_level, role_msg = _score_role_match(pref_roles, opp.get("title") or "", opp_domain)

        # 3. Domain relevance component (0 - 15 points)
        opp_domain_low = opp_domain.lower()
        domain_points = 0.0
        if opp_domain_low != "other":
            if opp_domain_low in pref_domains:
                domain_points = 15.0
            elif opp_domain_low in inferred_domains:
                domain_points = 10.0

        # 4. Preference alignment (0 - 12 points: emp 4 + mode 4 + location 4)
        matched_prefs = elig["matched_prefs"]
        pref_points = (
            (4.0 if matched_prefs["employment_type"] else 0.0)
            + (4.0 if matched_prefs["work_mode"] else 0.0)
            + (4.0 if matched_prefs["location"] else 0.0)
        )

        # 5. Verified experience & freshness (0 - 6 points)
        exp_points = 3.0 if matched_prefs["experience"] else 0.0
        fresh_points, fresh_note = _freshness_points(opp.get("posted_at"))
        exp_fresh_points = round(exp_points + fresh_points, 1)

        total_score = round(min(skill_points + role_points + domain_points + pref_points + exp_fresh_points, 100.0), 1)

        # Require actual relevance signal (skills, role overlap, or explicit preferred domain)
        if total_score < 15.0 or (not matching_skills and role_points == 0.0 and domain_points < 15.0):
            continue

        reasons = []
        if matching_skills:
            sample = ", ".join(matching_skills[:4])
            if req_set:
                reasons.append(f"Matches {len(matching_req)}/{len(req_set)} listed skills ({sample})")
            else:
                reasons.append(f"Matches {len(matching_skills)} skills ({sample})")
        if missing_required:
            reasons.append(f"Missing listed skills: {', '.join(missing_required[:4])}")
        elif not skills_specified:
            reasons.append("Required technical skills not specified in listing")

        if role_points > 0:
            reasons.append(role_msg)
        if domain_points >= 15.0:
            reasons.append(f"Matches your preferred domain ({opp_domain})")
        elif domain_points > 0:
            reasons.append(f"Aligns with role domain ({opp_domain})")

        if matched_prefs["employment_type"]:
            reasons.append(f"Matches {opp.get('employment_type')} preference")
        if matched_prefs["work_mode"]:
            reasons.append(f"{opp.get('work_mode')} work preference matches")
        if matched_prefs["location"]:
            reasons.append(f"Location compatible ({opp.get('location')})")
        if elig["eligibility_status"] == "eligible":
            reasons.append("Verified eligible for known requirements")
        elif elig["eligibility_notes"]:
            reasons.append(elig["eligibility_notes"][0])
        if fresh_note:
            reasons.append(fresh_note)

        item = dict(opp)
        item["match_score"] = total_score
        item["match_reasons"] = reasons
        item["matching_skills"] = matching_skills
        item["missing_required_skills"] = missing_required
        item["skills_specified"] = skills_specified
        item["role_relevance"] = role_msg
        item["role_match_level"] = role_level
        item["eligibility_status"] = elig["eligibility_status"]
        item["eligibility_notes"] = elig["eligibility_notes"]
        item["score_breakdown"] = {
            "skills": skill_points,
            "role": role_points,
            "domain": domain_points,
            "preferences": pref_points,
            "experience_and_freshness": exp_fresh_points,
        }
        item["is_estimated_match"] = True
        eligible_scored.append(item)

    # Sort descending by score, verified eligibility first, newest posted_at first, deterministic id
    eligible_scored.sort(
        key=lambda x: (
            x["match_score"],
            1 if x["eligibility_status"] == "eligible" else 0,
            x.get("posted_at") or "",
            x["id"],
        ),
        reverse=True,
    )

    # Deduplicate by canonical dedup_key AND secondary title+company+type fallback
    deduped = []
    seen_sigs = set()
    for item in eligible_scored:
        sig_primary = _build_dedup_signature(item)
        norm_title = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (item.get("title") or "").lower())).strip()
        norm_comp = re.sub(r"\s+", " ", re.sub(r"[^a-z0-9\s]", " ", (item.get("company_name") or "").lower())).strip()
        sig_fallback = f"{norm_title}|{norm_comp}|{(item.get('employment_type') or 'unknown').lower()}"
        if sig_primary in seen_sigs or sig_fallback in seen_sigs:
            continue
        seen_sigs.add(sig_primary)
        seen_sigs.add(sig_fallback)
        deduped.append(item)
        if len(deduped) >= limit:
            break

    profile_configured = bool(
        resume_skills
        or pref_domains
        or pref_roles
        or profile.get("preferred_locations")
        or profile.get("preferred_work_modes")
        or profile.get("preferred_employment_types")
        or profile.get("graduation_year")
    )

    return {
        "disclaimer": "Estimated profile match based on your resume skills and saved preferences — not guaranteed eligibility or selection.",
        "profile_configured": profile_configured,
        "recommendations": deduped,
        "eligibility_summary": {
            "candidates_evaluated": len(candidates),
            "eligible_count": len(eligible_scored),
            "filtered_out_count": filtered_out_count,
            "filtered_sample": filtered_sample,
        },
    }
