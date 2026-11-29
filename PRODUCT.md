# Prescribing Drug LLM

## Problem Definition & Scope

Every FDA-approved prescription drug has official Prescribing Information (the "package insert" or "drug label"). It is the authoritative source for:

- Indications and dosing;
- Dose adjustments in renal or hepatic impairment;
- Contraindications and boxed warnings;
- Drug interactions;
- Use in pregnancy and lactation.

These documents are hard to use at the point of care:

- **Length and density.** A single label often runs 20 to 60 pages, with critical details buried in tables or scattered across sections. A renal dose adjustment, for example, may appear in Section 2 (Dosage and Administration), Section 8 (Use in Specific Populations), and Section 12 (Clinical Pharmacology).
- **Time pressure.** Residents, pharmacists, and nurses need specific answers in seconds, not a 40-page PDF.
- **Unreliable shortcuts.** General-purpose LLMs answer drug questions confidently from training data. They can confuse similar drugs, give outdated dosing, or invent interaction details. In medication questions, a confident wrong answer is dangerous.

Target users:

- **Primary users:** medical and pharmacy students, and residents, who need fast, verifiable answers to drug questions.
- **Secondary users:** clinical pharmacists and nurses checking a specific labeling detail.

## Proposed LLM Solution

This is a Retrieval-Augmented (RAG) application built on a curated collection of public FDA Prescribing Information PDFs. A user asks a natural-language question about one drug or a pair of drugs. This model should return:

- A concise answer;
- The exact label section and page it came from;
- The quoted label text supporting each claim;
- A clear statement when the label does not address the question (for example, off-label uses).

**Planned Technical Approach**

| Component          | Planned choice                                                                                                                                                                                               |
| ------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Language           | Python                                                                                                                                                                                                       |
| PDF parsing        | _PyMuPDF_ and/or _pdfplumber_ for text and page numbers; table extraction for dosing tables; comparison of parsers as part of the project                                                                    |
| Structure recovery | Detect the standard label section headings (Indications through 17 Patient Counseling, plus Boxed Warning) and tag each chunk with drug name, section number and title, page number, and label revision date |
| Chunking           | Section-aware chunking; tables kept intact as their own chunks, serialized to Markdown                                                                                                                       |
| Embeddings         | Open-source embedding model (e.g., BGE) or an API embedding model                                                                                                                                            |
| Vector store       | ChromaDB or FAISS                                                                                                                                                                                            |
| Retrieval          | Drug-name entity recognition --> metadata filter to the relevant label(s) --> hybrid search (BM25 + dense) --> reranking                                                                                     |
| Generation         | An instruction-tuned LLM prompted to answer only from retrieved label text, cite section and page, and abstain when the label is silent                                                                      |
| Interface          | Simple Web UI with React                                                                                                                                                                                     |

**Workflow**

- The user asks a question.
- Drug names (brand or generic) are identified and mapped to the matching in the collection.
- Retrieval runs only within those labels. Section metadata boosts the most relevant sections; for example, a dosing question favors Sections 2 and 8.
- The LLM writes a grounded answer with section and page citations.
- A verification step confirms that each cited passage exists in the retrieved chunks. Unsupported statements are removed or flagged.

**Why an LLM, and why not something else?**

- **Keyword search** fails when the question uses different words from the label ("kidney failure" vs. "CrCL < 15 mL/min"). It also fails when the answer spans several sections.
- **Commercial drug database** (e.g., Lexicomp, Micromedex) are excellent but require paid subscriptions and are not open to students or under-resourced settings.
- **A standalone LLM** understands the question but is not grounded in the official label. It may hallucinate doses.
- **RAG combines the strengths of each.** The LLM interprets the question and synthesizes across sections. Retrieval guarantees every statement traces back to the official PDF. When a label is revised, the system is updated by swapping in the new PDF, with no retraining.

## Data and Knowledge Strategy

Knowledge source: FDA Prescribing Information PDFs, all publicly available.

| Source                                  | Content                                                                                                                                                                                        | Access                                     |
| --------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------ |
| DailyMed (National Library of Medicine) | Current FDA-submitted labeling for marketed drugs, downloadable as PDF                                                                                                                         | Free, public; no account or API key needed |
| Drugs@FDA                               | FDA-approved labeling PDFs, including historical versions                                                                                                                                      | Free, public                               |
| Drug selection list                     | Commonly prescribed outpatient drugs (e.g., the top 50 from a public “top prescribed drugs” ranking such as ClinCalc DrugStats), plus a few high-risk drugs (anticoagulants, insulin, opioids) | Public                                     |

**Why PDF specifically?** DailyMed also offers structured XML (SPL). I deliberately use the PDFs because they are the format clinicians actually read. Reliable extraction from them is also a real engineering problem: multi-column layouts, tables, and footnotes.

## Ethical and Risk Assessment

| Risk                                            | Why it matters here                                                                                                                                    | Mitigation                                                                                                                                                                                                                                                                                               |
| ----------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Clinical safety: wrong doses or missed warnings | A misread table or hallucinated number could lead to a medication error.                                                                               | Answers are restricted to retrieved text. The exact supporting label text is quoted for any numeric dose. The source PDF page is displayed. Boxed warnings are always surfaced when present. Dosing accuracy is evaluated separately (if possible). The system abstains when retrieval confidence is low |
| PDF parsing errors                              | Tables and multi-column layouts can be extracted incorrectly, so retrieved text may be garbled or wrong.                                               | Tables are kept as intact chunks. Table extraction is validated by hand on a sample. The original page image is shown (if possible) beside the answer so users can confirm.                                                                                                                              |
| Outdated or wrong version labels                | Labels are revised. Generic and brand versions, or different manufacturers, can differ.                                                                | The label revision date and source is stored and shown on every answer. The pipeline is re-runnable to refresh labels. The interface states which manufacturer’s label is used.                                                                                                                          |
| Over-reliance and scope misunderstanding        | The label is not the whole story. It omits off-label use, newer evidence, and patient-specific judgment, and users may treat the tool as complete.     | A persistent disclaimer marks the tool as educational and decision-support only. The system explicitly says when a question is outside the label (e.g., off-label dosing) instead of answering from general knowledge.                                                                                   |
| Bias and population gaps                        | Labels reflect the trial populations behind approval. Data in pregnancy, pediatrics, older adults, and some racial and ethnic groups is often limited. | Answers surface the "Use in Specific Populations" section and explicitly note when the label reports limited or no data for a population.                                                                                                                                                                |
| Patient privacy                                 | Users might enter patient details.                                                                                                                     | The tool is designed for general drug questions with no patient identifiers. No queries are logged.                                                                                                                                                                                                      |
