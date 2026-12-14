"""Agent 3: Department Routing Agent."""

from agents.llm import call_gemini

ALLOWED_DEPARTMENTS = [
    "Water Supply Board",
    "Electricity Board",
    "Roads & Public Works",
    "Sanitation Department",
    "Drainage & Sewerage Board",
    "Street Lighting Division",
    "Traffic Police",
    "Public Health Department",
    "Manual Review",
]

CATEGORY_TO_DEPARTMENT = {
    "Water Supply": ("Water Supply Board", "Drainage & Sewerage Board", 0.94),
    "Electricity": ("Electricity Board", "Street Lighting Division", 0.95),
    "Roads & Potholes": ("Roads & Public Works", "Traffic Police", 0.92),
    "Sanitation & Garbage": ("Sanitation Department", "Public Health Department", 0.93),
    "Drainage & Sewage": ("Drainage & Sewerage Board", "Public Health Department", 0.91),
    "Street Lights": ("Street Lighting Division", "Electricity Board", 0.90),
    "Traffic & Safety": ("Traffic Police", "Roads & Public Works", 0.91),
    "Public Health": ("Public Health Department", "Sanitation Department", 0.92),
    "Other": ("Manual Review", "Roads & Public Works", 0.45),
}


def _demo_route(category, location, priority):
    """Return realistic department routing for DEMO_MODE."""
    dept, sec_dept, conf = CATEGORY_TO_DEPARTMENT.get(
        category, ("Manual Review", "Roads & Public Works", 0.45)
    )
    if conf < 0.6:
        dept = "Manual Review"
        reason = f"Issue category '{category}' requires manual triage before assigning a field team."
    else:
        reason = (
            f"Routed to {dept} based on '{category}' classification at {location} "
            f"(Priority {priority})."
        )
    return {
        "department": dept,
        "secondary_department": sec_dept,
        "confidence": conf,
        "routing_reason": reason,
    }


def route_complaint(category, location, priority):
    """Run Agent 3 to assign primary/secondary department and enforce 0.6 confidence gate."""
    prompt = f"""You are a municipal Department Routing Agent for JanConnect.
Choose the primary department ONLY from this exact list (do NOT invent any other department):
{", ".join(ALLOWED_DEPARTMENTS)}

Input:
- Category: {category}
- Location: {location}
- Priority: {priority} (5=Critical, 1=Minor)

Rules:
- Pick the single best primary department and a secondary supporting department from the allowed list.
- Provide a confidence score from 0.0 to 1.0.
- If the category is ambiguous or 'Other', set confidence below 0.6 and department to 'Manual Review'.

Return ONLY a JSON object with these exact keys:
{{
  "department": "one of the allowed departments",
  "secondary_department": "one of the allowed departments",
  "confidence": 0.0 to 1.0 float,
  "routing_reason": "one clear sentence explaining the routing choice"
}}"""

    fallback = {
        "department": "Manual Review",
        "secondary_department": "Public Health Department",
        "confidence": 0.4,
        "routing_reason": "Routed to Manual Review because automated routing fell back to safety defaults.",
    }

    demo_data = _demo_route(category, location, priority)
    result, used_fallback = call_gemini(prompt, fallback=fallback, demo_response=demo_data)

    department = str(result.get("department", "Manual Review")).strip()
    secondary = str(result.get("secondary_department", "")).strip()
    try:
        confidence = float(result.get("confidence", 0.0))
    except (ValueError, TypeError):
        confidence = 0.0
    confidence = max(0.0, min(1.0, round(confidence, 2)))

    if department not in ALLOWED_DEPARTMENTS or confidence < 0.6:
        department = "Manual Review"
    if secondary not in ALLOWED_DEPARTMENTS:
        secondary = "Manual Review" if department != "Manual Review" else ""

    normalized = {
        "department": department,
        "secondary_department": secondary,
        "confidence": confidence,
        "routing_reason": str(result.get("routing_reason", fallback["routing_reason"])).strip()
        or fallback["routing_reason"],
    }
    return normalized, used_fallback
