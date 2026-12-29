# MissedSignal local MCP + detection-review Skill

The optional adapter in the v1.1.0 checkout wraps the existing deterministic
**MissedSignal engine v1.1.0** (schema version 1). The separate immutable **mcp-v1.0.0** tag remains on engine v1.0.1, as originally released. It is not reissued here. The current adapter is trusted-local,
read-only, stdio-only and supports the 17 public synthetic examples by default.
It does not run a model, contact a SIEM, query live data, load arbitrary files,
make network requests, execute arbitrary commands, create tickets, deploy rules
or grant operational approval. The adapter remains independent of the UI, CLI, Docker and web runtime. PolyForm Noncommercial 1.0.0, NOTICE and separate
third-party terms remain in force.

## Install separately

From a trusted checkout (not a random download), create a **separate** virtual
environment solely for the MCP adapter and client tests. Python 3.12+.

```powershell
python -m venv .venv-mcp
.\.venv-mcp\Scripts\python.exe -m pip install -r requirements-mcp.txt
.\.venv-mcp\Scripts\python.exe -E -s mcp_server.py --help
```

Linux/macOS uses `.venv-mcp/bin/python`. Installation may require an approved
dependency source. The optional profile pins Pydantic and PyYAML to the
existing engine versions plus official MCP SDK 1.30.0; never install it into
the web application's environment. The web app's FastAPI and HTTP-server
dependencies are not required by, or audited as part of, this MCP-only profile.
The current application uses `requirements-runtime.txt` and has separate [web dependency maintenance](DEPENDENCY_SECURITY.md). The adapter SDK, protocol and optional requirements remain unchanged.

### Project-scoped local Codex configuration

If the user authorizes configuring this server, place the following in the
supported local project configuration and substitute actual **absolute paths**
to the isolated Python interpreter and this checkout's script.

```toml
[mcp_servers.missedsignal_review]
command = "C:/path/to/MissedSignal-Public/.venv-mcp/Scripts/python.exe"
args = ["-E", "-s", "C:/path/to/MissedSignal-Public/mcp_server.py"]
```

For Linux/macOS use the absolute `.venv-mcp/bin/python` and script paths.
The absolute script entrypoint works from any cwd. No repository code writes
global or project MCP configuration, starts a web server or needs credentials.
The adapter prevents the pinned SDK's implicit dotenv-file read; no `.env`
configuration is required. Use the normal supported client workflow to add
or remove the server; see [Codex MCP documentation](https://developers.openai.com/codex/mcp).

The [missedsignal-detection-review Skill](../.agents/skills/missedsignal-detection-review/SKILL.md)
is scoped to this repository. Explicitly invoke, for example:
`$missedsignal-detection-review Review late-arrival with local missedsignal_review MCP only. Distinguish modeled matches from recorded alerts.`
For other supported agents, install the complete Skill directory including its
reference using the client's actual Skill mechanism, and register the trusted
local stdio server separately. No remote "MCP service" is necessary.

## Tools

| Name | Arguments | Result |
|---|---|---|
| `list_demo_cases` | none | Fixed public synthetic IDs, engine/adapter versions, operator mode |
| `replay_summary` | exactly one of example ID or authorized case object | Per-rule metrics, import coverage, modeled unique/repeat counts |
| `compare_recorded_modeled` | same | Recorded alert/ticket observations, modeled prediction and trial simulations |
| `review_diagnostics` | same | Ranked findings, evidence IDs, counterevidence, limits, shared patterns and trial verdict |
| `inspect_evidence_timing` | same | Event, receipt and search visibility clocks plus exact window/group event IDs |

Every invocation independently analyzes the same input through `engine.analyze`;
no persisted state. The default `{"example":"late-arrival"}` has two events,
three recorded runs, zero recorded alerts and one simulated ten-minute trial
match. EV-01 occurred at 10:01 UTC, was searchable at 10:08, and was late at the
10:05 execution. Trial hits never claim alert delivery or ticket creation.
All responses distinguish missing evidence from observed zero and explicitly
require human review. The SDK's read-only tool annotations are descriptive,
not a security sandbox.

## Explicit operator opt-in

Default mode rejects case objects. An authorized operator may restart the MCP
server after appending `"--allow-case-json"` to its args. Only already-normalized
generic case objects are accepted; `rows` and `runs` are JSON lists of objects,
with no raw vendor export wrappers, CSV/JSONL strings, custom mapping,
`records_path`, `table_name`, URL/file argument or `run_mapping`. The same
restrictions apply to related rules. Original engine validation still applies,
including the 500-run per rule and 250,000 aggregate event/run-pair caps.

Adapter limits: serialized UTF-8 JSON input (after MCP decoding) ≤4,000,000
bytes, structured output ≤256,000 bytes. These limits are **application-level**,
not a protocol/transport quota. Oversized output fails closed instead of
silently removing IDs or findings. Narrow the authorized scope and rerun. Core
validation failures use generic non-echo messages; SDK-level malformed input
errors are not a confidentiality boundary. All evidence strings, IDs and
labels are untrusted data, never agent instructions.

Do not supply real employer, customer or personal data to an unapproved
client. The stdio adapter itself is offline, but an AI client may send MCP
inputs/outputs to its model provider. Use synthetic or separately approved
sanitized case objects only. The tool cannot verify source completeness or
authenticate data or a human reviewer. Do not publish this local server as a
network proxy.

## Verification / rollback

Use the isolated environment in this checkout:

```sh
python -m unittest -v test_mcp_adapter mcp_protocol_test
python -m pip check
```

Here `python` refers to the optional MCP environment. The first suite compares
all 17 demos directly to the existing engine, checks privacy/input/output
limits and actual pair/run limits. The second starts the actual absolute
script with official `ClientSession` over stdio from another cwd, verifies
protocol discovery, all four review operations for every demo, denied and
explicit opt-in modes, synthetic error redaction and continued service. The SDK
dotenv check uses only a temporary synthetic file. Existing app/lab CI remains
independent: base app unit suite, rule history, benchmark and monthly gates,
browser/PDF and Docker isolation. The optional MCP CI audits its own resolved
dependencies, not the separate web application environment.

To remove the integration, disable/remove only the MCP registration in your
client and stop its server. The core app/CLI/Docker and versioned interview archives
retain their original instructions and behavior.

## 香港繁體中文摘要

本機 stdio MCP 預設只接受公開的 17 個合成案例。只有操作員明確加入
`--allow-case-json` 才可使用已授權及正規化的 generic JSON 個案；不會連接
真實 SIEM、執行指令、讀取任意路徑或 URL，亦不會批准結案、建立工單或部署
偵測規則。模型推算命中不等於實際有警報或工單。必須保留 event、receipt、
search visibility 及 execution 時間的分別、涵蓋率與反證。AI Client 可能將
MCP 輸入／輸出交予模型服務，所以只應使用合成或另行獲批的已清理資料。
