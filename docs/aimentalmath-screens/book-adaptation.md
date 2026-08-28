# *How to Calculate Quickly* — Pedagogical & Architectural Adaptation

**Source Work:** *How to Calculate Quickly* by Henry Sticker (Dover Publications)  
**Database Index:** `D:\Quest\AIMentalMath\books\generated\how_to_calculate_quickly.sqlite`  
**Harness:** `D:\Quest\DesignKit`  
**Date:** 2026-08-28  

---

## 1. Pedagogical Foundation & Core Principles

> *"Arithmetic is a science, but calculation is an art. Science is knowledge—art is skill."* — Henry Sticker

Henry Sticker's method is not a collection of arbitrary parlor tricks; it is a systematic retraining of number sense and working memory. The book's curriculum rests on four non-negotiable operational principles:

1. **Left-to-Right Calculation (High-Order Digits First):**
   Standard pencil-and-paper arithmetic moves right-to-left (units first, then carries). Mental arithmetic demands the inverse: calculating the most significant digits first ($47 + 38 ightarrow 70 ightarrow 85$). This allows instant rough estimation and matches how humans evaluate quantities and currency.
2. **Subitizing & Chunking:**
   Numbers must be seen in combinations rather than counted individually. The student is trained to perceive $3+7$, $4+6$, $8+2$ as atomic "tens", and $26+43$ as $69$ in a single cognitive glance.
3. **Interleaved Spiral Practice:**
   Chapters do not operate in silos. As new techniques are introduced (e.g. Fraction Addition in Chapter 6), the exercises systematically interleave 3-digit multiplication and 2-digit division drills to prevent skill atrophy.
4. **Table Reusability (~15,000 Permutations from 4 Base Tables):**
   Rather than printing endless repetitive problem lists, Sticker provides 4 dense reference tables (`Table I` through `Table IV`) that generate over 15,000 distinct mental calculations when combined with operational rules.

---

## 2. Chapter-to-App Information Architecture Mapping

The SQLite index (`how_to_calculate_quickly.sqlite`) catalogs 15 spine documents, 765 headings, and 383 numbered exercise blocks. Here is how each chapter maps directly to the app's screens, navigation, and data models:

| Book Chapter & Document | Content & Exercise Range | App Feature / Screen | UX & Interaction Mechanics |
| :--- | :--- | :--- | :--- |
| **`chapter01.xhtml`**<br>*The Plan of This Book* | Foundational philosophy, Left-to-Right axiom, Table usage rules | **Onboarding / Pedagogical Guide** (`CurriculumScreen` intro card & `MethodGuideSheet`) | Explains Left-to-Right calculation, subitizing, and why pencil scratchpads are disabled. |
| **`chapter02.xhtml`**<br>*Addition* | Exercises 1–18 (18 drills)<br>• Pairs adding to 10<br>• Left-to-right 2-digit sums<br>• Two-column simultaneous addition | **`Module 1: Addition Mastery`** (`DrillScreen` with Operation = Addition) | • Subitizing speed rounds (find 10-pairs)<br>• Left-to-right tens accumulation HUD<br>• Table I column addition sprints |
| **`chapter03.xhtml`**<br>*Subtraction* | Exercises 19–44 (26 drills)<br>• High-order differences<br>• Making change / Complements (100, 1000)<br>• Interleaved addition | **`Module 2: Subtraction & Complements`** (`DrillScreen` with Operation = Subtraction) | • Complement visualizer ($100 - 64 = 36$)<br>• Making-change cash register simulation<br>• Interleaved + / - mixed drills |
| **`chapter04.xhtml`**<br>*Multiplication* | Exercises 45–133 (89 drills)<br>• Tables up to $25 	imes 25$<br>• $2\text{D} \times 1\text{D}$ & $3\text{D} \times 1\text{D}$ left-to-right<br>• Cross-multiplication & factoring | **`Module 3: Multiplication & Tables to 25`** (`DrillScreen` with Operation = Multiplication) | • Extended Table Flashcards ($12\times 12$ to $25\times 25$)<br>• Left-to-right partial products ($142 \times 4 \rightarrow 400 + 160 + 8$)<br>• Factoring chain drill |
| **`chapter05.xhtml`**<br>*Division* | Exercises 134–247 (114 drills)<br>• Short division directly to quotients<br>• Divisors 2 to 25<br>• Remainder calculation | **`Module 4: Mental Short Division`** (`DrillScreen` with Operation = Division) | • Reverse multiplication prompt<br>• Quotient-then-remainder keypad input<br>• Continuous multiplication table maintenance |
| **`chapter06.xhtml`**<br>*Fractions* | Exercises 248–337 (90 drills)<br>• Rapid reduction & GCD<br>• Mental fraction sums & diffs<br>• Cross-product arithmetic | **`Module 5: Everyday Fractions`** (`DrillScreen` with Operation = Fractions) | • Native fraction typography (replacing legacy JPEGs)<br>• Cross-multiplication numerator guide<br>• Simplest terms auto-evaluation |
| **`chapter07.xhtml`**<br>*Decimals* | Exercises 338–341 (4 drills)<br>• Aliquot parts of 100 & 1000 ($12.5\% = 1/8$, $33.3\% = 1/3$)<br>• Aliquot multiplication | **`Module 6: Decimals & Aliquots`** (`DrillScreen` with Operation = Decimals) | • Dual-representation matching (fraction $\leftrightarrow$ decimal)<br>• Aliquot multiplier shortcut drills ($7928 \times 25 \rightarrow 792800 \div 4$) |
| **`chapter08.xhtml`**<br>*Short Cuts* | Exercises 342–383 (42 drills)<br>• 11 algebraic shortcut formulas: $N5^2$, $a^2-b^2$, $\times 11, 21, 31$, near 100 | **`Module 7: Algebraic Short Cuts`** (`TechniqueDrillScreen`) | • Formula badge unlock system<br>• Step-by-step intermediate decomposition visualizer<br>• Targeted shortcut speed challenges |
| **`chapter09.xhtml`**<br>*Table of Primes* | Table IV: Prime and composite numbers up to high integers | **`Reference: Prime & Factor Explorer`** (`ReferenceDrawer` / `ModalBottomSheet`) | Interactive factoring table and prime lookup tool supporting fraction and division modules. |
| **`answers.xhtml`**<br>*Answers* | Full solution key for Exercises 1–383 | **`Question Verification Engine`** (`BookFlashcardQuestionGenerator.kt`) | Provides ground-truth verification vectors for every generated exercise set. |

---

## 3. Structure of a Sticker Drill Session

In accordance with *How to Calculate Quickly*, a drill session in AIMentalMath is structured around rapid mental working memory retrieval rather than passive multiple choice.

```
┌─────────────────────────────────────────────────────────────┐
│                    DRILL SESSION LIFECYCLE                  │
├─────────────────────────────────────────────────────────────┤
│ 1. Lesson Context & Technique Tip                           │
│    └─ "Left-to-Right Addition: Add tens first, then units"  │
│                                                             │
│ 2. Card Presentation & Timer                                │
│    └─ Large vertical formula (e.g. 47 + 38)                 │
│    └─ Minimalist progress & streak counter                  │
│                                                             │
│ 3. Left-to-Right Numeric Input                              │
│    └─ Dedicated AppNumericKeypad (1-9, 0, Backspace, Clear) │
│    └─ Real-time digit accumulation HUD                      │
│                                                             │
│ 4. Instant Evaluation & Feedback                            │
│    └─ Correct: Polar Green pulse, latency recorded          │
│    └─ Incorrect: Dust Red hint with Sticker technique tip   │
│                                                             │
│ 5. Summary & Interleaved Recommendations                    │
│    └─ Accuracy %, Average Speed, Weak Factor Analysis       │
│    └─ Suggested next spiral drill                           │
└─────────────────────────────────────────────────────────────┘
```

### Key Drill Session Parameters
- **Zero Scratchpad Mode:** Scratchpad drawing is explicitly omitted. The goal is internal cognitive representation.
- **Left-to-Right Digit Input:** Digits enter from high-order to low-order, matching the mental register.
- **Latency Tracking:** The engine records millisecond reaction time per calculation, distinguishing between hesitant computation and true subitized automaticity.
- **Interleaved Queue Injection:** Every 5th card in a session injects a review problem from previous operations (e.g., an addition drill while practicing multiplication).

---

## 4. The 4 Core Book Tables & Generation Strategy

Henry Sticker structured the book around 4 master tables. The app implements these tables programmatically:

1. **Table I (1 to 99):**
   - Implemented as an immutable integer matrix $1 \dots 99$.
   - Used for $+11 \dots +99$ two-column addition drills and base addition combinations.
2. **Table II (Multiplication Matrix Columns A through M):**
   - 13 columns containing structured 2-digit and 3-digit operands.
   - Combined with multipliers 2 through 25 to generate $13 	imes 24 = 312$ distinct standard speed runs.
3. **Table III (15 Six-Digit Base Numbers):**
   - Base numbers: $111315, 111417, 111519, \dots$
   - Used for continuous long mental multiplication and factoring exercises.
4. **Table IV (Prime & Composite Factors):**
   - Complete prime factorization index up to 9,999.
   - Powers the mental fraction reduction and division factoring engines.

---

## 5. Architectural Recommendations for `:feature:flashcard` & `:feature:curriculum`

1. **Replace Pokedex with `:feature:curriculum`:**
   The primary entry point of the app should be the **Roadmap Screen**, displaying the 7 Sticker Modules (Addition, Subtraction, Multiplication, Division, Fractions, Decimals, Short Cuts) with completion progress bars and mastery stars.
2. **Standardize `BookFlashcardQuestionGenerator`:**
   Enhance `BookFlashcardQuestionGenerator.kt` to dynamically query the SQLite index `how_to_calculate_quickly.sqlite` for lesson explanatory text and worked examples, serving the book's exact prose alongside generated drills.
3. **Dedicated Technique Drills:**
   Provide a "Short Cuts" practice mode where the UI visualizes the intermediate algebraic steps (e.g. for $75^2$: showing $7 	imes 8 = 56 ightarrow 5625$).
