"""Clients for the RedSys redirect and direct connections.

A client holds the credentials and the account (secret key, merchant code, terminal,
environment, signature version) and builds every operation as a signed ``Request``:

    client = DirectClient(secret_key='...', merchant_code='999008881', terminal=1, sandbox=True)
    response = client.payment(order=generate_order(), amount=Decimal('10.56')).send()

A redirect request ends in ``to_dict()``, the form the browser posts; a direct request
ends in ``send()``. ``parse_response()`` verifies and parses a received result.
"""

from base64 import b64decode
from collections.abc import Mapping
from hmac import compare_digest
from importlib.metadata import PackageNotFoundError, version
from logging import getLogger
from re import fullmatch, sub
from urllib.parse import urlsplit
from warnings import warn

from pydantic import ValidationError as PydanticValidationError

from redsys import threeds
from redsys._deprecation import deprecated
from redsys.api import environments, transactions
from redsys.crypto import (
    DEFAULT_SIGNATURE_VERSION,
    HMAC_SHA256_V1,
    HMAC_SHA512_V1,
    HMAC_SHA512_V2,
    SIGNATURE_VERSIONS,
    get_signer,
)
from redsys.exceptions import ResponseError, ValidationError
from redsys.models import (
    BaseRequest,
    CancellationMessage,
    ConfirmationMessage,
    DirectPaymentMessage,
    DirectPreauthorizationMessage,
    RedirectPaymentMessage,
    RedirectPreauthorizationMessage,
    RefundMessage,
    Response,
    decode_merchant_parameters,
)
from redsys.request import (
    MERCHANT_PARAMETERS,
    SIGNATURE,
    SIGNATURE_VERSION,
    Request,
)

logger = getLogger(__name__)


def _default_module() -> str:
    try:
        return f'python-redsys/{version("python-redsys")}'
    except PackageNotFoundError:
        return 'python-redsys'


#: Ds_Merchant_Module sent by default: this library and its installed version.
DEFAULT_MODULE = _default_module()

# Seconds; ``send(timeout=...)`` overrides it.
DEFAULT_TIMEOUT = 30

# Real payloads take a few KiB; the caps bound the work done before the signature is checked.
_MAX_MERCHANT_PARAMETERS_LENGTH = 128 * 1024
_MAX_SIGNATURE_LENGTH = 128

_ORDER_WIRE_NAME = Response.model_fields['order'].alias

__all__ = [
    'Client',
    'RedirectClient',
    'DirectClient',
    'AsyncDirectClient',
    'Request',
    'SIGNATURE_VERSION',
    'MERCHANT_PARAMETERS',
    'SIGNATURE',
    'HMAC_SHA256_V1',
    'HMAC_SHA512_V1',
    'HMAC_SHA512_V2',
    'SIGNATURE_VERSIONS',
    'DEFAULT_SIGNATURE_VERSION',
    'DEFAULT_MODULE',
]


def _normalize_signature(signature) -> str:
    """Reduce a signature to its alphanumeric core for comparison.

    RedSys returns response signatures in URL-safe Base64 ('-', '_') while
    standard Base64 uses ('+', '/'). Comparing only the alphanumeric characters
    makes the two alphabets and any padding compare equal.
    """
    if isinstance(signature, bytes):
        signature = signature.decode('utf-8')
    return sub(r'[^a-zA-Z0-9]', '', signature)


def _base64_text(value, name: str, max_length: int) -> bytes:
    """A received Base64 field as bytes; Base64 is ASCII, so anything else is malformed."""
    if isinstance(value, (str, bytes, bytearray)) and len(value) > max_length:
        raise ValidationError(f'{name} exceeds {max_length} characters.')
    if isinstance(value, str) and value.isascii():
        value = value.encode('ascii')
    elif isinstance(value, bytearray):
        value = bytes(value)
    if not isinstance(value, bytes) or not value.isascii():
        raise ValidationError(f'{name} is missing or is not Base64 text.')
    return value


def _resolve_environment(environment: str | None, sandbox: bool | None) -> str:
    """The environment a client targets; ``sandbox`` means TEST when true and PROD when false."""
    implied = None if sandbox is None else environments.TEST if sandbox else environments.PROD
    if environment is None:
        return implied or environments.PROD
    if environment not in environments.HOSTS:
        raise ValidationError('environment is not valid.')
    if implied not in (None, environment):
        raise ValidationError('environment contradicts sandbox.')
    return environment


def _endpoint_option(fields: dict) -> str | None:
    """Pop a call's ``endpoint``, which is never signed; it must be an HTTPS URL."""
    endpoint = fields.pop('endpoint', None)
    if endpoint is None:
        return None
    parts = urlsplit(endpoint) if isinstance(endpoint, str) else None
    if parts is None or parts.scheme != 'https' or not parts.netloc:
        raise ValidationError('endpoint must be an https:// URL.')
    return endpoint


def _parse_api_key(api_key: str) -> tuple[str, str, int, str]:
    """Split an API key into (environment, merchant code, terminal, secret key).

    The format is ``<environment>_<Base64URL of merchant_terminal_secret>``, with
    or without padding. Failures raise outside any ``except`` block and name no
    detail, so neither the key nor its decoded secret reaches the traceback.
    """
    environment, _, payload = api_key.partition('_') if isinstance(api_key, str) else ('', '', '')
    payload = payload.rstrip('=')
    try:
        decoded = b64decode(payload + '=' * (-len(payload) % 4), b'-_', validate=True).decode('utf-8')
    except ValueError:
        decoded = ''
    fields = fullmatch(r'([0-9]{1,9})_([0-9]{1,3})_(.+)', decoded)
    if environment not in environments.HOSTS or fields is None:
        raise ValidationError('API key is not valid.')
    merchant_code, terminal, secret_key = fields.groups()
    return environment, merchant_code, int(terminal), secret_key


class Client:
    """Base client: credentials, account identity, request factory, response parsing."""

    REAL_ENDPOINT: str | None = None
    TEST_ENDPOINT: str | None = None
    _PATH: str | None = None

    #: Request model per transaction type; other types use ``_DEFAULT_MODEL``.
    _DEFAULT_MODEL: type | None = None
    _MODELS: dict[int, type] = {}
    #: The transaction types the connection accepts; ``None`` leaves the check to the model.
    _TRANSACTION_TYPES: tuple[int, ...] | None = None

    def __init__(
        self,
        secret_key: str,
        *,
        merchant_code: str | None = None,
        terminal: int | None = None,
        currency: int | None = None,
        sandbox: bool | None = None,
        environment: str | None = None,
        signature_version: str = DEFAULT_SIGNATURE_VERSION,
        module: str | None = DEFAULT_MODULE,
    ):
        self._secret_key = secret_key
        self.module = module
        self.merchant_code = merchant_code
        self.terminal = terminal
        self.currency = currency
        self.environment = _resolve_environment(environment, sandbox)
        self.sandbox = self.environment != environments.PROD
        self.signature_version = signature_version
        self.endpoint = self.url(self._PATH) if self._PATH else None

    @classmethod
    def from_api_key(cls, api_key: str, **options):
        """Build a client from a RedSys API key, which carries the environment and the credentials.

        ``options`` are the remaining constructor options (``signature_version``, ``currency``, ``module``).
        Raises ``ValidationError`` if the key is not valid.
        """
        environment, merchant_code, terminal, secret_key = _parse_api_key(api_key)
        return cls(secret_key, merchant_code=merchant_code, terminal=terminal, environment=environment, **options)

    def __repr__(self) -> str:
        return (
            f'{type(self).__name__}(merchant_code={self.merchant_code!r}, terminal={self.terminal!r}, '
            f'environment={self.environment!r}, signature_version={self.signature_version!r})'
        )

    def url(self, path: str) -> str:
        """The client's environment host followed by ``path``, e.g. ``environments.RTP_OPERATION_PATH``."""
        if not isinstance(path, str) or not path.startswith('/'):
            raise ValidationError('path must start with "/".')
        return f'{environments.HOSTS[self.environment]}{path}'

    # == Request building ==
    def _inject(self, fields: dict) -> dict:
        """Merge the client's account defaults into a call's fields (call wins, by either name)."""
        data = dict(fields)
        for name in ('merchant_code', 'terminal', 'currency', 'module'):
            value = getattr(self, name)
            if value is not None and name not in data and BaseRequest.model_fields[name].alias not in data:
                data[name] = value
        return data

    def _model_for(self, transaction_type: int) -> type:
        model = self._MODELS.get(transaction_type, self._DEFAULT_MODEL)
        if model is None:
            raise NotImplementedError('This client defines no request model; use a concrete subclass.')
        return model

    def request(self, transaction_type: int, **fields) -> Request:
        """Build, validate and sign any operation by its transaction type.

        For the types without a method, such as ``transactions.REFUND_CANCELLATION``.
        Raises ``ValidationError`` if ``fields`` name a different transaction type, or if
        the connection does not accept it (the redirect connection takes
        ``transactions.REDIRECT_TRANSACTION_TYPES``). Every operation takes ``endpoint=``,
        an HTTPS URL that replaces the client's for that request only; it is not signed.
        """
        return self._operation(transaction_type, fields)

    def _operation(self, transaction_type: int, fields: dict, endpoint: str | None = None) -> Request:
        fields = dict(fields)
        override = _endpoint_option(fields)
        return self._prepare(self._message(transaction_type, fields), endpoint=override or endpoint)

    def _message(self, transaction_type: int, fields: dict):
        if self._TRANSACTION_TYPES is not None and transaction_type not in self._TRANSACTION_TYPES:
            raise ValidationError(f'transaction type {transaction_type} is not accepted by {type(self).__name__}.')
        data = self._inject(fields)
        for name in ('transaction_type', BaseRequest.model_fields['transaction_type'].alias):
            if str(data.pop(name, transaction_type)) != str(transaction_type):
                raise ValidationError(f'{name} contradicts the operation, transaction type {transaction_type}.')
        return self._model_for(transaction_type)(**data, transaction_type=transaction_type)

    def _prepare(self, model, endpoint: str | None = None) -> Request:
        return self._build_request(model, endpoint=endpoint or self.endpoint)

    def _build_request(
        self, model, signature_version: str | None = None, sender=None, endpoint: str | None = None
    ) -> Request:
        version = signature_version or self.signature_version
        signer = get_signer(self._secret_key, version)
        merchant_parameters = signer.encode_parameters(model.prepare_parameters())
        signature = signer.sign(model.get_order(), merchant_parameters)
        return Request(merchant_parameters, signature, version, sender=sender, endpoint=endpoint)

    # == Response parsing ==
    def parse_response(self, payload: Mapping) -> Response:
        """Verify the signature and parse a received payload into a ``Response``.

        Accepts both the redirect callback form fields and the direct REST JSON
        body. Fields are validated only after the signature matches. Raises
        ``ResponseError`` if RedSys answered with an error code instead of a
        signed result, ``ValidationError`` if the payload is not a well-formed
        RedSys result, and ``ValueError`` if the signature does not match (the
        payload is not from RedSys or was tampered with).
        """
        if not isinstance(payload, Mapping):
            raise ValidationError('The payload must be a mapping of the received fields.')
        if MERCHANT_PARAMETERS not in payload:
            error_code = payload.get('errorCode') or payload.get('Ds_ErrorCode')
            if not error_code:
                raise ValidationError(f'The payload carries neither {MERCHANT_PARAMETERS} nor an error code.')
            raise ResponseError(error_code, payload)
        merchant_parameters = _base64_text(
            payload[MERCHANT_PARAMETERS], MERCHANT_PARAMETERS, _MAX_MERCHANT_PARAMETERS_LENGTH
        )
        signature = _base64_text(payload.get(SIGNATURE), SIGNATURE, _MAX_SIGNATURE_LENGTH)
        version = payload.get(SIGNATURE_VERSION, DEFAULT_SIGNATURE_VERSION)
        if version not in SIGNATURE_VERSIONS:
            raise ValidationError(f'{SIGNATURE_VERSION} is not supported.')
        try:
            fields = decode_merchant_parameters(merchant_parameters)
        except ValueError as error:
            raise ValidationError(f'{MERCHANT_PARAMETERS} is not a Base64-encoded JSON object: {error}') from error
        if not isinstance(fields, dict):
            raise ValidationError(f'{MERCHANT_PARAMETERS} is not a Base64-encoded JSON object.')
        # A signed result always carries Ds_Order; without it, '' makes verification fail.
        order = fields.get(_ORDER_WIRE_NAME)
        try:
            expected = get_signer(self._secret_key, version).sign(
                order if isinstance(order, str) else '', merchant_parameters
            )
        except UnicodeEncodeError as error:
            raise ValidationError(f'{_ORDER_WIRE_NAME} is not valid text.') from error
        if not compare_digest(_normalize_signature(signature), _normalize_signature(expected)):
            raise ValueError('Signature is not valid.')
        try:
            return Response._from_fields(fields)
        except (PydanticValidationError, ArithmeticError) as error:
            raise ValidationError(f'{MERCHANT_PARAMETERS} holds a field that is not valid.') from error


class RedirectClient(Client):
    """Redirect connection: builds the signed form fields the browser posts to RedSys; performs no HTTP."""

    # Endpoints per the redirection guide 4.2 (RS.TE.CEL.MAN.0039).
    _PATH = environments.REDIRECT_PATH
    REAL_ENDPOINT = environments.HOSTS[environments.PROD] + _PATH
    TEST_ENDPOINT = environments.HOSTS[environments.TEST] + _PATH
    _DEFAULT_MODEL = RedirectPaymentMessage
    _MODELS = {transactions.PREAUTHORIZATION: RedirectPreauthorizationMessage}
    _TRANSACTION_TYPES = transactions.REDIRECT_TRANSACTION_TYPES

    def payment(self, **fields) -> Request:
        return self._operation(transactions.AUTHORIZATION, fields)

    def preauthorization(self, **fields) -> Request:
        return self._operation(transactions.PREAUTHORIZATION, fields)

    def authentication(self, **fields) -> Request:
        """Authenticate the cardholder and validate the card, with no hold (transaction type 7)."""
        return self._operation(transactions.AUTHENTICATION, fields)

    def refund_without_original(self, **fields) -> Request:
        """Credit the cardholder with no previous sale (transaction type 34)."""
        return self._operation(transactions.REFUND_WITHOUT_ORIGINAL, fields)


def _require_httpx():
    try:
        import httpx
    except ImportError as exc:
        raise ImportError('Sending requires httpx. Install with: pip install "python-redsys[http]".') from exc
    return httpx


_EMV3DS_WIRE_NAME = 'Ds_Merchant_EMV3DS'

_RENAMED_MEMBERS = {
    'inicia_endpoint': 'start_endpoint',
    'inicia': 'start',
    'inicia_payment': 'start_payment',
    'inicia_preauthorization': 'start_preauthorization',
    'inicia_authentication': 'start_authentication',
}


class _DirectBase(Client):
    """Operations of the REST direct connection, independent of the HTTP transport."""

    # Endpoints per the REST guide 4.0.1 (RS.TE.CEL.MAN.0037).
    _PATH = environments.OPERATION_PATH
    REAL_ENDPOINT = environments.HOSTS[environments.PROD] + _PATH
    TEST_ENDPOINT = environments.HOSTS[environments.TEST] + _PATH
    START_REAL_ENDPOINT = environments.HOSTS[environments.PROD] + environments.START_PATH
    START_TEST_ENDPOINT = environments.HOSTS[environments.TEST] + environments.START_PATH
    # Deprecated, without a warning: a class attribute that warns fires on introspection (help(), create_autospec).
    INICIA_REAL_ENDPOINT = START_REAL_ENDPOINT
    INICIA_TEST_ENDPOINT = START_TEST_ENDPOINT

    _DEFAULT_MODEL = DirectPaymentMessage
    _MODELS = {
        transactions.PREAUTHORIZATION: DirectPreauthorizationMessage,
        transactions.CONFIRMATION: ConfirmationMessage,
        transactions.REFUND: RefundMessage,
        transactions.VOID: CancellationMessage,
        transactions.REPLACEMENT_PREAUTHORIZATION: DirectPreauthorizationMessage,
        transactions.PARTIAL_CONFIRMATION: ConfirmationMessage,
        transactions.PAYMENT_CANCELLATION: CancellationMessage,
        transactions.REFUND_CANCELLATION: CancellationMessage,
        transactions.AUTHENTICATION_CONFIRMATION_CANCELLATION: CancellationMessage,
    }

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        for old, new in _RENAMED_MEMBERS.items():
            if old in vars(cls):
                warn(
                    f'{cls.__name__}.{old} overrides a deprecated name the client no longer calls: override {new}.',
                    DeprecationWarning,
                    stacklevel=2,
                )

    @property
    def start_endpoint(self) -> str:
        return self.url(environments.START_PATH)

    def payment(self, **fields) -> Request:
        return self._operation(transactions.AUTHORIZATION, fields)

    def preauthorization(self, **fields) -> Request:
        return self._operation(transactions.PREAUTHORIZATION, fields)

    def confirmation(self, **fields) -> Request:
        return self._operation(transactions.CONFIRMATION, fields)

    def partial_confirmation(self, **fields) -> Request:
        return self._operation(transactions.PARTIAL_CONFIRMATION, fields)

    def authentication(self, **fields) -> Request:
        return self._operation(transactions.AUTHENTICATION, fields)

    def authentication_confirmation(self, **fields) -> Request:
        return self._operation(transactions.AUTHENTICATION_CONFIRMATION, fields)

    def authentication_confirmation_cancellation(self, **fields) -> Request:
        return self._operation(transactions.AUTHENTICATION_CONFIRMATION_CANCELLATION, fields)

    def pay_gold(self, **fields) -> Request:
        return self._operation(transactions.PAY_GOLD, fields)

    def pay_gold_expiry_change(self, **fields) -> Request:
        """Change the expiry of a PayGold link (transaction type 51); RedSys requires ``amount``."""
        return self._operation(transactions.PAY_GOLD_EXPIRY_CHANGE, fields)

    def refund_without_original(self, **fields) -> Request:
        """Credit the cardholder with no previous sale (transaction type 34)."""
        return self._operation(transactions.REFUND_WITHOUT_ORIGINAL, fields)

    def refund(self, **fields) -> Request:
        return self._operation(transactions.REFUND, fields)

    def void(self, **fields) -> Request:
        """Void a preauthorization (transaction type 9)."""
        return self._operation(transactions.VOID, fields)

    def payment_cancellation(self, **fields) -> Request:
        """Cancel a payment after a merchant time-out or technical error (transaction type 45)."""
        return self._operation(transactions.PAYMENT_CANCELLATION, fields)

    def cancellation(self, **fields) -> Request:
        """Deprecated: sends type 9; use ``void()``, or ``payment_cancellation()`` for type 45."""
        warn(
            'cancellation() is deprecated and goes away in 3.0: use void() for type 9, the type it sends, '
            'or payment_cancellation() for type 45.',
            DeprecationWarning,
            stacklevel=2,
        )
        return self.void(**fields)

    def start(self, **fields) -> Request:
        """3-D Secure initialization (iniciaPeticionREST) from the given fields, ``emv3ds`` included."""
        fields = dict(fields)
        endpoint = _endpoint_option(fields)
        model = self._DEFAULT_MODEL(**self._inject(fields))
        return self._prepare(model, endpoint=endpoint or self.start_endpoint)

    def start_payment(self, **fields) -> Request:
        """3-D Secure step 1 for a payment; ``emv3ds`` defaults to ``threeds.card_data()``."""
        return self._start(transactions.AUTHORIZATION, fields)

    def start_preauthorization(self, **fields) -> Request:
        """3-D Secure step 1 for a preauthorization; ``emv3ds`` defaults to ``threeds.card_data()``."""
        return self._start(transactions.PREAUTHORIZATION, fields)

    def start_authentication(self, **fields) -> Request:
        """3-D Secure step 1 for an authentication; ``emv3ds`` defaults to ``threeds.card_data()``."""
        return self._start(transactions.AUTHENTICATION, fields)

    def _start(self, transaction_type: int, fields: dict) -> Request:
        if 'emv3ds' not in fields and _EMV3DS_WIRE_NAME not in fields:
            fields['emv3ds'] = threeds.card_data()
        return self._operation(transaction_type, fields, endpoint=self.start_endpoint)

    # == Deprecated aliases ==
    @property
    def inicia_endpoint(self) -> str:
        deprecated('inicia_endpoint', 'start_endpoint')
        return self.start_endpoint

    def inicia(self, **fields) -> Request:
        deprecated('inicia()', 'start()')
        return self.start(**fields)

    def inicia_payment(self, **fields) -> Request:
        deprecated('inicia_payment()', 'start_payment()')
        return self.start_payment(**fields)

    def inicia_preauthorization(self, **fields) -> Request:
        deprecated('inicia_preauthorization()', 'start_preauthorization()')
        return self.start_preauthorization(**fields)

    def inicia_authentication(self, **fields) -> Request:
        deprecated('inicia_authentication()', 'start_authentication()')
        return self.start_authentication(**fields)

    def challenge_response(
        self, *, cres: str, protocol_version: str, transaction_type: int = transactions.AUTHORIZATION, **fields
    ) -> Request:
        """3-D Secure final step after the challenge; ``transaction_type`` is the one authenticated."""
        if 'emv3ds' in fields or _EMV3DS_WIRE_NAME in fields:
            raise ValidationError('challenge_response() builds emv3ds from cres and protocol_version.')
        emv3ds = threeds.challenge_response(cres=cres, protocol_version=protocol_version)
        return self._operation(transaction_type, {**fields, 'emv3ds': emv3ds})

    def _prepare(self, model, endpoint: str | None = None) -> Request:
        return self._build_request(model, sender=self._send, endpoint=endpoint or self.endpoint)

    def _send(self, request, **httpx_kwargs):
        raise NotImplementedError

    def _parse_http_response(self, http_response) -> Response:
        http_response.raise_for_status()
        transport = (http_response.status_code, dict(http_response.headers), http_response.text)
        try:
            body = http_response.json()
        except ValueError as error:
            raise ValidationError('The answer is not JSON.') from error
        try:
            response = self.parse_response(body)
        except ResponseError as error:
            error.http_status, error.http_headers, error.raw_body = transport
            raise
        return response._with_transport(*transport)


class DirectClient(_DirectBase):
    """Synchronous REST direct-connection client; ``send()`` requires the ``http`` extra (httpx)."""

    def _send(self, request, **httpx_kwargs):
        httpx = _require_httpx()
        httpx_kwargs.setdefault('timeout', DEFAULT_TIMEOUT)
        return self._parse_http_response(httpx.post(request.endpoint, json=request.to_dict(), **httpx_kwargs))


class AsyncDirectClient(_DirectBase):
    """Asynchronous REST direct-connection client; ``await send()`` requires the ``http`` extra (httpx)."""

    async def _send(self, request, **httpx_kwargs):
        httpx = _require_httpx()
        httpx_kwargs.setdefault('timeout', DEFAULT_TIMEOUT)
        async with httpx.AsyncClient() as client:
            http_response = await client.post(request.endpoint, json=request.to_dict(), **httpx_kwargs)
        return self._parse_http_response(http_response)
