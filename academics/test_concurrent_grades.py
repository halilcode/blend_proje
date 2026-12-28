from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from queue import Queue
from time import monotonic, sleep
from unittest import skipUnless

from django.core.exceptions import ValidationError
from django.db import connection, connections, transaction
from django.test import TransactionTestCase

from .grades import save_grades
from .models import Assessment, AuditLog, Course, Department, Enrollment, Grade, Offering, Term, User


@skipUnless(connection.vendor == "postgresql", "PostgreSQL row-lock integration test")
class ConcurrentGradesTests(TransactionTestCase):
    def setUp(self):
        department = Department.objects.create(name="Lock testing")
        course = Course.objects.create(department=department, code="LOCK", title="Lock testing")
        term = Term.objects.create(name="Test term", starts_on="2026-01-01")
        self.offering = Offering.objects.create(course=course, term=term)
        self.assessment = Assessment.objects.create(offering=self.offering, name="Exam", maximum=100)
        self.actor = User.objects.create(username="grader", role="instructor", department=department)
        self.offering.instructors.add(self.actor)
        student = User.objects.create(username="learner", role="student", department=department)
        self.enrollment = Enrollment.objects.create(student=student, offering=self.offering)

    def assert_conflicting_write(self, revision):
        waiting_pid = Queue()

        def save_competing_grade():
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '10s'")
                    cursor.execute("SELECT pg_backend_pid()")
                    waiting_pid.put(cursor.fetchone()[0])
                save_grades(self.actor, self.offering, self.assessment, [(self.enrollment, Decimal(40), revision)])
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=1) as worker:
            with transaction.atomic():
                save_grades(self.actor, self.offering, self.assessment, [(self.enrollment, Decimal(85), revision)])
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_backend_pid()")
                    writer_pid = cursor.fetchone()[0]
                    result = worker.submit(save_competing_grade)
                    competitor_pid = waiting_pid.get(timeout=5)
                    deadline = monotonic() + 5
                    blockers = []
                    while monotonic() < deadline:
                        cursor.execute("SELECT pg_blocking_pids(%s)", [competitor_pid])
                        blockers = cursor.fetchone()[0]
                        if writer_pid in blockers:
                            break
                        sleep(0.02)
                    self.assertIn(writer_pid, blockers)
            with self.assertRaises(ValidationError):
                result.result(timeout=10)

        grade = Grade.objects.get(assessment=self.assessment, enrollment=self.enrollment)
        self.assertEqual(grade.points, 85)
        self.assertEqual(grade.revision, revision + 1)
        self.assertEqual(AuditLog.objects.filter(offering=self.offering).count(), 1)

    def test_competing_updates_keep_first_commit(self):
        Grade.objects.create(assessment=self.assessment, enrollment=self.enrollment, points=65)
        self.assert_conflicting_write(revision=1)

    def test_competing_creates_leave_only_one_grade(self):
        self.assert_conflicting_write(revision=0)
