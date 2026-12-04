import os
import io
import json
import hashlib
import re
from flask import Flask, render_template, request, jsonify
from google import genai
from google.genai import types
import PyPDF2
import docx

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8 MB max upload

GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
client = genai.Client(api_key=GEMINI_API_KEY) if GEMINI_API_KEY else None

ANALYSIS_CACHE = {}
ALLOWED_EXTENSIONS = (".pdf", ".docx")


def normalize_score_70_plus(value, idx=0):
    try:
        cleaned = re.sub(r"[^0-9.]", "", str(value))
        num = int(round(float(cleaned)))
    except Exception:
        num = 86 - idx * 2
    if num < 70:
        num = max(70, min(93, 74 + ((abs(num) + idx * 3) % 17)))
    return max(70, min(94, num))


def parse_json_safely(raw_text):
    if not raw_text:
        return None
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    # Extract JSON object if surrounded by extra text
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        text = text[start:end + 1]
    return json.loads(text)


def extract_text_from_document(file_storage):
    filename = (file_storage.filename or "").lower().strip()
    raw_bytes = file_storage.read()
    text = ""

    try:
        if filename.endswith(".pdf"):
            reader = PyPDF2.PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n".join(pages).strip()
        elif filename.endswith(".docx"):
            doc = docx.Document(io.BytesIO(raw_bytes))
            parts = [p.text for p in doc.paragraphs if p.text.strip()]
            for table in doc.tables:
                for row in table.rows:
                    row_vals = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_vals:
                        parts.append(" | ".join(row_vals))
            text = "\n".join(parts).strip()
    except Exception:
        text = ""

    return text, raw_bytes, filename


def smart_domain_fallback(resume_text, preferred_location, experience_level, custom_prompt="", reason=""):
    """Context-aware fallback that never outputs generic corporate buzzwords."""
    combined = f"{resume_text or ''} {custom_prompt or ''}".lower()
    loc = preferred_location or "Pan-India (All Hubs)"

    if any(k in combined for k in ["textile", "spinning", "weaving", "knitting", "dyeing", "colorfastness", "gsm", "loom", "mercerizing", "fabric"]):
        roles = [
            ("Textile Production & Mill Operations Engineer", "Spinning, Weaving & Integrated Textile Mills", "₹3.8 – ₹8.5 LPA",
             ["Textile Engineering", "Spinning & Weaving", "Fabric & Loom Operations"],
             ["Mill shift floor supervision", "Loom/spinning efficiency tracking", "Quality & wastage control"],
             "Highlight spinning, weaving, knitting, or loom efficiency and fabric quality metrics."),
            ("Wet Processing, Dyeing & Finishing Technologist", "Textile Processing & Dyeing Houses", "₹3.8 – ₹8.5 LPA",
             ["Wet Processing & Dyeing", "Shade Matching", "Colorfastness Testing"],
             ["Pretreatment & dyeing recipe control", "Shade repeatability & lab testing", "Effluent & chemical safety awareness"],
             "Showcase scouring, bleaching, dyeing, finishing, and colorfastness test results."),
            ("Textile Quality Assurance & Lab Testing Engineer", "Apparel Exporters & Textile Testing Labs", "₹3.6 – ₹8.0 LPA",
             ["GSM & Yarn Testing", "AQL Inspection", "Fabric Quality Control"],
             ["ISO/ASTM textile testing standards", "Defect classification & audit logs", "Batch sign-off accuracy"],
             "Emphasize GSM, count/twist, strength, colorfastness, and AQL inspection experience."),
            ("Apparel & Fabric Merchandising / Costing Associate", "Apparel Buying Houses & Fashion Brands", "₹4.0 – ₹9.0 LPA",
             ["Fabric Costing & BOM", "Textile Knowledge", "Excel Cost Sheets"],
             ["Fabric consumption & wastage calculation", "Vendor & sampling coordination", "Delivery timeline tracking"],
             "Highlight BOM costing, fabric yield calculations, and buyer/vendor coordination."),
            ("Technical & Sustainable Textiles Associate", "Technical & Sustainable Textile Manufacturers", "₹4.2 – ₹9.0 LPA",
             ["Sustainable Textiles", "Fiber & Fabric Study", "Process Improvement"],
             ["Technical/specialty fiber applications", "Water/resource efficiency practices", "Technical documentation"],
             "Connect sustainable fiber, water treatment, or technical fabric work with industry needs."),
            ("Spinning & Weaving Process Optimization Engineer", "Yarn & Fabric Manufacturing Units", "₹3.8 – ₹8.2 LPA",
             ["Yarn Fault Analysis", "Process Optimization", "Textile Engineering"],
             ["Root-cause fault reduction", "Preventive machine maintenance checks", "Production yield reporting"],
             "Detail yarn/fabric fault reduction and machine/process optimization work."),
        ]
        summary = f"Evaluated textile qualifications, spinning/weaving/dyeing skills, and project work for {experience_level} roles in {loc}."
        tags = ["Textile Engineering", "Spinning & Weaving", "Wet Processing & Dyeing", "GSM & Colorfastness", "Fabric Costing"]

    elif any(k in combined for k in ["chemical engineering", "distillation", "heat exchanger", "mass and energy", "aspen", "dwsim", "effluent", "p&id", "hazop", "reactor"]):
        roles = [
            ("Process Engineer (Chemical & Petrochemical)", "Specialty Chemicals, Petrochemicals & EPC", "₹4.5 – ₹10.0 LPA",
             ["Chemical Engineering", "Mass & Energy Balance", "Process Simulation"],
             ["P&ID and process flow mastery", "Heat/material balance verification", "Simulation & design validation"],
             "Highlight distillation, heat transfer, simulation flowsheets, and process balances."),
            ("Production / Plant Operations Engineer", "Chemical & Process Manufacturing Plants", "₹4.2 – ₹9.5 LPA",
             ["Plant Operations", "Reactor & Equipment Care", "SOP Compliance"],
             ["Shift/plant operational discipline", "SOP adherence & batch execution", "Equipment troubleshooting"],
             "Emphasize plant/lab exposure, operating parameters, and SOP execution."),
            ("Process Safety & EHS Engineer", "Chemical & Industrial Manufacturing", "₹4.5 – ₹9.5 LPA",
             ["Process Safety & HAZOP", "Permit-to-Work", "Effluent Control"],
             ["Hazard identification & risk control", "Safety & environmental compliance", "Emergency & SOP readiness"],
             "Highlight HAZOP, permit-to-work, effluent treatment, and plant safety practices."),
            ("Heat Transfer & Separation Systems Engineer", "Process Equipment & Engineering Firms", "₹4.5 – ₹9.5 LPA",
             ["Heat Exchanger & Distillation", "Thermodynamics", "Engineering Calculations"],
             ["Equipment sizing & duty calculations", "Thermal/separation performance review", "Technical reporting"],
             "Showcase heat exchanger LMTD/duty and separation column analysis."),
            ("Quality Control & Process Analytical Engineer", "Specialty Chemical & QC Labs", "₹3.8 – ₹8.0 LPA",
             ["Analytical & Lab Testing", "Quality Control", "Batch Verification"],
             ["Analytical method accuracy", "Raw material & finished batch QC", "Calibration & log compliance"],
             "Highlight titration, analytical testing, and quality verification accuracy."),
            ("Effluent & Industrial Water Treatment Engineer", "Environmental & Water Treatment Firms", "₹4.0 – ₹8.5 LPA",
             ["Effluent Treatment", "Neutralization & Coagulation", "Chemical Process"],
             ["Wastewater treatment parameters", "Environmental compliance standards", "Trial & lab evaluation"],
             "Detail wastewater/effluent treatment trials and environmental controls."),
        ]
        summary = f"Evaluated chemical engineering qualifications, process/simulation skills, and plant training for {experience_level} roles in {loc}."
        tags = ["Chemical Engineering", "Distillation & Heat Transfer", "DWSIM / Process Simulation", "P&ID & Safety", "Effluent & QC"]

    elif any(k in combined for k in ["hotel management", "bhm", "bhmct", "front office", "housekeeping", "f&b", "banquet", "hospitality", "opera pms", "fssai"]):
        roles = [
            ("Hotel Operations Management Trainee", "Luxury Hotels, Resorts & Hospitality Chains", "₹3.8 – ₹8.0 LPA",
             ["Hotel Management (BHMCT)", "Front Office, F&B & Housekeeping", "Guest Service"],
             ["Multi-department rotation readiness", "Guest satisfaction & service standards", "Shift & team coordination"],
             "Highlight rotational hotel training, guest service standards, and hospitality coursework."),
            ("Front Office & Guest Relations Executive", "Business & Luxury Hotels", "₹3.5 – ₹7.2 LPA",
             ["Check-In/Check-Out & Guest Care", "Hospitality Communication", "Reservation Handling"],
             ["PMS/reservation accuracy", "VIP & corporate guest handling", "Service recovery & billing accuracy"],
             "Showcase front desk operations, guest handling, and poise under pressure."),
            ("Food & Beverage (F&B) Service Executive", "Fine Dining, Restaurants & Banquet Hotels", "₹3.5 – ₹7.5 LPA",
             ["F&B & Banquet Service", "Menu & Pairing Knowledge", "Hygiene & FSSAI Basics"],
             ["Table & banquet service pace", "Food safety & hygiene compliance", "Guest table & upselling etiquette"],
             "Highlight restaurant/banquet service experience, menu knowledge, and hygiene standards."),
            ("Banquet & Event Operations Coordinator", "Hotels, Convention Venues & Event Hospitality", "₹3.8 – ₹8.0 LPA",
             ["Banquet & Event Coordination", "Vendor & Floor Readiness", "Event Curation Hobby"],
             ["Large-gathering timeline execution", "Setup, catering & AV/floor sync", "Waste & inventory control"],
             "Connect banquet/event execution and event-curation interests with hospitality events."),
            ("Housekeeping & Rooms Division Executive", "Hotels & Serviced Residences", "₹3.5 – ₹7.0 LPA",
             ["Housekeeping & Room Standards", "Inspection & Turnaround", "Detail Orientation"],
             ["Room readiness & inspection speed", "Linen & inventory control", "Sanitation & safety compliance"],
             "Highlight room inspection standards, turnaround discipline, and attention to detail."),
            ("Guest Experience & Hospitality Quality Associate", "Hospitality & Service Brands", "₹4.0 – ₹8.5 LPA",
             ["Guest Relations", "Service Quality", "Communication"],
             ["Guest feedback & service audits", "Cross-department service alignment", "SOP adherence"],
             "Emphasize guest experience tracking, communication, and service quality."),
        ]
        summary = f"Evaluated hotel management qualifications, hospitality training, and service/event strengths for {experience_level} roles in {loc}."
        tags = ["Hotel Management (BHMCT)", "Front Office & Guest Relations", "F&B & Banquets", "Housekeeping & Hygiene", "Hospitality Service"]

    else:
        roles = [
            ("Domain Specialist Executive", "Industry & Specialized Organizations", "₹4.5 – ₹10.0 LPA",
             ["Core Qualifications", "Domain Knowledge", "Practical Work"],
             ["Role-specific credentials & tools", "Practical portfolio/case evidence", "Industry workflow alignment"],
             "Highlight specific qualifications, practical work, and hobbies suited to your target field."),
            ("Applied Research & Technical Analyst", "Research, Advisory & Industry Teams", "₹4.5 – ₹10.5 LPA",
             ["Analytical & Research Skills", "Subject Depth", "Structured Reporting"],
             ["Domain-specific analytical methods", "Clear report & finding presentation", "Evidence-backed evaluation"],
             "Showcase structured research, analytical projects, and clear written findings."),
            ("Operations & Quality Compliance Associate", "Operations & Quality Teams", "₹4.0 – ₹9.0 LPA",
             ["Process & Quality Focus", "Documentation", "Execution Discipline"],
             ["Quality/compliance standards", "Process tracking & error reduction", "Cross-team coordination"],
             "Highlight quality checks, structured documentation, and reliable execution."),
            ("Project & Program Coordination Associate", "Project & Delivery Teams", "₹4.2 – ₹9.5 LPA",
             ["Project Execution", "Coordination", "Time Management"],
             ["Milestone & deliverable tracking", "Stakeholder alignment", "Practical problem-solving"],
             "Demonstrate project planning, coordination, and practical problem-solving."),
            ("Client, Stakeholder & Advisory Associate", "Client & Partnership Teams", "₹4.5 – ₹10.0 LPA",
             ["Communication & Domain Fit", "Stakeholder Handling", "Presentation"],
             ["Client/stakeholder communication", "Domain problem framing", "Proposal & follow-up discipline"],
             "Connect your domain expertise and communication strengths with client needs."),
            ("Training, Content & Capability Specialist", "Education, Training & Media Teams", "₹4.0 – ₹9.0 LPA",
             ["Subject Mastery & Hobbies", "Clear Explanation", "Content Creation"],
             ["Structured curriculum/content design", "Audience engagement", "Practical examples & demos"],
             "Leverage strong subject knowledge, communication, and creative/practical hobbies."),
        ]
        summary = f"Evaluated qualifications, skills, and hobbies for {experience_level} opportunities in {loc}."
        tags = ["Qualifications & Degrees", "Domain Skills", "Practical & Project Work", "Hobbies & Strengths"]

    jobs = []
    for idx, (title, comp, sal, matched, criteria, tip) in enumerate(roles):
        loc_val = loc if loc == "Pan-India (All Hubs)" else f"{loc} / Hybrid"
        jobs.append({
            "role_title": title,
            "company_type": comp,
            "location_india": loc_val,
            "salary_range": sal,
            "match_percentage": normalize_score_70_plus(90 - idx * 2, idx),
            "matched_skills": matched,
            "missing_skills": criteria,
            "upskill_tip": tip
        })

    return {
        "candidate_summary": summary,
        "detected_skills": tags,
        "jobs": jobs,
        "fallback_used": True,
        "debug_note": reason or "Gemini unavailable; used domain-specific fallback."
    }


def analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level, custom_prompt=""):
    if not client:
        return smart_domain_fallback(
            resume_text, preferred_location, experience_level, custom_prompt,
            reason="GEMINI_API_KEY is not set in environment variables."
        )

    system_instruction = (
        "You are JobMatchAI, an authoritative Indian career intelligence AI. "
        "Carefully read the entire uploaded resume document—every degree, qualification, specialization, "
        "lab/plant/clinical/hospitality/creative project, skill, and hobby. "
        "Give a thoughtful, domain-authentic evaluation tailored specifically to that candidate's exact field in India. "
        "Do NOT extract or list personal names, emails, phone numbers, or addresses. "
        "For every recommended Indian job role, recommend the exact criteria required to fulfill that role."
    )

    user_prompt = f"""
Read the candidate's full resume carefully and generate 6 to 7 genuinely relevant job opportunities in India for their exact field.

Context:
- Preferred Location in India: {preferred_location}
- Experience Tier: {experience_level}
- Custom Prompt / Instruction: {custom_prompt if custom_prompt else "Evaluate full qualifications, degrees, practical/project work, and hobbies for relevant Indian roles."}

Requirements:
1. Every recommended job role must be authentic to the candidate's actual degree, specialization, training, and hobbies (for example, for a Textile Engineer, recommend spinning/weaving/wet-processing/dyeing/fabric QA/apparel merchandising roles in India—never generic non-textile consulting filler).
2. Each job must have a match_percentage between 70 and 94 (mostly 75% to 92%), ordered from highest to lowest.
3. `matched_skills`: Specific qualifications, domain skills, training, or hobbies from the resume that fit this role (never personal names/contact info).
4. `missing_skills`: Concrete job fulfillment criteria required to fulfill this role in India (qualifications, certifications, standards, tools, or practical milestones).
5. `upskill_tip`: Practical guidance on fulfilling those criteria for this role.

Return STRICT JSON ONLY (no markdown fences) matching this exact schema:
{{
  "candidate_summary": "2-sentence domain-specific summary of qualifications, experience/training, and hobbies (no personal names or contact info)",
  "detected_skills": ["Qualification / Domain Skill / Hobby 1", "... up to 12 items (no names/contacts)"],
  "jobs": [
    {{
      "role_title": "Specific Indian Job Title",
      "company_type": "Specific Indian sector / industry type",
      "location_india": "Relevant Indian cities/hubs",
      "salary_range": "Realistic Indian CTC in ₹ LPA",
      "match_percentage": 86,
      "matched_skills": ["Specific match 1", "Specific match 2"],
      "missing_skills": ["Fulfillment criterion 1", "Fulfillment criterion 2", "Fulfillment criterion 3"],
      "upskill_tip": "Actionable role fulfillment guidance"
    }}
  ]
}}
"""

    contents = [user_prompt]
    if resume_text and len(resume_text.strip()) > 25:
        contents.append(f"RESUME DOCUMENT CONTENT:\n{resume_text[:24000]}")
    elif filename.endswith(".pdf") and raw_bytes:
        contents.append(types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"))
    else:
        return smart_domain_fallback(
            resume_text, preferred_location, experience_level, custom_prompt,
            reason="Could not extract readable text from document."
        )

    last_error = ""
    for model_name in ["gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.45
                )
            )
            data = parse_json_safely(response.text)
            if isinstance(data, dict) and isinstance(data.get("jobs"), list) and len(data["jobs"]) >= 1:
                for idx, job in enumerate(data["jobs"]):
                    job["match_percentage"] = normalize_score_70_plus(job.get("match_percentage", 84), idx)
                    if not isinstance(job.get("missing_skills"), list) or not job["missing_skills"]:
                        job["missing_skills"] = [
                            "Relevant qualification/credential alignment",
                            "Practical project or field demonstration"
                        ]
                data["jobs"] = sorted(data["jobs"], key=lambda x: x["match_percentage"], reverse=True)[:7]
                data["fallback_used"] = False
                return data
            last_error = f"{model_name} returned non-JSON or empty jobs"
        except Exception as exc:
            last_error = f"{model_name}: {str(exc)[:180]}"
            continue

    return smart_domain_fallback(
        resume_text, preferred_location, experience_level, custom_prompt,
        reason=f"Gemini API error ({last_error})"
    )


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/analyze", methods=["POST"])
def analyze():
    preferred_location = request.form.get("location", "Pan-India (All Hubs)")
    experience_level = request.form.get("experience", "Fresher / Student (0–1 Yr)")
    custom_prompt = request.form.get("custom_prompt", "").strip()

    if "resume" not in request.files or not request.files["resume"].filename:
        return jsonify({"error": "Please upload your resume in PDF (.pdf) or Word (.docx) format."}), 400

    uploaded = request.files["resume"]
    fname = (uploaded.filename or "").lower().strip()
    if not fname.endswith(ALLOWED_EXTENSIONS):
        return jsonify({"error": "Unsupported file format. Please upload a PDF (.pdf) or Word (.docx) document only."}), 400

    resume_text, raw_bytes, filename = extract_text_from_document(uploaded)
    if not raw_bytes:
        return jsonify({"error": "The uploaded document appears empty. Please select a valid PDF or DOCX resume."}), 400

    cache_basis = f"{hashlib.sha256(raw_bytes).hexdigest()}|{preferred_location}|{experience_level}|{custom_prompt}"
    cache_key = hashlib.sha256(cache_basis.encode("utf-8")).hexdigest()

    if cache_key in ANALYSIS_CACHE:
        return jsonify(ANALYSIS_CACHE[cache_key])

    result = analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level, custom_prompt)

    if len(ANALYSIS_CACHE) > 250:
        ANALYSIS_CACHE.clear()
    ANALYSIS_CACHE[cache_key] = result

    return jsonify(result)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
