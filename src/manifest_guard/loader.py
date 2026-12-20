from __future__ import annotations

import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import yaml

YAML_SUFFIXES = {".yaml", ".yml"}


class Node(dict):
    """A YAML mapping that remembers the line it started on."""

    line: int = 0


class _Loader(yaml.SafeLoader):
    pass


def _construct_node(loader: _Loader, node: yaml.MappingNode):
    data = Node()
    data.line = node.start_mark.line + 1
    yield data
    data.update(loader.construct_mapping(node))


_Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _construct_node)


@dataclass(frozen=True)
class Document:
    path: str
    body: Node


class LoadError(Exception):
    pass


def parse(text: str, path: str) -> list[Document]:
    try:
        raw = list(yaml.load_all(text, Loader=_Loader))
    except yaml.YAMLError as exc:
        raise LoadError(f"{path}: {exc}") from exc

    docs = []
    for body in raw:
        if not isinstance(body, Node):
            continue
        if body.get("kind") == "List":
            docs.extend(Document(path, item) for item in body.get("items") or [] if isinstance(item, Node))
        else:
            docs.append(Document(path, body))
    return docs


def find_files(target: Path) -> Iterator[Path]:
    if target.is_file():
        yield target
        return
    for path in sorted(target.rglob("*")):
        if path.suffix in YAML_SUFFIXES and path.is_file():
            yield path


def load(targets: list[str]) -> list[Document]:
    docs = []
    for target in targets:
        if target == "-":
            docs.extend(parse(sys.stdin.read(), "<stdin>"))
            continue
        path = Path(target)
        if not path.exists():
            raise LoadError(f"{target}: no such file or directory")
        for file in find_files(path):
            docs.extend(parse(file.read_text(encoding="utf-8"), file.as_posix()))
    return docs
