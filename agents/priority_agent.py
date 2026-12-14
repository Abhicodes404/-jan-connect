"""Agent 2: Priority Detection Agent."""

from agents.llm import call_gemini

PRIORITY_LABELS = {
    5: "Critical",
    4: "High",
    3: "Medium",
    2: "Low",
    1: "Minor",
}

SLA_HOURS_BY_PRIORITY = {
    5: 4,
    4: 12,
    3: 24,
    2: 72,
    1: 120,
}


def _demo_priority(analysis):
    """Rule-assisted realistic priority output for DEMO_MODE."""
    cat = analysis.get("category", "Other")
    summary = (analysis.get("summary", "") + " " + " ".join(analysis.get("key_details", []))).lower()

    if any(k in summary for k in ("live", "electrocution", "spark", "open manhole", "accident", "school", "collapse", "fire")):
        prio = 5
        reason = "Immediate threat to human life and public safety near vulnerable pedestrians."
    elif cat in ("Water Supply", "Drainage & Sewage", "Public Health", "Traffic & Safety") or "3+ days" in summary or "overflow" in summary:
        prio = 4
        reason = "Disrupts essential municipal services and creates significant health or safety hazards for many residents."
    elif cat in ("Roads & Potholes", "Sanitation & Garbage", "Street Lights"):
        prio = 3
        reason = "Affects daily neighbourhood mobility, hygiene, and night-time safety for local residents."
    elif cat == "Other":
        prio = 2
        reason = "Non-emergency civic issue scheduled for standard municipal inspection."
    else:
        prio = 3
        reason = "Requires timely municipal intervention to restore normal civic service."

    return {
        "priority": prio,
        "label": PRIORITY_LABELS[prio],
        "reason": reason,
        "sla_hours": SLA_HOURS_BY_PRIORITY[prio],
    }


def detect_priority(analysis):
    """Run Agent 2 to score priority (1-5), label, reason, and SLA hours."""
    prompt = f"""You are a municipal Priority Detection Agent for JanConnect.
Evaluate the complaint analysis below using these four criteria:
1. Risk to life or physical safety
2. Number of people affected
3. Whether an essential service (water, power, sanitation, drainage, traffic) is disrupted
4. How long the problem has existed

Priority to SLA mapping (strict):
- Priority 5 (Critical): 4 hours
- Priority 4 (High): 12 hours
- Priority 3 (Medium): 24 hours
- Priority 2 (Low): 72 hours
- Priority 1 (Minor): 120 hours

Complaint Analysis:
Summary: {analysis.get("summary", "")}
Category: {analysis.get("category", "Other")}
Sub-category: {analysis.get("sub_category", "")}
Location: {analysis.get("location", "Unknown")}
Key details: {analysis.get("key_details", [])}

Return ONLY a JSON object with these exact keys:
{{
  "priority": 1 to 5 integer,
  "label": "Critical|High|Medium|Low|Minor",
  "reason": "exactly one clear sentence explaining the priority",
  "sla_hours": 4|12|24|72|120
}}"""

    fallback = {
        "priority": 3,
        "label": "Medium",
        "reason": "Assigned default medium priority for standard departmental evaluation.",
        "sla_hours": 24,
    }

    demo_data = _demo_priority(analysis)
    result, used_fallback = call_gemini(prompt, fallback=fallback, demo_response=demo_data)

    try:
        priority = int(result.get("priority", 3))
    except (ValueError, TypeError):
        priority = 3
    priority = max(1, min(5, priority))

    normalized = {
        "priority": priority,
        "label": PRIORITY_LABELS[priority],
        "reason": str(result.get("reason", fallback["reason"])).strip() or fallback["reason"],
        "sla_hours": SLA_HOURS_BY_PRIORITY[priority],
    }
    return normalized, used_fallback
