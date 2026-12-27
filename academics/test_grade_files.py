from decimal import Decimal
from io import BytesIO
from unittest.mock import patch

from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from . import models as m
from .test_support import seed_test_demo
from .transfers import preview_grades


class SeededTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        with override_settings(DEBUG=True):
            seed_test_demo(verbosity=0)
        cls.item = m.Offering.objects.get(course__code="CSE 311")
        cls.midterm = m.Assessment.objects.get(offering=cls.item, name="Midterm")


class GradeFileFormatTests(SeededTestCase):
    def points(self, content, name="grades.csv"):
        records, errors = preview_grades(
            SimpleUploadedFile(name, content), self.item, self.midterm, "student_number", "points")
        self.assertEqual(errors, [])
        return {row[1]: Decimal(row[2]) for row in records}

    def test_turkish_excel_csv(self):
        text = "Öğrenci No;Not\r\nD0001;90,5\r\nD0002;70\r\n"
        for encoding in ("utf-8", "utf-8-sig", "cp1254"):
            with self.subTest(encoding=encoding):
                self.assertEqual(self.points(text.encode(encoding)), {"D0001": Decimal("90.5"), "D0002": 70})

    def test_plain_csv_still_works(self):
        self.assertEqual(self.points(b"student_number,points\nD0001,90.5\n"), {"D0001": Decimal("90.5")})

    def test_quoted_decimal_comma(self):
        self.assertEqual(self.points(b'student_number,points\nD0001,"90,5"\n'), {"D0001": Decimal("90.5")})

    def test_numeric_student_numbers_from_excel(self):
        from openpyxl import Workbook

        student = m.User.objects.get(student_number="D0002")
        student.student_number = "2021001"
        student.save()
        book = Workbook()
        book.active.append(["Numara", "Puan"])
        book.active.append([2021001.0, 64])
        buffer = BytesIO()
        book.save(buffer)
        self.assertEqual(self.points(buffer.getvalue(), "grades.xlsx"), {"2021001": 64})

    def test_ambiguous_or_missing_columns_are_refused(self):
        for header in (b"no,numara,not\n", b"name,points\n", b"points,points,no\n"):
            with self.subTest(header=header), self.assertRaises(ValidationError):
                self.points(header + b"D0001,1,2\n")


class CacheOutageTests(SeededTestCase):
    @override_settings(ANALYTICS_CACHE_SECONDS=30)
    def test_analytics_answer_when_the_cache_is_down(self):
        self.client.force_login(m.User.objects.get(username="demo-head"))
        with patch.object(cache, "get", side_effect=ConnectionError), self.assertLogs("academics.reporting", "WARNING"):
            self.assertEqual(self.client.get(reverse("analytics")).status_code, 200)

    @override_settings(ANALYTICS_CACHE_SECONDS=30)
    def test_second_view_is_served_from_the_cache(self):
        cache.clear()
        self.client.force_login(m.User.objects.get(username="demo-head"))
        self.client.get(reverse("analytics"))
        with patch("academics.reporting.dashboard_data") as build:
            self.assertEqual(self.client.get(reverse("analytics")).status_code, 200)
        build.assert_not_called()
        cache.clear()


class DemoAccountTests(TestCase):
    def test_demo_accounts_need_permission_and_a_password_outside_development(self):
        with self.assertRaisesMessage(CommandError, "OUTCOMIA_ALLOW_DEMO"):
            call_command("seed_role_demo", verbosity=0)
        with override_settings(ALLOW_DEMO_DATA=True), patch.dict("os.environ", {"OUTCOMIA_ROLE_DEMO_PASSWORD": ""}):
            with self.assertRaisesMessage(CommandError, "OUTCOMIA_ROLE_DEMO_PASSWORD"):
                call_command("seed_role_demo", verbosity=0)

    @override_settings(ALLOW_DEMO_DATA=True)
    def test_every_role_gets_an_account_and_a_second_run_adds_nothing(self):
        with patch.dict("os.environ", {"OUTCOMIA_ROLE_DEMO_PASSWORD": "a-Strong-demo-77"}):
            for _ in range(2):
                call_command("seed_role_demo", verbosity=0)
        accounts = m.User.objects.filter(demo_key__startswith="rbac-")
        self.assertEqual(sorted(accounts.values_list("username", "role")), [
            ("admin", "admin"), ("bolum_baskani", "head"), ("can", "student"), ("deniz", "student"),
            ("elif", "student"), ("hoca", "instructor"), ("hoca2", "instructor"), ("mert", "student"),
        ])
        self.assertTrue(self.client.login(username="elif", password="a-Strong-demo-77"))
