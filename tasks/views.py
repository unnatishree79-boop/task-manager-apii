from django.conf import settings
from django.db.models import Q
from django.utils.decorators import method_decorator
from django.views.decorators.cache import cache_page
from django.views.decorators.vary import vary_on_headers
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from .models import Task
from .permissions import IsOwner
from .serializers import TaskSerializer


class TaskViewSet(viewsets.ModelViewSet):
    """CRUD for the authenticated user's tasks.

    Routes provided by the DRF router:
        GET    /api/tasks/            list (own tasks, filterable)
        POST   /api/tasks/            create
        GET    /api/tasks/{id}/       retrieve
        PUT    /api/tasks/{id}/       update
        PATCH  /api/tasks/{id}/       partial update
        DELETE /api/tasks/{id}/       destroy
        PATCH  /api/tasks/{id}/complete/   mark complete (custom action)
    """

    serializer_class = TaskSerializer
    permission_classes = [IsAuthenticated, IsOwner]

    def get_queryset(self):
        """Return only the requesting user's tasks, with optional filtering.

        Building a single Q object lets us combine independent, optional
        filters (status, priority, free-text search) without writing a
        branching maze of `if param: qs = qs.filter(...)`.
        """
        # Anonymous schema generation (e.g. drf-spectacular) hits this with no
        # user; return an empty queryset rather than blowing up.
        if getattr(self, "swagger_fake_view", False) or not self.request.user.is_authenticated:
            return Task.objects.none()

        filters = Q(user=self.request.user)

        status_param = self.request.query_params.get("status")
        if status_param:
            filters &= Q(status=status_param)

        priority_param = self.request.query_params.get("priority")
        if priority_param:
            filters &= Q(priority=priority_param)

        search = self.request.query_params.get("search")
        if search:
            filters &= Q(title__icontains=search) | Q(description__icontains=search)
            # Re-apply the owner constraint: the OR above would otherwise
            # widen the query beyond the current user.
            filters &= Q(user=self.request.user)

        return Task.objects.filter(filters)

    def perform_create(self, serializer):
        # The owner always comes from the authenticated request, never the
        # request body — clients cannot create tasks for other users.
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["patch"], url_path="complete")
    def complete(self, request, pk=None):
        """Lightweight 'mark complete' toggle used by the dashboard button.

        Avoids requiring the client to PUT the whole object just to flip one
        field.
        """
        task = self.get_object()  # respects the per-user queryset + IsOwner
        task.status = Task.Status.COMPLETED
        task.save(update_fields=["status", "updated_at"])
        return Response(self.get_serializer(task).data, status=status.HTTP_200_OK)

    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)


# --- Stretch goal: caching the list endpoint ------------------------------
#
# Caching a per-user list that changes on every create/complete/delete is
# usually the WRONG call — it serves stale data. So it's opt-in via
# TASKS_LIST_CACHE_SECONDS (0/disabled by default). When enabled we:
#   (a) keep the timeout short, and
#   (b) vary on the Authorization header so user A never receives user B's
#       cached list (cache_page keys only on the URL by default, which would
#       otherwise leak data between users — the key gotcha to understand here).
if settings.TASKS_LIST_CACHE_SECONDS > 0:
    TaskViewSet.list = method_decorator(
        [
            cache_page(settings.TASKS_LIST_CACHE_SECONDS),
            vary_on_headers("Authorization"),
        ]
    )(TaskViewSet.list)
