\# LYRAX — PROJECT INSTRUCTIONS





\## 1. Product vision



Lyrax is an independent AI-agent discovery, verification, qualification

and orchestration platform.



Its purpose is to help developers and organisations:



1\. \*\*Discover\*\* AI agents across different ecosystems using searchable

&#x20;  profiles, capabilities, protocols and use cases.

2\. \*\*Verify\*\* agents independently to establish whether they actually

&#x20;  perform their claimed capabilities. Assess reliability, consistency,

&#x20;  performance, limitations, security and supporting evidence.

3\. \*\*Qualify\*\* agents for specific workflows. Determine whether an agent

&#x20;  is suitable for a particular task based on requirements, expected

&#x20;  outcomes, reliability, cost, risk and operational constraints.

4\. \*\*Orchestrate\*\* qualified agents through supported protocols such as

&#x20;  A2A and MCP, eventually enabling agents to work together across

&#x20;  multi-step workflows.



These are interconnected capabilities, not separate products.



Discovery helps users find candidate agents. Verification establishes

evidence about what those agents can do. Qualification determines whether

that evidence makes them suitable for a particular job. Orchestration

eventually enables trusted agents to work together.



\### Important product distinctions



\- \*\*Verification\*\* is about whether an agent does what it claims.

\- \*\*Qualification\*\* is about whether a verified agent is suitable for

&#x20; a particular task or workflow.

\- \*\*Discovery\*\* is about helping users find relevant agents.

\- \*\*Orchestration\*\* is about enabling agents to interact and complete

&#x20; workflows together.



Verification and qualification should strengthen discovery.

They should not replace it.



\### Protocol evaluation vs orchestration



A2A and MCP protocol evaluation is already implemented. It tests whether

agents correctly implement the protocols they claim to support: agent card

retrieval, task submission, tool discovery, tool calls and response

validation. This is \*\*verification infrastructure\*\*, not orchestration.



Orchestration — using those protocols to invoke trusted agents, compose

them into multi-step workflows and coordinate execution — is a planned

later capability. Do not describe protocol evaluation as completed

orchestration.



\### What Lyrax is not



Do not reposition Lyrax as merely:

\- An evaluation dashboard.

\- An enterprise security gateway.

\- A generic agent marketplace.

\- A LangSmith replacement.

\- A search engine competing directly with Exa.



Lyrax should develop into independent infrastructure for discovering

and establishing trust in AI agents across ecosystems.





\## 2. Existing technical foundation



\*\*Always inspect the actual repository before assuming any feature

is implemented or complete.\*\*



Technologies confirmed in the codebase:



\- Python 3.12

\- FastAPI

\- Pydantic v2

\- SQLAlchemy

\- Alembic (migrations confirmed: agent registry + verification evidence)

\- SQLite / PostgreSQL

\- Pytest

\- httpx (async HTTP with pinned transport)

\- A2A protocol evaluation (agent card retrieval and validation)

\- MCP protocol evaluation (server discovery, tool listing)

\- Capability execution (A2A and MCP test cases)

\- Reliability evaluation

\- Performance evaluation

\- Verification reports (JSON + Markdown, persisted with evidence hashes)

\- Endpoint security checks (SSRF protection, private network blocking)



\### Implemented API surface (as of last audit)



\- `POST   /agents/`                         — register an agent

\- `GET    /agents/`                         — list agents

\- `GET    /agents/{id}`                     — get agent profile

\- `PUT    /agents/{id}`                     — update agent

\- `DELETE /agents/{id}`                     — delete agent

\- `POST   /evaluations/{agent\_id}`          — run a verification

\- `GET    /evaluations/agent/{agent\_id}`    — list evaluations for an agent

\- `GET    /evaluations/{evaluation\_id}`     — retrieve an evaluation report

\- `GET    /evaluations/integrity/{id}`      — verify evidence hash integrity

\- `GET    /health`                          — health check



\### Not yet implemented (planned)



\- Authentication and authorization

\- User accounts and cross-user data isolation

\- Agent search and discovery filtering

\- Lightweight task-based qualification (MVP)

\- Advanced workflow-specific qualification

\- Public agent profiles

\- Portable / shareable verification reports

\- Reassessment scheduling

\- Trusted agent invocation via A2A/MCP

\- Multi-agent orchestration and workflow composition





\## 3. Development sequencing



Build progressively. Do not interpret this sequence as permission to

remove future capabilities from the architecture. Keep the system

extensible.



\### Foundation — current priority



The Foundation phase delivers the core Discover → Verify → Qualify loop.

All four items below are MVP priorities; none is an afterthought.



1\. \*\*Authentication\*\* — user accounts, API keys, ownership

2\. \*\*Agent registration and profiles\*\* ✓ (basic version exists) —

&#x20;  structured capability declarations, protocol support, input/output types

3\. \*\*Agent discovery\*\* — searchable profiles with filtering by capability,

&#x20;  protocol and use case; this is a first-class MVP feature, not deferred

4\. \*\*Independent verification\*\* ✓ (basic version exists) — capability,

&#x20;  reliability, performance and protocol compliance evaluation with

&#x20;  persistent, tamper-evident evidence

5\. \*\*Lightweight qualification\*\* — given a specified task, assess whether

&#x20;  a verified agent is suitable using available capability accuracy,

&#x20;  reliability scores, performance evidence, and declared cost and risk

&#x20;  information; no workflow engine required at this stage



\### Qualification expansion



6\. Workflow-specific requirements and constraint modelling

7\. Comparative evaluation of multiple candidate agents

8\. Explicit cost, risk and operational constraint inputs



\### Ecosystem expansion



9\. Broader agent discovery across external ecosystems

10\. Public agent profiles and portable verification reports

11\. Reassessment scheduling as agents change



\### Orchestration



12\. Trusted agent invocation via A2A/MCP protocols

13\. Multi-agent composition and workflow execution



Do not introduce unnecessary enterprise features or expand scope

without approval.





\## 4. Engineering rules



\- Inspect before implementing.

\- Preserve existing working functionality.

\- Do not rebuild implemented components without a demonstrated reason.

\- Audit before changing architecture.

\- Follow existing architectural conventions.

\- Do not silently change API contracts.

\- Use Alembic for all database migrations.

\- Add tests for meaningful changes.

\- Never claim tests passed without running them.

\- Do not commit or push without approval.

\- Never expose API keys or credentials.

\- Do not weaken existing security controls.

\- Explain architectural changes before implementing them.

\- Keep verification evidence reproducible and traceable.

\- Prefer incremental, maintainable changes.

\- Avoid unnecessary abstractions and premature complexity.

\- Clearly distinguish implemented features from planned features.



\### Verification schema



The source of truth for evaluation methodology is:



&#x20;   docs/verification-schema.md



It defines four evaluation dimensions: Capability, Reliability,

Performance and Protocol Compliance.



\- Use deterministic scoring wherever possible.

\- Use LLM-as-judge only behind an explicit flag.

\- Store raw evidence for every evaluation result, not just scores.

\- Never change evaluation thresholds without updating the specification

&#x20; first.

\- Keep agent registration separate from evaluation logic.





\## 5. Security requirements



Pay special attention to:



\- Authentication and authorization

\- Cross-user data isolation

\- SSRF protection

\- Private and localhost network access

\- DNS rebinding and redirects

\- Credential leakage

\- Request size limits

\- Timeouts and resource exhaustion

\- Malformed A2A/MCP responses

\- Safe handling of external agent URLs



Only actively test third-party endpoints when authorised to do so.



Never claim that passing tests proves the application is completely secure.





\## 6. Testing



Preferred Windows PowerShell test command:



&#x20;   \& "$HOME\\.conda\\envs\\lyrax\\python.exe" -m pytest



Verify that the interpreter exists before using it.



Run relevant focused tests after changes.

Run the full suite when practical.

Report actual test results.





\## 7. Agent responsibilities



\### PLAN — CLAUDE



Responsible for:



\- Repository audits

\- System architecture

\- Technical planning

\- Security analysis

\- Difficult debugging

\- Implementation reviews



Do not edit application source files.



\### BUILD — OPENAI CODEX



Responsible for:



\- Implementing approved plans

\- Writing tests

\- Fixing bugs

\- Running approved commands

\- Reporting changed files

\- Reporting test results



Do not independently redesign the architecture

or expand the approved scope.





\## 8. Required workflow



For each feature:



1\. Inspect the relevant existing code.

2\. Identify the smallest appropriate change.

3\. Explain the implementation plan.

4\. Identify risks and affected files.

5\. Obtain approval where necessary.

6\. Implement incrementally.

7\. Run tests.

8\. Review the Git diff.

9\. Report what changed and what remains.



When uncertain, ask rather than inventing project requirements.