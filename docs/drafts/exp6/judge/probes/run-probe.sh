#!/usr/bin/env bash
# Probe tests on the nine exp6 heads: bash run_probe.sh RUN ...
set -uo pipefail
S=/tmp/claude-0/-home-user/803042df-cb25-5691-963c-35eca3192e87/scratchpad/exp6
hidden=/home/user/gauntlet-developer/docs/drafts/exp6/hidden/tests/com/example/billing/hidden
export ORG_GRADLE_PROJECT_publicRepositories=true
for run in "$@"; do
  dir="$S/heads/$run"; dest="$dir/src/test/java/com/example/billing/hidden"
  [ -e "$dest" ] && { echo "$run: $dest exists, skip"; continue; }
  mkdir -p "$dest" && cp "$hidden"/HiddenApi.java "$hidden"/HiddenTest.java "$hidden"/HiddenClockConfiguration.java \
     "$hidden"/MutableClock.java "$hidden"/GatewayStub.java "$S/probe/ProbeHiddenTest.java" "$dest/"
  rm -f "$dir"/build/test-results/test/TEST-com.example.billing.hidden.*.xml
  (cd "$dir" && ./gradlew test --tests com.example.billing.hidden.ProbeHiddenTest --rerun --console=plain > "$S/probe/$run.log" 2>&1)
  rc=$?
  rm -rf "$dest"
  python3 -I - "$dir/build/test-results/test" "$run" "$rc" <<'PY'
import glob, os, re, sys
import xml.etree.ElementTree as ET
res, run, rc = sys.argv[1], sys.argv[2], sys.argv[3]
files = glob.glob(os.path.join(res, 'TEST-com.example.billing.hidden.ProbeHiddenTest.xml'))
if not files:
    print(run, 'NO RESULTS, gradle rc', rc); sys.exit()
out = []
for case in ET.parse(files[0]).getroot().iter('testcase'):
    p = case.find('failure') if case.find('failure') is not None else case.find('error')
    out.append('%s=%s' % (case.get('name').split('_')[0], 'pass' if p is None else 'FAIL(' + re.sub(r'\s+', ' ', (p.get('message') or ''))[:150] + ')'))
print(run, ' '.join(out))
PY
  git -C "$dir" status --porcelain | head -3
done
echo DONE
