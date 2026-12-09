from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView
import secrets
from django.contrib.auth import get_user_model
from django.db import transaction
from rest_framework.views import APIView
from .models import OTP
from .serializers import LoginSerializer, UserSerializer, RequestOTPSerializer, VerifyOTPSerializer
from .sms import send_otp_sms

User = get_user_model()


class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer
    throttle_scope = 'login'


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        return self.request.user
    

class NameRequired(Exception):
    pass


class RequestOTPView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'otp_request'
    permission_classes = [AllowAny]
    throttle_scope = 'otp_request'

    def post(self, request):
        serializer = RequestOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data['phone']

        if not OTP.can_send(phone):
            return Response(
                {'detail': 'Too many requests. Please wait before asking for a new code.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        code = ''.join(secrets.choice('0123456789') for _ in range(6))
        otp = OTP.create_for(phone, code)
        try:
            send_otp_sms(phone, code)
        except Exception:
            otp.delete()
            return Response({'detail': 'Could not send the SMS. Try again later.'},
                            status=status.HTTP_502_BAD_GATEWAY)

        return Response({'detail': 'Code sent.', 'expires_in': int(OTP.LIFETIME.total_seconds())})


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_scope = 'otp_request'
    permission_classes = [AllowAny]
    throttle_scope = 'otp_verify'

    def post(self, request):
        serializer = VerifyOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data['phone']
        code = serializer.validated_data['code']
        name = serializer.validated_data.get('name', '').strip()

        valid, user, created = False, None, False
        try:
            with transaction.atomic():
                otp = OTP.latest_valid(phone)
                if otp is not None and otp.verify(code):
                    valid = True
                    user = User.objects.filter(phone=phone).first()
                    if user is None:
                        if not name:
                            raise NameRequired
                        user = User.objects.create_user(phone=phone, name=name)
                        created = True
        except NameRequired:
            return Response({'name': ['Name is required for a new account.']}, status=400)

        if not valid:
            return Response({'detail': 'Invalid or expired code.'}, status=400)
        if not user.is_active:
            return Response({'detail': 'This account is disabled.'}, status=403)

        refresh = RefreshToken.for_user(user)
        return Response({
            'user': UserSerializer(user).data,
            'refresh': str(refresh),
            'access': str(refresh.access_token),
            'created': created,
        })