from unittest.mock import patch

from django.db import DatabaseError
from django.test import TestCase
from django.urls import reverse


class HealthCheckTests(TestCase):
    def test_health_check_returns_small_plain_text_when_database_is_available(self):
        response = self.client.get(reverse("health_check"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b"ok")
        self.assertEqual(response["Content-Type"], "text/plain")

    @patch("config.views.connection.cursor", side_effect=DatabaseError("database unavailable"))
    def test_health_check_returns_503_when_database_is_unavailable(self, _cursor):
        response = self.client.get(reverse("health_check"))

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.content, b"unavailable")
        self.assertEqual(response["Content-Type"], "text/plain")

    def test_health_check_is_get_only(self):
        self.assertEqual(self.client.post(reverse("health_check")).status_code, 405)
