import shutil
import subprocess

import pytest

from workato_connector_creator.generator import render_connector
from workato_connector_creator.models import (
    Action,
    Auth,
    AuthType,
    Connector,
    Field,
)


def _connector(**overrides):
    base = dict(
        title="Test API",
        identifier="test_api",
        base_uri="https://api.test.com",
        auth=Auth(type=AuthType.API_KEY),
        actions=[
            Action(
                name="get_thing",
                http_method="get",
                path="/things/{id}",
                input_fields=[Field(name="id", optional=False, location="path")],
                output_fields=[Field(name="id"), Field(name="name")],
            ),
            Action(
                name="create_thing",
                http_method="post",
                path="/things",
                input_fields=[
                    Field(name="name", optional=False),
                    Field(name="limit", type="integer", location="query"),
                ],
            ),
        ],
    )
    base.update(overrides)
    return Connector(**base)


def test_render_contains_core_blocks():
    rb = render_connector(_connector())
    assert 'title: "Test API"' in rb
    assert "connection: {" in rb
    assert "test: lambda do |connection|" in rb
    assert "actions: {" in rb
    assert "get_thing: {" in rb
    assert "create_thing: {" in rb
    assert "triggers: {}" in rb
    assert "object_definitions: {}" in rb


def test_render_path_interpolation_and_chaining():
    rb = render_connector(_connector())
    assert "get(\"/things/#{input['id']}\")" in rb
    # POST body field rendered as payload, query field as params.
    assert ".\n" in rb
    assert "payload(" in rb
    assert "params(" in rb
    assert 'name: input["name"]' in rb
    assert 'limit: input["limit"]' in rb


def test_render_api_key_authorization():
    rb = render_connector(_connector())
    assert 'type: "custom_auth"' in rb
    assert 'headers("Authorization" =>' in rb
    assert 'name: "api_key"' in rb


def test_render_basic_auth():
    rb = render_connector(_connector(auth=Auth(type=AuthType.BASIC)))
    assert 'type: "basic_auth"' in rb
    assert "user(connection['username'])" in rb
    assert "password(connection['password'])" in rb


def test_render_oauth2():
    conn = _connector(
        auth=Auth(
            type=AuthType.OAUTH2,
            authorization_url="https://x/auth",
            token_url="https://x/token",
            scopes=["read", "write"],
        )
    )
    rb = render_connector(conn)
    assert 'type: "oauth2"' in rb
    assert "token_url: lambda do |connection|" in rb
    assert "client_id" in rb


def test_render_no_base_uri_omits_block():
    rb = render_connector(_connector(base_uri=""))
    assert "base_uri:" not in rb


@pytest.mark.skipif(shutil.which("ruby") is None, reason="ruby not installed")
@pytest.mark.parametrize(
    "auth",
    [
        Auth(type=AuthType.NONE),
        Auth(type=AuthType.BASIC),
        Auth(type=AuthType.API_KEY),
        Auth(type=AuthType.BEARER, prefix="Bearer "),
        Auth(type=AuthType.OAUTH2, token_url="https://x/token", authorization_url="https://x/a"),
    ],
)
def test_generated_ruby_is_valid_syntax(tmp_path, auth):
    rb = render_connector(_connector(auth=auth))
    f = tmp_path / "connector.rb"
    f.write_text(rb, encoding="utf-8")
    result = subprocess.run(
        ["ruby", "-c", str(f)], capture_output=True, text=True
    )
    assert result.returncode == 0, result.stderr
