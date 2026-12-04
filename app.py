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
    # --- COMMERCE, ACCOUNTING & FINANCE (B.Com, M.Com, Finance) ---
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
    {
        "role_title": "Investment & Equity Research Associate",
        "domain": "commerce_finance",
        "company_type": "Wealth Management, Broking & AMC",
        "location_india": "Mumbai / Bengaluru / Delhi NCR",
        "salary_range": "₹5.0 – ₹10.5 LPA",
        "core_skills": ["financial statement analysis", "valuation", "equity research", "excel", "economics", "finance", "markets"],
        "upskill_tip": "Write a structured sector note on an Indian industry (Banking, Auto, or FMCG) covering revenue drivers and margins."
    },

    # --- MBA / MANAGEMENT / BUSINESS / STRATEGY / MARKETING / HR / OPS ---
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
    {
        "role_title": "Key Account & B2B Sales Manager",
        "domain": "mba_business",
        "company_type": "B2B SaaS, EdTech & Industrial Enterprises",
        "location_india": "Bengaluru / Mumbai / Delhi NCR / Hyderabad",
        "salary_range": "₹5.0 – ₹10.0 LPA + Incentives",
        "core_skills": ["sales", "account management", "negotiation", "client relationship", "crm", "business development", "communication", "pitching"],
        "upskill_tip": "Document a mock B2B discovery-to-proposal workflow showing objection handling and retention metrics."
    },

    # --- TECH, DATA & ENGINEERING (B.Tech / BCA / MCA / CS / IT) ---
    {
        "role_title": "Software Development Engineer (SDE-1)",
        "domain": "tech_engineering",
        "company_type": "Product Startups & Tech Companies",
        "location_india": "Bengaluru / Hyderabad / Pune / Remote",
        "salary_range": "₹6.0 – ₹14.0 LPA",
        "core_skills": ["python", "java", "c++", "javascript", "data structures", "algorithms", "git", "sql", "rest api", "react", "node.js"],
        "upskill_tip": "Build 1 full-stack application with clean APIs, unit tests, and version control on GitHub."
    },
    {
        "role_title": "Data Analyst / Business Intelligence Associate",
        "domain": "tech_engineering",
        "company_type": "Analytics, FinTech & Consulting",
        "location_india": "Bengaluru / Hyderabad / Pune / Gurugram",
        "salary_range": "₹4.8 – ₹9.5 LPA",
        "core_skills": ["sql", "python", "excel", "power bi", "tableau", "pandas", "data analysis", "statistics", "dashboard"],
        "upskill_tip": "Create an end-to-end SQL + Power BI project solving a concrete business retention or revenue question."
    },
    {
        "role_title": "Frontend / Full-Stack Web Developer",
        "domain": "tech_engineering",
        "company_type": "SaaS, Agencies & Tech Startups",
        "location_india": "Bengaluru / Mumbai / Noida / Remote",
        "salary_range": "₹4.5 – ₹10.0 LPA",
        "core_skills": ["html", "css", "javascript", "react", "typescript", "tailwind", "node.js", "rest api", "git"],
        "upskill_tip": "Ship a responsive web app using React/TypeScript integrated with a real backend API."
    },
    {
        "role_title": "AI / Machine Learning Engineer (Junior)",
        "domain": "tech_engineering",
        "company_type": "AI Product Teams & Applied Research",
        "location_india": "Bengaluru / Hyderabad / Chennai / Remote",
        "salary_range": "₹7.0 – ₹15.0 LPA",
        "core_skills": ["python", "machine learning", "deep learning", "nlp", "llm", "scikit-learn", "pytorch", "tensorflow", "pandas"],
        "upskill_tip": "Build and evaluate a practical ML/NLP pipeline with clear error analysis and reproducible code."
    },
    {
        "role_title": "Cloud & DevOps / Backend Engineer",
        "domain": "tech_engineering",
        "company_type": "Cloud Infrastructure & Enterprise Tech",
        "location_india": "Bengaluru / Hyderabad / Pune",
        "salary_range": "₹6.0 – ₹13.0 LPA",
        "core_skills": ["linux", "docker", "aws", "kubernetes", "ci/cd", "python", "sql", "microservices", "networking"],
        "upskill_tip": "Containerize a backend service with Docker and set up an automated CI/CD deployment pipeline."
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


def detect_candidate_domains(lower_text):
    scores = {
        "commerce_finance": 0,
        "mba_business": 0,
        "tech_engineering": 0
    }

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
    tech_terms = [
        "b.tech", "btech", "m.tech", "mtech", "bca", "mca", "computer science", "information technology",
        "software", "developer", "programming", "python", "java", "c++", "javascript", "react",
        "html", "css", "sql", "machine learning", "data science", "docker", "kubernetes", "aws", "github"
    ]

    for term in commerce_terms:
        if term in lower_text:
            scores["commerce_finance"] += 2
    for term in mba_terms:
        if term in lower_text:
            scores["mba_business"] += 2
    for term in tech_terms:
        if term in lower_text:
            scores["tech_engineering"] += 2

    sorted_domains = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    primary = sorted_domains[0][0] if sorted_domains[0][1] > 0 else "mba_business"
    secondary = sorted_domains[1][0] if sorted_domains[1][1] > 0 else None
    return primary, secondary


def fallback_local_analysis(resume_text, preferred_location, experience_level):
    lower_text = (resume_text or "").lower()
    primary_domain, secondary_domain = detect_candidate_domains(lower_text)

    found_skills = set()
    for tag in ["MBA", "PGDM", "BBA", "B.Com", "M.Com", "Accounting", "Finance", "Marketing", "Operations", "HR", "Sales", "Excel", "Tally", "GST", "Python", "SQL"]:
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
    for role in INDIAN_ROLES_CATALOG:
        if role not in prioritized_roles:
            if primary_domain != "tech_engineering" and role["domain"] == "tech_engineering":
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

        domain_bonus = 16 if role["domain"] == primary_domain else (8 if role["domain"] == secondary_domain else -12)
        skill_ratio = len(matched) / max(len(role["core_skills"]), 1)
        score = clamp_score(46 + skill_ratio * 42 + domain_bonus)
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
            "matched_skills": matched[:5] if matched else ["Domain Alignment", "Core Readiness"],
            "missing_skills": missing[:4],
            "upskill_tip": role["upskill_tip"]
        })

    if not found_skills:
        found_skills = {"Communication", "Analytical Thinking", "MS Office", "Teamwork"}

    scored_jobs.sort(key=lambda x: x["match_percentage"], reverse=True)

    domain_label_map = {
        "commerce_finance": "Commerce, Accounting & Finance",
        "mba_business": "Business Management, Strategy & Operations",
        "tech_engineering": "Technology, Software & Data"
    }

    return {
        "candidate_summary": (
            f"Resume evaluated for {experience_level} roles in {preferred_location}, showing strongest alignment "
            f"with {domain_label_map.get(primary_domain, 'Business & Operations')} in India."
        ),
        "detected_skills": sorted(list(found_skills))[:14],
        "jobs": scored_jobs[:7]
    }


def analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level):
    if not client:
        return fallback_local_analysis(resume_text, preferred_location, experience_level)

    prompt = f"""
You are JobMatchAI, an expert Indian career & hiring advisor.
Carefully read the resume below and identify the candidate's ACTUAL degree, domain, and skills (for example: MBA / PGDM / BBA / B.Com / M.Com / Finance / HR / Marketing / Operations / Sales vs. B.Tech / CS / IT / Data / Design).

CRITICAL RULE:
- NEVER recommend Software Engineering, Python coding, or tech developer roles to an MBA, B.Com, M.Com, HR, Marketing, or non-technical resume unless the resume explicitly highlights technical/programming skills and career intent.
- Every single one of the 6 to 7 recommended job roles MUST genuinely fit the candidate's actual qualification, skills, and career track in India.
- Tailoring for:
  * Preferred Hub in India: {preferred_location}
  * Experience Tier: {experience_level}

Return STRICT JSON ONLY (no markdown code blocks) in this exact format:
{{
  "candidate_summary": "2-sentence accurate summary of this specific candidate's background, degree/domain, and strengths",
  "detected_skills": ["Actual Skill 1", "Actual Skill 2", "... up to 12 skills from the resume"],
  "jobs": [
    {{
      "role_title": "Relevant Indian Job Title for THIS candidate's domain",
      "company_type": "Relevant Indian sector (e.g., FMCG, Banking & FinTech, CA/Advisory, Consulting, Retail, etc.)",
      "location_india": "Relevant Indian cities/hubs",
      "salary_range": "Realistic Indian CTC in ₹ LPA",
      "match_percentage": 82,
      "matched_skills": ["Skill from resume 1", "Skill from resume 2"],
      "missing_skills": ["Specific skill/tool for this exact role 1", "Specific skill/tool 2"],
      "upskill_tip": "1 practical step specific to this exact job role"
    }}
  ]
}}

Include 6 to 7 distinct Indian job roles ordered highest match_percentage to lowest, and ensure at least 2–3 roles have match_percentage below 70% with realistic missing_skills for that role.
"""

    contents = [prompt]
    if resume_text and len(resume_text) > 50:
        contents.append(f"RESUME CONTENT:\n{resume_text[:14000]}")
    elif filename.endswith(".pdf") and raw_bytes:
        contents.append(types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"))
    else:
        return fallback_local_analysis(resume_text or "General candidate resume", preferred_location, experience_level)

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

    return fallback_local_analysis(resume_text, preferred_location, experience_level)


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/api/analyze", methods=["POST"])
def analyze():
    preferred_location = request.form.get("location", "Pan-India (All Hubs)")
    experience_level = request.form.get("experience", "Fresher / Student (0–1 Yr)")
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

    cache_basis = f"{resume_text[:4000]}|{len(raw_bytes)}|{preferred_location}|{experience_level}"
    cache_key = hashlib.sha256(cache_basis.encode("utf-8", errors="ignore")).hexdigest()

    if cache_key in ANALYSIS_CACHE:
        return jsonify(ANALYSIS_CACHE[cache_key])

    result = analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level)

    if len(ANALYSIS_CACHE) > 250:
        ANALYSIS_CACHE.clear()
    ANALYSIS_CACHE[cache_key] = result

    return jsonify(result)


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
