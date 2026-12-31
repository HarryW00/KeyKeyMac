# Reference: GitHub CLI Release Publication

- **Verified**: 2026-12-31 via local `gh release create --help` / `gh release edit --help` and https://cli.github.com/manual/gh_release_create

## External CLI: `gh release create`

```
gh release create [<tag>] [<filename>... | <pattern>...]
```

Relevant flags:

| Flag | Effect |
|---|---|
| `-F, --notes-file <file>` | Read release notes from a file (`-` reads stdin) |
| `-n, --notes <string>` | Release notes text; when used with `--generate-notes`, additional notes are **prepended** to auto-generated notes |
| `--generate-notes` | Automatically generate title/notes via GitHub Release Notes API (cannot supply curated body alone; curated content not preserved) |
| `--notes-start-tag <tag>` | Starting tag for generated notes |
| `--verify-tag` | Abort if the git tag does not already exist on remote |
| `--target <branch>` | Target branch/commit for auto-created tag |
| `-t, --title <string>` | Release title |
| `-d, --draft` | Create as draft instead of publish |
| `--prerelease` / `--latest` | Release channel flags |

## External CLI: `gh release edit`

```
gh release edit <tag> --notes-file <file> [--title ...] [--draft=false]
```

- `-F, --notes-file file` updates existing release notes from a file; required when an existing tagged release is re-published/updated so curated notes + signing-status notice replace stale content.

## External CLI: `gh release upload`

```
gh release upload <tag> <asset>... [--clobber]
```

- `--clobber` replaces existing assets of same name. Design gate: only call after all verification and audit gates pass; never silently replace signed artifact with unsigned or vice versa; print/record build signing mode notice in release notes.

## Design usage

1. Render notes file in workflow before publishing:
   - generated signing-status notice (from actual build mode: unsigned/ad-hoc OR Developer ID signed + notarized/stapled).
   - body of curated `ReleaseNotes.md` (preserve bilingual Traditional Chinese + English content and download/checksum section).
   - optional auto-generated comparison footer: `**Full Changelog**: https://github.com/{owner}/{repo}/compare/{previous_tag}...{tag}` (compute previous tag from release list/tags; omit if no previous tag).
2. New release:
   ```sh
   gh release create "$TAG" dist/* \
     --title "KeyKey for macOS ${TAG}" \
     --notes-file "$NOTES_FILE" \
     --verify-tag
   ```
3. Existing release:
   ```sh
   gh release upload "$TAG" dist/* --clobber
   gh release edit "$TAG" --notes-file "$NOTES_FILE"
   ```
   (or fail/require explicit re-release policy when immutable releases enabled; GitHub immutability prevents asset modification after publish, so draft/create or new tag must be used).

## Failure modes / constraints

- `--generate-notes` alone does not preserve curated `ReleaseNotes.md` content; rejected by design.
- If curated `ReleaseNotes.md` missing/empty or generated signing-status notice absent, `render-release-notes.py` must exit nonzero before `gh` is called.
- `gh` authenticates via `GH_TOKEN` in publish job only; no token exposed to PR jobs.
- Immutable releases (if enabled) forbid tag/asset modification after publish; workflow must not assume `--clobber` always works.
