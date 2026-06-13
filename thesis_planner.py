"""
Thesis Planner Agent
====================
A daily thesis planning assistant that runs as a simple Python script.
Zero pip installs required — uses only Python standard library.

Usage:
    python thesis_planner.py                        → Morning briefing (scheduled via Task Scheduler)
    python thesis_planner.py research "topic"       → Research a specific topic
    python thesis_planner.py update "what I did"    → Log today's progress
    python thesis_planner.py status                 → Show deadline countdown

Setup:
    1. Set environment variables (see CONFIG section below)
    2. Edit thesis_status.md with your current status
    3. Schedule morning briefing via Windows Task Scheduler

Author: Anson
"""

import urllib.request
import urllib.error
import json
import sys
import os
import ssl
from datetime import datetime, timedelta
from pathlib import Path

# ╔══════════════════════════════════════════════════════════════════╗
# ║  CONFIG — Set these as environment variables or edit below      ║
# ╚══════════════════════════════════════════════════════════════════╝

# Anthropic API
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
MODEL = "claude-haiku-4-5-20251001"  # cheap & fast for daily briefings

# Telegram Bot
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")

# Thesis timeline
THESIS_REGISTRATION_DATE = "2026-07-15"   # when you register
THESIS_WEEKS = 20                          # weeks after registration
# Deadline is auto-calculated: registration + 20 weeks

# File paths (adjust to your system)
SCRIPT_DIR = Path(__file__).parent
STATUS_FILE = SCRIPT_DIR / "thesis_status.md"
LOG_FILE = SCRIPT_DIR / "thesis_log.txt"  # backup log of all briefings

# Corporate proxy (Schaeffler) — set to "" to disable
PROXY = os.environ.get("HTTPS_PROXY", "")
# If you need the proxy, set: HTTPS_PROXY=http://127.0.0.1:9000


# ╔══════════════════════════════════════════════════════════════════╗
# ║  CORE FUNCTIONS                                                  ║
# ╚══════════════════════════════════════════════════════════════════╝

def setup_network():
    """Configure urllib for corporate proxy and SSL bypass."""
    # Create SSL context that skips corporate certificate verification
    # (Schaeffler SSL inspection replaces certs with their own CA)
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


def get_deadline_info():
    """Calculate thesis deadline and days remaining."""
    reg_date = datetime.strptime(THESIS_REGISTRATION_DATE, "%Y-%m-%d")
    deadline = reg_date + timedelta(weeks=THESIS_WEEKS)
    today = datetime.now()
    days_to_deadline = (deadline - today).days
    days_to_registration = (reg_date - today).days
    weeks_remaining = days_to_deadline / 7

    if days_to_registration > 0:
        phase = f"PRE-REGISTRATION: {days_to_registration} days until registration"
    else:
        phase = f"POST-REGISTRATION: {days_to_deadline} days ({weeks_remaining:.1f} weeks) until submission"

    if weeks_remaining > 15:
        urgency = "🟢 GREEN — good runway, build momentum"
    elif weeks_remaining > 8:
        urgency = "🟡 YELLOW — time to write seriously"
    elif weeks_remaining > 4:
        urgency = "🟠 ORANGE — crunch time, prioritize ruthlessly"
    else:
        urgency = "🔴 RED — final sprint, no new features"

    return {
        "deadline": deadline.strftime("%d %B %Y"),
        "days_remaining": days_to_deadline,
        "weeks_remaining": round(weeks_remaining, 1),
        "days_to_registration": days_to_registration,
        "phase": phase,
        "urgency": urgency,
    }


def read_status():
    """Read the thesis status markdown file."""
    if not STATUS_FILE.exists():
        return "[No thesis_status.md found. Create one in the script directory.]"
    with open(STATUS_FILE, "r", encoding="utf-8") as f:
        return f.read()


def call_claude(system_prompt, user_message, max_tokens=1500):
    """Call the Anthropic Messages API. Returns the text response."""
    if not ANTHROPIC_API_KEY:
        print("ERROR: ANTHROPIC_API_KEY not set.")
        print("Set it: set ANTHROPIC_API_KEY=sk-ant-...")
        sys.exit(1)

    payload = json.dumps({
        "model": MODEL,
        "max_tokens": max_tokens,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_message}],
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
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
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
    """Send a message via Telegram Bot API."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print("Telegram not configured. Printing to console instead.\n")
        print(message)
        return

    # Telegram has a 4096 char limit per message — split if needed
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
                    # Retry without Markdown if parse fails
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
            print("Falling back to console output:\n")
            print(chunk)


def log_briefing(briefing):
    """Append briefing to local log file for history."""
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(f"\n{'='*60}\n")
        f.write(f"[{timestamp}]\n")
        f.write(f"{'='*60}\n")
        f.write(briefing + "\n")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  COMMANDS                                                        ║
# ╚══════════════════════════════════════════════════════════════════╝

def cmd_briefing():
    """Generate and send the morning briefing."""
    status = read_status()
    deadline = get_deadline_info()
    today = datetime.now().strftime("%A, %d %B %Y")

    system_prompt = f"""You are Anson's thesis planning agent. Be direct, specific, and actionable.

DEADLINE INFO:
- {deadline['phase']}
- Submission deadline: {deadline['deadline']}
- Days remaining: {deadline['days_remaining']}
- Weeks remaining: {deadline['weeks_remaining']}
- Urgency: {deadline['urgency']}

RULES:
- Give EXACTLY 3 specific tasks for today with time estimates
- Each task must reference actual components (not "work on thesis")
- Include 1 thing NOT to waste time on today
- Suggest 1 specific research paper topic or direction to explore
- End with 1 sentence of honest motivation
- Keep it SHORT and scannable — this goes to Telegram
- Use simple text formatting (no HTML, minimal markdown)"""

    user_message = f"""Today is {today}.

Here is my current thesis status:

{status}

Give me my morning briefing."""

    print(f"Generating briefing for {today}...")
    briefing = call_claude(system_prompt, user_message)

    # Add header
    header = f"📚 THESIS BRIEFING — {today}\n⏳ {deadline['phase']}\n{deadline['urgency']}\n\n"
    full_message = header + briefing

    # Send to Telegram
    send_telegram(full_message)

    # Save to local log
    log_briefing(full_message)

    print("Briefing sent successfully.")


def cmd_research(topic):
    """Ask Claude to suggest research directions on a topic."""
    status = read_status()

    system_prompt = """You are a research assistant for a Master's thesis on:
"Design and Prototype-Based Evaluation of an Agnostic Data Layer for Industrial Metaverse Applications"

The core argument is: configuration-driven onboarding rather than pipeline modification.

When researching a topic:
1. Suggest 5 specific papers or research directions to explore
2. For each, explain WHY it's relevant to this specific thesis
3. Suggest specific search queries for IEEE Xplore, ACM DL, Google Scholar
4. Identify which thesis chapter each finding would support
5. Flag any counter-arguments or alternative approaches to be aware of

Be specific. Use real conference names (IEEEVR, ISMAR, IoTDI, SII, etc.) and journal names."""

    user_message = f"""Research topic: {topic}

My current thesis context:
{status}

Find relevant research directions and suggest specific papers to look for."""

    print(f"Researching: {topic}...")
    result = call_claude(system_prompt, user_message, max_tokens=2000)

    # Send to Telegram and console
    header = f"🔬 RESEARCH: {topic}\n\n"
    full_message = header + result
    send_telegram(full_message)
    log_briefing(full_message)
    print("Research suggestions sent.")


def cmd_update(update_text):
    """Append a daily log entry to thesis_status.md."""
    today = datetime.now().strftime("%Y-%m-%d")
    timestamp = datetime.now().strftime("%H:%M")

    entry = f"\n### {today}\n- [{timestamp}] {update_text}\n"

    # Append to the Daily Log section of thesis_status.md
    with open(STATUS_FILE, "a", encoding="utf-8") as f:
        f.write(entry)

    print(f"Logged: {update_text}")

    # Also ask Claude for a quick reflection
    system_prompt = """You are a thesis advisor. The student just told you what they did today. 
Give a 2-3 sentence response: acknowledge what was done, and suggest what to prioritize tomorrow.
Be brief — this is an evening check-in, not a full briefing."""

    deadline = get_deadline_info()
    user_message = f"""Today I did: {update_text}

Deadline info: {deadline['phase']} | {deadline['urgency']}"""

    reflection = call_claude(system_prompt, user_message, max_tokens=300)

    reply = f"✅ Logged for {today}:\n{update_text}\n\n💬 {reflection}"
    send_telegram(reply)
    print("Update logged and reflection sent.")


def cmd_status():
    """Print deadline countdown to console."""
    deadline = get_deadline_info()
    print(f"""
╔══════════════════════════════════════════════╗
║  THESIS DEADLINE TRACKER                     ║
╠══════════════════════════════════════════════╣
║  {deadline['phase']:<44}║
║  Deadline: {deadline['deadline']:<34}║
║  Days remaining: {str(deadline['days_remaining']):<28}║
║  Weeks remaining: {str(deadline['weeks_remaining']):<27}║
║  {deadline['urgency']:<44}║
╚══════════════════════════════════════════════╝
""")


# ╔══════════════════════════════════════════════════════════════════╗
# ║  MAIN                                                            ║
# ╚══════════════════════════════════════════════════════════════════╝

def print_help():
    print("""
Thesis Planner Agent
====================

Usage:
    python thesis_planner.py                        Morning briefing (default)
    python thesis_planner.py research "topic"       Research a topic
    python thesis_planner.py update "what I did"    Log today's progress
    python thesis_planner.py status                 Show deadline countdown
    python thesis_planner.py help                   Show this message

Environment Variables:
    ANTHROPIC_API_KEY     Your Anthropic API key (required)
    TELEGRAM_BOT_TOKEN    Telegram bot token (optional, falls back to console)
    TELEGRAM_CHAT_ID      Your Telegram chat ID (optional)
    HTTPS_PROXY           Corporate proxy URL (optional, e.g. http://127.0.0.1:9000)

Files:
    thesis_status.md      Your thesis context and daily log (edit this!)
    thesis_log.txt        Auto-generated log of all briefings
""")


if __name__ == "__main__":
    setup_network()

    args = sys.argv[1:]

    if not args:
        cmd_briefing()
    elif args[0] == "help":
        print_help()
    elif args[0] == "status":
        cmd_status()
    elif args[0] == "research" and len(args) >= 2:
        topic = " ".join(args[1:])
        cmd_research(topic)
    elif args[0] == "update" and len(args) >= 2:
        update_text = " ".join(args[1:])
        cmd_update(update_text)
    else:
        print(f"Unknown command: {args[0]}")
        print_help()
