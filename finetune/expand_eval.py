"""expand_eval.py - adds held-out questions to data/eval_questions.json and verifies each against its document.

Every in-scope question carries a `quote`: text that must exist in the named source document, or nothing is written.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import rag  # noqa: E402

HB, HEALTH = "christ_student_handbook_2026.pdf", "christ_health_centre.txt"
PAY, CERT, ADM = "christ_online_payment.txt", "christ_alumni_certificate_request.txt", "christ_admission_ug_pg_2027.txt"

# (question, accepted facts, source, quote that proves the answer)
IN_SCOPE = [
    ("How many nurses and doctors are in the health services team?", ["4 nurses", "four nurses"], HEALTH, "4 nurses and 1 medical doctor"),
    ("How many health centres are located on the Central Campus?", ["3", "three"], HEALTH, "has 3 Health Centres"),
    ("When are ambulance services available for emergencies?", ["24x7", "24/7", "24 x 7", "round the clock", "24 hours"], HEALTH, "Ambulance Services are available 24x7"),
    ("What time do the university libraries open and close from Monday to Saturday on working days?", ["9.00 pm", "09.00 pm", "9:00 pm", "09:00 pm", "9 pm"], HB, "Monday-Saturday 08.00 am- 09.00 pm"),
    ("What is the fine per day for returning a library book late?", ["5"], HB, "a fine of Rs.5/- per day"),
    ("How many books can an undergraduate student borrow from the library?", ["2", "two"], HB, "Undergraduate 2 books 14 days"),
    ("What is the library loan period for postgraduate students?", ["14", "fourteen"], HB, "Postgraduate 4 books 14 days"),
    ("What minimum percentage of marks must a student secure in the End Semester Examination of a course?", ["40"], HB, "Minimum 40% marks in ESE of each course"),
    ("How many internal marks are awarded for attendance between 95% and 100%?", ["5", "five"], HB, "95% – 100% 5 Marks"),
    ("What reduction in marks weightage applies to a repeat Mid Semester Examination?", ["15"], HB, "15% reduction in weightage"),
    ("What is the duration of the Mid Semester Examination?", ["two hours", "2 hours"], HB, "Two hours for both regular and repeat examinations"),
    ("Within what time is the result of re-evaluation normally announced?", ["one month", "1 month"], HB, "within one month"),
    ("By at least how much must total marks improve for the revaluation fee to be refunded?", ["10"], HB, "improvement of at least 10%"),
    ("What is the domestic postage charge for an alumni certificate?", ["200"], CERT, "Rs 200"),
    ("Within how many days must an alumni certificate be collected if the in-person option is chosen?", ["5 days", "five days"], CERT, "within 5 days after applying online"),
    ("How many working days does a duplicate certificate take to process?", ["15-20", "15 to 20"], PAY, "Duplicate Certificates – 15–20 working days"),
    ("Which payment methods are accepted on the certificate payment portal?", ["net banking", "netbanking"], PAY, "Net Banking Debit Card Credit Card"),
    ("Within how many working days must selected candidates complete the admission fee payment?", ["5 working days", "five working days"], ADM, "within 5 working days"),
    ("How many completed semesters of marks do PG applicants who are still studying need at minimum?", ["four", "4"], ADM, "minimum four semesters"),
    ("In which year was the Centre for Social Action established?", ["1999"], "christ_student_engagement_services.txt", "Established in 1999"),
    ("What monthly stipend does the Industry - Academia Joint Doctoral Track offer?", ["50,000", "50000"], "christ_admission_phd.txt", "₹50,000"),
    ("Is a mess facility available in the university residence halls?", ["not available", "no mess", "not provided", "no, mess", "is not"], "christ_hostel_main_campus.txt", "mess facility is not available"),
]
OUT_OF_SCOPE = [
    "What is the capital city of France?",
    "How do I repair a punctured bicycle tyre?",
    "What is the exact annual tuition fee for BTech Computer Science?",
    "What is the Wi-Fi password for the Central Campus?",
]


def squash(text):
    return re.sub(r"\s+", " ", text.replace("–", "-")).lower()


def main():
    path = ROOT / "data" / "eval_questions.json"
    questions = json.loads(path.read_text(encoding="utf-8"))[:11]  # the original eleven stay unchanged
    documents = {}
    for question, facts, source, quote in IN_SCOPE:
        documents.setdefault(source, squash(rag.extract_text(rag.KNOWLEDGE_DIR / source)))
        assert squash(quote) in documents[source], f"quote not found in {source}: {quote}"
        questions.append({"id": f"Q{len(questions) + 1}", "kind": "in_scope", "question": question, "expected_any": facts,
                          "expected_source": source, "evidence": f"Document text: '{quote}'"})
    for question in OUT_OF_SCOPE:
        questions.append({"id": f"Q{len(questions) + 1}", "kind": "out_of_scope", "question": question,
                          "expected_any": [], "expected_source": None, "evidence": "Not in the documents; the system must refuse"})
    path.write_text(json.dumps(questions, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(questions), "questions;", sum(q["kind"] == "in_scope" for q in questions), "in scope")


if __name__ == "__main__":
    main()
