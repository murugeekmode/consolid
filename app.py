"""
Consolid - Private Multi-Card Spending & Subscription Analyzer
Streamlit MVP
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import json

# Import custom modules
from src.csv_parser import StatementParser
from src.llm_processor import LLMProcessor
from src.data_store import DataStore

# Page config
import os

_ICON = os.path.join(os.path.dirname(__file__), "assets", "icon.png")
st.set_page_config(
    page_title="Consolid",
    page_icon=_ICON if os.path.exists(_ICON) else "💰",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Trim Streamlit's large default top padding so the header sits higher
st.markdown(
    """
    <style>
      .block-container { padding-top: 2rem !important; }
      [data-testid="stSidebar"] .block-container { padding-top: 1.5rem !important; }
    </style>
    """,
    unsafe_allow_html=True,
)

# Available Ollama models to choose from
AVAILABLE_MODELS = ["llama3.1:8b", "gpt-oss:20b"]

# Initialize session state
if 'db' not in st.session_state:
    st.session_state.db = DataStore()

if 'parser' not in st.session_state:
    st.session_state.parser = StatementParser()

if 'processing' not in st.session_state:
    st.session_state.processing = False

# Sidebar
with st.sidebar:
    if os.path.exists(_ICON):
        st.image(_ICON, width=64)
    st.title("Consolid")
    st.caption("v1.1 · local build")
    st.markdown("---")

    # Model selector — switch LLMs without touching code
    model_choice = st.selectbox(
        "🤖 LLM Model",
        AVAILABLE_MODELS,
        index=0,
        help="Pick any model you've pulled in Ollama (ollama pull <model>).",
    )

    # (Re)initialize the processor if the model changed
    if (
        'llm' not in st.session_state
        or st.session_state.get('current_model') != model_choice
    ):
        st.session_state.llm = LLMProcessor(model=model_choice)
        st.session_state.current_model = model_choice

    st.markdown("---")

    PAGES = ["📤 Upload & Analyze", "📊 Dashboard", "🛠 Rules & Accuracy"]

    # State-driven navigation so code can auto-switch pages (after analysis,
    # after applying rules). We store the *current* page under '_page' (not the
    # widget key) to avoid Streamlit's "can't set widget value after
    # instantiation" error. Default landing = Upload & Analyze.
    if '_page' not in st.session_state:
        st.session_state['_page'] = "📤 Upload & Analyze"

    # Honor a redirect requested on the previous run.
    if st.session_state.get('_goto'):
        st.session_state['_page'] = st.session_state.pop('_goto')

    page = st.radio(
        "Navigation",
        PAGES,
        index=PAGES.index(st.session_state['_page']),
    )
    # Keep '_page' in sync with manual radio clicks
    st.session_state['_page'] = page

    st.markdown("---")
    st.markdown(
        """
        **Privacy First:**
        - All processing is local
        - No data sent to cloud
        - Zero tracking

        **Supports:**
        - 6-12 months statements
        - Multiple credit cards
        - CSV format
        """
    )

# Main content

# =====================================================================
# TAB 1 — DASHBOARD (landing): the whole story on one page
#   multi-card header → non-essential savings hero → cancel candidates
#   → spending by category → monthly trend → top merchants
# =====================================================================
if page == "📊 Dashboard":
    db = st.session_state.db

    # Show a one-time confirmation after applying rules elsewhere
    if st.session_state.get('_flash'):
        st.success(st.session_state.pop('_flash'))

    df = db.get_all_transactions()

    if df.empty:
        st.title("💰 Spending Dashboard")
        st.info("📥 No data yet. Head to **Upload & Analyze** to get started.")
        st.stop()

    stats = db.get_statistics()
    subs = db.get_subscription_summary()

    # ---- Multi-card narrative header ----------------------------------
    n_cards = df['card'].nunique()
    card_names = ", ".join(sorted(df['card'].dropna().unique()))
    hdr, btn = st.columns([4, 1])
    with hdr:
        st.title("💰 Your Complete Spending Picture")
    with btn:
        st.write("")
        if st.button("🛠 Adjust categories", use_container_width=True,
                     help="Fix any miscategorizations with custom rules"):
            st.session_state['_goto'] = "🛠 Rules & Accuracy"
            st.rerun()
    st.markdown(
        f"**{stats['total_transactions']} transactions** across "
        f"**{n_cards} card{'s' if n_cards != 1 else ''}** ({card_names}), "
        f"analyzed together, entirely on your machine — so nothing slips "
        f"through the cracks between cards."
    )

    # ---- Non-essential subscriptions HERO -----------------------------
    if not subs.empty:
        non_ess = subs[subs['essential'] == 0]
        ne_monthly = non_ess['avg_charge'].sum()
        ne_count = len(non_ess)
        ne_annual = ne_monthly * 12

        st.markdown("---")
        hero1, hero2 = st.columns([2, 3])
        with hero1:
            st.markdown("### 🎯 Revisit Subscriptions")
            st.metric(
                "Non-Essential Subscriptions",
                f"${ne_monthly:,.2f}/mo",
                f"{ne_count} subscription{'s' if ne_count != 1 else ''} · "
                f"~${ne_annual:,.0f}/yr",
                delta_color="inverse",
            )
            st.caption(
                "What you could stop paying for. Review before cancelling."
            )
        with hero2:
            if not non_ess.empty:
                ne_display = non_ess.copy()
                ne_display['Monthly'] = ne_display['avg_charge'].map(lambda x: f"${x:,.2f}")
                ne_display = ne_display.rename(columns={
                    'merchant': 'Merchant', 'frequency': 'Frequency',
                    'times_charged': 'Times',
                })
                st.dataframe(
                    ne_display[['Merchant', 'Monthly', 'Frequency', 'Times']],
                    use_container_width=True, hide_index=True,
                )
            else:
                st.success("No non-essential subscriptions found — nothing to cut.")

    # ---- Top-line metrics --------------------------------------------
    st.markdown("---")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Total Spending", f"${stats['total_spending']:,.2f}")
    m2.metric("Avg Transaction", f"${stats['avg_transaction']:.2f}")
    m3.metric(
        "Subscriptions",
        stats['total_subscriptions'],
        f"${stats['subscription_spending']:,.2f}/mo total",
    )
    if not subs.empty:
        ess_monthly = subs[subs['essential'] == 1]['avg_charge'].sum()
        m4.metric("Essential Subs", f"${ess_monthly:,.2f}/mo")
    else:
        m4.metric("Essential Subs", "$0.00/mo")

    # ---- USP proof: the full picture only exists when cards combine ---
    n_cards_all = df['card'].nunique()
    if n_cards_all > 1:
        card_spend = df.groupby('card')['amount'].sum().sort_values(ascending=False)
        biggest_card = card_spend.index[0]
        biggest_share = card_spend.iloc[0] / stats['total_spending'] * 100
        hidden_share = 100 - biggest_share

        st.markdown("---")
        st.markdown("### 🔗 Why looking at all cards together matters")
        cov1, cov2 = st.columns([1, 2])
        with cov1:
            st.metric(
                f"Spending hidden if you only checked '{biggest_card}'",
                f"{hidden_share:.0f}%",
                f"${stats['total_spending'] - card_spend.iloc[0]:,.0f} on other card(s)",
                delta_color="off",
            )
        with cov2:
            per_card_str = " · ".join(
                f"**{card}**: ${amt:,.0f}" for card, amt in card_spend.items()
            )
            # How many spending categories appear on more than one card?
            cats_per_card = df.groupby('category')['card'].nunique()
            split_cats = int((cats_per_card > 1).sum())
            st.markdown(
                f"Your biggest card (**{biggest_card}**) shows only "
                f"**{biggest_share:.0f}%** of your ${stats['total_spending']:,.0f} "
                f"total. Per card: {per_card_str}. "
                f"**{split_cats} spending categories** are split across cards — "
                f"so no single statement shows your real totals for groceries, "
                f"dining, travel, and the rest. Only together do you see the "
                f"complete picture."
            )

    # ---- Spending intelligence ---------------------------------------
    st.markdown("---")
    st.markdown("### 📊 Spending Intelligence")

    # Recurring (subscriptions + bills) vs discretionary
    total_spend = stats['total_spending']
    recurring_monthly = subs['avg_charge'].sum() if not subs.empty else 0
    # Subscriptions total over the whole period (not just monthly)
    sub_total_period = df[df['is_subscription'] == 1]['amount'].sum()
    discretionary_total = total_spend - sub_total_period
    rec_pct = (sub_total_period / total_spend * 100) if total_spend else 0

    si1, si2, si3 = st.columns(3)
    with si1:
        annual_sub = recurring_monthly * 12
        st.metric(
            "Annual Subscription Cost",
            f"${annual_sub:,.0f}/yr",
            f"${recurring_monthly:,.2f}/mo · {rec_pct:.0f}% of spend",
            delta_color="off",
        )
    with si2:
        st.metric(
            "Committed vs Discretionary",
            f"{rec_pct:.0f}% committed",
            f"${discretionary_total:,.0f} discretionary",
            delta_color="off",
        )
    with si3:
        # Projected next-month recurring = sum of monthly-equiv subscription cost
        if not subs.empty:
            monthly_equiv = 0
            for _, s in subs.iterrows():
                f = str(s['frequency'])
                a = s['avg_charge']
                monthly_equiv += (
                    a if f == 'monthly' else
                    a / 3 if f == 'quarterly' else
                    a / 6 if f == 'semi-annual' else
                    a / 12 if f == 'annual' else a
                )
            st.metric(
                "Projected Recurring Next Month",
                f"${monthly_equiv:,.2f}",
                "based on detected subscriptions",
                delta_color="off",
            )
        else:
            st.metric("Projected Recurring Next Month", "$0.00")

    # Monthly average by category
    st.markdown("#### Monthly average by category")
    n_months = max(df['date'].dt.to_period('M').nunique(), 1)
    cat_monthly = (
        df.groupby('category')['amount'].sum().sort_values(ascending=False) / n_months
    )
    cat_tbl = cat_monthly.reset_index()
    cat_tbl.columns = ['Category', 'Avg per Month']
    cat_tbl['% of Spend'] = (
        df.groupby('category')['amount'].sum()
        .reindex(cat_tbl['Category']).values / total_spend * 100
    )
    cat_tbl['Avg per Month'] = cat_tbl['Avg per Month'].map(lambda x: f"${x:,.2f}")
    cat_tbl['% of Spend'] = cat_tbl['% of Spend'].map(lambda x: f"{x:.1f}%")
    st.dataframe(cat_tbl, use_container_width=True, hide_index=True)

    # ---- Spending by category + subscription split -------------------
    st.markdown("---")
    c1, c2 = st.columns(2)
    with c1:
        st.subheader("Spending by Category")
        category_spend = df.groupby('category')['amount'].sum().sort_values(ascending=False)
        fig = px.pie(values=category_spend.values, names=category_spend.index, hole=0.3)
        st.plotly_chart(fig, use_container_width=True)
    with c2:
        st.subheader("Subscriptions: Essential vs Non-Essential")
        if not subs.empty:
            ess_n = int((subs['essential'] == 1).sum())
            ne_n = int((subs['essential'] == 0).sum())
            fig = px.pie(
                values=[ess_n, ne_n], names=['Essential', 'Non-Essential'],
                color_discrete_sequence=['#2ecc71', '#e74c3c'],
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No subscriptions detected yet.")

    # ---- Monthly trend with average overlay + MoM callout ------------
    st.subheader("Monthly Spending Trend")
    monthly = db.get_monthly_total()
    if not monthly.empty:
        monthly['month'] = pd.to_datetime(monthly['month'])
        monthly = monthly.sort_values('month')
        avg_month = monthly['total_spending'].mean()

        # Month-over-month change callout (last vs previous month)
        if len(monthly) >= 2:
            last = monthly['total_spending'].iloc[-1]
            prev = monthly['total_spending'].iloc[-2]
            if prev:
                mom = (last - prev) / prev * 100
                arrow = "🔺" if mom > 0 else "🔻"
                st.caption(
                    f"{arrow} Latest month (${last:,.0f}) was **{abs(mom):.0f}% "
                    f"{'higher' if mom > 0 else 'lower'}** than the month before "
                    f"(${prev:,.0f}). Your average month is **${avg_month:,.0f}**."
                )

        fig = px.line(monthly, x='month', y='total_spending', markers=True)
        # Average-month overlay line
        fig.add_hline(
            y=avg_month, line_dash="dash", line_color="gray",
            annotation_text=f"avg ${avg_month:,.0f}", annotation_position="top left",
        )
        fig.update_xaxes(title="Month")
        fig.update_yaxes(title="Total Spending ($)")
        st.plotly_chart(fig, use_container_width=True)

    # ---- Weekday vs weekend + Top merchants --------------------------
    w1, w2 = st.columns(2)
    with w1:
        st.subheader("Weekday vs Weekend")
        df['_dow'] = df['date'].dt.dayofweek  # 0=Mon..6=Sun
        weekend = df[df['_dow'] >= 5]['amount'].sum()
        weekday = df[df['_dow'] < 5]['amount'].sum()
        fig = px.pie(
            values=[weekday, weekend], names=['Weekday', 'Weekend'],
            hole=0.3, color_discrete_sequence=['#4C72B0', '#DD8452'],
        )
        st.plotly_chart(fig, use_container_width=True)
    with w2:
        st.subheader("Top Merchants")
        top_merchants = df.groupby('merchant')['amount'].sum().sort_values(ascending=False).head(10)
        fig = px.bar(
            x=top_merchants.values, y=top_merchants.index, orientation='h',
            labels={'x': 'Total Spending ($)', 'y': 'Merchant'},
        )
        fig.update_yaxes(autorange="reversed")
        st.plotly_chart(fig, use_container_width=True)

    # ---- Largest transactions ----------------------------------------
    st.subheader("Largest Single Transactions")
    biggest = df.nlargest(10, 'amount')[['date', 'merchant', 'amount', 'category', 'card']].copy()
    biggest['date'] = biggest['date'].dt.strftime('%Y-%m-%d')
    biggest['amount'] = biggest['amount'].map(lambda x: f"${x:,.2f}")
    biggest.columns = ['Date', 'Merchant', 'Amount', 'Category', 'Card']
    st.dataframe(biggest, use_container_width=True, hide_index=True)

    # ---- Category drill-down to merchants ----------------------------
    st.subheader("Explore a Category")
    cats = sorted(df['category'].dropna().unique())
    if cats:
        pick = st.selectbox("Pick a category to see its merchants", cats)
        sub_df = df[df['category'] == pick]
        by_merch = (
            sub_df.groupby('merchant')['amount']
            .agg(['sum', 'count']).sort_values('sum', ascending=False).reset_index()
        )
        by_merch.columns = ['Merchant', 'Total', 'Transactions']
        by_merch['Total'] = by_merch['Total'].map(lambda x: f"${x:,.2f}")
        st.caption(
            f"**{pick}**: ${sub_df['amount'].sum():,.2f} across "
            f"{len(sub_df)} transactions, {sub_df['merchant'].nunique()} merchants"
        )
        st.dataframe(by_merch, use_container_width=True, hide_index=True)

    # ---- Essential subs + full list (tucked at the bottom) -----------
    if not subs.empty:
        with st.expander("🔁 See all subscriptions (essential + full detail)"):
            display = subs.copy()
            display['Essential'] = display['essential'].map({1: '✅ Essential', 0: '❌ Non-Essential'})
            display['Avg Charge'] = display['avg_charge'].map(lambda x: f"${x:,.2f}")
            display['Total Paid'] = display['total_paid'].map(lambda x: f"${x:,.2f}")
            display = display.rename(columns={
                'merchant': 'Merchant', 'times_charged': 'Times Charged',
                'frequency': 'Frequency', 'last_seen': 'Last Seen',
            })
            st.dataframe(
                display[['Merchant', 'Essential', 'Avg Charge', 'Frequency',
                         'Times Charged', 'Total Paid', 'Last Seen']],
                use_container_width=True, hide_index=True,
            )
            csv = subs.to_csv(index=False)
            st.download_button(
                "📥 Download subscription list (CSV)", data=csv,
                file_name=f"subscriptions_{datetime.now().strftime('%Y%m%d')}.csv",
                mime="text/csv",
            )

# =====================================================================
# TAB 2 — UPLOAD & ANALYZE (setup): upload + analyze + manage data
# =====================================================================
elif page == "📤 Upload & Analyze":
    db = st.session_state.db
    st.title("📤 Upload & Analyze")
    st.caption(
        "Upload statements from all your cards, then run the analysis. "
        "Everything stays local."
    )

    # ---- STEP 1: Upload ----------------------------------------------
    st.header("1 · Upload statements")
    st.markdown(
        "Upload 6–12 months from each card (CSV). Select multiple monthly "
        "files at once if that's how they come."
    )
    st.info(
        "📅 **Important:** make sure every card covers the **same date range** "
        "(e.g. all cards Jan–Jun). Consolid combines them into one picture, so "
        "mismatched periods will skew your category totals. We'll flag it if the "
        "ranges don't line up."
    )
    with st.expander("How to export your statement"):
        st.markdown(
            """
    - **Chase:** Sign in → Download Transactions → date range → CSV
    - **Amex:** Account → Download Account History → CSV
    - **Capital One:** Statements → Download Transactions → CSV
    - **Discover:** Download → Download Transactions → CSV
    """
        )

    st.markdown("Add up to **4 cards**. Leave the extra slots empty if you have fewer.")

    # Build up to 4 card slots dynamically (2x2 grid)
    card_inputs = []  # list of (name, files)
    defaults = ["Card A", "Card B", "Card C", "Card D"]
    row1 = st.columns(2)
    row2 = st.columns(2)
    slots = [row1[0], row1[1], row2[0], row2[1]]
    for i, slot in enumerate(slots):
        with slot:
            name = st.text_input(
                f"Card {i+1} Name", value=defaults[i], key=f"card{i+1}_name"
            )
            files = st.file_uploader(
                f"Card {i+1} Statement(s) (CSV)", type=['csv'],
                key=f"card{i+1}", accept_multiple_files=True,
                help="Select multiple monthly files at once if needed."
                     if i == 0 else "Optional — leave empty if unused.",
            )
            card_inputs.append((name, files))

    if st.button("📊 Parse & Import Statements", type="primary"):
        if not any(files for _, files in card_inputs):
            st.error("Please upload at least one statement")
            st.stop()
        try:
            with st.spinner("Parsing statements..."):
                parser = st.session_state.parser
                dfs_to_combine = []
                parse_errors = []
                for card_name, files in card_inputs:
                    for f in (files or []):
                        try:
                            d = parser.parse_statement(f, card_name=card_name)
                            dfs_to_combine.append(d)
                            st.caption(f"✓ {f.name} → {len(d)} transactions ({card_name})")
                        except Exception as fe:
                            parse_errors.append(f"{f.name}: {fe}")

                if parse_errors:
                    st.warning(
                        "Some files couldn't be parsed:\n\n"
                        + "\n".join(f"- {e}" for e in parse_errors)
                    )
                if not dfs_to_combine:
                    st.error("No files parsed successfully.")
                    st.stop()

                combined, duplicates = parser.deduplicate_transactions(dfs_to_combine)
                st.success(
                    f"✅ Parsed {len(combined)} transactions from "
                    f"{len(dfs_to_combine)} file(s)"
                )

                # ---- Duration alignment check across cards ----------------
                # Cross-card totals only make sense if the cards cover the same
                # period. Warn strongly (but allow) if ranges are >~2 weeks off.
                if combined['card'].nunique() > 1:
                    spans = combined.groupby('card')['date'].agg(['min', 'max'])
                    starts = spans['min']
                    ends = spans['max']
                    start_gap = (starts.max() - starts.min()).days
                    end_gap = (ends.max() - ends.min()).days
                    if start_gap > 14 or end_gap > 14:
                        span_lines = "\n".join(
                            f"- **{card}**: {row['min'].date()} → {row['max'].date()}"
                            for card, row in spans.iterrows()
                        )
                        st.warning(
                            "⚠️ **Your cards cover different time periods.**\n\n"
                            f"{span_lines}\n\n"
                            f"The start dates differ by {start_gap} days and the "
                            f"end dates by {end_gap} days. Cross-card totals "
                            "(spending by category, monthly trends) assume the "
                            "cards cover the **same** span — mismatched periods "
                            "will skew those numbers. For accurate results, "
                            "re-export each card for the same date range. "
                            "You can still proceed, but read the totals with this "
                            "in mind."
                        )

                if duplicates:
                    st.warning(f"⚠️ {len(duplicates)} potential duplicates")
                    st.dataframe(pd.DataFrame(duplicates))

                st.subheader("Preview")
                st.dataframe(combined.head(20))
                to_save = combined.drop(columns=['duplicate_flag'], errors='ignore')
                db.insert_transactions(to_save)
                st.success(f"💾 Saved {len(combined)} transactions. Now run the analysis below ⬇️")
        except Exception as e:
            st.error(f"Error parsing statements: {e}")

    # ---- STEP 2: Analyze ---------------------------------------------
    st.markdown("---")
    st.header("2 · Analyze")
    st.info(
        "🧠 **What the local model does:** it's used for one job only — reading "
        "messy merchant names and assigning a spending **category** "
        "(e.g. \"BP#9306 CANNON CRO\" → Gas). Everything else — subscription "
        "detection, all the analytics, the cross-card consolidation — is "
        "deterministic math, no AI. The model never sees dollar amounts or "
        "anything beyond merchant names, and nothing leaves your machine."
    )
    df = db.get_all_transactions()

    if df.empty:
        st.info("Upload statements above first.")
    else:
        uncategorized = db.get_uncategorized()
        st.caption(f"Model: **{st.session_state.current_model}**")

        if len(uncategorized) == 0:
            st.success("✅ All transactions analyzed. See the **Dashboard** tab.")
        else:
            st.info(f"{len(uncategorized)} transactions ready to analyze.")

            if st.button("🤖 Analyze with AI", type="primary"):
                llm = st.session_state.llm

                merchant_histories = {}
                for _, row in uncategorized.iterrows():
                    merchant_histories.setdefault(row['merchant'], []).append(
                        {'date': str(row['date']), 'amount': row['amount']}
                    )
                n_unique = len(merchant_histories)
                n_rows = len(uncategorized)
                cache = db.get_cached_categories(list(merchant_histories.keys()))
                n_cached = len(cache)
                n_new = n_unique - n_cached
                st.caption(
                    f"**{n_unique} unique merchants** across {n_rows} "
                    f"transactions — {n_cached} cached, {n_new} need the model."
                )

                progress_bar = st.progress(0)
                status_text = st.empty()

                def on_progress(done, total, label):
                    status_text.text(f"[{done}/{total}] {label}")
                    progress_bar.progress(min(done / total, 1.0) if total else 1.0)

                merchant_results = llm.analyze_merchants(
                    merchant_histories, progress_callback=on_progress,
                    category_cache=cache,
                )
                new_cats = merchant_results.pop("__new_categorizations__", {})
                if new_cats:
                    db.cache_categories(new_cats)

                status_text.text("Saving results...")
                categorizations = {}
                for _, row in uncategorized.iterrows():
                    res = merchant_results.get(row['merchant'])
                    if res:
                        categorizations[row['id']] = res
                db.batch_update_categorization(categorizations)

                # Apply any user rules the person has set, then jump to Dashboard
                db.apply_user_rules()

                st.success(
                    f"✅ Analyzed {n_unique} merchants "
                    f"({n_new} via model, {n_cached} cached). Opening your dashboard…"
                )
                st.balloons()
                st.session_state['_goto'] = "📊 Dashboard"
                st.rerun()

    # ---- Manage data (tucked at the bottom) --------------------------
    st.markdown("---")
    with st.expander("⚙️ Manage data"):
        b1, b2, b3 = st.columns(3)
        with b1:
            if st.button("🗑️ Clear All Data", type="secondary"):
                db.clear_all()
                st.success("Cleared!")
                st.rerun()
        with b2:
            if st.button("♻️ Clear Category Cache",
                         help="Forces the model to re-categorize every merchant next Analyze."):
                db.clear_category_cache()
                st.success("Category cache cleared.")
        with b3:
            df_all = db.get_all_transactions()
            if not df_all.empty:
                st.download_button(
                    "📥 Export All (CSV)", data=df_all.to_csv(index=False),
                    file_name=f"transactions_{datetime.now().strftime('%Y%m%d')}.csv",
                    mime="text/csv",
                )

# =====================================================================
# TAB 3 — RULES & ACCURACY: custom rules editor + testing harness
# =====================================================================
elif page == "🛠 Rules & Accuracy":
    db = st.session_state.db
    st.title("🛠 Rules & Accuracy")
    st.caption(
        "Fine-tune categorization with your own rules, and measure accuracy "
        "as you iterate toward a clean result."
    )

    tab_rules, tab_test = st.tabs(["📏 Custom Rules", "🎯 Accuracy Harness"])

    # ---- Custom rules editor -----------------------------------------
    with tab_rules:
        st.markdown(
            "Add a rule: when a merchant name contains **keyword**, force its "
            "category and/or essential flag. Rules are applied over the model's "
            "guess, so they always win. Great for fixing recurring mistakes."
        )
        CATS = ["(leave as-is)", "Groceries", "Dining", "Shopping", "Gas",
                "Travel", "Transportation", "Utilities", "Healthcare",
                "Personal Care", "Entertainment", "Subscriptions", "Other"]
        ESS = ["(leave as-is)", "yes", "no"]

        with st.form("add_rule", clear_on_submit=True):
            c1, c2, c3 = st.columns([2, 2, 1])
            kw = c1.text_input("Keyword in merchant name", placeholder="e.g. snapfitness")
            cat = c2.selectbox("Set category to", CATS)
            ess = c3.selectbox("Essential?", ESS)
            submitted = st.form_submit_button("➕ Add rule & apply", type="primary")
            if submitted:
                if kw.strip():
                    db.add_user_rule(
                        kw,
                        None if cat == "(leave as-is)" else cat,
                        None if ess == "(leave as-is)" else ess,
                    )
                    n = db.apply_user_rules()
                    if n == 0:
                        st.warning(
                            f"⚠️ Rule saved, but it matched **0 transactions**. "
                            f"No merchant name contains '{kw.strip()}'. "
                            f"Check the spelling against the exact merchant name "
                            f"(see the Accuracy Harness table)."
                        )
                    else:
                        st.session_state['_flash'] = (
                            f"✅ Rule '{kw.strip()}' applied to {n} transactions."
                        )
                        st.session_state['_goto'] = "📊 Dashboard"
                        st.rerun()
                else:
                    st.error("Enter a keyword.")

        rules = db.get_user_rules()
        if not rules.empty:
            st.subheader("Your rules")
            for _, r in rules.iterrows():
                cols = st.columns([3, 2, 2, 1])
                cols[0].write(f"**{r['keyword']}**")
                cols[1].write(f"→ {r['category'] or '—'}")
                cols[2].write(f"essential: {r['essential'] or '—'}")
                if cols[3].button("🗑", key=f"del_{r['id']}"):
                    db.delete_user_rule(int(r['id']))
                    st.rerun()
            if st.button("✅ Re-apply all rules & view Dashboard", type="primary"):
                n = db.apply_user_rules()
                st.session_state['_flash'] = f"Rules applied to {n} transactions."
                st.session_state['_goto'] = "📊 Dashboard"
                st.rerun()
        else:
            st.info("No custom rules yet.")

    # ---- Accuracy harness --------------------------------------------
    with tab_test:
        df = db.get_all_transactions()
        if df.empty:
            st.info("Analyze some data first, then measure accuracy here.")
        else:
            st.markdown(
                "Review categorizations by merchant, mark the wrong ones, and "
                "track your accuracy. Marking a merchant wrong lets you turn it "
                "straight into a rule."
            )

            # One row per unique merchant (that's what gets categorized)
            per_merch = (
                df.groupby('merchant')
                .agg(category=('category', 'first'),
                     essential=('essential', 'first'),
                     txns=('amount', 'count'),
                     spend=('amount', 'sum'))
                .reset_index()
                .sort_values('spend', ascending=False)
            )
            total_merchants = len(per_merch)

            st.metric("Unique merchants categorized", total_merchants)

            # Filter to spot-check
            cat_filter = st.multiselect(
                "Filter by category to review",
                sorted(per_merch['category'].dropna().unique()),
            )
            view = per_merch[per_merch['category'].isin(cat_filter)] if cat_filter else per_merch

            st.caption(f"Showing {len(view)} merchants. Scan for miscategorizations.")
            show = view.copy()
            show['essential'] = show['essential'].map({1: '✅', 0: '❌'})
            show['spend'] = show['spend'].map(lambda x: f"${x:,.0f}")
            show = show.rename(columns={
                'merchant': 'Merchant', 'category': 'Category',
                'essential': 'Ess', 'txns': 'Txns', 'spend': 'Spend',
            })
            st.dataframe(
                show[['Merchant', 'Category', 'Ess', 'Txns', 'Spend']],
                use_container_width=True, hide_index=True, height=400,
            )

            st.markdown("---")
            st.subheader("Quick accuracy estimate")
            st.caption(
                "Eyeball the table above, count how many look wrong, and enter it "
                "to get an accuracy read against your 99% goal."
            )
            wrong = st.number_input(
                "How many merchants look miscategorized?",
                min_value=0, max_value=total_merchants, value=0, step=1,
            )
            if total_merchants:
                acc = (total_merchants - wrong) / total_merchants * 100
                st.metric(
                    "Estimated accuracy",
                    f"{acc:.1f}%",
                    f"{wrong} of {total_merchants} wrong · target 99%",
                    delta_color="off",
                )
                if acc >= 99:
                    st.success("🎯 At or above 99% — ready to ship.")
                elif acc >= 95:
                    st.info("Close. Add a few rules for the stragglers.")
                else:
                    st.warning("Add rules for the common mistakes, then re-check.")