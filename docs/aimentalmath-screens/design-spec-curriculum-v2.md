# Curriculum Roadmap Screen ? Refined Design Spec (v2)

**Medium:** Soft Neubrutalism Design System  
**Target:** `Page 1` (Section: `AI Mental Math - Mobile Experience & Custom Components`)  
**Date:** 2026-08-28

---

## 1. Intent & Purpose
- **Role:** Replaces legacy PokeAPI browser (`:feature:pokedex`) with the structured Henry Sticker curriculum path (Chapters 1?9, 383 exercises).
- **Platform:** Android Mobile (390 x 844 dp viewport target, Jetpack Compose).

---

## 2. Structure & Visual Components
Root container: `AppPageFrame` (`#F8FAFC`, padding: `16dp`).

1. **Header Area (`AppSectionHeader`):**
   - Title: "Curriculum Roadmap" (24sp Bold `#0F172A`).
   - Overline: "HENRY STICKER METHOD" (11sp SemiBold `#4F46E5`).

2. **Total Progress Hero Card (`AppCard`):**
   - Background: `#4F46E5`, Border: `2px solid #1E293B`, Shadow: `3px 3px 0 #1E293B`, Radius: `14dp`.
   - Text: "Total Book Progress: 142 / 383 Exercises" (White).
   - Progress Bar: `AppLinearProgressBar` (Fill: `#10B981`, Track: `rgba(255,255,255,0.3)`).
   - Metrics: Mastery: 84% | Velocity: 24 cards/min | Streak: 12 Days.

3. **Chapter Cards List (Chapters 1?9):**
   - Each Chapter Card: `#FFFFFF` fill, `1.5px #1E293B` border, `2px` shadow, Radius: `12dp`.
   - Chapter Badge & Title: "01 ? Addition Mastery" (16sp SemiBold) + 3 Mastery Stars (`#F59E0B`).
   - Exercises Pill: "Ex. 1?18 (10-Pairs, Left-to-Right, Table I Sprints)".
   - CTA: `AppPrimaryButton("Start Practice")`.

4. **Reference Drawer Launcher:**
   - "Table IV: Prime & Factor Reference Explorer" (Quick bottom sheet launcher).
