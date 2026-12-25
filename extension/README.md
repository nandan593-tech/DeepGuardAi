# DeepGuardAI Chrome Extension

Build folder:

```text
./extension/build
```

Install:

1. Open `chrome://extensions`.
2. Enable Developer mode.
3. Select **Load unpacked**.
4. Choose the build folder above.
5. Pin DeepGuardAI.
6. Verify `http://127.0.0.1:8080/health`.
7. Open the popup and grant consent.
8. Choose microphone or active tab capture.
9. Start monitoring only for an authorized session.

The extension uses explicit consent and sends 16 kHz 16-bit PCM WebSocket frames to the local backend.
