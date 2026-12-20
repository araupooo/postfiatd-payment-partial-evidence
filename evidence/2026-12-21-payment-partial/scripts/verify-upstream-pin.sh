#!/usr/bin/env bash
# Fetch postfiatd at the pinned commit and verify HEAD + cited lines.
set -euo pipefail
PIN=0085a1ff885d6a446369cf73a4430f75af22be55
WORK="$(mktemp -d)"
echo "+ git init $WORK && cd $WORK"
git init -q "$WORK" && cd "$WORK"
echo "+ git remote add origin https://github.com/postfiatorg/postfiatd.git"
git remote add origin https://github.com/postfiatorg/postfiatd.git
echo "+ git fetch --depth 1 origin $PIN"
git fetch -q --depth 1 origin "$PIN"
echo "+ git checkout FETCH_HEAD"
git checkout -q FETCH_HEAD
echo "+ git rev-parse HEAD"
HEAD_SHA="$(git rev-parse HEAD)"
echo "$HEAD_SHA"
test "$HEAD_SHA" = "$PIN"
echo "PIN VERIFIED: HEAD == $PIN"
echo "+ grep -n temBAD_SEND_XRP_PARTIAL src/xrpld/app/tx/detail/Payment.cpp"
grep -n "temBAD_SEND_XRP_PARTIAL" src/xrpld/app/tx/detail/Payment.cpp
echo "+ grep -n tecUNFUNDED_PAYMENT src/xrpld/app/tx/detail/Payment.cpp"
grep -n "tecUNFUNDED_PAYMENT" src/xrpld/app/tx/detail/Payment.cpp
echo "+ grep -n tecPATH_PARTIAL src/xrpld/app/tx/detail/Payment.cpp"
grep -n "tecPATH_PARTIAL" src/xrpld/app/tx/detail/Payment.cpp
echo "UPSTREAM PIN CHECK PASS"
