# Secure Release Pipeline Lab

A defensive release demo: test a tiny HTTP service, require successful health checks before promotion, scan its container, and describe manual GitOps deployment. It does not publish an image, deploy to any cluster, or use credentials automatically.

## Demo with Python 3.10+ and no cloud account

```sh
python -m unittest -v
python verify_release.py --require-promotion
python verify_release.py --simulate-unhealthy
python verify_release.py --simulate-unhealthy --require-promotion  # expected exit 1
```

The gate starts two local processes on loopback and makes real HTTP requests. A healthy candidate returns 200 and is selected. The intentionally unhealthy candidate returns 503, the gate rejects it, and the stable instance still returns 200. The active-build selection is simulated; neither version is exposed beyond the host and both processes stop when the demo exits.

## Optional defensive delivery path

1. Build locally: `docker build -t secure-release-demo:local .`
2. Scan the exact candidate image: `trivy image --severity HIGH,CRITICAL --exit-code 1 secure-release-demo:local`. Do not promote an image if the scanner or its database is unavailable, or if the policy fails. Rebuild on a patched base as needed.
3. Check the chart: `helm lint chart`; inspect `helm template release-lab chart`. Containers run as a non-root user with no service account token, dropped capabilities, and a read-only root filesystem. The rollout preserves existing ready pods while replacements become ready.
4. Before any deployment, configure a restricted Argo CD AppProject and an isolated namespace. Resolve the scanned registry image to its immutable digest, set the repository and digest in the sample Application, and review the rendered manifests before manual sync. The submitted example contains placeholders and will not by itself deploy a working image. If a candidate is unhealthy, revert the desired digest/config in Git and manually sync the last healthy revision. Check readiness via `kubectl rollout status` in the authorized lab namespace. Avoid ad hoc rollback outside Git because Argo can later restore its declared state.
5. The nested CI file is a reference template. To activate it, copy it to `.github/workflows/secure-release.yml`; review trusted action revisions and pin full commit SHAs before a production rollout. It declares read-only permissions and never pushes or deploys.

Helm 3.19 lint and template passed locally. No image build, Trivy scan, GitHub Actions run, or real Argo CD rollout was verified. The local 503/rollback exercise uses a benign configuration switch rather than a vulnerability, exposed secret, or offensive sample.
