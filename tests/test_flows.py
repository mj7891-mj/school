"""核心业务流程测试：状态机、权限、去重与导出。"""
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.test import TestCase
from django.utils import timezone

from accounts.models import LoginRecord, User
from core.models import Category
from lostfound.models import LostFoundItem
from lostfound.services import (apply_claim, confirm_handover, review_claim,
                                review_item)
from market.models import Product
from market.services import create_review
from moderation.models import Report
from moderation.services import create_report, handle_report
from orders.models import Order
from orders.services import (cancel_order, complete_order, confirm_order,
                             create_order, deliver_order)


def make_user(username, **extra):
    user = User.objects.create_user(username=username, password='pass12345',
                                    student_no=('S' + username)[:20], **extra)
    user.is_student_verified = True
    user.credit_score = 100
    user.save()
    return user


class OrderFlowTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(scope='market', name='数码产品')
        self.seller = make_user('seller01')
        self.buyer = make_user('buyer01')
        self.product = Product.objects.create(
            title='测试商品', description='描述', price=Decimal('99.00'),
            condition='good', category=self.category, campus='东校区',
            trade_location='图书馆', seller=self.seller, status='active',
            review_status='approved', expires_at=timezone.now() + timezone.timedelta(days=30),
        )
        self.data = {'trade_method': 'meetup', 'trade_location': '图书馆',
                     'trade_time': '明天', 'remark': ''}

    def test_full_state_machine_and_auto_close(self):
        order = create_order(self.buyer, self.product, self.data)
        self.assertEqual(order.status, 'pending')
        self.product.refresh_from_db()
        self.assertEqual(self.product.status, 'reserved')

        other_buyer = make_user('buyer02')
        other = Order.objects.create(
            order_no='ODTEST0001', product=self.product, buyer=other_buyer,
            seller=self.seller, amount=self.product.price, status='pending',
            trade_method='meetup', trade_location='图书馆', trade_time='明天',
        )

        confirm_order(order, self.seller)
        deliver_order(order, self.seller)
        complete_order(order, self.buyer)

        order.refresh_from_db()
        self.product.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(order.status, 'completed')
        self.assertEqual(self.product.status, 'sold')
        self.assertEqual(other.status, 'closed')
        payment = order.payments.first()
        self.assertEqual(payment.status, 'paid')

        create_review(order, self.buyer, 5, '描述相符', '很好', False)
        self.assertEqual(order.reviews.count(), 1)
        with self.assertRaises(ValidationError):
            create_review(order, self.buyer, 4, '', '重复评价', False)

    def test_cancel_restores_product(self):
        order = create_order(self.buyer, self.product, self.data)
        cancel_order(order, self.buyer, '临时有事')
        order.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(order.status, 'cancelled')
        self.assertEqual(self.product.status, 'active')

    def test_cannot_buy_own_product(self):
        with self.assertRaises(ValidationError):
            create_order(self.seller, self.product, self.data)

    def test_duplicate_order_rejected(self):
        create_order(self.buyer, self.product, self.data)
        with self.assertRaises(ValidationError):
            create_order(self.buyer, self.product, self.data)


class ClaimFlowTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(scope='lostfound', name='证件卡类')
        self.publisher = make_user('owner01')
        self.applicant = make_user('claim01')
        self.item = LostFoundItem.objects.create(
            type='found', title='校园卡', description='捡到校园卡一张',
            category=self.category, campus='东校区', location='图书馆',
            happened_at=timezone.now(), publisher=self.publisher,
            status='active', review_status='approved',
            expires_at=timezone.now() + timezone.timedelta(days=60),
        )

    def test_claim_to_return(self):
        claim = apply_claim(self.item, self.applicant,
                            '这是我丢失的校园卡，学号后四位是 1024，可以核对照片。', [])
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'pending')
        review_claim(claim, self.publisher, True, '')
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'claiming')
        confirm_handover(claim, self.applicant, '图书馆')
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'approved')
        confirm_handover(claim, self.publisher, '图书馆')
        claim.refresh_from_db()
        self.item.refresh_from_db()
        self.assertEqual(claim.status, 'completed')
        self.assertEqual(self.item.status, 'returned')

    def test_short_proof_rejected(self):
        with self.assertRaises(ValidationError):
            apply_claim(self.item, self.applicant, '是我的', [])

    def test_review_reject_restores_active(self):
        claim = apply_claim(self.item, self.applicant,
                            '这是我丢失的校园卡，学号后四位是 1024，可以核对照片。', [])
        review_claim(claim, self.publisher, False, '特征不符')
        self.item.refresh_from_db()
        claim.refresh_from_db()
        self.assertEqual(claim.status, 'rejected')
        self.assertEqual(self.item.status, 'active')

    def test_review_item(self):
        auditor = make_user('auditor01')
        review_item(self.item, auditor, True)
        self.item.refresh_from_db()
        self.assertEqual(self.item.status, 'active')


class ModerationTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(scope='market', name='其他')
        self.seller = make_user('seller02')
        self.reporter = make_user('reporter01')
        self.auditor = make_user('auditor02')
        self.product = Product.objects.create(
            title='测试商品', description='描述', price=Decimal('19.90'),
            condition='good', category=self.category, campus='东校区',
            seller=self.seller, status='active', review_status='approved',
        )

    def test_report_dedupe_and_takedown(self):
        data = {'target_type': 'product', 'target_id': str(self.product.pk),
                'reason_type': 'fake', 'description': '虚假信息'}
        report = create_report(self.reporter, data, [])
        with self.assertRaises(ValidationError):
            create_report(self.reporter, data, [])
        handle_report(report, self.auditor, 'takedown', '确认为虚假信息')
        report.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(report.status, 'resolved')
        self.assertEqual(self.product.status, 'banned')

    def test_report_requires_existing_target(self):
        with self.assertRaises(ValidationError):
            create_report(self.reporter, {'target_type': 'product', 'target_id': '99999',
                                          'reason_type': 'fake', 'description': ''}, [])


class LoginTests(TestCase):
    def test_login_success_records(self):
        make_user('login01')
        response = self.client.post('/accounts/login/',
                                    {'username': 'login01', 'password': 'pass12345'})
        self.assertEqual(response.status_code, 302)
        record = LoginRecord.objects.filter(username='login01').first()
        self.assertIsNotNone(record)
        self.assertTrue(record.success)
        self.assertEqual(self.client.get('/my/items/').status_code, 200)


class PermissionTests(TestCase):
    def setUp(self):
        self.student = make_user('student09')
        self.admin = make_user('admin09')
        self.admin.is_staff = True
        self.admin.is_superuser = True
        self.admin.save()

    def test_moderation_requires_role(self):
        self.client.force_login(self.student)
        response = self.client.get('/moderation/')
        self.assertEqual(response.status_code, 403)

    def test_dashboard_requires_role(self):
        self.client.force_login(self.student)
        self.assertEqual(self.client.get('/dashboard/').status_code, 403)
        self.client.force_login(self.admin)
        self.assertEqual(self.client.get('/dashboard/').status_code, 200)

    def test_export_forbidden_for_student(self):
        self.client.force_login(self.student)
        response = self.client.get('/dashboard/export/?type=orders')
        self.assertEqual(response.status_code, 403)

    def test_public_pages(self):
        for url in ['/', '/lost-found/', '/market/', '/rules/', '/healthz']:
            self.assertEqual(self.client.get(url).status_code, 200, url)
