# Primary Mental Math Drill Screen ? Refined Design Spec (v2)

**Medium:** Soft Neubrutalism Design System  
**Target:** `Page 1` (Section: `AI Mental Math - Mobile Experience & Custom Components`)  
**Date:** 2026-08-28

---

## 1. Intent & Pedagogical Grounding
- **Pedagogical Axiom:** Left-to-Right mental calculation (high-order digits first) per Henry Sticker's *How to Calculate Quickly*.
- **Interaction Rule:** Zero scratchpad mode ? exercises train internal cognitive chunking and working memory.
- **Platform:** Android Mobile (390 x 844 dp viewport target, Jetpack Compose).
- **Vibe:** Tactile, academic precision, energetic instant feedback, soft neubrutalism aesthetic.

---

## 2. Structure & Visual Layout
Root container: `AppPageFrame` (`#F8FAFC`, inner content padding: `16dp`).
Vertical auto-layout stack (Gap: `12dp`):

1. **Header Navigation & Progress Bar:**
   - **Top Bar (Row, Height: 48dp, SpaceBetween):**
     - Back Navigation Button: 40x40dp rounded rectangle (`radius-sm`), `#FFFFFF` fill, `1.5px #1E293B` border, `2px` shadow.
     - Lesson Chip: `AppChip(text = "Addition ? Ex. 1?18", selected = false)`.
     - Habit Streak: `?? 12` (`#F59E0B`) + Timer: `00:45` (`#334155`).
   - **Progress Bar (`AppLinearProgressBar`):** Width: fillMaxWidth, Height: `6dp`, Fill: `#4F46E5`, Track: `#E2E8F0`, Shape: `radius-full`.

2. **Pedagogical Technique Banner (`AppTechniqueBanner`):**
   - Auto-layout Row (Gap: 8dp, Padding: 12dp, Background: `#FFFBEB`, Border: `1.5px solid #F59E0B`, Shadow: `1px 1px 0px #1E293B`, Radius: `10dp`).
   - Icon: Lightbulb (`#D97706`).
   - Tip Copy: *"Left-to-Right Method: Add tens first (40+30=70), then units (7+8=15 -> 85)"* (`typography.bodySmall`, `#1E293B`).

3. **Formula & Calculation Arena (`AppFormulaArena`):**
   - Auto-layout Column (Padding: 20dp, Gap: 12dp, Background: `#FFFFFF`, Border: `2.0px solid #1E293B`, Shadow: `3px 3px 0px #1E293B`, Radius: `14dp`).
   - Operand 1: `47` (45sp Display font, `#0F172A`).
   - Operation Row: Operator `+` (36sp, `#4F46E5`) and Operand 2 `38` (45sp, `#0F172A`).
   - Divider: `140dp` width, `2.0px` solid `#1E293B`.
   - Answer Box: 180dp x 56dp, Radius: `10dp`, Background: `#EEF2FF`, Border: `1.5px solid #4F46E5`, Text: `85` (36sp SemiBold `#4F46E5`), Caret: `2dp` bar in `#4F46E5`.

4. **Tactile Numeric Keypad (`AppNumericKeypad`):**
   - 4x3 Grid (Gap: 8dp, Button Height: 52dp).
   - Digits 1?9, 0: `#FFFFFF` fill, `1.5px #1E293B` border, `2px 2px 0px #1E293B` shadow, Radius: `10dp`, Text: 24sp `#0F172A`.
   - Clear (C) & Backspace (?): `#F1F5F9` fill, `1.5px #1E293B` border, `2px 2px 0px #1E293B` shadow, Text: 14sp `#334155`.
