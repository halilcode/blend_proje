from decimal import Decimal

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import models as m
from .grades import save_grades
from .test_support import DEMO_TEST_PASSWORD, seed_test_demo



class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            seed_test_demo(verbosity=0)
        cls.student = m.User.objects.get(username="demo-student")
        cls.student.first_name = "Çağrı"
        cls.student.save(update_fields=["first_name"])
        cls.teacher = m.User.objects.get(username="demo-instructor-1")
        cls.head = m.User.objects.get(username="demo-head")
        cls.admin = m.User.objects.get(username="demo-admin")
        cls.course = m.Offering.objects.get(course__code="CSE 311")
        cls.exam = cls.course.assessment_set.get(name="Midterm")
        cls.enrollment = cls.course.enrollment_set.get(student=cls.student)
        cls.grade = m.Grade.objects.get(enrollment=cls.enrollment, assessment=cls.exam)

    def sign_in(self, user=None, client=None):
        user = user or self.student
        client = client or self.client
        response = client.post(reverse("login"), {"username": user.username, "password": DEMO_TEST_PASSWORD})
        self.assertEqual(response.status_code, 302)
        return m.DashboardVisit.objects.get(pk=client.session["dashboard_visit"], user=user)

    def publish(self, exam, value=True):
        teacher = Client()
        teacher.force_login(self.teacher)
        response = teacher.post(reverse("publish", args=[exam.offering_id, exam.pk]), {"published": "1" if value else "0"})
        self.assertEqual(response.status_code, 302)

    def test_first_login_unicode_and_session_refresh(self):
        first = self.sign_in()
        self.assertIsNone(first.previous_login_at)
        self.assertContains(self.client.get("/"), "Çağrı")
        self.assertContains(self.client.get("/"), "Explore your academic progress")
        self.assertEqual(m.DashboardVisit.objects.filter(user=self.student).count(), 1)
        self.student.refresh_from_db()
        self.assertTrue(timezone.is_aware(self.student.last_login))
        self.assertEqual(first.started_at, self.student.last_login)

    def test_two_sessions_keep_their_own_baselines(self):
        first = self.sign_in()
        other = Client()
        second = self.sign_in(client=other)
        self.assertEqual(second.previous_login_at, first.started_at)
        self.assertEqual(second.baseline, first.snapshot)
        self.assertEqual(self.client.session["dashboard_visit"], first.pk)
        self.assertEqual(other.session["dashboard_visit"], second.pk)
        self.assertContains(other.get("/"), "Your strongest measured competency is")
        self.assertContains(self.client.get("/"), "Explore your academic progress")

    def test_legacy_login_without_score_history(self):
        previous = timezone.now()
        m.User.objects.filter(pk=self.student.pk).update(last_login=previous)
        visit = self.sign_in()
        self.assertEqual(visit.previous_login_at, previous)
        self.assertEqual(visit.baseline, {})
        self.assertNotContains(self.client.get("/"), "changed by")

    def test_publication_surfaces_a_new_grade(self):
        self.publish(self.exam, False)
        self.sign_in()
        self.publish(self.exam)
        self.sign_in()
        landing = self.client.get("/")
        self.assertContains(landing, "1 new result is available.")
        self.assertContains(landing, "CSE 311 · Midterm grade available")

    def test_grouped_results_use_correct_plural(self):
        project = self.course.assessment_set.get(name="Project")
        for exam in (self.exam, project):
            self.publish(exam, False)
        self.sign_in()
        for exam in (self.exam, project):
            self.publish(exam)
        self.sign_in()
        self.assertContains(self.client.get("/"), "2 new results are available.")

    def test_neutral_score_change_and_curriculum_revision(self):
        self.sign_in()
        save_grades(self.teacher, self.course, self.exam, [(self.enrollment, Decimal(5), self.grade.revision)])
        self.sign_in()
        page = self.client.get("/")
        self.assertContains(page, "grade updated")
        self.assertContains(page, "changed by")
        link = m.CourseWeight.objects.filter(offering=self.course).first()
        link.weight = 5 if link.weight != 5 else 4
        link.save(update_fields=["weight"])
        page = self.client.get("/")
        self.assertContains(page, "Academic configuration changed")
        self.assertNotContains(page, "changed by")

    def test_activity_read_scope_and_no_baseline_mutation(self):
        self.publish(self.exam, False)
        self.sign_in()
        self.publish(self.exam)
        visit = self.sign_in()
        event_key = self.client.get("/").content.decode().split('value="grade:', 1)[1].split('"', 1)[0]
        event_key = f"grade:{event_key}"
        route = reverse("workspace-activity-read")
        stranger = Client()
        other_student = m.User.objects.exclude(pk=self.student.pk).filter(role="student").first()
        stranger.force_login(other_student)
        self.assertEqual(stranger.post(route, {"event_key": event_key}).status_code, 404)
        self.assertEqual(self.client.get(route).status_code, 405)
        response = self.client.post(route, {"event_key": event_key}, HTTP_X_WORKSPACE_ACTIVITY="1")
        self.assertEqual(response.status_code, 204)
        self.assertTrue(m.ActivityRead.objects.filter(user=self.student, event_key=event_key).exists())
        self.assertEqual(self.client.session["dashboard_visit"], visit.pk)
        self.assertContains(self.client.get("/"), 'data-read="true"')
        self.assertContains(self.client.get("/"), "1 new result is available.")

    def test_staff_events_are_role_scoped(self):
        other_department = m.Department.objects.create(name="Different department")
        other_course = m.Course.objects.create(department=other_department, code="X99", title="Outside scope")
        other_offering = m.Offering.objects.create(course=other_course, term=self.course.term, section="01")
        for user, heading in ((self.teacher, "Course workspace"), (self.head, "Outcome analytics"),
                              (self.admin, "System Administration")):
            with self.subTest(user=user.role):
                browser = Client()
                self.sign_in(user, browser)
                m.AuditLog.objects.create(offering=self.course, actor=self.admin, action="Syllabus version saved")
                m.AuditLog.objects.create(offering=other_offering, actor=self.admin, action="Syllabus version saved")
                self.sign_in(user, browser)
                page = browser.get("/")
                self.assertContains(page, heading)
                self.assertContains(page, "Course syllabus updated")
                if user.role != "admin":
                    self.assertNotContains(page, "X99")
                else:
                    self.assertContains(page, "X99")
                if user.role == "head":
                    self.assertNotContains(page, "Open gradebook")

    @override_settings(DEBUG=True)
    def test_development_preview_never_updates_visit_history(self):
        self.sign_in()
        for value in ["morning", "afternoon", "evening", "night"]:
            self.assertContains(self.client.get("/", {"workspace_time": value}), f'data-preview="{value}"')
        with override_settings(DEBUG=False):
            self.assertContains(self.client.get("/", {"workspace_time": "morning"}), 'data-preview=""')
        self.assertEqual(m.DashboardVisit.objects.filter(user=self.student).count(), 1)

