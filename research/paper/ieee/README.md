# IEEE conference-format paper (working draft)

`automend_ieee.tex` uses the official IEEEtran class (conference mode, two columns), black and white only.
Diagrams are vector TikZ (`fig_architecture.tex`, `fig_devl.tex`); result plots are
grayscale PDFs produced from the stored run by `backend/automend_research/claim_injection_figures.py`.

Build: `pdflatex automend_ieee && bibtex automend_ieee && pdflatex automend_ieee && pdflatex automend_ieee`
(or upload this folder to Overleaf).

## Where the numbers come from
Every number in Sections VI-B and VII-A/B comes from
`research/results/claim_injection_20261210T092751Z/` (metrics.json, sweep_per_seed_summary.json),
produced by `python manage.py run_claim_injection` (no LLM calls, deterministic, seeded).
This is a component-level verifier evaluation with scripted claims on synthetic data; it is not
end-to-end diagnostic accuracy, and the paper says so.

## Still open
- Section VII-C (end-to-end comparison A-D) needs real/controlled captures, expert labels and an LLM key.
- Boxed "[To be completed: ...]" items: research gap, extra citations, threshold sources, author details,
  acknowledgement and AI-use disclosure.
- The researcher and guide must rewrite and approve the text and disclose AI assistance as the conference requires.
