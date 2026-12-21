#!/bin/sh
# Fetch FastAPI's English docs at the commit the questions were generated from, into
# benchmarks/fastapi/docs (not committed). Needs git; downloads about 2 MB.
set -eu
COMMIT=2d6a88492474311028f2e5d98b7995a6b3b7f114
cd "$(dirname "$0")"
rm -rf .source docs
git init -q .source
git -C .source remote add origin https://github.com/fastapi/fastapi.git
git -C .source sparse-checkout set docs/en/docs
git -C .source fetch -q --depth 1 --filter=blob:none origin "$COMMIT"
git -C .source checkout -q FETCH_HEAD
ln -s .source/docs/en/docs docs
echo "FastAPI docs at ${COMMIT%"${COMMIT#???????}"} in $(pwd)/docs"
