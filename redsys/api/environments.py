"""RedSys environments and their hosts."""

import typing as _typing

from redsys._deprecation import module_aliases as _module_aliases

DESA = 'DESA'
"""Development."""

INTE = 'INTE'
"""Integration."""

TEST = 'TEST'
"""Test."""

PROD = 'PROD'
"""Production."""

HOSTS = {
    DESA: 'https://sis-d.redsys.es',
    INTE: 'https://sis-i.redsys.es:25443',
    TEST: 'https://sis-t.redsys.es:25443',
    PROD: 'https://sis.redsys.es',
}

REDIRECT_PATH = '/sis/realizarPago'
"""Redirect connection."""

START_PATH = '/sis/rest/iniciaPeticionREST'
"""Direct connection: 3-D Secure initialization."""

OPERATION_PATH = '/sis/rest/trataPeticionREST'
"""Direct connection: operations."""

RTP_CHECK_PATH = '/sis/rest/RTP/checkRtpUsuario'
"""Bizum Request-to-Pay: whether the customer can receive a payment request."""

RTP_OPERATION_PATH = '/sis/rest/RTP/trataPeticionREST'
"""Bizum Request-to-Pay: payment (types 0 and 7) and refund without original (type 34)."""

RTP_BACKUP_PATH = '/sis/rest/RTP/respaldarUsuarioRTP'
"""Bizum Request-to-Pay backup: starts it and sends the customer a one-time password."""

RTP_BACKUP_VALIDATION_PATH = '/sis/rest/RTP/validarRespaldoUsuarioRTP'
"""Bizum Request-to-Pay backup: validates the one-time password."""

# Type checkers see the deprecated names as plain aliases; at run time they warn.
if _typing.TYPE_CHECKING:
    INICIA_PATH = START_PATH
    TRATA_PATH = OPERATION_PATH
    RTP_TRATA_PATH = RTP_OPERATION_PATH
else:
    __getattr__ = _module_aliases(
        __name__, {'INICIA_PATH': 'START_PATH', 'TRATA_PATH': 'OPERATION_PATH', 'RTP_TRATA_PATH': 'RTP_OPERATION_PATH'}
    )
