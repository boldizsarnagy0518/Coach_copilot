# Measurement

```bash
uv run python -m evals.run            # 32 test questions, writes RESULTS.md
uv run python -m evals.run tuning     # 32 other questions, used while the prompt was written
```

Both files have about half English and half Hungarian questions. The answers come from the invented demo data. The test questions were written before the last changes of the prompt and the tools. They were not used until the first run, `RESULTS-first-run.md`. That run showed three general faults: "how are you?" started a search, a question about a week was answered without the sheet, and an exercise name in another language found no rows. After fixing them the same questions were asked again: 26 of 32 right. `RESULTS.md` is the third run. Later changes of the model flow concern longer chats and chats in which the user writes "RPE". For the other 28 questions the model still gets the same input.

A question passes when the model used an expected tool **and** the answer has the expected facts. For a sheet change, the proposed cell and value have to be right. Since the third run, an RPE entry is judged in the same way by the proposed set. Before, the answer had to repeat the weight.

The first two runs used an app that showed three lights under each answer, like the judges at a meet. Only 1 of the 14 wrong answers had a red light, so white lights suggested more than the code could know. A neutral line replaced them.

## Which steps help?

The first version of the graph had four extra model calls: rewrite the question, classify it, plan, and grade the passages found. This was measured on the tuning questions with the old default models: `qwen2.5:0.5b` to rewrite, classify and grade, `qwen2.5:3b` to plan and to choose the tool. Date: 2026-12-25, no GPU. The code of this comparison is in commit `04e02ae`, `evals/steps.py`.

| Step                                    | Result                                        | Time per question |
| --------------------------------------- | --------------------------------------------- | ----------------- |
| Classify the question                   | 19 of 32 routes right, all 7 knowledge questions wrong | 5.1 s    |
| Rewrite the question, then classify     | 20 of 32 routes right                         | 8.2 s             |
| **One agent chooses the tool**          | 20 of 32 first tools right                    | 4.5 s             |
| Search with the question                | 5 of 6 best passages right                    | 2.7 s             |
| Search with the rewritten question      | 3 of 6                                        | 6.3 s             |
| Search with the question and a plan     | 5 of 6                                        | 13.8 s            |
| Grade the passages                      | 6 of 14 judgements right, kept every useless passage | 4.3 s      |

No step was worth its time, so all four were removed. A larger model may do these steps better, but it would also need them less. Rewriting did harm: it turned a Hungarian question about the deadlift setup into an English question about law.

The numbers for search are small: six questions and seven passages. They show that the extra steps did not help here, not how good the search is with a large library.
