import time
from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from tests.base import PerformanceTestMixin
from notifications.models import (
    Notification,
    NotificationTemplate,
    NotificationChannel,
    NotificationStatus,
)
from notifications.services.notification_service import NotificationService
from notifications.services.email_service import EmailService
from notifications.tasks import send_notification_task

User = get_user_model()


class NotificationServiceTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="testuser@example.com",
            password="Testpassword123!",
        )
        self.template = NotificationTemplate.objects.create(
            code="BOOKING_CREATED",
            channel=NotificationChannel.EMAIL,
            subject="Booking {pnr} Created",
            body_text="Your booking {pnr} for flight {flight_number} is created.",
            body_html="<p>Your booking <b>{pnr}</b> is created.</p>",
        )

    @patch("notifications.tasks.send_notification_task.delay")
    def test_notification_service_send(self, mock_task_delay):
        notification = NotificationService.send(
            user=self.user,
            event_code="BOOKING_CREATED",
            context={"pnr": "ABC123", "flight_number": "AI101"},
            reference_type="booking",
        )
        self.assertIsNotNone(notification)
        self.assertEqual(notification.user, self.user)
        self.assertEqual(notification.subject, "Booking ABC123 Created")
        self.assertIn("AI101", notification.body)
        self.assertEqual(notification.status, NotificationStatus.PENDING)
        mock_task_delay.assert_called_once_with(str(notification.id))

    @patch("notifications.tasks.send_notification_task.delay")
    def test_notification_service_fallback_no_template(self, mock_task_delay):
        """N-07: Fallback to custom_subject and custom_body when template code is not found."""
        notification = NotificationService.send(
            user=self.user,
            event_code="NON_EXISTENT_CODE",
            context={},
            custom_subject="Custom Notification Subject",
            custom_body="Custom Notification Body",
        )
        self.assertIsNotNone(notification)
        self.assertEqual(notification.subject, "Custom Notification Subject")
        self.assertEqual(notification.body, "Custom Notification Body")
        mock_task_delay.assert_called_once_with(str(notification.id))

    @patch("notifications.services.email_service.EmailService.send_email", return_value=True)
    def test_send_notification_task(self, mock_send_email):
        notification = Notification.objects.create(
            user=self.user,
            channel=NotificationChannel.EMAIL,
            subject="Test Subject",
            body="Test Body",
            status=NotificationStatus.PENDING,
            metadata={"recipient_email": "testuser@example.com"},
        )
        res = send_notification_task(str(notification.id))
        self.assertEqual(res["status"], "sent")

        notification.refresh_from_db()
        self.assertEqual(notification.status, NotificationStatus.SENT)
        self.assertIsNotNone(notification.sent_at)
        mock_send_email.assert_called_once()


class NotificationAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="apiuser@example.com",
            password="Testpassword123!",
        )
        self.other_user = User.objects.create_user(
            email="otheruser@example.com",
            password="Testpassword123!",
        )
        self.client.force_authenticate(user=self.user)

        self.notif1 = Notification.objects.create(
            user=self.user,
            subject="Notif 1",
            body="Body 1",
            status=NotificationStatus.SENT,
        )
        self.notif2 = Notification.objects.create(
            user=self.user,
            subject="Notif 2",
            body="Body 2",
            status=NotificationStatus.SENT,
        )
        self.other_notif = Notification.objects.create(
            user=self.other_user,
            subject="Other Notif",
            body="Other Body",
            status=NotificationStatus.SENT,
        )

    def test_list_notifications(self):
        url = reverse("notification-list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        self.assertEqual(len(results), 2)

    def test_notification_isolation_by_user(self):
        """N-08: User cannot view notifications belonging to other users."""
        url = reverse("notification-list")
        response = self.client.get(url)
        results = response.data.get("results", response.data)
        subjects = [item["subject"] for item in results]
        self.assertNotIn("Other Notif", subjects)

    def test_unauthenticated_cannot_list(self):
        """N-09: Unauthenticated request to /notifications/ returns 401."""
        self.client.force_authenticate(user=None)
        url = reverse("notification-list")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unread_count(self):
        url = reverse("notification-unread-count")
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["unread_count"], 2)

    def test_mark_as_read(self):
        url = reverse("notification-mark-as-read", kwargs={"pk": self.notif1.id})
        response = self.client.patch(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.notif1.refresh_from_db()
        self.assertEqual(self.notif1.status, NotificationStatus.READ)
        self.assertIsNotNone(self.notif1.read_at)

    def test_mark_other_user_notification(self):
        """N-10: Marking another user's notification as read returns 404."""
        url = reverse("notification-mark-as-read", kwargs={"pk": self.other_notif.id})
        response = self.client.patch(url)
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_unread_count_decrements_after_read(self):
        """N-11: Unread count decrements after marking a notification as read."""
        unread_url = reverse("notification-unread-count")
        initial_res = self.client.get(unread_url)
        self.assertEqual(initial_res.data["unread_count"], 2)

        read_url = reverse("notification-mark-as-read", kwargs={"pk": self.notif1.id})
        self.client.patch(read_url)

        updated_res = self.client.get(unread_url)
        self.assertEqual(updated_res.data["unread_count"], 1)

    def test_mark_all_as_read(self):
        url = reverse("notification-mark-all-as-read")
        response = self.client.post(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.notif1.refresh_from_db()
        self.notif2.refresh_from_db()
        self.assertEqual(self.notif1.status, NotificationStatus.READ)
        self.assertEqual(self.notif2.status, NotificationStatus.READ)


class EmailServiceTests(APITestCase):
    @patch("notifications.services.email_service.send_mail", return_value=1)
    def test_email_service_send_success(self, mock_send_mail):
        """N-12: EmailService.send_email calls django send_mail successfully."""
        result = EmailService.send_email(
            recipient_list=["user@example.com"],
            subject="Flight Update",
            message="Your flight is on time.",
        )
        self.assertTrue(result)
        mock_send_mail.assert_called_once()

    @patch("notifications.services.email_service.send_mail", side_effect=Exception("SMTP Connection Error"))
    def test_email_service_failure_handled(self, mock_send_mail):
        """N-13: EmailService.send_email raises exception cleanly upon SMTP failure."""
        with self.assertRaises(Exception):
            EmailService.send_email(
                recipient_list=["fail@example.com"],
                subject="Test",
                message="Test",
            )


class NotificationTemplateAPITests(APITestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            email="admin_notif@example.com",
            password="AdminPassword123!",
        )
        self.regular_user = User.objects.create_user(
            email="regular_notif@example.com",
            password="UserPassword123!",
        )

    def test_notification_template_admin_crud(self):
        """N-14: Admin user can create and list notification templates."""
        self.client.force_authenticate(user=self.admin_user)
        payload = {
            "code": "FLIGHT_DELAYED",
            "channel": "email",
            "subject": "Flight {flight_number} Delayed",
            "body_text": "Your flight {flight_number} has been delayed.",
        }
        res = self.client.post("/api/v1/notification-templates/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["code"], "FLIGHT_DELAYED")

    def test_notification_template_non_admin_blocked(self):
        """N-15: Non-admin user gets 403 Forbidden on template CRUD."""
        self.client.force_authenticate(user=self.regular_user)
        payload = {
            "code": "UNAUTHORIZED_TEMPLATE",
            "channel": "email",
            "subject": "Test",
            "body_text": "Test",
        }
        res = self.client.post("/api/v1/notification-templates/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)


class NotificationPerformanceTests(APITestCase, PerformanceTestMixin):
    def setUp(self):
        self.user = User.objects.create_user(
            email="perf_notif@example.com",
            password="Password123!",
        )
        self.client.force_authenticate(user=self.user)

        for i in range(15):
            Notification.objects.create(
                user=self.user,
                subject=f"Notification {i}",
                body=f"Body {i}",
                status=NotificationStatus.SENT,
            )

    @patch("notifications.tasks.send_notification_task.delay")
    def test_notification_service_send_latency(self, mock_delay):
        """N-18 (Perf): Measure notification creation and task dispatch latency (< 100ms)."""
        send_func = lambda: NotificationService.send(
            user=self.user,
            event_code="CUSTOM_EVENT",
            context={},
            custom_subject="Perf Notification",
            custom_body="Body",
        )
        self.assert_latency_under(100.0, send_func)

    def test_notification_unread_count_queries_and_latency(self):
        """N-19 (Perf): Baseline benchmark for unread count endpoint (1 query, < 100ms)."""
        count_func = lambda: self.client.get(reverse("notification-unread-count"))
        _, duration, queries = self.assert_queries_and_latency(
            max_queries=2,
            max_ms=100.0,
            func=count_func,
        )
        self.assertEqual(queries, 1)
