"""`seed_users` (2026-12-05): toza baza uchun boshlang'ich hisoblar."""
from io import StringIO

from django.core.management import call_command
from django.test import TestCase

from apps.accounts.models import ParentChildLink, User


class SeedUsersTests(TestCase):
    def run_cmd(self):
        call_command('seed_users', stdout=StringIO())

    def test_accounts_roles_password_and_no_links(self):
        self.run_cmd()
        teachers = ['Kamron', 'Husunboy', 'Abdumomin', 'Shahriyor', 'Muhammaddiyor', 'Jaloliddin', 'teacher1']
        expected = {**{n: User.Role.TEACHER for n in teachers},
                    **{f'student{i}': User.Role.STUDENT for i in (1, 2, 3)},
                    **{f'parent{i}': User.Role.PARENT for i in (1, 2, 3)}}
        for username, role in expected.items():
            user = User.objects.get(username=username.lower())
            self.assertEqual(user.role, role, username)
            self.assertTrue(user.check_password('1'), username)
            self.assertTrue(user.is_active and user.is_approved, username)
        self.assertEqual(User.objects.count(), 13)
        self.assertFalse(ParentChildLink.objects.exists())

    def test_rerun_is_safe_and_fixes_role_and_password(self):
        User.objects.create_user(username='kamron', password='x', role=User.Role.STUDENT)
        self.run_cmd()
        self.run_cmd()
        self.assertEqual(User.objects.count(), 13)
        user = User.objects.get(username__iexact='kamron')
        self.assertEqual(user.role, User.Role.TEACHER)
        self.assertTrue(user.check_password('1'))
