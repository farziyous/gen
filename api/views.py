from django.db import transaction
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.http import HttpResponseRedirect
from django.db.models import Count, Max, Min
from rest_framework import filters, generics
from rest_framework import status as http_status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Product, Article, Cart, CartItem, Order, OrderItem, Tag, Size
from .serializers import (ProductSerializer, ArticleListSerializer, ArticleDetailSerializer,
    CartSerializer, AddToCartSerializer, UpdateQuantitySerializer,CartMergeSerializer, CheckoutSerializer, OrderSerializer,
    TagSerializer, SizeSerializer, FilterTagSerializer)
from .payments import PaymentError, request_payment, verify_payment
from .services import calculate_shipping_cost, mark_order_paid, normalize_text
import logging
from datetime import timedelta
from django.utils import timezone
from accounts.sms import send_sms
from .models import ContactMessage
from .serializers import ContactSerializer

logger = logging.getLogger(__name__)

MAX_CONTACT_SMS_PER_HOUR = 20


class ProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description', 'tags__name']
    ordering_fields = ['price', 'created_at', 'updated_at']

    def get_queryset(self):
        qs = Product.objects.filter(is_active=True).prefetch_related('tags', 'sizes')
        p = self.request.query_params

        tags = [t.strip() for t in p.get('tag', '').split(',') if t.strip()]
        sizes = [int(s) for s in p.get('size', '').split(',') if s.strip().isdigit()]
        if tags:
            qs = qs.filter(tags__slug__in=tags)
        if sizes:
            qs = qs.filter(sizes__id__in=sizes)
        if p.get('min_price', '').isdigit():
            qs = qs.filter(price__gte=int(p['min_price']))
        if p.get('max_price', '').isdigit():
            qs = qs.filter(price__lte=int(p['max_price']))
        if p.get('home') in ('1', 'true'):
            qs = qs.filter(is_on_main_page=True)
        return qs.distinct() if (tags or sizes) else qs


class ProductFiltersView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        prices = Product.objects.filter(is_active=True).aggregate(min=Min('price'), max=Max('price'))
        return Response({
            'tags': FilterTagSerializer(Tag.objects.filter(products__is_active=True).distinct(), many=True, context={'request': request}).data,
            'sizes': SizeSerializer(Size.objects.filter(products__is_active=True).distinct(), many=True).data,
            'price': prices,
        })


class ProductDetailView(generics.RetrieveAPIView):
    serializer_class = ProductSerializer
    queryset = Product.objects.filter(is_active=True).prefetch_related('tags', 'sizes')
    lookup_field = 'slug'


class RelatedProductsView(generics.ListAPIView):
    serializer_class = ProductSerializer
    pagination_class = None
    permission_classes = [AllowAny]
    authentication_classes = []

    def get_queryset(self):
        product = get_object_or_404(Product, slug=self.kwargs['slug'], is_active=True)
        tag_ids = list(product.tags.values_list('id', flat=True))
        if not tag_ids:
            return Product.objects.none()
        return (
            Product.objects
            .filter(is_active=True, tags__in=tag_ids)
            .exclude(pk=product.pk)
            .annotate(shared=Count('tags'))
            .order_by('-shared', '-updated_at')
            .prefetch_related('tags', 'sizes')[:12]
        )


class ProductsByIdsView(APIView):
    permission_classes = [AllowAny]

    def get(self, request):
        try:
            ids = [int(i) for i in request.query_params.get('ids', '').split(',') if i][:50]
        except ValueError:
            return Response(
                {'detail': 'ids must be a comma-separated list of numbers.'},
                status=400,
            )
        products = Product.objects.filter(pk__in=ids, is_active=True).prefetch_related('tags', 'sizes')
        data = ProductSerializer(products, many=True, context={'request': request}).data
        return Response(data)


class ArticleListView(generics.ListAPIView):
    serializer_class = ArticleListSerializer
    queryset = Article.objects.filter(status=Article.Status.PUBLISHED)
    filter_backends = [filters.SearchFilter]
    search_fields = ['title', 'excerpt']


class ArticleDetailView(generics.RetrieveAPIView):
    serializer_class = ArticleDetailSerializer
    queryset = Article.objects.filter(status=Article.Status.PUBLISHED)
    lookup_field = 'slug'


def get_cart(user):
    cart, _ = Cart.objects.get_or_create(user=user)
    return Cart.objects.prefetch_related(
    'items__product__tags', 'items__product__sizes', 'items__size').get(pk=cart.pk)


def cart_response(request, status=200):
    return Response(
        CartSerializer(get_cart(request.user), context={'request': request}).data,
        status=status,
    )


class CartView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return cart_response(request)

    def delete(self, request):
        CartItem.objects.filter(cart__user=request.user).delete()
        return cart_response(request)


class CartAddView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = AddToCartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        cart, _ = Cart.objects.get_or_create(user=request.user)
        item, created = CartItem.objects.get_or_create(
            cart=cart,
            product_id=serializer.validated_data['product_id'],
            size_id=serializer.validated_data['size_id'],
            defaults={'quantity': serializer.validated_data['quantity']},
        )
        if not created:
            new_qty = min(item.quantity + serializer.validated_data['quantity'], 100)
            CartItem.objects.filter(pk=item.pk).update(quantity=new_qty)
        return cart_response(request, status=201 if created else 200)


class CartItemView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, pk):
        item = get_object_or_404(CartItem, pk=pk, cart__user=request.user)
        serializer = UpdateQuantitySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item.quantity = serializer.validated_data['quantity']
        item.save(update_fields=['quantity'])
        return cart_response(request)

    def delete(self, request, pk):
        item = get_object_or_404(CartItem, pk=pk, cart__user=request.user)
        item.delete()
        return cart_response(request)


class CartMergeView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        serializer = CartMergeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        wanted = {}
        for entry in serializer.validated_data['items']:
            key = (entry['product_id'], entry.get('size_id'))
            wanted[key] = wanted.get(key, 0) + entry['quantity']

        products = {
            p.id: p for p in Product.objects
            .filter(pk__in={k[0] for k in wanted}, is_active=True)
            .prefetch_related('sizes')
        }
        cart, _ = Cart.objects.get_or_create(user=request.user)

        for (pid, size_id), qty in wanted.items():
            product = products.get(pid)
            if product is None:
                continue
            size_ids = {s.id for s in product.sizes.all()}
            if (size_ids and size_id not in size_ids) or (not size_ids and size_id is not None):
                continue
            item, created = CartItem.objects.get_or_create(
                cart=cart, product_id=pid, size_id=size_id,
                defaults={'quantity': min(qty, 100)},
            )
            if not created:
                CartItem.objects.filter(pk=item.pk).update(
                    quantity=min(item.quantity + qty, 100))
        return cart_response(request)
    

class CheckoutView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'checkout'

    @transaction.atomic
    def post(self, request):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cart = Cart.objects.filter(user=request.user).first()        
        items = list(
            cart.items.select_related('product', 'size').prefetch_related('product__sizes')
        ) if cart else []
        
        if not items:
            return Response({'detail': 'Your cart is empty.'}, status=400)

        def available(i):
            if not i.product.is_active:
                return False
            size_ids = {s.id for s in i.product.sizes.all()}
            return (i.size_id in size_ids) if size_ids else i.size_id is None

        inactive = [i.product.name for i in items if not available(i)]
        if inactive:
            return Response(
                {'detail': 'Some products are no longer available. Remove them from your cart.',
                 'products': inactive},
                status=400,
            )
            
        items_total = sum(i.quantity * i.product.price for i in items)
        data = serializer.validated_data
        order = Order.objects.create(
            user=request.user,
            shipping_cost=calculate_shipping_cost(items_total, data['province']),
            **data,
        )
        OrderItem.objects.bulk_create([
            OrderItem(
                order=order, product=i.product, product_name=i.product.name,
                size_name=i.size.name if i.size else '',
                quantity=i.quantity, unit_price=i.product.price,
            ) for i in items
        ])
        cart.items.all().delete()

        order_id = order.pk
        transaction.on_commit(lambda: notify_new_order(order_id), robust=True)
        
        order = Order.objects.prefetch_related('items').get(pk=order.pk)
        return Response(OrderSerializer(order).data, status=http_status.HTTP_201_CREATED)


class OrderListView(generics.ListAPIView):
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related('items')


class OrderDetailView(generics.RetrieveAPIView):
    serializer_class = OrderSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Order.objects.filter(user=self.request.user).prefetch_related('items')


class PayOrderView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'payment'

    def post(self, request, pk):
        order = get_object_or_404(Order, pk=pk, user=request.user)
        if order.status != Order.Status.PENDING:
            return Response({'detail': 'This order is not awaiting payment.'}, status=400)
        amount = order.total_price
        if amount * 10 < 10000:
            return Response({'detail': 'Amount is below the gateway minimum.'}, status=400)
        try:
            authority, url = request_payment(
                amount, f'Order #{order.pk}', settings.PAYMENT_CALLBACK_URL,
                mobile=request.user.phone,
            )
        except PaymentError:
            return Response({'detail': 'Payment gateway is unavailable. Try again later.'}, status=502)
        order.payment_authority = authority
        order.payable_amount = amount
        order.save(update_fields=['payment_authority', 'payable_amount', 'updated_at'])
        return Response({'payment_url': url})


class PaymentCallbackView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def _finish(self, order, result):
        order_id = order.pk if order else ''
        if settings.PAYMENT_RESULT_URL:
            return HttpResponseRedirect(
                f'{settings.PAYMENT_RESULT_URL}?order={order_id}&status={result}')
        return Response({'status': result, 'order': order_id})

    def get(self, request):
        authority = request.query_params.get('Authority', '')
        order = Order.objects.filter(payment_authority=authority).first() if authority else None
        if order is None or not order.payable_amount:
            return self._finish(None, 'invalid')
        if request.query_params.get('Status') != 'OK':
            return self._finish(order, 'failed')
        try:
            ok, ref_id = verify_payment(order.payable_amount, authority)
        except PaymentError:
            return self._finish(order, 'error')
        if not ok:
            return self._finish(order, 'failed')
        mark_order_paid(order.pk, ref_id)
        return self._finish(order, 'success')
    
    
class ShippingQuoteView(APIView):
    """Preview only. The real cost is calculated again when the order is created."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        province = normalize_text(request.query_params.get('province', ''))
        if not province:
            return Response({'detail': 'province is required.'}, status=400)
        items_total = get_cart(request.user).total_price
        shipping = calculate_shipping_cost(items_total, province)
        return Response({
            'items_total': items_total,
            'shipping_cost': shipping,
            'total_price': items_total + shipping,
        })
        
        
class ContactView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'contact'

    def post(self, request):
        serializer = ContactSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)

        if data.pop('website', ''):
            return Response({'detail': 'ok'}, status=201)

        msg = ContactMessage.objects.create(**data)

        recent = ContactMessage.objects.filter(
            sms_sent=True, created_at__gte=timezone.now() - timedelta(hours=1)).count()
        recipients = settings.CONTACT_NOTIFY_PHONES
        if recipients and recent < MAX_CONTACT_SMS_PER_HOUR:
            body = ' '.join(msg.message.split())      # one line, no extra spaces
            if len(body) > 100:
                body = body[:100] + '…'
            text = (f'پیام جدید از سایت\n{msg.name} ({msg.get_role_display()})\n'
                    f'{msg.phone}\n{body}')
            try:
                for phone in recipients:
                    send_sms(phone, text)
                msg.sms_sent = True
                msg.save(update_fields=['sms_sent'])
            except Exception:
                logger.exception('Contact SMS failed for message %s', msg.pk)

        return Response({'detail': 'ok'}, status=201)