import logging

from django.db import transaction
from django.utils import timezone

from .email_service import send_sale_completion_emails
from .models import Product, Sale, StockReservation, StockTransaction

logger = logging.getLogger(__name__)


def cancel_pending_sale(sale):
    """Cancel an unpaid sale and restore stock once."""
    with transaction.atomic():
        sale_locked = Sale.objects.select_for_update().get(pk=sale.pk)
        if sale_locked.status != 'PENDING':
            return False

        reservations = list(
            StockReservation.objects.select_for_update().filter(sale=sale_locked)
        )
        if reservations:
            for reservation in reservations:
                reservation.release()
        else:
            for item in sale_locked.items.all():
                if not item.product_id:
                    continue

                product = Product.objects.select_for_update().get(pk=item.product_id)
                previous_quantity = product.quantity
                product.quantity += item.quantity
                product.save(update_fields=['quantity'])
                StockTransaction.objects.create(
                    product=product,
                    transaction_type='ADJUSTMENT',
                    quantity=item.quantity,
                    previous_quantity=previous_quantity,
                    new_quantity=product.quantity,
                    reference=sale_locked.invoice_number,
                    notes='Stock restored after payment cancellation.',
                    created_by=sale_locked.cashier,
                )

        sale_locked.status = 'CANCELLED'
        sale_locked.save(update_fields=['status', 'updated_at'])
        return True


def manually_complete_pending_sale(sale):
    """Complete a pending sale after an operator confirms payment was received."""
    with transaction.atomic():
        sale_locked = Sale.objects.select_for_update().get(pk=sale.pk)
        if sale_locked.status != 'PENDING':
            return False

        sale_locked.status = 'COMPLETED'
        sale_locked.amount_paid = sale_locked.total
        sale_locked.save(update_fields=['status', 'amount_paid', 'updated_at'])

        reservations = StockReservation.objects.select_for_update().filter(
            sale=sale_locked,
            status='ACTIVE',
        )
        for reservation in reservations:
            reservation.confirm()

        if sale_locked.customer:
            loyalty_points = int(sale_locked.total / 100)
            sale_locked.customer.loyalty_points += loyalty_points
            sale_locked.customer.total_spent += sale_locked.total
            sale_locked.customer.last_purchase = timezone.now()
            sale_locked.customer.save(update_fields=[
                'loyalty_points', 'total_spent', 'last_purchase',
            ])

        return True


def complete_mpesa_sale(sale, receipt_number, phone_number):
    """Complete an M-Pesa sale once the gateway confirms payment."""
    with transaction.atomic():
        sale_locked = Sale.objects.select_for_update().get(pk=sale.pk)
        if sale_locked.status != 'PENDING':
            return False

        sale_locked.status = 'COMPLETED'
        sale_locked.amount_paid = sale_locked.total
        sale_locked.mpesa_receipt = receipt_number or ''
        sale_locked.mpesa_phone = phone_number or sale_locked.mpesa_phone

        if sale_locked.customer:
            loyalty_points = int(sale_locked.total / 100)
            sale_locked.loyalty_points_earned = loyalty_points
            sale_locked.customer.loyalty_points += loyalty_points
            sale_locked.customer.total_spent += sale_locked.total
            sale_locked.customer.last_purchase = timezone.now()
            sale_locked.customer.save(update_fields=[
                'loyalty_points', 'total_spent', 'last_purchase',
            ])

        sale_locked.save(update_fields=[
            'status',
            'amount_paid',
            'mpesa_receipt',
            'mpesa_phone',
            'loyalty_points_earned',
            'updated_at',
        ])
        return True


def complete_paystack_sale(sale, verification_response):
    """Apply a verified Paystack payment exactly once, then notify by email."""
    if verification_response.get('status') != 'success':
        return False

    with transaction.atomic():
        sale_locked = type(sale).objects.select_for_update().get(pk=sale.pk)
        if sale_locked.status == 'CANCELLED':
            logger.error(
                'Paystack payment verified for cancelled sale %s',
                sale_locked.invoice_number,
            )
            return False
        already_completed = sale_locked.status == 'COMPLETED'

        if not already_completed:
            sale_locked.status = 'COMPLETED'
            sale_locked.amount_paid = sale_locked.total
            sale_locked.payment_method = 'PAYSTACK'

            if verification_response.get('authorization'):
                authorization = verification_response['authorization']
                sale_locked.paystack_authorization_code = authorization.get('authorization_code', '')
                sale_locked.card_last4 = authorization.get('last4', '')

            if sale_locked.customer:
                loyalty_points = int(sale_locked.total / 1000)
                sale_locked.loyalty_points_earned = loyalty_points
                sale_locked.customer.loyalty_points += loyalty_points
                sale_locked.customer.total_spent += sale_locked.total
                sale_locked.customer.last_purchase = timezone.now()
                sale_locked.customer.save(update_fields=[
                    'loyalty_points', 'total_spent', 'last_purchase'
                ])

            sale_locked.save()

            reservations = StockReservation.objects.select_for_update().filter(
                sale=sale_locked,
                status='ACTIVE',
            )
            for reservation in reservations:
                reservation.confirm()

    send_sale_completion_emails(sale_locked)
    logger.info('Paystack sale completed: %s', sale_locked.invoice_number)
    return True
