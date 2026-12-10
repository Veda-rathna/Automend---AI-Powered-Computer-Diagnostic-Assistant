# Data provenance

## C. Synthetic records (`synthetic_rule`)

Generator: `backend/automend_research/synth.py`, version `synth-1.0`, seed `20261210`,
3 groups per label. The code is the complete specification; summary:

1. **Healthy baseline** per metric, uniform draws: CPU 5-40 %, CPU temp 40-65 °C, RAM 30-65 %,
   swap 0-20 %, partition 30-75 %, device status OK, SMART false, disk busy 1-30 %, GPU 0-30 %,
   GPU temp 35-60 °C, latency 10-60 ms, loss 0 %, DNS ok, top process CPU 1-10 %, memory 2-12 %,
   OS errors 0-5, crashes 0.
2. **Fault overlays**: CPU saturation CPU 92-100 %; memory pressure RAM 92-99 % and swap 50-90 %;
   disk I/O busy 92-100 %; storage SMART warning true; GPU utilisation 98.5-100 %; thermal CPU
   91-99 °C and GPU 89-94 °C; application crash 2-8 crash events and 6-25 errors; background
   overload one process 55-90 % with total CPU 65-100 %; network loss 20-60 % and latency 350-900 ms.
3. **Variants** of each base draw: `clean`; `missing_sensor` (4 random non-key sensors set
   unavailable); `misleading_report` (user text blames another component). For `normal`:
   `clean`, `borderline` (CPU 75-88 %, RAM 76-88 %), `misleading_report`.
4. **Ground truth** is the overlay label. `supported_labels` is computed from the definitions in
   `synth.DEFINITIONS` on the final values.

Synthetic values are not hardware observations and must never be described as such.
Timestamps are fixed placeholders.

## B. Controlled stress records (`controlled_stress`)

Tool: `backend/automend_research/capture.py` (`capture-1.0`) via `manage.py capture_telemetry`.
Bounded stress (CPU worker processes; memory allocation capped at 75 % of RAM leaving ≥1 GB;
temp-file disk I/O ≤1 GB, deleted; max 120 s). Ground truth is the intended condition and is
`stress_design` only when the condition was measured as reached; otherwise `pending_review`.
No controlled records exist yet.

## A. Real records (`real_collected`)

Same tool, no stress. Label given by a person and kept `pending_review` until independently
validated. No real records exist yet.

## Privacy

Snapshots exclude free-text descriptions (other than the user report field), full process lists,
network addresses and hardware serial numbers.
