from io import StringIO

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Task

User = get_user_model()


def future(hours=48):
    return timezone.now() + timezone.timedelta(hours=hours)


def past(hours=2):
    return timezone.now() - timezone.timedelta(hours=hours)


class TaskApiTestCase(APITestCase):
    """Shared setup: an authenticated user 'alice' and a second user 'bob'."""

    def setUp(self):
        self.alice = User.objects.create_user("alice", "alice@example.com", "s3curePass!")
        self.bob = User.objects.create_user("bob", "bob@example.com", "s3curePass!")
        self.token = Token.objects.create(user=self.alice)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.token.key}")
        self.list_url = reverse("task-list")

    def make_task(self, owner=None, **kwargs):
        data = {
            "title": "Sample",
            "due_date": future(),
            "priority": Task.Priority.MEDIUM,
            "status": Task.Status.PENDING,
        }
        data.update(kwargs)
        return Task.objects.create(user=owner or self.alice, **data)


class TaskCrudTests(TaskApiTestCase):
    def test_requires_authentication(self):
        self.client.credentials()  # drop the token
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_create_task(self):
        response = self.client.post(
            self.list_url,
            {"title": "Write report", "due_date": future().isoformat(), "priority": "high"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        task = Task.objects.get(id=response.data["id"])
        self.assertEqual(task.user, self.alice)  # owner taken from request, not body
        self.assertEqual(task.priority, "high")

    def test_cannot_assign_task_to_another_user(self):
        # Even if a client sends a 'user' field, it is ignored (read-only).
        response = self.client.post(
            self.list_url,
            {"title": "Sneaky", "due_date": future().isoformat(), "user": self.bob.id},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Task.objects.get(id=response.data["id"]).user, self.alice)

    def test_create_rejects_past_due_date(self):
        response = self.client.post(
            self.list_url,
            {"title": "Late", "due_date": past().isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("due_date", response.data)

    def test_create_rejects_blank_title(self):
        response = self.client.post(
            self.list_url, {"title": "   ", "due_date": future().isoformat()}, format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("title", response.data)

    def test_list_only_returns_own_tasks(self):
        self.make_task(owner=self.alice, title="Mine")
        self.make_task(owner=self.bob, title="Theirs")
        response = self.client.get(self.list_url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        titles = [t["title"] for t in response.data["results"]]
        self.assertEqual(titles, ["Mine"])

    def test_cannot_retrieve_other_users_task(self):
        bobs = self.make_task(owner=self.bob)
        response = self.client.get(reverse("task-detail", args=[bobs.id]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cannot_delete_other_users_task(self):
        bobs = self.make_task(owner=self.bob)
        response = self.client.delete(reverse("task-detail", args=[bobs.id]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertTrue(Task.objects.filter(id=bobs.id).exists())

    def test_complete_action_marks_completed(self):
        task = self.make_task(status=Task.Status.PENDING)
        response = self.client.patch(reverse("task-complete", args=[task.id]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        task.refresh_from_db()
        self.assertEqual(task.status, Task.Status.COMPLETED)

    def test_updating_due_date_resets_reminder_flag(self):
        task = self.make_task(reminder_sent=True)
        response = self.client.patch(
            reverse("task-detail", args=[task.id]),
            {"due_date": future(72).isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        task.refresh_from_db()
        self.assertFalse(task.reminder_sent)


class TaskFilterTests(TaskApiTestCase):
    def test_filter_by_status_and_priority(self):
        self.make_task(title="A", status=Task.Status.PENDING, priority=Task.Priority.HIGH)
        self.make_task(title="B", status=Task.Status.COMPLETED, priority=Task.Priority.LOW)
        res = self.client.get(self.list_url, {"status": "completed"})
        self.assertEqual([t["title"] for t in res.data["results"]], ["B"])
        res = self.client.get(self.list_url, {"priority": "high"})
        self.assertEqual([t["title"] for t in res.data["results"]], ["A"])

    def test_search_matches_title_or_description(self):
        self.make_task(title="Buy milk", description="2 litres")
        self.make_task(title="Call dentist", description="reschedule")
        res = self.client.get(self.list_url, {"search": "milk"})
        self.assertEqual([t["title"] for t in res.data["results"]], ["Buy milk"])
        res = self.client.get(self.list_url, {"search": "reschedule"})
        self.assertEqual([t["title"] for t in res.data["results"]], ["Call dentist"])

    def test_search_does_not_leak_other_users_tasks(self):
        self.make_task(owner=self.bob, title="Buy milk")
        res = self.client.get(self.list_url, {"search": "milk"})
        self.assertEqual(res.data["results"], [])


class ReminderCommandTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", "alice@example.com", "s3curePass!")
        self.no_email = User.objects.create_user("ghost", "", "s3curePass!")

    def run_command(self, **kwargs):
        out = StringIO()
        call_command("send_due_reminders", stdout=out, **kwargs)
        return out.getvalue()

    def test_overdue_task_triggers_email_and_sets_flag(self):
        task = Task.objects.create(
            user=self.user, title="Overdue", due_date=past(), reminder_sent=False
        )
        self.run_command()
        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, ["alice@example.com"])
        self.assertEqual(len(message.alternatives), 1)  # HTML alternative attached
        task.refresh_from_db()
        self.assertTrue(task.reminder_sent)

    def test_due_soon_task_triggers_email(self):
        Task.objects.create(
            user=self.user, title="Soon", due_date=future(2), reminder_sent=False
        )
        self.run_command()
        self.assertEqual(len(mail.outbox), 1)

    def test_far_future_task_not_reminded(self):
        Task.objects.create(user=self.user, title="Later", due_date=future(72))
        self.run_command()
        self.assertEqual(len(mail.outbox), 0)

    def test_completed_task_not_reminded(self):
        Task.objects.create(
            user=self.user, title="Done", due_date=past(), status=Task.Status.COMPLETED
        )
        self.run_command()
        self.assertEqual(len(mail.outbox), 0)

    def test_already_reminded_task_not_reminded_again(self):
        Task.objects.create(
            user=self.user, title="Sent", due_date=past(), reminder_sent=True
        )
        self.run_command()
        self.assertEqual(len(mail.outbox), 0)

    def test_user_without_email_is_skipped(self):
        task = Task.objects.create(user=self.no_email, title="No email", due_date=past())
        self.run_command()
        self.assertEqual(len(mail.outbox), 0)
        task.refresh_from_db()
        self.assertFalse(task.reminder_sent)  # not marked, so it can retry later

    def test_dry_run_sends_nothing_and_leaves_flag(self):
        task = Task.objects.create(user=self.user, title="Overdue", due_date=past())
        self.run_command(dry_run=True)
        self.assertEqual(len(mail.outbox), 0)
        task.refresh_from_db()
        self.assertFalse(task.reminder_sent)
