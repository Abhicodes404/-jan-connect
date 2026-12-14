# JanConnect – Smart Public Complaint Management

**Tagline:** *Report Today, Better Tomorrow*

JanConnect is a zero-JavaScript, AI-powered civic grievance platform built with **Python 3.10+, Flask, Jinja2, SQLite, pure HTML/CSS, and Google Gemini (`gemini-2.5-flash`)**. Citizens report issues in English, Hindi, or Kannada; four specialized AI agents analyze, score priority, route to the right municipal department, and track resolution with automated SLA escalation.

---

## Key Features

- **Role-Based Landing & Login (`/`)**: Logo-centric entry with separate portals for:
  - **Citizen Login**: Collects Name, Phone Number, Address/Locality, Date & Time, and Preferred Language (`English`, `Hindi`, `Kannada`).
  - **Officer Login**: Routes directly into the Officer's Department Queue (demo passcode: `officer123` or blank).
  - **Management Login**: Routes to the Executive Analytics Dashboard (demo passcode: `admin123` or blank).
- **Citizen Option Bar**: Sticky navbar with **Home**, **Tracker**, **Maps**, **Dashboard**, **Report**, and **Status**.
- **Four AI Agents (`agents/`)**:
  1. **Complaint Analysis Agent**: Understands English, Hindi, and Kannada; returns an English summary (<= 20 words), category, sub-category, location, language, and key details.
  2. **Priority Detection Agent**: Scores urgency `1–5` (`Critical` to `Minor`) and enforces SLA targets (`4h`, `12h`, `24h`, `72h`, `120h`).
  3. **Department Routing Agent**: Assigns one of 9 municipal departments; any confidence `< 0.6` is routed to `Manual Review`.
  4. **Resolution Tracking Agent**: Compares elapsed time against SLA (`>1x` = Level 1 Supervisor escalation, `>1.5x` = Level 2 Department Head escalation) and generates polite citizen status messages.
- **Nearby Locality Problems (`/maps`)**: Pure HTML/CSS city-ward map with priority-coded pins and nearby problem cards filtered to the citizen's logged-in locality.
- **Zero JavaScript**: Built strictly with HTML forms, links, server redirects, and pure CSS charts (`conic-gradient` donut + horizontal bar charts).

---

## Setup Steps

1. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```
   *(Packages installed: `flask`, `python-dotenv`, `google-genai`)*

2. **Configure environment variables (`.env`)**
   Copy `.env.example` to `.env`:
   ```env
   GEMINI_API_KEY=your_gemini_api_key_here
   DEMO_MODE=true
   FLASK_SECRET_KEY=janconnect-hackathon-secret-2026
   ```
   - Keep `DEMO_MODE=true` for instant offline demos with realistic canned AI responses.
   - Set `DEMO_MODE=false` and provide a valid `GEMINI_API_KEY` to use live `gemini-2.5-flash` calls.

3. **Seed the SQLite database (`civicflow.db`)**
   ```bash
   python seed_data.py
   ```
   This inserts **25 varied complaints** across the last 7 days (including 2 Hindi, 2 Kannada, and several overdue/escalated records).

4. **Start the application**
   ```bash
   python app.py
   ```
   Open `http://127.0.0.1:5000` in your browser.

---

## 3-Minute Demo Script

1. **0:00 – 0:35 | Landing & Citizen Sign-In (`/`)**
   - Show the centered JanConnect logo and the three separate portals (**Citizen**, **Officer**, **Management**).
   - Sign in as a Citizen (e.g., *Ananya Rao*, *Indiranagar 2nd Stage*, *English*) to land on **Home** (`/home`).
2. **0:35 – 1:15 | Nearby Locality Problems (`/maps`) & Multilingual Reporting (`/report`)**
   - Click **Maps** to show problems already reported near *Indiranagar* on the CSS ward map.
   - Click **Report**, select the **Critical Safety (Live Wire)** or **Hindi / Kannada** example, and submit.
3. **1:15 – 1:50 | 4-Agent AI Pipeline Result (`/result/<id>`)**
   - Highlight the 4-tick pipeline strip, English summary, priority badge (`Critical P5`, `4h SLA`), department routing, and duplicate detection notice if applicable.
4. **1:50 – 2:30 | Officer Login & Prioritized Queue (`/queue`)**
   - Click **Switch Role** -> **Officer Login** -> select **Electricity Board** -> show the newly submitted Critical complaint at the very top of the queue.
   - Click **In Progress**, then open **Tracker** (`/track`) to show the updated CSS timeline and AI-generated citizen message.
5. **2:30 – 3:00 | Management Dashboard (`/dashboard`)**
   - Switch to **Management Login** -> show KPI cards, pure CSS horizontal bar charts, `conic-gradient` status donut, overdue/escalated table, and click **Re-run SLA Check**.

---

## Deploy on Vercel via GitHub

This project includes `api/index.py`, `vercel.json`, `.gitignore`, and automatic `/tmp/civicflow.db` support in `db.py` so it deploys straight to Vercel:

1. **Push your Desktop `JanConnect` folder to GitHub** (note: `.gitignore` keeps `.env` private so your API key is never uploaded):
   ```powershell
   cd "C:\Users\abhis\OneDrive\Desktop\JanConnect"
   git init
   git add .
   git commit -m "Initial commit: JanConnect smart complaint management"
   git branch -M main
   git remote add origin https://github.com/<your-username>/janconnect.git
   git push -u origin main
   ```
2. **Import into Vercel**:
   - Go to https://vercel.com/new and import your `janconnect` GitHub repository.
   - Leave **Framework Preset** as **Other** (Vercel detects `api/index.py` and `vercel.json` automatically).
3. **Add Environment Variables in Vercel** (*Project → Settings → Environment Variables*):
   - `GEMINI_API_KEY`: your Gemini API key
   - `DEMO_MODE`: `false` *(or `true` for offline canned AI responses)*
   - `FLASK_SECRET_KEY`: `janconnect-prod-secret-2026`
4. Click **Deploy** — Vercel will build the Python Flask app and give you a live `https://<project>.vercel.app` URL.
   *(Note: On Vercel serverless, SQLite writes go to `/tmp/civicflow.db`, pre-populated from the bundled `civicflow.db` on each cold start.)*

