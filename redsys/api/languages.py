"""Values of ``Ds_Merchant_ConsumerLanguage``; ``DEFAULT`` leaves the language undetermined."""

import typing as _typing
from re import split as _split

from redsys._deprecation import module_aliases as _module_aliases

DEFAULT = 0
SPANISH = 1
ENGLISH = 2
CATALAN = 3
FRENCH = 4
GERMAN = 5
DUTCH = 6
ITALIAN = 7
SWEDISH = 8
PORTUGUESE = 9
VALENCIAN = 10
POLISH = 11
GALICIAN = 12
BASQUE = 13
BULGARIAN = 100
CHINESE = 156
CROATIAN = 191
CZECH = 203
DANISH = 208
ESTONIAN = 233
FINNISH = 246
GREEK = 300
HUNGARIAN = 348
HINDI = 356
JAPANESE = 392
KOREAN = 410
LATVIAN = 428
LITHUANIAN = 440
MALTESE = 470
ROMANIAN = 642
RUSSIAN = 643
ARABIC = 682
SLOVAK = 703
SLOVENIAN = 705
TURKISH = 792

LANGUAGES = (
    DEFAULT,
    SPANISH,
    ENGLISH,
    CATALAN,
    FRENCH,
    GERMAN,
    DUTCH,
    ITALIAN,
    SWEDISH,
    PORTUGUESE,
    VALENCIAN,
    POLISH,
    GALICIAN,
    BASQUE,
    BULGARIAN,
    CHINESE,
    CROATIAN,
    CZECH,
    DANISH,
    ESTONIAN,
    FINNISH,
    GREEK,
    HUNGARIAN,
    HINDI,
    JAPANESE,
    KOREAN,
    LATVIAN,
    LITHUANIAN,
    MALTESE,
    ROMANIAN,
    RUSSIAN,
    ARABIC,
    SLOVAK,
    SLOVENIAN,
    TURKISH,
)

_ISO_639_1 = {
    'es': SPANISH,
    'en': ENGLISH,
    'ca': CATALAN,
    'fr': FRENCH,
    'de': GERMAN,
    'nl': DUTCH,
    'it': ITALIAN,
    'sv': SWEDISH,
    'pt': PORTUGUESE,
    'pl': POLISH,
    'gl': GALICIAN,
    'eu': BASQUE,
    'bg': BULGARIAN,
    'zh': CHINESE,
    'hr': CROATIAN,
    'cs': CZECH,
    'da': DANISH,
    'et': ESTONIAN,
    'fi': FINNISH,
    'el': GREEK,
    'hu': HUNGARIAN,
    'hi': HINDI,
    'ja': JAPANESE,
    'ko': KOREAN,
    'lv': LATVIAN,
    'lt': LITHUANIAN,
    'mt': MALTESE,
    'ro': ROMANIAN,
    'ru': RUSSIAN,
    'ar': ARABIC,
    'sk': SLOVAK,
    'sl': SLOVENIAN,
    'tr': TURKISH,
}


def from_iso(code: str | None) -> int:
    """The value for an ISO 639-1 code or a locale tag: ``'es'``, ``'es-ES'``, ``'pt_BR'``, ``'es_ES.UTF-8'``.

    The first subtag names the language, in any case. Catalan with the ``valencia`` variant
    (``'ca-ES-valencia'``, ``'ca_ES@valencia'``) gives ``VALENCIAN``. A language RedSys does not
    list, or anything that is not text, gives ``DEFAULT``.
    """
    if not isinstance(code, str):
        return DEFAULT
    subtags = _split(r'[-_.@]', code.lower())
    if subtags[0] == 'ca' and 'valencia' in subtags[1:]:
        return VALENCIAN
    return _ISO_639_1.get(subtags[0], DEFAULT)


# Type checkers see the deprecated names as plain aliases; at run time they warn.
if _typing.TYPE_CHECKING:
    EUSKERA = BASQUE
else:
    __getattr__ = _module_aliases(__name__, {'EUSKERA': 'BASQUE'})
