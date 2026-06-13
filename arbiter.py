"""
Arbiter — Thesis Agent
======================
An AI-powered thesis assistant for work tracking, literature finding,
and deadline management. Zero pip installs — stdlib only.

Usage:
    python arbiter.py                              Morning briefing
    python arbiter.py status                       Deadline + work metrics
    python arbiter.py update "what I did"           Log progress
    python arbiter.py weekly                       Weekly plan
    python arbiter.py log                          Show recent log entries

    python arbiter.py research "topic"             Research suggestions
    python arbiter.py bibtex "Title" "Authors" Year "Venue"
    python arbiter.py papers                       List bibliography
    python arbiter.py summarize "abstract text"    Summarize for thesis
    python arbiter.py related "paper title"        Find related papers

    python arbiter.py milestones                   Show all milestones
    python arbiter.py milestone add "name" "YYYY-MM-DD"
    python arbiter.py milestone done "name"
    python arbiter.py remind                       Telegram deadline reminder
    python arbiter.py meeting                      Advisor meeting prep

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

def load_state():
    if not STATE_FILE.exists():
        return {
            "thesis": {"registration_date": "2026-07-15", "duration_weeks": 20},
            "milestones": [],
            "work_stats": {
                "total_updates": 0,
                "streak_days": 0,
                "last_update_date": None,
                "papers_tracked": 0,
                "papers_read": 0,
            },
        }
    with open(STATE_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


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

def log_cost(model, tokens_in, tokens_out):
    _cost_this_session["input_tokens"] += tokens_in
    _cost_this_session["output_tokens"] += tokens_out
    _cost_this_session["calls"] += 1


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

    system_prompt = f"""You are Arbiter, Anson's thesis planning agent. Be direct, specific, and actionable.

DEADLINE INFO:
- {deadline['phase_label']}
- Submission deadline: {deadline['deadline']}
- Days remaining: {deadline['days_remaining']}
- Weeks remaining: {deadline['weeks_remaining']}
- Urgency: {deadline['urgency']}
{milestone_text}
WORK STATS:
- Total progress updates: {stats.get('total_updates', 0)}
- Current streak: {stats.get('streak_days', 0)} days
- Papers tracked: {stats.get('papers_tracked', 0)} | Read: {stats.get('papers_read', 0)}

PHASE GUIDANCE: {phase_guidance.get(deadline['phase'], '')}

RULES:
- Give EXACTLY 3 specific tasks for today with time estimates
- Each task must reference actual components (not generic "work on thesis")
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


def cmd_update(args):
    update_text = " ".join(args.text)
    state = load_state()
    today = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%H:%M")

    stats = state.get("work_stats", {})
    stats["total_updates"] = stats.get("total_updates", 0) + 1

    last_date = stats.get("last_update_date")
    if last_date == today:
        pass
    elif last_date:
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        if last_date == yesterday:
            stats["streak_days"] = stats.get("streak_days", 0) + 1
        else:
            stats["streak_days"] = 1
    else:
        stats["streak_days"] = 1

    stats["last_update_date"] = today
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

    reply = f"Logged for {today}:\n{update_text}\n\nStreak: {stats['streak_days']} days | Total updates: {stats['total_updates']}\n\n{reflection}"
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
|  Current streak: {str(stats.get('streak_days', 0)) + ' days':<36} |
|  Papers tracked: {str(papers_total):<35} |
|  Papers read: {str(papers_read):<38} |
|  Milestones: {milestones_done}/{milestones_total} completed{' '*(33-len(f'{milestones_done}/{milestones_total} completed'))} |
+------------------------------------------------------+
""")

    upcoming = get_upcoming_milestones(state, days_ahead=30)
    if upcoming:
        print("Upcoming milestones:")
        for m in upcoming:
            status_icon = "!!" if m["days_left"] <= 3 else "--"
            if m["days_left"] < 0:
                print(f"  {status_icon} {m['name']} — OVERDUE by {abs(m['days_left'])} days")
            elif m["days_left"] == 0:
                print(f"  {status_icon} {m['name']} — TODAY")
            else:
                print(f"  {status_icon} {m['name']} — in {m['days_left']} days ({m['date']})")
        print()

    if _cost_this_session["calls"] > 0:
        print(f"Session API calls: {_cost_this_session['calls']} | Tokens: {_cost_this_session['input_tokens']} in / {_cost_this_session['output_tokens']} out")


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
# ║  COMMANDS — TELEGRAM INBOX                                       ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_check_telegram(args):
    """Check Telegram for new messages and process them as updates."""
    state = load_state()
    last_offset = state.get("telegram_offset")

    updates = get_telegram_updates(offset=last_offset)

    if not updates:
        print("No new Telegram messages.")
        return

    messages = []
    new_offset = last_offset

    for update in updates:
        update_id = update.get("update_id", 0)
        msg = update.get("message", {})
        chat_id = str(msg.get("chat", {}).get("id", ""))
        text = msg.get("text", "")

        # Only process messages from the configured chat
        if chat_id != TELEGRAM_CHAT_ID:
            new_offset = update_id + 1
            continue

        # Skip bot commands that aren't updates
        if text.startswith("/"):
            new_offset = update_id + 1
            continue

        if text.strip():
            messages.append(text.strip())

        new_offset = update_id + 1

    # Save new offset so we don't reprocess these messages
    state["telegram_offset"] = new_offset
    save_state(state)

    if not messages:
        print("No update messages found (only commands or other chats).")
        return

    # Combine all messages into one update
    combined = "\n- ".join(messages)
    if len(messages) > 1:
        combined_text = f"Multiple updates:\n- {combined}"
    else:
        combined_text = messages[0]

    print(f"Processing {len(messages)} message(s) from Telegram...")
    print(f"Content: {combined_text}\n")

    # Process as a regular update
    today = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%H:%M")

    stats = state.get("work_stats", {})
    stats["total_updates"] = stats.get("total_updates", 0) + 1

    last_date = stats.get("last_update_date")
    if last_date == today:
        pass
    elif last_date:
        yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
        if last_date == yesterday:
            stats["streak_days"] = stats.get("streak_days", 0) + 1
        else:
            stats["streak_days"] = 1
    else:
        stats["streak_days"] = 1

    stats["last_update_date"] = today
    state["work_stats"] = stats
    save_state(state)

    # Append to thesis_status.md
    entry = f"\n### {today}\n- [{timestamp}] {combined_text}\n"
    with open(STATUS_FILE, "a", encoding="utf-8") as f:
        f.write(entry)

    # Get Claude's reflection
    deadline = get_deadline_info(state)
    system_prompt = """You are Arbiter, a thesis advisor. The student sent you their progress update via Telegram.
Give a 2-3 sentence response: acknowledge what was done, and suggest what to prioritize next.
Be brief and encouraging."""

    user_message = f"Today I did: {combined_text}\n\nDeadline: {deadline['phase_label']} | {deadline['urgency']}\nStreak: {stats['streak_days']} days"

    reflection = call_claude(system_prompt, user_message, max_tokens=300)

    reply = f"Got your update!\n\n{combined_text}\n\nStreak: {stats['streak_days']} days | Updates: {stats['total_updates']}\n\n{reflection}"
    print(reply)
    send_telegram(reply)
    log_entry(f"[TELEGRAM UPDATE] {combined_text}\n[REFLECTION] {reflection}")

    deadline = get_deadline_info(state)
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
        description="Arbiter — Thesis Agent for work tracking, literature finding, and deadline management.",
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

    # Literature
    p_research = sub.add_parser("research", help="Research a topic")
    p_research.add_argument("topic", nargs="+", help="Topic to research")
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
    sub.add_parser("meeting", help="Generate advisor meeting prep")

    # Telegram inbox
    sub.add_parser("check-telegram", help="Check Telegram for messages and process as updates")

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
        "research": cmd_research,
        "bibtex": cmd_bibtex,
        "papers": cmd_papers,
        "summarize": cmd_summarize,
        "related": cmd_related,
        "milestones": cmd_milestones,
        "remind": cmd_remind,
        "meeting": cmd_meeting,
        "check-telegram": cmd_check_telegram,
        "help": lambda a: parser.print_help(),
    }

    if args.command == "milestone":
        if args.action == "add":
            cmd_milestone_add(args)
        elif args.action == "done":
            cmd_milestone_done(args)
        else:
            parser.parse_args(["milestone", "--help"])
    elif args.command in dispatch:
        dispatch[args.command](args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
