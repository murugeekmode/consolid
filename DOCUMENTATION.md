# Consolid — Design & Architecture Documentation

Consolid is a privacy-first tool that consolidates statements from multiple
credit cards into one spending picture. All processing is local: a local LLM
(via Ollama) categorizes merchants, and everything else is deterministic Python.

---

## Key Decisions

**1. The product is consolidation, not subscription-finding.**
The core value is combining *all* your cards into one true picture — real
category totals (groceries, dining, travel) that no single statement shows,
because spending is fragmented across cards. Subscription detection is a strong
add-on feature, not the headline.

**2. Deterministic code for anything computable; the LLM only for semantics.**
The guiding principle. The LLM does exactly one job — turning a messy merchant
name into a category. Subscription detection, all analytics, and cross-card
consolidation are deterministic math with no LLM involved. This is more
reliable, faster, and more defensible than wrapping everything in AI.

**3. Subscription detection is pattern-based, not name-based.**
A subscription is defined structurally: the same amount, charged on ~the same
day of the month, across 3+ months, on a regular cadence — and NOT in an
inherently transactional category (gas, dining, groceries, personal care).
This catches obscure subscriptions (a local gym, insurance) that name-matching
would miss, and rejects coincidental repeats (identical gas fills, haircuts).

**4. Price changes don't disqualify a subscription.**
Amount logic classifies charges as stable / stepped (a price increase that
holds — still a subscription) / erratic (variable — not a subscription). Netflix
going from $8.57 to $9.64 is still Netflix.

**5. Essential vs non-essential is a deterministic override, not an LLM guess.**
The model is unreliable at the "is this essential" judgment (it called Ring
non-essential, Lemonade non-essential). Keyword lists force the obvious cases
both directions: insurance/utilities/health/fitness/pet/security → essential;
streaming/food-delivery → non-essential. Everything else falls back to the
model, and users can add their own rules.

**6. No hardcoded merchant→category table.**
Rejected as non-reusable — a table of one person's merchants doesn't generalize.
The LLM handles the unbounded merchant space; deterministic keyword rules
correct only the high-confidence, universal cases.

**7. Categorization is cached; subscription detection is always fresh.**
A merchant's category doesn't change between runs, so it's cached to make
re-runs fast. Subscription detection is recomputed every time (it's cheap and
deterministic). Critically, keyword overrides run on cached merchants too — the
cache can't shadow logic changes.

**8. Batched LLM calls for speed.**
Categorization sends ~12 merchants per LLM call instead of one at a time,
cutting a cold run from ~180 calls to ~15. Batch size kept modest to stay within
the model's context window.

**9. Run-once tool, so depth over persistence.**
The end user runs this once, not repeatedly. That killed the "learn over time" /
web-search ideas and focused effort on making the single one-shot report rich.

**10. Custom rules + accuracy harness instead of chasing model perfection.**
Since the subjective tail (is *this* essential *to me*?) can't be solved
universally, users get a UI to add their own keyword→category/essential rules,
plus an accuracy harness to review categorizations and measure progress.

---

## Program Flow

```
1. UPLOAD (up to 4 cards)
   - User uploads CSV statements per card
   - Parser auto-detects columns (date / merchant / amount) with a numeric guard
   - Detects each card's sign convention (charges positive OR negative)
   - Strips payment-processor prefixes (TST*, SQ*, DD*) and normalizes names
   - Drops payments/refunds, keeps only spending
   - Merges all cards; flags duplicates; warns if card date ranges are
     mismatched by >~2 weeks

2. STORE
   - Cleaned transactions written to local SQLite

3. ANALYZE
   - Group transactions by unique merchant
   - Categorization: cache hit → reuse; miss → batched LLM call
     - Deterministic overrides applied to ALL merchants (cached or fresh):
       category keyword rules + essential/non-essential keyword rules + user rules
   - Subscription detection (deterministic): per merchant, check amount pattern
     + day-of-month consistency + month count + cadence + category exclusion
   - Results written back to SQLite; new categorizations cached
   - Auto-navigate to Dashboard

4. DASHBOARD (deterministic analytics, all from SQLite)
   - Multi-card consolidation stat (spending hidden on any single card)
   - Cancel Subscriptions hero (non-essential subs, monthly + annual cost)
   - Spending by category, monthly trend + average overlay, MoM change
   - Recurring vs discretionary, annual subscription cost, projected recurring
   - Weekday/weekend, top merchants, largest transactions, category drill-down

5. RULES & ACCURACY (optional tuning loop)
   - Add keyword → category/essential rules (applied over the model)
   - Accuracy harness: review by merchant, estimate % accuracy
   - Apply → auto-return to Dashboard
```

### Component map

| File | Responsibility |
|------|---------------|
| `app.py` | Streamlit UI, navigation, all three tabs |
| `src/csv_parser.py` | CSV parsing, column detection, sign convention, normalization, dedup |
| `src/llm_processor.py` | LLM categorization (batched+cached), deterministic subscription detection, keyword overrides |
| `src/data_store.py` | SQLite: transactions, category cache, user rules, all aggregation queries |

---

## Top 10 Things We Learned

**1. Test the deterministic path with real data before trusting it.**
The very first parse silently grabbed the wrong column as the merchant (a
22-digit reference number) — a smoke test caught it when categorization looked
random. Real statement data breaks assumptions.

**2. Bank CSV formats are wildly inconsistent — never assume columns.**
Different issuers use different headers ("Payee" vs "Description"), opposite sign
conventions (charges positive on one card, negative on another), and embed
payment-processor junk (TST*, SQ*). Robust parsing needs auto-detection plus a
numeric guard, not hardcoded column names.

**3. Recurrence is structural, not semantic.**
Whether something is a subscription is a math question (same amount, same day,
repeating) — not a language question. Trying to make the LLM "recognize
subscriptions" was the wrong tool; deterministic pattern-matching is reliable and
catches merchants the model has never heard of.

**4. Day-of-month consistency separates subscriptions from coincidences.**
Amount alone isn't enough — identical gas fills or haircuts repeat too. A real
subscription bills on ~the same calendar day each month; scattered purchases
don't. That one signal fixed most false positives.

**5. Real subscriptions change price — don't gate on exact amount.**
A 5% amount tolerance rejected Netflix after a price hike. Distinguishing a
one-time price step (still a subscription) from erratic amounts (not one) is
essential.

**6. The LLM is good at "what is this" and bad at "does this matter to you."**
Category assignment (factual) is a genuine LLM strength. Essential-vs-non-
essential (a personal value judgment) is not — that belongs in deterministic
defaults plus user overrides.

**7. A cache will silently shadow your logic changes.**
The single most confusing bug: keyword fixes "didn't work" because cached
categorizations bypassed them entirely. Overrides must run on every merchant,
cached or fresh — and a version indicator in the UI ends "did my fix load?"
guessing.

**8. Match the feature set to actual usage.**
Realizing the tool is run *once* eliminated a whole class of features
(persistent learning, web-search enrichment, saved corrections) and redirected
effort to making the single report deep. Also killed the hardcoded-merchant-table
idea as non-reusable.

**9. The USP framing matters as much as the code.**
"Finds your subscriptions" undersells it; "one true spending picture across all
your cards" is the real, broader value. The same working code tells a much
stronger story with the right framing — and the dashboard should prove it with
a concrete stat.

**10. Streamlit reruns everything — state and freshness need care.**
No live updates: every interaction re-runs the script top to bottom. Navigation
must be state-driven, a bare `st.image(...) if ... else None` will echo its
return value to screen, and `__pycache__` must be cleared for module changes to
take effect. Understanding the rerun model is half of Streamlit debugging.
