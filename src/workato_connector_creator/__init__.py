"""Workato Connector Creator.

Automate the creation of Workato custom connectors (Ruby, following the
Workato Connector SDK) from a simple YAML/JSON spec or an OpenAPI document.
"""

from .models import (
    Action,
    Auth,
    AuthType,
    Connector,
    Field,
    SpecError,
)

__all__ = [
    "Action",
    "Auth",
    "AuthType",
    "Connector",
    "Field",
    "SpecError",
    "__version__",
]

__version__ = "0.1.0"
