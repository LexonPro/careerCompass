import unittest
import json
from app import app
import database
import parser_engine
import ats_engine
import ai_chatbot

import tempfile
import os
import time
import csv
import io

class CareerCompassTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.temp_db_fd, cls.temp_db_path = tempfile.mkstemp(suffix=".db")
        os.environ["CAREER_COMPASS_DB"] = cls.temp_db_path
        database.init_db()

    @classmethod
    def tearDownClass(cls):
        try:
            os.close(cls.temp_db_fd)
            if os.path.exists(cls.temp_db_path):
                os.remove(cls.temp_db_path)
        except Exception:
            pass

    def setUp(self):
        self.app = app.test_client()
        self.app.testing = True
        database.init_db()

    def test_01_index_page(self):
        response = self.app.get('/')
        self.assertEqual(response.status_code, 200)

    def test_02_roles_api(self):
        response = self.app.get('/api/roles')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'success')
        self.assertGreater(len(data['roles']), 0)

    def test_03_resume_analyze_api(self):
        sample_resume_text = """
        Shikhar Maurya
        shikhar@example.com | +91 9876543210 | linkedin.com/in/shikhar | github.com/shikhar
        
        EDUCATION
        B.Tech Computer Science & Engineering (Data Science) - 8.5 CGPA
        G. L. Bajaj Institute of Technology & Management
        
        SKILLS
        Python, SQL, PostgreSQL, PySpark, Flask, HTML5, CSS3, JavaScript, Git, Docker, Machine Learning, scikit-learn
        
        PROJECTS
        Career Compass - AI Resume Analyzer & Guidance
        • Engineered an automated ATS resume scoring engine using Flask, spaCy, and scikit-learn.
        • Implemented TF-IDF cosine similarity calculations, increasing parsing efficiency by 40%.
        • Automated SQLite database pipelines and dark glassmorphism web user interface.
        """

        response = self.app.post('/api/analyze', data={
            'user_name': 'Shikhar Maurya',
            'target_role': 'Data Engineer',
            'resume_text': sample_resume_text
        })
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'success')
        self.assertIn('ats_score', data)
        self.assertIn('readiness_score', data)
        self.assertIn('skill_gap', data)
        self.assertIn('learning_roadmap', data)
        print(f"\n[TEST PASS] Resume Analyzed Successfully for {data['candidate']['name']}")
        print(f"            ATS Score: {data['ats_score']}% | Readiness Score: {data['readiness_score']}%")

    def test_04_chatbot_api(self):
        response = self.app.post('/api/chat', json={
            'query': 'How can I prepare for technical interviews?',
            'target_role': 'Data Engineer',
            'missing_skills': ['Airflow', 'Snowflake', 'Kafka']
        })
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'success')
        self.assertTrue(len(data['reply']) > 20)
        print("[TEST PASS] Chatbot Response Verified!")

    def test_05_history_api(self):
        response = self.app.get('/api/history')
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'success')
        self.assertGreater(len(data['scans']), 0)
        print(f"[TEST PASS] Scan History Verified ({len(data['scans'])} scans logged)")

    def test_06_create_opportunity(self):
        payload = {
            "title": "Software Engineer Intern",
            "company": "Google",
            "category": "Internship",
            "platform": "Career Portal",
            "status": "Applied",
            "applied_date": "2026-10-01",
            "deadline": "2026-10-30",
            "opportunity_url": "https://careers.google.com/jobs/123",
            "notes": "Applied with referral"
        }
        response = self.app.post('/api/opportunities', json=payload)
        self.assertEqual(response.status_code, 201)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'success')
        self.assertIn('id', data)
        self.assertIsInstance(data['id'], int)
        self.assertEqual(data['message'], "Opportunity added successfully")

    def test_07_create_missing_title(self):
        payload = {
            "title": "   ",
            "company": "Microsoft",
            "category": "Job"
        }
        response = self.app.post('/api/opportunities', json=payload)
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'error')

    def test_08_create_invalid_category(self):
        payload = {
            "title": "Freelance Dev",
            "company": "Upwork",
            "category": "Freelance"
        }
        response = self.app.post('/api/opportunities', json=payload)
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'error')

    def test_09_create_xss_url(self):
        payload = {
            "title": "Hackathon 2026",
            "company": "HackerLeague",
            "category": "Hackathon",
            "opportunity_url": "javascript:alert(1)"
        }
        response = self.app.post('/api/opportunities', json=payload)
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'error')

    def test_10_create_deadline_before_applied(self):
        payload = {
            "title": "Data Scientist",
            "company": "Meta",
            "category": "Job",
            "applied_date": "2026-10-20",
            "deadline": "2026-10-10"
        }
        response = self.app.post('/api/opportunities', json=payload)
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'error')

    def test_11_create_malformed_date(self):
        payload = {
            "title": "DevOps Engineer",
            "company": "Amazon",
            "category": "Job",
            "applied_date": "15-10-2026"
        }
        response = self.app.post('/api/opportunities', json=payload)
        self.assertEqual(response.status_code, 400)
        data = json.loads(response.data)
        self.assertEqual(data['status'], 'error')

    def test_12_list_filter_search(self):
        # Insert test opportunities
        self.app.post('/api/opportunities', json={
            "title": "Full Stack Dev",
            "company": "Stripe",
            "category": "Job",
            "status": "Interviewing",
            "platform": "LinkedIn"
        })
        self.app.post('/api/opportunities', json={
            "title": "AI Research Fellow",
            "company": "OpenAI",
            "category": "Contest / Fellowship",
            "status": "Offer",
            "platform": "Direct"
        })
        self.app.post('/api/opportunities', json={
            "title": "Remote Contractor",
            "company": "100% Remote Co",
            "category": "Job",
            "status": "Saved",
            "platform": "Wellfound"
        })

        # List all
        resp = self.app.get('/api/opportunities')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertGreaterEqual(data['count'], 3)

        # Filter by category
        resp = self.app.get('/api/opportunities?category=Contest / Fellowship')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertTrue(all(o['category'] == "Contest / Fellowship" for o in data['opportunities']))

        # Filter by status
        resp = self.app.get('/api/opportunities?status=Interviewing')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertTrue(all(o['status'] == "Interviewing" for o in data['opportunities']))

        # Search by company
        resp = self.app.get('/api/opportunities?search=Stripe')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertTrue(any(o['company'] == "Stripe" for o in data['opportunities']))

        # Search with "%" must return ONLY literal match (100% Remote Co)
        resp = self.app.get('/api/opportunities?search=%')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        self.assertEqual(len(data['opportunities']), 1)
        self.assertEqual(data['opportunities'][0]['company'], "100% Remote Co")

    def test_13_sort_by_deadline_nulls_last(self):
        self.app.post('/api/opportunities', json={
            "title": "Role A", "company": "Company A", "category": "Job",
            "deadline": "2026-11-15"
        })
        self.app.post('/api/opportunities', json={
            "title": "Role B", "company": "Company B", "category": "Job",
            "deadline": "2026-10-25"
        })
        self.app.post('/api/opportunities', json={
            "title": "Role C", "company": "Company C", "category": "Job"
        })

        resp = self.app.get('/api/opportunities?sort=deadline')
        self.assertEqual(resp.status_code, 200)
        data = json.loads(resp.data)
        opps = data['opportunities']
        # Find index of Role B, Role A, and Role C
        idx_b = next(i for i, o in enumerate(opps) if o['title'] == "Role B")
        idx_a = next(i for i, o in enumerate(opps) if o['title'] == "Role A")
        idx_c = next(i for i, o in enumerate(opps) if o['title'] == "Role C")
        # Role B (earlier deadline) comes before Role A, and Role C (no deadline) comes last
        self.assertLess(idx_b, idx_a)
        self.assertLess(idx_a, idx_c)

    def test_14_get_by_id_and_not_found(self):
        resp = self.app.post('/api/opportunities', json={
            "title": "Backend Intern", "company": "Netflix", "category": "Internship"
        })
        opp_id = json.loads(resp.data)['id']

        # Get existing
        resp_get = self.app.get(f'/api/opportunities/{opp_id}')
        self.assertEqual(resp_get.status_code, 200)
        data = json.loads(resp_get.data)
        self.assertEqual(data['opportunity']['title'], "Backend Intern")

        # Get unknown id
        resp_404 = self.app.get('/api/opportunities/999999')
        self.assertEqual(resp_404.status_code, 404)
        data_404 = json.loads(resp_404.data)
        self.assertEqual(data_404['status'], 'error')

    def test_15_put_partial_update(self):
        resp = self.app.post('/api/opportunities', json={
            "title": "Junior Developer", "company": "Apple", "category": "Job"
        })
        opp_id = json.loads(resp.data)['id']

        # Fetch original updated_at
        orig = json.loads(self.app.get(f'/api/opportunities/{opp_id}').data)['opportunity']
        time.sleep(1)  # Ensure timestamp differs

        # Partial update
        put_resp = self.app.put(f'/api/opportunities/{opp_id}', json={
            "title": "Senior Developer",
            "notes": "Promoted during interview"
        })
        self.assertEqual(put_resp.status_code, 200)

        updated = json.loads(self.app.get(f'/api/opportunities/{opp_id}').data)['opportunity']
        self.assertEqual(updated['title'], "Senior Developer")
        self.assertEqual(updated['company'], "Apple")
        self.assertEqual(updated['notes'], "Promoted during interview")
        self.assertNotEqual(orig['updated_at'], updated['updated_at'])

    def test_16_put_status(self):
        resp = self.app.post('/api/opportunities', json={
            "title": "ML Engineer", "company": "NVIDIA", "category": "Job", "status": "Applied"
        })
        opp_id = json.loads(resp.data)['id']

        # Valid status update
        resp_valid = self.app.put(f'/api/opportunities/{opp_id}/status', json={"status": "Interviewing"})
        self.assertEqual(resp_valid.status_code, 200)
        updated = json.loads(self.app.get(f'/api/opportunities/{opp_id}').data)['opportunity']
        self.assertEqual(updated['status'], "Interviewing")

        # Invalid status value
        resp_invalid = self.app.put(f'/api/opportunities/{opp_id}/status', json={"status": "Pending"})
        self.assertEqual(resp_invalid.status_code, 400)

        # Unknown id
        resp_404 = self.app.put('/api/opportunities/888888/status', json={"status": "Offer"})
        self.assertEqual(resp_404.status_code, 404)

    def test_17_opportunity_stats(self):
        # Create a clean temp db for exact stats calculation
        temp_fd, temp_path = tempfile.mkstemp(suffix=".db")
        old_env = os.environ.get("CAREER_COMPASS_DB")
        try:
            os.environ["CAREER_COMPASS_DB"] = temp_path
            database.init_db()

            # Empty stats
            stats_resp = self.app.get('/api/opportunities/stats')
            self.assertEqual(stats_resp.status_code, 200)
            stats = json.loads(stats_resp.data)['stats']
            self.assertEqual(stats['total'], 0)
            self.assertEqual(stats['conversion_rate'], 0.0)
            for cat in ["Job", "Internship", "Hackathon", "Contest / Fellowship"]:
                self.assertIn(cat, stats['by_category'])

            # Add opportunities
            self.app.post('/api/opportunities', json={"title": "J1", "company": "C1", "category": "Job", "status": "Saved"})
            self.app.post('/api/opportunities', json={"title": "J2", "company": "C2", "category": "Job", "status": "Applied"})
            self.app.post('/api/opportunities', json={"title": "I1", "company": "C3", "category": "Internship", "status": "Under Review"})
            self.app.post('/api/opportunities', json={"title": "H1", "company": "C4", "category": "Hackathon", "status": "Offer"})

            stats_resp = self.app.get('/api/opportunities/stats')
            stats = json.loads(stats_resp.data)['stats']
            self.assertEqual(stats['total'], 4)
            self.assertEqual(stats['saved'], 1)
            self.assertEqual(stats['applied'], 1)
            self.assertEqual(stats['under_review'], 1)
            self.assertEqual(stats['offer'], 1)
            self.assertEqual(stats['in_progress'], 2)  # applied + under_review
            # conversion_rate = 1 / (4 - 1) * 100 = 33.3%
            self.assertEqual(stats['conversion_rate'], 33.3)
            self.assertEqual(stats['by_category']['Job'], 2)
            self.assertEqual(stats['by_category']['Internship'], 1)
            self.assertEqual(stats['by_category']['Hackathon'], 1)
            self.assertEqual(stats['by_category']['Contest / Fellowship'], 0)
        finally:
            os.close(temp_fd)
            if os.path.exists(temp_path):
                os.remove(temp_path)
            if old_env:
                os.environ["CAREER_COMPASS_DB"] = old_env

    def test_18_delete_opportunity(self):
        resp = self.app.post('/api/opportunities', json={
            "title": "Temporary Role", "company": "Temp Corp", "category": "Job"
        })
        opp_id = json.loads(resp.data)['id']

        del_resp = self.app.delete(f'/api/opportunities/{opp_id}')
        self.assertEqual(del_resp.status_code, 200)

        get_resp = self.app.get(f'/api/opportunities/{opp_id}')
        self.assertEqual(get_resp.status_code, 404)

    def test_19_export_csv(self):
        # Create known records
        self.app.post('/api/opportunities', json={
            "title": "CSV Job Alpha",
            "company": "Alpha Corp",
            "category": "Job",
            "status": "Applied"
        })
        self.app.post('/api/opportunities', json={
            "title": "CSV Hackathon Beta",
            "company": "Beta Org",
            "category": "Hackathon",
            "status": "Saved"
        })

        # Test full export
        resp = self.app.get('/api/opportunities/export')
        self.assertEqual(resp.status_code, 200)
        self.assertIn("text/csv", resp.content_type)
        self.assertIn("career_compass_opportunities.csv", resp.headers.get("Content-Disposition", ""))

        csv_text = resp.data.decode('utf-8')
        # Check BOM or text
        reader = list(csv.reader(io.StringIO(csv_text.lstrip('\ufeff'))))
        self.assertGreaterEqual(len(reader), 3)  # header + at least 2 rows
        header = reader[0]
        self.assertIn("Role / Title", header)
        self.assertIn("Company / Organization", header)
        self.assertIn("Category", header)
        self.assertIn("Status", header)

        # Test filtered export (only Hackathon)
        resp_filtered = self.app.get('/api/opportunities/export?category=Hackathon')
        self.assertEqual(resp_filtered.status_code, 200)
        filtered_text = resp_filtered.data.decode('utf-8')
        filtered_reader = list(csv.reader(io.StringIO(filtered_text.lstrip('\ufeff'))))
        filtered_rows = filtered_reader[1:]
        self.assertTrue(all(row[header.index("Category")] == "Hackathon" for row in filtered_rows))
        self.assertTrue(any(row[header.index("Role / Title")] == "CSV Hackathon Beta" for row in filtered_rows))

if __name__ == '__main__':
    unittest.main()
