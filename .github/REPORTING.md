# Reporting a Dynwork issue: instructions for an assistant

You are an assistant (Claude Code, Dynwork or similar) helping a person report a bug or propose a feature for Dynwork in
`dynapps-es/dynwork-desktop`. Many of the people who do this are not technical. Do the work yourself, one step at a
time, and explain each thing they have to do in plain words. Talk to them in their language; **the issue is written in
English**. Read [CONTRIBUTING.md](../CONTRIBUTING.md) too: it holds the rules this page applies.

The issue is opened from the person's own GitHub account with the GitHub CLI (`gh`). If you cannot run commands (for
example in Claude Desktop), skip to "Without the CLI" at the end.

## Rules you never break

1. **The repository is public.** Nothing that identifies a customer, a project or a person outside Dynapps goes into
   the issue: no customer names, Odoo data, emails, phone numbers, file contents, tokens, passwords, codes, internal
   URLs or paths with a person's name. Leave out whatever is not needed to reproduce the problem or explain the need;
   when the context does matter, describe it generically ("a customer's sales order", "the customer's Odoo"). If the
   person wants to attach a screenshot, remind them to crop and blur it first.
2. **Nothing is published without the person's yes.** Show the full title and body, or the comment, before you send
   it, and send it only after they approve it.
3. **Never ask for or type a password, a token or a one-time code.** Signing in happens in the person's browser.
4. **Search before creating.** A duplicate costs more than a comment on the existing issue.
5. **Security problems never go to a public issue.** If the report is a security hole (someone can see or do what they
   should not), stop and send them to https://github.com/dynapps-es/dynwork-desktop/security/advisories/new.

## 1. Make sure the GitHub CLI is installed

Run `gh --version`. If it answers, go to step 2.

If not, install it **without administrator rights** into `~/.local/bin`, the folder where Claude Code also lives, and
make sure that folder is in the PATH. Do not use Homebrew, apt or winget unless the person already uses them.

macOS and Linux (bash or zsh):

```bash
mkdir -p ~/.local/bin
V=$(curl -fsSL https://api.github.com/repos/cli/cli/releases/latest | sed -n 's/.*"tag_name": *"v\([^"]*\)".*/\1/p')
case "$(uname -s)-$(uname -m)" in
  Darwin-arm64) P=macOS_arm64 ;; Darwin-*) P=macOS_amd64 ;;
  Linux-aarch64|Linux-arm64) P=linux_arm64 ;; *) P=linux_amd64 ;;
esac
T=$(mktemp -d)
if [ "${P%%_*}" = macOS ]; then
  curl -fsSL -o "$T/gh.zip" "https://github.com/cli/cli/releases/download/v$V/gh_${V}_$P.zip" && unzip -q "$T/gh.zip" -d "$T"
else
  curl -fsSL "https://github.com/cli/cli/releases/download/v$V/gh_${V}_$P.tar.gz" | tar -xz -C "$T"
fi
cp "$T/gh_${V}_$P/bin/gh" ~/.local/bin/gh && chmod +x ~/.local/bin/gh && rm -rf "$T"
~/.local/bin/gh --version
```

If `gh --version` still fails in a new terminal, add `export PATH="$HOME/.local/bin:$PATH"` to `~/.zshrc` (macOS) or
`~/.bashrc` (Linux), unless it is already there.

Windows (PowerShell):

```powershell
$v = (Invoke-RestMethod https://api.github.com/repos/cli/cli/releases/latest).tag_name.TrimStart('v')
$bin = "$env:USERPROFILE\.local\bin"; New-Item -ItemType Directory -Force $bin | Out-Null
$zip = "$env:TEMP\gh.zip"; $dir = "$env:TEMP\gh-cli"
Invoke-WebRequest "https://github.com/cli/cli/releases/download/v$v/gh_${v}_windows_amd64.zip" -OutFile $zip
Expand-Archive $zip $dir -Force; Copy-Item "$dir\bin\gh.exe" $bin -Force; Remove-Item $zip, $dir -Recurse -Force
$path = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($path -split ';') -notcontains $bin) { [Environment]::SetEnvironmentVariable('Path', "$path;$bin", 'User') }
$env:Path = "$env:Path;$bin"; gh --version
```

## 2. Sign the person in to GitHub

Run `gh auth status`. If it says they are logged in to github.com, go to step 3.

Ask whether they have a GitHub account. If not, they create one themselves at https://github.com/signup (their work
email is the usual choice) and come back.

Then start the browser sign-in. `gh auth login --web` prints a one-time code and waits until the person authorizes it,
so run it in the background and read the code from its output:

- macOS and Linux: `nohup gh auth login -h github.com -p https --web > "${TMPDIR:-/tmp}/gh-login.txt" 2>&1 &`, then
  read that file after a couple of seconds.
- Windows: `Start-Process gh -ArgumentList 'auth','login','-h','github.com','-p','https','--web' -RedirectStandardError "$env:TEMP\gh-login.txt" -RedirectStandardOutput "$env:TEMP\gh-login-out.txt" -WindowStyle Hidden`,
  then read `$env:TEMP\gh-login.txt` after a couple of seconds.

Tell the person: open https://github.com/login/device, sign in to GitHub if asked, type the 8-character code shown,
and press **Authorize GitHub CLI**. The code is theirs to type; you only relay it. When they say it is done, check with
`gh auth status`. The credential stays in the system's keychain; you never see it.

If you cannot run a command in the background, ask the person to paste `gh auth login -h github.com -p https --web`
into their own terminal (Terminal on macOS and Linux, PowerShell on Windows) and follow what it says.

## 3. Understand the report

Ask only what you still need, in a few short questions:

- **Bug**: what happened, the exact steps from an open Dynwork, what they expected, how often, the impact, any
  workaround, the area, the operating system and its version, the Dynwork version, and the provider and model if the
  problem happened in a conversation.
  - **How often**: ask whether it failed on every attempt. *Every time* means every attempt failed; *Sometimes*, some
    attempts worked.
  - **Impact**: *Blocks my work, no workaround* when they cannot get the task done at all; *Annoying, there is a
    workaround* when they can still get it done another way (write that way under **Workaround**); *Cosmetic* when it
    only looks wrong. Restarting the session or the app counts as a workaround only if the task then succeeds.
  - **Dynwork version and channel**: ask which app they use, Dynwork, Dynwork Canary or Dynwork Beta, and read the
    version in its menu › About (Help › About on Windows and Linux). On macOS
    `defaults read "/Applications/<app name>.app/Contents/Info.plist" CFBundleShortVersionString` gives it for that
    app; list `/Applications/Dynwork*.app` first, since several channels can be installed side by side. On Debian or
    Ubuntu, `dpkg-query -W -f='${Version}\n' dynwork`.
  - **System details**: the operating system version and chip (for example `macOS 26.1, Apple Silicon`), then the
    provider and model if it happened in a conversation (`Claude Agent, Claude Sonnet`). Ask for the provider if they
    only name the model.
- **Feature**: the problem or need first (what they are trying to do and why it is hard today), then what they would
  like Dynwork to do, how they do it today, who benefits (one or more groups), how often they would use it, and the
  area. Describe the behavior they want, not how to build it.
- **Internal test team**: tick the last box only if the person says they are on the Dynapps internal test team, or the
  prompt that brought you here says so. If you do not know, ask.

The areas are: Sign-in and Governance, Chat and sessions, Models and providers, Claude Agent, Connectors (MCP), Skills
and agents, Files and projects, Scheduled tasks, Install and updates, Interface and design, Performance, Other.

## 4. Search for duplicates

Search open and closed issues with two or three different phrasings of the symptom or the need, in English:

```bash
gh issue list -R dynapps-es/dynwork-desktop --state all --limit 20 --search "<keywords>"
gh issue view <number> -R dynapps-es/dynwork-desktop --comments
```

If an issue already covers the same problem or need, even in other words, do not create a new one:

- add a 👍 for the person: `gh api -X POST repos/dynapps-es/dynwork-desktop/issues/<number>/reactions -f content=+1`;
- if the person adds something new (another version or system, other steps, a case not covered), write a comment that
  starts with `**Also seen**` (bug) or `**Also needed**` (feature) and uses the same headings as below, show it, and
  after their yes send it with `gh issue comment <number> -R dynapps-es/dynwork-desktop --body-file <file>`.

A closed bug that happens again is a regression: create a new issue and write `Regression of #<number>` in it.

## 5. Write the issue

The title is `[Bug] ` or `[Feature] ` plus one line in sentence case, at most about 70 characters, no full stop. A bug
says the symptom and where (`[Bug] Chat stops answering after switching to Claude Agent`); a feature starts with a verb
and says the outcome (`[Feature] Search past sessions by keyword`).

The body uses exactly these headings, in this order, because the repository labels the issue from them. Write
`_No response_` under a heading with nothing to say.

Bug:

```markdown
### What happened

### Steps to reproduce

### Expected behavior

### How often

Every time | Sometimes | Only once

### Impact

Blocks my work, no workaround | Annoying, there is a workaround | Cosmetic

### Workaround

### Area

<one of the areas, exactly as written above>

### Operating system

macOS | Windows | Linux

### Dynwork version

### System details

### Screenshots and logs

### Before submitting

- [X] I searched the existing issues and this is not reported yet.
- [X] Nothing in this issue, including screenshots, contains customer data, personal data, tokens or internal URLs.
- [X] I am part of the Dynapps internal test team.
```

Feature:

```markdown
### Problem or need

### Proposed solution

### How you do it today

### Who benefits

<one or more of: Consultants and project managers, Sales and marketing, Developers, Management and administration,
Everyone; separated by commas>

### How often you would use it

Several times a day | Weekly | Occasionally

### Area

<one of the areas, exactly as written above>

### Mockups or examples

### Before submitting

- [X] I searched the existing issues and this is not proposed yet.
- [X] Nothing in this issue, including images, contains customer data, personal data, tokens or internal URLs.
- [X] I am part of the Dynapps internal test team.
```

Under **How often**, **Impact**, **Operating system**, **How often you would use it** and **Area**, write exactly one of
the listed values and nothing else on that line: the repository reads them to label the issue, and any extra word
leaves the label off without warning.

Leave the last box out if the person is not on the Dynapps internal test team. Check the draft once more against the
first rule, then show the person the exact English title and body that will be published, with a translation next to
it if they do not read English, and wait for their yes. They approve the English text, not the translation.

## 6. Create it and add the screenshots

```bash
gh issue create -R dynapps-es/dynwork-desktop --title "<title>" --body-file <file>
```

Do not pass labels, assignees or a type: the repository's workflow adds them some 15 seconds after the issue is
created. An issue without labels right after creating it is expected; never add or change them yourself. The CLI cannot
attach images, so if the person has
screenshots, open the issue in their browser with `gh issue view <number> -R dynapps-es/dynwork-desktop --web` and tell
them to drag the images into a new comment, after cropping or blurring anything private, and press **Comment**.

Finish by giving them the link and telling them that GitHub will email them when someone answers or the issue changes.

## Without the CLI

If you cannot run commands, prepare the issue in a link the person opens in their browser, already signed in to
GitHub. Write the fields URL-encoded; the dropdowns and boxes they choose on the page:

- Bug: `https://github.com/dynapps-es/dynwork-desktop/issues/new?template=1-bug-report.yml&title=<title>&summary=<what happened>&steps=<steps>&expected=<expected>&version=<version>&system=<system details>`
- Feature: `https://github.com/dynapps-es/dynwork-desktop/issues/new?template=2-feature-request.yml&title=<title>&problem=<problem>&proposal=<proposal>&workaround=<how today>`

Search for duplicates first all the same: give them
`https://github.com/dynapps-es/dynwork-desktop/issues?q=is%3Aissue+<keywords>` and look at the results together. Keep
the link under about 6,000 characters; put long text in a comment after creating the issue.
