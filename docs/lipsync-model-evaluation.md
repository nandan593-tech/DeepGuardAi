# Lip-Sync Model Evaluation Record

**Evaluation status:** Not validated  
**Last updated:** 2026-12-23

## Metrics

SyncNet is integrated as an alignment-measurement model, not an authenticity classifier. These classifier metrics are **NOT MEASURED / NOT APPLICABLE**:

| Metric | Result |
|---|---|
| Accuracy / balanced accuracy | Not measured |
| Precision / recall / F1 | Not measured |
| False-positive rate | Not measured |
| Equal Error Rate | Not measured |
| ROC-AUC | Not measured |
| Calibrated synchronization score | Not available |
| Median/P95 inference latency | Not measured |
| Offset MAE / median absolute error | Not measured |

No 90% balanced-accuracy or <5% false-positive target is claimed.

## Actual model diagnostics

The verified Oxford SyncNet V2 and S3FD weights were loaded in the isolated Python 3.13 worker. A direct 10-second diagnostic on `real_001.mp4` and `real_001.flac` detected one 255-frame face track and returned raw offset `-15` frames (`-600 ms`), LSE-C `0.793674`, and LSE-D `13.180546`. The track spans about 10.2 seconds, but the audio is only 5.24 seconds. These raw values are now withheld by the API because the audio does not cover the detected track; the audio/video pair is also not provenance-confirmed as synchronized. This diagnostic is not valid offset evidence.

An earlier isolated `POST /analyze/lipsync` browser test used a 5-second diagnostic cap and a temporary SQLite database:

- HTTP response: 200
- Assessment: `INCONCLUSIVE`
- SyncNet status: `INSUFFICIENT_EVIDENCE` / `NO_FACE_DETECTIONS`
- Measured duration: 5.0 seconds of a 12.708-second video (39.3%)
- Decoded frames: 130 at 25 fps
- S3FD face detections reported by the then-current worker: 0 frames, 0% coverage
- Scene diagnostics: one 130-frame scene, one eligible scene, one tracking attempt, zero accepted face tracks
- Audio coverage of the analyzed window: 5.0 / 5.0 seconds
- SyncNet pipeline duration: 41,482.6 ms
- Model load duration: 272.3 ms
- API analysis duration: 49,681.2 ms
- Browser submit-to-response duration: 49,764.4 ms
- Persisted isolated analysis ID: `e16dec8e-4622-476c-ba00-4dd5c763ab99`

The zero-detection conclusion above was incorrect. The upstream SyncNet pipeline returns empty detection JSON and `has_face=false` when it detects faces but cannot produce any track/crop/offset. The corrected worker records S3FD detections before that early return.

### Corrected worker verification

An actual worker run on the authorized `real_001.mp4` sample, capped to five seconds, returned:

- `has_face`: true
- Measured duration: 5.0 seconds of 12.708 seconds
- Decoded frames: 130
- S3FD boxes: 148 across 130/130 frames (100% face-detection frame coverage)
- Usable SyncNet tracks: 0
- SyncNet pipeline duration: 31,929.71 ms
- SyncNet offsets/LSE measurements: none

S3FD uses the configured 0.9 confidence threshold and returned boxes during the actual SyncNet pipeline call. The diagnostics-only track investigation found a continuous 130-frame candidate with mean dimensions 63.9×88.5 px, below the pipeline's unchanged 100-pixel minimum average face-size gate. The candidate is not passed to SyncNet, and the filter was not lowered. The UI draws actual boxes on the local video preview only when the frame dimensions match; the isolated browser rendered a real box on frame 0.

These are sample-specific observations, not validation of synchronization accuracy, an authenticity result, or a latency benchmark. The audio/video pair's provenance and alignment are not established.

The corrected isolated browser upload also completed successfully (HTTP 200) using a temporary SQLite database. It rendered `INCONCLUSIVE`, the actual S3FD box at preview frame 0, 148 detections over 130/130 frames, and zero accepted SyncNet tracks. Browser-observed timing was 39,242.1 ms submit-to-response, 34,121.7 ms backend processing, 31,774.3 ms pipeline, and 240.9 ms model loading. Browser console errors were zero. `/history` returned the one temporary analysis record. Switching English → Hindi → Telugu retained the result and overlay. These timings are one run and not a performance benchmark.

## Browser and persistence verification

A real browser upload of the selected files was run against isolated frontend (`127.0.0.1:5174`) and backend (`127.0.0.1:8081`), with a temporary SQLite database. The result rendered the real measured audio waveform, mouth/audio timeline, face detections, scene eligibility, processing durations, and explicit `INCONCLUSIVE` assessment.

- The earlier browser request returned HTTP 200 in 49,764.4 ms; its `NO_FACE_DETECTIONS` field was a worker bug and was corrected as described above.
- The corrected browser request returned HTTP 200 in 39,242.1 ms; backend analysis duration was 34,121.7 ms. `/history` returned its one saved analysis ID. No production history was read or modified.
- Browser clicks on Download JSON and Download PDF were attempted from the reports page; the integrated browser emitted no native `download` event. Actual file persistence and contents remain unverified.
- Hindi/Telugu overlay labels were verified in the browser, and switching languages retained the loaded result and overlay. Full translation completeness and Indic-script PDF fonts remain unverified.

The isolated API accepted the exact preview origin `http://127.0.0.1:5174`. Production port 8080 health returns 200, but `GET /lipsync/readiness` still returns 404 from its running older process. Production was not restarted or written to. Current source on the isolated 8081 server reports SyncNet `READY`.

This is integration evidence only; it is not model validation, accuracy, or a latency benchmark.

## Evaluation protocol required before validation

1. Establish licensed provenance and exact audio/video pairing for each sample.
2. Record the expected signed synchronization offset, face/speech presence, generator/manipulation labels, compression history, speaker group, and source session.
3. Keep identities and source sessions disjoint across development and held-out test sets.
4. Evaluate clean and controlled-shifted versions of each matched clip; do not treat unrelated audio/video pairs as known-offset examples.
5. Report sample counts, median and P95 absolute offset error, signed bias, confidence intervals, insufficient-evidence rate, and latency distribution.
6. Evaluate compression/noise/resampling separately and report results per codec and generator.
7. Keep authenticity classification unimplemented unless a separate appropriately licensed detector and independently labeled test set become available.
