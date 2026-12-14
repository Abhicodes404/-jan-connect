"""Agent 1: Complaint Analysis Agent (supports English, Hindi, and Kannada)."""

import re
from agents.llm import call_gemini

ALLOWED_CATEGORIES = [
    "Water Supply",
    "Electricity",
    "Roads & Potholes",
    "Sanitation & Garbage",
    "Drainage & Sewage",
    "Street Lights",
    "Traffic & Safety",
    "Public Health",
    "Other",
]


def _detect_script_language(text):
    """Detect English, Hindi (Devanagari), or Kannada from Unicode ranges."""
    if re.search(r"[\u0900-\u097F]", text):
        return "Hindi"
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "Kannada"
    return "English"


def _demo_analyze(complaint_text, optional_location):
    """Return realistic canned analysis for DEMO_MODE without API calls."""
    text_lower = complaint_text.lower()
    lang = _detect_script_language(complaint_text)
    loc = optional_location.strip() if optional_location and optional_location.strip() else "Indiranagar 2nd Stage"

    # Canned example matches + keyword matching
    if "live" in text_lower and ("wire" in text_lower or "electric" in text_lower or "spark" in text_lower):
        return {
            "summary": "Live electrical wire fallen near school gate posing immediate electrocution danger.",
            "category": "Electricity",
            "sub_category": "Fallen Live Wire",
            "location": loc,
            "language": lang,
            "key_details": ["Live high-voltage wire on road", "Sparks reported near school children", "Immediate safety hazard"],
        }
    if "manhole" in text_lower or "मैनहोल" in complaint_text or "ಮ್ಯಾನ್" in complaint_text:
        return {
            "summary": "Uncovered open manhole overflowing on busy road near school zone.",
            "category": "Drainage & Sewage",
            "sub_category": "Open Manhole",
            "location": loc,
            "language": lang,
            "key_details": ["Manhole cover missing", "High pedestrian risk", "Near school or residential area"],
        }
    if "पानी" in complaint_text or "जल" in complaint_text or "water" in text_lower or "ನೀರು" in complaint_text:
        if "stagnant" in text_lower or "dengue" in text_lower or "mosquito" in text_lower or "मच्छर" in complaint_text:
            return {
                "summary": "Stagnant water breeding mosquitoes and raising dengue fever risk.",
                "category": "Public Health",
                "sub_category": "Mosquito Breeding / Dengue Risk",
                "location": loc,
                "language": lang,
                "key_details": ["Stagnant water accumulation", "Heavy mosquito breeding", "Dengue outbreak concern"],
            }
        return {
            "summary": "No drinking water supply in residential area for three consecutive days.",
            "category": "Water Supply",
            "sub_category": "Water Supply Disruption",
            "location": loc,
            "language": lang,
            "key_details": ["Complete water outage", "Lasting 3+ days", "Multiple households affected"],
        }
    if "कचरा" in complaint_text or "गंदगी" in complaint_text or "garbage" in text_lower or "trash" in text_lower or "ಕಸ" in complaint_text:
        return {
            "summary": "Garbage uncollected for a week causing foul smell and hygiene issues.",
            "category": "Sanitation & Garbage",
            "sub_category": "Uncollected Garbage",
            "location": loc,
            "language": lang,
            "key_details": ["Waste pile overflowing", "Not collected for 7 days", "Foul odor and stray animals"],
        }
    if "ಗುಂಡಿ" in complaint_text or "ರಸ್ತೆ" in complaint_text or "pothole" in text_lower or "road" in text_lower or "ಗड्ढे" in complaint_text or "सड़क" in complaint_text:
        return {
            "summary": "Deep road potholes causing two-wheeler accidents and severe traffic slowdown.",
            "category": "Roads & Potholes",
            "sub_category": "Deep Potholes",
            "location": loc,
            "language": lang,
            "key_details": ["Multiple deep potholes", "Two-wheeler riders skidding", "Urgent road patching needed"],
        }
    if "street light" in text_lower or "streetlight" in text_lower or "dark" in text_lower or "lamp" in text_lower or "ದೀಪ" in complaint_text:
        return {
            "summary": "Street lights non-functional leaving main stretch completely dark at night.",
            "category": "Street Lights",
            "sub_category": "Non-functional Street Lights",
            "location": loc,
            "language": lang,
            "key_details": ["Multiple poles dark", "Unsafe for pedestrians at night", "Outage for several days"],
        }
    if "signal" in text_lower or "traffic" in text_lower or "accident" in text_lower or "ट्रैफिक" in complaint_text:
        return {
            "summary": "Traffic signal malfunctioning at busy junction causing gridlock and collision risk.",
            "category": "Traffic & Safety",
            "sub_category": "Signal Malfunction",
            "location": loc,
            "language": lang,
            "key_details": ["Traffic lights completely off", "Heavy peak-hour congestion", "Pedestrian crossing unsafe"],
        }
    if "sewage" in text_lower or "drain" in text_lower or "gutter" in text_lower or "नाला" in complaint_text or "ಚರಂಡಿ" in complaint_text:
        return {
            "summary": "Blocked drainage line causing raw sewage overflow onto residential street.",
            "category": "Drainage & Sewage",
            "sub_category": "Sewage Overflow",
            "location": loc,
            "language": lang,
            "key_details": ["Sewage water on road", "Health and odor hazard", "Drain blocked"],
        }
    if "power" in text_lower or "electricity" in text_lower or "transformer" in text_lower or "बिजली" in complaint_text or "ವಿದ್ಯುತ್" in complaint_text:
        return {
            "summary": "Frequent power outage and sparking transformer disrupting neighborhood electricity.",
            "category": "Electricity",
            "sub_category": "Power Outage / Transformer Issue",
            "location": loc,
            "language": lang,
            "key_details": ["Electricity disrupted", "Transformer sparking", "Affects nearby homes"],
        }

    # Generic fallback in demo mode
    words = complaint_text.strip().split()
    short_summary = " ".join(words[:14]) if lang == "English" else f"Civic issue reported in {loc} requiring municipal inspection."
    return {
        "summary": short_summary,
        "category": "Other",
        "sub_category": "General Civic Issue",
        "location": loc,
        "language": lang,
        "key_details": ["Reported via JanConnect", f"Location: {loc}", "Needs officer assessment"],
    }


def analyze_complaint(complaint_text, optional_location=""):
    """Run Agent 1 to classify, summarize (in English), and extract details."""
    clean_text = (complaint_text or "").strip()
    clean_loc = (optional_location or "").strip()
    detected_lang = _detect_script_language(clean_text)

    prompt = f"""You are a municipal Complaint Analysis Agent for JanConnect.
Understand complaints written in English, Hindi, or Kannada, and ALWAYS write the summary in English.

Allowed categories (choose EXACTLY ONE):
{", ".join(ALLOWED_CATEGORIES)}

Citizen complaint:
\"\"\"{clean_text}\"\"\"

User-supplied location (may be empty): "{clean_loc}"

Return ONLY a JSON object with these exact keys:
{{
  "summary": "concise English summary, maximum 20 words",
  "category": "one of the allowed categories",
  "sub_category": "specific issue type in 2-4 words",
  "location": "extracted or supplied location, or 'Unknown' if none",
  "language": "English, Hindi, or Kannada",
  "key_details": ["short detail 1", "short detail 2", "short detail 3"]
}}"""

    fallback = {
        "summary": "Civic complaint submitted for manual review and assessment.",
        "category": "Other",
        "sub_category": "Unclassified Issue",
        "location": clean_loc or "Unknown",
        "language": detected_lang,
        "key_details": ["Automatic analysis fallback used", f"Location: {clean_loc or 'Unknown'}"],
    }

    demo_data = _demo_analyze(clean_text, clean_loc)
    result, used_fallback = call_gemini(prompt, fallback=fallback, demo_response=demo_data)

    # Validate and normalize output strictly
    category = result.get("category", "Other")
    if category not in ALLOWED_CATEGORIES:
        category = "Other"

    summary_words = str(result.get("summary", fallback["summary"])).strip().split()
    summary = " ".join(summary_words[:20]) or fallback["summary"]

    location = str(result.get("location") or clean_loc or "Unknown").strip()
    if not location or location.lower() == "unknown":
        location = clean_loc or "Unknown"

    key_details = result.get("key_details", [])
    if not isinstance(key_details, list):
        key_details = [str(key_details)]

    normalized = {
        "summary": summary,
        "category": category,
        "sub_category": str(result.get("sub_category", "General Issue")).strip(),
        "location": location,
        "language": str(result.get("language", detected_lang)).strip() or detected_lang,
        "key_details": [str(item) for item in key_details[:5]],
    }
    return normalized, used_fallback
