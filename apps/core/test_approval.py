"""
Tests for family member self-registration and owner approval gate.
"""
from django.test import Client, TestCase
from django.urls import reverse

from apps.core.models import ApprovalStatus, Role, User


class FamilyMemberApprovalTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.owner = User.objects.create_owner(
            username='owner_admin',
            email='owner@rentals.com',
            password='StrongPassword123!',
            first_name='Dev',
            last_name='Owner',
        )

    def test_owner_is_always_approved(self):
        self.assertEqual(self.owner.approval_status, ApprovalStatus.APPROVED)
        self.assertTrue(self.owner.is_approved)

    def test_self_registration_creates_pending_user_and_blocks_dashboard(self):
        response = self.client.post(reverse('register'), {
            'first_name': 'Asha',
            'last_name': 'Patel',
            'username': 'asha_patel',
            'email': 'asha@example.com',
            'phone': '9876543210',
            'password1': 'SafeFamilyPass123!',
            'password2': 'SafeFamilyPass123!',
        })
        self.assertRedirects(response, reverse('core:access_status'))

        member = User.objects.get(email='asha@example.com')
        self.assertEqual(member.role, Role.FAMILY_MEMBER)
        self.assertEqual(member.approval_status, ApprovalStatus.PENDING)
        self.assertFalse(member.is_approved)

        # Middleware blocks access to dashboard and all business routes
        for protected_url in [
            reverse('dashboard'),
            reverse('rentals:shop_list'),
            reverse('finance:transaction_list'),
            reverse('core:user_list'),
        ]:
            resp = self.client.get(protected_url)
            self.assertRedirects(resp, reverse('core:access_status'))

        # Status page renders pending message
        status_resp = self.client.get(reverse('core:access_status'))
        self.assertEqual(status_resp.status_code, 200)
        self.assertContains(status_resp, 'Waiting for Owner Approval')

    def test_owner_sees_pending_request_and_can_approve(self):
        pending = User.objects.create_user(
            username='rohan_m',
            email='rohan@example.com',
            password='SafeFamilyPass123!',
            first_name='Rohan',
            last_name='Mehta',
            role=Role.FAMILY_MEMBER,
            approval_status=ApprovalStatus.PENDING,
        )

        # Owner sees alert banner on dashboard
        self.client.force_login(self.owner)
        dash_resp = self.client.get(reverse('dashboard'))
        self.assertEqual(dash_resp.status_code, 200)
        self.assertEqual(dash_resp.context['pending_access_requests'], 1)
        self.assertContains(dash_resp, 'Review Requests')

        # Owner sees pending request in user list
        list_resp = self.client.get(reverse('core:user_list'))
        self.assertEqual(list_resp.status_code, 200)
        self.assertContains(list_resp, 'Rohan Mehta')
        self.assertEqual(list_resp.context['pending_requests_count'], 1)

        # Owner approves request
        approve_resp = self.client.post(reverse('core:user_approve', args=[pending.pk]))
        self.assertRedirects(approve_resp, reverse('core:user_list'))

        pending.refresh_from_db()
        self.assertEqual(pending.approval_status, ApprovalStatus.APPROVED)
        self.assertEqual(pending.approved_by, self.owner)
        self.assertIsNotNone(pending.approved_at)
        self.assertTrue(pending.is_approved)

        # Approved family member can now access the dashboard
        self.client.force_login(pending)
        member_dash = self.client.get(reverse('dashboard'))
        self.assertEqual(member_dash.status_code, 200)

    def test_owner_can_reject_request_and_user_stays_blocked(self):
        pending = User.objects.create_user(
            username='guest_x',
            email='guest@example.com',
            password='SafeFamilyPass123!',
            first_name='Guest',
            last_name='User',
            role=Role.FAMILY_MEMBER,
            approval_status=ApprovalStatus.PENDING,
        )

        self.client.force_login(self.owner)
        reject_resp = self.client.post(reverse('core:user_reject', args=[pending.pk]))
        self.assertRedirects(reject_resp, reverse('core:user_list'))

        pending.refresh_from_db()
        self.assertEqual(pending.approval_status, ApprovalStatus.REJECTED)
        self.assertFalse(pending.is_approved)

        self.client.force_login(pending)
        dash_resp = self.client.get(reverse('dashboard'))
        self.assertRedirects(dash_resp, reverse('core:access_status'))

        status_resp = self.client.get(reverse('core:access_status'))
        self.assertContains(status_resp, 'Access Request Rejected')

    def test_approved_family_member_cannot_approve_or_reject_others(self):
        approved_member = User.objects.create_family_member(
            username='approved_fam',
            email='approved@example.com',
            password='SafeFamilyPass123!',
        )
        pending = User.objects.create_user(
            username='pending_fam',
            email='pending@example.com',
            password='SafeFamilyPass123!',
            role=Role.FAMILY_MEMBER,
            approval_status=ApprovalStatus.PENDING,
        )

        self.client.force_login(approved_member)
        self.client.post(reverse('core:user_approve', args=[pending.pk]))
        self.client.post(reverse('core:user_reject', args=[pending.pk]))

        pending.refresh_from_db()
        self.assertEqual(pending.approval_status, ApprovalStatus.PENDING)

    def test_pending_user_login_redirects_to_access_status(self):
        User.objects.create_user(
            username='waiter',
            email='waiter@example.com',
            password='SafeFamilyPass123!',
            role=Role.FAMILY_MEMBER,
            approval_status=ApprovalStatus.PENDING,
        )
        resp = self.client.post(reverse('login'), {
            'username': 'waiter@example.com',
            'password': 'SafeFamilyPass123!',
        })
        self.assertRedirects(resp, reverse('core:access_status'))
