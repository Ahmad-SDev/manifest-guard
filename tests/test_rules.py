from textwrap import dedent

import pytest

from manifest_guard.loader import parse
from manifest_guard.rules import check, image_tag
from manifest_guard.workloads import collect

PROBE = "          readinessProbe:\n            tcpSocket:\n              port: 8080\n"

HARDENED_CONTAINER = """
        - name: app
          image: registry.example.com/app:2.1.0
          readinessProbe:
            tcpSocket:
              port: 8080
          resources:
            requests: {cpu: 100m, memory: 64Mi}
            limits: {memory: 128Mi}
          securityContext:
            runAsNonRoot: true
            allowPrivilegeEscalation: false
            readOnlyRootFilesystem: true
            capabilities: {drop: [ALL]}
"""


def deployment(containers: str = HARDENED_CONTAINER, pod_extra: str = "", annotations: str = "") -> str:
    return dedent(
        f"""
        apiVersion: apps/v1
        kind: Deployment
        metadata:
          name: app
          annotations: {{{annotations}}}
        spec:
          template:
            spec:
              {pod_extra}
              containers:
        """
    ) + containers


def rules_hit(manifest: str) -> list[str]:
    return [f.rule for f in check(collect(parse(manifest, "test.yaml")))]


def test_hardened_deployment_is_clean():
    assert rules_hit(deployment()) == []


@pytest.mark.parametrize(
    ("image", "tag"),
    [
        ("nginx", None),
        ("nginx:1.27", "1.27"),
        ("nginx:latest", "latest"),
        ("localhost:5000/team/app", None),
        ("localhost:5000/team/app:v3", "v3"),
        ("ghcr.io/org/app@sha256:abc", "digest"),
    ],
)
def test_image_tag(image, tag):
    assert image_tag(image) == tag


@pytest.mark.parametrize("image", ["nginx", "nginx:latest", "localhost:5000/app"])
def test_unpinned_images_are_errors(image):
    manifest = deployment(HARDENED_CONTAINER.replace("registry.example.com/app:2.1.0", image))
    assert "MG001" in rules_hit(manifest)


def test_missing_resources_are_listed_together():
    manifest = deployment(HARDENED_CONTAINER.replace("limits: {memory: 128Mi}", "limits: {cpu: 500m}"))
    findings = check(collect(parse(manifest, "test.yaml")))
    assert [f.message for f in findings] == ['container "app" has no limits.memory']


def test_jobs_do_not_need_readiness_probes():
    job = dedent(
        """
        apiVersion: batch/v1
        kind: Job
        metadata: {name: migrate}
        spec:
          template:
            spec:
              containers:
        """
    ) + HARDENED_CONTAINER.replace(PROBE, "")
    assert rules_hit(job) == []


def test_pod_level_run_as_user_counts_as_non_root():
    container = HARDENED_CONTAINER.replace("            runAsNonRoot: true\n", "")
    manifest = deployment(container, pod_extra="securityContext: {runAsUser: 1000}")
    assert "MG006" not in rules_hit(manifest)


def test_container_setting_overrides_pod():
    container = HARDENED_CONTAINER.replace("runAsNonRoot: true", "runAsNonRoot: false")
    manifest = deployment(container, pod_extra="securityContext: {runAsNonRoot: true}")
    assert "MG006" in rules_hit(manifest)


def test_host_access_is_reported():
    volumes = "volumes: [{name: logs, hostPath: {path: /var/log}}]"
    manifest = deployment(pod_extra=f"hostPID: true\n              {volumes}")
    assert {"MG009", "MG010"} <= set(rules_hit(manifest))


def test_annotation_ignores_rules_for_one_workload():
    manifest = deployment(pod_extra="hostNetwork: true", annotations='manifest-guard/ignore: "mg009"')
    assert rules_hit(manifest) == []


def test_findings_point_at_the_container_line():
    manifest = deployment(HARDENED_CONTAINER.replace("app:2.1.0", "app:latest"))
    finding = check(collect(parse(manifest, "test.yaml")))[0]
    assert manifest.splitlines()[finding.line - 1].strip() == "- name: app"
