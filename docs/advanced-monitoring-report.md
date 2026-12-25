# DeepGuardAI Advanced Monitoring Report

## Persistent database

- SQLite database: `data/deepguard.sqlite3`
- Tables: analysis records, monitoring sessions, monitoring events, test runs, evaluation runs, future gaps.
- Analysis history persists across server restarts.
- Optional original media storage persists under `data/media/`.
- Original media download was verified with HTTP 200.

## Monitoring sessions

- Explicit-consent session creation API: WORKING
- Session stop and summary API: WORKING
- Database-backed session/event APIs: WORKING
- Website microphone capture: PARTIAL
- Cross-route capture continuity: PARTIAL/BLOCKED
- Extension popup closure continuity: MANUAL VERIFICATION REQUIRED

## Testing and improvements

- Run System Tests: WORKING
- Latest warmed system test run: 6 passed, 0 failed.
- Testing runs persisted in SQLite.
- Gap records persist in SQLite.
- Copyable Fix Prompt generator: WORKING
- Evaluation history endpoint: WORKING

## Remaining evidence-based gaps

- Browser capture component is unmounted during route navigation.
- Root cause: no standalone website offscreen capture service.
- Priority: P1.
- Browser-dependent tab capture and popup closure require manual Chrome verification.
- Cross-generator and representative accuracy validation remain incomplete.
- AAC and real communication-platform testing remain blocked/not performed.
