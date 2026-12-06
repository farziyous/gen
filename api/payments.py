import logging
import requests
from django.conf import settings

logger = logging.getLogger(__name__)


class PaymentError(Exception):
    pass

def _hosts():
    if settings.ZARINPAL_SANDBOX:
        return 'https://sandbox.zarinpal.com', 'https://sandbox.zarinpal.com'
    return 'https://payment.zarinpal.com', 'https://www.zarinpal.com'

def _post(name, payload):
    api, _ = _hosts()
    try:
        r = requests.post(
            f'{api}/pg/v4/payment/{name}.json', json=payload,
            headers={'accept': 'application/json'}, timeout=15,
        )
        return r.json()
    except (requests.RequestException, ValueError) as e:
        logger.exception('Zarinpal %s call failed', name)
        raise PaymentError('Could not reach the payment gateway.') from e

def request_payment(amount_toman, description, callback_url, mobile=None):
    payload = {
        'merchant_id': settings.ZARINPAL_MERCHANT_ID,
        'amount': amount_toman * 10,
        'callback_url': callback_url,
        'description': description,
    }
    if mobile:
        payload['metadata'] = {'mobile': mobile}
    body = _post('request', payload)
    data = body.get('data')
    if isinstance(data, dict) and data.get('code') == 100 and data.get('authority'):
        _, pay = _hosts()
        return data['authority'], f"{pay}/pg/StartPay/{data['authority']}"
    raise PaymentError(f"Gateway refused the request: {body.get('errors')}")

def verify_payment(amount_toman, authority):
    body = _post('verify', {
        'merchant_id': settings.ZARINPAL_MERCHANT_ID,
        'amount': amount_toman * 10,
        'authority': authority,
    })
    data = body.get('data')
    if isinstance(data, dict) and data.get('code') in (100, 101):
        return True, str(data.get('ref_id', ''))
    return False, ''