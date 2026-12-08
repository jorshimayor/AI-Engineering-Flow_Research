# Article 1: Everything or nothing (outline)

## Title options
- **My Agent Remembered Everything or Nothing**
- MemGPT on a Free GPU: Summaries vs Memory Tools
- An Average of 35% That Was Really 100% or 0%

**Target reader:** building an agent that must hold facts across a long conversation and choosing between a summary and memory tools.
**Promise:** a like-for-like comparison of four context strategies on the same agent and task, with the hypotheses and predictions written down first, and the one plot that explains the memory result.
**Length:** ~1,500 words · **Hero:** `week10_saves.png`

---

## Outline

### 1. Hook (~120 words)
The memory-tools agent recalled 35% of earlier answers. Per session it was 3 of 3 or 0 of 3, and the first order decided which.

### 2. MemGPT in one paragraph (~150 words)
- The context window as main memory; a FIFO queue, a recursive summary of evicted messages, archival storage the agent reads and writes with tools.
- What I kept (summary, archival notes) and what I left out (working context, interrupts).

### 3. The task (~250 words)
- 8 orders in one conversation, then 3 recall questions; history held to 768 tokens (about 2 to 3 orders).
- Consistency (matches the agent's own earlier answer) as the memory score, separate from arithmetic.

### 4. Predictions and results (~300 words)
- Hero 2: `week10_recall.png`. 7B: full 70%, window 3%, summary 47%, memory 35%; both hypotheses supported.
- 3B: same direction, not established.

### 5. All or nothing (~300 words)
- Hero figure: saved orders are always a prefix; 21/21 vs 0/39.
- Why: the window shows the agent its own recent habit.
- Fix: make saving part of the loop, not a request in the prompt.

### 6. Cost (~150 words)
- Memory tools +40% tokens; summary +2 to 9%; full history doubles the 3B's tokens.

### 7. What I'd use (~150 words)
- A summary by default; memory tools only with automatic saving.

---

## Self-check questions
1. Why is consistency a better memory score here than correctness?
2. What does a prefix pattern of saved orders say about how the model decides to save?
3. Why did both hypotheses pass at 7B but not at 3B?

## Stretch experiment
Save every final answer to memory automatically (no `save_note` call needed) and rerun 7B `memory` on the 20 sessions.
