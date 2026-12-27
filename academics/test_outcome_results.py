from decimal import Decimal
from unittest import skipUnless

from django.core.management import call_command
from django.db import connection
from django.urls import reverse

from . import models as m
from .outcome_results import live_results, refresh_scores, stored_results
from .test_grade_files import SeededTestCase

POSTGRES = connection.vendor == "postgresql"


class OutcomeResultTests(SeededTestCase):
    def setUp(self):
        self.head = m.User.objects.get(username="demo-head")
        self.client.force_login(self.head)
        self.url = reverse("outcome-results")
        self.offerings = m.Offering.objects.filter(course__department=self.head.department)

    def test_reference_student_and_totals(self):
        """Only Elif's reference row is left in CSE 311: PO1 85.0, PO2 82.9."""
        m.Grade.objects.filter(assessment__offering=self.item).exclude(
            enrollment__student__username="demo-student").delete()
        po1, po2 = m.ProgramOutcome.objects.filter(number__in=(1, 2)).order_by("number")
        results = live_results(self.head.department_id, self.offerings.filter(pk=self.item.pk))
        self.assertEqual(f"{results[self.item.pk, po1.pk].mean:.1f}", "85.0")
        self.assertEqual(f"{results[self.item.pk, po2.pk].mean:.1f}", "82.9")
        self.assertEqual(results[None, po1.pk].count, 1)
        self.assertEqual(results[None, None].count, 2)

    @skipUnless(POSTGRES, "Materialized views need PostgreSQL")
    def test_view_equals_the_scoring_service(self):
        refresh_scores()
        stored = stored_results(self.head.department_id, self.offerings)
        live = live_results(self.head.department_id, self.offerings)
        self.assertEqual(stored.keys(), live.keys())
        self.assertGreater(len(live), 20)
        for key, cell in live.items():
            self.assertAlmostEqual(stored[key].mean, cell.mean, places=9)
            self.assertEqual((stored[key].count, stored[key].below), (cell.count, cell.below))

    @skipUnless(POSTGRES, "Materialized views need PostgreSQL")
    def test_view_is_stale_until_refreshed_and_ignores_drafts(self):
        refresh_scores()
        key = (self.item.pk, m.ProgramOutcome.objects.get(number=1).pk)
        before = stored_results(self.head.department_id, self.offerings)[key]
        m.Assessment.objects.filter(offering=self.item).exclude(name="Midterm").update(published=False)
        self.assertEqual(stored_results(self.head.department_id, self.offerings)[key], before)
        self.client.post(self.url)
        after = stored_results(self.head.department_id, self.offerings)[key]
        self.assertNotEqual(after.mean, before.mean)
        self.assertAlmostEqual(after.mean, live_results(self.head.department_id, self.offerings)[key].mean, places=9)

    def test_page_shows_the_table_and_filters_by_term(self):
        call_command("refresh_scores", verbosity=0)
        self.assertContains(self.client.get(self.url), "CSE 402")
        term = m.Term.objects.get(name="Fall 2026")
        response = self.client.get(self.url, {"term": term.pk})
        self.assertContains(response, "CSE 311")
        self.assertNotContains(response, "CSE 402")

    def test_newer_changes_are_pointed_out(self):
        call_command("refresh_scores", verbosity=0)
        self.assertEqual(self.client.get(self.url).context["changes"], 0)
        m.AuditLog.objects.create(offering=self.item, actor=self.head, action="Publication changed")
        self.assertEqual(self.client.get(self.url).context["changes"], 1 if POSTGRES else 0)

    def test_other_department_and_other_roles_see_nothing(self):
        other = m.Department.objects.create(name="Other")
        call_command("refresh_scores", verbosity=0)
        self.assertEqual(live_results(other.pk, self.offerings), {})
        if POSTGRES:
            self.assertEqual(stored_results(other.pk, self.offerings), {})
        for username in ("demo-student", "demo-instructor-1"):
            self.client.force_login(m.User.objects.get(username=username))
            self.assertEqual(self.client.get(self.url).status_code, 404)
            self.assertEqual(self.client.post(self.url).status_code, 404)

    def test_zero_is_counted_and_missing_is_not(self):
        enrollment = m.Enrollment.objects.get(offering=self.item, student__username="demo-student")
        m.Grade.objects.filter(assessment__offering=self.item).exclude(enrollment=enrollment).delete()
        m.Grade.objects.filter(enrollment=enrollment, assessment__name="Project").delete()
        m.Grade.objects.filter(enrollment=enrollment, assessment__name="Midterm").update(points=0)
        refresh_scores()
        for read in (live_results, stored_results) if POSTGRES else (live_results,):
            cell = read(self.head.department_id, self.offerings.filter(pk=self.item.pk))[None, None]
            self.assertEqual((cell.mean, cell.count), (Decimal(0), 2))
