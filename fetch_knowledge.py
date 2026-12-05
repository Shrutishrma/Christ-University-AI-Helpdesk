"""fetch_knowledge.py - builds the knowledge base from OFFICIAL public pages/PDFs of christuniversity.in.

Run once (needs internet; SSL verification stays on):  .\\.venv\\Scripts\\python.exe fetch_knowledge.py
 * HTML pages -> cleaned text files  (first line records the source URL and fetch date)
 * 'view-pdf' pages -> the real PDF is downloaded unchanged
Existing files are overwritten, so re-running refreshes the data.
"""
import re
import urllib.request
from collections import Counter
from datetime import date
from html.parser import HTMLParser
from pathlib import Path

SITE = "https://christuniversity.in"
OUT_DIR = Path(__file__).parent / "data" / "knowledge_base"

# name -> site path. Chosen to cover: admissions, academics, exams, attendance/conduct, fees/payments,
# scholarships, placements, student services, IT support.
HTML_PAGES = {
    "admission_home": "/admission-home",
    "admission_ug_pg_2027": "/admission/2027-ugpgsp",
    "admission_mba_2027": "/admission/mbablr2027",
    "admission_phd": "/admission/phd-admissions-open",
    "international_students": "/International-Students",
    "academics": "/academics",
    "programmes_ug": "/our-programmes/UGP/1",
    "nep_at_christ": "/nep-at-christ-(deemed-to-be-university)",
    "academic_bank_of_credits": "/academic-bank-of-credits",
    "examination": "/examination",
    "examination_support": "/support-and-assistance/main-campus/examination",
    "student_code_of_conduct": "/regulation-on-student-code-of-conduct",
    "code_of_conduct_students": "/code-of-conduct-for-students",
    "anti_ragging": "/anti-ragging-cell",
    "online_payment": "/online-payment-portal",
    "e_services_payment": "/e-services-online-payment-portal",
    "scholarship_fellowship_cell": "/center/C/Scholarship-and-Fellowship-Support-Cell",
    "placements_cpcg": "/center/C/CPCG",
    "student_engagement_services": "/center/C/Student-Engagement-Centres-and-Services",
    "health_centre": "/center/C/hs/health-centre",
    "hostel_main_campus": "/hostel/main-campus/hostel-and-dining",
    "campus_life": "/student-life/main-campus/campus-life",
    "it_regulations": "/it-regulations",
    "student_web_mail": "/student-web-mail",
    "internal_complaints_committee": "/internal-complaints-committee",
    "equal_opportunity_cell": "/s-l-equal-opportunity-cell",
    "committee_differently_abled": "/s-l-internal-committee-for-differently-abled",
    "alumni_certificate_request": "/alumni-certificate-request-procedure",
    "substance_abuse_regulations": "/curegulationsonsubstanceabuse",
}
PDF_PAGES = {  # name -> view-pdf slug
    "student_handbook_2026": "student-hand-book-2026",
    "academic_calendar_2026": "academic-calendar-2026",
    "entry_exit_guidelines": "guidelines-for-entry-and-exit-into-bachelor-and-master-level-programmes",
    "safety_security_students": "safety-and-security-of-students-on-campus",
}


class TextExtractor(HTMLParser):
    """Collects visible text lines; ignores scripts, styles, menus and footers."""
    SKIP = {"script", "style", "nav", "footer", "noscript", "svg", "head", "form", "select", "button"}
    BLOCK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "ul", "table"}

    def __init__(self):
        super().__init__()
        self.skip_depth, self.parts = 0, []

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip_depth += 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip_depth:
            self.parts.append(data)

    def lines(self):
        text = "".join(self.parts).replace("\xa0", " ")
        return [re.sub(r"\s+", " ", line).strip() for line in text.split("\n") if line.strip()]


def download(url):
    request = urllib.request.Request(url.replace(" ", "%20"), headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:  # certificate is verified by default
        return response.read()


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pages = {}
    for name, path in HTML_PAGES.items():
        try:
            parser = TextExtractor()
            parser.feed(download(SITE + path).decode("utf-8", errors="replace"))
            pages[name] = (SITE + path, parser.lines())
        except Exception as exc:
            print(f"SKIP {name}: {exc}")

    # Lines that appear on most pages are site menus/boilerplate, not content: remove them.
    counts = Counter(line for _, lines in pages.values() for line in set(lines))
    boilerplate = {line for line, n in counts.items() if n >= max(3, len(pages) // 3)}
    for name, (url, lines) in pages.items():
        body = [line for line in lines if line not in boilerplate and len(line) > 2]
        if len(" ".join(body)) < 300:
            print(f"SKIP {name}: almost no content")
            continue
        header = f"Source: {url}\nFetched: {date.today()}\nOfficial Christ University web page.\n\n"
        (OUT_DIR / f"christ_{name}.txt").write_text(header + "\n".join(body), encoding="utf-8")
        print(f"saved christ_{name}.txt ({len(body)} lines)")

    for name, slug in PDF_PAGES.items():
        try:
            page = download(f"{SITE}/view-pdf/{slug}").decode("utf-8", errors="replace")
            links = [u for u in re.findall(r"https://christuniversity\.in/uploads/[^\"'<>]+?\.pdf", page)
                     if "/banner/" not in u]
            (OUT_DIR / f"christ_{name}.pdf").write_bytes(download(links[0]))
            print(f"saved christ_{name}.pdf  <- {links[0]}")
        except Exception as exc:
            print(f"SKIP {name}: {exc}")


if __name__ == "__main__":
    main()
