from decimal import Decimal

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
