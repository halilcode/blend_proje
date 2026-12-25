from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    """
    Let only users with one of `roles` open a view; admins may open everything.

    Anonymous users go to the login page, everyone else gets a 403. This checks
    the role only: a view that shows one course or student must still check that
    the object belongs to the user (and answer 404 if it does not).
    """
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(request, *args, **kwargs):
            if request.user.is_admin or request.user.role in roles:
                return view(request, *args, **kwargs)
            raise PermissionDenied
        return wrapped
    return decorator
