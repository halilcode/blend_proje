"""The Turkish interface is complete, and the language never changes what is stored."""

from pathlib import Path

from django.conf import settings
from django.test import override_settings
from django.urls import reverse
from django.utils.translation import override

from . import models as m
from .test_grade_files import SeededTestCase


class TurkishInterfaceTests(SeededTestCase):
    def setUp(self):
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "tr"

    def login(self, username):
        self.client.force_login(m.User.objects.get(username=username))

    def test_home_pages(self):
        expected = {
            "demo-student": ["Hoş geldiniz,", "Gözlemevini aç", "Son girişinizden beri"],
            "demo-instructor-1": ["Not tablosunu aç", "Değerlendirmeleri yönet"],
            "demo-head": ["Bölüm", "Son girişinizden beri"],
            "demo-admin": ["Kullanıcıları yönet", "Öğretim üyesi ata"],
        }
        for username, texts in expected.items():
            self.login(username)
            page = self.client.get("/").content.decode()
            for text in texts:
                with self.subTest(username=username, text=text):
                    self.assertIn(text, page)
            self.assertNotIn("Since your last visit", page)

    def test_greeting_is_in_the_script_catalog(self):
        catalog = self.client.get(reverse("javascript-catalog")).content.decode()
        self.assertIn("G\\u00fcnayd\\u0131n", catalog)

    def test_missing_grades_are_mentioned_in_turkish_too(self):
        self.login("demo-instructor-1")
        m.Assessment.objects.update(published=True)
        self.assertContains(self.client.get("/"), "not henüz girilmedi")

    def test_history_is_stored_in_english_and_shown_in_turkish(self):
        self.login("demo-instructor-1")
        url = reverse("configure", args=[self.item.pk, "learning"])
        self.assertEqual(self.client.post(url, {"code": "LO 9", "description": "Yeni"}).status_code, 302)
        self.assertEqual(m.AuditLog.objects.latest("pk").action, "Create learning outcome")
        with override("tr"):
            self.assertContains(self.client.get(reverse("offering", args=[self.item.pk])), "Öğrenme çıktısı oluştur")

    @override_settings(LANGUAGE_CODE="en-us")
    def test_every_template_text_has_a_translation(self):
        import re

        from django.utils.translation import trans_real
        catalog = trans_real.translation("tr")
        missing = []
        for path in (Path(settings.BASE_DIR) / "templates").rglob("*.html"):
            for text in re.findall(r'\{% translate "([^"]+)" %\}', path.read_text(encoding="utf-8")):
                if catalog._catalog.get(text.replace("%", "%%")) is None and catalog._catalog.get(text) is None:
                    missing.append(f"{path.name}: {text}")
        self.assertEqual(missing, [])
