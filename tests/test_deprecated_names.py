import inspect
import os
import pydoc
import sys
import warnings
from decimal import Decimal
from unittest import mock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redsys import environments, languages, transactions
from redsys.clients import AsyncDirectClient, DirectClient

SECRET = 'sq7HjrUOBfKmC576ILgskD5srU870gJ7'
OPERATION = dict(order='000000001', amount=Decimal('10.56'))
DIRECT_CLIENTS = [DirectClient, AsyncDirectClient]


def _client(cls=DirectClient):
    return cls(SECRET, merchant_code='999008881', terminal=1, sandbox=True)


@pytest.mark.parametrize('cls', DIRECT_CLIENTS)
@pytest.mark.parametrize(
    'old, new',
    [
        ('inicia', 'start'),
        ('inicia_payment', 'start_payment'),
        ('inicia_preauthorization', 'start_preauthorization'),
        ('inicia_authentication', 'start_authentication'),
    ],
)
def test_method_alias_warns_and_builds_the_same_request(cls, old, new):
    client = _client(cls)
    message = rf'^{old}\(\) is deprecated and goes away in 3\.0: use {new}\(\)\.$'
    with pytest.warns(DeprecationWarning, match=message) as caught:
        request = getattr(client, old)(**OPERATION)
    assert caught[0].filename == __file__
    expected = getattr(client, new)(**OPERATION)
    assert request.to_dict() == expected.to_dict()
    assert request.endpoint == expected.endpoint


@pytest.mark.parametrize(
    'old, new', [('INICIA_REAL_ENDPOINT', 'START_REAL_ENDPOINT'), ('INICIA_TEST_ENDPOINT', 'START_TEST_ENDPOINT')]
)
def test_class_constant_alias_is_plain_and_silent(old, new):
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        for owner in (DirectClient, _client()):
            assert getattr(owner, old) == getattr(DirectClient, new)


def test_endpoint_property_alias_warns():
    client = _client()
    with pytest.warns(DeprecationWarning, match=r'^inicia_endpoint is deprecated .* use start_endpoint\.$') as caught:
        assert client.inicia_endpoint == client.start_endpoint == DirectClient.START_TEST_ENDPOINT
    assert caught[0].filename == __file__


@pytest.mark.parametrize(
    'module, old, new',
    [
        (environments, 'INICIA_PATH', 'START_PATH'),
        (environments, 'TRATA_PATH', 'OPERATION_PATH'),
        (environments, 'RTP_TRATA_PATH', 'RTP_OPERATION_PATH'),
        (languages, 'EUSKERA', 'BASQUE'),
    ],
)
def test_module_constant_alias_warns(module, old, new):
    label = module.__name__.rpartition('.')[2]
    with pytest.warns(DeprecationWarning, match=rf'^{label}\.{old} is deprecated .* use {label}\.{new}\.$') as caught:
        assert getattr(module, old) == getattr(module, new)
    assert caught[0].filename == __file__


def test_module_constant_alias_works_with_from_import():
    with pytest.warns(DeprecationWarning, match='TRATA_PATH'):
        from redsys.api.environments import TRATA_PATH
    assert TRATA_PATH == environments.OPERATION_PATH


def test_unknown_module_attribute_still_raises():
    with pytest.raises(AttributeError, match="has no attribute 'NOPE'"):
        environments.NOPE  # noqa: B018


def test_new_names_do_not_warn(recwarn):
    client = _client()
    client.start_payment(**OPERATION)
    assert client.start_endpoint == DirectClient.START_TEST_ENDPOINT
    assert (environments.START_PATH, environments.OPERATION_PATH, languages.BASQUE) == (
        '/sis/rest/iniciaPeticionREST',
        '/sis/rest/trataPeticionREST',
        13,
    )
    assert not [w for w in recwarn if issubclass(w.category, DeprecationWarning)]


def test_introspection_does_not_warn():
    with warnings.catch_warnings():
        warnings.simplefilter('error')
        for cls in DIRECT_CLIENTS:
            mock.create_autospec(cls)
            mock.Mock(spec=cls)
            inspect.getmembers(cls)
            pydoc.render_doc(cls)
        for module in (environments, languages, transactions):
            inspect.getmembers(module)
            pydoc.render_doc(module)


def test_subclass_overriding_an_old_name_warns():
    with pytest.warns(
        DeprecationWarning, match=r'^Custom\.inicia_endpoint overrides .*: override start_endpoint\.$'
    ) as caught:

        class Custom(DirectClient):
            @property
            def inicia_endpoint(self):
                return 'https://example.com/start'

    assert caught[0].filename == __file__
