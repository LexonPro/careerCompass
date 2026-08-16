from flask import Flask, render_template, request, jsonify
import database
import parser_engine
import ats_engine
import ai_chatbot
import os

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

if __name__ == "__main__":
    print("Starting Career Compass Server on http://127.0.0.1:5000 ...")
    app.run(debug=True, host="127.0.0.1", port=5000)
