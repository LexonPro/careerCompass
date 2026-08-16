import unittest
import json
from app import app
import database
import parser_engine
import ats_engine
import ai_chatbot

class CareerCompassTestCase(unittest.TestCase):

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

if __name__ == '__main__':
    unittest.main()
