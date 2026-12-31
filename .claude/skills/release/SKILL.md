---
name: release
description: Release a new csvnorm version, from the version bump to the verified PyPI package.
argument-hint: "[version]"
disable-model-invocation: true
---

# Release csvnorm

A release has two **gates**: the PR merge and the tag push. Before each one, show the user what is about to happen and wait for an explicit yes in this conversation. The tag push publishes to PyPI, and a published version number can never be reused: a mistake after that gate is fixed with a new patch version.

Where `DEPLOYMENT.md` differs, this file wins: a release always goes through a PR, and a published tag is never moved. `DEPLOYMENT.md` stays the reference for Trusted Publishing and troubleshooting.

## 1. Scope

Start from an up-to-date `main` with no uncommitted tracked files. Read every commit since the last tag (`git log $(git describe --tags --abbrev=0)..main`) and the matching `LOG.md` entries.

Version: the argument if given, otherwise propose one. New option or behavior: minor. Only fixes: patch. A script that worked before and breaks now: major, or minor with a "Breaking change" section, for the user to decide.

Done when every commit is either in the list of user-visible changes or marked internal, and the user has agreed on the version.

## 2. Release branch

On `release/X.Y.Z`:

- `version` in `pyproject.toml` (the only place that holds it)
- `LOG.md`: version in the headings of the entries being released, plus a `release X.Y.Z` line
- test count in `CLAUDE.md`, if it changed
- release notes in `tmp/release_notes_vX.Y.Z.md`, as in "Release notes" below

Then run `.claude/skills/release/check.sh`: tests, mypy, wheel build, and the wheel installed in an isolated environment. After that, use the built wheel to run every example in the release notes and compare the output with what the notes say.

Done when `check.sh` ends with `ALL OK` for version X.Y.Z and every example does what the notes say.

## 3. PR, then gate one

Stage files by name (`uv.lock` is untracked on purpose). Commit `chore: release X.Y.Z` with one or two lines of body, push, open the PR with a user-oriented description. Wait for CI.

Show the user the PR link, the CI result and the release notes. **Gate: merge.**

After the yes: `gh pr merge N --merge`, update `main`, check that the branch is an ancestor of `main`, note its SHA, delete it locally and on GitHub.

## 4. Gate two, then tag

Check that `main` holds version X.Y.Z, its CI run is green, and neither the tag nor `https://pypi.org/pypi/csvnorm/X.Y.Z/json` exists yet. **Gate: tag push**, unless the user's yes to the merge clearly covered publishing too.

`git tag vX.Y.Z && git push origin vX.Y.Z`, then follow the `publish-pypi.yml` run to the end.

Done when the run is green and PyPI serves X.Y.Z. If the run fails before the publish job, nothing was published: report the cause and ask how to go on.

## 5. GitHub release

The workflow does not create it:

`gh release create vX.Y.Z --verify-tag --title "vX.Y.Z" --notes-file tmp/release_notes_vX.Y.Z.md`

Done when `gh release list` marks it `Latest`, and the package from PyPI passes `uv tool run --isolated --refresh --from csvnorm==X.Y.Z csvnorm -v` and one example from the notes. PyPI can take a minute to serve a new version.

## 6. Close

- Archive the OpenSpec changes that were released (`openspec archive <id> --yes`, then `openspec validate --all --strict`) on a branch, with its own PR. Changes with open tasks stay.
- Tick the release items in `tasks/todo.md` (ignored by git), with date, PR and merge SHA.
- For each issue fixed in the release and opened by someone else, draft a short reply with the release link, and post it only after the user approves the text.
- Offer to update the installed command: `uv tool install --force csvnorm==X.Y.Z`.

Finish with a report: version, PR, tag, PyPI and release links, and whatever is still open.

## Release notes

In English. In this order:

1. **Opening paragraph**, no heading: what changes for the user, told through a concrete case, such as a file that came out broken and now comes out right. It should make the reader want to update.
2. A short command example with its real output.
3. `Breaking change`, only if there is one: before, after, who is affected.
4. New features, then bug fixes, in user terms, with issue links. Thank by login whoever reported an issue.
5. `Internal`: refactoring, tests, CI.
6. `Full Changelog: https://github.com/aborruso/csvnorm/compare/vPREVIOUS...vX.Y.Z`

`gh release view v1.5.1` is a good model.

Public text (commits, PR, notes, comments) must not contain a Claude session link: check with `grep -c 'claude.ai/code/session'`.
