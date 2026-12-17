---
version: 1
slug: "frontend-src-app-chat-page-tsx"
primary_target: "frontend/src/app/chat/page.tsx"
related_targets: ["frontend/src/app/chat/[conversationId]","frontend/src/components/chat"]
---

## Direction contract

THESIS: An answer is a trail you can walk back. Every claim is marked by a numbered trail post that leads to its source. The design refuses the category default of a chat bubble thread with sources tucked into chips.

OWN-WORLD: Forest-green conversation rail (#1F3A2E). Birch reading panel (#EEF1EC). Ink text (#14201A). Ochre trail posts (#D9A21B): upright, rounded-top badges with tabular numerals, plus the primary action. Rust (#B5452A) appears only on the "trail closed" no-source decline. Overpass for display, Atkinson Hyperlegible for reading at 18px. Two weights. Source post cards share one fixed format: post number, title, author and year, one-line excerpt, visited tick. No wood grain and no pictograms.

STORY: Readers see that each sentence rests on a named source. They believe the tool because it says plainly when no source exists. They ask, follow a post to its source, and ask again.

FIRST VIEWPORT: A 280px green rail on the left holds the name, the ochre "New question" button and past questions. The centre column (max 760px) holds the question, then the answer panel with inline posts (no kicker label), with the ask box docked at its foot. A 340px "Trail of sources" column on the right holds the post cards. On a new chat with no messages, the ask box and starter questions are centred in the panel.

FORM: Park interpretive trail panel. It was 7th on my ordered list and is the assigned direction. seed:5f8e3050d1937b86. Signature interaction: hover or focus on a post highlights its card, and clicking scrolls to the card and marks it visited. Motion is a 160ms ease-out highlight; there is no bounce, and reduced motion is respected.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
