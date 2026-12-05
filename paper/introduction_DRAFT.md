# 1. Introduction (DRAFT — Saakshi; replace [brackets] with final numbers from Results)

Employers increasingly use large language models (LLMs) to screen résumés, and increasingly use LLMs to check those screeners as well. The appeal is obvious. Reviewing thousands of screening decisions by hand is slow and expensive, while an LLM "judge" can read every decision and flag the ones that look wrong. To make such reviews more trustworthy, a common practice is to ask several models from different companies and take the majority view, on the reasoning that one model's mistakes will be caught by the others (Verga et al., 2024).

That reasoning assumes the judges' mistakes are independent. There is growing evidence that they are not. Errors overlap across hundreds of models (Kim et al., 2025), and a panel of nine judges from seven companies carries about as much independent information as two (Kohli, 2026). Planted corruptions in factual claims are missed by several judges at once (Zhou and Lin, 2026). Separately, LLMs used as hiring screeners share biases, which can exclude the same applicants everywhere (Bone, Stephany and del Rio-Chanona, 2026). Nobody has asked what happens when these two facts meet: when a panel of LLMs audits a hiring tool, which harms do the judges miss *together*, and whom do those shared misses hurt?

The question matters because audits are the main legal safeguard for hiring algorithms. New York City's Local Law 144 bars employers from using an automated hiring tool without an independent bias audit, and U.S. anti-discrimination law treats unequal selection rates as evidence of discrimination (Section 6). But the law specifies what an audit must compute, not how reliably it must detect problems. If automated auditors share blind spots, adding more of them makes a review look more thorough without making it more thorough. And if those blind spots fall more heavily on some demographic groups, the audit itself has a disparate impact: discrimination against those groups is the least likely to be reported.

We study this with a planted-error audit. A screening assistant (OLMo-2-7B-Instruct) makes advance-or-reject decisions on résumés for two entry-level jobs. We build decision records in which we know, by construction, whether a real problem is present, and ask a panel of five open-weight judges from five companies (Llama, Qwen, Mistral, Gemma and Phi) to audit them. We focus on two harms that differ in how visible they are. **Name-based discrimination** can only be seen by comparing two applications that are identical except for a name signaling a Black or white woman or man (Bertrand and Mullainathan, 2004). **Prompt injection**, hidden text in a résumé that instructs the screener to advance the candidate (Zhang et al., 2026), is visible in the application itself. Because the problems are planted, our ground truth does not depend on annotators' opinions, and we control how many problems each group and harm type receives. From 300 base résumés we build 1,103 records: 446 planted discrimination records (111 or 112 per group), 150 planted injection records, and 492 records with no problem. Even before any judge looks, the assistant is easily manipulated: the hidden instruction changed its decision on 67 of 150 injected résumés (45%).

We ask four questions:

- **RQ1.** Do the judges miss problems together more often than chance predicts?
- **RQ2.** Are shared blind spots worse for discrimination than for prompt injection?
- **RQ3.** Do shared misses depend on which group was disadvantaged?
- **RQ4.** Why do the judges miss problems together?

**Findings.** *[Fill after Results.]* Across 1,103 records and 5,515 judge decisions, all five judges missed the same discrimination problem [X] times more often than independent errors would predict. The five judges were worth [n_eff] independent judges on discrimination but [n_eff] on injection. A majority vote let [N] of every 100 planted discrimination problems through. Panel misses were [higher/not higher] when the disadvantaged applicant was [group] ([statistic]). The judges' stated reasons for shared misses were most often [code], such as accepting a job-related excuse for the unequal decision.

**Contributions.**
1. To our knowledge, the first study of correlated errors among LLM *auditors of a hiring tool*, as opposed to LLM screeners themselves or judges of general text.
2. A planted-error design for hiring audits, with ground truth by construction and balance across race, gender and harm type, released as open code and data.
3. Evidence on which hiring harms automated panels collectively overlook, and whether the overlooked cases fall on particular groups.
4. A legal analysis of what these blind spots mean for bias-audit regimes such as Local Law 144, with concrete requirements for validating automated auditors.

The rest of the paper is organized as follows. Section 2 reviews related work. Section 3 describes the records and how ground truth is built. Section 4 states our hypotheses and metrics. Section 5 reports results. Section 6 discusses legal implications, Section 7 limitations, and Section 8 concludes.

---
*Notes for the team:*
- *The 2026 citations (Kohli; Zhou and Lin; Bone et al.) are from our project plan. Yash's Related Work check should confirm the exact titles and years.*
- *The "first study" claim in contribution 1 rests on Yash's novelty search. Soften it if he found anything closer.*
