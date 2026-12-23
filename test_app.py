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
        self.assertNotIn("fa-brain-circuit", html)
        self.assertNotIn("fa-file-check", html)
        with self.client.get("/static/css/style.css") as css_resp:
            self.assertIn("[hidden]", css_resp.data.decode("utf-8"))
        self.assertNotIn("onclick=", html)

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


if __name__ == "__main__":
    unittest.main()
