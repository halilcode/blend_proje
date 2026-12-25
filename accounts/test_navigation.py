from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from accounts.models import User

# Screen -> the role it belongs to. Admins may open every screen.
SCREENS = {
    "academics:course_list": User.Role.INSTRUCTOR,
    "grading:grade_entry": User.Role.INSTRUCTOR,
    "reports:index": User.Role.DEPARTMENT_HEAD,
    "reports:contributions": User.Role.DEPARTMENT_HEAD,
    "notifications:index": User.Role.STUDENT,
    "accounts:obs_import": User.Role.ADMIN,
}
USERS = {
    User.Role.ADMIN: "admin",
    User.Role.DEPARTMENT_HEAD: "bolum_baskani",
    User.Role.INSTRUCTOR: "hoca",
    User.Role.STUDENT: "elif",
}


class RoleNavigationTests(TestCase):
    """Every role gets one shared layout, its own menu, and only its own screens."""

    @classmethod
    def setUpTestData(cls):
        call_command("seed_demo", verbosity=0)

    def login(self, role):
        self.client.force_login(User.objects.get(username=USERS[role]))

    def test_menu_shows_only_the_screens_of_the_role(self):
        for role in USERS:
            self.login(role)
            home = self.client.get(reverse("home"))
            for screen, owner in SCREENS.items():
                with self.subTest(role=role, screen=screen):
                    link = f'href="{reverse(screen)}"'
                    if owner == role:
                        self.assertContains(home, link)
                    else:
                        self.assertNotContains(home, link)

    def test_screens_open_for_their_role_and_admin_and_are_forbidden_for_others(self):
        for role in USERS:
            self.login(role)
            for screen, owner in SCREENS.items():
                with self.subTest(role=role, screen=screen):
                    expected = 200 if role in (owner, User.Role.ADMIN) else 403
                    self.assertEqual(self.client.get(reverse(screen)).status_code, expected)

    def test_anonymous_user_is_sent_to_login_and_back(self):
        for screen in SCREENS:
            with self.subTest(screen=screen):
                url = reverse(screen)
                self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_only_staff_see_the_admin_panel_link(self):
        link = f'href="{reverse("admin:index")}"'
        for role in USERS:
            self.login(role)
            home = self.client.get(reverse("home"))
            with self.subTest(role=role):
                if role == User.Role.STUDENT:
                    self.assertNotContains(home, link)
                else:
                    self.assertContains(home, link)

    def test_current_screen_is_marked_in_the_menu(self):
        self.login(User.Role.INSTRUCTOR)
        url = reverse("grading:grade_entry")
        self.assertContains(self.client.get(url), f'<a href="{url}" aria-current="page">', count=1)

    def test_login_student_and_staff_pages_share_the_base_layout(self):
        self.assertTemplateUsed(self.client.get(reverse("login")), "base.html")
        for role in USERS:
            self.login(role)
            with self.subTest(role=role):
                self.assertTemplateUsed(self.client.get(reverse("home")), "base.html")

    def test_forbidden_page_uses_the_site_layout(self):
        self.login(User.Role.STUDENT)
        response = self.client.get(reverse("reports:index"))
        self.assertContains(response, "Bu sayfaya erişim yetkin yok", status_code=403)
        self.assertTemplateUsed(response, "base.html")
