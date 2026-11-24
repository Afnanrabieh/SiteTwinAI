import { Canvas } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import { useEffect, useState } from 'react'
import { ArrowDownRight, Box, Grid2X2, Layers, Maximize2, ScanLine, TriangleAlert } from 'lucide-react'
import type { Anomaly } from '../../features/analysis/analysis'
import ViewerScene from './viewer-scene'

type ViewMode = 'Overlay' | 'Side by side' | 'Design' | 'As-built'

interface ComparisonViewerProps {
  anomalies: Anomaly[]
  onSelect: (anomaly: Anomaly) => void
}

const modes: ViewMode[] = ['Overlay', 'Side by side', 'Design', 'As-built']

export default function ComparisonViewer({ anomalies, onSelect }: ComparisonViewerProps) {
  const [mode, setMode] = useState<ViewMode>('Overlay')
  const [heatmap, setHeatmap] = useState(true)
  const [showAnomalies, setShowAnomalies] = useState(true)
  const [viewPreset, setViewPreset] = useState<'isometric' | 'top'>('isometric')
  const [ready, setReady] = useState(false)
  useEffect(() => {
    const handle = window.setTimeout(() => setReady(true), 120)
    return () => window.clearTimeout(handle)
  }, [])

  const showDesign = mode !== 'As-built'
  const showScan = mode !== 'Design'
  return (
    <section className="viewer-card">
      <div className="viewer-toolbar">
        <div className="viewer-modes" role="tablist" aria-label="Comparison view">
          {modes.map((item) => <button key={item} role="tab" aria-selected={mode === item} className={mode === item ? 'selected' : ''} onClick={() => setMode(item)}>{item}</button>)}
        </div>
        <div className="viewer-tools">
          <button className={`viewer-tool ${heatmap ? 'selected' : ''}`} onClick={() => setHeatmap(!heatmap)}><Layers size={15} /> Heatmap</button>
          <button className={`viewer-tool ${showAnomalies ? 'selected' : ''}`} onClick={() => setShowAnomalies(!showAnomalies)}><TriangleAlert size={14} /> Anomalies</button>
          <button className="viewer-tool" title="Reset view" onClick={() => { setMode('Overlay'); setViewPreset('isometric'); setHeatmap(true); setShowAnomalies(true) }}><Maximize2 size={15} /></button>
        </div>
      </div>
      <div className={`viewer-stage ${mode === 'Side by side' ? 'viewer-split' : ''}`}>
        {!ready ? <div className="viewer-loading"><ScanLine size={23} />Loading 3D workspace…</div> : (
          <>
            {mode === 'Side by side' ? (
              <div className="viewer-split">
                <div className="viewer-pane"><Canvas camera={{ position: [7, 5, 7], fov: 36 }} dpr={[1, 1.5]}><ViewerScene showHeatmap={false} showDesign showScan={false} /><OrbitControls makeDefault enableDamping /></Canvas><span>DESIGN MODEL</span></div>
                <div className="viewer-pane"><Canvas camera={{ position: [7, 5, 7], fov: 36 }} dpr={[1, 1.5]}><ViewerScene showHeatmap={heatmap} showDesign={false} showScan /><OrbitControls makeDefault enableDamping /></Canvas><span>AS-BUILT SCAN</span></div>
              </div>
            ) : (
              <Canvas camera={{ position: viewPreset === 'top' ? [0, 10, 0.01] : [7, 5, 7], fov: 36 }} dpr={[1, 1.5]}>
                <ViewerScene showHeatmap={heatmap} showDesign={showDesign} showScan={showScan} />
                <OrbitControls makeDefault enableDamping />
              </Canvas>
            )}
            <div className="viewer-labels"><span><i className="legend-design" /> Design model</span><span><i className="legend-scan" /> As-built scan</span></div>
            <div className="viewer-grid-controls"><button className={viewPreset === 'top' ? 'selected' : ''} title="Top view" onClick={() => setViewPreset('top')}><Grid2X2 size={15} /></button><button className={viewPreset === 'isometric' ? 'selected' : ''} title="Isometric view" onClick={() => setViewPreset('isometric')}><Box size={15} /></button></div>
            {showAnomalies && anomalies.slice(0, 5).map((anomaly, index) => (
              <button key={anomaly.id} className={`anomaly-marker marker-${index + 1}`} onClick={() => onSelect(anomaly)} aria-label={`Select anomaly ${anomaly.id}`}>{index + 1}</button>
            ))}
            <div className="viewer-level">LEVEL 07 <ArrowDownRight size={13} /></div>
          </>
        )}
      </div>
      <div className="viewer-foot"><span><span className="live-dot" /> DEMO POINT CLOUD · 2.48M POINTS</span><span>ORBIT · SCROLL TO ZOOM</span></div>
    </section>
  )
}
