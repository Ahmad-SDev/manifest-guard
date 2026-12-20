from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass

from .loader import Node
from .workloads import Workload

ERROR = "error"
WARNING = "warning"


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    message: str
    workload: Workload
    line: int


@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    title: str
    check: Callable[[Workload], Iterator[tuple[str, int]]]


def _line(node, fallback: int) -> int:
    return getattr(node, "line", 0) or fallback


def image_tag(image: str) -> str | None:
    if "@" in image:
        return "digest"
    name = image.rsplit("/", 1)[-1]
    return name.split(":", 1)[1] if ":" in name else None


def _container_setting(container: Node, pod: Node, key: str):
    own = (container.get("securityContext") or {}).get(key)
    if own is not None:
        return own
    return (pod.get("securityContext") or {}).get(key)


def pinned_images(w: Workload):
    for c in w.containers():
        image = str(c.get("image", ""))
        tag = image_tag(image)
        if tag is None:
            yield f'container "{c.get("name")}" uses "{image}" without a tag', c.line
        elif tag == "latest":
            yield f'container "{c.get("name")}" uses the :latest tag', c.line


def resources_set(w: Workload):
    for c in w.containers():
        resources = c.get("resources") or {}
        requests = resources.get("requests") or {}
        limits = resources.get("limits") or {}
        missing = [f"requests.{k}" for k in ("cpu", "memory") if k not in requests]
        if "memory" not in limits:
            missing.append("limits.memory")
        if missing:
            yield f'container "{c.get("name")}" has no {", ".join(missing)}', _line(resources, c.line)


def readiness_probe(w: Workload):
    if not w.long_running:
        return
    for c in w.containers(include_init=False):
        if "readinessProbe" not in c:
            yield f'container "{c.get("name")}" has no readinessProbe', c.line


def not_privileged(w: Workload):
    for c in w.containers():
        if (c.get("securityContext") or {}).get("privileged") is True:
            yield f'container "{c.get("name")}" runs privileged', _line(c.get("securityContext"), c.line)


def no_privilege_escalation(w: Workload):
    for c in w.containers():
        if (c.get("securityContext") or {}).get("allowPrivilegeEscalation") is not False:
            yield f'container "{c.get("name")}" does not set allowPrivilegeEscalation: false', c.line


def runs_as_non_root(w: Workload):
    for c in w.containers():
        if _container_setting(c, w.pod, "runAsNonRoot") is True:
            continue
        user = _container_setting(c, w.pod, "runAsUser")
        if isinstance(user, int) and user > 0:
            continue
        yield f'container "{c.get("name")}" may run as root (set runAsNonRoot: true)', c.line


def read_only_root(w: Workload):
    for c in w.containers():
        if (c.get("securityContext") or {}).get("readOnlyRootFilesystem") is not True:
            yield f'container "{c.get("name")}" has a writable root filesystem', c.line


def drops_capabilities(w: Workload):
    for c in w.containers():
        dropped = ((c.get("securityContext") or {}).get("capabilities") or {}).get("drop") or []
        if "ALL" not in [str(cap).upper() for cap in dropped]:
            yield f'container "{c.get("name")}" does not drop ALL capabilities', c.line


def host_namespaces(w: Workload):
    shared = [key for key in ("hostNetwork", "hostPID", "hostIPC") if w.pod.get(key) is True]
    if shared:
        yield f"pod shares the node's {', '.join(shared)}", _line(w.pod, w.line)


def host_path_volumes(w: Workload):
    for volume in w.pod.get("volumes") or []:
        if isinstance(volume, Node) and "hostPath" in volume:
            path = (volume.get("hostPath") or {}).get("path", "?")
            yield f'volume "{volume.get("name")}" mounts {path} from the node', volume.line


RULES = [
    Rule("MG001", ERROR, "Images are pinned to a tag or digest, not :latest", pinned_images),
    Rule("MG002", WARNING, "CPU/memory requests and a memory limit are set", resources_set),
    Rule("MG003", WARNING, "Long-running containers have a readiness probe", readiness_probe),
    Rule("MG004", ERROR, "No privileged containers", not_privileged),
    Rule("MG005", WARNING, "allowPrivilegeEscalation is false", no_privilege_escalation),
    Rule("MG006", WARNING, "Containers run as non-root", runs_as_non_root),
    Rule("MG007", WARNING, "Root filesystem is read-only", read_only_root),
    Rule("MG008", WARNING, "Containers drop ALL capabilities", drops_capabilities),
    Rule("MG009", ERROR, "Pods don't share the node's network, PID or IPC namespace", host_namespaces),
    Rule("MG010", ERROR, "No hostPath volumes", host_path_volumes),
]


def check(workloads: list[Workload], disabled: set[str] = frozenset()) -> list[Finding]:
    findings = []
    for w in workloads:
        for rule in RULES:
            if rule.id in disabled or rule.id in w.ignored:
                continue
            for message, line in rule.check(w):
                findings.append(Finding(rule.id, rule.severity, message, w, line))
    return findings
