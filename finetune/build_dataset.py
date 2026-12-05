"""build_dataset.py - builds the instruction dataset used for LoRA fine-tuning.

Every context is a real chunk of a knowledge-base document (same chunking as the RAG pipeline), found by an
anchor string, and every answer was written from that chunk. The facts asked here are different from the facts in
data/eval_questions.json, which is kept as the held-out test set.
Run:  .\\.venv\\Scripts\\python.exe finetune\\build_dataset.py
"""
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import llm  # noqa: E402
import rag  # noqa: E402

OUT = Path(__file__).parent / "data"
HB, HEALTH, SCH = "christ_student_handbook_2026.pdf", "christ_health_centre.txt", "christ_scholarship_fellowship_cell.txt"
PAY, ESP, CERT = "christ_online_payment.txt", "christ_e_services_payment.txt", "christ_alumni_certificate_request.txt"
ADM, HOST, SES = "christ_admission_ug_pg_2027.txt", "christ_hostel_main_campus.txt", "christ_student_engagement_services.txt"
INTL, PHD, MBA = "christ_international_students.txt", "christ_admission_phd.txt", "christ_admission_mba_2027.txt"
DIFF, CPCG, HOME = "christ_committee_differently_abled.txt", "christ_placements_cpcg.txt", "christ_admission_home.txt"
LIFE = "christ_campus_life.txt"

# (source file, anchor text inside the chunk, [question phrasings], answer)
FACTS = [
    (HB, "Established in 2022, Bangalore Yeshwanthpur", ["When was the Bangalore Yeshwanthpur Campus established?", "In which year did the Yeshwanthpur campus start?"], "The Bangalore Yeshwanthpur Campus was established in 2022."),
    (HB, "Nagasandra", ["How far is the Nagasandra Metro Station from the Yeshwanthpur Campus?"], "The Nagasandra Metro Station is 2 km from the Yeshwanthpur Campus."),
    (HB, "Established in 2010", ["When was the Nodal Office at Thiruvananthapuram established?"], "The Nodal Office at Thiruvananthapuram, Kerala, was established in 2010."),
    (HB, "Sunday 10:00 am", ["What are the library timings on Sunday?", "When is the library open on Sundays?"], "On Sunday the libraries are open from 10:00 am to 6:00 pm."),
    (HB, "Braille Books", ["How many Braille books does the library collection have?"], "The library collection has 22 Braille books."),
    (HB, "Photocopy & Scanning", ["What are the library photocopy and scanning hours?"], "Photocopy and scanning are available from 9:30 am to 6:30 pm."),
    (HB, "Maximum 60 pages", ["How many pages of a book can I photocopy in the library?"], "A maximum of 60 pages per book. Copying a full book is not permitted."),
    (HB, "Symposium Halls", ["How long can a symposium hall be booked in the library?"], "A symposium hall can be booked for a maximum of 1 hour per booking, reserved at the circulation desk."),
    (HB, "ID cards are non-transferable", ["Do I need my ID card for library transactions?"], "Yes. An ID card is a must for all library transactions, and ID cards are non-transferable."),
    (HB, "pass/fail course without credits", ["Do bridge courses carry credits?", "How are bridge courses graded?"], "Bridge courses are pass/fail courses without credits. They appear in the transcript but are not included in the CGPA."),
    (HB, "1 credit = 15 hours", ["How many classroom hours make one theory credit in undergraduate programmes?"], "In undergraduate theory courses, 1 credit equals 15 hours of classroom teaching per semester."),
    (HB, "CIA 1 & CIA 3", ["Who conducts CIA 1 and CIA 3?"], "CIA 1 and CIA 3 are conducted by the respective faculty through assignments and other assessment methods."),
    (HB, "converted to 70 marks", ["In the 70:30 pattern, how is CIA converted?"], "In the 70:30 pattern, CIA is assessed out of 90 marks and converted to 70 marks, including 5 attendance marks."),
    (HB, "student KP login", ["How do students apply for re-evaluation or re-totalling?", "Where do I apply for revaluation?"], "Students apply for re-evaluation or re-totalling through the student KP login within the prescribed date."),
    (HB, "Photocopy of answer scripts shall not be provided", ["Can I get a photocopy of my answer script?"], "No, a photocopy of the answer script is not provided. The Controller of Examinations may allow a student to view it in their presence after payment of the prescribed fees."),
    (HB, "re-totalling, the re-calculated marks will be final", ["Are the marks after re-totalling final?"], "Yes. In the case of re-totalling, the re-calculated marks are final."),
    (HB, "up to 3 trimesters", ["When can MBA students take supplementary exams after failing up to 3 trimesters?"], "MBA students failing in up to 3 trimesters can take the supplementary examinations in the subsequent semesters."),
    (HB, "Minimum pass mark for the CIA", ["What is the minimum CIA pass mark for studio courses with a 50% requirement?"], "The minimum pass mark for the CIA of such a course is 50%."),
    (HEALTH, "138 units", ["How many units of blood were collected at the 2019 blood donation camp?"], "A total of 138 units of blood were donated at the camp."),
    (HEALTH, "December 3rd", ["Which event marks the International Day of Persons with Disabilities?", "What is Apurva?"], "Apurva is hosted every December to commemorate the International Day of Persons with Disabilities on December 3rd."),
    (HEALTH, "Basic Health Screening and risk-check", ["What health screening is offered to security personnel?"], "Basic health screening and a risk check for lifestyle diseases such as diabetes and hypertension are conducted every year for all security personnel."),
    (SCH, "scholarship.support@christuniversity.in", ["Whom can I write to for scholarship support?", "What is the Scholarship Support Cell email?"], "You can write to the Scholarship Support Cell at scholarship.support@christuniversity.in."),
    (SCH, "to their Head of Department", ["To whom do I submit a scholarship application?"], "Submit the application in the prescribed format to your Head of Department, who forwards it to the Dean of the School."),
    (SCH, "Chief Finance Officer", ["Who gives final approval for a scholarship?"], "The Scholarship/Free Ship Award Committee's recommendations are sent to the Chief Finance Officer for final approval."),
    (SCH, "final-year or final-semester", ["Which students are scholarships typically awarded to?"], "Scholarships are typically awarded to final-year or final-semester undergraduate and postgraduate students based on cumulative academic performance."),
    (SCH, "National Scholarship Portal", ["Does the scholarship cell handle National Scholarship Portal applications?"], "Yes. The Cell oversees applications submitted through government platforms such as the National Scholarship Portal and State Scholarship Portals."),
    (ESP, "no cancellation option", ["Can I cancel an online payment after it is made?"], "No. There is no cancellation option once the payment has been made."),
    (ESP, "dont make any attempt to pay again", ["My account was debited but I got no response. Should I pay again?"], "No, do not attempt to pay again. Check with your bank or card company and keep the transaction reference."),
    (PAY, "support@christuniversity.in", ["Whom do I contact for payment portal issues?"], "For payment or portal issues, write to support@christuniversity.in."),
    (PAY, "WES / Courier", ["How long do Rank or No Backlog certificates take?"], "Rank, No Backlog and CGPA Conversion certificates take 5–7 working days."),
    (PAY, "requires a separate payment", ["Can one payment cover two certificate types?"], "No. Each certificate type requires a separate payment and application."),
    (CERT, "certificate.request@christuniversity.in", ["Where should alumni email certificate requests?"], "Send the request by email to certificate.request@christuniversity.in with the payment acknowledgement and the name of the certificate."),
    (CERT, "7 working days", ["How long does domestic postage of a certificate take?"], "Domestic postage may take 7 working days, not counting postal service delays."),
    (CERT, "passing out degree certificate", ["What proof is needed for any alumni certificate application?"], "A scanned copy of your passing-out degree certificate must be emailed as proof."),
    (ADM, "cannot be changed after registration", ["Can I change my registered email after registration for admission?", "Is the registered mobile number editable?"], "No. The registered email address and mobile number cannot be changed after registration."),
    (ADM, "no limit on the number of applications", ["Is there a limit on how many applications I can submit?"], "There is no limit, provided you meet the eligibility criteria."),
    (ADM, "Admit cards will be available", ["When are admit cards available?"], "Admit cards are available 2–3 days before the selection process."),
    (ADM, "rescheduling will not be entertained", ["Can the entrance test be rescheduled?"], "No. Requests for rescheduling are not entertained under any circumstances."),
    (ADM, "at least one parent", ["Can I complete admission without my parents?"], "No. Admission cannot be processed without the student and at least one parent being physically present."),
    (ADM, "passport-size photos", ["What photos should I carry for admission?"], "Carry two recent passport-size photos with a white background, taken within the last six months."),
    (ADM, "15 October 2026", ["From when are NRI application forms for 2027 available?"], "NRI / International application forms for 2027 are available online from 15 October 2026."),
    (HOST, "first-come-first-serve", ["On what basis is student accommodation offered?"], "Accommodation is offered on a first-come-first-serve basis, after admission to a programme is confirmed."),
    (HOST, "for one year only", ["For how long is hostel admission valid?", "Is hostel admission automatically renewed?"], "Hostel admission is for one year only. Readmission depends on performance, discipline and participation in activities."),
    (SES, "Darpan", ["Which talent events does the Student Welfare Office organise?"], "The Student Welfare Office organises events such as Darpan, Blossoms and Inbloom."),
    (SES, "student-run initiative dedicated to enhancing academic", ["What is CAPS?"], "CAPS, the Centre for Academic and Professional Support, is a student-run initiative offering peer training, communication labs, psychometric assessments and workshops."),
    (SES, "consultancy arm", ["What is CHRIST Consulting?"], "CHRIST Consulting is the university's consultancy arm, providing professional solutions and services to various sectors."),
    (SES, "National Cadet Corps", ["Is the NCC open to female students?"], "Yes. The NCC is open to both male and female students."),
    (INTL, "520+", ["How many international students does the university report?"], "The university reports more than 520 international students."),
    (INTL, "125+", ["How many MoUs does the Office of International Affairs report?"], "More than 125 MoUs."),
    (PHD, "1,00,000", ["What is the annual contingency allowance in the joint PhD track?"], "The annual contingency allowance is ₹1,00,000."),
    (PHD, "29 November 2026", ["What is the application deadline for the Industry - Academia PhD track?"], "The application deadline is 29 November 2026."),
    (MBA, "January 2027", ["What is the last date to apply for MBA 2027 Session I?"], "The last date to apply is in January 2027."),
    (MBA, "Saturdays and Sundays", ["When are executive MBA classes held?"], "Executive MBA classes are held on Saturdays and Sundays."),
    (DIFF, "15th December 2017", ["Why was the Internal Committee for Differently Abled formed?"], "It was formed following the Supreme Court order of 15 December 2017 and UGC's request, to address the needs of differently-abled persons and keep the campus barrier-free."),
    (CPCG, "Leadership training for student representatives", ["What are some functions of the placement centre?"], "Its functions include identifying professional training needs, leadership training for student representatives, networking with companies and preparing students for campus recruitment."),
    (HOME, "STEP-BY-STEP", ["What is the first step to apply online?"], "The first step is to register with your email ID, then log in to the admission portal and fill the application form."),
    (LIFE, "Strict professional confidentiality", ["Are conversations with wellbeing specialists confidential?"], "Yes. Strict professional confidentiality is maintained between students and wellbeing specialists."),
]

# Questions whose answer is not in the supplied context: the model must reply with the fixed sentence.
UNANSWERABLE = [
    "What is the hostel fee per year?", "What is the tuition fee for BCom?", "Who is the current Vice Chancellor's driver?",
    "What is the bus timetable to the Kengeri campus?", "How much does a canteen lunch cost?", "What is the weather in Bengaluru today?",
    "Who won the cricket World Cup in 2011?", "How do I cook pasta?", "What is the Wi-Fi password in the library?",
    "What is the salary of an assistant professor?", "When will the MBA results for 2029 be declared?", "What is the price of Bitcoin?",
    "Can you write my assignment for me?", "What is the parking fee for two-wheelers?", "Which phone should I buy?",
    "What is the cut-off mark for BA Psychology?", "How many students failed last semester?", "What is the gym membership fee?",
]


def all_chunks():
    chunks = {}
    for path in sorted(rag.KNOWLEDGE_DIR.glob("*")):
        if path.suffix.lower() in rag.SUPPORTED:
            chunks[path.name] = [c for _, text in rag.extract_pages(path) for c in rag.chunk_text(text)]
    return chunks


def squash(text):
    return re.sub(r"\s+", " ", text).lower()


def main():
    random.seed(42)
    chunks = all_chunks()
    pool = [(source, c) for source, items in chunks.items() for c in items]
    examples, missing = [], []
    for index, (source, anchor, questions, answer) in enumerate(FACTS):
        gold = next((c for c in chunks[source] if squash(anchor) in squash(c)), None)
        if gold is None:
            missing.append((source, anchor))
            continue
        for question in questions:
            distractor = random.choice([(s, c) for s, c in pool if s != source])
            context = [{"source": source, "text": gold}, {"source": distractor[0], "text": distractor[1]}]
            random.shuffle(context)
            examples.append({"fact": index, "type": "answer", "question": question, "chunks": context, "answer": answer})
    for index, question in enumerate(UNANSWERABLE):
        context = [{"source": s, "text": c} for s, c in random.sample(pool, 2)]
        examples.append({"fact": 1000 + index, "type": "refusal", "question": question, "chunks": context,
                         "answer": llm.NOT_FOUND_MESSAGE})
    if missing:
        raise SystemExit(f"Anchors not found: {missing}")

    # validation facts are whole facts, so a rephrasing never sits on both sides of the split
    groups = sorted({e["fact"] for e in examples})
    validation_facts = set(random.sample([g for g in groups if g < 1000], 6) + random.sample([g for g in groups if g >= 1000], 2))
    train = [e for e in examples if e["fact"] not in validation_facts]
    validation = [e for e in examples if e["fact"] in validation_facts]
    random.shuffle(train)
    OUT.mkdir(exist_ok=True)
    for name, rows in (("train", train), ("validation", validation)):
        (OUT / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    held_out = {q["question"].lower() for q in json.loads((ROOT / "data" / "eval_questions.json").read_text(encoding="utf-8"))}
    assert not held_out & {e["question"].lower() for e in examples}, "a held-out question leaked into training"
    print(f"train {len(train)}  validation {len(validation)}  "
          f"(refusals in train: {sum(e['type'] == 'refusal' for e in train)})")


if __name__ == "__main__":
    main()
