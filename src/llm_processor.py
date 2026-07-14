"""
LLM Processor - Ollama integration for categorization and subscription detection
"""

import json
import re
from typing import Dict, List, Optional
import pandas as pd
import ollama


def _extract_json(text: str) -> dict:
    """
    Robustly extract a JSON object from an LLM response.
    Handles markdown code fences, preamble text, and trailing chatter.
    Raises json.JSONDecodeError if nothing parseable is found.
    """
    if not text:
        raise json.JSONDecodeError("Empty response", "", 0)

    # Strip common code-fence wrappers
    cleaned = text.replace("```json", "").replace("```", "").strip()

    # Try direct parse first
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    # Fall back to grabbing the first {...} block
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        return json.loads(match.group())

    raise json.JSONDecodeError("No JSON object found", cleaned, 0)


class LLMProcessor:
    """Process transactions with Ollama"""

    def __init__(self, model: str = "mistral"):
        """
        Initialize LLM processor
        Args:
            model: Ollama model name (mistral, llama3.1, qwen2.5, etc)
        """
        self.model = model
        self.client = ollama.Client()

        # Only pull if the model isn't already present locally.
        # Avoids a slow no-op on every launch when you already have it.
        try:
            installed = [m.get("name") for m in self.client.list().get("models", [])]
            if self.model not in installed:
                print(f"Model '{self.model}' not found locally — pulling...")
                self.client.pull(self.model)
        except Exception as e:
            print(f"Warning: Could not verify model {model}: {e}")

    def categorize_batch(
        self,
        merchants: List[str],
        batch_size: int = 12,
        progress_callback=None,
        done_offset: int = 0,
        total_override: int = None,
    ) -> Dict[str, Dict]:
        """
        Categorize many merchants with FEW LLM calls by packing multiple
        merchants into each prompt. batch_size kept modest (12) so the prompt +
        JSON response stay well under a 4096-token context window.

        progress_callback(done, total, label) fires after each batch so the UI
        advances during the slow categorization phase.
        """
        results = {}
        total = total_override or len(merchants)

        for start in range(0, len(merchants), batch_size):
            chunk = merchants[start:start + batch_size]
            numbered = "\n".join(f"{i+1}. {m}" for i, m in enumerate(chunk))

            prompt = f"""You categorize credit-card merchants. For EACH merchant, pick the single best category and whether it's essential.

CATEGORIES (pick exactly one):
- Groceries, Dining, Shopping, Gas, Travel, Transportation, Utilities, Healthcare, Personal Care, Entertainment, Subscriptions, Other

CRITICAL RULE about "Subscriptions": use it ONLY for a known recurring digital service/membership (Netflix, Spotify, iCloud, Prime, a gym, SaaS). If a merchant is a restaurant, store, gas station, or one-off purchase, use its real category (Dining, Shopping, Gas...) — do NOT use Subscriptions just because a name looks unfamiliar. When unsure, prefer the concrete spending category over Subscriptions.

ESSENTIAL = needs of living: groceries, utilities, healthcare, insurance, transportation, fitness, pet care. NON-ESSENTIAL = discretionary: dining out, entertainment, shopping, streaming.

Merchants:
{numbered}

Return ONLY a JSON array, no markdown, one object per merchant IN ORDER:
[{{"n": 1, "category": "...", "essential": true/false}}, ...]"""

            try:
                response = self.client.generate(
                    model=self.model, prompt=prompt, stream=False
                )
                text = response.get("response", "").strip()
                parsed = self._extract_json_array(text)

                by_n = {int(item.get("n", idx + 1)): item
                        for idx, item in enumerate(parsed)}
                for idx, merchant in enumerate(chunk):
                    item = by_n.get(idx + 1, {})
                    cat = self._apply_category_rules(
                        merchant, item.get("category", "Other")
                    )
                    results[merchant] = {
                        "category": cat,
                        "essential": self._force_essential(
                            merchant, bool(item.get("essential", False))
                        ),
                        "confidence": 0.85,
                    }
            except Exception as e:
                print(f"Batch categorize error ({start}): {e} — falling back per-merchant")
                for merchant in chunk:
                    r = self.categorize_transaction(merchant)
                    results[merchant] = {
                        "category": r.get("category", "Other"),
                        "essential": self._force_essential(
                            merchant, r.get("essential", False)
                        ),
                        "confidence": r.get("confidence", 0.5),
                    }

            if progress_callback:
                done = done_offset + min(start + batch_size, len(merchants))
                progress_callback(
                    done, total,
                    f"Categorized {min(start + batch_size, len(merchants))}/"
                    f"{len(merchants)} new merchants…",
                )

        return results

    @staticmethod
    def _extract_json_array(text: str) -> list:
        """Extract a JSON array from an LLM response, tolerating fences/preamble."""
        cleaned = text.replace("```json", "").replace("```", "").strip()
        try:
            data = json.loads(cleaned)
            return data if isinstance(data, list) else [data]
        except json.JSONDecodeError:
            m = re.search(r"\[.*\]", cleaned, re.DOTALL)
            if m:
                return json.loads(m.group())
        return []

    def categorize_transaction(self, merchant: str, amount: float = None) -> Dict:
        """
        Categorize a single transaction

        Returns:
            {
                'merchant': str,
                'category': str,
                'essential': bool,
                'reasoning': str,
                'confidence': float
            }
        """

        prompt = f"""Analyze this transaction:
Merchant: {merchant}
Amount: ${amount if amount else '?'}

Categorize as ONE of: Groceries, Dining, Entertainment, Utilities, Subscriptions, Shopping, Travel, Other

Is this Essential or Non-Essential spending?

IMPORTANT: Return ONLY valid JSON, no markdown, no extra text.

{{"merchant": "{merchant}", "category": "...", "essential": true/false, "reasoning": "brief reason", "confidence": 0.0-1.0}}"""

        try:
            response = self.client.generate(
                model=self.model,
                prompt=prompt,
                stream=False,
            )
            result_text = response.get("response", "").strip()
            return _extract_json(result_text)

        except json.JSONDecodeError:
            # Fallback: return safe default
            return {
                "merchant": merchant,
                "category": "Other",
                "essential": False,
                "reasoning": "Could not categorize",
                "confidence": 0.3,
            }
        except Exception as e:
            print(f"Error categorizing {merchant}: {e}")
            return {
                "merchant": merchant,
                "category": "Other",
                "essential": False,
                "reasoning": f"Error: {str(e)[:50]}",
                "confidence": 0.0,
            }

    # Categories that are INHERENTLY point-of-sale — never subscriptions,
    # even when amounts happen to repeat (same gas fill, haircut, restaurant
    # order, grocery run). Deliberately NOT including "Shopping" or "Travel":
    # those are broad and sometimes hide real subscriptions (Amazon Prime,
    # Walmart+), so we let the charge-pattern logic decide for them instead.
    NON_SUBSCRIPTION_CATEGORIES = {
        "groceries", "dining", "gas", "fuel", "restaurants",
        "personal care", "transportation",
    }
    # Keyword backstop in case the category label doesn't match but the
    # merchant name clearly indicates point-of-sale spending.
    NON_SUBSCRIPTION_KEYWORDS = {
        "gas", "fuel", "shell", "exxon", "chevron", "bp ", "circle k",
        "salon", "barber", "haircut", "supermarket", "grocery",
        "restaurant", "cafe", "coffee", "pizza", "grill", "kitchen",
    }

    # Clear DISCRETIONARY merchants — always non-essential regardless of the
    # model's guess (streaming, entertainment services). Checked BEFORE the
    # essential list, so it can correct a wrong "essential" from the LLM.
    NON_ESSENTIAL_KEYWORDS = {
        "sling", "netflix", "hulu", "disney+", "disney plus", "hbo", "max ",
        "paramount", "peacock", "spotify", "pandora", "apple music",
        "youtube premium", "audible", "patreon", "twitch", "onlyfans",
        "doordash", "grubhub", "ubereats", "uber eats",  # food delivery = discretionary
    }

    # Merchants whose name clearly signals an ESSENTIAL bill. The model often
    # misses branded names (e.g. "Lemonade" reads like a drink, not insurance),
    # so we deterministically force essential=True when these appear. Unambiguous
    # essentials only — not a general merchant table.
    ESSENTIAL_KEYWORDS = {
        "insurance", "geico", "allstate", "statefarm", "state farm", "progressive",
        "lemonade", "aetna", "cigna", "humana", "blue cross", "kaiser",
        "electric", "power", "energy", "water", "gas company", "utility",
        "windstream", "comcast", "xfinity", "spectrum", "at&t", "verizon",
        "t-mobile", "tmobile", "sprint", "internet", "wireless",
        "mortgage", "rent ", "hoa", "property mgmt",
        # health / medical / pharmacy
        "pharmacy", "cvs", "walgreens", "rite aid", "medical", "clinic",
        "hospital", "dental", "dentist", "doctor", "labcorp", "quest diag",
        "health", "urgent care", "optometr", "vision",
        # fitness / gym
        "fitness", "gym", "snapfitness", "snap fitness", "planet fit",
        "anytime fit", "crossfit", "yoga", "pilates", "peloton",
        # pet care
        "vet", "veterinar", "petco", "petsmart", "chewy", "pet ", "animal hosp",
        # home security (defensible default: most treat security as essential;
        # the custom-rules UI lets anyone who disagrees flip it)
        "ring.com", "ring multi", "adt", "simplisafe", "vivint", "frontpoint",
        "alarm.com", "security",
    }

    # Strong merchant->category rules. Applied deterministically AFTER the LLM,
    # correcting the model's most common confusions (payment-processor fronts,
    # food-delivery, rideshare). Substring match on the lowercased name.
    CATEGORY_KEYWORDS = {
        "doordash": "Dining", "dd *": "Dining", "ubereats": "Dining",
        "uber eats": "Dining", "grubhub": "Dining", "postmates": "Dining",
        "starbucks": "Dining", "mcdonald": "Dining", "chipotle": "Dining",
        "uber": "Transportation", "lyft": "Transportation",
        "shell": "Gas", "exxon": "Gas", "chevron": "Gas", "bp#": "Gas",
        "netflix": "Subscriptions", "spotify": "Subscriptions",
        "hulu": "Subscriptions", "disney+": "Subscriptions",
        "audible": "Subscriptions", "patreon": "Subscriptions",
    }

    def _apply_category_rules(self, merchant: str, category: str) -> str:
        """Override the LLM's category when a merchant name strongly signals a
        specific one (deterministic, high-confidence keywords only)."""
        m = merchant.lower()
        for kw, cat in self.CATEGORY_KEYWORDS.items():
            if kw in m:
                return cat
        return category

    def _force_essential(self, merchant: str, essential: bool) -> bool:
        """Correct the essential flag for merchants whose name clearly signals
        a category. Two-directional for KNOWN cases:
          - core bills (insurance, utilities, health, fitness, pet) -> True
          - clear discretionary (streaming, etc.) -> False
        Leaves everything else at the model's guess."""
        m = merchant.lower()
        if any(kw in m for kw in self.NON_ESSENTIAL_KEYWORDS):
            return False
        if any(kw in m for kw in self.ESSENTIAL_KEYWORDS):
            return True
        return essential

    def detect_subscription(
        self,
        merchant: str,
        transaction_history: List[Dict] = None,
        category: str = None,
    ) -> Dict:
        """
        Detect subscriptions from the CHARGE PATTERN, with guards against
        coincidentally-repeated everyday purchases.

        A charge counts as a subscription only if ALL hold:
          - same amount each time (consistent),
          - charged on ~the same DAY of the month (tight schedule),
          - recurring across 3+ months on a regular cadence,
          - NOT a point-of-sale category (gas, dining, groceries, salon...).

        The category check reuses the LLM categorization already computed, so
        it generalizes to any gas station / salon / restaurant without a
        hardcoded merchant list.

        Returns:
            {'is_subscription', 'frequency', 'reasoning', 'confidence'}
        """
        history = transaction_history or []

        # ---- GUARD 1: category / merchant-type exclusion --------------------
        cat_l = (category or "").strip().lower()
        merch_l = merchant.lower()
        if cat_l in self.NON_SUBSCRIPTION_CATEGORIES or any(
            kw in merch_l for kw in self.NON_SUBSCRIPTION_KEYWORDS
        ):
            return {
                "is_subscription": False,
                "frequency": "unknown",
                "reasoning": f"Excluded: point-of-sale category ({category or 'merchant type'})",
                "confidence": 0.9,
            }

        # Need at least 2 charges to have any recurrence at all
        if len(history) < 2:
            return {
                "is_subscription": False,
                "frequency": "unknown",
                "reasoning": "Only one charge — no recurrence",
                "confidence": 0.6,
            }

        # Parse (date, amount) pairs
        dated = []
        for tx in history:
            try:
                d = pd.to_datetime(str(tx["date"]))
                amt = float(tx["amount"])
                dated.append((d, amt))
            except Exception:
                continue

        if len(dated) < 2:
            return {
                "is_subscription": False,
                "frequency": "unknown",
                "reasoning": "Not enough dated charges",
                "confidence": 0.5,
            }

        dated.sort(key=lambda x: x[0])
        dates = [d for d, _ in dated]
        amounts = [a for _, a in dated]

        # 1) How many DISTINCT months did this merchant charge in?
        distinct_months = len({(d.year, d.month) for d in dates})

        # 2) Amount behavior. Subscriptions bill a fixed amount — BUT prices
        #    change (Netflix 8.57 -> 9.64). We distinguish:
        #      - "stable/stepped": few distinct values, each held for a stretch
        #        (a price increase) -> still a subscription
        #      - "erratic": many different values (variable purchases) -> not
        mean_amt = sum(amounts) / len(amounts)
        distinct_amounts = len(set(round(a, 2) for a in amounts))
        if mean_amt == 0:
            amount_pattern = "erratic"
        else:
            variance = sum((a - mean_amt) ** 2 for a in amounts) / len(amounts)
            cv = (variance ** 0.5) / mean_amt
            # Tight cluster -> stable. A handful of distinct values across many
            # charges -> stepped (price change). Lots of distinct values -> erratic.
            if cv <= 0.05:
                amount_pattern = "stable"
            elif distinct_amounts <= max(2, len(amounts) // 3):
                amount_pattern = "stepped"   # e.g. one price increase
            else:
                amount_pattern = "erratic"
        amount_ok = amount_pattern in ("stable", "stepped")

        # 3) GUARD 2: day-of-month consistency. A real subscription bills on
        #    ~the same day each month; scattered purchases don't.
        days_of_month = [d.day for d in dates]
        ref_day = max(set(days_of_month), key=days_of_month.count)
        def day_distance(day, ref):
            direct = abs(day - ref)
            return min(direct, 31 - direct)  # wrap (e.g. day 30 vs day 1)
        max_drift = max(day_distance(d, ref_day) for d in days_of_month)
        same_day_each_month = max_drift <= 4  # within ~4 days of a fixed day

        # 4) Cadence — median gap between consecutive charges (in days)
        gaps = [(dates[i + 1] - dates[i]).days for i in range(len(dates) - 1)]
        gaps = [g for g in gaps if g > 0]
        median_gap = sorted(gaps)[len(gaps) // 2] if gaps else None

        def classify_frequency(gap):
            if gap is None:
                return "unknown"
            if 20 <= gap <= 45:
                return "monthly"
            if 75 <= gap <= 105:
                return "quarterly"
            if 160 <= gap <= 200:
                return "semi-annual"
            if 330 <= gap <= 400:
                return "annual"
            if gap < 20:
                return "frequent"  # more than monthly — probably not a sub
            return "irregular"

        frequency = classify_frequency(median_gap)

        # Decision. The strongest subscription signal is a consistent billing
        # DAY each month. Amount may step up (price change) and still qualify;
        # only erratic amounts disqualify.
        recurring_months = distinct_months >= 3
        regular_cadence = frequency in ("monthly", "quarterly", "semi-annual", "annual")
        day_check_ok = same_day_each_month if frequency == "monthly" else True

        if recurring_months and amount_ok and regular_cadence and day_check_ok:
            is_sub = True
            confidence = 0.95 if amount_pattern == "stable" else 0.9
            note = "" if amount_pattern == "stable" else " (price changed)"
            reasoning = (
                f"Charged ~${mean_amt:.2f} on ~day {ref_day} across "
                f"{distinct_months} months, {frequency}{note}"
            )
        elif (
            distinct_months == 2
            and amount_ok
            and regular_cadence
            and day_check_ok
        ):
            is_sub = True
            confidence = 0.65
            reasoning = f"~${mean_amt:.2f} on ~day {ref_day} over 2 months"
        else:
            is_sub = False
            confidence = 0.85
            reasons = []
            if not recurring_months:
                reasons.append(f"only {distinct_months} month(s)")
            if not amount_ok:
                reasons.append("amount erratic")
            if not regular_cadence:
                reasons.append(f"cadence {frequency}")
            if not day_check_ok:
                reasons.append(f"billing day drifts ({max_drift}d)")
            reasoning = "Not a subscription: " + ", ".join(reasons)

        return {
            "is_subscription": is_sub,
            "frequency": frequency if is_sub else "unknown",
            "reasoning": reasoning,
            "confidence": confidence,
        }

    def analyze_merchants(
        self,
        merchant_histories: Dict[str, List[Dict]],
        progress_callback=None,
        category_cache: Dict[str, Dict] = None,
    ) -> Dict[str, Dict]:
        """
        Analyze each UNIQUE merchant: categorize (LLM, cached + batched) +
        detect subscription (deterministic, always fresh).

        Speed model:
          - Categorization is the only LLM cost. Merchants already in
            `category_cache` are skipped entirely. Remaining merchants are
            batched ~20 per LLM call.
          - Subscription detection is pure math, run on every merchant.

        Args:
            merchant_histories: {merchant: [txns with 'date','amount']}
            progress_callback: fn(done, total, label) for UI updates.
            category_cache: {merchant: {category, essential, confidence}} from a
                prior run — these merchants skip the LLM.

        Returns:
            {merchant: {category, essential, confidence, is_subscription,
                        subscription_frequency, notes}}
            plus a special key '__new_categorizations__' listing merchants that
            were freshly categorized (so the caller can persist them to cache).
        """
        category_cache = category_cache or {}
        merchants = list(merchant_histories.keys())
        total = len(merchants)

        # 1) Split into cached vs to-categorize
        to_categorize = [m for m in merchants if m not in category_cache]

        # 2) Batch-categorize only the misses (few LLM calls), reporting
        #    progress after each batch so the UI advances during this slow phase.
        fresh = {}
        if to_categorize:
            fresh = self.categorize_batch(
                to_categorize,
                progress_callback=progress_callback,
                done_offset=0,
                total_override=len(to_categorize),
            )

        # Combined category lookup: cache first, then fresh
        categories = {**category_cache, **fresh}

        # 3) Assemble results — subscription detection is deterministic and fast.
        if progress_callback:
            progress_callback(
                len(to_categorize) or 1, len(to_categorize) or 1,
                "Detecting subscriptions & finalizing…",
            )

        results = {}
        for merchant in merchants:
            history = merchant_histories[merchant]
            cat = categories.get(merchant, {"category": "Other", "essential": False, "confidence": 0.5})

            # Apply deterministic overrides HERE, so they run on every merchant
            # whether its category came from the LLM or from cache. (Previously
            # they only ran inside categorize_batch, so cached merchants silently
            # skipped them — a stale-cache entry would bypass keyword rules.)
            final_category = self._apply_category_rules(merchant, cat.get("category", "Other"))
            final_essential = self._force_essential(merchant, cat.get("essential", False))

            sub = self.detect_subscription(
                merchant, history, category=final_category
            )

            results[merchant] = {
                "category": final_category,
                "essential": final_essential,
                "confidence": cat.get("confidence", 0.5),
                "is_subscription": sub.get("is_subscription", False),
                "subscription_frequency": sub.get("frequency", "unknown"),
                "notes": sub.get("reasoning", ""),
            }

        # Tell the caller which merchants are newly categorized (to cache them)
        results["__new_categorizations__"] = {m: fresh[m] for m in fresh}
        return results

    def batch_categorize(self, merchants: List[str]) -> Dict[str, Dict]:
        """
        Categorize multiple merchants (dedup first). Kept for compatibility.
        For the full pipeline prefer analyze_merchants().
        """
        results = {}
        for merchant in list(set(merchants)):
            results[merchant] = self.categorize_transaction(merchant)
        return results

    def analyze_spending_pattern(self, transactions: List[Dict]) -> Dict:
        """
        Generate spending insights using LLM
        """

        total_spending = sum(t["amount"] for t in transactions)
        avg_transaction = total_spending / len(transactions) if transactions else 0

        categories = {}
        for t in transactions:
            cat = t.get("category", "Unknown")
            categories[cat] = categories.get(cat, 0) + t["amount"]

        category_summary = "\n".join(
            f"- {cat}: ${amount:.2f}"
            for cat, amount in sorted(categories.items(), key=lambda x: x[1], reverse=True)[:5]
        )

        prompt = f"""Analyze this spending pattern and provide brief, actionable insights:

Total Spending: ${total_spending:.2f}
Avg Transaction: ${avg_transaction:.2f}
Number of Transactions: {len(transactions)}

Top Categories:
{category_summary}

Provide 2-3 key insights and recommendations. Be concise.

IMPORTANT: Return ONLY valid JSON, no markdown, no extra text.

{{"insights": ["insight1", "insight2"], "recommendations": ["rec1", "rec2"]}}"""

        try:
            response = self.client.generate(
                model=self.model,
                prompt=prompt,
                stream=False,
            )
            result_text = response.get("response", "").strip()
            return _extract_json(result_text)

        except Exception as e:
            print(f"Error generating insights: {e}")
            return {
                "insights": ["Could not generate insights"],
                "recommendations": [],
            }
