# Article 2: Remembering vs using (outline)

## Title options
- **Remembering Is Not the Same as Using**
- My Agent Said "I Have No Record". My Code Said Try Again
- Three Ways an Agent Fails With the Facts in Front of It

**Target reader:** evaluates agents with memory and reads recall scores as memory scores.
**Promise:** three failures from the traces that look like forgetting and aren't, and what each needs.
**Length:** ~1,300 words · **Hero:** `week10_recall.png`

---

## Outline

### 1. Hook (~100 words)
The 7B's running summary still held 5 or 6 of its first 6 order totals in 19 of 20 sessions. Asked for the total of all 8, it was right in 3.

### 2. The summary holds the facts (~250 words)
- Single-order recall: summary 90% vs full 100%.
- All-orders total: 15% vs 75%; 14 of 20 answers too low, missing an order or two.

### 3. "Which was largest?" (~250 words)
- 35% under every strategy with memory, full history included.
- A pull towards the latest orders: order 7 or 8 named in 11 of 20 sessions, right in 5.
- Fix: a tool for max over the notes, or calculate with `max`.

### 4. An honest "I don't know" (~250 words)
- With no notes, the 7B said it had no record and asked for the details.
- The loop accepts only a tool call or `{"answer": N}`, so it repaired until it gave up: 27 of 60 window recalls.
- Same gap as Week 8's caviar case. Fix: allow `{"answer": null}`.

### 5. When memory machinery hurts (~200 words)
- 3B order accuracy: 26% with a window, 18% with a summary, 13% with memory tools.

### 6. Lessons (~150 words)
- Split recall failures into not stored, not retrieved, and retrieved but misused before blaming memory.

---

## Self-check questions
1. Which of the three failures would a larger context window fix?
2. Why should a refusal score differently from a wrong number?
3. What would show that the summary, not the model, dropped an order?

## Stretch experiment
Add `{"answer": null}` as a valid reply and a `max` operation to the calculator, then rerun 7B `window` and `summary` and recount recalls with no answer.
