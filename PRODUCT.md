# Product

<!-- impeccable:product-schema 1 -->

The open source Sweatmark app: the local dashboard in `sweatmark/static/`. Facts checked against the code on
23 December 2026. Users and scope confirmed by the owner. Sweatmark Cloud is a separate product.

## Platform

web

## Users

- **First**: runners and triathletes who are at ease with files, a terminal and MCP. They work at a computer, often
  with their AI assistant open in another window. They want the numbers and the source of each number, and can take
  a dense screen.
- **Then**: people trying the guided sandbox to see what Sweatmark does.

## Product Purpose

One local memory of the athlete's training that every AI assistant can read. The athlete imports files, reviews
sessions, keeps a goal, a plan and a diary, and decides on each suggested change.

## Positioning

An assistant can read and propose, never edit. The athlete approves all of a suggestion, part of it, or none.

## Operating Context

- Sections: Library, Plan, Diary, Progress, Export, Settings. The sandbox adds Tour.
- Runs in the browser on `127.0.0.1`, also as an installed web app. It works offline after the first launch.
- Files arrive by drag and drop, a folder, a ZIP archive or the watched inbox folder.

## Capabilities and Constraints

- Static HTML, CSS and plain JavaScript: no framework, no build step. Strict Content-Security-Policy, no inline styles
  or scripts. Fonts are bundled.
- English and Italian. Every visible string exists in both (`i18n.js`).
- No account, no telemetry. The only optional internet request is the base map, off by default.
- Assistants never receive GPS or identifiers.
- Values left out as measurement errors, estimates and missing data are always labelled.

## Brand Commitments

- The name Sweatmark ends with the orange dot. Same identity as Sweatmark Cloud and masitto.it: paper, ink, one
  orange, Inter Tight and IBM Plex Mono. Improve it, do not redesign it.
- Voice: short, concrete sentences, second person.

## Evidence on Hand

- `sweatmark --sandbox` and **Load example** give synthetic workouts, a goal, a plan and one suggestion.
- Images in `docs/` use synthetic data. There are no reviews, user counts or testimonials: do not invent them.

## Product Principles

1. What waits for a decision comes first.
2. Show the number, its unit and where it comes from. Missing is not zero.
3. Nothing changes in the goal or the plan until the athlete approves it.
4. The original data is never altered.

## Accessibility & Inclusion

Light and dark themes, full keyboard use, a name on every control, no horizontal page scroll from 320 px, reduced
motion respected.
