Status: review

# FE2 — UI polish (impeccable skill)

**Goal:** A light polish pass with the `impeccable` skill: critique first, then fix the top issues. No redesign.
**Owns:** `frontend/src/components/**`, `frontend/src/app/**` (styling and markup only), `frontend/src/app/globals.css`.
**Depends on:** FE1

## Acceptance criteria
- [x] The critique report is saved in Notes (top 10 issues ranked).
- [x] The top issues are fixed: accessibility (contrast, focus, labels), chat readability, citation display, empty, loading and error states, mobile layout.
- [x] No API or behaviour changes. Build and lint are clean.

## Notes
Critique (impeccable, polish pass; code review plus detector, no browser screenshots) - top 10 ranked:
1. Chat markdown unstyled: `prose` classes used but no typography plugin, so lists, headings, code and tables rendered as plain text. Fixed with `.chat-prose` in globals.css.
2. Chat `[n]` citation markers were plain text. Now `.cite-marker` pills (MessageBubble `withMarkers`, display only).
3. Citation cards: weak "Sources" label, tiny italic muted excerpt, truncated titles. Now a ruled "Sources (n)" section, 2-line titles, readable non-italic excerpts, stronger borders.
4. Admin turn detail: `[n]` markers were tiny superscripts. Now larger pill links to `#chunk-n` with aria-labels, missing chunks shown dashed red; target chunk gets ring plus tint (`.chunk-card:target`); chunk text and answer have readable size and measure.
5. Contrast: primary teal-600 (3.7:1) used for small text and white-on-primary; muted-foreground and destructive were also under 4.5:1. Light tokens darkened (primary #0F766E, muted-foreground #556275, destructive #E11D48); dark mode unchanged.
6. Headings used undefined `--font-fraunces`, so they fell back to Georgia. Now `var(--font-display)`.
7. No global keyboard focus style for bare buttons and links: added `:focus-visible` outline, themed selection colour.
8. Admin loading and error states were unmarked plain text: added role=status/alert, boxed error on turn detail.
9. Reaction buttons lacked `aria-pressed`; admin nav lacked `aria-current`; streaming indicator lacked role=status.
10. Mobile: bubbles slightly wider on small screens, admin main padding p-4 on mobile.
Left: no per-page redesign of onboarding/settings/profile (no defects found by review that justify it); no screenshots taken (dev server not run).
Verification: `npx tsc -b`, `npm run lint`, `npm run build` clean; impeccable detect on changed files: no findings.
