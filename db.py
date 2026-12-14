"""SQLite database layer for JanConnect (civicflow.db)."""

from datetime import datetime
import json
import os
import re
import shutil
import sqlite3
import tempfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BUNDLED_DB_PATH = os.path.join(BASE_DIR, "civicflow.db")
IS_VERCEL = bool(os.getenv("VERCEL"))
DB_PATH = (
    os.path.join(tempfile.gettempdir(), "civicflow.db")
    if IS_VERCEL
    else BUNDLED_DB_PATH
)

STOP_WORDS = {
    "near", "opposite", "opp", "behind", "beside", "next", "road", "rd",
    "street", "st", "lane", "main", "cross", "block", "sector", "phase",
    "stage", "layout", "nagar", "colony", "area", "ward", "circle",
    "junction", "signal", "in", "at", "on", "the", "and", "of", "to",
    "bengaluru", "bangalore", "unknown", "city", "town", "bus", "stop"
}


def get_connection():
    """Return a SQLite connection with dictionary-like Row access."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Create the complaints table if it does not already exist."""
    if IS_VERCEL and not os.path.exists(DB_PATH) and os.path.exists(BUNDLED_DB_PATH):
        shutil.copyfile(BUNDLED_DB_PATH, DB_PATH)

    conn = get_connection()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS complaints (
                id TEXT PRIMARY KEY,
                raw_text TEXT NOT NULL,
                summary TEXT NOT NULL,
                category TEXT NOT NULL,
                sub_category TEXT DEFAULT '',
                location TEXT DEFAULT 'Unknown',
                language TEXT DEFAULT 'English',
                priority INTEGER NOT NULL DEFAULT 3,
                priority_label TEXT NOT NULL DEFAULT 'Medium',
                priority_reason TEXT DEFAULT '',
                sla_hours INTEGER NOT NULL DEFAULT 24,
                department TEXT NOT NULL DEFAULT 'Manual Review',
                secondary_department TEXT DEFAULT '',
                routing_confidence REAL DEFAULT 0.0,
                routing_reason TEXT DEFAULT '',
                status TEXT NOT NULL DEFAULT 'Submitted',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                is_overdue INTEGER NOT NULL DEFAULT 0,
                escalation_level INTEGER NOT NULL DEFAULT 0,
                citizen_message TEXT DEFAULT '',
                duplicate_of TEXT DEFAULT NULL,
                citizen_name TEXT DEFAULT 'Citizen',
                citizen_phone TEXT DEFAULT '',
                citizen_address TEXT DEFAULT '',
                reported_datetime TEXT DEFAULT '',
                preferred_language TEXT DEFAULT 'English',
                key_details TEXT DEFAULT '[]',
                used_fallback INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def generate_next_id(conn=None):
    """Generate sequential complaint IDs in CF-0001 format."""
    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id FROM complaints ORDER BY CAST(SUBSTR(id, 4) AS INTEGER) DESC LIMIT 1"
        ).fetchone()
        if not row:
            return "CF-0001"
        try:
            last_num = int(row["id"].split("-")[1])
        except (IndexError, ValueError):
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM complaints").fetchone()
            last_num = count_row["cnt"] if count_row else 0
        return f"CF-{last_num + 1:04d}"
    finally:
        if own_conn:
            conn.close()


def _tokenize_location(location):
    """Extract meaningful lowercase tokens from a location string."""
    if not location:
        return set()
    cleaned = re.sub(r"[^a-z0-9\s]", " ", location.lower())
    tokens = {
        tok for tok in cleaned.split()
        if len(tok) >= 2 and tok not in STOP_WORDS
    }
    return tokens


def locations_similar(loc_a, loc_b):
    """Return True if two location strings refer to the same/nearby locality."""
    if not loc_a or not loc_b:
        return False
    a_norm = loc_a.strip().lower()
    b_norm = loc_b.strip().lower()
    if a_norm in ("unknown", "not specified", "") or b_norm in ("unknown", "not specified", ""):
        return False
    if a_norm == b_norm:
        return True
    if len(a_norm) >= 5 and len(b_norm) >= 5 and (a_norm in b_norm or b_norm in a_norm):
        return True

    tokens_a = _tokenize_location(a_norm)
    tokens_b = _tokenize_location(b_norm)
    if not tokens_a or not tokens_b:
        return False
    overlap = tokens_a & tokens_b
    return len(overlap) >= 1


def find_duplicate(category, location):
    """Find an existing unresolved complaint with the same category and similar location."""
    if not category or not location or location.strip().lower() in ("unknown", ""):
        return None
    conn = get_connection()
    try:
        rows = conn.execute(
            """
            SELECT id, location, summary, status, created_at
            FROM complaints
            WHERE category = ? AND status != 'Resolved'
            ORDER BY created_at ASC
            """,
            (category,),
        ).fetchall()
        for row in rows:
            if locations_similar(location, row["location"]):
                return dict(row)
        return None
    finally:
        conn.close()


def insert_complaint(data):
    """Insert a complaint record and return its generated or provided ID."""
    conn = get_connection()
    try:
        complaint_id = data.get("id") or generate_next_id(conn)
        now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        created_at = data.get("created_at") or now_iso
        updated_at = data.get("updated_at") or created_at
        key_details = data.get("key_details", [])
        if isinstance(key_details, list):
            key_details_str = json.dumps(key_details, ensure_ascii=False)
        else:
            key_details_str = str(key_details)

        conn.execute(
            """
            INSERT INTO complaints (
                id, raw_text, summary, category, sub_category, location, language,
                priority, priority_label, priority_reason, sla_hours,
                department, secondary_department, routing_confidence, routing_reason,
                status, created_at, updated_at, is_overdue, escalation_level,
                citizen_message, duplicate_of,
                citizen_name, citizen_phone, citizen_address,
                reported_datetime, preferred_language, key_details, used_fallback
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                complaint_id,
                data.get("raw_text", ""),
                data.get("summary", ""),
                data.get("category", "Other"),
                data.get("sub_category", ""),
                data.get("location", "Unknown"),
                data.get("language", "English"),
                int(data.get("priority", 3)),
                data.get("priority_label", "Medium"),
                data.get("priority_reason", ""),
                int(data.get("sla_hours", 24)),
                data.get("department", "Manual Review"),
                data.get("secondary_department", ""),
                float(data.get("routing_confidence", 0.0)),
                data.get("routing_reason", ""),
                data.get("status", "Submitted"),
                created_at,
                updated_at,
                int(data.get("is_overdue", 0)),
                int(data.get("escalation_level", 0)),
                data.get("citizen_message", ""),
                data.get("duplicate_of"),
                data.get("citizen_name", "Citizen"),
                data.get("citizen_phone", ""),
                data.get("citizen_address", ""),
                data.get("reported_datetime", created_at),
                data.get("preferred_language", "English"),
                key_details_str,
                int(data.get("used_fallback", 0)),
            ),
        )
        conn.commit()
        return complaint_id
    finally:
        conn.close()


def _row_to_dict(row):
    """Convert sqlite3.Row to dict and decode key_details JSON."""
    if row is None:
        return None
    item = dict(row)
    try:
        item["key_details_list"] = json.loads(item.get("key_details") or "[]")
    except (ValueError, TypeError):
        item["key_details_list"] = []
    return item


def get_complaint(complaint_id):
    """Fetch a single complaint by ID (case-insensitive)."""
    if not complaint_id:
        return None
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM complaints WHERE UPPER(id) = UPPER(?)",
            (complaint_id.strip(),),
        ).fetchone()
        return _row_to_dict(row)
    finally:
        conn.close()


def get_all_complaints():
    """Fetch all complaints ordered newest first."""
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT * FROM complaints ORDER BY created_at DESC, id DESC"
        ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def get_complaints_by_department(department=None):
    """Fetch complaints for a department (or all) ordered by highest priority then oldest."""
    conn = get_connection()
    try:
        if department and department != "All":
            rows = conn.execute(
                """
                SELECT * FROM complaints
                WHERE department = ?
                ORDER BY priority DESC, created_at ASC
                """,
                (department,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT * FROM complaints
                ORDER BY priority DESC, created_at ASC
                """
            ).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def get_complaints_by_citizen(phone="", name="", status_filter=""):
    """Fetch complaints submitted by a citizen (matching phone/name) or filtered by status."""
    conn = get_connection()
    try:
        query = "SELECT * FROM complaints WHERE 1=1"
        params = []
        if phone:
            query += " AND citizen_phone = ?"
            params.append(phone.strip())
        elif name:
            query += " AND LOWER(citizen_name) = LOWER(?)"
            params.append(name.strip())
        if status_filter and status_filter != "All":
            if status_filter == "Overdue":
                query += " AND is_overdue = 1 AND status != 'Resolved'"
            else:
                query += " AND status = ?"
                params.append(status_filter)
        query += " ORDER BY created_at DESC, id DESC"
        rows = conn.execute(query, tuple(params)).fetchall()
        return [_row_to_dict(r) for r in rows]
    finally:
        conn.close()


def get_nearby_complaints(locality="", category=""):
    """Fetch complaints near a locality and optionally filter by category."""
    all_rows = get_all_complaints()
    filtered = []
    loc_clean = (locality or "").strip()
    cat_clean = (category or "").strip()

    for item in all_rows:
        if cat_clean and cat_clean != "All" and item["category"] != cat_clean:
            continue
        if loc_clean:
            is_match = locations_similar(loc_clean, item["location"]) or (
                loc_clean.lower() in (item.get("citizen_address") or "").lower()
            )
            item["is_nearby_match"] = is_match
            if is_match:
                filtered.append(item)
        else:
            item["is_nearby_match"] = True
            filtered.append(item)
    return filtered


def update_complaint_status(complaint_id, new_status, citizen_message, is_overdue, escalation_level):
    """Update status, citizen_message, overdue flags, and updated_at timestamp."""
    conn = get_connection()
    try:
        now_iso = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        conn.execute(
            """
            UPDATE complaints
            SET status = ?, citizen_message = ?, is_overdue = ?,
                escalation_level = ?, updated_at = ?
            WHERE UPPER(id) = UPPER(?)
            """,
            (
                new_status,
                citizen_message,
                int(is_overdue),
                int(escalation_level),
                now_iso,
                complaint_id.strip(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def update_sla_flags(complaint_id, is_overdue, escalation_level):
    """Update only overdue and escalation flags during SLA re-checks."""
    conn = get_connection()
    try:
        conn.execute(
            """
            UPDATE complaints
            SET is_overdue = ?, escalation_level = ?
            WHERE UPPER(id) = UPPER(?)
            """,
            (int(is_overdue), int(escalation_level), complaint_id.strip()),
        )
        conn.commit()
    finally:
        conn.close()


def get_dashboard_stats():
    """Compute KPI metrics and breakdown counts for the admin dashboard."""
    complaints = get_all_complaints()
    total = len(complaints)
    critical_open = 0
    overdue_count = 0
    resolved_count = 0
    resolution_hours = []

    by_category = {}
    by_priority = {5: 0, 4: 0, 3: 0, 2: 0, 1: 0}
    by_department = {}
    by_status = {
        "Submitted": 0,
        "Assigned": 0,
        "In Progress": 0,
        "Resolved": 0,
    }
    overdue_list = []

    for c in complaints:
        status = c["status"]
        by_status[status] = by_status.get(status, 0) + 1
        by_category[c["category"]] = by_category.get(c["category"], 0) + 1
        by_priority[c["priority"]] = by_priority.get(c["priority"], 0) + 1
        by_department[c["department"]] = by_department.get(c["department"], 0) + 1

        if status == "Resolved":
            resolved_count += 1
            try:
                created = datetime.fromisoformat(c["created_at"])
                updated = datetime.fromisoformat(c["updated_at"])
                diff_h = max(0.5, (updated - created).total_seconds() / 3600.0)
                resolution_hours.append(diff_h)
            except ValueError:
                pass
        else:
            if c["priority"] >= 4:
                critical_open += 1
            if c["is_overdue"] or c["escalation_level"] > 0:
                overdue_count += 1
                overdue_list.append(c)

    avg_resolution_hours = (
        round(sum(resolution_hours) / len(resolution_hours), 1)
        if resolution_hours
        else 0.0
    )

    overdue_list.sort(key=lambda x: (-x["escalation_level"], -x["priority"], x["created_at"]))

    return {
        "total": total,
        "critical_open": critical_open,
        "overdue_count": overdue_count,
        "resolved_count": resolved_count,
        "avg_resolution_hours": avg_resolution_hours,
        "by_category": sorted(by_category.items(), key=lambda x: -x[1]),
        "by_priority": by_priority,
        "by_department": sorted(by_department.items(), key=lambda x: -x[1]),
        "by_status": by_status,
        "overdue_list": overdue_list,
    }
