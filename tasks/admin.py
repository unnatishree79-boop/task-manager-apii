from django.contrib import admin

from .models import Task


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "user", "due_date", "priority", "status", "reminder_sent")
    list_filter = ("status", "priority", "reminder_sent")
    search_fields = ("title", "description", "user__username")
    date_hierarchy = "due_date"
    autocomplete_fields = ("user",)
    readonly_fields = ("created_at", "updated_at")
