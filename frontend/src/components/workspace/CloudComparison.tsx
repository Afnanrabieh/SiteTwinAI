// Side-by-side before/after viewers for the preprocessing page.
//
// Both panes draw with one shared frame and one shared camera start, so a difference on
// screen is a difference in the clouds and not in the framing. Each pane can then be
// orbited on its own, which is how two densities are compared in practice.
import { useEffect, useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { OrbitControls } from '@react-three/drei'
import { CircleAlert, RotateCcw, ScanLine } from 'lucide-react'
import * as THREE from 'three'
import { formatCount, toDisplayPositions, type DisplayFrame } from '../../features/pointcloud/point-cloud'
import { STAGE_LABELS } from '../../features/pointcloud/stages'
import type { CloudKind, CloudStage } from '../../types/project'
import type { ViewerCloud } from './PointCloudViewer'

export interface ComparisonPane {
  stage: CloudStage
  clouds: ViewerCloud[]
  loading: boolean
  error: string | null
  /** Shown under the stage name, e.g. the measured point count. */
  caption: string
  /** Replaces the canvas when the stage has nothing to draw. */
  unavailable?: string
}

interface CloudComparisonProps {
  panes: [ComparisonPane, ComparisonPane]
  frame: DisplayFrame
  /** Which cloud to draw; the comparison stays readable with one at a time. */
  kind: CloudKind
  onKindChange: (kind: CloudKind) => void
  kindLabels: Record<CloudKind, string>
  color: string
}

function PaneCloud({ cloud, frame, color, size }: {
  cloud: ViewerCloud
  frame: DisplayFrame
  color: string
  size: number
}) {
  const geometry = useMemo(() => {
    const result = new THREE.BufferGeometry()
    result.setAttribute('position', new THREE.BufferAttribute(toDisplayPositions(cloud.cloud, frame), 3))
    result.computeBoundingSphere()
    return result
  }, [cloud, frame])
  useEffect(() => () => geometry.dispose(), [geometry])

  return (
    <points geometry={geometry}>
      <pointsMaterial color={color} size={size} sizeAttenuation transparent opacity={0.95} />
    </points>
  )
}

function Pane({ pane, frame, kind, color, pointSize, resetToken }: {
  pane: ComparisonPane
  frame: DisplayFrame
  kind: CloudKind
  color: string
  pointSize: number
  resetToken: number
}) {
  const cloud = pane.clouds.find((item) => item.kind === kind) ?? null

  return (
    <div className="comparison-pane">
      <header>
        <strong>{STAGE_LABELS[pane.stage]}</strong>
        <small>{pane.caption}</small>
      </header>
      <div className="comparison-canvas">
        {pane.unavailable ? (
          <p className="comparison-unavailable"><CircleAlert size={15} /> {pane.unavailable}</p>
        ) : pane.error ? (
          <p className="comparison-unavailable"><CircleAlert size={15} /> {pane.error}</p>
        ) : pane.loading ? (
          <p className="comparison-unavailable"><ScanLine size={18} /> Loading…</p>
        ) : cloud === null ? (
          <p className="comparison-unavailable">Nothing to draw for this stage.</p>
        ) : (
          <>
            <Canvas
              key={`${kind}-${frame.radius.toFixed(3)}-${resetToken}`}
              camera={{
                fov: 42,
                position: [frame.radius * 1.6, frame.radius * 1.2, frame.radius * 1.6],
                near: Math.max(0.01, frame.radius / 400),
                far: Math.max(50, frame.radius * 60),
              }}
              dpr={[1, 1.5]}
            >
              <ambientLight intensity={1.2} />
              <PaneCloud
                cloud={cloud}
                frame={frame}
                color={color}
                size={pointSize * Math.max(0.004, frame.radius / 180) * 50}
              />
              <OrbitControls makeDefault enableDamping />
            </Canvas>
            <span className="comparison-count">{formatCount(cloud.cloud.count)} POINTS</span>
          </>
        )}
      </div>
    </div>
  )
}

export default function CloudComparison({
  panes, frame, kind, onKindChange, kindLabels, color,
}: CloudComparisonProps) {
  const [pointSize, setPointSize] = useState(0.02)
  const [resetToken, setResetToken] = useState(0)

  return (
    <section className="viewer-card cloud-comparison">
      <div className="viewer-toolbar">
        <div className="viewer-modes" role="tablist" aria-label="Cloud to compare">
          {(Object.keys(kindLabels) as CloudKind[]).map((option) => (
            <button
              key={option}
              role="tab"
              aria-selected={kind === option}
              className={kind === option ? 'selected' : ''}
              onClick={() => onKindChange(option)}
            >{kindLabels[option]}</button>
          ))}
        </div>
        <div className="viewer-tools">
          <label className="cloud-size">
            <span>Point size</span>
            <input
              type="range" min={0.004} max={0.06} step={0.002} value={pointSize}
              aria-label="Point size"
              onChange={(event) => setPointSize(Number(event.target.value))}
            />
          </label>
          <button
            className="viewer-tool"
            title="Return both cameras to the shared starting view"
            onClick={() => setResetToken((token) => token + 1)}
          ><RotateCcw size={14} /> Reset cameras</button>
        </div>
      </div>

      <div className="comparison-grid">
        {panes.map((pane) => (
          <Pane
            key={pane.stage}
            pane={pane}
            frame={frame}
            kind={kind}
            color={color}
            pointSize={pointSize}
            resetToken={resetToken}
          />
        ))}
      </div>

      <div className="viewer-foot">
        <span><span className="live-dot" /> {kindLabels[kind].toUpperCase()} · BOTH PANES SHARE ONE SCALE</span>
        <span>DRAG TO ORBIT · SCROLL TO ZOOM · CAMERAS MOVE INDEPENDENTLY</span>
      </div>
    </section>
  )
}
