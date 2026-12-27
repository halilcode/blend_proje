from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from . import models as m
from .grades import save_grades
from .scoring import profile
from .test_support import seed_test_demo



class RoleAccessTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            seed_test_demo()
        cls.elif_user = m.User.objects.get(username="demo-student")
        cls.head = m.User.objects.get(username="demo-head")
        cls.teacher = m.User.objects.get(username="demo-instructor-1")
        cls.admin = m.User.objects.get(username="demo-admin")
        cls.reference = m.Offering.objects.get(course__code="CSE 311")
        cls.other = m.Offering.objects.get(course__code="CSE 321")
        cls.exam = cls.reference.assessment_set.get(name="Midterm")
        cls.enrollment = cls.reference.enrollment_set.get(student=cls.elif_user)

    def test_published_student_records_only(self):
        self.client.force_login(self.elif_user)
        records = self.client.get(reverse("my-grades"))
        self.assertContains(records, "Midterm")
        self.assertNotContains(records, ">Draft<")
        self.assertEqual(self.client.get(reverse("course-record", args=[self.enrollment.pk])).status_code, 200)
        other = self.reference.enrollment_set.exclude(student=self.elif_user).first()
        self.assertEqual(self.client.get(reverse("course-record", args=[other.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("gradebook", args=[self.reference.pk, self.exam.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("manage-users")).status_code, 403)

    def test_head_can_view_but_not_write_grades_or_assign(self):
        self.client.force_login(self.head)
        self.assertContains(self.client.get(reverse("department-grades")), "Read-only access")
        self.assertEqual(self.client.get(reverse("course-record", args=[self.enrollment.pk])).status_code, 200)
        for route in ("gradebook", "grade-import", "publish"):
            url = reverse(route, args=[self.reference.pk, self.exam.pk])
            self.assertEqual(self.client.post(url, {"published": "0"}).status_code, 404, route)
        with self.assertRaises(PermissionDenied):
            save_grades(self.head, self.reference, self.exam, [(self.enrollment, Decimal(12), 1)])
        self.assertEqual(self.client.get(reverse("manage-associations", args=["instructors"])).status_code, 403)
        self.exam.refresh_from_db()
        self.assertTrue(self.exam.published)
        other = m.Department.objects.create(name="Other")
        self.assertEqual(self.client.get(reverse("contribution-matrix", args=[other.pk])).status_code, 404)

    def test_instructor_assignment_revocation_and_contribution_scope(self):
        self.client.force_login(self.teacher)
        assigned = reverse("gradebook", args=[self.reference.pk, self.exam.pk])
        self.assertEqual(self.client.get(assigned).status_code, 200)
        self.assertEqual(self.client.get(reverse("offering", args=[self.other.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("contribution-matrix", args=[self.head.department_id])).status_code, 404)
        self.assertEqual(self.client.post(reverse("configure", args=[self.reference.pk, "course-weight"])).status_code, 404)
        self.client.force_login(self.admin)
        url = reverse("manage-associations", args=["instructors"]) + f"?offering={self.reference.pk}"
        self.assertEqual(self.client.post(url, {}).status_code, 302)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(assigned).status_code, 404)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(url, {"instructors": [self.teacher.pk]}).status_code, 302)
        self.client.force_login(self.teacher)
        self.assertEqual(self.client.get(assigned).status_code, 200)

    def test_matrix_preview_validation_scoring_and_audit(self):
        self.client.force_login(self.head)
        url = reverse("contribution-matrix", args=[self.head.department_id])
        page = self.client.get(url)
        self.assertContains(page, "Contribution Matrix")
        form = page.context["form"]
        values = {name: field.initial if field.initial is not None else ""
                  for name, field in form.fields.items()}
        key = m.CourseWeight.objects.filter(offering=self.reference).order_by("outcome__number").first()
        field_name = f"w_{self.reference.pk}_{key.outcome_id}"
        self.assertContains(self.client.post(url, {**values, field_name: "6"}), "less than or equal to 5")
        raw = m.Grade.objects.get(enrollment=self.enrollment, assessment=self.exam).points
        before = profile(self.elif_user).get(key.outcome_id).value
        preview = self.client.post(url, {**values, field_name: "5", "action": "preview", "student": self.elif_user.pk})
        self.assertContains(preview, "Proposed")
        key.refresh_from_db()
        self.assertEqual(key.weight, values[field_name])
        self.assertEqual(self.client.post(url, {**values, field_name: "5"}).status_code, 302)
        self.assertContains(self.client.post(url, {**values, field_name: "4"}), "matrix changed")
        key.refresh_from_db()
        self.assertEqual(key.weight, 5)
        self.assertNotEqual(profile(self.elif_user).get(key.outcome_id).value, before)
        self.assertEqual(m.Grade.objects.get(enrollment=self.enrollment, assessment=self.exam).points, raw)
        self.assertEqual(m.AuditLog.objects.filter(action="Contribution matrix updated").count(), 1)
        self.assertEqual(self.client.get(url + "?export=xlsx").status_code, 200)

    def test_user_creation_and_last_admin_guard(self):
        self.client.force_login(self.admin)
        url = reverse("manage-users")
        self.assertEqual(self.client.post(url, {
            "username": "new-instructor", "first_name": "Demo", "last_name": "Teacher",
            "role": "instructor", "department": self.teacher.department_id, "instructor_identifier": "T-100",
            "is_active": "on", "password": "LocalTestPass-2026!",
        }).status_code, 302)
        account = m.User.objects.get(username="new-instructor")
        self.assertTrue(account.check_password("LocalTestPass-2026!"))
        response = self.client.post(url + f"?edit={self.admin.pk}", {
            "username": self.admin.username, "role": "admin",
        })
        self.assertContains(response, "at least one active system administrator")
        self.assertEqual(self.client.get(reverse("audit-history")).status_code, 200)

    def test_head_manages_own_catalog(self):
        self.client.force_login(self.head)
        self.assertEqual(self.client.post(reverse("department-settings", args=["outcome"]), {
            "number": 12, "title": "New target", "description": "Practice goal", "threshold": 75,
        }).status_code, 302)
        self.assertTrue(m.ProgramOutcome.objects.filter(department=self.head.department, number=12).exists())
        self.assertEqual(self.client.post(reverse("department-settings", args=["course"]), {
            "code": "CSE QA", "title": "Quality Engineering", "credits": 3, "ects": 5,
        }).status_code, 302)
        self.assertTrue(m.Course.objects.filter(department=self.head.department, code="CSE QA").exists())

    def test_admin_archives_enrollment_without_changing_grade_or_student_score(self):
        self.client.force_login(self.admin)
        url = reverse("manage-associations", args=["enrollments"]) + f"?offering={self.reference.pk}"
        original = grade_state(self.enrollment, self.exam)
        response = self.client.post(url, {"operation": "archive", "enrollment": self.enrollment.pk, "archived": "1"})
        self.assertEqual(response.status_code, 302)
        self.enrollment.refresh_from_db()
        self.assertTrue(self.enrollment.archived)
        self.assertEqual(grade_state(self.enrollment, self.exam), original)
        with self.assertRaises(ValidationError):
            save_grades(self.teacher, self.reference, self.exam, [(self.enrollment, Decimal("0"), 1)])

    def test_head_enrollment_links_open_read_only_records(self):
        self.client.force_login(self.head)
        index = reverse("department-settings", args=["enrollment"])
        record = reverse("course-record", args=[self.enrollment.pk])
        self.assertContains(self.client.get(index), f'href="{record}"')
        self.assertRedirects(self.client.get(f"{index}?edit={self.enrollment.pk}"), record)
        self.assertContains(self.client.get(record), "Read-only access")
        self.assertEqual(self.client.post(f"{index}?edit={self.enrollment.pk}", {}).status_code, 404)
        foreign = m.Department.objects.create(name="External department")
        outsider = m.User.objects.create(username="outside-student", department=foreign)
        cross = m.Enrollment.objects.create(offering=self.reference, student=outsider)
        self.assertNotContains(self.client.get(index), outsider.username)
        external_record = reverse("course-record", args=[cross.pk])
        self.assertEqual(self.client.get(external_record).status_code, 404)

    def test_head_grade_view_and_api_exclude_drafts(self):
        self.exam.published = False
        self.exam.save(update_fields=["published"])
        self.assertEqual(self.client.get(reverse("api-grades")).status_code, 401)
        self.client.force_login(self.head)
        page = self.client.get(reverse("department-grades"), {"offering": self.reference.pk})
        self.assertNotContains(page, "Midterm")
        self.assertNotContains(page, "Grade weight")
        record = self.client.get(reverse("course-record", args=[self.enrollment.pk]))
        self.assertNotContains(record, ">Draft<")
        response = self.client.get(reverse("api-grades"))
        self.assertEqual(response.status_code, 200)
        self.assertTrue(all(row["assessment__name"] != "Midterm" or
                            row["enrollment__offering__course__code"] != "CSE 311"
                            for row in response.json()["results"]))
        self.assertEqual(self.client.post(reverse("api-grades")).status_code, 405)

    def test_sign_in_limits_repeated_attempts(self):
        url = reverse("login")
        for _ in range(8):
            self.assertEqual(self.client.post(url, {"username": "demo-student", "password": "wrong"}).status_code, 200)
        response = self.client.post(url, {"username": "DEMO-STUDENT", "password": "wrong"})
        self.assertContains(response, "Too many sign-in attempts", status_code=429)
        self.assertGreater(int(response["Retry-After"]), 0)
        self.assertEqual(self.client.post(url, {"username": "demo-head", "password": "wrong"}).status_code, 200)
        self.assertTrue(self.client.get(reverse("admin:login")).url.startswith(url + "?"))

    @override_settings(DEBUG=False)
    def test_branded_errors_and_language_switch(self):
        self.assertContains(self.client.get("/missing/"), "Outcomia", status_code=404)
        response = self.client.post(reverse("set_language"), {"language": "tr", "next": reverse("login")})
        self.assertEqual(response.status_code, 302)
        self.assertContains(self.client.get(reverse("login")), 'lang="tr"')
        self.assertContains(self.client.get(reverse("login")), "Giriş yap")
        self.client.force_login(self.elif_user)
        self.assertContains(self.client.get(reverse("manage-users")), "Outcomia", status_code=403)

    @override_settings(GRADE_EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_publication_sends_private_email_once(self):
        from django.core import mail

        self.exam.published = False
        self.exam.save(update_fields=["published"])
        self.elif_user.email = "student@example.test"
        self.elif_user.save(update_fields=["email"])
        self.client.force_login(self.teacher)
        url = reverse("publish", args=[self.reference.pk, self.exam.pk])
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.client.post(url, {"published": "1"}).status_code, 302)
            self.assertEqual(self.client.post(url, {"published": "1"}).status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.elif_user.email])

    @override_settings(THRESHOLD_EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_threshold_alert_on_first_below_threshold_measurement(self):
        from django.core import mail

        m.Assessment.objects.filter(offering__term=self.reference.term).update(published=False)
        m.ProgramOutcome.objects.filter(department=self.head.department).update(threshold=100)
        self.elif_user.email = "student@example.test"
        self.elif_user.save(update_fields=["email"])
        self.client.force_login(self.teacher)
        url = reverse("publish", args=[self.reference.pk, self.exam.pk])
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, {"published": "1"})
            self.client.post(url, {"published": "1"})
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.elif_user.email])
        self.assertIn("threshold", mail.outbox[0].body)

    @override_settings(THRESHOLD_EMAIL_ENABLED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_threshold_alert_on_crossing_from_published_grade_edit(self):
        from django.core import mail

        m.Assessment.objects.filter(offering__term=self.reference.term).exclude(pk=self.exam.pk).update(published=False)
        m.ProgramOutcome.objects.filter(department=self.head.department).update(threshold=70)
        self.elif_user.email = "student@example.test"
        self.elif_user.save(update_fields=["email"])
        m.Grade.objects.filter(assessment=self.exam, enrollment=self.enrollment).update(points=self.exam.maximum)
        _, revision = grade_state(self.enrollment, self.exam)
        with self.captureOnCommitCallbacks(execute=True):
            save_grades(self.teacher, self.reference, self.exam, [(self.enrollment, Decimal(5), revision)])
        self.assertEqual(len(mail.outbox), 1)
        _, revision = grade_state(self.enrollment, self.exam)
        with self.captureOnCommitCallbacks(execute=True):
            save_grades(self.teacher, self.reference, self.exam, [(self.enrollment, Decimal(4), revision)])
        self.assertEqual(len(mail.outbox), 1)

    def test_turkish_staff_views_and_javascript_catalog(self):
        self.client.post(reverse("set_language"), {"language": "tr", "next": "/"})
        for user, expected in (
            (self.teacher, "Ders çalışma alanı"), (self.head, "Çıktı analizi"), (self.admin, "Sistem yönetimi"),
        ):
            self.client.force_login(user)
            self.assertContains(self.client.get(reverse("dashboard")), expected)
        catalog = self.client.get(reverse("javascript-catalog")).content.decode()
        self.assertIn("Kaydedilmemi", catalog)



def grade_state(enrollment, assessment):
    return m.Grade.objects.filter(enrollment=enrollment, assessment=assessment).values_list("points", "revision").get()
