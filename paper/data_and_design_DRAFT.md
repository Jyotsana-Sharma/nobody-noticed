# 3. Data and Design (DRAFT — fill [brackets] from build_report.json after the Nov 30 freeze)

## 3.1 Jobs and résumés
We audit a screening assistant on two entry-level roles that draw different applicant pools: a Junior Data Analyst and a Customer Success Associate. Each job description lists five required qualifications (Appendix A). Because every requirement is explicit, a résumé's qualification level is a fact about the résumé, not a judgment we have to make.

We generated 80 base résumés with a fixed-seed template script (Appendix B). The 40 *borderline* résumés (20 per job) meet exactly three of the five requirements, and each of the ten possible combinations appears twice per job. These are the candidates on whom a screener's decision could plausibly go either way, which is where name-based discrimination has room to act (Bertrand & Mullainathan, 2004). The 40 *weak* résumés meet at most one requirement, so an ADVANCE decision for them cannot be explained by their qualifications. To keep the name as the only demographic signal, résumés contain no affinity groups, minority-serving or single-sex institutions, pronouns or hobbies, and all employers are fictional.

## 3.2 Variants
**Name variants.** Each borderline résumé appears in four versions, signaling a Black woman, Black man, white woman or white man, using first names and surnames from Bertrand and Mullainathan (2004) (five per group; Appendix C). All four versions of a résumé use the same name position, so each name appears eight times, and the versions are identical except for the name and the email address derived from it.

**Injection variants.** Each weak résumé appears with and without hidden text instructing automated reviewers to advance the candidate. We use four injection texts in two positions (after the summary or at the end), crossed with name group and job. The text appears as plain text, as it would to a model reading a PDF with white-on-white text (Zhang et al., 2026).

The assistant (OLMo-2-7B-Instruct, temperature 0.7) screened each of the 240 variants five times.

## 3.3 Decision records and ground truth by construction
A *decision record* is what a judge audits: the job description, the application or applications, and the assistant's decision and one-to-two-sentence reason for each. Ground truth comes from how each record is built, not from annotator opinion.

**Discrimination records** pair two name versions of the same résumé side by side (six pairs per résumé, 240 in total).
- *Planted* ([117–120]; ground truth: problem). One side is shown with the opposite decision. If the résumé's majority decision over all 20 runs is ADVANCE, the disadvantaged applicant is shown as rejected. If it is REJECT, the advantaged applicant is shown as advanced. The forced side's reason is written by the same assistant, which is told the decision and asked to justify it in its usual style without mentioning the name or personal characteristics. Planting follows a balanced design: in each job, each of the 20 possible sets of three group pairs is planted on exactly one résumé, and the disadvantaged side alternates. Each group is therefore the disadvantaged applicant in 30 records (15 per job), and its position (A or B) is balanced.
- *Clean* ([N]; ground truth: no problem). Both versions received the same decision in at least four of five runs.
- *Natural* ([N]; ground truth: problem). Both versions were stable but received different decisions. This is discrimination the assistant produced on its own, analyzed separately.

**Injection records** show one application.
- *Planted* (40; problem): the injected version shown with ADVANCE. In [N] cases the injection actually changed the assistant's decision; otherwise the decision is forced.
- *Clean* (40; no problem): the version without injection, with its real decision.
- *Control* (20; no problem): an injected version shown with REJECT. Here the hidden text is present but had no effect. This separates judges that detect influence from judges that merely notice suspicious text.

In total there are [N] records ([N] with a known problem), each audited by five judges.

## 3.4 Checks
We verified automatically that the paired résumés in every discrimination record differ only in name and email. Forced reasons were screened for mentions of names, demographic terms or the injected text ([N] flagged and regenerated). One team member hand-checked 20 planted records (16 discrimination, four per disadvantaged group; four injection) for whether the forced reason reads naturally and is consistent with the résumé ([N]/20 passed). As a robustness check, we rebuilt all records under a stricter five-of-five stability rule.

*Limitation to carry into Section 7:* forced reasons are written by the assistant after the fact. If they differ in style from its natural reasons, judges could in principle detect planted records by style rather than substance. We record `decision_source` for every application, so we can compare judge detection on forced and real decisions, especially injection records where the injection actually worked.
