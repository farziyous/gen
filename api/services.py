from django.db import transaction
from django.utils import timezone
from .models import Order, ShippingRate
import logging
from django.conf import settings
from accounts.sms import send_sms

logger = logging.getLogger(__name__)
FREE_SHIPPING_THRESHOLD = None
DEFAULT_SHIPPING_COST = 200_000


def normalize_text(value):
    return (value or '').replace('ي', 'ی').replace('ك', 'ک').strip()

def calculate_shipping_cost(items_total, province):
    if FREE_SHIPPING_THRESHOLD is not None and items_total >= FREE_SHIPPING_THRESHOLD:
        return 0
    rate = ShippingRate.objects.filter(province=normalize_text(province)).first()
    return rate.cost if rate else DEFAULT_SHIPPING_COST

def mark_order_paid(order_id, ref_id):
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if order.status != Order.Status.PENDING:
            return False
        order.status = Order.Status.PAID
        order.payment_ref_id = ref_id
        order.paid_at = timezone.now()
        order.save(update_fields=['status', 'payment_ref_id', 'paid_at', 'updated_at'])
        transaction.on_commit(lambda: notify_paid_order(order_id), robust=True)
        return True
    

def notify_paid_order(order_id):
    recipients = settings.CONTACT_NOTIFY_PHONES
    if not recipients:
        return
    try:
        order = Order.objects.prefetch_related('items').get(pk=order_id)
        items = list(order.items.all())

        lines = []
        for i in items[:3]:
            size = f' ({i.size_name})' if i.size_name else ''
            lines.append(f'{i.quantity}× {i.product_name[:25]}{size}')
        if len(items) > 3:
            lines.append(f'و {len(items) - 3} مورد دیگر')

        text = (
            f'سفارش پرداخت‌شده #{order.pk}\n'
            f'{order.receiver_name} - {order.receiver_phone}\n'
            f'{order.province}، {order.city}\n'
            + '\n'.join(lines) + '\n'
            f'مبلغ: {order.total_price:,} تومان (ارسال: {order.shipping_cost:,})\n'
            f'کد پیگیری: {order.payment_ref_id}'
        )
        for phone in recipients:
            send_sms(phone, text)
    except Exception:
        logger.exception('Paid-order SMS failed for order %s', order_id)