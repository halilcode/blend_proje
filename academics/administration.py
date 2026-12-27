from django import forms
from django.contrib import messages
from django.contrib.auth import validators
from django.contrib.auth.decorators import login_required
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _, gettext_lazy

from . import models as m
from .policies import is_admin


def require_admin(user):
    if not is_admin(user):
        raise PermissionDenied


def audit(actor, action, offering=None, **detail):
    m.AuditLog.objects.create(actor=actor, offering=offering, action=action, detail=detail)


@login_required
def dashboard(request):
    require_admin(request.user)
    totals = [(label, qs.count()) for label, qs in (
        (_("Users"), m.User.objects.all()), (_("Active student accounts"), m.User.objects.filter(role="student", is_active=True)),
        (_("Active instructor accounts"), m.User.objects.filter(role="instructor", is_active=True)),
        (_("Department heads"), m.User.objects.filter(role="head", is_active=True)),
        (_("Departments"), m.Department.objects.all()), (_("Courses"), m.Course.objects.all()),
        (_("Offerings"), m.Offering.objects.all()), (_("Unassigned offerings"), m.Offering.objects.filter(instructors=None)),
    )]
    return render(request, "admin_workspace.html", {
        "totals": totals, "events": m.AuditLog.objects.select_related("actor", "offering__course", "offering__term").order_by("-created_at")[:10],
        "departments": m.Department.objects.order_by("name"),
        "failed_imports": m.AuditLog.objects.filter(action="Grade import rejected").count(),
    })


class AccountForm(forms.ModelForm):
    username = forms.CharField(max_length=150, validators=[validators.UnicodeUsernameValidator()])
    password = forms.CharField(widget=forms.PasswordInput, required=False, strip=False,
                               help_text=gettext_lazy("Required for new accounts. Enter a new password to reset an existing account."))

    class Meta:
        model = m.User
        fields = ["first_name", "last_name", "username", "email", "role", "department",
                  "student_number", "instructor_identifier", "is_active"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            if field.label:
                field.label = _(field.label)

    def clean(self):
        values = super().clean()
        role = values.get("role")
        if role and role != "admin" and not values.get("department"):
            self.add_error("department", _("Select a department for this role."))
        if role == "student" and not values.get("student_number"):
            self.add_error("student_number", _("Enter a student number."))
        if role == "instructor" and not values.get("instructor_identifier"):
            self.add_error("instructor_identifier", _("Enter an instructor identifier."))
        if not self.instance.pk and not values.get("password"):
            self.add_error("password", _("Enter a password for the new account."))
        return values

    def _post_clean(self):
        super()._post_clean()
        password = self.cleaned_data.get("password")
        if password:
            try:
                validate_password(password, self.instance)
            except ValidationError as exc:
                self.add_error("password", exc)


@login_required
def users(request):
    require_admin(request.user)
    target = request.GET.get("edit")
    records = m.User.objects.select_related("department").order_by("username")
    instance = get_object_or_404(records, pk=target) if target and target.isdigit() else None
    form = AccountForm(request.POST or None, instance=instance, initial={"is_active": True})
    if form.is_valid():
        try:
            with transaction.atomic():
                locked = list(m.User.objects.select_for_update().filter(
                    Q(role="admin") | Q(is_superuser=True)).order_by("pk"))
                fresh_actor = m.User.objects.get(pk=request.user.pk)
                require_admin(fresh_actor)
                new = form.save(commit=False)
                old = m.User.objects.select_for_update().get(pk=new.pk) if new.pk else None
                if old:
                    active_admins = [account for account in locked if is_admin(account)]
                    if is_admin(old) and (not new.is_active or new.role != "admin") and len(active_admins) <= 1:
                        raise ValidationError(_("Keep at least one active system administrator."))
                    if old.pk == fresh_actor.pk and (new.role != "admin" or not new.is_active):
                        raise ValidationError(_("You cannot demote or deactivate your own account."))
                    if old.role != new.role or old.department_id != new.department_id:
                        if old.teaching.exists() or old.enrollment_set.exists():
                            raise ValidationError(_("Resolve existing teaching or enrollment associations before changing role or department."))
                new.is_staff = new.role == "admin"
                if new.role != "admin":
                    new.is_superuser = False
                if form.cleaned_data["password"]:
                    new.set_password(form.cleaned_data["password"])
                else:
                    new.password = old.password
                new.save()
                audit(fresh_actor, "User updated" if old else "User created", user=new.pk,
                      before={"role": old.role, "active": old.is_active, "department": old.department_id} if old else {},
                      after={"role": new.role, "active": new.is_active, "department": new.department_id})
            messages.success(request, _("User saved."))
            return redirect("manage-users")
        except (ValidationError, IntegrityError) as exc:
            form.add_error(None, str(exc) if isinstance(exc, ValidationError) else "This user identifier already exists.")
    query = request.GET.get("q", "")
    role = request.GET.get("role", "")
    if query:
        records = records.filter(Q(username__icontains=query) | Q(first_name__icontains=query)
                                 | Q(last_name__icontains=query) | Q(email__icontains=query))
    if role in m.User.Role.values:
        records = records.filter(role=role)
    return render(request, "manage_users.html", {"form": form, "records": records[:100], "roles": m.User.Role.choices})


@login_required
def registry(request, kind):
    require_admin(request.user)
    from .views import edit

    catalogs = {
        "departments": (m.Department, ["name"]),
        "courses": (m.Course, ["department", "code", "title", "credits", "ects", "archived"]),
        "terms": (m.Term, ["name", "starts_on"]),
        "offerings": (m.Offering, ["course", "term", "section"]),
        "outcomes": (m.ProgramOutcome, ["department", "number", "title", "description", "threshold", "archived"]),
    }
    if kind not in catalogs:
        raise Http404
    model, fields = catalogs[kind]
    return edit(request, model, fields, {
        "departments": _("Manage departments"), "courses": _("Manage courses"),
        "terms": _("Manage terms"), "offerings": _("Manage offerings"),
        "outcomes": _("Manage outcomes"),
    }[kind], model.objects.all(), {}, {})


@login_required
def associations(request, kind):
    require_admin(request.user)
    if kind not in {"instructors", "enrollments"}:
        raise Http404
    field = "instructors" if kind == "instructors" else "students"
    offerings = m.Offering.objects.select_related("course", "term", "course__department").order_by("-term__starts_on", "course__code")
    offering = get_object_or_404(offerings, pk=request.GET["offering"]) if request.GET.get("offering", "").isdigit() else None
    form = None
    enrolled = []
    if offering and kind == "enrollments" and request.method == "POST" and request.POST.get("operation") == "archive":
        with transaction.atomic():
            item = m.Offering.objects.select_for_update().get(pk=offering.pk)
            row = get_object_or_404(item.enrollment_set, pk=request.POST.get("enrollment", "0"))
            old = row.archived
            row.archived = request.POST.get("archived") == "1"
            row.save(update_fields=["archived"])
            audit(request.user, "Enrollment status updated", item, enrollment=row.pk, before=old, after=row.archived)
        messages.success(request, _("Enrollment status saved. Academic history was retained."))
        return redirect(request.get_full_path())
    if offering:
        role = "instructor" if kind == "instructors" else "student"
        people = m.User.objects.filter(role=role, is_active=True, department=offering.course.department).order_by("username")
        form = forms.Form(request.POST if request.method == "POST" else None)
        default = offering.instructors.all() if kind == "instructors" else people.none()
        form.fields[field] = forms.ModelMultipleChoiceField(queryset=people, initial=default, required=False)
        enrolled = offering.enrollment_set.select_related("student") if kind == "enrollments" else []
        if form.is_valid():
            with transaction.atomic():
                item = m.Offering.objects.select_for_update().get(pk=offering.pk)
                selected = list(form.cleaned_data[field])
                if kind == "instructors":
                    previous = list(item.instructors.values_list("pk", flat=True))
                    item.instructors.set(selected)
                    audit(request.user, "Instructor assignments updated", item, before=previous,
                          after=[person.pk for person in selected])
                else:
                    added = []
                    for person in selected:
                        enrollment, created = m.Enrollment.objects.get_or_create(offering=item, student=person)
                        if created:
                            added.append(enrollment.pk)
                    if added:
                        audit(request.user, "Students enrolled", item, enrollments=added)
            messages.success(request, _("Academic associations saved."))
            return redirect(request.get_full_path())
    return render(request, "associations.html", {
        "form": form, "offerings": offerings, "offering": offering, "kind": kind, "enrolled": enrolled,
    })


@login_required
def history(request):
    require_admin(request.user)
    items = m.AuditLog.objects.select_related("actor", "offering__course", "offering__term").order_by("-created_at")
    query = request.GET.get("q", "").strip()
    if query:
        items = items.filter(Q(action__icontains=query) | Q(actor__username__icontains=query)
                             | Q(offering__course__code__icontains=query))
    return render(request, "audit_history.html", {"events": items[:100]})


@login_required
def imports(request):
    require_admin(request.user)
    batches = m.ImportBatch.objects.select_related("offering__course", "offering__term", "actor").order_by("-created_at")
    return render(request, "admin_imports.html", {"batches": batches[:100]})

