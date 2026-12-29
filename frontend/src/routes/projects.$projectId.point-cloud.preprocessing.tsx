// Stage 2: what voxel downsampling and statistical outlier removal actually did.
//
// Every count, percentage and timing on this page comes from the preprocessing module's
// own report for the stored files. Where a stage could not be produced, the page says it
// is unavailable rather than estimating it.
import { Suspense, lazy, useMemo, useState } from 'react'
import { Boxes, CheckCircle2, CircleAlert, CircleDashed, Play, ScanLine, TriangleAlert } from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import {
  formatCount, formatExtent, formatPercent, formatSeconds, sharedFrame,
} from '../features/pointcloud/point-cloud'
import { OPERATIONS, STAGE_LABELS } from '../features/pointcloud/stages'
import { stageAvailable, useStageClouds } from '../features/pointcloud/use-clouds'
import { CLOUD_LABELS, useWorkspace } from '../features/pointcloud/use-dataset'
import type { ComparisonPane } from '../components/workspace/CloudComparison'
import type { CloudKind, CloudStage, PreprocessingDataset, PreprocessingOptions } from '../types/project'

const CloudComparison = lazy(() => import('../components/workspace/CloudComparison'))

type AfterStage = Extract<CloudStage, 'downsampled' | 'processed'>

function StageRow({ dataset }: { dataset: PreprocessingDataset }) {
  return (
    <tr>
      <td><strong>{CLOUD_LABELS[dataset.kind]}</strong><small>{dataset.sourceFile}</small></td>
      <td>{formatCount(dataset.originalPoints)}</td>
      <td>{formatCount(dataset.downsampledPoints)}<small>−{formatPercent(dataset.downsamplingReductionPercent)}</small></td>
      <td>
        {formatCount(dataset.finalPoints)}
        <small className={dataset.outlierRemovalPercent >= 10 ? 'critical-value' : undefined}>
          −{formatCount(dataset.outliersRemoved)} outliers · {formatPercent(dataset.outlierRemovalPercent)}
        </small>
      </td>
      <td><strong>{formatPercent(dataset.totalReductionPercent)}</strong></td>
      <td>{formatExtent(dataset.boundsAfter, dataset.outputUnit)}</td>
    </tr>
  )
}

/** Before and after for one cloud, as the module measured it. */
function BeforeAfterCard({ dataset }: { dataset: PreprocessingDataset }) {
  const steps = [
    { label: STAGE_LABELS.input, points: dataset.originalPoints, note: 'as stored', removed: null as number | null },
    {
      label: STAGE_LABELS.downsampled,
      points: dataset.downsampledPoints,
      note: `voxel grid · −${formatPercent(dataset.downsamplingReductionPercent)}`,
      removed: dataset.originalPoints - dataset.downsampledPoints,
    },
    {
      label: STAGE_LABELS.processed,
      points: dataset.finalPoints,
      note: `outlier filter · −${formatPercent(dataset.outlierRemovalPercent)}`,
      removed: dataset.outliersRemoved,
    },
  ]

  return (
    <article className="before-after-card">
      <header>
        <strong>{CLOUD_LABELS[dataset.kind]}</strong>
        <small>{dataset.sourceFile} → {dataset.processedFile}</small>
      </header>
      <ol className="stage-ladder">
        {steps.map((step) => (
          <li key={step.label}>
            <span className="stage-ladder-label">{step.label}</span>
            <b>{formatCount(step.points)}</b>
            <small>
              {step.note}
              {step.removed !== null && <> · {formatCount(step.removed)} points removed</>}
            </small>
          </li>
        ))}
      </ol>
      <footer>
        <div><span>POINTS REMOVED IN TOTAL</span><b>{formatCount(dataset.originalPoints - dataset.finalPoints)}</b></div>
        <div><span>SHARE OF THE ORIGINAL CLOUD</span><b>{formatPercent(dataset.totalReductionPercent)}</b></div>
      </footer>
    </article>
  )
}

export default function PointCloudPreprocessingRoute() {
  const { datasetId, ready, busy, options, setOptions, runError, result, runPreprocessing } = useWorkspace()
  const [afterStage, setAfterStage] = useState<AfterStage>('processed')
  const [compareKind, setCompareKind] = useState<CloudKind>('as-built')

  const before = useStageClouds(datasetId, 'input', { ready, result, enabled: Boolean(result) })
  const after = useStageClouds(datasetId, afterStage, { ready, result })
  // One frame for both panes, so a visible difference is a difference in the clouds. Only the
  // cloud being compared sets it: before registration the design and the scan can lie far
  // apart, and framing both would leave the one that is drawn as a speck.
  const comparisonFrame = useMemo(
    () => sharedFrame([...before.clouds, ...after.clouds].filter((item) => item.kind === compareKind).map((item) => item.cloud)),
    [before.clouds, after.clouds, compareKind],
  )

  const totals = useMemo(() => {
    if (!result) return null
    const sum = (pick: (item: PreprocessingDataset) => number) => result.datasets.reduce((acc, item) => acc + pick(item), 0)
    const original = sum((item) => item.originalPoints)
    const downsampled = sum((item) => item.downsampledPoints)
    const final = sum((item) => item.finalPoints)
    const outliers = sum((item) => item.outliersRemoved)
    return {
      original, downsampled, final, outliers,
      outlierPercent: downsampled ? (100 * outliers) / downsampled : 0,
      totalPercent: original ? (100 * (original - final)) / original : 0,
    }
  }, [result])

  const warnings = useMemo(
    () => [...new Set((result?.datasets ?? []).flatMap((item) => item.warnings))],
    [result],
  )

  const afterDataset = result?.datasets.find((item) => item.kind === compareKind) ?? null
  const downsampledDrawable = result ? stageAvailable('downsampled', { ready, result }) : false

  const panes = useMemo((): [ComparisonPane, ComparisonPane] => [
    {
      stage: 'input',
      clouds: before.clouds,
      loading: before.loading,
      error: before.error,
      caption: afterDataset ? `${formatCount(afterDataset.originalPoints)} points · ${afterDataset.sourceFile}` : 'Stored input',
    },
    {
      stage: afterStage,
      clouds: after.clouds,
      loading: after.loading,
      error: after.error,
      caption: afterDataset
        ? afterStage === 'downsampled'
          ? `${formatCount(afterDataset.downsampledPoints)} points · voxel grid only`
          : `${formatCount(afterDataset.finalPoints)} points · ${afterDataset.processedFile}`
        : 'Processed output',
      unavailable: afterStage === 'downsampled' && !downsampledDrawable
        ? 'The voxel-only cloud is not available for this run; its measured point count is still shown above. Run preprocessing again to retry it.'
        : undefined,
    },
  ], [after, afterDataset, afterStage, before, downsampledDrawable])

  function updateOption<K extends keyof PreprocessingOptions>(key: K, value: PreprocessingOptions[K]) {
    setOptions({ ...options, [key]: value })
  }

  return (
    <>
      <section className="pipeline-section">
        <div className="panel-heading">
          <div>
            <SectionLabel number="02">STAGE 2 · PREPROCESSING</SectionLabel>
            <h3>Voxel downsampling and outlier removal</h3>
          </div>
          <span className={`stage-badge ${result ? 'stage-done' : runError ? 'stage-failed' : 'stage-waiting'}`}>
            {result ? <CheckCircle2 size={13} /> : runError ? <CircleAlert size={13} /> : <CircleDashed size={13} />}
            {result ? `Completed ${new Date(result.completedAt).toLocaleString()}` : runError ? 'Last run failed' : 'Not run yet'}
          </span>
        </div>

        <div className="parameter-row">
          <label>
            <span>Voxel size</span>
            <input type="number" min={0.001} max={10} step={0.005} value={options.voxelSize}
              onChange={(event) => updateOption('voxelSize', Number(event.target.value))} />
            <small>cube edge, in output units</small>
          </label>
          <label>
            <span>Neighbours (SOR)</span>
            <input type="number" min={2} max={500} step={1} value={options.nbNeighbors}
              onChange={(event) => updateOption('nbNeighbors', Number(event.target.value))} />
            <small>points per statistic</small>
          </label>
          <label>
            <span>Std ratio (SOR)</span>
            <input type="number" min={0.1} max={20} step={0.1} value={options.stdRatio}
              onChange={(event) => updateOption('stdRatio', Number(event.target.value))} />
            <small>lower is stricter</small>
          </label>
          <label>
            <span>Design unit</span>
            <select value={options.designUnit} onChange={(event) => updateOption('designUnit', event.target.value as PreprocessingOptions['designUnit'])}>
              <option value="m">m</option><option value="cm">cm</option><option value="mm">mm</option><option value="ft">ft</option>
            </select>
            <small>declared, not detected</small>
          </label>
          <label>
            <span>Scan unit</span>
            <select value={options.asBuiltUnit} onChange={(event) => updateOption('asBuiltUnit', event.target.value as PreprocessingOptions['asBuiltUnit'])}>
              <option value="m">m</option><option value="cm">cm</option><option value="mm">mm</option><option value="ft">ft</option>
            </select>
            <small>declared, not detected</small>
          </label>
          <button className="button button-dark" disabled={busy !== null || !ready} onClick={() => void runPreprocessing()}>
            <Play size={14} /> {busy === 'run' ? 'Running…' : 'Run preprocessing'}
          </button>
        </div>

        {runError && <div className="pipeline-alert"><CircleAlert size={15} /> {runError}</div>}

        {result && totals ? (
          <>
            <div className="metrics-strip pipeline-metrics">
              <article className="metric-tile"><div><span>POINTS IN</span><Boxes size={15} /></div><strong>{formatCount(totals.original)}</strong><small>design + as-built</small></article>
              <article className="metric-tile"><div><span>POINTS OUT</span><ScanLine size={15} /></div><strong>{formatCount(totals.final)}</strong><small>after both filters</small></article>
              <article className="metric-tile"><div><span>OUTLIERS REMOVED</span><TriangleAlert size={15} /></div><strong>{formatPercent(totals.outlierPercent)}</strong><small>{formatCount(totals.outliers)} of {formatCount(totals.downsampled)} points</small></article>
              <article className="metric-tile"><div><span>TOTAL REDUCTION</span><CheckCircle2 size={15} /></div><strong>{formatPercent(totals.totalPercent)}</strong><small>voxel grid plus outlier removal</small></article>
              <article className="metric-tile"><div><span>RUNTIME</span><Play size={15} /></div><strong>{formatSeconds(result.totalSeconds)}</strong><small>Open3D {result.open3dVersion}</small></article>
              <article className="metric-tile"><div><span>ALIGNMENT</span><CircleDashed size={15} /></div><strong>None</strong><small>registration {result.alignment}</small></article>
            </div>

            <div className="before-after-grid">
              {result.datasets.map((dataset) => <BeforeAfterCard key={dataset.kind} dataset={dataset} />)}
            </div>

            <div className="anomaly-table-wrap">
              <table className="anomaly-table pipeline-table">
                <thead>
                  <tr><th>CLOUD</th><th>ORIGINAL</th><th>AFTER VOXEL GRID</th><th>AFTER OUTLIER REMOVAL</th><th>TOTAL REDUCTION</th><th>OUTPUT EXTENT</th></tr>
                </thead>
                <tbody>{result.datasets.map((dataset) => <StageRow key={dataset.kind} dataset={dataset} />)}</tbody>
              </table>
            </div>

            <div className="timing-grid">
              {result.datasets.map((dataset) => (
                <div key={dataset.kind}>
                  <strong>{CLOUD_LABELS[dataset.kind]} timings</strong>
                  <ul>
                    {Object.entries(dataset.timingsSeconds).map(([step, seconds]) => (
                      <li key={step}><span>{step.replace(/_/g, ' ')}</span><b>{formatSeconds(seconds)}</b></li>
                    ))}
                  </ul>
                  <small>Input extent {formatExtent(dataset.boundsBefore, dataset.outputUnit)} → output {formatExtent(dataset.boundsAfter, dataset.outputUnit)}</small>
                </div>
              ))}
            </div>

            {warnings.length > 0 && (
              <div className="pipeline-warnings">
                <strong><TriangleAlert size={14} /> Reported by the preprocessing module</strong>
                <ul>{warnings.map((warning) => <li key={warning}>{warning}</li>)}</ul>
              </div>
            )}
          </>
        ) : (
          <p className="pipeline-empty">
            {ready
              ? 'Preprocessing has not run for this dataset. Choose parameters and run it to measure how many points the voxel grid and the statistical outlier filter remove.'
              : 'Load or upload a readable design and as-built pair on the Data input page first; preprocessing runs on the stored files.'}
          </p>
        )}
      </section>

      <section className="pipeline-section">
        <div className="panel-heading">
          <div><SectionLabel number="03">BEFORE AND AFTER</SectionLabel><h3>The same cloud, side by side</h3></div>
          <div className="viewer-modes stage-pick" role="tablist" aria-label="Stage to compare against the original">
            <button
              role="tab" aria-selected={afterStage === 'downsampled'}
              className={afterStage === 'downsampled' ? 'selected' : ''}
              onClick={() => setAfterStage('downsampled')}
            >After voxel grid</button>
            <button
              role="tab" aria-selected={afterStage === 'processed'}
              className={afterStage === 'processed' ? 'selected' : ''}
              onClick={() => setAfterStage('processed')}
            >After outlier removal</button>
          </div>
        </div>

        {result ? (
          <Suspense fallback={<div className="viewer-loading viewer-loading-fallback"><ScanLine size={23} />Loading comparison…</div>}>
            <CloudComparison
              panes={panes}
              frame={comparisonFrame}
              kind={compareKind}
              onKindChange={setCompareKind}
              kindLabels={CLOUD_LABELS}
              color="#e96943"
            />
          </Suspense>
        ) : (
          <p className="pipeline-empty">
            The comparison draws the stored cloud beside the processed one. Run preprocessing to produce the
            second half of the comparison.
          </p>
        )}
      </section>

      <section className="pipeline-section">
        <div className="panel-heading">
          <div><SectionLabel number="04">WHAT EACH STEP DOES</SectionLabel><h3>The two preprocessing operations</h3></div>
          <span className="stage-badge stage-note">Open3D, via the preprocessing module</span>
        </div>
        <div className="operation-grid">
          {OPERATIONS.map((operation) => (
            <article className="operation-card" key={operation.id}>
              <strong>{operation.name}</strong>
              <p className="operation-lead">{operation.oneLine}</p>
              <p>{operation.how}</p>
              <p className="operation-tradeoff"><span>TRADE-OFF</span>{operation.tradeOff}</p>
            </article>
          ))}
        </div>
      </section>
    </>
  )
}
