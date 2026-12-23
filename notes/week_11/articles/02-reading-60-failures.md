# Article 2: I read all 60 failures (outline)

## Title options
- **I Read All 60 Failures**
- Your Agent Is Making Up Prices
- What a Pass Rate Doesn't Tell You

**Target reader:** evaluates an agent with pass rates and automatic checks.
**Promise:** what reading every failed trace found that the numbers missed, and a table of causes and fixes to copy.
**Length:** ~1,300 words · **Hero:** `week11_failures.png`

---

## Outline

### 1. Hook (~100 words)
Asked to buy tea, the agent checked the stock and priced it at £0.80. It costs £12.75. It never looked.

### 2. The biggest failure (~250 words)
- 16 of 60 failures used a made-up price. None of my four fixes targeted it.
- The answer looks normal, so only the trace shows it.

### 3. A better tool can't fix a bad plan (~200 words)
- Rounding was available on the budget task and never used: 0 of 5 either way.

### 4. A log keeps mistakes too (~150 words)
- Four logged answers added up perfectly; one was wrong.

### 5. My detectors got it wrong (~250 words)
- Rejected refusals filed as bad reasoning; a recovered spelling slip blamed for an unrelated error.

### 6. My cases got it wrong (~200 words)
- "4 eggs", priced per dozen. The agent's reading was reasonable.

### 7. A reading routine (~150 words)
- Write one cause per failure, count, then fix the largest group.

---

## Self-check questions
1. Which failures here would a pass rate alone have hidden?
2. When is an automatic detector useful, if it mislabels causes?
3. How would you check a labeller who knows which version each trace came from?

## Stretch experiment
Refuse any calculation or answer until every item has a looked-up price, and rerun the five cases that need prices most.
