# Architecture & Implementation review

Inspect the frozen project definition, functional and technical designs, and matching ABL, prompts, routes, tools and configuration. Work read-only. Trace the selected journeys from entry through state changes to integration outcomes, including correction, cancellation and failure branches. Use the common scenario allocation for static checks. Share a concrete probe with Experience or Performance when runtime evidence would change the conclusion.

Review the [reasoning, input and prompt checks](project-checks.md#architecture--implementation). Trace routing and safeguard markers with Experience and confirm source assumptions for Performance.

## Check the platform contract

Discover the Arch MCP documentation tool named `debug_docs` through the available client. Search by the construct or behavior under review using `query`, then retrieve and read the matching section using `topic`. For platform-dependent findings record the topic/section, retrieval date, whether the result came from connected Studio or embedded fallback documentation, applicable platform version if known, exact source location and how the documented behavior applies. Distinguish platform requirements from recommended patterns and project-specific design choices. Compare alternatives against the intended journey before proposing a change.

When the tool, a topic or matching-version guidance is unavailable, record the gap and use available applicable public documentation or supplied versioned evidence. Continue source-to-design checks. Leave unsupported platform claims unverified. Documentation lookup and source inspection require no conversation attempts.

## Select checks from the actual implementation

- Follow responsibility and routing boundaries, including ambiguous requests, handoffs, loops and termination. Check whether the selected routing and reasoning modes suit the required behavior.
- Follow a corrected or cancelled field from capture through state, the confirmation summary and the tool mapping. Check authorization, confirmation and recovery before consequential calls.
- Trace integration inputs, failure and unknown outcomes, retries and duplicate effects. Inspect unnecessary serial dependencies or repeated work where they matter to the journey.

For example, a ticket summary might read the corrected location while the create-ticket tool still reads the original field. Cite both mappings and the applicable design requirement. Report the mismatch as static evidence, describe the possible user impact, and ask Experience to compare the displayed summary and submitted argument using an approved fixture. Link any observed outcome under the same finding ID.

Return applicable checks, source and documentation references, contrary evidence, conditional impact, confidence, priority and a verification criterion using the [common finding format](findings-and-report.md). A documented alternative alone does not establish a defect.
