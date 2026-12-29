// The deviation heatmap in 3D: the as-built points the Student 3 module drew in its
// heatmap, in the colours it gave them, with the scale it used.
//
// Every colour on screen comes from the module: the cloud file carries each point's
// Turbo colour and signed deviation, and the legend is drawn from the colour stops the
// module reported. The only choice made here is the "tolerance check" view, which greys
// out points whose module-reported deviation is within the run's tolerance.
import { useEffect, useMemo, useState } from 'react'
import { Canvas } from '@react-three/fiber'
import { Grid, Html, OrbitControls } from '@react-three/drei'
import { RotateCcw, ScanLine } from 'lucide-react'
import * as THREE from 'three'
import { formatCount, sharedFrame, toDisplayPositions, type DecodedCloud, type DisplayFrame } from '../../features/pointcloud/point-cloud'
import { labelledRegions } from '../../features/pointcloud/stages'
import type { DeviationRegion, HeatmapLegend } from '../../types/project'

type ColourMode = 'scale' | 'tolerance'

const WITHIN_COLOUR = new THREE.Color('#c8ccc5')
const INVALID_COLOUR = new THREE.Color('#6b716b')
const DESIGN_COLOUR = '#d9d6cc'

interface Props {
  cloud: DecodedCloud | null
  legend: HeatmapLegend | null
  toleranceM: number
  regions: DeviationRegion[]
  /** The design as the run compared it, drawn in grey for context; optional. */
  design?: DecodedCloud | null
  loading?: boolean
  error?: string | null
  /** How many scan points the module compared, of which `cloud` is the drawn sample. */
  comparedPoints?: number
}

/** Colours for the chosen mode; points without a valid deviation are drawn dark grey. */
function pointColours(cloud: DecodedCloud, mode: ColourMode, toleranceM: number): { colours: Float32Array; invalid: number } {
  const colours = new Float32Array(cloud.count * 3)
  let invalid = 0
  for (let index = 0; index < cloud.count; index += 1) {
    const value = cloud.deviation?.[index]
    const at = index * 3
    if (value === undefined || !Number.isFinite(value) || !cloud.colors) {
      invalid += 1
      colours[at] = INVALID_COLOUR.r; colours[at + 1] = INVALID_COLOUR.g; colours[at + 2] = INVALID_COLOUR.b
    } else if (mode === 'tolerance' && Math.abs(value) <= toleranceM) {
      colours[at] = WITHIN_COLOUR.r; colours[at + 1] = WITHIN_COLOUR.g; colours[at + 2] = WITHIN_COLOUR.b
    } else {
      colours[at] = cloud.colors[at]; colours[at + 1] = cloud.colors[at + 1]; colours[at + 2] = cloud.colors[at + 2]
    }
  }
  return { colours, invalid }
}

function HeatmapPoints({ cloud, frame, colours, size }: { cloud: DecodedCloud; frame: DisplayFrame; colours: Float32Array; size: number }) {
  const geometry = useMemo(() => {
    const result = new THREE.BufferGeometry()
    result.setAttribute('position', new THREE.BufferAttribute(toDisplayPositions(cloud, frame), 3))
    result.setAttribute('color', new THREE.BufferAttribute(colours, 3))
    result.computeBoundingSphere()
    return result
  }, [cloud, frame, colours])
  useEffect(() => () => geometry.dispose(), [geometry])
  return (
    <points geometry={geometry}>
      <pointsMaterial vertexColors size={size} sizeAttenuation />
    </points>
  )
}

function DesignPoints({ cloud, frame, size }: { cloud: DecodedCloud; frame: DisplayFrame; size: number }) {
  const geometry = useMemo(() => {
    const result = new THREE.BufferGeometry()
    result.setAttribute('position', new THREE.BufferAttribute(toDisplayPositions(cloud, frame), 3))
    return result
  }, [cloud, frame])
  useEffect(() => () => geometry.dispose(), [geometry])
  return (
    <points geometry={geometry}>
      <pointsMaterial color={DESIGN_COLOUR} size={size * 0.7} sizeAttenuation transparent opacity={0.35} />
    </points>
  )
}

/** Region centroids in display coordinates, the same transform the points use. */
function toDisplay(point: number[], frame: DisplayFrame): [number, number, number] {
  return [point[0] - frame.center[0], point[2] - frame.center[2], -(point[1] - frame.center[1])]
}

export function HeatmapLegendBar({ legend, toleranceM }: { legend: HeatmapLegend; toleranceM: number }) {
  const gradient = `linear-gradient(90deg, ${legend.stops.map((stop) => `${stop.color} ${(stop.position * 100).toFixed(2)}%`).join(', ')})`
  const ticks = [0, 0.25, 0.5, 0.75, 1].map((fraction) => fraction * legend.vmaxM)
  const tolerancePosition = toleranceM <= legend.vmaxM ? (toleranceM / legend.vmaxM) * 100 : null
  return (
    <figure className="heatmap-legend" aria-label="Deviation colour scale">
      <figcaption>
        <strong>|Deviation| from the design</strong>
        <span>{legend.colorscale} scale · {(legend.vmaxM * 1000).toFixed(0)} mm and above shown as the top colour</span>
      </figcaption>
      <div className="heatmap-legend-bar" style={{ background: gradient }}>
        {tolerancePosition !== null && (
          <span className="heatmap-legend-tolerance" style={{ left: `${tolerancePosition}%` }}>
            <b>Tolerance {(toleranceM * 1000).toFixed(0)} mm</b>
          </span>
        )}
      </div>
      <div className="heatmap-legend-ticks">
        {ticks.map((value) => <span key={value}>{(value * 1000).toFixed(0)} mm</span>)}
      </div>
      <p>
        Left of the tolerance mark agrees with the design; to its right is beyond tolerance.
        {tolerancePosition === null && ` The tolerance (${(toleranceM * 1000).toFixed(0)} mm) is above this scale.`}
      </p>
    </figure>
  )
}

export default function DeviationHeatmapViewer({
  cloud, legend, toleranceM, regions, design, loading = false, error = null, comparedPoints,
}: Props) {
  const [mode, setMode] = useState<ColourMode>('scale')
  const [showDesign, setShowDesign] = useState(true)
  const [showLabels, setShowLabels] = useState(true)
  const [showGrid, setShowGrid] = useState(true)
  const [pointSize, setPointSize] = useState(0.02)
  const [resetToken, setResetToken] = useState(0)

  const frame = useMemo(() => sharedFrame([cloud, design].filter((item): item is DecodedCloud => Boolean(item))), [cloud, design])
  const coloured = useMemo(() => (cloud ? pointColours(cloud, mode, toleranceM) : null), [cloud, mode, toleranceM])
  const pointScale = Math.max(0.004, frame.radius / 180) * 50
  const labelled = labelledRegions(regions)

  return (
    <section className="viewer-card heatmap-viewer" aria-label="Deviation heatmap viewer">
      <div className="viewer-toolbar">
        <div className="viewer-modes" role="tablist" aria-label="Heatmap colouring">
          <button role="tab" aria-selected={mode === 'scale'} className={mode === 'scale' ? 'selected' : ''} onClick={() => setMode('scale')}>
            Deviation scale
          </button>
          <button role="tab" aria-selected={mode === 'tolerance'} className={mode === 'tolerance' ? 'selected' : ''} onClick={() => setMode('tolerance')}>
            Tolerance check
          </button>
        </div>
        <div className="viewer-tools">
          {design && (
            <button className={`viewer-tool ${showDesign ? 'selected' : ''}`} aria-pressed={showDesign} onClick={() => setShowDesign(!showDesign)}>Design</button>
          )}
          {labelled.length > 0 && (
            <button className={`viewer-tool ${showLabels ? 'selected' : ''}`} aria-pressed={showLabels} onClick={() => setShowLabels(!showLabels)}>Region labels</button>
          )}
          <button className={`viewer-tool ${showGrid ? 'selected' : ''}`} aria-pressed={showGrid} onClick={() => setShowGrid(!showGrid)}>Grid</button>
          <button className="viewer-tool" onClick={() => { setResetToken((token) => token + 1); setPointSize(0.02) }}>
            <RotateCcw size={14} /> Reset camera
          </button>
        </div>
      </div>

      <div className="viewer-stage">
        {loading && <div className="viewer-loading"><ScanLine size={23} />Loading the heatmap cloud…</div>}
        {!loading && error && <div className="viewer-loading">{error}</div>}
        {!loading && !error && cloud && coloured && (
          <Canvas
            key={`${frame.radius.toFixed(3)}-${resetToken}`}
            camera={{
              fov: 42,
              position: [frame.radius * 1.4, frame.radius * 1.2, frame.radius * 1.4],
              near: Math.max(0.01, frame.radius / 400),
              far: Math.max(50, frame.radius * 60),
            }}
            dpr={[1, 1.5]}
          >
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
            {design && showDesign && <DesignPoints cloud={design} frame={frame} size={pointSize * pointScale} />}
            <HeatmapPoints cloud={cloud} frame={frame} colours={coloured.colours} size={pointSize * pointScale} />
            {showLabels && labelled.map((region) => (
              <Html key={region.id} position={toDisplay(region.centroid, frame)} center zIndexRange={[10, 0]}>
                <span className="heatmap-region-label" title={region.description}>#{region.id}</span>
              </Html>
            ))}
            <OrbitControls makeDefault enableDamping />
          </Canvas>
        )}
      </div>

      <div className="heatmap-viewer-foot">
        {legend ? <HeatmapLegendBar legend={legend} toleranceM={toleranceM} /> : <p className="pipeline-empty">This run did not record its colour scale.</p>}
        <div className="heatmap-viewer-side">
          <label className="cloud-size">
            <span>Point size</span>
            <input type="range" min={0.004} max={0.06} step={0.002} value={pointSize} onChange={(event) => setPointSize(Number(event.target.value))} />
          </label>
          {cloud && (
            <p>
              {formatCount(cloud.count)} points drawn
              {comparedPoints ? ` (the module's seeded sample of ${formatCount(comparedPoints)} compared)` : ''}.
              {coloured && coloured.invalid > 0 && ` ${formatCount(coloured.invalid)} without a valid deviation are drawn dark grey.`}
              {mode === 'tolerance' && ` Light grey: within ${(toleranceM * 1000).toFixed(0)} mm.`}
            </p>
          )}
        </div>
      </div>
    </section>
  )
}
