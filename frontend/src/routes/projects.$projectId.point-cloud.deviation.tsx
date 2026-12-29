// Stage 4: where the as-built scan differs from the design.
//
// Every number and every region on this page is measured by the deviation service from
// the aligned scan and the design model. Each region keeps the description the module
// wrote for it. Regions the scan never observed are listed apart from real deviations,
// because an unseen surface may be occlusion rather than missing construction.
import { useMemo, useState } from 'react'
import {
  ArrowDownToLine, Boxes, CheckCircle2, CircleAlert, CircleDashed, ExternalLink, EyeOff, Play,
  Ruler, TriangleAlert,
} from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import DeviationHeatmapSection from '../components/workspace/DeviationHeatmapSection'
import useShell from '../components/layout/use-shell'
import { artifactUrl } from '../services/api'
import { formatCount, formatPercent, formatSeconds } from '../features/pointcloud/point-cloud'
import {
  DEVIATION_STEPS, REGION_TYPE_LABELS, REGION_TYPE_NOTES, SEVERITY_LABELS, SEVERITY_RANK,
} from '../features/pointcloud/stages'
import { useWorkspace } from '../features/pointcloud/use-dataset'
import { FirebaseStatus } from './projects.$projectId.point-cloud.registration'
import type { DeviationRegion, DeviationRegionType } from '../types/project'

const TYPE_FILTERS: { value: 'all' | DeviationRegionType; label: string }[] = [
  { value: 'all', label: 'All regions' },
  { value: 'extra_or_displaced', label: REGION_TYPE_LABELS.extra_or_displaced },
  { value: 'recessed_or_missing_material', label: REGION_TYPE_LABELS.recessed_or_missing_material },
  { value: 'object_not_in_design', label: REGION_TYPE_LABELS.object_not_in_design },
  { value: 'not_observed_in_scan', label: REGION_TYPE_LABELS.not_observed_in_scan },
]

const formatMetres = (value: number) => `${value.toFixed(3)} m`

/** Centimetres read better than metres for a wall that moved. */
const formatCentimetres = (value: number) => `${(value * 100).toFixed(1)} cm`

const formatSize = (size: number[]) => size.map((value) => value.toFixed(2)).join(' × ') + ' m'

function RegionRow({ region }: { region: DeviationRegion }) {
  const inward = region.meanDeviationM > 0
  return (
    <tr>
      <td>
        <span className={`severity-pill severity-${region.severity.replace('_', '-')}`}>
          {SEVERITY_LABELS[region.severity]}
        </span>
      </td>
      <td>
        <strong>{REGION_TYPE_LABELS[region.type]}</strong>
        <small>#{region.id} · {formatCount(region.points)} points</small>
      </td>
      <td dir="auto" className="region-description">{region.description}</td>
      <td>
        <strong className={region.severity === 'major' ? 'critical-value' : undefined}>
          {formatCentimetres(Math.abs(region.meanDeviationM))}
        </strong>
        <small>
          {region.type === 'not_observed_in_scan'
            ? 'from the nearest scan point'
            : inward ? 'into the room' : 'behind the surface'}
        </small>
      </td>
      <td>{formatCentimetres(region.maxAbsDeviationM)}</td>
      <td>{formatSize(region.sizeXyzM)}</td>
      <td>{region.centroid.map((value) => value.toFixed(1)).join(', ')}</td>
    </tr>
  )
}

export default function PointCloudDeviationRoute() {
  const {
    projectId, datasetId, state, registration, deviation, deviationError, deviationOptions,
    setDeviationOptions, canDetect, runDeviation, busy, result, ready,
  } = useWorkspace()
  const { notify } = useShell()
  const [typeFilter, setTypeFilter] = useState<'all' | DeviationRegionType>('all')

  const regions = useMemo(() => {
    const all = deviation?.regions ?? []
    const filtered = typeFilter === 'all' ? all : all.filter((region) => region.type === typeFilter)
    return [...filtered].sort(
      (a, b) => SEVERITY_RANK[b.severity] - SEVERITY_RANK[a.severity] || b.points - a.points,
    )
  }, [deviation, typeFilter])

  const counts = useMemo(() => {
    const all = deviation?.regions ?? []
    return TYPE_FILTERS.map((filter) => ({
      ...filter,
      count: filter.value === 'all' ? all.length : all.filter((region) => region.type === filter.value).length,
    }))
  }, [deviation])

  const summary = deviation?.summary

  return (
    <>
      <section className="pipeline-section">
        <div className="panel-heading">
          <div>
            <SectionLabel number="04">STAGE 4 · DEVIATION DETECTION</SectionLabel>
            <h3>Where the build differs from the design</h3>
          </div>
          <span className={`stage-badge ${deviation ? 'stage-done' : deviationError ? 'stage-failed' : 'stage-waiting'}`}>
            {deviation ? <CheckCircle2 size={13} /> : deviationError ? <CircleAlert size={13} /> : <CircleDashed size={13} />}
            {deviation
              ? `Completed ${new Date(deviation.completedAt).toLocaleString()}`
              : deviationError ? 'Last run failed' : 'Not run yet'}
          </span>
        </div>

        <p className="stage-intro">
          Each scan point is measured to the nearest design surface, and the sign of that distance says
          whether the point sits inside the room or behind the planned surface. Points beyond the
          tolerance are grouped into regions; points far beyond it are reported as objects that are
          simply not in the design, such as furniture.
        </p>

        {registration && !registration.verdict.improved && (
          <div className="pipeline-alert">
            <TriangleAlert size={15} />
            The current alignment fits worse than no alignment at all. Anything measured against it
            describes that bad alignment, not the building. Re-run registration before trusting these regions.
          </div>
        )}

        <div className="parameter-row">
          <label>
            <span>Tolerance</span>
            <input
              type="number" min={0.001} max={5} step={0.005} value={deviationOptions.threshold}
              onChange={(event) => setDeviationOptions({ ...deviationOptions, threshold: Number(event.target.value) })}
            />
            <small>metres; above this is a deviation</small>
          </label>
          <label>
            <span>Object distance</span>
            <input
              type="number" min={0.01} max={20} step={0.05} value={deviationOptions.objectDistance}
              onChange={(event) => setDeviationOptions({ ...deviationOptions, objectDistance: Number(event.target.value) })}
            />
            <small>beyond this it is an object, not a wall</small>
          </label>
          <label>
            <span>Unobserved distance</span>
            <input
              type="number" min={0.01} max={20} step={0.05} value={deviationOptions.missingDistance}
              onChange={(event) => setDeviationOptions({ ...deviationOptions, missingDistance: Number(event.target.value) })}
            />
            <small>design with no scan point this close</small>
          </label>
          <label>
            <span>Voxel size</span>
            <input
              type="number" min={0.001} max={10} step={0.005} value={deviationOptions.voxelSize}
              onChange={(event) => setDeviationOptions({ ...deviationOptions, voxelSize: Number(event.target.value) })}
            />
            <small>sampling for the comparison</small>
          </label>
          <label>
            <span>Min region points</span>
            <input
              type="number" min={1} max={100000} step={1} placeholder="Auto" value={deviationOptions.minRegionPoints ?? ''}
              onChange={(event) => setDeviationOptions({
                ...deviationOptions,
                minRegionPoints: event.target.value === '' ? null : Number(event.target.value),
              })}
            />
            <small>empty: chosen from the point spacing</small>
          </label>
          <button
            className="button button-dark"
            disabled={busy !== null || !canDetect}
            onClick={() => void runDeviation()}
          >
            <Play size={14} /> {busy === 'deviation' ? 'Comparing…' : 'Run deviation detection'}
          </button>
        </div>

        {deviationError && <div className="pipeline-alert"><CircleAlert size={15} /> {deviationError}</div>}

        {deviation && summary ? (
          <>
            <div className="metrics-strip pipeline-metrics">
              <article className="metric-tile">
                <div><span>WITHIN TOLERANCE</span><CheckCircle2 size={15} /></div>
                <strong>{formatPercent(summary.withinTolerancePercent, 1)}</strong>
                <small>of {formatCount(summary.scanPointsAnalyzed)} scan points compared</small>
              </article>
              <article className="metric-tile">
                <div><span>STRUCTURAL DEVIATION</span><TriangleAlert size={15} /></div>
                <strong className={summary.structuralDeviationPercent >= 10 ? 'critical-value' : undefined}>
                  {formatPercent(summary.structuralDeviationPercent, 1)}
                </strong>
                <small>past tolerance, inside the object distance</small>
              </article>
              <article className="metric-tile">
                <div><span>OBJECT POINTS</span><Boxes size={15} /></div>
                <strong>{formatPercent(summary.objectPointsPercent, 1)}</strong>
                <small>things not in the design at all</small>
              </article>
              <article className="metric-tile">
                <div><span>MEDIAN DEVIATION</span><Ruler size={15} /></div>
                <strong>{formatCentimetres(summary.medianAbsDeviationM)}</strong>
                <small>95th percentile {formatMetres(summary.p95AbsDeviationM)}</small>
              </article>
              <article className="metric-tile">
                <div><span>DEVIATING REGIONS</span><CircleAlert size={15} /></div>
                <strong>{summary.deviatingRegions}</strong>
                <small>plus {summary.objectRegions} object regions</small>
              </article>
              <article className="metric-tile">
                <div><span>DESIGN NOT OBSERVED</span><EyeOff size={15} /></div>
                <strong>{formatPercent(summary.designPointsNotObservedPercent, 1)}</strong>
                <small>{summary.notObservedRegions} regions · occlusion or absence</small>
              </article>
            </div>

            <div className="deviation-actions">
              <span>
                Tolerance {formatMetres(summary.thresholdM)} · {formatCount(summary.designPoints)} design points ·
                finished in {formatSeconds(deviation.totalSeconds)}
              </span>
              <div className="workspace-actions">
                {deviation.heatmapFile && (
                  <a
                    className="button button-outline"
                    href={artifactUrl.deviationHeatmap(datasetId)}
                    target="_blank"
                    rel="noreferrer"
                  >
                    <ExternalLink size={14} /> Open deviation heatmap
                  </a>
                )}
                <a className="button button-outline" href={artifactUrl.deviationClusters(datasetId)}>
                  <ArrowDownToLine size={14} /> Download region table
                </a>
              </div>
            </div>

            {deviation.clustering && deviation.sampling && (
              <p className="stage-intro">
                {formatCount(deviation.clustering.groupedPoints)} of {formatCount(deviation.clustering.structuralPoints)} points
                past tolerance form structural regions; the other {formatCount(deviation.clustering.ungroupedPoints)} are
                scattered or in patches too small to report. Scan points are about {formatCentimetres(deviation.sampling.scanSpacingM)} apart,
                so a region needs {formatCount(deviation.parameters.minRegionPoints)} points
                within reach of {formatCentimetres(deviation.parameters.eps)} of each other.
              </p>
            )}

            {!deviation.heatmapFile && (
              <div className="pipeline-warnings">
                <strong><TriangleAlert size={14} /> The heatmap could not be written for this run</strong>
                <ul><li>Every measurement on this page still stands; only the interactive view is missing.</li></ul>
              </div>
            )}

            <DeviationHeatmapSection
              datasetId={datasetId}
              projectId={projectId}
              deviation={deviation}
              registration={registration}
              preprocessing={result}
              ready={ready}
              notify={notify}
            />

            <div className="panel-heading deviation-filter-heading">
              <div><SectionLabel number="06">DETECTED REGIONS</SectionLabel><h3>Region list <span>{regions.length}</span></h3></div>
              <div className="viewer-modes stage-pick" role="tablist" aria-label="Region type">
                {counts.map((filter) => (
                  <button
                    key={filter.value}
                    role="tab"
                    aria-selected={typeFilter === filter.value}
                    className={typeFilter === filter.value ? 'selected' : ''}
                    disabled={filter.count === 0 && filter.value !== 'all'}
                    onClick={() => setTypeFilter(filter.value)}
                  >
                    {filter.label} <b>{filter.count}</b>
                  </button>
                ))}
              </div>
            </div>

            {typeFilter !== 'all' && <p className="stage-intro">{REGION_TYPE_NOTES[typeFilter]}</p>}

            <div className="anomaly-table-wrap">
              <table className="anomaly-table pipeline-table">
                <thead>
                  <tr>
                    <th>SEVERITY</th><th>REGION</th><th>WHAT THE MODULE REPORTED</th>
                    <th>MEAN DEVIATION</th><th>MAX</th><th>SIZE</th><th>CENTROID X, Y, Z</th>
                  </tr>
                </thead>
                <tbody>
                  {regions.map((region) => <RegionRow key={region.id} region={region} />)}
                  {regions.length === 0 && (
                    <tr>
                      <td colSpan={7} className="empty-table">
                        {(deviation.regions.length === 0)
                          ? summary.withinTolerancePercent >= 90
                            ? 'No region passed the clustering thresholds for this run. With ' +
                              `${formatPercent(summary.withinTolerancePercent, 1)} of points within tolerance, that is a close match ` +
                              'rather than a missing result; lower the tolerance or the minimum region size to look closer.'
                            : `No region found, but only ${formatPercent(summary.withinTolerancePercent, 1)} of points are within tolerance. ` +
                              'This is not a close match: check the alignment and the heatmap before relying on it.'
                          : 'No region of this type was found in this run.'}
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            <FirebaseStatus firebase={deviation.firebase} />
          </>
        ) : (
          <p className="pipeline-empty">
            {canDetect
              ? 'Deviation detection has not run for this dataset. Choose a tolerance and run it to measure where the scan differs from the design.'
              : state?.deviationAvailable === false
                ? 'The API cannot import the deviation module. Install its dependencies (open3d, numpy, scipy, plotly) in the environment running FastAPI.'
                : 'Deviation detection compares the aligned scan with the design. Run registration first.'}
          </p>
        )}
      </section>

      <section className="pipeline-section">
        <div className="panel-heading">
          <div><SectionLabel number="07">HOW THE COMPARISON WORKS</SectionLabel><h3>Four passes over the two clouds</h3></div>
          <span className="stage-badge stage-note">Open3D and SciPy, via the deviation module</span>
        </div>
        <div className="operation-grid">
          {DEVIATION_STEPS.map((step, index) => (
            <article className="operation-card" key={step.name}>
              <strong>{index + 1}. {step.name}</strong>
              <p>{step.detail}</p>
            </article>
          ))}
        </div>
      </section>
    </>
  )
}
