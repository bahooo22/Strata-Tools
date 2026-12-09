#!/usr/bin/env bash
# Коммиты нашей серии (поверх c6f6427d9), которые трогают код движка/сервера, с их numstat.
set -u
D=/c/Projects/Strata-3060Ti/engine
MB=c6f6427d9de9016fd92d13e29740f65625261df7
echo "=== candidates: commits touching engine code (src/ include/ metal/ sycl/ serve/ app/)"
git -C "$D" log --format='%h|%ad|%s' --date=short --numstat "$MB"..HEAD -- \
  'engine/src' 'engine/include' 'engine/metal' 'engine/sycl' 'serve' 'app' 2>/dev/null |
  awk -F'|' '/\|/ {sha=$1; d=$2; s=$3; n=0} /^[0-9]/ {if ($1!="" ) n++} /^$/ {}
        {if (/\|/) {if (sha!="") print sha, dt, cnt, sub; sha=$0; dt=d; cnt=0; sub=s} }
        END {if (sha!="") print sha, dt, cnt, sub}' | head -60
echo "=== plain subject list of the same set"
git -C "$D" log --format='%h %ad %s' --date=short "$MB"..HEAD -- \
  'engine/src' 'engine/include' 'engine/metal' 'engine/sycl' 'serve' 'app' 2>/dev/null
