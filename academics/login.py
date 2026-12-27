from datetime import timedelta
import os
import unicodedata

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import LoginView
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.utils.translation import gettext as _

from .models import DashboardVisit, LoginAttemptWindow, User
from .workspace import capture_snapshot


class OutcomiaLogin(LoginView):
    def post(self, request, *args, **kwargs):
        account = unicodedata.normalize("NFKC", request.POST.get("username", "").strip()).casefold()[:255]
        if not account:
            return super().post(request, *args, **kwargs)
        identity = salted_hmac("outcomia.login", account, algorithm="sha256").hexdigest()
        now = timezone.now()
        with transaction.atomic():
            LoginAttemptWindow.objects.filter(expires_at__lte=now).delete()
            window, _created = LoginAttemptWindow.objects.select_for_update().get_or_create(
                identity=identity, defaults={"expires_at": now + timedelta(minutes=15)},
            )
            limited = window.attempts >= 8
            if not limited:
                window.attempts += 1
                window.save(update_fields=["attempts"])
        if limited:
            messages.error(request, _("Too many sign-in attempts. Try again in 15 minutes."))
            form = self.get_form_class()(request=request)
            response = self.render_to_response(self.get_context_data(form=form), status=429)
            response["Retry-After"] = str(max(1, int((window.expires_at - now).total_seconds())))
            return response
        response = super().post(request, *args, **kwargs)
        if request.user.is_authenticated:
            LoginAttemptWindow.objects.filter(identity=identity).delete()
        return response

    def form_valid(self, form):
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=form.get_user().pk)
            previous = user.dashboard_visits.order_by("-started_at", "-pk").first()
            previous_login = user.last_login
            baseline = previous.snapshot if previous and previous.started_at == previous_login else {}
            snapshot = capture_snapshot(user)
            response = super().form_valid(form)
            # Django's successful login signal has now written the new timestamp.
            visit = DashboardVisit.objects.create(
                user=user, previous_login_at=previous_login, started_at=self.request.user.last_login,
                snapshot=snapshot, baseline=baseline,
            )
            self.request.session["dashboard_visit"] = visit.pk
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        if settings.DEBUG and os.getenv("OUTCOMIA_DEMO_SELECTOR") == "1":
            by_role = {}
            for role, username in User.objects.filter(demo_key__startswith="rbac-", is_active=True).order_by("username").values_list("role", "username"):
                by_role.setdefault(role, []).append(username)
            context["demo_roles"] = [(label, by_role.get(role)) for role, label in User.Role.choices if by_role.get(role)]
        return context
