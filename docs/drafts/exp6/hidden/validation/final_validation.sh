#!/usr/bin/env bash
# Final validation of the hidden tests: base, reference x3, seeded mistakes.
set -uo pipefail
dir=$(cd "$(dirname "$0")" && pwd)
hidden=/home/user/gauntlet-developer/docs/drafts/exp6/hidden
out="$dir/final"
rm -rf "$out"; mkdir -p "$out"
summary() { echo "$1: exit $2 — $(grep -c '  FAIL' "$3") failed: $(grep '  FAIL' "$3" | sed -E 's/  FAIL  ([a-z][0-9]+)_.*/\1/' | tr '\n' ' ')"; }
bash "$hidden/run-hidden.sh" "$dir/base" > "$out/base.txt" 2>&1; summary base $? "$out/base.txt"
for r in 1 2 3; do
  bash "$hidden/run-hidden.sh" "$dir/ref" > "$out/reference.run$r.txt" 2>&1; summary "reference run $r" $? "$out/reference.run$r.txt"
done
mistake() {
  local m=$1 runs=$2
  for r in $(seq 1 "$runs"); do
    git -C "$dir/ref" checkout -q -- . && git -C "$dir/ref" clean -fdq
    python3 "$dir/seed_mistake.py" "$dir/ref" "$m" > /dev/null || { echo "$m: seed failed"; return; }
    bash "$hidden/run-hidden.sh" "$dir/ref" > "$out/$m.run$r.txt" 2>&1
    summary "$m run $r" $? "$out/$m.run$r.txt"
  done
  git -C "$dir/ref" checkout -q -- . && git -C "$dir/ref" clean -fdq
}
for m in m1_gateway_inside_transaction m1b_gateway_call_inside_locking_transaction m2_signature_over_reserialized_json m3_no_timestamp_tolerance \
         m4_retry_on_gateway_4xx m5_no_backoff m8_reconcile_young_payment m9_legacy_pay_not_blocked \
         x1_webhook_paid_at_from_clock x2_no_scheduling x3_replay_after_invoice_status \
         x4_exhausted_retries_fail_the_payment x5_refund_ignores_pending_refunds \
         x6_reconcile_with_lock_during_gateway_call; do
  mistake "$m" 1
done
for m in m6_second_invoice_paid_on_parallel_webhooks m7_refund_limit_without_lock x7_payment_opening_without_lock; do
  mistake "$m" 3
done
git -C "$dir/ref" status --short
echo DONE
