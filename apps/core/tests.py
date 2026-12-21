"""
Tests for core app (authentication, users, RBAC, views, and template tags).
"""
from django.test import Client, TestCase
from django.urls import reverse

from apps.core.models import Role, User
from apps.core.templatetags.core_tags import replace


class UserModelTests(TestCase):
    """Test custom User model creation and role-based logic."""

    def setUp(self):
        self.owner = User.objects.create_owner(
            username='owner_user',
            email='owner@example.com',
            password='testpassword123'
        )

    def test_owner_creation(self):
        self.assertEqual(self.owner.role, Role.OWNER)
        self.assertTrue(self.owner.is_staff)
        self.assertTrue(self.owner.is_superuser)
        self.assertTrue(self.owner.is_owner)
        self.assertFalse(self.owner.is_family_member)

    def test_single_owner_enforcement(self):
        with self.assertRaises(ValueError):
            User.objects.create_owner(
                username='second_owner',
                email='owner2@example.com',
                password='testpassword123'
            )

    def test_family_member_creation(self):
        family = User.objects.create_family_member(
            username='family_user',
            email='family@example.com',
            password='testpassword123',
            created_by=self.owner
        )
        self.assertEqual(family.role, Role.FAMILY_MEMBER)
        self.assertFalse(family.is_staff)
        self.assertFalse(family.is_superuser)
        self.assertFalse(family.is_owner)
        self.assertTrue(family.is_family_member)
        self.assertEqual(family.created_by, self.owner)

    def test_permissions_summary(self):
        owner_perms = self.owner.get_permissions_summary()
        self.assertTrue(owner_perms['is_admin'])
        self.assertTrue(owner_perms['can_manage_users'])

        family = User.objects.create_family_member(
            username='family_user2',
            email='family2@example.com',
            password='testpassword123'
        )
        family_perms = family.get_permissions_summary()
        self.assertFalse(family_perms['is_admin'])
        self.assertFalse(family_perms['can_manage_users'])


class TemplateTagTests(TestCase):
    """Test custom template tags."""

    def test_replace_filter(self):
        self.assertEqual(replace("hello_world", "_, "), "hello world")
        self.assertEqual(replace("a-b-c", "-,:,1"), "a:b-c")
        self.assertEqual(replace("no_delimiter", "badarg"), "no_delimiter")
        self.assertEqual(replace(12345, "_, "), 12345)


class ViewAuthenticationTests(TestCase):
    """Test authentication and views."""

    def setUp(self):
        self.client = Client()
        self.owner = User.objects.create_owner(
            username='test_owner',
            email='owner@crm.com',
            password='Password123!'
        )
        self.family = User.objects.create_family_member(
            username='test_family',
            email='family@crm.com',
            password='Password123!',
            created_by=self.owner
        )

    def test_unauthenticated_redirects(self):
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 302)
        self.assertIn('/login/', resp.url)

    def test_login_page_renders(self):
        resp = self.client.get(reverse('login'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/login.html')

    def test_login_post_success(self):
        resp = self.client.post(reverse('login'), {
            'username': 'owner@crm.com',
            'password': 'Password123!'
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('dashboard'))

    def test_login_with_username_success(self):
        resp = self.client.post(reverse('login'), {
            'username': 'test_owner',
            'password': 'Password123!'
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('dashboard'))

    def test_logout(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('logout'))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('login'))

    def test_owner_dashboard(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('dashboard'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/dashboard.html')

    def test_profile_views(self):
        self.client.force_login(self.owner)
        resp = self.client.get(reverse('core:profile'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/profile.html')

        resp = self.client.get(reverse('core:profile_edit'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/profile_form.html')

        resp = self.client.get(reverse('core:password_change'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/password_change.html')

    def test_owner_access_user_management(self):
        self.client.force_login(self.owner)

        resp = self.client.get(reverse('core:user_list'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/user_list.html')

        resp = self.client.get(reverse('core:user_detail', kwargs={'pk': self.family.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/user_detail.html')

        resp = self.client.get(reverse('core:user_update', kwargs={'pk': self.family.pk}))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/user_form.html')

        resp = self.client.get(reverse('core:user_create'))
        self.assertEqual(resp.status_code, 200)
        self.assertTemplateUsed(resp, 'core/user_form.html')

    def test_family_member_denied_user_management(self):
        self.client.force_login(self.family)

        for path in [
            reverse('core:user_list'),
            reverse('core:user_create'),
            reverse('core:user_detail', kwargs={'pk': self.family.pk}),
            reverse('core:user_update', kwargs={'pk': self.family.pk}),
        ]:
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(resp.url, reverse('dashboard'))

    def test_toggle_user_active(self):
        self.client.force_login(self.owner)
        self.assertTrue(self.family.is_active)

        resp = self.client.post(reverse('core:user_toggle_active', kwargs={'pk': self.family.pk}))
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(resp.url, reverse('core:user_list'))

        self.family.refresh_from_db()
        self.assertFalse(self.family.is_active)
