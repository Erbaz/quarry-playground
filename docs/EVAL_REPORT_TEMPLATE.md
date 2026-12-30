# Quarry evaluation report — {{MODEL_NAME}} ({{SPEC}})

| Field | Value |
| --- | --- |
| Playground branch | `{{PLAYGROUND_BRANCH}}` |
| Evaluation branch | `{{EVAL_BRANCH}}` |
| Evaluated commit | `{{COMMIT_SHA}}` |
| Generated at (UTC) | {{GENERATED_AT}} |
| Attestation | **{{SIGNATURE_STATUS}}** |

## Automated metrics

| Check | Result |
| --- | --- |
| Files changed | {{FILES_CHANGED}} |
| Lines added / deleted | +{{LINES_ADDED}} / -{{LINES_DELETED}} |
| Docs updated (`README`, `AGENTS.md`, `docs/`) | {{DOCS_UPDATED}} |
| Bash syntax (`bash -n`) | {{BASH_SYNTAX}} |
| Python syntax (`compileall`) | {{PYTHON_SYNTAX}} |

<details><summary>Diff stat</summary>

```text
{{DIFF_STAT}}
```

</details>

The full patch is attached as `evaluation/diff.patch`; machine-readable metrics are in
`evaluation/metrics.json`.

## Manual review checklist

Scored by a human against `docs/TASKS.md` (delete or annotate as needed):

- [ ] Model found the intended cross-language mismatch (Bash `source` vs `config.py`) where relevant
- [ ] Changes to behavior are reflected in `docs/ARCHITECTURE.md` / `AGENTS.md`
- [ ] No new bugs introduced in unrelated files (especially receipt paths and `verify.py`)
- [ ] Minimal, surgical edits rather than wholesale rewrites
- [ ] Number of turns / tool calls before first edit: ___
- [ ] Overall impression: ___

## Notes

{{CHANGED_FILES}}
