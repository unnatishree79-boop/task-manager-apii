from django.conf import settings
from django.db import models
from django.utils import timezone


class Task(models.Model):
    """A single to-do item belonging to one user."""

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        MEDIUM = "medium", "Medium"
        HIGH = "high", "High"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tasks",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    due_date = models.DateTimeField()
    priority = models.CharField(
        max_length=10, choices=Priority.choices, default=Priority.MEDIUM
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.PENDING
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    # Set to True once a due-date reminder email has been sent, so the
    # management command never emails the same task twice.
    reminder_sent = models.BooleanField(default=False)

    class Meta:
        ordering = ["due_date", "-priority"]
        indexes = [
            # The reminder query filters on these columns together, so a
            # composite index keeps it fast as the table grows.
            models.Index(fields=["reminder_sent", "status", "due_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.get_status_display()})"

    @property
    def is_overdue(self) -> bool:
        return self.status != self.Status.COMPLETED and self.due_date < timezone.now()
