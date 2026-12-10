
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from stripe import StripeError

from library.models import Order

User = get_user_model()


@override_settings(FRONTEND_URL="http://localhost:3000")
class CheckoutAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="checkoutuser",
            password="Strong-password-123!",
        )

        self.other_user = User.objects.create_user(
            username="otheruser",
            password="Strong-password-456!",
        )

        self.checkout_url = reverse("stripe-checkout")
        self.status_url = reverse("stripe-checkout-status")

        self.client.force_authenticate(user=self.user)

    @override_settings(STRIPE_SECRET_KEY="sk_test_example")
    @patch("library.views.stripe.checkout.Session.create")
    def test_checkout_session_created_successfully(self, mock_create):
        mock_create.return_value = SimpleNamespace(
            id="cs_test_checkout_123",
            url="https://checkout.stripe.com/test-session",
        )

        response = self.client.post(
            self.checkout_url,
            {},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertIn("order_id", response.data)
        self.assertEqual(
            response.data["checkout_url"],
            "https://checkout.stripe.com/test-session",
        )

        order = Order.objects.get(pk=response.data["order_id"])

        self.assertEqual(order.user, self.user)
        self.assertEqual(order.amount, Decimal("10.00"))
        self.assertEqual(order.currency, "USD")
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(
            order.provider_session_id,
            "cs_test_checkout_123",
        )

        mock_create.assert_called_once()

        stripe_args = mock_create.call_args.kwargs

        self.assertEqual(stripe_args["mode"], "payment")
        self.assertEqual(
            stripe_args["line_items"][0]["price_data"]["unit_amount"],
            1000,
        )
        self.assertEqual(
            stripe_args["metadata"]["order_id"],
            str(order.pk),
        )

    @override_settings(STRIPE_SECRET_KEY="")
    def test_checkout_rejects_missing_stripe_configuration(self):
        response = self.client.post(self.checkout_url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

        self.assertEqual(Order.objects.count(), 0)

    @override_settings(STRIPE_SECRET_KEY="sk_live_example")
    def test_checkout_rejects_live_stripe_key(self):
        response = self.client.post(self.checkout_url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_503_SERVICE_UNAVAILABLE,
        )

        self.assertEqual(Order.objects.count(), 0)

    @override_settings(STRIPE_SECRET_KEY="sk_test_example")
    @patch("library.views.stripe.checkout.Session.create")
    def test_stripe_failure_marks_order_as_failed(self, mock_create):
        mock_create.side_effect = StripeError("Stripe unavailable")

        response = self.client.post(self.checkout_url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_502_BAD_GATEWAY,
        )

        order = Order.objects.get(user=self.user)

        self.assertEqual(order.status, Order.Status.FAILED)
        self.assertIsNone(order.provider_session_id)

        self.assertIn("error", response.data)

    @override_settings(STRIPE_SECRET_KEY="sk_test_example")
    @patch("library.views.stripe.checkout.Session.create")
    def test_checkout_uses_server_controlled_amount(self, mock_create):
        mock_create.return_value = SimpleNamespace(
            id="cs_test_fixed_amount",
            url="https://checkout.stripe.com/test",
        )

        response = self.client.post(
            self.checkout_url,
            {
                "amount": "1.00",
                "currency": "EUR",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        order = Order.objects.get(pk=response.data["order_id"])

        self.assertEqual(order.amount, Decimal("10.00"))
        self.assertEqual(order.currency, "USD")

    def test_checkout_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.post(self.checkout_url, {}, format="json")

        self.assertIn(response.status_code, [401, 403])
        self.assertEqual(Order.objects.count(), 0)

    def test_checkout_status_requires_session_id(self):
        response = self.client.get(self.status_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

        self.assertEqual(
            response.data["error"],
            "session_id is required.",
        )

    def test_checkout_status_returns_order_details(self):
        order = Order.objects.create(
            user=self.user,
            amount=Decimal("10.00"),
            currency="USD",
            status=Order.Status.PENDING,
            provider_session_id="cs_test_status_123",
        )

        response = self.client.get(
            self.status_url,
            {"session_id": "cs_test_status_123"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.assertEqual(response.data["order_id"], order.pk)
        self.assertEqual(response.data["status"], "pending")
        self.assertEqual(response.data["amount"], "10.00")
        self.assertEqual(response.data["currency"], "USD")

    def test_checkout_status_returns_updated_paid_status(self):
        order = Order.objects.create(
            user=self.user,
            amount=Decimal("10.00"),
            currency="USD",
            status=Order.Status.PAID,
            provider_session_id="cs_test_paid_123",
        )

        response = self.client.get(
            self.status_url,
            {"session_id": order.provider_session_id},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["status"], "paid")

    def test_checkout_status_returns_404_for_unknown_session(self):
        response = self.client.get(
            self.status_url,
            {"session_id": "cs_unknown"},
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_user_cannot_access_another_users_checkout_status(self):
        order = Order.objects.create(
            user=self.other_user,
            amount=Decimal("10.00"),
            currency="USD",
            status=Order.Status.PENDING,
            provider_session_id="cs_other_user_123",
        )

        response = self.client.get(
            self.status_url,
            {"session_id": order.provider_session_id},
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_checkout_status_requires_authentication(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            self.status_url,
            {"session_id": "cs_test_status_123"},
        )

        self.assertIn(response.status_code, [401, 403])
