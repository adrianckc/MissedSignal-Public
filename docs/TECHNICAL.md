# MissedSignal technical guide

[Overview](../README.md) · [繁體中文](../README.zh-HK.md) · [Portfolio](https://github.com/adrianckc/SOC-Investigation-Portfolio)

## Why did the 10:05 detection miss the sign-in?

EV-01 occurred at 10:01 UTC. It first became visible at 10:08. The 10:05 run could not see it. By 10:10 the event lay outside the five-minute window. Inspect the execution timeline and compare the trial with the recorded runs.

Two events, three runs, one late run and one trial match. A trial match alone cannot establish that an alert was delivered.

## Scope and data flow

This is an independent offline simulation using synthetic data for **IBM QRadar · Microsoft Sentinel · Splunk · Elastic**. The names identify export formats. The tests use no customer logs, vendor credentials, live queries or control actions. They establish the results of the included fixtures only.

1. The React and TypeScript client sends a local request to `app.py`. The [checked-in interface](../static/) runs without Node at runtime.
2. The replay uses profile-specific event exports. Compare scheduled windows and recorded observations in `POST /analyze`. The four fixtures use QRadar `events`, Sentinel `tables`, Splunk `results` and Elastic `hits.hits` envelopes.
3. `adapters.py` reads export formats. `engine.py` reconstructs event visibility and rule windows. `diagnostics.py` examines competing causes. `benchmark.py` replays regression controls. Send a scoped finding to ClosureLens for a separate evidence review.
4. `reporting.py` prepares English and Traditional Chinese reports. Review the underlying evidence and scope before acting on a result.

## Docker Compose

Use Linux containers and Compose v2 with `--wait`. The initial build downloads the pinned Python base image, packages, Chromium headless shell and CJK fonts. The examples run offline once built. The model service is optional.

```sh
git clone https://github.com/adrianckc/MissedSignal-Public.git
cd MissedSignal-Public
docker compose config --quiet
docker compose up --build --wait --wait-timeout 120
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Open the [interactive demo](http://127.0.0.1:8765/demo) for a self-contained replay. For the eight-tool dashboard, run [ClosureLens](https://github.com/adrianckc/ClosureLens-Public) separately.

The default host binding is `127.0.0.1:8765`. The container runs as UID 10001 with a read-only root filesystem, temporary space in `/tmp`, all Linux capabilities dropped and privilege escalation disabled. The [build allowlist](../.dockerignore) limits the files sent to the builder. The service is intended for one local user. Keep it off shared networks.

For a port conflict, set `MISSEDSIGNAL_PORT` to a free local port before starting Compose. Use the same port for the browser and verification command. Stop the app with `docker compose down`. Downloaded reports and browser data can remain on your machine after shutdown.

## Python and the first case

Use a Python 3.12 virtual environment in the checkout. Activate it before the following commands. The second command prints the findings as JSON. The third starts the browser workspace. Stop it with Ctrl+C.

```sh
python -m pip install -r requirements-runtime.txt
python app.py "examples/01 Late arrival.json"
python app.py
```

The fixture is [examples/01 Late arrival.json](../examples/01%20Late%20arrival.json). Use `GET /examples` to list cases, `GET /schema` for field types and `GET /health/ready` for readiness. Send local POST requests as JSON with `X-Local-Review: 1`. `POST /analyze` accepts the case itself. `POST /reports/html` and `POST /reports/pdf` accept `case` and `options`, with `language` set to `en` or `zh-HK` and `masked` set to `true`. PDF generation in a Python environment requires the browser dependencies below.

## Verification

With the default Compose service running and the Python requirements installed, run `python doctor.py --port 8765 --require-ai-off --pdf` from the checkout. It checks readiness, synthetic replays, the default AI setting and both HTML and PDF languages. The command targets loopback only.

For a full development check, use Python 3.12 and Node.js 22. On Linux, install Chromium's system dependencies as needed. On Windows the existing browser tests select Microsoft Edge. The following steps run from the checkout.

```sh
python -m pip install -r requirements.txt
python -m unittest -v
python benchmark.py --check
python rulebook.py check --require-approved
python portfolio.py check
npm ci --ignore-scripts
npm run build
python -m pip install -r requirements-pdf.txt
python -m playwright install --only-shell chromium
python smoke.py
```

See [deployment details](../DEPLOYMENT.md) for the offline interview bundle, health checks and optional model configuration.

## Optional local AI

All analysis, tests and example reports work with AI off. To opt in with a local Python process, first install a compatible model in a local Ollama or other loopback server supporting `/v1/chat/completions`. Substitute its actual name in a fresh PowerShell window. A model can suggest review questions. The engine produces the findings independently.

```powershell
$env:SOC_LOCAL_MODEL = 'your-installed-local-model'
$env:SOC_LOCAL_PORT = '11434'
python app.py
```

Close that shell and restart without `SOC_LOCAL_MODEL` to return to the default. For an isolated Compose model, see [compose.ollama.yaml](../compose.ollama.yaml). Set `MISSEDSIGNAL_MODEL` and supply both Compose files with `-f compose.yaml -f compose.ollama.yaml`. The model must be available in that service's own volume. The default build does not fetch model weights. Check local model settings and use synthetic data only.

## Privacy and license

Keep raw cases, browser exports and credentials out of Git, public issues and screenshots. A masked report may still contain context. Review every report before sharing.

[Adrian Choy (@adrianckc)](https://github.com/adrianckc) provides the original work under [PolyForm Noncommercial 1.0.0](../LICENSE). Use, modification and sharing are subject to the [license terms](https://polyformproject.org/licenses/noncommercial/1.0.0). When redistributing, pass along the terms or their URL and the [required notice](../NOTICE). Contact the author separately about commercial use. [Third-party notices](../THIRD_PARTY_NOTICES.md) apply to their respective materials.
