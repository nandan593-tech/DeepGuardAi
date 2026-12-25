# Monitoring Continuity and Risk Graphs Report

## Root cause

Before the fix, `LiveMonitoring` owned `MediaStream`, `AudioContext`, `MediaStreamAudioSourceNode`, `ScriptProcessorNode`, and `WebSocket`. The component had an unmount cleanup effect, so route navigation destroyed capture and closed the session.

## Resolution

- Added `MonitoringProvider` at application root.
- Moved capture, PCM processing, WebSocket, session ID, timer, result, risk history and confidence history into provider state.
- Added a global monitoring status bar.
- Live Monitoring now renders provider state and cannot stop capture by unmounting.
- Added 16 kHz sequence-numbered PCM frames.
- Added duplicate sequence handling and WebSocket heartbeat/pong handling.
- Added live risk/confidence charts and stop-session summary state.

## Verification

- Source-level provider ownership test passed.
- Live page no longer owns MediaStream or getUserMedia.
- Backend suite: 28 tests passed.
- Frontend production build: passed.
- Actual browser navigation verification remains manual.
- Chrome popup-close/tab-switch continuity remains manual.
