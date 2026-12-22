from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from core.models import Category, Expense, Product, Sale


class AnalyticsReportTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username='reporter', password='test-password')
        user.profile.role = 'ADMIN'
        user.profile.save(update_fields=['role'])
        self.user = user
        self.client.force_login(user)

    def test_inventory_report_handles_zero_quantity_products(self):
        category = Category.objects.create(name='Test category')
        Product.objects.create(
            sku='ZERO-STOCK',
            barcode='ZERO-STOCK',
            name='Zero stock product',
            category=category,
            product_type='SKIN',
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
            quantity=0,
        )

        response = self.client.get(reverse('inventory_report'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['out_of_stock_count'], 1)
        self.assertEqual(response.context['total_units'], 0)

    def test_sales_report_renders_valid_empty_chart_data(self):
        response = self.client.get(reverse('sales_report'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'labels: []')
        self.assertContains(response, 'data: []')

    def test_sales_report_serializes_chart_data_for_javascript(self):
        Sale.objects.create(
            invoice_number='REPORT-1',
            cashier=self.user,
            subtotal=Decimal('100.00'),
            total=Decimal('100.00'),
            tax_rate=Decimal('0.00'),
            payment_method='CASH',
            status='COMPLETED',
        )

        response = self.client.get(reverse('sales_report'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['daily_chart_labels']), 1)
        self.assertEqual(response.context['daily_chart_revenue'], [100.0])
        self.assertEqual(response.context['payment_chart_labels'], ['CASH'])

    def test_financial_report_handles_empty_period_without_fake_chart_data(self):
        response = self.client.get(reverse('financial_report'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['gross_profit_margin'], 0)
        self.assertEqual(response.context['expense_ratio'], 0)
        self.assertEqual(response.context['trend_labels'], [])
        self.assertContains(response, 'labels: []')

    def test_financial_report_trend_uses_real_expense_data(self):
        from django.utils import timezone

        Expense.objects.create(
            category='RENT',
            description='Report test expense',
            amount=Decimal('25.00'),
            date=timezone.localdate(),
            payment_method='CASH',
            created_by=self.user,
        )

        response = self.client.get(reverse('financial_report'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['trend_labels']), 1)
        self.assertEqual(response.context['trend_net_profit'], [-25.0])
