from django.db import transaction
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.http import HttpResponseRedirect
from rest_framework import filters, generics
from rest_framework import status as http_status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import Product, Article, Cart, CartItem, Order, OrderItem
from .serializers import (ProductSerializer, ArticleListSerializer, ArticleDetailSerializer,
    CartSerializer, AddToCartSerializer, UpdateQuantitySerializer,CartMergeSerializer, CheckoutSerializer, OrderSerializer,)
from .services import calculate_shipping_cost, mark_order_paid
from .payments import PaymentError, request_payment, verify_payment
from .services import calculate_shipping_cost, mark_order_paid, normalize_text


class ProductListView(generics.ListAPIView):
    serializer_class = ProductSerializer
    queryset = Product.objects.filter(is_active=True)
    filter_backends = [filters.SearchFilter, filters.OrderingFilter]
    search_fields = ['name', 'description']
    ordering_fields = ['price', 'created_at', 'updated_at']


class ProductDetailView(generics.RetrieveAPIView):
    serializer_class = ProductSerializer
    queryset = Product.objects.filter(is_active=True)
    lookup_field = 'slug'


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
        products = Product.objects.filter(pk__in=ids, is_active=True)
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
    return Cart.objects.prefetch_related('items__product').get(pk=cart.pk)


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
            pid = entry['product_id']
            wanted[pid] = wanted.get(pid, 0) + entry['quantity']

        cart, _ = Cart.objects.get_or_create(user=request.user)
        active_ids = Product.objects.filter(
            pk__in=wanted.keys(), is_active=True
        ).values_list('pk', flat=True)

        for pid in active_ids:
            item, created = CartItem.objects.get_or_create(
                cart=cart, product_id=pid,
                defaults={'quantity': min(wanted[pid], 100)},
            )
            if not created:
                CartItem.objects.filter(pk=item.pk).update(
                    quantity=min(item.quantity + wanted[pid], 100)
                )
        return cart_response(request)
    

class CheckoutView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = 'checkout'

    @transaction.atomic
    def post(self, request):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        cart = Cart.objects.filter(user=request.user).first()
        items = list(cart.items.select_related('product')) if cart else []
        if not items:
            return Response({'detail': 'Your cart is empty.'}, status=400)

        inactive = [i.product.name for i in items if not i.product.is_active]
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
                quantity=i.quantity, unit_price=i.product.price,
            ) for i in items
        ])
        cart.items.all().delete()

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