# Postfiatd payment and partial-payment evidence pack

Date: 2026-12-21. Pinned postfiatd commit
`0085a1ff885d6a446369cf73a4430f75af22be55`.
Labels: **verified** (pinned source text + runnable model case),
**documented-only** (pinned text read, no model case),
**modelled** (stand-in mechanism, not the wire/ledger implementation),
**unproven** (not established by this pack).

Citations are `src/xrpld/app/tx/detail/Payment.cpp` at the pinned commit
unless another path is given. Line numbers were read from a local
checkout of the pinned commit, and `scripts/verify-upstream-pin.sh`
re-fetches that commit and greps cited lines.

## Protocol map

### Preflight (Payment.cpp:93-251)

| Area | Source | Rule | Label |
|---|---|---|---|
| credential / domain gates | Payment.cpp:69-79 | CredentialIDs without `featureCredentials`, DomainID without `featurePermissionedDEX` -> amendment-blocked | verified |
| MPT gate | Payment.cpp:101-107 | MPT payment without `featureMPTokensV1` -> `temDISABLED`; MPT with Paths -> `temMALFORMED` | verified (disabled case) |
| inconsistent issues | Payment.cpp:123-129 | SendMax asset inconsistent with Amount asset -> `temMALFORMED` | documented-only |
| destination present | Payment.cpp:141-146 | empty destination -> `temDST_NEEDED` | verified |
| amount bounds | Payment.cpp:148-158 | SendMax <= 0 or Amount <= 0 -> `temBAD_AMOUNT` | verified |
| self payment | Payment.cpp:164-172 | source == destination, same asset, no paths -> `temREDUNDANT`; with paths it passes preflight (arbitrage) | verified |
| direct-native redundancies | Payment.cpp:174-209 | XRP-to-XRP with SendMax / Paths / partial flag / limit-quality / no-ripple-direct -> `temBAD_SEND_XRP_MAX` / `_PATHS` / `_PARTIAL` / `_LIMIT` / `_NO_DIRECT` | verified |
| DeliverMin rules | Payment.cpp:211-243 | DeliverMin without partial flag, <= 0, wrong asset, or > Amount -> `temBAD_AMOUNT` | verified |

### Preclaim destination side (Payment.cpp:312-409)

| Area | Source | Rule | Label |
|---|---|---|---|
| missing destination, non-native | Payment.cpp:330-337 | -> `tecNO_DST` | verified |
| partial cannot create account | Payment.cpp:338-347 | partial payment to nonexistent account -> `telNO_DST_PARTIAL` | verified |
| insufficient to create | Payment.cpp:348-361 | native amount < accountReserve(0) -> `tecNO_DST_INSUF_XRP` | verified |
| destination tag | Payment.cpp:363-376 | `lsfRequireDestTag` without tag -> `tecDST_TAG_NEEDED` | verified |
| path bounds | Payment.cpp:379-390 | too many/too long paths on open ledger -> `telBAD_PATH_COUNT` | verified (bound values modelled) |
| domain membership | Payment.cpp:397-406 | DomainID payments require both accounts in domain -> `tecNO_PERMISSION` | documented-only |

### Direct native payment (doApply, Payment.cpp:631-720)

| Area | Source | Rule | Label |
|---|---|---|---|
| reserve + amount | Payment.cpp:642-660; `include/xrpl/protocol/Fees.h:49-52` | prior balance < amount + max(reserve(ownerCount), fee) -> `tecUNFUNDED_PAYMENT` | verified (amounts modelled) |
| pseudo-account destination | Payment.cpp:666-668 | -> `tecNO_PERMISSION` | verified |
| deposit authorization | Payment.cpp:671-700 | `lsfDepositAuth` destination needs preauthorization, except the anti-wedge case: destination balance and amount both <= base reserve | verified |
| transfer | Payment.cpp:702-704 | source debited, destination credited exactly Amount | verified |

### Ripple / partial branch (doApply, Payment.cpp:474-545)

| Area | Source | Rule | Label |
|---|---|---|---|
| deposit-auth gate | Payment.cpp:466-472, 476-491 | ripple payment to deposit-auth destination needs preauthorization or self-payment | verified |
| partial delivery | Payment.cpp:525-530 | success with actual < Amount records delivered amount, unless below DeliverMin -> `tecPATH_PARTIAL` | verified (liquidity modelled) |
| retry becomes dry | Payment.cpp:537-541 | RippleCalc retry result is claimed as `tecPATH_DRY` | documented-only |
| MPT branch | Payment.cpp:546-629 | transfer-rate adjustment, partial shrink to SendMax, `tecPATH_PARTIAL` below DeliverMin | documented-only |

## Findings

- **F1 (verified): partial payment is impossible for direct native
  payments by construction.** Preflight rejects the partial flag,
  SendMax, Paths, limit-quality, and no-ripple-direct on XRP-to-XRP
  (174-209), so "delivered less than Amount" can only arise on the
  ripple/MPT branches. A sender who sets tfPartialPayment on a plain
  native payment gets `temBAD_SEND_XRP_PARTIAL`, not a partial fill.
  Cases: `partial_flag_on_xrp_direct`, `send_max_on_xrp_direct`,
  `paths_on_xrp_direct`.
- **F2 (verified): DeliverMin is a floor, not a target, and it is
  validated only in preflight.** DeliverMin > Amount, wrong asset, or
  present without the partial flag all fail `temBAD_AMOUNT` before any
  ledger access (211-243); at apply time the only DeliverMin check is
  actual < DeliverMin -> `tecPATH_PARTIAL` (526-528). Cases:
  `deliver_min_above_amount`, `deliver_min_without_partial_flag`,
  `ripple_partial_below_deliver_min`.
- **F3 (verified): account creation has three distinct failure modes.**
  Non-native to a missing destination is `tecNO_DST`, partial native is
  `telNO_DST_PARTIAL`, and native below base reserve is
  `tecNO_DST_INSUF_XRP` (330-361) — only the middle one is a retry-class
  `tel` code, so client retry logic must distinguish them. Cases:
  `preclaim_missing_dst_iou`, `preclaim_partial_cannot_create_account`,
  `preclaim_insufficient_to_create_account`,
  `preclaim_creates_account_at_reserve`.
- **F4 (verified): the deposit-auth anti-wedge exception is amount- and
  balance-bounded.** A deposit-auth destination that has spent itself
  to <= base reserve can still receive <= base reserve without
  preauthorization (690-692), preventing permanent lockout; anything
  larger needs preauthorization. Cases:
  `direct_xrp_deposit_auth_anti_wedge_exception`,
  `direct_xrp_deposit_auth_blocked`,
  `direct_xrp_deposit_auth_preauthorized`.
- **F5 (verified): self-payment is redundant only without paths.**
  Same-asset self-payment fails `temREDUNDANT` (164-172), but adding
  Paths makes it a legitimate arbitrage shape that passes preflight.
  Cases: `destination_is_source_redundant`,
  `self_payment_with_paths_allowed_preflight`.

## Negative cases covered by the harness

Zero/negative amount, missing destination, destination-is-source,
SendMax/Paths/partial/limit-quality/no-direct on direct native,
DeliverMin without partial flag / above amount / wrong asset, zero
SendMax, MPT and credential/domain amendment blocks, missing
destination (IOU, partial, insufficient-to-create), destination tag
needed, path count too large, unfunded direct payment, pseudo-account
destination, deposit-auth blocked, ripple shortfall without partial,
partial below DeliverMin, SendMax-capped delivery. Full
expected/actual list in `logs/harness.json`.

## What this does not prove

- Live ledger execution: no node was run, no transaction submitted, no
  funds moved. **Unproven.**
- RippleCalc pathfinding/liquidity: the harness models achievable
  delivery as send-max times a single rate; order-book crossing,
  quality, and path construction are not reproduced. **Modelled.**
- Exact reserve amounts and path bound values (MaxPathSize/
  MaxPathLength): modelled; only the check locations are pinned.
  **Modelled.**
- MPT transfer-rate branch and delegate-permission checks
  (Payment.cpp:254-309, 546-629): read, no model case.
  **Documented-only.**
- Amendment activation state on any live network. **Unproven.**

## Reproduction

```sh
python3 harness/model.py            # JSON on stdout, PASS line on stderr
bash scripts/verify-upstream-pin.sh # fetch postfiatd at the pinned commit,
                                    # print git rev-parse HEAD, grep cited lines
sha256sum -c MANIFEST.sha256        # from this evidence directory
```

The upstream pin check fetches
`https://github.com/postfiatorg/postfiatd.git` at depth 1 for commit
`0085a1ff885d6a446369cf73a4430f75af22be55`, checks out `FETCH_HEAD`,
prints `git rev-parse HEAD`, asserts it equals the pin, and greps the
cited error-code lines. CI runs it as the step
"Verify upstream postfiatd pin (fetch + rev-parse HEAD)".
CI (`.github/workflows/ci.yml`) also runs the harness, verifies the
manifest, checks one-byte tamper detection, and repeats both from a
clean clone at the exact commit. `.github/workflows/tamper-abort.yml`
is the separate expected-failure run.
