from datetime import datetime, timedelta, timezone as datetime_timezone

from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from . import models as m
from .presence import presence_status, record_interaction
from .test_support import DEMO_TEST_PASSWORD, seed_test_demo



class ParticipantTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            seed_test_demo(verbosity=0)
        cls.student = m.User.objects.get(username="demo-student")
        cls.teacher = m.User.objects.get(username="demo-instructor-1")
        cls.head = m.User.objects.get(username="demo-head")
        cls.admin = m.User.objects.get(username="demo-admin")
        cls.course = m.Offering.objects.get(course__code="CSE 311")
        cls.other = m.Offering.objects.get(course__code="CSE 321")
        cls.peer = cls.course.enrollment_set.exclude(student=cls.student).first().student
        cls.peer.student_number = "PRIVATE-NUMBER-431"
        cls.peer.email = "private-participant@example.test"
        cls.peer.save(update_fields=["student_number","email"])

    def directory(self, course=None):
        return reverse("course-participants", args=[(course or self.course).pk])

    def profile(self, participant, course=None):
        return reverse("participant-profile", args=[(course or self.course).pk, participant.pk])

    def beat(self, course=None, kind="navigate", client=None):
        fields = {"kind": kind}
        if course is not None:
            fields["offering"] = course.pk
        return (client or self.client).post(reverse("activity-heartbeat"), fields)

    def test_student_directory_and_no_cross_section_access(self):
        self.client.force_login(self.student)
        self.assertContains(self.client.get(self.directory()), self.teacher.get_full_name())
        own = self.course.enrollment_set.get(student=self.student)
        self.assertContains(self.client.get(reverse("course-record", args=[own.pk])), self.directory())
        own.archived = True
        own.save(update_fields=["archived"])
        self.assertEqual(self.client.get(self.directory()).status_code, 404)
        self.assertEqual(self.beat(self.course).status_code, 404)
        self.assertFalse(m.CourseActivity.objects.exists())

    def test_instructor_access_is_assignment_scoped(self):
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(self.directory()), "Course participants")
        self.assertContains(self.client.get(self.directory(), {"q": self.peer.student_number}), self.peer.get_full_name())
        self.assertEqual(self.client.get(self.directory(self.other)).status_code, 404)
        self.assertEqual(self.beat(self.other).status_code, 404)

    def test_peer_visibility_is_opt_in_and_protects_profile_payload(self):
        now = timezone.now()
        record_interaction(self.peer, self.course, navigation=True, at=now)
        m.UserPresence.objects.filter(user=self.peer).update(show_online=True, share_last_seen=True)
        self.client.force_login(self.student)
        blocked = self.client.get(self.profile(self.peer))
        self.assertNotContains(blocked, "Estimated presence")
        self.assertNotContains(blocked, "Last course activity")
        self.assertNotContains(blocked, self.peer.email)
        self.assertNotContains(blocked, self.peer.student_number)
        self.assertContains(self.client.get(self.directory(), {"q": self.peer.student_number}), "No matching participants.")
        self.assertContains(self.client.get(self.directory(), {"status":"online"}), "No matching participants.")
        m.ActivityPolicy.objects.create(peer_sharing_enabled=True)
        page = self.client.get(self.profile(self.peer))
        self.assertContains(page, "Online")
        self.assertContains(page, "Last course activity")
        self.assertContains(self.client.get(self.directory(), {"status":"online"}), self.peer.get_full_name())
        status = reverse("course-presence-status", args=[self.course.pk])
        payload = self.client.get(status, {"ids": str(self.peer.pk)}).json()
        self.assertEqual(payload["participants"][str(self.peer.pk)]["state"], "online")
        self.assertNotIn("timestamp", str(payload))
        m.UserPresence.objects.filter(user=self.peer).update(hide_peer_presence=True)
        payload = self.client.get(status, {"ids": str(self.peer.pk)}).json()
        self.assertEqual(payload["online"], 0)
        self.assertEqual(payload["participants"], {})
        self.assertContains(self.client.get(self.directory(), {"status":"online"}), "No matching participants.")
        self.client.force_login(self.teacher)
        self.assertContains(self.client.get(self.profile(self.peer)), "Last course activity")

    def test_last_course_access_and_platform_time_are_separate(self):
        user = self.student
        m.Enrollment.objects.get_or_create(offering=self.other, student=user)
        self.client.force_login(user)
        user.refresh_from_db()
        last_login = user.last_login
        self.assertEqual(self.beat(self.course).status_code, 204)
        first = m.CourseActivity.objects.get(offering=self.course, user=user)
        self.assertEqual(self.beat(self.other).status_code, 204)
        first.refresh_from_db()
        second = m.CourseActivity.objects.get(offering=self.other, user=user)
        self.assertLess(first.last_interaction_at, second.last_interaction_at)
        prior = first.last_interaction_at
        self.assertEqual(self.beat(self.course, "interact").status_code, 204)
        first.refresh_from_db()
        self.assertEqual(first.last_interaction_at, prior)
        user.refresh_from_db()
        self.assertEqual(user.last_login, last_login)
        self.assertEqual(m.CourseDailyActivity.objects.filter(user=user).count(), 2)

    def test_simultaneous_tabs_or_repeated_heartbeats_do_not_duplicate_days(self):
        self.client.force_login(self.student)
        second_tab = Client()
        second_tab.cookies = self.client.cookies.copy()
        self.beat(self.course)
        self.beat(self.course, client=second_tab)
        self.assertEqual(m.CourseActivity.objects.filter(user=self.student, offering=self.course).count(), 1)
        self.assertEqual(m.CourseDailyActivity.objects.filter(user=self.student, offering=self.course).count(), 1)

    def test_calendar_boundary_records_each_active_day(self):
        first = datetime(2026, 12, 25, 20, 59, 50, tzinfo=datetime_timezone.utc)
        record_interaction(self.student, self.course, navigation=True, at=first)
        second = first + timedelta(seconds=20)
        record_interaction(self.student, self.course, at=second)
        self.assertEqual(m.CourseDailyActivity.objects.filter(user=self.student, offering=self.course).count(), 2)
        activity = m.CourseActivity.objects.get(user=self.student, offering=self.course)
        self.assertEqual(activity.last_accessed_at, first)
        self.assertEqual(activity.last_interaction_at, second)

    def test_presence_ages_without_new_requests(self):
        now = timezone.now()
        self.assertEqual(presence_status(now - timedelta(seconds=119), now), "online")
        self.assertEqual(presence_status(now - timedelta(seconds=121), now), "away")
        self.assertEqual(presence_status(now - timedelta(minutes=11), now), "offline")
        self.assertEqual(presence_status(None, now), "never")

    def test_endpoint_requires_authentication_and_csrf(self):
        self.assertEqual(self.client.get(self.directory()).status_code, 302)
        self.assertEqual(self.beat(self.course).status_code, 401)
        safe = Client(enforce_csrf_checks=True)
        safe.force_login(self.student)
        self.assertEqual(self.beat(self.course, client=safe).status_code, 403)
        self.assertEqual(safe.get(reverse("activity-heartbeat")).status_code, 405)
        self.assertEqual(self.client.get(self.profile(self.peer)).status_code, 302)

    def test_engagement_never_accessed_and_department_scope(self):
        now = timezone.now()
        record_interaction(self.peer, self.course, at=now - timedelta(days=8))
        record_interaction(self.student, self.course, at=now)
        report = reverse("course-engagement", args=[self.course.pk])
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(report).status_code, 404)
        self.client.force_login(self.teacher)
        page = self.client.get(report)
        self.assertContains(page, "Daily unique active students")
        self.assertEqual(page.context["stats"]["today"], 1)
        self.assertEqual(page.context["stats"]["week"], 1)
        self.assertEqual(page.context["stats"]["inactive7"], 1)
        self.assertEqual(page.context["stats"]["inactive14"], 0)
        self.assertContains(self.client.get(self.directory(), {"engagement":"inactive7"}), self.peer.get_full_name())
        self.client.force_login(self.head)
        self.assertContains(self.client.get(reverse("department-engagement")), self.course.course.code)
        outside = m.Department.objects.create(name="Outside scope")
        self.peer.department = outside
        self.peer.save(update_fields=["department"])
        self.assertEqual(self.client.get(self.profile(self.peer)).status_code, 404)
        self.assertEqual(self.client.get(report).context["stats"]["inactive7"], 0)

    def test_retention_and_admin_preferences(self):
        at = timezone.now()
        record_interaction(self.student, self.course, at=at - timedelta(days=20))
        self.client.force_login(self.student)
        policy = reverse("activity-administration")
        self.assertEqual(self.client.post(policy, {"retention_days":14}).status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.post(policy, {"retention_days":14, "peer_sharing_enabled":"on"}).status_code, 302)
        self.assertTrue(m.ActivityPolicy.objects.get().peer_sharing_enabled)
        self.assertTrue(m.CourseActivity.objects.exists())
        call_command("purge_activity")
        self.assertFalse(m.CourseActivity.objects.exists())
        self.assertFalse(m.CourseDailyActivity.objects.exists())
        self.assertIsNone(m.UserPresence.objects.get(user=self.student).last_active_at)

    def test_profile_preferences_persist_without_resetting_visit(self):
        response = self.client.post(reverse("login"), {"username": self.student.username, "password":DEMO_TEST_PASSWORD})
        self.assertEqual(response.status_code, 302)
        visit = self.client.session["dashboard_visit"]
        self.beat(self.course)
        self.client.post(reverse("activity-privacy"), {"show_online":"on"})
        self.client.get("/")
        self.assertEqual(self.client.session["dashboard_visit"], visit)
        self.assertTrue(m.UserPresence.objects.get(user=self.student).show_online)

