from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.http import HttpResponse, JsonResponse
from django.db.models import (
    Sum, Count, Avg, Max, F, Q, ExpressionWrapper, DecimalField,
    Case, When, Value, IntegerField
)
from django.db.models.functions import TruncDay, TruncMonth, TruncYear, ExtractHour
from django.core.paginator import Paginator
from django.views.decorators.cache import never_cache
from django.utils import timezone
from datetime import datetime, timedelta, date
import json
from decimal import Decimal
import pandas as pd
import plotly.express as px
import plotly.io as pio
from django.db.models.functions import TruncDay, TruncMonth, TruncYear, TruncWeek
from django.db.models import ExpressionWrapper, DecimalField

from core.models import (
    Sale, SaleItem, Product, Customer, Expense, StockTransaction,
    PurchaseOrder
)
from core.forms import DateRangeForm
from core.reports import (
    generate_sales_report_pdf, generate_financial_report_pdf,
    generate_customer_report_pdf, generate_inventory_report_pdf
)
from core.permissions import require_role, require_permission
from .dashboard_data import build_dashboard_data

@require_role('ADMIN', 'MANAGER', 'ANALYST')
@login_required
@never_cache
def analytics_dashboard(request):
    """Main analytics dashboard with charts"""
    # Date ranges
    today = timezone.localdate()
    week_ago = today - timedelta(days=7)
    month_ago = today.replace(day=1)
    
    # Sales metrics
    sales_today = Sale.objects.filter(
    created_at__date=today,
    status='COMPLETED'
    ).aggregate(
        total=Sum('total'),
        count=Count('id')
    )

    # Calculate average manually
    total = sales_today['total'] or 0
    count = sales_today['count'] or 0
    sales_today['avg'] = total / count if count > 0 else 0
    
    sales_week = Sale.objects.filter(
        created_at__date__gte=week_ago,
        status='COMPLETED'
    ).aggregate(total=Sum('total'), count=Count('id'))
    
    sales_month = Sale.objects.filter(
        created_at__date__gte=month_ago,
        status='COMPLETED'
    ).aggregate(total=Sum('total'), count=Count('id'))
    
    # E-Commerce specific metrics
    ecommerce_sales_today = Sale.objects.filter(
        created_at__date=today,
        status='COMPLETED',
        payment_method='PAYSTACK',
        cashier__isnull=True
    ).aggregate(total=Sum('total'), count=Count('id'))
    
    ecommerce_sales_month = Sale.objects.filter(
        created_at__date__gte=month_ago,
        status='COMPLETED',
        payment_method='PAYSTACK',
        cashier__isnull=True
    ).aggregate(total=Sum('total'), count=Count('id'))
    
    # Customer metrics
    total_customers = Customer.objects.count()
    new_customers_week = Customer.objects.filter(
        date_joined__date__gte=week_ago
    ).count()
    
    # Inventory metrics
    total_products = Product.objects.filter(is_active=True).count()
    low_stock_count = Product.objects.filter(
        quantity__gt=0,
        quantity__lte=F('low_stock_threshold'),
        is_active=True
    ).count()
    out_of_stock_count = Product.objects.filter(quantity=0, is_active=True).count()
    
    dashboard_data = build_dashboard_data()
    monthly_chart = dashboard_data['dashboard_charts'][0]
    monthly_labels = monthly_chart['labels']
    monthly_revenue = monthly_chart['datasets'][0]['data']
    monthly_profit = monthly_chart['datasets'][1]['data']
    
    # Top products by revenue
    top_products = Product.objects.annotate(
        total_revenue=Sum(
            'saleitem__total_price',
            filter=Q(saleitem__sale__status='COMPLETED'),
        ),
        total_quantity=Sum(
            'saleitem__quantity',
            filter=Q(saleitem__sale__status='COMPLETED'),
        ),
        total_cost=Sum(
            ExpressionWrapper(
                F('saleitem__quantity') * F('saleitem__cost_price'),
                output_field=DecimalField(),
            ),
            filter=Q(saleitem__sale__status='COMPLETED'),
        ),
    ).filter(
        total_revenue__isnull=False
    ).order_by('-total_quantity')[:10]
    for product in top_products:
        product.total_sold = product.total_quantity or 0
        product.profit = (product.total_revenue or Decimal('0')) - (product.total_cost or Decimal('0'))
    
    # Top customers
    top_customers = Customer.objects.annotate(
        num_purchases=Count('sale', filter=Q(sale__status='COMPLETED')),
        last_purchase_date=Max('sale__created_at', filter=Q(sale__status='COMPLETED')),
        completed_spend=Sum('sale__total', filter=Q(sale__status='COMPLETED')),
        avg_purchase=Avg('sale__total', filter=Q(sale__status='COMPLETED')),
    ).filter(
        num_purchases__gt=0
    ).order_by('-completed_spend')[:10]
    
    # Payment method distribution
    payment_distribution = Sale.objects.filter(
        created_at__date__gte=month_ago,
        status='COMPLETED'
    ).values('payment_method').annotate(
        total=Sum('total'),
        count=Count('id')
    ).order_by('-total')

    # Payment distribution data
    payment_distribution_list = list(payment_distribution)
    payment_labels = []
    payment_data = []
    
    for item in payment_distribution_list:
        payment_labels.append(item['payment_method'])
        payment_data.append(float(item['total'] or 0))
    
    # E-Commerce conversion metrics
    ecommerce_pending = Sale.objects.filter(
        status='PENDING',
        payment_method='PAYSTACK',
        cashier__isnull=True,
        created_at__date__gte=week_ago
    ).count()
    
    context = {
        'sales_today': sales_today,
        'sales_week': sales_week,
        'sales_month': sales_month,
        'total_customers': total_customers,
        'new_customers_week': new_customers_week,
        'total_products': total_products,
        'low_stock_count': low_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'month_profit': dashboard_data['month_profit'],
        'monthly_trend': monthly_chart,
        'monthly_labels': monthly_labels,
        'monthly_revenue': monthly_revenue,
        'monthly_profit': monthly_profit,
        'top_products': top_products,
        'top_customers': top_customers,
        'payment_distribution': payment_distribution,
        'payment_labels': payment_labels,
        'payment_data': payment_data,
        # E-Commerce metrics
        'ecommerce_sales_today': ecommerce_sales_today,
        'ecommerce_sales_month': ecommerce_sales_month,
        'ecommerce_pending': ecommerce_pending,
    }
    context.update(dashboard_data)
    
    return render(request, 'analytics/dashboard.html', context)

@require_role('ADMIN', 'MANAGER', 'ANALYST')
@login_required
def sales_report(request):
    """Detailed sales report"""
    form = DateRangeForm(request.GET or None)
    
    # Default date range: current month
    today = timezone.now().date()
    start_date = request.GET.get('start_date') or today.replace(day=1)
    end_date = request.GET.get('end_date') or today
    
    if isinstance(start_date, str):
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    if isinstance(end_date, str):
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Get sales data
    sales = Sale.objects.filter(
        created_at__date__range=[start_date, end_date],
        status='COMPLETED'
    ).order_by('-created_at')
    
    # Calculate totals
    summary = sales.aggregate(
        total_sales=Sum('total'),
        total_transactions=Count('id'),
        avg_sale=Avg('total'),
        total_discount=Sum('discount_amount'),
        total_tax=Sum('tax_amount')
    )
    
    # Daily breakdown
    daily_sales = list(sales.annotate(
        day=TruncDay('created_at')
    ).values('day').annotate(
        daily_total=Sum('total'),
        daily_count=Count('id')
    ).order_by('day'))
    
    # Payment method breakdown
    payment_breakdown = list(sales.values('payment_method').annotate(
        total=Sum('total'),
        count=Count('id')
    ).order_by('-total'))
    
    # Top selling products
    top_products = SaleItem.objects.filter(
        sale__created_at__date__range=[start_date, end_date],
        sale__status='COMPLETED'
    ).values(
        'product__name', 'product__sku'
    ).annotate(
        total_quantity=Sum('quantity'),
        total_revenue=Sum(ExpressionWrapper(F('quantity') * F('unit_price'), output_field=DecimalField())),
        total_profit=Sum(ExpressionWrapper((F('unit_price') - F('cost_price')) * F('quantity'), output_field=DecimalField()))
    ).order_by('-total_quantity')[:20]
    
    context = {
        'form': form,
        'sales': sales,
        'summary': summary,
        'daily_sales': daily_sales,
        'daily_chart_labels': [row['day'].strftime('%b %d') for row in daily_sales],
        'daily_chart_revenue': [float(row['daily_total'] or 0) for row in daily_sales],
        'daily_chart_counts': [row['daily_count'] for row in daily_sales],
        'payment_breakdown': payment_breakdown,
        'payment_chart_labels': [row['payment_method'] for row in payment_breakdown],
        'payment_chart_values': [float(row['total'] or 0) for row in payment_breakdown],
        'top_products': top_products,
        'start_date': start_date,
        'end_date': end_date,
        'max_total_quantity': max([p['total_quantity'] for p in top_products], default=0),
    }
    
    return render(request, 'analytics/sales_report.html', context)

@require_role('ADMIN', 'MANAGER', 'ANALYST')
@login_required
def product_performance(request):
    """Product performance analysis"""
    products = Product.objects.annotate(
        total_sold=Sum('saleitem__quantity'),
        total_revenue=Sum(ExpressionWrapper(F('saleitem__quantity') * F('saleitem__unit_price'), output_field=DecimalField())),
        total_cost=Sum(ExpressionWrapper(F('saleitem__quantity') * F('cost_price'), output_field=DecimalField())),
        profit=Sum(ExpressionWrapper((F('saleitem__unit_price') - F('cost_price')) * F('saleitem__quantity'), output_field=DecimalField()))
    ).filter(total_sold__isnull=False).order_by('-total_revenue')
    
    # Create result list with calculated metrics
    result_products = []
    for product in products:
        # Create a simple object to hold product data and calculated metrics
        class ProductStats:
            pass
        
        product_stats = ProductStats()
        # Copy product attributes
        for attr in ['id', 'name', 'sku', 'cost_price', 'selling_price', 'quantity', 'low_stock_threshold']:
            setattr(product_stats, attr, getattr(product, attr))
        
        # Copy annotated fields
        for attr in ['total_sold', 'total_revenue', 'total_cost', 'profit']:
            setattr(product_stats, attr, getattr(product, attr))
        
        # Calculate additional metrics
        if product.total_sold and product.total_sold > 0:
            product_stats.avg_selling_price = product.total_revenue / product.total_sold
            product_stats.calc_profit_margin = (product.profit / product.total_revenue * 100) if product.total_revenue > 0 else 0
            product_stats.turnover_rate = product.total_sold / product.quantity if product.quantity > 0 else 0
        else:
            product_stats.avg_selling_price = 0
            product_stats.calc_profit_margin = 0
            product_stats.turnover_rate = 0
        
        product_stats.product_obj = product
        result_products.append(product_stats)
    
    # Filter by performance
    performance_filter = request.GET.get('performance')
    if performance_filter == 'high_profit':
        result_products = [p for p in result_products if p.calc_profit_margin > 50]
    elif performance_filter == 'low_profit':
        result_products = [p for p in result_products if p.calc_profit_margin < 20]
    elif performance_filter == 'high_turnover':
        result_products = [p for p in result_products if p.turnover_rate > 2]
    elif performance_filter == 'low_turnover':
        result_products = [p for p in result_products if p.turnover_rate < 0.5]
    
    context = {
        'products': result_products,
        'total_count': len(result_products),
        'total_revenue': sum(p.total_revenue for p in result_products if p.total_revenue),
        'total_profit': sum(p.profit for p in result_products if p.profit),
    }
    
    return render(request, 'analytics/product_performance.html', context)

@require_role('ADMIN', 'MANAGER', 'ANALYST')
@login_required
def customer_insights(request):
    """Customer analytics and insights"""
    # RFM Analysis
    today = timezone.now().date()
    
    customers = Customer.objects.annotate(
        recency=ExpressionWrapper(
            Value(today) - TruncDay(Max('sale__created_at')),
            output_field=IntegerField()
        ),
        frequency=Count('sale'),
        monetary=Sum('sale__total')
    ).filter(frequency__gt=0).order_by('-monetary')
    
    # Calculate RFM scores
    for customer in customers:
        # Recency score (1-5, 5 is most recent)
        if customer.recency <= 30:  # Last 30 days
            customer.recency_score = 5
        elif customer.recency <= 60:  # 31-60 days
            customer.recency_score = 4
        elif customer.recency <= 90:  # 61-90 days
            customer.recency_score = 3
        elif customer.recency <= 180:  # 91-180 days
            customer.recency_score = 2
        else:  # More than 180 days
            customer.recency_score = 1
        
        # Frequency score (1-5, 5 is most frequent)
        if customer.frequency >= 20:
            customer.frequency_score = 5
        elif customer.frequency >= 10:
            customer.frequency_score = 4
        elif customer.frequency >= 5:
            customer.frequency_score = 3
        elif customer.frequency >= 2:
            customer.frequency_score = 2
        else:
            customer.frequency_score = 1
        
        # Monetary score (1-5, 5 is highest spending)
        if customer.monetary >= 50000:
            customer.monetary_score = 5
        elif customer.monetary >= 20000:
            customer.monetary_score = 4
        elif customer.monetary >= 10000:
            customer.monetary_score = 3
        elif customer.monetary >= 5000:
            customer.monetary_score = 2
        else:
            customer.monetary_score = 1
        
        # Overall RFM score
        customer.rfm_score = customer.recency_score + customer.frequency_score + customer.monetary_score
        customer.rfm_segment = (
            f"{customer.recency_score}{customer.frequency_score}{customer.monetary_score}"
        )
    
    # Customer segmentation
    segments = {
        'Champions': [c for c in customers if c.rfm_score >= 13],
        'Loyal Customers': [c for c in customers if 10 <= c.rfm_score <= 12],
        'Potential Loyalists': [c for c in customers if 7 <= c.rfm_score <= 9],
        'Recent Customers': [c for c in customers if c.recency_score >= 4],
        'At Risk': [c for c in customers if c.recency_score <= 2 and c.frequency_score >= 3],
        'Lost Customers': [c for c in customers if c.recency_score == 1],
    }
    
    context = {
        'customers': customers,
        'segments': segments,
        'total_customers': customers.count(),
        'avg_rfm_score': sum(c.rfm_score for c in customers) / len(customers) if customers else 0,
    }
    
    return render(request, 'analytics/customer_insights.html', context)

@require_role('ADMIN', 'MANAGER', 'ANALYST')
@login_required
def financial_report(request):
    """Financial performance report"""
    form = DateRangeForm(request.GET or None)
    
    # Default date range: current month
    today = timezone.now().date()
    start_date = request.GET.get('start_date') or today.replace(day=1)
    end_date = request.GET.get('end_date') or today
    
    if isinstance(start_date, str):
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    if isinstance(end_date, str):
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Sales revenue
    sales = Sale.objects.filter(
        created_at__date__range=[start_date, end_date],
        status='COMPLETED'
    )
    
    total_revenue = sales.aggregate(total=Sum('total'))['total'] or 0
    total_profit = sum(sale.profit for sale in sales)
    
    # Expenses
    expenses = Expense.objects.filter(
        date__range=[start_date, end_date]
    )
    total_expenses = expenses.aggregate(total=Sum('amount'))['total'] or 0
    
    # Cost of Goods Sold (COGS)
    cogs = SaleItem.objects.filter(
        sale__created_at__date__range=[start_date, end_date],
        sale__status='COMPLETED'
    ).aggregate(
        total=Sum(ExpressionWrapper(F('quantity') * F('cost_price'), output_field=DecimalField()))
    )['total'] or 0
    
    # Gross profit
    gross_profit = total_revenue - cogs
    
    # Net profit
    net_profit = gross_profit - total_expenses
    
    # Expense breakdown
    expense_breakdown = list(expenses.values('category').annotate(
        total=Sum('amount')
    ).order_by('-total'))
    for expense in expense_breakdown:
        expense['percentage'] = (
            expense['total'] / total_expenses * 100 if total_expenses else 0
        )
    
    # Profit margin
    profit_margin = (net_profit / total_revenue * 100) if total_revenue > 0 else 0
    gross_profit_margin = (gross_profit / total_revenue * 100) if total_revenue > 0 else 0
    expense_ratio = (total_expenses / total_revenue * 100) if total_revenue > 0 else 0

    weekly_revenue = {
        row['week'].date() if isinstance(row['week'], datetime) else row['week']: row['revenue'] or 0
        for row in sales.annotate(week=TruncWeek('created_at')).values('week').annotate(
            revenue=Sum('total')
        )
    }
    weekly_cogs = {
        row['week'].date() if isinstance(row['week'], datetime) else row['week']: row['total'] or 0
        for row in SaleItem.objects.filter(
            sale__created_at__date__range=[start_date, end_date],
            sale__status='COMPLETED'
        ).annotate(week=TruncWeek('sale__created_at')).values('week').annotate(
            total=Sum(ExpressionWrapper(F('quantity') * F('cost_price'), output_field=DecimalField()))
        )
    }
    weekly_expenses = {
        row['week'].date() if isinstance(row['week'], datetime) else row['week']: row['total'] or 0
        for row in expenses.annotate(week=TruncWeek('date')).values('week').annotate(
            total=Sum('amount')
        )
    }
    trend_weeks = sorted(set(weekly_revenue) | set(weekly_cogs) | set(weekly_expenses))
    trend_labels = [week.strftime('%b %d') for week in trend_weeks]
    trend_revenue = [float(weekly_revenue.get(week, 0)) for week in trend_weeks]
    trend_net_profit = [
        float(
            weekly_revenue.get(week, 0)
            - weekly_cogs.get(week, 0)
            - weekly_expenses.get(week, 0)
        )
        for week in trend_weeks
    ]
    
    context = {
        'form': form,
        'start_date': start_date,
        'end_date': end_date,
        'total_revenue': total_revenue,
        'total_profit': total_profit,
        'total_expenses': total_expenses,
        'cogs': cogs,
        'gross_profit': gross_profit,
        'net_profit': net_profit,
        'expense_breakdown': expense_breakdown,
        'profit_margin': profit_margin,
        'gross_profit_margin': gross_profit_margin,
        'expense_ratio': expense_ratio,
        'trend_labels': trend_labels,
        'trend_revenue': trend_revenue,
        'trend_net_profit': trend_net_profit,
        'sales_count': sales.count(),
        'expenses_count': expenses.count(),
    }
    
    return render(request, 'analytics/financial_report.html', context)

@require_role('ADMIN', 'MANAGER', 'ANALYST')
@login_required
def inventory_report(request):
    """Inventory analysis report"""
    today = timezone.localdate()
    ninety_days_ago = timezone.now() - timedelta(days=90)
    thirty_days_from_now = today + timedelta(days=30)
    products = list(Product.objects.filter(is_active=True).select_related('category').annotate(
        last_sale_date=Max(
            'saleitem__sale__created_at',
            filter=Q(saleitem__sale__status='COMPLETED')
        ),
        total_sold=Sum(
            'saleitem__quantity',
            filter=Q(saleitem__sale__status='COMPLETED')
        ),
    ))

    total_valuation = sum((product.total_value for product in products), Decimal('0'))
    total_sales_value = sum((product.total_sales_value for product in products), Decimal('0'))
    total_units = sum(product.quantity for product in products)
    total_products = len(products)
    low_stock = [product for product in products if product.is_low_stock]
    out_of_stock = [product for product in products if product.quantity == 0]
    healthy_stock = [
        product for product in products
        if product.quantity > product.low_stock_threshold
    ]
    overstock = [
        product for product in products
        if product.quantity > product.reorder_quantity and not product.is_low_stock
    ]

    category_analysis = {}
    for product in products:
        category_name = product.category.name if product.category else 'Uncategorized'
        category = category_analysis.setdefault(category_name, {
            'product_count': 0,
            'total_quantity': 0,
            'total_value': Decimal('0'),
            'total_sales_value': Decimal('0'),
        })
        category['product_count'] += 1
        category['total_quantity'] += product.quantity
        category['total_value'] += product.total_value
        category['total_sales_value'] += product.total_sales_value

    abc_summary = {
        label: {
            'count': 0,
            'total_value': Decimal('0'),
            'percentage_of_products': 0,
            'percentage_of_value': 0,
        }
        for label in ('A', 'B', 'C')
    }
    cumulative_value = Decimal('0')
    for product in sorted(products, key=lambda item: item.total_value, reverse=True):
        cumulative_value += product.total_value
        cumulative_percentage = (
            cumulative_value / total_valuation * 100 if total_valuation else 0
        )
        classification = 'A' if cumulative_percentage <= 80 else (
            'B' if cumulative_percentage <= 95 else 'C'
        )
        abc_summary[classification]['count'] += 1
        abc_summary[classification]['total_value'] += product.total_value
    for summary in abc_summary.values():
        summary['percentage_of_products'] = (
            summary['count'] / total_products * 100 if total_products else 0
        )
        summary['percentage_of_value'] = (
            summary['total_value'] / total_valuation * 100 if total_valuation else 0
        )

    expiring_soon = [
        product for product in products
        if product.expiry_date and today <= product.expiry_date <= thirty_days_from_now
    ]
    total_expiring_soon_value = Decimal('0')
    for product in expiring_soon:
        product.days_until_expiry = (product.expiry_date - today).days
        product.stock_value = product.total_value
        total_expiring_soon_value += product.total_value

    slow_moving = []
    fast_moving = []
    for product in products:
        product.stock_value = product.total_value
        product.turnover_rate = (
            (product.total_sold or 0) / product.quantity if product.quantity > 0 else 0
        )
        if product.last_sale_date is None or product.last_sale_date < ninety_days_ago:
            slow_moving.append(product)
        if product.turnover_rate > 1:
            fast_moving.append(product)
    slow_moving.sort(
        key=lambda product: (product.last_sale_date is not None, product.last_sale_date)
    )
    fast_moving.sort(key=lambda product: product.turnover_rate, reverse=True)
    
    context = {
        'total_valuation': total_valuation,
        'total_sales_value': total_sales_value,
        'total_units': total_units,
        'total_products': total_products,
        'low_stock_count': len(low_stock),
        'out_of_stock_count': len(out_of_stock),
        'healthy_stock_count': len(healthy_stock),
        'overstock_count': len(overstock),
        'expiring_soon_count': len(expiring_soon),
        'total_expiring_soon_value': total_expiring_soon_value,
        'slow_moving_count': len(slow_moving),
        'low_stock_products': low_stock,
        'out_of_stock_products': out_of_stock,
        'expiring_soon_products': expiring_soon,
        'slow_moving_products': slow_moving[:20],
        'fast_moving_products': fast_moving[:20],
        'category_analysis': category_analysis,
        'abc_summary': abc_summary,
    }
    
    return render(request, 'analytics/inventory_report.html', context)

@login_required
def custom_report(request):
    """Custom report generator"""
    form = DateRangeForm(request.GET or None)
    
    report_type = request.GET.get('report_type', 'sales')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    context = {
        'form': form,
        'report_type': report_type,
        'start_date': start_date,
        'end_date': end_date,
        'report_types': [
            ('sales', 'Sales Report'),
            ('products', 'Product Performance'),
            ('customers', 'Customer Analysis'),
            ('inventory', 'Inventory Report'),
            ('financial', 'Financial Report'),
        ]
    }
    
    if start_date and end_date:
        # Generate report based on type
        if report_type == 'sales':
            return sales_report(request)
        elif report_type == 'products':
            return product_performance(request)
        elif report_type == 'customers':
            return customer_insights(request)
        elif report_type == 'inventory':
            return inventory_report(request)
        elif report_type == 'financial':
            return financial_report(request)
    
    return render(request, 'analytics/custom_report.html', context)

@login_required
def export_report_pdf(request):
    """Export report as PDF"""
    report_type = request.GET.get('report_type')
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    if not all([report_type, start_date, end_date]):
        return HttpResponse('Missing parameters', status=400)
    
    if report_type == 'sales':
        pdf = generate_sales_report_pdf(start_date, end_date)
        filename = f'sales_report_{start_date}_to_{end_date}.pdf'
    elif report_type == 'inventory':
        pdf = generate_inventory_report_pdf()
        filename = f'inventory_report_{date.today()}.pdf'
    elif report_type == 'financial':
        pdf = generate_financial_report_pdf(start_date, end_date)
        filename = f'financial_report_{start_date}_to_{end_date}.pdf'
    elif report_type == 'customers':
        pdf = generate_customer_report_pdf()
        filename = f'customer_report_{date.today()}.pdf'
    else:
        return HttpResponse('Invalid report type', status=400)
    
    response = HttpResponse(pdf, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response

@login_required
def sales_chart_data(request):
    """Return sales chart data as JSON"""
    period = request.GET.get('period', 'week')
    
    today = timezone.now().date()
    
    if period == 'week':
        start_date = today - timedelta(days=7)
        sales_data = Sale.objects.filter(
            created_at__date__range=[start_date, today],
            status='COMPLETED'
        ).annotate(
            day=TruncDay('created_at')
        ).values('day').annotate(
            total=Sum('total')
        ).order_by('day')
        
        data = {
            'labels': [d['day'].strftime('%a') for d in sales_data],
            'datasets': [{
                'label': 'Daily Sales',
                'data': [float(d['total']) for d in sales_data],
                'backgroundColor': 'rgba(54, 162, 235, 0.5)',
                'borderColor': 'rgba(54, 162, 235, 1)',
            }]
        }
        
    elif period == 'month':
        start_date = today - timedelta(days=30)
        sales_data = Sale.objects.filter(
            created_at__date__range=[start_date, today],
            status='COMPLETED'
        ).annotate(
            week=TruncWeek('created_at')
        ).values('week').annotate(
            total=Sum('total')
        ).order_by('week')
        
        data = {
            'labels': [f"Week {d['week'].isocalendar()[1]}" for d in sales_data],
            'datasets': [{
                'label': 'Weekly Sales',
                'data': [float(d['total']) for d in sales_data],
                'backgroundColor': 'rgba(255, 99, 132, 0.5)',
                'borderColor': 'rgba(255, 99, 132, 1)',
            }]
        }
    
    return JsonResponse(data)