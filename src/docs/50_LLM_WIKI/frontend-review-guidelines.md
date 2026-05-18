---
title: "Frontend Review Guidelines — Claude Opus UX/Visual Review Criteria"
created: "2026-05-02"
updated: "2026-05-02"
status: draft
type: llm-wiki
tags: [llm-wiki, frontend, review, ux, accessibility, claude-opus, opencode]
source: "SCAFFOLD internal — derived from modern frontend best practices, WCAG 2.1, and SCAFFOLD design values"
author: "DeepSeek Coder (Documentation Specialist)"
version: 1
chunkable: true
importance: core
---

# Frontend Review Guidelines — Claude Opus UX/Visual Review Criteria

> Detailed review criteria for Claude Opus when evaluating frontend/UI implementations.
> These guidelines are built into the `-FrontendReview` preamble of `invoke_claude_opus_advisor.ps1`.

---

## Review Criteria

### 1. Visual Design

| Check | Pass Criteria |
|-------|---------------|
| Layout hierarchy | Content follows logical visual hierarchy (F-pattern, Z-pattern, or natural reading order). Most important elements are most prominent. |
| Spacing & rhythm | Consistent spacing system (4px/8px grid). No uneven margins/padding between related elements. Breathing room around content blocks. |
| Typography | Font sizes follow a scale (1.25 or 1.333 ratio). Line height ≥ 1.5 for body text. Maximum line length ≤ 75 characters for readability. |
| Color harmony | Colors follow a coherent palette. Sufficient contrast between foreground/background. No pure gray on colored background without considering luminance. |
| Consistency | Same patterns used for same types of content (buttons, cards, modals, form fields). No visual fragmentation. |
| Whitespace | Generous use of negative space to separate content groups. Not everything needs a border — use spacing first. |
| Imagery/icons | Icons are consistently sized and styled. Images have proper aspect ratios. No stretched or pixelated imagery. SVG preferred for icons. |

### 2. Usability & Interaction

| Check | Pass Criteria |
|-------|---------------|
| Task flow clarity | Can a new user complete the primary task in ≤ 3 clicks/actions? Is the next action obvious? |
| Affordance | Interactive elements look clickable (buttons, links, cards). Cursor changes appropriately. Hover states exist for all interactive elements. |
| Feedback | Actions produce visible feedback within 100ms (button press→visual change). Form submission shows loading state. Errors are surfaced immediately. |
| Discoverability | Navigation is self-evident. Critical actions are not hidden behind hover-only or obscure icons. |
| Navigation logic | Back/forward browser buttons work as expected. Active state is visible. Breadcrumb trails for deep navigation. |
| Form design | Labels are visible, not placeholder-only. Error messages appear next to the field, not in a toast. Validation happens on blur or submit. |
| Undo support | Destructive actions have confirmation dialogs. Undo option available where feasible. "Are you sure?" is a last resort — prefer undo. |

### 3. Accessibility (WCAG 2.1 AA minimum)

| Check | Pass Criteria |
|-------|---------------|
| Color contrast | Text ≥ 4.5:1 for small text, ≥ 3:1 for large text (18px bold or 24px regular). Non-text elements (icons, borders) ≥ 3:1. |
| Keyboard navigation | All interactive elements reachable via Tab. Focus order follows visual order. No keyboard traps. |
| Focus indicators | Visible focus ring (≥ 2px, contrast ratio ≥ 3:1 against adjacent background). Never `outline: none` without replacement. |
| Screen reader support | Semantic HTML (`<nav>`, `<main>`, `<button>`, `<h1-h6>`). ARIA labels where semantic HTML is insufficient. Alt text on all images. |
| ARIA usage | ARIA attributes used correctly — no redundant roles, no missing required children, no broken references (`aria-labelledby` pointing to nonexistent IDs). |
| Touch targets | ≥ 44×44px minimum for all interactive elements. Adequate spacing between tappable targets. |
| Text scaling | Content reflows without loss at 200% zoom. No horizontal scroll at 400% zoom (1280px viewport). |

### 4. Responsive Behavior

| Check | Pass Criteria |
|-------|---------------|
| Mobile-first | Layout works down to 320px width. Content is never cut off. |
| Breakpoints | Smooth transition between breakpoints. No jarring jumps or overlapping elements. |
| Touch vs. pointer | Touch-friendly spacing on mobile. Hover-only interactions have tap fallbacks. Swipe/gesture interactions have button alternatives. |
| Content reflow | Text wraps correctly. Images scale with container. Tables convert to stacked cards on mobile. |
| Horizontal overflow | No horizontal scrollbar on any common device width (320px–1920px). |

### 5. Target User Fit

| Check | Pass Criteria |
|-------|---------------|
| Language choice | Thai/English choice matches user expectation. If Thai: use formal/semi-formal register (not machine-translated, not overly casual). |
| Cultural appropriateness | Color choices respect cultural meanings (e.g., red for delete in Thai context is acceptable but avoid exclusively Western metaphors). |
| Tone | Professional but not cold. Helpful but not patronizing. Error messages should apologize and guide, not blame. |
| Reading level | Copy is understandable by the target audience. Technical terms are explained or avoidable. |
| Domain terminology | Uses correct domain vocabulary (e.g., civil engineering: กำลังรับแรงอัด, not just "strength"). Glossary or tooltip for uncommon terms. |

### 6. Error, Empty, Loading States

| Check | Pass Criteria |
|-------|---------------|
| Loading state | Skeleton screens preferred over spinners for content layout. Loading indicator is visible within 200ms. No flash-of-empty-content. |
| Empty state | Empty lists/tables show helpful guidance ("No items yet. Create your first one by..."). Not just a blank page. |
| Error state | Error messages are specific and actionable ("Connection lost. Check your internet and retry." — not just "Error 500"). |
| Timeout handling | Long operations (> 10s) show progress. User can cancel or retry. |
| Optimistic UI | For non-critical updates, update UI immediately and reconcile on server response. Roll back gracefully on failure. |

### 7. Trust & Performance Perception

| Check | Pass Criteria |
|-------|---------------|
| Perceived performance | Skeleton screens > spinners. Immediate response to user action (< 100ms). |
| Confirmation on destructive | Delete/remove actions show confirmation with what will be lost. Clear "Cancel" and "Confirm" labels. |
| Error clarity | Technical errors are translated to user-facing messages. Never show raw stack traces or SQL errors to users. |
| Consistency breeds trust | Same pattern used throughout builds user confidence. Random variations in positioning/styling erodes trust. |

---

## Output Contract

When invoked with `-FrontendReview`, Claude Opus MUST return structured feedback:

```
VERDICT: PASS|FAIL|NEEDS_EVIDENCE

REQUIREMENT TRACE:
- R1: PASS|FAIL|NEEDS_EVIDENCE — evidence used or missing proof

UX ISSUES FOUND:
- [CRITICAL] area — description — suggested fix
- [WARNING] area — description — suggested fix
- [INFO] area — description — suggested fix

REQUIRED NEXT EVIDENCE:
- screenshot, DOM assertion, network trace, accessibility report, or "none"

RECOMMENDATIONS:
- recommendation 1
- recommendation 2

SUMMARY: one paragraph summarizing the UX/visual review.
```

### Severity Levels

| Level | Meaning | Action Required |
|-------|---------|----------------|
| **CRITICAL** | Blocks user task, WCAG 2.1 AA failure, broken layout on target device, data loss risk, completely unusable flow | Must fix before acceptance |
| **WARNING** | Significant usability friction, accessibility gap (below AAA but above AA), inconsistent design with rest of app, confusing copy, poor responsive behavior | Should fix before acceptance |
| **INFO** | Polish suggestion, minor inconsistency, nice-to-have improvement, non-blocking optimization | Can defer, but document |

### PASS/FAIL/NEEDS_EVIDENCE Rules

- **PASS** if no CRITICAL or WARNING issues remain and the review packet includes visual/runtime evidence for the target flow. INFO-level findings may remain.
- **FAIL** if any CRITICAL or WARNING issue exists.
- **FAIL** if the component/page is completely missing error/empty/loading states that are required for its functionality.
- **NEEDS_EVIDENCE** if the prompt does not include enough screenshot, DOM, network, accessibility, or browser evidence to judge a frontend/UI change.
- **NEEDS_EVIDENCE** if the UI depends on backend data but the packet contains only mocked component evidence while claiming live behavior.

---

## Relationship to GPT Reviewer

| Dimension | GPT Reviewer | Claude Opus (Frontend Review) |
|-----------|--------------|-------------------------------|
| **Reviews** | Code logic, correctness, security, completeness | Visual design, UX, accessibility, target-user fit |
| **Fail means** | The code is incorrect, incomplete, or insecure | The UI is unusable, inaccessible, or visually broken |
| **Overlap** | If a UI bug is caused by logic error → GPT catches it. If a UI bug is caused by visual/UX choice → Opus catches it. | |
| **Conflict** | If both FAIL, fix logic first (GPT domain), then visual. If GPT passes but Opus fails, fix visual only. | |

---

## Related Notes

- [[claude-opus-operating-contract]] — Claude Opus overall operating contract
- [[gpt-reviewer-operating-contract]] — GPT Reviewer operating contract (logic counterpart)
- [[SECOND_BRAIN_AGENT_OS]] — Agent OS master operating model
