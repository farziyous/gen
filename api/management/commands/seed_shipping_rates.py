from django.core.management.base import BaseCommand

from api.models import ShippingRate

PROVINCES = [
    'آذربایجان شرقی', 'آذربایجان غربی', 'اردبیل', 'اصفهان', 'البرز', 'ایلام', 'بوشهر',
    'تهران', 'چهارمحال و بختیاری', 'خراسان جنوبی', 'خراسان رضوی', 'خراسان شمالی',
    'خوزستان', 'زنجان', 'سمنان', 'سیستان و بلوچستان', 'فارس', 'قزوین', 'قم', 'کردستان',
    'کرمان', 'کرمانشاه', 'کهگیلویه و بویراحمد', 'گلستان', 'گیلان', 'لرستان', 'مازندران',
    'مرکزی', 'هرمزگان', 'همدان', 'یزد',
]


class Command(BaseCommand):
    help = 'Create a ShippingRate row for every province that has none. Existing rows are kept.'

    def add_arguments(self, parser):
        parser.add_argument('--cost', type=int, default=200000,
                            help='Starting cost (Toman) for new rows.')

    def handle(self, *args, **opts):
        created = 0
        for name in PROVINCES:
            _, was_created = ShippingRate.objects.get_or_create(
                province=name, defaults={'cost': opts['cost']})
            created += was_created
        self.stdout.write(f'{created} rows created, {len(PROVINCES) - created} already existed.')
