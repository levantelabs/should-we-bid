# Should We Bid?

Public buyers across Europe publish what they need in their own language, and the conditions that rule you out are buried deep in the text. This reads the notices and says which ones a company can bid for, **with the original sentence that decides it, highlighted in the notice.**

Claude reads and quotes. Plain code looks up every quote, does the sums and reaches the verdict. I built it with Claude Code to show how to use a model for a business decision without asking you to trust it.

**[Try it](#try-it) · [Does it work?](#does-it-work) · [How it works](#how-it-works) · [Limits](#limits)**

![Three tenders in Slovak, Greek and Finnish, each with the sentence that rules the company out highlighted in the original. Then the largest contract is raised to two million euros and a Spanish tender moves from Skip to Worth a look](docs/img/tenders.gif)

## Try it

No key and no account. It comes with 34 real notices in 15 languages, already read by Claude Opus 5.6.

```bash
git clone https://github.com/levantelabs/should-we-bid.git
cd should-we-bid
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e .
bid
```

It opens at http://127.0.0.1:8000. The company is invented: 18 people in Ireland who build and maintain web applications.

- **Click any quote** to see it in the notice, in Greek, Bulgarian or Hungarian.
- **Raise the largest contract** to 2,000,000 and watch a tender change sides. No model runs: code decides again.
- **In the terminal:** `bid 889829-2026`

To read a new notice, set `ANTHROPIC_API_KEY` and paste its number or link from [TED](https://ted.europa.eu), the EU's tender site. To use your own company, edit `data/company.json` and run `bid --reread`.

## Does it work?

Two separate readings fixed the right answers before any model was measured. 4 notices were used to build the tool and 30 to test it. In 24 of those the verdict is clear: 7 are worth bidding for and 17 are not.

| 24 tenders with a clear verdict | Right | Would waste time on | Would miss |
|---|---|---|---|
| Filter by subject code, the usual way | 7 | 17 | 0 |
| Skip everything | 17 | 0 | 7 |
| **This, with Haiku 5.5** | **24** | **0** | **0** |
| **This, with Sonnet 5.6 or Opus 5.6** | **24** | **0** | **0** |

Behind each verdict there are six checks: the work, turnover, references, certificates, people and insurance.

| | Haiku 5.5 | Sonnet 5.6 | Opus 5.6 |
|---|---|---|---|
| Checks right | 178 of 180 | 180 of 180 | 180 of 180 |
| Requirements invented where the notice sets none | 1 of 113 | 0 of 113 | 0 of 113 |
| Quotes that are not in the notice | 0 of 99 | 0 of 108 | 0 of 107 |

A perfect score deserves suspicion, so I took the answer key off the disk and ran a third of the notices again with each model. Every verdict was the same; one of Haiku's checks changed.

What I take from this:

- **The cheapest model is enough here.** Haiku costs 40 times less per token than Opus and reached the same 24 verdicts. The test is too easy to rank the two larger models.
- **No language stood out.** Haiku's two mistakes were in Italian and Greek, and neither changed a verdict. With one to five notices per language, that is a hint and not a result.
- **Knowing when a notice says nothing is most of the job.** In 113 of the 180 checks the only right answer is that the notice sets no level: it stays silent, names a criterion and stops there, or sends you to another document.

**What the numbers do not show.** Claude wrote the answer key, as it wrote the tool, so both could share a blind spot, and no tender specialist has reviewed it. I picked the notices, and adjusted the invented company so that some of them fit. The set is small. The models read the notices in Claude Code sessions, about 11 at a time, with the app's instructions; the app's own calls to Claude and its download from TED have only been tested with stand-ins.

[Every notice, every answer and how they were marked →](evals/README.md)

## How it works

```mermaid
flowchart LR
    N[Notice from TED<br>in any EU language] --> P[Code extracts the text<br>and leaves out contacts]
    P --> R[Claude fills in a form:<br>six checks, each with a quote]
    R --> Q{Is the quote<br>in the notice?}
    Q -->|yes| S[Code does the sums:<br>turnover, currency, size, days left]
    Q -->|no| X[It cannot rule<br>anything out]
    S --> V[Worth a look,<br>ask first or skip]
    X --> V
```

- **The model never says "bid" or "skip".** It says what each requirement is and whether the company meets it. The rule that turns that into a verdict is a few lines of [code you can read](bid/decide.py).
- **An unproven requirement cannot lose you a tender.** If a quote is not in the notice, word for word, that check becomes "ask first". The same goes for an amount that is not written in its quote.
- **Sums belong to code.** "Average of the last three years, 1,500,000 lei" becomes a comparison in euros. Across the 34 notices, this settled 5 checks that Haiku had left open.
- **"Not stated" is an answer.** The form says so plainly, so the model has no reason to fill the gap.

Python, FastAPI and the Claude API with structured outputs. No database and no framework around the model.

## Limits

- In a tender with several lots, it judges the one that suits the company best and says "ask first" if code finds another one closed. No lot gets its own verdict.
- It reads the notice, not the tender documents behind it, where many requirements live. "Worth a look" means that the notice does not rule you out.
- The check proves that a quote is in the notice. It does not prove that Claude understood it.
- It judges the company alone. Partners and subcontractors, which EU rules often allow, could turn a "skip" around.
- Contact fields, e-mails and phone numbers are left out of what is saved and sent. A name written in the middle of a text could still get through.
- Exchange rates are round example figures, in `data/rates.json`.
- The saved notices are judged as of 23 December 2026. Only notices in the EU's current format (eForms) can be read.
- Tested on Linux with Python 3.13.

## License

Code: [MIT](LICENSE). Notices: © European Union, [TED](https://ted.europa.eu). Details in [CREDITS.md](CREDITS.md).
