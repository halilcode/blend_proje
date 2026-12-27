from decimal import Decimal
from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from . import models as m
from .grades import save_grades
from .scoring import Evidence, profile, weighted
from .transfers import parse_syllabus
from .test_support import DEMO_TEST_PASSWORD, seed_test_demo



class WorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        from unittest.mock import patch
        with patch("django.conf.settings.DEBUG", True):
            seed_test_demo(verbosity=0)
        cls.student = m.User.objects.get(username="demo-student")
        cls.instructor = m.User.objects.get(username="demo-instructor-1")
        cls.item = m.Offering.objects.get(course__code="CSE 311")
        cls.midterm = m.Assessment.objects.get(offering=cls.item, name="Midterm")
        cls.enrollment = m.Enrollment.objects.get(offering=cls.item, student=cls.student)
        cls.po1 = m.ProgramOutcome.objects.get(number=1)
        cls.po2 = m.ProgramOutcome.objects.get(number=2)

    def test_reference_precision_and_two_level_trace(self):
        scores = profile(self.student, offering_ids=[self.item.pk])
        po1 = scores[self.po1.pk]
        po2 = scores[self.po2.pk]
        learning = po1.evidence[0].source.evidence
        self.assertEqual(learning[0].value, Decimal(86))
        self.assertEqual(learning[1].source.denominator, Decimal("1.4"))
        self.assertEqual(learning[1].value, Decimal(580) / 7)
        self.assertEqual(po1.value.quantize(Decimal(".000000000001")), Decimal("84.952380952381"))
        self.assertEqual(f"{po1.value:.1f}", "85.0")
        self.assertEqual(f"{po2.value:.1f}", "82.9")

    def test_missing_zero_and_unpublished(self):
        score = weighted([Evidence("absent", None, Decimal(1)), Evidence("zero", Decimal(0), Decimal(1))])
        self.assertEqual(score.value, 0)
        self.assertEqual(score.coverage, Decimal(".5"))
        self.assertTrue(score.provisional)
        self.assertIsNone(weighted([Evidence("zero weight", Decimal(95), Decimal(0))]).value)
        with self.assertRaises(ValueError):
            weighted([Evidence("invalid", Decimal(30), Decimal(-1))])
        m.Assessment.objects.filter(pk=self.midterm.pk).update(published=False)
        result = profile(self.student, offering_ids=[self.item.pk])[self.po1.pk]
        self.assertEqual(result.value, Decimal(80))
        self.assertTrue(result.provisional)

    def test_role_logins_and_course_scope(self):
        url = reverse("offering", args=[self.item.pk])
        self.assertRedirects(self.client.get(url), f"/accounts/login/?next={url}", fetch_redirect_response=False)
        for name in ["demo-student", "demo-instructor-1", "demo-head", "demo-admin"]:
            self.assertTrue(self.client.login(username=name, password=DEMO_TEST_PASSWORD))
            self.assertEqual(self.client.get("/").status_code, 200)
        self.client.force_login(self.student)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(reverse("publish", args=[self.item.pk, self.midterm.pk])).status_code, 404)
        self.client.force_login(m.User.objects.get(username="demo-instructor-2"))
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.instructor)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(reverse("analytics")).status_code, 404)

    def test_duplicate_enrollment_and_cross_course_mapping(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            m.Enrollment.objects.create(student=self.student, offering=self.item)
        unrelated = m.LearningOutcome.objects.exclude(offering=self.item).first()
        with self.assertRaises(ValidationError):
            m.AssessmentWeight(assessment=self.midterm, learning=unrelated, weight=Decimal(".5")).full_clean()

    def test_atomic_batch_and_stale_update(self):
        grade = m.Grade.objects.get(enrollment=self.enrollment, assessment=self.midterm)
        other = self.item.enrollment_set.exclude(pk=self.enrollment.pk).first()
        with self.assertRaises(ValidationError):
            save_grades(self.instructor, self.item, self.midterm,
                        [(self.enrollment, Decimal(50), grade.revision), (other, Decimal(101), 0)])
        grade.refresh_from_db()
        self.assertEqual(grade.points, 90)
        previous = grade.revision
        save_grades(self.instructor, self.item, self.midterm, [(self.enrollment, Decimal(80), previous)])
        with self.assertRaises(ValidationError):
            save_grades(self.instructor, self.item, self.midterm, [(self.enrollment, Decimal(70), previous)])
        grade.refresh_from_db()
        self.assertEqual(grade.points, 80)

    def test_simulation_and_publication(self):
        self.client.force_login(self.student)
        response = self.client.post(reverse("simulate"), {str(self.midterm.pk): "99"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Projected outcomes")
        self.assertEqual(m.Grade.objects.get(enrollment=self.enrollment, assessment=self.midterm).points, 90)
        self.client.force_login(self.instructor)
        self.client.post(reverse("publish", args=[self.item.pk, self.midterm.pk]), {"published": "0"})
        self.midterm.refresh_from_db()
        self.assertFalse(self.midterm.published)

    def test_invalid_csv_import_and_valid_xlsx_commit(self):
        from openpyxl import Workbook
        self.client.force_login(self.instructor)
        url = reverse("grade-import", args=[self.item.pk, self.midterm.pk])
        payload = {"student_column": "STUDENT", "points_column": "POINTS"}
        bad = SimpleUploadedFile("wrong.csv", b"STUDENT,POINTS\nD0001,81\nD0001,22\nD9999,12\n")
        preview = self.client.post(url, {**payload, "file": bad})
        self.assertContains(preview, "Duplicate student")
        self.assertContains(preview, "not enrolled")
        self.assertFalse(self.client.session.get("grade_preview"))
        workbook = Workbook()
        workbook.active.append(["STUDENT", "POINTS"])
        workbook.active.append(["D0001", 85])
        buffer = BytesIO()
        workbook.save(buffer)
        preview = self.client.post(url, {**payload, "file": SimpleUploadedFile("ok.xlsx", buffer.getvalue())})
        self.assertContains(preview, "Commit all grades")
        self.assertEqual(m.Grade.objects.get(enrollment=self.enrollment, assessment=self.midterm).points, 90)
        response = self.client.post(url, {"token": self.client.session["grade_preview"]["token"]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(m.Grade.objects.get(enrollment=self.enrollment, assessment=self.midterm).points, 85)
        self.assertEqual(m.ImportBatch.objects.count(), 1)

    def test_reports_and_analytics_permissions(self):
        self.client.force_login(self.student)
        pdf = self.client.get(reverse("personal-report"))
        self.assertTrue(pdf.content.startswith(b"%PDF"))
        self.assertEqual(self.client.get(reverse("course-report", args=[self.item.pk])).status_code, 404)
        self.client.force_login(m.User.objects.get(username="demo-head"))
        response = self.client.get(reverse("analytics"))
        self.assertContains(response, "Outcome achievement")
        self.assertEqual(response.context["students"], 100)
        self.assertTrue(self.client.get(reverse("department-report")).content.startswith(b"%PDF"))

    def test_syllabus_review_keeps_grade_evidence(self):
        from reportlab.pdfgen.canvas import Canvas
        self.client.force_login(self.instructor)
        url = reverse("syllabus", args=[self.item.pk])
        buffer = BytesIO()
        canvas = Canvas(buffer)
        canvas.drawString(40, 750, "Course code: CSE 311")
        canvas.drawString(40, 725, "LO 1: Explain software lifecycle models")
        canvas.save()
        response = self.client.post(url, {"file": SimpleUploadedFile("syllabus.pdf", buffer.getvalue())})
        self.assertContains(response, "Review extracted text")
        self.assertFalse(m.SyllabusVersion.objects.exists())
        response = self.client.post(url, {"review": response.context["draft"]})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(m.SyllabusVersion.objects.count(), 1)
        self.assertEqual(f"{profile(self.student, offering_ids=[self.item.pk])[self.po1.pk].value:.1f}", "85.0")
        with self.assertRaises(ValidationError):
            parse_syllabus("Unlabeled PDF content.")

    def test_assessment_creation_and_weight_edit(self):
        self.client.force_login(self.instructor)
        url = reverse("configure", args=[self.item.pk, "assessment"])
        self.assertEqual(self.client.post(url, {"name": "Practice", "maximum": "15"}).status_code, 302)
        practice = m.Assessment.objects.get(name="Practice")
        url = reverse("configure", args=[self.item.pk, "learning"])
        self.assertEqual(self.client.post(url, {"code": "LO 3", "description": "Demonstrate a skill"}).status_code, 302)
        learning = m.LearningOutcome.objects.get(offering=self.item, code="LO 3")
        url = reverse("configure", args=[self.item.pk, "assessment-weight"])
        self.assertEqual(self.client.post(url, {
            "assessment": practice.pk, "learning": learning.pk, "weight": ".5",
        }).status_code, 302)
        self.assertTrue(m.AssessmentWeight.objects.filter(assessment=practice, learning=learning).exists())

    def test_normalization_and_cross_course_contribution(self):
        spring = m.Offering.objects.get(course__code="CSE 402")
        project = m.Assessment.objects.get(offering=spring, name="Project")
        spring_enrollment = m.Enrollment.objects.get(offering=spring, student=self.student)
        m.Grade.objects.update_or_create(enrollment=spring_enrollment, assessment=project, defaults={"points": 50})
        spring_score = profile(self.student, offering_ids=[spring.pk])[self.po1.pk]
        project_evidence = spring_score.evidence[0].source.evidence[0].source.evidence[1]
        self.assertEqual(project_evidence.value, 100)
        fall_score = profile(self.student, offering_ids=[self.item.pk])[self.po1.pk]
        overall = profile(self.student, offering_ids=[self.item.pk, spring.pk])[self.po1.pk]
        self.assertEqual(overall.value, (fall_score.value + spring_score.value * 3) / 4)

    def test_retake_scope(self):
        from django.test import override_settings

        old_term = m.Term.objects.get(name="Spring 2026")
        previous = m.Offering.objects.create(course=self.item.course, term=old_term)
        m.Enrollment.objects.create(offering=previous, student=self.student)
        m.CourseWeight.objects.create(offering=previous, outcome=self.po1, weight=2)
        selected = [previous.pk, self.item.pk]
        with override_settings(RETAKE_POLICY="latest"):
            score = profile(self.student, offering_ids=selected)[self.po1.pk]
            self.assertEqual(len(score.evidence), 1)
            self.assertIn("Fall 2026", score.evidence[0].label)
        with override_settings(RETAKE_POLICY="all"):
            score = profile(self.student, offering_ids=selected)[self.po1.pk]
            self.assertEqual(len(score.evidence), 2)
            self.assertTrue(score.provisional)

    def test_matrix_validates_and_saves_percentages(self):
        self.client.force_login(self.instructor)
        url = reverse("matrix", args=[self.item.pk, "assessment"])
        page = self.client.get(url)
        self.assertContains(page, "Assessment to learning outcome")
        form = page.context["form"]
        values = {key: field.initial if field.initial is not None else "" for key, field in form.fields.items()}
        lo = self.item.learningoutcome_set.get(code="LO 1")
        key = f"w{self.midterm.pk}_{lo.pk}"
        self.assertContains(self.client.post(url, {**values, key: "101"}), "less than or equal to 100")
        self.assertEqual(self.client.post(url, {**values, key: "65"}).status_code, 302)
        self.assertEqual(m.AssessmentWeight.objects.get(assessment=self.midterm, learning=lo).weight,
                         Decimal(".65"))

    def test_gradebook_entry_and_clear(self):
        self.client.force_login(self.instructor)
        assessment = m.Assessment.objects.get(offering=self.item, name="Final")
        url = reverse("gradebook", args=[self.item.pk, assessment.pk])
        page = self.client.get(url)
        self.assertEqual(page.status_code, 200)
        values = {key: field.initial if field.initial is not None else ""
                  for key, field in page.context["form"].fields.items()}
        grade_key = f"g{self.enrollment.pk}"
        revision_key = f"v{self.enrollment.pk}"
        values[grade_key] = "62"
        self.assertEqual(self.client.post(url, values).status_code, 302)
        grade = m.Grade.objects.get(enrollment=self.enrollment, assessment=assessment)
        self.assertEqual(grade.points, 62)
        values[grade_key] = ""
        values[revision_key] = grade.revision
        self.assertEqual(self.client.post(url, values).status_code, 302)
        self.assertFalse(m.Grade.objects.filter(pk=grade.pk).exists())

    def test_gradebook_rejects_an_excessive_grade(self):
        self.client.force_login(self.instructor)
        url = reverse("gradebook", args=[self.item.pk, self.midterm.pk])
        page = self.client.get(url)
        values = {key: field.initial if field.initial is not None else ""
                  for key, field in page.context["form"].fields.items()}
        values[f"g{self.enrollment.pk}"] = "101"
        self.assertContains(self.client.post(url, values), "less than or equal to 100")
        self.assertEqual(m.Grade.objects.get(enrollment=self.enrollment, assessment=self.midterm).points, 90)

    def test_database_stats_reports_seeded_rows(self):
        from io import StringIO

        output = StringIO()
        call_command("database_stats", stdout=output)
        lines = output.getvalue().splitlines()
        self.assertIn("table\trows\tcolumns\traw_bytes\tindex_bytes\ttotal_bytes", lines)
        records = [line.split("\t") for line in lines if line.startswith("academics_enrollment\t")]
        self.assertEqual(len(records), 1)
        self.assertEqual(int(records[0][1]), m.Enrollment.objects.count())

    def test_explain_command_uses_published_seed(self):
        from io import StringIO

        from django.core.management.base import CommandError
        from django.db import connection

        output = StringIO()
        if connection.vendor != "postgresql":
            with self.assertRaisesMessage(CommandError, "requires PostgreSQL"):
                call_command("explain_outcomia", stdout=output)
            return
        call_command("explain_outcomia", offering_id=self.item.pk, assessment_id=self.midterm.pk, stdout=output)
        plans = output.getvalue()
        self.assertIn("Offering roster (", plans)
        self.assertIn("Published assessment grades (", plans)
        self.assertIn("Scoring service published grades (", plans)
        self.assertEqual(plans.count("Execution Time:"), 3)
        with self.assertRaisesMessage(CommandError, "No matching offering"):
            call_command("explain_outcomia", offering_id=0, stdout=output)

    def test_department_enrollment_is_limited_to_its_own_students(self):
        head = m.User.objects.get(username="demo-head")
        new_student = m.User.objects.create(
            username="new-student", student_number="NEW001", role="student", department=head.department,
        )
        external = m.Department.objects.create(name="External")
        external_student = m.User.objects.create(
            username="external-student", student_number="EXT001", role="student", department=external,
        )
        url = reverse("department-settings", args=["enrollment"])
        self.client.force_login(self.instructor)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(head)
        self.assertContains(self.client.post(url, {
            "offering": self.item.pk, "student": external_student.pk,
        }), "Select a valid choice")
        self.assertEqual(self.client.post(url, {
            "offering": self.item.pk, "student": new_student.pk,
        }).status_code, 302)
        self.assertTrue(m.Enrollment.objects.filter(offering=self.item, student=new_student).exists())

    def test_syllabus_apply_is_authorized_and_atomic(self):
        import json

        url = reverse("syllabus", args=[self.item.pk])
        final = self.item.assessment_set.get(name="Final")
        lo = self.item.learningoutcome_set.get(code="LO 1")
        data = {
            "course_code": ["CSE 311"], "course_title": [], "learning_outcomes": [], "assessments": [],
            "mappings": ["Final -> LO 1 = 20%", "Midterm -> LO 1 = 5%"],
        }
        payload = {"action": "apply", "review": json.dumps(data)}
        self.client.force_login(self.student)
        self.assertEqual(self.client.post(url, payload).status_code, 404)
        self.client.force_login(self.instructor)
        self.assertContains(self.client.post(url, payload), "conflicts with the live matrix")
        self.assertFalse(m.AssessmentWeight.objects.filter(assessment=final, learning=lo).exists())
        self.assertFalse(m.SyllabusVersion.objects.exists())
        data["mappings"].pop()
        payload["review"] = json.dumps(data)
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.assertEqual(m.AssessmentWeight.objects.get(assessment=final, learning=lo).weight, Decimal(".2"))
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.assertEqual(m.AssessmentWeight.objects.filter(assessment=final, learning=lo).count(), 1)

    def test_demo_syllabus_fixture_preserves_reference_score(self):
        from pathlib import Path

        self.client.force_login(self.instructor)
        url = reverse("syllabus", args=[self.item.pk])
        sample = Path(__file__).resolve().parents[1] / "samples" / "syllabus.pdf"
        with sample.open("rb") as upload:
            review = self.client.post(url, {"file": upload})
        self.assertContains(review, "Review extracted text")
        self.assertEqual(self.client.post(url, {"action": "apply", "review": review.context["draft"]}).status_code, 302)
        self.assertEqual(m.SyllabusVersion.objects.filter(offering=self.item).count(), 1)
        self.assertEqual(f"{profile(self.student, offering_ids=[self.item.pk])[self.po1.pk].value:.1f}", "85.0")

    def test_observatory_uses_published_term_snapshots_and_scoped_courses(self):
        url = reverse("observatory")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.instructor)
        self.assertEqual(self.client.get(url).status_code, 404)
        courses = self.client.get(reverse("command-courses")).json()["courses"]
        self.assertTrue(courses)
        self.assertTrue(all(row["url"].startswith("/offerings/") for row in courses))
        self.client.force_login(self.student)
        response = self.client.get(url)
        self.assertContains(response, "Academic Observatory")
        snapshots = response.context["snapshots"]
        fall = next(item for item in snapshots if item["label"] == "Fall 2026")
        self.assertEqual(len(fall["outcomes"]), 11)
        self.assertEqual(f"{fall['outcomes'][0]['value']:.1f}", "85.0")
        self.assertTrue(any(row["value"] is None for row in fall["outcomes"]))
        self.assertTrue(all(row["url"].startswith("/?term=")
                            for row in self.client.get(reverse("command-courses")).json()["courses"]))
