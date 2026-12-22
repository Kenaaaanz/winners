from datetime import date, datetime, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import TruncDay, TruncMonth
from django.utils import timezone

from core.models import Customer, Expense, Product, Sale, SaleItem


def _shift_month(value, months):
    month_index = value.year * 12 + value.month - 1 + months
    return date(month_index // 12, month_index % 12 + 1, 1)


def _month_key(value):
    if isinstance(value, datetime):
        value = value.date()
    return value.year, value.month


def build_dashboard_data():
    today = timezone.localdate()
    current_month = today.replace(day=1)
    first_month = _shift_month(current_month, -11)
    month_keys = [
        (month.year, month.month)
        for month in (_shift_month(first_month, offset) for offset in range(12))
    ]
    month_labels = [
        date(year, month, 1).strftime('%b %Y')
        for year, month in month_keys
    ]
    money_field = DecimalField(max_digits=20, decimal_places=2)

    completed_items = SaleItem.objects.filter(
        sale__status='COMPLETED',
        sale__created_at__date__range=(first_month, today),
    ).annotate(month=TruncMonth('sale__created_at'))
    monthly_items = completed_items.values('month').annotate(
        revenue=Sum('total_price'),
        cost=Sum(ExpressionWrapper(
            F('quantity') * F('cost_price'),
            output_field=money_field,
        )),
    )
    monthly_revenue_by_key = {key: Decimal('0') for key in month_keys}
    monthly_cost_by_key = {key: Decimal('0') for key in month_keys}
    for row in monthly_items:
        key = _month_key(row['month'])
        monthly_revenue_by_key[key] = row['revenue'] or Decimal('0')
        monthly_cost_by_key[key] = row['cost'] or Decimal('0')

    monthly_expenses = Expense.objects.filter(
        date__range=(first_month, today),
    ).annotate(month=TruncMonth('date')).values('month').annotate(
        total=Sum('amount'),
    )
    monthly_expenses_by_key = {key: Decimal('0') for key in month_keys}
    for row in monthly_expenses:
        monthly_expenses_by_key[_month_key(row['month'])] = row['total'] or Decimal('0')

    to_float = lambda value: float(value or Decimal('0'))
    monthly_revenue = [to_float(monthly_revenue_by_key[key]) for key in month_keys]
    monthly_cost = [to_float(monthly_cost_by_key[key]) for key in month_keys]
    monthly_gross_profit = [
        to_float(monthly_revenue_by_key[key] - monthly_cost_by_key[key])
        for key in month_keys
    ]
    monthly_expense_values = [
        to_float(monthly_expenses_by_key[key])
        for key in month_keys
    ]
    monthly_net_profit = [
        gross_profit - expenses
        for gross_profit, expenses in zip(monthly_gross_profit, monthly_expense_values)
    ]

    daily_start = today - timedelta(days=29)
    daily_sales = Sale.objects.filter(
        status='COMPLETED',
        created_at__date__range=(daily_start, today),
    ).annotate(day=TruncDay('created_at')).values('day').annotate(
        revenue=Sum('total'),
        transactions=Count('pk'),
    )
    daily_by_date = {}
    for row in daily_sales:
        bucket = row['day']
        if isinstance(bucket, datetime):
            bucket = bucket.date()
        daily_by_date[bucket] = row
    daily_dates = [daily_start + timedelta(days=offset) for offset in range(30)]

    month_sales = Sale.objects.filter(
        status='COMPLETED',
        created_at__date__gte=current_month,
        created_at__date__lte=today,
    )
    payment_rows = month_sales.values('payment_method').annotate(total=Sum('total')).order_by('-total')
    payment_names = dict(Sale.PAYMENT_METHODS)

    customer_growth_rows = Customer.objects.filter(
        date_joined__date__range=(first_month, today),
    ).annotate(month=TruncMonth('date_joined')).values('month').annotate(
        total=Count('pk'),
    )
    customer_growth_by_key = {key: 0 for key in month_keys}
    for row in customer_growth_rows:
        customer_growth_by_key[_month_key(row['month'])] = row['total']

    membership_rows = dict(
        Customer.objects.values('membership_type').annotate(total=Count('pk')).values_list(
            'membership_type', 'total',
        )
    )
    membership_labels = [label for _, label in Customer.MEMBERSHIP_TYPES]
    membership_values = [
        membership_rows.get(code, 0)
        for code, _ in Customer.MEMBERSHIP_TYPES
    ]

    top_customers = Customer.objects.annotate(
        completed_purchases=Count('sale', filter=Q(sale__status='COMPLETED')),
        completed_spend=Sum('sale__total', filter=Q(sale__status='COMPLETED')),
    ).filter(completed_purchases__gt=0).order_by('-completed_spend')[:10]

    active_products = Product.objects.filter(is_active=True)
    inventory_status = [
        active_products.filter(quantity=0).count(),
        active_products.filter(
            quantity__gt=0,
            quantity__lte=F('low_stock_threshold'),
        ).count(),
        active_products.filter(quantity__gt=F('low_stock_threshold')).count(),
    ]

    inventory_values = Product.objects.filter(is_active=True).values(
        'category__name',
    ).annotate(
        total=Sum(ExpressionWrapper(
            F('quantity') * F('cost_price'),
            output_field=money_field,
        )),
    ).order_by('-total')[:10]

    top_products = completed_items.values(
        'product_name',
    ).annotate(
        units=Sum('quantity'),
        revenue=Sum('total_price'),
    ).order_by('-units')[:10]

    charts = [
        {
            'title': 'Monthly Revenue & Gross Profit',
            'type': 'line',
            'format': 'currency',
            'labels': month_labels,
            'datasets': [
                {'label': 'Revenue', 'data': monthly_revenue, 'borderColor': '#8b1a2b', 'backgroundColor': 'rgba(139, 26, 43, 0.12)', 'fill': True, 'tension': 0.3},
                {'label': 'Gross profit', 'data': monthly_gross_profit, 'borderColor': '#2f7a4e', 'backgroundColor': 'rgba(47, 122, 78, 0.12)', 'fill': True, 'tension': 0.3},
            ],
        },
        {
            'title': 'Monthly Profit & Loss',
            'type': 'bar',
            'format': 'currency',
            'labels': month_labels,
            'datasets': [
                {'label': 'Revenue', 'data': monthly_revenue, 'backgroundColor': '#8b1a2b'},
                {'label': 'Cost of goods', 'data': monthly_cost, 'backgroundColor': '#d4af37'},
                {'label': 'Expenses', 'data': monthly_expense_values, 'backgroundColor': '#a8851f'},
                {'label': 'Net profit', 'data': monthly_net_profit, 'backgroundColor': '#2f7a4e'},
            ],
        },
        {
            'title': 'Daily Sales (Last 30 Days)',
            'type': 'line',
            'format': 'currency',
            'axis_mode': 'transactions',
            'labels': [day.strftime('%b %d') for day in daily_dates],
            'datasets': [
                {
                    'label': 'Revenue',
                    'data': [to_float(daily_by_date.get(day, {}).get('revenue')) for day in daily_dates],
                    'borderColor': '#8b1a2b',
                    'backgroundColor': 'rgba(139, 26, 43, 0.12)',
                    'fill': True,
                    'tension': 0.3,
                    'yAxisID': 'y',
                },
                {
                    'label': 'Completed sales',
                    'data': [daily_by_date.get(day, {}).get('transactions', 0) for day in daily_dates],
                    'borderColor': '#d4af37',
                    'backgroundColor': '#d4af37',
                    'type': 'bar',
                    'yAxisID': 'y1',
                },
            ],
        },
        {
            'title': 'Sales by Payment Method (This Month)',
            'type': 'doughnut',
            'format': 'currency',
            'labels': [payment_names.get(row['payment_method'], row['payment_method']) for row in payment_rows],
            'datasets': [{
                'label': 'Sales',
                'data': [to_float(row['total']) for row in payment_rows],
                'backgroundColor': ['#8b1a2b', '#d4af37', '#2f7a4e', '#4a3b3f', '#741423', '#a8851f', '#4a90a4'],
            }],
        },
        {
            'title': 'Customer Growth',
            'type': 'bar',
            'format': 'number',
            'labels': month_labels,
            'datasets': [{'label': 'New customers', 'data': [customer_growth_by_key[key] for key in month_keys], 'backgroundColor': '#d4af37'}],
        },
        {
            'title': 'Customer Membership Mix',
            'type': 'doughnut',
            'format': 'number',
            'labels': membership_labels,
            'datasets': [{
                'label': 'Customers',
                'data': membership_values,
                'backgroundColor': ['#8b1a2b', '#d4af37', '#2f7a4e', '#4a3b3f', '#a8851f'],
            }],
        },
        {
            'title': 'Top Customers by Spend',
            'type': 'bar',
            'format': 'currency',
            'labels': [customer.full_name for customer in top_customers],
            'datasets': [{
                'label': 'Completed sales',
                'data': [to_float(customer.completed_spend) for customer in top_customers],
                'backgroundColor': '#8b1a2b',
            }],
        },
        {
            'title': 'Inventory Stock Status',
            'type': 'doughnut',
            'format': 'number',
            'labels': ['Out of stock', 'Low stock', 'In stock'],
            'datasets': [{
                'label': 'Products',
                'data': inventory_status,
                'backgroundColor': ['#a5233a', '#d4af37', '#2f7a4e'],
            }],
        },
        {
            'title': 'Inventory Value by Category',
            'type': 'bar',
            'format': 'currency',
            'labels': [row['category__name'] or 'Uncategorized' for row in inventory_values],
            'datasets': [{
                'label': 'Stock value (cost)',
                'data': [to_float(row['total']) for row in inventory_values],
                'backgroundColor': '#d4af37',
            }],
        },
        {
            'title': 'Best-Selling Products',
            'type': 'bar',
            'format': 'number',
            'horizontal': True,
            'labels': [row['product_name'] for row in top_products],
            'datasets': [{
                'label': 'Units sold',
                'data': [row['units'] for row in top_products],
                'backgroundColor': '#2f7a4e',
            }],
        },
    ]

    month_key = (today.year, today.month)
    current_revenue = monthly_revenue_by_key[month_key]
    current_cost = monthly_cost_by_key[month_key]
    current_expenses = monthly_expenses_by_key[month_key]
    current_gross_profit = current_revenue - current_cost
    current_net_profit = current_gross_profit - current_expenses
    summary = {
        'monthly_revenue': to_float(current_revenue),
        'monthly_gross_profit': to_float(current_gross_profit),
        'monthly_expenses': to_float(current_expenses),
        'monthly_net_profit': to_float(current_net_profit),
        'active_products': active_products.count(),
        'total_customers': Customer.objects.count(),
    }

    return {
        'dashboard_charts': charts,
        'dashboard_summary': summary,
        'month_profit': current_gross_profit,
        'profit_margin': (
            float(current_gross_profit / current_revenue * 100)
            if current_revenue else 0
        ),
    }


def admin_dashboard_callback(request, context):
    context.update(build_dashboard_data())
    return context
