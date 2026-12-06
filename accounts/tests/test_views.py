from django.urls import reverse
from rest_framework import status
from allauth.account.models import EmailAddress
from tests.base import BaseTestCase
from accounts.models import User


class AccountViewTests(BaseTestCase):
    """
    API view tests for registration, authentication, token refresh,
    and profile management endpoints, including latency and query benchmarks.
    """

    def setUp(self):
        self.register_url = "/api/v1/auth/registration/"
        self.login_url = "/api/v1/auth/login/"
        self.logout_url = "/api/v1/auth/logout/"
        self.refresh_url = "/api/v1/auth/token/refresh/"
        self.profile_url = reverse("account-profile")

        self.user_email = "existinguser@example.com"
        self.user_password = "UserPassword123!"
        self.user = self.create_user(email=self.user_email, password=self.user_password)
        EmailAddress.objects.create(
            user=self.user,
            email=self.user_email,
            verified=True,
            primary=True,
        )

    def test_register_success(self):
        """A-V-01: Registration creates user and returns JWT tokens."""
        payload = {
            "email": "newuser@example.com",
            "password1": "NewUserPass123!",
            "password2": "NewUserPass123!",
            "first_name": "New",
            "last_name": "User",
        }
        response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertTrue(User.objects.filter(email="newuser@example.com").exists())

    def test_register_duplicate_email(self):
        """A-V-02: Registration with existing email returns 400 Bad Request."""
        payload = {
            "email": self.user_email,
            "password1": "AnotherPass123!",
            "password2": "AnotherPass123!",
        }
        response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_with_stale_or_expired_authorization_header_succeeds(self):
        """A-V-14: Public registration succeeds even if client sends an expired/invalid Authorization header."""
        payload = {
            "email": "freshclient@example.com",
            "password1": "FreshPass123!",
            "password2": "FreshPass123!",
            "first_name": "Fresh",
            "last_name": "Client",
        }
        response = self.client.post(
            self.register_url,
            payload,
            format="json",
            HTTP_AUTHORIZATION="Bearer expired_stale_token_abc123",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("access", response.data)
        self.assertTrue(User.objects.filter(email="freshclient@example.com").exists())

    def test_register_missing_email(self):
        """A-V-03: Registration with missing email returns 400 Bad Request."""
        payload = {
            "password1": "AnotherPass123!",
            "password2": "AnotherPass123!",
        }
        response = self.client.post(self.register_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_success(self):
        """A-V-04: Successful login returns access and refresh tokens."""
        payload = {
            "email": self.user_email,
            "password": self.user_password,
        }
        response = self.client.post(self.login_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_login_wrong_password(self):
        """A-V-05: Login with wrong password returns 400."""
        payload = {
            "email": self.user_email,
            "password": "WrongPassword!",
        }
        response = self.client.post(self.login_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_nonexistent_user(self):
        """A-V-06: Login with non-existent email returns 400."""
        payload = {
            "email": "ghost@example.com",
            "password": "AnyPassword123!",
        }
        response = self.client.post(self.login_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_token_refresh_valid(self):
        """A-V-07: Valid refresh token produces a new access token."""
        login_res = self.client.post(
            self.login_url,
            {"email": self.user_email, "password": self.user_password},
            format="json",
        )
        refresh_token = login_res.data["refresh"]

        response = self.client.post(self.refresh_url, {"refresh": refresh_token}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)

    def test_token_refresh_invalid_token(self):
        """A-V-08: Invalid refresh token returns 401."""
        response = self.client.post(self.refresh_url, {"refresh": "invalid_jwt_token"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_logout_blacklists_refresh(self):
        """A-V-09: Logout invalidates the refresh token."""
        login_res = self.client.post(
            self.login_url,
            {"email": self.user_email, "password": self.user_password},
            format="json",
        )
        refresh_token = login_res.data["refresh"]
        access_token = login_res.data["access"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        logout_res = self.client.post(self.logout_url, {"refresh": refresh_token}, format="json")
        self.assertEqual(logout_res.status_code, status.HTTP_200_OK)

        # Refreshing with the blacklisted token should now fail
        self.client.credentials()
        ref_res = self.client.post(self.refresh_url, {"refresh": refresh_token}, format="json")
        self.assertEqual(ref_res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_authenticated(self):
        """A-V-10: Authenticated user can fetch their profile."""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.profile_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["user"]["email"], self.user_email)

    def test_me_unauthenticated(self):
        """A-V-11: Unauthenticated request to /me/ returns 401."""
        response = self.client.get(self.profile_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_me_patch_profile(self):
        """A-V-12: Updating profile fields via PATCH /me/."""
        self.client.force_authenticate(user=self.user)
        payload = {
            "first_name": "UpdatedFirst",
            "last_name": "UpdatedLast",
            "phone_number": "+919988776655",
        }
        response = self.client.patch(self.profile_url, payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["first_name"], "UpdatedFirst")
        self.assertEqual(response.data["last_name"], "UpdatedLast")
        self.assertEqual(response.data["phone_number"], "+919988776655")

    def test_auth_endpoints_latency_and_queries(self):
        """A-V-13 (Perf): Baseline benchmarks for login and profile fetch latency/queries."""
        # 1. Login latency and query baseline
        login_func = lambda: self.client.post(
            self.login_url,
            {"email": self.user_email, "password": self.user_password},
            format="json",
        )
        _, login_duration, login_queries = self.assert_queries_and_latency(
            max_queries=15,
            max_ms=2000.0,
            func=login_func,
        )
        self.assertGreater(login_queries, 0)

        # 2. Profile GET latency and query baseline
        self.client.force_authenticate(user=self.user)
        profile_func = lambda: self.client.get(self.profile_url)
        _, profile_duration, profile_queries = self.assert_queries_and_latency(
            max_queries=5,
            max_ms=250.0,
            func=profile_func,
        )
        self.assertGreaterEqual(profile_queries, 0)
