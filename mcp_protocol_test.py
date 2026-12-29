"""Run explicitly in optional isolated environment; actual official MCP stdio client."""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp.server import Settings
from pydantic_settings.sources.providers.dotenv import DotEnvSettingsSource

from engine import analyze
from mcp_server import DEMOS, VIEWS, ADAPTER_RELEASE, create_server, _demo
from test_mcp_adapter import large_case

ROOT=Path(__file__).resolve().parent
TOOLS={"list_demo_cases",*VIEWS}


def params(cwd, enabled=False):
    args=["-E","-s",str(ROOT/"mcp_server.py")]
    if enabled:
        args.append("--allow-case-json")
    return StdioServerParameters(command=sys.executable,args=args,cwd=str(cwd))


def structured(test, reply):
    test.assertFalse(reply.isError,reply.content)
    test.assertIsInstance(reply.structuredContent,dict)
    return reply.structuredContent


class SDKPrivacy(TestCase):
    def test_constructor_does_not_read_dotenv(self):
        # No real credentials or .env files are accessed. Assert the pinned
        # SDK's dotenv reader cannot run even in a launch cwd with a fake .env.
        with TemporaryDirectory() as td:
            Path(td,".env").write_text("FASTMCP_LOG_LEVEL=DEBUG",encoding="utf8")
            old=os.getcwd()
            try:
                os.chdir(td)
                with patch.object(DotEnvSettingsSource,"_read_env_file",side_effect=AssertionError("dotenv read")):
                    create_server()
            finally:
                os.chdir(old)
        self.assertEqual(Settings.model_config["env_file"],".env")


class StdioProtocol(IsolatedAsyncioTestCase):
    async def test_default_protocol_all_demos(self):
        # Different cwd proves the absolute script config is not dependent on
        # the caller's working directory. Only repository synthetic demos.
        with TemporaryDirectory() as td:
            async with stdio_client(params(td)) as (read,write):
                async with ClientSession(read,write) as session:
                    init=await session.initialize()
                    self.assertEqual(init.serverInfo.name,"missedsignal-review")
                    available=(await session.list_tools()).tools
                    self.assertEqual({t.name for t in available},TOOLS)
                    for t in available:
                        self.assertTrue(t.annotations.readOnlyHint)
                        self.assertTrue(t.annotations.idempotentHint)
                        self.assertFalse(t.annotations.destructiveHint)
                        self.assertFalse(t.annotations.openWorldHint)
                        self.assertIsNotNone(t.outputSchema)
                        self.assertEqual(set(t.inputSchema.get("properties",{})),
                                         set() if t.name=="list_demo_cases" else {"example","case"})
                    self.assertEqual((await session.list_resources()).resources,[])
                    self.assertEqual((await session.list_prompts()).prompts,[])
                    listing=structured(self,await session.call_tool("list_demo_cases"))
                    self.assertFalse(listing["case_json_enabled"])
                    self.assertEqual(listing["adapter_release"],ADAPTER_RELEASE)
                    self.assertEqual({r["id"] for r in listing["examples"]},set(DEMOS))
                    for key in DEMOS:
                        report=analyze(_demo(key))
                        results={}
                        for op in VIEWS:
                            r=structured(self,await session.call_tool(op,{"example":key}))
                            self.assertEqual(r["engine_release"],report["release"])
                            self.assertEqual(r["case_id"],report["case_id"])
                            self.assertEqual(r["input_kind"],"bundled-synthetic")
                            self.assertTrue(r["human_review_required"])
                            self.assertFalse(r["operational_approval_granted"])
                            results[op]=r["result"]
                        self.assertEqual(results["review_diagnostics"],report["diagnostics"])
                        for i,item in enumerate([report,*report["related_replays"]]):
                            self.assertEqual(results["replay_summary"]["rules"][i]["metrics"],item["metrics"])
                            self.assertEqual(results["replay_summary"]["rules"][i]["comparison"],item["comparison"])
                            self.assertEqual(results["inspect_evidence_timing"]["rules"][i]["timeline"],item["timeline"])
                            comparison=results["compare_recorded_modeled"]["rules"][i]
                            self.assertEqual([x["observed_alerts"] for x in comparison["recorded_runs"]],[x["observed_alerts"] for x in item["runs"]])
                            self.assertEqual([x["prediction"] for x in comparison["trial_simulations"]],[x["prediction"] for x in item["trial"]])
                    denied=await session.call_tool("replay_summary",{"case":_demo("late-arrival")})
                    self.assertTrue(denied.isError)
                    self.assertIn("disabled",denied.content[0].text)
                    for args in ({},{"example":"../README.md"},{"path":"C:/secret"},
                                 {"example":"https://example.invalid"},{"example":"late-arrival","case":{}}):
                        self.assertTrue((await session.call_tool("replay_summary",args)).isError)

    async def test_operator_enabled_errors_and_recovery(self):
        with TemporaryDirectory() as td:
            async with stdio_client(params(td,True)) as (read,write):
                async with ClientSession(read,write) as session:
                    await session.initialize()
                    listing=structured(self,await session.call_tool("list_demo_cases"))
                    self.assertTrue(listing["case_json_enabled"])
                    case=_demo("late-arrival")
                    r=structured(self,await session.call_tool("compare_recorded_modeled",{"case":case}))
                    self.assertEqual(r["input_kind"],"operator-enabled-case")
                    row=r["result"]["rules"][0]
                    self.assertEqual([x["observed_alerts"] for x in row["recorded_runs"]],[0,0,0])
                    self.assertEqual(row["trial_simulations"][1]["prediction"],"MATCH")
                    self.assertIsNone(row["trial_simulations"][1]["observed_alerts"])
                    invalid=_demo("late-arrival")
                    invalid["rows"][0]["time"]="TEST-DO-NOT-ECHO"
                    bad=await session.call_tool("replay_summary",{"case":invalid})
                    self.assertTrue(bad.isError)
                    self.assertNotIn("TEST-DO-NOT-ECHO",bad.content[0].text)
                    raw=await session.call_tool("replay_summary",{"case":dict(case,rows="https://example.invalid")})
                    self.assertTrue(raw.isError)
                    excess=await session.call_tool("inspect_evidence_timing",{"case":large_case()})
                    self.assertTrue(excess.isError)
                    self.assertIn("output limits",excess.content[0].text)
                    follow=structured(self,await session.call_tool("replay_summary",{"example":"control"}))
                    self.assertEqual(follow["input_kind"],"bundled-synthetic")
