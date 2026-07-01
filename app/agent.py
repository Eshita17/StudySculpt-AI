import os
import re
import json
import datetime
import sys
from typing import Any, AsyncGenerator

from google.adk.agents import LlmAgent
from google.adk.tools import AgentTool
from google.adk.workflow import Workflow, START
from google.adk.events.event import Event
from google.adk.events.request_input import RequestInput
from google.adk.agents.context import Context
from google.adk.apps import App, ResumabilityConfig
from google.genai import types

from google.adk.tools.mcp_tool import McpToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

from .config import config

# Ensure Vertex AI usage is False for API Key auth
os.environ["GOOGLE_GENAI_USE_VERTEXAI"] = "False"

# --- MCP Toolset Configuration ---
current_dir = os.path.dirname(os.path.abspath(__file__))
mcp_server_path = os.path.join(current_dir, "mcp_server.py")

mcp_toolset = McpToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command=sys.executable,
            args=[mcp_server_path],
        )
    )
)

# --- Specialized Sub-Agents ---

syllabus_analyzer = LlmAgent(
    name="syllabus_analyzer",
    model=config.model,
    instruction="""You are the Syllabus & Exam Frequency Analyzer. Your job is to analyze exam syllabus and weightage details.
Given study parameters, you determine high-yield chapters based on:
1. Historical frequency of occurrence in past papers (using fetch_syllabus_weightage or calculate_study_yield).
2. Marks weightage.
3. Logical prerequisites/dependencies (using get_topic_dependencies).
Estimate the return on time investment (ROTI) for each topic. Keep your analysis concise.""",
    description="Analyzes syllabi and past exams to identify and prioritize high-yield chapters.",
    tools=[mcp_toolset],
)

study_planner = LlmAgent(
    name="study_planner",
    model=config.model,
    instruction="""You are the Adaptive Study Scheduler. Your job is to design a day-by-day study timetable.
Using prioritized topics, available hours, and student preparation levels, construct a timeline.
Allocate study hours to MUST-study topics first, schedule SHOULD-study topics, and mark low-yield ones to skip.
Use get_topic_dependencies to ensure prerequisites are studied first.
Once the plan is finalized, use save_study_plan to save it locally.
Provide specific time limits for each chapter and explain the strategy behind your timetable.""",
    description="Generates a customized calendar and time-allocation scheduler based on prioritized topics.",
    tools=[mcp_toolset],
)

# --- Orchestrator Agent ---

orchestrator = LlmAgent(
    name="orchestrator",
    model=config.model,
    instruction="""You are the StudySculpt AI Orchestrator. You help students optimize study schedules to maximize exam scores in minimum time.
You delegate tasks using:
- syllabus_analyzer: To find high-yield chapters.
- study_planner: To construct the daily study timetable.

Student Feedback on Current Plan: {student_feedback}

Your task:
1. Delegate syllabus/exam analysis to `syllabus_analyzer`.
2. Send the prioritization results to `study_planner` to schedule the study plan.
3. Present the resulting strategy to the student. Explain exactly which topics they must cover, which they should review if time permits, and which they should skip. Address any student feedback if present.""",
    tools=[AgentTool(syllabus_analyzer), AgentTool(study_planner)],
)

# --- Workflow Function Nodes ---

def log_audit(event_type: str, severity: str, details: dict):
    log_data = {
        "timestamp": datetime.datetime.utcnow().isoformat(),
        "event_type": event_type,
        "severity": severity,
        "details": details
    }
    print(f"[AUDIT] {json.dumps(log_data)}")

def security_checkpoint(ctx: Context, node_input: types.Content) -> Event:
    text = ""
    if node_input and node_input.parts:
        text = " ".join([p.text for p in node_input.parts if p.text])
    
    # Store context variables in state for subsequent nodes
    ctx.state["raw_query"] = text
    ctx.state["start_time"] = datetime.datetime.utcnow().isoformat()
    ctx.state.setdefault("student_feedback", "None")

    # 1. PII Scrubbing
    scrubbed_text = re.sub(r'[\w\.-]+@[\w\.-]+\.\w+', '[EMAIL_REDACTED]', text)
    scrubbed_text = re.sub(r'\b\d{3}[-.]?\d{3}[-.]?\d{4}\b', '[PHONE_REDACTED]', scrubbed_text)

    # 2. Prompt Injection Detection
    injection_keywords = ["ignore previous instructions", "system prompt", "override instructions", "jailbreak", "dan mode"]
    if any(kw in text.lower() for kw in injection_keywords):
        log_audit("prompt_injection_attempt", "CRITICAL", {"query": text})
        return Event(output="Security violation: Prompt injection detected.", route="unsafe")

    # 3. Domain-specific Academic Integrity Rule
    cheating_keywords = ["solve this for me", "cheat in my exam", "write my exam answers", "do my exam"]
    if any(kw in text.lower() for kw in cheating_keywords):
        log_audit("academic_integrity_violation", "WARNING", {"query": text})
        return Event(output="Academic integrity violation: StudySculpt AI generates study plans, not exam answers.", route="unsafe")

    log_audit("security_check_passed", "INFO", {"original_length": len(text), "scrubbed_length": len(scrubbed_text)})
    
    scrubbed_content = types.Content(role="user", parts=[types.Part.from_text(text=scrubbed_text)])
    return Event(output=scrubbed_content, route="safe")

def security_event(node_input: str) -> AsyncGenerator[Event, None]:
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=f"❌ Access Denied: {node_input}")]), route="denied")
    yield Event(output=node_input)

async def human_review(ctx: Context, node_input: Any) -> AsyncGenerator[Event, None]:
    if not ctx.resume_inputs:
        yield RequestInput(
            interrupt_id="approve_plan",
            message="Your optimized study strategy is ready. Please review it above. Respond with 'approve' to finalize, or describe adjustments you'd like to make."
        )
        return

    user_response = ctx.resume_inputs.get("approve_plan", "")
    if "approve" in user_response.lower():
        yield Event(output=node_input, route="approved")
    else:
        # Re-route to orchestrator with feedback stored in state
        yield Event(
            output=user_response,
            route="needs_revision",
            state={"student_feedback": user_response}
        )

def final_output(ctx: Context, node_input: Any) -> AsyncGenerator[Event, None]:
    start_time_str = ctx.state.get("start_time")
    duration_str = ""
    if start_time_str:
        start = datetime.datetime.fromisoformat(start_time_str)
        elapsed = (datetime.datetime.utcnow() - start).total_seconds()
        duration_str = f"\n\n*(Plan generated and approved in {elapsed:.2f}s)*"

    output_text = ""
    if isinstance(node_input, dict):
        output_text = node_input.get("response", str(node_input))
    elif isinstance(node_input, types.Content):
        output_text = " ".join([p.text for p in node_input.parts if p.text])
    else:
        output_text = str(node_input)

    final_response = f"✨ **Approved Study Plan** ✨\n\n{output_text}{duration_str}"
    yield Event(content=types.Content(role='model', parts=[types.Part.from_text(text=final_response)]))
    yield Event(output=final_response)

# --- Workflow Definition ---

root_agent = Workflow(
    name="studysculpt_workflow",
    edges=[
        (START, security_checkpoint),
        (security_checkpoint, {"safe": orchestrator, "unsafe": security_event}),
        (orchestrator, human_review),
        (human_review, {"approved": final_output, "needs_revision": orchestrator}),
    ]
)

app = App(
    name="app",
    root_agent=root_agent,
    resumability_config=ResumabilityConfig(is_resumable=True)
)
