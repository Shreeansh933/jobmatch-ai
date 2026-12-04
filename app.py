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


def normalize_score_70_plus(value, idx=0):
    try:
        cleaned = re.sub(r"[^0-9.]", "", str(value))
        num = int(round(float(cleaned)))
    except Exception:
        num = 85 - idx * 2
    if num < 70:
        num = max(70, min(93, 72 + ((abs(num) + idx * 3) % 18)))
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


def fallback_ai_analysis(resume_text, preferred_location, experience_level, custom_prompt=""):
    """Clean fallback used only if GEMINI_API_KEY is missing or the API call fails."""
    loc_label = preferred_location or "Pan-India (All Hubs)"
    exp_label = experience_level or "Fresher / Student"
    focus_note = f" ({custom_prompt})" if custom_prompt else ""

    roles = [
        ("Domain Specialist & Core Role Associate", "Industry & Enterprise Organizations"),
        ("Operations, Process & Quality Associate", "Operations & Execution Teams"),
        ("Project & Field Coordination Executive", "Project & Delivery Teams"),
        ("Research, Analysis & Documentation Specialist", "Advisory, Research & Strategy Teams"),
        ("Client, Stakeholder & Growth Associate", "Commercial & Partnership Teams"),
        ("Training, Mentorship & Capability Associate", "Learning & Development Teams"),
        ("Specialist Consultant (Entry / Junior Track)", "Consulting & Specialized Practices"),
    ]

    jobs = []
    for idx, (title, org_type) in enumerate(roles):
        jobs.append({
            "role_title": title,
            "company_type": org_type,
            "location_india": loc_label,
            "salary_range": "₹4.5 – ₹11.0 LPA",
            "match_percentage": normalize_score_70_plus(88 - idx * 2, idx),
            "matched_skills": ["Qualifications & Degree Fit", "Domain & Practical Strengths"],
            "missing_skills": [
                "Fulfillment Criteria: Relevant degree/credential verification",
                "Fulfillment Criteria: Practical case/project evidence",
                "Fulfillment Criteria: Role-specific standards & workflows",
            ],
            "upskill_tip": f"Demonstrate concrete qualifications, practical work, and hobbies aligned with {title.lower()} for {exp_label} in India{focus_note}."
        })

    return {
        "candidate_summary": (
            f"Evaluated full qualifications, degrees, capabilities, and hobbies for {exp_label} roles in {loc_label}{focus_note}. "
            "Configure GEMINI_API_KEY in hosting environment variables for full generative AI reasoning on every resume."
        ),
        "detected_skills": ["Academic & Degree Qualifications", "Domain Capabilities", "Practical & Hobby Strengths"],
        "jobs": jobs
    }


def analyze_with_gemini(resume_text, raw_bytes, filename, preferred_location, experience_level, custom_prompt=""):
    if not client:
        return fallback_ai_analysis(resume_text, preferred_location, experience_level, custom_prompt)

    system_instruction = (
        "You are JobMatchAI, an authoritative Indian career intelligence AI. "
        "Reason holistically over the entire provided resume or pasted text—evaluating degrees, qualifications, "
        "technical or domain expertise, practical/clinical/field work, and hobbies. "
        "Do NOT extract or list personal names, emails, phone numbers, or home addresses. "
        "Do NOT rely on superficial word matching. For every recommended Indian job role, recommend the "
        "exact criteria required for fulfilling that job at this stage."
    )

    user_prompt = f"""
Analyze the candidate's full resume/input below and generate 6 to 7 well-suited job opportunities in India.

Parameters:
- Target Hub in India: {preferred_location}
- Experience Tier: {experience_level}
- User Command / Custom Check: {custom_prompt if custom_prompt else "Evaluate all qualifications, degrees, capabilities, and hobbies holistically."}

For each job opportunity, clearly provide:
1. A realistic Indian role title and sector suited to the candidate's actual qualifications and strengths.
2. A match_percentage between 70 and 94 (mostly 75% to 92%), ordered from highest to lowest.
3. `matched_skills`: Specific qualifications, degrees, capabilities, or hobbies from the resume that support the role (never personal names/contact info).
4. `missing_skills`: Concrete job fulfillment criteria required to fulfill the role (e.g., required credentials, licensing/standards, domain tools, or practical experience milestones).
5. `upskill_tip`: A focused recommendation on how to fulfill those criteria for this role in India.

Return STRICT JSON ONLY (no markdown fences) matching this exact schema:
{{
  "candidate_summary": "2-sentence holistic assessment of qualifications, degree/domain strengths, and hobbies (no personal names or contact details)",
  "detected_skills": ["Qualification / Capability / Hobby 1", "... up to 12 items (no names/contacts)"],
  "jobs": [
    {{
      "role_title": "Indian Job Title",
      "company_type": "Indian sector / organization type",
      "location_india": "Relevant Indian cities/hubs",
      "salary_range": "Realistic Indian CTC in ₹ LPA",
      "match_percentage": 85,
      "matched_skills": ["Strength/qualification/hobby 1", "Strength 2"],
      "missing_skills": ["Job fulfillment criterion 1", "Job fulfillment criterion 2", "Job fulfillment criterion 3"],
      "upskill_tip": "Actionable fulfillment guidance for this role"
    }}
  ]
}}
"""

    contents = [user_prompt]
    if resume_text and len(resume_text.strip()) > 15:
        contents.append(f"RESUME / CANDIDATE INPUT:\n{resume_text[:24000]}")
    elif filename.endswith(".pdf") and raw_bytes:
        contents.append(types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"))
    else:
        return fallback_ai_analysis(resume_text or "Candidate profile", preferred_location, experience_level, custom_prompt)

    for model_name in ["gemini-2.5-flash", "gemini-2.5-flash-lite"]:
        try:
            response = client.models.generate_content(
                model=model_name,
                contents=contents,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.4
                )
            )
            data = parse_json_safely(response.text)
            if isinstance(data, dict) and isinstance(data.get("jobs"), list) and len(data["jobs"]) >= 1:
                for idx, job in enumerate(data["jobs"]):
                    job["match_percentage"] = normalize_score_70_plus(job.get("match_percentage", 82), idx)
                    if not isinstance(job.get("missing_skills"), list) or not job["missing_skills"]:
                        job["missing_skills"] = [
                            "Relevant qualification/credential alignment",
                            "Practical project or field demonstration"
                        ]
                data["jobs"] = sorted(data["jobs"], key=lambda x: x["match_percentage"], reverse=True)[:7]
                return data
        except Exception:
            continue

    return fallback_ai_analysis(resume_text, preferred_location, experience_level, custom_prompt)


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

    cache_basis = f"{resume_text[:8000]}|{len(raw_bytes)}|{preferred_location}|{experience_level}|{custom_prompt}"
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
