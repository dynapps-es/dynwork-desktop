# Dynwork desktop: the branch `rune`

Builds the betas of Dynwork's next client, which is made with OpenCode's desktop app (Rune). Today's Dynwork, its downloads
and its releases are on [`main`](https://github.com/dynapps-es/dynwork-desktop/tree/main), and this branch is not merged into
it: each builds its own client with its own `build.yml`.

**The code is not here.** It lives in a private GitLab repository. This branch only holds the workflow that fetches a commit
of it, compiles it and publishes the result in [Releases](https://github.com/dynapps-es/dynwork-desktop/releases).

## How a build starts

| In GitLab | `kind` | Publishes |
| --- | --- | --- |
| a tag `beta-X.Y.Z-beta.N` | `beta` | the prerelease `X.Y.Z-beta.N`, then the same files in `dynwork-beta` |
| nothing: started by hand | `test` | nothing: the installers are workflow artifacts kept 3 days |

The GitLab pipeline checks the tag and dispatches `build.yml` at this branch. There is no canary and no stable here. To try a
commit on any system:

```bash
gh workflow run build.yml -R dynapps-es/dynwork-desktop --ref rune \
  -f kind=test -f version=X.Y.Z-beta.N -f ref=<branch> -f sha=<full commit sha> -f targets='["mac-arm64"]'
```

`targets` is a JSON list of `mac-arm64`, `mac-x64`, `windows-x64`, `linux-x64` and `linux-arm64`; empty is all five. Whatever
a beta builds it publishes, so its targets are the ones the GitLab pipeline names.

Before packing, a build checks that the commit fetched is `sha`, that it is a commit of Rune, that the version is a beta of
the one in the code and has its notes; and a beta, that its tag in GitLab still points at the commit and that the number is
not used here already.

The installers are uploaded first and the `latest*.yml` feeds last. If the publication stops half way, **Re-run failed
jobs** in that run finishes it. The last job fails if a beta shows as the latest release.

## Settings this branch relies on

- The environment `release` has to admit the branch `rune`, which has to be protected as `main` is. Until then every run from
  it is refused before it starts.
- From that environment: `GITLAB_DEPLOY_USER` and `GITLAB_DEPLOY_TOKEN` (read-only on the code); for macOS `CSC_LINK`,
  `CSC_KEY_PASSWORD`, `APPLE_API_KEY_P8`, `APPLE_API_KEY_ID` and `APPLE_API_ISSUER`, without which the pack fails: there is no
  unsigned macOS build. With the variable `WINDOWS_SIGNING=true`, the `AZURE_*` ones `build.yml` names.
- `GITHUB_TOKEN` is read-only by default; only the publish job gets `contents: write`, and it runs no code from GitLab.

## Reporting bugs and proposing features

Bugs and feature requests are welcome as issues here, from the forms in
[New issue](https://github.com/dynapps-es/dynwork-desktop/issues/new/choose). This repository is public: read
[CONTRIBUTING.md](CONTRIBUTING.md) before your first issue, above all what never to publish. An assistant such as
Claude can open the issue for you by following [.github/REPORTING.md](.github/REPORTING.md). New issues are labelled
and assigned by `.github/workflows/issues.yml`.

## Contributing code

Do not open pull requests with code here: they cannot change Dynwork, which is built from GitLab. Only the build
workflows live in this repository, and only the Dynapps AI leads change them.
