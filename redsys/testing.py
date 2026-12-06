"""Signed RedSys results for testing the code that receives them.

from redsys.testing import signed_response

payload = signed_response(client, order='1234ABCD', amount=Decimal('10.56'))
response = client.parse_response(payload)  # what a notification handler does
"""

from decimal import Decimal

from redsys.clients import Client
from redsys.crypto import get_signer
from redsys.models import Response, minor_units_factor
from redsys.request import MERCHANT_PARAMETERS, SIGNATURE, SIGNATURE_VERSION

_WIRE_NAMES = {name: field.alias or name for name, field in Response.model_fields.items()}
_CLIENT_FIELDS = ('merchant_code', 'terminal', 'currency')

__all__ = ['signed_response']


def signed_response(
    client: Client,
    *,
    order: str,
    response: str | int | None = '0000',
    signature_version: str | None = None,
    **fields,
) -> dict[str, str]:
    """The three fields RedSys posts to the notification URL or answers to a direct call, signed for ``client``.

    ``fields`` are ``Response`` attribute names (``authorization_code``) or wire names
    (``Ds_Card_Country``), sent as given. ``response`` takes the code as text or as an ``int`` such as
    ``responses.DECLINED``. ``amount`` is a ``Decimal`` in major units, sent in the
    currency's minor units. The client's ``merchant_code``, ``terminal`` and ``currency`` fill the
    fields not given. ``response=None`` leaves out ``Ds_Response``, as a 3-D Secure challenge
    request does. The signature uses ``signature_version``, the client's by default, and comes in
    Base64URL, as RedSys sends it. Raises ``ValueError`` for a name that is neither an attribute nor
    a ``Ds_`` wire name, a field given twice, or an amount finer than the currency's minor unit.
    """
    wire: dict[str, object] = {}

    def put(name: str, value: object) -> None:
        if name in _WIRE_NAMES:
            name = _WIRE_NAMES[name]
        elif not name.startswith('Ds_') and name not in _WIRE_NAMES.values():
            raise ValueError(f'{name} is neither a Response attribute nor a Ds_ wire name.')
        if name in wire:
            raise ValueError(f'{name} is given twice.')
        wire[name] = value

    amount = fields.pop('amount', None)
    put('order', order)
    if response is not None:
        put('response', f'{response:04d}' if isinstance(response, int) else response)
    for name, value in fields.items():
        put(name, value)
    for name in _CLIENT_FIELDS:
        value = getattr(client, name)
        if value is not None and _WIRE_NAMES[name] not in wire:
            wire[_WIRE_NAMES[name]] = str(value)
    if amount is not None:
        currency = wire.get(_WIRE_NAMES['currency'])
        minor_units = Decimal(amount) * minor_units_factor(int(str(currency)) if currency is not None else None)
        if minor_units != minor_units.to_integral_value():
            raise ValueError(f'amount {amount} is finer than the minor unit of the currency.')
        put('amount', str(int(minor_units)))

    version = signature_version or client.signature_version
    signer = get_signer(client._secret_key, version)
    merchant_parameters = signer.encode_parameters(wire)
    signature = signer.sign(order, merchant_parameters).replace(b'+', b'-').replace(b'/', b'_')
    return {
        SIGNATURE_VERSION: version,
        MERCHANT_PARAMETERS: merchant_parameters.decode('ascii'),
        SIGNATURE: signature.decode('ascii'),
    }
