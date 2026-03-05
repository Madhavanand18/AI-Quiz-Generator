# app.py

import streamlit as st
import pdfplumber
from groq import Groq
from dotenv import load_dotenv
import os
import json
import re

# ---------- Config ----------
st.set_page_config(page_title="AI Quiz Generator", page_icon="🧠", layout="centered")

# ---------- Styling (clean Google-like) ----------
st.markdown(
    """
    <style>
    /* Page */
    .stApp { background-color: #f3f4f6; color: #202124; font-family: 'Segoe UI', Tahoma, Arial, sans-serif; }
    /* Card */
    .card { max-width:900px; margin:28px auto; background:#fff; padding:28px; border-radius:12px; box-shadow:0 1px 6px rgba(60,64,67,0.08); }
    /* Title */
    .title { font-size:32px; font-weight:600; color:#202124; margin-bottom:6px; }
    .subtitle { font-size:14px; color:#5f6368; margin-bottom:18px; }
    /* Uploader width */
    .uploader { margin-top:8px; margin-bottom:14px; }
    .stFileUploader > div { max-width:720px; }
    /* Question */
    .question { font-size:20px; font-weight:600; color:#202124; margin-bottom:8px; }
    .question-text { font-size:16px; color:#3c4043; margin-bottom:12px; }
    /* Options */
    .option-label { background:#f8fafc; padding:10px 12px; border-radius:8px; border:1px solid #e6e6e6; margin:8px 0; font-size:15px; }
    /* Buttons */
    .stButton>button { background-color:#1a73e8; color:white; border-radius:6px; height:42px; font-size:15px; border:none; }
    .stButton>button:hover { background-color:#1669c1; }
    /* Progress */
    .stProgress > div > div > div > div { background-color:#1a73e8; }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------- API client ----------
load_dotenv()
GROQ_KEY = os.getenv("GROQ_API_KEY") or os.getenv("GROQ_API") or os.getenv("API_KEY")
if not GROQ_KEY:
    st.warning("No GROQ_API_KEY found in .env. Add GROQ_API_KEY=your_key and restart.")
client = Groq(api_key=GROQ_KEY) if GROQ_KEY else None

# ---------- Helpers ----------
def safe_parse_json(text: str):
    """Try to parse JSON; if fails, attempt to extract the first JSON array substring."""
    try:
        return json.loads(text)
    except Exception:
        # find first [ and last ]
        start = text.find('[')
        end = text.rfind(']')
        if start != -1 and end != -1 and end > start:
            sub = text[start:end+1]
            try:
                return json.loads(sub)
            except Exception:
                pass
    return None

def call_ai_generate_questions(study_text: str, model: str = "llama-3.1-8b-instant"):
    prompt = f"""
Create 5 multiple choice questions from the study material.

Return ONLY valid JSON in this format (array of 5 objects):

[
  {{
    "question": "Question text",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "answer_index": 0
  }}
]

Rules:
- Exactly 5 questions
- answer_index must be 0,1,2 or 3
- No explanations, no extra text, no markdown
- Output JSON only

Study Material:
{study_text[:12000]}
"""
    if not client:
        raise RuntimeError("Groq client not configured (GROQ_API_KEY missing).")
    # call the groq chat completion - capture exceptions and bubble up
    resp = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=1100,
    )
    # robust access of the response content
    try:
        raw = resp.choices[0].message.content
    except Exception:
        # safe string fallback
        raw = str(resp)
    return raw

# ---------- Layout: Header ----------
st.markdown('<div class="title">AI Quiz Generator</div>', unsafe_allow_html=True)
st.markdown('<div class="subtitle">Upload a study PDF. The app generates a 5-question multiple-choice quiz you can take in-app.</div>', unsafe_allow_html=True)

# ---------- File uploader ----------
st.markdown('<div class="uploader">', unsafe_allow_html=True)
uploaded_file = st.file_uploader("Upload PDF", type=["pdf"])

# ---------- Process upload ----------
if uploaded_file is not None:
    # Reset session if user uploaded new file (keeps behavior predictable)
    if st.session_state.get("_uploaded_name") != getattr(uploaded_file, "name", None):
        # clear previous quiz if any
        for k in ["quiz", "q_index", "score", "user_answers"]:
            if k in st.session_state:
                del st.session_state[k]
        st.session_state["_uploaded_name"] = getattr(uploaded_file, "name", None)

    # extract text
    try:
        with pdfplumber.open(uploaded_file) as pdf:
            pages = []
            for p in pdf.pages:
                t = p.extract_text()
                if t:
                    pages.append(t)
            text = "\n\n".join(pages).strip()
    except Exception as e:
        st.error("Could not read PDF. If your PDF is scanned images, use a text PDF or OCR it first.")
        st.markdown('</div>', unsafe_allow_html=True)
        st.stop()

    if not text:
        st.error("No selectable text found in this PDF. Try a different PDF or OCR the file.")
        st.markdown('</div>', unsafe_allow_html=True)
        st.stop()

    st.success("PDF processed successfully.")
    # show a concise preview
    preview = text[:900] + ("..." if len(text) > 900 else "")
    st.write(preview)
    st.markdown('<div style="font-size:13px;color:#70757a;margin-top:8px">Preview shown above • full content used for quiz generation</div>', unsafe_allow_html=True)

    # Generate button
    if st.button("Generate Quiz"):
        with st.spinner("Generating quiz from study material..."):
            try:
                raw = call_ai_generate_questions(text)
                quiz_data = safe_parse_json(raw)
                if not quiz_data:
                    # attempt a light cleanup: remove ```, stray backticks, and extract JSON-like substring
                    cleaned = re.sub(r"```json|```", "", raw, flags=re.IGNORECASE).strip()
                    quiz_data = safe_parse_json(cleaned)
                if not quiz_data or not isinstance(quiz_data, list) or len(quiz_data) < 1:
                    st.error("AI did not return valid JSON. Raw AI output shown below for debugging.")
                    st.code(raw[:2000] + ("\n\n... (truncated)" if len(raw) > 2000 else ""))
                else:
                    # enforce exactly 5 by trimming or padding (if shorter)
                    if len(quiz_data) > 5:
                        quiz_data = quiz_data[:5]
                    st.session_state.quiz = quiz_data
                    st.session_state.q_index = 0
                    st.session_state.score = 0
                    st.success("Quiz ready. Start answering below.")
            except Exception as e:
                st.error("AI request failed: " + str(e))

st.markdown('</div>', unsafe_allow_html=True)

# ---------- Quiz engine: one question at a time ----------
if "quiz" in st.session_state:
    quiz = st.session_state.quiz
    total = len(quiz)
    i = st.session_state.q_index

    if i < total:
        q = quiz[i]
        # question header and text
        st.markdown(f'<div class="question">Question {i+1} of {total}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="question-text">{q.get("question","(no question)")}</div>', unsafe_allow_html=True)

        # radio (default ensure there is at least one option)
        options = q.get("options", []) or []
        if len(options) < 2:
            st.error("Invalid question options. Skipping.")
            st.session_state.q_index += 1
            st.rerun()

        selected = st.radio("", options, key=f"q_{i}")

        # spacing
        st.write("")
        # Next button centered via columns
        c1, c2, c3 = st.columns([1,2,1])
        with c2:
            if st.button("Next"):
                try:
                    selected_index = options.index(selected)
                except ValueError:
                    selected_index = -1
                if selected_index == q.get("answer_index"):
                    st.session_state.score += 1
                # store answer (optional)
                if "user_answers" not in st.session_state:
                    st.session_state.user_answers = []
                st.session_state.user_answers.append(selected_index)
                st.session_state.q_index += 1
                st.rerun()

        # progress visual
        prog = int((i / total) * 100)
        st.progress(prog)

    else:
        # finished
        score = st.session_state.get("score", 0)
        percent = int((score / total) * 100) if total else 0

        st.markdown('<div style="text-align:center">', unsafe_allow_html=True)
        st.success("Quiz completed")
        st.markdown(f'<h2 style="margin:6px 0;color:#202124">{score} / {total}</h2>', unsafe_allow_html=True)
        st.progress(percent)

                # ----- Pie Chart -----
        import matplotlib.pyplot as plt

        correct = score
        wrong = total - score

        fig, ax = plt.subplots()
        ax.pie(
            [correct, wrong],
            labels=["Correct", "Wrong"],
            autopct="%1.0f%%",
            startangle=90
        )
        ax.axis("equal")

        st.pyplot(fig)

        # ----- Remark -----
        if percent >= 85:
            st.success("Outstanding performance! 🌟")
        elif percent >= 70:
            st.success("Great job! Keep it up 👍")
        elif percent >= 50:
            st.warning("Good effort. You can improve 📘")
        else:
            st.error("Needs improvement. Practice more 💪")

        # friendly feedback
        if percent >= 80:
            st.markdown('<div style="font-weight:600;color:#1a73e8;margin-top:8px">Excellent — well done!</div>', unsafe_allow_html=True)
        elif percent >= 50:
            st.markdown('<div style="font-weight:600;color:#3c4043;margin-top:8px">Good — keep practicing.</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div style="font-weight:600;color:#5f6368;margin-top:8px">Keep learning — try again.</div>', unsafe_allow_html=True)

        # action buttons: restart and show answers
        c1, c2, c3 = st.columns([1,1,1])
        with c1:
            if st.button("Restart Quiz"):
                for k in ["quiz", "q_index", "score", "user_answers", "_uploaded_name"]:
                    if k in st.session_state:
                        del st.session_state[k]
                st.rerun()
        with c3:
            if st.button("Show Correct Answers"):
                st.markdown("---")
                for idx, item in enumerate(quiz):
                    correct_idx = item.get("answer_index", 0)
                    correct_text = item.get("options", [""])[correct_idx] if item.get("options") else ""
                    st.markdown(f"**Q{idx+1}**: {item.get('question','')}")
                    st.markdown(f"- **Answer:** {correct_text}")
                    st.markdown("")