# Lyrax Milestone: Persistent Evidence Qualification

## Purpose
Demonstrate that Lyrax can read persisted verification evidence and independently compute capability-specific qualification findings via the `/agents/{id}/qualification` endpoint.

## Test details
- **Agent:** Word Reverse Agent
- **Agent ID:** 6
- **Provider:** A2A Samples
- **Requested capability:** `reverse`
- **Endpoint invoked:** `GET /agents/6/qualification?capabilities=reverse`

## Actual results
- Agent located in the registry → **yes**
- Capability declared in the profile → **true**
- Evidence available from the last evaluation → **true**
- Protocol considered in the qualification workflow → **A2A**
- Actual execution outcome reported by qualification → **PASS**
- Accuracy reported by qualification → **100%**
- Test cases executed → **1**
- Test cases passed → **1**
- Median latency → **10.76 ms**
- P95 latency → **10.76 ms**
- Failed calls collected → **0**
- Wrong answer rate → **0**
- Reliability entry → **null** (only one execution)

## Significance
1. Discovery finds registered agents and their declared capabilities.
2. Verification executes concrete tests (in this case `a2a-reverse-001`) and persists the resulting evidence/reports.
3. Qualification then retrieves that persisted evidence to answer questions about a requested capability without re-running the agent.

This milestone proves the full cycle: discovery → verification → qualification, using stored evidence for capability-specific conclusions. It is not yet a general task-matching or multi-agent orchestration system.

## Limitations
- Only one capability was requested in this qualification step.
- The qualification evidence stems from a single execution of `a2a-reverse-001` (no repeatability data).
- Reliability metrics remain unset because only one run exists.
- The three verified agents (Hello World, Palindrome, Word Reverse) all come from the same A2A Samples multitenancy project, so they are not independent implementations from different providers.
