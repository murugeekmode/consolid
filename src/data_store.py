"""
Data Store - SQLite operations for transactions
"""

import sqlite3
import pandas as pd
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Optional


class DataStore:
    """SQLite database for storing and querying transactions"""
    
    def __init__(self, db_path: str = "data/transactions.db"):
        """Initialize database"""
        self.db_path = db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    def _init_db(self):
        """Create tables if they don't exist"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Transactions table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                merchant TEXT NOT NULL,
                amount REAL NOT NULL,
                card TEXT,
                category TEXT,
                essential BOOLEAN,
                is_subscription BOOLEAN,
                subscription_frequency TEXT,
                confidence REAL,
                notes TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Duplicates table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS potential_duplicates (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                tx_id_1 INTEGER,
                tx_id_2 INTEGER,
                merchant TEXT,
                amount REAL,
                days_apart INTEGER,
                flagged_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        # Analysis metadata
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS analysis_metadata (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                analysis_date TEXT,
                total_transactions INTEGER,
                date_range_start TEXT,
                date_range_end TEXT,
                total_spending REAL,
                subscription_total REAL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Merchant category cache — a merchant's category doesn't change
        # between runs, so we store it once and skip the LLM on re-runs.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS merchant_categories (
                merchant TEXT PRIMARY KEY,
                category TEXT,
                essential BOOLEAN,
                confidence REAL,
                cached_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # User-defined rules (maintained via the UI). A keyword match on the
        # merchant name forces category and/or essential — applied over the LLM.
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS user_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                keyword TEXT NOT NULL,
                category TEXT,
                essential TEXT,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        conn.commit()
        conn.close()
    
    def insert_transactions(self, transactions: pd.DataFrame):
        """Insert transactions into database"""
        conn = sqlite3.connect(self.db_path)
        
        transactions.to_sql('transactions', conn, if_exists='append', index=False)
        
        conn.commit()
        conn.close()
    
    def update_transaction(self, transaction_id: int, updates: Dict):
        """Update transaction with categorization results"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        set_clause = ", ".join([f"{k} = ?" for k in updates.keys()])
        values = list(updates.values()) + [transaction_id]
        
        cursor.execute(
            f"UPDATE transactions SET {set_clause} WHERE id = ?",
            values
        )
        
        conn.commit()
        conn.close()
    
    def batch_update_categorization(self, categorizations: Dict[int, Dict]):
        """
        Update multiple transactions with LLM categorization
        
        Args:
            categorizations: {tx_id: {'category': ..., 'essential': ..., ...}}
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        for tx_id, data in categorizations.items():
            cursor.execute("""
                UPDATE transactions 
                SET category = ?, essential = ?, confidence = ?,
                    is_subscription = ?, subscription_frequency = ?, notes = ?
                WHERE id = ?
            """, (data.get('category'), data.get('essential'),
                  data.get('confidence', 0.5),
                  data.get('is_subscription', False),
                  data.get('subscription_frequency', 'unknown'),
                  data.get('notes', ''),
                  tx_id))
        
        conn.commit()
        conn.close()

    def get_cached_categories(self, merchants: List[str]) -> Dict[str, Dict]:
        """
        Return cached {merchant: {category, essential, confidence}} for any of
        the given merchants that we've categorized before. Missing merchants
        simply aren't in the returned dict.
        """
        if not merchants:
            return {}
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        placeholders = ",".join("?" for _ in merchants)
        cursor.execute(
            f"""SELECT merchant, category, essential, confidence
                FROM merchant_categories
                WHERE merchant IN ({placeholders})""",
            merchants,
        )
        rows = cursor.fetchall()
        conn.close()
        return {
            r[0]: {"category": r[1], "essential": bool(r[2]), "confidence": r[3]}
            for r in rows
        }

    def cache_categories(self, categorizations: Dict[str, Dict]):
        """Store {merchant: {category, essential, confidence}} for reuse on re-runs."""
        if not categorizations:
            return
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        for merchant, data in categorizations.items():
            cursor.execute(
                """INSERT INTO merchant_categories (merchant, category, essential, confidence)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(merchant) DO UPDATE SET
                       category=excluded.category,
                       essential=excluded.essential,
                       confidence=excluded.confidence,
                       cached_at=CURRENT_TIMESTAMP""",
                (merchant, data.get("category", "Other"),
                 data.get("essential", False), data.get("confidence", 0.5)),
            )
        conn.commit()
        conn.close()

    def clear_category_cache(self):
        """Wipe the merchant category cache (e.g. after improving the prompt)."""
        conn = sqlite3.connect(self.db_path)
        conn.execute("DELETE FROM merchant_categories")
        conn.commit()
        conn.close()

    # ---- User rules (UI-maintained overrides) ------------------------
    def get_user_rules(self) -> pd.DataFrame:
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("SELECT * FROM user_rules ORDER BY keyword", conn)
        conn.close()
        return df

    def add_user_rule(self, keyword: str, category: str = None, essential: str = None):
        """essential is stored as 'yes'/'no'/None (None = don't touch essential)."""
        conn = sqlite3.connect(self.db_path)
        conn.execute(
            "INSERT INTO user_rules (keyword, category, essential) VALUES (?, ?, ?)",
            (keyword.strip().lower(), category or None, essential or None),
        )
        conn.commit()
        conn.close()

    def delete_user_rule(self, rule_id: int):
        conn = sqlite3.connect(self.db_path)
        conn.execute("DELETE FROM user_rules WHERE id = ?", (rule_id,))
        conn.commit()
        conn.close()

    def apply_user_rules(self):
        """Apply all user rules to existing transactions in the DB. Keyword
        substring-matches the merchant name; sets category and/or essential."""
        rules = self.get_user_rules()
        if rules.empty:
            return 0
        conn = sqlite3.connect(self.db_path)
        cur = conn.cursor()
        updated = 0
        for _, r in rules.iterrows():
            kw = f"%{r['keyword']}%"
            sets, params = [], []
            if r['category']:
                sets.append("category = ?"); params.append(r['category'])
            if r['essential'] in ('yes', 'no'):
                sets.append("essential = ?"); params.append(1 if r['essential'] == 'yes' else 0)
            if not sets:
                continue
            params.append(kw)
            cur.execute(
                f"UPDATE transactions SET {', '.join(sets)} "
                f"WHERE LOWER(merchant) LIKE ?", params,
            )
            updated += cur.rowcount
        conn.commit()
        conn.close()
        return updated

    def get_all_transactions(self) -> pd.DataFrame:
        """Get all transactions as DataFrame"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("SELECT * FROM transactions", conn)
        conn.close()
        
        if not df.empty:
            df['date'] = pd.to_datetime(df['date'])
        
        return df
    
    def get_uncategorized(self) -> pd.DataFrame:
        """Get transactions that haven't been categorized"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            "SELECT * FROM transactions WHERE category IS NULL ORDER BY date DESC",
            conn
        )
        conn.close()
        
        if not df.empty:
            df['date'] = pd.to_datetime(df['date'])
        
        return df
    
    def get_subscriptions(self) -> pd.DataFrame:
        """Get detected subscriptions"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            "SELECT * FROM transactions WHERE is_subscription = 1 ORDER BY merchant",
            conn
        )
        conn.close()
        
        return df

    def get_subscription_summary(self) -> pd.DataFrame:
        """
        One row per subscription merchant with cost + frequency.
        This is what the Subscriptions page shows the user.
        """
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("""
            SELECT
                merchant,
                COUNT(*)              AS times_charged,
                AVG(amount)           AS avg_charge,
                SUM(amount)           AS total_paid,
                MAX(essential)        AS essential,
                MAX(subscription_frequency) AS frequency,
                MAX(notes)            AS reason,
                MIN(date)             AS first_seen,
                MAX(date)             AS last_seen
            FROM transactions
            WHERE is_subscription = 1
            GROUP BY merchant
            ORDER BY total_paid DESC
        """, conn)
        conn.close()

        return df

    def get_subscription_card_coverage(self) -> Dict:
        """
        Prove the multi-card value: how many subscriptions each card would have
        surfaced ALONE vs. all cards together. Returns per-card counts and the
        'missed if you'd only looked at one card' figure.
        """
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("""
            SELECT DISTINCT merchant, card
            FROM transactions
            WHERE is_subscription = 1
        """, conn)
        conn.close()

        if df.empty:
            return {"total": 0, "per_card": {}, "max_single_card": 0, "missed_by_best_single": 0}

        total = df['merchant'].nunique()
        per_card = df.groupby('card')['merchant'].nunique().to_dict()
        max_single = max(per_card.values()) if per_card else 0
        return {
            "total": total,
            "per_card": per_card,
            "max_single_card": max_single,
            "missed_by_best_single": total - max_single,
        }

    def get_by_category(self, category: str) -> pd.DataFrame:
        """Get transactions by category"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query(
            "SELECT * FROM transactions WHERE category = ? ORDER BY date DESC",
            (category,),
            conn
        )
        conn.close()
        
        return df
    
    def get_monthly_summary(self) -> pd.DataFrame:
        """Get monthly spending summary"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("""
            SELECT 
                strftime('%Y-%m', date) as month,
                category,
                COUNT(*) as transaction_count,
                SUM(amount) as total_amount,
                AVG(amount) as avg_amount
            FROM transactions
            GROUP BY month, category
            ORDER BY month DESC
        """, conn)
        conn.close()
        
        return df
    
    def get_monthly_total(self) -> pd.DataFrame:
        """Get total spending by month"""
        conn = sqlite3.connect(self.db_path)
        df = pd.read_sql_query("""
            SELECT 
                strftime('%Y-%m', date) as month,
                COUNT(*) as transaction_count,
                SUM(amount) as total_spending,
                AVG(amount) as avg_transaction
            FROM transactions
            GROUP BY month
            ORDER BY month DESC
        """, conn)
        conn.close()
        
        return df
    
    def get_statistics(self) -> Dict:
        """Get overall statistics"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM transactions")
        total_transactions = cursor.fetchone()[0]
        
        cursor.execute("SELECT SUM(amount) FROM transactions")
        total_spending = cursor.fetchone()[0] or 0
        
        # Count DISTINCT subscription merchants, not rows.
        # (Netflix billed 6x is ONE subscription, not 6.)
        cursor.execute(
            "SELECT COUNT(DISTINCT merchant) FROM transactions WHERE is_subscription = 1"
        )
        total_subscriptions = cursor.fetchone()[0]

        # Estimated MONTHLY subscription cost = sum of each subscription's
        # average charge (one representative monthly amount per merchant),
        # NOT the sum of every charge across all months.
        cursor.execute("""
            SELECT COALESCE(SUM(avg_charge), 0) FROM (
                SELECT merchant, AVG(amount) AS avg_charge
                FROM transactions
                WHERE is_subscription = 1
                GROUP BY merchant
            )
        """)
        subscription_spending = cursor.fetchone()[0] or 0

        cursor.execute("""
            SELECT COALESCE(SUM(avg_charge), 0) FROM (
                SELECT merchant, AVG(amount) AS avg_charge
                FROM transactions
                WHERE is_subscription = 1 AND essential = 1
                GROUP BY merchant
            )
        """)
        essential_spending = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT MIN(date), MAX(date) FROM transactions")
        date_range = cursor.fetchone()
        
        conn.close()
        
        return {
            'total_transactions': total_transactions,
            'total_spending': float(total_spending),
            'avg_transaction': float(total_spending / total_transactions) if total_transactions > 0 else 0,
            'total_subscriptions': total_subscriptions,
            'subscription_spending': float(subscription_spending),
            'essential_subscription_spending': float(essential_spending),
            'date_range': {
                'start': date_range[0],
                'end': date_range[1]
            }
        }
    
    def clear_all(self):
        """Clear all data (for testing)"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute("DELETE FROM transactions")
        cursor.execute("DELETE FROM potential_duplicates")
        cursor.execute("DELETE FROM analysis_metadata")
        # NOTE: merchant_categories cache is intentionally preserved so that
        # clearing data + re-uploading the same statements skips re-categorizing
        # known merchants. Use "Clear Category Cache" to wipe it explicitly.
        
        conn.commit()
        conn.close()
