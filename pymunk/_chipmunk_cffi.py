import platform

import _cffi_backend  # type: ignore # for PyInstaller, py2exe and other bundlers

from ._chipmunk import ffi, lib  # type: ignore

__all__ = ["ffi", "lib"]

_IS_PYPY = platform.python_implementation() == "PyPy"


def _prepare_space_teardown(cp_space: ffi.CData) -> None:
    """Call before removing shapes from a space that is being collected.

    PyPy runs finalizers in any order, so the Python CollisionHandlers may
    already be gone, and calling separate on them would crash.
    """
    if _IS_PYPY:
        lib.cpSpaceClearSeparateFuncs(cp_space)
