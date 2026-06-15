from pathlib import Path

from click.testing import CliRunner

from workato_connector_creator.cli import main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "petstore_openapi.yaml"


def test_init_scaffolds_project(tmp_path):
    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path):
        result = runner.invoke(main, ["init", "My Cool API"])
        assert result.exit_code == 0, result.output
        target = Path("my_cool_api")
        assert (target / "connector_spec.yaml").exists()
        assert (target / "Gemfile").exists()
        assert (target / "README.md").exists()
        spec = (target / "connector_spec.yaml").read_text()
        assert "My Cool API" in spec


def test_generate_writes_connector(tmp_path):
    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path):
        Path("spec.yaml").write_text(
            "title: T\nbase_uri: https://x\nauth:\n  type: none\n"
            "actions:\n  - name: ping\n    method: get\n    path: /ping\n"
        )
        result = runner.invoke(main, ["generate", "spec.yaml", "-o", "out.rb"])
        assert result.exit_code == 0, result.output
        out = Path("out.rb").read_text()
        assert 'title: "T"' in out
        assert "ping: {" in out


def test_validate_reports_error_on_bad_spec(tmp_path):
    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path):
        Path("bad.yaml").write_text("actions: []\n")
        result = runner.invoke(main, ["validate", "bad.yaml"])
        assert result.exit_code != 0
        assert "title" in result.output.lower()


def test_validate_ok(tmp_path):
    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path):
        Path("ok.yaml").write_text("title: Good\nactions: []\n")
        result = runner.invoke(main, ["validate", "ok.yaml"])
        assert result.exit_code == 0
        assert "OK" in result.output


def test_from_openapi_command(tmp_path):
    runner = CliRunner()
    with runner.isolated_filesystem(temp_dir=tmp_path):
        result = runner.invoke(
            main,
            ["from-openapi", str(EXAMPLE), "-o", "out.rb", "--emit-spec", "spec.yaml"],
        )
        assert result.exit_code == 0, result.output
        assert Path("out.rb").exists()
        assert Path("spec.yaml").exists()
        assert "Imported 4 action(s)" in result.output
