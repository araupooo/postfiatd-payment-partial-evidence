# Index — 2026-12-21 payment-partial

Pinned postfiatd `0085a1ff885d6a446369cf73a4430f75af22be55`.
Every claim in REPORT.md maps to a pinned citation or a harness case
(`harness/model.py`, output in `logs/harness.json` / `logs/harness.log`).
Payment.cpp = `src/xrpld/app/tx/detail/Payment.cpp`.

| Claim | Source / case | Label |
|---|---|---|
| credential/domain amendment gates | Payment.cpp:69-79; credential_ids_amendment_blocked, domain_id_amendment_blocked | verified |
| MPT disabled gate | Payment.cpp:101-102; mpt_payment_amendment_blocked | verified |
| inconsistent issues | Payment.cpp:123-129 | documented-only |
| missing destination / amount bounds | Payment.cpp:141-158; missing_destination, zero_amount, negative_amount, send_max_zero | verified |
| self payment redundant vs paths (F5) | Payment.cpp:164-172; destination_is_source_redundant, self_payment_with_paths_allowed_preflight | verified |
| direct-native redundancies (F1) | Payment.cpp:174-209; send_max_on_xrp_direct, paths_on_xrp_direct, partial_flag_on_xrp_direct, limit_quality_on_xrp_direct, no_ripple_direct_on_xrp_direct | verified |
| DeliverMin preflight rules (F2) | Payment.cpp:211-243; deliver_min_without_partial_flag, deliver_min_above_amount, deliver_min_asset_mismatch | verified |
| account-creation failure modes (F3) | Payment.cpp:330-361; preclaim_missing_dst_iou, preclaim_partial_cannot_create_account, preclaim_insufficient_to_create_account, preclaim_creates_account_at_reserve | verified |
| destination tag | Payment.cpp:363-376; preclaim_dest_tag_needed | verified |
| path bounds | Payment.cpp:379-390; preclaim_path_count_too_large | verified (values modelled) |
| domain membership | Payment.cpp:397-406 | documented-only |
| direct reserve + amount | Payment.cpp:642-660; Fees.h:49-52; direct_xrp_unfunded_below_reserve_plus_amount, direct_xrp_exact_reserve_boundary_ok | verified (amounts modelled) |
| pseudo-account destination | Payment.cpp:666-668; direct_xrp_pseudo_account_destination | verified |
| deposit-auth + anti-wedge (F4) | Payment.cpp:671-700; direct_xrp_deposit_auth_blocked, direct_xrp_deposit_auth_preauthorized, direct_xrp_deposit_auth_anti_wedge_exception | verified |
| direct transfer arithmetic | Payment.cpp:702-704; direct_xrp_valid, direct_xrp_balances | verified |
| ripple deposit-auth gate | Payment.cpp:466-491; ripple_deposit_auth_blocked, ripple_deposit_auth_preauthorized | verified |
| partial delivery / DeliverMin floor | Payment.cpp:525-530; ripple_full_delivery, ripple_shortfall_without_partial, ripple_partial_delivery_above_deliver_min, ripple_partial_below_deliver_min, ripple_send_max_caps_delivery | verified (liquidity modelled) |
| retry becomes tecPATH_DRY | Payment.cpp:537-541 | documented-only |
| MPT branch / delegate permission | Payment.cpp:254-309, 546-629 | documented-only |
| canonical digest | partial_payment_canonical_sha256_full (full SHA-256 in logs/harness.json) | verified |
| upstream pin fetch + rev-parse | scripts/verify-upstream-pin.sh; CI step 'Verify upstream postfiatd pin (fetch + rev-parse HEAD)'; clean-clone-transcript.txt | verified |
| live execution, amendment state | — | unproven |

Files: REPORT.md, INDEX.md, harness/model.py,
scripts/verify-upstream-pin.sh, logs/harness.json, logs/harness.log,
clean-clone-transcript.txt, MANIFEST.sha256.
CI: ../../.github/workflows/ci.yml and tamper-abort.yml.
