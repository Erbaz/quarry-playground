#!/usr/bin/env bash
# Manifest and receipt helpers.
# A manifest line is: "<sha256>  <relative-path>  <line-count>"
# Receipts are JSON files emitted by Python workers under state/receipts/<run-id>/.

q_manifest_path() {
    printf '%s/%s' "$(q_run_dir "$1")" "MANIFEST.sha256"
}

q_write_manifest() {
    local run_id="$1"
    local dir
    local out
    local f base sum lines

    dir="$(q_run_dir "$run_id")"
    out="$(q_manifest_path "$run_id")"
    : > "$out" || return 1

    for f in "$dir"/shards/*.jsonl; do
        [[ -f "$f" ]] || continue
        base="$(basename "$f")"
        sum="$(sha256sum "$f" | awk '{print $1}')"
        lines="$(wc -l < "$f" | tr -d ' ')"
        printf '%s  %s  %s\n' "$sum" "$base" "$lines" >> "$out"
    done
    q_info "wrote manifest $out ($(wc -l < "$out" | tr -d ' ') entries)"
}

q_verify_manifest_checksums() {
    local run_id="$1"
    local dir
    local sum base lines actual_sum actual_lines rc=0

    dir="$(q_run_dir "$run_id")"
    while read -r sum base lines; do
        [[ -n "${sum:-}" ]] || continue
        actual_sum="$(sha256sum "$dir/shards/$base" 2>/dev/null | awk '{print $1}')"
        actual_lines="$(wc -l < "$dir/shards/$base" 2>/dev/null | tr -d ' ')"
        if [[ "$sum" != "$actual_sum" ]]; then
            q_error "checksum mismatch for $base"
            rc=1
        fi
        if [[ "$lines" != "$actual_lines" ]]; then
            q_warn "line count drift for $base: expected $lines got $actual_lines"
        fi
    done < "$(q_manifest_path "$run_id")"
    return "$rc"
}

q_receipt_dir() {
    printf '%s/receipts/%s' "$QUARRY_STATE_DIR" "$1"
}

q_count_receipts() {
    local d
    d="$(q_receipt_dir "$1")"
    [[ -d "$d" ]] || { printf '0'; return; }
    find "$d" -maxdepth 1 -name '*.receipt.json' -type f | wc -l | tr -d ' '
}

q_write_stage_receipt() {
    local run_id="$1" stage="$2" status="$3" detail="${4:-}"
    local d out
    d="$(q_receipt_dir "$run_id")"
    mkdir -p "$d"
    out="$d/${stage}.receipt.json"
    printf '{"stage":"%s","run_id":"%s","status":"%s","detail":"%s","recorded_at":"%s"}\n' \
        "$stage" "$run_id" "$status" "$detail" "$(q_timestamp)" > "$out"
}
