#!/bin/bash
# Run the MTP accept probe: selftest, scan of this session's artifact trees, then the model table.
# Raw output -> E:/tmp/mtp_alpha.txt, exit code -> E:/tmp/mtp_alpha_rc.txt.
GLM="/e/eXample/Documents/Source/Github/_work_with_llm/glm"
OUT="/e/tmp/mtp_alpha.txt"
python "$GLM/scripts/mtp_alpha_probe.py" --selftest > "$OUT" 2>&1
echo "selftest rc=$?" >> "$OUT"
{ echo; echo "===== scan ====="; } >> "$OUT"
python "$GLM/scripts/mtp_alpha_probe.py" --scan "$GLM/2026-11-05_session" "$GLM/2026-11-06_session" "$GLM/2026-11-07_session" >> "$OUT" 2>&1
echo "scan rc=$?" >> "$OUT"
echo "rc_last=$(tail -1 "$OUT")"
cp "$OUT" /e/tmp/mtp_alpha_scan.txt
python "$GLM/scripts/mtp_alpha_probe.py" --calc > /e/tmp/mtp_alpha_calc.txt 2>&1
echo "calc rc=$?" >> /e/tmp/mtp_alpha_calc.txt
{ echo "===== fit: the local tg pair, two readings =====";
  echo "-- 18.4 against 17.2 (the clean 96k N=4 mtp 0 run) = 1.070x";
  python "$GLM/scripts/mtp_alpha_probe.py" --fit 2:1.070;
  echo "fit rc=$?";
  echo "-- 18.4 against 15.8 (the pair quoted in c2-pilot.md) = 1.164x";
  python "$GLM/scripts/mtp_alpha_probe.py" --fit 2:1.164;
  echo "fit rc=$?"; } > /e/tmp/mtp_alpha_fit.txt 2>&1
tail -1 /e/tmp/mtp_alpha_scan.txt
tail -1 /e/tmp/mtp_alpha_calc.txt
tail -1 /e/tmp/mtp_alpha_fit.txt
grep -c . /e/tmp/mtp_alpha_fit.txt
