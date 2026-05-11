# SCAFFOLD Design System

> **Format:** Stitch DESIGN.md (extended) — Drop into project root, AI agents read it.
> **Companion to:** `SCAFFOLD_FRONTEND_HANDOFF.md` (architecture) + `SCAFFOLD_COMPONENT_LIBRARY.md` (components)
> **Mood:** Night Engineer — dark navy canvas, amber desk-lamp accent, CAD-native feel
> **Version:** 1.0 (2026-05)

---

## 1. Visual Theme & Atmosphere

SCAFFOLD's interface is built for **engineers who work long sessions** on residential building information modeling. The experience is built on a **deep navy canvas** (`#0F172A`) with a **warm amber accent** (`#F59E0B`) that evokes a desk lamp glowing over blueprint drawings late at night. Every surface, every shadow, every accent serves one purpose: **reduce eye fatigue while maintaining engineer-grade clarity**.

This is **not** a marketing site. This is **not** a productivity tool. This is a **professional CAD-grade workspace** that takes inspiration from Figma's properties palette, VS Code's editor chrome, and Revit's panel hierarchy — adapted for Thai residential BIM with AI assistance.

The atmosphere intentionally avoids three things common in modern web apps:

- **Pure black backgrounds** (too harsh, causes halation around text)
- **Saturated brand colors as primary chrome** (distracting in long sessions)
- **Pastel/editorial palettes** (feels weightless for engineering work)

Instead, SCAFFOLD uses:

- **Slate-navy hierarchy** (`#0F172A` → `#1E293B` → `#334155`) for surfaces — three steps of warmth without ever reaching pure black
- **Amber as signature accent** (`#F59E0B`) used scarcely — only on primary CTAs, brand moments, and active tool indicators
- **Color-coded data semantics** — green/amber/red/purple/blue carry meaning (status, discipline) and are never decorative
- **Inter for UI, JetBrains Mono for numerics, Sarabun for Thai** — three fonts, three voices, no marketing fonts

The result feels like **a tool you'd find on the desk of a senior engineer at midnight, not a SaaS product page**.

### Key Characteristics

- **Dark-first by design** — light mode exists but secondary
- **Amber accent scarcity** — used like a precious metal, never decorative
- **Three-surface hierarchy** — `#0F172A` canvas, `#1E293B` panel, `#334155` border/divider
- **Semantic color** — every color carries meaning; nothing is purely aesthetic
- **JetBrains Mono everywhere data lives** — dimensions, values, counts, IDs
- **Sharp 4-6px radii** — borders are visible structure, not decorative softening
- **Compact spacing** — engineers want information density, not whitespace
- **Status stripes** — 3-4px left accent bars are the signature pattern for property fields

---

## 2. Color Palette & Roles

### 2.1 Surface Hierarchy

The three core surface tones form the spatial backbone. Every container exists at exactly one of these levels.

| Token | Hex | Role |
|---|---|---|
| `surface.canvas` | `#0F172A` | Page background — the deepest navy |
| `surface.panel` | `#1E293B` | Cards, sidebars, top bar — primary panel surface |
| `surface.elevated` | `#1E293B` | Same as panel; depth comes from border, not fill |
| `surface.input` | `#0F172A` | Input field background (recessed into canvas) |
| `surface.hover` | `#243349` | Hover state on panel surfaces |
| `surface.selected` | `#1E3A5F` | Selected row/item — subtle blue tint |
| `surface.divider` | `#334155` | All borders, separators, dividers |
| `surface.divider-strong` | `#475569` | Emphasis borders (active, focused) |

### 2.2 Text Hierarchy

| Token | Hex | Role |
|---|---|---|
| `text.primary` | `#F8FAFC` | Headings, primary content, white-warm |
| `text.secondary` | `#CBD5E1` | Body, descriptions |
| `text.tertiary` | `#94A3B8` | Labels, metadata, hints |
| `text.muted` | `#64748B` | Disabled, placeholder, watermark |
| `text.inverse` | `#0F172A` | Text on amber backgrounds (contrast) |

### 2.3 Brand Accent (Use Scarcely)

| Token | Hex | Role |
|---|---|---|
| `accent.primary` | `#F59E0B` | Primary CTA, active tool, brand highlight |
| `accent.primary-hover` | `#FBBF24` | Hover state on amber elements |
| `accent.primary-pressed` | `#D97706` | Active/pressed state |
| `accent.glow` | `rgba(245, 158, 11, 0.15)` | Soft amber halo for focus rings |

**Usage rule:** Amber appears no more than **2-3 times per visible viewport**. If it appears more, demote some to white/gray.

### 2.4 Status Colors (Property\<T\> Pattern)

These are the **semantic colors** for the Property\<T\> system. Every data field uses one. They are **never decorative**.

| Status | Stripe | Background (subtle) | Text/Icon | Role |
|---|---|---|---|---|
| `confirmed` | `#4ADE80` | `rgba(74, 222, 128, 0.08)` | `#4ADE80` | User-set or engineer-approved |
| `default` | `#FCD34D` | `rgba(252, 211, 77, 0.08)` | `#FCD34D` | System default value |
| `unknown` | `#F87171` | `rgba(248, 113, 113, 0.08)` | `#F87171` | Missing/required value |
| `engineer-only` | `#C084FC` | `rgba(192, 132, 252, 0.08)` | `#C084FC` | Engineer signoff required |
| `calculated` | `#60A5FA` | `rgba(96, 165, 250, 0.08)` | `#60A5FA` | Auto-derived value |

The **3px or 4px left stripe** is the signature pattern. Background tints are extremely subtle (8% alpha) — the stripe carries the weight.

### 2.5 Discipline Colors (Filter Layer)

Used for discipline filters in Canvas, document group headers, and badges. **Distinct from status** — these signal *which engineering domain*.

| Discipline | Hex | Notes |
|---|---|---|
| `discipline.architecture` | `#94A3B8` | Slate — neutral baseline (most common) |
| `discipline.electrical` | `#F59E0B` | Amber — energy/light association |
| `discipline.sanitary` | `#38BDF8` | Sky blue — water/fluid association |
| `discipline.civil` | `#FB923C` | Orange — earth/structure association |

### 2.6 Functional Colors

| Token | Hex | Role |
|---|---|---|
| `func.success` | `#22C55E` | Validation passed, save success, "live" indicators |
| `func.warning` | `#F59E0B` | Caution, deprecation, "stale" indicators |
| `func.danger` | `#EF4444` | Error, destructive action, validation failed |
| `func.info` | `#3B82F6` | Informational notices, calculated fields |

### 2.7 Property Field Components (Reference Hex)

Used by `<PropertyField>` and related components throughout the app. These are not new colors — they are **mappings from status → component visual treatment**.

```
Confirmed:
  stripe:     #4ADE80
  bg-fill:    rgba(74, 222, 128, 0.08)
  border:     #1E293B  (matches panel — invisible until hover)
  icon:       #4ADE80
  
Default:
  stripe:     #FCD34D
  bg-fill:    rgba(252, 211, 77, 0.08)
  border:     #1E293B
  icon:       #FCD34D
  
Unknown:
  stripe:     #F87171
  bg-fill:    rgba(248, 113, 113, 0.08)
  border:     rgba(248, 113, 113, 0.3)  (visible — needs attention)
  icon:       #F87171
  
Engineer-only:
  stripe:     #C084FC
  bg-fill:    rgba(192, 132, 252, 0.08)
  border:     #1E293B
  icon:       #C084FC
  badge:      "🔒 ENG"
  
Calculated:
  stripe:     #60A5FA
  bg-fill:    rgba(96, 165, 250, 0.08)
  border:     #1E293B
  icon:       #60A5FA
  badge:      "fx"
```

### 2.8 LOD Colors (Level of Development Indicator)

```
LOD 100:  #94A3B8   slate     (concept)
LOD 200:  #F59E0B   amber     (default — design intent)
LOD 300:  #38BDF8   sky       (detailed)
LOD 350:  #3B82F6   blue      (coordinated)
LOD 400:  #8B5CF6   violet    (fabrication)
LOD 500:  #22C55E   green     (as-built — verified)
```

---

## 3. Typography Rules

### 3.1 Font Families

```
Primary UI:    'Inter', -apple-system, system-ui, sans-serif
Thai/Mixed:    'Sarabun', 'Inter', sans-serif       /* falls back gracefully */
Numeric/Code:  'JetBrains Mono', 'SF Mono', monospace
```

**Loading strategy:**

```html
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&family=Sarabun:wght@400;500&display=swap" rel="stylesheet">
```

### 3.2 Hierarchy Table

| Role | Font | Size | Weight | Line | Tracking | Use |
|---|---|---|---|---|---|---|
| Display | Inter | 28px | 600 | 1.20 | -0.02em | Page titles (rare) |
| H1 | Inter | 22px | 600 | 1.25 | -0.01em | Section headings |
| H2 | Inter | 18px | 600 | 1.30 | -0.01em | Card headings, panel titles |
| H3 | Inter | 14px | 600 | 1.35 | normal | Sub-headings, group labels |
| Body | Inter | 13px | 400 | 1.55 | normal | Primary body |
| Body-sm | Inter | 12px | 400 | 1.50 | normal | Secondary body |
| Label | Inter | 11px | 500 | 1.40 | 0.02em | Property labels, captions |
| Label-uc | Inter | 10px | 500 | 1.40 | 0.05em | Uppercase mini-labels |
| Mono-base | JetBrains Mono | 12px | 400 | 1.50 | normal | Numeric values, IDs |
| Mono-sm | JetBrains Mono | 11px | 400 | 1.45 | normal | Compact data, dimensions |
| Mono-md | JetBrains Mono | 13px | 500 | 1.45 | normal | Emphasized numbers (LOD, area) |
| Mono-lg | JetBrains Mono | 16px | 500 | 1.30 | -0.01em | Hero numbers (BOQ totals) |
| Thai | Sarabun | 13px | 400 | 1.65 | normal | Thai content (taller line) |
| Thai-sm | Sarabun | 12px | 400 | 1.60 | normal | Thai compact |

**Why Sarabun gets taller line-height:** Thai script has tone marks above and below characters; needs vertical breathing room.

### 3.3 Typography Principles

- **No font-size below 10px** — accessibility limit even for engineers
- **No font weight below 400** — thin weights vanish on dark surfaces
- **JetBrains Mono for everything numeric** — lengths, areas, costs, counts, IDs
- **Sarabun automatically detected** for Thai text via CSS font-family fallback
- **Tracking goes negative only at 18px+** — never on body text
- **No italics** for body — use weight 500 or color shift for emphasis
- **Three weights only:** 400 (body), 500 (labels/emphasis), 600 (headings)

### 3.4 Common Patterns

```css
/* Property label */
.prop-label {
  font: 500 11px/1.4 'Inter';
  letter-spacing: 0.02em;
  color: #94A3B8;
  text-transform: none;
}

/* Numeric value */
.prop-value {
  font: 500 12px/1.5 'JetBrains Mono';
  color: #F8FAFC;
}

/* Numeric value with unit */
.prop-value-unit {
  font: 500 12px/1.5 'JetBrains Mono';
  color: #F8FAFC;
}
.prop-value-unit::after {
  content: ' ' attr(data-unit);
  font: 400 11px/1.5 'Inter';
  color: #64748B;
  margin-left: 2px;
}

/* Hero number (BOQ total, area) */
.hero-num {
  font: 500 16px/1.3 'JetBrains Mono';
  letter-spacing: -0.01em;
  color: #F8FAFC;
}

/* Thai content */
.thai {
  font-family: 'Sarabun', 'Inter', sans-serif;
  line-height: 1.65;
}
```

---

## 4. Component Stylings

### 4.1 Buttons

#### Button Primary (Amber CTA)

```css
.btn-primary {
  /* base */
  background: #F59E0B;
  color: #0F172A;
  font: 500 12px/1 'Inter';
  padding: 7px 14px;
  border: 1px solid #F59E0B;
  border-radius: 4px;
  cursor: pointer;
  transition: all 100ms ease-out;
  
  /* hover */
  &:hover {
    background: #FBBF24;
    border-color: #FBBF24;
  }
  
  /* active */
  &:active {
    background: #D97706;
    border-color: #D97706;
    transform: translateY(0.5px);
  }
  
  /* focus */
  &:focus-visible {
    outline: 2px solid rgba(245, 158, 11, 0.4);
    outline-offset: 2px;
  }
  
  /* disabled */
  &:disabled {
    background: #475569;
    color: #94A3B8;
    border-color: #475569;
    cursor: not-allowed;
  }
}
```

#### Button Secondary (Surface)

```css
.btn-secondary {
  background: #1E293B;
  color: #F8FAFC;
  font: 500 12px/1 'Inter';
  padding: 7px 14px;
  border: 1px solid #334155;
  border-radius: 4px;
  
  &:hover {
    background: #243349;
    border-color: #475569;
  }
  
  &:active {
    background: #1E293B;
  }
}
```

#### Button Ghost (Toolbar Tool)

```css
.btn-ghost {
  background: transparent;
  color: #94A3B8;
  width: 28px;
  height: 28px;
  border: 1px solid transparent;
  border-radius: 4px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  
  &:hover {
    background: #1E293B;
    color: #F8FAFC;
    border-color: #334155;
  }
  
  /* active (selected tool) */
  &[aria-pressed="true"] {
    background: #F59E0B;
    color: #0F172A;
    border-color: #F59E0B;
  }
}
```

#### Button Danger

```css
.btn-danger {
  background: transparent;
  color: #F87171;
  font: 500 12px/1 'Inter';
  padding: 7px 14px;
  border: 1px solid #7F1D1D;
  border-radius: 4px;
  
  &:hover {
    background: rgba(239, 68, 68, 0.1);
    border-color: #EF4444;
  }
}
```

### 4.2 Cards & Panels

```css
.card {
  background: #1E293B;
  border: 1px solid #334155;
  border-radius: 6px;
  padding: 12px;
}

.card-elevated {
  /* same as card; depth from border weight, not shadow */
  background: #1E293B;
  border: 1px solid #475569;
  border-radius: 6px;
  padding: 14px;
}

.panel {
  /* full-height side panels (sidebar, properties) */
  background: #1E293B;
  border: 1px solid #334155;
  /* no radius on edges that touch viewport */
}
```

### 4.3 Inputs & Forms

#### Text Input

```css
.input {
  background: #0F172A;
  color: #F8FAFC;
  font: 400 12px/1.5 'JetBrains Mono';
  padding: 6px 8px;
  border: 1px solid #334155;
  border-radius: 4px;
  width: 100%;
  
  &::placeholder {
    color: #64748B;
    font-family: 'Inter';
  }
  
  &:hover {
    border-color: #475569;
  }
  
  &:focus {
    outline: none;
    border-color: #F59E0B;
    box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.15);
  }
  
  &:disabled {
    background: #1E293B;
    color: #64748B;
    cursor: not-allowed;
  }
  
  /* status-driven variants */
  &.is-unknown {
    border-color: rgba(248, 113, 113, 0.3);
  }
  
  &.is-engineer-only {
    background: rgba(192, 132, 252, 0.04);
    cursor: not-allowed;
  }
}
```

#### Select / Dropdown

```css
.select {
  /* same as input */
  background: #0F172A;
  color: #F8FAFC;
  font: 400 12px/1.5 'Inter';
  padding: 6px 24px 6px 8px;
  border: 1px solid #334155;
  border-radius: 4px;
  appearance: none;
  background-image: url("data:image/svg+xml;...chevron-down...");
  background-position: right 8px center;
  background-repeat: no-repeat;
}
```

#### Checkbox

```css
.checkbox {
  width: 14px;
  height: 14px;
  border: 1px solid #475569;
  border-radius: 3px;
  background: #0F172A;
  appearance: none;
  cursor: pointer;
  
  &:checked {
    background: #F59E0B;
    border-color: #F59E0B;
    background-image: url("data:image/svg+xml;...check...");
  }
  
  &:focus-visible {
    outline: 2px solid rgba(245, 158, 11, 0.4);
    outline-offset: 1px;
  }
}
```

### 4.4 PropertyField (Signature Component)

The most-used component in SCAFFOLD. Visual anatomy:

```
┌──────────────────────────────────────────────┐
│ ┃  Label (10px Inter 500)                    │ ← stripe = 3px
│ ┃  Value · unit (12px Mono 500)         icon │
└──────────────────────────────────────────────┘
  ↑                                        ↑
  Stripe color                             Status icon
  (4ADE80/FCD34D/F87171/C084FC/60A5FA)     (matches stripe)
```

```css
.prop-field {
  display: grid;
  grid-template-columns: 3px 1fr auto;
  gap: 8px;
  align-items: center;
  padding: 8px 10px;
  background: rgba(stripe-color, 0.08);  /* 8% tint */
  border-radius: 4px;
  margin-bottom: 4px;
}

.prop-field__stripe {
  background: var(--stripe-color);
  height: 100%;
  min-height: 28px;
  border-radius: 1px;
}

.prop-field__label {
  font: 500 10px/1.4 'Inter';
  color: #94A3B8;
  text-transform: none;
  letter-spacing: 0.02em;
  margin-bottom: 1px;
}

.prop-field__value {
  font: 500 12px/1.5 'JetBrains Mono';
  color: #F8FAFC;
}

.prop-field__unit {
  font: 400 11px/1.5 'Inter';
  color: #64748B;
  margin-left: 2px;
}

.prop-field__icon {
  font-size: 13px;
  color: var(--stripe-color);
}
```

#### Status Variants (CSS Custom Property)

```css
.prop-field[data-status="confirmed"]    { --stripe-color: #4ADE80; }
.prop-field[data-status="default"]      { --stripe-color: #FCD34D; }
.prop-field[data-status="unknown"]      { --stripe-color: #F87171; }
.prop-field[data-status="engineer-only"]{ --stripe-color: #C084FC; }
.prop-field[data-status="calculated"]   { --stripe-color: #60A5FA; }
```

### 4.5 Status Pills / Badges

For inline status indicators (not the PropertyField stripe):

```css
.badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font: 500 10px/1 'Inter';
  padding: 3px 8px;
  border-radius: 3px;
  border: 1px solid currentColor;
  background: rgba(currentColor, 0.1);
}

.badge--confirmed   { color: #4ADE80; }
.badge--default     { color: #FCD34D; }
.badge--unknown     { color: #F87171; }
.badge--engineer    { color: #C084FC; }
.badge--calculated  { color: #60A5FA; }
.badge--lod-100     { color: #94A3B8; }
.badge--lod-200     { color: #F59E0B; }
.badge--lod-300     { color: #38BDF8; }
.badge--lod-350     { color: #3B82F6; }
.badge--lod-400     { color: #8B5CF6; }
.badge--lod-500     { color: #22C55E; }
```

### 4.6 Top Bar

```
┌────────────────────────────────────────────────────────────────────────┐
│ SCAFFOLD     บ้านนายท่าน · v3        [LOD 200]  [Brief mode]   👤 anan │
│ ─────────                                                              │
│ Brief  Canvas  Documents  Engineer review  ...                        │
└────────────────────────────────────────────────────────────────────────┘
```

```css
.topbar {
  background: #1E293B;
  border-bottom: 1px solid #334155;
  height: 48px;
  padding: 0 16px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.topbar__brand {
  font: 600 14px/1 'Inter';
  letter-spacing: -0.01em;
  color: #F8FAFC;
}

.topbar__project {
  font: 400 12px/1 'Inter';
  color: #94A3B8;
  margin-left: 12px;
}

.topbar__nav {
  display: flex;
  gap: 0;
  background: #1E293B;
  border-bottom: 1px solid #334155;
  height: 36px;
  padding: 0 16px;
}

.topbar__nav-item {
  font: 500 12px/1 'Inter';
  color: #94A3B8;
  padding: 0 12px;
  height: 36px;
  display: flex;
  align-items: center;
  border-bottom: 2px solid transparent;
  cursor: pointer;
}

.topbar__nav-item:hover {
  color: #F8FAFC;
}

.topbar__nav-item[aria-current="page"] {
  color: #F59E0B;
  border-bottom-color: #F59E0B;
}
```

### 4.7 Sidebar

```css
.sidebar {
  background: #0F172A;
  border-right: 1px solid #334155;
  width: 56px;
  height: 100vh;
  padding: 8px 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
}

.sidebar__item {
  width: 40px;
  height: 40px;
  border-radius: 6px;
  background: transparent;
  color: #64748B;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  position: relative;
}

.sidebar__item:hover {
  background: #1E293B;
  color: #F8FAFC;
}

.sidebar__item[aria-current="page"] {
  background: #1E3A5F;
  color: #F59E0B;
}

.sidebar__item[aria-current="page"]::before {
  content: '';
  position: absolute;
  left: -8px;
  top: 8px;
  bottom: 8px;
  width: 3px;
  background: #F59E0B;
  border-radius: 0 2px 2px 0;
}
```

### 4.8 Status Bar

```css
.statusbar {
  background: #0F172A;
  border-top: 1px solid #334155;
  height: 28px;
  padding: 0 12px;
  display: flex;
  align-items: center;
  gap: 12px;
  font: 400 11px/1 'JetBrains Mono';
  color: #94A3B8;
}

.statusbar__separator {
  width: 1px;
  height: 12px;
  background: #334155;
}

.statusbar__item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.statusbar__indicator {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #22C55E;
}

.statusbar__indicator--saving {
  background: #F59E0B;
  animation: pulse 1.5s infinite;
}

.statusbar__indicator--error {
  background: #EF4444;
}
```

### 4.9 Toast / Notification

```css
.toast {
  background: #1E293B;
  border: 1px solid #334155;
  border-left: 3px solid #4ADE80;  /* color matches type */
  border-radius: 6px;
  padding: 10px 14px;
  min-width: 280px;
  max-width: 420px;
  display: flex;
  gap: 10px;
  align-items: flex-start;
  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.4);
}

.toast--success { border-left-color: #4ADE80; }
.toast--info    { border-left-color: #60A5FA; }
.toast--warn    { border-left-color: #FCD34D; }
.toast--error   { border-left-color: #F87171; }

.toast__title {
  font: 600 13px/1.4 'Inter';
  color: #F8FAFC;
}

.toast__body {
  font: 400 12px/1.5 'Inter';
  color: #CBD5E1;
}
```

### 4.10 Modal / Dialog

```css
.modal-overlay {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.75);
  backdrop-filter: blur(2px);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 50;
}

.modal {
  background: #1E293B;
  border: 1px solid #475569;
  border-radius: 8px;
  padding: 24px;
  min-width: 420px;
  max-width: 640px;
  box-shadow: 0 24px 48px rgba(0, 0, 0, 0.6);
}

.modal__title {
  font: 600 16px/1.4 'Inter';
  color: #F8FAFC;
  margin-bottom: 8px;
}

.modal__body {
  font: 400 13px/1.6 'Inter';
  color: #CBD5E1;
  margin-bottom: 20px;
}

.modal__actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}
```

### 4.11 Table (Schedule, Audit Log)

```css
.table {
  width: 100%;
  border-collapse: collapse;
  font: 400 12px/1.5 'Inter';
}

.table thead {
  background: #1E293B;
  border-bottom: 1px solid #475569;
}

.table th {
  text-align: left;
  padding: 8px 12px;
  font: 500 11px/1.3 'Inter';
  color: #94A3B8;
  letter-spacing: 0.02em;
  text-transform: none;
}

.table td {
  padding: 8px 12px;
  color: #F8FAFC;
  border-bottom: 1px solid #334155;
}

.table td.numeric {
  font-family: 'JetBrains Mono';
  font-size: 11px;
  text-align: right;
}

.table tbody tr:hover {
  background: #1E3A5F;
}

.table tbody tr[aria-selected="true"] {
  background: #1E3A5F;
}
```

### 4.12 Property Panel (Right Sidebar)

```css
.prop-panel {
  background: #1E293B;
  border-left: 1px solid #334155;
  width: 280px;
  height: 100vh;
  overflow-y: auto;
  padding: 12px;
}

.prop-panel__header {
  padding-bottom: 8px;
  margin-bottom: 12px;
  border-bottom: 1px solid #334155;
}

.prop-panel__title {
  font: 600 13px/1.3 'Inter';
  color: #F8FAFC;
  margin-bottom: 4px;
}

.prop-panel__subtitle {
  font: 400 11px/1.4 'JetBrains Mono';
  color: #64748B;
}

.prop-panel__group {
  margin-bottom: 16px;
}

.prop-panel__group-label {
  font: 500 10px/1 'Inter';
  color: #64748B;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  margin-bottom: 6px;
}
```

### 4.13 Chat Bubble (Brief Mode)

```css
/* Bot message (Omnia/AI) */
.chat-bubble--bot {
  background: #1E293B;
  border: 1px solid #334155;
  border-radius: 6px;
  padding: 12px 14px;
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.chat-bubble__avatar--bot {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #F59E0B;
  color: #0F172A;
  display: flex;
  align-items: center;
  justify-content: center;
  font: 600 11px/1 'Inter';
  flex-shrink: 0;
}

.chat-bubble__content {
  font: 400 13px/1.6 'Inter';
  color: #F8FAFC;
}

.chat-bubble__content em {
  color: #F59E0B;
  font-style: normal;
  font-weight: 500;
}

/* User message */
.chat-bubble--user {
  background: transparent;
  padding: 8px 14px;
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.chat-bubble__avatar--user {
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: #475569;
  color: #F8FAFC;
  display: flex;
  align-items: center;
  justify-content: center;
  font: 600 11px/1 'Inter';
  flex-shrink: 0;
}

/* Inline cards inside bot message */
.chat-card {
  margin-top: 10px;
  background: #0F172A;
  border: 1px solid #334155;
  border-left: 3px solid #F59E0B;
  border-radius: 0 4px 4px 0;
  padding: 10px 12px;
}

.chat-card--warning {
  border-left-color: #FCD34D;
}

.chat-card__label {
  font: 500 10px/1 'Inter';
  color: #FCD34D;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  margin-bottom: 4px;
}

.chat-card__content {
  font: 400 12px/1.5 'Inter';
  color: #CBD5E1;
}
```

### 4.14 Canvas Toolbar

The floating tool palette in 2D/3D Canvas pages.

```css
.canvas-toolbar {
  position: absolute;
  top: 12px;
  left: 12px;
  background: #1E293B;
  border: 1px solid #334155;
  border-radius: 6px;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.3);
}

.canvas-toolbar__tool {
  width: 32px;
  height: 32px;
  border-radius: 4px;
  background: transparent;
  color: #94A3B8;
  border: none;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.canvas-toolbar__tool:hover {
  background: #243349;
  color: #F8FAFC;
}

.canvas-toolbar__tool[aria-pressed="true"] {
  background: #F59E0B;
  color: #0F172A;
}

.canvas-toolbar__separator {
  height: 1px;
  background: #334155;
  margin: 2px 4px;
}
```

### 4.15 Tooltip

```css
.tooltip {
  background: #0F172A;
  border: 1px solid #475569;
  border-radius: 4px;
  padding: 6px 10px;
  font: 400 11px/1.4 'Inter';
  color: #F8FAFC;
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.5);
  max-width: 280px;
  z-index: 100;
}

.tooltip__title {
  font-weight: 500;
  margin-bottom: 2px;
}

.tooltip__meta {
  font: 400 10px/1.3 'JetBrains Mono';
  color: #64748B;
  margin-top: 4px;
}
```

---

## 5. Layout Principles

### 5.1 Spacing Scale

```
{space.0}   0px
{space.1}   2px    /* hairline gaps */
{space.2}   4px    /* tight gaps in dense components */
{space.3}   6px    /* prop field gap */
{space.4}   8px    /* default component gap */
{space.5}   10px
{space.6}   12px   /* card padding default */
{space.7}   14px
{space.8}   16px   /* section gap, page padding */
{space.10}  20px
{space.12}  24px   /* page section separation */
{space.16}  32px   /* major section separation */
{space.20}  40px   /* hero/page top */
{space.24}  48px
```

**Engineer-first density:** Default to space.4 (8px) gaps in component layouts, not space.6 (12px). Generous spacing wastes precious screen.

### 5.2 Border Radius Scale

```
{radius.sm}   3px   /* badges, micro-elements */
{radius.md}   4px   /* buttons, inputs, default */
{radius.lg}   6px   /* cards, panels, toolbars */
{radius.xl}   8px   /* modals, hero cards */
{radius.full} 9999px /* pills, avatars */
```

**Sharp by design.** SCAFFOLD never uses `border-radius: 12px` or larger except for full pills. Sharp corners feel engineered; rounded corners feel marketing.

### 5.3 Grid System

The app shell:

```
┌─────────────────────────────────────────────────────────────┐
│ TopBar                                       48px           │
├──┬──────────────┬──────────────────┬───────────────────────┤
│Si│              │                  │                       │
│de│              │                  │                       │
│ba│ ToolPanel    │ Main Canvas      │ PropertyPanel         │
│r │ 240px        │ flex-1           │ 280px                 │
│  │              │                  │                       │
│56│              │                  │                       │
│px│              │                  │                       │
├──┴──────────────┴──────────────────┴───────────────────────┤
│ StatusBar                                    28px           │
└─────────────────────────────────────────────────────────────┘
```

Standard widths:

- **Sidebar:** 56px (icon-only, fixed)
- **ToolPanel** (Canvas page): 240px
- **PropertyPanel:** 280px
- **TopBar:** 48px (single-row); 48 + 36 = 84px (with tabs)
- **StatusBar:** 28px

### 5.4 Page Layout Patterns

#### Pattern A: Canvas-style (3-column)

Used by Canvas 2D, Canvas 3D, Schedule:

```
[Sidebar 56px] [ToolPanel 240px] [Canvas/Content flex-1] [PropertyPanel 280px]
```

#### Pattern B: Document-style (2-column)

Used by Brief Mode, Documents, Engineer Review:

```
[Sidebar 56px] [Main flex-1, max-width 960px, centered]
```

#### Pattern C: List-style (1-column)

Used by Project List, Audit Log, Settings:

```
[Sidebar 56px] [Main flex-1, max-width 1200px, padding 24px]
```

### 5.5 Whitespace Philosophy

```
Marketing site:    Generous whitespace, breath, focus
Engineer tool:     Density, information richness, scan-ability
SCAFFOLD:          Engineer tool philosophy, no exceptions
```

- **Section padding:** 16px (not 24-32px)
- **Card padding:** 12px (not 16-20px)
- **Row height:** 28-32px (not 40-48px)
- **Group separation:** 16px gap (not 32-48px)

---

## 6. Depth & Elevation

SCAFFOLD uses **border-driven depth**, not shadow-driven. Surfaces stack via:

1. **Background tone shift** — `#0F172A` (deepest) → `#1E293B` (panels) → `#1E3A5F` (selection)
2. **Border weight** — `#334155` (default) → `#475569` (focus/active)
3. **Subtle shadows** only for floating elements (modals, popovers, toasts)

### 6.1 Elevation Levels

| Level | Treatment | Use |
|---|---|---|
| 0 (canvas) | `bg: #0F172A`, no border | Page background |
| 1 (panel) | `bg: #1E293B`, `border: 1px #334155` | Cards, sidebars, panels |
| 2 (selected) | `bg: #1E3A5F`, `border: 1px #475569` | Selected row, active tab |
| 3 (hover) | `bg: #243349`, `border: 1px #475569` | Hover state |
| 4 (floating) | `bg: #1E293B`, `border: 1px #475569`, shadow | Tooltips, popovers, dropdowns |
| 5 (modal) | `bg: #1E293B`, `border: 1px #475569`, large shadow + overlay | Modals, full-screen takeover |

### 6.2 Shadow Tokens

```
{shadow.sm}    0 2px 4px rgba(0, 0, 0, 0.2)
{shadow.md}    0 4px 12px rgba(0, 0, 0, 0.3)
{shadow.lg}    0 8px 24px rgba(0, 0, 0, 0.4)
{shadow.xl}    0 16px 32px rgba(0, 0, 0, 0.5)
{shadow.modal} 0 24px 48px rgba(0, 0, 0, 0.6)

{shadow.amber-glow}  0 0 0 3px rgba(245, 158, 11, 0.15)  /* focus ring */
{shadow.danger-glow} 0 0 0 3px rgba(239, 68, 68, 0.15)
```

**Rule:** Shadows are only for *floating layers above the document plane* (modals, dropdowns, toasts). Never on inline cards.

### 6.3 Focus Ring System

Focus rings use the **glow pattern** — a soft amber halo, not a hard outline.

```css
:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.4);
}

.is-error:focus-visible {
  box-shadow: 0 0 0 3px rgba(239, 68, 68, 0.4);
}
```

---

## 7. Do's and Don'ts

### 7.1 ✅ DO

- **Use `#0F172A` as the default canvas** — even for "light" components, recede into navy.
- **Match status stripe color to status icon color** — never mismatch.
- **Use JetBrains Mono for every numeric value** — areas, dimensions, costs, counts, IDs, timestamps.
- **Use Sarabun for Thai content** — `font-family: 'Sarabun', 'Inter', sans-serif` works automatically.
- **Use 3-4px left stripes** for property fields — this is the signature pattern.
- **Use `border: 1px solid #334155`** as the default border weight everywhere.
- **Use 4px or 6px border-radius** as default — never above 8px except pills/avatars.
- **Use `#F59E0B` (amber) sparingly** — primary CTA, active tool, and brand only.
- **Compact spacing** — default to space.4 (8px) gaps, not space.8 (16px).
- **JetBrains Mono with units in Inter** — `100 mm` where "100" is mono, " mm" is Inter at 11px.
- **Hover states matter** — always add `:hover` with brighter surface or border.
- **Use border-driven depth** — change border weight from `#334155` to `#475569` for emphasis.
- **Show units inline** — never display "100" alone; always "100 mm" or "100 sqm".
- **Show LOD prominently** — every project view has LOD badge in TopBar.
- **Include Property\<T\> status** in every data field — confirmed/default/unknown/engineer-only/calculated.

### 7.2 ❌ DON'T

- **Don't use pure black `#000000`** — it causes halation on dark backgrounds.
- **Don't use pure white `#FFFFFF` for body text** — too harsh; use `#F8FAFC`.
- **Don't use border-radius >= 12px** except for full pills.
- **Don't use thick borders (>2px)** — looks amateur on dark UI.
- **Don't use drop shadows on inline cards** — only for floating layers.
- **Don't use pastel/desaturated colors** — they vanish on dark backgrounds.
- **Don't use amber for everything** — it loses meaning. Reserve for primary signal.
- **Don't use `font-weight: 300` or below** — thin weights disappear on dark.
- **Don't use marketing fonts** (DM Sans, Plus Jakarta, etc.) — Inter only for UI.
- **Don't use `text-transform: uppercase` for body** — only for labels ≤11px.
- **Don't use generous padding** like 24-32px — engineers want density.
- **Don't render numeric values in Inter** — always JetBrains Mono.
- **Don't decorative-color** elements — every color must have semantic meaning.
- **Don't use generic icons** like Heroicons solid — use Tabler Icons (`ti ti-*`) for consistency.
- **Don't gradient backgrounds** — flat surfaces only, with one exception: the LOD progress fill.
- **Don't use blur effects** beyond 2px — performance and aesthetic both suffer.
- **Don't show data without status** — every BIM property must show its Property\<T\> status.
- **Don't show numbers without units** — never "100"; always "100 mm".

---

## 8. Responsive Behavior

SCAFFOLD is **desktop-first**. Engineers work on 14"-27" screens; mobile is a viewer-only mode for owners.

### 8.1 Breakpoints

| Breakpoint | Width | Strategy |
|---|---|---|
| `xs` | < 640px | Owner viewer only — read-only, simplified |
| `sm` | 640-768px | Read mode + basic edits |
| `md` | 768-1024px | Tablet — collapsed panels |
| `lg` | 1024-1280px | Laptop — default desktop layout |
| `xl` | 1280-1536px | Standard desktop — full panels |
| `2xl` | ≥ 1536px | Large monitor — wider panels available |

### 8.2 Touch Targets

```
Minimum: 28×28px (mouse + touch acceptable)
Recommended: 32×32px (toolbar buttons)
Comfortable: 40×40px (sidebar items)
```

### 8.3 Collapsing Strategy

When width < 1280px:

1. **PropertyPanel collapses to 240px** (from 280px)
2. **ToolPanel collapses to icon-only** (60px) with tooltips
3. **TopBar nav becomes scrollable horizontal**

When width < 1024px (tablet):

1. **PropertyPanel becomes drawer** (slides over canvas)
2. **ToolPanel becomes top toolbar** (horizontal scroll)
3. **Sidebar becomes hamburger menu**

When width < 640px (mobile/viewer):

1. **Canvas becomes view-only** (no editing)
2. **Single-page navigation** (one panel at a time)
3. **Essential info only** — Brief summary, Project package downloads
4. **Editor pages disabled** — show "Open on desktop" message

### 8.4 Density Modes

User preference for information density:

```css
/* Default: comfortable */
[data-density="comfortable"] {
  --row-height: 32px;
  --card-padding: 12px;
  --gap: 8px;
}

/* Dense: power user */
[data-density="dense"] {
  --row-height: 26px;
  --card-padding: 8px;
  --gap: 4px;
}
```

---

## 9. Agent Prompt Guide

### 9.1 Quick Color Reference

Most-used hex values at a glance:

```
Canvas:        #0F172A   (navy 950)
Panel:         #1E293B   (navy 800)
Border:        #334155   (slate 700)
Border-strong: #475569   (slate 600)
Text-primary:  #F8FAFC   (slate 50)
Text-secondary:#CBD5E1   (slate 300)
Text-tertiary: #94A3B8   (slate 400)
Text-muted:    #64748B   (slate 500)
Accent:        #F59E0B   (amber 500) — use scarcely
Accent-hover:  #FBBF24   (amber 400)

Status — Confirmed:    #4ADE80   (green 400)
Status — Default:      #FCD34D   (yellow 300)
Status — Unknown:      #F87171   (red 400)
Status — Engineer:     #C084FC   (purple 400)
Status — Calculated:   #60A5FA   (blue 400)

Discipline — Arch:     #94A3B8
Discipline — Elec:     #F59E0B
Discipline — Sani:     #38BDF8
Discipline — Civ:      #FB923C
```

### 9.2 Example Prompts for AI Agents

#### Prompt: Property Field

> Create a PropertyField component for SCAFFOLD. Background: 8% tint of stripe color over `#1E293B`. Layout: 3px stripe (left, full-height) + label + value column + status icon (right). Label: 10px Inter 500 `#94A3B8`. Value: 12px JetBrains Mono 500 `#F8FAFC`. Unit suffix: 11px Inter 400 `#64748B`. Padding: 8px 10px. Border-radius: 4px. Status variants: confirmed `#4ADE80`, default `#FCD34D`, unknown `#F87171`, engineer-only `#C084FC`, calculated `#60A5FA`. The stripe is the signature visual; never omit it.

#### Prompt: Top Bar

> Create the SCAFFOLD top bar. Height 48px. Background `#1E293B` with bottom border `1px solid #334155`. Left: brand "SCAFFOLD" (14px Inter 600, `-0.01em` tracking, color `#F8FAFC`) followed by project name "บ้านนายท่าน · v3" (12px Inter 400, color `#94A3B8`). Right: LOD badge (`#F59E0B` background, `#0F172A` text, 10px Inter 500, padding 3px 8px, radius 3px), mode pill (transparent bg, `#F59E0B` border and text, same dimensions), avatar (24×24 circle, `#475569` bg). Items separated by 12px gaps.

#### Prompt: Brief Mode Bot Bubble

> Create a chat bubble for AI bot messages in Brief Mode. Background `#1E293B`, border `1px solid #334155`, border-radius 6px, padding 12px 14px. Layout: 24×24 amber circle avatar (`#F59E0B` bg, `#0F172A` text "S", 11px Inter 600) + message content (13px Inter 400 1.6 line-height, color `#F8FAFC`). Inline highlights use `#F59E0B` text with weight 500. If the message contains an information request card, add a child card: `#0F172A` background, `1px solid #334155` border, `3px solid #FCD34D` left border, padding 10px 12px, with uppercase label (10px Inter 500 `#FCD34D` 0.05em tracking) above content (12px Inter 400 1.5 `#CBD5E1`).

#### Prompt: Canvas Toolbar

> Create a floating canvas toolbar for SCAFFOLD's 2D canvas. Position: absolute, top-left of canvas with 12px offset. Background `#1E293B`, border `1px solid #334155`, border-radius 6px, padding 4px, vertical flex with 2px gaps, shadow `0 4px 12px rgba(0,0,0,0.3)`. Each tool is a 32×32 square button with 4px radius, transparent background, color `#94A3B8`. Hover: bg `#243349` color `#F8FAFC`. Active tool (aria-pressed="true"): bg `#F59E0B` color `#0F172A`. Use Tabler Icons (`ti ti-pointer`, `ti ti-hand-stop`, `ti ti-ruler`, `ti ti-square-plus`).

#### Prompt: Property Panel

> Create the right property panel for SCAFFOLD's canvas page. Width 280px, background `#1E293B`, left border `1px solid #334155`, full viewport height, scroll-y auto. Padding 12px. Header section: title (13px Inter 600 `#F8FAFC` "Wall · W1 · Master bedroom") + subtitle (11px JetBrains Mono `#64748B` "abc-123-uuid"), separated by 8px, followed by 1px `#334155` divider with 12px bottom margin. Body: vertically stacked PropertyField components with 4px gap. Group sections by uppercase 10px Inter 500 `#64748B` labels with 0.05em tracking and 6px bottom margin.

### 9.3 Design Token Cheat Sheet

```
✅ DO use these primary tokens daily:
   bg:         #0F172A | #1E293B
   border:     #334155 | #475569
   text:       #F8FAFC | #CBD5E1 | #94A3B8 | #64748B
   accent:     #F59E0B | #FBBF24 (hover)
   font-ui:    Inter
   font-num:   JetBrains Mono
   font-thai:  Sarabun
   radius:     4px | 6px
   gap:        4px | 8px | 12px

⚠ USE these semantic colors only with meaning:
   #4ADE80 (confirmed) #FCD34D (default) #F87171 (unknown)
   #C084FC (engineer)  #60A5FA (calculated)
   #38BDF8 (sanitary)  #FB923C (civil)

❌ NEVER use these:
   pure black #000000 / pure white #FFFFFF for primary surfaces
   border-radius >= 12px except pills
   font-weight < 400
   gradient backgrounds (except LOD progress)
   drop-shadow on inline cards
   marketing fonts (DM Sans, Plus Jakarta, etc.)
   pastel/saturated-50 colors (vanish on dark)
```

### 9.4 Component-Type Decision Tree

```
Need to display data?
├── Single value → <PropertyField status="..."/>
├── Multiple values in panel → <PropertyPanel> with group headers
├── Tabular → <Table> with mono numerics
├── Chat → <ChatBubble variant="bot|user"/>
├── Status indicator → <Badge variant="..."/>
└── Document/file → <DocumentCard>

Need an action?
├── Primary CTA → <Button variant="primary"/> (amber)
├── Secondary action → <Button variant="secondary"/> (panel)
├── Toolbar tool → <ToolButton aria-pressed=...>
├── Destructive → <Button variant="danger"/>
└── Tertiary → <Button variant="ghost"/>

Need navigation?
├── Page-level → <Sidebar> (left, 56px)
├── In-page → <Tabs> (under TopBar)
├── Within panel → <SegmentedControl>
└── Breadcrumbs → <Breadcrumb>

Need feedback?
├── Inline status → <Badge>
├── Floating → <Toast>
├── Blocking → <Modal>
├── Tooltip → <Tooltip>
└── Live status → <StatusBar item>
```

---

## 10. Component Catalog (Quick Reference)

For full implementation details see `SCAFFOLD_COMPONENT_LIBRARY.md`.

| Component | Used in | Key file |
|---|---|---|
| `<TopBar>` | All authenticated pages | `components/shell/TopBar.tsx` |
| `<Sidebar>` | All authenticated pages | `components/shell/Sidebar.tsx` |
| `<StatusBar>` | All authenticated pages | `components/shell/StatusBar.tsx` |
| `<PropertyField>` | Canvas, Schedule, Engineer | `components/property/PropertyField.tsx` |
| `<PropertyPanel>` | Canvas 2D, Canvas 3D | `components/property/PropertyPanel.tsx` |
| `<Badge>` | Everywhere | `components/ui/Badge.tsx` |
| `<Button>` | Everywhere | `components/ui/Button.tsx` |
| `<Card>` | Most pages | `components/ui/Card.tsx` |
| `<ChatBubble>` | Brief Mode | `components/brief/ChatBubble.tsx` |
| `<CanvasToolbar>` | Canvas 2D, Canvas 3D | `components/canvas/CanvasToolbar.tsx` |
| `<Modal>` | Everywhere | `components/ui/Modal.tsx` |
| `<Toast>` | Everywhere (via toaster) | `components/ui/Toast.tsx` |
| `<Tooltip>` | Everywhere | `components/ui/Tooltip.tsx` |
| `<Table>` | Schedule, Audit | `components/ui/Table.tsx` |
| `<DocumentCard>` | Documents page | `components/documents/DocumentCard.tsx` |
| `<ValidationIssueCard>` | Validation Report | `components/validation/IssueCard.tsx` |
| `<DisciplineFilter>` | Canvas | `components/canvas/DisciplineFilter.tsx` |
| `<TypeCatalogPanel>` | Canvas | `components/canvas/TypeCatalogPanel.tsx` |
| `<LodIndicator>` | TopBar, ProjectList | `components/ui/LodIndicator.tsx` |

---

## 11. Implementation Notes

### 11.1 Tailwind Configuration

If using Tailwind, configure these tokens:

```js
// tailwind.config.ts
export default {
  theme: {
    extend: {
      colors: {
        canvas: '#0F172A',
        panel: '#1E293B',
        'panel-hover': '#243349',
        'panel-selected': '#1E3A5F',
        border: {
          DEFAULT: '#334155',
          strong: '#475569',
        },
        text: {
          primary: '#F8FAFC',
          secondary: '#CBD5E1',
          tertiary: '#94A3B8',
          muted: '#64748B',
          inverse: '#0F172A',
        },
        accent: {
          DEFAULT: '#F59E0B',
          hover: '#FBBF24',
          pressed: '#D97706',
        },
        status: {
          confirmed: '#4ADE80',
          default: '#FCD34D',
          unknown: '#F87171',
          engineer: '#C084FC',
          calculated: '#60A5FA',
        },
        discipline: {
          arch: '#94A3B8',
          elec: '#F59E0B',
          sani: '#38BDF8',
          civ: '#FB923C',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'SF Mono', 'monospace'],
        thai: ['Sarabun', 'Inter', 'sans-serif'],
      },
      fontSize: {
        '2xs': ['10px', { lineHeight: '1.4', letterSpacing: '0.02em' }],
        xs: ['11px', { lineHeight: '1.4' }],
        sm: ['12px', { lineHeight: '1.5' }],
        base: ['13px', { lineHeight: '1.55' }],
        md: ['14px', { lineHeight: '1.5' }],
        lg: ['16px', { lineHeight: '1.4' }],
        xl: ['18px', { lineHeight: '1.3' }],
        '2xl': ['22px', { lineHeight: '1.25' }],
        '3xl': ['28px', { lineHeight: '1.2' }],
      },
      borderRadius: {
        sm: '3px',
        DEFAULT: '4px',
        md: '4px',
        lg: '6px',
        xl: '8px',
      },
      boxShadow: {
        sm: '0 2px 4px rgba(0, 0, 0, 0.2)',
        DEFAULT: '0 4px 12px rgba(0, 0, 0, 0.3)',
        lg: '0 8px 24px rgba(0, 0, 0, 0.4)',
        xl: '0 16px 32px rgba(0, 0, 0, 0.5)',
        modal: '0 24px 48px rgba(0, 0, 0, 0.6)',
        'amber-glow': '0 0 0 3px rgba(245, 158, 11, 0.4)',
      },
      spacing: {
        '0.5': '2px',
        '1': '4px',
        '1.5': '6px',
        '2': '8px',
        '3': '12px',
        '4': '16px',
        '5': '20px',
        '6': '24px',
        '8': '32px',
        '10': '40px',
        '12': '48px',
      },
    },
  },
}
```

### 11.2 Global CSS Reset

```css
/* app/globals.css */
:root {
  color-scheme: dark;
  --canvas: #0F172A;
  --panel: #1E293B;
  --border: #334155;
  --border-strong: #475569;
  --text: #F8FAFC;
  --text-secondary: #CBD5E1;
  --text-tertiary: #94A3B8;
  --text-muted: #64748B;
  --accent: #F59E0B;
}

body {
  background: var(--canvas);
  color: var(--text);
  font-family: 'Inter', system-ui, sans-serif;
  font-size: 13px;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}

/* Thai content auto-detection — Sarabun overrides for Thai blocks */
:lang(th), [lang="th"] {
  font-family: 'Sarabun', 'Inter', sans-serif;
  line-height: 1.65;
}

/* Numeric content — opt-in class */
.num, .mono {
  font-family: 'JetBrains Mono', 'SF Mono', monospace;
  font-feature-settings: 'tnum' 1;
}

/* Default focus */
*:focus {
  outline: none;
}

*:focus-visible {
  outline: none;
  box-shadow: 0 0 0 3px rgba(245, 158, 11, 0.4);
  border-radius: 4px;
}
```

### 11.3 Icon Library

SCAFFOLD uses **Tabler Icons** (`@tabler/icons-react` or web font). Rationale:

- 4500+ icons (vs Lucide ~1500)
- Consistent 24×24 grid with 1.5-2px stroke
- Better engineering icons (ruler, square-plus, vector, polygon)
- MIT licensed

```tsx
import { IconCheck, IconAlertTriangle, IconLock, IconCalculator } from '@tabler/icons-react'
```

For status icons, the canonical mapping:

```tsx
const STATUS_ICON = {
  confirmed:     IconCheck,
  default:       IconSparkles,
  unknown:       IconAlertTriangle,
  engineer_only: IconLock,
  calculated:    IconCalculator,
}
```

---

## 12. Versioning & Updates

```
v1.0  (2026-05)  Initial release
                 - Mood C (Night Engineer) locked
                 - 5-status property system
                 - 3 fonts (Inter/JetBrains Mono/Sarabun)
                 - Stitch DESIGN.md format
                 - Companion to FRONTEND_HANDOFF.md + COMPONENT_LIBRARY.md
```

---

End of `SCAFFOLD_DESIGN.md`. Read in conjunction with:
- `SCAFFOLD_FRONTEND_HANDOFF.md` — architecture, pages, state, API
- `SCAFFOLD_COMPONENT_LIBRARY.md` — full component implementations
