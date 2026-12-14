"""JanConnect – Smart Public Complaint Management (Flask Web Application)."""

from datetime import datetime
import os
from dotenv import load_dotenv
from flask import Flask, flash, redirect, render_template, request, session, url_for

import db
from agents.analysis_agent import ALLOWED_CATEGORIES
from agents.llm import is_demo_mode
from agents.pipeline import run_complaint_pipeline
from agents.routing_agent import ALLOWED_DEPARTMENTS
from agents.tracking_agent import VALID_STATUSES, compute_sla_state, track_status_update

load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY", "janconnect-hackathon-secret-2026")

# Ensure database table exists on startup
db.init_db()

EXAMPLE_COMPLAINTS = {
    "1": {
        "label": "Critical Safety (Live Wire)",
        "text": "A live electrical wire fell down near the Indiranagar primary school gate and is sparking on the wet road. Children are walking nearby.",
        "location": "Indiranagar 2nd Stage, Near Primary School",
    },
    "2": {
        "label": "Hindi (Water Supply)",
        "text": "हमारे जयनगर 4 ब्लॉक में पिछले तीन दिनों से पीने का पानी बिल्कुल नहीं आ रहा है। कृपया तुरंत टैंकर या सप्लाई की व्यवस्था करें।",
        "location": "Jayanagar 4th Block",
    },
    "3": {
        "label": "Kannada (Road Potholes)",
        "text": "ಕೋರಮಂಗಲ 4ನೇ ಬ್ಲಾಕ್ ಮುಖ್ಯ ರಸ್ತೆಯಲ್ಲಿ ಆಳವಾದ ಗುಂಡಿಗಳು ಬಿದ್ದಿದ್ದು, ದ್ವಿಚಕ್ರ ವಾಹನ ಸವಾರರು ಪ್ರತಿದಿನ ಬಿದ್ದು ಗಾಯಗೊಳ್ಳುತ್ತಿದ್ದಾರೆ.",
        "location": "Koramangala 4th Block Main Road",
    },
    "4": {
        "label": "Sanitation & Drainage",
        "text": "Garbage has not been collected for over a week near HSR Layout Sector 2 park, and the side drain is overflowing onto the footpath.",
        "location": "HSR Layout Sector 2",
    },
}

# Deterministic coordinates (% x, y) for known Bengaluru areas on the pure-CSS locality map
LOCALITY_COORDS = [
    ("malleshwaram", (24, 24)),
    ("rajajinagar", (18, 38)),
    ("yelahanka", (45, 12)),
    ("hebbal", (48, 22)),
    ("cunningham", (44, 38)),
    ("mg road", (52, 46)),
    ("church street", (50, 44)),
    ("old airport", (68, 48)),
    ("indiranagar", (72, 42)),
    ("whitefield", (88, 44)),
    ("koramangala", (62, 66)),
    ("hsr", (70, 76)),
    ("bellandur", (82, 72)),
    ("btm", (56, 76)),
    ("silk board", (62, 82)),
    ("jayanagar", (40, 68)),
    ("banashankari", (28, 76)),
    ("jp nagar", (42, 84)),
    ("electronics city", (72, 90)),
]


def _pin_position(location, complaint_id):
    """Map a locality string to deterministic (x%, y%) coordinates on the CSS map."""
    loc_lower = (location or "").lower()
    for keyword, (base_x, base_y) in LOCALITY_COORDS:
        if keyword in loc_lower:
            # Small deterministic offset by ID so nearby pins don't overlap identically
            try:
                num = int(complaint_id.split("-")[1])
            except (IndexError, ValueError):
                num = 1
            dx = ((num * 7) % 9) - 4
            dy = ((num * 5) % 9) - 4
            return max(8, min(92, base_x + dx)), max(10, min(90, base_y + dy))

    # Deterministic fallback placement based on complaint ID hash
    seed = sum(ord(ch) for ch in (loc_lower + complaint_id))
    return 15 + (seed % 70), 18 + ((seed * 3) % 66)


def _current_user():
    """Return active session user context with safe defaults."""
    return {
        "role": session.get("role", "guest"),
        "name": session.get("user_name", ""),
        "phone": session.get("user_phone", ""),
        "address": session.get("user_address", ""),
        "reported_datetime": session.get("reported_datetime", ""),
        "language": session.get("user_language", "English"),
        "department": session.get("officer_dept", "All"),
    }


def _enrich_sla(complaint):
    """Attach computed SLA timing fields to a complaint dict for template display."""
    if not complaint:
        return None
    sla_info = compute_sla_state(
        complaint["created_at"],
        complaint["sla_hours"],
        complaint["status"],
    )
    complaint["sla_info"] = sla_info
    return complaint


@app.context_processor
def inject_globals():
    """Expose user context and demo mode indicator to all templates."""
    return {
        "current_user": _current_user(),
        "demo_mode": is_demo_mode(),
        "allowed_categories": ALLOWED_CATEGORIES,
        "allowed_departments": ALLOWED_DEPARTMENTS,
    }


@app.route("/", methods=["GET"])
def login_page():
    """First page: logo-centric role-based login (Citizen, Officer, or Management)."""
    portal = request.args.get("portal", "citizen")
    if portal not in ("citizen", "officer", "management"):
        portal = "citizen"
    now = datetime.now()
    return render_template(
        "login.html",
        portal=portal,
        default_date=now.strftime("%Y-%m-%d"),
        default_time=now.strftime("%H:%M"),
    )


@app.route("/login/citizen", methods=["POST"])
def login_citizen():
    """Handle Citizen login form (Name, Phone, Address, Date & Time, Language)."""
    name = request.form.get("name", "").strip()
    phone = request.form.get("phone", "").strip()
    address = request.form.get("address", "").strip()
    report_date = request.form.get("report_date", "").strip()
    report_time = request.form.get("report_time", "").strip()
    language = request.form.get("language", "English").strip()

    if not name or not phone or not address:
        flash("Please enter your Name, Phone Number, and Address/Locality to continue.", "error")
        return redirect(url_for("login_page", portal="citizen"))

    if language not in ("English", "Hindi", "Kannada"):
        language = "English"

    now = datetime.now()
    date_part = report_date or now.strftime("%Y-%m-%d")
    time_part = report_time or now.strftime("%H:%M")
    reported_dt = f"{date_part}T{time_part}:00"

    session["role"] = "citizen"
    session["user_name"] = name
    session["user_phone"] = phone
    session["user_address"] = address
    session["reported_datetime"] = reported_dt
    session["user_language"] = language
    session.pop("officer_dept", None)

    flash(f"Welcome, {name}! Signed in as Citizen ({address}).", "success")
    return redirect(url_for("home"))


@app.route("/login/officer", methods=["POST"])
def login_officer():
    """Handle Officer login and redirect to their prioritized Department Queue."""
    name = request.form.get("officer_name", "").strip()
    department = request.form.get("department", "All").strip()
    passcode = request.form.get("passcode", "").strip()

    if not name:
        flash("Please enter your Officer Name or ID.", "error")
        return redirect(url_for("login_page", portal="officer"))

    if passcode and passcode not in ("officer123", "janconnect"):
        flash("Invalid officer passcode. For demo use 'officer123'.", "error")
        return redirect(url_for("login_page", portal="officer"))

    if department != "All" and department not in ALLOWED_DEPARTMENTS:
        department = "All"

    session["role"] = "officer"
    session["user_name"] = name
    session["officer_dept"] = department
    session["user_language"] = "English"
    flash(f"Signed in as Officer {name} ({department}).", "success")
    return redirect(url_for("queue_page", dept=department))


@app.route("/login/management", methods=["POST"])
def login_management():
    """Handle Management / Admin login and redirect to Analytics Dashboard."""
    name = request.form.get("admin_name", "").strip()
    passcode = request.form.get("passcode", "").strip()

    if not name:
        flash("Please enter your Management / Admin Name.", "error")
        return redirect(url_for("login_page", portal="management"))

    if passcode and passcode not in ("admin123", "janconnect"):
        flash("Invalid management passcode. For demo use 'admin123'.", "error")
        return redirect(url_for("login_page", portal="management"))

    session["role"] = "management"
    session["user_name"] = name
    session["officer_dept"] = "All"
    session["user_language"] = "English"
    flash(f"Signed in to Management Portal as {name}.", "success")
    return redirect(url_for("dashboard_page"))


@app.route("/logout")
def logout():
    """Clear session and return to the role-based login landing page."""
    session.clear()
    flash("You have signed out. Choose a portal below to continue.", "info")
    return redirect(url_for("login_page"))


@app.route("/home")
def home():
    """Citizen Home page with problem overview, 4-agent workflow, and quick links."""
    user = _current_user()
    if user["role"] == "guest":
        # Allow quick guest exploration or redirect to login if preferred; keep usable
        user_locality = ""
    else:
        user_locality = user["address"]

    all_complaints = db.get_all_complaints()
    nearby = db.get_nearby_complaints(locality=user_locality) if user_locality else all_complaints[:6]
    stats = db.get_dashboard_stats()
    my_reports = (
        db.get_complaints_by_citizen(phone=user["phone"], name=user["name"])
        if user["role"] == "citizen" and (user["phone"] or user["name"])
        else []
    )

    return render_template(
        "home.html",
        nearby_complaints=nearby[:4],
        nearby_count=len(nearby),
        my_reports_count=len(my_reports),
        stats=stats,
    )


@app.route("/report", methods=["GET"])
def report_page():
    """Complaint submission page with example links."""
    example_id = request.args.get("example", "").strip()
    prefill_text = ""
    prefill_location = _current_user().get("address", "")

    if example_id in EXAMPLE_COMPLAINTS:
        prefill_text = EXAMPLE_COMPLAINTS[example_id]["text"]
        prefill_location = EXAMPLE_COMPLAINTS[example_id]["location"]

    return render_template(
        "report.html",
        examples=EXAMPLE_COMPLAINTS,
        selected_example=example_id,
        prefill_text=prefill_text,
        prefill_location=prefill_location,
    )


@app.route("/submit", methods=["POST"])
def submit_complaint():
    """Process complaint through Agents 1-4 and show AI pipeline result."""
    complaint_text = request.form.get("complaint_text", "").strip()
    location = request.form.get("location", "").strip()

    if not complaint_text or len(complaint_text) < 8:
        flash("Please describe the civic problem in at least a few words before submitting.", "error")
        return redirect(url_for("report_page"))

    user = _current_user()
    citizen_info = {
        "name": user["name"] or "Citizen",
        "phone": user["phone"] or "",
        "address": location or user["address"] or "Unknown",
        "reported_datetime": user["reported_datetime"] or datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "language": user["language"] or "English",
    }

    complaint = run_complaint_pipeline(
        raw_text=complaint_text,
        location=location or user["address"],
        citizen_info=citizen_info,
    )

    if complaint.get("duplicate_of"):
        flash(
            f"Similar complaint already reported ({complaint['duplicate_of']}). "
            f"Your report {complaint['id']} has been linked for tracking.",
            "warning",
        )
    else:
        flash(f"Complaint {complaint['id']} analysed and routed successfully!", "success")

    return redirect(url_for("result_page", complaint_id=complaint["id"]))


@app.route("/result/<complaint_id>")
def result_page(complaint_id):
    """Display the 4-step AI pipeline output for a submitted complaint."""
    complaint = _enrich_sla(db.get_complaint(complaint_id))
    if not complaint:
        flash(f"Complaint '{complaint_id}' was not found.", "error")
        return redirect(url_for("track_page"))
    return render_template("result.html", complaint=complaint)


@app.route("/track", methods=["GET"])
def track_page():
    """Track complaint status, timeline, SLA countdown, and escalation level."""
    complaint_id = request.args.get("id", "").strip()
    complaint = None
    if complaint_id:
        complaint = _enrich_sla(db.get_complaint(complaint_id))
        if not complaint:
            flash(f"No complaint found with ID '{complaint_id}'. Please check and try again.", "error")

    recent = db.get_all_complaints()[:6]
    return render_template(
        "track.html",
        complaint=complaint,
        searched_id=complaint_id,
        recent_complaints=recent,
    )


@app.route("/maps", methods=["GET"])
def maps_page():
    """Show reported problems nearby the citizen's locality on a pure-CSS ward map."""
    user = _current_user()
    show_all = request.args.get("all", "") == "1"
    default_loc = "" if show_all else (user["address"] or "")
    locality = request.args.get("locality", default_loc).strip()
    category = request.args.get("category", "All").strip()

    nearby_list = db.get_nearby_complaints(locality=locality, category=category)
    all_count = len(db.get_all_complaints())

    # If user's exact locality has 0 matches on initial visit, fall back gently with notice
    fell_back_to_all = False
    if locality and not nearby_list and "locality" not in request.args:
        nearby_list = db.get_nearby_complaints(locality="", category=category)
        fell_back_to_all = True

    map_pins = []
    used_coords = []
    for item in nearby_list:
        _enrich_sla(item)
        x_pct, y_pct = _pin_position(item["location"], item["id"])
        # Nudge if another pin is already too close
        attempts = 0
        while any(abs(x_pct - ux) < 4 and abs(y_pct - uy) < 5 for ux, uy in used_coords) and attempts < 8:
            x_pct = min(92, max(8, x_pct + (5 if attempts % 2 == 0 else -4)))
            y_pct = min(90, max(10, y_pct + (6 if attempts < 4 else -5)))
            attempts += 1
        used_coords.append((x_pct, y_pct))
        item["map_x"] = x_pct
        item["map_y"] = y_pct
        map_pins.append(item)

    return render_template(
        "maps.html",
        complaints=map_pins,
        locality=locality,
        selected_category=category,
        total_city_count=all_count,
        fell_back_to_all=fell_back_to_all,
    )


@app.route("/status", methods=["GET"])
def status_page():
    """Citizen-facing status overview of their submitted complaints and overall filters."""
    user = _current_user()
    status_filter = request.args.get("status", "All").strip()
    scope = request.args.get("scope", "mine").strip()

    if user["role"] == "citizen" and scope == "mine" and (user["phone"] or user["name"]):
        complaints = db.get_complaints_by_citizen(
            phone=user["phone"],
            name=user["name"],
            status_filter=status_filter,
        )
    else:
        scope = "all"
        complaints = db.get_complaints_by_citizen(status_filter=status_filter)

    for c in complaints:
        _enrich_sla(c)

    return render_template(
        "status.html",
        complaints=complaints,
        status_filter=status_filter,
        scope=scope,
        valid_statuses=VALID_STATUSES,
    )


@app.route("/queue", methods=["GET"])
def queue_page():
    """Officer department queue sorted by highest priority then oldest first."""
    user = _current_user()
    default_dept = user["department"] if user["role"] == "officer" else "All"
    selected_dept = request.args.get("dept", default_dept).strip() or "All"

    if selected_dept != "All" and selected_dept not in ALLOWED_DEPARTMENTS:
        selected_dept = "All"

    complaints = db.get_complaints_by_department(selected_dept)
    for c in complaints:
        _enrich_sla(c)

    return render_template(
        "queue.html",
        complaints=complaints,
        selected_dept=selected_dept,
        departments=ALLOWED_DEPARTMENTS,
        valid_statuses=VALID_STATUSES,
    )


@app.route("/queue/update/<complaint_id>", methods=["POST"])
def update_queue_status(complaint_id):
    """Officer updates complaint status; Agent 4 computes SLA & citizen message."""
    new_status = request.form.get("new_status", "").strip()
    redirect_dept = request.form.get("redirect_dept", "All").strip()

    complaint = db.get_complaint(complaint_id)
    if not complaint:
        flash(f"Complaint '{complaint_id}' not found.", "error")
        return redirect(url_for("queue_page", dept=redirect_dept))

    if new_status not in VALID_STATUSES:
        flash("Invalid status selected.", "error")
        return redirect(url_for("queue_page", dept=redirect_dept))

    update_result = track_status_update(complaint, new_status)
    db.update_complaint_status(
        complaint_id=complaint["id"],
        new_status=update_result["status"],
        citizen_message=update_result["citizen_message"],
        is_overdue=update_result["is_overdue"],
        escalation_level=update_result["escalation_level"],
    )

    flash(
        f"{complaint['id']} updated to '{update_result['status']}'. Citizen notification updated.",
        "success",
    )
    return redirect(url_for("queue_page", dept=redirect_dept))


@app.route("/dashboard")
def dashboard_page():
    """Management analytics dashboard with pure CSS charts and overdue/escalated table."""
    stats = db.get_dashboard_stats()
    for item in stats["overdue_list"]:
        _enrich_sla(item)

    max_cat = max((count for _, count in stats["by_category"]), default=1)
    max_dept = max((count for _, count in stats["by_department"]), default=1)
    max_prio = max(stats["by_priority"].values(), default=1) or 1

    # Compute conic-gradient angle stops for status donut
    total = stats["total"] or 1
    s = stats["by_status"]
    p_sub = round((s.get("Submitted", 0) / total) * 100, 1)
    p_ass = round((s.get("Assigned", 0) / total) * 100, 1)
    p_inp = round((s.get("In Progress", 0) / total) * 100, 1)
    # Remaining goes to Resolved so percentages sum cleanly to 100
    stop1 = p_sub
    stop2 = round(stop1 + p_ass, 1)
    stop3 = round(stop2 + p_inp, 1)

    return render_template(
        "dashboard.html",
        stats=stats,
        max_cat=max_cat,
        max_dept=max_dept,
        max_prio=max_prio,
        donut_stops=(stop1, stop2, stop3),
    )


@app.route("/sla-check", methods=["POST"])
def rerun_sla_check():
    """Recompute overdue flags and escalation levels for all unresolved complaints."""
    all_complaints = db.get_all_complaints()
    overdue_found = 0
    escalated_found = 0

    for c in all_complaints:
        sla_state = compute_sla_state(c["created_at"], c["sla_hours"], c["status"])
        db.update_sla_flags(
            c["id"],
            is_overdue=sla_state["is_overdue"],
            escalation_level=sla_state["escalation_level"],
        )
        if sla_state["is_overdue"]:
            overdue_found += 1
        if sla_state["escalation_level"] > 0:
            escalated_found += 1

    flash(
        f"SLA check completed across {len(all_complaints)} complaints: "
        f"{overdue_found} overdue, {escalated_found} escalated.",
        "info",
    )
    return redirect(url_for("dashboard_page"))


if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)
