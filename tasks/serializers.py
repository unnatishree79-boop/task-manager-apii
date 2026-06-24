from django.utils import timezone
from rest_framework import serializers

from .models import Task


class TaskSerializer(serializers.ModelSerializer):
    """Serializes Task instances and validates incoming task data.

    `user` and `reminder_sent` are intentionally read-only: the owner is set
    from the request in the view (never trusted from the client), and the
    reminder flag is managed only by the email job.
    """

    # Human-readable labels alongside the raw values, handy for the frontend.
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    is_overdue = serializers.BooleanField(read_only=True)

    class Meta:
        model = Task
        fields = [
            "id",
            "title",
            "description",
            "due_date",
            "priority",
            "priority_display",
            "status",
            "status_display",
            "is_overdue",
            "reminder_sent",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "reminder_sent", "created_at", "updated_at"]

    def validate_title(self, value: str) -> str:
        if not value.strip():
            raise serializers.ValidationError("Title cannot be blank.")
        return value.strip()

    def validate_due_date(self, value):
        # Only enforce "not in the past" when creating. On update we allow
        # past dates so a user can, e.g., record that something was due
        # yesterday without the form rejecting it.
        if self.instance is None and value < timezone.now():
            raise serializers.ValidationError("Due date cannot be in the past.")
        return value

    def update(self, instance, validated_data):
        # If the due date moves, the previously-sent reminder is no longer
        # valid — reset the flag so the job can remind again for the new date.
        new_due = validated_data.get("due_date")
        if new_due is not None and new_due != instance.due_date:
            instance.reminder_sent = False
        return super().update(instance, validated_data)
