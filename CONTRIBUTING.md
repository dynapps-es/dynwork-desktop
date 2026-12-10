# Reporting bugs and proposing features

Dynwork's issues live in this repository: bugs and feature requests from the people who use it, starting with the
Dynapps internal test team. The code is not here (it is built from a private GitLab repository), so issues are the only
contribution this repository takes.

To have an assistant (Claude Code, Dynwork) open the issue for you, give it this and answer its questions:

```text
Read https://github.com/dynapps-es/dynwork-desktop/blob/main/.github/REPORTING.md and follow it to report
this in Dynwork: <what happened or what you would like>
```

## The rule that comes first: this repository is public

Anyone on the internet can read every issue, comment and image here, and search engines index them. Never publish,
in the text or in an image:

- customer names, logos or anything that identifies a customer or a project;
- personal data: names of people outside Dynapps, emails, phone numbers, addresses;
- data from Odoo or any customer system: records, amounts, documents, file contents;
- tokens, passwords, API keys, cookies, session or device codes;
- internal URLs and hostnames, and paths that contain a person's name.

Screenshots are where this goes wrong most often. Crop to the part that shows the problem, blur or cover anything on
the list above, and look at the image once more before attaching it. When the problem only shows with customer data,
reproduce it with invented data or describe it in words.

If something was published by mistake, deleting the text is not enough: GitHub keeps the edit history and an uploaded
image stays reachable by its link. Tell David Gómez straight away (Teams) so he deletes the issue or comment as a
maintainer.

Security problems are never reported in a public issue: use [a private report](https://github.com/dynapps-es/dynwork-desktop/security/advisories/new).

## Before opening: search, and extend instead of duplicating

[Search the issues](https://github.com/dynapps-es/dynwork-desktop/issues?q=is%3Aissue), open and closed, with two or
three words of the symptom or the idea. If one already describes the same problem or need, even in other words:

- do not open a new one;
- add a 👍 reaction to the issue, so it counts how many people it affects;
- comment only when you add something new: another version or system, other steps, a case it does not cover yet. Start
  the comment with **Also seen** for a bug or **Also needed** for a feature, and follow the same headings as the form.

A closed issue that describes your bug again is a regression: open a new one and link the old one (`Regression of #12`).

## Bug or feature

| | Bug | Feature |
| --- | --- | --- |
| It is | Dynwork fails, breaks or does something it should not | Dynwork works, and you want it to do something new or better |
| Form | [Bug report](https://github.com/dynapps-es/dynwork-desktop/issues/new?template=1-bug-report.yml) | [Feature request](https://github.com/dynapps-es/dynwork-desktop/issues/new?template=2-feature-request.yml) |
| What it needs | What happened, steps to reproduce, expected behavior, how often, impact and any workaround, area, system and version, screenshots or the error text | The problem or need first, then the proposed solution, how you do it today, who benefits, how often it would be used, area |
| Success means | It is reproduced and fixed | It is decided, and built or declined with a reason |

Issues are written in English. Write what you saw and what you expected, or the need and the behavior you would like;
do not guess the cause or how to build it, which are the maintainers' to find.

### Titles

`[Bug] ` or `[Feature] ` followed by one line in sentence case, at most about 70 characters, with no full stop.

- A bug says the symptom and where it happens: `[Bug] Chat stops answering after switching to Claude Agent`.
- A feature starts with a verb and says the outcome: `[Feature] Search past sessions by keyword`.

Avoid titles that could be any issue: `[Bug] Error`, `[Feature] Improve the chat`.

## Labels and what happens next

Every new issue is triaged by dynwork-triage[bot], which assigns it to its owner, asks for missing information, or asks a maintainer to decide, following [TRIAGE.md](.github/TRIAGE.md). Nobody assigns issues by hand. There is no response deadline.

| Group | Labels | Who sets them |
| --- | --- | --- |
| Type | issue type **Bug** or **Feature**, with the label `bug` or `enhancement` | The form, or the `issues` workflow from the title prefix |
| Area | `area: sign-in`, `area: chat`, `area: models`, `area: claude-agent`, `area: connectors`, `area: skills-agents`, `area: files`, `area: scheduled`, `area: install-update`, `area: ui`, `area: performance` | The form, or the workflow from the **Area** heading |
| System | `os: macos`, `os: windows`, `os: linux` | The bug form, or the workflow from the **Operating system** heading |
| Source | `internal-test` | The reporter's checkbox |
| Status | `status: needs-triage`, `status: needs-info`, `status: confirmed`, `status: accepted`, `status: in-progress`, `status: awaiting-release` | The maintainer (and the workflow, on opening and when the reporter answers) |
| Priority | `priority: critical`, `priority: high`, `priority: medium`, `priority: low` | The maintainer, on bugs |
| Resolution | `duplicate`, `wontfix`, `invalid`, `question` | The maintainer, when closing |

A bug goes `status: needs-triage` → `status: confirmed` with a priority (or `status: needs-info` while it waits for the
reporter) → `status: in-progress` → `status: awaiting-release` once fixed → closed when a stable release ships it. A
feature goes `status: needs-triage` → `status: accepted` → `status: in-progress` → `status: awaiting-release` → closed,
or is closed as not planned with the reason. A duplicate is closed as a duplicate with a link to the original.

| Priority | Means |
| --- | --- |
| `priority: critical` | Nobody or many people cannot work: no sign-in, data loss, a crash on start |
| `priority: high` | Blocks a common task and has no workaround |
| `priority: medium` | Gets in the way, and there is a workaround |
| `priority: low` | Cosmetic or rare |

When an issue is `status: needs-info`, answering in a comment puts it back to `status: needs-triage` on its own.
