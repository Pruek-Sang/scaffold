# SCAFFOLD — Document Layout Specification (Layer 4)

**Document:** `SCAFFOLD_DOCUMENT_LAYOUT_SPECIFICATION.md`
**Created:** 2026-05-20
**Status:** LOCKED v1.0
**Audience:** Generator implementer (PDF/XLSX/DXF) + QA reviewer
**Depends on:** DoD v1.1, BIM Convention v1.0 + Addendum v1.1, Document Catalog v2.0
**Covers:** Universal patterns + 6 core documents + DXF + ZIP package

---

## Table of Contents

```
0. How to Use This Document
1. Universal Page Composition (PDF)
2. Universal Sheet Composition (XLSX)
3. Cover Page Template
4. Page Header / Footer
5. Font Hierarchy
6. Color Palette
7. PDF Document Templates (A1, E1, C1, X1)
8. XLSX Document Templates (A5, E2)
9. DXF Output Composition
10. ZIP Package Composition
11. Cross-Document Conventions
12. Sample Mockups
13. Acceptance Criteria
14. Glossary
```

---

## 0. How to Use This Document

```
This is Layer 4 of the SCAFFOLD documentation:
   Layer 1: Definition of Done (what "done" means)
   Layer 2: BIM Convention (how to draw)
   Layer 3: Document Catalog (what goes in each doc)
   Layer 4: THIS — how each doc LOOKS (format, layout, pixel-precise)
   Layer 5: Test Handoff (how to prove it's correct)

When implementing a generator:
   1. Read Document Catalog (Layer 3) → what content
   2. Read BIM Convention (Layer 2) → how to draw geometry
   3. Read THIS (Layer 4) → how to lay out the page
   4. Test against Test Handoff (Layer 5)

This document covers 6 representative documents in detail.
The remaining 15 documents extrapolate from these patterns:
   - PDF drawing-heavy → follow A1 pattern
   - PDF text+table → follow C1 or X1 pattern
   - PDF diagram+table → follow E1 pattern
   - XLSX data+formula → follow A5 or E2 pattern
```

### 0.1 Measurement Conventions in This Document

```
All measurements given in TWO forms:
   - mm (millimeter) for physical/print dimensions
   - pt (point, 1pt = 1/72 inch ≈ 0.353mm) for typography

Conversion:
   1 mm = 2.835 pt
   1 pt = 0.353 mm
   10 mm = 28.35 pt
   3.5 mm (text) = 9.92 pt ≈ 10 pt

For XLSX:
   - Column width in Excel units (1 unit ≈ 7px ≈ width of '0' char)
   - Row height in points
```

---

## 1. Universal Page Composition (PDF)

### 1.1 Page Geometry (A3 Default)

```
┌─────────────────────────────────────────────────────────────┐ ← Sheet edge
│  ┌────────────────────────────────────────────────────────┐ │ ← 10mm margin
│  │  HEADER ZONE (height 15mm)                              │ │
│  ├────────────────────────────────────────────────────────┤ │
│  │                                                          │ │
│  │                                                          │ │
│  │              CONTENT ZONE                                │ │
│  │              (drawing area or body text)                 │ │
│  │                                                          │ │
│  │                                       ┌─────────────────┐│ │
│  │                                       │  TITLE BLOCK    ││ │ ← 180×80mm
│  │                                       │  (bottom-right) ││ │
│  └───────────────────────────────────────┴─────────────────┘ │
└─────────────────────────────────────────────────────────────┘

Measurements (A3 = 420 × 297 mm landscape):
   Sheet width:        420 mm  (1190 pt)
   Sheet height:       297 mm  (842 pt)
   Margin (all sides): 10 mm   (28 pt)
   Header height:      15 mm   (43 pt)
   Title block:        180 × 80 mm (510 × 227 pt), bottom-right
   Content zone:       400 × 192 mm available (after header + title block)
```

### 1.2 Page Geometry (A4 — for text-heavy docs like C1)

```
A4 = 210 × 297 mm portrait:
   Sheet width:        210 mm  (595 pt)
   Sheet height:       297 mm  (842 pt)
   Margin top:         25 mm   (71 pt)
   Margin bottom:      20 mm   (57 pt)
   Margin left:        25 mm   (71 pt)  ← wider for binding
   Margin right:       15 mm   (43 pt)
   Header height:      12 mm   (34 pt)
   Footer height:      10 mm   (28 pt)
   Body width:         170 mm  (482 pt)
   Body height:        230 mm  (652 pt)
```

### 1.3 Margin Rules

| Document type | Size | Orientation | Top | Bottom | Left | Right |
|---|---|---|---|---|---|---|
| Floor plans (A1) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| Elevations (A2) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| Sections (A6) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| Roof Plan (A7) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| Site Plan (X3) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| SLD (E1) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| Plans (E3,E4,S1) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| Foundation (C4) | A3 | Landscape | 10mm | 10mm | 10mm | 10mm |
| Calc (C1,C3,S3) | A4 | Portrait | 25mm | 20mm | 25mm | 15mm |
| Summary (X1) | A4 | Portrait | 25mm | 20mm | 25mm | 15mm |
| Validation (X2) | A4 | Portrait | 25mm | 20mm | 25mm | 15mm |

---

## 2. Universal Sheet Composition (XLSX)

### 2.1 Workbook Structure

```
Every XLSX has these sheets (in order):

1. "Cover"           — project info + document metadata (visible)
2. "[Main Data]"     — primary content (e.g., "BOQ", "Load Schedule")
3. "[Summary]"       — totals/rollup (if applicable)
4. "_metadata"       — audit tag + provenance (HIDDEN)

Sheet tab colors:
   Cover:     blue (#2563EB)
   Main:      default (no color)
   Summary:   green (#16A34A)
   _metadata: red (#DC2626) — signals "system, do not edit"
```

### 2.2 Standard Cell Dimensions

```
Header row height:        25 pt  (taller for emphasis)
Data row height:          18 pt  (standard)
Section divider row:      22 pt

Column widths (Excel units):
   ID/Code column:        8     (e.g., "A-101", "F1")
   Description column:    40    (long text)
   Quantity column:       12
   Unit column:           8
   Unit price column:     14
   Total column:          16
   Notes column:          30
   Source column:         20
```

### 2.3 Freeze Panes

```
Standard: freeze row 1 (header) + column A (ID)
   → freeze_panes = "B2"

For sheets with multi-row header:
   → freeze_panes = "B4" (header occupies rows 1-3)
```

---

## 3. Cover Page Template

Used as page 1 of multi-page PDFs (C1, X1, X2) and "Cover" sheet of XLSX.

### 3.1 PDF Cover Page Layout

```
┌─────────────────────────────────────────────────────────────┐
│                                                             │ ← 50mm top space
│                    [SCAFFOLD LOGO]                          │ ← 40mm height, centered
│                                                             │
│                                                             │ ← 30mm space
│  ═══════════════════════════════════════════════════════    │
│                                                             │
│            {DOCUMENT TITLE}                                 │ ← 24pt bold, centered
│            e.g., STRUCTURAL CALCULATION                     │
│                                                             │
│  ═══════════════════════════════════════════════════════    │
│                                                             │ ← 20mm space
│                                                             │
│  Project:        {project.name}                             │ ← 12pt
│  Document Code:  {code}  (e.g., C1)                         │
│  Date:           {date}                                     │
│  Revision:       {revision}                                 │
│                                                             │
│  Prepared by:    SCAFFOLD AI                                │
│  Reviewed by:    _______________                           │ ← signoff line
│  Approved by:    _______________  (Engineer, license: ___)  │
│                                                             │
│                                                             │ ← flexible space
│  ───────────────────────────────────────────────────────    │
│  DISCLAIMER:                                                │ ← 9pt
│  This document is AI-generated as a starting point for      │
│  engineer review. It is PRELIMINARY until signed by a       │
│  licensed engineer. Verify all values before construction.  │
│  ───────────────────────────────────────────────────────    │
│                                                             │
│  Audit: SCAFFOLD-RUN:{proj}:{v}:{run}:{exp}                 │ ← 7pt, gray
└─────────────────────────────────────────────────────────────┘

Measurements (A4 portrait):
   Logo:           40mm height, centered horizontally
   Title:          24pt bold, centered, 30mm below logo
   Title rule:     0.5mm line above + below title
   Project info:   12pt, left-aligned, starts at 110mm from top
   Signoff lines:  12pt, with underline placeholder
   Disclaimer:     9pt, boxed, at 230mm from top
   Audit tag:      7pt gray, very bottom
```

### 3.2 XLSX Cover Sheet Layout

```
     A                    B
1    [SCAFFOLD]           (merged A1:D3, logo + title)
2
3
4    Project:             {project.name}
5    Document:            {code} - {title}
6    Date:                {date}
7    Revision:            {revision}
8
9    Prepared by:         SCAFFOLD AI
10   Reviewed by:         [signoff]
11   Approved by:         [signoff]
12
13   DISCLAIMER:          (merged, wrapped text)
14
15   Audit Tag:           {scaffold_tag}

Cell styles:
   A1:D3   merged, 36pt, fill blue, white text (title banner)
   A4:A11  bold, right-aligned, 11pt
   B4:B11  regular, left-aligned, 11pt
   A13     merged A13:D14, 9pt, wrap, light gray fill
   B15     7pt, gray
```

### 3.3 Disclaimer Text (Standard)

```
English:
"This document is AI-generated by SCAFFOLD as a starting point for
engineer review. It is PRELIMINARY and not valid for construction
until reviewed and signed by a licensed engineer. All dimensions,
quantities, and calculations must be verified against site conditions
and applicable codes before use."

Thai:
"เอกสารนี้สร้างโดยระบบ AI ของ SCAFFOLD เพื่อเป็นจุดเริ่มต้นสำหรับการ
ตรวจสอบโดยวิศวกร เอกสารนี้เป็นแบบเบื้องต้น (PRELIMINARY) และไม่สามารถ
ใช้ในการก่อสร้างได้จนกว่าจะได้รับการตรวจสอบและลงนามโดยวิศวกรผู้มีใบอนุญาต
ต้องตรวจสอบขนาด ปริมาณ และการคำนวณทั้งหมดกับสภาพหน้างานและกฎหมายที่
เกี่ยวข้องก่อนใช้งาน"

Display: English first, Thai below (per L3 English-first lock).
After engineer signoff: replace "PRELIMINARY" with signoff stamp.
```

---

## 4. Page Header / Footer

### 4.1 PDF Running Header (pages 2+)

```
┌─────────────────────────────────────────────────────────────┐
│ {project.name}              {document title}      {code}    │ ← 9pt, gray rule below
├─────────────────────────────────────────────────────────────┤
                          ↑ 0.3mm rule line

Measurements:
   Height:          12mm
   Left:            project name, 9pt, left-aligned
   Center:          document title, 9pt, centered
   Right:           document code, 9pt, right-aligned
   Rule:            0.3mm gray line below header
```

### 4.2 PDF Running Footer (all pages)

```
├─────────────────────────────────────────────────────────────┤
│ SCAFFOLD | {date}        Page {n} of {total}    {audit_tag}  │ ← 7pt gray
└─────────────────────────────────────────────────────────────┘

Measurements:
   Height:          10mm
   Left:            "SCAFFOLD | {date}", 7pt gray
   Center:          "Page N of M", 7pt gray
   Right:           audit tag (truncated to fit), 7pt gray
   Rule:            0.3mm gray line above footer
```

### 4.3 Drawing Sheet Title Block (A3 drawings — replaces header/footer)

```
Per BIM Convention §10.1, drawing sheets use title block instead.
Title block content (180 × 80mm, bottom-right):

┌────────────────────────────────────────────────────────┐
│ [LOGO]  {PROJECT NAME}                    {SHEET NO}    │ ← top strip 20mm
│         {project address / lot}                          │
├──────────────────┬──────────────┬──────────────────────┤
│ DRAWING TITLE    │ DRAWN: AI    │ DATE: {date}          │ ← mid strip 30mm
│ {title}          │ CHK: ___     │ SCALE: {scale}        │
│                  │ APP: ___     │ SIZE: A3              │
├──────────────────┴──────────────┴──────────────────────┤
│ REV {r} | {date} | {description} | {audit_tag}          │ ← bottom strip 30mm
└────────────────────────────────────────────────────────┘

Font sizes:
   Sheet number:    14pt bold
   Project name:    10pt bold
   Drawing title:   9pt bold
   Field labels:    7pt
   Field values:    8pt
   Audit tag:       6pt gray
```

---

## 5. Font Hierarchy

### 5.1 PDF Font Stack

```
Primary font:        Sarabun (Thai-capable, Google Fonts)
Fallback:            Noto Sans Thai → Arial Unicode MS → sans-serif

Hierarchy:
   H1 (doc title):       24pt bold
   H2 (section):         16pt bold
   H3 (subsection):      13pt bold
   H4 (minor heading):   11pt bold
   Body:                 10pt regular
   Body small:           9pt regular
   Caption:              8pt regular
   Footnote/audit:       7pt regular gray
   Table header:         10pt bold
   Table cell:           9pt regular

Line height (leading):
   Body:                 1.4× (14pt for 10pt text)
   Headings:             1.2×
   Tables:               1.15×

Paragraph spacing:
   Before H2:            12pt
   After H2:             6pt
   Before H3:            8pt
   After H3:             4pt
   Between paragraphs:   6pt
```

### 5.2 XLSX Font

```
Font:                Sarabun (or Calibri fallback if Sarabun unavailable)
   Header cells:        11pt bold
   Data cells:          10pt regular
   Total row:           11pt bold
   Cover title:         36pt bold
   Notes:               9pt regular
   Metadata sheet:      9pt regular
```

### 5.3 DXF Text (per BIM Convention §05)

```
Style: SCAFFOLD_STD (Sarabun)
   Already specified in BIM Convention §05.2.
   This document does not override.
```

---

## 6. Color Palette

### 6.1 SCAFFOLD Brand Colors

```
Primary blue:      #2563EB  (RGB 37, 99, 235)   — headers, accents
Dark text:         #1F2937  (RGB 31, 41, 55)    — body text
Gray text:         #6B7280  (RGB 107, 114, 128) — captions, footer
Light gray:        #E5E7EB  (RGB 229, 231, 235) — table borders, fills
Success green:     #16A34A  (RGB 22, 163, 74)   — PASS status
Warning amber:     #D97706  (RGB 217, 119, 6)   — WARNING status
Error red:         #DC2626  (RGB 220, 38, 38)   — FAIL status
White:             #FFFFFF
Pure black:        #000000  — drawing lines only
```

### 6.2 Status Color Usage

```
In tables with status columns (X2 Validation Report, X3 compliance):
   PASS / COMPLY:    green fill #DCFCE7, green text #16A34A
   WARNING:          amber fill #FEF3C7, amber text #D97706
   FAIL / NO-COMPLY: red fill #FEE2E2, red text #DC2626
   INFO:             gray fill #F3F4F6, gray text #6B7280
```

### 6.3 Drawing Colors

```
Per BIM Convention §04 (ACI colors).
This document does not override drawing colors.
Brand colors apply ONLY to non-drawing elements:
   - Title block accents
   - Cover page banner
   - Table headers in schedules
   - Status indicators
```

---

## 7. PDF Document Templates

### 7.1 A1 Floor Plan (drawing-heavy)

```
ASCII LAYOUT (A3 landscape):
┌─────────────────────────────────────────────────────────────┐
│                                          N↑                  │ ← north arrow top-right
│                                                             │
│        ┌──────────────────────────────────┐                 │
│        │  ╔════════════════════════════╗  │                 │
│        │  ║  Bedroom 1    Bedroom 2    ║  │                 │
│        │  ║  16.0 m²      12.0 m²      ║  │                 │
│        │  ║                            ║  │  ← floor plan    │
│        │  ║  Living       Kitchen      ║  │     drawing      │
│        │  ║  24.0 m²      10.0 m²      ║  │                 │
│        │  ╚════════════════════════════╝  │                 │
│        └──────────────────────────────────┘                 │
│         ←──────── dimensions ────────→                       │
│                                          ┌─────────────────┐ │
│         Scale 1:50                       │  TITLE BLOCK    │ │
│         ▬▬▬▬▬ 0 1 2 3 4 5m              │  GROUND FLOOR   │ │
│                                          │  A-101          │ │
└──────────────────────────────────────────┴─────────────────┘

MEASUREMENT TABLE:
┌──────────────────────┬─────────────────────────────────┐
│ Element              │ Specification                    │
├──────────────────────┼─────────────────────────────────┤
│ Sheet                │ A3 landscape (420×297mm)         │
│ Margin               │ 10mm all sides                   │
│ Drawing area         │ ~390×195mm (after title block)   │
│ Plan position        │ centered in drawing area          │
│ Plan scale           │ 1:50 (auto 1:100 if won't fit)   │
│ North arrow          │ 50mm dia, top-right, 15mm inset  │
│ Scale bar            │ 100mm long, bottom-left of plan   │
│ Title block          │ 180×80mm, bottom-right            │
│ Room label font      │ 5mm sheet height (Bedroom 1)      │
│ Area font            │ 3.5mm sheet height (16.0 m²)      │
│ Dimension font       │ 3.5mm sheet height                │
│ Wall line weight     │ 0.50mm (color 7)                  │
│ Dimension line       │ 0.25mm (color 3)                  │
└──────────────────────┴─────────────────────────────────┘

Layout algorithm:
1. Compute plan bounding box (model space mm)
2. Determine scale: prefer 1:50; if plan > drawing area, try 1:100
3. Center plan in drawing area (excluding title block zone)
4. Place north arrow top-right, 15mm from edges
5. Place scale bar bottom-left of plan
6. Render title block bottom-right
```

### 7.2 E1 Single Line Diagram (diagram + table)

```
ASCII LAYOUT (A3 landscape):
┌─────────────────────────────────────────────────────────────┐
│  SINGLE LINE DIAGRAM            │   PANEL SCHEDULE LP1        │
│                                 │                             │
│   [MDB 100A]                    │  ┌──┬──────────┬────┬────┐ │
│      │                          │  │# │ Desc     │ W  │ A  │ │
│      ├─[LP1 63A]                │  ├──┼──────────┼────┼────┤ │
│      │   ├─ C1 Lighting (16A)   │  │1 │ Lighting │800 │16 │ │
│      │   ├─ C2 Outlets (20A)    │  │2 │ Outlets  │2400│20 │ │
│      │   └─ C3 AC (32A)         │  │3 │ AC       │3600│32 │ │
│      │                          │  │..│ ...      │... │.. │ │
│      └─[Ground TN-C-S]          │  └──┴──────────┴────┴────┘ │
│         ▽ ≤5Ω                   │   Total: 6,800 W            │
│                                 │                             │
│  Left half: diagram (50%)       │   Right half: table (50%)   │
│                                 ┌─────────────────┐           │
│                                 │  TITLE BLOCK     │          │
│                                 │  E-401 / E1      │          │
└─────────────────────────────────┴─────────────────┘          │

MEASUREMENT TABLE:
┌──────────────────────┬─────────────────────────────────┐
│ Element              │ Specification                    │
├──────────────────────┼─────────────────────────────────┤
│ Layout split         │ 50% diagram | 50% schedule       │
│ Diagram zone         │ left 195mm width                 │
│ Schedule zone        │ right 195mm width                │
│ Diagram symbols      │ per BIM Convention §09.2.2       │
│ Table header fill    │ brand blue #2563EB, white text   │
│ Table row height     │ 6mm                              │
│ Table font           │ 8pt cell, 9pt header             │
│ Circuit line weight  │ 0.35mm (color 5)                 │
│ Total row            │ bold, top border 0.5mm           │
└──────────────────────┴─────────────────────────────────┘
```

### 7.3 C1 Structural Calculation (text + tables + formulas)

```
ASCII LAYOUT (A4 portrait, multi-page):

PAGE 1: Cover (per §3.1)

PAGE 2+:
┌───────────────────────────────────┐
│ {project}    STRUCT CALC    C1     │ ← header
├───────────────────────────────────┤
│                                   │
│ 1. MATERIAL SPECIFICATIONS         │ ← H2 16pt
│                                   │
│ Concrete: Fc' = 240 ksc            │ ← body 10pt
│ Rebar: SD40, Fy = 4,000 ksc        │
│                                   │
│ 2. LOAD CALCULATION                │ ← H2
│                                   │
│ 2.1 Dead Load                      │ ← H3 13pt
│                                   │
│   Slab self-weight:                │
│   = 0.15m × 2400 kg/m³             │ ← formula, mono font
│   = 360 kg/m²                      │
│                                   │
│   ┌──────────┬─────────┬────────┐  │ ← table
│   │ Element  │ Load    │ Unit   │  │
│   ├──────────┼─────────┼────────┤  │
│   │ Slab     │ 360     │ kg/m²  │  │
│   │ Finishes │ 120     │ kg/m²  │  │
│   │ DL total │ 480     │ kg/m²  │  │
│   └──────────┴─────────┴────────┘  │
│                                   │
├───────────────────────────────────┤
│ SCAFFOLD | date    Page 2 of 8    │ ← footer
└───────────────────────────────────┘

MEASUREMENT TABLE:
┌──────────────────────┬─────────────────────────────────┐
│ Element              │ Specification                    │
├──────────────────────┼─────────────────────────────────┤
│ Page size            │ A4 portrait                      │
│ Body width           │ 170mm                            │
│ Section heading (H2) │ 16pt bold, 12pt space before     │
│ Subsection (H3)      │ 13pt bold, 8pt space before      │
│ Body text            │ 10pt, 1.4 line height            │
│ Formula text         │ 10pt monospace, indented 10mm    │
│ Table                │ full body width, 9pt cells       │
│ Table header fill    │ light gray #E5E7EB               │
│ Result emphasis      │ bold + amber highlight           │
│ Page break           │ before each major section (H2)   │
└──────────────────────┴─────────────────────────────────┘
```

### 7.4 X1 Project Summary (owner-facing report)

```
ASCII LAYOUT (A4 portrait, multi-page):

PAGE 1: Cover (per §3.1) — owner-friendly, more Thai allowed

PAGE 2: Table of Contents
┌───────────────────────────────────┐
│ TABLE OF CONTENTS                  │
│                                   │
│ 1. Project Overview ........... 3  │
│ 2. Design Summary ............. 4  │
│ 3. Document List .............. 5  │
│ 4. Drawings (Architecture) .... 6  │
│ 5. Engineering ................ 8  │
│ 6. Next Steps ................ 10  │
└───────────────────────────────────┘

PAGE 3+: Body sections
┌───────────────────────────────────┐
│ 1. PROJECT OVERVIEW                │
│                                   │
│ Property:    50 sq.wah lot         │
│ Building:    2-story house         │
│ Bedrooms:    3                     │
│ Bathrooms:   2                     │
│ Orientation: North-facing          │
│ Budget:      2,500,000 THB         │
│                                   │
│ 3. DOCUMENT LIST                   │
│   ┌──────┬───────────────┬──────┐  │
│   │ Code │ Document      │Status│  │
│   ├──────┼───────────────┼──────┤  │
│   │ A1   │ Floor Plans   │ ✓    │  │
│   │ A6   │ Sections      │ ✓    │  │
│   │ ...  │ ...           │ ...  │  │
│   └──────┴───────────────┴──────┘  │
└───────────────────────────────────┘

MEASUREMENT TABLE:
┌──────────────────────┬─────────────────────────────────┐
│ Element              │ Specification                    │
├──────────────────────┼─────────────────────────────────┤
│ Page size            │ A4 portrait                      │
│ TOC                  │ page 2, dot leaders to page #    │
│ Section heading      │ 16pt bold blue #2563EB           │
│ Info table           │ 2-column (label : value)         │
│ Document list        │ 3-column with status icons       │
│ Status icon          │ ✓ green, ⏳ amber, ✗ red         │
│ Language             │ EN primary, Thai secondary OK    │
│ Tone                 │ owner-friendly (less jargon)     │
└──────────────────────┴─────────────────────────────────┘
```

---

## 8. XLSX Document Templates

### 8.1 A5 Architecture BOQ

```
SHEET: "BOQ"
     A      B                      C      D      E          F          G
1   Code   Description            Qty    Unit   UnitPrice  Total      Source
    ───────────────────────────────────────────────────────────────────────  ← header (blue fill)
2   01.00  EARTHWORK                                                          ← section divider
3   01.01  Site clearing          200    m²     50         10,000     Rate2026
4   01.02  Excavation             80     m³     350        28,000     Rate2026
5   02.00  CONCRETE                                                          ← section divider
6   02.01  Footing concrete Fc240 12     m³     2,800      33,600     Rate2026
...
50         ─────────────────────────────────────────────────────────────
51         GRAND TOTAL                                  2,485,000              ← total row (bold)

MEASUREMENT TABLE:
┌──────────────────────┬─────────────────────────────────┐
│ Element              │ Specification                    │
├──────────────────────┼─────────────────────────────────┤
│ Sheets               │ Cover, BOQ, Summary, _metadata   │
│ Header row           │ row 1, blue fill, white bold 11pt│
│ Col A (Code)         │ width 10, format "@" (text)      │
│ Col B (Description)  │ width 45, left-align             │
│ Col C (Qty)          │ width 10, format #,##0.00        │
│ Col D (Unit)         │ width 8, center                  │
│ Col E (UnitPrice)    │ width 14, format #,##0 "THB"     │
│ Col F (Total)        │ width 16, format #,##0 "THB"     │
│ Col G (Source)       │ width 18, 9pt gray               │
│ Section divider row  │ bold, light blue fill #DBEAFE    │
│ Total formula        │ =SUM(F3:F50)                     │
│ Total row            │ bold, top border, amber fill     │
│ Freeze panes         │ B2 (header + code column)        │
│ Currency             │ THB with comma separator         │
└──────────────────────┴─────────────────────────────────┘

SHEET: "Summary"
   Section subtotals:
     A                B
   1 Section          Subtotal
   2 Earthwork        38,000
   3 Concrete         580,000
   4 Masonry          240,000
   ...
   N GRAND TOTAL      2,485,000

SHEET: "_metadata" (HIDDEN)
   A1: audit_tag    B1: SCAFFOLD-RUN:...
   A2: project_id   B2: {uuid}
   A3: spec_id      B3: {uuid}
   A4: generated    B4: {iso timestamp}
   A5: doc_code     B5: A5
```

### 8.2 E2 Load Schedule

```
SHEET: "Load Schedule"
     A    B            C        D       E      F        G       H
1   Ckt  Description  ConnW    DemF    DemW   Wire     Bkr     Phase
    ────────────────────────────────────────────────────────────────  ← header
2   1    Lighting LR  800      1.0     800    2.5mm²   16A     L1
3   2    Outlets LR   2400     0.7     1680   4.0mm²   20A     L1
4   3    AC Bedroom   3600     1.0     3600   6.0mm²   32A     L2
...
N        TOTALS       12000            9200                            ← total row

MEASUREMENT TABLE:
┌──────────────────────┬─────────────────────────────────┐
│ Element              │ Specification                    │
├──────────────────────┼─────────────────────────────────┤
│ Sheets               │ Cover, Load Schedule, _metadata  │
│ Col A (Ckt)          │ width 6, center                  │
│ Col B (Description)  │ width 30, left                   │
│ Col C (ConnW)        │ width 10, #,##0 "W"              │
│ Col D (DemF)         │ width 8, 0.0 (demand factor)     │
│ Col E (DemW)         │ width 10, #,##0 "W", formula =C*D│
│ Col F (Wire)         │ width 10, text (e.g., 2.5mm²)    │
│ Col G (Bkr)          │ width 8, text (e.g., 16A)        │
│ Col H (Phase)        │ width 8, center (L1/L2/L3)       │
│ DemW formula         │ =C2*D2 (connected × demand)      │
│ Total row            │ =SUM, bold, top border           │
│ Freeze panes         │ B2                               │
└──────────────────────┴─────────────────────────────────┘
```

---

## 9. DXF Output Composition

### 9.1 DXF File Structure

```
Per BIM Convention §01-§14, DXF geometry rules are locked.
This section covers FILE-LEVEL composition only.

DXF must contain:
1. HEADER section:
   $INSUNITS = 4 (mm)
   $ACADVER = AC1024 (R2010)
   $EXTMIN / $EXTMAX (drawing extents)
   $LTSCALE = 40 (for 1:50)

2. TABLES section:
   - LAYER table: all layers per BIM Convention §03
   - LTYPE table: CONTINUOUS, DASHED, CENTER, etc.
   - STYLE table: SCAFFOLD_STD text style (Sarabun)
   - DIMSTYLE: SCAFFOLD_DIM

3. BLOCKS section:
   - All symbols per BIM Convention §12 (doors, windows, etc.)
   - Title block as a block
   - North arrow as a block

4. ENTITIES section (model space):
   - Geometry on appropriate layers

5. OBJECTS section:
   - XDATA dictionary
   - SCAFFOLD appid for audit tag

6. Paper space layout:
   - Viewport showing model at scale
   - Title block inserted
```

### 9.2 DXF Naming + Output

```
filename pattern: {code}_{name}_{project_short}.dxf
   e.g., A1_floor_plan_ground_proj123.dxf

One DXF per drawing (not combined):
   A1_floor_plan_ground.dxf
   A1_floor_plan_floor2.dxf
   (each floor = separate DXF)

Encoding: UTF-8 (with $DWGCODEPAGE = ANSI_874 for Thai if needed)
Line endings: CRLF (DXF standard)
```

### 9.3 DXF Audit Tag (XDATA)

```
Registered application: "SCAFFOLD"

On title block entity (or a dedicated marker point at origin):
   XDATA:
      1001 "SCAFFOLD"
      1000 "SCAFFOLD-RUN:{proj}:{v}:{run}:{exp}"
      1000 "doc_code:A1"
      1000 "generated:{iso_timestamp}"
      1000 "scale:1:50"

Per entity (walls, doors, etc.):
   XDATA:
      1001 "SCAFFOLD"
      1000 "object_id:{uuid}"
      1000 "object_type:wall"
```

---

## 10. ZIP Package Composition

### 10.1 Package Structure

```
{project_name}_{audience}_{date}.zip
│
├── README.md                    ← what's in this package
├── cover.pdf                    ← project cover sheet (from X1 page 1)
├── manifest.json                ← file list + SHA-256 + audit tags
│
├── 01_Architecture/
│   ├── A1_floor_plan_ground.pdf
│   ├── A1_floor_plan_floor2.pdf
│   ├── A2_elevations.pdf
│   ├── A3_door_schedule.xlsx
│   ├── A4_window_schedule.xlsx
│   ├── A5_boq.xlsx
│   ├── A6_section_AA.pdf
│   ├── A6_section_BB.pdf
│   └── A7_roof_plan.pdf
│
├── 02_Electrical/               ← engineer + (limited for owner/contractor)
│   ├── E1_single_line_diagram.pdf   ← engineer ONLY
│   ├── E2_load_schedule.xlsx        ← engineer ONLY
│   ├── E3_lighting_plan.pdf
│   ├── E4_receptacle_plan.pdf
│   └── E5_autolisp.lsp              ← engineer ONLY
│
├── 03_Civil/                    ← engineer ONLY (mostly)
│   ├── C1_structural_calc.pdf       ← engineer ONLY
│   ├── C2_rebar_schedule.xlsx       ← engineer ONLY
│   ├── C3_load_combinations.pdf     ← engineer ONLY
│   └── C4_foundation_plan.pdf
│
├── 04_Sanitary/
│   ├── S1_pipe_layout.pdf
│   ├── S2_fixture_schedule.xlsx
│   └── S3_pump_tank_calc.pdf
│
├── 05_Site_and_Summary/
│   ├── X1_project_summary.pdf
│   ├── X2_validation_report.pdf     ← engineer ONLY
│   └── X3_site_plan.pdf
│
└── DXF/                         ← CAD files (engineer + contractor)
    ├── A1_floor_plan_ground.dxf
    ├── A7_roof_plan.dxf
    └── ...
```

### 10.2 Audience Gating

```
Per BIM Convention + DoD §3:

OWNER package — EXCLUDES:
   E1, E2, E5 (electrical engineering detail)
   C1, C2, C3 (structural calc detail)
   X2 (validation report — technical)
   DXF files (CAD — not owner-relevant)
   ↑ Owner gets: A*, E3, E4, C4, S*, X1, X3

ENGINEER package — INCLUDES ALL:
   Every document + all DXF files

CONTRACTOR package — EXCLUDES:
   E1, E5 (SLD + AutoLISP — design intent)
   C1, C3 (calc — engineer's domain)
   X2 (validation)
   ↑ Contractor gets: A*, E2, E3, E4, C2, C4, S*, X1, X3 + DXF
```

### 10.3 manifest.json Schema

```json
{
  "package_audience": "engineer",
  "project_id": "uuid",
  "spec_id": "uuid",
  "design_run_id": "uuid",
  "generated_at": "2026-05-20T14:30:00Z",
  "audit_tag": "SCAFFOLD-RUN:proj:v:run:pkg",
  "file_count": 22,
  "files": [
    {
      "code": "A1",
      "path": "01_Architecture/A1_floor_plan_ground.pdf",
      "size_bytes": 251030,
      "sha256": "abc123...",
      "audience_visible": ["owner", "engineer", "contractor"]
    }
  ]
}
```

### 10.4 README.md Template (in ZIP)

```markdown
# {Project Name} — {Audience} Package

Generated by SCAFFOLD on {date}

## What's in this package

This package contains {file_count} documents for your project.

| Folder | Contents |
|--------|----------|
| 01_Architecture | Floor plans, elevations, sections, schedules, BOQ |
| 02_Electrical | Lighting + receptacle plans |
| 03_Civil | Foundation plan |
| 04_Sanitary | Plumbing layout + schedules |
| 05_Site_and_Summary | Project summary + site plan |
| DXF | CAD files (open in AutoCAD) |

## Important Notice

These documents are AI-generated as a STARTING POINT.
They are PRELIMINARY and require review by a licensed engineer
before construction. See cover.pdf for full disclaimer.

## Questions?

Contact: {support contact}
```

---

## 11. Cross-Document Conventions

### 11.1 Filename Convention (Master)

```
PDF/XLSX:   {code}_{descriptive_name}_{project_short}.{ext}
DXF:        {code}_{descriptive_name}_{project_short}.dxf
Package:    {project_name}_{audience}_{date}.zip

project_short: first 8 chars of project_id

Examples:
   A1_floor_plan_ground_a1b2c3d4.pdf
   A5_boq_a1b2c3d4.xlsx
   C4_foundation_plan_a1b2c3d4.pdf
   X3_site_plan_a1b2c3d4.pdf
   MyHouse_engineer_2026-05-20.zip
```

### 11.2 Cross-Reference Notation

```
When document A refers to document B:
   "See Sheet A-301 (Section A-A)"
   "Refer to C4 Foundation Plan"
   "Per E2 Load Schedule, circuit 3"

In PDF: cross-reference as plain text (clickable bookmark = Level 3)
In drawing: section marker with sheet number
```

### 11.3 Revision Tracking

```
Every document footer/title block shows:
   REV {n} | {date} | {description}

Revision 0: Initial AI generation
Revision 1+: After engineer markup

Revision cloud (drawing): per BIM Convention layer X-REVN
```

### 11.4 Engineer Signoff Stamp Position

```
Before signoff: "PRELIMINARY" watermark (diagonal, light gray, 60pt)
After signoff:
   PDF: signoff block in title block / cover page filled with:
      - Engineer name
      - License number (กว.)
      - Date signed
      - Digital signature hash
   Watermark removed.

Position: title block "APP:" field (drawings) or cover page (reports).
```

---

## 12. Sample Mockups

### 12.1 Sample A5 BOQ Cover Sheet (rendered description)

```
A user opening A5_boq.xlsx sees:

TAB 1 "Cover" (blue tab):
   Large SCAFFOLD banner across top (rows 1-3, blue, white text)
   "ARCHITECTURE BILL OF QUANTITIES"
   Project: My House Project
   Document: A5 - Architecture BOQ
   Date: 2026-05-20
   Disclaimer box (gray, wrapped text)
   Audit tag (small gray)

TAB 2 "BOQ" (default tab):
   Frozen header row (blue)
   Section dividers (light blue) grouping: Earthwork, Concrete, Masonry...
   ~50 line items with quantities + prices + sources
   Grand total row (bold, amber) at bottom

TAB 3 "Summary" (green tab):
   Section subtotals
   Grand total matching BOQ tab

TAB 4 "_metadata" (red tab, hidden):
   System data — audit tags, IDs
```

### 12.2 Sample C1 Page (rendered description)

```
A user opening C1_structural_calc.pdf sees:

PAGE 1: Cover
   SCAFFOLD logo centered
   "STRUCTURAL CALCULATION" title
   Project info + signoff lines
   PRELIMINARY watermark (diagonal)
   Disclaimer

PAGE 2-8: Calculation body
   Section 1: Material Specs
   Section 2: Load Calculation (with formulas in mono font)
   Section 3: Member Design (tables)
   Section 4: Load Combinations
   Each page: running header + footer with page number
   Engineer signoff line at end
```

---

## 13. Acceptance Criteria

### 13.1 Universal (every document)

```
☐ Correct page/sheet size per §1.3 / §2
☐ Margins per §1.3
☐ Cover page present (multi-page PDF + XLSX) per §3
☐ Header/footer per §4 (or title block for drawings)
☐ Font hierarchy per §5
☐ Brand colors per §6 (non-drawing elements)
☐ Audit tag visible
☐ Disclaimer present (PRELIMINARY until signoff)
☐ Filename per §11.1
☐ No mojibake
```

### 13.2 PDF Documents

```
☐ A1 follows §7.1 layout (drawing centered + title block)
☐ E1 follows §7.2 layout (50/50 diagram/table)
☐ C1 follows §7.3 layout (A4 multi-page + formulas)
☐ X1 follows §7.4 layout (cover + TOC + sections)
☐ Multi-page docs have running header/footer
☐ Page numbers correct ("Page N of M")
```

### 13.3 XLSX Documents

```
☐ A5 follows §8.1 (Cover, BOQ, Summary, _metadata sheets)
☐ E2 follows §8.2 (Cover, Load Schedule, _metadata)
☐ Header row styled (blue fill, white bold)
☐ Currency in THB with separator
☐ Formulas calculate (=SUM, =C*D)
☐ Freeze panes set
☐ _metadata sheet hidden with audit tag
☐ Tab colors per §2.1
```

### 13.4 DXF

```
☐ File structure per §9.1
☐ Filename per §9.2
☐ Audit tag XDATA per §9.3
☐ All geometry rules per BIM Convention (Layer 2)
```

### 13.5 ZIP Package

```
☐ Structure per §10.1
☐ README.md present
☐ cover.pdf present
☐ manifest.json valid per §10.3
☐ Audience gating enforced per §10.2
☐ No engineer-only files in owner/contractor packages
☐ SHA-256 in manifest matches actual files
```

### 13.6 Test Mapping

```
§13 acceptance → Test Handoff File 02 + File 06:
   §13.1 universal → File 02 §2-7 (per-doc semantic)
   §13.2 PDF → File 02 PDF tests
   §13.3 XLSX → File 02 XLSX tests
   §13.4 DXF → File 02 §8 DXF tests
   §13.5 ZIP → File 06 package validation
```

---

## 14. Glossary

| Term | Meaning |
|---|---|
| **Layer 4** | This document — layout/format spec |
| **Cover page** | First page with project info + disclaimer (§3) |
| **Title block** | Drawing sheet metadata box, bottom-right (§4.3) |
| **Running header** | Repeated header on pages 2+ (§4.1) |
| **Freeze panes** | XLSX locked rows/columns (§2.3) |
| **_metadata sheet** | Hidden XLSX sheet with audit data (§8.1) |
| **Audience gating** | Filtering documents per owner/engineer/contractor (§10.2) |
| **manifest.json** | Package file inventory with hashes (§10.3) |
| **PRELIMINARY** | Status before engineer signoff (§11.4) |
| **pt** | Point, 1/72 inch ≈ 0.353mm (typography unit) |
| **FAR** | Floor Area Ratio (building coverage) |

---

## Revisions

| Revision | Date | Author | Changes |
|---|---|---|---|
| 1.0 | 2026-05-20 | Omnia + นายท่าน | Initial layout spec (6 core docs + DXF + ZIP) |

---

## End of Document Layout Specification

```
This is Layer 4. Combined with Layers 1-3 + 5, SCAFFOLD now has
complete documentation: what's done, how to draw, what goes in,
how it looks, and how to prove it.

6 documents specified in detail. Remaining 15 extrapolate from these
patterns. When a 16th pattern emerges → add it here, don't invent silently.

The lock is the freedom. The format enables consistency.
```
