from flask import Flask, render_template, request, jsonify, Response
import database
import parser_engine
import ats_engine
import ai_chatbot
import os
import csv
import io

app = Flask(__name__, template_folder="templates", static_folder="static")

# Ensure SQLite DB is initialized on app startup
database.init_db()

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/roles", methods=["GET"])
def get_roles():
    roles = database.get_all_roles()
    return jsonify({"status": "success", "roles": roles})

@app.route("/api/analyze", methods=["POST"])
def analyze_resume():
    try:
        user_name = request.form.get("user_name", "Student User").strip() or "Student User"
        target_role = request.form.get("target_role", "Data Engineer").strip()
        custom_jd = request.form.get("custom_jd", "").strip()
        raw_text_input = request.form.get("resume_text", "").strip()

        resume_text = ""
        filename = "pasted_resume.txt"

        if "resume_file" in request.files and request.files["resume_file"].filename != "":
            file = request.files["resume_file"]
            filename = file.filename
            resume_text = parser_engine.extract_text_from_file(file)
        elif raw_text_input:
            resume_text = raw_text_input
        else:
            return jsonify({"status": "error", "message": "Please upload a resume file (PDF/DOCX) or paste resume text."}), 400

        if not resume_text or len(resume_text.strip()) < 30:
            return jsonify({"status": "error", "message": "Could not extract sufficient text from the resume."}), 400

        # 1. Parse Resume
        parsed_resume = parser_engine.parse_resume_text(resume_text)
        if user_name != "Student User":
            parsed_resume["candidate_name"] = user_name

        # 2. Fetch Role Taxonomy
        taxonomy = database.get_role_taxonomy(target_role)
        if not taxonomy:
            taxonomy = {
                "role_name": target_role,
                "description": custom_jd or "Custom Target Role",
                "core_skills": ["python", "sql", "git", "rest api", "html5", "javascript"],
                "optional_skills": ["docker", "aws", "postgresql"],
                "recommended_projects": ["Full-Stack Web Application", "RESTful API Integration"],
                "learning_roadmap": [
                    {"week": "Weeks 1-2", "title": "Foundations & Syntax", "details": "Master core programming concepts and SQL database queries."},
                    {"week": "Weeks 3-4", "title": "Frameworks & Architecture", "details": "Learn key frameworks and API development."},
                    {"week": "Weeks 5-6", "title": "Project Build & Deployment", "details": "Build and deploy a full-stack project to GitHub."}
                ]
            }

        # 3. Evaluate ATS & ML Predictions
        evaluation = ats_engine.evaluate_resume_ats(parsed_resume, taxonomy, custom_jd)

        # 4. Save to Database
        scan_id = database.save_scan(
            user_name=parsed_resume["candidate_name"],
            target_role=target_role,
            ats_score=evaluation["ats_score"],
            readiness_score=evaluation["readiness_score"],
            details={
                "candidate_name": parsed_resume["candidate_name"],
                "email": parsed_resume["email"],
                "phone": parsed_resume["phone"],
                "word_count": parsed_resume["word_count"],
                "skills_count": len(parsed_resume["skills"]),
                "filename": filename,
                "ml_prediction": evaluation.get("ml_prediction", {})
            }
        )

        response_data = {
            "status": "success",
            "scan_id": scan_id,
            "candidate": {
                "name": parsed_resume["candidate_name"],
                "email": parsed_resume["email"],
                "phone": parsed_resume["phone"],
                "linkedin": parsed_resume["linkedin"],
                "github": parsed_resume["github"],
                "word_count": parsed_resume["word_count"],
                "bullet_count": parsed_resume["bullet_count"],
                "filename": filename
            },
            "target_role": target_role,
            "role_description": taxonomy["description"],
            "ats_score": evaluation["ats_score"],
            "readiness_score": evaluation["readiness_score"],
            "ml_prediction": evaluation.get("ml_prediction", {}),
            "scorecard": evaluation["scorecard"],
            "skill_gap": evaluation["skill_gap"],
            "enhancements": evaluation["enhancements"],
            "boost_keywords": evaluation["boost_keywords"],
            "learning_roadmap": evaluation["learning_roadmap"],
            "recommended_projects": evaluation["recommended_projects"]
        }

        return jsonify(response_data)

    except Exception as e:
        import traceback
        traceback.print_exc()
        return jsonify({"status": "error", "message": f"Server processing error: {str(e)}"}), 500

@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json() or {}
    user_query = data.get("query", "").strip()
    target_role = data.get("target_role", "Data Engineer")
    ats_score = data.get("ats_score", None)
    missing_skills = data.get("missing_skills", [])

    if not user_query:
        return jsonify({"status": "error", "message": "Query cannot be empty."}), 400

    reply = ai_chatbot.ask_ai_career_assistant(user_query, target_role, ats_score, missing_skills)
    return jsonify({"status": "success", "reply": reply})

@app.route("/api/history", methods=["GET"])
def history():
    scans = database.get_recent_scans(limit=15)
    return jsonify({"status": "success", "scans": scans})

# ==========================================
# OPPORTUNITY RADAR API ROUTES & VALIDATION
# ==========================================
from urllib.parse import urlparse
from datetime import datetime
import re

CATEGORIES = {'Job', 'Internship', 'Hackathon', 'Contest / Fellowship'}
STATUSES = {'Saved', 'Applied', 'Under Review', 'Interviewing', 'Offer', 'Rejected'}

def validate_date(date_str, field_name):
    if not date_str:
        return None, None
    if not isinstance(date_str, str):
        return None, f"Invalid format for {field_name}"
    date_str = date_str.strip()
    if not date_str:
        return None, None
    if not re.match(r'^\d{4}-\d{2}-\d{2}$', date_str):
        return None, f"{field_name} must be in YYYY-MM-DD format"
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.strftime("%Y-%m-%d"), None
    except ValueError:
        return None, f"{field_name} is not a valid calendar date"

def validate_opportunity_payload(data, is_create=True, existing_opp=None):
    if not isinstance(data, dict):
        return None, "Request body must be a JSON object"
        
    cleaned = {}
    
    # Title
    if is_create or "title" in data:
        raw_title = data.get("title", "")
        if not isinstance(raw_title, str) or not raw_title.strip():
            return None, "Title is required"
        title = raw_title.strip()
        if len(title) > 150:
            return None, "Title must not exceed 150 characters"
        cleaned["title"] = title

    # Company
    if is_create or "company" in data:
        raw_company = data.get("company", "")
        if not isinstance(raw_company, str) or not raw_company.strip():
            return None, "Company is required"
        company = raw_company.strip()
        if len(company) > 100:
            return None, "Company must not exceed 100 characters"
        cleaned["company"] = company

    # Category
    if is_create or "category" in data:
        raw_category = data.get("category", "")
        if not isinstance(raw_category, str) or not raw_category.strip():
            return None, "Category is required"
        category = raw_category.strip()
        if category not in CATEGORIES:
            return None, f"Invalid category. Must be one of: {', '.join(sorted(CATEGORIES))}"
        cleaned["category"] = category

    # Platform (optional)
    if "platform" in data:
        raw_platform = data.get("platform")
        if raw_platform is None:
            cleaned["platform"] = "Direct"
        elif not isinstance(raw_platform, str):
            return None, "Platform must be a string"
        else:
            platform = raw_platform.strip() or "Direct"
            if len(platform) > 50:
                return None, "Platform must not exceed 50 characters"
            cleaned["platform"] = platform
    elif is_create:
        cleaned["platform"] = "Direct"

    # Status (optional on create, defaults to Applied)
    if "status" in data:
        raw_status = data.get("status")
        if raw_status is None:
            cleaned["status"] = "Applied"
        elif not isinstance(raw_status, str):
            return None, "Status must be a string"
        else:
            status = raw_status.strip() or "Applied"
            if status not in STATUSES:
                return None, f"Invalid status. Must be one of: {', '.join(sorted(STATUSES))}"
            cleaned["status"] = status
    elif is_create:
        cleaned["status"] = "Applied"

    # Notes (optional)
    if "notes" in data:
        raw_notes = data.get("notes")
        if raw_notes is None or raw_notes == "":
            cleaned["notes"] = None
        elif not isinstance(raw_notes, str):
            return None, "Notes must be a string"
        else:
            if len(raw_notes) > 2000:
                return None, "Notes must not exceed 2000 characters"
            cleaned["notes"] = raw_notes

    # Opportunity URL (optional)
    if "opportunity_url" in data:
        raw_url = data.get("opportunity_url")
        if raw_url is None or raw_url == "":
            cleaned["opportunity_url"] = None
        elif not isinstance(raw_url, str):
            return None, "Opportunity URL must be a string"
        else:
            url = raw_url.strip()
            if not url:
                cleaned["opportunity_url"] = None
            else:
                if len(url) > 500:
                    return None, "Opportunity URL must not exceed 500 characters"
                parsed = urlparse(url)
                if parsed.scheme not in ('http', 'https') or not parsed.netloc:
                    return None, "Opportunity URL must have a valid http or https scheme and host"
                cleaned["opportunity_url"] = url

    # Dates
    for field in ("applied_date", "deadline", "interview_date"):
        if field in data:
            val, err = validate_date(data.get(field), field)
            if err:
                return None, err
            cleaned[field] = val

    # Cross-check applied_date and deadline
    eff_applied = cleaned.get("applied_date")
    if eff_applied is None and existing_opp and "applied_date" not in cleaned:
        eff_applied = existing_opp.get("applied_date")

    eff_deadline = cleaned.get("deadline")
    if eff_deadline is None and existing_opp and "deadline" not in cleaned:
        eff_deadline = existing_opp.get("deadline")

    if eff_applied and eff_deadline:
        if eff_deadline < eff_applied:
            return None, "Deadline cannot be earlier than applied date"

    return cleaned, None

@app.route("/api/opportunities", methods=["GET"])
def get_opportunities():
    try:
        category = request.args.get("category", "").strip() or None
        status = request.args.get("status", "").strip() or None
        search = request.args.get("search", "").strip() or None
        sort = request.args.get("sort", "updated").strip() or "updated"
        
        if category in ("All", ""):
            category = None
        if status in ("All", ""):
            status = None
            
        opps = database.get_all_opportunities(category=category, status=status, search=search, sort=sort)
        return jsonify({
            "status": "success",
            "count": len(opps),
            "opportunities": opps
        }), 200
    except Exception as e:
        app.logger.error(f"Error fetching opportunities: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route("/api/opportunities/export", methods=["GET"])
def export_opportunities_csv():
    try:
        category = request.args.get("category", "").strip() or None
        status = request.args.get("status", "").strip() or None
        search = request.args.get("search", "").strip() or None
        sort = request.args.get("sort", "updated").strip() or "updated"

        if category in ("All", ""):
            category = None
        if status in ("All", ""):
            status = None

        opps = database.get_all_opportunities(category=category, status=status, search=search, sort=sort)

        si = io.StringIO()
        si.write('\ufeff')  # UTF-8 BOM for Microsoft Excel compatibility
        writer = csv.writer(si)

        headers = [
            "ID",
            "Role / Title",
            "Company / Organization",
            "Category",
            "Platform",
            "Status",
            "Applied Date",
            "Deadline",
            "Interview Date",
            "Opportunity URL",
            "Notes",
            "Updated At"
        ]
        writer.writerow(headers)

        for opp in opps:
            writer.writerow([
                opp.get("id") or "",
                opp.get("title") or "",
                opp.get("company") or "",
                opp.get("category") or "",
                opp.get("platform") or "",
                opp.get("status") or "",
                opp.get("applied_date") or "",
                opp.get("deadline") or "",
                opp.get("interview_date") or "",
                opp.get("opportunity_url") or "",
                opp.get("notes") or "",
                opp.get("updated_at") or ""
            ])

        return Response(
            si.getvalue(),
            mimetype="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=career_compass_opportunities.csv",
                "Content-Type": "text/csv; charset=utf-8"
            }
        )
    except Exception as e:
        app.logger.error(f"Error exporting opportunities CSV: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route("/api/opportunities", methods=["POST"])
def add_opportunity():
    try:
        data = request.get_json(silent=True)
        if data is None:
            data = request.form.to_dict()
        
        cleaned, err = validate_opportunity_payload(data, is_create=True)
        if err:
            return jsonify({"status": "error", "message": err}), 400
            
        opp_id = database.create_opportunity(cleaned)
        return jsonify({
            "status": "success",
            "id": opp_id,
            "message": "Opportunity added successfully"
        }), 201
    except Exception as e:
        app.logger.error(f"Error adding opportunity: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route("/api/opportunities/<int:opp_id>", methods=["GET"])
def get_opportunity(opp_id):
    try:
        opp = database.get_opportunity_by_id(opp_id)
        if not opp:
            return jsonify({"status": "error", "message": "Opportunity not found"}), 404
        return jsonify({"status": "success", "opportunity": opp}), 200
    except Exception as e:
        app.logger.error(f"Error getting opportunity {opp_id}: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route("/api/opportunities/<int:opp_id>", methods=["PUT"])
def update_opportunity_route(opp_id):
    try:
        opp = database.get_opportunity_by_id(opp_id)
        if not opp:
            return jsonify({"status": "error", "message": "Opportunity not found"}), 404
            
        data = request.get_json(silent=True)
        if data is None:
            data = request.form.to_dict()
            
        cleaned, err = validate_opportunity_payload(data, is_create=False, existing_opp=opp)
        if err:
            return jsonify({"status": "error", "message": err}), 400
            
        database.update_opportunity(opp_id, cleaned)
        return jsonify({"status": "success", "message": "Opportunity updated successfully"}), 200
    except Exception as e:
        app.logger.error(f"Error updating opportunity {opp_id}: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route("/api/opportunities/<int:opp_id>/status", methods=["PUT"])
def update_opportunity_status_route(opp_id):
    try:
        opp = database.get_opportunity_by_id(opp_id)
        if not opp:
            return jsonify({"status": "error", "message": "Opportunity not found"}), 404
            
        data = request.get_json(silent=True) or {}
        status = data.get("status")
        if not status or not isinstance(status, str):
            return jsonify({"status": "error", "message": "Status is required"}), 400
            
        status = status.strip()
        if status not in STATUSES:
            return jsonify({"status": "error", "message": f"Invalid status value. Must be one of: {', '.join(sorted(STATUSES))}"}), 400
            
        database.update_opportunity_status(opp_id, status)
        return jsonify({"status": "success", "message": "Status updated successfully"}), 200
    except Exception as e:
        app.logger.error(f"Error updating opportunity status {opp_id}: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route("/api/opportunities/<int:opp_id>", methods=["DELETE"])
def delete_opportunity_route(opp_id):
    try:
        opp = database.get_opportunity_by_id(opp_id)
        if not opp:
            return jsonify({"status": "error", "message": "Opportunity not found"}), 404
            
        database.delete_opportunity(opp_id)
        return jsonify({"status": "success", "message": "Opportunity deleted successfully"}), 200
    except Exception as e:
        app.logger.error(f"Error deleting opportunity {opp_id}: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

@app.route("/api/opportunities/stats", methods=["GET"])
def get_opportunity_stats_route():
    try:
        stats = database.get_opportunity_stats()
        return jsonify({"status": "success", "stats": stats}), 200
    except Exception as e:
        app.logger.error(f"Error getting opportunity stats: {e}", exc_info=True)
        return jsonify({"status": "error", "message": "Internal server error"}), 500

if __name__ == "__main__":
    print("Starting Career Compass Server on http://127.0.0.1:5000 ...")
    app.run(debug=True, host="127.0.0.1", port=5000)
