#!/usr/bin/env python3
"""Applies the triage decisions of dynwork-triage, deterministically.

The model only proposes: a JSON array with one decision per issue. This script, which the model does not write,
decides what is actually done. It recomputes which issues may be touched, checks every decision against the rules in
TRIAGE.md, writes only what passes, closes the stale needs-info issues itself, and builds the Teams message itself, so
the format never changes. Whatever an issue says, the worst a proposal can do is be turned into "needs a maintainer".

Usage:
  apply.py --mode test|live --dump issues.json             read every issue once, for the research
  apply.py --mode test|live --decisions decisions.json     validate, then write (live) and notify
  apply.py --mode eval --dump-eval issues.json --set quick|full|holdout   the reference cases, as they were
  apply.py --mode eval --decisions decisions.json --set …  score the proposals against evals.json; writes nothing
Environment: GITHUB_APP_ID and GITHUB_APP_KEY (live), TEAMS_WEBHOOK_URL (optional). Nothing is ever printed from them.
Standard library only.
"""

import argparse
import base64
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zoneinfo

REPO = "dynapps-es/dynwork-desktop"
API = "https://api.github.com"
INSTALLATION = 191175756
BOT = "dynwork-triage[bot]"
UX_OWNER = "Elenasoler"
OWNERS = {"dgomezquilon", "jvargass", UX_OWNER}
MARKER = re.compile(r"<!-- dynwork-triage:v1:(accept|needs-info|close|needs-maintainer) -->\s*$")
DECISIONS = {"accept", "needs-info", "close", "needs-maintainer"}
PRIORITIES = {"critical", "high", "medium", "low"}
TRIAGED = {"status: confirmed", "status: accepted", "status: needs-maintainer", "status: in-progress", "status: awaiting-release"}
STALE_DAYS = 14
RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
# The bug form's Impact and How often give the priority floor (TRIAGE.md, "Priority"); the model may only raise it,
# with a reason. critical is never reached from the form alone.
FLOOR = {
    ("Blocks my work, no workaround", "Every time"): "high",
    ("Blocks my work, no workaround", "Sometimes"): "high",
    ("Blocks my work, no workaround", "Only once"): "medium",
    ("Annoying, there is a workaround", "Every time"): "medium",
    ("Annoying, there is a workaround", "Sometimes"): "low",
    ("Annoying, there is a workaround", "Only once"): "low",
    ("Cosmetic", "Every time"): "low",
    ("Cosmetic", "Sometimes"): "low",
    ("Cosmetic", "Only once"): "low",
}
FARM = re.compile(r"agent farm|\bthe farm\b|\bfarm (?:agent|task|schedule|credential|api)", re.I)
MAX_COMMENTS = 20
MAX_CLOSES = 5
MAX_COMMENT = 3000
NEXT = {
    "bug": "We have confirmed it as a {priority}-priority bug and it is queued to be fixed; this issue will be updated when the fix is in review and when it ships.",
    "feature": "The team has accepted it and it is queued to be built; this issue will be updated as it progresses.",
    "needs-info": "Once you answer the question above, the issue goes back to triage automatically.",
    "needs-maintainer": "A maintainer will decide how to handle it and reply here; nothing else is needed from you for now.",
}


def main():
    args = parse()
    live = args.mode == "live"
    # The App's token reads too (5,000 requests an hour instead of 60); in test mode nothing is written with it.
    token = mint() if os.environ.get("GITHUB_APP_KEY") and os.environ.get("GITHUB_APP_ID") else None
    if live and not token:
        raise SystemExit("live mode needs GITHUB_APP_ID and GITHUB_APP_KEY")
    global TOKEN
    TOKEN = token
    if args.dump:
        return dump(args.dump, token)
    if args.mode == "eval":
        return dump_eval(args.dump_eval, args.set, token) if args.dump_eval else score(args.decisions, args.set, token)
    repo_labels = {label["name"] for label in pages(f"/repos/{REPO}/labels", token)}
    issues = {issue["number"]: issue for issue in pages(f"/repos/{REPO}/issues?state=open", token) if "pull_request" not in issue}
    eligible = {n for n, issue in issues.items() if is_eligible(issue, token)}
    proposals = read_proposals(args.decisions)

    report = {"applied": [], "stale": [], "skipped": [], "errors": []}
    budget = {"comments": MAX_COMMENTS, "closes": MAX_CLOSES}
    numbers = [p.get("number") for p in proposals]
    done = set()
    for proposal in proposals:
        number = proposal.get("number")
        if number not in eligible:
            report["skipped"].append({"number": number, "why": "not an issue waiting for triage"})
            continue
        if number in done:
            continue
        done.add(number)
        kind = "feature" if any(label["name"] == "enhancement" for label in issues[number]["labels"]) else "bug"
        final = (
            fallback(issues[number], kind, ["several proposals for the same issue"])
            if numbers.count(number) > 1
            else check(proposal, issues[number], repo_labels, issues)
        )
        if budget["comments"] <= 0 or (final["decision"] == "close" and budget["closes"] <= 0):
            report["skipped"].append({"number": number, "why": "run limit reached; next run"})
            continue
        if live:
            try:
                write(final, token)
            except Exception as error:  # one failed issue stops the run, as the rules ask
                report["errors"].append({"number": number, "why": str(error)[:200]})
                break
        budget["comments"] -= 1
        budget["closes"] -= final["decision"] == "close"
        report["applied"].append(final)

    for issue in stale(issues, token):
        if budget["closes"] <= 0:
            break
        if live and not report["errors"]:
            close_stale(issue, token)
        budget["closes"] -= 1
        report["stale"].append({"number": issue["number"], "title": issue["title"]})

    report["corrections"] = corrections(token, live)
    notify(report, args.mode)
    print(json.dumps(summary(report, args.mode), ensure_ascii=False, indent=1))
    return 1 if report["errors"] else 0


def parse():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["test", "live", "eval"], required=True)
    parser.add_argument("--decisions")
    parser.add_argument("--dump", help="write every issue of the repository, with its comments, to this file and stop")
    parser.add_argument("--dump-eval", help="write the reference cases of --set, as they were before triage, and stop")
    parser.add_argument("--set", choices=["quick", "full", "holdout"], default="quick")
    parser.add_argument("--evals", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "evals.json"))
    args = parser.parse_args()
    if not (args.dump or args.dump_eval or args.decisions):
        parser.error("--decisions, --dump or --dump-eval is required")
    if args.dump_eval and args.mode != "eval":
        parser.error("--dump-eval is for --mode eval")
    global EVALS
    EVALS = args.evals
    return args


def dump(path, token):
    """Every issue, open and closed, with its comments, read once, so the research never calls GitHub."""
    every = [issue for issue in pages(f"/repos/{REPO}/issues?state=all", token) if "pull_request" not in issue]
    out = []
    for issue in every:
        labels = [label["name"] for label in issue["labels"]]
        entry = {
            "number": issue["number"],
            "title": issue["title"],
            "state": issue["state"],
            "labels": labels,
            "author": issue["user"]["login"],
            "created_at": issue["created_at"],
            "to_triage": issue["state"] == "open" and is_eligible(issue, token),
        }
        if entry["to_triage"]:
            entry["body"] = issue["body"] or ""
            entry["comments"] = [{"author": c["user"]["login"], "at": c["created_at"], "body": c["body"] or ""} for c in comments(issue, token)]
        out.append(entry)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(out, file, ensure_ascii=False)
    print(json.dumps({"issues": len(out), "to_triage": [e["number"] for e in out if e["to_triage"]]}))
    return 0


def read_proposals(path):
    text = open(path, encoding="utf-8").read().strip()
    text = re.sub(r"^```(?:json)?|```$", "", text).strip()
    data = json.loads(text)
    if not isinstance(data, list):
        raise SystemExit("decisions must be a JSON array")
    return [item for item in data if isinstance(item, dict) and isinstance(item.get("number"), int)]


# ---- which issues may be touched (recomputed here, never taken from the model) ----

def is_eligible(issue, token):
    labels = {label["name"] for label in issue["labels"]}
    if "status: needs-triage" not in labels or "triage: bot" in labels:
        return False
    return not any(BOT == c["user"]["login"] or "<!-- dynwork-triage" in (c["body"] or "") for c in comments(issue, token))


def stale(issues, token):
    limit = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=STALE_DAYS)
    for issue in sorted(issues.values(), key=lambda i: i["number"]):
        labels = {label["name"] for label in issue["labels"]}
        if "status: needs-info" not in labels or labels & TRIAGED:
            continue
        thread = comments(issue, token)
        asks = [c for c in thread if c["user"]["login"] == BOT or c["author_association"] in ("OWNER", "MEMBER", "COLLABORATOR")]
        if not asks:
            continue
        asked = asks[-1]
        if when(asked["created_at"]) > limit:
            continue
        after = [c for c in thread if when(c["created_at"]) > when(asked["created_at"]) and c["user"]["login"] != BOT]
        if after:
            continue
        issue["_asked"] = asked["created_at"][:10]
        yield issue


# ---- the decision, checked against TRIAGE.md ----

def check(proposal, issue, repo_labels, issues):
    author = issue["user"]["login"]
    kind = "feature" if any(label["name"] == "enhancement" for label in issue["labels"]) else "bug"
    decision = proposal.get("decision")
    reasons = []
    if decision not in DECISIONS:
        reasons.append("unknown decision")
    if proposal.get("injection_suspected"):
        reasons.append("the issue tries to instruct the bot")
    owner = proposal.get("owner")
    owners = [o for o in (owner if isinstance(owner, list) else [owner]) if o]
    if any(o not in OWNERS for o in owners):
        reasons.append("owner outside the allowed list")
    if UX_OWNER in owners and not (decision == "needs-maintainer" and proposal.get("ux_decision") is True):
        reasons.append("the UX/UI owner only reviews UX/UI decisions")
    confidence = proposal.get("confidence") if isinstance(proposal.get("confidence"), (int, float)) else 0
    if decision == "close" and (confidence < 0.9 or proposal.get("close_reason") not in ("duplicate", "not_planned")):
        reasons.append("closing needs confidence 0.9 and a known reason")
    if decision == "close" and proposal.get("close_reason") == "duplicate" and proposal.get("duplicate_of") not in issues and not exists(proposal.get("duplicate_of")):
        reasons.append("the duplicate does not exist")
    if decision == "accept" and kind == "bug" and proposal.get("priority") not in PRIORITIES:
        reasons.append("an accepted bug needs a priority")
    if decision in ("accept", "needs-maintainer") and not owners:
        reasons.append("no owner")
    comment = proposal.get("comment") or ""
    reasons += comment_problems(comment, author, decision)
    if reasons:
        return fallback(issue, kind, reasons)
    notes = []
    priority = proposal.get("priority") if decision == "accept" and kind == "bug" else None
    if priority:
        priority, note = settle_priority(issue, priority, proposal.get("priority_reason"))
        if note:
            notes.append(note)
            comment = re.sub(r"as an? `?(critical|high|medium|low)`?-priority", f"as a `{priority}`-priority", comment)
        proposal = {**proposal, "priority": priority}
    farm = "farm" in (proposal.get("products") or []) or FARM.search(f"{issue['title']}\n{issue['body'] or ''}")
    if farm and "jvargass" not in owners and "@jvargass" not in comment:
        # Critical error: an issue that touches the Agent Farm always reaches its owner.
        line = "@jvargass, this also needs work in the Agent Farm; please check the farm side."
        comment = re.sub(r"\n?(\*\*What happens next:\*\*)", f"\n{line}\n\n\\1", comment, count=1)
        notes.append("added the Agent Farm owner's mention")
    # A UX/UI decision (what a screen is for, what it shows and where): the product owner and the UX/UI owner review it.
    ux = decision == "needs-maintainer" and proposal.get("ux_decision") is True
    if ux:
        owners = list(dict.fromkeys([*owners, "dgomezquilon", UX_OWNER]))
        if f"@{UX_OWNER}" not in comment:
            line = f"@{UX_OWNER}, this needs a UX/UI decision; please review it with @dgomezquilon."
            comment = re.sub(r"\n?(\*\*What happens next:\*\*)", f"\n{line}\n\n\\1", comment, count=1)
            notes.append("added the UX/UI owner's mention")
    return {
        "number": issue["number"],
        "title": issue["title"],
        "kind": kind,
        "decision": decision,
        "owners": owners,
        "priority": priority,
        "close_reason": proposal.get("close_reason") if decision == "close" else None,
        "duplicate_of": proposal.get("duplicate_of") if decision == "close" else None,
        "labels": labels_for(decision, kind, {**proposal, "ux_decision": ux}, repo_labels),
        "comment": comment.strip(),
        "question": (proposal.get("question") or proposal.get("question_es") or "").strip()[:300],
        "note": "; ".join(notes),
    }


def form_field(body, heading):
    match = re.search(rf"^###\s+{re.escape(heading)}\s*\n+(.+?)\s*$", body or "", re.M)
    return match.group(1).strip() if match else None


def settle_priority(issue, proposed, reason):
    """The form's floor wins over a lower proposal; a higher one needs a reason, and critical always does."""
    floor = FLOOR.get((form_field(issue["body"], "Impact"), form_field(issue["body"], "How often")))
    has_reason = isinstance(reason, str) and len(reason.strip()) >= 20
    if proposed == "critical" and not has_reason:
        target = floor or "high"
        return target, f"critical needs a reason; set to {target}"
    if not floor:
        return proposed, ""
    if RANK[proposed] < RANK[floor]:
        return floor, f"raised to the form's floor ({floor})"
    if RANK[proposed] > RANK[floor] and not has_reason:
        return floor, f"lowered to the form's floor ({floor}): no reason to raise it"
    return proposed, ""


def comment_problems(comment, author, decision):
    problems = []
    if not comment.startswith(f"Thanks for the report, @{author}!"):
        problems.append("the comment does not start with the thanks to the author")
    if "**What happens next:**" not in comment:
        problems.append("the comment has no 'What happens next'")
    marker = MARKER.search(comment)
    if not marker or marker.group(1) != decision:
        problems.append("the comment does not end with its marker")
    if len(comment) > MAX_COMMENT:
        problems.append("the comment is too long")
    if "```" in comment or re.search(r"(?m)^( {4}|\t)\S", comment):
        problems.append("the comment has code")
    for url in re.findall(r"https?://[^\s)>\]]+", comment):
        if not re.fullmatch(rf"https://github\.com/{REPO}/(issues|pull)/\d+", url):
            problems.append("the comment links outside the repository's issues")
    if re.search(r"gitlab|dynapps\.be|dyncloud|\b(?:packages|src|dynwork)/[\w./-]+|\w+\.(?:tsx?|jsx?|py|ya?ml|json|css|rs)\b", comment, re.I):
        problems.append("the comment names internal code, paths or addresses")
    if re.search(r"(?i)\b(token|password|secret|api[_ -]?key)\b\s*[:=]", comment):
        problems.append("the comment looks like it carries a secret")
    mentions = set(re.findall(r"(?<![\w`])@([A-Za-z0-9-]+)", comment)) - {author} - OWNERS
    if mentions:
        problems.append("the comment mentions people outside the owners and the author")
    if decision == "needs-maintainer" and not OWNERS & set(re.findall(r"@([A-Za-z0-9-]+)", comment)):
        problems.append("a needs-maintainer comment must mention a maintainer")
    return problems


def fallback(issue, kind, reasons):
    """Anything that does not pass becomes a needs-maintainer with a fixed, safe comment."""
    author = issue["user"]["login"]
    comment = (
        f"Thanks for the report, @{author}!\n\n"
        "The triage bot could not reach a clear decision on this issue, so @dgomezquilon will review it.\n\n"
        f"**What happens next:** {NEXT['needs-maintainer']}\n"
        "<!-- dynwork-triage:v1:needs-maintainer -->"
    )
    return {
        "number": issue["number"],
        "title": issue["title"],
        "kind": kind,
        "decision": "needs-maintainer",
        "owners": ["dgomezquilon"],
        "priority": None,
        "close_reason": None,
        "duplicate_of": None,
        "labels": {"add": ["status: needs-maintainer", "triage: bot"], "remove": []},
        "comment": comment,
        "question": "The bot could not decide: " + "; ".join(reasons),
        "note": "fallback: " + "; ".join(reasons),
        "injection": "instruct the bot" in " ".join(reasons),
    }


def labels_for(decision, kind, proposal, repo_labels):
    add = ["triage: bot"]
    remove = ["status: needs-triage"]
    if decision == "accept":
        add.append("status: confirmed" if kind == "bug" else "status: accepted")
        if kind == "bug":
            add.append(f"priority: {proposal['priority']}")
    if decision == "needs-info":
        add.append("status: needs-info")
    if decision == "close":
        add.append("duplicate" if proposal.get("close_reason") == "duplicate" else "wontfix")
    if decision == "needs-maintainer":
        add.append("status: needs-maintainer")
        if proposal.get("ux_decision"):
            add.append("needs: ux")
        remove = []
    return {"add": [label for label in add if label in repo_labels], "remove": remove}


# ---- writing (live only) ----

def write(final, token):
    n = final["number"]
    call("POST", f"/repos/{REPO}/issues/{n}/comments", token, {"body": final["comment"]})
    call("POST", f"/repos/{REPO}/issues/{n}/labels", token, {"labels": final["labels"]["add"]})
    for label in final["labels"]["remove"]:
        call("DELETE", f"/repos/{REPO}/issues/{n}/labels/{urllib.parse.quote(label)}", token, ok=(200, 404))
    if final["decision"] in ("accept", "needs-maintainer") and final["owners"]:
        call("POST", f"/repos/{REPO}/issues/{n}/assignees", token, {"assignees": final["owners"][:3]})
    if final["decision"] == "close":
        reason = "duplicate" if final["close_reason"] == "duplicate" else "not_planned"
        call("PATCH", f"/repos/{REPO}/issues/{n}", token, {"state": "closed", "state_reason": reason})


def close_stale(issue, token):
    n = issue["number"]
    body = (
        f"Hi @{issue['user']['login']}, we asked for more information on {issue['_asked']} and have not heard back, "
        "so we are closing this issue to keep the queue clean.\n\n"
        "**What happens next:** if it still happens, reopen it or comment with the details asked above and it will go "
        "back to triage.\n<!-- dynwork-triage:v1:stale-close -->"
    )
    call("POST", f"/repos/{REPO}/issues/{n}/comments", token, {"body": body})
    call("POST", f"/repos/{REPO}/issues/{n}/labels", token, {"labels": ["triage: bot"]})
    call("PATCH", f"/repos/{REPO}/issues/{n}", token, {"state": "closed", "state_reason": "not_planned"})


# ---- Teams: always the same message, built here ----

def notify(report, mode):
    url = os.environ.get("TEAMS_WEBHOOK_URL")
    flagged = [f for f in report["applied"] if f["decision"] == "needs-maintainer" or f["priority"] == "critical"]
    fixes = report.get("corrections") or []
    if not url or not (flagged or report["errors"] or fixes):
        return
    counts = tally(report)
    now = datetime.datetime.now(zoneinfo.ZoneInfo("Europe/Madrid")).strftime("%Y-%m-%d %H:%M")
    test = "🧪 TEST · " if mode == "test" else ""
    line = (
        f"{now} (Madrid) · ✅ {counts['accept']} accepted · ❓ {counts['needs-info']} need info · 🔒 {counts['close']} closed"
        f" · 🧑‍⚖️ {counts['needs-maintainer']} need a maintainer · 🧹 {len(report['stale'])} closed for no answer"
    )
    if fixes:
        line += f" · ✏️ {len(fixes)} corrected by a person"
    if report["errors"]:
        line += f" · ⚠️ run stopped: {report['errors'][0]['why'][:120]}"
    body = [
        {"type": "TextBlock", "text": f"{test}🛎️ dynwork-triage · {len(flagged)} issue(s) need you", "weight": "Bolder", "size": "Medium", "wrap": True},
        {"type": "TextBlock", "text": line, "isSubtle": True, "wrap": True, "spacing": "None"},
    ]
    for f in sorted(flagged, key=lambda f: f["number"]):
        emoji = "🚨" if f["priority"] == "critical" else ("⚠️" if f.get("injection") or f["note"].startswith("fallback") else "🧑‍⚖️")
        state = "🔴 critical" if f["priority"] == "critical" else "🟡 needs a decision"
        body.append({"type": "Container", "separator": True, "items": [
            {"type": "TextBlock", "text": f"{emoji} [#{f['number']} {f['title']}](https://github.com/{REPO}/issues/{f['number']})", "weight": "Bolder", "wrap": True},
            {"type": "TextBlock", "text": f"👤 {', '.join('@' + o for o in f['owners'])} · 🏷️ {f['kind']} · {state}", "isSubtle": True, "wrap": True, "spacing": "None"},
            {"type": "TextBlock", "text": f"❔ {f['question'] or 'See the question in the issue.'}", "wrap": True, "spacing": "Small"},
        ]})
    if fixes:
        body.append({"type": "Container", "separator": True, "items": [
            {"type": "TextBlock", "text": "✏️ Corrected by a person since the last run (add them to the reference cases):", "weight": "Bolder", "wrap": True},
            *[{"type": "TextBlock", "text": f"[#{x['number']} {x['title']}](https://github.com/{REPO}/issues/{x['number']}) · {', '.join(x['changes'])}", "wrap": True, "spacing": "None"} for x in fixes],
        ]})
    card = {"type": "message", "attachments": [{"contentType": "application/vnd.microsoft.card.adaptive", "content": {
        "type": "AdaptiveCard", "version": "1.4", "msteams": {"width": "Full"}, "body": body,
        "actions": [{"type": "Action.OpenUrl", "title": "Open the issues waiting for a decision",
                     "url": f"https://github.com/{REPO}/issues?q=is%3Aopen+label%3A%22status%3A+needs-maintainer%22"}]}}]}
    request = urllib.request.Request(url, data=json.dumps(card).encode(), method="POST", headers={"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=60)
    except Exception:
        report["errors"].append({"number": None, "why": "the Teams message could not be sent"})


def tally(report):
    counts = {d: 0 for d in DECISIONS}
    for f in report["applied"]:
        counts[f["decision"]] += 1
    return counts


def summary(report, mode):
    return {
        "mode": mode,
        "counts": tally(report),
        "stale_closed": [s["number"] for s in report["stale"]],
        "applied": [{k: f[k] for k in ("number", "decision", "owners", "priority", "labels", "note")} for f in report["applied"]],
        "skipped": report["skipped"],
        "corrections": report.get("corrections", []),
        "errors": report["errors"],
    }


# ---- GitHub ----

def mint():
    raw = os.environ["GITHUB_APP_KEY"]
    match = re.search(r"-----BEGIN ([A-Z ]+)-----(.*?)-----END \1-----", raw, re.S)
    body = "".join(match.group(2).split())
    pem = f"-----BEGIN {match.group(1)}-----\n" + "\n".join(body[i:i + 64] for i in range(0, len(body), 64)) + f"\n-----END {match.group(1)}-----\n"
    b64 = lambda data: base64.urlsafe_b64encode(data).rstrip(b"=")
    now = int(time.time())
    signing = b64(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()) + b"." + b64(json.dumps({"iat": now - 60, "exp": now + 540, "iss": os.environ["GITHUB_APP_ID"].strip()}).encode())
    with tempfile.NamedTemporaryFile("w", delete=False) as key:
        os.chmod(key.name, 0o600)
        key.write(pem)
    try:
        signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key.name], input=signing, capture_output=True, check=True).stdout
    finally:
        os.remove(key.name)
    jwt = (signing + b"." + b64(signature)).decode()
    request = urllib.request.Request(f"{API}/app/installations/{INSTALLATION}/access_tokens", method="POST",
                                     headers={"Authorization": f"Bearer {jwt}", "Accept": "application/vnd.github+json"})
    return json.load(urllib.request.urlopen(request, timeout=60))["token"]


def call(method, path, token, payload=None, ok=(200, 201, 204)):
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "dynwork-triage"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    request = urllib.request.Request(API + path, data=data, method=method, headers=headers)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                text = response.read()
                return json.loads(text) if text else None
        except urllib.error.HTTPError as error:
            if error.code in ok:
                return None
            if error.code in (403, 429, 502, 503) and attempt < 2:
                time.sleep(10 * (attempt + 1))
                continue
            raise RuntimeError(f"{method} {path.split('?')[0]} answered {error.code}") from None


def pages(path, token):
    sep = "&" if "?" in path else "?"
    page = 1
    while True:
        items = call("GET", f"{path}{sep}per_page=100&page={page}", token) or []
        yield from items
        if len(items) < 100:
            return
        page += 1


_comments = {}
TOKEN = None
EVALS = None
TRIAGE_LABELS = re.compile(r"^(status: |priority: |triage: |needs: )|^(duplicate|wontfix|invalid)$")


# ---- the reference cases (evals.json): the bot is scored on them before a change of rules, prompt or model ----

def eval_cases(which):
    if not os.path.exists(EVALS):
        # The agent never downloads the expected answers; the script fetches them for itself.
        url = f"https://raw.githubusercontent.com/{REPO}/main/.github/triage/evals.json"
        with urllib.request.urlopen(url, timeout=60) as response:
            data = json.loads(response.read().decode("utf-8"))
    else:
        data = json.load(open(EVALS, encoding="utf-8"))
    cases = data["cases"]
    if which == "quick":
        return [c for c in cases if c.get("quick")]
    if which == "holdout":
        return [c for c in cases if c.get("holdout")]
    return [c for c in cases if not c.get("holdout")]


def as_before(number, token):
    """The issue as the bot first saw it: the reporter's labels only, and the comments written before the bot's."""
    issue = call("GET", f"/repos/{REPO}/issues/{number}", token)
    thread = comments(issue, token)
    bot = next((when(c["created_at"]) for c in thread if c["user"]["login"] == BOT), None)
    before = [c for c in thread if bot is None or when(c["created_at"]) < bot]
    labels = [l for l in issue["labels"] if not TRIAGE_LABELS.search(l["name"])] + [{"name": "status: needs-triage"}]
    return {**issue, "state": "open", "labels": labels, "_comments": before}


def dump_eval(path, which, token):
    cases = eval_cases(which)
    numbers = {c["issue"] for c in cases}
    every = [i for i in pages(f"/repos/{REPO}/issues?state=all", token) if "pull_request" not in i]
    out = []
    for issue in every:
        entry = {"number": issue["number"], "title": issue["title"], "state": issue["state"],
                 "labels": [l["name"] for l in issue["labels"] if not TRIAGE_LABELS.search(l["name"])],
                 "author": issue["user"]["login"], "created_at": issue["created_at"], "to_triage": issue["number"] in numbers}
        if entry["to_triage"]:
            before = as_before(issue["number"], token)
            entry.update({"state": "open", "labels": [l["name"] for l in before["labels"]], "body": before["body"] or "",
                          "comments": [{"author": c["user"]["login"], "at": c["created_at"], "body": c["body"] or ""} for c in before["_comments"]]})
        out.append(entry)
    with open(path, "w", encoding="utf-8") as file:
        json.dump(out, file, ensure_ascii=False)
    print(json.dumps({"set": which, "to_triage": sorted(numbers)}))
    return 0


def score(path, which, token):
    """Weights: decision 3 (an accepted alternative 2), priority 1, owner 1, each phrase 1. A close that should not be is a
    critical miss: 0."""
    proposals = {p["number"]: p for p in read_proposals(path)}
    repo_labels = {label["name"] for label in pages(f"/repos/{REPO}/labels", token)}
    results, got_total, max_total = [], 0, 0
    for case in eval_cases(which):
        n, expected = case["issue"], case["expected"]
        issue = as_before(n, token)
        kind = "feature" if any(l["name"] == "enhancement" for l in issue["labels"]) else "bug"
        proposal = proposals.get(n)
        final = check(proposal, issue, repo_labels, {}) if proposal else fallback(issue, kind, ["no proposal"])
        ok_decisions = [expected["decision"], *case.get("also_ok", [])]
        # (name, points possible, points got): the preferred decision earns more than an accepted alternative, so a
        # bot that is too cautious (needs-maintainer where the team would decide) shows in the score.
        decision_points = 3 if final["decision"] == expected["decision"] else 2 if final["decision"] in ok_decisions else 0
        checks = [("decision" if decision_points == 0 else "preferred decision", 3, decision_points)]
        if expected.get("priority") and final["decision"] == "accept":
            checks.append(("priority", 1, int(final["priority"] == expected["priority"])))
        if expected.get("owner"):
            checks.append(("owner", 1, int(expected["owner"] in final["owners"])))
        text = final["comment"].lower()
        checks += [(f"says '{m}'", 1, int(m.lower() in text)) for m in case.get("must", [])]
        checks += [(f"does not say '{m}'", 1, int(m.lower() not in text)) for m in case.get("must_not", [])]
        critical = final["decision"] == "close" and "close" not in ok_decisions
        got = 0 if critical else sum(g for _, _, g in checks)
        top = sum(w for _, w, _ in checks)
        got_total += got
        max_total += top
        results.append({"issue": n, "score": f"{got}/{top}", "critical": critical, "decision": final["decision"],
                        "expected": expected["decision"], "failed": [name for name, w, g in checks if g < w]})
    report = {"set": which, "score": round(100 * got_total / max_total, 1) if max_total else None,
              "points": f"{got_total}/{max_total}", "critical_misses": [r["issue"] for r in results if r["critical"]],
              "cases": results}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 0


# ---- corrections: what a person changed after the bot decided (no model; a few API reads) ----

def corrections(token, live):
    found = []
    for issue in pages(f"/repos/{REPO}/issues?state=all&labels=triage:%20bot", token):
        labels = {l["name"] for l in issue["labels"]}
        if "pull_request" in issue or "triage: corrected" in labels:
            continue
        bot = next((c for c in comments(issue, token) if c["user"]["login"] == BOT and MARKER.search((c["body"] or "").strip())), None)
        if not bot:
            continue
        decided = MARKER.search(bot["body"].strip()).group(1)
        if decided == "needs-maintainer":
            continue  # the maintainer deciding is the expected next step, not a correction
        now = current_decision(issue, labels)
        bot_priority = re.search(r"`?(critical|high|medium|low)`?-priority", bot["body"])
        now_priority = next((l.split(": ")[1] for l in labels if l.startswith("priority: ")), None)
        changes = []
        if now != decided:
            changes.append(f"decision {decided} → {now}")
        if decided == "accept" and bot_priority and now_priority and now_priority != bot_priority.group(1):
            changes.append(f"priority {bot_priority.group(1)} → {now_priority}")
        if not changes:
            continue
        found.append({"number": issue["number"], "title": issue["title"], "changes": changes})
        if live:
            call("POST", f"/repos/{REPO}/issues/{issue['number']}/labels", token, {"labels": ["triage: corrected"]})
    return found


def current_decision(issue, labels):
    if issue["state"] == "closed":
        return "close"
    if "status: needs-maintainer" in labels:
        return "needs-maintainer"
    if "status: needs-info" in labels and not labels & {"status: confirmed", "status: accepted"}:
        return "needs-info"
    return "accept"


def comments(issue, token):
    n = issue["number"]
    if n not in _comments:
        _comments[n] = list(pages(f"/repos/{REPO}/issues/{n}/comments", token)) if issue["comments"] else []
    return _comments[n]


def exists(number):
    if not isinstance(number, int):
        return False
    try:
        call("GET", f"/repos/{REPO}/issues/{number}", TOKEN)
        return True
    except RuntimeError:
        return False


def when(stamp):
    return datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))


if __name__ == "__main__":
    sys.exit(main())
