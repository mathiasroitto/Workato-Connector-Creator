import pytest

from workato_connector_creator.models import (
    Action,
    Auth,
    AuthType,
    Connector,
    Field,
    SpecError,
    humanize,
    to_identifier,
)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("Get User", "get_user"),
        ("getUserById", "get_user_by_id"),
        ("HTTP-Request", "http_request"),
        ("  spaced  ", "spaced"),
        ("123abc", "_123abc"),
        ("already_snake", "already_snake"),
    ],
)
def test_to_identifier(raw, expected):
    assert to_identifier(raw) == expected


def test_humanize():
    assert humanize("created_at") == "Created At"
    assert humanize("getUserById") == "Get User By Id"


def test_field_defaults_and_type_mapping():
    f = Field.from_dict({"name": "myField", "type": "object"})
    assert f.name == "my_field"
    assert f.label == "My Field"
    assert f.type == "object"
    assert f.optional is True

    # Unknown types fall back to string.
    assert Field.from_dict({"name": "x", "type": "weird"}).type == "string"


def test_field_from_string():
    f = Field.from_dict("foo")
    assert f.name == "foo"
    assert f.type == "string"


def test_action_requires_supported_method():
    with pytest.raises(SpecError):
        Action(name="bad", http_method="options")


def test_action_path_params():
    a = Action(name="get", path="/users/{userId}/posts/{postId}")
    assert a.path_params == ["userId", "postId"]


def test_auth_from_dict_bearer_prefix_default():
    auth = Auth.from_dict({"type": "bearer"})
    assert auth.type == AuthType.BEARER
    assert auth.prefix == "Bearer "


def test_auth_unknown_type_raises():
    with pytest.raises(SpecError):
        Auth.from_dict({"type": "telepathy"})


def test_connector_requires_title():
    with pytest.raises(SpecError):
        Connector.from_dict({"actions": []})


def test_connector_duplicate_action_names():
    data = {
        "title": "T",
        "actions": [
            {"name": "Get User", "method": "get", "path": "/a"},
            {"name": "get_user", "method": "get", "path": "/b"},
        ],
    }
    with pytest.raises(SpecError):
        Connector.from_dict(data)


def test_oauth2_requires_token_url():
    with pytest.raises(SpecError):
        Connector.from_dict(
            {"title": "T", "auth": {"type": "oauth2", "authorization_url": "x"}}
        )


def test_connector_from_dict_full():
    conn = Connector.from_dict(
        {
            "title": "Example",
            "base_url": "https://api.example.com",
            "auth": {"type": "api_key"},
            "actions": [{"name": "ping", "method": "get", "path": "/ping"}],
        }
    )
    assert conn.identifier == "example"
    assert conn.base_uri == "https://api.example.com"
    assert conn.auth.type == AuthType.API_KEY
    assert conn.actions[0].name == "ping"
