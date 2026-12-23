# Article 1: Let your agent say no (outline)

## Title options
- **Let Your Agent Say No**
- Four Fixes, 16 Points, and One That Did Half the Work
- My Result Passed by One Point. Here's What I Checked Next

**Target reader:** has a tool-calling agent that mostly works and is choosing what to fix next.
**Promise:** which of four common fixes helped, how that was measured, and how to stress a result that only just passes.
**Length:** ~1,400 words · **Hero:** `week11_cases.png`

---

## Outline

### 1. Hook (~120 words)
Asked about an order that was never placed, the agent said so. The loop accepts only a tool call or a number, so it asked again.

### 2. The agent and the four fixes (~250 words)
- A wider calculator, a repeat breaker, a way to decline, a log of answers.
- Each came from an earlier week's failure report.

### 3. The test (~200 words)
- 15 cases, 5 runs each, both versions; a 15-point bar and predictions fixed first.

### 4. The result (~200 words)
- 52% to 68%, p = 0.017, and 30% fewer tokens per pass.

### 5. How firm is it? (~300 words)
- Fairer decline rule: +14.7, just under the bar. Without the decline cases: +9.2, not significant.
- Why the registered verdict stays, and why the claim shrinks.

### 6. What earned the gain (~250 words)
- Decline +6 runs, calculator +2, repeat breaker +1, answer log 0, unexplained +3.

### 7. What I'd do first (~100 words)
- Give the agent a way to decline, and accept it in plain words.

---

## Self-check questions
1. Why keep the registered verdict once a fairer rule gives a different one?
2. Why can't this experiment say which fix worked?
3. Why are 5 runs of one case weaker evidence than 5 different cases?

## Stretch experiment
Run each fix alone (four scaffolds plus the baseline) on 30 cases, with a decline accepted in any wording.
