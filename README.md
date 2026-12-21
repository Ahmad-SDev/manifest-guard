# manifest-guard

[![CI](https://github.com/Ahmad-SDev/manifest-guard/actions/workflows/ci.yml/badge.svg)](https://github.com/Ahmad-SDev/manifest-guard/actions/workflows/ci.yml)

A small checker for Kubernetes manifests. Run it in CI before `kubectl apply` or an Argo CD sync, and it stops the usual mistakes: images on `:latest`, containers with no memory limit, pods running as root, `hostPath` mounts of the Docker socket.

Each of these is a one-line fix that is easy to miss in review. It reads plain YAML, so it works on raw manifests, Kustomize output and `helm template` output alike.

## Install

```bash
pip install git+https://github.com/Ahmad-SDev/manifest-guard
```

Python 3.11+ and PyYAML. Nothing else.

## Use

```bash
manifest-guard k8s/                      # every .yaml/.yml under the folder
helm template ./chart | manifest-guard -  # read from stdin
manifest-guard k8s/ --fail-on warning     # stricter: warnings fail the build too
manifest-guard k8s/ --disable MG007       # skip a rule everywhere
```

Running it on [`examples/bad.yaml`](examples/bad.yaml):

```
examples/bad.yaml:16  ERROR    MG001  Deployment/game-panel: container "panel" uses "nginx" without a tag
examples/bad.yaml:16  WARNING  MG002  Deployment/game-panel: container "panel" has no requests.cpu, requests.memory, limits.memory
examples/bad.yaml:19  ERROR    MG004  Deployment/game-panel: container "panel" runs privileged
examples/bad.yaml:14  ERROR    MG009  Deployment/game-panel: pod shares the node's hostNetwork
examples/bad.yaml:21  ERROR    MG010  Deployment/game-panel: volume "docker-sock" mounts /var/run/docker.sock from the node
...
4 error(s), 6 warning(s) in 1 workload(s).
```

Exit codes: `0` clean, `1` findings at or above `--fail-on`, `2` bad input (missing file, broken YAML).

Output formats: `text` (default), `json`, and `github`, which prints workflow commands so each finding shows up as an annotation on the pull request diff.

## Rules

| ID | Severity | Checks that |
| --- | --- | --- |
| MG001 | error | images are pinned to a tag or digest, not `:latest` |
| MG002 | warning | CPU and memory requests and a memory limit are set |
| MG003 | warning | long-running containers have a readiness probe (Jobs and CronJobs are skipped) |
| MG004 | error | no container is privileged |
| MG005 | warning | `allowPrivilegeEscalation: false` is set |
| MG006 | warning | containers run as non-root (`runAsNonRoot` or a non-zero `runAsUser`, pod or container level) |
| MG007 | warning | the root filesystem is read-only |
| MG008 | warning | containers drop `ALL` capabilities |
| MG009 | error | pods don't use `hostNetwork`, `hostPID` or `hostIPC` |
| MG010 | error | no `hostPath` volumes |

Workloads it looks inside: Pod, Deployment, StatefulSet, DaemonSet, ReplicaSet, Job and CronJob, including `kind: List` files. Init containers are checked too, except for probes.

Sometimes a workload really does need one of these, like a node exporter that needs `hostPID`. Skip rules for that one workload with an annotation instead of turning them off for everything:

```yaml
metadata:
  name: node-exporter
  annotations:
    manifest-guard/ignore: "MG009,MG010"
```

## In GitHub Actions

```yaml
- uses: actions/checkout@v4
- uses: Ahmad-SDev/manifest-guard@main
  with:
    paths: k8s/
    fail-on: error
```

## Development

```bash
pip install -e ".[dev]"
pytest
ruff check .
```

Line numbers come from a custom PyYAML loader that keeps the start line of every mapping, so findings point at the container or volume that caused them, not just the top of the file.

## License

MIT
