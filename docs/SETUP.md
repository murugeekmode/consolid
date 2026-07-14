# Subscription Ninja - MVP Setup Guide

## Project Structure

```
E:\1-AI_Projects\subscription-ninja\
├── app.py                          # Streamlit main app
├── requirements.txt                # Dependencies
├── data/
│   ├── transactions.db             # SQLite (auto-created)
│   └── sample_statements/          # For testing
├── src/
│   ├── __init__.py
│   ├── csv_parser.py              # Deterministic CSV parsing
│   ├── llm_processor.py           # Ollama integration
│   ├── data_store.py              # SQLite operations
│   ├── analyzer.py                # Analysis logic
│   └── prompts.py                 # LLM prompts (centralized)
├── exports/                        # PDF reports (auto-created)
└── README.md                       # GitHub README
```

## Quick Start

1. **Create project folder:**
   ```powershell
   mkdir E:\1-AI_Projects\subscription-ninja
   cd E:\1-AI_Projects\subscription-ninja
   mkdir data src exports
   ```

2. **Create virtual env:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Ensure Ollama is running:**
   ```powershell
   # In another terminal
   ollama serve
   ```

5. **Run the app:**
   ```powershell
   streamlit run app.py
   ```

## MVP Timeline

- **Day 1:** CSV parsing + SQLite schema
- **Day 2:** LLM integration + categorization
- **Day 3:** Dashboard + basic visualizations
- **Day 4:** PDF export + refinements
- **Day 5:** Testing + GitHub push

## Key Decisions Made

- **Streamlit** for fastest MVP
- **SQLite** for local persistence
- **Mistral 7B** (via Ollama) for reasoning
- **Pandas** for CSV parsing (deterministic first, LLM fallback)
- **Plotly** for interactive charts
