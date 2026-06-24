from rest_framework import permissions


class IsOwner(permissions.BasePermission):
    """Object-level permission: only a task's owner may access it.

    This is a defense-in-depth layer on top of the per-user queryset in the
    view. Even though `get_queryset` already filters to the current user (so a
    foreign object 404s before this runs), keeping the explicit check means the
    rule is enforced no matter how the object is fetched.
    """

    message = "You do not have permission to access this task."

    def has_object_permission(self, request, view, obj):
        return obj.user_id == request.user.id
