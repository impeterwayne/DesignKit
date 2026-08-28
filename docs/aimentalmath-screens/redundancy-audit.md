# AIMentalMath — UI, Architecture & Redundancy Audit

**Target Repository:** `D:\Quest\AIMentalMath` (Read-Only Reference)  
**Harness:** `D:\Quest\DesignKit`  
**Date:** 2026-08-28  

---

## 1. Executive Summary & Redundancy Matrix

The AIMentalMath Android codebase contains a functional core practice loop based on Henry Sticker's *How to Calculate Quickly* in `:feature:flashcard`, built upon an Alibaba Ant Design-derived design system in `:core:designsystem`. However, the app shell is burdened with template scaffolding, dead screen stubs, and legacy sample code from an upstream project template.

### Redundancy & Debt Overview

| Area / Module | Current Status | Root Issue | Proposed Action |
| :--- | :--- | :--- | :--- |
| **`:feature:feature2`** | Dead Stub (`Feature2Screen.kt:9-15`) | Empty `Box`, no contract/VM, template "Inbox" strings | **Delete module & route** or repurpose for Technique Practice. |
| **`:feature:feature3`** | Dead Stub (`Feature3Screen.kt:9-15`) | Empty `Box`, no contract/VM, template "Settings/2FA" strings | **Delete module & route** or implement real Profile/Settings. |
| **`:feature:pokedex`** | PokeAPI Template (`PokedexScreen.kt:1-165`, `PokedexDetailScreen.kt:1-198`) | Full Pokémon browser disguised as "Roadmap" tab; 18 hardcoded colors; duplicate progress components | **Replace completely** with Mental Math Curriculum & Chapter Roadmap. |
| **`:feature:flashcard`** | Active Practice (`FlashcardScreen.kt:1-935`) | 900+ line monolith; inline keypad; inline operation chips; hardcoded font sizes & dimensions | **Refactor into modular composables**; promote `NumericKeypad` to `:core:designsystem`. |
| **`app/navigation`** | Navigation Shell (`NavHost.kt:28-37`, `AppBottomBar.kt:28-111`) | Exposes 4 tabs including dead stubs and Pokemon; `AppBottomBar` reinvents item layout | **Streamline to 3 focused tabs**: Curriculum (Roadmap), Practice (Drill), Progress (Stats). |
| **`docs/navigation.md`** | Documentation | Upstream package names (`com.genesys...`), outdated route names (`Route.Feature1`) | **Update docs** to reflect current package namespace and routes. |

---

## 2. Detailed Screen & Feature Module Audit

### 2.1 `:feature:feature2` (Dead Stub / Scaffolding)
- **Files & Lines:**
  - Screen: [`feature/feature2/.../presentation/Feature2Screen.kt:9-15`](file:///D:/Quest/AIMentalMath/feature/feature2/src/main/java/ai/mentalmath/feature/feature2/presentation/Feature2Screen.kt#L9-L15)
  - Graph: [`feature/feature2/.../navigation/Feature2Graph.kt:20-25`](file:///D:/Quest/AIMentalMath/feature/feature2/src/main/java/ai/mentalmath/feature/feature2/navigation/Feature2Graph.kt#L20-L25)
  - Strings: [`feature/feature2/src/main/res/values/strings.xml:1-11`](file:///D:/Quest/AIMentalMath/feature/feature2/src/main/res/values/strings.xml#L1-L11)
- **Findings:**
  1. `Feature2Screen` consists solely of an empty `Box(modifier = modifier.fillMaxSize())`.
  2. No ViewModel or MVI contract exists.
  3. The strings file contains leftover inbox template copy: `"Inbox"`, `"Open queue"`, `"Mark all read"`, `"No threads in %1$s"`, `"Unread"`, `"Read"`.
  4. The bottom navigation bar in `app` labels this tab as `"League"` (`R.string.nav_feature2`), but there is no gamification or league logic in the module.
  5. Uses package `ai.mentalmath.feature.feature2.presentation`, diverging from `feature3` and `flashcard` which use `.main`.
- **Verdict & Recommendation:** **Remove** `:feature:feature2` and `Route.Feature2` from the project graph.

---

### 2.2 `:feature:feature3` (Dead Stub / Scaffolding)
- **Files & Lines:**
  - Screen: [`feature/feature3/.../main/Feature3Screen.kt:9-15`](file:///D:/Quest/AIMentalMath/feature/feature3/src/main/java/ai/mentalmath/feature/feature3/main/Feature3Screen.kt#L9-L15)
  - Graph: [`feature/feature3/.../navigation/Feature3Graph.kt:20-25`](file:///D:/Quest/AIMentalMath/feature/feature3/src/main/java/ai/mentalmath/feature/feature3/navigation/Feature3Graph.kt#L20-L25)
  - Strings: [`feature/feature3/src/main/res/values/strings.xml:1-9`](file:///D:/Quest/AIMentalMath/feature/feature3/src/main/res/values/strings.xml#L1-L9)
- **Findings:**
  1. `Feature3Screen` consists solely of an empty `Box(modifier = modifier.fillMaxSize())`.
  2. No ViewModel or MVI contract exists.
  3. The strings file contains enterprise settings template strings: `"Settings"`, `"Workspace controls are stable. One security change is queued for rollout this week."`, `"2FA enforced"`, `"Team management unavailable"`.
  4. The bottom navigation bar labels this tab as `"Profile"` (`R.string.nav_feature3`).
- **Verdict & Recommendation:** **Remove or Implement** as a clean Profile/Progress Screen showing book completion statistics and streak history.

---

### 2.3 `:feature:pokedex` (Template Artifact / Domain Mismatch)
- **Files & Lines:**
  - List Screen: [`feature/pokedex/.../presentation/list/PokedexScreen.kt:1-165`](file:///D:/Quest/AIMentalMath/feature/pokedex/src/main/java/ai/mentalmath/feature/pokedex/presentation/list/PokedexScreen.kt#L1-L165)
  - Detail Screen: [`feature/pokedex/.../presentation/detail/PokedexDetailScreen.kt:1-198`](file:///D:/Quest/AIMentalMath/feature/pokedex/src/main/java/ai/mentalmath/feature/pokedex/presentation/detail/PokedexDetailScreen.kt#L1-L198)
  - Detail Content: [`feature/pokedex/.../presentation/detail/components/PokemonDetailContent.kt:43-62`](file:///D:/Quest/AIMentalMath/feature/pokedex/src/main/java/ai/mentalmath/feature/pokedex/presentation/detail/components/PokemonDetailContent.kt#L43-L62)
  - Search Bar: [`feature/pokedex/.../presentation/list/components/PokemonSearchBar.kt:41, 46, 53`](file:///D:/Quest/AIMentalMath/feature/pokedex/src/main/java/ai/mentalmath/feature/pokedex/presentation/list/components/PokemonSearchBar.kt#L41)
  - Progress Indicators: [`CustomCircularProgressIndicator.kt:25-49`](file:///D:/Quest/AIMentalMath/feature/pokedex/src/main/java/ai/mentalmath/feature/pokedex/presentation/common/components/CustomCircularProgressIndicator.kt#L25-L49), [`CustomLinearProgressIndicator.kt:19-36`](file:///D:/Quest/AIMentalMath/feature/pokedex/src/main/java/ai/mentalmath/feature/pokedex/presentation/common/components/CustomLinearProgressIndicator.kt#L19-L36)
- **Findings:**
  1. Full PokeAPI client implementation (listing Pokémon, fetching stats, rendering sprites from raw GitHub URLs `PokemonDetailContent.kt:151`).
  2. Bottom bar in `app` disguises this screen as `"Roadmap"` (`R.string.nav_pokedex`), misleading users into an unrelated PokeAPI browser.
  3. **Severe token drift**: 18 hardcoded RGB color literals (`Color(0xFFFF5722)`, `Color(0xFF2196F3)`, `Color(0xFF4CAF50)`, etc.) in `PokemonDetailContent.kt:43-62` bypass `AppTheme.colorScheme`.
  4. Off-scale shapes: `RoundedCornerShape(24.dp)` (`PokemonDetailContent.kt:120`), `RoundedCornerShape(16.dp)` (`PokemonSearchBar.kt:41`), `RoundedCornerShape(5.dp)` (`CustomLinearProgressIndicator.kt:27`).
  5. Duplicated progress indicators (`CustomCircularProgressIndicator`, `CustomLinearProgressIndicator`) implemented locally instead of leveraging or contributing to `core:designsystem`.
- **Verdict & Recommendation:** **Retire completely** and replace with `:feature:curriculum` (Mental Math Curriculum Roadmap representing Chapters 1–9 of Henry Sticker's book).

---

### 2.4 `:feature:flashcard` (Core Practice Screen — Drift & Inline Duplication)
- **Files & Lines:**
  - Main Screen: [`feature/flashcard/.../main/FlashcardScreen.kt:1-935`](file:///D:/Quest/AIMentalMath/feature/flashcard/src/main/java/ai/mentalmath/feature/flashcard/main/FlashcardScreen.kt#L1-L935)
  - Contract: [`feature/flashcard/.../main/FlashcardContract.kt:1-175`](file:///D:/Quest/AIMentalMath/feature/flashcard/src/main/java/ai/mentalmath/feature/flashcard/main/FlashcardContract.kt#L1-L175)
  - ViewModel: [`feature/flashcard/.../main/FlashcardViewModel.kt:1-294`](file:///D:/Quest/AIMentalMath/feature/flashcard/src/main/java/ai/mentalmath/feature/flashcard/main/FlashcardViewModel.kt#L1-L294)
  - Generator: [`feature/flashcard/.../main/BookFlashcardQuestionGenerator.kt:1-314`](file:///D:/Quest/AIMentalMath/feature/flashcard/src/main/java/ai/mentalmath/feature/flashcard/main/BookFlashcardQuestionGenerator.kt#L1-L314)
- **Findings:**
  1. **Monolithic file (935 lines)**: `FlashcardScreen.kt` contains `FlashcardHomeScreen` (`L134`), `PracticeScreen` (`L384`), `SummaryScreen` (`L687`), `NumericKeypad` (`L862`), `KeypadButton` (`L907`), inline cards, and badge implementations.
  2. **Inline Component Reimplementations**:
     - `L211-229`: Custom operation tabs implemented with raw `Row` and `Box` instead of `AppChip`.
     - `L259-268`, `L340-356`: Custom pill buttons with hardcoded `RoundedCornerShape(16.dp)` instead of `AppPrimaryButton` / `AppSecondaryButton`.
     - `L299-309`, `L815-828`: Custom badges with `RoundedCornerShape(12.dp)` and `CircleShape`.
     - `L468-482`: Inline custom linear progress bar (`Box` with `CircleShape` and `height(8.dp)`).
     - `L862-934`: Private embedded `NumericKeypad` that should be a reusable design system component.
  3. **Hardcoded Off-Token Values**:
     - Typography: `fontSize = 40.sp, lineHeight = 44.sp` (`L533-534, L552-553`) bypassing `AppTheme.typography.displayMedium` (45sp) or `displaySmall` (36sp).
     - Spacing & Dimensions: Hardcoded `width(90.dp)` and `thickness = 3.dp` on `AppDivider` (`L559, 561`); `width(180.dp), height(60.dp)` on answer box (`L581-582`); caret `width(2.dp), height(28.dp)` (`L609-612`).
     - Padding: `PaddingValues(0.dp)` overriding `AppPageFrame` (`L95`).
  4. **Hardcoded Strings**:
     - `L191-199`: Operation labels (`"➕ Addition"`, `"➖ Subtraction"`, etc.).
     - `L247, 252, 264`: `"General Drills"`, `"Drill random mixed formulas..."`, `"Start Drills"`.
     - `L305, 335, 351`: `"Ex ${lesson.exercises.first}-${lesson.exercises.last}"`, `"$count cards"`, `"Practice"`.
     - `L416, 438`: `"←"`, `"🔥 ${state.streak} "`.
     - `L650`: `"Next Question"`.
     - `L781, 809, 824`: `"Review Practice"`, `"Column Addition"`, `"✓ Correct"`, `"✗ Correct: ${question.answer}"`.
- **Verdict & Recommendation:** Keep the MVI architecture; extract `NumericKeypad` and progress widgets into `:core:designsystem`; decompose `FlashcardScreen.kt` into dedicated screen files (`HomeScreen.kt`, `DrillScreen.kt`, `SummaryScreen.kt`); externalize all strings into `strings.xml`.

---

## 3. Navigation & Routing Architecture Audit

### 3.1 Route Set Analysis ([`Route.kt:8-32`](file:///D:/Quest/AIMentalMath/core/navigation/src/main/java/ai/mentalmath/core/navigation/Route.kt#L8-L32))
```kotlin
sealed interface Route {
    @Serializable @Parcelize data object Pokedex : Route               // Line 11: DEAD / MISMATCH
    @Serializable @Parcelize data class PokedexDetail(val pokedexId: String) : Route // Line 15: DEAD / MISMATCH
    @Serializable @Parcelize data class Flashcard(val resolvedPath: String? = null) : Route // Line 21: ACTIVE
    @Serializable @Parcelize data object Feature2 : Route              // Line 27: DEAD STUB
    @Serializable @Parcelize data object Feature3 : Route              // Line 31: DEAD STUB
}
```

### 3.2 Top-Level Navigation ([`NavHost.kt:28-37`](file:///D:/Quest/AIMentalMath/app/src/main/java/ai/mentalmath/navigation/NavHost.kt#L28-L37))
Current destinations:
1. `TopLevelDestination.Pokedex` (Label: `"Roadmap"`, Badge: `"RD"`) -> Opens PokeAPI grid.
2. `TopLevelDestination.Flashcard` (Label: `"Practice"`, Badge: `"PR"`) -> Opens Flashcard practice.
3. `TopLevelDestination.Feature2` (Label: `"League"`, Badge: `"LG"`) -> Opens empty Box.
4. `TopLevelDestination.Feature3` (Label: `"Profile"`, Badge: `"PF"`) -> Opens empty Box.

### 3.3 Documentation Drift ([`docs/navigation.md`](file:///D:/Quest/AIMentalMath/docs/navigation.md))
1. `docs/navigation.md:27, 66, 86`: References `com.genesys.core.navigation.Route` and `com.genesys.codebase.navigation.NavHost` (upstream template artifact).
2. `docs/navigation.md:45`: Lists `data object Feature1 : Route` instead of `data class Flashcard(...)`.
3. `docs/navigation.md:237, 246`: References non-existent `ai.mentalmath.feature.feature1.main.Feature1Screen`.

---

## 4. Design System & Token Drift Analysis

### 4.1 Token Inventory in `:core:designsystem`
- **Colors ([`Color.kt:11-37`](file:///D:/Quest/AIMentalMath/core/designsystem/src/main/java/ai/mentalmath/core/designsystem/theme/Color.kt#L11-L37)):** 18 semantic tokens based on Ant Design (`colorBgLayout`, `colorBgContainer`, `colorBgElevated`, `colorBgFill`, `colorText`, `colorTextSecondary`, `colorBorder`, `colorBorderSecondary`, `colorPrimary`, `colorTextOnPrimary`, `colorError`, `colorSuccess`, `colorWarning`, `colorInfo`, and On-text tokens).
- **Spacing ([`Spacing.kt:9-27`](file:///D:/Quest/AIMentalMath/core/designsystem/src/main/java/ai/mentalmath/core/designsystem/theme/Spacing.kt#L9-L27)):** `xxs` (4dp), `xs` (8dp), `sm` (12dp), `md` (16dp), `lg` (24dp), `xl` (32dp), `xxl` (40dp).
- **Strokes ([`Stroke.kt:9-19`](file:///D:/Quest/AIMentalMath/core/designsystem/src/main/java/ai/mentalmath/core/designsystem/theme/Stroke.kt#L9-L19)):** `stroke1` (1dp), `stroke2` (2dp), `stroke3` (3dp).
- **Shapes ([`Theme.kt:17-31`](file:///D:/Quest/AIMentalMath/core/designsystem/src/main/java/ai/mentalmath/core/designsystem/theme/Theme.kt#L17-L31)):** `shape2` (2dp), `shape4` (4dp), `shape6` (6dp), `shape8` (8dp), `shape12` (12dp).
- **Typography ([`Typography.kt:14-132`](file:///D:/Quest/AIMentalMath/core/designsystem/src/main/java/ai/mentalmath/core/designsystem/theme/Typography.kt#L14-L132)):** Full Material 3 scale customized with `EditorialFontFamily` (display, headline, body) and `UtilityFontFamily` (title, label).

### 4.2 Discrepancies Summary

| File:Line | Found Off-Token Value | Correct Design Token / Component |
| :--- | :--- | :--- |
| `FlashcardScreen.kt:211-229` | Custom `Row` + `Box` selector | `AppChip(text = ..., selected = ...)` |
| `FlashcardScreen.kt:259, 340` | `RoundedCornerShape(16.dp)` | `AppTheme.shapes.shape8` / `shape12` or `AppPrimaryButton` |
| `FlashcardScreen.kt:434, 792` | `1.dp` border thickness | `AppTheme.strokes.stroke1` |
| `FlashcardScreen.kt:468-482` | Custom inline progress bar | New `AppLinearProgressBar` in `:core:designsystem` |
| `FlashcardScreen.kt:533, 552` | `fontSize = 40.sp, lineHeight = 44.sp` | `AppTheme.typography.displayMedium` (45sp/52sp) or `displaySmall` (36sp/44sp) |
| `FlashcardScreen.kt:559` | `thickness = 3.dp` | `AppTheme.strokes.stroke3` |
| `FlashcardScreen.kt:862-934` | Inline private `NumericKeypad` | New `AppNumericKeypad` in `:core:designsystem:component` |
| `PokemonDetailContent.kt:43-62` | 18 hardcoded RGB hex colors | `AppTheme.colorScheme.*` |
| `PokemonDetailContent.kt:120` | `RoundedCornerShape(24.dp)` | `AppTheme.shapes.shape12` |
| `PokemonSearchBar.kt:41` | `RoundedCornerShape(16.dp)` | `AppTheme.shapes.shape8` |

---

## 5. Concrete Deletions, Merges & Refactoring Plan

```
AIMentalMath (Current)                          AIMentalMath (Refined)
├── :feature:pokedex (PokeAPI) ───────────────► [DELETED] Replaced by :feature:curriculum
├── :feature:feature2 (Empty Inbox stub) ─────► [DELETED]
├── :feature:feature3 (Empty Settings stub) ──► [DELETED] or Replaced by :feature:profile
├── :feature:flashcard ───────────────────────► :feature:flashcard (Refined Practice & Drill)
│   ├── FlashcardScreen.kt (935 lines)            ├── FlashcardHomeScreen.kt
│   └── NumericKeypad (inline)                    ├── DrillPracticeScreen.kt
│                                                 └── DrillSummaryScreen.kt
└── :core:designsystem ───────────────────────► :core:designsystem (Enriched)
                                                  ├── AppNumericKeypad.kt (Promoted)
                                                  └── AppLinearProgressBar.kt (Promoted)
```

### Action Items for Codebase Cleanliness

1. **Delete Dead Feature Modules:**
   - Remove `:feature:feature2` directory and its Gradle project reference in `settings.gradle.kts`.
   - Remove `:feature:feature3` directory (or repurpose strictly for Profile/Progress).
   - Remove `:feature:pokedex` directory, Glide dependency, and PokeAPI domain/data layers.
2. **Clean Route & NavHost Definitions:**
   - Remove `Route.Pokedex`, `Route.PokedexDetail`, `Route.Feature2`, `Route.Feature3`.
   - Add `Route.Curriculum` (Roadmap) and `Route.Profile`.
   - Configure 3 top-level destinations: `Curriculum` (Roadmap), `Flashcard` (Practice), and `Profile` (Progress).
3. **Promote Shared Components to `:core:designsystem`:**
   - Add `AppNumericKeypad` to `core/designsystem/src/main/java/ai/mentalmath/core/designsystem/component/AppNumericKeypad.kt`.
   - Add `AppLinearProgressBar` with Ant Design styling to `core/designsystem/src/main/java/ai/mentalmath/core/designsystem/component/AppLinearProgressBar.kt`.
4. **Fix Token Drift & Externalize Strings:**
   - Replace all inline `40.sp`, `16.dp`, and raw `3.dp` with `AppTheme.typography`, `AppTheme.shapes`, and `AppTheme.strokes`.
   - Extract all 24+ hardcoded strings in `FlashcardScreen.kt` into `feature/flashcard/src/main/res/values/strings.xml`.
5. **Update Navigation Documentation:**
   - Rewrite `docs/navigation.md` to eliminate stale `com.genesys` references and describe the refined 3-tab architecture.
