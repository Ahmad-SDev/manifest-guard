import json
from pathlib import Path

from manifest_guard.cli import main
from manifest_guard.loader import parse

EXAMPLES = Path(__file__).parent.parent / "examples"


def test_good_example_passes(capsys):
    assert main([str(EXAMPLES / "good.yaml")]) == 0
    assert "No problems found in 2 workload(s)." in capsys.readouterr().out


def test_bad_example_fails_with_errors(capsys):
    assert main([str(EXAMPLES / "bad.yaml"), "--format", "json"]) == 1
    report = json.loads(capsys.readouterr().out)
    errors = {f["rule"] for f in report["findings"] if f["severity"] == "error"}
    assert errors == {"MG001", "MG004", "MG009", "MG010"}


def test_warnings_only_fail_when_asked(tmp_path):
    manifest = tmp_path / "web.yaml"
    manifest.write_text(
        "kind: Deployment\nmetadata: {name: web}\nspec:\n  template:\n    spec:\n"
        "      containers: [{name: web, image: 'nginx:1.27'}]\n"
    )
    assert main([str(manifest)]) == 0
    assert main([str(manifest), "--fail-on", "warning"]) == 1


def test_github_format_writes_annotations(capsys):
    main([str(EXAMPLES / "bad.yaml"), "--format", "github"])
    first = capsys.readouterr().out.splitlines()[0]
    assert first.startswith("::error file=") and "title=MG001" in first


def test_folder_is_searched_recursively(capsys):
    assert main([str(EXAMPLES), "--disable", "MG001,MG004,MG009,MG010"]) == 0
    assert "3 workload(s)" in capsys.readouterr().out


def test_list_kind_is_expanded():
    docs = parse("kind: List\nitems:\n  - kind: Pod\n    metadata: {name: a}\n  - kind: Service\n", "x.yaml")
    assert [d.body["kind"] for d in docs] == ["Pod", "Service"]


def test_bad_yaml_exits_2(tmp_path, capsys):
    broken = tmp_path / "broken.yaml"
    broken.write_text("kind: [Deployment\n")
    assert main([str(broken)]) == 2
    assert "broken.yaml" in capsys.readouterr().err
