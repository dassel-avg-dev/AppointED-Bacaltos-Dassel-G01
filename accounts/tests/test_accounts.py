from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from accounts.models import Department, User


class AccountTests(TestCase):
    def setUp(self):
        self.dept = Department.objects.first()

    def _reg(self, **over):
        data = {
            "email": "a@school.edu", "full_name": "A", "role": "STUDENT", "department": self.dept.pk,
            "password1": "S3cure-pass-99", "password2": "S3cure-pass-99",
        }
        data.update(over)
        return self.client.post(reverse("accounts:register"), data)

    def test_register_student_and_faculty(self):
        self._reg()
        self.client.logout()
        self._reg(email="f@school.edu", role="FACULTY")
        self.assertEqual(User.objects.get(email="a@school.edu").role, "STUDENT")
        self.assertEqual(User.objects.get(email="f@school.edu").role, "FACULTY")

    def test_cannot_register_admin(self):
        r = self._reg(role="ADMIN")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(User.objects.filter(email="a@school.edu").exists())

    def test_duplicate_email_rejected(self):  # BR-01
        User.objects.create_user("a@x.com", "pw", full_name="A")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("a@x.com", "pw", full_name="B")

    def test_role_check_constraint(self):  # BR-02
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("b@x.com", "pw", full_name="B", role="HACKER")

    def test_registration_shows_success_message(self):
        r = self.client.post(
            reverse("accounts:register"),
            {
                "email": "a@school.edu", "full_name": "A", "role": "STUDENT",
                "department": self.dept.pk,
                "password1": "S3cure-pass-99", "password2": "S3cure-pass-99",
            },
            follow=True,
        )
        self.assertContains(r, "Your account was created successfully.")

    def test_login_with_email(self):
        User.objects.create_user("a@x.com", "S3cure-pass-99", full_name="A")
        r = self.client.post(
            reverse("accounts:login"),
            {"username": "a@x.com", "password": "S3cure-pass-99"},
            follow=True,
        )
        self.assertEqual(r.redirect_chain[0][1], 302)
        self.assertContains(r, "You are now logged in.")

    def test_invalid_login_shows_error(self):
        r = self.client.post(
            reverse("accounts:login"),
            {"username": "missing@x.com", "password": "wrong"},
        )
        self.assertContains(r, "Please enter a correct email and password.")

    def test_logout_shows_success_message(self):
        user = User.objects.create_user("a@x.com", "pw", full_name="A")
        self.client.force_login(user)
        r = self.client.post(reverse("accounts:logout"), follow=True)
        self.assertContains(r, "You have been logged out.")

    def test_profile_requires_login(self):
        r = self.client.get(reverse("accounts:profile"))
        self.assertRedirects(r, f"{reverse('accounts:login')}?next={reverse('accounts:profile')}")

    def test_user_can_view_and_update_own_profile(self):
        user = User.objects.create_user(
            "a@school.edu", "pw", full_name="A", department=self.dept
        )
        other = User.objects.create_user("b@school.edu", "pw", full_name="B")
        self.client.force_login(user)
        self.assertContains(self.client.get(reverse("accounts:profile")), "My Profile")
        r = self.client.post(
            reverse("accounts:profile"),
            {"email": "updated@school.edu", "full_name": "Updated Name", "department": ""},
        )
        self.assertRedirects(r, reverse("accounts:profile"))
        user.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual((user.email, user.full_name), ("updated@school.edu", "Updated Name"))
        self.assertEqual(other.email, "b@school.edu")

    def test_profile_rejects_duplicate_email(self):
        user = User.objects.create_user("a@school.edu", "pw", full_name="A")
        User.objects.create_user("b@school.edu", "pw", full_name="B")
        self.client.force_login(user)
        r = self.client.post(
            reverse("accounts:profile"),
            {"email": "b@school.edu", "full_name": "Changed", "department": ""},
        )
        self.assertEqual(r.status_code, 200)
        user.refresh_from_db()
        self.assertEqual((user.email, user.full_name), ("a@school.edu", "A"))

    def test_superuser_is_admin_with_admin_access(self):
        u = User.objects.create_superuser("root@x.com", "pw", full_name="Root")
        self.assertEqual(u.role, "ADMIN")
        self.assertTrue(u.is_staff)
        self.client.force_login(u)
        self.assertEqual(self.client.get("/admin/").status_code, 200)

    def test_registration_and_profile_reject_case_insensitive_duplicate_email(self):
        User.objects.create_user("alice@school.edu", "S3cure-pass-99", full_name="Alice")
        r_reg = self._reg(email="ALICE@SCHOOL.EDU")
        self.assertEqual(r_reg.status_code, 200)
        self.assertContains(r_reg, "An account with this email already exists.")
        self.assertEqual(User.objects.filter(email__iexact="alice@school.edu").count(), 1)

        bob = User.objects.create_user("bob@school.edu", "S3cure-pass-99", full_name="Bob")
        self.client.force_login(bob)
        r_prof = self.client.post(
            reverse("accounts:profile"),
            {"email": "ALICE@SCHOOL.EDU", "full_name": "Bob", "department": ""},
        )
        self.assertEqual(r_prof.status_code, 200)
        self.assertContains(r_prof, "An account with this email already exists.")
        bob.refresh_from_db()
        self.assertEqual(bob.email, "bob@school.edu")

    def test_login_normalizes_email_case(self):
        User.objects.create_user("alice@x.com", "S3cure-pass-99", full_name="Alice")
        r = self.client.post(
            reverse("accounts:login"),
            {"username": "  ALICE@X.COM ", "password": "S3cure-pass-99"},
        )
        self.assertEqual(r.status_code, 302)

    def test_inactive_user_cannot_login(self):
        User.objects.create_user(
            "inactive@x.com", "S3cure-pass-99", full_name="Inactive", is_active=False
        )
        r = self.client.post(
            reverse("accounts:login"),
            {"username": "inactive@x.com", "password": "S3cure-pass-99"},
        )
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.wsgi_request.user.is_authenticated)

    def test_authenticated_user_redirected_from_login_and_register(self):
        u = User.objects.create_user("alice@x.com", "S3cure-pass-99", full_name="Alice")
        self.client.force_login(u)
        self.assertRedirects(
            self.client.get(reverse("accounts:login")),
            reverse("scheduling:dashboard"),
            fetch_redirect_response=False,
        )
        self.assertRedirects(
            self.client.get(reverse("accounts:register")),
            reverse("scheduling:dashboard"),
            fetch_redirect_response=False,
        )

    def test_auth_pages_omit_fake_conversation_and_use_bottom_footer(self):
        for url_name in ("accounts:login", "accounts:register"):
            resp = self.client.get(reverse(url_name))
            self.assertEqual(resp.status_code, 200)
            self.assertNotContains(resp, "YOUR NEXT CONVERSATION")
            self.assertNotContains(resp, "Friday, 27 November")
            self.assertContains(resp, "HOW IT WORKS")
            self.assertContains(resp, "Browse open slots")
            self.assertContains(resp, "Send a request")
            self.assertContains(resp, "Track every update")
            self.assertContains(resp, '<footer class="auth-footer">')

    def test_register_preselects_role_from_query_param(self):
        r_fac = self.client.get(f"{reverse('accounts:register')}?role=FACULTY")
        self.assertContains(r_fac, 'value="FACULTY" class="sr-only"\n                      checked')
        r_stu = self.client.get(f"{reverse('accounts:register')}?role=STUDENT")
        self.assertContains(r_stu, 'value="STUDENT" class="sr-only"\n                      checked')

    def test_registration_accepts_edu_and_uni_domains(self):
        for idx, email in enumerate(
            ("student@school.edu", "prof@campus.uni", "ana@state.edu.ph", "dean@my.uni.edu")
        ):
            self.client.logout()
            r = self._reg(email=email, full_name=f"User {idx}")
            self.assertEqual(r.status_code, 302, email)
            self.assertTrue(User.objects.filter(email=email).exists(), email)

    def test_registration_and_profile_reject_non_campus_and_spoofed_emails(self):
        bad_emails = ("user@gmail.com", "user@x.com", "john.edu@gmail.com", "newuser@demo.test")
        for email in bad_emails:
            r = self._reg(email=email)
            self.assertEqual(r.status_code, 200, email)
            self.assertContains(r, "valid campus email")
            self.assertFalse(User.objects.filter(email=email).exists(), email)

        user = User.objects.create_user("valid@school.edu", "pw", full_name="Valid", department=self.dept)
        self.client.force_login(user)
        for email in bad_emails:
            r = self.client.post(
                reverse("accounts:profile"),
                {"email": email, "full_name": "Valid", "department": self.dept.pk},
            )
            self.assertEqual(r.status_code, 200, email)
            self.assertContains(r, "valid campus email")
            user.refresh_from_db()
            self.assertEqual(user.email, "valid@school.edu")

    def test_profile_allows_unchanged_demo_email_and_rejects_new_demo_registration(self):
        r_reg = self._reg(email="new@demo.test")
        self.assertEqual(r_reg.status_code, 200)
        self.assertFalse(User.objects.filter(email="new@demo.test").exists())

        demo_user = User.objects.create_user(
            "demo_student@demo.test", "pw", full_name="Demo Student", department=self.dept
        )
        self.client.force_login(demo_user)
        r_prof = self.client.post(
            reverse("accounts:profile"),
            {"email": "demo_student@demo.test", "full_name": "Demo Updated", "department": self.dept.pk},
        )
        self.assertRedirects(r_prof, reverse("accounts:profile"))
        demo_user.refresh_from_db()
        self.assertEqual(demo_user.full_name, "Demo Updated")
