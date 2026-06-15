"""Command line interface for workato-connector-creator."""

from __future__ import annotations

import sys
from importlib import resources
from pathlib import Path
from typing import Optional

import click

from . import __version__
from .generator import render_connector
from .io_utils import load_document
from .models import Connector, SpecError
from .openapi import connector_from_openapi


def _read_template(name: str) -> str:
    return resources.files("workato_connector_creator.templates").joinpath(name).read_text(
        encoding="utf-8"
    )


def _write_output(content: str, output: Optional[str]) -> None:
    if output and output != "-":
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        click.secho(f"Wrote {path}", fg="green")
    else:
        click.echo(content)


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="workato-connector-creator")
def main() -> None:
    """Automate the creation of Workato custom connectors."""


@main.command()
@click.argument("name")
@click.option(
    "--dir",
    "directory",
    default=None,
    help="Target directory (defaults to a slug of NAME).",
)
def init(name: str, directory: Optional[str]) -> None:
    """Scaffold a new connector project (spec + Gemfile + README)."""
    from .models import to_identifier

    slug = to_identifier(name) or "connector"
    target = Path(directory or slug)
    target.mkdir(parents=True, exist_ok=True)

    spec_text = _read_template("connector_spec.yaml")
    spec_text = spec_text.replace("My API Connector", name).replace("my_api", slug)
    (target / "connector_spec.yaml").write_text(spec_text, encoding="utf-8")
    (target / "Gemfile").write_text(_read_template("Gemfile"), encoding="utf-8")

    readme = (
        f"# {name}\n\n"
        "Workato custom connector project scaffolded by "
        "[workato-connector-creator](https://github.com/mathiasroitto/Workato-Connector-Creator).\n\n"
        "## Generate the connector\n\n"
        "```bash\n"
        "workato-connector-creator generate connector_spec.yaml -o connector.rb\n"
        "```\n\n"
        "## Test with the Workato Connector SDK\n\n"
        "```bash\n"
        "bundle install\n"
        "bundle exec workato exec test\n"
        "```\n"
    )
    (target / "README.md").write_text(readme, encoding="utf-8")

    click.secho(f"Scaffolded connector project in {target}/", fg="green")
    click.echo("Next steps:")
    click.echo(f"  1. Edit {target}/connector_spec.yaml")
    click.echo(
        f"  2. Run: workato-connector-creator generate {target}/connector_spec.yaml "
        f"-o {target}/connector.rb"
    )


@main.command()
@click.argument("spec", type=click.Path())
@click.option("-o", "--output", default="connector.rb", help="Output path ('-' for stdout).")
def generate(spec: str, output: str) -> None:
    """Generate connector.rb from a connector SPEC (YAML or JSON)."""
    try:
        data = load_document(spec)
        connector = Connector.from_dict(data)
    except SpecError as exc:
        raise click.ClickException(str(exc)) from exc
    _write_output(render_connector(connector), output)


@main.command(name="from-openapi")
@click.argument("openapi", type=click.Path())
@click.option("-o", "--output", default="connector.rb", help="Output path ('-' for stdout).")
@click.option(
    "--emit-spec",
    type=click.Path(),
    default=None,
    help="Also write the intermediate connector spec (YAML) to this path.",
)
def from_openapi(openapi: str, output: str, emit_spec: Optional[str]) -> None:
    """Generate connector.rb from an OpenAPI 3.x / Swagger 2.0 document."""
    try:
        document = load_document(openapi)
        connector = connector_from_openapi(document)
    except SpecError as exc:
        raise click.ClickException(str(exc)) from exc

    if emit_spec:
        _write_spec(connector, emit_spec)

    click.secho(
        f"Imported {len(connector.actions)} action(s) from {openapi}.", fg="cyan"
    )
    _write_output(render_connector(connector), output)


@main.command()
@click.argument("spec", type=click.Path())
def validate(spec: str) -> None:
    """Validate a connector SPEC without generating output."""
    try:
        data = load_document(spec)
        connector = Connector.from_dict(data)
    except SpecError as exc:
        raise click.ClickException(str(exc)) from exc
    click.secho(
        f"OK: '{connector.title}' with {len(connector.actions)} action(s).", fg="green"
    )


def _write_spec(connector: Connector, path: str) -> None:
    import yaml

    spec = {
        "title": connector.title,
        "identifier": connector.identifier,
        "base_uri": connector.base_uri,
        "description": connector.description,
        "auth": {"type": connector.auth.type.value},
        "actions": [
            {
                "name": a.name,
                "title": a.title,
                "method": a.http_method,
                "path": a.path,
                "input": [
                    {"name": f.name, "type": f.type, "optional": f.optional, "location": f.location}
                    for f in a.input_fields
                ],
                "output": [
                    {"name": f.name, "type": f.type} for f in a.output_fields
                ],
            }
            for a in connector.actions
        ],
    }
    Path(path).write_text(
        yaml.safe_dump(spec, sort_keys=False, allow_unicode=True), encoding="utf-8"
    )
    click.secho(f"Wrote spec {path}", fg="green")


if __name__ == "__main__":
    sys.exit(main())
