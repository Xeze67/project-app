import os
import sys
import unittest
from unittest.mock import patch

PROJECT_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "barbershop_project")
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

import app as app_module
import database as db
import wiki_api


class BarbershopAppTests(unittest.TestCase):
    def setUp(self):
        app_module.app.config["TESTING"] = True
        self.client = app_module.app.test_client()

    def _get_csrf(self):
        res = self.client.get("/api/me")
        self.assertEqual(res.status_code, 200)
        return res.get_json()["csrf_token"]

    def test_validate_registration_accepts_corporate_email_and_hyphenated_name(self):
        cleaned, err = app_module.validate_registration(
            "Салтыков-Щедрин Михаил Евграфович",
            "8 (916) 111-22-33",
            "user@company.org",
            "secret123",
        )
        self.assertIsNone(err)
        self.assertEqual(
            cleaned,
            ("Салтыков-Щедрин Михаил Евграфович", "+79161112233", "user@company.org"),
        )

    def test_validate_registration_rejects_malformed_hyphen_name(self):
        cleaned, err = app_module.validate_registration(
            "--а Иван",
            "+79161112233",
            "ivan@mail.ru",
            "secret123",
        )
        self.assertIsNone(cleaned)
        self.assertIsNotNone(err)

    def test_csrf_required_for_post_api(self):
        res = self.client.post("/api/login", json={"phone": "админ", "password": "админ"})
        self.assertEqual(res.status_code, 403)

    def test_hashed_password_login_and_admin_access(self):
        token = self._get_csrf()
        bad = self.client.post(
            "/api/login",
            json={"phone": "админ", "password": "wrong"},
            headers={"X-CSRF-Token": token},
        )
        self.assertEqual(bad.status_code, 401)

        ok = self.client.post(
            "/api/login",
            json={"phone": "админ", "password": "админ"},
            headers={"X-CSRF-Token": token},
        )
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.get_json()["user"]["Роль"], "админ")

        stats = self.client.get("/api/admin/stats")
        self.assertEqual(stats.status_code, 200)
        self.assertIn("total_appointments", stats.get_json())

    def test_admin_update_checks_barber_schedule(self):
        # Barber 1 works Mon-Wed (10:00-21:00); 2026-12-27 is Sunday (day off).
        ok, err = db.update_appointment_details(
            appt_id=10,
            barber_id=1,
            visit_date="2026-12-27",
            start_time="12:00",
            status="подтверждена",
            comment="",
        )
        self.assertFalse(ok)
        self.assertIn("не работает", err)

        # Outside shift hours on Monday 2026-12-28 (08:00 < 10:00).
        ok2, err2 = db.update_appointment_details(
            appt_id=10,
            barber_id=1,
            visit_date="2026-12-28",
            start_time="08:00",
            status="подтверждена",
            comment="",
        )
        self.assertFalse(ok2)
        self.assertIn("смены", err2)

    def test_duplicate_email_rejected_on_register(self):
        user, err = db.register_user(
            "Тестов Тест Тестович",
            "+79990001122",
            "alexey.iv@mail.ru",
            "password123",
        )
        self.assertIsNone(user)
        self.assertIn("email", err.lower())

    def test_wiki_api_demo_and_offline_modes(self):
        with patch.dict(os.environ, {"API_MODE": "demo"}):
            info = wiki_api.fetch_service_wiki("Мужская стрижка", "Стрижки")
            self.assertIsNone(info["error"])
            self.assertTrue(info["demo"])

        with patch.dict(os.environ, {"API_MODE": "offline"}):
            info = wiki_api.fetch_service_wiki("Мужская стрижка", "Стрижки")
            self.assertIsNotNone(info["error"])


if __name__ == "__main__":
    unittest.main()
