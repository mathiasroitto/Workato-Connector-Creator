"""Render a :class:`~workato_connector_creator.models.Connector` into Ruby.

The output is a ``connector.rb`` file compatible with the Workato Connector
SDK (https://docs.workato.com/developing-connectors/sdk.html). The emitter is
intentionally dependency-free: it builds the Ruby source as plain text so the
generated indentation and structure stay predictable and review-friendly.
"""

from __future__ import annotations

import re
from typing import List

from .models import Action, AuthType, Connector, Field

IND = "  "  # Ruby convention: two-space indentation.


def _rb_string(value: str) -> str:
    """Return a double-quoted Ruby string literal for ``value``."""
    escaped = (
        str(value)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("#{", "\\#{")
        .replace("\n", "\\n")
    )
    return f'"{escaped}"'


def _interpolated_path(path: str) -> str:
    """Turn ``/users/{id}`` into a Ruby string with ``#{input['id']}``."""
    def repl(match: "re.Match[str]") -> str:
        from .models import to_identifier

        key = to_identifier(match.group(1))
        return f"#{{input['{key}']}}"

    body = re.sub(r"\{([^}]+)\}", repl, path)
    # Escape double quotes but keep our interpolations intact.
    body = body.replace('"', '\\"')
    return f'"{body}"'


def _render_fields(fields: List[Field], indent: int) -> List[str]:
    pad = IND * indent
    inner = IND * (indent + 1)
    if not fields:
        return [f"{pad}[]"]
    lines = [f"{pad}["]
    for i, fld in enumerate(fields):
        lines.append(f"{inner}{{")
        attrs = [
            f"{inner}{IND}name: {_rb_string(fld.name)}",
            f"{inner}{IND}label: {_rb_string(fld.label)}",
            f"{inner}{IND}type: {_rb_string(fld.type)}",
        ]
        if fld.control_type:
            attrs.append(f"{inner}{IND}control_type: {_rb_string(fld.control_type)}")
        if fld.hint:
            attrs.append(f"{inner}{IND}hint: {_rb_string(fld.hint)}")
        attrs.append(f"{inner}{IND}optional: {'true' if fld.optional else 'false'}")
        lines.append(",\n".join(attrs))
        suffix = "}," if i < len(fields) - 1 else "}"
        lines.append(f"{inner}{suffix}")
    lines.append(f"{pad}]")
    return lines


def _render_authorization(conn: Connector, indent: int) -> List[str]:
    pad = IND * indent
    inner = IND * (indent + 1)
    auth = conn.auth
    lines: List[str] = []

    if auth.type == AuthType.NONE:
        lines.append(f"{pad}authorization: {{")
        lines.append(f'{inner}type: "none"')
        lines.append(f"{pad}}},")
        return lines

    if auth.type == AuthType.BASIC:
        lines.append(f"{pad}authorization: {{")
        lines.append(f'{inner}type: "basic_auth",')
        lines.append(f"{inner}apply: lambda do |connection|")
        lines.append(f"{inner}{IND}user(connection['username'])")
        lines.append(f"{inner}{IND}password(connection['password'])")
        lines.append(f"{inner}end")
        lines.append(f"{pad}}},")
        return lines

    if auth.type in (AuthType.API_KEY, AuthType.BEARER):
        header = auth.header_name or "Authorization"
        prefix = auth.prefix or ""
        lines.append(f"{pad}authorization: {{")
        lines.append(f'{inner}type: "custom_auth",')
        lines.append(f"{inner}apply: lambda do |connection|")
        lines.append(
            f"{inner}{IND}headers({_rb_string(header)} => "
            f'"{prefix}#{{connection[\'api_key\']}}")'
        )
        lines.append(f"{inner}end")
        lines.append(f"{pad}}},")
        return lines

    if auth.type == AuthType.OAUTH2:
        lines.append(f"{pad}authorization: {{")
        lines.append(f'{inner}type: "oauth2",')
        lines.append(f"{inner}authorization_url: lambda do |connection|")
        scope = " ".join(auth.scopes)
        if auth.authorization_url:
            if scope:
                lines.append(
                    f"{inner}{IND}{_rb_string(auth.authorization_url)} + "
                    f'"?scope=" + {_rb_string(scope)}'
                )
            else:
                lines.append(f"{inner}{IND}{_rb_string(auth.authorization_url)}")
        else:
            lines.append(f'{inner}{IND}"https://example.com/oauth/authorize"')
        lines.append(f"{inner}end,")
        lines.append(f"{inner}token_url: lambda do |connection|")
        lines.append(f"{inner}{IND}{_rb_string(auth.token_url)}")
        lines.append(f"{inner}end,")
        lines.append(f"{inner}client_id: lambda do |connection|")
        lines.append(f"{inner}{IND}connection['client_id']")
        lines.append(f"{inner}end,")
        lines.append(f"{inner}client_secret: lambda do |connection|")
        lines.append(f"{inner}{IND}connection['client_secret']")
        lines.append(f"{inner}end,")
        lines.append(f"{inner}apply: lambda do |connection, access_token|")
        lines.append(f'{inner}{IND}headers("Authorization": "Bearer #{{access_token}}")')
        lines.append(f"{inner}end")
        lines.append(f"{pad}}},")
        return lines

    # custom
    lines.append(f"{pad}authorization: {{")
    lines.append(f'{inner}type: "custom_auth",')
    lines.append(f"{inner}apply: lambda do |connection|")
    if auth.apply:
        for raw in auth.apply.splitlines():
            lines.append(f"{inner}{IND}{raw}")
    else:
        lines.append(f"{inner}{IND}# TODO: apply your authentication here")
    lines.append(f"{inner}end")
    lines.append(f"{pad}}},")
    return lines


def _connection_fields(conn: Connector) -> List[Field]:
    auth = conn.auth
    if auth.type == AuthType.BASIC:
        return [
            Field(name="username", label="Username", optional=False),
            Field(
                name="password",
                label="Password",
                optional=False,
                control_type="password",
            ),
        ]
    if auth.type in (AuthType.API_KEY, AuthType.BEARER):
        return [
            Field(
                name="api_key",
                label="API key",
                optional=False,
                control_type="password",
                hint="Provided by the API vendor.",
            )
        ]
    if auth.type == AuthType.OAUTH2:
        return [
            Field(name="client_id", label="Client ID", optional=False),
            Field(
                name="client_secret",
                label="Client secret",
                optional=False,
                control_type="password",
            ),
        ]
    return []


def _render_connection(conn: Connector, indent: int) -> List[str]:
    pad = IND * indent
    inner = IND * (indent + 1)
    lines = [f"{pad}connection: {{"]
    lines.append(f"{inner}fields:")
    lines.extend(_render_fields(_connection_fields(conn), indent + 2))
    lines[-1] = lines[-1] + ","
    lines.extend(_render_authorization(conn, indent + 1))
    if conn.base_uri:
        lines.append(f"{inner}base_uri: lambda do |connection|")
        lines.append(f"{inner}{IND}{_rb_string(conn.base_uri)}")
        lines.append(f"{inner}end")
    else:
        # Drop the trailing comma from authorization when base_uri is absent.
        for i in range(len(lines) - 1, -1, -1):
            if lines[i].endswith("},"):
                lines[i] = lines[i][:-1]
                break
    lines.append(f"{pad}}},")
    return lines


def _render_test(conn: Connector, indent: int) -> List[str]:
    pad = IND * indent
    inner = IND * (indent + 1)
    lines = [f"{pad}test: lambda do |connection|"]
    test_action = next(
        (a for a in conn.actions if a.http_method == "get" and not a.path_params),
        None,
    )
    if test_action:
        lines.append(f"{inner}get({_interpolated_path(test_action.path)})")
    else:
        lines.append(f'{inner}# TODO: call a lightweight endpoint to validate credentials')
        lines.append(f"{inner}true")
    lines.append(f"{pad}end,")
    return lines


def _hash_segment(method: str, fields: List[Field], indent: int) -> List[str]:
    """Render a ``payload(...)`` / ``params(...)`` chained call (no leading dot)."""
    pad = IND * indent
    seg = [f"{pad}{method}("]
    for i, fld in enumerate(fields):
        comma = "," if i < len(fields) - 1 else ""
        seg.append(f"{pad}{IND}{fld.name}: input[{_rb_string(fld.name)}]{comma}")
    seg.append(f"{pad})")
    return seg


def _render_execute(action: Action, indent: int) -> List[str]:
    pad = IND * indent
    inner = IND * (indent + 1)
    lines = [f"{pad}execute: lambda do |connection, input|"]

    query_fields = [f for f in action.input_fields if f.location == "query"]
    body_fields = [
        f
        for f in action.input_fields
        if f.location not in ("query", "path", "header")
    ]

    call = f"{action.http_method}({_interpolated_path(action.path)})"
    segments: List[List[str]] = []

    if action.http_method in ("post", "put", "patch") and body_fields:
        segments.append(_hash_segment("payload", body_fields, indent + 1))
    if query_fields:
        segments.append(_hash_segment("params", query_fields, indent + 1))

    if not segments:
        lines.append(f"{inner}{call}")
    else:
        # Trailing-dot method chaining: append `.` to the previous line, then
        # add the next chained segment indented one level deeper.
        body = [f"{inner}{call}"]
        for seg in segments:
            body[-1] = body[-1] + "."
            body.extend(seg)
        lines.extend(body)
    lines.append(f"{pad}end")
    return lines


def _render_action(action: Action, indent: int, last: bool) -> List[str]:
    pad = IND * indent
    inner = IND * (indent + 1)
    lines = [f"{pad}{action.name}: {{"]
    lines.append(f"{inner}title: {_rb_string(action.title)},")
    if action.description:
        lines.append(f"{inner}description: {_rb_string(action.description)},")
    lines.append(f"{inner}input_fields: lambda do |object_definitions|")
    lines.extend(_render_fields(action.input_fields, indent + 2))
    lines.append(f"{inner}end,")
    lines.extend(_render_execute(action, indent + 1))
    lines[-1] = lines[-1] + ","
    lines.append(f"{inner}output_fields: lambda do |object_definitions|")
    lines.extend(_render_fields(action.output_fields, indent + 2))
    lines.append(f"{inner}end")
    lines.append(f"{pad}}}{'' if last else ','}")
    return lines


def _render_actions(conn: Connector, indent: int) -> List[str]:
    pad = IND * indent
    lines = [f"{pad}actions: {{"]
    for i, action in enumerate(conn.actions):
        lines.extend(_render_action(action, indent + 1, last=(i == len(conn.actions) - 1)))
    lines.append(f"{pad}}},")
    return lines


def render_connector(conn: Connector) -> str:
    """Render ``conn`` into a complete ``connector.rb`` source string."""
    lines: List[str] = []
    lines.append("# frozen_string_literal: true")
    lines.append("#")
    lines.append(f"# {conn.title} - Workato custom connector")
    if conn.description:
        lines.append(f"# {conn.description}")
    lines.append("#")
    lines.append("# Generated by workato-connector-creator.")
    lines.append("# Review and customize before deploying with the Workato Connector SDK.")
    lines.append("{")
    lines.append(f"{IND}title: {_rb_string(conn.title)},")
    lines.append("")
    lines.extend(_render_connection(conn, 1))
    lines.append("")
    lines.extend(_render_test(conn, 1))
    lines.append("")
    lines.extend(_render_actions(conn, 1))
    lines.append("")
    lines.append(f"{IND}triggers: {{}},")
    lines.append("")
    lines.append(f"{IND}object_definitions: {{}},")
    lines.append("")
    lines.append(f"{IND}pick_lists: {{}},")
    lines.append("")
    lines.append(f"{IND}methods: {{}}")
    lines.append("}")
    lines.append("")
    return "\n".join(lines)
