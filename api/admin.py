from django.contrib import admin, messages
from django.utils import timezone
from django.utils.html import format_html
from .models import (Product, Cart, CartItem, ShippingRate, Order, OrderItem, Article, Tag, Size, ContactMessage)

@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'image_preview')
    search_fields = ('name',)
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ('image_preview',)

    @admin.display(description='Image')
    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="height:50px;border-radius:4px;">', obj.image.url
            )
        return '-'


@admin.register(Size)
class SizeAdmin(admin.ModelAdmin):
    list_display = ('name', 'position')
    list_editable = ('position',)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'price', 'is_active', 'is_on_main_page', 'image_preview', 'updated_at')
    list_filter = ('is_active', 'is_on_main_page', 'tags', 'sizes')
    list_editable = ('price', 'is_active', 'is_on_main_page')
    search_fields = ('name', 'slug')
    prepopulated_fields = {'slug': ('name',)}
    readonly_fields = ('image_preview', 'created_at', 'updated_at')
    filter_horizontal = ('tags', 'sizes')
    actions = ['add_to_main_page', 'remove_from_main_page']

    @admin.action(description='Show selected products on the home page')
    def add_to_main_page(self, request, queryset):
        updated = queryset.update(is_on_main_page=True)
        self.message_user(request, f'{updated} product(s) added to the home page.')

    @admin.action(description='Remove selected products from the home page')
    def remove_from_main_page(self, request, queryset):
        updated = queryset.update(is_on_main_page=False)
        self.message_user(request, f'{updated} product(s) removed from the home page.')

    @admin.display(description='Image')
    def image_preview(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="height:50px;border-radius:4px;">', obj.image.url
            )
        return '-'


class CartItemInline(admin.TabularInline):
    model = CartItem
    extra = 0
    raw_id_fields = ('product',)
    readonly_fields = ('item_total',)

    @admin.display(description='Total (Toman)')
    def item_total(self, obj):
        return f'{obj.total_price:,}' if obj.pk else '-'


@admin.register(Cart)
class CartAdmin(admin.ModelAdmin):
    list_display = ('user', 'total_items', 'cart_total', 'updated_at')
    search_fields = ('user__phone', 'user__name')
    readonly_fields = ('created_at', 'updated_at')
    raw_id_fields = ('user',)
    inlines = [CartItemInline]

    @admin.display(description='Total (Toman)')
    def cart_total(self, obj):
        return f'{obj.total_price:,}'
    
    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('items__product', 'items__size')


@admin.register(ShippingRate)
class ShippingRateAdmin(admin.ModelAdmin):
    list_display = ('province', 'cost')
    list_editable = ('cost',)
    search_fields = ('province',)
    ordering = ('province',)


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = ('product', 'product_name', 'size_name', 'quantity', 'unit_price', 'item_total')
    readonly_fields = fields

    @admin.display(description='Total (Toman)')
    def item_total(self, obj):
        return f'{obj.total_price:,}' if obj.pk else '-'

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'user', 'receiver_name', 'city', 'status', 'order_total', 'created_at')
    list_filter = ('status', 'province', 'created_at')
    list_editable = ('status',)
    search_fields = ('id', 'user__phone', 'receiver_name', 'receiver_phone')
    raw_id_fields = ('user',)
    date_hierarchy = 'created_at'
    inlines = [OrderItemInline]
    actions = ['mark_processing', 'mark_shipped', 'mark_delivered']

    readonly_fields = ('items_total', 'order_total', 'payment_authority', 'payment_ref_id', 'paid_at', 'payable_amount',
        'created_at', 'updated_at')

    fieldsets = (
        ('Order', {'fields': ('user', 'status')}),
        ('Delivery', {'fields': ('receiver_name', 'receiver_phone', 'province', 'city', 'address', 'postal_code')}),
        ('Amounts (Toman)', {'fields': ('items_total', 'shipping_cost', 'order_total')}),
        ('Dates', {'fields': ('created_at', 'updated_at')}),
        ('Payment', {'fields': ('payable_amount', 'payment_authority', 'payment_ref_id', 'paid_at')}),
    )

    def get_queryset(self, request):
        return super().get_queryset(request).prefetch_related('items')

    @admin.display(description='Total (Toman)')
    def order_total(self, obj):
        return f'{obj.total_price:,}'

    @admin.display(description='Items total (Toman)')
    def items_total(self, obj):
        return f'{obj.items_total:,}'

    def _set_status(self, request, queryset, status, label):
        updated = queryset.update(status=status, updated_at=timezone.now())
        self.message_user(request, f'{updated} order(s) marked as {label}.', messages.SUCCESS)

    @admin.action(description='Mark selected as Processing')
    def mark_processing(self, request, queryset):
        self._set_status(request, queryset, Order.Status.PROCESSING, 'processing')

    @admin.action(description='Mark selected as Shipped')
    def mark_shipped(self, request, queryset):
        self._set_status(request, queryset, Order.Status.SHIPPED, 'shipped')

    @admin.action(description='Mark selected as Delivered')
    def mark_delivered(self, request, queryset):
        self._set_status(request, queryset, Order.Status.DELIVERED, 'delivered')


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'status', 'cover_preview', 'published_at', 'updated_at')
    list_filter = ('status', 'created_at')
    list_editable = ('status',)
    search_fields = ('title', 'excerpt', 'content')
    prepopulated_fields = {'slug': ('title',)}
    date_hierarchy = 'created_at'
    readonly_fields = ('cover_preview', 'published_at', 'created_at', 'updated_at')
    actions = ['publish_selected', 'unpublish_selected']

    fieldsets = (
        (None, {'fields': ('title', 'slug', 'status')}),
        ('Content', {'fields': ('cover_image', 'cover_preview', 'excerpt', 'content')}),
        ('Dates', {'fields': ('published_at', 'created_at', 'updated_at')}),
    )

    @admin.display(description='Cover')
    def cover_preview(self, obj):
        if obj.cover_image:
            return format_html(
                '<img src="{}" style="height:50px;border-radius:4px;">',
                obj.cover_image.url,
            )
        return '-'

    @admin.action(description='Publish selected articles')
    def publish_selected(self, request, queryset):
        now = timezone.now()
        queryset.filter(published_at__isnull=True).update(published_at=now)
        updated = queryset.update(status=Article.Status.PUBLISHED)
        self.message_user(request, f'{updated} article(s) published.')

    @admin.action(description='Move selected articles to draft')
    def unpublish_selected(self, request, queryset):
        updated = queryset.update(status=Article.Status.DRAFT)
        self.message_user(request, f'{updated} article(s) moved to draft.')
        

@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ('name', 'role', 'phone', 'short_message', 'is_read', 'sms_sent', 'created_at')
    list_filter = ('is_read', 'role', 'sms_sent', 'created_at')
    list_editable = ('is_read',)
    search_fields = ('name', 'phone', 'message')
    readonly_fields = ('name', 'phone', 'role', 'message', 'sms_sent', 'created_at')
    actions = ['mark_read']

    def has_add_permission(self, request):
        return False

    @admin.display(description='Message')
    def short_message(self, obj):
        return obj.message[:60] + ('…' if len(obj.message) > 60 else '')

    @admin.action(description='Mark selected as read')
    def mark_read(self, request, queryset):
        updated = queryset.update(is_read=True)
        self.message_user(request, f'{updated} message(s) marked as read.')