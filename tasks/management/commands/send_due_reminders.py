"""Management command: email users about tasks that are due soon or overdue.

Usage:
    python manage.py send_due_reminders            # send and mark as sent
    python manage.py send_due_reminders --dry-run  # report only, send nothing
    python manage.py send_due_reminders --window 48  # look 48h ahead

In production this is invoked on a schedule (cron / Celery beat / platform
scheduler) — see the README. The logic is fully exercisable by running it
manually, which is how it's tested.
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand
from django.template.loader import render_to_string
from django.utils import timezone

from tasks.models import Task


class Command(BaseCommand):
    help = "Email reminders for tasks due within the reminder window or overdue."

    def add_arguments(self, parser):
        parser.add_argument(
            "--window",
            type=int,
            default=settings.REMINDER_WINDOW_HOURS,
            help="Hours ahead to treat a task as 'due soon' (default from settings).",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List who would be emailed without sending or marking anything.",
        )

    def handle(self, *args, **options):
        window_hours = options["window"]
        dry_run = options["dry_run"]

        now = timezone.now()
        cutoff = now + timezone.timedelta(hours=window_hours)

        # Due soon (due_date <= cutoff) OR already overdue — both satisfy
        # due_date <= cutoff. Skip completed tasks and any already reminded.
        # select_related('user') avoids an extra query per task for the email.
        due_tasks = (
            Task.objects.select_related("user")
            .filter(reminder_sent=False, due_date__lte=cutoff)
            .exclude(status=Task.Status.COMPLETED)
            .order_by("user_id", "due_date")
        )

        sent_count = 0
        skipped_no_email = 0
        reminded_ids = []

        for task in due_tasks:
            recipient = task.user.email
            if not recipient:
                # Can't email a user with no address on file.
                skipped_no_email += 1
                self.stdout.write(
                    self.style.WARNING(
                        f"Skipping task #{task.id} '{task.title}': "
                        f"user '{task.user.username}' has no email."
                    )
                )
                continue

            if dry_run:
                self.stdout.write(
                    f"[dry-run] would email {recipient} about #{task.id} "
                    f"'{task.title}' (due {task.due_date:%Y-%m-%d %H:%M %Z})"
                )
                continue

            self._send_reminder(task, recipient, now)
            reminded_ids.append(task.id)
            sent_count += 1
            self.stdout.write(
                self.style.SUCCESS(f"Reminded {recipient} about #{task.id} '{task.title}'")
            )

        # Mark everything sent in one query rather than one save() per task.
        if reminded_ids:
            Task.objects.filter(id__in=reminded_ids).update(reminder_sent=True)

        summary = (
            f"Done. Sent {sent_count} reminder(s); "
            f"skipped {skipped_no_email} task(s) with no email."
        )
        if dry_run:
            summary = f"[dry-run] {due_tasks.count()} task(s) matched. Nothing sent."
        self.stdout.write(self.style.SUCCESS(summary))

    def _send_reminder(self, task, recipient, now):
        """Compose and send one plain-text + HTML reminder email."""
        overdue = task.due_date < now
        context = {
            "task": task,
            "username": task.user.get_username(),
            "overdue": overdue,
        }
        subject = (
            f"[Overdue] {task.title}" if overdue else f"[Reminder] {task.title} is due soon"
        )
        text_body = render_to_string("tasks/email/reminder.txt", context)
        html_body = render_to_string("tasks/email/reminder.html", context)

        message = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[recipient],
        )
        message.attach_alternative(html_body, "text/html")
        message.send()
