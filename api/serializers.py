from rest_framework import serializers
from accounts.serializers import PhoneField
from .models import Product, Article, Cart, CartItem, Order, OrderItem, Tag, Size, ContactMessage
from .services import normalize_text


class TagSerializer(serializers.ModelSerializer):
    class Meta:
        model = Tag
        fields = ('id', 'name', 'slug')


class SizeSerializer(serializers.ModelSerializer):
    class Meta:
        model = Size
        fields = ('id', 'name')


class ProductSerializer(serializers.ModelSerializer):
    tags = TagSerializer(many=True, read_only=True)
    sizes = SizeSerializer(many=True, read_only=True)

    class Meta:
        model = Product
        fields = ('id', 'name', 'slug', 'description', 'price', 'image', 'tags', 'sizes', 'created_at', 'updated_at')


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
    size = SizeSerializer(read_only=True)
    total_price = serializers.IntegerField(read_only=True)

    class Meta:
        model = CartItem
        fields = ('id', 'product', 'size', 'quantity', 'total_price')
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
    size_id = serializers.IntegerField(required=False, allow_null=True)
    quantity = serializers.IntegerField(min_value=1, max_value=100, default=1)

    def validate_product_id(self, value):
        if not Product.objects.filter(pk=value, is_active=True).exists():
            raise serializers.ValidationError('Product not found.')
        return value

    def validate(self, attrs):
        product = Product.objects.prefetch_related('sizes').get(pk=attrs['product_id'])
        size_ids = {s.id for s in product.sizes.all()}
        size_id = attrs.get('size_id')
        if size_ids and size_id is None:
            raise serializers.ValidationError({'size_id': 'Choose a size.'})
        if size_id is not None and size_id not in size_ids:
            raise serializers.ValidationError({'size_id': 'This size is not available for this product.'})
        attrs['size_id'] = size_id
        return attrs


class UpdateQuantitySerializer(serializers.Serializer):
    quantity = serializers.IntegerField(min_value=1, max_value=100)
    

class CartMergeItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    size_id = serializers.IntegerField(required=False, allow_null=True)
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
        fields = ('id', 'product', 'product_name', 'size_name', 'quantity', 'unit_price', 'total_price')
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
        

class ContactSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=100)
    phone = PhoneField()
    role = serializers.ChoiceField(choices=ContactMessage.Role.choices)
    message = serializers.CharField(min_length=5, max_length=1000)
    website = serializers.CharField(required=False, allow_blank=True)
    
    
class FilterTagSerializer(TagSerializer):
    class Meta(TagSerializer.Meta):
        fields = ('id', 'name', 'slug', 'image')