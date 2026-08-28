# Curriculum & Roadmap Screen — design spec
Source: `feature/pokedex/.../PokedexScreen.kt` (Replaced) + Henry Sticker *How to Calculate Quickly* Chapters 1–9
Target: `Page 1` (Section: `AI Mental Math - Mobile Experience & Custom Components`)
Date: 2026-08-28

## 1. Intent
- **Audience:** Mental math learners navigating their progressive journey through *How to Calculate Quickly*.
- **Message:** "Your structured path from foundational left-to-right addition to advanced algebraic shortcuts."
- **Platform:** Android Mobile (390 x 844 dp viewport target, Jetpack Compose).
- **Feeling:** Structured, encouraging, academic progression with clear milestones.

## 2. Structure
Root container: `AppPageFrame` (`colorBgElevated`, inner content padding: `spacing.md (16dp)`).
Vertical scrolling column with 4 structural sections:

1. **Screen Header (`AppSectionHeader`):**
   - Title: "Curriculum Roadmap" (`typography.headlineSmall`).
   - Subtitle: "HENRY STICKER METHOD" (`typography.labelMedium`, `colorBorder`).
   - Divider: `AppDivider`.

2. **Mastery Overview Hero Card (`AppPanel`, tone = Heavy, padding = `spacing.md (16dp)`):**
   - Column (gap = `spacing.sm (12dp)`):
     - Row (spaceBetween):
       - Title: "Total Book Progress" (`typography.titleMedium`, `colorTextOnPrimary`).
       - Badge: "142 / 383 Exercises" (`AppChip`, selected = true).
     - Progress Bar: `AppLinearProgressBar(progress = 0.37f, trackColor = colorBorderSecondary, progressColor = colorTextOnPrimary)`.
     - Stats Row: Row (gap = `spacing.lg (24dp)`), "Mastery: 84%", "Daily Streak: 12 days", "Time: 4.5 hrs" (`typography.bodySmall`).

3. **Module Chapter List (LazyColumn, verticalArrangement = `spacing.md (16dp)`):**
   - Renders 7 Chapter Cards (`AppPanel`, tone = Raised, shape = `shape6`):
     - **Card Header:** Row (spaceBetween, verticalAlignment = Center):
       - Chapter Number & Name (e.g., "01 • Addition Mastery"), `typography.titleMedium`, `colorText`.
       - Completion Indicator: Row (gap = `spacing.xxs (4dp)`), 3 Mastery Stars (filled = `colorWarning`, empty = `colorBorderSecondary`).
     - **Chapter Summary:** "Pairs adding to 10, two-column addition, Table I speed drills (Ex 1–18)", `typography.bodySmall`, `colorTextSecondary`.
     - **Lesson Chip Carousel:** LazyRow (horizontalArrangement = `spacing.xs (8dp)`):
       - Lesson Chip 1: `AppChip(text = "Ex 1-5: 10-Pairs", selected = true)`.
       - Lesson Chip 2: `AppChip(text = "Ex 6-12: Left-to-Right", selected = false)`.
       - Lesson Chip 3: `AppChip(text = "Ex 13-18: Table I Sprints", selected = false)`.
     - **Action Footer:** Row (spaceBetween, padding = `top: spacing.xs`):
       - Status label: "18 / 18 Drills Ready" (`typography.labelSmall`, `colorTextSecondary`).
       - Launch Button: `AppPrimaryButton(text = "Start Practice", onClick = { navigateToDrill(chapterId) })`.

4. **Reference & Tools Quick Launcher (`AppPanel`, tone = Frame, padding = `spacing.sm (12dp)`):**
   - Row (spaceBetween, verticalAlignment = Center):
     - Icon + Title: Book icon + "Table IV: Primes & Factor Reference", `typography.bodyMedium`.
     - Chevron: `Icon(ChevronRight)`, `colorTextSecondary`.

## 3. Type
| Text Role | Token | Size / Weight / Line Height | Copy / Example |
| :--- | :--- | :--- | :--- |
| Section Title | `typography.headlineSmall` | 24sp / SemiBold / 32sp | "Curriculum Roadmap" |
| Subtitle Overline | `typography.labelMedium` | 12sp / Medium / 16sp | "HENRY STICKER METHOD" |
| Hero Card Title | `typography.titleMedium` | 16sp / SemiBold / 22sp | "Total Book Progress" |
| Chapter Title | `typography.titleMedium` | 16sp / SemiBold / 22sp | "01 • Addition Mastery" |
| Chapter Summary | `typography.bodySmall` | 12sp / Normal / 18sp | "Pairs adding to 10, two-column..." |
| Stat Label | `typography.labelSmall` | 11sp / Medium / 14sp | "Mastery: 84%" |
| Button Label | `typography.labelLarge` | 14sp / SemiBold / 18sp | "Start Practice" |

## 4. Colour
| Element | Fill / Background | Stroke / Border | Text Colour | Contrast vs Background |
| :--- | :--- | :--- | :--- | :--- |
| Screen Container | `colorBgElevated` | None | `colorText` | > 12:1 |
| Hero Card | `colorPrimary` (#1677FF) | `colorPrimary` | `colorTextOnPrimary` (#FFFFFF) | 4.6:1 (AA) |
| Chapter Card | `colorBgContainer` (#FFFFFF) | `colorBorder` (#D9D9D9, `stroke1`) | `colorText` (#E0000000) | 14.2:1 (AAA) |
| Mastery Star | Transparent | None | `colorWarning` (#FAAD14) | 4.8:1 (AA) |
| Reference Panel | `colorBgContainer` | `colorBorderSecondary` (`stroke1`) | `colorText` | 14.2:1 (AAA) |

## 5. Assets
| Asset Name | Kind | Target Path | Source |
| :--- | :--- | :--- | :--- |
| `ic_star_filled` | Vector Icon | `assets/icons/ic_star_filled.svg` | Material Vector / Compose `Icons.Filled.Star` |
| `ic_star_outline` | Vector Icon | `assets/icons/ic_star_outline.svg` | Material Vector / Compose `Icons.Outlined.Star` |
| `ic_menu_book` | Vector Icon | `assets/icons/ic_menu_book.svg` | Material Vector / Compose `Icons.Filled.MenuBook` |
| `ic_chevron_right` | Vector Icon | `assets/icons/ic_chevron_right.svg` | Material Vector / Compose `Icons.AutoMirrored.Filled.KeyboardArrowRight` |

## 6. States and variants
- **Locked Chapter State:** Chapter card displayed with `tone = Frame`, opacity 0.6, lock icon, and "Complete Chapter X to unlock" badge.
- **In-Progress Chapter State:** Active progress bar, highlighted next exercise chip with pulse effect.
- **Completed / Mastered Chapter State:** 3 gold stars displayed, `colorSuccess` checkmark badge, "Review Drills" button option.

## 7. Tokens to add
- *None.* All tokens map cleanly to `ai.mentalmath.core.designsystem` theme values.

## 8. Assumptions and open questions
- `assumed: all 7 chapters are unlocked by default in beta to allow experienced users to jump directly to advanced techniques, reversible.`
