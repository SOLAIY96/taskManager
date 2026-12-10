
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from library.models import Notification, Task

User = get_user_model()


class TaskAPITests(APITestCase):
    def setUp(self):
        self.alice = User.objects.create_user(
            username="alice",
            password="Strong-password-123!",
        )

        self.bob = User.objects.create_user(
            username="bob",
            password="Strong-password-456!",
        )

        self.task = Task.objects.create(
            owner=self.alice,
            title="Finish project",
        )

        self.url = reverse("task-list")
        self.client.force_authenticate(user=self.alice)

    @patch("library.views.send_task_notification.delay")
    def test_create_task_successfully(self, mock_notification):
        response = self.client.post(
            self.url,
            {
                "title": "Learn API testing",
                "completed": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        task = Task.objects.get(title="Learn API testing")

        self.assertEqual(task.owner, self.alice)
        self.assertFalse(task.completed)
        self.assertEqual(response.data["owner"], "alice")

        self.assertTrue(
            Notification.objects.filter(
                recipient=self.alice,
                message='Your task "Learn API testing" was created.',
            ).exists()
        )

        mock_notification.assert_called_once_with(task.id)

    def test_create_task_rejects_empty_title(self):
        response = self.client.post(
            self.url,
            {"title": "   "},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_task_rejects_missing_title(self):
        response = self.client.post(
            self.url,
            {"completed": False},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_task_automatically_assigns_owner(self):
        response = self.client.post(
            self.url,
            {
                "title": "Owner assignment",
                "owner": "bob",
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        task = Task.objects.get(title="Owner assignment")
        self.assertEqual(task.owner, self.alice)

    def test_list_returns_only_current_users_tasks(self):
        Task.objects.create(
            owner=self.bob,
            title="Bob's private task",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        results = (
            response.data["results"]
            if isinstance(response.data, dict)
            else response.data
        )

        returned_titles = [item["title"] for item in results]

        self.assertIn("Finish project", returned_titles)
        self.assertNotIn("Bob's private task", returned_titles)

    def test_retrieve_task_successfully(self):
        response = self.client.get(
            reverse("task-detail", kwargs={"pk": self.task.pk})
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["title"], "Finish project")

    def test_user_cannot_retrieve_another_users_task(self):
        bob_task = Task.objects.create(
            owner=self.bob,
            title="Private task",
        )

        response = self.client.get(
            reverse("task-detail", kwargs={"pk": bob_task.pk})
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_nonexistent_task(self):
        response = self.client.get(
            reverse("task-detail", kwargs={"pk": 99999})
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_update_task_successfully(self):
        response = self.client.patch(
            reverse("task-detail", kwargs={"pk": self.task.pk}),
            {
                "title": "Updated project",
                "completed": True,
            },
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        self.task.refresh_from_db()

        self.assertEqual(self.task.title, "Updated project")
        self.assertTrue(self.task.completed)

    def test_update_rejects_empty_title(self):
        response = self.client.patch(
            reverse("task-detail", kwargs={"pk": self.task.pk}),
            {"title": "   "},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_user_cannot_update_another_users_task(self):
        bob_task = Task.objects.create(
            owner=self.bob,
            title="Bob's task",
        )

        response = self.client.patch(
            reverse("task-detail", kwargs={"pk": bob_task.pk}),
            {"title": "Modified"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        bob_task.refresh_from_db()
        self.assertEqual(bob_task.title, "Bob's task")

    def test_delete_task_successfully(self):
        response = self.client.delete(
            reverse("task-detail", kwargs={"pk": self.task.pk})
        )

        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Task.objects.filter(pk=self.task.pk).exists())

    def test_user_cannot_delete_another_users_task(self):
        bob_task = Task.objects.create(
            owner=self.bob,
            title="Bob's task",
        )

        response = self.client.delete(
            reverse("task-detail", kwargs={"pk": bob_task.pk})
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Task.objects.filter(pk=bob_task.pk).exists())

    def test_unauthenticated_user_cannot_access_tasks(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(self.url)

        self.assertIn(response.status_code, [401, 403])

    @patch("library.views.send_task_notification.delay")
    def test_task_creation_survives_notification_enqueue_failure(
        self,
        mock_notification,
    ):
        mock_notification.side_effect = Exception("Celery unavailable")

        response = self.client.post(
            self.url,
            {"title": "Task without notification queue"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.assertTrue(
            Task.objects.filter(
                owner=self.alice,
                title="Task without notification queue",
            ).exists()
        )
