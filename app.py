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

# In-memory cache so repeated demo clicks or identical resumes cost 0 API calls
ANALYSIS_CACHE = {}

INDIAN_ROLES_DB = [
    {
        "role_title": "Software Development Engineer (SDE-1)",
        "company_type": "Product Startups & Tech Giants",
        "location_india": "Bengaluru / Hyderabad / Remote",
        "salary_range": "₹6.0 – ₹14.0 LPA",
        "core_skills": ["python", "java", "c++", "javascript", "data structures", "algorithms", "git", "sql", "rest api", "react", "node.js"],
        "upskill_tip": "Build 1 full-stack CRUD app with authentication and deploy it on GitHub + Render."
    },
    {
        "role_title": "Data Analyst / Business Intelligence Associate",
        "company_type": "IT Consulting & FinTech",
        "location_india": "Pune / Gurugram / Bengaluru",
        "salary_range": "₹4.5 – ₹9.5 LPA",
        "core_skills": ["python", "sql", "excel", "power bi", "tableau", "pandas", "data analysis", "statistics", "matplotlib"],
        "upskill_tip": "Create an interactive Power BI or SQL dashboard using a public Indian dataset (e.g., UPI or IPL data)."
    },
    {
        "role_title": "AI / Machine Learning Engineer (Junior)",
        "company_type": "AI Labs & SaaS Companies",
        "location_india": "Bengaluru / Chennai / Remote",
        "salary_range": "₹7.0 – ₹15.0 LPA",
        "core_skills": ["python", "machine learning", "deep learning", "tensorflow", "pytorch", "scikit-learn", "nlp", "llm", "pandas", "numpy"],
        "upskill_tip": "Fine-tune or deploy an end-to-end ML/LLM mini-project with clear accuracy metrics on GitHub."
    },
    {
        "role_title": "Frontend Web Developer (React / UI)",
        "company_type": "Digital Agencies & SaaS",
        "location_india": "Mumbai / Noida / Remote",
        "salary_range": "₹4.0 – ₹9.0 LPA",
        "core_skills": ["html", "css", "javascript", "react", "tailwind", "typescript", "responsive design", "figma", "git", "api"],
        "upskill_tip": "Add TypeScript and responsive Tailwind CSS projects with live deployment links to your portfolio."
    },
    {
        "role_title": "Backend & Cloud Developer",
        "company_type": "Enterprise & FinTech",
        "location_india": "Hyderabad / Bengaluru / Pune",
        "salary_range": "₹5.5 – ₹12.0 LPA",
        "core_skills": ["python", "node.js", "java", "sql", "mongodb", "docker", "aws", "linux", "rest api", "flask", "fastapi"],
        "upskill_tip": "Containerize a REST API using Docker and practice PostgreSQL query optimization."
    },
    {
        "role_title": "Associate Product & Operations Analyst",
        "company_type": "E-Commerce & EdTech",
        "location_india": "Delhi NCR / Bengaluru / Mumbai",
        "salary_range": "₹5.0 – ₹10.0 LPA",
        "core_skills": ["excel", "sql", "communication", "problem solving", "project management", "analytics", "market research", "figma"],
        "upskill_tip": "Write a 2-page product teardown of an Indian app (Swiggy, Zerodha, or Zepto) with SQL metrics."
    },
    {
        "role_title": "Cybersecurity & Network Associate",
        "company_type": "IT Services (TCS, Infosys, Wipro) & Banks",
        "location_india": "Chennai / Pune / Kolkata / NCR",
        "salary_range": "₹4.0 – ₹8.5 LPA",
        "core_skills": ["linux", "networking", "python", "cybersecurity", "tcp/ip", "wireshark", "cloud", "bash", "security"],
        "upskill_tip": "Complete TryHackMe Pre-Security labs and highlight Linux + TCP/IP troubleshooting on your resume."
    }
]


def extract_text_from_file(file_storage):
    filename = (file_storage.filename or "").lower()
    raw_bytes = file_storage.read()
    text = ""

    if filename.endswith(".pdf"):
        reader = PyPDF2.PdfReader(io.BytesIO(raw_bytes))
        pages = [page.extract_text() or "" for page in reader.pages]
        text = "\n".join(pages).strip()
    elif filename.endswith(".docx"):
        doc = docx.Document(io.BytesIO(raw_bytes))
        text = "\n".join([p.text for p in doc.paragraphs]).strip()
    else:
        text = raw_bytes.decode("utf-8", errors="ignore").strip()

    return text, raw_bytes, filename


def fallback_local_analysis(resume_text, preferred_location, experience_level):
    """Zero-cost deterministic fallback if API key is missing or rate-limited during heavy lab bursts."""
    lower_text = resume_text.lower()
    found_skills = set()
    all_keywords = set(k for role in INDIAN_ROLES_DB for k in role["core_skills"])
    for kw in all_keywords:
        if re.search(r"\b" + re.escape(kw) + r"\b", lower_text):
            found_skills.add(kw.title())

    if not found_skills:
        found_skills = {"Communication", "Problem Solving", "MS Office", "Teamwork"}

    jobs = []
    for role in INDIAN_ROLES_DB:
        matched = [s.title() for s in role["core_skills"] if re.search(r"\b" + re.escape(s) + r"\b", lower_text)]
        missing = [s.title() for s in role["core_skills"] if not re.search(r"\b" + re.escape(s) + r"\b", lower_text)]
        ratio = len(matched) / max(len(role["core_skills"]), 1)
        score = min(94, max(42, int(38 + ratio * 65)))

        loc = role["location_india"]
        if preferred_location and preferred_location != "Pan-India (All Hubs)":
            loc = f"{preferred_location} / Hybrid"

        jobs.append({
            "role_title": role["role_title"],
            "company_type": role["company_type"],
            "location_india": loc,
            "salary_range": role["salary_range"],
            "match_percentage": score,
            "matched_skills": matched[:5] if matched else ["Analytical Thinking", "Adaptability"],
            "missing_skills": missing[:5],
            "upskill_tip": role["upskill_tip"]
        })

    jobs.sort(key=lambda x: x["match_percentage"], reverse=True)
    return {
        "candidate_summary": f"Candidate profile evaluated for {experience_level} roles across {preferred_location}. Strong foundation detected with clear growth pathways in Indian tech & business hubs.",
        "detected_skills": sorted(list(found_skills))[:14],
        "jobs": jobs[:7]
    }


def analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level):
    if not client:
        return fallback_local_analysis(resume_text, preferred_location, experience_level)

    prompt = f"""
You are JobMatchAI, an expert Indian recruitment and career matching engine.
Analyze the attached/provided resume for a candidate targeting:
- Preferred Location in India: {preferred_location}
- Experience Tier: {experience_level}

Return STRICT JSON ONLY (no markdown fences) matching this exact schema:
{{
  "candidate_summary": "2-sentence professional summary of the candidate's strengths and background",
  "detected_skills": ["Skill 1", "Skill 2", "... up to 12 skills"],
  "jobs": [
    {{
      "role_title": "Exact Job Title in India",
      "company_type": "e.g., Indian IT Services / Product Startup / FinTech",
      "location_india": "Relevant Indian cities (e.g., Bengaluru, Hyderabad, Pune, Delhi NCR, Mumbai, Remote)",
      "salary_range": "Realistic Indian CTC in ₹ LPA (e.g., ₹5.5 – ₹11.0 LPA)",
      "match_percentage": 78,
      "matched_skills": ["Skill A", "Skill B", "Skill C"],
      "missing_skills": ["Missing Skill 1", "Missing Skill 2", "Missing Skill 3"],
      "upskill_tip": "1 actionable step or project to boost match score above 80%"
    }}
  ]
}}

Rules:
1. Provide 6 to 7 realistic Indian job roles ordered from highest match_percentage to lowest.
2. Make sure at least 2-3 roles have realistic match_percentage below 70% (e.g., 52% to 68%) with specific missing_skills so the user sees actionable skill-gap recommendations.
3. Tailor salaries and hubs strictly to the Indian job market.
"""

    contents = [prompt]
    if resume_text and len(resume_text) > 60:
        contents.append(f"RESUME TEXT:\n{resume_text[:14000]}")
    elif filename.endswith(".pdf") and raw_bytes:
        # Handles scanned/image PDFs natively via Gemini multimodal input
        contents.append(types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"))
    else:
        return fallback_local_analysis(resume_text or "General student resume", preferred_location, experience_level)

    # Try free-tier Flash-Lite first (highest free RPM/RPD), fallback to Flash, then local engine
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
            data = json.loads(response.text)
            if "jobs" in data and len(data["jobs"]) >= 1:
                data["jobs"] = sorted(data["jobs"], key=lambda x: x.get("match_percentage", 0), reverse=True)[:7]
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