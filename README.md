# 💰 Consolid

**See your complete spending picture across every credit card — privately, on your own machine.**

No single card's statement tells the whole truth. Your groceries might be split across two cards, your travel on one, dining on another. Consolid combines all your cards into one consolidated view, categorizes every transaction with a local LLM, finds your recurring subscriptions, and shows you what you could cancel — without any of your financial data ever leaving your computer.

**No cloud. No account linking. No tracking. Everything runs locally.**

---

## Why Consolid

Most spending trackers (Rocket Money, Mint, your bank's app) either only see one account at a time or require you to hand over bank credentials to a cloud service. Consolid is different:

- **Consolidated** — upload statements from all your cards; Consolid merges them so no spending falls through the cracks between cards.
- **Private** — statements are parsed and analyzed entirely on your machine. The only thing the local model ever sees is merchant *names* (never dollar amounts), and nothing is sent anywhere.
- **Insightful** — a full analytics dashboard: spending by category, monthly trends, recurring-vs-discretionary split, largest transactions, and subscription detection with cancel suggestions.

## Features

**Consolidated spending picture**
- Combine any number of cards, even with opposite sign conventions (charges positive on one card, negative on another)
- Automatic merchant-name normalization and duplicate detection
- Shows how much of your spending would be *hidden* if you only looked at one card

**Subscription detection (deterministic)**
- Finds recurring charges by *pattern* — same amount, same day of month, across multiple months — not by guessing from the merchant name
- Handles price increases (a subscription that goes up in price is still a subscription)
- Excludes point-of-sale spending (gas, dining, groceries) that happens to repeat
- Flags essential vs non-essential, with cancel suggestions and annual cost

**Full analytics dashboard**
- Spending by category, monthly trend with average overlay, month-over-month change
- Recurring vs discretionary split, annual subscription cost, projected next-month recurring
- Weekday vs weekend, top merchants, largest transactions, category drill-down

**Accuracy tuning**
- Custom rules editor: teach it your own merchant to category and essential preferences
- Accuracy harness: review categorizations and track progress toward a clean result

## Architecture

Consolid follows a simple principle: **deterministic code for anything computable, the LLM only for genuine semantic ambiguity.**

The local LLM does exactly **one** job: reading a merchant name like `TST* AMOGHAM INDIAN CUISI` and assigning a category (Dining). Subscription detection, all the analytics, and the cross-card consolidation are deterministic — no AI involved. Keyword rules and your own custom rules correct the model's category and essential guesses.

```
CSV statements  ->  Parser (deterministic)  ->  SQLite
                                                  |
        +-----------------------------------------+-----------------------------------+
        |                         |                                 |
  Categorization          Subscription detection             Analytics
  (local LLM: messy       (deterministic recurrence          (deterministic pandas:
   merchant name ->        pattern matching, no LLM)           all charts & stats)
   category)
        |
  Deterministic overrides
  (keyword rules + your
   custom rules)
```

## Quick Start

### Prerequisites
- **Python 3.9+**
- **Ollama** with a model pulled (`ollama pull llama3.1:8b`)

### Install
```bash
git clone https://github.com/murugeekmode/consolid.git
cd consolid

python -m venv venv
source venv/bin/activate        # Windows: .\venv\Scripts\Activate.ps1

pip install -r requirements.txt
```

### Run
```bash
ollama serve                    # in another terminal, if not already running
streamlit run app.py
```

Then:
1. **Upload** statements from your cards (CSV) — make sure they cover the same date range
2. **Analyze** — the local model categorizes; deterministic logic finds subscriptions
3. **Dashboard** — your complete spending picture and cancel candidates
4. **Adjust categories** — add custom rules for anything miscategorized

A sample statement is included at `data/sample_statements/example_statement.csv` to try the pipeline before using your real data.

## Privacy

**What stays on your machine:** everything. Statements are parsed locally, stored in a local SQLite database, and analyzed by a local Ollama model.

**What the LLM sees:** merchant names only — never dollar amounts, never account numbers, never anything personally identifying beyond the merchant string already printed on your statement.

**What leaves your machine:** nothing. There is no cloud component, no telemetry, no account.

Your database (`data/transactions.db`) is git-ignored so your financial data is never committed.

## Tech Stack

Python · Streamlit · Ollama (local LLM) · SQLite · pandas · Plotly

## License

MIT
