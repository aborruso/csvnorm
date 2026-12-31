# Deployment Checklist

Procedure to release a new version to PyPI.

**NOTE**: Publishing to PyPI is now **fully automated** via GitHub Actions using Trusted Publishing. You only need to push a tag to trigger the release workflow.

With Claude Code, `/release X.Y.Z` runs this whole procedure (`.claude/skills/release/`), asking for confirmation before the merge and before the tag.

## Prerequisites

**IMPORTANT**: Always use `uv` and the project venv for local testing, never `pip3 --break-system-packages`.

```bash
# Install uv (if not already installed)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dev dependencies in the project venv
source .venv/bin/activate
uv pip install -e ".[dev]"
```

## Full Procedure

**Overview**:
1. Update version in `pyproject.toml`
2. Run tests locally
3. Merge a release PR into `main`, then push the tag (triggers automatic PyPI publish)
4. **Create GitHub Release manually** (workflow does NOT do this)
5. Verify installation from PyPI

### 1. Update version

Update the version number in `pyproject.toml`:

```toml
[project]
version = "0.3.0"  # <- update here
```

**Sanity check before tagging:**

```bash
rg '^version = "' -n pyproject.toml
```

### 2. Local tests

**IMPORTANT**: Always use the existing `.venv` with `uv`.

```bash
# Activate venv
source .venv/bin/activate

# Install editable with dev dependencies
uv pip install -e ".[dev]"

# Run tests
pytest tests/ -v

# Manual tests
csvnorm test/utf8_basic.csv -f
csvnorm test/latin1_semicolon.csv -d ';' -f -V
```

### 3. Release PR, then tag

A release always goes through a pull request, never a direct push to `main`.

```bash
# Release branch, with the version bump and the LOG.md entry
git switch -c release/0.3.0
git add pyproject.toml LOG.md  # plus any other modified files
git commit -m "chore: release 0.3.0"
git push -u origin release/0.3.0
gh pr create --base main

# After the checks are green and the PR is merged
git switch main
git pull --ff-only

# Create and push the tag: this publishes to PyPI
git tag v0.3.0
git push origin v0.3.0
```

A version published on PyPI cannot be replaced: check that `main` is green before pushing the tag.

**The GitHub Actions workflow will automatically:**
1. Run tests on Python 3.11-3.13
2. Build the package
3. Publish to PyPI using Trusted Publishing
4. Create attestations for the release

**⚠️ IMPORTANT**: The workflow does **NOT** create a GitHub Release. You must create it manually in step 4.

You can monitor the workflow at: https://github.com/aborruso/csvnorm/actions

### 4. Create GitHub Release (REQUIRED)

**Wait for the workflow to complete successfully**, then create the GitHub Release.

**Release notes MUST be user-oriented**: describe what users can do now, include usage examples (code blocks), and explain the benefit. Internal changes (refactoring, test additions) go under a separate "Internal" section. Avoid implementation jargon.

```bash
# Create release notes file
cat > /tmp/release_notes.md << 'EOF'
## Features
- Feature description with usage example

## Bug Fixes
- Fix description

## Internal
- Refactoring, test additions, etc.

Full Changelog: https://github.com/aborruso/csvnorm/compare/v0.2.0...v0.3.0
EOF

# Create GitHub Release using gh CLI
gh release create v0.3.0 --repo aborruso/csvnorm \
  --title "v0.3.0" \
  --notes-file /tmp/release_notes.md

# Alternative: Create via web UI
# 1. Go to: https://github.com/aborruso/csvnorm/releases/new
# 2. Select tag: v0.3.0
# 3. Fill in title and description
```

**Why this is required**: The GitHub Release page shows "Latest" releases to users. Without this step, the releases page will still show the old version as latest, even though PyPI has the new version.

### 5. Post-release verification

```bash
# Verify PyPI install (wait a few minutes after workflow completes)
pip install --upgrade csvnorm
csvnorm --version

# Verify GitHub Release is marked as "Latest"
# Visit: https://github.com/aborruso/csvnorm/releases
```

## Fix Post-Release

**The version is already on PyPI**: PyPI refuses a second upload of the same version, so never move or reuse the tag. Fix the code and release a new patch version (`0.3.1`) with the full procedure. If the broken version can damage data, also yank it from the project page on PyPI: `pip install csvnorm` then skips it, and whoever pins that exact version can still install it.

**The workflow failed before the publish job**: nothing was published, so the version is still free. If the cause was temporary, re-run the failed jobs. If the code needs a fix, delete the tag, merge the fix through a PR and tag again:

```bash
# 0.3.0 must not be in the list of published versions
curl -s -H 'Accept: application/vnd.pypi.simple.v1+json' https://pypi.org/simple/csvnorm/ | jq -c .versions

git tag -d v0.3.0
git push origin :refs/tags/v0.3.0
```

**Only the release notes are wrong**: `gh release edit v0.3.0 --notes-file <file>`.

## Automated Deployment

The project uses **GitHub Actions with Trusted Publishing** to automatically publish to PyPI.

### Workflow: `.github/workflows/publish-pypi.yml`

Triggered on tag push (`v*`):
1. **Build job**: Creates wheel and sdist packages
2. **Test job**: Runs tests on Python 3.11-3.13 matrix
3. **Publish job**: Uploads to PyPI using OIDC trusted publishing (no tokens needed!)

### Trusted Publishing Setup

Configured on PyPI at: https://pypi.org/manage/account/publishing/

- **Owner**: `aborruso`
- **Repository**: `csvnorm`
- **Workflow**: `publish-pypi.yml`
- **Environment**: `pypi`

No API tokens are stored in GitHub secrets. GitHub Actions authenticates directly with PyPI using OIDC.

## Manual Build Testing (Optional)

If you want to test the build locally before releasing:

```bash
# Clean previous builds
rm -rf dist/ build/ src/*.egg-info/

# Build the package
python3 -m build

# Test install in a clean venv with uv
uv venv test_venv
source test_venv/bin/activate
uv pip install dist/csvnorm-*.whl
csvnorm --version
csvnorm test/utf8_basic.csv -f
deactivate
rm -rf test_venv
```

## Troubleshooting

**Workflow fails on "File already exists":**
- You tried to republish an existing version
- Increment version in `pyproject.toml` and release it through a new PR and tag

**Workflow fails on test matrix:**
- Check that `requires-python` in `pyproject.toml` matches the matrix
- Python 3.9 and 3.10 are no longer supported (requires-python = ">=3.11", required by duckdb>=2.0.0)

**Trusted publisher authentication fails:**
- Verify configuration at https://pypi.org/manage/account/publishing/
- Ensure workflow name, environment name, and repository match exactly

**Import errors after install:**
- Verify package structure in `src/`
- Check `[tool.setuptools.packages.find]` in `pyproject.toml`

**Missing dependencies:**
- Verify `dependencies` in `pyproject.toml`
- Test in a clean venv before releasing

## Notes

- Never commit files in `dist/` to the repo
- Keep `.gitignore` up to date
- GitHub Actions handles all build and publish steps automatically
- No PyPI tokens needed (using Trusted Publishing with OIDC)
