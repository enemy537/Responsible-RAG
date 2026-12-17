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

<!-- impeccable:design-map -->
Name: Responsible RAG
Colors: primary: forest #1F3A2E; neutral: birch #EEF1EC; signal: rust #B5452A; primary: ochre #D9A21B; primary: ochre-ink #7A5A00; neutral: ink #14201A; neutral: panel #FFFFFF (+6 more in the sidecar)
Fonts: Overpass (display, title); Atkinson Hyperlegible (body, ui); Atkinson Hyperlegible Mono (data)
Spacing: xs 4px, sm 8px, md 16px, lg 24px, xl 40px
Radius: post 0.65rem 0.65rem 0.15rem 0.15rem, control 10px, panel 10px
North Star: "The Trail Panel"
Rules:
- The Closed Trail Rule. Rust means "this was not answered from a source" or "this failed".
- The Two Weights Rule. 400 and 700, nothing else.
- The No Kicker Rule. No eyebrow label above a heading.
Don't:
- Don't use rust for anything but declines, errors and destructive actions.
- Don't put ochre text on birch.
- Don't add kickers, gradient text, glass, hard offset shadows or icon-heading-text card grids.
- Don't use the monospace face for anything but data.
Do:
- Do keep one ochre primary action per view.
- Do show the decline plainly; never dress a missing source up as an answer.
- Do theme browser surfaces: selection, caret, scrollbars, focus rings, underline offset.
Full: .impeccable/design-full.md (read a section when you need its detail)
