#!/usr/bin/env python3
"""Collect review leads from a frozen, extracted Artemis project. No platform calls."""

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path
import re
import sys
import textwrap

# Reuse the sibling skill's bounded inventory and link checks.
sys.dont_write_bytecode = True
from summarize_metrics import unique_object

developer_scripts = Path(__file__).resolve().parents[2] / "artemis-developer" / "scripts"
if not (developer_scripts / "snapshot_package.py").is_file():
    sys.exit("Source review requires the bundled Artemis Developer snapshot helper.")
sys.path.insert(0, str(developer_scripts))
from snapshot_package import snapshot

FIELD = re.compile(r"([\w.-]+)\s*:\s*(.*)")
QUOTED_OR_COMMENT = re.compile(r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|(?:^|\s)(?:#|//).*""")
INPUT_TEST = re.compile(
    r"""\binput\s*(?:\.\s*(?:contains|matches)\s*\(\s*|==\s*)(["'])(.*?)\1""",
    re.IGNORECASE,
)
PROMPTS = {"GOAL", "PERSONA", "LIMITATIONS", "INSTRUCTIONS"}
MARKERS = {"GUARDRAILS", "GUARDRAIL_BUILTINS", "COMPLETE", "MODEL_CONTEXT",
           "ON_RETURN", "HANDOFF", "HANDOFFS", "MAP", "REASONING", "TOOLS"}


def without_comment(value):
    for match in QUOTED_OR_COMMENT.finditer(value):
        if match[0].lstrip().startswith(("#", "//")):
            return value[:match.start()].rstrip()
    return value


def block_end(lines, start, indent):
    end = start + 1
    while end < len(lines):
        line = lines[end]
        if line.strip() and len(line) - len(line.lstrip()) <= indent:
            break
        end += 1
    return end


def prompt_lines(lines, start, end, value):
    if value and value not in {"|", "|-", "|+", ">", ">-", ">+"}:
        yield start + 1, value.strip("\"'")
    body = textwrap.dedent("\n".join(lines[start + 1:end]))
    for number, line in enumerate(body.splitlines(), start + 2):
        yield number, line


def inspect_abl(path, source, report, tokenizer):
    """Recognize indentation-delimited fields without interpreting expressions."""
    lines = source.expandtabs(4).splitlines()
    markers = defaultdict(list)
    first_rule = {}
    # Group sibling fields by their parent line, independent of declaration order.
    options = defaultdict(dict)
    stack = []
    index = 0
    while index < len(lines):
        start = index
        index += 1
        line = lines[start]
        indent = len(line) - len(line.lstrip())
        if not line.strip() or line.lstrip().startswith(("#", "//")):
            continue
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stripped = line.strip()
        if stripped.startswith("- "):
            stack.append((indent, "list item", start + 1))
            stripped = stripped[1:].lstrip()
            indent = len(line.rstrip()) - len(stripped)
        field = FIELD.fullmatch(stripped)
        if not field:
            continue
        name, value = field.groups()
        name = name.upper()
        value = without_comment(value)
        location = {"file": path, "line": start + 1}
        if name in MARKERS:
            markers[name].append(start + 1)
        if name == "GUARDRAIL_BUILTINS" and value.lower() == "false":
            report["leads"].append({**location, "check": "specialist-ownership"})
        if name in PROMPTS:
            index = block_end(lines, start, indent)
            parts = list(prompt_lines(lines, start, index, value))
            prompt = "\n".join(text for _, text in parts)
            tokens = None
            if tokenizer is not None:
                tokens = len(tokenizer.encode(prompt, add_special_tokens=False).ids)
            report["prompts"].append({**location, "field": name, "characters": len(prompt),
                                      "tokens": tokens})
            for number, text in parts:
                key = " ".join(text.split())
                if not key:
                    continue
                if key in first_rule:
                    report["leads"].append({"check": "prompt-rules", "file": path,
                                            "line": number, "first_line": first_rule[key]})
                else:
                    first_rule[key] = number
            continue
        if name == "ON_INPUT" or any(key == "ON_INPUT" for _, key, _ in stack):
            if any(any(c.isupper() for c in literal)
                   for _, literal in INPUT_TEST.findall(value)):
                report["leads"].append({**location, "check": "input-case"})
        if name in {"MAX_TURNS", "REASONING", "ACTION", "RESUME_WITH"} and stack:
            _, parent, number = stack[-1]
            options[(parent, number)][name] = (value.lower(), start + 1)
        if value.startswith(("|", ">")):
            index = block_end(lines, start, indent)
        stack.append((indent, name, start + 1))
    for (parent, number), fields in options.items():
        limit, limit_line = fields.get("MAX_TURNS", (None, None))
        if limit == "1" and fields.get("REASONING", (None,))[0] == "true":
            report["leads"].append({"file": path, "line": limit_line, "check": "iteration-limit"})
        if parent == "ON_RETURN":
            action = fields.get("ACTION", (None,))[0]
            resume = fields.get("RESUME_WITH", (None,))[0]
            if action == "continue" or (action == "resume_intent" and not resume):
                report["leads"].append({"file": path, "line": number, "check": "hand-back"})
    report["agents"].append({"file": path, "markers": dict(markers)})


def inspect_workflow(value, path, pointer, leads, node=False, collection=False):
    if isinstance(value, dict):
        kind = value.get("nodeType") or value.get("type")
        if node and isinstance(kind, str) and kind.lower() == "agent":
            leads.append({"file": path, "pointer": pointer, "check": "integration-turn"})
        for key, child in value.items():
            escaped = key.replace("~", "~0").replace("/", "~1")
            inspect_workflow(child, path, f"{pointer}/{escaped}", leads, node=collection,
                             collection=key.lower() in {"nodes", "steps"})
    elif isinstance(value, list):
        for i, child in enumerate(value):
            inspect_workflow(child, path, f"{pointer}/{i}", leads, node=collection or not pointer)


def label(value):
    return isinstance(value, str) and bool(value.strip())


def compare_environments(rows, report):
    if not isinstance(rows, list) or len(rows) < 2:
        raise ValueError("Provide at least two environment records.")
    seen = set()
    revisions = defaultdict(dict)
    connections = defaultdict(list)
    for number, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not label(row.get("environment")):
            raise ValueError("Invalid environment record.")
        name = row["environment"].strip()
        if name in seen:
            raise ValueError("Duplicate environment.")
        seen.add(name)
        agents = row.get("agents", {})
        refs = row.get("connections", [])
        if not isinstance(agents, dict) or not isinstance(refs, list):
            raise ValueError("Invalid agent revisions or connection references.")
        if not agents or not refs:
            report["limitations"].append(f"Incomplete environment evidence at row {number}.")
        for agent, version in agents.items():
            if not label(agent) or not label(version):
                raise ValueError("Use nonempty aliases and version strings.")
            revisions[agent][number] = version
        if not all(label(ref) for ref in refs):
            raise ValueError("Invalid connection reference.")
        for ref in sorted(set(refs)):
            connections[ref].append(number)
    for agent, versions in sorted(revisions.items()):
        if len(versions) < len(rows):
            report["limitations"].append(f"Missing comparable revision for {agent}.")
        if len(set(versions.values())) > 1:
            report["leads"].append({"check": "deployment-revision", "agent": agent,
                                    "rows": list(versions)})
    shared = Counter(tuple(numbers) for numbers in connections.values() if len(numbers) > 1)
    for numbers, count in sorted(shared.items()):
        report["leads"].append({"check": "shared-connection", "rows": numbers,
                                "connection_count": count})


def scan(root, environments, tokenizer):
    manifest = snapshot(root)
    report = {"schema_version": 1, "snapshot_digest": manifest["digest"], "agents": [],
              "workflows": [], "prompts": [], "leads": [], "limitations": []}
    for entry in manifest["files"]:
        path = entry["path"]
        lower = path.lower()
        is_workflow = lower.endswith(".workflow.json") or (
            lower.endswith(".json") and "workflows" in lower.split("/")[:-1])
        if not (lower.endswith(".abl") or is_workflow):
            continue
        source_file = root / path
        if source_file.is_symlink() or not source_file.is_file():
            raise ValueError("Source type changed during review.")
        with source_file.open("rb") as handle:
            content = handle.read(entry["size"] + 1)
        if hashlib.sha256(content).hexdigest() != entry["sha256"]:
            raise ValueError("Snapshot changed during review.")
        source = content.decode("utf-8-sig")
        if is_workflow:
            workflow = json.loads(source, object_pairs_hook=unique_object)
            if not isinstance(workflow, (dict, list)):
                raise ValueError("Expected a workflow object or node list.")
            inspect_workflow(workflow, path, "", report["leads"])
            report["workflows"].append(path)
        else:
            inspect_abl(path, source, report, tokenizer)
    report["leads"].sort(key=lambda row: (row["file"], row.get("line", 0)))
    if not report["agents"]:
        report["limitations"].append("No ABL files found.")
    if not report["workflows"]:
        report["limitations"].append("No recognized workflow files.")
    if environments:
        if environments.is_symlink() or not environments.is_file() or environments.stat().st_size > 1048576:
            raise ValueError("Environment evidence must be a regular file up to 1 MiB.")
        data = environments.read_bytes()
        report["environment_digest"] = hashlib.sha256(data).hexdigest()
        compare_environments(json.loads(data, object_pairs_hook=unique_object), report)
    else:
        report["limitations"].append("Deployment and connection comparisons unavailable.")
    if tokenizer is None:
        report["limitations"].append("No tokenizer supplied. Token counts unavailable.")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--environments", type=Path, help="Normalized deployment evidence JSON")
    parser.add_argument("--tokenizer", type=Path, help="Trusted local tokenizer.json for the target model")
    args = parser.parse_args()
    tokenizer = None
    if args.tokenizer:
        try:
            from tokenizers import Tokenizer
            tokenizer = Tokenizer.from_file(str(args.tokenizer))
            tokenizer.no_padding()
            tokenizer.no_truncation()
        except Exception:
            parser.error("Check the local tokenizer file and optional tokenizers package.")
    try:
        result = scan(args.root, args.environments, tokenizer)
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
