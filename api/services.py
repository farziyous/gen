from django.db import transaction
from django.utils import timezone
from .models import Order, ShippingRate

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
        return True