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

INDIAN_ROLES_CATALOG = [
    # --- MEDICAL, DENTAL & ORTHODONTICS ---
    {
        "role_title": "Consultant / Associate Orthodontist",
        "domain": "medical_dental",
        "company_type": "Dental Clinics, Specialty Centers & Multi-Specialty Hospitals",
        "location_india": "Hyderabad / Bengaluru / Mumbai / Delhi NCR",
        "salary_range": "₹8.0 – ₹18.0 LPA",
        "core_skills": ["orthodontics", "malocclusion", "cephalometric", "aligner", "fixed appliances", "bds", "mds"],
        "upskill_tip": "Highlight completed fixed/aligner cases, pre/post documentation, and chairside patient counseling."
    },
    {
        "role_title": "Clear Aligner Clinical & Case Planning Specialist",
        "domain": "medical_dental",
        "company_type": "Aligner & Digital Orthodontics Companies",
        "location_india": "Bengaluru / Mumbai / Hyderabad / Gurugram",
        "salary_range": "₹6.5 – ₹14.0 LPA",
        "core_skills": ["clear aligner", "intraoral scan", "orthodontics", "arch expansion", "treatment planning"],
        "upskill_tip": "Showcase digital scan/staging experience and case staging turnaround quality."
    },
    {
        "role_title": "Dental & Craniofacial Faculty / Academic Clinician",
        "domain": "medical_dental",
        "company_type": "Dental Colleges & Teaching Hospitals in India",
        "location_india": "Pan-India / Medical & Dental University Hubs",
        "salary_range": "₹7.0 – ₹15.0 LPA",
        "core_skills": ["mds", "bds", "clinical supervision", "orthodontics", "case documentation", "teaching"],
        "upskill_tip": "Include seminar presentations, case audits, and clinical mentoring experience."
    },
    {
        "role_title": "Clinical Research & Medical Affairs Specialist (Healthcare)",
        "domain": "medical_dental",
        "company_type": "Pharma, MedTech, CROs & Healthcare Networks",
        "location_india": "Bengaluru / Hyderabad / Mumbai / Chennai",
        "salary_range": "₹6.0 – ₹13.0 LPA",
        "core_skills": ["clinical", "patient care", "protocol", "medical", "evidence", "healthcare"],
        "upskill_tip": "Emphasize clinical protocols, evidence-based care, and patient safety standards."
    },
    {
        "role_title": "Senior Clinical Associate — Specialty Care",
        "domain": "medical_dental",
        "company_type": "Hospitals & Specialty Healthcare Chains",
        "location_india": "Delhi NCR / Mumbai / Bengaluru / Hyderabad",
        "salary_range": "₹6.5 – ₹14.5 LPA",
        "core_skills": ["diagnosis", "patient care", "sterilization", "clinical", "treatment"],
        "upskill_tip": "Highlight multidisciplinary coordination, infection control, and follow-up outcomes."
    },
    {
        "role_title": "Healthcare Quality & Patient Safety Lead",
        "domain": "medical_dental",
        "company_type": "Hospitals & Clinical Accreditation Teams",
        "location_india": "Bengaluru / Chennai / Mumbai / Kolkata",
        "salary_range": "₹6.0 – ₹12.5 LPA",
        "core_skills": ["sterilization", "patient safety", "clinical", "audit", "healthcare"],
        "upskill_tip": "Document clinical audit checklists, asepsis protocols, and patient safety metrics."
    },
    {
        "role_title": "Clinical Protocol & Case Review Specialist",
        "domain": "medical_dental",
        "company_type": "Specialty Clinics & HealthTech Platforms",
        "location_india": "Hyderabad / Bengaluru / Mumbai / Remote",
        "salary_range": "₹6.0 – ₹12.0 LPA",
        "core_skills": ["clinical", "assessment", "treatment planning", "patient care"],
        "upskill_tip": "Highlight structured diagnostic assessment and treatment outcome tracking."
    },

    # --- CHEMICAL ENGINEERING ---
    {
        "role_title": "Process Engineer (Chemical & Petrochemical)",
        "domain": "chemical_eng",
        "company_type": "Specialty Chemicals, Petrochemicals & EPC Firms",
        "location_india": "Vadodara / Bharuch / Jamnagar / Mumbai / Pune",
        "salary_range": "₹4.5 – ₹10.0 LPA",
        "core_skills": ["chemical engineering", "mass and energy balance", "distillation", "heat transfer", "aspen", "dwsim", "p&id"],
        "upskill_tip": "Include simulation flowsheets, heat/material balance sheets, and P&ID understanding."
    },
    {
        "role_title": "Production / Plant Operations Engineer",
        "domain": "chemical_eng",
        "company_type": "Chemical, Pharma & Process Manufacturing Plants",
        "location_india": "Vadodara / Ankleshwar / Visakhapatnam / Pune",
        "salary_range": "₹4.2 – ₹9.5 LPA",
        "core_skills": ["chemical", "plant", "reactor", "sop", "operations", "fluid mechanics"],
        "upskill_tip": "Highlight shift/plant exposure, SOP adherence, and equipment troubleshooting."
    },
    {
        "role_title": "Process Safety & EHS (Environment, Health & Safety) Engineer",
        "domain": "chemical_eng",
        "company_type": "Chemical, Refinery & Industrial Manufacturing",
        "location_india": "Gujarat / Maharashtra / Tamil Nadu / Pan-India",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["safety", "hazop", "chemical", "effluent", "permit-to-work", "sop"],
        "upskill_tip": "Show hazard identification, permit-to-work familiarity, and effluent/safety practices."
    },
    {
        "role_title": "Thermal & Separation Systems Engineer",
        "domain": "chemical_eng",
        "company_type": "Process Equipment & Engineering Consultancies",
        "location_india": "Mumbai / Pune / Vadodara / Chennai",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["heat exchanger", "distillation", "thermodynamics", "dwsim", "excel"],
        "upskill_tip": "Include LMTD, reflux/duty calculations, and equipment sizing work."
    },
    {
        "role_title": "Quality Control & Process Analytical Chemist/Engineer",
        "domain": "chemical_eng",
        "company_type": "Specialty Chemical & Industrial Labs",
        "location_india": "Vadodara / Pune / Hyderabad / Ahmedabad",
        "salary_range": "₹3.8 – ₹8.0 LPA",
        "core_skills": ["titration", "analytical", "quality", "chemical", "sop"],
        "upskill_tip": "Detail lab testing accuracy, batch quality checks, and compliance logs."
    },
    {
        "role_title": "Effluent & Water Treatment Process Engineer",
        "domain": "chemical_eng",
        "company_type": "Industrial Water & Environmental Engineering Firms",
        "location_india": "Pune / Ahmedabad / Chennai / Delhi NCR",
        "salary_range": "₹4.0 – ₹8.5 LPA",
        "core_skills": ["effluent", "neutralization", "coagulation", "chemical", "process"],
        "upskill_tip": "Highlight wastewater treatment trials, pH/coagulation control, and environmental compliance."
    },

    # --- TEXTILE ENGINEERING ---
    {
        "role_title": "Textile Production & Manufacturing Engineer",
        "domain": "textile_eng",
        "company_type": "Spinning, Weaving, Knitting & Integrated Textile Mills",
        "location_india": "Surat / Ahmedabad / Tiruppur / Coimbatore / Ludhiana",
        "salary_range": "₹3.8 – ₹8.5 LPA",
        "core_skills": ["textile", "spinning", "weaving", "knitting", "loom", "fabric"],
        "upskill_tip": "Highlight loom/spinning/knitting floor exposure, yarn count/EPI-PPI details, and efficiency tracking."
    },
    {
        "role_title": "Wet Processing, Dyeing & Finishing Technologist",
        "domain": "textile_eng",
        "company_type": "Textile Processing Houses & Apparel Mills",
        "location_india": "Surat / Tiruppur / Ahmedabad / Panipat",
        "salary_range": "₹3.8 – ₹8.5 LPA",
        "core_skills": ["dyeing", "finishing", "scouring", "bleaching", "colorfastness", "textile"],
        "upskill_tip": "Include shade matching, recipe optimization, and pretreatment/dyeing trials."
    },
    {
        "role_title": "Textile Quality Assurance & Lab Testing Engineer",
        "domain": "textile_eng",
        "company_type": "Apparel Exporters, Mills & Testing Labs",
        "location_india": "Tiruppur / Bengaluru / Gurugram / Surat",
        "salary_range": "₹3.6 – ₹8.0 LPA",
        "core_skills": ["gsm", "colorfastness", "tensile", "aql", "yarn", "fabric"],
        "upskill_tip": "Show fabric testing standards, defect classification, and AQL inspection accuracy."
    },
    {
        "role_title": "Garment / Fabric Merchandising & Costing Associate",
        "domain": "textile_eng",
        "company_type": "Apparel Buying Houses, Exporters & Fashion Brands",
        "location_india": "Gurugram / Bengaluru / Mumbai / Tiruppur",
        "salary_range": "₹4.0 – ₹9.0 LPA",
        "core_skills": ["fabric", "costing", "bom", "textile", "excel"],
        "upskill_tip": "Highlight fabric consumption/wastage sheets, BOM costing, and vendor coordination."
    },
    {
        "role_title": "Yarn & Fabric Fault / Process Optimization Engineer",
        "domain": "textile_eng",
        "company_type": "Spinning & Weaving Mills",
        "location_india": "Coimbatore / Surat / Ichalkaranji / Bhilwara",
        "salary_range": "₹3.8 – ₹8.0 LPA",
        "core_skills": ["yarn", "spinning", "weaving", "defect", "textile"],
        "upskill_tip": "Include fault reduction studies, neps/unevenness analysis, and preventive checks."
    },
    {
        "role_title": "Sustainable & Technical Textiles Associate",
        "domain": "textile_eng",
        "company_type": "Technical & Sustainable Textile Manufacturers",
        "location_india": "Mumbai / Surat / Bengaluru / Ahmedabad",
        "salary_range": "₹4.2 – ₹9.0 LPA",
        "core_skills": ["textile", "fiber", "fabric", "water treatment", "sustainability"],
        "upskill_tip": "Highlight sustainable fiber/water-treatment projects and technical fabric applications."
    },

    # --- GENERAL / MULTI-STREAM FALLBACK ROLES ---
    {
        "role_title": "Domain Specialist & Operations Associate",
        "domain": "general",
        "company_type": "Indian Enterprises & Consultancies",
        "location_india": "Bengaluru / Mumbai / Delhi NCR / Hyderabad",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["analysis", "documentation", "coordination", "problem solving"],
        "upskill_tip": "Emphasize domain-specific deliverables, structured reporting, and measurable results."
    }
]


def normalize_score_70_plus(value, idx=0):
    """Keeps match scores strictly in the 70%–94% band (mostly 75%+) as requested."""
    try:
        cleaned = re.sub(r"[^0-9.]", "", str(value))
        num = int(round(float(cleaned)))
    except Exception:
        num = 82 - idx * 2
    if num < 70:
        num = max(70, min(92, 70 + ((abs(num) + idx * 3) % 18)))
    return max(70, min(94, num))


def parse_json_safely(raw_text):
    if not raw_text:
        return None
    text = raw_text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def extract_text_from_file(file_storage):
    filename = (file_storage.filename or "").lower()
    raw_bytes = file_storage.read()
    text = ""

    try:
        if filename.endswith(".pdf"):
            reader = PyPDF2.PdfReader(io.BytesIO(raw_bytes))
            pages = [page.extract_text() or "" for page in reader.pages]
            text = "\n".join(pages).strip()
        elif filename.endswith(".docx"):
            doc = docx.Document(io.BytesIO(raw_bytes))
            text = "\n".join([p.text for p in doc.paragraphs]).strip()
        else:
            text = raw_bytes.decode("utf-8", errors="ignore").strip()
    except Exception:
        text = raw_bytes.decode("utf-8", errors="ignore").strip()

    return text, raw_bytes, filename


def detect_full_domain(full_text, custom_prompt=""):
    combined = f"{full_text or ''} {custom_prompt or ''}".lower()

    if any(k in combined for k in ["orthodont", "malocclusion", "cephalometric", "aligner", "bds", "mds", "dental", "dentofacial"]):
        return "medical_dental"
    if any(k in combined for k in ["chemical engineering", "distillation", "heat exchanger", "aspen", "dwsim", "effluent", "p&id", "hazop", "petrochemical"]):
        return "chemical_eng"
    if any(k in combined for k in ["textile engineering", "spinning", "weaving", "knitting", "dyeing", "colorfastness", "gsm", "loom", "mercerizing"]):
        return "textile_eng"
    if any(k in combined for k in ["mbbs", "clinical", "hospital", "pharma", "nursing", "medical", "patient"]):
        return "medical_dental"
    return "general"


def fallback_full_resume_analysis(resume_text, preferred_location, experience_level, custom_prompt=""):
    text = (resume_text or "").strip()
    lower = text.lower()
    domain = detect_full_domain(text, custom_prompt)

    domain_roles = [r for r in INDIAN_ROLES_CATALOG if r["domain"] == domain]
    if len(domain_roles) < 6:
        extras = [r for r in INDIAN_ROLES_CATALOG if r["domain"] != domain and r["domain"] != "general"]
        domain_roles = (domain_roles + extras)[:7]

    # Extract meaningful phrases/skills found in full resume text
    skill_candidates = [
        "Orthodontics", "Malocclusion Assessment", "Cephalometric Tracing", "Clear Aligner",
        "Fixed Appliances", "Intraoral Scanning", "BDS", "MDS", "Patient Care",
        "Chemical Engineering", "Mass & Energy Balance", "Distillation", "Heat Transfer",
        "DWSIM", "Aspen Plus", "P&ID", "Effluent Treatment", "Process Safety",
        "Textile Engineering", "Spinning", "Weaving", "Knitting", "Dyeing",
        "Colorfastness", "GSM Testing", "AQL Inspection", "Fabric Costing"
    ]
    detected = [s for s in skill_candidates if s.lower() in lower]
    if not detected:
        words = [w.strip(".,|()•") for w in text.split() if len(w.strip(".,|()•")) > 4]
        detected = list(dict.fromkeys(words))[:8] or ["Full Resume Profile", "Domain Qualifications"]

    jobs = []
    for idx, role in enumerate(domain_roles[:7]):
        matched = [sk.title() for sk in role["core_skills"] if sk.lower() in lower]
        if not matched:
            matched = detected[:3]
        missing = [sk.title() for sk in role["core_skills"] if sk.lower() not in lower][:3]
        score = normalize_score_70_plus(90 - idx * 3 + len(matched) * 2, idx)

        loc = role["location_india"]
        if preferred_location and preferred_location != "Pan-India (All Hubs)":
            loc = f"{preferred_location} / Hybrid"

        jobs.append({
            "role_title": role["role_title"],
            "company_type": role["company_type"],
            "location_india": loc,
            "salary_range": role["salary_range"],
            "match_percentage": score,
            "matched_skills": matched[:5],
            "missing_skills": missing,
            "upskill_tip": role["upskill_tip"]
        })

    # Pad to 6–7 cards if needed
    while len(jobs) < 6:
        base = jobs[len(jobs) % len(jobs)]
        jobs.append({
            **base,
            "role_title": f"{base['role_title']} — Senior / Specialist Track",
            "match_percentage": normalize_score_70_plus(76 - len(jobs), len(jobs))
        })

    prompt_suffix = f" Focus applied: {custom_prompt}." if custom_prompt else ""
    return {
        "candidate_summary": (
            f"Full resume reviewed for {experience_level} roles across {preferred_location}, "
            f"matching opportunities directly aligned with the candidate's complete qualifications.{prompt_suffix}"
        ),
        "detected_skills": detected[:12],
        "jobs": jobs[:7]
    }


def analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level, custom_prompt=""):
    if not client:
        return fallback_full_resume_analysis(resume_text, preferred_location, experience_level, custom_prompt)

    prompt = f"""
You are JobMatchAI, an expert Indian career matching system.
Read the ENTIRE resume from start to finish—every qualification, degree, specialization, project, training, clinical experience, and wording—not just single words.

Context:
- Preferred Location in India: {preferred_location}
- Experience Tier: {experience_level}
- User Custom Instruction / Focus: {custom_prompt if custom_prompt else "Match strictly to the full qualifications and domain in the resume."}

Strict Rules:
1. Return 6 to 7 job opportunities in India that genuinely belong to the candidate's EXACT field/specialty based on the full resume (for example, for an Orthodontist/MDS/BDS resume, recommend genuine orthodontic, aligner, dental hospital/academic, or clinical roles—never unrelated software/coding jobs).
2. Every job's match_percentage MUST be between 70 and 94 (mostly 75% to 92%). Do NOT give low scores below 70% or cross-stream mismatches.
3. Order jobs from highest match_percentage to lowest.

Return STRICT JSON ONLY (no markdown fences) in this exact schema:
{{
  "candidate_summary": "2-sentence accurate summary based on reading the full resume",
  "detected_skills": ["Full qualification/skill/specialty 1", "... up to 12 items"],
  "jobs": [
    {{
      "role_title": "Accurate Indian Job Title in candidate's field",
      "company_type": "Relevant Indian sector/organization type",
      "location_india": "Relevant Indian cities/hubs",
      "salary_range": "Realistic Indian CTC in ₹ LPA",
      "match_percentage": 84,
      "matched_skills": ["Actual alignment from full resume 1", "Alignment 2"],
      "missing_skills": ["Helpful advancement skill/credential 1", "Skill 2"],
      "upskill_tip": "1 practical recommendation for growing in this exact role"
    }}
  ]
}}
"""

    contents = [prompt]
    if resume_text and len(resume_text) > 25:
        contents.append(f"FULL RESUME TEXT:\n{resume_text[:20000]}")
    elif filename.endswith(".pdf") and raw_bytes:
        contents.append(types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"))
    else:
        return fallback_full_resume_analysis(resume_text or "Resume", preferred_location, experience_level, custom_prompt)

    for model_name in ["gemini-2.5-flash-lite", "gemini-2.5-flash"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.3
                )
            )
            data = parse_json_safely(response.text)
            if isinstance(data, dict) and isinstance(data.get("jobs"), list) and len(data["jobs"]) >= 1:
                for idx, job in enumerate(data["jobs"]):
                    job["match_percentage"] = normalize_score_70_plus(job.get("match_percentage", 80), idx)
                data["jobs"] = sorted(data["jobs"], key=lambda x: x["match_percentage"], reverse=True)[:7]
                if len(data["jobs"]) < 6:
                    fallback_jobs = fallback_full_resume_analysis(resume_text, preferred_location, experience_level, custom_prompt)["jobs"]
                    existing_titles = {j.get("role_title") for j in data["jobs"]}
                    for fj in fallback_jobs:
                        if fj["role_title"] not in existing_titles and len(data["jobs"]) < 6:
                            data["jobs"].append(fj)
                return data
        except Exception:
            continue

    return fallback_full_resume_analysis(resume_text, preferred_location, experience_level, custom_prompt)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/analyze", methods=["POST"])
def analyze():
    preferred_location = request.form.get("location", "Pan-India (All Hubs)")
    experience_level = request.form.get("experience", "Fresher / Student (0–1 Yr)")
    custom_prompt = request.form.get("custom_prompt", "").strip()
    sample_text = request.form.get("sample_text", "").strip()

    resume_text = ""
    raw_bytes = b""
    filename = ""

    if "resume" in request.files and request.files["resume"].filename:
        uploaded = request.files["resume"]
        resume_text, raw_bytes, filename = extract_text_from_file(uploaded)
    elif sample_text:
        resume_text = sample_text
        filename = "sample.txt"
    else:
        return jsonify({"error": "Please upload a PDF/DOCX resume or click 'Try Sample Resume'."}), 400

    cache_basis = f"{resume_text[:6000]}|{len(raw_bytes)}|{preferred_location}|{experience_level}|{custom_prompt}"
    cache_key = hashlib.sha256(cache_basis.encode("utf-8", errors="ignore")).hexdigest()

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
