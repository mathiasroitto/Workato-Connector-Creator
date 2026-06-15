"""Data models for a Workato connector definition.

These models are an intentionally small, validated, intermediate
representation. Both the YAML/JSON spec loader and the OpenAPI importer build
instances of :class:`Connector`, which the generator then renders into a
Workato Connector SDK ``connector.rb`` file.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class SpecError(ValueError):
    """Raised when an input spec is invalid or cannot be parsed."""


# Workato field data types that we know how to emit.
_WORKATO_TYPES = {
    "string",
    "integer",
    "number",
    "boolean",
    "date",
    "date_time",
    "timestamp",
    "object",
    "array",
}

# Mapping of common JSON-schema / OpenAPI types to Workato field types.
_JSON_TYPE_MAP = {
    "string": "string",
    "integer": "integer",
    "number": "number",
    "boolean": "boolean",
    "object": "object",
    "array": "array",
}

_IDENTIFIER_RE = re.compile(r"[^a-z0-9_]+")


def to_identifier(value: str) -> str:
    """Convert an arbitrary string into a snake_case Ruby-friendly identifier."""
    if not value:
        return ""
    # Split camelCase / PascalCase boundaries before lowercasing.
    value = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", value)
    value = value.strip().lower()
    value = _IDENTIFIER_RE.sub("_", value)
    value = re.sub(r"_+", "_", value).strip("_")
    if value and value[0].isdigit():
        value = f"_{value}"
    return value


def humanize(value: str) -> str:
    """Turn an identifier into a human readable Title Case label."""
    cleaned = re.sub(r"[_\-]+", " ", to_identifier(value)).strip()
    if not cleaned:
        return value
    return " ".join(word.capitalize() for word in cleaned.split())


class AuthType(str, Enum):
    NONE = "none"
    BASIC = "basic"
    API_KEY = "api_key"
    BEARER = "bearer"
    OAUTH2 = "oauth2"
    CUSTOM = "custom"

    @classmethod
    def from_value(cls, value: Optional[str]) -> "AuthType":
        if value is None:
            return cls.NONE
        try:
            return cls(str(value).strip().lower())
        except ValueError as exc:
            valid = ", ".join(a.value for a in cls)
            raise SpecError(
                f"Unknown auth type {value!r}. Valid types: {valid}."
            ) from exc


@dataclass
class Field:
    """A single input or output field."""

    name: str
    type: str = "string"
    label: Optional[str] = None
    optional: bool = True
    hint: Optional[str] = None
    control_type: Optional[str] = None
    default: Any = None
    # Location for request fields: body | query | path | header
    location: str = "body"

    def __post_init__(self) -> None:
        self.name = to_identifier(self.name) or self.name
        if self.type not in _WORKATO_TYPES:
            self.type = _JSON_TYPE_MAP.get(self.type, "string")
        if self.label is None:
            self.label = humanize(self.name)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Field":
        if isinstance(data, str):
            return cls(name=data)
        if "name" not in data:
            raise SpecError(f"Field is missing required key 'name': {data!r}")
        return cls(
            name=data["name"],
            type=data.get("type", "string"),
            label=data.get("label"),
            optional=bool(data.get("optional", True)),
            hint=data.get("hint"),
            control_type=data.get("control_type"),
            default=data.get("default"),
            location=data.get("location", "body"),
        )


@dataclass
class Auth:
    type: AuthType = AuthType.NONE
    # api_key / bearer
    header_name: str = "Authorization"
    prefix: str = ""
    # oauth2
    authorization_url: Optional[str] = None
    token_url: Optional[str] = None
    scopes: List[str] = field(default_factory=list)
    # custom: a raw Ruby `apply` lambda body provided by the user
    apply: Optional[str] = None

    @classmethod
    def from_dict(cls, data: Optional[Dict[str, Any]]) -> "Auth":
        if not data:
            return cls()
        auth_type = AuthType.from_value(data.get("type"))
        scopes = data.get("scopes") or []
        if isinstance(scopes, str):
            scopes = [s.strip() for s in scopes.split(",") if s.strip()]
        return cls(
            type=auth_type,
            header_name=data.get("header_name", "Authorization"),
            prefix=data.get("prefix", "Bearer " if auth_type == AuthType.BEARER else ""),
            authorization_url=data.get("authorization_url"),
            token_url=data.get("token_url"),
            scopes=list(scopes),
            apply=data.get("apply"),
        )


@dataclass
class Action:
    name: str
    title: Optional[str] = None
    description: Optional[str] = None
    http_method: str = "get"
    path: str = "/"
    input_fields: List[Field] = field(default_factory=list)
    output_fields: List[Field] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.name = to_identifier(self.name) or self.name
        self.http_method = self.http_method.strip().lower()
        if self.http_method not in {"get", "post", "put", "patch", "delete"}:
            raise SpecError(
                f"Unsupported HTTP method {self.http_method!r} for action {self.name!r}."
            )
        if self.title is None:
            self.title = humanize(self.name)

    @property
    def path_params(self) -> List[str]:
        return re.findall(r"\{([^}]+)\}", self.path)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Action":
        if "name" not in data:
            raise SpecError(f"Action is missing required key 'name': {data!r}")
        inputs = [Field.from_dict(f) for f in data.get("input", data.get("input_fields", []))]
        outputs = [Field.from_dict(f) for f in data.get("output", data.get("output_fields", []))]
        return cls(
            name=data["name"],
            title=data.get("title"),
            description=data.get("description"),
            http_method=data.get("method", data.get("http_method", "get")),
            path=data.get("path", "/"),
            input_fields=inputs,
            output_fields=outputs,
        )


@dataclass
class Connector:
    title: str
    identifier: str
    base_uri: str = ""
    description: Optional[str] = None
    auth: Auth = field(default_factory=Auth)
    actions: List[Action] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.identifier = to_identifier(self.identifier) or to_identifier(self.title)
        self._validate()

    def _validate(self) -> None:
        if not self.title:
            raise SpecError("Connector 'title' is required.")
        names = [a.name for a in self.actions]
        dupes = {n for n in names if names.count(n) > 1}
        if dupes:
            raise SpecError(
                f"Duplicate action names after normalization: {', '.join(sorted(dupes))}."
            )
        if self.auth.type == AuthType.OAUTH2 and not self.auth.token_url:
            raise SpecError("OAuth2 auth requires a 'token_url'.")

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Connector":
        if not isinstance(data, dict):
            raise SpecError("Connector spec must be a mapping/object.")
        title = data.get("title") or data.get("name")
        if not title:
            raise SpecError("Connector spec must define 'title' (or 'name').")
        identifier = data.get("identifier") or title
        return cls(
            title=title,
            identifier=identifier,
            base_uri=data.get("base_uri", data.get("base_url", "")),
            description=data.get("description"),
            auth=Auth.from_dict(data.get("auth") or data.get("authorization")),
            actions=[Action.from_dict(a) for a in data.get("actions", [])],
        )
