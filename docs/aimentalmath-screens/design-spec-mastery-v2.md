# Mastery & Analytics Screen ? Refined Design Spec (v2)

**Medium:** Soft Neubrutalism Design System  
**Target:** `Page 1` (Section: `AI Mental Math - Mobile Experience & Custom Components`)  
**Date:** 2026-08-28

---

## 1. Intent & Purpose
- **Role:** Replaces dead stub `:feature:feature3` with rich longitudinal learning analytics, calculation speed curves, and working memory diagnostics.
- **Platform:** Android Mobile (390 x 844 dp viewport target, Jetpack Compose).

---

## 2. Structure & Visual Components
Root container: `AppPageFrame` (`#F8FAFC`, padding: `16dp`).

1. **Mastery Overview Grid (2x2 Metric Cards):**
   - Card 1: **Calculation Velocity** -> `28.4` cards/min (`+12% this week`).
   - Card 2: **Accuracy Index** -> `96.2%` (`#059669`).
   - Card 3: **Total Exercises Solved** -> `1,420` problems.
   - Card 4: **Current Habit Streak** -> `14 Days` (`#F59E0B`).

2. **Operation Breakdown Card:**
   - Progress bars comparing mastery across 7 Sticker operations: Addition (98%), Subtraction (92%), Multiplication (84%), Division (76%), Fractions (81%), Decimals (88%), Short Cuts (65%).

3. **Working Memory & Bottleneck Diagnostic Panel:**
   - Identifies slow factor pairs (e.g., `x 17` or `Table II Column D`) and suggests targeted spiral review sessions.
