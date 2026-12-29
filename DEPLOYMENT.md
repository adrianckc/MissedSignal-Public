# Running MissedSignal v1.0.2 on a trusted workstation

Use the [portable interview demo](samples/portfolio/README.md) if you only need to present the synthetic case. The following deployment runs the full investigation workspace, including report generation, without a SIEM account or an AI service.

## Scope and prerequisites

- Use Linux containers, a current Docker Engine (target 28 or newer) and Docker Compose v2 with [`up --wait`](https://docs.docker.com/reference/cli/docker/compose/up/). Check `docker version` and `docker compose version`. Docker documents a same-L2 exposure caveat for localhost publishing on [engines older than 28](https://docs.docker.com/engine/network/port-publishing/).
- Build from a reviewed checkout. The first build fetches a [digest-pinned Python base](https://docs.docker.com/build/building/best-practices/), Python packages, Debian dependencies, the [Playwright Chromium headless shell](https://playwright.dev/python/docs/browsers) and CJK fonts. The frontend is already built. Direct Python requirements are pinned. Transitive packages and Debian repositories can change, so rebuilds can differ.
- Use a private Docker daemon and trusted local accounts. The service lacks login, role separation and tenant isolation. Do not publish it to a LAN, reverse proxy, tunnel or public host. Other processes with access to the host or Docker network may reach it. Host and origin checks do not authenticate users or block container egress.
- Keep confidential evidence, exported reports, tokens and environment files outside the checkout. The [build allowlist](.dockerignore) includes only the runtime, bundled catalogs, synthetic inputs and interview PDFs. Never replace allowlisted examples or static assets with real data. A remote Docker builder would receive the build context.

## Start and check the deployment

Run from the repository root with port 8765 free.

```sh
docker compose config --quiet
docker compose up --build --wait --wait-timeout 120
docker compose ps
docker compose port app 8765
docker compose exec -T app python doctor.py --port 8765 --require-ai-off --pdf
```

Expect `127.0.0.1:8765` and `23/23 passed`. Visit the [workspace](http://127.0.0.1:8765/) and [interview demo](http://127.0.0.1:8765/demo). If the host has the [native dependencies](README.md#try-the-lab), run `python doctor.py --port 8765 --require-ai-off --pdf --json` from the host too. This exercises port publishing. The in-container command only checks the internal listener.

To change the host port, set `$env:MISSEDSIGNAL_PORT = '18765'` in PowerShell or `export MISSEDSIGNAL_PORT=18765` in a POSIX shell before running Compose. Use the new port in the browser and host checks. Keep 8765 inside the container. Changing the host, port or browser profile changes the browser storage origin.

### What to check

| Check | Expected signal | If it fails |
|---|---|---|
| `GET /health/live` | 200, `live`, current release | Check the port, process and container status. |
| `GET /health/ready` | 200, `ready`, four true booleans | 503 names failed groups without paths or input values. Check bundled UI, samples, briefs and synthetic replays. |
| `python doctor.py` | Four local checks | Use a complete checkout. Rebuild both UI bundles with the locked Node dependencies after source changes. |
| `python doctor.py --port 8765` | Guard, demo, 12 replays, bilingual HTML and interview PDFs | Check for a version mismatch, a stale container or an incomplete rebuild. |
| `--pdf` and `--require-ai-off` | Two freshly rendered PDFs and a disabled AI flag | Verify Chromium and fonts. Remove the AI overlay when testing the default. |

The probe exits nonzero on failure. `--json` is suitable for a deployment check. The application can analyze cases and deliver HTML if the optional live PDF renderer fails. Readiness checks that the two prebuilt interview PDFs are present. It does not start Chromium, query a model, contact a SIEM or establish that a real detection was delivered.

## Isolation and data handling

The application runs as UID/GID 10001, with a read-only root filesystem, no extra capabilities, no privilege escalation and a bounded temporary filesystem. The container listens on all of its own interfaces. Compose publishes only to IPv4 host loopback. There are no app bind mounts, persistent app volumes or Docker socket mounts. The default service does not inherit `SOC_LOCAL_MODEL`.

- Open the UI with `127.0.0.1` or `localhost`. POST calls require a local origin when supplied, `X-Local-Review: 1` and a declared size up to 4,000,000 bytes. Proxy header interpretation and Uvicorn access logging are disabled in the supplied launches. Runtime and dependency errors can still reach the operator. Review logs privately.
- Treat uploads and downloaded case files as sensitive. A saved snapshot lives in browser storage and can outlast the container. Closing a tab or running `docker compose down` does not remove snapshots, downloaded files or previously exported reports. Use a dedicated browser profile, follow retention policy and review masked reports before sharing.
- PDFs are printed from generated HTML in an offline, script-disabled browser context. Do not point the renderer at arbitrary sites. See [Playwright's container guidance](https://playwright.dev/python/docs/docker). Restrict access to trusted operators.
- The model and SIEM do not receive raw evidence through the demo. Optional AI priorities use counts and fixed codes. Treat even aggregate statistics as potentially sensitive. Verify the model service's provenance, network policy and logs before enabling it.
- Shared or managed deployment would need authentication, authorization, evidence isolation, encrypted transport, audited retention, dependency and image review, resource sizing and a tested recovery process. The release tests cover a local operator workflow.

## Optional Ollama container

The default command starts only `app`. For a local chat model, first stop the default stack. The [overlay](compose.ollama.yaml) joins the app's [network namespace](https://docs.docker.com/compose/how-tos/networking/) so the model listens on `127.0.0.1:11434` inside the stack. There is no host model port. The overlay sets [`OLLAMA_NO_CLOUD=1`](https://docs.ollama.com/faq) and uses a dedicated named volume for model files. The [Ollama image](https://docs.ollama.com/docker) and weights are separate downloads and can be large. Check disk space, RAM, licensing and network approval first.

Sample PowerShell session using a local model name. The model setting is mandatory for the overlay. The model must exist in the container volume, even if it is already installed on the host.

```powershell
docker compose down
$env:MISSEDSIGNAL_MODEL = 'qwen3:1.7b'
docker compose -f compose.yaml -f compose.ollama.yaml config --quiet
docker compose -f compose.yaml -f compose.ollama.yaml up --build --wait --wait-timeout 120
docker compose -f compose.yaml -f compose.ollama.yaml exec ollama ollama list
```

If the model is missing and the download is approved, use `docker compose -f compose.yaml -f compose.ollama.yaml exec ollama ollama pull $env:MISSEDSIGNAL_MODEL`. The app health check does not wait for a model. Confirm the model is listed, then request an optional summary on a synthetic case. A missing model or invalid selection leaves the replay unchanged. For a different compatible model server on the host, use the [native loopback setup](README.md#local-ai-is-optional). Container loopback and host loopback are separate.

To return to the default, keep the model variable set until the overlay is down. The volume is retained.

```powershell
docker compose -f compose.yaml -f compose.ollama.yaml down
Remove-Item Env:MISSEDSIGNAL_MODEL
docker compose up --build --wait --wait-timeout 120
docker compose exec -T app python doctor.py --port 8765 --require-ai-off
```

## Stop, troubleshoot and roll back

1. Save any needed evidence to an approved location. For the default stack run `docker compose down`. For the overlay use the two-file command above. Avoid deleting volumes or pruning unrelated Docker resources.
2. If startup fails, inspect `docker compose ps -a` and `docker compose logs --tail 50 app` locally. A port collision calls for a free loopback port. For registry or browser download errors, verify the approved network path and rebuild. For a PDF failure, use the HTML export while checking the renderer.
3. For rollback, stop the changed stack. Use a separate clean checkout of a known-good commit and its documented launch method. Older versions may require [native Python](README.md#try-the-lab). Verify the old version against synthetic examples in a clean browser profile before reopening saved evidence. Preserve the original export files.
4. Before accepting an upgrade, repeat the probes and [release checks](samples/portfolio/README.md#rebuild-the-kit). Inspect a sample report in each language. Avoid judging production effectiveness from synthetic replay counts.

## 本機部署重點

先執行上方預設啟動指令，確認 `127.0.0.1:8765`、`healthy` 同 `23/23 passed`。講解時用 `/demo`。處理獲授權嘅匯出資料先用主工作台。預設毋須 AI，亦唔會下載模型。只適合受信任嘅單人電腦，唔好對外開放。停止容器後，瀏覽器快照同已下載檔案仍會保留。
