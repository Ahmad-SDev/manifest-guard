from __future__ import annotations

from dataclasses import dataclass, field

from .loader import Document, Node

IGNORE_ANNOTATION = "manifest-guard/ignore"

POD_SPEC_PATH = {
    "Pod": ("spec",),
    "Deployment": ("spec", "template", "spec"),
    "StatefulSet": ("spec", "template", "spec"),
    "DaemonSet": ("spec", "template", "spec"),
    "ReplicaSet": ("spec", "template", "spec"),
    "Job": ("spec", "template", "spec"),
    "CronJob": ("spec", "jobTemplate", "spec", "template", "spec"),
}

# Jobs finish on their own, so a readiness probe means nothing for them.
LONG_RUNNING = {"Deployment", "StatefulSet", "DaemonSet", "ReplicaSet"}


@dataclass
class Workload:
    kind: str
    name: str
    path: str
    line: int
    pod: Node
    ignored: set[str] = field(default_factory=set)

    @property
    def ref(self) -> str:
        return f"{self.kind}/{self.name}"

    @property
    def long_running(self) -> bool:
        return self.kind in LONG_RUNNING

    def containers(self, include_init: bool = True) -> list[Node]:
        found = list(self.pod.get("containers") or [])
        if include_init:
            found += self.pod.get("initContainers") or []
        return [c for c in found if isinstance(c, Node)]


def _dig(node: Node, keys: tuple[str, ...]) -> Node | None:
    for key in keys:
        node = node.get(key) if isinstance(node, dict) else None
    return node if isinstance(node, Node) else None


def _ignored_rules(metadata: dict) -> set[str]:
    value = (metadata.get("annotations") or {}).get(IGNORE_ANNOTATION, "")
    return {part.strip().upper() for part in str(value).split(",") if part.strip()}


def from_document(doc: Document) -> Workload | None:
    kind = doc.body.get("kind")
    if kind not in POD_SPEC_PATH:
        return None
    pod = _dig(doc.body, POD_SPEC_PATH[kind])
    if pod is None:
        return None
    metadata = doc.body.get("metadata") or {}
    return Workload(
        kind=kind,
        name=metadata.get("name", "<unnamed>"),
        path=doc.path,
        line=doc.body.line,
        pod=pod,
        ignored=_ignored_rules(metadata),
    )


def collect(docs: list[Document]) -> list[Workload]:
    return [w for w in map(from_document, docs) if w is not None]
