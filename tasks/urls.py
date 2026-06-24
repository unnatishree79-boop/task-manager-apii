from rest_framework.routers import DefaultRouter

from .views import TaskViewSet

router = DefaultRouter()
router.register(r"tasks", TaskViewSet, basename="task")

# Router generates: /tasks/, /tasks/{pk}/, and /tasks/{pk}/complete/
urlpatterns = router.urls
