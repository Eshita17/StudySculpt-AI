import json
import os
from typing import Dict, List, Any
from mcp.server.fastmcp import FastMCP

# Create FastMCP server instance
mcp = FastMCP("StudySculpt Tools")

@mcp.tool()
def calculate_study_yield(chapter: str, exam_frequency: float, weightage: float, difficulty: float) -> dict:
    """Computes the expected return on study time (ROTI) for a chapter.

    Args:
        chapter: Name of the chapter.
        exam_frequency: Historical frequency of questions (0.0 to 1.0).
        weightage: Marks weightage of this chapter (percentage or points).
        difficulty: Difficulty level / learning effort (1.0 to 5.0).

    Returns:
        A dict containing ROTI, category, and study recommendations.
    """
    # Safeguard against zero division
    diff = max(0.5, difficulty)
    roti = (exam_frequency * weightage) / diff
    
    if roti >= 2.0:
        category = "MUST STUDY"
        rec = "Extremely high yield. Study this first to maximize scores."
    elif roti >= 0.8:
        category = "SHOULD STUDY"
        rec = "Medium yield. Study this to secure additional marks."
    else:
        category = "SKIP / POSTPONE"
        rec = "Low yield relative to effort. Postpone or skip if hours are short."
        
    return {
        "chapter": chapter,
        "roti": round(roti, 2),
        "category": category,
        "recommendation": rec
    }

@mcp.tool()
def fetch_syllabus_weightage(subject: str) -> dict:
    """Fetches topics, marks weightage, and past exam frequency for a standard subject.

    Args:
        subject: The subject name (e.g., CS101, AP Calculus, SAT Math).

    Returns:
        A dict of chapters, weightages, and historical frequencies.
    """
    subject_normalized = subject.lower().replace(" ", "")
    
    database = {
        "apcalculus": {
            "Limits and Continuity": {"weightage": 10, "frequency": 0.9, "difficulty": 2.0},
            "Derivatives": {"weightage": 25, "frequency": 0.95, "difficulty": 3.0},
            "Applications of Derivatives": {"weightage": 20, "frequency": 0.85, "difficulty": 4.0},
            "Integrals": {"weightage": 25, "frequency": 0.9, "difficulty": 3.5},
            "Applications of Integrals": {"weightage": 10, "frequency": 0.75, "difficulty": 4.5},
            "Differential Equations": {"weightage": 10, "frequency": 0.65, "difficulty": 4.0}
        },
        "cs101": {
            "Variables and Basic I/O": {"weightage": 10, "frequency": 0.95, "difficulty": 1.0},
            "Control Structures (If/Loops)": {"weightage": 20, "frequency": 0.95, "difficulty": 1.5},
            "Functions and Scope": {"weightage": 20, "frequency": 0.9, "difficulty": 2.0},
            "Arrays and Lists": {"weightage": 25, "frequency": 0.85, "difficulty": 2.5},
            "Sorting and Searching": {"weightage": 15, "frequency": 0.7, "difficulty": 3.5},
            "Object-Oriented Programming": {"weightage": 10, "frequency": 0.6, "difficulty": 4.0}
        },
        "satmath": {
            "Heart of Algebra": {"weightage": 33, "frequency": 0.95, "difficulty": 2.0},
            "Problem Solving and Data Analysis": {"weightage": 28, "frequency": 0.9, "difficulty": 2.5},
            "Passport to Advanced Math": {"weightage": 28, "frequency": 0.85, "difficulty": 3.5},
            "Additional Topics (Geometry/Trig)": {"weightage": 11, "frequency": 0.6, "difficulty": 4.0}
        }
    }
    
    # Fallback default if subject is unknown
    default_data = {
        "Core Concepts": {"weightage": 30, "frequency": 0.9, "difficulty": 2.0},
        "Advanced Applications": {"weightage": 40, "frequency": 0.8, "difficulty": 4.0},
        "Specialized Topics": {"weightage": 30, "frequency": 0.5, "difficulty": 4.5}
    }
    
    return {
        "subject": subject,
        "chapters": database.get(subject_normalized, default_data)
    }

@mcp.tool()
def get_topic_dependencies(subject: str) -> dict:
    """Returns prerequisite topic dependencies for scheduling order.

    Args:
        subject: The subject name.

    Returns:
        A dict mapping chapters to their immediate prerequisite chapters.
    """
    subject_normalized = subject.lower().replace(" ", "")
    
    dependencies = {
        "apcalculus": {
            "Applications of Derivatives": ["Derivatives"],
            "Integrals": ["Derivatives"],
            "Applications of Integrals": ["Integrals"],
            "Differential Equations": ["Integrals"]
        },
        "cs101": {
            "Control Structures (If/Loops)": ["Variables and Basic I/O"],
            "Functions and Scope": ["Control Structures (If/Loops)"],
            "Arrays and Lists": ["Variables and Basic I/O"],
            "Sorting and Searching": ["Arrays and Lists"],
            "Object-Oriented Programming": ["Functions and Scope"]
        }
    }
    
    return {
        "subject": subject,
        "prerequisites": dependencies.get(subject_normalized, {})
    }

@mcp.tool()
def save_study_plan(student_id: str, subject: str, plan_details: str) -> dict:
    """Saves the student's study plan locally to a JSON file.

    Args:
        student_id: The unique ID of the student.
        subject: The subject of the study plan.
        plan_details: String description or JSON string of the plan.

    Returns:
        A dict with saving status and target file path.
    """
    filename = f"studysculpt_plan_{student_id.lower().replace(' ', '_')}.json"
    file_path = os.path.abspath(filename)
    
    data = {
        "student_id": student_id,
        "subject": subject,
        "created_at": os.environ.get("CURRENT_TIME", "2026-07-01"),
        "plan": plan_details
    }
    
    try:
        with open(file_path, "w") as f:
            json.dump(data, f, indent=2)
        return {"status": "success", "file": file_path, "message": "Study plan saved successfully."}
    except Exception as e:
        return {"status": "error", "message": f"Failed to save study plan: {str(e)}"}

if __name__ == "__main__":
    mcp.run(transport="stdio")
