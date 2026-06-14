# Arbiter v2 -- Thesis Agent

AI-powered thesis assistant for work tracking, literature finding, and deadline management.
Zero pip installs -- stdlib only. 10 features, 30+ commands, 5 integrations.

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

Optional (for Notion integration):
```
NOTION_TOKEN  =  your-notion-internal-integration-token
```

Optional (if behind Schaeffler proxy):
```
HTTPS_PROXY  =  http://127.0.0.1:9000
```

### 2. Test It

```bash
python arbiter.py status
python arbiter.py chapter list
python arbiter.py milestones
python arbiter.py                    # morning briefing (needs API key)
```

---

## Commands

### Work Tracking
```bash
python arbiter.py                            # Morning briefing (default)
python arbiter.py briefing                   # Same as above
python arbiter.py update "what I did today"  # Log progress + streak tracking
python arbiter.py status                     # Full dashboard (chapters, milestones, costs)
python arbiter.py weekly                     # Weekly plan with goals
python arbiter.py log                        # Show recent log entries
python arbiter.py log -n 10                  # Show last 10 entries
```

### Chapter Progress
```bash
python arbiter.py chapter list               # Show all chapters with progress bars
python arbiter.py chapter set "Related" 35   # Set chapter completion % (partial match)
python arbiter.py chapter add "Abstract" --target-words 500
```

### Literature Finding
```bash
python arbiter.py research "AAS data harmonization"
python arbiter.py research gaps              # Auto-analyze bibliography for missing areas
python arbiter.py bibtex "Paper Title" "Author1, Author2" 2024 "IEEE IoT Journal"
python arbiter.py papers                     # List all tracked papers
python arbiter.py papers --status read       # Filter by status
python arbiter.py summarize "paste abstract here"
python arbiter.py related "Design Science in IS Research"
```

### Research Watchlist
```bash
python arbiter.py watch list                 # Show watched topics
python arbiter.py watch add "OpenUSD manufacturing"
python arbiter.py watch remove "OpenUSD"     # Partial match
python arbiter.py watch run                  # Search all topics, report new papers
```

### Deadline Management
```bash
python arbiter.py milestones                 # Show all milestones
python arbiter.py milestone add "Outline done" "2026-07-01"
python arbiter.py milestone done "outline"   # Partial name match
python arbiter.py remind                     # Telegram reminder (next 7 days)
python arbiter.py burndown                   # Pace analysis & risk alerts
```

### Advisor Meeting
```bash
python arbiter.py meeting                    # Generate advisor meeting prep
python arbiter.py meeting log "revise eval criteria" "2026-08-01"
python arbiter.py meeting actions            # Show open action items
python arbiter.py meeting done "eval"        # Mark action complete (partial match)
```

### Notion Sync
```bash
python arbiter.py sync                       # Pull paper statuses from Notion
```

### Reports & Costs
```bash
python arbiter.py digest                     # Weekly digest (updates, papers, chapters)
python arbiter.py costs                      # API cost breakdown by model
```

### Telegram Commands
Send these from your Telegram chat (processed at next check-telegram run):
```
/status      -> Dashboard
/papers      -> Bibliography
/milestones  -> Milestone table
/chapters    -> Chapter progress
/costs       -> API costs
/burndown    -> Risk analysis
/research "topic"  -> Search papers
/help        -> Available commands
```
Any other text is treated as a progress update.

---

## Daily Workflow

**Morning (automated at 08:30):** Telegram briefing with tasks, chapter priorities, advisor actions.

**During the day:**
```bash
python arbiter.py research "OpenUSD industrial applications"
python arbiter.py chapter set "Implementation" 45
```

**Evening (from Telegram or CLI):**
```bash
python arbiter.py update "Finished KQL join patterns, read 2 papers on AAS"
```

**Sunday (automated):**
- 10:00: Research watchlist auto-search for new papers
- 18:00: Weekly digest with metrics

**Before advisor meeting:**
```bash
python arbiter.py meeting
# After meeting:
python arbiter.py meeting log "add comparison table" "2026-08-15"
```

---

## Integrations

| Service | Direction | What |
|---------|-----------|------|
| Claude API (Haiku/Sonnet) | Out | Briefings, research analysis, reflections |
| Telegram Bot | In/Out | Receive updates + commands, send notifications |
| Notion | In/Out | Push papers & logs, pull status changes |
| Semantic Scholar | In | Real paper search (free, no key) |
| arXiv | In | Preprint search (free, no key) |

## Automation Schedule (GitHub Actions)

| Time (CEST) | Day | Command |
|-------------|-----|---------|
| 08:30 | Daily | `briefing` |
| 15:30 | Daily | `remind` |
| 18:30 | Daily | `check-telegram` |
| 10:00 | Sunday | `watch run` |
| 18:00 | Sunday | `digest` |

## File Structure

```
Thesis_agent/
  arbiter.py                  # The agent (single file, stdlib only)
  thesis_status.md            # Thesis context (read by agent for prompts)
  data/
    thesis_state.json         # State: milestones, chapters, streaks, costs, watchlist
    bibliography.json         # Paper tracking with BibTeX
  log/
    arbiter_log.txt           # All interactions (append-only)
  .github/workflows/
    arbiter.yml               # GitHub Actions automation (5 daily/weekly crons)
```

## Cost Estimate

| Usage | Model | Cost |
|-------|-------|------|
| Daily briefing | Haiku | ~$0.0003 |
| Research query | Sonnet | ~$0.01 |
| Paper summary | Sonnet | ~$0.01 |
| Meeting prep | Sonnet | ~$0.02 |
| Weekly digest | Haiku | ~$0.001 |
| **Monthly (daily use)** | Mixed | **~$1-3** |

Run `python arbiter.py costs` for actual tracked spending.
