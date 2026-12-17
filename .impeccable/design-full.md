---
name: Responsible RAG
description: Answers about responsible AI, each one traced to a named source.
colors:
  forest: "#1F3A2E"
  birch: "#EEF1EC"
  ink: "#14201A"
  ochre: "#D9A21B"
  ochre-ink: "#7A5A00"
  rust: "#B5452A"
  panel: "#FFFFFF"
  trail-ground: "#E6EBE4"
  rule: "#CBD3CB"
  input-edge: "#8A988F"
  moss-text: "#4A5A51"
  rail-text: "#B9C9BE"
  ochre-wash: "#F3E4B8"
typography:
  display:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "2rem"
    fontWeight: 700
    lineHeight: 1.15
  title:
    fontFamily: "Overpass, system-ui, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    lineHeight: 1.25
  body:
    fontFamily: "Atkinson Hyperlegible, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 400
    lineHeight: 1.6
  ui:
    fontFamily: "Atkinson Hyperlegible, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 700
    lineHeight: 1.3
  data:
    fontFamily: "Atkinson Hyperlegible Mono, ui-monospace, monospace"
    fontSize: "0.875rem"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  post: "0.65rem 0.65rem 0.15rem 0.15rem"
  control: "10px"
  panel: "10px"
spacing:
  xs: "4px"
  sm: "8px"
  md: "16px"
  lg: "24px"
  xl: "40px"
components:
  button-primary:
    backgroundColor: "{colors.ochre}"
    textColor: "{colors.ink}"
    typography: "{typography.ui}"
    rounded: "{rounded.control}"
    height: "44px"
    padding: "0 20px"
  button-secondary:
    backgroundColor: "{colors.forest}"
    textColor: "{colors.birch}"
    typography: "{typography.ui}"
    rounded: "{rounded.control}"
    height: "44px"
  button-destructive:
    backgroundColor: "{colors.rust}"
    textColor: "{colors.panel}"
    rounded: "{rounded.control}"
    height: "44px"
  input:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.control}"
    height: "44px"
  trail-post:
    backgroundColor: "{colors.ochre}"
    textColor: "{colors.ink}"
    rounded: "{rounded.post}"
    size: "1.35rem"
  post-card:
    backgroundColor: "{colors.panel}"
    textColor: "{colors.ink}"
    rounded: "{rounded.panel}"
    padding: "16px"
  rail:
    backgroundColor: "{colors.forest}"
    textColor: "{colors.birch}"
    width: "280px"
---

# Design System: Responsible RAG

## Overview

**Creative North Star: "The Trail Panel"**

A park interpretive panel tells you something true and shows you where it came from. This product does the same for answers about responsible AI: every claim carries a numbered trail post, and every post leads to a named source. When no source exists, the trail is closed, and the screen says so plainly.

The world lends palette, type and one signature move; the screens stay ordinary, well-made app UI (Operate mode). No wood grain, no pictograms, no costume. Readers are the public: seniors, teens, newcomers, people with low vision. Legibility outranks expression everywhere.

**Key Characteristics:**
- A forest-green rail holds navigation on every signed-in screen; birch is the reading ground.
- Ochre is a fill that carries ink text. It marks citations and the one primary action per view.
- Rust is reserved for "trail closed" declines and errors. Nothing else is red.
- Atkinson Hyperlegible at 18px for reading; Overpass for headings. Two weights only.
- Admin screens use the same world in a dense, ruled register.

## Colors

### Primary
- **Forest** (`#1F3A2E`): the rail, auth panel and onboarding header. Text on it uses birch or rail-text (`#B9C9BE`, 7:1), never gray.
- **Ochre** (`#D9A21B`): trail posts and primary buttons, always with ink text. Never use it as text on birch; use **ochre-ink** (`#7A5A00`, 5.5:1) when ochre-coloured text is needed (the "Off the trail" notice).

### Neutral
- **Birch** (`#EEF1EC`) page ground; **panel** (`#FFFFFF`) answer panels, cards, inputs; **trail-ground** (`#E6EBE4`) the sources column; **rule** (`#CBD3CB`) hairlines; **ink** (`#14201A`) text; **moss-text** (`#4A5A51`) secondary text; **ochre-wash** (`#F3E4B8`) hover and selected rows.

### Signal
- **Rust** (`#B5452A`, 4.7:1 on birch): the no-source decline frame and icon, errors, destructive actions.

**The Closed Trail Rule.** Rust means "this was not answered from a source" or "this failed". Using it for anything decorative breaks the signal readers rely on.

Dark mode exists (forest-black ground `#101A15`, ochre becomes the primary) but light is the designed default: the use scene is reading at home or in a library in daylight.

## Typography

- **Display/Title:** Overpass 700. Page titles 2rem, section titles 1.25rem. Highway-sign lineage, read at a glance.
- **Body:** Atkinson Hyperlegible 400, 18px, line-height 1.6, measure 65 to 75ch.
- **UI:** Atkinson Hyperlegible 700 for buttons, labels, badges.
- **Data:** Atkinson Hyperlegible Mono for ids, hashes, timestamps and scores only. Numerals are tabular everywhere.

**The Two Weights Rule.** 400 and 700, nothing else. Hierarchy comes from size and space.

**The No Kicker Rule.** No eyebrow label above a heading. The heading speaks for itself.

## Layout

Signed-in screens: a 280px forest rail plus content. Chat adds a 340px "Trail of sources" column at 1280px and up; from 768 to 1279px the rail and sources become sheets; below 768px everything is one column and sources sit under each answer. Reading columns cap at about 760px; account pages at 720px; admin tables use the full width. Auth: a 40% forest panel beside the form, collapsing to a forest band on phones.

## Elevation & Depth

Flat. Separation comes from a 1px rule border and the panel-on-birch contrast. The only depth cue is the highlight ring on an active trail post or post card (2px panel gap plus 2px ink ring). No drop shadows, no glass.

## Shapes

Controls and panels: 10px radius. Trail posts: a rounded top and nearly square base, the shape of a trail marker. Pills are not used.

## Components

### Trail post (signature)
Inline after the claim it supports, glued to the preceding word and trailing punctuation so it never wraps alone. Ochre fill, ink tabular numeral, accessible name "Source n: title". Hover or focus highlights the matching post card; click scrolls to the card and marks it visited. One 160ms ease-out highlight; none under reduced motion. `[n]` always means the nth retrieved chunk, matching the card number.

### Post card
Fixed format in the sources column: post number, title (up to three lines, underline on hover), author and year, one-line cleaned excerpt, visited tick. Every card is the same shape so the column reads like a row of trail markers.

### Answer states
- **Answer:** panel with a rule border.
- **Off the trail:** answered but cited nothing. Ochre-ink signpost and "treat it with caution" line.
- **Trail closed:** no source covers it. 2px rust frame, signpost icon, plain sentence. No sources button.
- **Error:** rust frame, warning icon, names the problem and the recovery.

### Buttons and inputs
Primary ochre with ink text, secondary forest with birch text, destructive rust, outline on panel. 44px tall; 24px minimum targets for checkboxes and radios. Focus: 2px ink outline with offset (ochre on the rail).

### Rail navigation
Birch text on forest; the active item has a birch tint, a ring and an ochre dot, plus `aria-current="page"`.

### Admin tables
Ruled rows 44px high, sticky header, row hover in ochre-wash, status as small text badges (forest tint for indexed, ochre tint for processing, rust tint for errors and declines).

## Do's and Don'ts

- Do keep one ochre primary action per view.
- Do show the decline plainly; never dress a missing source up as an answer.
- Do theme browser surfaces: selection, caret, scrollbars, focus rings, underline offset.
- Don't use rust for anything but declines, errors and destructive actions.
- Don't put ochre text on birch.
- Don't add kickers, gradient text, glass, hard offset shadows or icon-heading-text card grids.
- Don't use the monospace face for anything but data.
