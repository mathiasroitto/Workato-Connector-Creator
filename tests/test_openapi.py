from pathlib import Path

import yaml

from workato_connector_creator.io_utils import load_document
from workato_connector_creator.models import AuthType
from workato_connector_creator.openapi import connector_from_openapi

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "petstore_openapi.yaml"


def test_import_example_petstore():
    doc = load_document(str(EXAMPLE))
    conn = connector_from_openapi(doc)
    assert conn.title == "Petstore"
    assert conn.base_uri == "https://petstore.example.com/v1"
    assert conn.auth.type == AuthType.BEARER
    names = {a.name for a in conn.actions}
    assert {"list_pets", "create_pet", "get_pet_by_id", "delete_pet"} <= names


def test_path_and_query_params_locations():
    doc = load_document(str(EXAMPLE))
    conn = connector_from_openapi(doc)
    get_by_id = next(a for a in conn.actions if a.name == "get_pet_by_id")
    pet_id = next(f for f in get_by_id.input_fields if f.name == "pet_id")
    assert pet_id.location == "path"
    assert pet_id.optional is False

    list_pets = next(a for a in conn.actions if a.name == "list_pets")
    limit = next(f for f in list_pets.input_fields if f.name == "limit")
    assert limit.location == "query"
    assert limit.type == "integer"


def test_request_body_and_ref_resolution():
    doc = load_document(str(EXAMPLE))
    conn = connector_from_openapi(doc)
    create = next(a for a in conn.actions if a.name == "create_pet")
    body_names = {f.name for f in create.input_fields}
    assert {"id", "name", "tag", "created_at"} <= body_names
    created_at = next(f for f in create.input_fields if f.name == "created_at")
    assert created_at.type == "date_time"


def test_swagger_v2_minimal():
    doc = {
        "swagger": "2.0",
        "info": {"title": "Legacy"},
        "host": "legacy.example.com",
        "basePath": "/api",
        "schemes": ["https"],
        "securityDefinitions": {"key": {"type": "apiKey", "name": "X-Api-Key", "in": "header"}},
        "paths": {
            "/widgets": {
                "get": {
                    "operationId": "listWidgets",
                    "responses": {"200": {"description": "ok"}},
                }
            }
        },
    }
    conn = connector_from_openapi(doc)
    assert conn.base_uri == "https://legacy.example.com/api"
    assert conn.auth.type == AuthType.API_KEY
    assert conn.auth.header_name == "X-Api-Key"
    assert conn.actions[0].name == "list_widgets"


def test_operation_name_fallback_without_operation_id():
    doc = {
        "openapi": "3.0.0",
        "info": {"title": "NoIds"},
        "paths": {
            "/foo/bar": {"get": {"responses": {"200": {"description": "ok"}}}},
        },
    }
    conn = connector_from_openapi(doc)
    assert conn.actions[0].name == "get_foo_bar"
