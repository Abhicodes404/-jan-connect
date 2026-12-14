"""Pipeline orchestrating Agents 1 to 4 for complaint submission."""

from datetime import datetime
import db
from agents.analysis_agent import analyze_complaint
from agents.priority_agent import detect_priority
from agents.routing_agent import route_complaint
from agents.tracking_agent import generate_citizen_message


def run_complaint_pipeline(raw_text, location="", citizen_info=None):
    """Run Agents 1->2->3->4, detect duplicates, persist to SQLite, and return full record."""
    citizen_info = citizen_info or {}

    # Agent 1: Multilingual Complaint Analysis
    analysis, fb1 = analyze_complaint(raw_text, location)

    # Agent 2: Priority Detection & SLA
    priority_data, fb2 = detect_priority(analysis)

    # Agent 3: Department Routing
    routing_data, fb3 = route_complaint(
        analysis["category"],
        analysis["location"],
        priority_data["priority"],
    )

    # Check for existing unresolved duplicate in same category & similar location
    duplicate_match = db.find_duplicate(analysis["category"], analysis["location"])
    duplicate_of = duplicate_match["id"] if duplicate_match else None

    # Pre-generate ID so Agent 4 can include it in the initial citizen message
    complaint_id = db.generate_next_id()
    now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    reported_dt = citizen_info.get("reported_datetime") or now_iso

    # Agent 4: Initial tracking message
    citizen_message, fb4 = generate_citizen_message(
        complaint_id=complaint_id,
        summary=analysis["summary"],
        department=routing_data["department"],
        status="Submitted",
        sla_hours=priority_data["sla_hours"],
        is_overdue=0,
        escalation_level=0,
    )

    used_fallback = 1 if (fb1 or fb2 or fb3 or fb4) else 0

    record = {
        "id": complaint_id,
        "raw_text": raw_text.strip(),
        "summary": analysis["summary"],
        "category": analysis["category"],
        "sub_category": analysis["sub_category"],
        "location": analysis["location"],
        "language": analysis["language"],
        "key_details": analysis["key_details"],
        "priority": priority_data["priority"],
        "priority_label": priority_data["label"],
        "priority_reason": priority_data["reason"],
        "sla_hours": priority_data["sla_hours"],
        "department": routing_data["department"],
        "secondary_department": routing_data["secondary_department"],
        "routing_confidence": routing_data["confidence"],
        "routing_reason": routing_data["routing_reason"],
        "status": "Submitted",
        "created_at": now_iso,
        "updated_at": now_iso,
        "is_overdue": 0,
        "escalation_level": 0,
        "citizen_message": citizen_message,
        "duplicate_of": duplicate_of,
        "citizen_name": citizen_info.get("name", "Citizen"),
        "citizen_phone": citizen_info.get("phone", ""),
        "citizen_address": citizen_info.get("address", analysis["location"]),
        "reported_datetime": reported_dt,
        "preferred_language": citizen_info.get("language", analysis["language"]),
        "used_fallback": used_fallback,
    }

    db.insert_complaint(record)
    return db.get_complaint(complaint_id)
