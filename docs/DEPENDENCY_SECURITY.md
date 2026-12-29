# MissedSignal v1.0.2: dependency security maintenance

**Scope:** the Web App runtime dependency issue, not an incident report. Auditing
a package version identifies a dependency advisory, not proof of compromise,
a reachable exploit in this local lab, or production exposure. The replay
engine, existing local origin/Host/size guards, Docker isolation, data scope,
CLI, report schemas and independent MCP tool contract have not changed.

## Evidence and resolution

Audited source baseline: [8387d923981aa879f8e5fae116615e2e3409612f](https://github.com/adrianckc/MissedSignal-Public/commit/8387d923981aa879f8e5fae116615e2e3409612f).
A fresh Windows runtime/PDF install resolved FastAPI 0.128.8 and Starlette 0.52.1.
FastAPI 0.128.8's published dependency metadata constrains Starlette to
`>=0.40.0,<1.0.0`, preventing upgrading to the required fixed releases.
Official [PyPI metadata (old)](https://pypi.org/pypi/fastapi/0.128.8/json) and
[PyPI metadata (candidate)](https://pypi.org/pypi/fastapi/0.135.4/json) verify
FastAPI 0.135.4 permits Starlette `>=0.46.0` without that upper bound.

The fresh baseline `pip-audit` output listed ten rows for Starlette 0.52.1
(five distinct advisory identifiers, repeated entries). The OSV advisory
records identify these fixed versions:

| Advisory | CVE | Fixed release |
|---|---|---:|
| [PYSEC-2026-161](https://osv.dev/vulnerability/PYSEC-2026-161) | CVE-2026-48710 | 1.0.1 |
| [PYSEC-2026-2281](https://osv.dev/vulnerability/PYSEC-2026-2281) | CVE-2026-48818 | 1.1.0 |
| [PYSEC-2026-2280](https://osv.dev/vulnerability/PYSEC-2026-2280) | CVE-2026-48817 | 1.1.0 |
| [PYSEC-2026-249](https://osv.dev/vulnerability/PYSEC-2026-249) | CVE-2026-54283 | 1.3.1 |
| [PYSEC-2026-248](https://osv.dev/vulnerability/PYSEC-2026-248) | CVE-2026-54282 | 1.3.0 |

The release pins [FastAPI 0.135.4](https://pypi.org/project/fastapi/0.135.4/)
and [Starlette 1.11.2](https://pypi.org/project/starlette/1.11.2/), above all
five fixed versions. Runtime HTTPX 0.28.1, Uvicorn 0.40.0, Pydantic 2.12.5,
PyYAML 6.0.3 and Playwright 1.60.0 retain their existing pins. The new
Starlette TestClient uses HTTPX2, so `httpx2==2.18.2` is added to the
development/test profile only; no HTTP client replacement in the application.
The doctor checks HTTP status codes directly for both clients, retaining failed
probes on non-2xx responses and its early stop before posting any data to an
unrecognized server.

| Profile | Install file | Purpose |
|---|---|---|
| Base web/CLI | `requirements-runtime.txt` | Native app, no test client |
| PDF/runtime image | `requirements-pdf.txt` | Base + Playwright, no test client |
| Development/tests | `requirements.txt` | Base + HTTPX2, install PDF profile separately if needed |
| Local optional MCP | `requirements-mcp.txt` | Unchanged separate engine + MCP SDK profile |

The Docker build uses only the PDF/runtime profile; no MCP or HTTPX2 test
client enters the image. The directly pinned base image digest and container
control settings remain unchanged. The interview kit and PDFs identify v1.0.2;
historical versions remain available.

## Verification

On 29 December 2026 (Hong Kong), a clean Windows Python 3.14.0 installation
reproduced the old app/PDF dependency findings. Clean candidate runtime/PDF
and test/PDF installations passed `pip check` and the same pip-audit 2.10.1
strict installed-dependency scan with **no known vulnerabilities found** at
audit time. [Version inventories, hashes and results](dependency-audit-v102.json)
record the resolved copies. These are point-in-time package audit results, not
an attestation of future registry resolution.

Local Windows verification also passed all 199 base regression tests, the
10 real MCP/adapter tests, the 3,131 frozen full-report corpus, the existing
3,072 labeled rule evaluations, the monthly/history gates, the actual Edge
browser/PDF smoke, and the new portable interview kit. Full API responses of
the 17 public fixtures were compared from the exact older checkout and the
candidate (separate TestClient environments); all matched after removing only
the release labels. Aggregate canonical JSON SHA-256:
`bffc9e5d6c1360a9334e2769614c31897ca521fc66b8142ee71e4394d6a8d6d4`.
The upgraded runtime's actual AI-off loopback doctor passed all 23 probes,
including both PDF languages; npm's lockfile audit reported zero findings.

The existing CI verifies Windows and Linux app regression, original full
report parity, labeled benchmark and rule-history gates, browser/PDF, and
actual disposable Docker deployment. The updated CI additionally checks
resolved FastAPI/Starlette versions, no HTTPX2/MCP in the runtime image,
`pip check` and the actual image's Python dependency inventory. A separate
job audits fresh native runtime, PDF and test/PDF profiles and the unchanged
Node lockfile. The isolated optional MCP stdio suite and audit remain in CI.

Python and npm audits do not enumerate OS package or Chromium/Edge binary
vulnerabilities or independently verify upstream package authenticity. Keep the
lab on the trusted single-user local workstation and do not expose it to shared
or public networks. Do not interpret a passing dependency audit as a security
guarantee or evidence that the older version was compromised.

## Upgrade and rollback

For native app use a fresh trusted checkout and isolated environment with
`python -m pip install -r requirements-runtime.txt` (or PDF profile when
required). For Docker, stop only the local app stack and rebuild from the
v1.0.2 source using the normal [deployment guide](../DEPLOYMENT.md). Verify
readiness and use synthetic samples first. The old checkout can be retained
for evidence and compatibility review, but it resolves the reported vulnerable
Starlette version; do not redeploy it as routine rollback.
