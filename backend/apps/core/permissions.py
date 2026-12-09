from rest_framework.permissions import BasePermission

from apps.accounts.models import Role


class _RolePermission(BasePermission):
    role = None

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.role == self.role)


class IsPassenger(_RolePermission):
    role = Role.PASSENGER
    message = "Passenger access required."


class IsAdminRole(_RolePermission):
    role = Role.ADMIN
    message = "Administrator access required."


class IsAirlineStaff(BasePermission):
    """Airline staff attached to an active airline."""

    message = "Airline staff access required."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.role == Role.AIRLINE_STAFF):
            return False
        membership = getattr(user, "airline_membership", None)
        return membership is not None and membership.airline.is_active
