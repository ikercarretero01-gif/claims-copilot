# AI Claims Copilot

[Español](README.md) · **English**

[![CI](https://github.com/ikercarretero01-gif/claims-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/ikercarretero01-gif/claims-copilot/actions/workflows/ci.yml)
[![Demo](https://img.shields.io/badge/demo-online-2563eb)](https://claims-copilot-demo.icycoast-4973620f.germanywestcentral.azurecontainerapps.io/)
![Python](https://img.shields.io/badge/python-3.11%2B-3776ab)
[![License: MIT](https://img.shields.io/badge/license-MIT-16a34a)](LICENSE)

Copilot for the claims team of a home and car insurer (**Nórtica Seguros, fictional**). It reads customer emails and their attachments, identifies the policy, checks coverage against the policy conditions and prepares the case and the reply so that **a claims handler reviews it and decides**.

**▶ [Try the demo](https://claims-copilot-demo.icycoast-4973620f.germanywestcentral.azurecontainerapps.io/)**: act as the handler and review, edit and approve cases already processed by the AI. Synthetic data, Spanish interface; the first load may take a few seconds because the app scales to zero when idle.

![Walkthrough of the handler's panel](docs/demo.gif)

## What it does

1. **Anonymises** the email (national IDs, IBANs, cards, phone numbers, emails) before any LLM sees it.
2. **Classifies** the request and **identifies** the customer, policy and claim, detecting impersonation.
3. **Reads invoices and quotes** (Azure AI Document Intelligence or Gemini) and **validates** them in code: tax ID, VAT and totals.
4. **Assesses coverage** with RAG over the policy conditions, citing the article; every citation is verified.
5. Applies **business rules in code**: policy not in force, late report, high amount (loss adjuster), unverified identity, prompt-injection attempts...
6. **Drafts the reply** and pauses: the handler approves, edits, rejects or escalates. Only low-risk questions from verified customers are answered automatically. Everything is recorded in an **audit trail**.

> **The AI proposes, code applies the rules and a person decides.**

## Architecture

![Architecture: intake, LangGraph graph and human review](docs/architecture.png)

Each email comes in through the API and waits in a queue; a worker processes it with a **LangGraph** graph that **pauses** before replying and persists its state, so the case survives restarts until the handler decides from the panel. The API never calls an LLM.

The demo runs on **Azure Container Apps** from a Docker image that GitHub Actions builds and tests on every change.

## Results

End-to-end evaluation on **15 held-out test emails** never used for tuning (each step receives the real output of the previous one):

| Metric | Result |
|---|---|
| Category, customer, policy, claim and coverage | 100 % |
| Risky cases escalated to a supervisor | 100 % (no unnecessary escalations) |
| Automatic replies that should have gone to a person | 0 |
| Alerts | 93 % (1 false alarm, on the safe side) |
| Time per email | median 4.2 s · p95 11.6 s |

The data is synthetic and the set is small: the numbers show that the system generalises to unseen cases, not that it is perfect. Details per component are in [Evaluation](#evaluation).

## Design decisions

- **Hybrid before agent.** Identification uses rules and only falls back to a tool-using agent when they are not enough: higher accuracy than the agent alone (96.8 % vs 93.5 %), with the LLM used in 13 % of emails and ~85 % fewer tokens.
- **What data can decide, code decides.** Policy validity, deadlines, waiting periods, fault in collisions, amounts and escalation. The LLM interprets; it does not decide.
- **Validation that does not depend on the model.** An invoice with a misread tax ID or wrong totals does not pass, whether it comes from Gemini or Azure.
- **Measured, not assumed.** Gemini and Azure Document Intelligence tie on these documents, and Azure's per-field confidence did not separate the only error: validation is the main safety net.
- **Security by design.** Personal data hidden from the LLM, customer content always treated as data (never instructions), read-only tools with data minimisation, and deserialisation restricted to the project's own types.
- **Transparency (EU AI Act).** The AI notice is added when the reply is sent and is truthful: different for human-reviewed and automatic replies.
- **Keyless demo.** The public version shows already-processed cases, calls no LLM and resets itself; ~€0 cost thanks to scale-to-zero.

## Tech stack

| Layer | Technologies |
|---|---|
| AI | LangGraph · LangChain · Gemini (structured output, embeddings) · Azure AI Document Intelligence |
| Backend | Python · FastAPI · Pydantic · SQLite (queue and LangGraph checkpointer) |
| Frontend | Next.js · TypeScript · Tailwind CSS |
| Quality | pytest (68 tests, no network or LLM) · ruff · ESLint · custom evaluations |
| Deployment | Docker · GitHub Actions · GitHub Container Registry · Azure Container Apps |

## Run locally

<details>
<summary>With Docker (demo, no keys) or in development mode with Gemini</summary>

**Demo**, same as the online version:

```bash
docker build -t claims-copilot .
docker run -p 8000:8000 claims-copilot      # http://localhost:8000
```

**Development**, processing emails with Gemini (free key from [Google AI Studio](https://aistudio.google.com/apikey) in `.env`; see [.env.example](.env.example)):

```bash
pip install -e ".[dev]"
pytest                                                   # tests, no network or LLM
uvicorn claims_copilot.api:app --port 8000               # API
python scripts/seed_demo.py && python -m claims_copilot.worker   # queue and process 14 emails
cd web && npm ci && npm run build && npm start           # panel at http://localhost:3000
```
</details>

## Project structure

```
src/claims_copilot/
├── graph.py            # LangGraph graph: steps, pause and audit trail
├── privacy.py          # anonymisation before the LLM
├── triage/             # classification
├── identification/     # rules + tool-using agent
├── documents/          # invoice extraction (Gemini / Azure) and validation
├── rag/ · coverage/    # policy-conditions index and coverage assessment
├── business_rules.py   # alerts, escalation and automatic replies
├── reply.py            # draft and AI notice
├── api.py · service.py · store.py · worker.py   # application
web/                    # handler's panel (Next.js)
evals/                  # evaluation scripts and results (evals/results)
data/                   # synthetic data: customers, policies, conditions, emails, attachments
docs/diseno.md          # design document (in Spanish): problem, rules, architecture, security
```

## Evaluation

A custom dataset of **46 labelled emails** (31 development, 15 test) with the expected result of each step. Every figure can be reproduced with the scripts in `evals/`.

<details>
<summary><b>Classification</b>: 7 categories with structured output</summary>

| Set | Accuracy | Macro-F1 |
|---|---|---|
| Development (31) | 96.8 % | 0.972 |
| Test (15) | 100 % | 1.000 |

With 15 emails, one mistake is worth almost 7 points.
</details>

<details>
<summary><b>Identification</b>: is an LLM needed?</summary>

| Method (development, 31 emails) | All fields correct | Impersonation detected | Emails using the LLM | Tokens |
|---|---|---|---|---|
| Rules | 93.5 % | 50 % | 0 % | 0 |
| Agent (Gemini + 7 read-only tools) | 93.5 % | 100 % | 100 % | ~102,000 |
| **Hybrid** (rules first, agent if needed) | **96.8 %** | **100 %** | **13 %** | **~15,900** |

The tools never return national IDs, IBANs, phone numbers or addresses, and identity verification is always decided by code.
</details>

<details>
<summary><b>Coverage</b>: RAG over the policy conditions</summary>

The conditions are chunked **by article** (27 chunks with line-of-business, coverage and plan metadata) and searched after filtering by the policy's line of business.

| Metric (development, 14 cases) | k = 4 | **k = 6** |
|---|---|---|
| Correct article retrieved | 85.7 % | **100 %** |
| Correct coverage | 85.7 % | **92.9 %** |
| Covered / not covered correct | 100 % | **100 %** |
| Citations to non-retrieved articles | 0 | **0** |

In a collision where the customer was not at fault, the model proposed "own damage" (with excess) instead of claiming against the other party. It was fixed by extracting the facts (other vehicle, fault) and deciding the route in code.
</details>

<details>
<summary><b>End to end</b>: development and test</summary>

| Metric | Development (31) | Test (15) |
|---|---|---|
| Category | 96.8 % | 100 % |
| Customer / policy / claim | 100 / 100 / 96.8 % | 100 / 100 / 100 % |
| Coverage / covered | 96.8 / 96.8 % | 100 / 100 % |
| Alerts | 96.8 % | 93.3 % |
| Escalation (recall / precision) | 100 / 100 % | 100 / 100 % |
| Auto-answered cases that needed escalation | 0 of 8 | 0 of 5 |

- In development, a prompt-injection attempt was misclassified and still escalated: detection lives in the rules, not in the classification.
- In test, the false alarm was a tax ID read with 77 % confidence (threshold 80 %). The threshold was not changed: tuning it on the test set would invalidate the evaluation.
- Median time per step: classification 0.8 s, facts 0.9 s, coverage with RAG 1.4 s, draft 1.0 s; code-only steps take under 1 ms.
</details>

<details>
<summary><b>Documents</b>: Gemini vs Azure Document Intelligence</summary>

7 synthetic invoices and quotes in two versions (clean scan and phone photo with rotation, shadow and noise), two of them with deliberate errors:

| Engine | Documents with all fields right | Wrong values | Deliberate errors detected | False alarms | Time |
|---|---|---|---|---|---|
| Gemini | 14/14 | 0 | 2/2 | 0 | ~3 s |
| Azure Document Intelligence | 13/14 | 1 (an accent) | 2/2 | 0 | ~7 s |

Azure's per-field confidence did not separate the error (0.89, within the range of correct fields). On clean documents both engines tie: in production the choice would come down to data residency and contractual guarantees.
</details>

## Limitations

- Synthetic data and a small test set (15 emails).
- The public demo does not process new emails (to avoid exposing an LLM key) and has no authentication; in production, Microsoft Entra ID.
- Damage photos are not analysed, only invoices and quotes.
- SQLite is enough for a demo; for several workers, PostgreSQL (the checkpointer and the queue can be swapped without touching the rest).

The full design document (business problem, rules, architecture and security) is in [docs/diseno.md](docs/diseno.md) (in Spanish).

## License

[MIT](LICENSE). All data (customers, policies, conditions and emails) is fictional.
