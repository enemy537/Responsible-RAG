# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Members of the public with varied backgrounds (for example seniors, teens, newcomers) who want to understand responsible AI: privacy, surveillance, biometrics, trustworthy and fair AI. They read in their own time, mostly without technical training. At onboarding they can share a profile so answers are explained in a way that fits them.

Secondary audience: the research team (admins) who curate the knowledge base and review conversations through the admin area (sources, users, turn traces, feedback, alerts).

## Product Purpose

A chatbot that answers questions about responsible AI **only from a curated knowledge base of Canadian academic sources**, cites every claim, and says plainly when it has no source. Success means a reader gets an answer they can trust and check, at a reading level that fits them, and the research team can see exactly what was retrieved and why each answer was given.

## Positioning

Grounded, cited answers. Every claim carries a numbered citation to a source in the curated knowledge base. When nothing relevant is found, the assistant declines instead of answering from general knowledge. A general-purpose chatbot cannot truthfully make that promise. Profile-adapted explanation is secondary to grounding.

## Operating Context

- Users: register (email/password or Google), go through onboarding (welcome, privacy consent, optional profile), then chat. They can rate answers and send feedback.
- Admins: upload sources (PDF, text, web pages, audio/video via multipart upload; raw files are not kept, only a reference), manage the catalogue, review turn traces (question, retrieved chunks with scores, answer with linked citations, guardrail flags, latency), watch alerts and feedback.
- Runs locally (Docker, local models) and on AWS (serverless). Part of a University of Calgary research project.

## Capabilities and Constraints

- Answers come from retrieval plus reranking over the knowledge base. Citations `[n]` refer to the nth retrieved source, and invalid citations are removed by guardrails.
- Out-of-scope questions get a deterministic decline.
- Consent: research-data consent gates the research export. Admins always see the full turn content in the review screens.
- Chat-history consent controls whether a conversation is stored long-term or only briefly.
- **Bilingual EN/FR is required.** The current UI is English-only, so FR support is an open gap. New UI copy must be written so it can be translated (no text baked into images, no concatenated strings).

## Brand Commitments

- University of Calgary branding must appear and follow UofC brand rules. The current app does not yet show UofC identity; the official assets and brand guidelines are still to be supplied, so do not imitate or recreate the UofC logo.
- Existing product name: "Responsible RAG". Existing mark: `frontend/public/logo.svg`.
- The team is the **AI2Lab** (https://uofc-ai2lab.github.io/) at the **University of Calgary**, funded by the **New Frontiers in Research Fund (NFRF), Exploration** project "Artificial Intelligence for Health Care: A Transdisciplinary Approach Towards Health Equity" (PI Dr. Mariana Bento). Name both AI2Lab and the University of Calgary wherever the team is credited (sign-in rail, `/about`). Do not recreate the AI2Lab logo either; use its name as text.

## Evidence on Hand

- Knowledge base: 73 academic sources (about 6.4k chunks) plus 51 profile sources, all in the local Qdrant store.
- No testimonials, user counts, or evaluation claims exist yet. Do not invent them. Model evaluation results will live in `docs/architecture/eval-results.md`.

## Product Principles

1. **Grounded or silent.** Never present an unsourced claim. A clear decline beats a confident guess.
2. **Citations are first-class content.** They are visible, numbered and traceable to their source, not a footnote afterthought.
3. **Plain language for varied readers.** Explain for the person reading, without talking down to them.
4. **Consent is explicit and protocol-bound.** Consent and privacy wording follow the research ethics protocol. Don't change it without the research team's approval.
5. **Traceable for the researchers.** Every answer can be audited from question to retrieved evidence to cited answer.

## Accessibility & Inclusion

- WCAG 2.2 AA is the minimum for every screen, in both light and dark mode.
- Audiences include seniors and readers with lower digital literacy. Keep text readable, targets large, and flows forgiving.
- English and French must both be supported (see Capabilities and Constraints).
