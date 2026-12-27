import os
from datetime import date
from decimal import Decimal
from random import Random

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from academics.catalog import OUTCOMES
from academics.models import (
    Assessment, AssessmentWeight, Course, CourseWeight, Department, Enrollment,
    Grade, LearningOutcome, Offering, OutcomeWeight, ProgramOutcome, Term, User,
)


class Command(BaseCommand):
    help = "Create fictional demonstration records without resetting edited records."

    @transaction.atomic
    def handle(self, *args, **options):
        if not (settings.DEBUG or settings.ALLOW_DEMO_DATA):
            raise CommandError("Demo data is only available in development. Set OUTCOMIA_ALLOW_DEMO=1 to override.")
        department, _ = Department.objects.get_or_create(name="Computer Engineering")
        supplied_password = os.environ.get("OUTCOMIA_DEMO_PASSWORD")
        if not supplied_password:
            raise CommandError("Set OUTCOMIA_DEMO_PASSWORD to a new synthetic development password.")
        password = make_password(supplied_password)
        rng = Random(311321)

        def account(username, role, first_name, last_name, **fields):
            user, _ = User.objects.get_or_create(username=username, defaults={
                "role": role, "first_name": first_name, "last_name": last_name,
                "department": department, "password": password, **fields,
            })
            return user

        account("demo-head", "head", "Robin", "Alder")
        account("demo-admin", "admin", "Alex", "Quill", is_staff=True, is_superuser=True)
        instructors = [account(f"demo-instructor-{i}", "instructor", first, last)
                       for i, (first, last) in enumerate([
                           ("Avery", "Rowan"), ("Briar", "Slate"), ("Casey", "Linden"), ("Jules", "Reed"),
                       ], 1)]
        students = [account("demo-student" if i == 1 else f"demo-student-{i}", "student",
                            "Sample" if i == 1 else f"Learner {i:03}", "Demo",
                            student_number=f"D{i:04}", cohort=str(2024 + i % 3))
                    for i in range(1, 101)]
        outcomes = [ProgramOutcome.objects.get_or_create(
            department=department, number=index, defaults={"title": title, "description": description}
        )[0] for index, (title, description) in enumerate(OUTCOMES, 1)]
        spring, _ = Term.objects.get_or_create(name="Spring 2026", defaults={"starts_on": date(2026, 2, 16)})
        fall, _ = Term.objects.get_or_create(name="Fall 2026", defaults={"starts_on": date(2026, 9, 28)})
        courses = [
            ("CSE 311", "Software Engineering"), ("CSE 321", "Data Systems"),
            ("MAT 241", "Discrete Mathematics"), ("CSE 213", "Data Structures"),
            ("CSE 222", "Computer Networks"), ("CSE 340", "Human–Computer Interaction"),
            ("CSE 360", "Engineering Ethics"), ("CSE 402", "Systems Design"),
        ]
        for index, (code, title) in enumerate(courses):
            reference = index == 0
            course, _ = Course.objects.get_or_create(department=department, code=code, defaults={"title": title})
            offering, created = Offering.objects.get_or_create(course=course, term=fall if index < 5 else spring)
            if created:
                offering.instructors.add(instructors[index % 4])
            learning = [LearningOutcome.objects.get_or_create(
                offering=offering, code=f"LO {i}", defaults={"description": description}
            )[0] for i, description in enumerate([
                "Apply course methods to a structured engineering problem.",
                "Evaluate results and communicate a justified solution.",
            ], 1)]
            assessments = [Assessment.objects.get_or_create(
                offering=offering, name=name, defaults={"maximum": maximum, "published": published}
            )[0] for name, maximum, published in [
                ("Midterm", 100, True), ("Project", 100 if reference else 50, True), ("Final", 100, False),
            ]]
            for assessment_index, learning_index, weight in [
                (0, 0, ".60"), (1, 0, ".40"), (0, 1, ".40"), (1, 1, "1.00"),
            ] + ([] if reference else [(2, 1, ".60")]):
                AssessmentWeight.objects.get_or_create(
                    assessment=assessments[assessment_index], learning=learning[learning_index],
                    defaults={"weight": Decimal(weight)},
                )
            targets = (0, 1) if reference else ((index + 1) % 11, (index + 4) % 11)
            for lo_index, target, weight in [(0, targets[0], 1), (1, targets[0], ".5"), (1, targets[1], 1)]:
                OutcomeWeight.objects.get_or_create(
                    learning=learning[lo_index], outcome=outcomes[target], defaults={"weight": Decimal(weight)},
                )
            for target in targets:
                CourseWeight.objects.get_or_create(
                    offering=offering, outcome=outcomes[target], defaults={"weight": 1 + index % 5},
                )
            for student_index, student in enumerate(students):
                if student_index != 0 and (student_index + index) % 3 == 0:
                    continue
                enrollment, _ = Enrollment.objects.get_or_create(offering=offering, student=student)
                for i, assessment in enumerate(assessments):
                    if reference and student_index == 0 and i < 2:
                        points = (90, 80)[i]
                    elif rng.random() < .07:
                        continue
                    else:
                        mean = 57 + student_index % 35
                        percent = max(0, min(100, round(rng.gauss(mean, 13))))
                        points = Decimal(percent) * assessment.maximum / 100
                    Grade.objects.get_or_create(enrollment=enrollment, assessment=assessment, defaults={"points": points})
        self.stdout.write(self.style.SUCCESS("Demo ready: 100 students, 8 courses, 11 outcomes."))
