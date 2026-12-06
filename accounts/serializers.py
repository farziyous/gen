from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
import re
from .utils import normalize_phone, PERSIAN_DIGITS
from .utils import normalize_phone

User = get_user_model()


class PhoneField(serializers.CharField):
    def to_internal_value(self, data):
        phone = normalize_phone(data)
        if phone is None:
            raise serializers.ValidationError('Enter a valid mobile number like 09123456789.')
        return phone


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'name', 'phone')
        read_only_fields = ('id', 'phone')


class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        attrs['phone'] = normalize_phone(attrs.get('phone')) or attrs.get('phone')
        data = super().validate(attrs)
        data['user'] = UserSerializer(self.user).data
        return data
    

class CodeField(serializers.CharField):
    def to_internal_value(self, data):
        code = str(data).translate(PERSIAN_DIGITS).strip()
        if not re.fullmatch(r'\d{6}', code):
            raise serializers.ValidationError('Enter the 6-digit code.')
        return code


class RequestOTPSerializer(serializers.Serializer):
    phone = PhoneField()


class VerifyOTPSerializer(serializers.Serializer):
    phone = PhoneField()
    code = CodeField()
    name = serializers.CharField(max_length=200, required=False, allow_blank=True)