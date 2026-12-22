// The interactive viewer: draws the design and as-built clouds the backend stored, with
// per-model visibility and colour, a legend, and orbit / zoom / pan / reset controls.
// Geometry comes from the API; this component only renders what it is given.
import { useEffect, useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Grid, OrbitControls } from '@react-three/drei'
import { Eye, EyeOff, RotateCcw, ScanLine } from 'lucide-react'
import * as THREE from 'three'
import { formatCount, toDisplayPositions, type DecodedCloud, type DisplayFrame } from '../../features/pointcloud/point-cloud'
import { STAGE_LABELS, STAGE_NOTES } from '../../features/pointcloud/stages'
import type { CloudKind, CloudStage } from '../../types/project'

export interface ViewerCloud {
  kind: CloudKind
  label: string
  cloud: DecodedCloud
}

export interface ViewerStageOption {
  stage: CloudStage
  available: boolean
  /** Why the stage cannot be shown, used as the tab's tooltip. */
  reason?: string
}

interface PointCloudViewerProps {
  clouds: ViewerCloud[]
  frame: DisplayFrame
  stage: CloudStage
  onStageChange: (stage: CloudStage) => void
  stages: ViewerStageOption[]
  /** Source filename per cloud kind, shown in the legend. */
  filenames?: Partial<Record<CloudKind, string>>
  loading?: boolean
  footNote?: string
}

const CLOUD_PALETTE = [
  { label: 'Signal orange', value: '#e96943' },
  { label: 'Sage green', value: '#8ba191' },
  { label: 'Sky blue', value: '#5b93c7' },
  { label: 'Bone white', value: '#e7e2d7' },
  { label: 'Violet', value: '#9b7fc4' },
  { label: 'Amber', value: '#e2a35d' },
]

// Pale design surfaces against a warm scan read clearly where the two overlap.
const DEFAULT_COLORS: Record<CloudKind, string> = { design: '#e7e2d7', 'as-built': '#e96943' }
const DEFAULT_POINT_SIZE = 0.02

function CloudPoints({ cloud, frame, color, size, visible }: {
  cloud: DecodedCloud
  frame: DisplayFrame
  color: string
  size: number
  visible: boolean
}) {
  const geometry = useMemo(() => {
    const result = new THREE.BufferGeometry()
    result.setAttribute('position', new THREE.BufferAttribute(toDisplayPositions(cloud, frame), 3))
    result.computeBoundingSphere()
    return result
  }, [cloud, frame])
  useEffect(() => () => geometry.dispose(), [geometry])

  return (
    <points geometry={geometry} visible={visible}>
      <pointsMaterial color={color} size={size} sizeAttenuation transparent opacity={0.95} />
    </points>
  )
}

export default function PointCloudViewer({
  clouds, frame, stage, onStageChange, stages, filenames, loading = false, footNote,
}: PointCloudViewerProps) {
  const [visible, setVisible] = useState<Record<CloudKind, boolean>>({ design: true, 'as-built': true })
  const [colors, setColors] = useState<Record<CloudKind, string>>(DEFAULT_COLORS)
  const [pointSize, setPointSize] = useState(DEFAULT_POINT_SIZE)
  const [showGrid, setShowGrid] = useState(true)
  const [resetToken, setResetToken] = useState(0)

  const pointScale = useMemo(() => Math.max(0.004, frame.radius / 180), [frame.radius])
  const shownPoints = clouds
    .filter((item) => visible[item.kind])
    .reduce((sum, item) => sum + item.cloud.count, 0)

  /** Return the camera and every display choice to its starting state. */
  function reset() {
    setVisible({ design: true, 'as-built': true })
    setColors(DEFAULT_COLORS)
    setPointSize(DEFAULT_POINT_SIZE)
    setResetToken((token) => token + 1)
  }

  return (
    <section className="viewer-card point-cloud-viewer">
      <div className="viewer-toolbar">
        <div className="viewer-modes" role="tablist" aria-label="Pipeline stage">
          {stages.map((option) => (
            <button
              key={option.stage}
              role="tab"
              aria-selected={stage === option.stage}
              className={stage === option.stage ? 'selected' : ''}
              disabled={!option.available}
              title={option.available ? STAGE_NOTES[option.stage] : option.reason}
              onClick={() => onStageChange(option.stage)}
            >{STAGE_LABELS[option.stage]}</button>
          ))}
        </div>
        <div className="viewer-tools">
          <button
            className={`viewer-tool ${showGrid ? 'selected' : ''}`}
            aria-pressed={showGrid}
            onClick={() => setShowGrid(!showGrid)}
          >Grid</button>
          <button className="viewer-tool" title="Reset camera, colours and visibility" onClick={reset}>
            <RotateCcw size={14} /> Reset camera
          </button>
        </div>
      </div>

      <div className="viewer-stage">
        {loading && <div className="viewer-loading"><ScanLine size={23} />Loading point clouds…</div>}
        {!loading && clouds.length === 0 && (
          <div className="viewer-loading">No clouds are loaded for this stage.</div>
        )}
        {!loading && clouds.length > 0 && (
          <>
            <Canvas
              // Remounting on scale or reset re-seeds the camera without mutating it.
              key={`${frame.radius.toFixed(3)}-${resetToken}`}
              camera={{
                fov: 42,
                position: [frame.radius * 1.55, frame.radius * 1.15, frame.radius * 1.55],
                near: Math.max(0.01, frame.radius / 400),
                far: Math.max(50, frame.radius * 60),
              }}
              dpr={[1, 1.5]}
            >
              <ambientLight intensity={1.2} />
              {showGrid && (
                <Grid
                  args={[frame.radius * 6, frame.radius * 6]}
                  position={[0, -frame.radius, 0]}
                  cellSize={Math.max(0.1, frame.radius / 10)}
                  sectionSize={Math.max(0.5, frame.radius / 2)}
                  cellColor="#343a37" sectionColor="#505750"
                  fadeDistance={frame.radius * 14}
                />
              )}
              {clouds.map((item) => (
                <CloudPoints
                  key={`${item.kind}-${stage}`}
                  cloud={item.cloud}
                  frame={frame}
                  color={colors[item.kind]}
                  size={pointSize * pointScale * 50}
                  visible={visible[item.kind]}
                />
              ))}
              <OrbitControls makeDefault enableDamping />
            </Canvas>
            <dl className="viewer-legend" aria-label="Legend">
              {clouds.map((item) => (
                <div key={item.kind} className={visible[item.kind] ? undefined : 'is-hidden'}>
                  <dt><i style={{ background: colors[item.kind] }} />{item.label}</dt>
                  <dd>
                    {formatCount(item.cloud.count)} points
                    {filenames?.[item.kind] ? <b>{filenames[item.kind]}</b> : null}
                  </dd>
                </div>
              ))}
            </dl>
          </>
        )}
      </div>

      <div className="cloud-controls">
        {clouds.map((item) => (
          <div className="cloud-control" key={item.kind}>
            <button
              className={`cloud-toggle ${visible[item.kind] ? 'is-on' : ''}`}
              aria-pressed={visible[item.kind]}
              title={`Show or hide the ${item.label.toLowerCase()}`}
              onClick={() => setVisible((current) => ({ ...current, [item.kind]: !current[item.kind] }))}
            >
              {visible[item.kind] ? <Eye size={14} /> : <EyeOff size={14} />}
              <i style={{ background: colors[item.kind] }} />
              <span>{item.label}</span>
              <small>{formatCount(item.cloud.count)} pts</small>
            </button>
            <div className="cloud-swatches" role="group" aria-label={`${item.label} colour`}>
              {CLOUD_PALETTE.map((swatch) => (
                <button
                  key={swatch.value}
                  className={colors[item.kind] === swatch.value ? 'selected' : ''}
                  style={{ background: swatch.value }}
                  title={swatch.label}
                  aria-label={`${item.label}: ${swatch.label}`}
                  onClick={() => setColors((current) => ({ ...current, [item.kind]: swatch.value }))}
                />
              ))}
              <label className="cloud-color-picker" title="Custom colour">
                <input
                  type="color"
                  value={colors[item.kind]}
                  aria-label={`${item.label} custom colour`}
                  onChange={(event) => setColors((current) => ({ ...current, [item.kind]: event.target.value }))}
                />
              </label>
            </div>
          </div>
        ))}
        <label className="cloud-size">
          <span>Point size</span>
          <input
            type="range" min={0.004} max={0.06} step={0.002} value={pointSize}
            onChange={(event) => setPointSize(Number(event.target.value))}
          />
        </label>
      </div>

      <div className="viewer-foot">
        <span><span className="live-dot" /> {formatCount(shownPoints)} POINTS DRAWN · {STAGE_SHORT_UPPER[stage]}</span>
        <span>{footNote ?? 'DRAG TO ORBIT · SCROLL TO ZOOM · RIGHT-DRAG TO PAN · SOURCE Z-UP SHOWN Y-UP'}</span>
      </div>
    </section>
  )
}

const STAGE_SHORT_UPPER: Record<CloudStage, string> = {
  input: 'STORED INPUT',
  downsampled: 'AFTER VOXEL GRID',
  processed: 'AFTER BOTH FILTERS',
  aligned: 'AFTER REGISTRATION',
}
