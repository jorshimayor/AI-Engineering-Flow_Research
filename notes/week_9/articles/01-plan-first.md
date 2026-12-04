# Article 1: Planning first (outline)

## Title options
- **I Asked My Agent to Plan First. It Got Worse**
- Tree of Thoughts at 7 Billion Parameters
- Three Agent Architectures, One Shopping Task, No Winner

**Target reader:** has built a ReAct-style tool agent and is wondering whether to add a planning step.
**Promise:** what happened when the same model, tools and prompt ran as act-straight-away, plan-first and choose-among-three-plans, with the hypotheses and predictions written down before the run.
**Length:** ~1,500 words · **Hero:** `week9_success.png`

---

## Outline

### 1. Hook (~120 words)
Week 6's agent failed because it calculated before the prices came back. Planning looked like the obvious fix. At 7B, the plan-first agent solved 37 of 72 tasks; the agent that never planned solved 42.

### 2. Tree of Thoughts in one paragraph (~150 words)
- Generate several candidate thoughts, evaluate them (score or vote), search.
- Game of 24 with GPT-4: 4% with chain of thought, 74% with ToT.
- The paper's own caveat: it costs many more calls and may not be needed where the model already does well.

### 3. The task and the three agents (~300 words)
- Four tools (search, price, stock, calculator), six templates, five or more dependent calls per task.
- `react`, `plan` (one greedy plan, then execute), `tot` (3 sampled plans, one vote, then execute).
- Same system prompt, parser, repair loop and turn limit for all three.

### 4. What I predicted, and the power I had (~200 words)
- Predictions table. With 72 paired tasks, a 20-point difference had 79% power and a 15-point one 48%.
- I expected "not established" for both hypotheses, and said so in advance.

### 5. Results (~300 words)
- Hero figure. 3B: 1, 5, 6 of 72. 7B: 42, 37, 41.
- All four tests not established; at 7B planning came out 7 points below, CI −21 to +7.
- Tokens: plan +71%, ToT +102% at 7B.

### 6. Why the plan didn't help (~250 words)
- The 7B already waited for prices in 93% of runs without a plan: the failure planning targets was mostly gone.
- What remained was reasoning (rounding down, substitution), which a list of calls doesn't fix.
- Planned runs got stuck more often: 9 runs out of turns vs 2.

### 7. What I'd change (~150 words)
- Fix the tools and the loop first (calculator functions, a repeat breaker), then test planning in prose without tool schemas in view.

---

## Self-check questions
1. Why is a 7-point drop with a CI of −21 to +7 not evidence that planning hurts?
2. What would 140 tasks per architecture have bought?
3. Which Week 6 failure did the 7B model fix on its own?

## Stretch experiment
Rerun `plan` at 7B with the tool list given as plain text in the planning turn (no callable schemas), and compare against this run's `react` on the same 72 tasks.
