import { useEffect, useState, useRef, useCallback } from 'react'
import { LineChart, Line, XAxis, YAxis, ResponsiveContainer, CartesianGrid } from 'recharts'

interface EEGData {
  timestamp: number
  eeg_snapshot: number[]
  bandpower: {
    delta: number
    theta: number
    alpha: number
    beta: number
    gamma: number
  }
  derived: {
    alpha_beta_ratio: number
    theta_beta_ratio: number
    signal_quality: number
    scenario: string
  }
}

interface LogEvent {
  time: string
  type: string
  message: string
}

const MAX_POINTS = 100

function App() {
  const [connected, setConnected] = useState(false)
  const [streaming, setStreaming] = useState(false)
  const [scenario, setScenario] = useState('neutral')
  const [eegData, setEegData] = useState<EEGData | null>(null)
  const [waveformData, setWaveformData] = useState<{ time: number; ch1: number; ch2: number; ch3: number; ch4: number }[]>([])
  const [events, setEvents] = useState<LogEvent[]>([])
  const wsRef = useRef<WebSocket | null>(null)
  const eventIdRef = useRef(0)

  const addEvent = useCallback((type: string, message: string) => {
    const now = new Date()
    const time = `${now.getHours().toString().padStart(2, '0')}:${now.getMinutes().toString().padStart(2, '0')}:${now.getSeconds().toString().padStart(2, '0')}.${now.getMilliseconds().toString().padStart(3, '0')}`
    setEvents(prev => [{ time, type, message }, ...prev].slice(0, 50))
  }, [])

  // WebSocket connection
  useEffect(() => {
    const ws = new WebSocket('ws://localhost:8000/ws/eeg')
    wsRef.current = ws

    ws.onopen = () => {
      setConnected(true)
      addEvent('system', 'WebSocket connected')
    }

    ws.onclose = () => {
      setConnected(false)
      addEvent('warning', 'WebSocket disconnected')
    }

    ws.onmessage = (event) => {
      const data: EEGData = JSON.parse(event.data)
      setEegData(data)
      
      // Update waveform
      setWaveformData(prev => {
        const newPoint = {
          time: Date.now(),
          ch1: data.eeg_snapshot[0] || 0,
          ch2: data.eeg_snapshot[1] || 0,
          ch3: data.eeg_snapshot[2] || 0,
          ch4: data.eeg_snapshot[3] || 0
        }
        return [...prev, newPoint].slice(-MAX_POINTS)
      })

      // Log significant events
      if (data.derived.scenario !== scenario) {
        addEvent('command', `Scenario changed to: ${data.derived.scenario}`)
      }
    }

    return () => ws.close()
  }, [addEvent, scenario])

  // Check server status
  useEffect(() => {
    const checkStatus = async () => {
      try {
        const res = await fetch('http://localhost:8000/api/v1/health')
        const data = await res.json()
        setStreaming(data.streaming)
      } catch {
        setStreaming(false)
      }
    }
    checkStatus()
    const interval = setInterval(checkStatus, 2000)
    return () => clearInterval(interval)
  }, [])

  const startStream = async () => {
    try {
      await fetch('http://localhost:8000/api/v1/start', { method: 'POST' })
      setStreaming(true)
      addEvent('command', 'Stream started')
    } catch {
      addEvent('error', 'Failed to start stream')
    }
  }

  const stopStream = async () => {
    try {
      await fetch('http://localhost:8000/api/v1/stop', { method: 'POST' })
      setStreaming(false)
      addEvent('command', 'Stream stopped')
    } catch {
      addEvent('error', 'Failed to stop stream')
    }
  }

  const setScenarioMode = async (mode: string) => {
    try {
      await fetch(`http://localhost:8000/api/v1/scenario/${mode}`, { method: 'POST' })
      setScenario(mode)
      addEvent('command', `Scenario: ${mode.toUpperCase()}`)
    } catch {
      addEvent('error', 'Failed to set scenario')
    }
  }

  const injectToken = (token: string) => {
    addEvent('command', `Inject: ${token}`)
  }

  const getSignalQualityColor = (sq: number) => {
    if (sq > 50) return 'critical'
    if (sq > 20) return 'warning'
    return ''
  }

  const scenarioModes = [
    { id: 'neutral', name: 'Neutral' },
    { id: 'focus', name: 'Focus (High Beta)' },
    { id: 'relax', name: 'Relax (High Alpha)' },
    { id: 'fatigue', name: 'Fatigue (High Theta)' },
    { id: 'artifact', name: 'Artifact (Noise)' }
  ]

  return (
    <div className="ved-container">
      <header>
        <div className="logo">V.E.D.</div>
        <div style={{ color: '#888', fontSize: '14px' }}>Virtual EEG Device</div>
        <div className="status-bar">
          <div className="status-indicator">
            <div className={`status-dot ${connected ? 'online' : ''}`} />
            <span>{connected ? 'WS Connected' : 'WS Disconnected'}</span>
          </div>
          <div className="status-indicator">
            <div className={`status-dot ${streaming ? 'online' : ''}`} />
            <span>{streaming ? 'Streaming' : 'Stopped'}</span>
          </div>
          <button className="btn btn-primary" onClick={startStream}>Start</button>
          <button className="btn btn-danger" onClick={stopStream}>Stop</button>
        </div>
      </header>

      <div className="dashboard-grid">
        {/* Live EEG Waveform */}
        <div className="panel full-width">
          <h3>Live EEG Waveform</h3>
          <div className="waveform-container">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={waveformData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#2a2a3a" />
                <XAxis dataKey="time" hide />
                <YAxis domain={[-100, 100]} hide />
                <Line type="monotone" dataKey="ch1" stroke="#00ff88" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line type="monotone" dataKey="ch2" stroke="#00ccff" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line type="monotone" dataKey="ch3" stroke="#ff00ff" strokeWidth={2} dot={false} isAnimationActive={false} />
                <Line type="monotone" dataKey="ch4" stroke="#ffff00" strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Device Status */}
        <div className="panel">
          <h3>Device Status</h3>
          <div className="metrics-grid">
            <div className="metric">
              <div className="metric-label">Mode</div>
              <div className="metric-value">{scenario.toUpperCase()}</div>
            </div>
            <div className="metric">
              <div className="metric-label">Sample Rate</div>
              <div className="metric-value">250 Hz</div>
            </div>
            <div className="metric">
              <div className="metric-label">Channels</div>
              <div className="metric-value">4 EEG</div>
            </div>
            <div className="metric">
              <div className="metric-label">Signal Quality</div>
              <div className={`metric-value ${getSignalQualityColor(eegData?.derived.signal_quality || 0)}`}>
                {(eegData?.derived.signal_quality || 0).toExponential(2)}
              </div>
            </div>
          </div>
        </div>

        {/* Band Power */}
        <div className="panel">
          <h3>Band Power</h3>
          <div className="band-bars">
            {eegData && Object.entries(eegData.bandpower).map(([band, value]) => {
              const maxVal = Math.max(...Object.values(eegData.bandpower))
              const pct = maxVal > 0 ? (value / maxVal) * 100 : 0
              return (
                <div key={band} className="band-bar">
                  <div className="band-label">{band}</div>
                  <div className="band-track">
                    <div className="band-fill" style={{ width: `${pct}%` }} />
                  </div>
                  <div className="band-value">{value.toFixed(0)}</div>
                </div>
              )
            })}
          </div>
        </div>

        {/* Scenario Injection */}
        <div className="panel">
          <h3>Scenario Injection</h3>
          <p style={{ color: '#666', fontSize: '12px', marginBottom: '10px' }}>
            Simulate different EEG states for testing
          </p>
          <div className="scenario-buttons">
            {scenarioModes.map(mode => (
              <button
                key={mode.id}
                className={`scenario-btn ${scenario === mode.id ? 'active' : ''}`}
                onClick={() => setScenarioMode(mode.id)}
              >
                {mode.name}
              </button>
            ))}
          </div>
        </div>

        {/* Intent Tokens */}
        <div className="panel">
          <h3>Intent Tokens</h3>
          <p style={{ color: '#666', fontSize: '12px', marginBottom: '10px' }}>
            Simulate neural key triggers
          </p>
          <div className="controls-grid">
            <button className="btn btn-secondary" onClick={() => injectToken('ARM')}>ARM</button>
            <button className="btn btn-secondary" onClick={() => injectToken('TOKEN_A')}>TOKEN A</button>
            <button className="btn btn-secondary" onClick={() => injectToken('TOKEN_B')}>TOKEN B</button>
            <button className="btn btn-secondary" onClick={() => injectToken('CONFIRM')}>CONFIRM</button>
            <button className="btn btn-secondary" onClick={() => injectToken('CANCEL')}>CANCEL</button>
            <button className="btn btn-secondary" onClick={() => injectToken('CLEAR')}>CLEAR</button>
          </div>
        </div>

        {/* Derived Metrics */}
        <div className="panel">
          <h3>Derived Metrics</h3>
          <div className="metrics-grid">
            <div className="metric">
              <div className="metric-label">Alpha/Beta Ratio</div>
              <div className="metric-value">
                {(eegData?.derived.alpha_beta_ratio || 0).toFixed(2)}
              </div>
            </div>
            <div className="metric">
              <div className="metric-label">Theta/Beta Ratio</div>
              <div className="metric-value">
                {(eegData?.derived.theta_beta_ratio || 0).toFixed(2)}
              </div>
            </div>
          </div>
        </div>

        {/* Event Log */}
        <div className="panel full-width">
          <h3>Event Log</h3>
          <div className="event-log">
            {events.map((evt, i) => (
              <div key={i} className="event-item">
                <span className="event-time">{evt.time}</span>
                <span className={`event-type ${evt.type}`}>{evt.type.toUpperCase()}</span>
                <span>{evt.message}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

export default App
