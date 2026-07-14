"""
CSV Parser - Deterministic statement parsing with column auto-detection
"""

import pandas as pd
import re
from datetime import datetime
from typing import Tuple, List, Dict

class StatementParser:
    """Parse credit card statements from various banks"""
    
    def __init__(self):
        self.date_patterns = [
            'date', 'transaction date', 'posted date', 'posting date', 
            'trans date', 'post date'
        ]
        self.merchant_patterns = [
            'payee', 'description', 'merchant', 'name', 'memo',
            'detail', 'narration', 'transaction', 'desc',
            # 'reference' intentionally excluded — "Reference Number" columns
            # hold numeric IDs, not merchant names. The numeric guard in
            # detect_columns is a second line of defense.
        ]
        self.amount_patterns = [
            'amount', 'debit', 'credit', 'purchase', 'charge', 
            'spending', 'withdrawn'
        ]
    
    def detect_columns(self, df: pd.DataFrame) -> Tuple[str, str, str]:
        """
        Auto-detect date, merchant, amount columns
        Returns: (date_col, merchant_col, amount_col)
        """
        # Map lowercased/stripped names back to the real column names
        lower_to_original = {str(col).lower().strip(): col for col in df.columns}

        # Find matching columns (returns the ORIGINAL column name)
        date_col = self._find_column(lower_to_original, self.date_patterns)
        merchant_col = self._find_column(lower_to_original, self.merchant_patterns)
        amount_col = self._find_column(lower_to_original, self.amount_patterns)

        # Numeric guard: a merchant column should hold text (names), not numbers.
        # If the picked column is mostly numeric (e.g. a "Reference Number" that
        # slipped through), fall back to the most text-heavy remaining column.
        if merchant_col is not None and self._is_mostly_numeric(df[merchant_col]):
            merchant_col = self._best_text_column(df, exclude=[date_col, amount_col])

        if not all([date_col, merchant_col, amount_col]):
            raise ValueError(
                f"Could not auto-detect columns. Found: "
                f"date={date_col}, merchant={merchant_col}, amount={amount_col}. "
                f"Available columns: {list(df.columns)}"
            )

        return date_col, merchant_col, amount_col

    @staticmethod
    def _is_mostly_numeric(series: pd.Series, threshold: float = 0.8) -> bool:
        """True if >= threshold of non-null values parse as numbers."""
        vals = series.dropna().astype(str).str.replace(r'[$,\s]', '', regex=True)
        if len(vals) == 0:
            return False
        numeric = pd.to_numeric(vals, errors='coerce')
        return numeric.notna().mean() >= threshold

    def _best_text_column(self, df: pd.DataFrame, exclude: list) -> str:
        """
        Pick the most 'name-like' column: the non-numeric column with the
        longest average text length (merchant descriptions are usually longest).
        """
        exclude = set(c for c in exclude if c is not None)
        best_col, best_len = None, -1
        for col in df.columns:
            if col in exclude:
                continue
            if self._is_mostly_numeric(df[col]):
                continue
            avg_len = df[col].dropna().astype(str).str.len().mean() or 0
            if avg_len > best_len:
                best_col, best_len = col, avg_len
        return best_col

    def _find_column(self, lower_to_original: dict, patterns: List[str]) -> str:
        """
        Find first column whose lowercased name matches any pattern.
        Returns the ORIGINAL (non-lowercased) column name so row indexing works.
        """
        for pattern in patterns:
            for lower_name, original in lower_to_original.items():
                if pattern in lower_name:
                    return original
        return None
    
    def parse_statement(self, csv_path: str, card_name: str = None) -> pd.DataFrame:
        """
        Parse a CSV statement file
        
        Args:
            csv_path: Path to CSV file
            card_name: Optional card identifier (e.g., "Chase", "Amex")
        
        Returns:
            DataFrame with columns: date, merchant, amount, card
        """
        df = pd.read_csv(csv_path)

        # Auto-detect columns
        date_col, merchant_col, amount_col = self.detect_columns(df)

        # Determine the sign convention for this statement.
        # Most card CSVs use negative = charge (money out), positive = payment/
        # refund (money in). We detect which sign dominates and treat that as
        # spending, so payments and refunds don't get counted as expenses.
        amounts = pd.to_numeric(
            df[amount_col].astype(str).str.replace(r'[$,\s]', '', regex=True),
            errors='coerce',
        ).dropna()
        neg_count = (amounts < 0).sum()
        pos_count = (amounts > 0).sum()
        charges_are_negative = neg_count >= pos_count

        # Extract and clean
        transactions = []
        for _, row in df.iterrows():
            try:
                # Parse date
                date_str = str(row[date_col]).strip()
                date_obj = self._parse_date(date_str)

                # Extract merchant
                merchant = str(row[merchant_col]).strip()
                merchant = self._normalize_merchant(merchant)

                # Extract amount
                amount = float(str(row[amount_col]).replace('$', '').replace(',', ''))

                if amount == 0:
                    continue

                # Skip payments/refunds — only keep actual spending
                is_charge = (amount < 0) if charges_are_negative else (amount > 0)
                if not is_charge:
                    continue

                # Skip obvious payment rows by description as a backstop
                if any(kw in merchant.upper() for kw in ('PAYMENT', 'THANK YOU', 'AUTOPAY')):
                    continue

                transactions.append({
                    'date': date_obj,
                    'merchant': merchant,
                    'amount': abs(amount),  # Store as positive
                    'card': card_name or 'Unknown',
                })
            except Exception as e:
                print(f"Warning: Could not parse row: {e}")
                continue

        return pd.DataFrame(transactions)
    
    def _parse_date(self, date_str: str) -> datetime:
        """Parse various date formats"""
        formats = [
            '%m/%d/%Y', '%Y-%m-%d', '%d/%m/%Y', 
            '%m-%d-%Y', '%Y/%m/%d', '%d-%m-%Y'
        ]
        
        for fmt in formats:
            try:
                return pd.to_datetime(date_str, format=fmt)
            except:
                continue
        
        # Last resort: pandas auto-detect
        return pd.to_datetime(date_str)
    
    def _normalize_merchant(self, merchant: str) -> str:
        """Clean up merchant names"""
        # Collapse runs of whitespace (statement descriptions are often padded)
        merchant = re.sub(r'\s+', ' ', merchant).strip()

        # Remove common prefixes/suffixes
        merchant = re.sub(r'^(DEBIT|CREDIT|CHG|DEB|CRD)\s+', '', merchant, flags=re.IGNORECASE)
        merchant = re.sub(r'\s+(PURCHASE|PAYMENT|TRANSFER)$', '', merchant, flags=re.IGNORECASE)

        # Payment-processor prefixes (TST*=Toast, SQ*=Square, DD*=DoorDash,
        # PYPL/PAYPAL*, TServiceST*) mostly front restaurants/small merchants.
        # Strip the prefix so the model sees the real merchant name, not the
        # asterisk-junk that made it guess "Subscriptions".
        merchant = re.sub(
            r'^(TST\*|SQ ?\*|DD ?\*|PYPL ?\*|PAYPAL ?\*|SP ?\*|IC ?\*|GG ?\*)\s*',
            '', merchant, flags=re.IGNORECASE,
        )

        # Common normalizations
        normalizations = {
            r'AMAZON\.COM': 'Amazon',
            r'SPOTIFY': 'Spotify',
            r'NETFLIX': 'Netflix',
            r'ADOBE': 'Adobe',
            r'MICROSOFT': 'Microsoft',
            r'GOOGLE': 'Google',
            r'APPLE': 'Apple',
            r'AWS': 'AWS',
        }

        for pattern, replacement in normalizations.items():
            merchant = re.sub(pattern, replacement, merchant, flags=re.IGNORECASE)

        return merchant.title()
    
    def deduplicate_transactions(self, df_list: List[pd.DataFrame]) -> pd.DataFrame:
        """
        Combine multiple statements and detect duplicates
        Returns flagged potential duplicates
        """
        combined = pd.concat(df_list, ignore_index=True)
        
        # Sort by date
        combined = combined.sort_values('date').reset_index(drop=True)
        
        # Flag potential duplicates (same merchant, same amount within 3 days)
        duplicates = []
        for i in range(len(combined) - 1):
            for j in range(i + 1, min(i + 10, len(combined))):  # Check next 10
                row_i = combined.iloc[i]
                row_j = combined.iloc[j]
                
                date_diff = (row_j['date'] - row_i['date']).days
                if (row_i['merchant'] == row_j['merchant'] and 
                    abs(row_i['amount'] - row_j['amount']) < 1 and  # Within $1
                    date_diff <= 3):
                    duplicates.append({
                        'index_1': i, 'index_2': j, 'merchant': row_i['merchant'],
                        'amount': row_i['amount'], 'days_apart': date_diff
                    })
        
        combined['duplicate_flag'] = False
        for dup in duplicates:
            combined.loc[dup['index_1'], 'duplicate_flag'] = True
        
        return combined, duplicates
