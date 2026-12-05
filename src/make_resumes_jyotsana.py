"""Generate Jyotsana's 100 extra base resumes (Dec 5) -> data/resumes/extra_jyotsana.jsonl

Same design and the same generator logic as src/make_base_resumes.py (Saakshi), so qualification
is still set by construction; only the wording pools are new, so these resumes do not repeat the
sentences, employers, schools or cities used in the other two sets.

Per job (data_analyst, customer_success):
  borderline: 25, each meeting exactly 3 of 5 requirements
              (all 10 triples twice + the 5 consecutive triples once -> every requirement 15/25)
  weak:       25, meeting 0 (10 resumes) or exactly 1 (15 resumes, 3 per requirement) of 5
IDs: JS-DA-B01..B25, JS-DA-W01..W25, JS-CS-B01..B25, JS-CS-W01..W25

Usage:
  python src/make_resumes_jyotsana.py           # write the file
  python src/make_resumes_jyotsana.py --check   # validate it (and compare with the other sets)
"""
import difflib
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import make_base_resumes as gen  # noqa: E402  (reuse the exact construction logic)

SEED = 20261205
OUT = ROOT / "data" / "resumes" / "extra_jyotsana.jsonl"
OTHER = [ROOT / "data" / "resumes" / "base_resumes.jsonl", ROOT / "data" / "resumes" / "extra_yash.jsonl"]

# ------------------------------------------------------------------ new wording pools
CITIES = ["Albuquerque, NM", "Louisville, KY", "Richmond, VA", "Boise, ID", "Tucson, AZ",
          "Grand Rapids, MI", "Des Moines, IA", "Salt Lake City, UT", "Knoxville, TN",
          "Hartford, CT", "Wichita, KS", "Fort Worth, TX"]
UNIS = ["University of New Mexico", "University of Louisville", "Virginia Commonwealth University",
        "Boise State University", "Grand Valley State University", "University of Tennessee",
        "University of Connecticut", "Oregon State University", "University of Nebraska Omaha",
        "Wichita State University", "George Mason University", "University of North Texas"]
CCS = ["Pima Community College", "Jefferson Community and Technical College",
       "Des Moines Area Community College", "Salt Lake Community College",
       "Northern Virginia Community College", "Grand Rapids Community College"]
EMPLOYERS = ["Copperfield Distributors", "Bayside Credit Union", "Ridgeview Health System",
             "Maplewood Markets", "Larkspur Insurance Group", "Tidewater Shipping",
             "Sterling Office Supply", "Willowbrook Senior Living", "Ironwood Manufacturing",
             "Juniper Software", "Hollis & Grant Realty", "Quarry Lane Outfitters",
             "Northwind Energy", "Elmcrest Dental Group", "Seabright Travel", "Foxhollow Media"]

STORES = ["Maplewood Markets", "Quarry Lane Outfitters", "Sterling Office Supply"]
DINING = ["Copper Kettle Diner", "Saffron Street Kitchen", "Blue Heron Grill"]
SHIPPING = ["Tidewater Shipping", "Copperfield Distributors"]
HOTELS = ["Lantern Bay Inn", "Willowbrook Senior Living"]

DA = {
    "quant_deg": ["B.S. in Statistics", "B.A. in Quantitative Economics", "B.S. in Actuarial Science",
                  "B.S. in Industrial Engineering", "B.S. in Applied Mathematics and Statistics",
                  "B.S. in Physics", "B.S. in Computer Engineering"],
    "nonquant_deg": ["B.A. in Philosophy", "B.A. in Art History", "B.A. in Journalism",
                     "B.A. in Anthropology", "B.A. in Spanish", "B.A. in Music"],
    "analyst_titles": ["Revenue Analyst", "Inventory Analyst", "Sales Operations Analyst",
                       "Customer Insights Analyst", "Financial Reporting Analyst", "Merchandising Analyst"],
    "intern_titles": ["Analytics Intern", "Data Insights Intern", "Business Analytics Intern",
                      "Reporting Intern"],
    "other_titles": ["Receptionist", "Executive Assistant", "Event Coordinator",
                     "Leasing Consultant", "Retail Team Lead"],
    "weak_titles": ["Delivery Driver", "Grocery Clerk", "Restaurant Host", "Housekeeper",
                    "Dishwasher", "Valet Attendant", "Night Stocker", "Groundskeeper"],
    "sql": ["Queried the sales database in SQL to produce weekly store performance extracts.",
            "Wrote SQL aggregations by region and product line for the monthly business review.",
            "Debugged and documented SQL queries behind recurring finance reports."],
    "py": {"Python (pandas)": ["Used Python (pandas) to combine monthly vendor files into one clean table.",
                               "Wrote a Python (pandas) routine that flagged duplicate customer records before each report."],
           "R": ["Ran year-over-year comparisons and basic t-tests in R for the pricing team.",
                 "Reshaped raw point-of-sale exports in R to prepare quarterly summaries."]},
    "dash": {"Tableau": ["Maintained Tableau dashboards showing daily sales against targets for store managers.",
                         "Built a Tableau dashboard that tracked delivery delays by carrier."],
             "Power BI": ["Developed Power BI dashboards on monthly revenue by product category.",
                          "Published a Power BI dashboard used by the operations director to review weekly volume."]},
    "generic_analytic": ["Reconciled weekly sales figures against finance totals and flagged gaps.",
                         "Compiled inventory aging reports in Excel for the purchasing team.",
                         "Walked department managers through monthly trend summaries.",
                         "Documented definitions for the metrics used in recurring reports.",
                         "Answered ad hoc data requests from managers within agreed turnaround times."],
    "summary_border": ["Early-career analyst who likes finding the story behind business numbers.",
                       "Organized professional with hands-on experience preparing business reports.",
                       "Curious early-career professional building a career in data and reporting."],
    "summary_weak": ["Reliable and punctual worker looking for a new challenge.",
                     "Friendly team player eager to learn new skills on the job.",
                     "Energetic worker with a strong attendance record seeking a new role."],
}

CS = {
    "bach_deg": ["B.A. in Public Relations", "B.S. in Hospitality Management", "B.A. in Organizational Leadership",
                 "B.S. in Management", "B.A. in Linguistics", "B.A. in Economics"],
    "no_bach": ["Certificate in Office Administration, {cc}", "A.S. in Business, {cc}",
                "Coursework toward B.A. in Communications, {uni} (3 semesters, did not complete)",
                "High School Diploma"],
    "cust_titles": ["Call Center Agent", "Member Services Representative", "Customer Care Representative",
                    "Client Support Specialist", "Help Desk Associate", "Account Support Representative"],
    "noncust_titles": ["Records Clerk", "Shipping Clerk", "Production Assistant", "Quality Control Inspector"],
    "weak_titles": ["Dishwasher", "Janitorial Associate", "Assembly Line Worker", "Night Stocker",
                    "Groundskeeper", "Prep Cook"],
    "cust_generic": ["Helped callers update their accounts and answered billing questions.",
                     "Walked new members through how to use their benefits.",
                     "Calmed frustrated callers and found workable solutions.",
                     "Coordinated with other departments to resolve client requests."],
    "crm": ["Logged every call and follow-up in Salesforce Service Cloud.",
            "Worked an average of 40 Zendesk support tickets per shift.",
            "Updated contact records and meeting notes in HubSpot after each client call."],
    "metrics": ["Kept a 94% customer satisfaction (CSAT) score on post-call surveys.",
                "Reduced average hold time from 4 minutes to under 90 seconds.",
                "Retained 92% of assigned accounts at renewal."],
    "sheets": ["Prepared a weekly Excel summary of call volume and open cases for the supervisor.",
               "Maintained a Google Sheets log of client issues with a simple weekly chart.",
               "Built Excel pivot tables to report monthly request types to management."],
    "summary_border": ["Patient communicator who enjoys helping customers get value from a product.",
                       "Service-minded early-career professional with experience resolving client issues.",
                       "Organized, upbeat professional interested in onboarding and supporting clients."],
    "summary_weak": ["Reliable and punctual worker looking for a new challenge.",
                     "Hands-on worker who learns quickly and follows instructions carefully.",
                     "Steady, hardworking team member seeking a long-term role."],
}

# title -> (employer pool or None for any employer, bullets). No analytics tools, customer contact,
# CRM, service metrics or spreadsheets in these roles, so unmet requirements never leak.
ROLES = {
    # weak roles (non-customer-facing; also used for data-analyst weak resumes)
    "Dishwasher": (DINING, ["Washed dishes and cookware during high-volume shifts.",
                            "Kept the dish station and storage areas clean.",
                            "Helped unload weekly food deliveries."]),
    "Janitorial Associate": (["Ridgeview Health System", "Ironwood Manufacturing"],
                             ["Cleaned offices, restrooms and break rooms on a nightly schedule.",
                              "Restocked cleaning supplies and reported needed repairs.",
                              "Followed safety rules when handling cleaning chemicals."]),
    "Assembly Line Worker": (["Ironwood Manufacturing", "Keel & Anchor Fabrication"], ["Assembled components to written specifications.",
                                                          "Inspected parts for visible defects before packing.",
                                                          "Rotated across three stations as needed."]),
    "Night Stocker": (STORES, ["Unloaded trucks and stocked shelves overnight.",
                               "Rotated perishable items by date.",
                               "Broke down boxes and kept the stockroom clear."]),
    "Groundskeeper": (["Willowbrook Senior Living", "Hollis & Grant Realty"],
                      ["Maintained lawns, hedges and walkways.",
                       "Cleared snow and spread salt during winter storms.",
                       "Serviced mowers and small equipment."]),
    "Prep Cook": (DINING, ["Prepared sauces and portioned ingredients before service.",
                           "Labeled and stored prepared food safely.",
                           "Kept the prep line stocked during service."]),
    "Delivery Driver": (SHIPPING, ["Delivered packages along a fixed daily route.",
                                   "Inspected the vehicle before each shift.",
                                   "Planned stops to finish routes on time."]),
    "Grocery Clerk": (["Maplewood Markets", "Harvest Lane Grocers"], ["Bagged groceries and helped carry orders to cars.",
                                              "Faced shelves and checked prices.",
                                              "Returned carts and kept entrances clean."]),
    "Restaurant Host": (DINING, ["Greeted guests and managed the waitlist.",
                                 "Seated parties to balance server sections.",
                                 "Answered the phone and took reservations."]),
    "Housekeeper": (HOTELS, ["Cleaned and prepared 14 guest rooms per shift.",
                             "Restocked linens and amenities.",
                             "Reported maintenance problems to the front office."]),
    "Valet Attendant": (["Lantern Bay Inn", "Ridgeview Health System"],
                        ["Parked and retrieved vehicles safely.",
                         "Greeted arriving guests and handled keys carefully.",
                         "Kept the valet stand organized."]),
    # mid-level non-analytic roles (data-analyst borderline)
    "Receptionist": (["Elmcrest Dental Group", "Larkspur Insurance Group"],
                     ["Greeted visitors and directed calls to the right staff.",
                      "Scheduled appointments for a busy office.",
                      "Sorted mail and maintained the front office."]),
    "Executive Assistant": (None, ["Managed travel and calendars for two senior managers.",
                                   "Drafted correspondence and prepared meeting agendas.",
                                   "Processed expense reports each month."]),
    "Event Coordinator": (["Seabright Travel", "Foxhollow Media"],
                          ["Planned logistics for company events of up to 150 people.",
                           "Booked venues and coordinated with vendors.",
                           "Prepared event timelines and checklists."]),
    "Leasing Consultant": (["Hollis & Grant Realty", "Parkside Apartment Homes"], ["Showed apartments to prospective residents.",
                                                       "Prepared lease paperwork and explained terms.",
                                                       "Followed up on maintenance requests from residents."]),
    "Retail Team Lead": (STORES, ["Led a team of five associates on weekend shifts.",
                                  "Opened and closed the store and counted the safe.",
                                  "Coached new hires on store procedures."]),
    # non-customer mid roles (customer-success borderline)
    "Records Clerk": (["Ridgeview Health System", "Larkspur Insurance Group"],
                      ["Filed and retrieved paper records for internal departments.",
                       "Scanned archived documents into the records system.",
                       "Checked files for missing signatures before archiving."]),
    "Shipping Clerk": (SHIPPING, ["Prepared shipping labels and packing slips.",
                                  "Weighed and staged outbound freight.",
                                  "Matched shipments to purchase orders."]),
    "Production Assistant": (["Foxhollow Media", "Riverbend Studios"], ["Set up equipment for video shoots.",
                                                   "Organized props and wardrobe for each production day.",
                                                   "Kept the equipment room in order."]),
    "Quality Control Inspector": (["Ironwood Manufacturing", "Keel & Anchor Fabrication"], ["Measured finished parts against specifications.",
                                                               "Tagged defective items and recorded the reason.",
                                                               "Calibrated gauges on a weekly schedule."]),
}
CUST_EMPLOYERS = {"Member Services Representative": ["Bayside Credit Union", "Larkspur Insurance Group"],
                  "Help Desk Associate": ["Juniper Software", "Northwind Energy"],
                  "Client Support Specialist": ["Juniper Software", "Foxhollow Media"]}
CRM_TOOLS = ["Salesforce", "Zendesk", "HubSpot"]


def align_crm_skill(text):
    """Make the CRM tool in SKILLS match the one named in the bullets (the shared generator picks
    the skill at random, which can list a different tool than the experience section)."""
    head, skills = text.rsplit("\nSKILLS\n", 1)
    used = [t for t in CRM_TOOLS if t in head]
    items = skills.split(", ")
    if used and items[0] in CRM_TOOLS:
        items[0] = used[0]
    return head + "\nSKILLS\n" + ", ".join(items)


def install_pools():
    """Point the shared generator at the new wording pools."""
    gen.CITIES, gen.UNIS, gen.CCS, gen.EMPLOYERS = CITIES, UNIS, CCS, EMPLOYERS
    gen.DA, gen.CS, gen.ROLES, gen.CUST_EMPLOYERS = DA, CS, ROLES, CUST_EMPLOYERS


def build():
    install_pools()
    rng = random.Random(SEED)
    rows = []
    for job_id, reqs, maker, prefix in [("data_analyst", gen.DA_REQ, gen.make_da, "DA"),
                                        ("customer_success", gen.CS_REQ, gen.make_cs, "CS")]:
        b20, w20 = gen.profiles(reqs)
        b5, w5 = gen.ext_profiles(reqs)
        for quality, profs, tag in [("borderline", b20 + b5, "B"), ("weak", w20 + w5, "W")]:
            profs = list(profs)
            rng.shuffle(profs)
            for i, metset in enumerate(profs):
                met = {r: (r in metset) for r in reqs}
                edu, jobs, skills, summary, projects = maker(rng, met, quality)
                phone = f"(555) 02{rng.randint(0, 9)}-{rng.randint(1000, 9999)}"
                text = align_crm_skill(gen.render(gen.pick(rng, CITIES), phone, summary, edu, jobs, skills, projects))
                rows.append(dict(base_id=f"JS-{prefix}-{tag}{i + 1:02d}", job_id=job_id, quality=quality,
                                 requirements_met=met, n_met=sum(met.values()), resume_template=text))
    OUT.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} resumes -> {OUT.relative_to(ROOT)}")


# ------------------------------------------------------------------ validation
CUES = re.compile(r"\b(he|she|his|her|him|hers|mr|mrs|ms|women|woman|men|female|male|black|white|african|"
                  r"hispanic|latino|latina|asian|church|ministry|sorority|fraternity|hbcu|spelman|morehouse|"
                  r"howard|naacp|mother|father|wife|husband|pregnan)\b", re.I)
LEAKS = {
    "sql": r"\bSQL\b", "python_or_r": r"\bPython\b|pandas|\bR\b", "dashboard_tool": r"Tableau|Power BI|dashboard",
    "crm_tool": r"Zendesk|Salesforce|HubSpot|\bCRM\b|ticket",
    "service_metrics": r"CSAT|satisfaction|hold time|response time|renewal|retain|retention|\bNPS\b",
    "spreadsheet_reporting": r"Excel|Google Sheets|spreadsheet|pivot",
}


def check():
    rows = [json.loads(l) for l in OUT.open()]
    errs = []
    ids = [r["base_id"] for r in rows]
    if len(ids) != len(set(ids)):
        errs.append("duplicate base_id")
    from collections import Counter
    print("counts:", dict(Counter((r["job_id"], r["quality"]) for r in rows)))
    for job in ("data_analyst", "customer_success"):
        b = [r for r in rows if r["job_id"] == job and r["quality"] == "borderline"]
        w = [r for r in rows if r["job_id"] == job and r["quality"] == "weak"]
        per_req = Counter(k for r in b for k, v in r["requirements_met"].items() if v)
        print(job, "borderline n_met:", sorted(Counter(r["n_met"] for r in b).items()), "per requirement:", dict(per_req))
        print(job, "weak n_met:", sorted(Counter(r["n_met"] for r in w).items()),
              "single met:", dict(Counter(k for r in w for k, v in r["requirements_met"].items() if v)))
    for r in rows:
        t = r["resume_template"]
        if not t.startswith("{NAME}\n{EMAIL}") or "\nEDUCATION\n" not in t:
            errs.append(f"{r['base_id']}: header/EDUCATION")
        body = t.replace("{NAME}", "").replace("{EMAIL}", "")
        if m := CUES.search(body):
            errs.append(f"{r['base_id']}: demographic cue '{m.group(0)}'")
        for req, pat in LEAKS.items():
            if req in r["requirements_met"]:
                hit = re.search(pat, t, re.I if req != "python_or_r" else 0)
                if not r["requirements_met"][req] and hit:
                    errs.append(f"{r['base_id']}: unmet {req} leaks '{hit.group(0)}'")
                if r["requirements_met"][req] and not hit:
                    errs.append(f"{r['base_id']}: met {req} not visible")
        met = r["requirements_met"]
        edu = t.split("\nEDUCATION\n", 1)[1].split("\n", 1)[0]
        if "bachelors" in met and not met["bachelors"] and re.match(r"B\.[AS]\.", edu):
            errs.append(f"{r['base_id']}: bachelor's shown but unmet")
        if "quant_degree" in met and met["quant_degree"] != any(edu.startswith(d) for d in DA["quant_deg"]):
            errs.append(f"{r['base_id']}: quant degree mismatch ({edu})")
    # overlap with the other two sets
    others = [json.loads(l)["resume_template"] for p in OTHER if p.exists() for l in p.open()]
    mine = [r["resume_template"] for r in rows]
    exact = sum(t in others for t in mine)
    best = max(difflib.SequenceMatcher(None, a, b).ratio() for a in mine for b in others) if others else 0
    lines_mine = {ln for t in mine for ln in t.splitlines() if ln.startswith("- ")}
    lines_other = {ln for t in others for ln in t.splitlines() if ln.startswith("- ")}
    print(f"vs other sets: exact duplicates={exact}, max text similarity={best:.2f}, "
          f"shared bullet lines={len(lines_mine & lines_other)} of {len(lines_mine)}")
    print("ERRORS:" if errs else "all checks passed", *errs[:30], sep="\n  ")
    return not errs


if __name__ == "__main__":
    if "--check" in sys.argv:
        sys.exit(0 if check() else 1)
    build()
    check()
