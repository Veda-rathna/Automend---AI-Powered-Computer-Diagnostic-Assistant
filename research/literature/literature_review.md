# Literature review (working notes)

Status: **starter set only, 12 entries, not a comprehensive review.** Every entry in
`references.bib` was checked on 2026-12-10 against a proceedings, publisher, arXiv or
institution page (links in `literature_matrix.csv`). Bibliographic details marked
`TODO-verify` in the .bib were not confirmed and must be checked before submission.

The "key point" column is deliberately empty. Claude found and verified that these
papers exist and where they were published; it did **not** read the full papers, so
it must not summarise their findings in the manuscript. The researcher must read each
paper and write that column.

## Peer-reviewed vs preprint

| Peer-reviewed | Preprint only (as verified) |
|---|---|
| ReAct (ICLR 2023), Multiagent debate (ICML 2024), Hallucination survey (ACM CSUR 2023), SelfCheckGPT (EMNLP 2023), Chain-of-Verification (Findings ACL 2024), Ahmed et al. (ICSE 2023), RCACopilot (EuroSys 2024), Botezatu et al. (KDD 2016), Carvalho et al. (C&IE 2019) | AutoGen (arXiv 2308.08155; ICLR 2024 listing to verify), LLM-agent survey (arXiv 2309.07864), Doshi-Velez & Kim (arXiv 1702.08608) |

## Themes and gaps still to search

1. LLM agents and multi-agent frameworks (have 4). **Missing:** specialist-agent role decomposition papers, agent evaluation benchmarks.
2. Hallucination and verification (have 3). **Missing:** retrieval/evidence-grounded attribution and fact-checking work, rule-based or symbolic verifiers of LLM output.
3. LLMs for IT operations / AIOps (have 2, both cloud incidents). **Missing:** an AIOps survey, end-user / desktop troubleshooting with LLMs, log-based anomaly detection.
4. Hardware and predictive maintenance (have 2). **Missing:** SMART studies from large fleets, thermal/GPU fault studies, PC-level diagnostic tools.
5. Explainability and decision support (have 1). **Missing:** human-in-the-loop decision support, abstention/selective prediction.
6. Evaluation statistics (none yet). Needed to cite McNemar, Wilcoxon, bootstrap, Wilson interval sources.

## Novelty claim

No claim that AutoMend is "the first" framework of its kind may be made. This starter
set cannot support it. A systematic search (e.g., Scopus, IEEE Xplore, ACM DL, Google
Scholar with a documented query string and dates) is required first.
