# AIMentalMath ? Streamlined 3-Tab Architecture & Redundancy Purge

**Date:** 2026-08-28  
**Pedagogical Blueprint:** Henry Sticker's *How to Calculate Quickly*

---

## 1. Redundancy Purge: Modules Eliminated

The previous codebase was cluttered with starter boilerplate and dead stubs. All of the following are definitively eliminated:

1. **`:feature:pokedex` (REMOVED):**
   - 100% domain mismatch (PokeAPI client in a mental math app).
   - Eliminated 18 hardcoded color hex values and third-party image libraries.
   - Replaced by `:feature:curriculum` (Curriculum Roadmap).
2. **`:feature:feature2` (REMOVED):**
   - Empty `Box` stub with leftover template inbox copy (`"Inbox"`, `"Mark all read"`).
   - Removed dead-end route `Route.Feature2`.
3. **`:feature:feature3` (REMOVED / REPURPOSED):**
   - Empty `Box` stub with template enterprise 2FA copy (`"Settings"`, `"2FA enforced"`).
   - Removed dead-end route `Route.Feature3`.
4. **Monolithic `FlashcardScreen.kt` (REFACTORED):**
   - Decomposed into `HomeScreen.kt`, `DrillScreen.kt`, and `SummaryScreen.kt`.
   - Extracted inline keypad into shared `:core:designsystem:component:AppNumericKeypad.kt`.

---

## 2. The Clean 3-Tab Information Architecture

```
???????????????????????????????????????????????????????????????
?                    APP NAVIGATION SHELL                     ?
???????????????????????????????????????????????????????????????
? Tab 1: Curriculum (Roadmap)                                 ?
?        ?? Henry Sticker Chapters 1?9 progression            ?
?        ?? 383 Graded Exercises with Mastery Stars           ?
?        ?? Table IV Primes & Factors Drawer                  ?
?                                                             ?
? Tab 2: Practice (Drill Arena)                               ?
?        ?? High-speed Left-to-Right calculation              ?
?        ?? Zero Scratchpad Mode (Working memory training)    ?
?        ?? Ergonomic Tactile Numeric Keypad                  ?
?        ?? Instant feedback with worked solution tips        ?
?                                                             ?
? Tab 3: Mastery (Analytics & Profile)                        ?
?        ?? Longitudinal calculation velocity (cards/min)     ?
?        ?? Accuracy rate (%) by arithmetic operation         ?
?        ?? Factoring bottleneck diagnostics                  ?
?        ?? Active daily streak arena                         ?
???????????????????????????????????????????????????????????????
```

---

## 3. Route & Navigation Contracts

```kotlin
sealed interface Route {
    @Serializable @Parcelize data class Curriculum(val initialChapterId: Int? = null) : Route
    @Serializable @Parcelize data class Drill(val operation: String? = null, val chapterId: Int? = null) : Route
    @Serializable @Parcelize data object Mastery : Route
    @Serializable @Parcelize data class TechniqueDetail(val techniqueKey: String) : Route
}
```
