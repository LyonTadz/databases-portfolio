#!/bin/bash
# fix-filenames.sh — normalise portfolio filenames so the README links resolve on GitHub.
#
# Run from the repository root:   bash fix-filenames.sh
#
# GitHub's filesystem is case-sensitive; macOS's is not. The markdown links in
# this repo all use lowercase-hyphen names, but many files are capitalised or
# contain spaces, so 239 links that work locally return 404 on github.com.
# This renames the files to match what the links already ask for.
#
# Case-only renames go via a temporary name, because on a case-insensitive
# filesystem "git mv Memo.md memo.md" sees the destination as already existing.

set -u

if [ ! -d .git ] || [ ! -f pyproject.toml ]; then
  echo "ERROR: run this from the root of databases-portfolio (the folder with .git in it)." >&2
  exit 1
fi

moved=0
skipped=0

mv1 () {  # $1 = from, $2 = to
  if [ ! -e "$1" ]; then
    echo "  skip (not found): $1"; skipped=$((skipped+1)); return
  fi
  mkdir -p "$(dirname "$2")"
  lower_from=$(echo "$1" | tr '[:upper:]' '[:lower:]')
  lower_to=$(echo "$2" | tr '[:upper:]' '[:lower:]')
  if [ "$lower_from" = "$lower_to" ]; then
    git mv "$1" "$2.casetmp" && git mv "$2.casetmp" "$2"
  else
    git mv "$1" "$2"
  fi
  if [ $? -eq 0 ]; then echo "  $1 -> $2"; moved=$((moved+1)); fi
}

echo "module-03:"
mv1 "module-03/Evidence.py"            "module-03/evidence.py"
mv1 "module-03/Injection Demo.py"      "module-03/injection_demo.py"
mv1 "module-03/Injection.md"           "module-03/injection.md"
mv1 "module-03/Llm query"              "module-03/llm-query.md"
mv1 "module-03/Stretcher.md"           "module-03/stretcher.md"
mv1 "module-03/sql notes.md"           "module-03/sql-notes.md"
mv1 "module-03/Ref03"                  "Reflections/ref03.md"

echo "module-04:"
mv1 "module-04/Access Control.md"      "module-04/access-control.md"
mv1 "module-04/Constraints.md"         "module-04/constraints.md"
mv1 "module-04/Evidence.py"            "module-04/evidence.py"
mv1 "module-04/Evidence.txt"           "module-04/evidence.txt"
mv1 "module-04/Ingest.py"              "module-04/ingest.py"
mv1 "module-04/Integrity notes.md"     "module-04/integrity-notes.md"
mv1 "module-04/Make Readings.py"       "module-04/make-readings.py"
mv1 "module-04/Stretcher.md"           "module-04/stretcher.md"
mv1 "module-04/Trigger Bench.py"       "module-04/trigger-bench.py"
mv1 "module-04/Triggers.md"            "module-04/triggers.md"
mv1 "module-04/Upsert.md"              "module-04/upsert.md"
mv1 "module-04/ref04.md"               "Reflections/ref04.md"

echo "module-05:"
mv1 "module-05/Benchmark.md"           "module-05/benchmark.md"
mv1 "module-05/Evidence.py"            "module-05/evidence.py"
mv1 "module-05/Evidence.txt"           "module-05/evidence.txt"
mv1 "module-05/Harvest.md"             "module-05/harvest.md"
mv1 "module-05/Memo.md"                "module-05/memo.md"
mv1 "module-05/Normalization notes.md" "module-05/normalization-notes.md"
mv1 "module-05/Ref05.md"               "module-05/ref05.md"
mv1 "module-05/Stretcher.md"           "module-05/stretcher.md"

echo "module-06a:"
mv1 "module-06a/Memo.md"               "module-06a/memo.md"

echo
echo "renamed $moved file(s), skipped $skipped."
git add -A
echo
echo "Staged. Review with:   git status --short"
echo "Then commit and push:"
echo '  git commit -m "Normalise portfolio filenames so README links resolve on GitHub"'
echo "  git push"
