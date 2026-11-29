---
name: FDA Label Prescribing Q&A
description: Basel pharmaceutical modernism for a cited, label-grounded drug chat
colors:
  cobalt: "#1b3fbf"
  cobalt-deep: "#122c8a"
  cobalt-tint: "#e8edfc"
  red: "#c8230f"
  red-tint: "#fdf0ee"
  yellow: "#f5c518"
  ink: "#111111"
  ink-soft: "#474747"
  rule: "#d4d4d4"
  paper: "#ffffff"
typography:
  display:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "clamp(2.5rem, 7vw, 4.25rem)"
    fontWeight: 800
    lineHeight: 1.02
    letterSpacing: "-0.03em"
  headline:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "clamp(1.25rem, 1.1rem + 0.5vw, 1.375rem)"
    fontWeight: 500
    lineHeight: 1.4
  title:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 800
    lineHeight: 1.3
  body:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  body-dense:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 400
    lineHeight: 1.6
  label:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 600
    lineHeight: 1.5
  meta:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
    lineHeight: 1.5
  fine-print:
    fontFamily: "Archivo, system-ui, sans-serif"
    fontSize: "0.75rem"
    fontWeight: 400
    lineHeight: 1.4
rounded:
  none: "0px"
spacing:
  xs: "0.5rem"
  sm: "0.75rem"
  md: "1rem"
  gutter: "1.25rem"
  lg: "1.5rem"
  xl: "2rem"
  header: "4rem"
  column: "46rem"
components:
  button:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.label}"
    rounded: "{rounded.none}"
    padding: "0.35rem 0.9rem"
    height: "2.5rem"
  button-hover:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.paper}"
  button-header:
    backgroundColor: "{colors.cobalt}"
    textColor: "{colors.paper}"
    typography: "{typography.label}"
    rounded: "{rounded.none}"
    padding: "0.35rem 0.9rem"
    height: "2.5rem"
  button-header-hover:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.cobalt}"
  button-send:
    backgroundColor: "{colors.cobalt}"
    textColor: "{colors.paper}"
    rounded: "{rounded.none}"
    size: "3.25rem"
  button-send-hover:
    backgroundColor: "{colors.cobalt-deep}"
  button-send-disabled:
    backgroundColor: "{colors.cobalt-tint}"
    textColor: "{colors.ink-soft}"
  composer-input:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    typography: "{typography.body}"
    rounded: "{rounded.none}"
    padding: "0.85rem 1rem"
    height: "3.25rem"
  example-row:
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "0.75rem 0.5rem"
    height: "3rem"
  example-row-hover:
    backgroundColor: "{colors.cobalt}"
    textColor: "{colors.paper}"
  question:
    backgroundColor: "{colors.cobalt}"
    textColor: "{colors.paper}"
    rounded: "{rounded.none}"
    padding: "0.75rem 1rem"
  claim-lit:
    backgroundColor: "{colors.cobalt-tint}"
    textColor: "{colors.ink}"
    typography: "{typography.headline}"
  source-row:
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "0.35rem 0.5rem 0.35rem 0"
    height: "2.75rem"
  marker:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.cobalt}"
    rounded: "{rounded.none}"
    size: "2rem"
  marker-selected:
    backgroundColor: "{colors.cobalt}"
    textColor: "{colors.paper}"
  marker-flagged:
    backgroundColor: "{colors.yellow}"
    textColor: "{colors.ink}"
  marker-flagged-selected:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.yellow}"
  flag:
    backgroundColor: "{colors.yellow}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "0 0.35rem"
  status-answered:
    textColor: "{colors.cobalt}"
    typography: "{typography.meta}"
  status-caution:
    backgroundColor: "{colors.yellow}"
    textColor: "{colors.ink}"
    typography: "{typography.meta}"
    rounded: "{rounded.none}"
    padding: "0.15rem 0.5rem"
  boxed-warning:
    backgroundColor: "{colors.red-tint}"
    textColor: "{colors.ink}"
    typography: "{typography.body-dense}"
    rounded: "{rounded.none}"
    padding: "0.9rem 1rem"
  boxed-warning-heading:
    backgroundColor: "{colors.red}"
    textColor: "{colors.paper}"
    padding: "0.5rem 0.9rem"
    height: "2.75rem"
  viewer-panel:
    backgroundColor: "{colors.cobalt-tint}"
    textColor: "{colors.ink}"
    padding: "0 1.25rem 1.25rem"
  viewer-quote:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.none}"
    padding: "0.9rem 1rem"
---

# Design System: FDA Label Prescribing Q&A

## Overview

**Creative North Star: "The Basel Package Insert"**

Basel pharmaceutical modernism in the Geigy manner, applied to a chat that has to be checked against its source. Flat cobalt, white paper, black type, one grotesque, square corners. A reader in a lit ward or library, on a laptop or phone, asks one drug question, reads large claims, presses a numbered square, and confirms the quote on the label page. The theme is light only.

Hierarchy comes from size and weight. Claims are the largest running text on the page and sit directly on paper. Boxes are spent on things that must be set apart: a boxed warning, a quoted passage, an error, a caution status, a control. Color carries meaning: cobalt for the product and for evidence, red for boxed warnings, yellow for what is not confirmed.

The confirmed rejection is the grey-bubble assistant.

**Key Characteristics:**
- Flat color fields, no gradients, no cast shadows
- Square corners on every surface and control
- One family, Archivo, in weights from 400 to 800
- Numbered square markers tie each claim to its label page
- Sources set as ruled rows with section on the left and page on the right
- A cobalt masthead over a white reading column, with the evidence beside it on wide screens

## Colors

A pharmaceutical print palette: one saturated cobalt, two signal colors with fixed meanings, and a black, grey and white ground.

### Primary
- **Geigy Cobalt** (`cobalt`): the masthead, the reader's question block, the send button, links, source markers, the answered status, focus rings, the pending square, the scrollbar, and the border around a quoted passage.
- **Pressed Cobalt** (`cobalt-deep`): hover on the send button.
- **Cobalt Wash** (`cobalt-tint`): the lit claim, the evidence panel ground, and the disabled send button.

### Secondary
- **Warning Vermilion** (`red`): the frame and heading bar of an FDA boxed warning.
- **Warning Wash** (`red-tint`): the ground under boxed warning text.

### Tertiary
- **Caution Yellow** (`yellow`): unverified citations (marker, flag, viewer notice) and the three non-answered statuses (Not in Label, Drug Not in Collection, Low Confidence). It also serves as the text selection highlight and as the focus ring on the cobalt masthead.

### Neutral
- **Label Ink** (`ink`): body text, strong rules, and control borders.
- **Soft Ink** (`ink-soft`): supporting copy, placeholder, disclaimer, label metadata, pending text.
- **Hairline Grey** (`rule`): 1px dividers between rows and the page image border. It is never a text color or a fill.
- **Paper** (`paper`): the page ground, and text on cobalt or red.

### Named Rules
**The Red Is Boxed Rule.** Vermilion appears only on FDA boxed warnings. Request errors and image failures use an ink border.

**The Yellow Means Check Rule.** In content, yellow marks something the reader should not take as confirmed, and it always travels with words ("Unverified", a status name, or a notice). It is never decoration.

## Typography

**Display Font:** Archivo (with system-ui, sans-serif)
**Body Font:** Archivo (with system-ui, sans-serif)

**Character:** A single self-hosted variable grotesque (400 to 800, Latin and Latin Extended). Extrabold gives headings their poster weight; medium keeps long claims readable at size.

### Hierarchy
- **Display** (800, fluid 2.5rem to 4.25rem, 1.02, -0.03em, balanced): the empty-state heading, left-aligned.
- **Headline** (500, fluid 1.25rem to 1.375rem, 1.4, max 60ch): answer summary, claims, and the abstention sentence.
- **Title** (800, 1.125rem, 1.3): the evidence viewer heading. The masthead product name is the same role, fluid from 0.95rem, at 1.2.
- **Body** (400, 1rem, 1.5): default text, quoted passage, composer. The question block and example rows use it at 600.
- **Body Dense** (400, 0.9375rem, 1.6, max 72ch): boxed warning text. Its heading is the same size at 800.
- **Label** (600, 0.875rem): buttons and source rows (rows are 400; the page number is 600).
- **Meta** (400, 0.8125rem): label metadata. Status lines and the metadata heading are 800.
- **Fine Print** (400, 0.75rem, 1.4): the disclaimer under the composer.

### Named Rules
**The Size Before Boxes Rule.** Rank content by size and weight first. Add a frame only when the content is a warning, a quotation, a failure, a caution, or a control.

Case is written in the source text; the system applies no uppercase transform and tracks only the display size. Marker and page numbers use tabular figures.

## Layout

One centred reading column (`column`, 46rem) with a `gutter` inset of 1.25rem. The masthead, thread and composer dock share its edges. The masthead is a sticky full-width cobalt band (`header`, 4rem); the dock sticks to the bottom behind a hairline and respects the safe-area inset, with the disclaimer under the composer.

Each turn stacks with 1.25rem between parts and 1.5rem of vertical padding. Within a turn the order is: question (right-aligned, max 85% wide), boxed warnings, status, claims with their sources, follow-up action, label metadata. A newly asked question scrolls to the top.

At 68rem and wider, an open citation adds a second grid column (`minmax(26rem, 42%)`) for the evidence panel, sticky under the masthead and scrolling on its own. The masthead column stays aligned with the narrowed thread. Below 68rem the same content opens as a full-screen modal dialog: Close sits above a full-width title, and the page image keeps a 40rem minimum width so phones pan across it instead of shrinking it. The Esc hint is hidden on coarse pointers.

Touch targets run from 2.5rem (buttons) through 2.75rem (source rows, warning bar) to 3.25rem (composer and send).

## Elevation & Depth

Flat. There are no cast shadows, blurs, or gradients. Depth is carried by color fields (cobalt masthead, cobalt-wash evidence ground, white paper on top of it) and by rules. Sticky regions are opaque, and the dock is separated by a 1px hairline. The one `box-shadow` in the build is a zero-blur 0.5rem spread in cobalt wash that bleeds the lit claim past its text without moving it.

Motion is sparse and gated behind `prefers-reduced-motion: no-preference`. The evidence viewer wipes in from the right edge (0.35s, `cubic-bezier(0.16, 1, 0.3, 1)`). A 0.875rem cobalt square turns half a revolution every 1.2s on the same curve while an answer is pending. Hover and selection changes are instant; page scrolling is smooth.

## Shapes

Every corner is square (0 radius). Markers, flags, status chips, the question block and the send button are plain rectangles or squares.

Border weight signals rank: 1px hairline grey between rows; 2px ink for controls, error frames, caution chips, the top of the example list and the label metadata divider; 2px cobalt for markers and the quoted passage; 3px vermilion for boxed warnings. Focus is a 3px cobalt outline offset 2px (yellow on the masthead).

Icons are inline stroke SVGs on a 20px grid with a 2px stroke in the current color: a warning triangle, an upward send arrow, and a close/remove cross (`×`).

## Components

### Buttons
Square, bordered, and inverted on hover.
- **Secondary** (`button`): paper with a 2px ink border; hover fills ink with paper text; disabled at 50% opacity. Used for Try again, Close, and the follow-up offer.
- **Masthead** (`button-header`): transparent with a 2px paper border; hover fills paper with cobalt text; disabled at 55% opacity.
- **Send** (`button-send`): borderless cobalt square joined to the composer; deeper cobalt on hover; cobalt wash with soft ink when disabled.

### Chips & Toggles
- **Caution status**: yellow, 2px ink border, 800 weight.
- **Answered status**: bare cobalt text at 800, no fill or border. A status line reports one of the four response states and nothing else.
- **Unverified flag**: borderless yellow block at 800, inline after the source name.
- **Model toggle**: segmented 2px ink-bordered radio group above the composer (`Qwen` / `Gemini`), with the active option filled cobalt with paper text and inactive options on paper with cobalt-wash hover.
- **Follow-up context pills**: cobalt-wash chips with a 2px cobalt border above the composer showing active follow-up drug IDs, each with a `CloseIcon` button to remove that drug from context.

### Cards / Containers
There are no generic cards. The framed containers are the error row (2px ink, wraps its retry button below on narrow widths), the quoted passage (2px cobalt on paper), the viewer notice (solid yellow with the warning icon), and the boxed warning.

### Inputs / Fields
The composer dock holds the model toggle bar, any active follow-up context pills, the composer frame, and the fine-print disclaimer. The composer itself is a 2px ink frame holding a borderless auto-growing textarea (3.25rem to 10rem) and the send square. On focus the frame turns cobalt and gains a 2px cobalt outline. The caret is cobalt and the placeholder soft ink.

### Navigation
The cobalt masthead holds the product name on the left and New chat on the right. There are no other navigation items.

### Example Rows
Full-width left-aligned 600-weight rows under a 2px ink rule, separated by hairlines. Hover floods the row cobalt.

### Source Rows
A three-column button: 2rem square marker, section name, page number at the far right, separated by hairlines. Hover underlines the name. Pressing fills the marker cobalt, lights the parent claim in cobalt wash, and opens the label page. Flagged sources use a yellow marker with an ink border, inverting to ink with a yellow numeral when selected.

### Boxed Warning
A 3px vermilion frame with a solid vermilion heading bar (icon, drug, page) over warning wash. The first appearance of a drug's warning in a conversation shows in full. Later ones collapse to the red bar with an underlined Show / Hide on the right.

### Evidence Viewer
Sticky heading with Close and a hairline below, then any unverified notice, the quoted passage, an "Open full-size page" link, and the label page image at full column width on paper with a hairline border. Loading and failure states appear in the image's place.

## Do's and Don'ts

### Do:
- **Do** keep every corner square.
- **Do** rank content by size and weight before adding a frame.
- **Do** tie each cited claim to a numbered square marker, with the section on the left and the page on the right.
- **Do** pair every red or yellow signal with words.
- **Do** keep the reading column at 46rem and align new regions to its 1.25rem gutter.
- **Do** gate any animation behind `prefers-reduced-motion: no-preference`.

### Don't:
- **Don't** use vermilion for anything but FDA boxed warnings, including errors and destructive actions.
- **Don't** use yellow as decoration or as a general accent.
- **Don't** build the grey-bubble assistant: answers sit on paper, and tint appears on a claim only while its source is selected.
- **Don't** add blurred or offset shadows, gradients, or rounded corners.
- **Don't** introduce a second type family.
- **Don't** use hairline grey for text.
