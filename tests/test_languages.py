import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from redsys import languages
from redsys.codes import describe


@pytest.mark.parametrize(
    'code, expected',
    [
        ('es', languages.SPANISH),
        ('ES', languages.SPANISH),
        ('es-ES', languages.SPANISH),
        ('es_ES.UTF-8', languages.SPANISH),
        ('en-us', languages.ENGLISH),
        ('pt_BR', languages.PORTUGUESE),
        ('zh-Hans-CN', languages.CHINESE),
        ('eu', languages.BASQUE),
        ('ca', languages.CATALAN),
        ('ca-ES', languages.CATALAN),
        ('ca-ES-valencia', languages.VALENCIAN),
        ('ca-valencia', languages.VALENCIAN),
        ('ca_ES@valencia', languages.VALENCIAN),
        ('ca_ES.UTF-8@valencia', languages.VALENCIAN),
    ],
)
def test_from_iso_reads_codes_and_locale_tags(code, expected):
    assert languages.from_iso(code) == expected


@pytest.mark.parametrize('code', [None, '', 'xx', 'english', 'va', 'is', 34, b'es'])
def test_from_iso_gives_default_for_an_unlisted_language(code):
    assert languages.from_iso(code) == languages.DEFAULT


def test_from_iso_reaches_every_language():
    by_code = {code: languages.from_iso(code) for code in languages._ISO_639_1}
    assert all(len(code) == 2 and code.islower() for code in by_code)
    assert len(set(by_code.values())) == len(by_code)
    reached = set(by_code.values()) | {languages.from_iso('ca-ES-valencia'), languages.from_iso('')}
    assert reached == set(languages.LANGUAGES)


@pytest.mark.parametrize(
    'tag, iso', [('es-ES', 'es'), ('en_GB.UTF-8', 'en'), ('ca-ES-valencia', 'ca'), ('eu-ES', 'eu'), ('GL', 'gl')]
)
def test_describe_reads_locale_tags(tag, iso):
    assert describe('0116', tag) == describe('0116', iso) != ''
