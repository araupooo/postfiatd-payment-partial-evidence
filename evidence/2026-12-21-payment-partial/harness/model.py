#!/usr/bin/env python3
"""Offline Payment / partial-payment model.

Pinned postfiatd 0085a1ff885d6a446369cf73a4430f75af22be55.
Mechanisms modelled from src/xrpld/app/tx/detail/Payment.cpp:
  checkExtraFeatures 69-79, getFlagsMask 82-91, preflight 93-251,
  preclaim 312-409, doApply 412-720 (ripple branch 474-545, MPT branch
  546-629, direct native branch 631-720).
Reserve formula: include/xrpl/protocol/Fees.h:49-52.

Assets are modelled as ("XRP",) native, ("IOU", currency, issuer), or
("MPT", id). Path liquidity is a single modelled rate (delivered per
send-max unit); RippleCalc itself is NOT reproduced. No ledger, no funds.
"""
import hashlib
import json
import sys

RESERVE_BASE = 10_000_000
RESERVE_INCREMENT = 2_000_000
XRP = ("XRP",)


def account_reserve(owner_count):
    return RESERVE_BASE + owner_count * RESERVE_INCREMENT


class Account:
    def __init__(self, balance, owner_count=0, flags=(), pseudo=False):
        self.balance = balance
        self.owner_count = owner_count
        self.flags = set(flags)
        self.pseudo = pseudo


class Ledger:
    def __init__(self):
        self.accounts = {}
        self.rules = {"featureCredentials": True,
                      "featurePermissionedDEX": True,
                      "featureMPTokensV1": True,
                      "featureDepositAuth": True,
                      "featureDepositPreauth": True}

    def add(self, name, balance, **kw):
        self.accounts[name] = Account(balance, **kw)

    # Payment::preflight, Payment.cpp:93-251
    def preflight(self, src, dst, amount, amount_asset=XRP, send_max=None,
                  send_max_asset=None, deliver_min=None,
                  deliver_min_asset=None, flags=(), has_paths=False,
                  credential_ids=False, domain_id=False):
        # checkExtraFeatures 69-79
        if credential_ids and not self.rules["featureCredentials"]:
            return "amendment-blocked:featureCredentials"
        if domain_id and not self.rules["featurePermissionedDEX"]:
            return "amendment-blocked:featurePermissionedDEX"
        mpt_direct = amount_asset[0] == "MPT"
        if mpt_direct and not self.rules["featureMPTokensV1"]:
            return "temDISABLED"                       # 101-102
        if mpt_direct and has_paths:
            return "temMALFORMED"                      # 106-107
        partial = "tfPartialPayment" in flags
        limit_quality = "tfLimitQuality" in flags
        no_direct = "tfNoRippleDirect" in flags
        # getMaxSourceAmount 51-67: SendMax if present else Amount asset
        src_asset = send_max_asset if send_max is not None else amount_asset
        max_source = send_max if send_max is not None else amount
        if (mpt_direct and amount_asset != src_asset) or \
                (not mpt_direct and src_asset[0] == "MPT"):
            return "temMALFORMED"                      # 123-129 inconsistent issues
        xrp_direct = src_asset == XRP and amount_asset == XRP
        if not dst:
            return "temDST_NEEDED"                     # 141-146
        if send_max is not None and max_source <= 0:
            return "temBAD_AMOUNT"                     # 148-152
        if amount <= 0:
            return "temBAD_AMOUNT"                     # 154-158
        if src == dst and src_asset == amount_asset and not has_paths:
            return "temREDUNDANT"                      # 164-172
        if xrp_direct and send_max is not None:
            return "temBAD_SEND_XRP_MAX"               # 174-179
        if (xrp_direct or mpt_direct) and has_paths:
            return "temBAD_SEND_XRP_PATHS"             # 180-186
        if xrp_direct and partial:
            return "temBAD_SEND_XRP_PARTIAL"           # 187-193
        if (xrp_direct or mpt_direct) and limit_quality:
            return "temBAD_SEND_XRP_LIMIT"             # 194-201
        if (xrp_direct or mpt_direct) and no_direct:
            return "temBAD_SEND_XRP_NO_DIRECT"         # 202-209
        if deliver_min is not None:
            if not partial:
                return "temBAD_AMOUNT"                 # 213-219
            if deliver_min <= 0:
                return "temBAD_AMOUNT"                 # 222-228
            if (deliver_min_asset or amount_asset) != amount_asset:
                return "temBAD_AMOUNT"                 # 229-236
            if deliver_min > amount:
                return "temBAD_AMOUNT"                 # 237-243
        return "tesSUCCESS"

    # Payment::preclaim, Payment.cpp:312-409 (destination side)
    def preclaim(self, dst, amount, amount_asset=XRP, flags=(),
                 dest_tag=None, path_count=0, path_length=0,
                 has_paths=False, send_max=None):
        sle = self.accounts.get(dst)
        if sle is None:
            if amount_asset != XRP:
                return "tecNO_DST"                     # 330-337
            if "tfPartialPayment" in flags:
                return "telNO_DST_PARTIAL"             # 338-347
            if amount < account_reserve(0):
                return "tecNO_DST_INSUF_XRP"           # 348-361
            return "tesSUCCESS:creates-account"
        if "lsfRequireDestTag" in sle.flags and dest_tag is None:
            return "tecDST_TAG_NEEDED"                 # 363-376
        # path bounds checked only on open ledger for ripple payments,
        # 379-390; MaxPathSize/MaxPathLength values modelled as 6/8
        if has_paths or send_max is not None or amount_asset != XRP:
            if path_count > 6 or path_length > 8:
                return "telBAD_PATH_COUNT"
        return "tesSUCCESS"

    # Direct native payment, doApply 631-720
    def direct_xrp(self, src, dst, amount, fee=10, deposit_preauthorized=False):
        sle_src = self.accounts[src]
        sle_dst = self.accounts.get(dst)
        if sle_dst is None:
            sle_dst = Account(0)
            self.accounts[dst] = sle_dst               # account creation 442-455
        reserve = account_reserve(sle_src.owner_count)  # 642-645
        # mPriorBalance < amount + max(reserve, fee), 649-660
        if sle_src.balance < amount + max(reserve, fee):
            return "tecUNFUNDED_PAYMENT"
        if sle_dst.pseudo:
            return "tecNO_PERMISSION"                  # 666-668
        if self.rules["featureDepositAuth"] and \
                "lsfDepositAuth" in sle_dst.flags:
            dst_reserve = account_reserve(0)           # 690
            # anti-wedge exception 691-692: small balance + small amount
            if amount > dst_reserve or sle_dst.balance > dst_reserve:
                if not (deposit_preauthorized or src == dst):
                    return "tecNO_PERMISSION"          # verifyDepositPreauth
        sle_src.balance -= amount                      # 702
        sle_dst.balance += amount                      # 703-704
        return "tesSUCCESS:delivered=%d" % amount

    # Ripple/partial branch outcome model, doApply 474-545.
    # liquidity_rate = delivered units per send-max unit (modelled).
    def ripple_payment(self, amount, send_max, deliver_min=None,
                       partial=False, liquidity_rate=1.0,
                       dst_deposit_auth=False, deposit_preauthorized=False,
                       src_is_dst=False):
        # deposit-auth gate for ripple payments, 466-472 / 476-491
        if dst_deposit_auth and not (deposit_preauthorized or src_is_dst):
            return "tecNO_PERMISSION"
        achievable = int(send_max * liquidity_rate)
        delivered = min(amount, achievable)
        if delivered < amount:
            if not partial:
                return "tecPATH_PARTIAL"               # 525-529 / 540
            if deliver_min is not None and delivered < deliver_min:
                return "tecPATH_PARTIAL"               # 526-528
            if delivered == 0:
                return "tecPATH_DRY"                   # retry -> dry, 537-541
            return "tesSUCCESS:delivered=%d:partial" % delivered  # ctx.deliver 530
        return "tesSUCCESS:delivered=%d" % delivered


def fresh():
    led = Ledger()
    led.add("alice", 100_000_000)
    led.add("bob", 50_000_000)
    return led


IOU = ("IOU", "USD", "gateway")
MPT = ("MPT", "mpt-1")


def run():
    cases = []

    def rec(name, expected, actual):
        cases.append({"case": name, "expected": expected,
                      "actual": actual, "pass": expected == actual})

    # --- Preflight ---
    led = fresh()
    rec("preflight_direct_xrp_ok", "tesSUCCESS",
        led.preflight("alice", "bob", 5_000_000))
    rec("zero_amount", "temBAD_AMOUNT", led.preflight("alice", "bob", 0))
    rec("negative_amount", "temBAD_AMOUNT",
        led.preflight("alice", "bob", -1))
    rec("missing_destination", "temDST_NEEDED",
        led.preflight("alice", "", 5_000_000))
    rec("destination_is_source_redundant", "temREDUNDANT",
        led.preflight("alice", "alice", 5_000_000))
    rec("self_payment_with_paths_allowed_preflight", "tesSUCCESS",
        led.preflight("alice", "alice", 5_000_000, amount_asset=IOU,
                      send_max=5_000_000, send_max_asset=IOU,
                      has_paths=True))
    rec("send_max_on_xrp_direct", "temBAD_SEND_XRP_MAX",
        led.preflight("alice", "bob", 5_000_000, send_max=6_000_000,
                      send_max_asset=XRP))
    rec("paths_on_xrp_direct", "temBAD_SEND_XRP_PATHS",
        led.preflight("alice", "bob", 5_000_000, has_paths=True))
    rec("partial_flag_on_xrp_direct", "temBAD_SEND_XRP_PARTIAL",
        led.preflight("alice", "bob", 5_000_000,
                      flags=("tfPartialPayment",)))
    rec("limit_quality_on_xrp_direct", "temBAD_SEND_XRP_LIMIT",
        led.preflight("alice", "bob", 5_000_000,
                      flags=("tfLimitQuality",)))
    rec("no_ripple_direct_on_xrp_direct", "temBAD_SEND_XRP_NO_DIRECT",
        led.preflight("alice", "bob", 5_000_000,
                      flags=("tfNoRippleDirect",)))
    rec("deliver_min_without_partial_flag", "temBAD_AMOUNT",
        led.preflight("alice", "bob", 5_000_000, amount_asset=IOU,
                      send_max=5_000_000, send_max_asset=IOU,
                      deliver_min=4_000_000))
    rec("deliver_min_above_amount", "temBAD_AMOUNT",
        led.preflight("alice", "bob", 5_000_000, amount_asset=IOU,
                      send_max=5_000_000, send_max_asset=IOU,
                      deliver_min=6_000_000,
                      flags=("tfPartialPayment",)))
    rec("deliver_min_asset_mismatch", "temBAD_AMOUNT",
        led.preflight("alice", "bob", 5_000_000, amount_asset=IOU,
                      send_max=5_000_000, send_max_asset=IOU,
                      deliver_min=4_000_000, deliver_min_asset=XRP,
                      flags=("tfPartialPayment",)))
    rec("send_max_zero", "temBAD_AMOUNT",
        led.preflight("alice", "bob", 5_000_000, amount_asset=IOU,
                      send_max=0, send_max_asset=IOU))
    rec("mpt_payment_amendment_blocked", "temDISABLED",
        _with(led, "featureMPTokensV1", False).preflight(
            "alice", "bob", 5_000_000, amount_asset=MPT))
    rec("credential_ids_amendment_blocked",
        "amendment-blocked:featureCredentials",
        _with(led, "featureCredentials", False).preflight(
            "alice", "bob", 5_000_000, credential_ids=True))
    rec("domain_id_amendment_blocked",
        "amendment-blocked:featurePermissionedDEX",
        _with(led, "featurePermissionedDEX", False).preflight(
            "alice", "bob", 5_000_000, domain_id=True))

    # --- Preclaim destination side ---
    led = fresh()
    rec("preclaim_missing_dst_iou", "tecNO_DST",
        led.preclaim("ghost", 5_000_000, amount_asset=IOU))
    rec("preclaim_partial_cannot_create_account", "telNO_DST_PARTIAL",
        led.preclaim("ghost", 50_000_000, flags=("tfPartialPayment",)))
    rec("preclaim_insufficient_to_create_account", "tecNO_DST_INSUF_XRP",
        led.preclaim("ghost", 5_000_000))
    rec("preclaim_creates_account_at_reserve", "tesSUCCESS:creates-account",
        led.preclaim("ghost", 10_000_000))
    tag = fresh(); tag.accounts["bob"].flags.add("lsfRequireDestTag")
    rec("preclaim_dest_tag_needed", ["tecDST_TAG_NEEDED", "tesSUCCESS"],
        [tag.preclaim("bob", 5_000_000),
         tag.preclaim("bob", 5_000_000, dest_tag=7)])
    rec("preclaim_path_count_too_large", "telBAD_PATH_COUNT",
        led.preclaim("bob", 5_000_000, amount_asset=IOU, has_paths=True,
                     path_count=7))

    # --- Direct native payment ---
    led = fresh()
    rec("direct_xrp_valid", "tesSUCCESS:delivered=5000000",
        led.direct_xrp("alice", "bob", 5_000_000))
    rec("direct_xrp_balances", [95_000_000, 55_000_000],
        [led.accounts["alice"].balance, led.accounts["bob"].balance])
    poor = Ledger(); poor.add("alice", 14_000_000); poor.add("bob", 0)
    rec("direct_xrp_unfunded_below_reserve_plus_amount",
        "tecUNFUNDED_PAYMENT", poor.direct_xrp("alice", "bob", 5_000_000))
    edge = Ledger(); edge.add("alice", 15_000_000); edge.add("bob", 0)
    rec("direct_xrp_exact_reserve_boundary_ok",
        "tesSUCCESS:delivered=5000000", edge.direct_xrp("alice", "bob",
                                                        5_000_000))
    pseudo = fresh(); pseudo.accounts["bob"].pseudo = True
    rec("direct_xrp_pseudo_account_destination", "tecNO_PERMISSION",
        pseudo.direct_xrp("alice", "bob", 5_000_000))
    da = fresh(); da.accounts["bob"].flags.add("lsfDepositAuth")
    rec("direct_xrp_deposit_auth_blocked", "tecNO_PERMISSION",
        da.direct_xrp("alice", "bob", 20_000_000))
    rec("direct_xrp_deposit_auth_preauthorized",
        "tesSUCCESS:delivered=20000000",
        da.direct_xrp("alice", "bob", 20_000_000,
                      deposit_preauthorized=True))
    wedge = Ledger(); wedge.add("alice", 100_000_000)
    wedge.add("bob", 5_000_000, flags=("lsfDepositAuth",))
    rec("direct_xrp_deposit_auth_anti_wedge_exception",
        "tesSUCCESS:delivered=5000000",
        wedge.direct_xrp("alice", "bob", 5_000_000))

    # --- Ripple / partial semantics (modelled liquidity) ---
    led = fresh()
    rec("ripple_full_delivery", "tesSUCCESS:delivered=5000000",
        led.ripple_payment(5_000_000, 6_000_000, liquidity_rate=1.0))
    rec("ripple_shortfall_without_partial", "tecPATH_PARTIAL",
        led.ripple_payment(5_000_000, 4_000_000, liquidity_rate=1.0))
    rec("ripple_partial_delivery_above_deliver_min",
        "tesSUCCESS:delivered=4000000:partial",
        led.ripple_payment(5_000_000, 4_000_000, deliver_min=3_000_000,
                           partial=True, liquidity_rate=1.0))
    rec("ripple_partial_below_deliver_min", "tecPATH_PARTIAL",
        led.ripple_payment(5_000_000, 2_000_000, deliver_min=3_000_000,
                           partial=True, liquidity_rate=1.0))
    rec("ripple_send_max_caps_delivery", "tecPATH_PARTIAL",
        led.ripple_payment(5_000_000, 4_000_000, liquidity_rate=0.5))
    rec("ripple_deposit_auth_blocked", "tecNO_PERMISSION",
        led.ripple_payment(5_000_000, 6_000_000, dst_deposit_auth=True))
    rec("ripple_deposit_auth_preauthorized", "tesSUCCESS:delivered=5000000",
        led.ripple_payment(5_000_000, 6_000_000, dst_deposit_auth=True,
                           deposit_preauthorized=True))

    # --- Canonical digest (full SHA-256) ---
    canonical = json.dumps(
        {"amount": 5_000_000, "deliver_min": 3_000_000,
         "partial": True, "send_max": 4_000_000},
        sort_keys=True).encode()
    rec("partial_payment_canonical_sha256_full",
        hashlib.sha256(canonical).hexdigest(),
        hashlib.sha256(json.dumps(
            {"send_max": 4_000_000, "partial": True,
             "deliver_min": 3_000_000, "amount": 5_000_000},
            sort_keys=True).encode()).hexdigest())

    return {"pinned_commit": "0085a1ff885d6a446369cf73a4430f75af22be55",
            "partial_payment_canonical_sha256":
                hashlib.sha256(canonical).hexdigest(),
            "cases": cases,
            "overall_pass": all(c["pass"] for c in cases)}


def _with(led, rule, value):
    clone = Ledger()
    clone.accounts = led.accounts
    clone.rules = dict(led.rules)
    clone.rules[rule] = value
    return clone


def main():
    result = run()
    print(json.dumps(result, indent=2, sort_keys=True))
    if not result["overall_pass"]:
        print("HARNESS ABORT", file=sys.stderr)
        return 1
    print("HARNESS PASS: all %d cases passed" % len(result["cases"]),
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
