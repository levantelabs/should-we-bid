# How the readings are measured

## The notices

34 real contract notices for IT work, published on [TED](https://ted.europa.eu) in 15 languages, picked from 54 to cover
many languages and both easy and awkward cases. They are not a random sample. Four were used while building; the scores
come from the other 30.

## The company and the answer key

The company is invented. Its profile was adjusted after reading the notices, so that some of them fit it.

Two readers filled in the form for every notice without seeing each other's answers. They agreed, or accepted each
other's answer as defensible, on 203 of 204 checks; the last one was settled by going back to the notice. Where two
answers can be defended, `key.json` lists both and either counts. In 6 notices the verdict itself could go either way:
those verdicts are not scored.

Both readers were Claude. No tender specialist has reviewed the key.

The key, the form and the scoring rules were committed before any model was measured.

## What counts

- **Verdict**: skip, or go (which includes "ask first"). Skipping a tender the company could win is counted apart from
  chasing one it cannot win.
- **Checks**: six per notice. Also counted alone: the checks where the key accepts only one answer.
- **Invented requirements**: the notice sets no level, and the model says the company meets or misses one.
- **Quotes not in the notice**: looked up by code, word by word.

It is compared with doing it the usual way, a filter on the notice's subject codes (CPV 72 and 48, IT services and
software), and with skipping everything.

## How it was run

Each model read the 34 notices in Claude Code sessions, 11 or 12 notices in each, with the instructions and the form the
app uses (`python -m evals.run prompts FOLDER` writes them) and orders to open nothing else. The answer key was on the
same computer, and there is no log of what the sessions opened. So a third of the notices was read again by each model
after the key had been taken off the disk:

| Repeat, key out of reach | Notices (test set) | Verdicts right | Checks right | Checks that changed |
|---|---|---|---|---|
| Haiku 5.5 | 9 | 7 of 7 | 53 of 54 | 1 |
| Sonnet 5.6 | 9 | 8 of 8 | 54 of 54 | 0 |
| Opus 5.6 | 12 | 9 of 9 | 72 of 72 | 0 |

The saved readings are in `results/` and `repeat/`. To mark them again: `python -m evals.run grade` and
`python -m evals.run repeat`.

After measuring, an outside review found errors in the code that decides, and they were fixed: tenders with several lots,
amounts that are not in their quote, and a stricter search for quotes. The key, the form and the readings did not change,
and neither did any score.

## The mistakes

Both are Haiku's, and neither changed a verdict that is scored.

- 884226-2026, Italian: it took the name of a criterion, environmental management, for a required certificate.
- 896232-2026, Greek: it left the type of work open where the key says that the company does not do it.
