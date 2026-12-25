from pathlib import Path


def test_monitoring_provider_is_workspace_root_owned():
    root = Path(__file__).resolve().parents[2]
    main = (root / "frontend/src/main.tsx").read_text()
    provider = (root / "frontend/src/monitoringContext.tsx").read_text()
    assert "<MonitoringProvider>" in main
    assert "ScriptProcessorNode" in provider
    assert "MediaStream" in provider
    assert "session_id" in provider


def test_live_page_has_no_capture_owner_refs():
    root = Path(__file__).resolve().parents[2]
    app = (root / "frontend/src/App.tsx").read_text()
    live_start = app.index("function LiveMonitoring()")
    live_end = app.index("function MultimodalPage()", live_start)
    live = app[live_start:live_end]
    assert "MediaStream" not in live
    assert "getUserMedia" not in live
    assert "useMonitoring" in live


def test_workspace_provider_is_application_root_owned():
    root = Path(__file__).resolve().parents[2]
    main = (root / "frontend/src/main.tsx").read_text()
    workspace = (root / "frontend/src/workspaceContext.tsx").read_text()
    assert "<WorkspaceProvider>" in main
    assert "audioFile" in workspace
    assert "videoFile" in workspace
    assert "AnalysisJob" in workspace
    assert "startAudio" in workspace
    assert "startVideo" in workspace
