import os
from django.conf import settings
from kavenegar import KavenegarAPI, APIException, HTTPException


def send_otp_sms(phone, code):
    backend = getattr(settings, 'SMS_BACKEND', 'console')

    if backend == 'console':
        print(f'\n[OTP] {phone} -> {code}\n')
        return

    if backend == 'kavenegar':
        api_key = os.environ.get('KAVENEGAR_API_KEY')
        sender = os.environ.get('KAVENEGAR_SENDER', '2000660110')
        if not api_key:
            raise RuntimeError('KAVENEGAR_API_KEY must be set.')
        try:
            api = KavenegarAPI(api_key)
            api.sms_send({
                'sender': sender,
                'receptor': phone,
                'message': f'کد ورود شما: {code}',
            })
        except (APIException, HTTPException) as e:
            detail = e.args[0] if e.args else str(e)
            if isinstance(detail, bytes):
                detail = detail.decode('utf-8', errors='replace')
            raise RuntimeError(f'Kavenegar error: {detail}') from e
        return

    raise NotImplementedError(f'SMS backend {backend!r} is not set up yet.')