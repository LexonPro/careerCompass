import csv
from datetime import datetime, timedelta, timezone
import io
import json
import os
import tempfile
import unittest
from unittest.mock import patch

_TEMP_DB_FD, _TEMP_DB_PATH = tempfile.mkstemp(suffix=".db")
_ORIG_DB_ENV = os.environ.get("CAREER_COMPASS_DB")
os.environ["CAREER_COMPASS_DB"] = _TEMP_DB_PATH
os.environ["CAREER_COMPASS_DISABLE_SCHEDULER"] = "1"
os.environ["CAREER_COMPASS_ENFORCE_RATE_LIMIT"] = "0"

from app import app  # noqa: E402
import ats_engine  # noqa: E402
import auth  # noqa: E402
import database  # noqa: E402
import opportunity_aggregator  # noqa: E402
import parser_engine  # noqa: E402
import sync_service  # noqa: E402


def tearDownModule():
    try:
        os.close(_TEMP_DB_FD)
        if os.path.exists(_TEMP_DB_PATH):
            os.remove(_TEMP_DB_PATH)
    except Exception:
        pass
    if _ORIG_DB_ENV is not None:
        os.environ["CAREER_COMPASS_DB"] = _ORIG_DB_ENV
    else:
        os.environ.pop("CAREER_COMPASS_DB", None)


class CareerCompassFullTestSuite(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        os.environ["CAREER_COMPASS_DB"] = _TEMP_DB_PATH
        database.init_db()
        cls._seed_controlled_discovery_fixtures()

    @classmethod
    def _seed_controlled_discovery_fixtures(cls):
        now = datetime.now(timezone.utc)
        d_24h = (now - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
        d_3d = (now - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
        d_5d = (now - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        d_10d = (now - timedelta(days=10)).strftime("%Y-%m-%dT%H:%M:%SZ")
        dl_soon = (now + timedelta(days=2)).strftime("%Y-%m-%d")
        dl_later = (now + timedelta(days=12)).strftime("%Y-%m-%d")
        dl_past = (now - timedelta(days=2)).strftime("%Y-%m-%d")

        fixtures = [
            # 1. Remote Internship (Python Developer Intern)
            {
                "external_id": "fix-1",
                "title": "Python Developer Intern",
                "company_name": "Stripe",
                "description": "Build backend APIs using Python, Flask, SQL, and Docker. Remote within India.",
                "employment_type": "Internship Program",
                "work_mode": "Work from home",
                "location": "Bengaluru, India",
                "geo_eligibility": "India",
                "compensation_text": "₹25,000 - ₹35,000 / month",
                "experience_required": "Fresher",
                "source_id": "greenhouse",
                "source_name": "Official Company Career Pages (Greenhouse)",
                "original_listing_url": "https://boards.greenhouse.io/stripe/jobs/1",
                "application_url": "https://boards.greenhouse.io/stripe/jobs/1#app",
                "company_career_url": "https://stripe.com/jobs",
                "posted_at": d_24h,
                "deadline": dl_soon,
            },
            # 2. On-site Internship (Unpaid, Delhi NCR / Noida)
            {
                "external_id": "fix-2",
                "title": "Machine Learning Research Intern",
                "company_name": "AI Labs Delhi",
                "description": "Research internship on NLP and PyTorch models. Unpaid academic research credit.",
                "employment_type": "Intern",
                "work_mode": "On-site",
                "location": "Noida",
                "compensation_text": "Unpaid",
                "experience_required": "Fresher",
                "source_id": "unstop",
                "source_name": "Unstop",
                "original_listing_url": "https://unstop.com/internships/ml-research-2",
                "application_url": "https://unstop.com/internships/ml-research-2",
                "posted_at": d_3d,
                "deadline": dl_later,
            },
            # 3. Remote Full-time (Backend Developer)
            {
                "external_id": "fix-3",
                "title": "Backend Developer",
                "company_name": "Remotive Tech",
                "description": "Full-time Python, PostgreSQL, Redis, Kubernetes backend developer.",
                "employment_type": "Full-time",
                "work_mode": "Fully remote",
                "location": "Remote - India",
                "compensation_text": "12 LPA",
                "experience_required": "1-2 years",
                "source_id": "remotive",
                "source_name": "Remotive",
                "original_listing_url": "https://remotive.com/remote-jobs/backend-3",
                "application_url": "https://remotive.com/remote-jobs/backend-3/apply",
                "posted_at": d_5d,
            },
            # 4. On-site Full-time (Software Engineer, Pune, Undisclosed compensation)
            {
                "external_id": "fix-4",
                "title": "Software Engineer",
                "company_name": "Enterprise Systems",
                "description": "Java, Spring Boot, Microservices, SQL on-site role in Pune.",
                "employment_type": "Full time",
                "work_mode": "In-office",
                "location": "Pune, India",
                "compensation_text": "",
                "experience_required": "0-1 years",
                "source_id": "lever",
                "source_name": "Official Company Career Pages (Lever)",
                "original_listing_url": "https://jobs.lever.co/enterprise/4",
                "application_url": "https://jobs.lever.co/enterprise/4/apply",
                "posted_at": d_10d,
            },
            # 5. Hybrid Part-time (Frontend Developer, Mumbai)
            {
                "external_id": "fix-5",
                "title": "Frontend Developer",
                "company_name": "Studio Web",
                "description": "Part-time React, TypeScript, CSS3, HTML5 frontend role.",
                "employment_type": "Part-time",
                "work_mode": "Hybrid",
                "location": "Mumbai, India",
                "compensation_text": "₹15,000 / month",
                "experience_required": "0-1 years",
                "source_id": "arbeitnow",
                "source_name": "Arbeitnow",
                "original_listing_url": "https://www.arbeitnow.com/jobs/frontend-5",
                "application_url": "https://www.arbeitnow.com/jobs/frontend-5",
                "posted_at": d_3d,
            },
            # 6. Graduate Program (MUST NOT become Internship!)
            {
                "external_id": "fix-6",
                "title": "Engineering Graduate Program 2026",
                "company_name": "Databricks",
                "description": "New grad rotational software engineering and data systems program.",
                "employment_type": "Graduate Program",
                "work_mode": "Hybrid",
                "location": "Bengaluru, India",
                "compensation_text": "₹85,000 / month",
                "experience_required": "Fresher",
                "source_id": "greenhouse",
                "source_name": "Official Company Career Pages (Greenhouse)",
                "original_listing_url": "https://boards.greenhouse.io/databricks/jobs/6",
                "application_url": "https://boards.greenhouse.io/databricks/jobs/6",
                "posted_at": d_24h,
            },
            # 7. Unknown employment type, Not specified work mode, missing location/salary/posted_at
            {
                "external_id": "fix-7",
                "title": "Data Analyst",
                "company_name": "Mystery Analytics",
                "description": "Analyze business metrics with SQL, Excel, and Tableau.",
                "employment_type": "",
                "work_mode": "",
                "location": "",
                "compensation_text": "",
                "experience_required": "",
                "source_id": "themuse",
                "source_name": "The Muse",
                "original_listing_url": "https://www.themuse.com/jobs/mystery/data-analyst-7",
                "application_url": "https://www.themuse.com/jobs/mystery/data-analyst-7",
                "posted_at": None,
            },
            # 8. Expired listing (past deadline)
            {
                "external_id": "fix-8",
                "title": "Expired DevOps Intern",
                "company_name": "Old Corp",
                "description": "Docker, Kubernetes, AWS",
                "employment_type": "Internship",
                "work_mode": "Remote",
                "location": "Remote",
                "source_id": "remotive",
                "source_name": "Remotive",
                "original_listing_url": "https://remotive.com/remote-jobs/expired-8",
                "application_url": "https://remotive.com/remote-jobs/expired-8",
                "posted_at": d_10d,
                "deadline": dl_past,
            },
        ]

        for f in fixtures:
            opportunity_aggregator.upsert_source_batch(f["source_id"], [f])

    def setUp(self):
        self.client = app.test_client()
        app.testing = True

    def _register_and_login(self, client, email, full_name="Test Student", password="Password123!"):
        resp = client.post("/api/auth/register", json={
            "email": email, "full_name": full_name, "password": password
        })
        if resp.status_code == 409:
            resp = client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertIn(resp.status_code, (200, 201))
        return json.loads(resp.data)["user"]

    # ==========================================
    # EXISTING CORE RESUME ANALYZER & PARSER TESTS
    # ==========================================

    def test_01_index_and_roles(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        roles_resp = self.client.get("/api/roles")
        self.assertEqual(roles_resp.status_code, 200)
        self.assertEqual(len(json.loads(roles_resp.data)["roles"]), 6)

    def test_02_resume_analyzer_custom_jd_and_history(self):
        sample = """
        Shikhar Maurya
        shikhar@example.com | +91 9876543210 | linkedin.com/in/shikhar | github.com/shikhar
        SKILLS: Python, SQL, Spark, Airflow, Snowflake, PostgreSQL, Docker, C++, Node.js, CI/CD
        • Engineered ETL pipelines reducing latency by 40% across 100k+ records.
        """
        resp = self.client.post("/api/analyze", data={
            "target_role": "Data Engineer",
            "custom_jd": "Looking for Python, Airflow, dbt, and Kubernetes.",
            "resume_text": sample,
        })
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertEqual(data["candidate"]["name"], "Shikhar Maurya")
        self.assertEqual(data["candidate"]["phone"], "+91 9876543210")
        self.assertIn("dbt", data["custom_jd_analysis"]["missing_skills"])
        self.assertIn("airflow", data["custom_jd_analysis"]["matched_skills"])

        scan_id = data["scan_id"]
        hist_detail = self.client.get(f"/api/history/{scan_id}")
        self.assertEqual(hist_detail.status_code, 200)
        self.assertTrue(json.loads(hist_detail.data)["scan"]["has_full_report"])

        del_resp = self.client.delete(f"/api/history/{scan_id}")
        self.assertEqual(del_resp.status_code, 200)

    def test_03_parser_docx_pdf_and_bad_files(self):
        import pymupdf
        pdf = pymupdf.open()
        pdf.new_page().insert_text((72, 72), "Priya Verma\npriya@example.com\nPython SQL Spark Airflow Snowflake")
        pdf_bytes = pdf.tobytes()
        pdf.close()

        resp = self.client.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(pdf_bytes), "priya.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(json.loads(resp.data)["candidate"]["name"], "Priya Verma")

        bad_pdf = self.client.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"corrupt"), "bad.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_pdf.status_code, 400)

    def test_04_ml_prediction_and_chatbot_prep(self):
        pred = ats_engine.predict_role_ml("Full Stack Developer with React TypeScript Next.js Node.js Express MongoDB PostgreSQL GraphQL Tailwind CSS")
        self.assertEqual(pred["predicted_role"], "Full Stack Developer")
        self.assertEqual(len(pred["probabilities"]), 6)

        chat_resp = self.client.post("/api/chat", json={
            "query": "Give me 10 mock interview questions for the Frontend Intern role at Stripe (Internship).",
            "opportunity": {"title": "Frontend Intern", "company": "Stripe", "category": "Internship"},
        })
        self.assertEqual(chat_resp.status_code, 200)
        reply = json.loads(chat_resp.data)["reply"]
        self.assertIn("Stripe", reply)
        self.assertIn("10.", reply)

    # ==========================================
    # STAGE 1-4: NORMALIZATION, DEDUP & SYNC TESTS
    # ==========================================

    def test_05_strict_employment_and_work_mode_normalization(self):
        self.assertEqual(opportunity_aggregator.normalize_employment_type("Internship Program")[0], "Internship")
        self.assertEqual(opportunity_aggregator.normalize_employment_type("Part-time")[0], "Part-time")
        self.assertEqual(opportunity_aggregator.normalize_employment_type("Contract")[0], "Contract")
        self.assertEqual(opportunity_aggregator.normalize_employment_type("Graduate Program")[0], "Graduate Program")
        self.assertEqual(opportunity_aggregator.normalize_employment_type("")[0], "Unknown")

        mode, _, geo = opportunity_aggregator.normalize_work_mode("Work from home", "Remote - India")
        self.assertEqual(mode, "Remote")
        self.assertEqual(geo, "India")
        self.assertEqual(opportunity_aggregator.normalize_work_mode("In-office")[0], "On-site")
        self.assertEqual(opportunity_aggregator.normalize_work_mode("")[0], "Not specified")

        unpaid = opportunity_aggregator.normalize_compensation("Unpaid")
        self.assertEqual(unpaid["compensation_period"], "unpaid")
        undisclosed = opportunity_aggregator.normalize_compensation("")
        self.assertEqual(undisclosed["compensation_period"], "unknown")
        self.assertIsNone(undisclosed["stipend_min"])
        hourly = opportunity_aggregator.normalize_compensation(salary_min=20, salary_max=20, currency="USD", period="hourly")
        self.assertEqual(hourly["compensation_period"], "hourly")
        self.assertEqual(hourly["compensation_text"], "USD 20 / hour")
        single_stipend = opportunity_aggregator.normalize_compensation(stipend_min=15000, stipend_max=15000, currency="INR")
        self.assertEqual(single_stipend["compensation_text"], "INR 15,000 / month")

    def test_06_dedup_invalid_records_and_cross_source_provenance(self):
        # Invalid URL rejected, valid duplicate merges provenance without losing distinct roles
        batch = [
            {
                "external_id": "bad-xss",
                "title": "Bad Job",
                "company_name": "Evil Co",
                "source_id": "remotive",
                "source_name": "Remotive",
                "original_listing_url": "javascript:alert(1)",
            },
            {
                "external_id": "dup-cross-1",
                "title": "Python Developer Intern",
                "company_name": "Stripe",
                "employment_type": "Internship",
                "work_mode": "Remote",
                "location": "Bengaluru, India",
                "source_id": "arbeitnow",
                "source_name": "Arbeitnow",
                "original_listing_url": "https://www.arbeitnow.com/jobs/stripe-python-intern-dup",
            },
            {
                # Different location at same company MUST NOT merge
                "external_id": "distinct-loc-1",
                "title": "Python Developer Intern",
                "company_name": "Stripe",
                "employment_type": "Internship",
                "work_mode": "On-site",
                "location": "Hyderabad, India",
                "source_id": "lever",
                "source_name": "Official Company Career Pages (Lever)",
                "original_listing_url": "https://jobs.lever.co/stripe/python-hyd",
            },
        ]
        res = opportunity_aggregator.upsert_source_batch("arbeitnow", batch[:2])
        self.assertEqual(res["rejected"], 1)
        self.assertEqual(res["updated"], 1)  # cross-source attribution merged onto fix-1

        res2 = opportunity_aggregator.upsert_source_batch("lever", [batch[2]])
        self.assertEqual(res2["new"], 1)

        # Verify source filter returns cross-listed opportunity on BOTH greenhouse and arbeitnow
        r_arb = self.client.get("/api/opportunities?source=arbeitnow&search=Python Developer Intern")
        titles = [o["title"] for o in json.loads(r_arb.data)["opportunities"]]
        self.assertIn("Python Developer Intern", titles)

    def test_07_sync_connector_isolation_and_logging(self):
        mock_remotive = {
            "jobs": [{
                "id": 99901,
                "title": "Remote Cloud Intern",
                "company_name": "CloudNine",
                "description": "AWS, Docker, Terraform, Linux",
                "job_type": "internship",
                "candidate_required_location": "India",
                "salary": "$1,500/month",
                "publication_date": "2026-12-17T10:00:00Z",
                "url": "https://remotive.com/remote-jobs/cloud-intern-99901",
            }]
        }
        with patch.object(sync_service, "_http_get_with_retry") as mock_http:
            class FakeResp:
                def __init__(self, data): self._d = data
                def json(self): return self._d
            mock_http.return_value = FakeResp(mock_remotive)
            res_ok = sync_service.sync_source("remotive")
            self.assertEqual(res_ok["status"], "success")
            self.assertEqual(res_ok["new"], 1)

        # Failing connector logs failure cleanly and does not crash
        with patch.object(sync_service, "_http_get_with_retry", side_effect=sync_service.SourceConnectorError("Upstream 503")):
            res_fail = sync_service.sync_source("arbeitnow")
            self.assertEqual(res_fail["status"], "failed")
            self.assertIn("Upstream 503", res_fail["error"])

        # External-only source is never faked as synced
        res_ext = sync_service.sync_source("internshala")
        self.assertEqual(res_ext["status"], "external_only")

        # Check admin route RBAC on sync/status: anonymous -> 401, non-admin -> 403, admin -> 200
        self.assertEqual(self.client.get("/api/opportunities/sync/status").status_code, 401)
        std_client = app.test_client()
        self._register_and_login(std_client, "stdsync@example.com", "Regular User")
        self.assertEqual(std_client.get("/api/opportunities/sync/status").status_code, 403)
        self.assertEqual(std_client.post("/api/opportunities/sync").status_code, 403)

        admin_client = app.test_client()
        admin_user = self._register_and_login(admin_client, "adminsync@example.com", "Admin User")
        database.set_user_role(admin_user["id"], "admin")
        status_resp = admin_client.get("/api/opportunities/sync/status")
        self.assertEqual(status_resp.status_code, 200)
        logs = json.loads(status_resp.data)["recent_logs"]
        self.assertTrue(any(l["source_id"] == "arbeitnow" and l["status"] == "failed" for l in logs))

    # ==========================================
    # STAGE 12.2: CRITICAL FILTER COMBINATION TESTS
    # ==========================================

    def test_08_critical_filter_matrix(self):
        # 1. Internship + Remote -> Remote internships only
        r1 = json.loads(self.client.get("/api/opportunities?employment_type=Internship&work_mode=Remote").data)
        self.assertGreater(r1["total"], 0)
        for o in r1["opportunities"]:
            self.assertEqual(o["employment_type"], "Internship")
            self.assertEqual(o["work_mode"], "Remote")

        # 2. Internship + On-site -> On-site internships only
        r2 = json.loads(self.client.get("/api/opportunities?employment_type=Internship&work_mode=On-site").data)
        self.assertGreater(r2["total"], 0)
        for o in r2["opportunities"]:
            self.assertEqual(o["employment_type"], "Internship")
            self.assertEqual(o["work_mode"], "On-site")

        # 3. Full-time + Remote -> Remote full-time only
        r3 = json.loads(self.client.get("/api/opportunities?employment_type=Full-time&work_mode=Remote").data)
        self.assertGreater(r3["total"], 0)
        for o in r3["opportunities"]:
            self.assertEqual(o["employment_type"], "Full-time")
            self.assertEqual(o["work_mode"], "Remote")

        # 4. Full-time + On-site -> On-site full-time only
        r4 = json.loads(self.client.get("/api/opportunities?employment_type=Full-time&work_mode=On-site").data)
        self.assertGreater(r4["total"], 0)
        for o in r4["opportunities"]:
            self.assertEqual(o["employment_type"], "Full-time")
            self.assertEqual(o["work_mode"], "On-site")

        # 5. Part-time + Hybrid -> Hybrid part-time only
        r5 = json.loads(self.client.get("/api/opportunities?employment_type=Part-time&work_mode=Hybrid").data)
        self.assertEqual(r5["total"], 1)
        self.assertEqual(r5["opportunities"][0]["title"], "Frontend Developer")

        # 6. Internship + Full-time AND Remote + Hybrid
        r6 = json.loads(self.client.get("/api/opportunities?employment_type=Internship,Full-time&work_mode=Remote,Hybrid").data)
        self.assertGreater(r6["total"], 0)
        for o in r6["opportunities"]:
            self.assertIn(o["employment_type"], ("Internship", "Full-time"))
            self.assertIn(o["work_mode"], ("Remote", "Hybrid"))

        # 7. Graduate Program is NOT returned when filtering Internship
        for o in r1["opportunities"] + r2["opportunities"]:
            self.assertNotEqual(o["title"], "Engineering Graduate Program 2026")

        # 8. Unpaid bracket must NEVER include Not disclosed items (Software Engineer / Data Analyst)
        r_unpaid = json.loads(self.client.get("/api/opportunities?stipend_bracket=unpaid").data)
        self.assertTrue(all(o["compensation_period"] == "unpaid" for o in r_unpaid["opportunities"]))
        self.assertFalse(any(o["title"] == "Data Analyst" for o in r_unpaid["opportunities"]))

        # 9. Posted after 7d excludes unknown posted_at items
        r_7d = json.loads(self.client.get("/api/opportunities?posted_after=7d").data)
        self.assertFalse(any(o["title"] == "Data Analyst" for o in r_7d["opportunities"]))
        self.assertFalse(any(o["title"] == "Software Engineer" for o in r_7d["opportunities"]))

        # 10. Location Delhi NCR matches Noida
        r_ncr = json.loads(self.client.get("/api/opportunities?location=Delhi NCR").data)
        self.assertTrue(any(o["location"] == "Noida" for o in r_ncr["opportunities"]))

        # 11. Expired listing is excluded by default
        r_all = json.loads(self.client.get("/api/opportunities?page_size=50").data)
        self.assertFalse(any(o["title"] == "Expired DevOps Intern" for o in r_all["opportunities"]))

        # 12. Pagination + invalid query params
        r_p1 = json.loads(self.client.get("/api/opportunities?page=1&page_size=2").data)
        self.assertEqual(len(r_p1["opportunities"]), 2)
        self.assertGreater(r_p1["total_pages"], 1)
        bad_param = self.client.get("/api/opportunities?employment_type=InvalidType")
        self.assertEqual(bad_param.status_code, 400)

    # ==========================================
    # STAGE 5-8 & 11: AUTH, APPLICATIONS, ANALYTICS, RECS & ISOLATION
    # ==========================================

    def test_09_auth_isolation_applications_history_and_analytics(self):
        # Unauthenticated access to applications must return 401
        self.assertEqual(self.client.get("/api/applications").status_code, 401)
        self.assertEqual(self.client.get("/api/applications/analytics").status_code, 401)

        client_a = app.test_client()
        client_b = app.test_client()
        self._register_and_login(client_a, "alice@example.com", "Alice")
        self._register_and_login(client_b, "bob@example.com", "Bob")

        # Lookup a real discovered opportunity ID
        opps = json.loads(client_a.get("/api/opportunities?search=Python Developer Intern").data)["opportunities"]
        opp_id = opps[0]["id"]

        # Alice saves opportunity -> Saved status + initial history
        create_resp = client_a.post("/api/applications", json={
            "opportunity_id": opp_id,
            "current_status": "Saved",
            "notes": "Strong Python match",
        })
        self.assertEqual(create_resp.status_code, 201)
        app_id = json.loads(create_resp.data)["id"]

        # Alice transitions: Saved -> Preparing Application -> Applied -> Online Assessment
        for st, extra in [
            ("Preparing Application", {"status_note": "Tailoring resume"}),
            ("Applied", {"status_note": "Submitted portal form"}),
            ("Online Assessment", {"assessment_date": "2026-12-25", "follow_up_date": "2026-12-28"}),
        ]:
            patch_resp = client_a.patch(f"/api/applications/{app_id}", json={"current_status": st, **extra})
            self.assertEqual(patch_resp.status_code, 200)

        hist_resp = client_a.get(f"/api/applications/{app_id}/history")
        self.assertEqual(hist_resp.status_code, 200)
        history = json.loads(hist_resp.data)["history"]
        self.assertEqual(
            [h["new_status"] for h in history],
            ["Saved", "Preparing Application", "Applied", "Online Assessment"],
        )
        self.assertEqual(history[1]["previous_status"], "Saved")
        self.assertEqual(history[2]["previous_status"], "Preparing Application")

        # Strict User Isolation: Bob CANNOT view, modify, view history, or delete Alice's application
        self.assertEqual(client_b.get(f"/api/applications/{app_id}").status_code, 404)
        self.assertEqual(client_b.patch(f"/api/applications/{app_id}", json={"current_status": "Rejected"}).status_code, 404)
        self.assertEqual(client_b.get(f"/api/applications/{app_id}/history").status_code, 404)
        self.assertEqual(client_b.delete(f"/api/applications/{app_id}").status_code, 404)
        self.assertEqual(json.loads(client_b.get("/api/applications").data)["count"], 0)

        # Analytics check: with 1 submitted app (< 3), rate is hidden (None) to avoid misleading numbers
        an1 = json.loads(client_a.get("/api/applications/analytics?window=all").data)["analytics"]
        self.assertEqual(an1["total"], 1)
        self.assertEqual(an1["assessments"], 1)
        self.assertIsNone(an1["offer_rate"])
        self.assertEqual(len(an1["upcoming_assessments"]), 1)

        # Add 2 more submitted apps including 1 Offer -> sufficient_data_for_rates becomes True
        client_a.post("/api/applications", json={"company": "=EvilCo", "position": "SDE", "current_status": "Applied"})
        client_a.post("/api/applications", json={"company": "GoodCo", "position": "Intern", "current_status": "Offer Received"})
        an2 = json.loads(client_a.get("/api/applications/analytics?window=all").data)["analytics"]
        self.assertTrue(an2["sufficient_data_for_rates"])
        self.assertEqual(an2["offers"], 1)
        self.assertEqual(an2["offer_rate"], 33.3)

        # CSV export sanitizes formula injection
        csv_resp = client_a.get("/api/applications/export")
        self.assertEqual(csv_resp.status_code, 200)
        csv_rows = list(csv.reader(io.StringIO(csv_resp.data.decode("utf-8").lstrip("\ufeff"))))
        self.assertTrue(any(r[1] == "'=EvilCo" for r in csv_rows[1:]))

    def test_10_profile_recommendations_and_report_listing(self):
        client_p = app.test_client()
        self._register_and_login(client_p, "recuser@example.com", "Rec User")

        prof_resp = client_p.put("/api/profile", json={
            "preferred_domains": ["Software Engineering", "Backend Development"],
            "preferred_work_modes": ["Remote"],
            "preferred_employment_types": ["Internship"],
            "preferred_locations": ["Bengaluru", "India"],
            "resume_skills": ["python", "flask", "sql", "docker"],
            "experience_level": "Fresher",
        })
        self.assertEqual(prof_resp.status_code, 200)

        rec_resp = client_p.get("/api/opportunities/recommended")
        self.assertEqual(rec_resp.status_code, 200)
        rec_data = json.loads(rec_resp.data)
        self.assertIn("not guaranteed", rec_data["disclaimer"].lower())
        recs = rec_data["recommendations"]
        self.assertGreater(len(recs), 0)
        self.assertEqual(recs[0]["title"], "Python Developer Intern")
        self.assertGreater(len(recs[0]["match_reasons"]), 0)

        # Report incorrect listing
        rep_resp = client_p.post(f"/api/opportunities/{recs[0]['id']}/report", json={"reason": "Outdated stipend"})
        self.assertEqual(rep_resp.status_code, 201)

    def test_11_rate_limiter_enforced_when_enabled(self):
        auth.rate_limiter.reset()
        old_val = os.environ.get("CAREER_COMPASS_ENFORCE_RATE_LIMIT")
        os.environ["CAREER_COMPASS_ENFORCE_RATE_LIMIT"] = "1"
        try:
            for i in range(20):
                self.client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
            blocked = self.client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrongpassword"})
            self.assertEqual(blocked.status_code, 429)
        finally:
            if old_val is not None:
                os.environ["CAREER_COMPASS_ENFORCE_RATE_LIMIT"] = old_val
            auth.rate_limiter.reset()

    def test_12_ui_html_and_css_integrity(self):
        html = self.client.get("/").data.decode("utf-8")
        for panel_id in ("panel-dashboard", "panel-analyzer", "panel-explore", "panel-applications", "panel-analytics", "panel-profile"):
            self.assertIn(f'id="{panel_id}"', html)
        for p6_id in ("mainContent", "ovCompletenessCard", "scoreMethodologyBox", "candidateIntelCard", "profCompletenessWrap"):
            self.assertIn(f'id="{p6_id}"', html)
        self.assertIn('class="skip-link"', html)
        self.assertNotIn("fa-brain-circuit", html)
        self.assertNotIn("fa-file-check", html)
        with self.client.get("/static/css/style.css") as css_resp:
            css_text = css_resp.data.decode("utf-8")
            self.assertIn("[hidden]", css_text)
            self.assertIn(":focus-visible", css_text)
        self.assertNotIn("onclick=", html)
        self.assertNotIn("<script>", html)

    def test_13_security_hardening_rbac_csrf_idor_ssrf(self):
        # 1. Security headers & CSP without unsafe-inline script execution
        root_resp = self.client.get("/")
        self.assertEqual(root_resp.status_code, 200)
        csp = root_resp.headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("script-src 'self' 'unsafe-inline'", csp)
        self.assertEqual(root_resp.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(root_resp.headers.get("X-Frame-Options"), "SAMEORIGIN")
        self.assertEqual(root_resp.headers.get("Cross-Origin-Opener-Policy"), "same-origin")
        me_resp = self.client.get("/api/auth/me")
        self.assertIn("no-store", me_resp.headers.get("Cache-Control", ""))

        # 2. Weak passwords rejected & role mass-assignment prevented on registration
        weak_resp = self.client.post("/api/auth/register", json={
            "email": "weak@example.com", "full_name": "Weak User", "password": "alllowercase"
        })
        self.assertEqual(weak_resp.status_code, 400)

        c_user = app.test_client()
        reg_resp = c_user.post("/api/auth/register", json={
            "email": "privesc@example.com",
            "full_name": "Priv Esc",
            "password": "Password123!",
            "role": "admin",
        })
        self.assertEqual(reg_resp.status_code, 201)
        user_obj = json.loads(reg_resp.data)["user"]
        self.assertEqual(user_obj["role"], "user")
        stored_row = database.get_user_by_email("privesc@example.com")
        self.assertTrue(stored_row["password_hash"].startswith("scrypt:"))

        # Standard user cannot access admin sync or audit log routes (403)
        self.assertEqual(c_user.get("/api/admin/audit-logs").status_code, 403)
        self.assertEqual(c_user.post("/api/opportunities/sync/remotive").status_code, 403)

        # Admin user can inspect audit logs
        c_admin = app.test_client()
        admin_u = self._register_and_login(c_admin, "secadmin@example.com", "Sec Admin")
        database.set_user_role(admin_u["id"], "admin")
        audit_resp = c_admin.get("/api/admin/audit-logs")
        self.assertEqual(audit_resp.status_code, 200)
        self.assertIn("audit_logs", json.loads(audit_resp.data))

        # 3. Scan IDOR isolation between users & anonymous sessions
        scan_resp = c_user.post("/api/analyze", data={
            "target_role": "Data Engineer",
            "resume_text": "Priv Esc\npriv@example.com\nPython SQL Spark Airflow Snowflake PostgreSQL Docker Kubernetes",
        })
        self.assertEqual(scan_resp.status_code, 200)
        scan_id = json.loads(scan_resp.data)["scan_id"]

        self.assertEqual(c_admin.get(f"/api/history/{scan_id}").status_code, 404)
        self.assertEqual(c_admin.delete(f"/api/history/{scan_id}").status_code, 404)
        anon_client = app.test_client()
        self.assertEqual(anon_client.get(f"/api/history/{scan_id}").status_code, 404)
        self.assertEqual(json.loads(anon_client.get("/api/history").data)["scans"], [])

        # 4. Cross-origin POST & CSRF protection when enforced
        bad_origin_resp = c_user.post(
            "/api/applications",
            headers={"Origin": "https://evil.example.net"},
            json={"company": "Evil", "position": "Dev"},
        )
        self.assertEqual(bad_origin_resp.status_code, 403)

        old_csrf = app.config.get("CSRF_ENABLED")
        app.config["CSRF_ENABLED"] = True
        try:
            csrf_fail = c_user.post("/api/applications", json={"company": "Acme", "position": "Intern"})
            self.assertEqual(csrf_fail.status_code, 403)
            tok = json.loads(c_user.get("/api/auth/csrf").data)["csrf_token"]
            csrf_ok = c_user.post(
                "/api/applications",
                headers={"X-CSRF-Token": tok},
                json={"company": "Acme", "position": "Intern"},
            )
            self.assertEqual(csrf_ok.status_code, 201)
        finally:
            if old_csrf is None:
                app.config.pop("CSRF_ENABLED", None)
            else:
                app.config["CSRF_ENABLED"] = old_csrf

        # 5. SSRF protection & API key error sanitization
        self.assertFalse(auth.is_safe_external_fetch_url("http://127.0.0.1:8080/feed.xml"))
        self.assertFalse(auth.is_safe_external_fetch_url("http://169.254.169.254/latest/meta-data/"))
        self.assertFalse(auth.is_safe_external_fetch_url("http://10.0.0.1/internal"))
        sanitized = sync_service._sanitize_error_text(
            "Error calling https://api.adzuna.com/v1/api/jobs/in/search/1?app_id=SECRETID&app_key=SECRETKEY"
        )
        self.assertNotIn("SECRETID", sanitized)
        self.assertNotIn("SECRETKEY", sanitized)

        # 6. File signature / upload validation
        spoof_pdf = self.client.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"<script>alert(1)</script>"), "xss.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(spoof_pdf.status_code, 400)
        spoof_docx = self.client.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"not-a-zip"), "evil.docx")},
            content_type="multipart/form-data",
        )
        self.assertEqual(spoof_docx.status_code, 400)
        bin_txt = self.client.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"\x7fELF\x00\x00binary"), "bin.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bin_txt.status_code, 400)

    def test_14_phase1_scan_privacy_and_isolation(self):
        resume_a = (
            "Anon Alpha\nanon.alpha@example.com | +91 9876543211\n"
            "SKILLS: Python, SQL, Spark, Airflow, Snowflake, Docker, PostgreSQL\n"
            "• Built data pipelines processing 50k records/day."
        )
        resume_b = (
            "Anon Beta\nanon.beta@example.com | +91 9123456789\n"
            "SKILLS: React, Node.js, TypeScript, Express, MongoDB, PostgreSQL\n"
            "• Engineered REST APIs with 99.9% uptime."
        )

        # Insert a legacy unscoped scan (user_id=NULL, session_token=NULL) to verify nobody can view/delete it
        legacy_scan_id = database.save_scan(
            user_name="Legacy Candidate",
            target_role="Data Engineer",
            ats_score=61.0,
            readiness_score=64.0,
            details={"filename": "legacy.pdf", "skills": ["python", "sql"], "analysis_result": {"ats_score": 61.0}},
            user_id=None,
            session_token=None,
        )

        anon_a = app.test_client()
        anon_b = app.test_client()

        resp_a = anon_a.post("/api/analyze", data={"target_role": "Data Engineer", "resume_text": resume_a})
        resp_b = anon_b.post("/api/analyze", data={"target_role": "Full Stack Developer", "resume_text": resume_b})
        self.assertEqual(resp_a.status_code, 200)
        self.assertEqual(resp_b.status_code, 200)
        scan_a_id = json.loads(resp_a.data)["scan_id"]
        scan_b_id = json.loads(resp_b.data)["scan_id"]

        # Anonymous user A CANNOT access anonymous user B's scan or legacy unscoped scan
        self.assertEqual(anon_a.get(f"/api/history/{scan_b_id}").status_code, 404)
        self.assertEqual(anon_a.get(f"/api/history/{legacy_scan_id}").status_code, 404)
        hist_a_ids = [s["id"] for s in json.loads(anon_a.get("/api/history").data)["scans"]]
        self.assertIn(scan_a_id, hist_a_ids)
        self.assertNotIn(scan_b_id, hist_a_ids)
        self.assertNotIn(legacy_scan_id, hist_a_ids)

        # Anonymous user A CANNOT delete anonymous user B's scan or legacy scan
        self.assertEqual(anon_a.delete(f"/api/history/{scan_b_id}").status_code, 404)
        self.assertEqual(anon_a.delete(f"/api/history/{legacy_scan_id}").status_code, 404)
        # Anonymous user B still retains access to their own scan
        self.assertEqual(anon_b.get(f"/api/history/{scan_b_id}").status_code, 200)

        # Authenticated user X CANNOT access/delete anonymous user B's scan or legacy unscoped scan
        auth_x = app.test_client()
        auth_y = app.test_client()
        self._register_and_login(auth_x, "phase1_x@example.com", "User X")
        self._register_and_login(auth_y, "phase1_y@example.com", "User Y")

        self.assertEqual(auth_x.get(f"/api/history/{scan_b_id}").status_code, 404)
        self.assertEqual(auth_x.delete(f"/api/history/{scan_b_id}").status_code, 404)
        self.assertEqual(auth_x.get(f"/api/history/{legacy_scan_id}").status_code, 404)
        self.assertEqual(auth_x.delete(f"/api/history/{legacy_scan_id}").status_code, 404)
        self.assertEqual(json.loads(auth_x.get("/api/history").data)["scans"], [])

        # Authenticated user X creates own scan -> X can access/delete it, Y cannot access/delete it
        own_resp = auth_x.post("/api/analyze", data={"target_role": "Data Engineer", "resume_text": resume_a})
        self.assertEqual(own_resp.status_code, 200)
        own_scan_id = json.loads(own_resp.data)["scan_id"]

        own_detail = auth_x.get(f"/api/history/{own_scan_id}")
        self.assertEqual(own_detail.status_code, 200)
        self.assertTrue(json.loads(own_detail.data)["scan"]["has_full_report"])
        self.assertEqual(auth_y.get(f"/api/history/{own_scan_id}").status_code, 404)
        self.assertEqual(auth_y.delete(f"/api/history/{own_scan_id}").status_code, 404)

        # Ownership tokens must NEVER leak in API responses or DAL dicts, and DB stores hashed token only
        raw_texts = [
            resp_a.data.decode("utf-8"),
            anon_a.get("/api/history").data.decode("utf-8"),
            anon_a.get(f"/api/history/{scan_a_id}").data.decode("utf-8"),
            anon_a.get("/api/auth/me").data.decode("utf-8"),
            anon_a.get("/api/opportunities/recommended").data.decode("utf-8"),
        ]
        for body in raw_texts:
            self.assertNotIn("session_token", body)
            self.assertNotIn("guest_token", body)
        with anon_a.session_transaction() as sess:
            raw_guest_tok = sess.get("guest_token")
            self.assertTrue(raw_guest_tok and len(raw_guest_tok) >= 32)
            for body in raw_texts:
                self.assertNotIn(raw_guest_tok, body)
        conn = database.get_db()
        db_row = conn.execute("SELECT user_id, session_token FROM scans WHERE id = ?", (scan_a_id,)).fetchone()
        conn.close()
        self.assertIsNone(db_row["user_id"])
        self.assertNotEqual(db_row["session_token"], raw_guest_tok)
        self.assertEqual(len(db_row["session_token"]), 64)  # SHA-256 hex digest
        self.assertNotIn("session_token", database.get_scan_by_id(own_scan_id, user_id=database.get_user_by_email("phase1_x@example.com")["id"]))

        # Same-session anonymous scan claim on login clears DB session_token and blocks subsequent guest access after logout
        self._register_and_login(anon_a, "claimed@example.com", "Claimed User")
        claimed_hist_ids = [s["id"] for s in json.loads(anon_a.get("/api/history").data)["scans"]]
        self.assertIn(scan_a_id, claimed_hist_ids)
        conn = database.get_db()
        claimed_row = conn.execute("SELECT user_id, session_token FROM scans WHERE id = ?", (scan_a_id,)).fetchone()
        conn.close()
        self.assertIsNotNone(claimed_row["user_id"])
        self.assertIsNone(claimed_row["session_token"])
        anon_a.post("/api/auth/logout")
        self.assertEqual(anon_a.get(f"/api/history/{scan_a_id}").status_code, 404)

        # Authenticated user X can delete own scan cleanly
        self.assertEqual(auth_x.delete(f"/api/history/{own_scan_id}").status_code, 200)
        self.assertEqual(auth_x.get(f"/api/history/{own_scan_id}").status_code, 404)

    def test_15_phase2_recommendation_engine(self):
        """Verify Phase 2 eligibility filtering, calibrated scoring, dedup, pagination, and explanations."""
        import recommender
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        recent_iso = now.strftime("%Y-%m-%d")
        old_iso = (now - timedelta(days=14)).strftime("%Y-%m-%d")
        future_deadline = (now + timedelta(days=20)).strftime("%Y-%m-%d")
        expired_deadline = (now - timedelta(days=2)).strftime("%Y-%m-%d")

        conn = database.get_db()
        previously_active = [
            row["id"]
            for row in conn.execute("SELECT id FROM opportunities WHERE is_active = 1").fetchall()
        ]
        conn.execute("UPDATE opportunities SET is_active = 0")
        conn.commit()

        tag_to_id = {}

        def insert_opp(**kwargs):
            key = kwargs["key"]
            title = kwargs["title"]
            exp_req = kwargs.get("experience_required", "Fresher")
            exp_min = kwargs.get("experience_min_years")
            exp_max = kwargs.get("experience_max_years")
            if exp_min is None and exp_req == "Fresher":
                exp_min, exp_max = 0.0, 1.0
            elif exp_min is None and exp_req == "1-2 years":
                exp_min, exp_max = 1.0, 2.0
            elif exp_min is None and exp_req == "3+ years":
                exp_min, exp_max = 3.0, None
            cur = conn.execute(
                """
                INSERT INTO opportunities (
                    external_id, dedup_key, title, normalized_title, company_name,
                    description, responsibilities, employment_type, work_mode, location,
                    geo_eligibility, domain, required_skills, experience_required,
                    experience_min_years, experience_max_years, source_id, source_name,
                    original_listing_url, application_url, posted_at, deadline,
                    first_seen_at, last_verified_at, last_synced_at,
                    is_active, verification_status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    key,
                    kwargs.get("dedup_key", f"dk-{key}"),
                    title,
                    title.lower(),
                    kwargs.get("company_name", "TestCorp"),
                    kwargs.get("description", ""),
                    kwargs.get("responsibilities", ""),
                    kwargs.get("employment_type", "Internship"),
                    kwargs.get("work_mode", "Remote"),
                    kwargs.get("location", "India"),
                    kwargs.get("geo_eligibility", ""),
                    kwargs.get("domain", "Backend Development"),
                    kwargs.get("required_skills", "[]"),
                    exp_req,
                    exp_min,
                    exp_max,
                    kwargs.get("source_id", "remotive"),
                    kwargs.get("source_name", "Remotive"),
                    kwargs.get("original_listing_url", f"https://example.com/jobs/{key}"),
                    kwargs.get("application_url", f"https://example.com/apply/{key}"),
                    kwargs.get("posted_at", recent_iso),
                    kwargs.get("deadline"),
                    now.isoformat(),
                    now.isoformat(),
                    now.isoformat(),
                    kwargs.get("is_active", 1),
                    kwargs.get("verification_status", "verified"),
                ),
            )
            tag_to_id[key] = cur.lastrowid
            return cur.lastrowid

        try:
            # 1 & 2: Strong role match vs weak role match & no single generic-word inflation
            strong_role = recommender._score_role_match(
                ["Backend Developer"], "Backend Developer Intern", "Backend Development"
            )
            self.assertEqual(strong_role[1], "strong")
            self.assertGreaterEqual(strong_role[0], 18.0)

            generic_only = recommender._score_role_match(
                ["Backend Developer"], "Cloud Operations Developer", "Cloud Computing"
            )
            self.assertEqual(generic_only[0], 0.0)
            self.assertEqual(generic_only[1], "none")

            weak_role = recommender._score_role_match(
                ["Machine Learning Engineer"], "Machine Learning Analyst", "Data Analytics"
            )
            self.assertEqual(weak_role[1], "weak")
            self.assertLess(weak_role[0], strong_role[0])

            # Seed controlled fixtures
            insert_opp(
                key="p2-strong-role",
                title="Backend Developer Intern",
                company_name="NovaStack",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description=(
                    "Required skills: Python, Flask, SQL, Docker. "
                    "Good to have: Redis. Eligible batch: 2027."
                ),
                required_skills=json.dumps(["python", "flask", "sql", "docker", "redis"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-skill-gap",
                title="Python Backend Intern",
                company_name="GapStack",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description=(
                    "Required skills: Python, Flask, Kubernetes, GraphQL. "
                    "Preferred: Docker, Redis. Class of 2027."
                ),
                required_skills=json.dumps(
                    ["python", "flask", "kubernetes", "graphql", "docker", "redis"]
                ),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-grad-mismatch",
                title="Backend Developer Intern (2025 Batch)",
                company_name="BatchCo",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description="Strictly for 2025 batch passouts. Python, Flask, SQL.",
                required_skills=json.dumps(["python", "flask", "sql"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-grad-unknown",
                title="Flask Backend Intern",
                company_name="OpenGradCo",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description="Build Flask REST APIs with Python, SQL, and Docker.",
                required_skills=json.dumps(["python", "flask", "sql", "docker"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-exp-mismatch",
                title="Senior Backend Engineer",
                company_name="SeniorCo",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="3+ years",
                description="Minimum 4+ years experience in Python, Flask, SQL.",
                required_skills=json.dumps(["python", "flask", "sql"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-fulltime-role",
                title="Backend Software Engineer",
                company_name="ScaleSoft",
                employment_type="Full-time",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="1-2 years",
                description="Full-time Python, Flask, SQL, Docker role.",
                required_skills=json.dumps(["python", "flask", "sql", "docker"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-remote-us",
                title="Backend Developer Intern",
                company_name="USRemoteCo",
                employment_type="Internship",
                work_mode="Remote",
                location="Remote (US Only)",
                geo_eligibility="US Only",
                domain="Backend Development",
                experience_required="Fresher",
                description="Remote internship. Must be authorized to work in the United States.",
                required_skills=json.dumps(["python", "flask", "sql", "docker"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-onsite-blr",
                title="Backend Developer Intern",
                company_name="BlrTech",
                employment_type="Internship",
                work_mode="On-site",
                location="Bengaluru, Karnataka, India",
                domain="Backend Development",
                experience_required="Fresher",
                description="On-site internship in Bengaluru. Python, Flask, SQL, Docker.",
                required_skills=json.dumps(["python", "flask", "sql", "docker"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-onsite-mumbai",
                title="Backend Developer Intern",
                company_name="MumbaiTech",
                employment_type="Internship",
                work_mode="On-site",
                location="Mumbai",
                domain="Backend Development",
                experience_required="Fresher",
                description="On-site internship in Mumbai. Python, Flask, SQL, Docker.",
                required_skills=json.dumps(["python", "flask", "sql", "docker"]),
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-expired",
                title="Backend Developer Intern",
                company_name="ExpiredCo",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description="Python, Flask, SQL, Docker. Batch 2027.",
                required_skills=json.dumps(["python", "flask", "sql", "docker"]),
                posted_at=recent_iso,
                deadline=expired_deadline,
            )
            # 12: Duplicate opportunity across two sources
            insert_opp(
                key="p2-dup-1",
                title="API Developer Intern",
                company_name="AcmeCloud",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description="Python, Flask, SQL. Batch 2027.",
                required_skills=json.dumps(["python", "flask", "sql"]),
                source_id="remotive",
                source_name="Remotive",
                dedup_key="acmecloud|api developer intern|internship",
                posted_at=recent_iso,
                deadline=future_deadline,
            )
            insert_opp(
                key="p2-dup-2",
                title="API Developer Intern",
                company_name="AcmeCloud",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description="Python, Flask, SQL. Batch 2027.",
                required_skills=json.dumps(["python", "flask", "sql"]),
                source_id="himalayas",
                source_name="Himalayas",
                dedup_key="acmecloud|api developer intern|internship",
                posted_at=recent_iso,
                deadline=future_deadline,
            )

            # 13: Older relevant opportunity buried beyond 220 newer rows
            for idx in range(225):
                insert_opp(
                    key=f"p2-filler-{idx:03d}",
                    title=f"Visual Designer #{idx}",
                    company_name=f"DesignCo{idx}",
                    employment_type="Internship",
                    work_mode="Remote",
                    location="India",
                    domain="UI/UX Design",
                    experience_required="Fresher",
                    description="Figma, prototyping, typography, wireframes.",
                    required_skills=json.dumps(["figma"]),
                    posted_at=recent_iso,
                    deadline=future_deadline,
                )
            insert_opp(
                key="p2-older-relevant",
                title="Backend Engineer Intern",
                company_name="DeepArchive",
                employment_type="Internship",
                work_mode="Remote",
                location="India",
                domain="Backend Development",
                experience_required="Fresher",
                description="Python, Flask, SQL, Docker backend work. Batch 2027.",
                required_skills=json.dumps(["python", "flask", "sql", "docker"]),
                posted_at=old_iso,
                deadline=future_deadline,
            )
            conn.commit()

            intern_profile = {
                "preferred_roles": ["Backend Developer"],
                "preferred_domains": ["Backend Development"],
                "preferred_employment_types": ["Internship"],
                "preferred_work_modes": ["Remote"],
                "preferred_locations": ["India"],
                "resume_skills": ["python", "flask", "sql", "docker"],
                "experience_level": "Fresher",
                "graduation_year": 2027,
            }
            res = recommender.compute_recommendations(intern_profile, limit=25)
            recs = res["recommendations"]
            rec_ids = [r["id"] for r in recs]
            by_id = {r["id"]: r for r in recs}

            # 3: Matching & missing required skills (preferred-only skills not flagged as missing required)
            self.assertIn(tag_to_id["p2-strong-role"], rec_ids)
            self.assertIn(tag_to_id["p2-skill-gap"], rec_ids)
            self.assertGreater(
                by_id[tag_to_id["p2-strong-role"]]["match_score"],
                by_id[tag_to_id["p2-skill-gap"]]["match_score"],
            )
            gap_rec = by_id[tag_to_id["p2-skill-gap"]]
            self.assertIn("python", gap_rec["matching_skills"])
            self.assertIn("flask", gap_rec["matching_skills"])
            self.assertIn("docker", gap_rec["matching_skills"])
            self.assertIn("kubernetes", gap_rec["missing_required_skills"])
            self.assertIn("graphql", gap_rec["missing_required_skills"])
            self.assertNotIn("redis", gap_rec["missing_required_skills"])

            # 4 & 5: Graduation-year mismatch excluded; unknown graduation year retained as unverified
            self.assertNotIn(tag_to_id["p2-grad-mismatch"], rec_ids)
            self.assertIn(tag_to_id["p2-grad-unknown"], rec_ids)
            self.assertEqual(
                by_id[tag_to_id["p2-grad-unknown"]]["eligibility_status"],
                "eligible_unverified",
            )

            # 6: Experience mismatch excluded
            self.assertNotIn(tag_to_id["p2-exp-mismatch"], rec_ids)

            # 7: Internship preference excludes full-time
            self.assertNotIn(tag_to_id["p2-fulltime-role"], rec_ids)

            # 9: Remote preference excludes On-site and US-only Remote
            self.assertNotIn(tag_to_id["p2-onsite-blr"], rec_ids)
            self.assertNotIn(tag_to_id["p2-remote-us"], rec_ids)

            # 11: Expired opportunity excluded
            self.assertNotIn(tag_to_id["p2-expired"], rec_ids)

            # 12: Duplicate opportunity deduplicated to a single recommendation
            dup_hits = [
                rid for rid in rec_ids if rid in (tag_to_id["p2-dup-1"], tag_to_id["p2-dup-2"])
            ]
            self.assertEqual(len(dup_hits), 1)

            # 13: Older relevant opportunity beyond 200-record window still retrieved & ranked
            self.assertIn(tag_to_id["p2-older-relevant"], rec_ids)

            # 8: Full-time preference includes Full-time and excludes Internship
            ft_profile = {
                "preferred_roles": ["Backend Software Engineer"],
                "preferred_domains": ["Backend Development"],
                "preferred_employment_types": ["Full-time"],
                "preferred_work_modes": ["Remote"],
                "preferred_locations": ["India"],
                "resume_skills": ["python", "flask", "sql", "docker"],
                "experience_level": "1-2 years",
                "graduation_year": None,
            }
            ft_ids = [r["id"] for r in recommender.compute_recommendations(ft_profile, limit=25)["recommendations"]]
            self.assertIn(tag_to_id["p2-fulltime-role"], ft_ids)
            self.assertNotIn(tag_to_id["p2-strong-role"], ft_ids)

            # 10: Location mismatch excluded for On-site Bengaluru preference
            onsite_profile = {
                "preferred_roles": ["Backend Developer"],
                "preferred_domains": ["Backend Development"],
                "preferred_employment_types": ["Internship"],
                "preferred_work_modes": ["On-site"],
                "preferred_locations": ["Bengaluru"],
                "resume_skills": ["python", "flask", "sql", "docker"],
                "experience_level": "Fresher",
                "graduation_year": None,
            }
            onsite_ids = [r["id"] for r in recommender.compute_recommendations(onsite_profile, limit=25)["recommendations"]]
            self.assertIn(tag_to_id["p2-onsite-blr"], onsite_ids)
            self.assertNotIn(tag_to_id["p2-onsite-mumbai"], onsite_ids)

            # 14: Explainable recommendation output + live /api/opportunities/recommended contract
            client = app.test_client()
            self._register_and_login(client, "phase2user@example.com", "Phase Two User")
            put_res = client.put(
                "/api/profile",
                json={
                    "preferred_roles": ["Backend Developer"],
                    "preferred_domains": ["Backend Development"],
                    "preferred_employment_types": ["Internship"],
                    "preferred_work_modes": ["Remote"],
                    "preferred_locations": ["India"],
                    "resume_skills": ["python", "flask", "sql", "docker"],
                    "experience_level": "Fresher",
                    "graduation_year": 2027,
                },
            )
            self.assertEqual(put_res.status_code, 200)
            api_res = client.get("/api/opportunities/recommended")
            self.assertEqual(api_res.status_code, 200)
            api_data = json.loads(api_res.data)
            self.assertIn("recommendations", api_data)
            self.assertIn("eligibility_summary", api_data)
            self.assertIn("disclaimer", api_data)
            self.assertGreater(len(api_data["recommendations"]), 0)
            top = api_data["recommendations"][0]
            self.assertGreaterEqual(top["match_score"], 0.0)
            self.assertLessEqual(top["match_score"], 100.0)
            for field in (
                "match_score",
                "matching_skills",
                "missing_required_skills",
                "role_relevance",
                "eligibility_status",
                "eligibility_notes",
                "score_breakdown",
                "match_reasons",
                "is_estimated_match",
            ):
                self.assertIn(field, top)
            self.assertIn(top["eligibility_status"], ("eligible", "eligible_unverified"))
            self.assertTrue(top["is_estimated_match"])
        finally:
            conn.execute("DELETE FROM opportunities WHERE external_id LIKE 'p2-%'")
            if previously_active:
                placeholders = ", ".join("?" for _ in previously_active)
                conn.execute(
                    f"UPDATE opportunities SET is_active = 1 WHERE id IN ({placeholders})",
                    previously_active,
                )
            conn.commit()
            conn.close()

    def test_16_phase3_aggregation_and_data_quality(self):
        """Verify Phase 3 standardization, dedup, retries, pagination, incremental sync, lifecycle states, and Phase 2 compatibility."""
        import recommender

        now = datetime.now(timezone.utc)
        recent_iso = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        old_verified_iso = (now - timedelta(days=9)).strftime("%Y-%m-%dT%H:%M:%SZ")
        two_days_ago_iso = (now - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        future_deadline = (now + timedelta(days=25)).strftime("%Y-%m-%d")
        past_deadline = (now - timedelta(days=3)).strftime("%Y-%m-%d")

        conn = database.get_db()
        prev_active = [r["id"] for r in conn.execute("SELECT id FROM opportunities WHERE is_active = 1").fetchall()]
        conn.execute("UPDATE opportunities SET is_active = 0")
        conn.commit()
        conn.close()

        try:
            # 1, 2, 3: Valid ingestion, missing optional fields (never fabricated), and malformed record isolation
            batch_basic = [
                None,
                "not-a-dict",
                {"external_id": "p3-missing-fields", "title": "No Company"},
                {
                    "external_id": "p3-bad-url",
                    "title": "XSS Job",
                    "company_name": "BadCo",
                    "source_id": "remotive",
                    "original_listing_url": "javascript:alert(1)",
                },
                {
                    "external_id": "p3-valid-1",
                    "title": "Python &amp; Cloud Engineer (Remote)",
                    "company_name": "CloudForge Labs",
                    "description": "<p>Build Flask &amp; AWS microservices. Eligible: Class of 2027.</p>",
                    "employment_type": "Graduate Program",
                    "work_mode": "Remote",
                    "location": "Remote - India",
                    "stipend_min": 45000,
                    "stipend_max": 55000,
                    "currency": "INR",
                    "source_id": "remotive",
                    "source_name": "Remotive",
                    "original_listing_url": "https://remotive.com/jobs/p3-valid-1",
                    "application_url": "https://careers.cloudforge.example.com/apply/101",
                    "company_career_url": "https://careers.cloudforge.example.com",
                    "posted_at": recent_iso,
                    "deadline": future_deadline,
                },
                {
                    "external_id": "p3-minimal-1",
                    "title": "Data Trainee",
                    "company_name": "BareMinimalCo",
                    "stipend_min": "not-a-number",
                    "required_skills": "not-a-list",
                    "source_id": "arbeitnow",
                    "source_name": "Arbeitnow",
                    "original_listing_url": "https://www.arbeitnow.com/jobs/p3-minimal-1",
                },
            ]
            res_basic = opportunity_aggregator.upsert_source_batch("remotive", batch_basic)
            self.assertEqual(res_basic["rejected"], 4)
            self.assertEqual(res_basic["new"], 2)

            conn = database.get_db()
            r_valid = database.get_discovered_opportunity_by_id(
                conn.execute("SELECT id FROM opportunities WHERE external_id = 'p3-valid-1'").fetchone()["id"]
            )
            r_min = database.get_discovered_opportunity_by_id(
                conn.execute("SELECT id FROM opportunities WHERE external_id = 'p3-minimal-1'").fetchone()["id"]
            )
            conn.close()

            self.assertEqual(r_valid["title"], "Python & Cloud Engineer (Remote)")
            self.assertEqual(r_valid["employment_type"], "Graduate Program")
            self.assertEqual(r_valid["work_mode"], "Remote")
            self.assertEqual(r_valid["graduation_years"], [2027])
            self.assertEqual(r_valid["lifecycle_status"], "active")
            self.assertEqual(r_valid["verification_status"], "verified")
            self.assertEqual(r_valid["application_url"], "https://careers.cloudforge.example.com/apply/101")
            self.assertTrue(r_valid["canonical_application_url"].endswith("/apply/101"))

            # Missing optional fields preserved honestly as unknown / None / []
            self.assertIsNone(r_min["deadline"])
            self.assertIsNone(r_min["posted_at"])
            self.assertIsNone(r_min["stipend_min"])
            self.assertEqual(r_min["compensation_period"], "unknown")
            self.assertEqual(r_min["experience_required"], "Not specified")
            self.assertEqual(r_min["work_mode"], "Not specified")
            self.assertEqual(r_min["employment_type"], "Unknown")
            self.assertEqual(r_min["graduation_years"], [])

            # 4, 5, 11, 12: Duplicate URLs (tracking params), cross-platform slight title/company variations,
            # attribution preservation, and application_url preservation
            res_url1 = opportunity_aggregator.upsert_source_batch("lever", [{
                "external_id": "p3-url-lever-1",
                "title": "Backend Developer Intern",
                "company_name": "NexusCloud Pvt. Ltd.",
                "description": "Python, Flask, SQL.",
                "employment_type": "Internship",
                "work_mode": "",
                "location": "Bengaluru, Karnataka, India",
                "source_id": "lever",
                "source_name": "Official Company Career Pages (Lever)",
                "original_listing_url": "https://jobs.lever.co/nexuscloud/req-777",
                "application_url": "https://jobs.lever.co/nexuscloud/req-777/apply",
                "posted_at": recent_iso,
            }])
            self.assertEqual(res_url1["new"], 1)

            # Same listing via another source with tracking query params, http vs https, www., and slightly altered title
            res_dup_url = opportunity_aggregator.upsert_source_batch("himalayas", [{
                "external_id": "p3-url-him-1",
                "title": "Backend Developer (Remote) - Intern",
                "company_name": "NexusCloud Inc.",
                "description": "Python, Flask, SQL, Docker microservices.",
                "employment_type": "Internship",
                "work_mode": "Remote",
                "location": "Bangalore, India",
                "deadline": future_deadline,
                "source_id": "himalayas",
                "source_name": "Himalayas",
                "original_listing_url": "https://himalayas.app/jobs/p3-nexus-backend",
                "application_url": "http://www.jobs.lever.co/nexuscloud/req-777/apply/?utm_source=himalayas&gh_src=agg",
                "posted_at": recent_iso,
            }])
            self.assertEqual(res_dup_url["new"], 0)
            self.assertEqual(res_dup_url["updated"], 1)

            conn = database.get_db()
            merged_rows = conn.execute(
                "SELECT id FROM opportunities WHERE external_id IN ('p3-url-lever-1', 'p3-url-him-1')"
            ).fetchall()
            self.assertEqual(len(merged_rows), 1)
            merged_opp = database.get_discovered_opportunity_by_id(merged_rows[0]["id"])
            conn.close()

            # Primary application_url preserved, missing work_mode/deadline enriched, cross-source attribution stored
            self.assertEqual(merged_opp["application_url"], "https://jobs.lever.co/nexuscloud/req-777/apply")
            self.assertEqual(merged_opp["work_mode"], "Remote")
            self.assertEqual(merged_opp["deadline"], future_deadline)
            self.assertIn("docker", merged_opp["required_skills"])
            self.assertTrue(
                any(
                    a.get("source_id") == "himalayas"
                    and a.get("original_listing_url") == "https://himalayas.app/jobs/p3-nexus-backend"
                    and a.get("application_url") == "http://www.jobs.lever.co/nexuscloud/req-777/apply/?utm_source=himalayas&gh_src=agg"
                    for a in merged_opp["also_seen_on"]
                )
            )

            # 6: Similar but distinct vacancies MUST NOT merge
            distinct_batch = [
                {
                    "external_id": "p3-dist-1",
                    "title": "Platform Engineer I",
                    "company_name": "CoreSystems",
                    "employment_type": "Full-time",
                    "location": "Bengaluru, India",
                    "source_id": "greenhouse",
                    "source_name": "Greenhouse",
                    "original_listing_url": "https://boards.greenhouse.io/coresystems/jobs/1",
                    "application_url": "https://boards.greenhouse.io/coresystems/jobs/1",
                },
                {
                    "external_id": "p3-dist-2",
                    "title": "Platform Engineer II",
                    "company_name": "CoreSystems",
                    "employment_type": "Full-time",
                    "location": "Bengaluru, India",
                    "source_id": "greenhouse",
                    "source_name": "Greenhouse",
                    "original_listing_url": "https://boards.greenhouse.io/coresystems/jobs/2",
                    "application_url": "https://boards.greenhouse.io/coresystems/jobs/2",
                },
                {
                    "external_id": "p3-dist-3",
                    "title": "Account Executive, AI Sales",
                    "company_name": "Stripe",
                    "employment_type": "Full-time",
                    "location": "San Francisco, CA",
                    "source_id": "greenhouse",
                    "source_name": "Greenhouse",
                    "original_listing_url": "https://stripe.com/jobs/search?gh_jid=90001",
                    "application_url": "https://stripe.com/jobs/search?gh_jid=90001",
                },
                {
                    "external_id": "p3-dist-4",
                    "title": "Account Executive, AI Sales",
                    "company_name": "Stripe",
                    "employment_type": "Full-time",
                    "location": "San Francisco, CA",
                    "source_id": "greenhouse",
                    "source_name": "Greenhouse",
                    "original_listing_url": "https://stripe.com/jobs/search?gh_jid=90002",
                    "application_url": "https://stripe.com/jobs/search?gh_jid=90002",
                },
                {
                    # Different roles sharing generic /careers URL MUST stay separate
                    "external_id": "p3-portal-fe",
                    "title": "Frontend Developer Intern",
                    "company_name": "PortalCo",
                    "employment_type": "Internship",
                    "source_id": "remotive",
                    "source_name": "Remotive",
                    "original_listing_url": "https://portalco.example.com/fe-intern",
                    "application_url": "https://portalco.example.com/careers",
                },
                {
                    "external_id": "p3-portal-be",
                    "title": "Backend Developer Intern",
                    "company_name": "PortalCo",
                    "employment_type": "Internship",
                    "source_id": "arbeitnow",
                    "source_name": "Arbeitnow",
                    "original_listing_url": "https://portalco.example.com/be-intern",
                    "application_url": "https://portalco.example.com/careers",
                },
            ]
            res_dist = opportunity_aggregator.upsert_source_batch("greenhouse", distinct_batch)
            self.assertEqual(res_dist["new"], 6)

            # 7: Expired opportunity & Repost reactivation (preserving first_seen_at)
            opportunity_aggregator.upsert_source_batch("jobicy", [{
                "external_id": "p3-repost-old",
                "title": "MLOps Intern",
                "company_name": "VectorOps",
                "employment_type": "Internship",
                "location": "India",
                "source_id": "jobicy",
                "source_name": "Jobicy",
                "original_listing_url": "https://jobicy.com/jobs/p3-repost-old",
                "deadline": past_deadline,
            }])
            conn = database.get_db()
            exp_row = dict(conn.execute("SELECT * FROM opportunities WHERE external_id = 'p3-repost-old'").fetchone())
            conn.close()
            self.assertEqual(exp_row["is_active"], 0)
            self.assertEqual(exp_row["lifecycle_status"], "expired")
            self.assertEqual(exp_row["verification_status"], "expired")

            repost_res = opportunity_aggregator.upsert_source_batch("jobicy", [{
                "external_id": "p3-repost-new",
                "title": "MLOps Intern",
                "company_name": "VectorOps",
                "employment_type": "Internship",
                "location": "India",
                "source_id": "jobicy",
                "source_name": "Jobicy",
                "original_listing_url": "https://jobicy.com/jobs/p3-repost-new",
                "application_url": "https://vectorops.example.com/apply/mlops",
                "deadline": future_deadline,
                "posted_at": recent_iso,
            }])
            self.assertEqual(repost_res["updated"], 1)
            conn = database.get_db()
            repost_row = dict(conn.execute("SELECT * FROM opportunities WHERE id = ?", (exp_row["id"],)).fetchone())
            conn.close()
            self.assertEqual(repost_row["is_active"], 1)
            self.assertEqual(repost_row["lifecycle_status"], "active")
            self.assertGreaterEqual(repost_row["repost_count"], 1)
            self.assertEqual(repost_row["first_seen_at"], exp_row["first_seen_at"])
            self.assertEqual(repost_row["application_url"], "https://vectorops.example.com/apply/mlops")

            # 13: Stale listing (>7d unverified) and 2-strike reliable closure on authoritative complete snapshots
            opportunity_aggregator.upsert_source_batch("ashby", [
                {
                    "external_id": "p3-ashby-keep",
                    "title": "Founding Systems Engineer",
                    "company_name": "KeepCo",
                    "employment_type": "Full-time",
                    "source_id": "ashby",
                    "source_name": "Ashby",
                    "original_listing_url": "https://jobs.ashbyhq.com/keepco/1",
                },
                {
                    "external_id": "p3-ashby-vanish",
                    "title": "Closing Soon Engineer",
                    "company_name": "VanishCo",
                    "employment_type": "Full-time",
                    "source_id": "ashby",
                    "source_name": "Ashby",
                    "original_listing_url": "https://jobs.ashbyhq.com/vanishco/2",
                },
            ], complete_snapshot=True)
            conn = database.get_db()
            conn.execute(
                "UPDATE opportunities SET last_verified_at = ? WHERE external_id = 'p3-ashby-keep'",
                (old_verified_iso,),
            )
            conn.commit()
            conn.close()

            opportunity_aggregator.refresh_freshness_and_expirations()
            conn = database.get_db()
            stale_row = dict(conn.execute("SELECT lifecycle_status, verification_status, is_active FROM opportunities WHERE external_id = 'p3-ashby-keep'").fetchone())
            conn.close()
            self.assertEqual(stale_row["lifecycle_status"], "unverified")
            self.assertEqual(stale_row["verification_status"], "stale")
            self.assertEqual(stale_row["is_active"], 1)

            # Complete snapshot omits p3-ashby-vanish once -> unverified (not closed prematurely!)
            keep_only = [{
                "external_id": "p3-ashby-keep",
                "title": "Founding Systems Engineer",
                "company_name": "KeepCo",
                "employment_type": "Full-time",
                "source_id": "ashby",
                "source_name": "Ashby",
                "original_listing_url": "https://jobs.ashbyhq.com/keepco/1",
            }]
            opportunity_aggregator.upsert_source_batch("ashby", keep_only, complete_snapshot=True)
            conn = database.get_db()
            strike1 = dict(conn.execute("SELECT is_active, lifecycle_status, missed_sync_count FROM opportunities WHERE external_id = 'p3-ashby-vanish'").fetchone())
            conn.close()
            self.assertEqual(strike1["is_active"], 1)
            self.assertEqual(strike1["lifecycle_status"], "unverified")
            self.assertEqual(strike1["missed_sync_count"], 1)

            # Second consecutive complete snapshot omission -> closed reliably
            opportunity_aggregator.upsert_source_batch("ashby", keep_only, complete_snapshot=True)
            conn = database.get_db()
            strike2 = dict(conn.execute("SELECT is_active, lifecycle_status, verification_status, missed_sync_count FROM opportunities WHERE external_id = 'p3-ashby-vanish'").fetchone())
            conn.close()
            self.assertEqual(strike2["is_active"], 0)
            self.assertEqual(strike2["lifecycle_status"], "closed")
            self.assertEqual(strike2["verification_status"], "closed")
            self.assertGreaterEqual(strike2["missed_sync_count"], 2)

            # 8: Temporary platform failure MUST NOT close existing active opportunities
            conn = database.get_db()
            conn.execute(
                "UPDATE opportunities SET last_verified_at = ? WHERE external_id = 'p3-repost-new'",
                (two_days_ago_iso,),
            )
            conn.commit()
            conn.close()
            with patch.dict(
                sync_service.CONNECTOR_REGISTRY,
                {
                    "jobicy": lambda since_iso=None, incremental=True: (_ for _ in ()).throw(
                        sync_service.SourceConnectorError("Upstream HTTP 503")
                    ),
                    "remotive": lambda since_iso=None, incremental=True: [{
                        "external_id": "p3-rem-ok",
                        "title": "DevOps Intern",
                        "company_name": "ReliableCloud",
                        "employment_type": "Internship",
                        "source_id": "remotive",
                        "source_name": "Remotive",
                        "original_listing_url": "https://remotive.com/jobs/p3-rem-ok",
                    }],
                },
            ):
                with patch.object(sync_service, "sync_source", wraps=sync_service.sync_source):
                    fail_res = sync_service.sync_source("jobicy")
                    ok_res = sync_service.sync_source("remotive")
            self.assertEqual(fail_res["status"], "failed")
            self.assertEqual(ok_res["status"], "success")
            self.assertEqual(ok_res["new"], 1)

            conn = database.get_db()
            failed_jobicy = dict(conn.execute(
                "SELECT is_active, lifecycle_status, verification_status, verification_failure_count "
                "FROM opportunities WHERE external_id = 'p3-repost-new'"
            ).fetchone())
            jobicy_src = dict(conn.execute(
                "SELECT consecutive_failures, last_success_at FROM opportunity_sources WHERE id = 'jobicy'"
            ).fetchone())
            conn.close()
            self.assertEqual(failed_jobicy["is_active"], 1)  # Never closed on transient failure!
            self.assertEqual(failed_jobicy["lifecycle_status"], "failed_verification")
            self.assertEqual(failed_jobicy["verification_status"], "failed_verification")
            self.assertGreaterEqual(jobicy_src["consecutive_failures"], 1)

            # 9: Retry behavior with Retry-After, exponential backoff, and non-retryable 404
            class MockHTTPResp:
                def __init__(self, code, data=None, hdrs=None):
                    self.status_code = code
                    self._data = data or {}
                    self.headers = hdrs or {}
                    self.content = b"{}"
                def json(self):
                    return self._data

            seq = [
                MockHTTPResp(429, hdrs={"Retry-After": "1"}),
                MockHTTPResp(503),
                MockHTTPResp(200, data={"ok": True}),
            ]
            sleep_calls = []
            with patch.object(sync_service.requests, "get", side_effect=seq) as mock_get, \
                 patch.object(sync_service.time, "sleep", side_effect=lambda s: sleep_calls.append(s)):
                r_ok = sync_service._http_get_with_retry("https://api.example.com/jobs", retries=3, backoff_base=0.5)
                self.assertEqual(r_ok.status_code, 200)
                self.assertEqual(mock_get.call_count, 3)
                self.assertEqual(sleep_calls, [1.0, 1.0])  # Retry-After=1.0, then 0.5 * 2^1 = 1.0

            with patch.object(sync_service.requests, "get", return_value=MockHTTPResp(404)) as mock_404, \
                 patch.object(sync_service.time, "sleep") as mock_sleep_404:
                with self.assertRaises(sync_service.SourceConnectorError):
                    sync_service._http_get_with_retry("https://api.example.com/missing", retries=3)
                self.assertEqual(mock_404.call_count, 1)  # 404 does not retry
                mock_sleep_404.assert_not_called()

            # 10: Pagination + incremental watermark early stop
            older_ts = (now - timedelta(days=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
            page1_payload = MockHTTPResp(200, data={
                "data": [{
                    "slug": "p3-arb-page1",
                    "title": "Backend Intern",
                    "company_name": "PageCo",
                    "job_types": ["internship"],
                    "remote": True,
                    "location": "India",
                    "url": "https://www.arbeitnow.com/jobs/p3-arb-page1",
                    "created_at": recent_iso,
                }],
                "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=2"},
            })
            page2_payload = MockHTTPResp(200, data={
                "data": [{
                    "slug": "p3-arb-page2",
                    "title": "Systems Intern",
                    "company_name": "PageCo",
                    "job_types": ["internship"],
                    "remote": True,
                    "location": "India",
                    "url": "https://www.arbeitnow.com/jobs/p3-arb-page2",
                    "created_at": older_ts,
                }],
                "links": {"next": None},
            })
            with patch.object(sync_service, "_http_get_with_retry", side_effect=[page1_payload, page2_payload]), \
                 patch.object(sync_service.time, "sleep"):
                full_fetch = sync_service.fetch_arbeitnow_records(incremental=False, max_pages=3)
                self.assertEqual(full_fetch["pages_fetched"], 2)
                self.assertEqual(len(full_fetch["records"]), 2)

            # Reset arbeitnow watermark to recent time -> incremental stop after page 1 of older rows
            old_page1_payload = MockHTTPResp(200, data={
                "data": [{
                    "slug": "p3-arb-old1",
                    "title": "Older Role",
                    "company_name": "PageCo",
                    "job_types": ["internship"],
                    "remote": True,
                    "url": "https://www.arbeitnow.com/jobs/p3-arb-old1",
                    "created_at": older_ts,
                }],
                "links": {"next": "https://www.arbeitnow.com/api/job-board-api?page=2"},
            })
            with patch.object(sync_service, "_http_get_with_retry", side_effect=[old_page1_payload]) as mock_inc, \
                 patch.object(sync_service.time, "sleep"):
                inc_fetch = sync_service.fetch_arbeitnow_records(since_iso=recent_iso, incremental=True, max_pages=3)
                self.assertEqual(inc_fetch["pages_fetched"], 1)
                self.assertEqual(mock_inc.call_count, 1)

            # Verify sync_source persists last_cursor, sync_mode, pages_fetched in sync_logs
            conn = database.get_db()
            conn.execute("UPDATE opportunity_sources SET last_cursor = NULL, last_success_at = NULL WHERE id = 'arbeitnow'")
            conn.commit()
            conn.close()
            with patch.object(sync_service, "_http_get_with_retry", side_effect=[page1_payload, page2_payload]), \
                 patch.object(sync_service.time, "sleep"):
                sync_inc_res = sync_service.sync_source("arbeitnow", incremental=False)
            self.assertEqual(sync_inc_res["status"], "success")
            self.assertEqual(sync_inc_res["pages_fetched"], 2)
            self.assertEqual(sync_inc_res["sync_mode"], "full")
            conn = database.get_db()
            arb_log = dict(conn.execute(
                "SELECT sync_mode, pages_fetched, status FROM sync_logs WHERE source_id = 'arbeitnow' ORDER BY id DESC LIMIT 1"
            ).fetchone())
            arb_src = dict(conn.execute(
                "SELECT last_cursor, consecutive_failures FROM opportunity_sources WHERE id = 'arbeitnow'"
            ).fetchone())
            conn.close()
            self.assertEqual(arb_log["sync_mode"], "full")
            self.assertEqual(arb_log["pages_fetched"], 2)
            self.assertEqual(arb_src["consecutive_failures"], 0)
            self.assertEqual(arb_src["last_cursor"], recent_iso)

            # 14: Database compatibility with Phase 2 recommendation engine
            prof = {
                "preferred_roles": ["Python Cloud Engineer", "Backend Developer Intern"],
                "preferred_domains": ["Cloud Computing", "Backend Development"],
                "preferred_employment_types": ["Graduate Program", "Internship"],
                "preferred_work_modes": ["Remote"],
                "preferred_locations": ["India"],
                "resume_skills": ["python", "flask", "aws", "sql", "docker"],
                "experience_level": "Fresher",
                "graduation_year": 2027,
            }
            phase2_recs = recommender.compute_recommendations(prof, limit=20)
            rec_ext_ids = {r["external_id"] for r in phase2_recs["recommendations"]}
            self.assertIn("p3-valid-1", rec_ext_ids)
            self.assertIn("p3-url-lever-1", rec_ext_ids)
            self.assertNotIn("p3-ashby-vanish", rec_ext_ids)  # Closed excluded
            self.assertNotIn("p3-repost-old", rec_ext_ids)

            # Failed-verification active opportunity matching profile stays non-closed & tagged eligible_unverified
            fv_res = recommender.compute_recommendations({
                "preferred_roles": ["MLOps Intern"],
                "preferred_domains": ["DevOps", "Software Engineering", "Other"],
                "preferred_employment_types": ["Internship"],
                "preferred_locations": ["India"],
                "resume_skills": ["python"],
                "experience_level": "Fresher",
            }, limit=20)
            fv_by_ext = {r["external_id"]: r for r in fv_res["recommendations"]}
            self.assertIn("p3-repost-new", fv_by_ext)
            self.assertEqual(fv_by_ext["p3-repost-new"]["eligibility_status"], "eligible_unverified")
        finally:
            conn = database.get_db()
            conn.execute("DELETE FROM opportunities WHERE external_id LIKE 'p3-%'")
            if prev_active:
                ph = ", ".join("?" for _ in prev_active)
                conn.execute(f"UPDATE opportunities SET is_active = 1 WHERE id IN ({ph})", prev_active)
            conn.commit()
            conn.close()

    def test_17_phase4_resume_intelligence_and_ats(self):
        """Verify Phase 4 document parsing, structured extraction, uninflated ATS scoring, and isolation."""
        import docx as python_docx
        import pymupdf
        import werkzeug.datastructures

        def make_pdf_bytes(pages_blocks: list[list[tuple[float, float, str]]]) -> bytes:
            pdf = pymupdf.open()
            for blocks in pages_blocks:
                page = pdf.new_page()
                for x, y, text in blocks:
                    page.insert_text((x, y), text)
            data = pdf.tobytes()
            pdf.close()
            return data

        # 1. Valid multi-column & structured PDF via /api/analyze
        two_col_pdf = make_pdf_bytes([[
            (50, 50, "Aarav Sharma\naarav.sharma@example.com | +91 9876543210\ngithub.com/aarav | linkedin.com/in/aarav"),
            (50, 120, "EDUCATION\nB.Tech Computer Science\nNIT Trichy (2022 - 2026) 8.9 CGPA"),
            (50, 210, "SKILLS\nPython, sklearn, k8s, Postgres, ReactJS, Docker"),
            (320, 120, "INTERNSHIPS\nBackend Intern at FinEdge\n- Built Flask REST APIs with Redis cutting latency by 45%"),
            (320, 210, "PROJECTS\nStreamFlow Pipeline\n- Engineered Kafka & Spark ETL across 200,000 events/day"),
            (320, 300, "CERTIFICATIONS\n- AWS Certified Cloud Practitioner"),
        ]])
        client_a = app.test_client()
        self._register_and_login(client_a, "phase4_a@example.com", "Aarav Sharma")
        res_pdf = client_a.post(
            "/api/analyze",
            data={
                "target_role": "Data Engineer",
                "custom_jd": "Seeking Python, SQL, Spark, Kafka, Docker experience.",
                "resume_file": (io.BytesIO(two_col_pdf), "aarav_resume.pdf"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res_pdf.status_code, 200)
        d_pdf = json.loads(res_pdf.data)
        cand = d_pdf["candidate"]
        self.assertEqual(cand["name"], "Aarav Sharma")
        self.assertEqual(cand["email"], "aarav.sharma@example.com")
        self.assertEqual(cand["graduation_year"], 2026)
        self.assertIn("B.Tech", cand["degree"] or "")
        self.assertIn("NIT Trichy", cand["college"] or "")

        # 10 & 11: Skill normalization, zero duplicates, categorized cleanly
        self.assertIn("scikit-learn", cand["skills"])
        self.assertIn("kubernetes", cand["skills"])
        self.assertIn("postgresql", cand["skills"])
        self.assertIn("react", cand["skills"])
        self.assertEqual(len(cand["skills"]), len(set(cand["skills"])))
        self.assertIn("python", cand["skill_categories"]["programming_languages"])
        self.assertIn("kubernetes", cand["skill_categories"]["tools"])

        # 12 & 13: Projects, Internship/Work Experience & Certifications separated cleanly
        self.assertGreaterEqual(len(cand["projects"]), 1)
        self.assertGreaterEqual(len(cand["internship_experience"]), 1)
        self.assertIn("AWS Certified Cloud Practitioner", cand["certifications"][0])
        self.assertTrue(cand["extraction_diagnostics"]["has_multicolumn_layout"])

        # 15 & 16: Transparent scoring, methodology, component breakdown & uninflated comparisons
        self.assertIn("job_compatibility_score", d_pdf)
        self.assertIn("resume_quality_score", d_pdf)
        self.assertIn("score_breakdown", d_pdf)
        self.assertIn("score_methodology", d_pdf)
        self.assertIn("not an actual employer ats", d_pdf["score_methodology"]["disclaimer"].lower())
        for comp in (
            "technical_skill_alignment",
            "job_description_relevance",
            "resume_structure",
            "project_and_experience_relevance",
            "readability_and_formatting",
            "important_missing_information",
        ):
            self.assertIn(comp, d_pdf["score_breakdown"])

        # 2. Valid DOCX with header contact info, education, work experience & tables
        doc = python_docx.Document()
        doc.sections[0].header.paragraphs[0].text = "Neha Kapoor | neha.kapoor@example.com | +91 9123456780"
        doc.add_paragraph("EDUCATION")
        doc.add_paragraph("M.Tech Data Science - IIT Delhi (Class of 2027)")
        doc.add_paragraph("EXPERIENCE")
        doc.add_paragraph("Software Engineer at CloudScale\n- Implemented FastAPI services handling 50k requests/sec.")
        tbl = doc.add_table(rows=1, cols=2)
        tbl.cell(0, 0).text = "SKILLS"
        tbl.cell(0, 1).text = "Python, SQL, Airflow, Spark, PostgreSQL, Docker"
        docx_buf = io.BytesIO()
        doc.save(docx_buf)
        docx_buf.seek(0)
        fs_docx = werkzeug.datastructures.FileStorage(stream=docx_buf, filename="neha.docx")
        ext_docx = parser_engine.inspect_and_extract_file(fs_docx)
        parsed_docx = parser_engine.parse_resume_text(ext_docx["text"], extraction_info=ext_docx)
        self.assertEqual(parsed_docx["email"], "neha.kapoor@example.com")
        self.assertEqual(parsed_docx["graduation_year"], 2027)
        self.assertGreaterEqual(len(parsed_docx["work_experience"]), 1)
        self.assertIn("airflow", parsed_docx["skills"])

        # 3 & 4: Empty PDF and corrupted PDF rejected cleanly (400 / ValueError)
        blank_pdf = make_pdf_bytes([[(50, 50, "   ")]])
        self.assertEqual(
            client_a.post("/api/analyze", data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(blank_pdf), "empty.pdf")}, content_type="multipart/form-data").status_code,
            400,
        )
        self.assertEqual(
            client_a.post("/api/analyze", data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"%PDF-corrupted-body"), "bad.pdf")}, content_type="multipart/form-data").status_code,
            400,
        )

        # 5 & 17: Corrupted DOCX, bad extension, null-byte text file rejected cleanly
        self.assertEqual(
            client_a.post("/api/analyze", data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"PK\x03\x04corruptzip"), "bad.docx")}, content_type="multipart/form-data").status_code,
            400,
        )
        self.assertEqual(
            client_a.post("/api/analyze", data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"MZbinary"), "malware.exe")}, content_type="multipart/form-data").status_code,
            400,
        )
        self.assertEqual(
            client_a.post("/api/analyze", data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"hello\x00world"), "bad.txt")}, content_type="multipart/form-data").status_code,
            400,
        )

        # 6. Multi-page PDF extracts all pages cleanly
        multi_pdf = make_pdf_bytes([
            [(50, 60, "Rohan Das\nrohan@example.com\nSUMMARY\nDistributed backend builder.")],
            [(50, 60, "PROJECTS\nQuery Engine\n- Built C++ & SQL engine improving throughput 3x.")],
            [(50, 60, "EDUCATION\nB.E. Computer Engineering, BITS Pilani, Graduating 2026\nSKILLS\nC++, SQL, Linux")],
        ])
        fs_multi = werkzeug.datastructures.FileStorage(stream=io.BytesIO(multi_pdf), filename="rohan.pdf")
        ext_multi = parser_engine.inspect_and_extract_file(fs_multi)
        self.assertEqual(ext_multi["page_count"], 3)
        parsed_multi = parser_engine.parse_resume_text(ext_multi["text"], extraction_info=ext_multi)
        self.assertEqual(parsed_multi["graduation_year"], 2026)
        self.assertIn("c++", parsed_multi["skills"])

        # 14. Scanned image-only PDF detection (raises explicit OCR limitation error, not empty 200)
        scanned_doc = pymupdf.open()
        scanned_page = scanned_doc.new_page()
        # Embed a valid 2x2 PNG image with zero text layer
        import zlib, struct
        def _tiny_png():
            def chunk(t, d):
                return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
            raw = b"\x00\xff\x00\x00\x00\xff\x00\x00\x00\xff\x00\x00\x00\xff\x00\x00"
            ihdr = struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)
            return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(b"\x00\xff\x00\x00\xff\x00\x00\x00\xff\x00\x00\xff\x00\x00")) + chunk(b"IEND", b"")
        scanned_page.insert_image(pymupdf.Rect(50, 50, 200, 200), stream=_tiny_png())
        scanned_bytes = scanned_doc.tobytes()
        scanned_doc.close()
        scan_pdf_resp = client_a.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(scanned_bytes), "scanned.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(scan_pdf_resp.status_code, 400)
        self.assertIn("scanned", json.loads(scan_pdf_resp.data)["message"].lower())

        # 7, 8, 15, 16: Missing contact, missing education, uninflated low score without 25.0/40.0 fake floors
        weak_text = "I worked on some team tasks and helped with office documentation across folders. Duplicate tasks everywhere."
        parsed_weak = parser_engine.parse_resume_text(weak_text)
        self.assertEqual(parsed_weak["email"], "Not found")
        self.assertEqual(parsed_weak["phone"], "Not found")
        self.assertFalse(parsed_weak["education"]["has_education"])
        self.assertIsNone(parsed_weak["graduation_year"])
        self.assertTrue(any("worked on" in w for w in parsed_weak["weak_verbs"]))

        tax = database.get_role_taxonomy("Data Engineer")
        eval_weak = ats_engine.evaluate_resume_ats(parsed_weak, tax, "Looking for Python Airflow dbt Snowflake Kafka")
        self.assertLess(eval_weak["ats_score"], 25.0)  # Old 25.0 floor removed!
        self.assertLess(eval_weak["scorecard"]["impact_metrics"], 40.0)  # Old 40.0 floor removed!
        self.assertGreater(len(eval_weak["score_breakdown"]["important_missing_information"]), 0)
        self.assertTrue(any("education" in e.lower() for e in eval_weak["enhancements"]))

        # Duplicate skills check even with multiple variants
        dup_skills = parser_engine.extract_skills("Python PYTHON Apache Spark spark sklearn scikit-learn Postgres PostgreSQL")
        self.assertEqual(dup_skills, ["postgresql", "python", "scikit-learn", "spark"])

        # 18. User isolation: User B cannot inspect User A's uploaded resume scan & extracted PII
        client_b = app.test_client()
        self._register_and_login(client_b, "phase4_b@example.com", "Other Candidate")
        scan_id_a = d_pdf["scan_id"]
        self.assertEqual(client_b.get(f"/api/history/{scan_id_a}").status_code, 404)
        self.assertEqual(client_b.delete(f"/api/history/{scan_id_a}").status_code, 404)

    def test_18_phase5_production_readiness(self):
        """Phase 5: Security hardening, DB WAL/backup/indexes, reliability, monitoring, and config validation."""
        import sqlite3
        import time

        # 1 & 2. Auth security flags & authorization boundaries
        self.assertTrue(app.config.get("SESSION_COOKIE_HTTPONLY"))
        self.assertEqual(app.config.get("SESSION_COOKIE_SAMESITE"), "Lax")
        hashed = auth.hash_password("StrongPass!2026")
        self.assertTrue(auth.verify_password_constant_time({"password_hash": hashed}, "StrongPass!2026"))
        self.assertFalse(auth.verify_password_constant_time({"password_hash": hashed}, "WrongPass!2026"))
        self.assertFalse(auth.verify_password_constant_time(None, "StrongPass!2026"))

        anon = app.test_client()
        self.assertEqual(anon.get("/api/admin/health").status_code, 401)
        std_client = app.test_client()
        self._register_and_login(std_client, "phase5_std@example.com", "Standard User")
        self.assertEqual(std_client.get("/api/admin/health").status_code, 403)
        self.assertEqual(std_client.post("/api/opportunities/sync").status_code, 403)

        admin_email = "phase5_admin@example.com"
        with patch.dict(os.environ, {"CAREER_COMPASS_ADMIN_EMAILS": admin_email}):
            admin_client = app.test_client()
            self._register_and_login(admin_client, admin_email, "Admin Ops")
            adm_health = admin_client.get("/api/admin/health")
            self.assertEqual(adm_health.status_code, 200)
            adm_data = json.loads(adm_health.data)
            self.assertEqual(adm_data["status"], "success")
            self.assertGreaterEqual(adm_data["database"]["schema_version"], 5)
            self.assertIn("latency_p95_ms", adm_data["metrics"])

        # 3. Anonymous data isolation check
        anon_a = app.test_client()
        anon_b = app.test_client()
        r_anon = anon_a.post(
            "/api/analyze",
            data={"target_role": "Backend Engineer", "resume_text": "Python FastAPI PostgreSQL Docker Kubernetes backend service architecture."},
        )
        self.assertEqual(r_anon.status_code, 200)
        anon_scan_id = json.loads(r_anon.data)["scan_id"]
        self.assertEqual(anon_b.get(f"/api/history/{anon_scan_id}").status_code, 404)
        self.assertEqual(anon_b.delete(f"/api/history/{anon_scan_id}").status_code, 404)

        # 4. Origin, Referer & CSRF protection
        orig_csrf = app.config.get("CSRF_ENABLED")
        app.config["CSRF_ENABLED"] = True
        try:
            csrf_token = json.loads(std_client.get("/api/auth/csrf").data)["csrf_token"]
            bad_origin = std_client.post(
                "/api/applications",
                json={"company": "Acme", "position": "Intern"},
                headers={"Origin": "https://evil.example", "X-CSRF-Token": csrf_token},
            )
            self.assertEqual(bad_origin.status_code, 403)

            bad_referer = std_client.post(
                "/api/applications",
                json={"company": "Acme", "position": "Intern"},
                headers={"Referer": "https://evil.example/phish", "X-CSRF-Token": csrf_token},
            )
            self.assertEqual(bad_referer.status_code, 403)

            missing_csrf = std_client.post("/api/applications", json={"company": "Acme", "position": "Intern"})
            self.assertEqual(missing_csrf.status_code, 403)

            good_csrf = std_client.post(
                "/api/applications",
                json={"company": "Acme", "position": "Platform Intern"},
                headers={"X-CSRF-Token": csrf_token},
            )
            self.assertEqual(good_csrf.status_code, 201)
        finally:
            if orig_csrf is None:
                app.config.pop("CSRF_ENABLED", None)
            else:
                app.config["CSRF_ENABLED"] = orig_csrf

        # 5. Rate limiting & Retry-After / X-RateLimit-* headers
        auth.rate_limiter.reset()
        try:
            with patch.dict(os.environ, {"CAREER_COMPASS_ENFORCE_RATE_LIMIT": "1"}):
                for idx in range(20):
                    r_rl = std_client.post("/api/auth/login", json={"email": f"nope{idx}@example.com", "password": "wrong"})
                    self.assertEqual(r_rl.status_code, 401)
                    self.assertIn("X-RateLimit-Limit", r_rl.headers)
                r_blocked = std_client.post("/api/auth/login", json={"email": "blocked@example.com", "password": "wrong"})
                self.assertEqual(r_blocked.status_code, 429)
                self.assertIn("Retry-After", r_blocked.headers)
                self.assertEqual(r_blocked.headers.get("X-RateLimit-Remaining"), "0")
        finally:
            auth.rate_limiter.reset()

        # 6. Malformed API requests (400 JSON without stack trace)
        bad_json = std_client.post("/api/applications", data="{broken-json", content_type="application/json")
        self.assertEqual(bad_json.status_code, 400)
        self.assertEqual(json.loads(bad_json.data)["status"], "error")
        bad_win = std_client.get("/api/applications/analytics?window=invalid")
        self.assertEqual(bad_win.status_code, 400)

        # 7. Malicious / mismatched file uploads
        spoof_pdf = std_client.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"<html><script>alert(1)</script></html>"), "fake.pdf")},
            content_type="multipart/form-data",
        )
        self.assertEqual(spoof_pdf.status_code, 400)
        spoof_docx = std_client.post(
            "/api/analyze",
            data={"target_role": "Data Engineer", "resume_file": (io.BytesIO(b"not a zip archive"), "fake.docx")},
            content_type="multipart/form-data",
        )
        self.assertEqual(spoof_docx.status_code, 400)

        # 8 & 9. DB WAL mode, indexes, migration v5, backup snapshot & sqlite3.Error 503 handler
        db_health = database.check_database_health()
        self.assertTrue(db_health["ok"])
        self.assertEqual(db_health["journal_mode"], "wal")
        self.assertGreaterEqual(db_health["schema_version"], 5)

        fd_bak, bak_path = tempfile.mkstemp(suffix=".db.bak")
        os.close(fd_bak)
        try:
            bak_info = database.backup_database(bak_path)
            self.assertGreater(bak_info["size_bytes"], 0)
            bak_conn = sqlite3.connect(bak_path)
            self.assertEqual(bak_conn.execute("PRAGMA quick_check(1)").fetchone()[0].lower(), "ok")
            bak_conn.close()
        finally:
            if os.path.exists(bak_path):
                os.remove(bak_path)

        with patch("database.query_opportunities", side_effect=sqlite3.OperationalError("simulated lock")):
            db_fail_resp = std_client.get("/api/opportunities")
            self.assertEqual(db_fail_resp.status_code, 503)
            fail_body = json.loads(db_fail_resp.data)
            self.assertEqual(fail_body["status"], "error")
            self.assertNotIn("Traceback", fail_body["message"])
            self.assertNotIn("simulated lock", fail_body["message"])

        # 10 & 11. External timeout handling + failure isolation during sync
        timeout_url = "https://api.example.com/jobs?api_key=TOPSECRET_TOKEN"
        sanitized_url = sync_service._sanitize_error_text(f"ReadTimeout connecting to {timeout_url}")
        self.assertNotIn("TOPSECRET_TOKEN", sanitized_url)
        self.assertNotIn("api_key=", sanitized_url)
        sanitized_tok = sync_service._sanitize_error_text("Auth failed with api_key=TOPSECRET_TOKEN")
        self.assertNotIn("TOPSECRET_TOKEN", sanitized_tok)
        self.assertIn("[REDACTED]", sanitized_tok)

        import requests as _req
        with patch.object(sync_service.requests, "get", side_effect=_req.exceptions.Timeout("Upstream timed out")), \
             patch("sync_service.time.sleep", return_value=None):
            res_fail = sync_service.sync_source("remotive")
            self.assertEqual(res_fail["status"], "failed")
            self.assertIn("timed out", res_fail["error"].lower())

        # 12. Pagination & indexed performance across 300+ records + EXPLAIN QUERY PLAN check
        now_iso = datetime.now(timezone.utc).isoformat()
        conn = database.get_db()
        base_rows = []
        for idx in range(300):
            ts = (datetime.now(timezone.utc) - timedelta(minutes=idx)).isoformat()
            base_rows.append((
                f"Backend Software Intern {idx}",
                f"backend software intern {idx}",
                f"ScaleCorp {idx % 12}",
                "Internship",
                "Remote",
                "Bengaluru",
                "Software Engineering",
                '["python", "sql"]',
                f"https://example.org/listing/{idx}",
                f"https://example.org/apply/{idx}",
                "greenhouse",
                "Greenhouse",
                ts,
                ts,
                1,
                "active",
                "verified",
                f"loadtest-opp-{idx}",
                ts,
                f"loadtest-key-{idx}",
            ))
        conn.executemany(
            """INSERT INTO opportunities (
                title, normalized_title, company_name, employment_type, work_mode, location, domain,
                required_skills, original_listing_url, application_url, source_id, source_name, posted_at,
                last_synced_at, is_active, lifecycle_status, verification_status, external_id, first_seen_at, dedup_key
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            base_rows,
        )
        plan_rows = conn.execute(
            "EXPLAIN QUERY PLAN SELECT id FROM opportunities WHERE is_active = 1 ORDER BY posted_at DESC, id DESC LIMIT 20 OFFSET 40"
        ).fetchall()
        conn.commit()
        conn.close()
        plan_text = " ".join(str(r[-1]) for r in plan_rows).upper()
        self.assertNotIn("TEMP B-TREE", plan_text)

        t0 = time.perf_counter()
        p_resp = std_client.get("/api/opportunities?page=3&page_size=20")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        self.assertEqual(p_resp.status_code, 200)
        p_data = json.loads(p_resp.data)
        self.assertEqual(len(p_data["opportunities"]), 20)
        self.assertGreaterEqual(p_data["total"], 300)
        self.assertLess(elapsed_ms, 500.0)

        # 13. Runtime production config validation
        with patch.dict(os.environ, {"CAREER_COMPASS_PRODUCTION": "1", "FLASK_DEBUG": "1", "CAREER_COMPASS_SECRET_KEY": ""}):
            with self.assertRaises(RuntimeError):
                auth.validate_runtime_config(strict=True)
        with patch.dict(os.environ, {
            "CAREER_COMPASS_PRODUCTION": "1",
            "FLASK_DEBUG": "0",
            "CAREER_COMPASS_SECRET_KEY": "a" * 64,
            "CAREER_COMPASS_SECURE_COOKIES": "1",
        }):
            ok_cfg = auth.validate_runtime_config(strict=True)
            self.assertTrue(ok_cfg["production_mode"])
            self.assertEqual(ok_cfg["errors"], [])

        # 14. Public health endpoint returns clean, secret-free readiness & Cache-Control: no-store
        pub_h = anon.get("/health")
        self.assertEqual(pub_h.status_code, 200)
        self.assertIn("no-store", pub_h.headers.get("Cache-Control", ""))
        pub_json = json.loads(pub_h.data)
        self.assertEqual(pub_json["status"], "healthy")
        self.assertNotIn("runtime_config", pub_json)
        self.assertNotIn("users", pub_json)


if __name__ == "__main__":
    unittest.main()
