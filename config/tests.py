from unittest.mock import patch

from django.conf import settings
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import Department, User
from scheduling.models import AppointmentType


class HealthCheckTests(TestCase):
    def test_health_check_returns_small_plain_text_when_database_is_available(self):
        response = self.client.get(reverse("health_check"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertEqual(response["Cache-Control"], "no-store")

    @patch("config.views.connection.cursor", side_effect=DatabaseError("database unavailable"))
    def test_health_check_returns_503_when_database_is_unavailable(self, _cursor):
        response = self.client.get(reverse("health_check"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b"unavailable")
        self.assertEqual(response["Content-Type"], "text/plain")
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_health_check_is_get_only(self):
        self.assertEqual(self.client.post(reverse("health_check")).status_code, 405)

    @override_settings(SECURE_SSL_REDIRECT=True)
    def test_health_check_exempt_from_ssl_redirect(self):
        response = self.client.get(reverse("health_check"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")

    def test_csrf_cookie_httponly_enabled(self):
        self.assertTrue(settings.CSRF_COOKIE_HTTPONLY)


class LandingPageTests(TestCase):
    def test_anonymous_landing_renders_dynamic_departments_and_types(self):
        dept = Department.objects.create(name="College of Architecture")
        atype = AppointmentType.objects.create(type_name="Thesis Defense")

        response = self.client.get(reverse("landing"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Live availability preview")
        self.assertNotContains(response, "Your next conversation.")
        self.assertContains(response, dept.name)
        self.assertContains(response, atype.type_name)
        self.assertContains(response, f'{reverse("accounts:register")}?role=STUDENT')
        self.assertContains(response, f'{reverse("accounts:register")}?role=FACULTY')

    def test_authenticated_student_and_faculty_redirect_to_dashboard(self):
        student = User.objects.create_user("stu@x.com", "S3cure-pass-99", full_name="Student", role=User.Role.STUDENT)
        self.client.force_login(student)
        self.assertRedirects(
            self.client.get(reverse("landing")),
            reverse("scheduling:dashboard"),
            fetch_redirect_response=False,
        )

        faculty = User.objects.create_user("fac@x.com", "S3cure-pass-99", full_name="Faculty", role=User.Role.FACULTY)
        self.client.force_login(faculty)
        self.assertRedirects(
            self.client.get(reverse("landing")),
            reverse("scheduling:dashboard"),
            fetch_redirect_response=False,
        )

    def test_authenticated_admin_redirects_to_admin_panel(self):
        admin = User.objects.create_superuser("adm@x.com", "S3cure-pass-99", full_name="Admin")
        self.client.force_login(admin)
        self.assertRedirects(
            self.client.get(reverse("landing")),
            reverse("admin_panel:overview"),
            fetch_redirect_response=False,
        )

    def test_landing_theme_toggle_persists_dark_mode(self):
        r = self.client.post(reverse("set_theme"), {"theme": "dark", "next": "/"})
        self.assertRedirects(r, "/")
        landing_resp = self.client.get(reverse("landing"))
        self.assertContains(landing_resp, 'class="dark"')

    @patch("config.views.Department.objects.order_by", side_effect=DatabaseError("db down"))
    @patch("config.views.AppointmentType.objects.order_by", side_effect=DatabaseError("db down"))
    def test_landing_falls_back_when_database_unavailable(self, _types, _depts):
        response = self.client.get(reverse("landing"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "College of Computer Studies")
        self.assertContains(response, "Consultation")

    @override_settings(DEBUG=False, ALLOWED_HOSTS=["testserver"])
    def test_anonymous_404_links_to_landing(self):
        response = self.client.get("/does-not-exist-404/")
        self.assertEqual(response.status_code, 404)
        self.assertContains(response, "Back to home", status_code=404)
        self.assertContains(response, 'href="/"', status_code=404)
