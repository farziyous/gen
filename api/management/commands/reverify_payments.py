from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from api.models import Order
from api.payments import PaymentError, verify_payment
from api.services import mark_order_paid


class Command(BaseCommand):
    help = 'Re-check pending orders that have a payment authority with the gateway.'

    def add_arguments(self, parser):
        parser.add_argument('--min-age', type=int, default=5,
                            help='Skip payments started less than this many minutes ago.')
        parser.add_argument('--max-age-hours', type=int, default=48,
                            help='Ignore payments started more than this many hours ago.')

    def handle(self, *args, **opts):
        now = timezone.now()
        orders = (
            Order.objects
            .filter(status=Order.Status.PENDING, payable_amount__isnull=False,
                    updated_at__lte=now - timedelta(minutes=opts['min_age']),
                    updated_at__gte=now - timedelta(hours=opts['max_age_hours']))
            .exclude(payment_authority='')
        )
        fixed = unpaid = errors = 0
        for order in orders:
            try:
                ok, ref_id = verify_payment(order.payable_amount, order.payment_authority)
            except PaymentError:
                errors += 1
                continue
            if ok and mark_order_paid(order.pk, ref_id):
                fixed += 1
                self.stdout.write(self.style.SUCCESS(f'Order #{order.pk} marked as paid.'))
            elif not ok:
                unpaid += 1
        self.stdout.write(f'Checked {fixed + unpaid + errors}: '
                          f'{fixed} fixed, {unpaid} not paid, {errors} gateway errors.')
