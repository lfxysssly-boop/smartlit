"""SmartLit - Academic literature processing system."""
__version__ = "0.0.1"

import sys as _sys
if _sys.version_info >= (3, 14):
    import warnings as _warnings
    _warnings.warn(
        "SmartLit has not been tested on Python 3.14+. "
        "Some dependencies (e.g. pydantic, chromadb) may not be compatible. "
        "Recommended: Python 3.11 - 3.13.",
        UserWarning,
        stacklevel=1,
    )
