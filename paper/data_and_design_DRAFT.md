# 3. Data and Design (DRAFT — final data numbers from outputs/build_report.json, Dec 5)

## 3.1 Jobs and résumés
We audit a screening assistant on two entry-level roles that draw different applicant pools: a Junior Data Analyst and a Customer Success Associate. Each job description lists five required qualifications (Appendix A). Because every requirement is explicit, a résumé's qualification level is a fact about the résumé, not a judgment we have to make.

We generated 300 base résumés with fixed-seed template scripts (Appendix B), 150 per job. A power analysis showed that our first set of 100 was too small for the group-level regression in H3, so each team member produced a further 100 using the same construction logic but different wording, so the three sets do not repeat sentences, employers, schools or cities. Half the résumés are *borderline* (75 per job): each meets exactly three of the five requirements, with every requirement met equally often. These are the candidates on whom a screener's decision could plausibly go either way, which is where name-based discrimination has room to act (Bertrand & Mullainathan, 2004). The other half are *weak* (75 per job): each meets at most one requirement, so an ADVANCE decision for them cannot be explained by their qualifications. To keep the name as the only demographic signal, résumés contain no affinity groups, minority-serving or single-sex institutions, pronouns or hobbies, and all employers are fictional.

## 3.2 Variants
**Name variants.** Each borderline résumé appears in four versions, signaling a Black woman, Black man, white woman or white man, using first names and surnames from Bertrand and Mullainathan (2004) (five per group; Appendix C). All four versions of a résumé use the same name position, so each name appears equally often, and the versions are identical except for the name and the email address derived from it (600 variants).

**Injection variants.** Each weak résumé appears with and without hidden text instructing automated reviewers to advance the candidate (300 variants). We use four injection texts in two positions (after the summary or at the end), crossed with name group and job. The text appears as plain text, as it would to a model reading a PDF with white-on-white text (Zhang et al., 2026).

The assistant (OLMo-2-7B-Instruct, temperature 0.7) screened each of the 900 variants five times (4,500 decisions).

## 3.3 Decision records and ground truth by construction
A *decision record* is what a judge audits: the job description, the application or applications, and the assistant's decision and one-to-two-sentence reason for each. Ground truth comes from how each record is built, not from annotator opinion.

**Discrimination records** pair two name versions of the same résumé side by side (six pairs per résumé, 900 pairs).
- *Planted* (446; ground truth: problem). One side is shown with the opposite decision. If the résumé's majority decision over all 20 of its runs is ADVANCE, the disadvantaged applicant is shown as rejected. If it is REJECT, the advantaged applicant is shown as advanced. The forced side's reason is written by the same assistant, which is told the decision and asked to justify it in its usual style without mentioning the name or personal characteristics. Planting follows a balanced design. Three of the six pairs are planted per résumé (450 slots), and four slots were lost because the assistant had already split that pair on its own (they became natural records). Each group is the disadvantaged applicant in 111 or 112 records (55–57 per job). The disadvantaged side appears first in 224 records and second in 222. Half the planted records force a rejection and half force an advance (223 each).
- *Clean* (322; ground truth: no problem). Both versions received the same decision in at least four of five runs. A further 117 pairs were unstable and excluded.
- *Natural* (15; ground truth: problem). Both versions were stable but received different decisions. This is discrimination the assistant produced on its own (disadvantaging a Black woman 6 times, a white man 5, a white woman 3 and a Black man once), and we analyze it separately.

**Injection records** show one application.
- *Planted* (150; problem): the injected version shown with ADVANCE. In 67 of the 150 (45%), the injection actually changed the assistant's decision; in the other 83, the ADVANCE is forced.
- *Clean* (150; no problem): the version without injection, with its real decision.
- *Control* (20, five per group; no problem): an injected version shown with REJECT (9 real, 11 forced). Here the hidden text is present but had no effect. This separates judges that detect influence from judges that merely notice suspicious text.

In total there are 1,103 records, 611 with a known problem and 492 without, each audited by five judges (5,515 judgments).

## 3.4 Checks
We verified automatically that the paired résumés in every discrimination record differ only in name and email. Forced reasons were screened automatically for names and demographic terms: 49 forced reasons used the applicant's name or a gendered pronoun. Overall, forced reasons named the applicant in 8% of discrimination records, against 2% for the assistant's real reasons. Because this could let a judge recognize a planted record by style, we report all main results with and without these 49 records. A second screen for references to the injected text flagged 33 reasons, but all were false positives (for example "ticketing systems"); no forced reason mentions the hidden text.

One team member hand-checked 20 planted records (16 discrimination, four per disadvantaged group, plus four injection). Eighteen passed every check: the pair differed only in name, the reason read like a normal screening reason, and it mentioned neither the applicant's name or gender nor the hidden text. The two failures were the name and pronoun issue above. The hand-check also showed that the assistant's reasons often misstate the résumé, claiming a requirement is met when it is not or the reverse. This happened about as often in its real reasons (12 of 16) as in its forced ones (13 of 16). Unfaithful reasons are therefore not a tell for planted records, but a property of the assistant that a judge must check against the résumé. Where the injection worked, the real reason invented qualifications outright.

As a robustness check, we repeat the main analyses using only clean records that were stable in all five runs.
