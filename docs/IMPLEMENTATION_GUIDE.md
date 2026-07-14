# Subscription Ninja - Implementation Guide

## ✅ What's Ready

I've provided you with a complete MVP codebase:

### Core Modules
1. **csv_parser.py** - Deterministic CSV parsing
   - Auto-detects date/merchant/amount columns
   - Normalizes merchant names
   - Handles multiple bank formats
   - Detects duplicate transactions

2. **llm_processor.py** - Ollama integration
   - Transaction categorization (Groceries, Dining, Entertainment, Subscriptions, etc.)
   - Essential vs Non-Essential classification
   - Subscription detection
   - Batch processing for efficiency

3. **data_store.py** - SQLite database
   - Transaction storage
   - Duplicate flagging
   - Analysis metadata
   - Query functions (by category, by date, statistics)

4. **app.py** - Streamlit application
   - 📊 Dashboard page (visualizations + metrics)
   - 📤 Upload page (CSV import)
   - 🔍 Analyze page (AI categorization)
   - 💾 Manage Data page (export + cleanup)

5. **requirements.txt** - All dependencies

6. **README.md** - GitHub documentation (marketing angle)

---

## 🚀 How to Launch

### Step 1: Setup (15 minutes)
```powershell
# Navigate to your projects folder
cd E:\1-AI_Projects

# Create project folder
mkdir subscription-ninja
cd subscription-ninja

# Create virtual environment
python -m venv venv
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

### Step 2: Prepare Data (10 minutes)
1. Go to your bank's website
2. Download 6 months of statements as CSV
3. Do the same for second card (if you have one)
4. Save them in the project folder

### Step 3: Run (5 minutes)
```powershell
# Terminal 1: Start Ollama
ollama serve

# Terminal 2: Run Streamlit
.\venv\Scripts\Activate.ps1
streamlit run app.py
```

Open browser → http://localhost:8501

---

## 📋 Code Quality Checklist

Before shipping:

- [ ] Test CSV parsing with both your actual statements
- [ ] Test LLM categorization (does Mistral output valid JSON?)
- [ ] Test dashboard rendering with real data
- [ ] Test export functionality
- [ ] Add error handling for edge cases
- [ ] Add logging for debugging
- [ ] Test on different statement formats

---

## 🔧 Customization

### Change LLM Model
In **app.py**, line ~25:
```python
st.session_state.llm = LLMProcessor(model="llama2")  # or "neural-chat", "orca"
```

### Add More Categories
In **llm_processor.py**, update the prompt:
```python
prompt = f"""...
Categorize as ONE of: Groceries, Dining, Entertainment, Subscriptions, Shopping, 
Travel, Utilities, Insurance, Healthcare, Other
...
```

### Change Database Location
In **app.py**, line ~18:
```python
st.session_state.db = DataStore(db_path="custom/path/transactions.db")
```

---

## 🐛 Troubleshooting

### "No module named 'ollama'"
```powershell
pip install ollama
```

### "Model 'mistral' not found"
```powershell
ollama pull mistral
```

### CSV parsing fails
- Check that CSV has columns like: Date, Description, Amount
- Export as UTF-8 CSV (not Excel format)
- Check the error message for column names

### Streamlit not finding modules
Make sure you're in the right directory:
```powershell
cd E:\1-AI_Projects\subscription-ninja
.\venv\Scripts\Activate.ps1
streamlit run app.py
```

---

## 📊 Expected Output

After uploading 6 months of statements:

**Dashboard will show:**
- Total spending (e.g., $12,543)
- Avg transaction (e.g., $87)
- Subscriptions found (e.g., 8 services)
- Subscription cost (e.g., $156/month)
- Potential savings (e.g., $42/month)

**Pie charts:**
- Category breakdown (% of spending by category)
- Subscriptions breakdown (Essential vs Non-Essential)

**Line chart:**
- Monthly trend (is spending increasing/decreasing?)

**Bar chart:**
- Top merchants (where your money goes)

---

## 🎯 MVP -> Production Path

### Week 1 (MVP)
- ✅ CSV parsing
- ✅ LLM categorization
- ✅ Basic dashboard
- ✅ Data storage

### Week 2 (Polish)
- Add PDF export
- Add spending insights (AI-generated recommendations)
- Add merchant tagging/custom rules
- Better error messages
- Refine LLM prompts

### Week 3 (Release)
- GitHub repository
- Documentation
- Example data/screenshots
- Blog post: "I built a privacy-first subscription tracker"
- Post on HN, Reddit, Twitter

### Week 4+ (Optional)
- PDF statement parsing
- Historical comparison (YoY trends)
- Budget templates
- Mobile version

---

## 💡 Differentiation Strategy

When you release this, emphasize:

**vs Rocket Money:**
- ✅ Local-first (privacy)
- ✅ No account needed
- ✅ No OAuth/bank linking
- ✅ No data collection

**vs Bobby:**
- ✅ AI categorization (understand *why* something is essential)
- ✅ Spending pattern analysis
- ✅ Dashboard + insights

**vs Excel/Sheets:**
- ✅ Automated parsing
- ✅ AI intelligence
- ✅ Professional UI
- ✅ No manual entry

---

## 📢 Marketing Angle (For Your Portfolio)

**For HN/Reddit:**
> "I built Subscription Ninja, a privacy-first alternative to Rocket Money. Upload 6 months of statements, run local LLM analysis, get actionable insights. No cloud, no tracking."

**For LinkedIn:**
> "Shipped Subscription Ninja: Local-first spending analyzer using Ollama. Tech stack: Python, Streamlit, SQLite, Mistral. Privacy by default. [GitHub link]"

**For Twitter:**
> "just shipped subscription ninja 🥷 privacy-first spending analyzer. upload your statements, local LLM tells you which subscriptions to cancel. save $X/month. no cloud, no tracking. open source. [link]"

---

## 🎓 Portfolio Impact

This project demonstrates:
- ✅ Full-stack AI application
- ✅ Local LLM integration (Ollama)
- ✅ Data pipeline (CSV → LLM → Dashboard)
- ✅ Shipped product (not just scripts)
- ✅ Privacy-first design
- ✅ Production-quality code
- ✅ User-focused thinking

**Perfect for:** FDE, AI Implementation Lead, Enterprise AI roles

---

## 🆘 If You Get Stuck

1. **Check the error message** - it usually tells you what's wrong
2. **Check Ollama is running** - `ollama serve` in another terminal
3. **Check model is pulled** - `ollama pull mistral`
4. **Check CSV format** - does it have date/merchant/amount?
5. **Restart everything** - kill Streamlit, restart Ollama, try again

If something breaks, you can always clear the database and start fresh:
- Delete `data/transactions.db` (SQLite will recreate it)
- Re-upload statements

---

## Next Actions (You)

1. **Clone/copy the code** to E:\1-AI_Projects\subscription-ninja\
2. **Export your statements** from both credit cards (CSV)
3. **Run it** - follow the Quick Start steps above
4. **Test** - upload statements, run analysis
5. **Iterate** - tweak LLM prompts, improve dashboard
6. **Ship** - push to GitHub, share with community

---

**Timeline:** MVP works this week. Polish next week. Ship by end of next week.

Ready to build? 🚀
