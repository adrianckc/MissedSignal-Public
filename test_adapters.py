"""Synthetic exports. Each profile should preserve timing and evidence semantics."""
import json
import unittest

from app import examples
from engine import analyze


class ExportTests(unittest.TestCase):
    def setUp(self):
        self.cases = list(examples()["cases"].values())
        self.c = self.cases[10]

    def run_export(self, profile, rows, **kw):
        return analyze(dict(self.c, profile=profile, rows=rows, **kw))

    def test_native_shapes(self):
        for c in self.cases[10:13]:
            with self.subTest(profile=c["profile"]):
                r = analyze(c)
                self.assertEqual(r["timeline"][0]["time"], "2026-12-01T10:01:00+00:00")
                self.assertEqual(r["timeline"][0]["ingested"], "2026-12-01T10:03:00+00:00")
                self.assertEqual(r["runs"][0]["prediction"], "LATE_ARRIVAL")
                self.assertEqual(r["trial"][1]["prediction"], "MATCH")
                self.assertEqual(r["runs"][0]["ticket"], None)
                self.assertEqual(r["release"], "1.0.0")

    def test_analysis_does_not_modify_original_evidence(self):
        for c in self.cases:
            raw = json.dumps(c, sort_keys=True)
            analyze(c)
            self.assertEqual(json.dumps(c, sort_keys=True), raw)
        self.c["rows"]["events"][0]["eventCount"] = 2
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            analyze(self.c)

    def test_qradar_clock(self):
        row = self.c["rows"]["events"][0]
        del row["available"]
        self.assertEqual(analyze(self.c)["runs"][0]["result"], "INSUFFICIENT_EVIDENCE")
        self.c["mapping"] = {"time":"startTime"}
        self.assertEqual(analyze(self.c)["timeline"][0]["time"], "2026-12-01T10:02:00+00:00")
        row["eventcount"] = 3
        with self.assertRaisesRegex(ValueError, "aggregated"):
            analyze(self.c)

    def test_azure_tables(self):
        doc = self.cases[11]["rows"]
        doc["tables"].append({"name":"Stats","columns":[{"name":"other"}],"rows":[[0]]})
        with self.assertRaisesRegex(ValueError, "table_name"):
            self.run_export("sentinel",doc)
        doc["error"] = {"code":"PartialError"}
        r = self.run_export("sentinel",json.dumps(doc,indent=2),table_name="PrimaryResult")
        self.assertFalse(r["import_audit"]["complete"])
        self.assertEqual(r["runs"][0]["prediction"],"INSUFFICIENT_EVIDENCE")
        doc["tables"][0]["rows"][0].pop()
        with self.assertRaisesRegex(ValueError, "length"):
            self.run_export("sentinel",doc,table_name="PrimaryResult")

    def test_splunk_formats(self):
        source = self.cases[12]["rows"]
        row = dict(zip(source["fields"],source["rows"][0]))
        for doc in ({"results":[row]}, {"fields":source["fields"],
                    "columns":[[v] for v in row.values()]},
                    json.dumps({"preview":False, "result":row})+"\n"+
                    json.dumps({"preview":False,"result":dict(row,id="second")})):
            r = self.run_export("splunk",doc)
            self.assertIn("SP-13",r["runs"][0]["late"])
        with self.assertRaisesRegex(ValueError, "Preview"):
            self.run_export("splunk",dict(source, preview=True))
        self.assertFalse(self.run_export("splunk",dict(source,init_offset=5))["import_audit"]["complete"])

    def test_search_partial(self):
        doc = self.cases[13]["rows"]
        for profile in ("elastic","opensearch"):
            self.assertFalse(self.run_export(profile, doc)["import_audit"]["complete"])
        doc["hits"]["total"]["value"] = 1
        self.assertTrue(self.run_export("elastic",doc)["import_audit"]["complete"])
        for flag in ({"timed_out":True},{"_shards":{"failed":1}},{"terminated_early":True}):
            self.assertFalse(self.run_export("elastic",dict(doc,**flag))["import_audit"]["complete"])
        doc["hits"]["hits"][0].pop("_source")
        with self.assertRaisesRegex(ValueError, "_source"):
            self.run_export("elastic",doc)

    def test_messages(self):
        for profile,key,clock in [("graylog","message","timestamp"),("sumo","map","_messagetime")]:
            doc = {"messages":[{key:{clock:1796119260,"result":"success","available":1796119300}}]}
            self.assertEqual(self.run_export(profile, doc)["runs"][0]["prediction"],"MATCH")

    def test_custom_path(self):
        doc = {"data":{"items":[{"ts":1796119260,"id":0,"result":"success"}]}}
        r = self.run_export("custom",doc,records_path="data.items", mapping={"time":"ts"})
        self.assertEqual(r["timeline"][0]["id"],"0")
        self.assertEqual(r["import_audit"]["generated_ids"],0)

    def test_schema_errors(self):
        for raw in ('{"time":1,"time":2}', 'id,time\n1', 'id,id\n1,2', '{}', ''):
            with self.assertRaises(ValueError):
                self.run_export("generic",raw)

    def test_execution_history(self):
        self.c["runs"] = self.c["runs"].replace(",0,",",1,true")
        self.assertEqual(analyze(self.c)["runs"][0]["ticket"], True)
        self.c["runs"] = self.c["runs"].replace("true","maybe")
        with self.assertRaisesRegex(ValueError, "ticket"):
            analyze(self.c)
