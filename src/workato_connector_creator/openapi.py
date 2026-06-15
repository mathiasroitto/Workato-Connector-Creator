"""Import an OpenAPI (3.x) or Swagger (2.0) document into a Connector model.

This is a pragmatic importer: it resolves local ``$ref`` references, maps
operations to Workato actions, and derives input/output fields from
parameters, request bodies and the primary success response. It does not aim
to cover every nook of the OpenAPI spec, but produces a solid starting point
that you can refine by hand.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .models import (
    Action,
    Auth,
    AuthType,
    Connector,
    Field,
    SpecError,
    humanize,
    to_identifier,
)

_HTTP_METHODS = ("get", "post", "put", "patch", "delete")


class OpenAPIImporter:
    def __init__(self, document: Dict[str, Any]):
        if not isinstance(document, dict):
            raise SpecError("OpenAPI document must be a mapping/object.")
        self.doc = document
        self.is_v2 = str(document.get("swagger", "")).startswith("2")

    # -- $ref resolution ---------------------------------------------------
    def _resolve(self, node: Any, _depth: int = 0) -> Any:
        if _depth > 50:
            return node
        if isinstance(node, dict) and "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                return {k: v for k, v in node.items() if k != "$ref"}
            target: Any = self.doc
            for part in ref[2:].split("/"):
                part = part.replace("~1", "/").replace("~0", "~")
                if not isinstance(target, dict) or part not in target:
                    return {}
                target = target[part]
            return self._resolve(target, _depth + 1)
        return node

    # -- base URI ----------------------------------------------------------
    def _base_uri(self) -> str:
        if self.is_v2:
            schemes = self.doc.get("schemes") or ["https"]
            host = self.doc.get("host", "")
            base_path = self.doc.get("basePath", "")
            if host:
                return f"{schemes[0]}://{host}{base_path}"
            return ""
        servers = self.doc.get("servers") or []
        if servers and isinstance(servers[0], dict):
            return str(servers[0].get("url", "")).rstrip("/")
        return ""

    # -- security ----------------------------------------------------------
    def _auth(self) -> Auth:
        if self.is_v2:
            schemes = self.doc.get("securityDefinitions") or {}
        else:
            schemes = (self.doc.get("components") or {}).get("securitySchemes") or {}
        for scheme in schemes.values():
            scheme = self._resolve(scheme)
            stype = str(scheme.get("type", "")).lower()
            if stype == "oauth2":
                flows = scheme.get("flows") or {}
                flow = (
                    flows.get("authorizationCode")
                    or flows.get("implicit")
                    or flows.get("clientCredentials")
                    or flows.get("password")
                    or {}
                )
                scopes = list((flow.get("scopes") or scheme.get("scopes") or {}).keys())
                return Auth(
                    type=AuthType.OAUTH2,
                    authorization_url=flow.get("authorizationUrl")
                    or scheme.get("authorizationUrl"),
                    token_url=flow.get("tokenUrl") or scheme.get("tokenUrl"),
                    scopes=scopes,
                )
            if stype == "basic" or (stype == "http" and scheme.get("scheme") == "basic"):
                return Auth(type=AuthType.BASIC)
            if stype == "http" and scheme.get("scheme") == "bearer":
                return Auth(type=AuthType.BEARER, prefix="Bearer ")
            if stype == "apikey":
                return Auth(
                    type=AuthType.API_KEY,
                    header_name=scheme.get("name", "Authorization"),
                )
        return Auth(type=AuthType.NONE)

    # -- schema -> fields --------------------------------------------------
    def _schema_type(self, schema: Dict[str, Any]) -> str:
        t = schema.get("type")
        if isinstance(t, list):
            t = next((x for x in t if x != "null"), "string")
        fmt = schema.get("format")
        if t == "string" and fmt in ("date-time", "date"):
            return "date_time" if fmt == "date-time" else "date"
        if t == "integer":
            return "integer"
        if t == "number":
            return "number"
        if t == "boolean":
            return "boolean"
        if t == "array":
            return "array"
        if t == "object" or "properties" in schema:
            return "object"
        return "string"

    def _fields_from_schema(self, schema: Dict[str, Any]) -> List[Field]:
        schema = self._resolve(schema)
        if not isinstance(schema, dict):
            return []
        # Unwrap arrays to their item object.
        if schema.get("type") == "array" and "items" in schema:
            schema = self._resolve(schema["items"])
        props = schema.get("properties") or {}
        required = set(schema.get("required") or [])
        fields: List[Field] = []
        for name, prop in props.items():
            prop = self._resolve(prop)
            fields.append(
                Field(
                    name=name,
                    type=self._schema_type(prop),
                    label=humanize(name),
                    optional=name not in required,
                    hint=prop.get("description"),
                    location="body",
                )
            )
        return fields

    def _input_from_parameters(self, params: List[Dict[str, Any]]) -> List[Field]:
        fields: List[Field] = []
        for param in params:
            param = self._resolve(param)
            location = param.get("in", "query")
            if location == "header" and param.get("name", "").lower() in (
                "authorization",
                "content-type",
                "accept",
            ):
                continue
            schema = self._resolve(param.get("schema") or {})
            ptype = self._schema_type(schema) if schema else self._schema_type(param)
            fields.append(
                Field(
                    name=param.get("name", "param"),
                    type=ptype,
                    label=humanize(param.get("name", "param")),
                    optional=not bool(param.get("required", False)),
                    hint=param.get("description"),
                    location="path" if location == "path" else location,
                )
            )
        return fields

    def _request_body_fields(self, operation: Dict[str, Any]) -> List[Field]:
        if self.is_v2:
            return []  # body params handled via parameters with in: body below.
        body = self._resolve(operation.get("requestBody") or {})
        content = body.get("content") or {}
        media = content.get("application/json") or next(iter(content.values()), {})
        schema = self._resolve(media.get("schema") or {}) if media else {}
        return self._fields_from_schema(schema) if schema else []

    def _v2_body_fields(self, params: List[Dict[str, Any]]) -> List[Field]:
        for param in params:
            param = self._resolve(param)
            if param.get("in") == "body":
                return self._fields_from_schema(param.get("schema") or {})
        return []

    def _output_fields(self, operation: Dict[str, Any]) -> List[Field]:
        responses = operation.get("responses") or {}
        success = None
        for code in ("200", "201", "202", "2XX", "default"):
            if code in responses:
                success = self._resolve(responses[code])
                break
        if not success:
            return []
        if self.is_v2:
            schema = self._resolve(success.get("schema") or {})
            return self._fields_from_schema(schema) if schema else []
        content = success.get("content") or {}
        media = content.get("application/json") or next(iter(content.values()), {})
        schema = self._resolve(media.get("schema") or {}) if media else {}
        return self._fields_from_schema(schema) if schema else []

    # -- actions -----------------------------------------------------------
    def _actions(self) -> List[Action]:
        actions: List[Action] = []
        seen: set = set()
        paths = self.doc.get("paths") or {}
        for path, path_item in paths.items():
            path_item = self._resolve(path_item)
            if not isinstance(path_item, dict):
                continue
            shared_params = path_item.get("parameters") or []
            for method in _HTTP_METHODS:
                operation = path_item.get(method)
                if not isinstance(operation, dict):
                    continue
                name = self._operation_name(operation, method, path, seen)
                seen.add(name)
                params = list(shared_params) + list(operation.get("parameters") or [])
                inputs = self._input_from_parameters(params)
                if self.is_v2:
                    inputs += self._v2_body_fields(params)
                else:
                    inputs += self._request_body_fields(operation)
                actions.append(
                    Action(
                        name=name,
                        title=operation.get("summary") or humanize(name),
                        description=operation.get("description"),
                        http_method=method,
                        path=path,
                        input_fields=inputs,
                        output_fields=self._output_fields(operation),
                    )
                )
        return actions

    def _operation_name(
        self, operation: Dict[str, Any], method: str, path: str, seen: set
    ) -> str:
        base = operation.get("operationId")
        if not base:
            # Build from method + path segments, ignoring path params.
            segments = [
                seg for seg in path.split("/") if seg and not seg.startswith("{")
            ]
            base = f"{method}_" + "_".join(segments) if segments else method
        name = to_identifier(base)
        candidate = name
        counter = 2
        while candidate in seen:
            candidate = f"{name}_{counter}"
            counter += 1
        return candidate

    def to_connector(self) -> Connector:
        info = self.doc.get("info") or {}
        title = info.get("title") or "Imported Connector"
        return Connector(
            title=title,
            identifier=to_identifier(title),
            base_uri=self._base_uri(),
            description=info.get("description"),
            auth=self._auth(),
            actions=self._actions(),
        )


def connector_from_openapi(document: Dict[str, Any]) -> Connector:
    """Convenience wrapper around :class:`OpenAPIImporter`."""
    return OpenAPIImporter(document).to_connector()
