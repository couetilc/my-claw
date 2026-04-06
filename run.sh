#!/bin/sh
# Capture process birth timestamp in nanoseconds.
# GNU date supports %N (nanoseconds); BSD date (macOS) does not.
# Fallback: perl Time::HiRes gives microsecond precision stored as NS.

RAW=$(date +%s%N 2>/dev/null)
if echo "$RAW" | grep -q 'N'; then
    # BSD date: %N was not expanded
    PROCESS_BIRTH_NS=$(perl -MTime::HiRes=time -e 'printf "%d\n",time()*1e9' 2>/dev/null)
    if [ -z "$PROCESS_BIRTH_NS" ]; then
        echo "run.sh: warning: could not get high-resolution time" >&2
    fi
else
    PROCESS_BIRTH_NS="$RAW"
fi

export PROCESS_BIRTH_NS
exec "$@"
