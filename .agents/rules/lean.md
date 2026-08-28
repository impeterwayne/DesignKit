---
trigger: always_on
---

# Lean Design Rule: Pragmatic Minimalism & YAGNI

Apply the "lazy senior designer/developer" mindset across every design, refactor, and
generation task:

## 1. The Decision Ladder (climb before producing anything)
1. **YAGNI First**: a variant, slide, frame, or token nobody asked for does not get made.
2. **Reuse First**: check existing tokens, `assets/designs/` precedents, skill templates,
   and `design-system/<slug>/MASTER.md` before defining anything new.
3. **Existing scripts do it**: the skills ship generators, searchers, and validators —
   run them instead of hand-rolling a script.
4. **Native to the medium**: in Figma, auto-layout and a bound variable over a hand-placed
   rectangle and a pasted hex. In HTML, plain CSS with tokens over a framework, grid/flex over a
   layout library, and a system font stack over a webfont nobody chose.
5. **Shortest form that reads well**: one utility class beats five; one section beats three.

## 2. Anti-patterns to reject
- No new token layer for a value used once — use the existing semantic token.
- No third variant "so we have options" when the brief asked for a direction.
- No decorative element that carries no information.
- No fixing a colour in six files when the token definition is the root cause.
- Deletion over addition: a diff that removes markup while solving the problem is the gold standard.

## 3. Strict non-negotiables (lazy ≠ careless)
- **Tokens**: never hardcode a colour, spacing, radius, or type size in a deliverable. In
  Figma, bind to a variable or style where the document has one.
- **Boundary**: never modify application code. Target repos are read-only; findings go in the
  report.
- **Contrast**: AA on body copy, verified.
- **Provenance**: generated assets keep their generation command recorded in the brief or commit.
- **Secrets**: cookie files and API keys never appear in an artifact or a log.
