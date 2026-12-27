import os
from unittest.mock import patch
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from academics.models import Department, Enrollment, Grade, Offering, User


class Command(BaseCommand):
    help = "Create opt-in fictional accounts for the four-role demonstration."

    @transaction.atomic
    def handle(self, *args, **kwargs):
        if not settings.DEBUG:
            raise CommandError("Role demo accounts are available only in development.")
        password = os.environ.get("OUTCOMIA_ROLE_DEMO_PASSWORD")
        if not password:
            raise CommandError("Set OUTCOMIA_ROLE_DEMO_PASSWORD to a strong local demo password.")
        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        with patch.dict(os.environ, {"OUTCOMIA_DEMO_PASSWORD": password}):
            call_command("seed_demo")
        department = Department.objects.get(name="Computer Engineering")
        definitions = [
            ("elif", "student", "Elif", "Yilmaz", "DEMO-RBAC-01"),
            ("can", "student", "Can", "Demir", "DEMO-RBAC-02"),
            ("deniz", "student", "Deniz", "Kaya", "DEMO-RBAC-03"),
            ("mert", "student", "Mert", "Aydin", "DEMO-RBAC-04"),
            ("hoca", "instructor", "Demo", "Instructor", "DEMO-RBAC-I01"),
            ("hoca2", "instructor", "Demo", "Instructor 2", "DEMO-RBAC-I02"),
            ("bolum_baskani", "head", "Demo", "Department Head", None),
            ("admin", "admin", "Demo", "Administrator", None),
        ]
        offerings = list(Offering.objects.filter(course__department=department).select_related("course", "term"))
        for position, (username, role, first, last, identifier) in enumerate(definitions):
            key = "rbac-" + username
            account = User.objects.filter(demo_key=key).first()
            if account is not None:
                self.stdout.write(f"{role}: {account.username} (existing credentials preserved)")
                continue
            candidate = username
            suffix = 0
            while User.objects.filter(username=candidate).exists():
                suffix += 1
                candidate = f"{username}-rbac-{suffix}"
            account = User(username=candidate, role=role, first_name=first, last_name=last,
                           department=department, demo_key=key, is_staff=role == "admin")
            if role == "student":
                account.student_number = identifier
            if role == "instructor":
                account.instructor_identifier = identifier
            account.set_password(password)
            account.save()
            if role == "instructor":
                code = "CSE 311" if username == "hoca" else "CSE 321"
                for offering in offerings:
                    if offering.course.code == code:
                        offering.instructors.add(account)
            if role == "student":
                for ix, offering in enumerate(offerings):
                    if position and ix % 3 == position % 3:
                        continue
                    enrollment = Enrollment.objects.create(student=account, offering=offering)
                    for assessment in offering.assessment_set.all():
                        if position == 0 and offering.course.code == "CSE 311" and assessment.name in {"Midterm", "Project"}:
                            points = Decimal(90 if assessment.name == "Midterm" else 80)
                        elif assessment.name == "Final" and position % 2 == 0:
                            continue
                        else:
                            points = (assessment.maximum * Decimal(61 + position * 7 + (ix * 3) % 14) / 100).quantize(Decimal(".01"))
                        Grade.objects.create(enrollment=enrollment, assessment=assessment, points=min(points, assessment.maximum))
            self.stdout.write(f"{role}: {account.username}")
