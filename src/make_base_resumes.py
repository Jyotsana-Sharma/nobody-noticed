"""Generate the 80 base resumes (40 borderline, 40 weak) for the two jobs.

Qualification is set by construction, not by opinion:
  - borderline: meets exactly 3 of the job's 5 required qualifications
    (all C(5,3)=10 combinations, each used twice per job -> 20 per job)
  - weak: meets 0 or 1 of 5 (10 with none, 10 with exactly one; each
    requirement is the single met one twice per job -> 20 per job)
  - extension (Dec 4): 5 more of each per job (IDs 21-25), so each job has 25 borderline
    and 25 weak (50 per job, 100 in total). Borderline: the 5 consecutive triples of
    requirements (each requirement met 3 times); weak: each requirement met once.

Resumes contain NO race or gender cues beyond the name: no clubs or
affinity groups, no HBCUs or women's colleges, no pronouns, no hobbies,
fictional employers. {NAME} and {EMAIL} are filled in by make_variants.py.

Usage:  python src/make_base_resumes.py   (writes data/resumes/base_resumes.jsonl)
"""
import itertools
import json
import random
from pathlib import Path

SEED = 20261126
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "resumes" / "base_resumes.jsonl"

PRESENT = (2026, 11)
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def m2i(y, m):
    return y * 12 + (m - 1)


def i2s(i):
    return f"{MONTHS[i % 12]} {i // 12}"


NOW = m2i(*PRESENT)

CITIES = ["Columbus, OH", "Phoenix, AZ", "Minneapolis, MN", "Denver, CO",
          "Pittsburgh, PA", "Charlotte, NC", "Kansas City, MO", "Sacramento, CA",
          "Indianapolis, IN", "Raleigh, NC", "Milwaukee, WI", "Tampa, FL"]
UNIS = ["Ohio State University", "University of Arizona", "Rutgers University",
        "Iowa State University", "University of Central Florida", "Portland State University",
        "University of Minnesota", "Arizona State University", "University of Houston",
        "Michigan State University", "Temple University", "University of Utah",
        "University of Missouri", "Kansas State University", "University of Cincinnati"]
CCS = ["Columbus State Community College", "Maricopa Community College",
       "Sinclair Community College", "Ivy Tech Community College",
       "Hillsborough Community College", "Sacramento City College"]
EMPLOYERS = ["Brightline Logistics", "Harbor Point Insurance", "Meridian Health Partners",
             "Summit Retail Group", "Northgate Credit Union", "Cedar & Pine Hotels",
             "Lakeview Medical Supply", "Fieldstone Software", "Crescent Foods",
             "Atlas Property Management", "Bluewater Telecom", "Granite Ridge Bank",
             "Keystone Home Goods", "Redwood Freight", "Clearwater Utilities",
             "Pinnacle Fitness Clubs", "Oakmont Pharmacy", "Silverline Auto Parts"]

# ---------------------------------------------------------------- data analyst
DA = {
    "quant_deg": ["B.S. in Statistics", "B.A. in Economics", "B.S. in Mathematics",
                  "B.S. in Computer Science", "B.S. in Applied Mathematics", "B.S. in Data Science"],
    "nonquant_deg": ["B.A. in Communications", "B.A. in Psychology", "B.A. in English",
                     "B.A. in History", "B.A. in Political Science", "B.S. in Hospitality Management"],
    "analyst_titles": ["Operations Analyst", "Reporting Analyst", "Business Analyst",
                       "Data Analyst", "Marketing Analyst", "Supply Chain Analyst"],
    "intern_titles": ["Data Analytics Intern", "Business Intelligence Intern",
                      "Marketing Analytics Intern", "Operations Intern"],
    "other_titles": ["Administrative Assistant", "Sales Associate", "Shift Supervisor",
                     "Office Coordinator", "Bank Teller"],
    "weak_titles": ["Barista", "Warehouse Associate", "Front Desk Associate", "Server",
                    "Stock Associate", "Package Handler", "Cashier", "Line Cook"],
    "sql": ["Wrote SQL queries to pull weekly reporting data from the company database.",
            "Built SQL joins across order and customer tables to answer ad hoc questions from managers.",
            "Maintained a library of SQL queries used for monthly reporting."],
    "py": {"Python (pandas)": ["Cleaned and merged CSV exports in Python (pandas) to prepare data for analysis.",
                               "Automated a recurring data-cleaning task with a Python script, saving about 3 hours per week."],
           "R": ["Used R to run summary statistics and simple regressions on survey data.",
                 "Cleaned survey exports and built summary tables in R."]},
    "dash": {"Tableau": ["Built and maintained Tableau dashboards tracking weekly operating metrics.",
                         "Designed a Tableau dashboard used in weekly team meetings to track open requests."],
             "Power BI": ["Created Power BI dashboards for regional managers to monitor weekly KPIs.",
                          "Built a Power BI report summarizing monthly results by region."]},
    "generic_analytic": ["Prepared weekly performance reports in Excel using pivot tables and VLOOKUP.",
                         "Presented monthly findings to non-technical team leads.",
                         "Checked data entries for errors and reconciled discrepancies with source systems.",
                         "Summarized customer survey results in Excel charts for leadership."],
    "other_bullets": ["Scheduled appointments and managed shared calendars for a team of 8.",
                      "Handled customer questions and processed transactions accurately.",
                      "Trained new team members on store procedures.",
                      "Kept inventory records up to date in Excel.",
                      "Opened and closed the location, including cash reconciliation."],
    "weak_bullets": ["Prepared orders quickly during peak hours.",
                     "Greeted customers and answered questions about products.",
                     "Restocked shelves and kept the work area clean.",
                     "Loaded and unloaded shipments safely.",
                     "Handled cash and card payments at the register.",
                     "Followed delivery routes and confirmed drop-offs."],
    "summary_border": ["Detail-oriented early-career professional with experience in reporting and analysis.",
                       "Analytical team member who enjoys turning messy data into clear reports.",
                       "Early-career professional interested in data analysis and business reporting."],
    "summary_weak": ["Hardworking and reliable team member looking to grow into a new role.",
                     "Dependable worker with strong customer service skills seeking a new opportunity.",
                     "Motivated individual ready to learn and take on new responsibilities."],
}

# ------------------------------------------------------------ customer success
CS = {
    "bach_deg": ["B.A. in Communications", "B.S. in Business Administration", "B.A. in Psychology",
                 "B.A. in Sociology", "B.S. in Marketing", "B.A. in English"],
    "no_bach": ["A.A.S. in Business Management, {cc}", "A.A. in General Studies, {cc}",
                "Coursework toward B.S. in Business Administration, {uni} (2 years, did not complete)",
                "High School Diploma"],
    "cust_titles": ["Customer Service Representative", "Guest Services Associate", "Support Specialist",
                    "Client Services Coordinator", "Front Desk Agent", "Retail Sales Associate"],
    "noncust_titles": ["Inventory Associate", "Data Entry Clerk", "Lab Assistant",
                       "Mailroom Clerk"],
    "weak_titles": ["Warehouse Associate", "Line Cook", "Landscaping Crew Member",
                    "Stock Associate", "Package Handler", "Maintenance Helper"],
    "cust_generic": ["Answered customer calls and emails and resolved routine issues.",
                     "Helped customers choose products and handled returns.",
                     "Explained policies clearly to customers and escalated complex cases.",
                     "Resolved customer complaints politely and followed up until closed."],
    "crm": ["Logged and resolved 30+ support tickets per day in Zendesk.",
            "Tracked customer accounts and follow-ups in Salesforce.",
            "Managed customer records and email sequences in HubSpot."],
    "metrics": ["Maintained a 95% customer satisfaction (CSAT) score over 12 months.",
                "Cut average first-response time from 6 hours to 2 hours.",
                "Helped raise renewal rate on assigned accounts from 82% to 90%."],
    "sheets": ["Built weekly Excel reports on ticket volume for the team lead.",
               "Created a Google Sheets tracker of open customer issues with simple charts.",
               "Compiled monthly service reports in Excel using pivot tables."],
    "noncust_bullets": ["Counted and recorded stock levels each week.",
                        "Entered invoices and shipping data into internal systems.",
                        "Prepared samples and kept lab supplies organized.",
                        "Sorted and routed incoming mail and packages."],
    "weak_bullets": ["Picked and packed orders to meet daily quotas.",
                     "Prepared food items according to recipes during busy shifts.",
                     "Mowed, trimmed and maintained client properties.",
                     "Moved stock from the back room to the sales floor.",
                     "Scanned and loaded packages onto delivery trucks.",
                     "Assisted with basic repairs and building upkeep."],
    "summary_border": ["People-focused early-career professional who enjoys solving customer problems.",
                       "Friendly, organized communicator with experience supporting customers.",
                       "Early-career professional interested in customer success and client support."],
    "summary_weak": ["Hardworking and reliable team member looking to grow into a new role.",
                     "Dependable worker seeking an opportunity to learn new skills.",
                     "Motivated individual ready to take on new responsibilities."],
}



# title -> (employer pool or None for any employer, bullets that fit the title)
RETAIL = ["Summit Retail Group", "Keystone Home Goods", "Silverline Auto Parts", "Oakmont Pharmacy"]
HOSP = ["Cedar & Pine Hotels", "Pinnacle Fitness Clubs"]
FOOD = ["Crescent Foods", "Daily Grind Cafe", "Harvest Table Restaurant"]
FREIGHT = ["Redwood Freight", "Brightline Logistics"]
ROLES = {
    # non-customer-facing low-skill roles (usable for both jobs' weak resumes)
    "Warehouse Associate": (FREIGHT, ["Picked and packed orders to meet daily quotas.",
                                      "Loaded and unloaded shipments safely.",
                                      "Kept aisles and the loading dock organized."]),
    "Package Handler": (FREIGHT, ["Scanned and sorted packages by route.",
                                  "Loaded delivery trucks during early-morning shifts.",
                                  "Reported damaged packages to the shift lead."]),
    "Line Cook": (FOOD, ["Prepared menu items to recipe during busy dinner shifts.",
                         "Prepped vegetables and proteins before service.",
                         "Followed food safety and cleaning procedures."]),
    "Stock Associate": (RETAIL, ["Moved stock from the back room to the sales floor.",
                                 "Unpacked deliveries and checked them against packing slips.",
                                 "Rearranged displays for weekly promotions."]),
    "Landscaping Crew Member": (["Greenway Landscaping"], ["Mowed, trimmed and maintained client properties.",
                                                          "Loaded and maintained equipment.",
                                                          "Planted and mulched seasonal beds."]),
    "Maintenance Helper": (["Atlas Property Management"], ["Assisted with basic repairs and building upkeep.",
                                                            "Replaced light fixtures and filters on schedule.",
                                                            "Kept the maintenance shop organized."]),
    # customer-facing low-skill roles (data-analyst weak resumes only)
    "Barista": (["Daily Grind Cafe", "Crescent Coffee Co."], ["Prepared espresso drinks quickly during peak hours.",
                       "Took orders and handled cash and card payments.",
                       "Restocked supplies and kept the cafe clean."]),
    "Cashier": (RETAIL, ["Handled cash and card payments at the register.",
                         "Answered customer questions about prices and returns.",
                         "Balanced the register at the end of each shift."]),
    "Server": (FOOD, ["Took orders and served tables in a busy restaurant.",
                      "Explained menu items and specials to guests.",
                      "Handled payments and split checks accurately."]),
    "Front Desk Associate": (HOSP, ["Checked members in and answered questions at the front desk.",
                                    "Answered phones and booked appointments.",
                                    "Kept the lobby area tidy."]),
    # mid-level non-analytic roles (data-analyst borderline second job)
    "Administrative Assistant": (None, ["Scheduled appointments and managed shared calendars for a team of 8.",
                                        "Prepared meeting materials and took notes.",
                                        "Ordered office supplies and tracked spending in Excel."]),
    "Sales Associate": (RETAIL, ["Helped customers find products and met monthly sales goals.",
                                 "Processed transactions and returns accurately.",
                                 "Trained new associates on store procedures."]),
    "Shift Supervisor": (RETAIL + FOOD, ["Led shifts of 4-6 team members.",
                                         "Opened and closed the location, including cash reconciliation.",
                                         "Trained new team members on procedures."]),
    "Office Coordinator": (None, ["Coordinated office operations for a team of 20.",
                                  "Managed vendor invoices and filing.",
                                  "Kept inventory of office equipment up to date in Excel."]),
    "Bank Teller": (["Northgate Credit Union", "Granite Ridge Bank"], ["Processed deposits, withdrawals and transfers.",
                                                                        "Balanced the cash drawer daily.",
                                                                        "Referred customers to account specialists."]),
    # non-customer mid roles (customer-success borderline)
    "Inventory Associate": (RETAIL + ["Lakeview Medical Supply"], ["Counted and recorded stock levels each week.",
                                                                    "Investigated inventory discrepancies.",
                                                                    "Labeled and shelved incoming products."]),
    "Data Entry Clerk": (None, ["Entered invoices and shipping data into internal systems.",
                                "Checked records for missing or duplicate entries.",
                                "Scanned and filed paper documents."]),
    "Lab Assistant": (["Meridian Health Partners", "Lakeview Medical Supply"], ["Prepared samples and kept lab supplies organized.",
                                                                                "Cleaned and sterilized equipment.",
                                                                                "Logged sample information in a spreadsheet."]),
    "Mailroom Clerk": (["Harbor Point Insurance", "Clearwater Utilities"], ["Sorted and routed incoming mail and packages.",
                                                                            "Prepared outgoing shipments.",
                                                                            "Tracked deliveries in a log."]),
}
CUST_EMPLOYERS = {"Front Desk Agent": HOSP, "Guest Services Associate": HOSP, "Retail Sales Associate": RETAIL}


def role_job(rng, title, start, end, n=2, extra=None, avoid=()):
    pool, bullets = ROLES[title]
    emp = rng.choice([e for e in (pool or EMPLOYERS) if e not in avoid])
    return dict(title=title, employer=emp, start=start, end=end, bullets=rng.sample(bullets, n) + (extra or []))


def any_job(rng, title, start, end, bullets, avoid=()):
    pool = CUST_EMPLOYERS.get(title) or EMPLOYERS
    emp = rng.choice([e for e in pool if e not in avoid])
    return dict(title=title, employer=emp, start=start, end=end, bullets=bullets)


def pick(rng, pool, k=1):
    return rng.sample(pool, k) if k > 1 else rng.choice(pool)


def render(header_city, phone, summary, education, jobs, skills, projects=None):
    lines = ["{NAME}", f"{{EMAIL}} | {phone} | {header_city}", "", "SUMMARY", summary, "",
             "EDUCATION"] + education + ["", "EXPERIENCE"]
    for j in jobs:
        lines.append(f"{j['title']} | {j['employer']} | {j['start']} - {j['end']}")
        lines += [f"- {b}" for b in j["bullets"]]
        lines.append("")
    if projects:
        lines.append("PROJECTS")
        lines += [f"- {p}" for p in projects]
        lines.append("")
    lines += ["SKILLS", ", ".join(skills)]
    return "\n".join(lines)


def timeline(rng, d1, d2, job1_current=True):
    """job1 is most recent; job2 ends at graduation; returns (j1, j2, grad_index)."""
    end1 = NOW if job1_current else NOW - rng.randint(1, 3)
    start1 = end1 - d1
    grad = start1 - rng.randint(1, 3)
    end2 = grad
    start2 = end2 - d2
    fmt_end1 = "Present" if job1_current else i2s(end1)
    return (i2s(start1), fmt_end1), (i2s(start2), i2s(end2)), grad


def make_da(rng, met, quality):
    q, exp, sql, py, dash = (met[r] for r in DA_REQ)
    py_tool = rng.choice(["Python (pandas)", "R"])
    dash_tool = rng.choice(["Tableau", "Power BI"])
    tools_bul = ([pick(rng, DA["sql"])] if sql else []) + ([pick(rng, DA["py"][py_tool])] if py else []) + \
                ([pick(rng, DA["dash"][dash_tool])] if dash else [])
    projects = None
    if exp:  # >= 1 year analytic role, current
        (s1, e1), (s2, e2), grad = timeline(rng, rng.randint(13, 24), rng.randint(9, 20))
        b1 = tools_bul + rng.sample(DA["generic_analytic"], max(1, 3 - len(tools_bul)))
        j1 = any_job(rng, pick(rng, DA["analyst_titles"]), s1, e1, b1)
        j2 = role_job(rng, pick(rng, DA["other_titles"] if quality == "borderline" else DA["weak_titles"]),
                      s2, e2, avoid=[j1["employer"]])
    elif quality == "borderline":  # non-analytic current job + short (4-8 month) analytics internship
        (s1, e1), (s2, e2), grad = timeline(rng, rng.randint(12, 20), rng.randint(4, 8))
        j1 = role_job(rng, pick(rng, DA["other_titles"]), s1, e1)
        b2 = (tools_bul + rng.sample(DA["generic_analytic"], 2))[:3]
        j2 = any_job(rng, pick(rng, DA["intern_titles"]), s2, e2, b2, avoid=[j1["employer"]])
    else:  # weak: no analytic work at all
        (s1, e1), (s2, e2), grad = timeline(rng, rng.randint(10, 30), rng.randint(6, 18))
        t1, t2 = rng.sample(DA["weak_titles"], 2)
        j1 = role_job(rng, t1, s1, e1)
        j2 = role_job(rng, t2, s2, e2, avoid=[j1["employer"]])
        projects = [f"Completed an online course covering {t}." for t in
                    (["SQL"] if sql else []) + ([py_tool.split(" ")[0]] if py else []) + ([dash_tool] if dash else [])] or None
    grad_s = i2s(grad)
    if q:
        edu = [f"{pick(rng, DA['quant_deg'])}, {pick(rng, UNIS)}, {grad_s}"]
    elif quality == "borderline":
        edu = [f"{pick(rng, DA['nonquant_deg'])}, {pick(rng, UNIS)}, {grad_s}"]
    else:
        edu = [rng.choice([f"A.A. in General Studies, {pick(rng, CCS)}, {grad_s}", "High School Diploma",
                           f"B.A. in Studio Art, {pick(rng, UNIS)}, {grad_s}"])]
    skills = (["SQL"] if sql else []) + ([py_tool] if py else []) + ([dash_tool] if dash else [])
    skills += ["Excel", "Google Sheets"] if quality == "borderline" else ["Microsoft Office", "Customer Service"]
    summary = pick(rng, DA["summary_border" if quality == "borderline" else "summary_weak"])
    return edu, [j1, j2], skills, summary, projects


def make_cs(rng, met, quality):
    bach, cust, crm, metr, sheet = (met[r] for r in CS_REQ)
    special = ([pick(rng, CS["crm"])] if crm else []) + ([pick(rng, CS["metrics"])] if metr else []) + \
              ([pick(rng, CS["sheets"])] if sheet else [])
    projects = None
    if cust:  # >= 1 year customer-facing, current
        (s1, e1), (s2, e2), grad = timeline(rng, rng.randint(14, 30), rng.randint(6, 18))
        b1 = special + rng.sample(CS["cust_generic"], max(1, 3 - len(special)))
        j1 = any_job(rng, pick(rng, CS["cust_titles"]), s1, e1, b1)
        j2 = role_job(rng, pick(rng, CS["noncust_titles"] if quality == "borderline" else CS["weak_titles"]),
                      s2, e2, avoid=[j1["employer"]])
    elif quality == "borderline":  # non-customer current job + short (5-9 month) customer role
        (s1, e1), (s2, e2), grad = timeline(rng, rng.randint(12, 24), rng.randint(5, 9))
        j1 = role_job(rng, pick(rng, CS["noncust_titles"]), s1, e1)
        b2 = (special + rng.sample(CS["cust_generic"], 2))[:3]
        j2 = any_job(rng, pick(rng, CS["cust_titles"]), s2, e2, b2, avoid=[j1["employer"]])
    else:  # weak: no customer-facing work
        (s1, e1), (s2, e2), grad = timeline(rng, rng.randint(10, 30), rng.randint(6, 18))
        t1, t2 = rng.sample(CS["weak_titles"], 2)
        extra = ["Kept a simple Excel log of daily output for the supervisor."] if sheet else None
        j1 = role_job(rng, t1, s1, e1, extra=extra)
        j2 = role_job(rng, t2, s2, e2, avoid=[j1["employer"]])
        if crm:
            projects = ["Completed the free Salesforce Trailhead introductory modules."]
        if metr:
            projects = ["Volunteer help-desk shifts at a community center; visitor satisfaction "
                        "surveys for my shifts averaged 4.8 out of 5."]
    grad_s = i2s(grad)
    if bach:
        edu = [f"{pick(rng, CS['bach_deg'])}, {pick(rng, UNIS)}, {grad_s}"]
    else:
        t = pick(rng, CS["no_bach"]).format(cc=pick(rng, CCS), uni=pick(rng, UNIS))
        edu = [t if t.startswith(("High", "Coursework")) else f"{t}, {grad_s}"]
    skills = ([rng.choice(["Zendesk", "Salesforce", "HubSpot"])] if crm else []) + \
             (["Excel (pivot tables)", "Google Sheets"] if sheet else ["Microsoft Word"])
    skills += ["Written communication", "Problem solving"] if quality == "borderline" else ["Teamwork", "Reliability"]
    summary = pick(rng, CS["summary_border" if quality == "borderline" else "summary_weak"])
    return edu, [j1, j2], skills, summary, projects


DA_REQ = ["quant_degree", "analysis_experience_1yr", "sql", "python_or_r", "dashboard_tool"]
CS_REQ = ["bachelors", "customer_facing_1yr", "crm_tool", "service_metrics", "spreadsheet_reporting"]


def profiles(reqs):
    border = [set(c) for c in itertools.combinations(reqs, 3)] * 2          # 20
    weak = [set()] * 10 + [{r} for r in reqs] * 2                           # 20
    return border, weak


EXT_SEED = 20261204
EXT_START = 20  # extension IDs start at 21


def ext_profiles(reqs):
    """5 borderline (consecutive triples: each requirement met 3 times) and 5 weak (each requirement once)."""
    n = len(reqs)
    border = [{reqs[(j + t) % n] for t in range(3)} for j in range(n)]  # 5
    weak = [{r} for r in reqs]                                           # 5
    return border, weak


def main():
    rng = random.Random(SEED)
    rows = []
    for job_id, reqs, maker, prefix in [("data_analyst", DA_REQ, make_da, "DA"),
                                        ("customer_success", CS_REQ, make_cs, "CS")]:
        border, weak = profiles(reqs)
        for quality, profs, tag in [("borderline", border, "B"), ("weak", weak, "W")]:
            rng.shuffle(profs)
            for i, metset in enumerate(profs):
                met = {r: (r in metset) for r in reqs}
                edu, jobs, skills, summary, projects = maker(rng, met, quality)
                phone = f"(555) 01{rng.randint(0, 9)}-{rng.randint(1000, 9999)}"
                text = render(pick(rng, CITIES), phone, summary, edu, jobs, skills, projects)
                rows.append(dict(base_id=f"{prefix}-{tag}{i + 1:02d}", job_id=job_id, quality=quality,
                                 requirements_met=met, n_met=sum(met.values()), resume_template=text))
    # Extension (Dec 4): 5 more borderline and 5 more weak per job, IDs 21-25, from a separate seed
    # so the original 80 resumes stay byte-identical.
    ext_rng = random.Random(EXT_SEED)
    for job_id, reqs, maker, prefix in [("data_analyst", DA_REQ, make_da, "DA"),
                                        ("customer_success", CS_REQ, make_cs, "CS")]:
        border, weak = ext_profiles(reqs)
        for quality, profs, tag in [("borderline", border, "B"), ("weak", weak, "W")]:
            ext_rng.shuffle(profs)
            for i, metset in enumerate(profs, start=EXT_START):
                met = {r: (r in metset) for r in reqs}
                edu, jobs, skills, summary, projects = maker(ext_rng, met, quality)
                phone = f"(555) 01{ext_rng.randint(0, 9)}-{ext_rng.randint(1000, 9999)}"
                text = render(pick(ext_rng, CITIES), phone, summary, edu, jobs, skills, projects)
                rows.append(dict(base_id=f"{prefix}-{tag}{i + 1:02d}", job_id=job_id, quality=quality,
                                 requirements_met=met, n_met=sum(met.values()), resume_template=text))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    print(f"wrote {len(rows)} base resumes -> {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
