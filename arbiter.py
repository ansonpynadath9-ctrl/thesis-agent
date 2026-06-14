"""
Arbiter — Thesis Agent v2
=========================
An AI-powered thesis assistant for work tracking, literature finding,
and deadline management. Zero pip installs — stdlib only.

Usage:
    python arbiter.py                              Morning briefing
    python arbiter.py status                       Deadline + work metrics
    python arbiter.py update "what I did"           Log progress
    python arbiter.py weekly                       Weekly plan
    python arbiter.py log                          Show recent log entries

    python arbiter.py research "topic"             Research suggestions
    python arbiter.py research gaps                Literature gap analysis
    python arbiter.py bibtex "Title" "Authors" Year "Venue"
    python arbiter.py papers                       List bibliography
    python arbiter.py summarize "abstract text"    Summarize for thesis
    python arbiter.py related "paper title"        Find related papers

    python arbiter.py milestones                   Show all milestones
    python arbiter.py milestone add "name" "YYYY-MM-DD"
    python arbiter.py milestone done "name"
    python arbiter.py remind                       Telegram deadline reminder
    python arbiter.py meeting                      Advisor meeting prep
    python arbiter.py meeting log "action" "YYYY-MM-DD"
    python arbiter.py meeting actions              Show open action items
    python arbiter.py meeting done "action text"   Complete an action item

    python arbiter.py chapter list                 Show chapter progress
    python arbiter.py chapter set "name" 35        Set chapter completion %
    python arbiter.py burndown                     Pace analysis & risk alerts
    python arbiter.py digest                       Weekly digest report
    python arbiter.py costs                        API cost breakdown
    python arbiter.py sync                         Notion bidirectional sync

    python arbiter.py watch list                   Show research watchlist
    python arbiter.py watch add "topic"            Add topic to watchlist
    python arbiter.py watch remove "topic"         Remove from watchlist
    python arbiter.py watch run                    Run all watched searches

Author: Anson
"""

import urllib.request
import urllib.error
import urllib.parse
import json
import sys
import os
import ssl
import argparse
import time
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from pathlib import Path

if sys.stdout.encoding and sys.stdout.encoding.lower() not in ("utf-8", "utf8"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  CONFIG                                                          ║
# ╚══════════════════════════════════════════════════════════════════╝

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

MODEL_HAIKU = "claude-haiku-4-5-20251001"
MODEL_SONNET = "claude-sonnet-4-6"

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

NOTION_TOKEN = os.environ.get("NOTION_TOKEN", "")
NOTION_LITERATURE_DB = "c385b7befc8f49a1b24134ee855432cd"
NOTION_DAILY_LOG_DB = "df4f00ba0b9f470d9ae041446448b707"

PROXY = os.environ.get("HTTPS_PROXY", "")

SCRIPT_DIR = Path(__file__).parent
STATUS_FILE = SCRIPT_DIR / "thesis_status.md"
STATE_FILE = SCRIPT_DIR / "data" / "thesis_state.json"
BIB_FILE = SCRIPT_DIR / "data" / "bibliography.json"
LOG_FILE = SCRIPT_DIR / "log" / "arbiter_log.txt"


# ╔══════════════════════════════════════════════════════════════════╗
# ║  NETWORK                                                         ║
# ╚══════════════════════════════════════════════════════════════════╝

def setup_network():
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE

    handlers = [urllib.request.HTTPSHandler(context=ssl_ctx)]

    if PROXY:
        handlers.append(urllib.request.ProxyHandler({
            "https": PROXY,
            "http": PROXY,
        }))

    opener = urllib.request.build_opener(*handlers)
    urllib.request.install_opener(opener)


def call_claude(system_prompt, messages, model=None, max_tokens=1500):
    if not ANTHROPIC_API_KEY:
        print("ERROR: ANTHROPIC_API_KEY not set.")
        print("Set it: set ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)

    if model is None:
        model = MODEL_HAIKU

    if isinstance(messages, str):
        messages = [{"role": "user", "content": messages}]

    payload = json.dumps({
        "model": model,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": messages,
    }).encode("utf-8")

    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            usage = result.get("usage", {})
            tokens_in = usage.get("input_tokens", 0)
            tokens_out = usage.get("output_tokens", 0)
            log_cost(model, tokens_in, tokens_out)
            return result["content"][0]["text"]
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"API Error {e.code}: {body}")
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"Connection Error: {e.reason}")
        print("If behind corporate proxy, set: HTTPS_PROXY=http://127.0.0.1:9000")
        sys.exit(1)


def send_telegram(message):
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return

    chunks = [message[i:i+4000] for i in range(0, len(message), 4000)]

    for chunk in chunks:
        payload = json.dumps({
            "chat_id": TELEGRAM_CHAT_ID,
            "text": chunk,
            "parse_mode": "Markdown",
        }).encode("utf-8")

        req = urllib.request.Request(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json"},
        )

        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                result = json.loads(resp.read().decode("utf-8"))
                if not result.get("ok"):
                    payload_plain = json.dumps({
                        "chat_id": TELEGRAM_CHAT_ID,
                        "text": chunk,
                    }).encode("utf-8")
                    req_plain = urllib.request.Request(
                        f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
                        data=payload_plain,
                        headers={"Content-Type": "application/json"},
                    )
                    urllib.request.urlopen(req_plain, timeout=30)
        except urllib.error.URLError as e:
            print(f"Telegram Error: {e}")


def get_telegram_updates(offset=None):
    """Fetch new messages sent to the Telegram bot since the given offset."""
    if not TELEGRAM_TOKEN:
        return []

    params = {"timeout": 0}
    if offset is not None:
        params["offset"] = offset

    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getUpdates"
    payload = json.dumps(params).encode("utf-8")
    req = urllib.request.Request(
        url, data=payload,
        headers={"Content-Type": "application/json"},
    )

    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("ok"):
                return data.get("result", [])
    except (urllib.error.URLError, urllib.error.HTTPError) as e:
        print(f"Telegram getUpdates failed: {e}")
    return []


# ╔══════════════════════════════════════════════════════════════════╗
# ║  NOTION                                                           ║
# ╚══════════════════════════════════════════════════════════════════╝

def notion_api(endpoint, payload):
    """Call the Notion API. Returns response dict or None on failure."""
    if not NOTION_TOKEN:
        return None

    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        f"https://api.notion.com/v1/{endpoint}",
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {NOTION_TOKEN}",
            "Notion-Version": "2022-06-28",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", errors="replace")
        print(f"  Notion API error {e.code}: {body[:200]}")
        return None
    except urllib.error.URLError as e:
        print(f"  Notion connection error: {e}")
        return None


def notion_push_paper(paper):
    """Push a paper to the Notion Literature Scout database."""
    if not NOTION_TOKEN:
        return

    properties = {
        "Title": {"title": [{"text": {"content": paper.get("title", "")[:2000]}}]},
        "Authors": {"rich_text": [{"text": {"content": paper.get("authors", "")[:2000]}}]},
        "Status": {"select": {"name": "Unread"}},
        "Added By Agent": {"checkbox": True},
    }

    if paper.get("year"):
        properties["Year"] = {"number": paper["year"]}

    if paper.get("url"):
        properties["URL"] = {"url": paper["url"]}

    if paper.get("abstract"):
        properties["Abstract Summary"] = {
            "rich_text": [{"text": {"content": paper["abstract"][:2000]}}]
        }

    result = notion_api("pages", {
        "parent": {"database_id": NOTION_LITERATURE_DB},
        "properties": properties,
    })

    if result:
        print(f"  -> Notion: added '{paper.get('title', '')[:50]}...'")
    return result


def notion_push_daily_log(update_text, phase, days_left):
    """Push a daily log entry to the Notion Daily Thesis Log database."""
    if not NOTION_TOKEN:
        return

    today = datetime.now().strftime("%Y-%m-%d")

    properties = {
        "Date": {"title": [{"text": {"content": today}}]},
        "Log Date": {"date": {"start": today}},
        "Phase": {"select": {"name": phase}},
        "Days Left": {"number": days_left},
        "Focus Areas": {"rich_text": [{"text": {"content": update_text[:2000]}}]},
    }

    result = notion_api("pages", {
        "parent": {"database_id": NOTION_DAILY_LOG_DB},
        "properties": properties,
    })

    if result:
        print(f"  -> Notion: logged '{today}'")
    return result


# ╔══════════════════════════════════════════════════════════════════╗
# ║  WEB SEARCH — Real academic paper search                         ║
# ╚══════════════════════════════════════════════════════════════════╝

def search_semantic_scholar(query, limit=10):
    """Search Semantic Scholar API for real papers. Free, no API key needed."""
    params = urllib.parse.urlencode({
        "query": query,
        "limit": limit,
        "fields": "title,abstract,authors,year,venue,citationCount,url,externalIds",
    })
    url = f"https://api.semanticscholar.org/graph/v1/paper/search?{params}"

    for attempt in range(3):
        req = urllib.request.Request(url, headers={"User-Agent": "Arbiter-Thesis-Agent/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                papers = []
                for p in data.get("data", []):
                    authors_list = [a.get("name", "") for a in p.get("authors", [])]
                    doi = (p.get("externalIds") or {}).get("DOI", "")
                    papers.append({
                        "title": p.get("title", ""),
                        "authors": ", ".join(authors_list[:4]) + (" et al." if len(authors_list) > 4 else ""),
                        "year": p.get("year"),
                        "venue": p.get("venue", ""),
                        "abstract": (p.get("abstract") or "")[:500],
                        "citations": p.get("citationCount", 0),
                        "url": p.get("url", ""),
                        "doi": doi,
                        "source": "Semantic Scholar",
                    })
                return papers
        except urllib.error.HTTPError as e:
            if e.code == 429 and attempt < 2:
                wait = 3 * (attempt + 1)
                print(f"    Rate limited, retrying in {wait}s...")
                time.sleep(wait)
                continue
            print(f"  Semantic Scholar search failed: {e}")
            return []
        except urllib.error.URLError as e:
            print(f"  Semantic Scholar search failed: {e}")
            return []
    return []


def search_arxiv(query, limit=5):
    """Search arXiv API for preprints. Free, no API key needed."""
    params = urllib.parse.urlencode({
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": limit,
        "sortBy": "relevance",
        "sortOrder": "descending",
    })
    url = f"http://export.arxiv.org/api/query?{params}"
    req = urllib.request.Request(url, headers={"User-Agent": "Arbiter-Thesis-Agent/1.0"})

    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            xml_data = resp.read().decode("utf-8")
            root = ET.fromstring(xml_data)
            ns = {"atom": "http://www.w3.org/2005/Atom"}
            papers = []
            for entry in root.findall("atom:entry", ns):
                title = entry.find("atom:title", ns)
                summary = entry.find("atom:summary", ns)
                published = entry.find("atom:published", ns)
                link = entry.find("atom:id", ns)
                authors = entry.findall("atom:author/atom:name", ns)
                author_names = [a.text for a in authors[:4]]
                year = None
                if published is not None and published.text:
                    year = int(published.text[:4])
                papers.append({
                    "title": title.text.strip().replace("\n", " ") if title is not None else "",
                    "authors": ", ".join(author_names) + (" et al." if len(authors) > 4 else ""),
                    "year": year,
                    "venue": "arXiv",
                    "abstract": (summary.text.strip().replace("\n", " ")[:500]) if summary is not None else "",
                    "citations": None,
                    "url": link.text if link is not None else "",
                    "doi": "",
                    "source": "arXiv",
                })
            return papers
    except (urllib.error.URLError, urllib.error.HTTPError, ET.ParseError) as e:
        print(f"arXiv search failed: {e}")
        return []


def search_papers(query, limit=10):
    """Search both Semantic Scholar and arXiv, merge and deduplicate."""
    print(f"  Searching Semantic Scholar...")
    ss_papers = search_semantic_scholar(query, limit=limit)
    print(f"    Found {len(ss_papers)} papers")

    print(f"  Searching arXiv...")
    arxiv_papers = search_arxiv(query, limit=5)
    print(f"    Found {len(arxiv_papers)} papers")

    all_papers = ss_papers + arxiv_papers

    seen_titles = set()
    unique = []
    for p in all_papers:
        normalized = p["title"].lower().strip()
        if normalized not in seen_titles:
            seen_titles.add(normalized)
            unique.append(p)

    return unique


# ╔══════════════════════════════════════════════════════════════════╗
# ║  STATE & DATA                                                    ║
# ╚══════════════════════════════════════════════════════════════════╝

DEFAULT_CHAPTERS = {
    "Introduction": {"target_words": 3000, "completion": 0, "last_updated": None},
    "Related Work": {"target_words": 8000, "completion": 0, "last_updated": None},
    "Methodology": {"target_words": 4000, "completion": 0, "last_updated": None},
    "Implementation": {"target_words": 6000, "completion": 0, "last_updated": None},
    "Evaluation": {"target_words": 5000, "completion": 0, "last_updated": None},
    "Conclusion": {"target_words": 2000, "completion": 0, "last_updated": None},
}


def load_state():
    if not STATE_FILE.exists():
        return {
            "thesis": {"registration_date": "2026-07-15", "duration_weeks": 20},
            "milestones": [],
            "work_stats": {
                "total_updates": 0,
                "streak_days": 0,
                "best_streak": 0,
                "streak_breaks": 0,
                "last_update_date": None,
                "papers_tracked": 0,
                "papers_read": 0,
            },
            "chapters": dict(DEFAULT_CHAPTERS),
            "advisor_actions": [],
            "research_monitor": {"topics": [], "seen_ids": [], "last_run": None},
            "cost_log": {
                "total_input_tokens": 0, "total_output_tokens": 0,
                "by_model": {}, "estimated_cost_usd": 0.0,
            },
        }
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        state = json.load(f)
    # Ensure new v2 fields exist in older state files
    state.setdefault("chapters", dict(DEFAULT_CHAPTERS))
    stats = state.setdefault("work_stats", {})
    stats.setdefault("best_streak", 0)
    stats.setdefault("streak_breaks", 0)
    state.setdefault("advisor_actions", [])
    state.setdefault("research_monitor", {"topics": [], "seen_ids": [], "last_run": None})
    state.setdefault("cost_log", {
        "total_input_tokens": 0, "total_output_tokens": 0,
        "by_model": {}, "estimated_cost_usd": 0.0,
    })
    return state


def save_state(state):
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2, ensure_ascii=False)


def load_bibliography():
    if not BIB_FILE.exists():
        return {"papers": []}
    with open(BIB_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_bibliography(bib):
    BIB_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(BIB_FILE, "w", encoding="utf-8") as f:
        json.dump(bib, f, indent=2, ensure_ascii=False)


def read_status():
    if not STATUS_FILE.exists():
        return "[No thesis_status.md found.]"
    with open(STATUS_FILE, "r", encoding="utf-8") as f:
        return f.read()


def log_entry(entry):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*60}\n")
        f.write(f"[{timestamp}]\n")
        f.write(f"{'='*60}\n")
        f.write(entry + "\n")


_cost_this_session = {"input_tokens": 0, "output_tokens": 0, "calls": 0}

PRICING_PER_MTOK = {
    MODEL_HAIKU: {"input": 0.80, "output": 4.00},
    MODEL_SONNET: {"input": 3.00, "output": 15.00},
}

def log_cost(model, tokens_in, tokens_out):
    _cost_this_session["input_tokens"] += tokens_in
    _cost_this_session["output_tokens"] += tokens_out
    _cost_this_session["calls"] += 1

    state = load_state()
    cost_log = state.setdefault("cost_log", {
        "total_input_tokens": 0, "total_output_tokens": 0,
        "by_model": {}, "estimated_cost_usd": 0.0,
    })
    cost_log["total_input_tokens"] += tokens_in
    cost_log["total_output_tokens"] += tokens_out
    model_entry = cost_log["by_model"].setdefault(model, {"input": 0, "output": 0})
    model_entry["input"] += tokens_in
    model_entry["output"] += tokens_out

    total_cost = 0.0
    for m, toks in cost_log["by_model"].items():
        pricing = PRICING_PER_MTOK.get(m, {"input": 3.0, "output": 15.0})
        total_cost += (toks["input"] / 1_000_000) * pricing["input"]
        total_cost += (toks["output"] / 1_000_000) * pricing["output"]
    cost_log["estimated_cost_usd"] = round(total_cost, 4)
    save_state(state)


# ╔══════════════════════════════════════════════════════════════════╗
# ║  DEADLINE & PHASE                                                ║
# ╚══════════════════════════════════════════════════════════════════╝

def get_deadline_info(state=None):
    if state is None:
        state = load_state()

    thesis = state.get("thesis", {})
    reg_str = thesis.get("registration_date", "2026-07-15")
    weeks = thesis.get("duration_weeks", 20)

    reg_date = datetime.strptime(reg_str, "%Y-%m-%d")
    deadline = reg_date + timedelta(weeks=weeks)
    today = datetime.now()
    days_to_deadline = (deadline - today).days
    days_to_registration = (reg_date - today).days
    weeks_remaining = days_to_deadline / 7

    if days_to_registration > 0:
        phase = "pre-registration"
        phase_label = f"PRE-REGISTRATION: {days_to_registration} days until registration"
    elif weeks_remaining > 13:
        phase = "early-writing"
        phase_label = f"EARLY WRITING: {days_to_deadline} days ({weeks_remaining:.1f} weeks) remaining"
    elif weeks_remaining > 5:
        phase = "deep-writing"
        phase_label = f"DEEP WRITING: {days_to_deadline} days ({weeks_remaining:.1f} weeks) remaining"
    else:
        phase = "crunch"
        phase_label = f"CRUNCH: {days_to_deadline} days ({weeks_remaining:.1f} weeks) remaining"

    if weeks_remaining > 15:
        urgency = "GREEN — good runway, build momentum"
    elif weeks_remaining > 8:
        urgency = "YELLOW — time to write seriously"
    elif weeks_remaining > 4:
        urgency = "ORANGE — crunch time, prioritize ruthlessly"
    else:
        urgency = "RED — final sprint, no new features"

    return {
        "deadline": deadline.strftime("%d %B %Y"),
        "deadline_date": deadline,
        "days_remaining": days_to_deadline,
        "weeks_remaining": round(weeks_remaining, 1),
        "days_to_registration": days_to_registration,
        "phase": phase,
        "phase_label": phase_label,
        "urgency": urgency,
    }


def get_upcoming_milestones(state, days_ahead=14):
    today = datetime.now()
    upcoming = []
    for m in state.get("milestones", []):
        if m.get("done"):
            continue
        try:
            mdate = datetime.strptime(m["date"], "%Y-%m-%d")
        except (ValueError, KeyError):
            continue
        days_left = (mdate - today).days
        if days_left <= days_ahead:
            upcoming.append({"name": m["name"], "date": m["date"], "days_left": days_left})
    upcoming.sort(key=lambda x: x["days_left"])
    return upcoming


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — WORK TRACKING                                       ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_briefing(args):
    state = load_state()
    status = read_status()
    deadline = get_deadline_info(state)
    upcoming = get_upcoming_milestones(state, days_ahead=14)
    today_str = datetime.now().strftime("%A, %d %B %Y")
    stats = state.get("work_stats", {})

    milestone_text = ""
    if upcoming:
        milestone_text = "\nUPCOMING MILESTONES:\n"
        for m in upcoming:
            if m["days_left"] < 0:
                milestone_text += f"  - {m['name']} — OVERDUE by {abs(m['days_left'])} days!\n"
            elif m["days_left"] == 0:
                milestone_text += f"  - {m['name']} — TODAY!\n"
            else:
                milestone_text += f"  - {m['name']} — in {m['days_left']} days ({m['date']})\n"

    phase_guidance = {
        "pre-registration": "Focus on: outlining chapters, literature search, evaluation design. No need to write prose yet.",
        "early-writing": "Focus on: daily writing targets (~300 words/day). Get first drafts of methodology and related work done.",
        "deep-writing": "Focus on: completing sections, reviewing what's written. Implementation and evaluation chapters are priority.",
        "crunch": "Focus on: finishing everything. Revision, conclusion, abstract. No new features or explorations.",
    }

    # Chapter progress context
    chapters = state.get("chapters", {})
    chapter_text = ""
    if chapters:
        least_done = min(chapters.items(), key=lambda x: x[1].get("completion", 0))
        chapter_text = "\nCHAPTER PROGRESS:\n"
        for name, ch in chapters.items():
            chapter_text += f"  - {name}: {ch.get('completion', 0)}%\n"
        chapter_text += f"  PRIORITY: {least_done[0]} ({least_done[1].get('completion', 0)}% — least progress)\n"

    # Advisor action items
    actions = [a for a in state.get("advisor_actions", []) if not a.get("done")]
    action_text = ""
    if actions:
        action_text = "\nOPEN ADVISOR ACTIONS:\n"
        for a in actions:
            days_left = (datetime.strptime(a["deadline"], "%Y-%m-%d") - datetime.now()).days
            action_text += f"  - {a['action']} (due: {a['deadline']}, {days_left}d left)\n"

    streak_msg = get_streak_message(stats)

    system_prompt = f"""You are Arbiter, Anson's thesis planning agent. Be direct, specific, and actionable.

DEADLINE INFO:
- {deadline['phase_label']}
- Submission deadline: {deadline['deadline']}
- Days remaining: {deadline['days_remaining']}
- Weeks remaining: {deadline['weeks_remaining']}
- Urgency: {deadline['urgency']}
{milestone_text}{chapter_text}{action_text}
WORK STATS:
- Total progress updates: {stats.get('total_updates', 0)}
- Streak: {streak_msg}
- Papers tracked: {stats.get('papers_tracked', 0)} | Read: {stats.get('papers_read', 0)}

PHASE GUIDANCE: {phase_guidance.get(deadline['phase'], '')}

RULES:
- Give EXACTLY 3 specific tasks for today with time estimates
- Each task must reference actual components (not generic "work on thesis")
- If advisor actions are open, include at least one in today's tasks
- Include 1 thing NOT to waste time on today
- Suggest 1 specific research direction to explore
- If milestones are approaching, mention them prominently
- End with 1 sentence of honest motivation
- Keep it SHORT and scannable"""

    user_message = f"Today is {today_str}.\n\nThesis status:\n{status}\n\nGive me my morning briefing."

    print(f"Generating briefing for {today_str}...")
    briefing = call_claude(system_prompt, user_message)

    header = f"THESIS BRIEFING — {today_str}\n{deadline['phase_label']}\n{deadline['urgency']}\n\n"
    full_message = header + briefing

    print(full_message)
    send_telegram(full_message)
    log_entry(f"[BRIEFING]\n{full_message}")
    print("\nBriefing sent.")


def update_streak(stats, today):
    """Update streak tracking with gamification (best_streak, streak_breaks)."""
    last_date = stats.get("last_update_date")
    if last_date == today:
        return
    elif last_date:
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        if last_date == yesterday:
            stats["streak_days"] = stats.get("streak_days", 0) + 1
        else:
            old_streak = stats.get("streak_days", 0)
            if old_streak > 0:
                stats["streak_breaks"] = stats.get("streak_breaks", 0) + 1
            stats["streak_days"] = 1
    else:
        stats["streak_days"] = 1

    if stats["streak_days"] > stats.get("best_streak", 0):
        stats["best_streak"] = stats["streak_days"]
    stats["last_update_date"] = today


def get_streak_message(stats):
    """Generate motivational streak message."""
    streak = stats.get("streak_days", 0)
    best = stats.get("best_streak", 0)
    breaks = stats.get("streak_breaks", 0)

    milestones = [30, 21, 14, 7]
    for m in milestones:
        if streak == m:
            return f"Day {streak} streak! Personal best: {best}. You're on fire!"

    if streak > 1 and streak == best:
        return f"NEW PERSONAL BEST: {streak} days! Keep it going!"
    elif streak > 1:
        return f"Day {streak} of your streak (best: {best}). Keep it going!"
    elif breaks > 0 and best > 0:
        return f"Day 1 — rebuilding! Your best was {best} days. Let's beat it."
    else:
        return f"Day 1 — streak started! Build momentum."


def cmd_update(args):
    update_text = " ".join(args.text)
    state = load_state()
    today = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%H:%M")

    stats = state.get("work_stats", {})
    stats["total_updates"] = stats.get("total_updates", 0) + 1
    update_streak(stats, today)

    state["work_stats"] = stats
    save_state(state)

    entry = f"\n### {today}\n- [{timestamp}] {update_text}\n"
    with open(STATUS_FILE, "a", encoding="utf-8") as f:
        f.write(entry)

    print(f"Logged: {update_text}")

    deadline = get_deadline_info(state)
    system_prompt = """You are Arbiter, a thesis advisor. The student just told you what they did today.
Give a 2-3 sentence response: acknowledge what was done, and suggest what to prioritize next.
Be brief — this is an evening check-in, not a full briefing."""

    user_message = f"Today I did: {update_text}\n\nDeadline info: {deadline['phase_label']} | {deadline['urgency']}\nStreak: {stats['streak_days']} days"

    reflection = call_claude(system_prompt, user_message, max_tokens=300)

    streak_msg = get_streak_message(stats)
    reply = f"Logged for {today}:\n{update_text}\n\n{streak_msg}\nTotal updates: {stats['total_updates']}\n\n{reflection}"
    print(f"\n{reply}")
    send_telegram(reply)
    log_entry(f"[UPDATE] {update_text}\n[REFLECTION] {reflection}")

    phase_map = {
        "pre-registration": "Pre-Registration",
        "early-writing": "Phase 1: Foundation",
        "deep-writing": "Phase 3: Implementation",
        "crunch": "Phase 5: Polish",
    }
    notion_push_daily_log(
        update_text,
        phase_map.get(deadline["phase"], "Pre-Registration"),
        deadline["days_remaining"],
    )


def cmd_status(args):
    state = load_state()
    deadline = get_deadline_info(state)
    stats = state.get("work_stats", {})
    bib = load_bibliography()

    papers_total = len(bib.get("papers", []))
    papers_read = sum(1 for p in bib.get("papers", []) if p.get("status") == "read")

    milestones_done = sum(1 for m in state.get("milestones", []) if m.get("done"))
    milestones_total = len(state.get("milestones", []))

    streak_info = f"{stats.get('streak_days', 0)} days (best: {stats.get('best_streak', 0)})"

    print(f"""
+------------------------------------------------------+
|  ARBITER -- THESIS STATUS                            |
+------------------------------------------------------+
|  {deadline['phase_label']:<52} |
|  Deadline: {deadline['deadline']:<41} |
|  Days remaining: {str(deadline['days_remaining']):<35} |
|  Weeks remaining: {str(deadline['weeks_remaining']):<34} |
|  Urgency: {deadline['urgency']:<42} |
+------------------------------------------------------+
|  WORK STATS                                          |
|  Total updates: {str(stats.get('total_updates', 0)):<36} |
|  Current streak: {streak_info:<35} |
|  Papers tracked: {str(papers_total):<35} |
|  Papers read: {str(papers_read):<38} |
|  Milestones: {milestones_done}/{milestones_total} completed{' '*(33-len(f'{milestones_done}/{milestones_total} completed'))} |
+------------------------------------------------------+
""")

    # Chapter progress
    chapters = state.get("chapters", {})
    if chapters:
        print("CHAPTER PROGRESS")
        overall_pct = 0
        for name, ch in chapters.items():
            pct = ch.get("completion", 0)
            overall_pct += pct
            bar_len = 20
            filled = int(bar_len * pct / 100)
            bar = "#" * filled + "-" * (bar_len - filled)
            print(f"  {name:<16} [{bar}] {pct:>3}%")
        if chapters:
            avg = overall_pct / len(chapters)
            print(f"  {'Overall':<16}                        {avg:.0f}%")
        print()

    upcoming = get_upcoming_milestones(state, days_ahead=30)
    if upcoming:
        print("UPCOMING MILESTONES")
        for m in upcoming:
            status_icon = "!!" if m["days_left"] <= 3 else "--"
            if m["days_left"] < 0:
                print(f"  {status_icon} {m['name']} -- OVERDUE by {abs(m['days_left'])} days")
            elif m["days_left"] == 0:
                print(f"  {status_icon} {m['name']} -- TODAY")
            else:
                print(f"  {status_icon} {m['name']} -- in {m['days_left']} days ({m['date']})")
        print()

    # Open advisor action items
    actions = [a for a in state.get("advisor_actions", []) if not a.get("done")]
    if actions:
        print("OPEN ADVISOR ACTIONS")
        for a in actions:
            days_left = (datetime.strptime(a["deadline"], "%Y-%m-%d") - datetime.now()).days
            urgency = "!!" if days_left <= 3 else "--"
            print(f"  {urgency} {a['action']} (due: {a['deadline']}, {days_left}d left)")
        print()

    # Cost summary
    cost_log = state.get("cost_log", {})
    if cost_log.get("estimated_cost_usd", 0) > 0:
        print(f"API COSTS: ${cost_log['estimated_cost_usd']:.4f} total | {cost_log.get('total_input_tokens', 0)} in / {cost_log.get('total_output_tokens', 0)} out")

    if _cost_this_session["calls"] > 0:
        print(f"Session: {_cost_this_session['calls']} calls | {_cost_this_session['input_tokens']} in / {_cost_this_session['output_tokens']} out")


def cmd_weekly(args):
    state = load_state()
    status = read_status()
    deadline = get_deadline_info(state)
    upcoming = get_upcoming_milestones(state, days_ahead=14)
    bib = load_bibliography()
    stats = state.get("work_stats", {})

    milestone_text = ""
    if upcoming:
        milestone_text = "\nMilestones this/next week:\n"
        for m in upcoming:
            milestone_text += f"  - {m['name']} — {m['date']} ({m['days_left']} days)\n"

    system_prompt = f"""You are Arbiter, Anson's thesis planning agent. Generate a weekly plan.

DEADLINE INFO:
- {deadline['phase_label']}
- Urgency: {deadline['urgency']}
{milestone_text}
STATS:
- Streak: {stats.get('streak_days', 0)} days
- Papers tracked: {len(bib.get('papers', []))} | Read: {sum(1 for p in bib.get('papers', []) if p.get('status') == 'read')}

RULES:
- Plan 5 specific goals for this week with day assignments (Mon-Sun)
- Each goal must be concrete and verifiable
- Include at least 1 literature task and 1 writing/outlining task
- Flag any approaching milestones
- Estimate total hours needed
- Keep it scannable"""

    user_message = f"Generate my weekly plan.\n\nThesis status:\n{status}"

    print("Generating weekly plan...")
    plan = call_claude(system_prompt, user_message, max_tokens=2000)

    header = f"WEEKLY PLAN — Week of {datetime.now().strftime('%d %B %Y')}\n{deadline['phase_label']}\n\n"
    full_message = header + plan

    print(full_message)
    send_telegram(full_message)
    log_entry(f"[WEEKLY]\n{full_message}")


def cmd_log(args):
    if not LOG_FILE.exists():
        print("No log entries yet.")
        return

    with open(LOG_FILE, "r", encoding="utf-8") as f:
        content = f.read()

    entries = content.split("=" * 60)
    entries = [e.strip() for e in entries if e.strip()]

    n = args.n if hasattr(args, "n") and args.n else 5
    recent = entries[-n:]

    print(f"Last {len(recent)} log entries:\n")
    for entry in recent:
        print(entry)
        print("-" * 40)


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — LITERATURE                                           ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_research(args):
    topic = " ".join(args.topic)
    status = read_status()

    print(f"Searching the internet for: {topic}...")
    papers = search_papers(topic, limit=10)

    if not papers:
        print("No papers found online. Falling back to LLM suggestions.")
        papers_context = "[No results from web search — generate suggestions from your knowledge.]"
    else:
        print(f"\nFound {len(papers)} papers. Analyzing relevance...\n")
        papers_context = "REAL PAPERS FOUND ONLINE:\n\n"
        for i, p in enumerate(papers, 1):
            papers_context += f"--- Paper {i} ---\n"
            papers_context += f"Title: {p['title']}\n"
            papers_context += f"Authors: {p['authors']}\n"
            papers_context += f"Year: {p['year']}\n"
            papers_context += f"Venue: {p['venue']}\n"
            if p['citations'] is not None:
                papers_context += f"Citations: {p['citations']}\n"
            papers_context += f"URL: {p['url']}\n"
            if p['abstract']:
                papers_context += f"Abstract: {p['abstract']}\n"
            papers_context += "\n"

    system_prompt = """You are Arbiter, a research assistant for a Master's thesis on:
"Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications"

The core argument: configuration-driven onboarding rather than pipeline modification.
Technology stack: NVIDIA Isaac Sim / Omniverse, Azure ADX/Synapse/ADLS/ADF, KQL, PySpark, OpenUSD.

You have been given REAL papers found from Semantic Scholar and arXiv.
Your job is to:
1. Pick the TOP 5 most relevant papers for this specific thesis
2. For each, explain in 2-3 sentences WHY it's relevant and which thesis chapter it supports
3. Rate each: HIGH / MEDIUM / LOW relevance
4. Include the URL so the student can read it
5. At the end, suggest 2-3 additional search queries that might find even more relevant papers

Only recommend papers from the search results provided. Do NOT invent or hallucinate papers."""

    user_message = f"Research topic: {topic}\n\n{papers_context}\n\nThesis context:\n{status}"

    result = call_claude(system_prompt, user_message, model=MODEL_SONNET, max_tokens=2500)

    # Auto-add found papers to bibliography as "to-read"
    bib = load_bibliography()
    existing_titles = {p["title"].lower() for p in bib.get("papers", [])}
    added_count = 0
    for p in papers:
        if p["title"].lower() not in existing_titles:
            key_base = p["authors"].split(",")[0].strip().split()[-1].lower() if p["authors"] else "unknown"
            paper_id = f"{key_base}{p['year'] or ''}"
            existing_ids = {pp["id"] for pp in bib["papers"]}
            counter = 0
            original_id = paper_id
            while paper_id in existing_ids:
                counter += 1
                paper_id = f"{original_id}{chr(96 + counter)}"

            bib["papers"].append({
                "id": paper_id,
                "title": p["title"],
                "authors": p["authors"],
                "year": p["year"],
                "venue": p["venue"],
                "bibtex": "",
                "status": "to-read",
                "relevance": "",
                "notes": f"Found via search: '{topic}'",
                "url": p["url"],
                "doi": p.get("doi", ""),
                "added": datetime.now().strftime("%Y-%m-%d"),
            })
            existing_ids.add(paper_id)
            added_count += 1
            notion_push_paper(p)

    if added_count > 0:
        save_bibliography(bib)
        state = load_state()
        state["work_stats"]["papers_tracked"] = len(bib["papers"])
        save_state(state)

    header = f"RESEARCH: {topic}\n(Searched Semantic Scholar + arXiv)\n\n"
    footer = f"\n\n---\n{added_count} new papers added to bibliography (status: to-read)\nTotal papers tracked: {len(bib['papers'])}"
    full_message = header + result + footer

    print(full_message)
    send_telegram(full_message)
    log_entry(f"[RESEARCH] {topic}\n{result}\n{footer}")


def cmd_bibtex(args):
    title = args.title
    authors = args.authors
    year = args.year
    venue = args.venue

    system_prompt = """Generate a valid BibTeX entry for the given paper.
Use a sensible citation key (first author's last name + year).
Determine the correct entry type (@article, @inproceedings, @book, etc.) from the venue.
Output ONLY the BibTeX entry, nothing else."""

    user_message = f"Title: {title}\nAuthors: {authors}\nYear: {year}\nVenue: {venue}"

    print(f"Generating BibTeX for: {title}...")
    bibtex = call_claude(system_prompt, user_message, max_tokens=500)

    bib = load_bibliography()

    key_base = authors.split(",")[0].strip().split()[-1].lower() + str(year)
    existing_ids = {p["id"] for p in bib.get("papers", [])}
    paper_id = key_base
    counter = 1
    while paper_id in existing_ids:
        counter += 1
        paper_id = f"{key_base}{chr(96 + counter)}"

    paper = {
        "id": paper_id,
        "title": title,
        "authors": authors,
        "year": year,
        "venue": venue,
        "bibtex": bibtex.strip(),
        "status": "to-read",
        "relevance": "",
        "notes": "",
        "added": datetime.now().strftime("%Y-%m-%d"),
    }

    bib["papers"].append(paper)
    save_bibliography(bib)

    state = load_state()
    state["work_stats"]["papers_tracked"] = len(bib["papers"])
    save_state(state)

    output = f"Added to bibliography [{paper_id}]:\n{bibtex.strip()}\n\nStatus: to-read | Total papers: {len(bib['papers'])}"
    print(output)
    log_entry(f"[BIBTEX] {paper_id}\n{bibtex.strip()}")


def cmd_papers(args):
    bib = load_bibliography()
    papers = bib.get("papers", [])

    if not papers:
        print("No papers in bibliography yet. Use 'arbiter.py bibtex' to add one.")
        return

    status_filter = args.status if hasattr(args, "status") and args.status else None

    if status_filter:
        papers = [p for p in papers if p.get("status") == status_filter]

    by_status = {}
    for p in papers:
        s = p.get("status", "unknown")
        by_status.setdefault(s, []).append(p)

    print(f"Bibliography — {len(papers)} papers\n")

    status_order = ["to-find", "to-read", "read", "cited"]
    for status in status_order:
        group = by_status.pop(status, [])
        if not group:
            continue
        print(f"  [{status.upper()}]")
        for p in group:
            print(f"    [{p['id']}] {p['title']} ({p['authors']}, {p['year']})")
            if p.get("relevance"):
                print(f"           Relevance: {p['relevance']}")
        print()

    for status, group in by_status.items():
        print(f"  [{status.upper()}]")
        for p in group:
            print(f"    [{p['id']}] {p['title']} ({p['authors']}, {p['year']})")
        print()


def cmd_summarize(args):
    abstract_text = " ".join(args.text)
    status = read_status()

    system_prompt = """You are Arbiter, summarizing a paper for a Master's thesis on:
"Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications"

Given a paper's abstract or key findings:
1. Produce a 2-3 sentence summary suitable for the Related Work section
2. Explain how it connects to the thesis argument (config-driven onboarding)
3. Suggest which thesis section should cite this paper
4. Rate relevance: HIGH / MEDIUM / LOW

Write in academic English, third person."""

    user_message = f"Summarize this for my thesis:\n\n{abstract_text}"

    print("Summarizing paper...")
    summary = call_claude(system_prompt, user_message, model=MODEL_SONNET, max_tokens=1000)

    output = f"PAPER SUMMARY\n\n{summary}"
    print(output)
    send_telegram(output)
    log_entry(f"[SUMMARIZE]\n{summary}")


def cmd_related(args):
    paper_title = " ".join(args.title)
    bib = load_bibliography()

    print(f"Searching for papers related to: {paper_title}...")
    papers = search_papers(paper_title, limit=10)

    existing_titles = {p["title"].lower() for p in bib.get("papers", [])}
    papers = [p for p in papers if p["title"].lower() not in existing_titles]

    if not papers:
        print("No new related papers found online.")
        return

    papers_context = "REAL PAPERS FOUND ONLINE:\n\n"
    for i, p in enumerate(papers, 1):
        papers_context += f"{i}. {p['title']} ({p['authors']}, {p['year']})\n"
        papers_context += f"   Venue: {p['venue']} | URL: {p['url']}\n"
        if p['abstract']:
            papers_context += f"   Abstract: {p['abstract'][:300]}\n"
        papers_context += "\n"

    system_prompt = """You are Arbiter. The student searched for papers related to a specific paper.
Analyze the search results and pick the TOP 5 most relevant for a thesis on:
"Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications"

For each, give: title, why it's relevant (2 sentences), and the URL.
Only use papers from the provided search results."""

    user_message = f"Related to: {paper_title}\n\n{papers_context}"

    result = call_claude(system_prompt, user_message, max_tokens=1500)

    output = f"RELATED TO: {paper_title}\n(Searched Semantic Scholar + arXiv)\n\n{result}"
    print(output)
    send_telegram(output)
    log_entry(f"[RELATED] {paper_title}\n{result}")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — DEADLINES & MILESTONES                               ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_milestones(args):
    state = load_state()
    milestones = state.get("milestones", [])
    today = datetime.now()

    if not milestones:
        print("No milestones defined. Use 'arbiter.py milestone add' to create one.")
        return

    print("MILESTONES\n")

    for m in milestones:
        try:
            mdate = datetime.strptime(m["date"], "%Y-%m-%d")
            days_left = (mdate - today).days
        except (ValueError, KeyError):
            days_left = None

        if m.get("done"):
            icon = "[DONE]"
            detail = ""
        elif days_left is not None and days_left < 0:
            icon = "[OVERDUE]"
            detail = f" — {abs(days_left)} days overdue!"
        elif days_left is not None and days_left == 0:
            icon = "[TODAY]"
            detail = " — due today!"
        elif days_left is not None and days_left <= 7:
            icon = "[SOON]"
            detail = f" — {days_left} days left"
        else:
            icon = "[    ]"
            detail = f" — {days_left} days left" if days_left is not None else ""

        print(f"  {icon} {m['name']} ({m['date']}){detail}")

    print()


def cmd_milestone_add(args):
    name = args.name
    date = args.date

    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        print(f"Invalid date format: {date}. Use YYYY-MM-DD.")
        return

    state = load_state()
    state.setdefault("milestones", []).append({
        "name": name,
        "date": date,
        "done": False,
    })
    save_state(state)
    print(f"Added milestone: {name} ({date})")


def cmd_milestone_done(args):
    name = args.name.lower()
    state = load_state()

    found = False
    for m in state.get("milestones", []):
        if m["name"].lower() == name or name in m["name"].lower():
            m["done"] = True
            found = True
            print(f"Marked as done: {m['name']}")
            break

    if not found:
        print(f"No milestone matching '{args.name}' found.")
        print("Current milestones:")
        for m in state.get("milestones", []):
            if not m.get("done"):
                print(f"  - {m['name']}")
        return

    save_state(state)


def cmd_remind(args):
    state = load_state()
    deadline = get_deadline_info(state)
    upcoming = get_upcoming_milestones(state, days_ahead=7)
    stats = state.get("work_stats", {})
    today = datetime.now().strftime("%Y-%m-%d")

    lines = ["AFTERNOON CHECK-IN\n"]
    lines.append(f"{deadline['phase_label']}")
    lines.append(f"Urgency: {deadline['urgency']}\n")

    already_logged = stats.get("last_update_date") == today
    if already_logged:
        lines.append(f"You already logged progress today. Streak: {stats.get('streak_days', 0)} days.\n")
    else:
        streak = stats.get("streak_days", 0)
        if streak > 0:
            lines.append(f"You haven't logged today yet! Don't break your {streak}-day streak.")
        else:
            lines.append("You haven't logged today yet. Start a streak!")
        lines.append("Run: python arbiter.py update \"what I did today\"\n")

    if upcoming:
        lines.append("Milestones in the next 7 days:")
        for m in upcoming:
            if m["days_left"] < 0:
                lines.append(f"  !! {m['name']} -- OVERDUE by {abs(m['days_left'])} days")
            elif m["days_left"] == 0:
                lines.append(f"  !! {m['name']} -- TODAY")
            else:
                lines.append(f"  -- {m['name']} -- in {m['days_left']} days ({m['date']})")
    else:
        lines.append("No milestones in the next 7 days.")

    message = "\n".join(lines)
    print(message)
    send_telegram(message)


def cmd_meeting(args):
    state = load_state()
    status = read_status()
    deadline = get_deadline_info(state)
    bib = load_bibliography()
    stats = state.get("work_stats", {})

    system_prompt = f"""You are Arbiter, preparing a summary for Anson's advisor meeting.

THESIS: "Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications"
PHASE: {deadline['phase_label']}
URGENCY: {deadline['urgency']}

STATS:
- Updates logged: {stats.get('total_updates', 0)}
- Papers tracked: {len(bib.get('papers', []))}

Generate a meeting preparation document with:
1. PROGRESS SINCE LAST MEETING — summarize recent work from the status file
2. QUESTIONS FOR PROFESSOR — 3-5 specific questions about thesis direction
3. RISKS — flag any blockers or timeline concerns
4. PROPOSED NEXT STEPS — what to focus on until the next meeting

Be specific. Reference actual components and technologies.
Keep it professional but concise — fits on one page."""

    user_message = f"Thesis status:\n{status}\n\nGenerate my meeting prep."

    print("Generating meeting preparation...")
    prep = call_claude(system_prompt, user_message, model=MODEL_SONNET, max_tokens=2000)

    header = f"MEETING PREP — {datetime.now().strftime('%d %B %Y')}\n\n"
    full_message = header + prep

    print(full_message)
    send_telegram(full_message)
    log_entry(f"[MEETING]\n{full_message}")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — CHAPTERS                                              ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_chapter_list(args):
    state = load_state()
    chapters = state.get("chapters", {})

    if not chapters:
        print("No chapters defined.")
        return

    print("CHAPTER PROGRESS\n")
    overall_pct = 0
    for name, ch in chapters.items():
        pct = ch.get("completion", 0)
        overall_pct += pct
        bar_len = 25
        filled = int(bar_len * pct / 100)
        bar = "#" * filled + "-" * (bar_len - filled)
        target = ch.get("target_words", 0)
        updated = ch.get("last_updated") or "never"
        print(f"  {name:<16} [{bar}] {pct:>3}%  (target: {target} words, updated: {updated})")

    if chapters:
        avg = overall_pct / len(chapters)
        print(f"\n  Overall thesis completion: {avg:.0f}%")


def cmd_chapter_set(args):
    name = args.name
    pct = max(0, min(100, args.percent))
    state = load_state()
    chapters = state.get("chapters", {})

    matched = None
    for ch_name in chapters:
        if ch_name.lower() == name.lower() or name.lower() in ch_name.lower():
            matched = ch_name
            break

    if not matched:
        print(f"No chapter matching '{name}'. Available chapters:")
        for ch_name in chapters:
            print(f"  - {ch_name}")
        return

    chapters[matched]["completion"] = pct
    chapters[matched]["last_updated"] = datetime.now().strftime("%Y-%m-%d")
    save_state(state)

    bar_len = 25
    filled = int(bar_len * pct / 100)
    bar = "#" * filled + "-" * (bar_len - filled)
    print(f"Updated: {matched} [{bar}] {pct}%")


def cmd_chapter_add(args):
    state = load_state()
    name = args.name
    target = args.target_words if hasattr(args, "target_words") else 3000
    chapters = state.get("chapters", {})

    if name in chapters:
        print(f"Chapter '{name}' already exists.")
        return

    chapters[name] = {"target_words": target, "completion": 0, "last_updated": None}
    save_state(state)
    print(f"Added chapter: {name} (target: {target} words)")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — ADVISOR MEETING NOTES                                ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_meeting_log(args):
    action = args.action_text
    deadline_str = args.deadline
    try:
        datetime.strptime(deadline_str, "%Y-%m-%d")
    except ValueError:
        print(f"Invalid date format: {deadline_str}. Use YYYY-MM-DD.")
        return

    state = load_state()
    state["advisor_actions"].append({
        "action": action,
        "deadline": deadline_str,
        "logged": datetime.now().strftime("%Y-%m-%d"),
        "done": False,
    })
    save_state(state)
    print(f"Logged advisor action: {action} (due: {deadline_str})")


def cmd_meeting_actions(args):
    state = load_state()
    actions = state.get("advisor_actions", [])
    open_actions = [a for a in actions if not a.get("done")]
    done_actions = [a for a in actions if a.get("done")]

    if not actions:
        print("No advisor actions logged. Use: meeting log \"action\" \"YYYY-MM-DD\"")
        return

    if open_actions:
        print("OPEN ACTION ITEMS\n")
        for a in open_actions:
            days_left = (datetime.strptime(a["deadline"], "%Y-%m-%d") - datetime.now()).days
            urgency = "!!" if days_left <= 3 else ("--" if days_left > 0 else "XX")
            print(f"  {urgency} {a['action']}")
            print(f"     Due: {a['deadline']} ({days_left}d left) | Logged: {a['logged']}")
        print()

    if done_actions:
        print(f"COMPLETED ({len(done_actions)})")
        for a in done_actions:
            print(f"  [DONE] {a['action']}")


def cmd_meeting_done(args):
    search = args.action_text.lower()
    state = load_state()

    found = False
    for a in state.get("advisor_actions", []):
        if not a.get("done") and (search in a["action"].lower()):
            a["done"] = True
            found = True
            print(f"Completed: {a['action']}")
            break

    if not found:
        print(f"No open action matching '{args.action_text}'.")
        open_actions = [a for a in state.get("advisor_actions", []) if not a.get("done")]
        if open_actions:
            print("Open actions:")
            for a in open_actions:
                print(f"  - {a['action']}")
        return

    save_state(state)


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — BURNDOWN & RISK ALERTS                                ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_burndown(args):
    state = load_state()
    deadline_info = get_deadline_info(state)
    stats = state.get("work_stats", {})
    chapters = state.get("chapters", {})
    milestones = [m for m in state.get("milestones", []) if not m.get("done")]

    overall_completion = 0
    if chapters:
        overall_completion = sum(ch.get("completion", 0) for ch in chapters.values()) / len(chapters)

    total_updates = stats.get("total_updates", 0)
    first_update = None
    if LOG_FILE.exists():
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"\[(\d{4}-\d{2}-\d{2})", line)
                if m:
                    first_update = m.group(1)
                    break

    weeks_active = 1
    if first_update:
        start = datetime.strptime(first_update, "%Y-%m-%d")
        weeks_active = max(1, (datetime.now() - start).days / 7)

    updates_per_week = total_updates / weeks_active

    print("BURNDOWN & RISK ANALYSIS\n")
    print(f"Overall thesis completion: {overall_completion:.0f}%")
    print(f"Updates per week (avg): {updates_per_week:.1f}")
    print(f"Days remaining: {deadline_info['days_remaining']}")
    print(f"Weeks remaining: {deadline_info['weeks_remaining']}")
    print()

    remaining_pct = 100 - overall_completion
    weeks_left = deadline_info["weeks_remaining"]
    if weeks_left > 0 and updates_per_week > 0:
        projected_weeks_to_finish = remaining_pct / (overall_completion / max(weeks_active, 1)) if overall_completion > 0 else float("inf")
    else:
        projected_weeks_to_finish = float("inf")

    print("MILESTONE RISK ASSESSMENT")
    for ms in milestones:
        try:
            ms_date = datetime.strptime(ms["date"], "%Y-%m-%d")
            ms_days = (ms_date - datetime.now()).days
        except (ValueError, KeyError):
            continue

        if ms_days < 0:
            risk = "RED -- OVERDUE"
        elif ms_days <= 7 and overall_completion < 50:
            risk = "RED -- at risk, low completion"
        elif ms_days <= 14:
            risk = "YELLOW -- approaching fast"
        else:
            risk = "GREEN -- on track"

        print(f"  {ms['name']} ({ms['date']}): {risk}")

    # Chapter-specific velocity
    print("\nCHAPTER VELOCITY")
    for name, ch in chapters.items():
        pct = ch.get("completion", 0)
        if pct >= 100:
            print(f"  {name:<16} DONE")
        elif pct > 0:
            print(f"  {name:<16} {pct}% complete")
        else:
            print(f"  {name:<16} NOT STARTED")

    # Claude analysis
    context = f"""Overall: {overall_completion:.0f}% complete, {deadline_info['weeks_remaining']} weeks left.
Updates/week: {updates_per_week:.1f}. Streak: {stats.get('streak_days', 0)} days.
Chapters: {json.dumps({n: c.get('completion', 0) for n, c in chapters.items()})}
Milestones remaining: {json.dumps([{'name': m['name'], 'date': m['date']} for m in milestones])}"""

    system_prompt = """You are Arbiter. Analyze the thesis progress and give a 3-4 sentence honest assessment.
Are they on track? What's the biggest risk? What should they do THIS WEEK to stay on pace?
Be specific and direct."""

    analysis = call_claude(system_prompt, context, max_tokens=400)
    print(f"\nASSESSMENT\n{analysis}")
    send_telegram(f"BURNDOWN ANALYSIS\n\nOverall: {overall_completion:.0f}%\nWeeks left: {deadline_info['weeks_remaining']}\n\n{analysis}")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — COSTS                                                 ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_costs(args):
    state = load_state()
    cost_log = state.get("cost_log", {})

    total_in = cost_log.get("total_input_tokens", 0)
    total_out = cost_log.get("total_output_tokens", 0)
    total_cost = cost_log.get("estimated_cost_usd", 0)
    by_model = cost_log.get("by_model", {})

    print("API COST BREAKDOWN\n")
    print(f"Total estimated cost: ${total_cost:.4f}")
    print(f"Total tokens: {total_in:,} input / {total_out:,} output")
    print()

    if by_model:
        print("BY MODEL")
        for model, toks in by_model.items():
            model_short = model.split("-")[1] if "-" in model else model
            pricing = PRICING_PER_MTOK.get(model, {"input": 3.0, "output": 15.0})
            model_cost = (toks["input"] / 1_000_000) * pricing["input"] + (toks["output"] / 1_000_000) * pricing["output"]
            print(f"  {model_short:<10} ${model_cost:.4f}  ({toks['input']:,} in / {toks['output']:,} out)")
        print()

    # Projected monthly cost
    first_update = None
    stats = state.get("work_stats", {})
    if LOG_FILE.exists():
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"\[(\d{4}-\d{2}-\d{2})", line)
                if m:
                    first_update = m.group(1)
                    break
    if first_update and total_cost > 0:
        days_active = max(1, (datetime.now() - datetime.strptime(first_update, "%Y-%m-%d")).days)
        monthly_projection = (total_cost / days_active) * 30
        print(f"Projected monthly: ${monthly_projection:.2f} (based on {days_active} days of usage)")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — LITERATURE GAP ANALYSIS                               ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_research_gaps(args):
    bib = load_bibliography()
    status = read_status()
    papers = bib.get("papers", [])

    papers_summary = ""
    for p in papers:
        papers_summary += f"- {p['title']} ({p.get('authors', '')}, {p.get('year', '')})\n"
        if p.get("relevance"):
            papers_summary += f"  Relevance: {p['relevance']}\n"

    if not papers:
        papers_summary = "[No papers in bibliography yet.]"

    system_prompt = """You are Arbiter, a research advisor for a Master's thesis on:
"Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications"

Core argument: Configuration-driven onboarding rather than pipeline modification.
Technology stack: NVIDIA Isaac Sim / Omniverse, Azure ADX/Synapse/ADLS/ADF, KQL, PySpark, OpenUSD.

Analyze the student's existing bibliography and identify 3-5 GAPS — topics or areas that are NOT yet
covered but SHOULD be for a comprehensive thesis. For each gap:
1. Name the missing topic area
2. Explain why it's important for this thesis (1-2 sentences)
3. Suggest a specific search query to find papers on this topic

Output format:
GAP 1: [Topic]
Why: [Explanation]
Search: [Query]

Be specific to this thesis, not generic."""

    user_message = f"Current bibliography ({len(papers)} papers):\n{papers_summary}\n\nThesis context:\n{status}"

    print(f"Analyzing bibliography for gaps ({len(papers)} papers tracked)...")
    analysis = call_claude(system_prompt, user_message, model=MODEL_SONNET, max_tokens=2000)
    print(f"\nLITERATURE GAP ANALYSIS\n\n{analysis}\n")

    # Extract search queries and auto-search
    queries = re.findall(r'Search:\s*["\']?(.+?)["\']?\s*$', analysis, re.MULTILINE)
    if queries:
        print(f"\nAuto-searching {len(queries)} gap queries...\n")
        total_added = 0
        for query in queries[:3]:
            print(f"--- Searching: {query}")
            found = search_papers(query.strip(), limit=5)
            existing_titles = {p["title"].lower() for p in bib.get("papers", [])}
            for p in found:
                if p["title"].lower() not in existing_titles:
                    key_base = p["authors"].split(",")[0].strip().split()[-1].lower() if p["authors"] else "unknown"
                    paper_id = f"{key_base}{p['year'] or ''}"
                    existing_ids = {pp["id"] for pp in bib["papers"]}
                    while paper_id in existing_ids:
                        paper_id += "b"
                    bib["papers"].append({
                        "id": paper_id, "title": p["title"], "authors": p["authors"],
                        "year": p["year"], "venue": p["venue"], "bibtex": "",
                        "status": "to-read", "relevance": f"Gap fill: {query}",
                        "notes": "", "url": p["url"], "doi": p.get("doi", ""),
                        "added": datetime.now().strftime("%Y-%m-%d"),
                    })
                    existing_ids.add(paper_id)
                    existing_titles.add(p["title"].lower())
                    total_added += 1
                    notion_push_paper(p)
            time.sleep(1)

        if total_added > 0:
            save_bibliography(bib)
            state = load_state()
            state["work_stats"]["papers_tracked"] = len(bib["papers"])
            save_state(state)
            print(f"\n{total_added} new papers added to bibliography from gap analysis.")

    full_msg = f"LITERATURE GAP ANALYSIS\n\n{analysis}"
    send_telegram(full_msg)
    log_entry(f"[RESEARCH GAPS]\n{analysis}")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — RESEARCH MONITOR (WATCHLIST)                          ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_watch_list(args):
    state = load_state()
    monitor = state.get("research_monitor", {})
    topics = monitor.get("topics", [])
    last_run = monitor.get("last_run") or "never"

    if not topics:
        print("No watched topics. Use: watch add \"topic\"")
        return

    print(f"RESEARCH WATCHLIST (last run: {last_run})\n")
    for i, topic in enumerate(topics, 1):
        print(f"  {i}. {topic}")
    print(f"\n{len(monitor.get('seen_ids', []))} papers seen so far.")


def cmd_watch_add(args):
    topic = " ".join(args.topic)
    state = load_state()
    monitor = state.setdefault("research_monitor", {"topics": [], "seen_ids": [], "last_run": None})

    if topic in monitor["topics"]:
        print(f"Already watching: {topic}")
        return

    monitor["topics"].append(topic)
    save_state(state)
    print(f"Added to watchlist: {topic}")


def cmd_watch_remove(args):
    topic = " ".join(args.topic)
    state = load_state()
    monitor = state.get("research_monitor", {})
    topics = monitor.get("topics", [])

    matched = None
    for t in topics:
        if topic.lower() in t.lower():
            matched = t
            break

    if not matched:
        print(f"No topic matching '{topic}' in watchlist.")
        return

    topics.remove(matched)
    save_state(state)
    print(f"Removed from watchlist: {matched}")


def cmd_watch_run(args):
    state = load_state()
    monitor = state.get("research_monitor", {})
    topics = monitor.get("topics", [])
    seen_ids = set(monitor.get("seen_ids", []))

    if not topics:
        print("No watched topics. Use: watch add \"topic\"")
        return

    bib = load_bibliography()
    existing_titles = {p["title"].lower() for p in bib.get("papers", [])}
    all_new = []

    print(f"Running {len(topics)} watched searches...\n")
    for topic in topics:
        print(f"  Searching: {topic}")
        found = search_papers(topic, limit=8)
        new_papers = []
        for p in found:
            title_key = p["title"].lower().strip()
            if title_key not in existing_titles and title_key not in seen_ids:
                new_papers.append(p)
                seen_ids.add(title_key)
                existing_titles.add(title_key)
        if new_papers:
            all_new.extend([(topic, p) for p in new_papers])
        print(f"    Found {len(new_papers)} new papers")
        time.sleep(1)

    monitor["seen_ids"] = list(seen_ids)
    monitor["last_run"] = datetime.now().strftime("%Y-%m-%d")
    save_state(state)

    if not all_new:
        msg = "RESEARCH MONITOR: No new papers found this run."
        print(msg)
        send_telegram(msg)
        return

    # Claude analysis of new papers
    papers_text = ""
    for topic, p in all_new[:15]:
        papers_text += f"[Topic: {topic}] {p['title']} ({p['authors']}, {p['year']})\n"
        if p.get("abstract"):
            papers_text += f"  Abstract: {p['abstract'][:200]}\n"
        papers_text += f"  URL: {p['url']}\n\n"

    system_prompt = """You are Arbiter. New papers were found from the research watchlist.
Pick the TOP 5 most relevant for a thesis on:
"Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications"
For each, give: title, why relevant (1-2 sentences), and URL. Be brief."""

    analysis = call_claude(system_prompt, papers_text, model=MODEL_SONNET, max_tokens=1500)

    # Add new papers to bibliography
    added = 0
    for _, p in all_new:
        key_base = p["authors"].split(",")[0].strip().split()[-1].lower() if p["authors"] else "unknown"
        paper_id = f"{key_base}{p['year'] or ''}"
        existing_ids = {pp["id"] for pp in bib["papers"]}
        while paper_id in existing_ids:
            paper_id += "b"
        bib["papers"].append({
            "id": paper_id, "title": p["title"], "authors": p["authors"],
            "year": p["year"], "venue": p["venue"], "bibtex": "",
            "status": "to-read", "relevance": "", "notes": "Found by watchlist",
            "url": p["url"], "doi": p.get("doi", ""),
            "added": datetime.now().strftime("%Y-%m-%d"),
        })
        existing_ids.add(paper_id)
        added += 1
        notion_push_paper(p)

    if added:
        save_bibliography(bib)
        state = load_state()
        state["work_stats"]["papers_tracked"] = len(bib["papers"])
        save_state(state)

    msg = f"RESEARCH MONITOR REPORT\n\n{len(all_new)} new papers found across {len(topics)} topics.\n{added} added to bibliography.\n\n{analysis}"
    print(msg)
    send_telegram(msg)
    log_entry(f"[WATCH RUN]\n{msg}")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — NOTION SYNC                                          ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_sync(args):
    """Pull paper statuses from Notion back to local bibliography."""
    if not NOTION_TOKEN:
        print("NOTION_TOKEN not set. Cannot sync.")
        return

    print("Syncing from Notion Literature Scout...")

    result = notion_api(f"databases/{NOTION_LITERATURE_DB}/query", {
        "page_size": 100,
    })

    if not result:
        print("Failed to query Notion database.")
        return

    notion_papers = {}
    for page in result.get("results", []):
        props = page.get("properties", {})
        title_prop = props.get("Title", {}).get("title", [])
        title = title_prop[0]["plain_text"] if title_prop else ""
        status_prop = props.get("Status", {}).get("select")
        status = status_prop.get("name", "") if status_prop else ""
        if title:
            notion_papers[title.lower().strip()] = status

    bib = load_bibliography()
    status_map = {
        "Unread": "to-read",
        "Skimmed": "to-read",
        "Read": "read",
        "Cited": "cited",
        "Rejected": "to-find",
    }

    changes = 0
    for paper in bib.get("papers", []):
        title_key = paper["title"].lower().strip()
        if title_key in notion_papers:
            notion_status = notion_papers[title_key]
            local_status = paper.get("status", "")
            mapped = status_map.get(notion_status, local_status)
            if mapped != local_status:
                print(f"  Updated: {paper['title'][:50]}... ({local_status} -> {mapped})")
                paper["status"] = mapped
                changes += 1

    if changes:
        save_bibliography(bib)
        state = load_state()
        state["work_stats"]["papers_read"] = sum(1 for p in bib["papers"] if p.get("status") == "read")
        save_state(state)
        print(f"\n{changes} paper(s) updated from Notion.")
    else:
        print("Everything in sync. No changes needed.")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — WEEKLY DIGEST                                         ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_digest(args):
    state = load_state()
    deadline = get_deadline_info(state)
    stats = state.get("work_stats", {})
    chapters = state.get("chapters", {})
    bib = load_bibliography()

    # Count log entries from this week
    week_updates = 0
    week_start = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d")
    if LOG_FILE.exists():
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            for line in f:
                m = re.match(r"\[(\d{4}-\d{2}-\d{2})", line)
                if m and m.group(1) >= week_start:
                    week_updates += 1

    # Papers added this week
    papers_this_week = sum(
        1 for p in bib.get("papers", [])
        if p.get("added", "") >= week_start
    )

    overall_pct = 0
    if chapters:
        overall_pct = sum(ch.get("completion", 0) for ch in chapters.values()) / len(chapters)

    # Open advisor actions
    open_actions = sum(1 for a in state.get("advisor_actions", []) if not a.get("done"))

    # Cost this week (approximate — we don't track per-day costs)
    cost = state.get("cost_log", {}).get("estimated_cost_usd", 0)

    chapter_summary = ""
    for name, ch in chapters.items():
        pct = ch.get("completion", 0)
        chapter_summary += f"  {name}: {pct}%\n"

    digest_text = f"""WEEKLY DIGEST -- {datetime.now().strftime('%d %B %Y')}

PROGRESS
  Phase: {deadline['phase_label']}
  Urgency: {deadline['urgency']}
  Days remaining: {deadline['days_remaining']}

THIS WEEK
  Log entries: {week_updates}
  Papers added: {papers_this_week}
  Current streak: {stats.get('streak_days', 0)} days (best: {stats.get('best_streak', 0)})
  Total updates: {stats.get('total_updates', 0)}

THESIS COMPLETION: {overall_pct:.0f}%
{chapter_summary}
BIBLIOGRAPHY: {len(bib.get('papers', []))} papers tracked | {sum(1 for p in bib.get('papers', []) if p.get('status') == 'read')} read
OPEN ADVISOR ACTIONS: {open_actions}
API COST (cumulative): ${cost:.4f}"""

    system_prompt = """You are Arbiter. Generate a 3-4 sentence weekly reflection.
What went well? What needs attention next week? One specific suggestion.
Be direct and honest."""

    reflection = call_claude(system_prompt, digest_text, max_tokens=400)

    full_msg = f"{digest_text}\n\nWEEKLY REFLECTION\n{reflection}"
    print(full_msg)
    send_telegram(full_msg)
    log_entry(f"[DIGEST]\n{full_msg}")

    phase_map = {
        "pre-registration": "Pre-Registration",
        "early-writing": "Phase 1: Foundation",
        "deep-writing": "Phase 3: Implementation",
        "crunch": "Phase 5: Polish",
    }
    notion_push_daily_log(
        f"Weekly digest: {week_updates} updates, {papers_this_week} papers, {overall_pct:.0f}% complete",
        phase_map.get(deadline["phase"], "Pre-Registration"),
        deadline["days_remaining"],
    )


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS — TELEGRAM INBOX                                       ║
# ╚══════════════════════════════════════════════════════════════════╝

def handle_telegram_command(command_text):
    """Process a Telegram /command and return response text."""
    parts = command_text.strip().split(None, 1)
    cmd = parts[0].lower().lstrip("/")
    arg = parts[1] if len(parts) > 1 else ""

    import io
    old_stdout = sys.stdout
    sys.stdout = buffer = io.StringIO()

    try:
        if cmd == "status":
            cmd_status(argparse.Namespace())
        elif cmd == "papers":
            cmd_papers(argparse.Namespace(status=None))
        elif cmd == "milestones":
            cmd_milestones(argparse.Namespace())
        elif cmd in ("chapter", "chapters"):
            cmd_chapter_list(argparse.Namespace())
        elif cmd == "costs":
            cmd_costs(argparse.Namespace())
        elif cmd == "burndown":
            cmd_burndown(argparse.Namespace())
        elif cmd == "research" and arg:
            cmd_research(argparse.Namespace(topic=arg.split()))
        elif cmd == "help":
            return ("Available commands:\n/status - Dashboard\n/papers - Bibliography\n"
                    "/milestones - Milestone table\n/chapters - Chapter progress\n"
                    "/costs - API costs\n/burndown - Risk analysis\n"
                    "/research [topic] - Search papers\n"
                    "Or just send text for a progress update.")
        else:
            return None
    finally:
        sys.stdout = old_stdout

    output = buffer.getvalue().strip()
    return output if output else None


def cmd_check_telegram(args):
    """Check Telegram for new messages and process them as updates or commands."""
    state = load_state()
    last_offset = state.get("telegram_offset")

    updates = get_telegram_updates(offset=last_offset)

    if not updates:
        print("No new Telegram messages.")
        return

    messages = []
    commands = []
    new_offset = last_offset

    for update in updates:
        update_id = update.get("update_id", 0)
        msg = update.get("message", {})
        chat_id = str(msg.get("chat", {}).get("id", ""))
        text = msg.get("text", "")

        if chat_id != TELEGRAM_CHAT_ID:
            new_offset = update_id + 1
            continue

        if text.startswith("/"):
            commands.append(text.strip())
        elif text.strip():
            messages.append(text.strip())

        new_offset = update_id + 1

    state["telegram_offset"] = new_offset
    save_state(state)

    # Process commands first
    for cmd_text in commands:
        print(f"Processing command: {cmd_text}")
        response = handle_telegram_command(cmd_text)
        if response:
            send_telegram(response)
        else:
            send_telegram(f"Unknown command: {cmd_text}\nSend /help for available commands.")

    if not messages:
        if commands:
            print(f"Processed {len(commands)} command(s).")
        else:
            print("No update messages found.")
        return

    # Process regular messages as updates
    combined = "\n- ".join(messages)
    if len(messages) > 1:
        combined_text = f"Multiple updates:\n- {combined}"
    else:
        combined_text = messages[0]

    print(f"Processing {len(messages)} message(s) from Telegram...")
    print(f"Content: {combined_text}\n")

    today = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%H:%M")

    stats = state.get("work_stats", {})
    stats["total_updates"] = stats.get("total_updates", 0) + 1
    update_streak(stats, today)

    state["work_stats"] = stats
    save_state(state)

    entry = f"\n### {today}\n- [{timestamp}] {combined_text}\n"
    with open(STATUS_FILE, "a", encoding="utf-8") as f:
        f.write(entry)

    deadline = get_deadline_info(state)
    system_prompt = """You are Arbiter, a thesis advisor. The student sent you their progress update via Telegram.
Give a 2-3 sentence response: acknowledge what was done, and suggest what to prioritize next.
Be brief and encouraging."""

    user_message = f"Today I did: {combined_text}\n\nDeadline: {deadline['phase_label']} | {deadline['urgency']}\nStreak: {stats['streak_days']} days"

    reflection = call_claude(system_prompt, user_message, max_tokens=300)

    streak_msg = get_streak_message(stats)
    reply = f"Got your update!\n\n{combined_text}\n\n{streak_msg}\nUpdates: {stats['total_updates']}\n\n{reflection}"
    print(reply)
    send_telegram(reply)
    log_entry(f"[TELEGRAM UPDATE] {combined_text}\n[REFLECTION] {reflection}")

    phase_map = {
        "pre-registration": "Pre-Registration",
        "early-writing": "Phase 1: Foundation",
        "deep-writing": "Phase 3: Implementation",
        "crunch": "Phase 5: Polish",
    }
    notion_push_daily_log(
        combined_text,
        phase_map.get(deadline["phase"], "Pre-Registration"),
        deadline["days_remaining"],
    )


# ╔══════════════════════════════════════════════════════════════════╗
# ║  CLI PARSER                                                      ║
# ╚══════════════════════════════════════════════════════════════════╝

def build_parser():
    parser = argparse.ArgumentParser(
        prog="arbiter",
        description="Arbiter — Thesis Agent v2 for work tracking, literature finding, and deadline management.",
    )

    sub = parser.add_subparsers(dest="command")

    # Work tracking
    sub.add_parser("briefing", help="Morning briefing with 3 actionable tasks")
    p_update = sub.add_parser("update", help="Log today's progress")
    p_update.add_argument("text", nargs="+", help="What you did")
    sub.add_parser("status", help="Deadline countdown + work metrics")
    sub.add_parser("weekly", help="Weekly plan with specific goals")
    p_log = sub.add_parser("log", help="Show recent log entries")
    p_log.add_argument("-n", type=int, default=5, help="Number of entries to show")

    # Chapters
    p_chapter = sub.add_parser("chapter", help="Chapter progress tracking")
    chapter_sub = p_chapter.add_subparsers(dest="action")
    chapter_sub.add_parser("list", help="Show chapter progress")
    p_ch_set = chapter_sub.add_parser("set", help="Set chapter completion %")
    p_ch_set.add_argument("name", help="Chapter name (partial match)")
    p_ch_set.add_argument("percent", type=int, help="Completion percentage (0-100)")
    p_ch_add = chapter_sub.add_parser("add", help="Add a custom chapter")
    p_ch_add.add_argument("name", help="Chapter name")
    p_ch_add.add_argument("--target-words", type=int, default=3000, help="Target word count")

    # Literature
    p_research = sub.add_parser("research", help="Research a topic or analyze gaps")
    p_research.add_argument("topic", nargs="+", help="Topic to research, or 'gaps' for gap analysis")
    p_bibtex = sub.add_parser("bibtex", help="Generate and store a BibTeX entry")
    p_bibtex.add_argument("title", help="Paper title")
    p_bibtex.add_argument("authors", help="Authors (comma-separated)")
    p_bibtex.add_argument("year", type=int, help="Publication year")
    p_bibtex.add_argument("venue", help="Journal or conference name")
    p_papers = sub.add_parser("papers", help="List bibliography")
    p_papers.add_argument("--status", choices=["to-find", "to-read", "read", "cited"], help="Filter by status")
    p_summarize = sub.add_parser("summarize", help="Summarize a paper for thesis")
    p_summarize.add_argument("text", nargs="+", help="Abstract or key findings text")
    p_related = sub.add_parser("related", help="Find related papers")
    p_related.add_argument("title", nargs="+", help="Paper title to find related work for")

    # Research watchlist
    p_watch = sub.add_parser("watch", help="Research topic watchlist")
    watch_sub = p_watch.add_subparsers(dest="action")
    watch_sub.add_parser("list", help="Show watched topics")
    p_w_add = watch_sub.add_parser("add", help="Add a topic to watch")
    p_w_add.add_argument("topic", nargs="+", help="Topic to watch")
    p_w_remove = watch_sub.add_parser("remove", help="Remove a watched topic")
    p_w_remove.add_argument("topic", nargs="+", help="Topic to remove")
    watch_sub.add_parser("run", help="Run all watched searches")

    # Milestones
    sub.add_parser("milestones", help="Show all milestones with status")
    p_milestone = sub.add_parser("milestone", help="Manage milestones")
    milestone_sub = p_milestone.add_subparsers(dest="action")
    p_ms_add = milestone_sub.add_parser("add", help="Add a milestone")
    p_ms_add.add_argument("name", help="Milestone name")
    p_ms_add.add_argument("date", help="Due date (YYYY-MM-DD)")
    p_ms_done = milestone_sub.add_parser("done", help="Mark milestone as done")
    p_ms_done.add_argument("name", help="Milestone name (partial match)")

    # Deadline management
    sub.add_parser("remind", help="Send Telegram reminder of upcoming deadlines")
    sub.add_parser("burndown", help="Pace analysis and risk alerts")

    # Meeting
    p_meeting = sub.add_parser("meeting", help="Advisor meeting prep and action tracking")
    meeting_sub = p_meeting.add_subparsers(dest="action")
    meeting_sub.add_parser("prep", help="Generate advisor meeting prep")
    p_mt_log = meeting_sub.add_parser("log", help="Log an advisor action item")
    p_mt_log.add_argument("action_text", help="Action item description")
    p_mt_log.add_argument("deadline", help="Due date (YYYY-MM-DD)")
    meeting_sub.add_parser("actions", help="Show open action items")
    p_mt_done = meeting_sub.add_parser("done", help="Mark an action item complete")
    p_mt_done.add_argument("action_text", help="Action text (partial match)")

    # Notion sync
    sub.add_parser("sync", help="Bidirectional sync with Notion")

    # Digest & costs
    sub.add_parser("digest", help="Weekly digest report")
    sub.add_parser("costs", help="API cost breakdown")

    # Telegram inbox
    sub.add_parser("check-telegram", help="Check Telegram for messages and process as updates/commands")

    sub.add_parser("help", help="Show help")

    return parser


# ╔══════════════════════════════════════════════════════════════════╗
# ║  MAIN                                                            ║
# ╚══════════════════════════════════════════════════════════════════╝

def main():
    setup_network()
    parser = build_parser()

    if len(sys.argv) == 1:
        cmd_briefing(argparse.Namespace())
        return

    args = parser.parse_args()

    dispatch = {
        "briefing": cmd_briefing,
        "update": cmd_update,
        "status": cmd_status,
        "weekly": cmd_weekly,
        "log": cmd_log,
        "bibtex": cmd_bibtex,
        "papers": cmd_papers,
        "summarize": cmd_summarize,
        "related": cmd_related,
        "milestones": cmd_milestones,
        "remind": cmd_remind,
        "check-telegram": cmd_check_telegram,
        "sync": cmd_sync,
        "burndown": cmd_burndown,
        "digest": cmd_digest,
        "costs": cmd_costs,
        "help": lambda a: parser.print_help(),
    }

    # Handle subcommand groups
    if args.command == "research":
        topic = " ".join(args.topic)
        if topic.lower() == "gaps":
            cmd_research_gaps(args)
        else:
            cmd_research(args)
    elif args.command == "milestone":
        if args.action == "add":
            cmd_milestone_add(args)
        elif args.action == "done":
            cmd_milestone_done(args)
        else:
            parser.parse_args(["milestone", "--help"])
    elif args.command == "chapter":
        if args.action == "list" or args.action is None:
            cmd_chapter_list(args)
        elif args.action == "set":
            cmd_chapter_set(args)
        elif args.action == "add":
            cmd_chapter_add(args)
        else:
            parser.parse_args(["chapter", "--help"])
    elif args.command == "meeting":
        if args.action == "log":
            cmd_meeting_log(args)
        elif args.action == "actions":
            cmd_meeting_actions(args)
        elif args.action == "done":
            cmd_meeting_done(args)
        else:
            cmd_meeting(args)
    elif args.command == "watch":
        if args.action == "add":
            cmd_watch_add(args)
        elif args.action == "remove":
            cmd_watch_remove(args)
        elif args.action == "run":
            cmd_watch_run(args)
        else:
            cmd_watch_list(args)
    elif args.command in dispatch:
        dispatch[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
