# StudySculpt AI — Submission Writeup

StudySculpt AI is an autonomous study optimization agent designed to help students maximize exam performance under extreme time constraints.

## Problem Statement

Traditional tutoring systems focus on teaching concepts sequentially, which fails when students have limited time before an exam (e.g., only 10 hours of study time for a major exam). Students are left overwhelmed, trying to learn everything at once and failing. 

StudySculpt AI solves this by acting as a **strategic scheduler**. It estimates the expected return on study time for each chapter based on marks weightage, past exam occurrence frequency, topic dependencies, and learning difficulty. It then makes active trade-off decisions: prioritizing what should be studied first, what can be postponed, and what can safely be skipped to hit the target score in the allotted time.

## Solution Architecture

StudySculpt AI is structured as a deterministic graph-based agent workflow using **ADK 2.0 Workflows**.

```mermaid
graph TD
    START[START] --> SC[Security Checkpoint]
    SC -- "safe" --> ORCH[Orchestrator Agent]
    SC -- "unsafe" --> SE[Security Event / Denied]
    ORCH --> SA[Syllabus Analyzer Agent]
    ORCH --> SP[Study Planner Agent]
    SA <--> MCP[MCP Server Tools]
    SP <--> MCP
    ORCH --> HR{Human Review}
    HR -- "approved" --> FO[Final Output & Save]
    HR -- "needs_revision" --> ORCH
```

## Concepts Used

1. **ADK 2.0 Workflows** (`app/agent.py`):
   Defines the deterministic routing graph using Python function nodes (`security_checkpoint`, `human_review`, `final_output`) and edges.
2. **LlmAgents** (`app/agent.py`):
   Instantiates three specialized models: `orchestrator`, `syllabus_analyzer`, and `study_planner`.
3. **AgentTool** (`app/agent.py`):
   Allows the `orchestrator` to delegate analysis and scheduling to sub-agents while maintaining overall conversational state.
4. **MCP Server** (`app/mcp_server.py`):
   Exposes high-performance domain tools (ROTI calculation, syllabus database, local storage) over stdio.
5. **Security Checkpoint** (`app/agent.py`):
   Scrubs PII (emails/phones), validates inputs against prompt injection, logs audit data, and enforces an academic integrity cheating check.
6. **Agents CLI & Scaffold**:
   Utilizes `agents-cli` for scaffolding, environment management, and launching the playground.

## Security Design

- **PII Scrubbing**: Input texts are run through regex filters to redact phone numbers and emails to preserve student privacy.
- **Prompt Injection Filter**: Checks for common override keywords (e.g., `ignore previous instructions`, `jailbreak`) and diverts malicious input to a terminal rejection node.
- **Academic Integrity Guard**: Detects cheating keywords (e.g., `solve my exam paper`) and blocks requests to keep the agent focused purely on study planning.
- **Structured Audit Logging**: Outputs JSON audit traces (`[AUDIT]`) for all decisions, classifying events from `INFO` to `CRITICAL` for logging systems.

## MCP Server Design

Exposes four toolsets:
1. `calculate_study_yield`: Calculates the Return on Time Investment (ROTI) based on weightage, difficulty, and frequency.
2. `fetch_syllabus_weightage`: Accesses mock topic distributions for standard tests like CS101 and AP Calculus.
3. `get_topic_dependencies`: Maps prerequisite chapters to prevent scheduling out-of-order study sequences.
4. `save_study_plan`: Persists the student's finalized study plan locally to a JSON file.

## Human-in-the-Loop (HITL) Flow

A `RequestInput` interrupt node is positioned after the orchestrator's recommendation. The run pauses, enabling the student to review the strategy.
- If the user responds with **"approve"**, the execution resumes, saves the file, and runs the `final_output` node.
- If the user provides **feedback** (e.g. "I need more time on sorting"), the workflow loops back to the orchestrator, passing the feedback through `ctx.state["student_feedback"]` to adaptively regenerate the plan.

## Demo Walkthrough

1. **Generation Phase**: User requests a 10-hour plan for AP Calculus. Security checkpoint passes, the orchestrator delegates to MCP-supported sub-agents, and a prioritized schedule is presented.
2. **Interactive Edit**: The user requests to spend more time on "Integrals". The agent processes this feedback and shifts hours away from lower-yield topics to accommodate the request.
3. **Approval**: User replies "approve". The plan is written locally to `studysculpt_plan_*.json` and the final success message is returned.

## Impact & Value Statement

StudySculpt AI targets students facing exam stress and time limitations. By converting a massive syllabus into a prioritized, actionable study guide, it reduces cognitive load, prevents wasted study hours on low-yield concepts, and ensures that preparation is strategically optimized for the highest possible score.
