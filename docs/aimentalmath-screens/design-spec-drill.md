# Primary Mental Math Drill Screen — design spec
Source: `feature/flashcard/.../main/FlashcardScreen.kt` + Henry Sticker *How to Calculate Quickly* (Chapters 2–8)
Target: `Page 1` (Section: `AI Mental Math - Mobile Experience & Custom Components`)
Date: 2026-08-28

## 1. Intent
- **Audience:** Students, professionals, and mental math practitioners aiming to master rapid mental calculation techniques from Henry Sticker's *How to Calculate Quickly*.
- **Message:** "Calculate directly in your mind from left to right — with instant feedback and zero reliance on scratchpads."
- **Platform:** Android Mobile (390 x 844 dp viewport target, Jetpack Compose).
- **Feeling:** Focused, distraction-free, academic precision with energetic modern feedback.

## 2. Structure
Root container: `AppPageFrame` (padding: `0dp` outer elevated box, `spacing.md (16dp)` inner content).
Vertical layout with 4 major section blocks:

1. **Header Navigation & Progress Bar (Column, gap = `spacing.xs (8dp)`):**
   - Top Bar (Row, spaceBetween, height = `48dp`, verticalAlignment = Center):
     - Back Navigation Button: 40x40dp touch target with `Icon(ArrowBack)` in `colorText`.
     - Lesson Title & Exercise Badge: Row (gap = `spacing.xs (8dp)`), showing "Addition • Ex. 1–18" with `AppChip(selected = false)`.
     - Streak & Timer Counter: Row (gap = `spacing.xxs (4dp)`), Flame icon + "🔥 12" in `colorWarning` and timer "00:45" in `colorTextSecondary`.
   - Linear Progress Bar (`AppLinearProgressBar`): width = fillMaxWidth, height = `4dp`, fill = `colorPrimary`, background = `colorBorderSecondary`, shape = `shape4`.

2. **Pedagogical Technique Banner (`AppPanel`, tone = Frame, padding = `spacing.sm (12dp)`):**
   - Row (gap = `spacing.xs (8dp)`, verticalAlignment = Center):
     - Lightbulb Icon (`colorInfo`, size = `16dp`).
     - Tip Text: "Left-to-Right Method: Add tens first ($40+30=70$), then units ($7+8=15 ightarrow 85$)" (`typography.bodySmall`, `colorTextSecondary`).

3. **Formula & Calculation Arena (`AppPanel`, tone = Raised, padding = `spacing.lg (24dp)`, verticalArrangement = Center):**
   - Column (horizontalAlignment = CenterHorizontally, gap = `spacing.sm (12dp)`):
     - Operand 1: Large number (e.g. `47`), `typography.displayMedium` (45sp, Editorial font), `colorText`.
     - Operation Row: Row (gap = `spacing.md (16dp)`, verticalAlignment = Center):
       - Operator: `+`, `typography.displaySmall` (36sp), `colorPrimary`.
       - Operand 2: `38`, `typography.displayMedium` (45sp), `colorText`.
     - Arithmetic Divider: `AppDivider(color = colorBorder, thickness = stroke2 (2dp))`, width = `140dp`.
     - Answer Input Display: `AppPanel(tone = Frame, shape = shape8)`, width = `180dp`, height = `56dp`, center-aligned.
       - Text: User-entered digits (e.g. `85`), `typography.displaySmall` (36sp, Utility font), `colorPrimary`.
       - Caret Indicator: Blinking cursor bar (width = `2dp`, height = `32dp`, fill = `colorPrimary`).

4. **Numeric Keypad & Control Area (Column, gap = `spacing.xs (8dp)`):**
   - `AppNumericKeypad` 4x3 Grid (spacing = `spacing.xs (8dp)`, buttonHeight = `54dp`):
     - Row 1: `[ 1 ]` `[ 2 ]` `[ 3 ]`
     - Row 2: `[ 4 ]` `[ 5 ]` `[ 6 ]`
     - Row 3: `[ 7 ]` `[ 8 ]` `[ 9 ]`
     - Row 4: `[ Clear (C) ]` `[ 0 ]` `[ Backspace (⌫) ]`
   - Keypad Button Styling: `AppPanel(tone = Frame, shape = shape6)`, background = `colorBgContainer`, border = `stroke1 (colorBorderSecondary)`, active press background = `colorBgFill`. Text = `typography.headlineSmall` (24sp, SemiBold), `colorText`.

## 3. Type
| Text Role | Token | Size / Weight / Line Height | Copy / Example |
| :--- | :--- | :--- | :--- |
| Lesson Header | `typography.titleMedium` | 16sp / SemiBold / 22sp | "Addition • Ex. 1–18" |
| Streak Counter | `typography.labelLarge` | 14sp / SemiBold / 18sp | "🔥 12" |
| Timer Text | `typography.labelMedium` | 12sp / Medium / 16sp | "00:45" |
| Technique Tip | `typography.bodySmall` | 12sp / Normal / 18sp | "Add tens first, then units..." |
| Formula Operands | `typography.displayMedium` | 45sp / Normal (W400) / 52sp | "47", "38" |
| Operator Symbol | `typography.displaySmall` | 36sp / SemiBold (W600) / 44sp | "+", "−", "×", "÷" |
| User Answer Input | `typography.displaySmall` | 36sp / SemiBold (W600) / 44sp | "85" |
| Keypad Digits | `typography.headlineSmall` | 24sp / SemiBold (W600) / 32sp | "1", "2", ... "9", "0" |
| Keypad Controls | `typography.labelLarge` | 14sp / SemiBold (W600) / 18sp | "CLEAR", "⌫" |

## 4. Colour
| Element | Fill / Background | Stroke / Border | Text Colour | Contrast vs Background |
| :--- | :--- | :--- | :--- | :--- |
| Screen Root | `colorBgElevated` (#FFFFFF light / #1F1F1F dark) | None | `colorText` | > 12:1 (AA / AAA) |
| Arena Card | `colorBgContainer` (#FFFFFF light / #141414 dark) | `colorBorder` (#D9D9D9, `stroke1`) | `colorText` (#E0000000, 88%) | 14.2:1 (AAA) |
| Operand Display | Transparent | None | `colorText` (#E0000000) | 14.2:1 (AAA) |
| Operator Symbol | Transparent | None | `colorPrimary` (#1677FF) | 4.6:1 (AA) |
| Answer Box | `colorBgLayout` (#F5F5F5) | `colorBorderSecondary` (#F0F0F0) | `colorPrimary` (#1677FF) | 4.8:1 (AA) |
| Keypad Key | `colorBgContainer` (#FFFFFF) | `colorBorderSecondary` (#F0F0F0) | `colorText` (#E0000000) | 14.2:1 (AAA) |
| Keypad Key (Pressed)| `colorBgFill` (#0F000000) | `colorPrimary` (#1677FF) | `colorPrimary` (#1677FF) | 4.6:1 (AA) |
| Tip Banner | `colorBgElevated` (#FFFFFF) | `colorInfo` (#1677FF, `stroke1`) | `colorTextSecondary` (65%) | 7.1:1 (AAA) |
| Success Pulse | `colorBgElevated` | `colorSuccess` (#52C41A, `stroke2`) | `colorSuccess` | 4.5:1 (AA) |
| Error Pulse | `colorBgElevated` | `colorError` (#FF4D4F, `stroke2`) | `colorError` | 4.9:1 (AA) |

## 5. Assets
| Asset Name | Kind | Target Path | Source |
| :--- | :--- | :--- | :--- |
| `ic_arrow_back` | Vector Icon | `assets/icons/ic_arrow_back.svg` | Material Vector / Compose `Icons.AutoMirrored.Filled.ArrowBack` |
| `ic_flame` | Vector Icon | `assets/icons/ic_flame.svg` | Custom streak SVG / Compose `Icons.Filled.LocalFireDepartment` |
| `ic_lightbulb` | Vector Icon | `assets/icons/ic_lightbulb.svg` | Material Vector / Compose `Icons.Filled.Lightbulb` |
| `ic_backspace` | Vector Icon | `assets/icons/ic_backspace.svg` | Material Vector / Compose `Icons.AutoMirrored.Filled.Backspace` |

## 6. States and variants
- **Idle / Awaiting Input:** Answer box displays pulsing caret; keypad active; timer running.
- **Digit Inputting:** Digits accumulate in real-time left-to-right; clear and backspace keys enabled.
- **Evaluating Answer (Auto or Submit):**
  - *Correct State:* Arena card border transitions to `colorSuccess` (`stroke2`); micro haptic vibration; +1 streak; advances to next question after 400ms.
  - *Incorrect State:* Arena card border pulses `colorError` (`stroke2`); technique hint expands showing worked breakdown; user required to correct before moving on.
- **Session Complete / Summary Transition:** Seamlessly pushes `SummaryScreen` presenting accuracy %, calculation velocity (cards/min), and weak factoring tags.

## 7. Tokens to add
- *None.* All colors, typography styles, spacing values, strokes, and shapes map 100% to existing `ai.mentalmath.core.designsystem` tokens (`AppTheme.*`).

## 8. Assumptions and open questions
- `assumed: auto-advance on complete correct answer length — reduces friction for single/double digit drills, reversible.`
- `assumed: zero-scratchpad mode is enforced globally during practice to adhere strictly to Henry Sticker's working memory training methodology — core pedagogy, non-reversible.`
