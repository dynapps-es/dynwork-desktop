# Dynwork desktop

Public builds and downloads of Dynwork, Dynapps' desktop app.

**The code is not here.** It lives in a private GitLab repository. This repository only holds the GitHub Actions
workflows that fetch that code, compile it for each channel and publish the result in
[Releases](https://github.com/dynapps-es/dynwork-desktop/releases).

## Downloads

Dynwork, the stable release. These links always serve the latest one:

| System                     | Download                                                                                                                                              |
| -------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| macOS, Apple Silicon (M1+) | [dynwork-desktop-mac-arm64.dmg](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-mac-arm64.dmg)                 |
| macOS, Intel               | [dynwork-desktop-mac-x64.dmg](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-mac-x64.dmg)                     |
| Windows 10 and 11, x64     | [dynwork-desktop-win-x64.exe](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-win-x64.exe)                     |
| Debian and Ubuntu, x64     | [dynwork-desktop-linux-amd64.deb](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-linux-amd64.deb)             |
| Fedora and openSUSE, x64   | [dynwork-desktop-linux-x86_64.rpm](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-linux-x86_64.rpm)           |
| Other Linux, x64           | [dynwork-desktop-linux-x86_64.AppImage](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-linux-x86_64.AppImage) |
| Debian and Ubuntu, ARM64   | [dynwork-desktop-linux-arm64.deb](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-linux-arm64.deb)             |
| Fedora and openSUSE, ARM64 | [dynwork-desktop-linux-aarch64.rpm](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-linux-aarch64.rpm)         |
| Other Linux, ARM64         | [dynwork-desktop-linux-arm64.AppImage](https://github.com/dynapps-es/dynwork-desktop/releases/latest/download/dynwork-desktop-linux-arm64.AppImage)   |

The first stable release published here is the one after `0.6.0`; until it exists these links answer 404, and
`0.6.0` and earlier are in [dynapps-es/dynwork](https://github.com/dynapps-es/dynwork/releases/latest). Each release's
notes say how to open the app past the system's warning: the builds are not signed by Apple or Microsoft yet (macOS
builds are self-signed, see "macOS signing").

Versions have no `v` prefix: `0.6.0` is a stable release, `0.6.0-beta.1` a beta.

### Internal channels

For the team that develops Dynwork, not for work:

- **Canary** (`dynwork-canary`, a prerelease replaced on every merge to `main`): Dynwork Canary, which installs beside
  Dynwork with its own accounts and data, built for every platform, for example macOS Apple Silicon:
  [dynwork-canary-desktop-mac-arm64.dmg](https://github.com/dynapps-es/dynwork-desktop/releases/download/dynwork-canary/dynwork-canary-desktop-mac-arm64.dmg).
- **Beta** (`X.Y.Z-beta.N`, plus the prerelease `dynwork-beta` that always holds the newest beta or stable): the stable
  app at a beta version, with the same file names as the stable release. Beta installs update from `dynwork-beta`, so
  they receive the next beta and the next stable, and never an older version.

Each channel's release carries the files its updater reads: `latest.yml` (Windows), `latest-linux.yml` (Linux x64),
`latest-linux-arm64.yml` (Linux ARM64) and `latest-mac.yml` (macOS, both architectures, with a zip per architecture).
Windows and the Linux AppImage update themselves.

### macOS signing

Until Dynwork has an Apple Developer ID, the macOS builds are signed with one self-signed certificate,
`DynWork Desktop (self-signed)` (SHA-1 `6C72770FE3DD0DB2C8608EA0E2513E13984A6507`). macOS updates an app only with a
build that satisfies the installed one's designated requirement: ad hoc builds (`0.7.0` and the canaries before the
first self-signed one) can never accept the next build, self-signed ones always can. So an ad hoc install is
reinstalled by hand once, from the release page, and updates itself from then on. The requirement also accepts a
Developer ID of the Dynapps team (INDAWS, `9U2YABY5RU`), so the switch to the Developer ID needs no second reinstall.
The first download still opens past Gatekeeper's warning, since the builds are not notarized.

Prereleases are never the latest release: the last job of every canary and beta build fails if one is.

## How a build starts

The GitLab pipeline dispatches `.github/workflows/build.yml` once its checks pass:

| Ref in GitLab        | `kind`                       | Publishes                                                                 |
| -------------------- | ---------------------------- | ------------------------------------------------------------------------- |
| `main`               | `update-test`, then `canary` | nothing, then the `dynwork-canary` prerelease, all five targets           |
| a tag `X.Y.Z-beta.N` | `beta`                       | the prerelease `X.Y.Z-beta.N` and `dynwork-beta`, all five targets        |
| a tag `X.Y.Z`        | `stable`                     | the release `X.Y.Z`, marked latest, then `dynwork-beta`, all five targets |

A build can also be started by hand from `main`, for example to try a branch on every platform without publishing it
(`kind=test` uploads the installers as workflow artifacts kept 3 days, and publishes nothing):

```bash
gh workflow run build.yml -R dynapps-es/dynwork-desktop \
  -f kind=test -f ref=<branch> -f sha=<full commit sha> -f targets='["mac-arm64","windows-x64","linux-x64"]'
```

A beta can be tried the same way before its tag exists: `kind=beta-test` with `version=X.Y.Z-beta.N` packs the installers a
`beta` would, from a branch, as artifacts kept 3 days. It publishes nothing.

Commits whose client is Rune compile it with cargo, which takes much longer than packing did: their jobs install the
Rust toolchain and each system's build tools, and have 150 minutes instead of 60. Their macOS pack is signed with the
Developer ID and notarized or it fails; there is no self-signed one.

A stable older than the beta that `dynwork-beta` offers (a fix for the version before, while the next one is in beta) is
published as the latest release and leaves `dynwork-beta` alone.

### The update test

An `update-test` build proves that the commit's packed app updates itself: on `mac-arm64` (signed with the self-signed
certificate, so Squirrel.Mac checks the update as on a person's Mac), `windows-x64` (the per-user NSIS install) and
`linux-x64` (the AppImage, then the deb through its updater with the runner's passwordless sudo) it runs the code's
`dynwork/script/update-test.ts`: two packs of the commit at two versions with the update test's hook compiled in, the
newer one served on a local feed, the older one installed and started; it must end up installed and running as the newer
one. Its jobs are named `update-test <target>` and it publishes nothing.

The canary is gated on it: the `gate` job publishes the canary of a commit that has `dynwork/script/update-test.ts` only
when an `update-test` build of that same commit, dispatched from this repository's `main`, passed on all three targets
(GitLab's main pipeline runs it first). Commits from before the update test publish ungated; betas and stables are not
gated. To run it for a merge request's head before merging:

```bash
gh workflow run build.yml -R dynapps-es/dynwork-desktop -f kind=update-test -f ref=<branch> -f sha=<full commit sha>
```

On `mac-arm64` the same job then runs `mac-arm64-foreign`: it installs the older pack again and serves, as the newer
version, a minimal bundle that is not Electron, with the canary's app id and signed with the same certificate and
designated requirement; Squirrel.Mac must install it in place and it must start. It is the premise of moving an install
to another client (Rune) by update.

Not covered: Windows Smart App Control on an unsigned update, and the deb/rpm admin prompt (pkexec), which a CI machine
cannot answer; nor the rpm or the ARM64 and Intel Mac builds.

The inputs are `kind` (`canary`, `beta`, `stable`, `test`, `beta-test` or `update-test`), `ref` (the GitLab branch or tag; for a beta or stable the
tag itself), `sha` (the full commit, which must be in GitLab), `targets` (a JSON list of `mac-arm64`, `mac-x64`,
`windows-x64`, `linux-x64` and `linux-arm64`; empty is all five, and a stable always builds all five) and `version` (the tag of a beta or stable; empty for canary, test and update-test, which takes no targets either). Each run is named
`<kind> <ref> <sha>`.

What a build checks before packing:

- the commit fetched is `sha`, and for a beta or stable the GitLab tag `ref` still points at it;
- a stable's version is the one in `dynwork/packages/branding/src/identity.ts` and `dynwork/releases/<version>.md`
  exists (its notes); a beta's is `<that version>-beta.N`;
- a canary's version is `bun dynwork/script/canary.ts version <run number + CANARY_RUN_OFFSET>`;
- a beta or stable with `dynwork/releases/<version>.rollout.json` is a staged rollout: `bun dynwork/script/rollout.ts`
  checks the file is that version's (`{ "version", "orgs"?, "percent"? }`), and it is published as `rollout.json` in
  the release, before the feeds (a beta's also in `dynwork-beta`; a release without one removes an earlier one from
  `dynwork-beta`). Installs read it from their feed and decide on the device (the code's `dynwork/README.md`,
  "Staged rollout").

## Settings this repository relies on

- Environment `release`, deployable from `main` only. Every job runs in it. It holds the GitLab deploy token
  (`GITLAB_DEPLOY_USER`, `GITLAB_DEPLOY_TOKEN`, read-only on the code), the self-signed macOS certificate
  (`MAC_SELF_SIGNED_P12`, the `.p12` in base64, and `MAC_SELF_SIGNED_PASSWORD`) and, once signing exists, the signing
  secrets.
- Repository variables: `CANARY_RUN_OFFSET` (`1000`: run numbers restarted here, and canary versions must keep
  climbing past `0.5.1-canary.85`), `MAC_SIGNING` and `WINDOWS_SIGNING` (`false`).
- With `MAC_SIGNING` not `true`, the macOS packing step imports the self-signed `.p12` into a keychain made for the
  run, signs from it (`DYNWORK_MAC_KEYCHAIN`) and deletes it; a commit from before that mode packs ad hoc. The
  certificate is never replaced: a new one would make every Mac reinstall by hand. Its backup is in the GitLab
  project's CI/CD variables (`MAC_SELF_SIGNED_P12_BACKUP`, `MAC_SELF_SIGNED_PASSWORD_BACKUP`, masked and hidden).
- With `MAC_SIGNING=true` the macOS packs are signed with the Developer ID and notarized; they need the `release`
  secrets `CSC_LINK` (the `.p12`, base64), `CSC_KEY_PASSWORD`, `APPLE_API_KEY_P8` (the App Store Connect `.p8`,
  base64), `APPLE_API_KEY_ID` and `APPLE_API_ISSUER`. With `WINDOWS_SIGNING=true` the Windows pack is signed with
  Azure Artifact Signing; it needs `AZURE_SIGNING_ENDPOINT`, `AZURE_SIGNING_PROFILE`, `AZURE_SIGNING_ACCOUNT`,
  `AZURE_SIGNING_PUBLISHER`, `AZURE_TENANT_ID`, `AZURE_CLIENT_ID` and `AZURE_CLIENT_SECRET`. Only the signing step of
  that platform sees them.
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
