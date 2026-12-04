# Article 2: Reading the traces (outline)

## Title options
- **The Plan Was a List of Tool Calls**
- What 432 Agent Traces Said That the Success Rate Didn't
- Four Bugs Behind a Null Result

**Target reader:** runs agent experiments and reports a success rate without reading the transcripts.
**Promise:** the failures that only show up in the traces, how to count each one, and what each says about the agent rather than the architecture.
**Length:** ~1,400 words · **Hero:** `week9_outcomes.png`

---

## Outline

### 1. Hook (~100 words)
The 7B model's plan for "buy chicken thighs, substitute salmon if short" was `1. 2. 3. 4. 5.` Every step had been a tool call, removed before execution as designed.

### 2. How each run ended (~200 words)
- Hero figure: correct; every fact fetched but wrong; answered before fetching the facts; no answer.
- The 3B model mostly answers before it has the facts; the 7B mostly has the facts and reasons wrongly.

### 3. Empty plans (~250 words)
- 46 of 72 3B plan steps were only tool calls; 59 of 72 7B plans were JSON calls typed as text.
- Cause: the tool schemas were in the planning prompt, and the chat template reads that as "call a tool".
- So H1 at 3B tested an empty planning turn.

### 4. A calculator without `min` (~200 words)
- The 7B reached for `min`, `max` and `round` in 28 of 72 runs; the calculator allows `+ - * / ( )`.
- `react` rewrote the expression and recovered 20 of 28; planned runs recovered less often.
- `budget` needs floor division: the 7B `react` agent solved 0 of 12, keeping fractional tins of coconut milk.

### 5. Repeating a failed call (~200 words)
- 9 planned 7B runs repeated one call three times in a row; all 9 failed. `react` had 8 and recovered 5.
- A repeat breaker is a few lines of code.

### 6. A vote that trusts a proxy (~200 words)
- When candidates differed, the vote picked the highest-coverage plan 87% of the time (chance 45%).
- But higher-coverage plans succeeded less often at 7B (50% vs 69%): keyword coverage of a list of calls isn't plan quality.
- I also caught my own analysis averaging over ties (96%); the fix is in the summary code.

### 7. Lessons (~150 words)
- Count each failure from the traces before attributing a null result to the architecture.
- The fixes are in the tools and the loop; they are the seed cases for Week 11's eval.

---

## Self-check questions
1. Why did removing tool calls from the plan, a safety measure, empty most 3B plans?
2. How could a vote agree with its coverage measure 87% of the time and still not help?
3. Which of these four bugs would also hurt the `react` agent?

## Stretch experiment
Add `min`, `max` and floor division to the calculator and a breaker that ends a run after three identical failed calls, then rerun 7B `react` on the 72 tasks and count how many `budget` and turn-limit failures remain.
