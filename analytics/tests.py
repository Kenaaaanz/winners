from decimal import Decimal

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from core.models import Category, Customer, Expense, Product, Sale, SaleItem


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

    def test_dashboard_charts_use_completed_sales_costs_and_expenses(self):
        category = Category.objects.create(name='Dashboard category')
        product = Product.objects.create(
            sku='DASHBOARD-1',
            barcode='DASHBOARD-1',
            name='Dashboard product',
            category=category,
            product_type='SKIN',
            cost_price=Decimal('40.00'),
            selling_price=Decimal('100.00'),
            quantity=20,
        )
        Product.objects.create(
            sku='DASHBOARD-OUT',
            barcode='DASHBOARD-OUT',
            name='Out of stock product',
            category=category,
            product_type='SKIN',
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
            quantity=0,
        )
        Product.objects.create(
            sku='DASHBOARD-LOW',
            barcode='DASHBOARD-LOW',
            name='Low stock product',
            category=category,
            product_type='SKIN',
            cost_price=Decimal('5.00'),
            selling_price=Decimal('10.00'),
            quantity=2,
        )
        customer = Customer.objects.create(
            first_name='Dashboard',
            last_name='Customer',
            email='dashboard-customer@example.com',
            phone='+254712345680',
            membership_type='GOLD',
        )
        sale = Sale.objects.create(
            invoice_number='DASHBOARD-1',
            customer=customer,
            cashier=self.user,
            subtotal=Decimal('100.00'),
            tax_rate=Decimal('16.00'),
            payment_method='CASH',
            status='COMPLETED',
        )
        SaleItem.objects.create(
            sale=sale,
            product=product,
            quantity=1,
            unit_price=Decimal('100.00'),
            cost_price=Decimal('40.00'),
            total_price=Decimal('100.00'),
        )
        Expense.objects.create(
            category='RENT',
            description='Dashboard expense',
            amount=Decimal('15.00'),
            date=timezone.localdate(),
            payment_method='CASH',
            created_by=self.user,
        )

        response = self.client.get(reverse('analytics_dashboard'), secure=True)

        self.assertEqual(response.status_code, 200)
        charts = response.context['dashboard_charts']
        self.assertEqual(len(charts), 10)
        pnl_chart = charts[1]
        current_month = timezone.localdate().strftime('%b %Y')
        index = pnl_chart['labels'].index(current_month)
        self.assertEqual(pnl_chart['datasets'][0]['data'][index], 100.0)
        self.assertEqual(pnl_chart['datasets'][1]['data'][index], 40.0)
        self.assertEqual(pnl_chart['datasets'][2]['data'][index], 15.0)
        self.assertEqual(pnl_chart['datasets'][3]['data'][index], 45.0)
        self.assertEqual(charts[7]['datasets'][0]['data'], [1, 1, 1])
        self.assertEqual(response.context['low_stock_count'], 1)
        self.assertEqual(response.context['out_of_stock_count'], 1)
        self.assertContains(response, 'analytics-dashboard-chart-9')

    def test_unfold_admin_home_renders_all_dashboard_charts(self):
        admin_user = User.objects.create_superuser(
            username='dashboard-admin',
            email='dashboard-admin@example.com',
            password='test-password',
        )
        self.client.force_login(admin_user)

        response = self.client.get(reverse('admin:index'), secure=True)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['dashboard_charts']), 10)
        self.assertContains(response, 'admin-dashboard-chart-9')
        self.assertEqual(
            self.client.get(reverse('admin:auth_user_changelist'), secure=True).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(
                reverse('admin:auth_user_change', args=[admin_user.pk]),
                secure=True,
            ).status_code,
            200,
        )

    def test_financial_report_trend_uses_real_expense_data(self):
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
