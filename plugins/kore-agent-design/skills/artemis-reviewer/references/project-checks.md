# Source checks and conversation probes

The coordinator runs [review_source.py](../scripts/review_source.py) once on the frozen, extracted project folder. Keep the JSON output in the run's evidence folder outside the source. Share the same result with all scoped specialists. Tie each observation to the matching snapshot, source location and check name. Use the run ledger for all live work, including repeats. For partial inputs or unavailable helpers, inspect the affected constructs manually and record the missing coverage.

## Read the evidence

The Python 3.10+ scanner uses the bundled Developer snapshot helper to bound the inventory and bind results to the file hashes. It reads UTF-8 ABL and workflow JSON under `workflows/` or ending in `.workflow.json`. For workflows it locates agent nodes in node lists and in `nodes` or `steps` collections using `nodeType` or `type`. It returns relative source locations, prompt measurements, deployment comparisons and candidate issues. Inspect paths and identifiers for sensitive data before sharing.

- ABL inspection recognizes indentation-based fields, sibling reasoning settings, common quoted input comparisons, prompt blocks, and direct return options. Manually inspect inline structures, referenced prompts, dynamic expressions, aliases, other workflow formats and embedded project file maps. Resolve routing and ownership across files. The scanner cannot compile ABL or infer which branch ran.
- `agents[].markers` lists field locations per ABL file. A marker can occur in an unrelated path. Missing markers, an empty lead list or an unsupported export leave behavior unverified. Source warnings need a credible impact and a specific design or documentation basis.
- To measure authored prompt fields, optionally supply `--tokenizer <trusted-local-tokenizer.json>` matching the model, with the Python `tokenizers` package available. Record tokenizer identity and version. Counts exclude special tokens and use extracted text before runtime interpolation, folding, history and tool schemas. Without a tokenizer the helper reports characters and null token counts. Use matching provider telemetry for the full request.
- For environment comparisons, assemble a separate JSON array from authorized active deployment records and effective model mappings. Pass it with `--environments <file>`. Use consistent aliases for agents and connections across environments. Preserve the source evidence and row order outside the scanner. Supply only non-secret references. For example:

```json
[
  {"environment":"test","agents":{"router":"v4"},"connections":["pool-a"]},
  {"environment":"staging","agents":{"router":"v5"},"connections":["pool-a"]}
]
```

Rows are numbered from one. The report binds the comparison to the input digest and counts distinct shared references for each set of rows. This example produces a revision difference and a shared connection lead. Missing mappings or unavailable deployment access leave the corresponding comparison incomplete.

## Select applicable checks

For a full review, account for all nine checks in coverage. Record the evidence, or explain why the check is out of scope, blocked or untested. For a focused review select the relevant subset. Follow [architecture review](architecture-review.md) to check version-dependent behavior with Arch `debug_docs`. Reconcile each candidate with the design, actual configuration and any matching traces. Keep one finding ID across categories.

### Architecture & Implementation

1. **Reasoning completion** (`iteration-limit`). At a reasoning step limited to one cycle, check whether a tool result still needs another model decision. Inspect exit conditions and the next response. Ask Experience to contrast a tool path with a direct answer. Look for a failure message followed by success, missing output or exhaustion evidence. A step designed to exit immediately can be correct.
2. **Input matching** (`input-case`). Inspect mixed-case literals in `ON_INPUT` equality, contains and pattern conditions. Check input normalization, regex flags and supported operators. Compare two casing variants and a genuine non-match. Report the actual branch selected. Avoid prescribing lower case across runtimes.
3. **Routing instructions** (`prompt-rules`). Compare the routing agent's goal, persona, limitations and instructions. Inspect repeated lines for duplicate or conflicting routing rules, valid categories, exceptions and precedence. Use the first and repeated line locations. For an authorized rewrite, map every original rule to its new location or an approved removal. Compare ambiguous requests and exceptions before and after, including actual model behavior.

### Experience

4. **Follow-up context** (`follow-up-context`). Use the handoff, completion and `MODEL_CONTEXT` locations to identify information needed later. Complete one task, then ask a context-dependent question on a later turn. Compare with a self-contained paraphrase. Inspect the route selected and the facts actually visible to the deciding agent. Message counts alone cannot establish missing context.
5. **Specialist ownership** (`specialist-ownership`). Identify which agent receives the next input when a specialist stays active. Compare effective safeguards and returned fields across both agents, including any explicit disabling of built-ins. With approved synthetic data exercise a protected request, a correction and a system update during that interval. Verify consistent policy outcomes and that revised state survives return.
6. **Return routing** (`hand-back`). Inspect the action, forwarded input, return mappings and completion paths. While a specialist owns the conversation, switch to another supported goal. Trace the new request through release to the intended recipient. Check for lost, delayed, replayed or duplicate work. Use ordinary completion as a control. Determine whether same-turn routing is required before flagging a wait.

### Performance and environment comparisons

7. **Integration traffic** (`integration-turn`). Inspect workflow agent nodes and other callers for background data delivered as user input. Identify the recipient, visible reply, persisted history, extra model calls, tokens and elapsed time. Compare an equivalent journey without the update when permitted. Evaluate supported session metadata for context that requires no conversation.
8. **Deployment identity** (`deployment-revision`). Before comparing environments, have the coordinator verify the active revision of every relevant agent, including specialists, from deployment manifests or equivalent evidence. Separate different revisions in results. Describe intentional differences and leave environment-only attribution unresolved until comparable builds are available.
9. **Resource contention** (`shared-connection`). Trace effective model overrides and quota ownership across environments. A common alias warrants checking whether capacity is actually shared. Correlate approved traffic and throttling evidence before attributing latency. Recommend isolation when contention or an explicit isolation requirement warrants it. Keep load generation outside diagnostic tests.

## Verify the observation

For a ticket correction, compare the original and corrected destination in the visible summary and the permitted tool arguments. If a specialist relinquishes control, verify that the coordinator receives the correction exactly once. Attribute a stale value to the first confirmed point of divergence. Distinguish a missing field in the trace from a missing field in the actual request.

For intermittent behavior, reserve remaining attempts for repeated controls with one variable changed at a time. Report failures over attempts and preserve passing controls. Reconstruct trace order within the same clock domain using event times and documented ordering metadata. Reconcile pagination, interleaving, duplicated events and reused turn identifiers before counting. Use sequential user-turn numbers for the metrics helper and link them to original event IDs. Mark unresolved ordering or missing measurements explicitly.
