"""Values of ``Ds_Merchant_ConsumerLanguage``; ``DEFAULT`` leaves the language undetermined."""

import typing as _typing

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

# Type checkers see the deprecated names as plain aliases; at run time they warn.
if _typing.TYPE_CHECKING:
    EUSKERA = BASQUE
else:
    __getattr__ = _module_aliases(__name__, {'EUSKERA': 'BASQUE'})
