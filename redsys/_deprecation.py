"""Deprecated aliases of renamed public names; each warns and resolves to its replacement."""

import sys
from collections.abc import Callable
from typing import Any
from warnings import warn


def deprecated(old: str, new: str, stacklevel: int = 3) -> None:
    """Warn that ``old`` goes away in 3.0; the default level points past the deprecated accessor to its caller."""
    warn(f'{old} is deprecated and goes away in 3.0: use {new}.', DeprecationWarning, stacklevel=stacklevel)


def module_aliases(module: str, aliases: dict[str, str]) -> Callable[[str], Any]:
    """A module ``__getattr__`` that serves each old name in ``aliases`` as its new one.

    Served names stay out of ``dir()``, so introspection does not warn.
    """
    label = module.rpartition('.')[2]

    def __getattr__(name: str) -> Any:
        if name not in aliases:
            raise AttributeError(f'module {module!r} has no attribute {name!r}')
        deprecated(f'{label}.{name}', f'{label}.{aliases[name]}')
        return getattr(sys.modules[module], aliases[name])

    return __getattr__
