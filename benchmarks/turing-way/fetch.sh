#!/bin/sh
# Fetch The Turing Way's book (markdown only) at the commit the questions were generated
# from, into benchmarks/turing-way/docs (not committed). Needs git; downloads about 5 MB.
set -eu
COMMIT=abfcc286b9b66694695a81002b88ae1a7b574f39
cd "$(dirname "$0")"
rm -rf .source docs
git init -q .source
git -C .source remote add origin https://github.com/the-turing-way/the-turing-way.git
git -C .source sparse-checkout set --no-cone '/book/website/**/*.md' '/LICENSE.md'
git -C .source fetch -q --depth 1 --filter=blob:none origin "$COMMIT"
git -C .source checkout -q FETCH_HEAD
ln -s .source/book/website docs
echo "The Turing Way at ${COMMIT%"${COMMIT#???????}"} in $(pwd)/docs"
