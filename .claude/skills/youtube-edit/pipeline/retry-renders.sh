#!/bin/bash
# retry-renders.sh [NAME...]: on the home Mac, rerun failed hand-off jobs in videos/_render-inbox from the step each one
# failed at (render-host.log's "!! <step> failed"), one after another, holding the render lock so render-host.sh waits.
# No names: every failed job. Started by `yt retry-renders`; output in videos/_render-inbox/retry.log.
. "$(cd "$(dirname "$0")" && pwd)/lib.sh"
HIN="$ROOT/videos/_render-inbox"; L="$HIN/.lock"
until mkdir "$L" 2>/dev/null; do sleep 20; done              # wait for a render that's running to finish
echo $$ > "$L/pid"; trap 'rm -rf "$L"' EXIT
names=("$@")
if [ ${#names[@]} -eq 0 ]; then
  for s in "$HIN"/*/status.json; do
    [ -f "$s" ] || continue
    grep -q '"stage": "failed"' "$s" && names+=("$(basename "$(dirname "$s")")")
  done
fi
[ ${#names[@]} -gt 0 ] || { echo "no failed jobs in $HIN"; exit 0; }
for n in "${names[@]}"; do
  J="$HIN/$n"
  [ -f "$J/render.json" ] || { echo "== $n: no such job"; continue; }
  step="$(cat "$J/render-host.log" "$J/render.log" 2>/dev/null | grep -o '^!! [a-z]* failed' | tail -1 | awk '{print $2}')"
  step="${step:-flatcut}"
  echo "== $(date '+%H:%M:%S') $n: from $step"
  bash "$PIPE/render-host-job.sh" "$n" --from "$step" >> "$J/render-host.log" 2>&1
  [ -f "$J/status.json" ] && python3 -c 'import json,sys; s=json.load(open(sys.argv[1])); print("   ", s["stage"], s.get("error", ""))' "$J/status.json" \
    || echo "    done: videos/_render-outbox/$n"
done
echo "== all done $(date '+%H:%M:%S')"
