import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "review_source.py"


class SourceReview(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "snapshot"
        self.root.mkdir()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_scan(self, *args, success=True):
        result = subprocess.run([sys.executable, str(SCRIPT), str(self.root), *args],
                                capture_output=True, text=True)
        if not success:
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
            return result.stderr
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("PRIVATE_SAMPLE", result.stdout)
        return json.loads(result.stdout)

    def test_scoped_rules_and_prompt_locations(self):
        self.write("agents/router.agent.abl", """AGENT: Router
GOAL: |
  Route by topic PRIVATE_SAMPLE
  MAX_TURNS: 1
PERSONA: Route by topic PRIVATE_SAMPLE
FLOW:
  route:
    REASONING: true
    MAX_TURNS: 1
    TOOLS: [select]
  ask:
    ON_INPUT:
      - IF: input.contains("VIP")
        THEN: handle
      - IF: input == 'Other'
      - IF: input.matches("A.*")
    ON_RETURN:
      ACTION: continue
""")
        data = self.run_scan()
        self.assertEqual(data, self.run_scan())
        self.assertEqual([(row["check"], row["line"]) for row in data["leads"]],
                         [("prompt-rules", 5), ("iteration-limit", 9), ("input-case", 13),
                          ("input-case", 15), ("input-case", 16), ("hand-back", 17)])
        self.assertEqual(data["leads"][0]["first_line"], 3)
        self.assertEqual(len(data["prompts"]), 2)
        self.assertIsNone(data["prompts"][0]["tokens"])

    def test_controls_and_nested_scopes(self):
        self.write("safe.abl", """# MAX_TURNS: 1
FLOW:
  one:
    REASONING: false
    MAX_TURNS: 1
    ON_INPUT:
      - IF: input == "ok" # input == "NO"
    ON_RETURN:
      ACTION: resume_intent
      RESUME_WITH: forwarded_return_message
  two:
    REASONING: true
    MAX_TURNS: 10
    WHEN: input.contains("VIP")
    GOAL: |
      ON_INPUT:
        IF: input == "EXAMPLE"
""")
        self.assertEqual(self.run_scan()["leads"], [])

    def test_followup_and_specialist_evidence(self):
        self.write("child.abl", """AGENT: Helper
GUARDRAILS:
  - check
EXECUTION:
  guardrail_builtins: true
FLOW:
  answer:
    MODEL_CONTEXT: PRIVATE_SAMPLE
    COMPLETE: true
    ON_RETURN:
      ACTION: resume_intent
""")
        data = self.run_scan()
        self.assertEqual(data["leads"][0]["check"], "hand-back")
        self.assertEqual(data["agents"][0]["markers"],
                         {"GUARDRAILS": [2], "GUARDRAIL_BUILTINS": [5],
                          "MODEL_CONTEXT": [8], "COMPLETE": [9], "ON_RETURN": [10]})

    def test_reordered_flags_and_disabled_guardrails(self):
        self.write("helper.abl", """EXECUTION:
  guardrail_builtins: false
FLOW:
  old:
    MAX_TURNS: 1
    REASONING: true
  new:
    MAX_TURNS: 1
    REASONING: false
    ON_RETURN:
      MAP:
        action: continue
  final:
    ON_INPUT:
      - IF: input == "straße"
""")
        self.assertEqual([lead["check"] for lead in self.run_scan()["leads"]],
                         ["specialist-ownership", "iteration-limit"])

    def test_list_steps_quoted_hash_and_trailing_comments(self):
        self.write("router.abl", """FLOW:
  - REASONING: true
    MAX_TURNS: 1
  - REASONING: false
    MAX_TURNS: 1
    ON_INPUT:
      - IF: input == "Track #ID"
      - IF: input == "ok" // input == "NO"
      - IF: input == "user" # input == "NO"
""")
        self.assertEqual([(r["check"], r["line"]) for r in self.run_scan()["leads"]],
                         [("iteration-limit", 3), ("input-case", 7)])

    def test_nested_workflow_and_unrelated_metadata(self):
        self.write("branch.workflow.json", json.dumps({
            "metadata": {"type": "agent"},
            "steps": {"a/b~c": {"type": "step", "nodeType": "agent"},
                      "other": {"type": "http", "payload": {"type": "agent"}}}
        }))
        self.assertEqual([r["pointer"] for r in self.run_scan()["leads"]], ["/steps/a~1b~0c"])

    def test_optional_local_tokenizer(self):
        try:
            from tokenizers import Tokenizer, models, pre_tokenizers
        except ImportError:
            self.skipTest("Optional tokenizer unavailable")
        tokenizer = Tokenizer(models.WordLevel({"one": 0, "two": 1}))
        tokenizer.pre_tokenizer = pre_tokenizers.Whitespace()
        tokenizer.enable_truncation(max_length=1)
        path = self.root.parent / "tokenizer.json"
        tokenizer.save(str(path))
        self.write("demo.abl", "GOAL: one two")
        result = self.run_scan("--tokenizer", str(path))
        self.assertEqual(result["prompts"][0]["tokens"], 2)

    def test_workflow_nodes(self):
        workflow = {"nodes": [{"type": "agent", "data": {"message": "PRIVATE_SAMPLE"}},
                              {"type": "other", "message": "hello"}]}
        self.write("workflows/update.json", json.dumps(workflow))
        self.write("other.json", json.dumps(workflow))
        data = self.run_scan()
        self.assertEqual(len(data["leads"]), 1)
        self.assertEqual(data["leads"][0]["check"], "integration-turn")
        self.assertEqual(data["leads"][0]["pointer"], "/nodes/0")

    def test_environment_comparison(self):
        source = self.root.parent / "deployments.json"
        source.write_text(json.dumps([
            {"environment": "alpha", "agents": {"agent": "1"}, "connections": ["PRIVATE_SAMPLE", "other", "other"]},
            {"environment": "beta", "agents": {"agent": "2"}, "connections": ["PRIVATE_SAMPLE", "other", "other"]},
            {"environment": "gamma", "agents": {"agent": "2"}, "connections": ["isolated"]}]))
        data = self.run_scan("--environments", str(source))
        self.assertEqual([row["check"] for row in data["leads"]],
                         ["deployment-revision", "shared-connection"])
        self.assertEqual(data["leads"][1]["rows"], [1, 2])
        self.assertEqual(data["leads"][1]["connection_count"], 2)
        source.write_text('[{"environment":"test"}, {"environment":"test"}]')
        self.run_scan("--environments", str(source), success=False)

    def test_missing_coverage_and_bad_input(self):
        self.write("project.txt", "unrecognized")
        self.assertTrue(self.run_scan()["limitations"])
        self.write("workflows/bad.json", "{")
        self.run_scan(success=False)
        self.write("workflows/bad.json", '{"nodes": [], "nodes": []}')
        self.assertIn("duplicate JSON field", self.run_scan(success=False))
        self.write("workflows/bad.json", "null")
        self.run_scan(success=False)
        (self.root / "link.abl").symlink_to(self.root / "project.txt")
        self.assertIn("symlink", self.run_scan(success=False).lower())
