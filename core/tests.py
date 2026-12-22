from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.utils import timezone

from .models import (
    Category,
    Customer,
    Product,
    Profile,
    Sale,
    SaleItem,
    StockReservation,
    StockTransaction,
)
from .forms import UserRegistrationForm
from .payment_service import cancel_pending_sale, complete_mpesa_sale
from .permissions import user_can_make_sales


class CancelPendingSaleTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='cashier', password='test-password')
        self.category = Category.objects.create(name='Skincare')
        self.product = Product.objects.create(
            sku='TEST-1',
            barcode='TEST-BARCODE-1',
            name='Test product',
            category=self.category,
            product_type='SKIN',
            cost_price=Decimal('10.00'),
            selling_price=Decimal('20.00'),
            quantity=4,
        )
        self.sale = Sale.objects.create(
            cashier=self.user,
            subtotal=Decimal('20.00'),
            tax_amount=Decimal('3.20'),
            total=Decimal('23.20'),
            payment_method='PAYSTACK',
            status='PENDING',
        )

    def test_cancelled_pos_sale_restores_stock_only_once(self):
        SaleItem.objects.create(
            sale=self.sale,
            product=self.product,
            quantity=1,
            unit_price=Decimal('20.00'),
            cost_price=Decimal('10.00'),
            total_price=Decimal('20.00'),
        )

        self.assertTrue(cancel_pending_sale(self.sale))
        self.product.refresh_from_db()
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.status, 'CANCELLED')
        self.assertEqual(self.product.quantity, 5)
        self.assertEqual(StockTransaction.objects.count(), 1)

        self.assertFalse(cancel_pending_sale(self.sale))
        self.product.refresh_from_db()
        self.assertEqual(self.product.quantity, 5)
        self.assertEqual(StockTransaction.objects.count(), 1)

    def test_cancel_releases_multiple_active_reservations(self):
        second_product = Product.objects.create(
            sku='TEST-2',
            barcode='TEST-BARCODE-2',
            name='Second test product',
            category=self.category,
            product_type='SKIN',
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
            quantity=2,
        )
        first_reservation = StockReservation.objects.create(
            product=self.product,
            sale=self.sale,
            quantity=1,
            expires_at=timezone.now() + timedelta(minutes=30),
        )
        second_reservation = StockReservation.objects.create(
            product=second_product,
            sale=self.sale,
            quantity=2,
            expires_at=timezone.now() + timedelta(minutes=30),
        )
        self.product.quantity -= 1
        self.product.save(update_fields=['quantity'])
        second_product.quantity -= 2
        second_product.save(update_fields=['quantity'])

        self.assertTrue(cancel_pending_sale(self.sale))
        self.product.refresh_from_db()
        second_product.refresh_from_db()
        first_reservation.refresh_from_db()
        second_reservation.refresh_from_db()
        self.assertEqual(self.product.quantity, 4)
        self.assertEqual(second_product.quantity, 2)
        self.assertEqual(first_reservation.status, 'RELEASED')
        self.assertEqual(second_reservation.status, 'RELEASED')

    def test_mpesa_completion_marks_payment_and_only_applies_once(self):
        customer = Customer.objects.create(
            first_name='M-Pesa',
            last_name='Customer',
            email='mpesa-customer@example.com',
            phone='+254712345680',
        )
        self.sale.customer = customer
        self.sale.subtotal = Decimal('200.00')
        self.sale.tax_amount = Decimal('32.00')
        self.sale.total = Decimal('232.00')
        self.sale.mpesa_transaction_id = 'checkout-id'
        self.sale.save()

        self.assertTrue(complete_mpesa_sale(self.sale, 'receipt-id', '254712345680'))
        self.assertFalse(complete_mpesa_sale(self.sale, 'receipt-id', '254712345680'))

        self.sale.refresh_from_db()
        customer.refresh_from_db()
        self.assertEqual(self.sale.status, 'COMPLETED')
        self.assertEqual(self.sale.amount_paid, self.sale.total)
        self.assertEqual(self.sale.mpesa_receipt, 'receipt-id')
        self.assertEqual(customer.total_spent, self.sale.total)
        self.assertEqual(customer.loyalty_points, 2)


class CustomerListStatsTests(TestCase):
    def test_customer_list_uses_average_spend_from_full_queryset(self):
        user = User.objects.create_user(username='customer-viewer', password='test-password')
        Customer.objects.create(
            first_name='A',
            last_name='Customer',
            email='a@example.com',
            phone='+254712345678',
            total_spent=Decimal('100.00'),
        )
        Customer.objects.create(
            first_name='B',
            last_name='Customer',
            email='b@example.com',
            phone='+254712345679',
            total_spent=Decimal('300.00'),
        )
        self.client.force_login(user)

        response = self.client.get('/app/customers/', secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'KES 200.00')


class CustomerFormViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='customer-editor', password='test-password')
        self.client.force_login(self.user)

    def customer_data(self, **overrides):
        data = {
            'first_name': 'Alex',
            'last_name': 'Customer',
            'email': 'alex@example.com',
            'phone': '+254712345678',
            'gender': '',
            'date_of_birth': '',
            'address': '',
            'city': '',
            'membership_type': 'REG',
            'preferred_payment': 'CASH',
            'notes': '',
        }
        data.update(overrides)
        return data

    def test_create_form_renders_and_creates_customer(self):
        response = self.client.get('/app/customers/new/', secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Add customer')
        self.assertContains(response, 'name="first_name"')
        self.assertNotContains(response, 'Purchase History')

        response = self.client.post(
            '/app/customers/new/',
            self.customer_data(),
            secure=True,
        )

        self.assertRedirects(response, '/app/customers/', fetch_redirect_response=False)
        self.assertTrue(Customer.objects.filter(email='alex@example.com').exists())

    def test_update_form_prefills_and_updates_customer(self):
        customer = Customer.objects.create(
            first_name='Old',
            last_name='Name',
            email='old@example.com',
            phone='+254712345679',
        )
        response = self.client.get(f'/app/customers/{customer.pk}/edit/', secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Edit customer')
        self.assertContains(response, 'value="Old"')

        response = self.client.post(
            f'/app/customers/{customer.pk}/edit/',
            self.customer_data(email='updated@example.com'),
            secure=True,
        )

        self.assertRedirects(
            response,
            f'/app/customers/{customer.pk}/',
            fetch_redirect_response=False,
        )
        customer.refresh_from_db()
        self.assertEqual(customer.first_name, 'Alex')
        self.assertEqual(customer.email, 'updated@example.com')


class POSDelegationTests(TestCase):
    def test_undesignated_user_cannot_create_pos_sale(self):
        user = User.objects.create_user(username='blocked-pos-user', password='test-password')
        self.client.force_login(user)

        response = self.client.post(
            '/pos/sales/process/',
            data='{}',
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(response.status_code, 403)

    def test_only_delegated_users_and_superusers_can_make_sales(self):
        user = User.objects.create_user(username='pos-user', password='test-password')
        profile = Profile.objects.get(user=user)
        profile.can_make_sales = False
        profile.save(update_fields=['can_make_sales'])
        self.assertFalse(user_can_make_sales(user))

        profile.can_make_sales = True
        profile.save(update_fields=['can_make_sales'])
        self.assertTrue(user_can_make_sales(user))

        superuser = User.objects.create_superuser(
            username='pos-admin',
            email='pos-admin@example.com',
            password='test-password',
        )
        self.assertTrue(user_can_make_sales(superuser))

    def test_paystack_sale_stays_pending_until_payment_and_cancellation_restores_stock(self):
        user = User.objects.create_user(username='delegated-pos-user', password='test-password')
        profile = Profile.objects.get(user=user)
        profile.can_make_sales = True
        profile.save(update_fields=['can_make_sales'])
        category = Category.objects.create(name='POS test category')
        product = Product.objects.create(
            sku='POS-TEST-1',
            barcode='POS-TEST-BARCODE-1',
            name='POS test product',
            category=category,
            product_type='SKIN',
            cost_price=Decimal('10.00'),
            selling_price=Decimal('20.00'),
            quantity=3,
        )
        self.client.force_login(user)
        self.assertEqual(self.client.get('/pos/', secure=True).status_code, 200)
        session = self.client.session
        session['pos_cart'] = [{
            'product_id': product.pk,
            'product_name': product.name,
            'product_sku': product.sku,
            'quantity': 1,
            'unit_price': 20.0,
            'total_price': 20.0,
        }]
        session.save()

        response = self.client.post(
            '/pos/sales/process/',
            data='{"payment_method":"PAYSTACK"}',
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(response.status_code, 200)
        sale = Sale.objects.get()
        self.assertEqual(sale.status, 'PENDING')
        product.refresh_from_db()
        self.assertEqual(product.quantity, 2)

        self.assertTrue(cancel_pending_sale(sale))
        sale.refresh_from_db()
        product.refresh_from_db()
        self.assertEqual(sale.status, 'CANCELLED')
        self.assertEqual(product.quantity, 3)


class UserRegistrationTests(TestCase):
    def test_registration_updates_signal_created_profile(self):
        form = UserRegistrationForm(data={
            'username': 'new-cashier',
            'email': 'new-cashier@example.com',
            'first_name': 'New',
            'last_name': 'Cashier',
            'phone': '+254712345670',
            'password1': 'StrongerPassword123!',
            'password2': 'StrongerPassword123!',
        })

        self.assertTrue(form.is_valid(), form.errors)
        user = form.save()

        self.assertEqual(Profile.objects.filter(user=user).count(), 1)
        self.assertEqual(user.profile.phone, '+254712345670')
