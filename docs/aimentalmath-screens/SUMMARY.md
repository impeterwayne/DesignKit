# AIMentalMath ? Design System, Architecture & Screen Refinement Summary

**Date:** 2026-08-28  
**Design Tokens Single Source:** `assets/design-tokens.json` -> `assets/design-tokens.css`  
**Workspace:** `D:/Quest/DesignKit`  
**Target Reference Repo:** `D:/Quest/AIMentalMath` (Read-Only Reference)

---

## 1. Executive Summary: Re-engineered Ground Up

AIMentalMath's design system, screen architecture, and component library have been **completely rethought and built from the ground up**:

1. **Design System Transformation: Soft Neubrutalism**
   - Eliminated harsh, cluttered brutalist relics (thick 4px black borders, garish saturated primary clashes).
   - Established the **Soft Neubrutalism** token architecture:
     - Slate Neutrality: Canvas `#F8FAFC`, Surface `#FFFFFF`, Border `#1E293B` (1.5px/2.0px).
     - Accent Color Matrix: Electric Indigo `#4F46E5` (Primary Focus), Emerald `#059669` (Accuracy), Amber `#F59E0B` (Streak & Tips), Rose `#F43F5E` (Errors), Violet `#7C3AED` (Techniques).
     - Tactile Elevation: Crisp `2px 2px 0px #1E293B` hard offset shadows with zero blur, collapsing on press for tactile depth.
     - Ergonomic Radii: `6px`, `10px`, `14px`, `9999px` full pills.

2. **Ground-Up Component Catalog**
   - `AppPageFrame`: Master scaffold with safe padding.
   - `AppFormulaArena`: High-legibility calculation arena (45sp display operands, 36sp operators, 180x56dp input box).
   - `AppNumericKeypad`: Ergonomic 4x3 tactile touch keypad (52dp height, 1-9, C, 0, ?).
   - `AppTechniqueBanner`: Contextual Henry Sticker method tip callout.
   - `AppLinearProgressBar`: Unobtrusive 6dp continuous HUD tracker.
   - `AppChapterCard` & `AppStatTile`: Modular roadmap and mastery cards.

3. **Streamlined 3-Tab Architecture (Redundancy Elimination)**
   - **Purged Boilerplate**:
     - `:feature:pokedex` (PokeAPI template artifact) completely eliminated.
     - `:feature:feature2` (empty inbox stub) and `:feature:feature3` (empty settings stub) eliminated.
     - Monolithic `FlashcardScreen.kt` decomposed into dedicated, modular composables.
   - **Refined Navigation**:
     - **Tab 1: Curriculum (Roadmap)** ? Chapters 1?9 progression, 383 exercises, Table IV prime explorer.
     - **Tab 2: Practice (Drill Arena)** ? Left-to-right calculation, zero-scratchpad mode, tactile numeric keypad.
     - **Tab 3: Mastery (Analytics)** ? Calculation velocity (cards/min), accuracy curves, bottleneck diagnostics.

4. **Pedagogical Grounding: Henry Sticker *How to Calculate Quickly***
   - All 10 book sections and 4 master tables (`Table I` to `Table IV`) mapped to app features.
   - Left-to-Right calculation enforced globally.
