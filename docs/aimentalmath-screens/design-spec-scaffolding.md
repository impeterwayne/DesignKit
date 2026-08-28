# Feature2 & Feature3 Scaffolding Retirement — design spec
Source: `feature/feature2/.../Feature2Screen.kt` and `feature/feature3/.../Feature3Screen.kt`
Target: [DELETED & RESTRUCTURED]
Date: 2026-08-28

## 1. Intent
- **Purpose:** Eliminate dead screen stubs (`Feature2Screen`, `Feature3Screen`) and align app navigation around a lean 3-tab architecture.
- **Findings:**
  - `Feature2Screen.kt:9-15`: 16 lines consisting only of `Box(modifier.fillMaxSize())`, accompanied by unused inbox strings (`"Inbox"`, `"Open queue"`, `"Mark all read"`).
  - `Feature3Screen.kt:9-15`: 16 lines consisting only of `Box(modifier.fillMaxSize())`, accompanied by unused settings/2FA strings (`"Settings"`, `"2FA enforced"`).
  - Bottom bar labels these as "League" and "Profile", creating dead-end UI clicks.

## 2. Navigation Restructuring Plan
Current (4 Tabs with 2 Dead Ends & 1 Mismatch):
- Tab 1: "Roadmap" -> Opens PokeAPI Pokemon Grid (Mismatch)
- Tab 2: "Practice" -> Opens Flashcard Screen (Active)
- Tab 3: "League" -> Opens Empty Box (Dead)
- Tab 4: "Profile" -> Opens Empty Box (Dead)

Refined Architecture (3 Clean, High-Value Tabs):
- **Tab 1: Curriculum ("Roadmap", Badge "RD"):** `Route.Curriculum` -> Opens Henry Sticker Chapter Roadmap.
- **Tab 2: Practice ("Drill", Badge "DR"):** `Route.Flashcard` -> Opens Left-to-Right Mental Arithmetic Arena.
- **Tab 3: Progress ("Profile", Badge "PR"):** `Route.Profile` -> Opens User Mastery, Streak Stats & Calculation Velocity.

## 3. Code Removal Checklist
1. Delete `:feature:feature2` module and `settings.gradle.kts` inclusion.
2. Delete `:feature:feature3` module (or implement clean `ProfileScreen.kt` inside `:feature:profile`).
3. Clean `core/navigation/.../Route.kt` by removing `Route.Feature2` and `Route.Feature3`.
4. Update `app/.../NavHost.kt` to define `TopLevelDestination.Curriculum`, `TopLevelDestination.Practice`, `TopLevelDestination.Progress`.
