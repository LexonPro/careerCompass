import database


ROLE_TO_DOMAINS = {
    "Data Engineer": ["Data Analytics", "Software Engineering", "Cloud Computing"],
    "Full Stack Developer": ["Full Stack Development", "Frontend Development", "Backend Development", "Software Engineering"],
    "Software Development Engineer (SDE)": ["Software Engineering", "Backend Development"],
    "Data Scientist": ["Data Science", "Data Analytics", "Machine Learning"],
    "AI/ML Engineer": ["Machine Learning", "Artificial Intelligence", "Data Science", "Research"],
    "DevOps Engineer": ["DevOps", "Cloud Computing", "Software Engineering"],
}


def compute_recommendations(profile: dict, limit: int = 12) -> dict:
    """
    Computes explainable opportunity recommendations using the user's resume skills
    and saved preferences. Returns explicit human-readable reasons per match.
    """
    profile = profile or {}
    resume_skills = {s.lower().strip() for s in (profile.get("resume_skills") or []) if s}
    pref_domains = {d.lower().strip() for d in (profile.get("preferred_domains") or []) if d}
    pref_roles = [r.strip() for r in (profile.get("preferred_roles") or []) if r]
    pref_locations = {l.lower().strip() for l in (profile.get("preferred_locations") or []) if l}
    pref_work_modes = {w.lower().strip() for w in (profile.get("preferred_work_modes") or []) if w}
    pref_emp_types = {e.lower().strip() for e in (profile.get("preferred_employment_types") or []) if e}
    exp_level = (profile.get("experience_level") or "Fresher").strip()
    exp_years = float(profile.get("experience_years") or 0)

    # Expand domain interest from preferred roles if explicit preferred_domains not set
    inferred_domains = set(pref_domains)
    for role in pref_roles:
        for d in ROLE_TO_DOMAINS.get(role, []):
            inferred_domains.add(d.lower())

    # Fetch up to 200 active opportunities
    res = database.query_opportunities({"page": 1, "page_size": 200, "sort": "latest"})
    candidates = res.get("opportunities") or []

    scored = []
    for opp in candidates:
        reasons = []
        score = 0.0

        opp_skills = {s.lower().strip() for s in (opp.get("required_skills") or []) if s}
        overlap = sorted(resume_skills.intersection(opp_skills))
        if overlap:
            skill_pts = min(len(overlap) * 12.0, 48.0)
            score += skill_pts
            sample = ", ".join(overlap[:4])
            reasons.append(f"{len(overlap)} matching technical skill{'s' if len(overlap) != 1 else ''} ({sample})")

        opp_domain = (opp.get("domain") or "").lower()
        if opp_domain and opp_domain in inferred_domains:
            score += 20.0
            reasons.append(f"Matches your preferred domain ({opp.get('domain')})")

        title_low = (opp.get("title") or "").lower()
        for role in pref_roles:
            role_toks = [t for t in role.lower().replace("(", " ").replace(")", " ").split() if len(t) > 2]
            if role_toks and any(tok in title_low for tok in role_toks):
                score += 10.0
                reasons.append(f"Aligns with target role ({role})")
                break

        opp_emp = (opp.get("employment_type") or "").lower()
        if pref_emp_types and opp_emp in pref_emp_types:
            score += 10.0
            reasons.append(f"Matches {opp.get('employment_type')} preference")

        opp_mode = (opp.get("work_mode") or "").lower()
        if pref_work_modes and opp_mode in pref_work_modes:
            score += 8.0
            reasons.append(f"{opp.get('work_mode')} work preference matches")

        opp_loc_low = f"{opp.get('location') or ''} {opp.get('location_country') or ''}".lower()
        if pref_locations:
            for loc in pref_locations:
                if loc in opp_loc_low or (loc == "bengaluru" and "bangalore" in opp_loc_low) or (loc == "gurugram" and "gurgaon" in opp_loc_low):
                    score += 8.0
                    reasons.append(f"Location matches ({opp.get('location')})")
                    break

        opp_exp = (opp.get("experience_required") or "").lower()
        opp_exp_min = opp.get("experience_min_years")
        if exp_level.lower() == "fresher" or exp_years <= 1.0:
            if opp_exp in ("fresher", "0-1 years") or opp_emp == "internship":
                score += 8.0
                reasons.append("Suitable for fresher / entry-level candidates")
            elif opp_exp_min is not None and opp_exp_min >= 3:
                score -= 15.0
        elif opp_exp_min is not None and exp_years >= opp_exp_min:
            score += 6.0
            reasons.append("Matches your experience level")

        if reasons and score > 0:
            item = dict(opp)
            item["match_score"] = round(min(score, 99.0), 1)
            item["match_reasons"] = reasons
            item["is_estimated_match"] = True
            scored.append(item)

    scored.sort(key=lambda x: (-x["match_score"], x.get("posted_at") or "", x["id"]))

    return {
        "disclaimer": "Estimated profile match based on your resume skills and saved preferences — not guaranteed eligibility or selection.",
        "profile_configured": bool(resume_skills or pref_domains or pref_roles or pref_locations or pref_work_modes or pref_emp_types),
        "recommendations": scored[:limit],
    }
