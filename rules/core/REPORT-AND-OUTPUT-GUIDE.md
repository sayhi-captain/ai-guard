# Reporting & Troubleshooting Output Guide (`REPORT-AND-OUTPUT-GUIDE.md`)

> Applies to all evaluation reports, comparison tables, and incident troubleshooting summaries delivered to humans.
> **Language Rule**: Output the final report in the user's language (or the local machine's language when unspecified).

---

## 1. Conclusion First, Omit Process Noise
- Lead decision-oriented evaluation and incident reports with **core conclusions and comparison tables**. Omit data-fetching steps, script details, and intermediate trial-and-error logs (attach script/data links only if traceability is needed).
- Restrict option comparisons to clean **"Current Production vs Candidate Target"** columns; never split intermediate local-fix states into parallel comparison dimensions.

## 2. Plain Language & Explicit Metrics
- Avoid obscure academic jargon or awkward literal translations; use clear domain wording immediately understood by engineers and stakeholders.
- For small samples, present **plain metric labels + absolute counts**. Whenever quoting percentages/accuracy, state the **exact numerator and denominator** right next to the number (e.g., `No-interrupt precision = 5/9 (55.56%): 5 of 9 predicted no-interrupt cases truly needed no interrupt`).
- Name table columns by business meaning (`Difference`, `Current Prod`, `Proposed`), never meta-labels. When two environments have identical code, state `Identical` directly without over-explaining.

## 3. Isolate Inactive Logic & Translate Foreign Transcripts
- **Active-State Isolation**: Verify feature switches before attributing production behavior; **never include inactive `SHADOW` / `OFF` bypass logic in production root causes or impact metrics**.
- **Translate Foreign Transcripts**: For foreign-language calls or ASR transcripts (e.g., Japanese, Hindi, English when reporting in Chinese), attach a translation in the user's language for every cited case.
- **Manual Audio Review Deliverable**: When humans must audit recordings case by case, generate a standalone HTML page with **inline click-to-play audio (not download links)** and review checkboxes.
