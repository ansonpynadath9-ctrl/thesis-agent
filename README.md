# Arbiter -- Thesis Agent

AI-powered thesis assistant for work tracking, literature finding, and deadline management.
Zero pip installs -- stdlib only.

## Quick Start

### 1. Set Environment Variables

Open **Start** > search **"Environment Variables"** > **User variables** > **New**:

```
ANTHROPIC_API_KEY  =  your-api-key
```

Optional (for Telegram delivery):
```
TELEGRAM_BOT_TOKEN  =  your-bot-token
TELEGRAM_CHAT_ID    =  your-chat-id
```

Optional (if behind Schaeffler proxy):
```
HTTPS_PROXY  =  http://127.0.0.1:9000
```

### 2. Telegram Bot Setup

1. Open Telegram, search `@BotFather`, send `/newbot`
2. Name: `AnsonThesisBot`, username: `anson_thesis_bot`
3. Copy the token to `TELEGRAM_BOT_TOKEN`
4. Message your bot "hello", then open `https://api.telegram.org/botYOUR_TOKEN/getUpdates`
5. Find `"chat":{"id":123456789}` -- that's your `TELEGRAM_CHAT_ID`

### 3. Test It

```bash
python arbiter.py status
python arbiter.py milestones
python arbiter.py                    # morning briefing (needs API key)
```

---

## Commands

### Work Tracking
```bash
python arbiter.py                            # Morning briefing (default)
python arbiter.py briefing                   # Same as above
python arbiter.py update "what I did today"  # Log progress + get reflection
python arbiter.py status                     # Deadline + work metrics dashboard
python arbiter.py weekly                     # Weekly plan with goals
python arbiter.py log                        # Show recent log entries
python arbiter.py log -n 10                  # Show last 10 entries
```

### Literature Finding
```bash
python arbiter.py research "AAS data harmonization"
python arbiter.py bibtex "Paper Title" "Author1, Author2" 2024 "IEEE IoT Journal"
python arbiter.py papers                     # List all tracked papers
python arbiter.py papers --status read       # Filter by status
python arbiter.py summarize "paste abstract here"
python arbiter.py related "Design Science in IS Research"
```

### Deadline Management
```bash
python arbiter.py milestones                 # Show all milestones
python arbiter.py milestone add "Outline done" "2026-07-01"
python arbiter.py milestone done "outline"   # Partial name match
python arbiter.py remind                     # Telegram reminder (next 7 days)
python arbiter.py meeting                    # Advisor meeting prep
```

---

## Daily Workflow

**Morning (automated at 08:30):** Telegram notification with phase-aware briefing and 3 tasks.

**During the day:**
```bash
python arbiter.py research "OpenUSD industrial applications"
python arbiter.py bibtex "Paper Title" "Authors" 2023 "Conference"
```

**Evening (2 minutes):**
```bash
python arbiter.py update "Finished KQL join patterns, read 2 papers on AAS"
```

**Sunday:**
```bash
python arbiter.py weekly
```

**Before advisor meeting:**
```bash
python arbiter.py meeting
```

---

## File Structure

```
Thesis_agent/
  arbiter.py                  # The agent
  thesis_planner.py           # Original planner (reference)
  thesis_status.md            # Thesis context (read by agent)
  thesis_briefing_task.xml    # Windows Task Scheduler config
  data/
    thesis_state.json         # Milestones, work stats, phase
    bibliography.json         # Paper tracking with BibTeX
  log/
    arbiter_log.txt           # All interactions (append-only)
```

## Windows Task Scheduler

### Import XML
1. Open **Task Scheduler** (search in Start)
2. Click **Import Task...** > select `thesis_briefing_task.xml`
3. Adjust the Python path and working directory if needed

### Manual Setup
1. **Create Basic Task** > Name: `Arbiter Thesis Briefing`
2. Trigger: **Daily** at **08:30**
3. Action: **Start a program**
   - Program: `python`
   - Arguments: `arbiter.py`
   - Start in: your thesis_agent directory
4. In Properties: check **"Run whether user is logged on or not"**

---

## Cost Estimate

| Usage | Model | Cost |
|-------|-------|------|
| Daily briefing | Haiku | ~$0.0003 |
| Research query | Haiku | ~$0.001 |
| Paper summary | Sonnet | ~$0.01 |
| Meeting prep | Sonnet | ~$0.02 |
| **Monthly (daily use)** | Mixed | **~$1-2** |
