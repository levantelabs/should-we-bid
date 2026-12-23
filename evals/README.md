# How the readings are measured

## The notices

34 real contract notices for IT work, published on [TED](https://ted.europa.eu) in 13 languages, picked from 54 to cover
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
- **Quotes not in the notice**: looked up by code, letter by letter.

It is compared with doing it the usual way, a filter on the notice's subject codes (CPV 72 and 48, IT services and
software), and with skipping everything.
