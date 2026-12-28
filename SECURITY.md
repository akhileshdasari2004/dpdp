# Security policy

## Reporting a vulnerability

Please do not open a public issue for a security problem. Report it privately through GitHub's private vulnerability reporting on this repository (Security tab, "Report a vulnerability"). If that option is not visible, open an issue that says only that you have a security report and ask for a private channel, without including any details.

Please include the version or commit, the configuration you used, steps to reproduce, and the expected and actual behaviour. Use synthetic data in any proof of concept. Do not send real personal data, real credentials or real customer records.

## Supported versions

Only the latest tagged release (v1.0.0 at the time of writing) and the `main` branch receive fixes. This is an experimental, single-tenant self-hosted project. It is not a hosted service.

## Scope

In scope: the gateway routes, authentication, policy handling, detection and masking, provider egress, audit and export, and the operator console.

Out of scope:
- Multi-tenant isolation and production role-based access control. The project has two keys (client and admin) and is designed for one operator.
- Denial of service against a public deployment. The server binds to `127.0.0.1` by default and is not meant to face the internet.
- Accuracy of detection. Missed or wrong detections are reported as known limitations (see `docs/threat-model.md` and `docs/benchmark-summary.md`), not as security vulnerabilities, unless a documented control fails.
- The security of the operator's model provider, network or host.

## Known limitations

- Detection is statistical for names, places, organisations and dates of birth. Misses are measured and documented; they are not prevented by the gateway.
- The standard profile does not scan provider replies for names, places or organisations. The strict profile does (`policy/policy-strict.yaml`).
- The gateway does not resolve DNS for provider hosts. Egress control depends on the operator's network policy.
- Restoration of placeholders in replies is for the originating client only. Anyone who holds a reply can see the original values it contains.
- Docker images and CI pipelines are not verified in this release (see `docs/release-v2-validation.md`).

## Dependencies

Dependencies are pinned. `requirements.lock.txt` pins the 67 runtime packages in the container image. `requirements-dev.lock.txt` pins the development and CI packages, including pytest, pip-audit and detect-secrets. `requirements-models.lock.txt` pins the spaCy model wheels by URL and SHA-256. For v4.0.0-rc.2, `pip-audit` 2.10.1 reported no known vulnerabilities for the runtime lock and for the development lock (2026-12-28). CI runs the same audit. Earlier checks are in `docs/release-v2-validation.md`.
