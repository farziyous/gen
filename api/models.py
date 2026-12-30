from django.db import models
from django.conf import settings
from django.core.validators import MinValueValidator, RegexValidator
from django.utils import timezone

phone_validator = RegexValidator(
    regex=r'^09\d{9}$',
    message='Enter a valid mobile number like 09123456789.',
)
postal_code_validator = RegexValidator(
    regex=r'^\d{10}$',
    message='Postal code must be exactly 10 digits.',
)


class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=60, unique=True, allow_unicode=True)
    image = models.ImageField(upload_to='tags/', blank=True)

    class Meta:
        ordering = ('name',)

    def __str__(self):
        return self.name


class Size(models.Model):
    name = models.CharField(max_length=30, unique=True)
    position = models.PositiveSmallIntegerField(default=0, help_text='Lower numbers come first')

    class Meta:
        ordering = ('position', 'name')

    def __str__(self):
        return self.name


class Product(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, allow_unicode=True)
    description = models.TextField(blank=True)
    price = models.PositiveBigIntegerField()
    image = models.ImageField(upload_to='products/', blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True)
    is_on_main_page = models.BooleanField(default=False)
    tags = models.ManyToManyField(Tag, blank=True, related_name='products')
    sizes = models.ManyToManyField(Size, blank=True, related_name='products')

    class Meta:
        ordering = ('-updated_at',)
        
    def __str__(self):
        return self.name


class Cart(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='cart')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    @property
    def total_price(self):
        return sum(item.total_price for item in self.items.all())

    @property
    def total_items(self):
        return sum(item.quantity for item in self.items.all())

    def __str__(self):
        return f'Cart of {self.user}'


class CartItem(models.Model):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    size = models.ForeignKey(Size, null=True, blank=True, on_delete=models.CASCADE, related_name='+')
        
    @property
    def total_price(self):
        return self.quantity * self.product.price
    
    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['cart', 'product', 'size'], name='unique_product_size_per_cart'),
            models.UniqueConstraint(
                fields=['cart', 'product'], condition=models.Q(size__isnull=True),
                name='unique_product_per_cart_without_size'),
        ]
        
    def __str__(self):
        return f'{self.quantity} x {self.product}'


class ShippingRate(models.Model):
    province = models.CharField(max_length=100, unique=True)
    cost = models.PositiveBigIntegerField(help_text='Toman')

    def __str__(self):
        return f'{self.province}: {self.cost:,}'

class Order(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Awaiting payment'
        PAID = 'paid', 'Paid'
        PROCESSING = 'processing', 'Processing'
        SHIPPED = 'shipped', 'Shipped'
        DELIVERED = 'delivered', 'Delivered'
        CANCELLED = 'cancelled', 'Cancelled'

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='orders')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    receiver_name = models.CharField(max_length=200)
    receiver_phone = models.CharField(max_length=11, validators=[phone_validator])
    province = models.CharField(max_length=100)
    city = models.CharField(max_length=100)
    address = models.TextField()
    postal_code = models.CharField(max_length=10, validators=[postal_code_validator])
    shipping_cost = models.PositiveBigIntegerField(default=0)
    payment_authority = models.CharField(max_length=100, blank=True, db_index=True)
    payment_ref_id = models.CharField(max_length=100, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    payable_amount = models.PositiveBigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    @property
    def items_total(self):
        return sum(item.total_price for item in self.items.all())

    @property
    def total_price(self):
        return self.items_total + self.shipping_cost
    
    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return f'Order #{self.pk} ({self.user})'

    


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT)
    product_name = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField(validators=[MinValueValidator(1)])
    unit_price = models.PositiveBigIntegerField()
    size_name = models.CharField(max_length=30, blank=True, default='')

    def __str__(self):
        return f'{self.quantity} x {self.product_name}'

    @property
    def total_price(self):
        return self.quantity * self.unit_price


class Article(models.Model):
    class Status(models.TextChoices):
        DRAFT = 'draft', 'Draft'
        PUBLISHED = 'published', 'Published'

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, allow_unicode=True)
    cover_image = models.ImageField(upload_to='articles/', blank=True)
    excerpt = models.TextField(max_length=400, blank=True, help_text='Short summary shown in lists')
    content = models.TextField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ('-published_at', '-created_at')

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if self.status == self.Status.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)


class ContactMessage(models.Model):
    class Role(models.TextChoices):
        CUSTOMER = 'customer', 'مشتری'
        DOCTOR = 'doctor', 'پزشک'
        OTHER = 'other', 'سایر'

    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=11, validators=[phone_validator])
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.CUSTOMER)
    message = models.TextField(max_length=1000)
    sms_sent = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ('-created_at',)

    def __str__(self):
        return f'{self.name} ({self.get_role_display()}) {self.created_at:%Y-%m-%d %H:%M}'