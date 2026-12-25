import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './playback.css'
import App from './App.tsx'
import { MonitoringProvider } from './monitoringContext'
import { WorkspaceProvider } from './workspaceContext'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <MonitoringProvider>
      <WorkspaceProvider>
        <App />
      </WorkspaceProvider>
    </MonitoringProvider>
  </StrictMode>,
)
