"""Agent 4: Resolution Tracking Agent (SLA rules + polite citizen message)."""

from datetime import datetime
from agents.llm import call_gemini

VALID_STATUSES = ["Submitted", "Assigned", "In Progress", "Resolved"]


def compute_sla_state(created_at_str, sla_hours, status, now=None):
    """Compare elapsed hours against SLA and return overdue/escalation metrics."""
    now = now or datetime.now()
    try:
        created_dt = datetime.fromisoformat(created_at_str)
    except (ValueError, TypeError):
        created_dt = now

    elapsed_hours = max(0.0, (now - created_dt).total_seconds() / 3600.0)
    sla = max(1, int(sla_hours or 24))
    remaining_hours = sla - elapsed_hours

    if status == "Resolved":
        is_overdue = 0
        escalation_level = 0
    elif elapsed_hours > 1.5 * sla:
        is_overdue = 1
        escalation_level = 2  # Department Head
    elif elapsed_hours > sla:
        is_overdue = 1
        escalation_level = 1  # Supervisor
    else:
        is_overdue = 0
        escalation_level = 0

    return {
        "elapsed_hours": round(elapsed_hours, 1),
        "remaining_hours": round(remaining_hours, 1),
        "overdue_by_hours": round(max(0.0, elapsed_hours - sla), 1),
        "is_overdue": is_overdue,
        "escalation_level": escalation_level,
    }


def _demo_citizen_message(complaint_id, summary, department, status, sla_hours, is_overdue, escalation_level):
    """Return a warm, clear status message for DEMO_MODE."""
    if status == "Submitted":
        return (
            f"Thank you for reporting '{summary}' (ID: {complaint_id}). "
            f"Your complaint has been routed to {department} with a target resolution SLA of {sla_hours} hours."
        )
    if status == "Assigned":
        esc_note = " It has been prioritized for supervisor attention." if is_overdue else ""
        return (
            f"Update on {complaint_id}: {department} has assigned a field officer to inspect your issue.{esc_note}"
        )
    if status == "In Progress":
        esc_note = (
            " Escalated to senior management to expedite completion."
            if escalation_level >= 2
            else ""
        )
        return (
            f"Good news on {complaint_id}: Our {department} crew is actively working on resolving the issue.{esc_note}"
        )
    return (
        f"Your complaint {complaint_id} has been resolved by {department}. "
        f"Thank you for helping make our community better with JanConnect!"
    )


def generate_citizen_message(complaint_id, summary, department, status, sla_hours, is_overdue=0, escalation_level=0):
    """Call Gemini once (with safe fallback) to generate a short polite citizen update."""
    prompt = f"""You are the JanConnect Citizen Resolution Tracking Agent.
Write one short, polite, reassuring message (2 sentences max) for a citizen about their complaint status.

Details:
- Complaint ID: {complaint_id}
- Issue Summary: {summary}
- Assigned Department: {department}
- Current Status: {status}
- SLA Hours: {sla_hours}
- Overdue: {"Yes" if is_overdue else "No"}
- Escalation Level: {escalation_level} (0=None, 1=Supervisor, 2=Department Head)

Return ONLY a JSON object:
{{"citizen_message": "polite 1-2 sentence update"}}"""

    fallback_msg = _demo_citizen_message(
        complaint_id, summary, department, status, sla_hours, is_overdue, escalation_level
    )
    fallback = {"citizen_message": fallback_msg}
    demo_data = {"citizen_message": fallback_msg}

    result, used_fallback = call_gemini(prompt, fallback=fallback, demo_response=demo_data)
    msg = str(result.get("citizen_message", fallback_msg)).strip() or fallback_msg
    return msg, used_fallback


def track_status_update(complaint, new_status):
    """Apply Agent 4 rules and citizen message generation for a status transition."""
    if new_status not in VALID_STATUSES:
        new_status = complaint.get("status", "Submitted")

    sla_state = compute_sla_state(
        complaint["created_at"],
        complaint["sla_hours"],
        new_status,
    )
    citizen_message, used_fallback = generate_citizen_message(
        complaint_id=complaint["id"],
        summary=complaint["summary"],
        department=complaint["department"],
        status=new_status,
        sla_hours=complaint["sla_hours"],
        is_overdue=sla_state["is_overdue"],
        escalation_level=sla_state["escalation_level"],
    )

    return {
        "status": new_status,
        "is_overdue": sla_state["is_overdue"],
        "escalation_level": sla_state["escalation_level"],
        "citizen_message": citizen_message,
        "used_fallback": used_fallback,
    }
