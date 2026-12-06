from rest_framework import serializers
from accounts.serializers import PhoneField
from .models import Product, Article, Cart, CartItem, Order, OrderItem
from .services import normalize_text

class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ('id', 'name', 'slug', 'description', 'price', 'image', 'created_at', 'updated_at')


class ArticleListSerializer(serializers.ModelSerializer):
    class Meta:
        model = Article
        fields = ('id', 'title', 'slug', 'cover_image', 'excerpt', 'published_at')


class ArticleDetailSerializer(serializers.ModelSerializer):
    class Meta:
        model = Article
        fields = ('id', 'title', 'slug', 'cover_image', 'excerpt', 'content', 'published_at', 'updated_at') 


class CartItemSerializer(serializers.ModelSerializer):
    product = ProductSerializer(read_only=True)
    total_price = serializers.IntegerField(read_only=True)

    class Meta:
        model = CartItem
        fields = ('id', 'product', 'quantity', 'total_price')
        read_only_fields = fields


class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total_price = serializers.IntegerField(read_only=True)
    total_items = serializers.IntegerField(read_only=True)

    class Meta:
        model = Cart
        fields = ('id', 'items', 'total_items', 'total_price')
        read_only_fields = fields


class AddToCartSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, max_value=100, default=1)

    def validate_product_id(self, value):
        if not Product.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError('Product not found.')
        return value


class UpdateQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=100)
    

class CartMergeItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    quantity = serializers.IntegerField(min_value=1, max_value=100)


class CartMergeSerializer(serializers.Serializer):
    items = CartMergeItemSerializer(many=True, max_length=50)


class CheckoutSerializer(serializers.Serializer):
    receiver_name = serializers.CharField(max_length=200)
    receiver_phone = PhoneField()
    province = serializers.CharField(max_length=100)
    city = serializers.CharField(max_length=100)
    address = serializers.CharField()
    postal_code = serializers.RegexField(r'^\d{10}$', error_messages={
        'invalid': 'Postal code must be exactly 10 digits.'})

    def validate_province(self, value):
        return normalize_text(value)

    def validate_city(self, value):
        return normalize_text(value)


class OrderItemSerializer(serializers.ModelSerializer):
    total_price = serializers.IntegerField(read_only=True)

    class Meta:
        model = OrderItem
        fields = ('id', 'product', 'product_name', 'quantity', 'unit_price', 'total_price')
        read_only_fields = fields


class OrderSerializer(serializers.ModelSerializer):
    items = OrderItemSerializer(many=True, read_only=True)
    items_total = serializers.IntegerField(read_only=True)
    total_price = serializers.IntegerField(read_only=True)

    class Meta:
        model = Order
        fields = (
            'id', 'status', 'receiver_name', 'receiver_phone', 'province', 'city',
            'address', 'postal_code', 'items', 'items_total', 'shipping_cost',
            'total_price', 'created_at',
        )
        read_only_fields = fields