from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase


class HealthAndDocsTests(APITestCase):
    """Tests for /health/ readiness probe and OpenAPI/Swagger documentation endpoints."""

    def test_health_check_healthy(self):
        url = reverse("health-check")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "healthy")
        self.assertEqual(response.data["checks"]["database"], "ok")
        self.assertEqual(response.data["checks"]["cache"], "ok")
        self.assertIn("timestamp", response.data)

    def test_health_check_ignores_stale_auth_header(self):
        url = reverse("health-check")
        response = self.client.get(url, HTTP_AUTHORIZATION="Bearer expired_invalid_token")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_health_check_unhealthy_on_cache_failure(self):
        url = reverse("health-check")
        with patch("core.views.cache.set", side_effect=RuntimeError("Redis unavailable")):
            response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(response.data["status"], "unhealthy")
        self.assertIn("error:", response.data["checks"]["cache"])

    def test_openapi_schema_endpoint(self):
        url = reverse("schema")
        response = self.client.get(url, {"format": "json"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("openapi", response.data)
        self.assertEqual(response.data["info"]["title"], "Airline Booking System API")
        self.assertIn("paths", response.data)

    def test_swagger_and_redoc_ui_endpoints(self):
        swagger_resp = self.client.get(reverse("swagger-ui"))
        redoc_resp = self.client.get(reverse("redoc"))
        self.assertEqual(swagger_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(redoc_resp.status_code, status.HTTP_200_OK)
