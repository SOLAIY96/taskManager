from unittest.mock import patch
from django.test import override_settings
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from rest_framework.settings import api_settings

User = get_user_model()


@override_settings(
    REST_FRAMEWORK={
        "DEFAULT_AUTHENTICATION_CLASSES": (
            "rest_framework_simplejwt.authentication.JWTAuthentication",
        ),
        "DEFAULT_PERMISSION_CLASSES": (
            "rest_framework.permissions.IsAuthenticated",
        ),
        "DEFAULT_THROTTLE_CLASSES": [],
        "DEFAULT_THROTTLE_RATES": {},
        "DEFAULT_PAGINATION_CLASS": (
            "rest_framework.pagination.PageNumberPagination"
        ),
        "PAGE_SIZE": 10,
    }
)

class AuthenticationAPITests(APITestCase):
    def setUp(self):
        # Disable throttling only during these tests.
        patcher = patch(
            "rest_framework.views.APIView.check_throttles",
            return_value=None,
        )
        patcher.start()
        self.addCleanup(patcher.stop)

        self.user = User.objects.create_user(
            username="testuser",
            email="test@example.com",
            password="Strong-password-123!",
        )

    def tearDown(self):
        api_settings.reload()  

    def test_register_user_successfully(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "newuser",
                "email": "new@example.com",
                "password": "Strong-password-456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(
            User.objects.filter(username="newuser").exists()
        )
        self.assertNotIn("password", response.data)

    def test_register_rejects_duplicate_username(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "testuser",
                "email": "another@example.com",
                "password": "Strong-password-456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_rejects_short_password(self):
        response = self.client.post(
            reverse("register"),
            {
                "username": "shortpass",
                "email": "short@example.com",
                "password": "123",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_register_rejects_missing_fields(self):
        response = self.client.post(
            reverse("register"),
            {"username": "incomplete"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_login_successfully(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {
                "username": "testuser",
                "password": "Strong-password-123!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)

    def test_login_rejects_invalid_password(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {
                "username": "testuser",
                "password": "Wrong-password!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_login_rejects_unknown_user(self):
        response = self.client.post(
            reverse("token_obtain_pair"),
            {
                "username": "unknown",
                "password": "Strong-password-123!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_refresh_token_successfully(self):
        login_response = self.client.post(
            reverse("token_obtain_pair"),
            {
                "username": "testuser",
                "password": "Strong-password-123!",
            },
            format="json",
        )

        self.assertEqual(
            login_response.status_code,
            status.HTTP_200_OK,
            login_response.data,
        )

        self.assertIn("refresh", login_response.data)

        response = self.client.post(
            reverse("token_refresh"),
            {"refresh": login_response.data["refresh"]},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
            response.data,
        )

        self.assertIn("access", response.data)

    def test_refresh_rejects_invalid_token(self):
        response = self.client.post(
            reverse("token_refresh"),
            {"refresh": "invalid-token"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_401_UNAUTHORIZED,
        )

    def test_protected_endpoint_rejects_unauthenticated_user(
        self
    ):
        response = self.client.get(reverse("task-list"))

        self.assertIn(
            response.status_code,
            [
                status.HTTP_401_UNAUTHORIZED,
                status.HTTP_403_FORBIDDEN,
            ],
        )

    def test_change_password_successfully(self):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse("change-password"),
            {
                "old_password": "Strong-password-123!",
                "new_password": "Another-strong-456!",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password("Another-strong-456!")
        )

    def test_change_password_rejects_wrong_old_password(
        self
    ):
        self.client.force_authenticate(user=self.user)

        response = self.client.post(
            reverse("change-password"),
            {
                "old_password": "Wrong-password!",
                "new_password": "Another-strong-456!",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.user.refresh_from_db()

        self.assertTrue(
            self.user.check_password("Strong-password-123!")
        )

    def test_change_password_requires_authentication(
        self
    ):
        response = self.client.post(
            reverse("change-password"),
            {
                "old_password": "Strong-password-123!",
                "new_password": "Another-strong-456!",
            },
            format="json",
        )

        self.assertIn(response.status_code, [401, 403])
