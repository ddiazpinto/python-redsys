import os
import sys
from decimal import Decimal

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redsys import currencies, responses
from redsys.clients import DirectClient, RedirectClient
from redsys.crypto import HMAC_SHA256_V1, HMAC_SHA512_V1, HMAC_SHA512_V2, SIGNATURE_VERSIONS
from redsys.models import decode_merchant_parameters
from redsys.request import MERCHANT_PARAMETERS, SIGNATURE, SIGNATURE_VERSION
from redsys.testing import signed_response

SECRET = 'sq7HjrUOBfKmC576ILgskD5srU870gJ7'
ORDER = '1234ABCD'


def _client(cls=RedirectClient, **options):
    return cls(SECRET, merchant_code='999008881', terminal=1, sandbox=True, **options)


def _fields(payload):
    return decode_merchant_parameters(payload[MERCHANT_PARAMETERS].encode('ascii'))


@pytest.mark.parametrize('cls', [RedirectClient, DirectClient])
@pytest.mark.parametrize('version', SIGNATURE_VERSIONS)
def test_round_trip_through_parse_response(cls, version):
    client = _client(cls, signature_version=version)
    payload = signed_response(client, order=ORDER, amount=Decimal('10.56'), authorization_code='123456')
    assert set(payload) == {SIGNATURE_VERSION, MERCHANT_PARAMETERS, SIGNATURE}
    assert payload[SIGNATURE_VERSION] == version
    response = client.parse_response(payload)
    assert response.is_paid()
    assert (response.order, response.amount, response.authorization_code) == (ORDER, Decimal('10.56'), '123456')
    assert (response.merchant_code, response.terminal) == ('999008881', '1')


def test_wire_fields_are_text_and_amount_in_minor_units():
    fields = _fields(signed_response(_client(currency=currencies.EUR), order=ORDER, amount=Decimal('10.56')))
    assert fields == {
        'Ds_Order': ORDER,
        'Ds_Response': '0000',
        'Ds_Amount': '1056',
        'Ds_MerchantCode': '999008881',
        'Ds_Terminal': '1',
        'Ds_Currency': '978',
    }


def test_amount_follows_the_currency_decimals():
    payload = signed_response(_client(), order=ORDER, amount=Decimal('1500'), currency=currencies.JPY)
    assert _fields(payload)['Ds_Amount'] == '1500'
    assert _client().parse_response(payload).amount == Decimal('1500')


@pytest.mark.parametrize('version, padded', [(HMAC_SHA256_V1, True), (HMAC_SHA512_V1, True), (HMAC_SHA512_V2, False)])
def test_signature_is_base64url_as_redsys_sends_it(version, padded):
    for order in (ORDER, '0001', '9999ZZZZZZZZ'):
        signature = signed_response(_client(signature_version=version), order=order)[SIGNATURE]
        assert '+' not in signature and '/' not in signature
        if not padded:
            assert '=' not in signature


def test_signature_version_overrides_the_client():
    client = _client(signature_version=HMAC_SHA512_V2)
    payload = signed_response(client, order=ORDER, signature_version=HMAC_SHA256_V1)
    assert payload[SIGNATURE_VERSION] == HMAC_SHA256_V1
    assert client.parse_response(payload).is_paid()


def test_response_code_and_its_absence():
    declined = _client().parse_response(signed_response(_client(), order=ORDER, response=responses.DECLINED))
    assert declined.response_code == responses.DECLINED and not declined.is_paid()
    challenge = signed_response(
        _client(DirectClient), order=ORDER, response=None, emv3ds={'threeDSInfo': 'ChallengeRequest'}
    )
    assert 'Ds_Response' not in _fields(challenge)
    assert _client(DirectClient).parse_response(challenge).requires_challenge()


def test_wire_names_pass_through():
    payload = signed_response(_client(), order=ORDER, Ds_Card_Country='724', Ds_Unlisted='x', Ds_Terminal='2')
    response = _client().parse_response(payload)
    assert response.card_country == '724'
    assert response.terminal == '2'
    assert response.model_extra == {'Ds_Unlisted': 'x'}


def test_another_secret_does_not_verify():
    payload = signed_response(RedirectClient('Mk9m98IfEblmPfrpsawt7BmxObt98Jev'), order=ORDER)
    with pytest.raises(ValueError, match='Signature is not valid'):
        _client().parse_response(payload)


@pytest.mark.parametrize(
    'fields, message',
    [
        (dict(responce='0000'), 'neither a Response attribute'),
        (dict(amount=Decimal('1'), Ds_Amount='100'), 'given twice'),
        (dict(Ds_Order=ORDER), 'given twice'),
        (dict(amount=Decimal('10.555')), 'finer than the minor unit'),
    ],
)
def test_rejects_unknown_repeated_and_unrepresentable_fields(fields, message):
    with pytest.raises(ValueError, match=message):
        signed_response(_client(), order=ORDER, **fields)


def test_response_code_as_int_is_sent_as_four_digits():
    payload = signed_response(_client(), order=ORDER, response=responses.REFUND_OR_CONFIRMATION_AUTHORIZED)
    assert _fields(payload)['Ds_Response'] == '0900'
    assert _client().parse_response(payload).is_refunded()
