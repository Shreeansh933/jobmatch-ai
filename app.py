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
    # --- CIVIL, MECHANICAL, ELECTRICAL, ELECTRONICS & CORE ENGINEERING ---
    {
        "role_title": "Civil / Site & Construction Engineer",
        "domain": "core_engineering",
        "company_type": "Infrastructure, EPC, Real Estate & Construction Firms",
        "location_india": "Bengaluru / Mumbai / Delhi NCR / Pune / Hyderabad",
        "salary_range": "₹3.8 – ₹8.5 LPA",
        "core_skills": ["civil engineering", "autocad", "staad.pro", "site supervision", "surveying", "quantity estimation", "construction", "rcc"],
        "upskill_tip": "Highlight site drawings, BOQ/estimation work, IS codes, and AutoCAD/STAAD.Pro or project coordination experience."
    },
    {
        "role_title": "Structural & Infrastructure Project Engineer",
        "domain": "core_engineering",
        "company_type": "Consultancies, Metro/Highway & Infrastructure Developers",
        "location_india": "Mumbai / Bengaluru / Chennai / Delhi NCR",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["structural analysis", "civil", "autocad", "revit", "project planning", "ms project", "primavera", "quality control"],
        "upskill_tip": "Showcase structural modeling, bar bending schedules (BBS), or site quality/safety inspection examples."
    },
    {
        "role_title": "Mechanical / Production & Maintenance Engineer",
        "domain": "core_engineering",
        "company_type": "Automotive, Manufacturing, Steel & Heavy Industries",
        "location_india": "Pune / Chennai / Jamshedpur / Bengaluru / Bokaro",
        "salary_range": "₹4.0 – ₹9.0 LPA",
        "core_skills": ["mechanical engineering", "solidworks", "autocad", "catia", "manufacturing", "maintenance", "thermodynamics", "gd&t"],
        "upskill_tip": "Include CAD assemblies, root-cause maintenance logs, or shop-floor/lab testing outcomes."
    },
    {
        "role_title": "Electrical / Power & Maintenance Engineer",
        "domain": "core_engineering",
        "company_type": "Power Utilities, Manufacturing Plants & MEP Contractors",
        "location_india": "Bengaluru / Pune / Vadodara / Chennai / Delhi NCR",
        "salary_range": "₹4.0 – ₹9.0 LPA",
        "core_skills": ["electrical engineering", "switchgear", "transformers", "plc", "scada", "substation", "mep", "load calculation"],
        "upskill_tip": "Highlight single-line diagrams, switchgear/panel testing, PLC/SCADA basics, or electrical safety standards."
    },
    {
        "role_title": "Electronics / Embedded & Hardware Associate",
        "domain": "core_engineering",
        "company_type": "Electronics Manufacturing, IoT, Telecom & MedTech",
        "location_india": "Bengaluru / Hyderabad / Chennai / Noida",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["electronics", "ece", "embedded", "pcb", "microcontroller", "vlsi", "verilog", "circuit design", "oscilloscope"],
        "upskill_tip": "Document schematic/PCB design, microcontroller interfacing, or lab testing/debugging projects."
    },
    {
        "role_title": "QA/QC & Industrial Operations Engineer",
        "domain": "core_engineering",
        "company_type": "EPC, Manufacturing, Pharma Plants & Industrial Supply",
        "location_india": "Pan-India / Industrial & Metro Hubs",
        "salary_range": "₹4.0 – ₹8.5 LPA",
        "core_skills": ["quality assurance", "quality control", "six sigma", "lean", "iso", "vendor audit", "process improvement", "excel"],
        "upskill_tip": "Show measurable defect reduction, inspection checklists, or process standardization work."
    },

    # --- SOFTWARE, IT & DATA (Only when software/coding/data skills are actually present) ---
    {
        "role_title": "Software Development Engineer (SDE-1)",
        "domain": "software_it_data",
        "company_type": "Product Startups & Tech Companies",
        "location_india": "Bengaluru / Hyderabad / Pune / Remote",
        "salary_range": "₹6.0 – ₹14.0 LPA",
        "core_skills": ["python", "java", "c++", "javascript", "data structures", "algorithms", "git", "sql", "rest api", "react", "node.js"],
        "upskill_tip": "Build 1 full-stack application with clean APIs, unit tests, and version control on GitHub."
    },
    {
        "role_title": "Data Analyst / Business Intelligence Associate",
        "domain": "software_it_data",
        "company_type": "Analytics, FinTech & Consulting",
        "location_india": "Bengaluru / Hyderabad / Pune / Gurugram",
        "salary_range": "₹4.8 – ₹9.5 LPA",
        "core_skills": ["sql", "python", "excel", "power bi", "tableau", "pandas", "data analysis", "statistics", "dashboard"],
        "upskill_tip": "Create an end-to-end SQL + Power BI project solving a concrete business retention or revenue question."
    },
    {
        "role_title": "Frontend / Full-Stack Web Developer",
        "domain": "software_it_data",
        "company_type": "SaaS, Agencies & Tech Startups",
        "location_india": "Bengaluru / Mumbai / Noida / Remote",
        "salary_range": "₹4.5 – ₹10.0 LPA",
        "core_skills": ["html", "css", "javascript", "react", "typescript", "tailwind", "node.js", "rest api", "git"],
        "upskill_tip": "Ship a responsive web app using React/TypeScript integrated with a real backend API."
    },

    # --- PCB / MEDICAL, HEALTHCARE, PHARMA & LIFE SCIENCES ---
    {
        "role_title": "Clinical Research Associate / Clinical Trial Coordinator",
        "domain": "pcb_medical",
        "company_type": "CROs, Hospitals, Pharma & Clinical Trials",
        "location_india": "Bengaluru / Hyderabad / Mumbai / Delhi NCR",
        "salary_range": "₹4.2 – ₹9.0 LPA",
        "core_skills": ["clinical research", "clinical trials", "ich-gcp", "patient care", "data documentation", "ethics", "pharmacology", "protocol"],
        "upskill_tip": "Complete an ICH-GCP & clinical trial documentation course and highlight hospital/lab/case-study exposure clearly."
    },
    {
        "role_title": "Pharmacovigilance & Drug Safety Associate",
        "domain": "pcb_medical",
        "company_type": "Pharmaceuticals, Healthcare BPO & Life Sciences",
        "location_india": "Bengaluru / Hyderabad / Mumbai / Chennai / Pune",
        "salary_range": "₹4.0 – ₹8.5 LPA",
        "core_skills": ["pharmacovigilance", "drug safety", "pharmacology", "adverse event", "medical terminology", "regulatory", "documentation", "anatomy"],
        "upskill_tip": "Build familiarity with Adverse Event (AE/SAE) case narrative reporting, MedDRA basics, and core pharmacology."
    },
    {
        "role_title": "Medical Coder & Clinical Documentation Specialist",
        "domain": "pcb_medical",
        "company_type": "Healthcare Revenue Cycle, Hospitals & MedTech",
        "location_india": "Chennai / Hyderabad / Bengaluru / Kochi / Pune",
        "salary_range": "₹3.5 – ₹7.5 LPA",
        "core_skills": ["medical terminology", "anatomy", "physiology", "pathology", "clinical documentation", "healthcare", "icd-10", "cpt"],
        "upskill_tip": "Practice translating clinical diagnosis and procedure notes accurately using standard medical coding guidelines."
    },
    {
        "role_title": "Hospital Operations & Healthcare Management Executive",
        "domain": "pcb_medical",
        "company_type": "Multi-Specialty Hospitals, Diagnostics & HealthTech",
        "location_india": "Delhi NCR / Bengaluru / Mumbai / Hyderabad / Kolkata",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["hospital operations", "healthcare management", "patient experience", "quality assurance", "nabh", "coordination", "administration", "operations"],
        "upskill_tip": "Document workflow improvements in OPD/IPD coordination, turnaround time, or NABH quality & safety checklists."
    },

    # --- COMMERCE, ACCOUNTING & FINANCE ---
    {
        "role_title": "Financial Analyst",
        "domain": "commerce_finance",
        "company_type": "FinTech, Banking & Corporate Finance",
        "location_india": "Mumbai / Bengaluru / Gurugram",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["financial analysis", "excel", "accounting", "financial modeling", "valuation", "budgeting", "variance analysis", "mis"],
        "upskill_tip": "Build a 3-statement financial model in Excel and practice ratio & cash-flow analysis on listed Indian companies."
    },
    {
        "role_title": "Taxation & Audit Associate (GST / Direct Tax)",
        "domain": "commerce_finance",
        "company_type": "CA Firms, Advisory & Enterprise Finance",
        "location_india": "Mumbai / Delhi NCR / Kolkata / Bengaluru",
        "salary_range": "₹3.8 – ₹7.5 LPA",
        "core_skills": ["gst", "taxation", "audit", "accounting", "tally", "tds", "compliance", "balance sheet", "bookkeeping"],
        "upskill_tip": "Practice GST return reconciliation, TDS basics, and statutory audit checklists on real sample ledgers."
    },
    {
        "role_title": "Accounts & MIS Executive",
        "domain": "commerce_finance",
        "company_type": "Manufacturing, Retail & FMCG",
        "location_india": "Pune / Ahmedabad / Chennai / Pan-India",
        "salary_range": "₹3.5 – ₹6.5 LPA",
        "core_skills": ["accounting", "tally", "excel", "mis", "accounts payable", "accounts receivable", "reconciliation", "ledger", "erp"],
        "upskill_tip": "Master Excel pivot tables, XLOOKUP, and monthly MIS reporting workflows alongside Tally/ERP entries."
    },

    # --- MBA / MANAGEMENT / BUSINESS / SALES / OPERATIONS / HR ---
    {
        "role_title": "Management Trainee (MT)",
        "domain": "mba_business",
        "company_type": "FMCG, Conglomerates & Growth Enterprises",
        "location_india": "Mumbai / Gurugram / Bengaluru / Pune",
        "salary_range": "₹6.5 – ₹12.0 LPA",
        "core_skills": ["management", "strategy", "stakeholder management", "presentation", "excel", "market research", "operations", "leadership"],
        "upskill_tip": "Prepare 2–3 structured case studies showing problem framing, business impact, and execution plans."
    },
    {
        "role_title": "Business Analyst (Non-Tech / Operations & Strategy)",
        "domain": "mba_business",
        "company_type": "Consulting, E-Commerce & Enterprise",
        "location_india": "Bengaluru / Gurugram / Hyderabad / Mumbai",
        "salary_range": "₹6.0 – ₹11.5 LPA",
        "core_skills": ["business analysis", "excel", "powerpoint", "process improvement", "data analysis", "stakeholder management", "kpi", "reporting"],
        "upskill_tip": "Learn basic SQL alongside advanced Excel and practice translating messy business problems into clear KPIs."
    },
    {
        "role_title": "Growth & Brand Marketing Associate",
        "domain": "mba_business",
        "company_type": "Consumer Brands, D2C & Digital Agencies",
        "location_india": "Mumbai / Bengaluru / Delhi NCR",
        "salary_range": "₹4.5 – ₹9.0 LPA",
        "core_skills": ["marketing", "brand management", "campaign", "market research", "consumer behavior", "analytics", "content", "communication"],
        "upskill_tip": "Run a mock campaign audit for an Indian consumer brand focusing on customer acquisition cost, positioning, and funnel metrics."
    },
    {
        "role_title": "Supply Chain & Operations Specialist",
        "domain": "mba_business",
        "company_type": "Logistics, E-Commerce & Manufacturing",
        "location_india": "Gurugram / Bengaluru / Chennai / Pune",
        "salary_range": "₹5.0 – ₹9.5 LPA",
        "core_skills": ["operations", "supply chain", "inventory", "logistics", "vendor management", "excel", "process optimization", "forecasting"],
        "upskill_tip": "Build a demand-forecasting and inventory reorder sheet in Excel and document end-to-end vendor SLAs."
    },
    {
        "role_title": "Human Resources (HR) & Talent Acquisition Associate",
        "domain": "mba_business",
        "company_type": "Corporate Enterprises, Staffing & Services",
        "location_india": "Bengaluru / Pune / Noida / Mumbai",
        "salary_range": "₹4.0 – ₹8.0 LPA",
        "core_skills": ["human resources", "recruitment", "talent acquisition", "onboarding", "employee relations", "hr policies", "communication", "excel"],
        "upskill_tip": "Practice structured candidate screening rubrics, hiring funnel tracking, and HR policy documentation."
    },

    # --- PAINTING, MUSIC & ARTS / HUMANITIES ---
    {
        "role_title": "Illustrator & Concept / Visual Artist",
        "domain": "painting_fine_arts",
        "company_type": "Publishing, Gaming, Animation & Creative Studios",
        "location_india": "Bengaluru / Mumbai / Hyderabad / Remote",
        "salary_range": "₹3.5 – ₹8.5 LPA",
        "core_skills": ["painting", "illustration", "sketching", "color theory", "digital art", "composition", "character design", "portfolio"],
        "upskill_tip": "Curate a 10–12 piece portfolio showing traditional/digital painting studies, character/environment art, and process steps."
    },
    {
        "role_title": "Art Director / Set & Visual Styling Associate",
        "domain": "painting_fine_arts",
        "company_type": "Film, OTT, Advertising, Events & Brand Studios",
        "location_india": "Mumbai / Bengaluru / Delhi NCR / Chennai",
        "salary_range": "₹4.0 – ₹9.0 LPA",
        "core_skills": ["visual aesthetics", "color palette", "set design", "painting", "creative direction", "storyboarding", "moodboard", "art"],
        "upskill_tip": "Build visual moodboards and prop/set sketches showing how color, texture, and lighting set a scene's mood."
    },
    {
        "role_title": "Music Producer / Composer & Arranger",
        "domain": "music_audio",
        "company_type": "Music Labels, Film/OTT, Ad Agencies & Indie Studios",
        "location_india": "Mumbai / Chennai / Bengaluru / Delhi NCR",
        "salary_range": "₹3.5 – ₹10.0 LPA (Project / Retainer / Studio)",
        "core_skills": ["music production", "composition", "arrangement", "daw", "midi", "keyboard", "guitar", "rhythm", "harmony"],
        "upskill_tip": "Maintain a clean showreel of 3–4 original tracks or arrangements across distinct moods/genres with credits."
    },
    {
        "role_title": "Audio Engineer / Mixing & Sound Design Associate",
        "domain": "music_audio",
        "company_type": "Recording Studios, Podcasts, Gaming & Broadcast",
        "location_india": "Mumbai / Bengaluru / Chennai / Hyderabad",
        "salary_range": "₹3.5 – ₹8.0 LPA",
        "core_skills": ["sound design", "mixing", "mastering", "audio editing", "acoustics", "daw", "foley", "signal flow", "music"],
        "upskill_tip": "Create before/after audio clips demonstrating clean vocal/instrument balancing, EQ/compression, and loudness compliance."
    },
    {
        "role_title": "Content Strategist / Copywriter & Editorial Associate",
        "domain": "arts_humanities",
        "company_type": "Media Houses, Digital Agencies, EdTech & Consumer Brands",
        "location_india": "Mumbai / Bengaluru / Delhi NCR / Remote",
        "salary_range": "₹3.5 – ₹8.0 LPA",
        "core_skills": ["writing", "editing", "storytelling", "research", "communication", "content", "journalism", "english", "humanities"],
        "upskill_tip": "Publish 4–5 strong writing samples (articles, scripts, or brand copy) showing clarity, tone control, and accuracy."
    },
    {
        "role_title": "Policy Research / Social Impact & Program Associate",
        "domain": "arts_humanities",
        "company_type": "Think Tanks, NGOs, Foundations & Development Consulting",
        "location_india": "Delhi NCR / Bengaluru / Mumbai / Pan-India",
        "salary_range": "₹4.0 – ₹8.5 LPA",
        "core_skills": ["research", "policy", "sociology", "political science", "economics", "field work", "report writing", "analysis"],
        "upskill_tip": "Write a crisp 2-page policy brief or field observation summary using verified Indian public data and clear recommendations."
    }
]


def clamp_score(value):
    try:
        cleaned = re.sub(r"[^0-9.]", "", str(value))
        num = int(round(float(cleaned)))
        return max(0, min(100, num))
    except Exception:
        return 50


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


def detect_candidate_domains(lower_text, custom_prompt=""):
    combined = f"{lower_text} {(custom_prompt or '').lower()}".strip()
    scores = {
        "core_engineering": 0,
        "software_it_data": 0,
        "pcb_medical": 0,
        "commerce_finance": 0,
        "mba_business": 0,
        "painting_fine_arts": 0,
        "music_audio": 0,
        "arts_humanities": 0
    }

    core_eng_terms = [
        "civil", "structural", "construction", "surveying", "autocad", "staad", "revit", "rcc",
        "mechanical", "solidworks", "catia", "thermodynamics", "machining", "lathe", "cnc",
        "electrical", "ece", "eee", "plc", "scada", "transformer", "switchgear", "pcb", "vlsi",
        "chemical engineering", "production engineering", "industrial engineering", "core engineering"
    ]
    software_terms = [
        "software", "developer", "frontend", "front-end", "backend", "back-end", "full-stack",
        "fullstack", "programming", "python", "java", "c++", "javascript", "typescript",
        "react", "node.js", "html", "css", "sql", "machine learning", "data science", "bca", "mca", "computer science"
    ]
    pcb_medical_terms = [
        "pcb", "mbbs", "bds", "bams", "bhms", "b.pharm", "bpharm", "m.pharm", "mpharm",
        "nursing", "b.sc nursing", "bsc nursing", "gnm", "medical", "medicine", "biology",
        "biotechnology", "biotech", "microbiology", "clinical", "hospital", "patient",
        "pharma", "pharmaceutical", "pharmacovigilance", "pathology", "anatomy", "physiology", "healthcare"
    ]
    commerce_terms = [
        "b.com", "bcom", "m.com", "mcom", "chartered accountant", "ca ", "cma", "cs ",
        "accounting", "accountant", "tally", "gst", "taxation", "audit", "auditing",
        "bookkeeping", "balance sheet", "ledger", "finance", "financial", "commerce", "banking"
    ]
    mba_terms = [
        "mba", "pgdm", "bba", "management", "marketing", "human resource", "hr ",
        "operations", "supply chain", "logistics", "brand", "sales", "business development",
        "consulting", "strategy", "product management", "stakeholder", "leadership", "b2b", "crm"
    ]
    painting_terms = [
        "painting", "painter", "fine arts", "bfa", "mfa", "sketch", "sketching",
        "drawing", "illustration", "illustrator", "watercolor", "acrylic", "oil painting",
        "portrait", "canvas", "visual art", "concept art", "character design", "exhibition"
    ]
    music_terms = [
        "music", "musician", "singer", "vocal", "vocals", "guitar", "piano", "keyboard",
        "drums", "tabla", "flute", "violin", "composer", "composition", "music production",
        "audio", "sound design", "mixing", "mastering", "daw", "band", "concert"
    ]
    arts_humanities_terms = [
        "b.a", "ba ", "m.a", "ma ", "arts", "humanities", "english", "literature",
        "history", "geography", "political science", "sociology", "psychology", "philosophy",
        "journalism", "mass communication", "content writer", "copywriter", "editorial", "public relations", "policy"
    ]

    for t in core_eng_terms:
        if t in combined:
            scores["core_engineering"] += 3
    for t in software_terms:
        if t in combined:
            scores["software_it_data"] += 2
    for t in pcb_medical_terms:
        if t in combined:
            scores["pcb_medical"] += 3
    for t in commerce_terms:
        if t in combined:
            scores["commerce_finance"] += 2
    for t in mba_terms:
        if t in combined:
            scores["mba_business"] += 2
    for t in painting_terms:
        if t in combined:
            scores["painting_fine_arts"] += 3
    for t in music_terms:
        if t in combined:
            scores["music_audio"] += 3
    for t in arts_humanities_terms:
        if t in combined:
            scores["arts_humanities"] += 3

    sorted_domains = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    primary = sorted_domains[0][0] if sorted_domains[0][1] > 0 else "mba_business"
    secondary = sorted_domains[1][0] if sorted_domains[1][1] > 0 else None
    return primary, secondary


def fallback_local_analysis(resume_text, preferred_location, experience_level, custom_prompt=""):
    lower_text = (resume_text or "").lower()
    primary_domain, secondary_domain = detect_candidate_domains(lower_text, custom_prompt)

    found_skills = set()
    all_tags = [
        "Civil Engineering", "Mechanical Engineering", "Electrical Engineering", "Electronics",
        "AutoCAD", "STAAD.Pro", "SolidWorks", "PLC", "SCADA", "Site Supervision", "Surveying",
        "Painting", "Illustration", "Fine Arts", "BFA", "MFA",
        "Music", "Vocals", "Music Production", "Sound Design", "Composition",
        "Humanities", "Psychology", "Sociology", "English", "Journalism", "Content Writing",
        "PCB", "MBBS", "BDS", "BAMS", "BHMS", "B.Pharm", "M.Pharm", "Nursing", "Clinical Research", "Pharmacovigilance",
        "MBA", "PGDM", "BBA", "B.Com", "M.Com", "Accounting", "Finance", "Marketing", "Operations", "HR", "Excel", "Tally", "GST",
        "Python", "SQL", "Java", "React", "HTML", "CSS"
    ]
    for tag in all_tags:
        if re.search(r"\b" + re.escape(tag.lower().replace(".", r"\.")) + r"\b", lower_text):
            found_skills.add(tag)

    prioritized_roles = []
    for role in INDIAN_ROLES_CATALOG:
        if role["domain"] == primary_domain:
            prioritized_roles.append(role)
    if secondary_domain and secondary_domain != primary_domain:
        for role in INDIAN_ROLES_CATALOG:
            if role["domain"] == secondary_domain:
                prioritized_roles.append(role)

    non_software_primary = primary_domain in (
        "core_engineering", "pcb_medical", "commerce_finance",
        "painting_fine_arts", "music_audio", "arts_humanities"
    )
    for role in INDIAN_ROLES_CATALOG:
        if role not in prioritized_roles:
            if non_software_primary and role["domain"] == "software_it_data":
                continue
            prioritized_roles.append(role)

    scored_jobs = []
    for role in prioritized_roles:
        matched = []
        missing = []
        for s in role["core_skills"]:
            if re.search(r"\b" + re.escape(s) + r"\b", lower_text):
                matched.append(s.title())
                found_skills.add(s.title())
            else:
                missing.append(s.title())

        domain_bonus = 18 if role["domain"] == primary_domain else (8 if role["domain"] == secondary_domain else -14)
        skill_ratio = len(matched) / max(len(role["core_skills"]), 1)
        score = clamp_score(48 + skill_ratio * 40 + domain_bonus)
        score = max(42, min(92, score))

        loc = role["location_india"]
        if preferred_location and preferred_location != "Pan-India (All Hubs)":
            loc = f"{preferred_location} / Hybrid"

        scored_jobs.append({
            "role_title": role["role_title"],
            "company_type": role["company_type"],
            "location_india": loc,
            "salary_range": role["salary_range"],
            "match_percentage": score,
            "matched_skills": matched[:5] if matched else ["Branch / Stream Fit", "Core Readiness"],
            "missing_skills": missing[:4],
            "upskill_tip": role["upskill_tip"]
        })

    if not found_skills:
        found_skills = {"Communication", "Analytical & Practical Skills", "Adaptability", "Teamwork"}

    scored_jobs.sort(key=lambda x: x["match_percentage"], reverse=True)

    domain_label_map = {
        "core_engineering": "Core Engineering (Civil, Mechanical, Electrical, Electronics & Industrial)",
        "software_it_data": "Software, IT & Data Analytics",
        "pcb_medical": "PCB / Medical, Clinical, Pharma & Healthcare",
        "commerce_finance": "Commerce, Accounting, Taxation & Finance",
        "mba_business": "Management, Strategy, Operations, Marketing & HR",
        "painting_fine_arts": "Painting, Fine Arts & Visual Creative",
        "music_audio": "Music, Sound & Audio Production",
        "arts_humanities": "Arts, Humanities, Media & Social Sciences"
    }

    prompt_note = f" Custom instruction applied: '{custom_prompt}'." if custom_prompt else ""
    return {
        "candidate_summary": (
            f"Resume evaluated for {experience_level} roles in {preferred_location}, aligned primarily with "
            f"{domain_label_map.get(primary_domain, 'Multi-Stream Indian Roles')}.{prompt_note}"
        ),
        "detected_skills": sorted(list(found_skills))[:14],
        "jobs": scored_jobs[:7]
    }


def analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level, custom_prompt=""):
    if not client:
        return fallback_local_analysis(resume_text, preferred_location, experience_level, custom_prompt)

    prompt = f"""
You are JobMatchAI, an intelligent Indian career matching AI that carefully obeys user instructions and evaluates ANY academic, technical, medical, commerce, humanities, or creative resume accurately.

CANDIDATE CONTEXT & USER COMMANDS:
- Preferred Hub in India: {preferred_location}
- Experience Tier: {experience_level}
- Custom Prompt / Check Requested by User: {custom_prompt if custom_prompt else "None — evaluate the resume across its true branch/stream and skills in India."}

CRITICAL ACCURACY RULES:
1. Read the EXACT branch/degree/stream in the resume (e.g., Civil Engineering vs. Mechanical Engineering vs. Electrical Engineering vs. Computer Science, or MBBS/B.Pharm/Nursing, or B.Com/MBA, or BA/Psychology/Fine Arts/Music).
2. NEVER say "Software Developer" or "Frontend Developer" for a Civil Engineering, Mechanical Engineering, Electrical Engineering, Medical, Commerce, Painting, Music, or Humanities resume unless the resume explicitly contains software/coding/web skills and intent.
3. Follow the user's "Custom Prompt / Check Requested by User" whenever provided, while staying grounded in the resume's actual qualifications and realistic Indian roles.

Return STRICT JSON ONLY (no markdown code blocks) in this exact format:
{{
  "candidate_summary": "2-sentence accurate summary of this candidate's exact branch/stream, skills, and how any user prompt was addressed",
  "detected_skills": ["Actual Skill/Branch/Tool 1", "Actual Skill 2", "... up to 12 items"],
  "jobs": [
    {{
      "role_title": "Accurate Indian Job Title for THIS exact branch/stream",
      "company_type": "Relevant Indian sector",
      "location_india": "Relevant Indian cities/hubs",
      "salary_range": "Realistic Indian CTC in ₹ LPA",
      "match_percentage": 82,
      "matched_skills": ["Actual match 1", "Actual match 2"],
      "missing_skills": ["Specific skill/tool/certification for THIS role 1", "Specific skill 2"],
      "upskill_tip": "1 actionable tip specific to this exact role"
    }}
  ]
}}

Provide 6 to 7 distinct Indian job roles ordered highest match_percentage to lowest, including at least 2–3 roles under 70% with accurate missing_skills for that role.
"""

    contents = [prompt]
    if resume_text and len(resume_text) > 30:
        contents.append(f"RESUME CONTENT:\n{resume_text[:14000]}")
    elif filename.endswith(".pdf") and raw_bytes:
        contents.append(types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"))
    else:
        return fallback_local_analysis(resume_text or "General candidate resume", preferred_location, experience_level, custom_prompt)

    for model_name in ["gemini-2.5-flash-lite", "gemini-2.5-flash"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    temperature=0.35
                )
            )
            data = parse_json_safely(response.text)
            if isinstance(data, dict) and isinstance(data.get("jobs"), list) and len(data["jobs"]) >= 1:
                for job in data["jobs"]:
                    job["match_percentage"] = clamp_score(job.get("match_percentage", 50))
                data["jobs"] = sorted(data["jobs"], key=lambda x: x["match_percentage"], reverse=True)[:7]
                return data
        except Exception:
            continue

    return fallback_local_analysis(resume_text, preferred_location, experience_level, custom_prompt)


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

    cache_basis = f"{resume_text[:4000]}|{len(raw_bytes)}|{preferred_location}|{experience_level}|{custom_prompt}"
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
