from decimal import Decimal
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import Category, Product, Sale, SaleItem


class PendingSaleActionTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='cashier', password='test-password')
        self.user.profile.can_make_sales = True
        self.user.profile.save(update_fields=['can_make_sales'])
        self.client.force_login(self.user)
        self.category = Category.objects.create(name='Test category')
        self.product = Product.objects.create(
            sku='PENDING-1',
            barcode='PENDING-1',
            name='Pending product',
            category=self.category,
            product_type='SKIN',
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
            quantity=3,
        )
        self.sale = Sale.objects.create(
            invoice_number='PENDING-1',
            cashier=self.user,
            subtotal=Decimal('10.00'),
            tax_rate=Decimal('0.00'),
            total=Decimal('10.00'),
            amount_paid=Decimal('0.00'),
            payment_method='MPESA',
            status='PENDING',
        )
        SaleItem.objects.create(
            sale=self.sale,
            product=self.product,
            product_name=self.product.name,
            product_sku=self.product.sku,
            quantity=1,
            unit_price=Decimal('10.00'),
            cost_price=Decimal('5.00'),
            total_price=Decimal('10.00'),
        )
        self.url = reverse('sale_detail', args=[self.sale.pk])

    def test_complete_pending_sale_updates_status_and_paid_amount_once(self):
        response = self.client.post(self.url, {'action': 'complete'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'success': True})
        self.sale.refresh_from_db()
        self.assertEqual(self.sale.status, 'COMPLETED')
        self.assertEqual(self.sale.amount_paid, self.sale.total)

        repeated_response = self.client.post(self.url, {'action': 'complete'}, secure=True)
        self.assertEqual(repeated_response.status_code, 400)

    def test_cancel_pending_sale_restores_stock(self):
        response = self.client.post(self.url, {'action': 'cancel'}, secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'success': True})
        self.sale.refresh_from_db()
        self.product.refresh_from_db()
        self.assertEqual(self.sale.status, 'CANCELLED')
        self.assertEqual(self.product.quantity, 4)

    def test_sale_list_uses_correct_detail_endpoint_for_complete_action(self):
        response = self.client.get(reverse('sale_list'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'data-action-url="{self.url}"')


class POSDraftAndTaxTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='pos-cashier', password='test-password')
        self.user.profile.can_make_sales = True
        self.user.profile.save(update_fields=['can_make_sales'])
        self.client.force_login(self.user)
        category = Category.objects.create(name='POS test category')
        self.product = Product.objects.create(
            sku='POS-1',
            barcode='POS-1',
            name='POS product',
            category=category,
            product_type='SKIN',
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
            quantity=5,
        )

    def add_product_to_cart(self):
        self.client.post(
            reverse('add_to_cart'),
            data=json.dumps({'product_id': self.product.id, 'quantity': 1}),
            content_type='application/json',
            secure=True,
        )

    def test_pos_dashboard_sets_csrf_cookie_for_held_sale_actions(self):
        response = self.client.get(reverse('pos_dashboard'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('csrftoken', response.cookies)

    def test_process_sale_ignores_client_vat_and_applies_discount(self):
        self.add_product_to_cart()

        response = self.client.post(
            reverse('process_sale'),
            data=json.dumps({
                'payment_method': 'CASH',
                'amount_paid': 8,
                'discount_percentage': 20,
                'discount_amount': 2,
                'tax_rate': 16,
            }),
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(response.status_code, 200)
        sale = Sale.objects.get(pk=response.json()['sale_id'])
        self.assertEqual(sale.tax_rate, Decimal('0.00'))
        self.assertEqual(sale.tax_amount, Decimal('0.00'))
        self.assertEqual(sale.discount_amount, Decimal('2.00'))
        self.assertEqual(sale.total, Decimal('8.00'))

    def test_held_sale_can_be_resumed_with_discount_and_notes(self):
        self.add_product_to_cart()

        held_response = self.client.post(
            reverse('hold_sale'),
            data=json.dumps({
                'action': 'hold',
                'name': 'Customer order',
                'discount_amount': 1,
                'discount_percent': 0,
                'notes': 'Call customer',
            }),
            content_type='application/json',
            secure=True,
        )
        held_id = held_response.json()['held_sale']['id']
        self.assertEqual(self.client.get(reverse('get_cart'), secure=True).json()['cart'], [])

        resume_response = self.client.post(
            reverse('hold_sale'),
            data=json.dumps({'action': 'resume', 'held_id': held_id}),
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(resume_response.status_code, 200)
        self.assertEqual(resume_response.json()['held_sale']['name'], 'Customer order')
        self.assertEqual(resume_response.json()['held_sale']['discount_amount'], 1)
        self.assertEqual(resume_response.json()['held_sale']['notes'], 'Call customer')
        self.assertEqual(len(self.client.get(reverse('get_cart'), secure=True).json()['cart']), 1)

    def test_sale_discount_cannot_exceed_subtotal(self):
        self.add_product_to_cart()

        response = self.client.post(
            reverse('process_sale'),
            data=json.dumps({
                'payment_method': 'CASH',
                'amount_paid': 0,
                'discount_amount': 11,
            }),
            content_type='application/json',
            secure=True,
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(Sale.objects.filter(status='COMPLETED').exists())
