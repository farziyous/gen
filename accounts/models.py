from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin, BaseUserManager
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone
import hmac
from datetime import timedelta
from django.db.models import F
from django.utils.crypto import salted_hmac

phone_validator = RegexValidator(
    regex=r'^09\d{9}$',
    message='Enter a valid mobile number like 09123456789.',
)


class UserManager(BaseUserManager):
    use_in_migrations = True

    def create_user(self, phone, password=None, **extra_fields):
        if not phone:
            raise ValueError('Phone is required')
        user = self.model(phone=phone, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        if not password:
            raise ValueError('Superusers need a password for the admin')
        return self.create_user(phone, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=11, unique=True, validators=[phone_validator])

    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    USERNAME_FIELD = 'phone'
    REQUIRED_FIELDS = ['name']

    objects = UserManager()

    def __str__(self):
        return self.name
    
    
class OTP(models.Model):
    LIFETIME = timedelta(minutes=5)
    RESEND_COOLDOWN = timedelta(seconds=60)
    MAX_PER_HOUR = 5
    MAX_ATTEMPTS = 5

    phone = models.CharField(max_length=11, db_index=True, validators=[phone_validator])
    code_hash = models.CharField(max_length=64)
    attempts = models.PositiveSmallIntegerField(default=0)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    class Meta:
        ordering = ('-created_at',)
        verbose_name = 'OTP'
        verbose_name_plural = 'OTPs'

    def __str__(self):
        return f'OTP for {self.phone} ({self.created_at:%Y-%m-%d %H:%M})'

    @staticmethod
    def _hash(phone, code):
        return salted_hmac('accounts.otp', f'{phone}:{code}').hexdigest()

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @classmethod
    def can_send(cls, phone):
        now = timezone.now()
        recent = cls.objects.filter(phone=phone, created_at__gte=now - timedelta(hours=1))
        if recent.count() >= cls.MAX_PER_HOUR:
            return False
        last = recent.first()
        return last is None or now - last.created_at >= cls.RESEND_COOLDOWN

    @classmethod
    def create_for(cls, phone, code):
        cls.objects.filter(phone=phone, is_used=False).update(is_used=True)
        return cls.objects.create(
            phone=phone,
            code_hash=cls._hash(phone, code),
            expires_at=timezone.now() + cls.LIFETIME,
        )

    @classmethod
    def latest_valid(cls, phone):
        otp = cls.objects.filter(phone=phone, is_used=False).first()
        if otp and not otp.is_expired and otp.attempts < cls.MAX_ATTEMPTS:
            return otp
        return None

    def verify(self, code):
        OTP.objects.filter(pk=self.pk).update(attempts=F('attempts') + 1)
        if not hmac.compare_digest(self.code_hash, self._hash(self.phone, code)):
            return False
        return OTP.objects.filter(pk=self.pk, is_used=False).update(is_used=True) == 1