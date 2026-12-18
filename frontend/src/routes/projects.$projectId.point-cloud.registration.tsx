// Stage 3: aligning the as-built scan onto the design model.
//
// Every figure on this page is measured by the registration service from the
// preprocessed clouds. The before-and-after fitness is shown together and in that order
// on purpose: a method can return an alignment that fits worse than no alignment at all,
// and that has to be visible rather than buried. When it happens, the page says so.
import { Suspense, lazy, useState } from 'react'
import {
  CheckCircle2, CircleAlert, CircleDashed, Cloud, CloudOff, Compass, Move3d, Play, ScanLine,
  Target, TriangleAlert,
} from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import { formatCount, formatPercent, formatSeconds } from '../features/pointcloud/point-cloud'
import { REGISTRATION_METHODS } from '../features/pointcloud/stages'
import { stageAvailable, useStageClouds } from '../features/pointcloud/use-clouds'
import { useWorkspace } from '../features/pointcloud/use-dataset'
import type { ViewerStageOption } from '../components/workspace/PointCloudViewer'
import type { CloudStage, FirebaseSyncStatus, RegistrationMethod, RegistrationResult } from '../types/project'

const PointCloudViewer = lazy(() => import('../components/workspace/PointCloudViewer'))

const VIEWER_STAGES: CloudStage[] = ['processed', 'aligned']

/** Fitness is a fraction of points; showing it as a percentage keeps it comparable. */
const asPercent = (value: number) => formatPercent(value * 100, 1)

const formatMetres = (value: number) => `${value.toFixed(3)} m`

function Metrics({ result }: { result: RegistrationResult }) {
  const { before, after, movement, verdict } = result
  return (
    <div className="metrics-strip pipeline-metrics">
      <article className="metric-tile">
        <div><span>FITNESS BEFORE</span><CircleDashed size={15} /></div>
        <strong>{asPercent(before.fitness)}</strong>
        <small>{formatCount(before.correspondences)} points already matched</small>
      </article>
      <article className="metric-tile">
        <div><span>FITNESS AFTER</span><Target size={15} /></div>
        <strong className={verdict.improved ? undefined : 'critical-value'}>{asPercent(after.fitness)}</strong>
        <small>{formatCount(after.correspondences)} points matched after aligning</small>
      </article>
      <article className="metric-tile">
        <div><span>INLIER RMSE</span><ScanLine size={15} /></div>
        <strong>{after.inlierRmse === null ? 'n/a' : formatMetres(after.inlierRmse)}</strong>
        <small>
          {before.inlierRmse === null ? 'nothing matched before' : `was ${formatMetres(before.inlierRmse)}`}
        </small>
      </article>
      <article className="metric-tile">
        <div><span>SCAN MOVED</span><Move3d size={15} /></div>
        <strong>{movement.rotationDegrees.toFixed(1)}°</strong>
        <small>and {formatMetres(movement.translationMeters)} of translation</small>
      </article>
      <article className="metric-tile">
        <div><span>RUNTIME</span><Play size={15} /></div>
        <strong>{formatSeconds(result.totalSeconds)}</strong>
        <small>Open3D {result.open3dVersion}</small>
      </article>
      <article className="metric-tile">
        <div><span>POINTS ALIGNED</span><Compass size={15} /></div>
        <strong>{formatCount(result.source.points)}</strong>
        <small>against {formatCount(result.target.points)} design points</small>
      </article>
    </div>
  )
}

/** Whether the run reached Firebase. A run is a real result either way. */
export function FirebaseStatus({ firebase }: { firebase: FirebaseSyncStatus | null }) {
  if (!firebase) return null
  return (
    <div className={`firebase-status ${firebase.synced ? 'is-synced' : ''}`}>
      <strong>
        {firebase.synced ? <Cloud size={14} /> : <CloudOff size={14} />}
        {firebase.synced ? 'Saved to Firebase' : 'Not saved to Firebase'}
      </strong>
      {firebase.synced && firebase.documentPath && <code>{firebase.documentPath}</code>}
      {firebase.reason && <span>{firebase.reason}</span>}
      {firebase.artifacts.length > 0 && (
        <ul>
          {firebase.artifacts.map((artifact) => (
            <li key={artifact.objectPath}>
              {artifact.url
                ? <a href={artifact.url} target="_blank" rel="noreferrer">{artifact.filename}</a>
                : <span>{artifact.filename}</span>}
              <small>{artifact.objectPath}</small>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

export default function PointCloudRegistrationRoute() {
  const {
    datasetId, state, ready, result, registration, registrationError, registrationOptions,
    setRegistrationOptions, canRegister, runRegistration, busy,
  } = useWorkspace()
  const [stage, setStage] = useState<CloudStage>('aligned')

  const sources = { ready, result, registration }
  const { clouds, frame, loading, error } = useStageClouds(datasetId, stage, sources)
  const methods = state?.registrationMethods ?? []
  const chosen = REGISTRATION_METHODS.find((item) => item.id === registrationOptions.method)

  const stages: ViewerStageOption[] = VIEWER_STAGES.map((option) => {
    const available = stageAvailable(option, sources)
    return {
      stage: option,
      available,
      reason: available
        ? undefined
        : option === 'processed'
          ? 'Run preprocessing to produce the cleaned clouds.'
          : 'Run registration to align the scan onto the design model.',
    }
  })

  return (
    <>
      <section className="pipeline-section">
        <div className="panel-heading">
          <div>
            <SectionLabel number="03">STAGE 3 · REGISTRATION</SectionLabel>
            <h3>Aligning the scan onto the design</h3>
          </div>
          <span className={`stage-badge ${registration ? 'stage-done' : registrationError ? 'stage-failed' : 'stage-waiting'}`}>
            {registration ? <CheckCircle2 size={13} /> : registrationError ? <CircleAlert size={13} /> : <CircleDashed size={13} />}
            {registration
              ? `Completed ${new Date(registration.completedAt).toLocaleString()}`
              : registrationError ? 'Last run failed' : 'Not run yet'}
          </span>
        </div>

        <p className="stage-intro">
          The scan is the cloud that moves; the design is held fixed, so the aligned output is the
          scan expressed in design coordinates. Fitness is the share of scan points that find a
          design point within {registration ? formatMetres(registration.parameters.evaluationDistance) : 'the evaluation distance'},
          and inlier RMSE is the average distance across just those points.
        </p>

        <div className="parameter-row">
          <label>
            <span>Method</span>
            <select
              value={registrationOptions.method}
              onChange={(event) => setRegistrationOptions({
                ...registrationOptions, method: event.target.value as RegistrationMethod,
              })}
            >
              {REGISTRATION_METHODS.map((item) => (
                <option key={item.id} value={item.id} disabled={methods.length > 0 && !methods.includes(item.id)}>
                  {item.name}
                </option>
              ))}
            </select>
            <small>{registrationOptions.method === 'gravity' ? 'assumes both clouds are Z-up' : 'no assumption about orientation'}</small>
          </label>
          {registrationOptions.method === 'gravity' ? (
            <>
              <label>
                <span>Coarse voxel</span>
                <input
                  type="number" min={0.01} max={10} step={0.01} value={registrationOptions.coarseVoxel}
                  onChange={(event) => setRegistrationOptions({
                    ...registrationOptions, coarseVoxel: Number(event.target.value),
                  })}
                />
                <small>grid for the translation search</small>
              </label>
              <label>
                <span>Wall offset</span>
                <input
                  type="number" min={-45} max={45} step={0.5} value={registrationOptions.wallOffsetDegrees}
                  onChange={(event) => setRegistrationOptions({
                    ...registrationOptions, wallOffsetDegrees: Number(event.target.value),
                  })}
                />
                <small>degrees added to each yaw candidate</small>
              </label>
            </>
          ) : (
            <p className="parameter-note">
              Feature matching uses the voxel size and the RANSAC and ICP distances configured in the
              registration module. The run reports the values it used.
            </p>
          )}
          <button
            className="button button-dark"
            disabled={busy !== null || !canRegister}
            onClick={() => void runRegistration()}
          >
            <Play size={14} /> {busy === 'register' ? 'Aligning…' : 'Run registration'}
          </button>
        </div>

        {registrationError && <div className="pipeline-alert"><CircleAlert size={15} /> {registrationError}</div>}

        {registration ? (
          <>
            {!registration.verdict.improved && (
              <div className="pipeline-alert">
                <TriangleAlert size={15} />
                This alignment fits worse than no alignment: fitness fell from {asPercent(registration.before.fitness)} to{' '}
                {asPercent(registration.after.fitness)}. The method settled on an orientation that matches fewer
                points than leaving the scan where it was. Deviation detection would measure this wrong alignment,
                so try the other method before continuing.
              </div>
            )}
            {registration.verdict.ambiguous && (
              <div className="pipeline-warnings">
                <strong><TriangleAlert size={14} /> Orientation is ambiguous</strong>
                <ul>
                  <li>
                    The best candidate leads the runner-up by only{' '}
                    {registration.verdict.marginToSecond === null
                      ? 'a small margin'
                      : asPercent(registration.verdict.marginToSecond)} of fitness. Confirm in the
                    viewer below that the scan is facing the right way.
                  </li>
                </ul>
              </div>
            )}

            <Metrics result={registration} />

            <div className="anomaly-table-wrap">
              <table className="anomaly-table pipeline-table">
                <thead>
                  <tr>
                    <th>{registration.method === 'gravity' ? 'CANDIDATE' : 'STEP'}</th>
                    <th>FITNESS</th><th>INLIER RMSE</th><th>MATCHED POINTS</th>
                    {registration.method === 'gravity' && <><th>SCAN MATCHED</th><th>DESIGN COVERED</th></>}
                  </tr>
                </thead>
                <tbody>
                  {registration.steps.map((step) => (
                    <tr key={step.label} className={step.selected ? 'is-selected-row' : undefined}>
                      <td>
                        <strong>{step.label}</strong>
                        {step.selected && <small>kept</small>}
                      </td>
                      <td><strong>{asPercent(step.fitness)}</strong></td>
                      <td>{step.inlierRmse === null ? 'n/a' : formatMetres(step.inlierRmse)}</td>
                      <td>{formatCount(step.correspondences)}</td>
                      {registration.method === 'gravity' && (
                        <>
                          <td>{step.scanMatchedPercent === null || step.scanMatchedPercent === undefined
                            ? '—' : formatPercent(step.scanMatchedPercent, 1)}</td>
                          <td>{step.designCoveredPercent === null || step.designCoveredPercent === undefined
                            ? '—' : formatPercent(step.designCoveredPercent, 1)}</td>
                        </>
                      )}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="timing-grid">
              <div>
                <strong>Transformation applied to the scan</strong>
                <table className="matrix-table">
                  <tbody>
                    {/* Position is the identity of a cell in a 4x4 matrix. */}
                    {registration.transformation.map((row, rowIndex) => (
                      <tr key={`row-${rowIndex}`}>
                        {row.map((value, columnIndex) => (
                          <td key={`cell-${rowIndex}-${columnIndex}`}>{value.toFixed(4)}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
                <small>
                  A 4×4 rigid transformation: rotation in the top-left 3×3 block, translation in the
                  right-hand column. Saved as {registration.transformationFile}.
                </small>
              </div>
              <div>
                <strong>Timings</strong>
                <ul>
                  {Object.entries(registration.timingsSeconds).map(([step, seconds]) => (
                    <li key={step}><span>{step.replace(/_/g, ' ')}</span><b>{formatSeconds(seconds)}</b></li>
                  ))}
                </ul>
                <small>
                  Aligned cloud written as {registration.alignedFile} from {registration.source.file}.
                </small>
              </div>
            </div>

            <FirebaseStatus firebase={registration.firebase} />
          </>
        ) : (
          <p className="pipeline-empty">
            {canRegister
              ? 'Registration has not run for this dataset. Choose a method and run it to align the scan onto the design model.'
              : state?.registrationAvailable === false
                ? 'The API cannot import the registration modules. Install their dependencies (open3d, numpy, scipy) in the environment running FastAPI.'
                : 'Registration runs on the preprocessed clouds. Run preprocessing first.'}
          </p>
        )}
      </section>

      <section className="pipeline-section">
        <div className="panel-heading">
          <div><SectionLabel number="04">BEFORE AND AFTER</SectionLabel><h3>Did the scan land on the design?</h3></div>
          <span className="stage-badge stage-note">
            {clouds.length > 0 ? `${formatCount(clouds.reduce((sum, item) => sum + item.cloud.count, 0))} points loaded` : 'Switch between the two stages'}
          </span>
        </div>

        <p className="stage-intro">
          Switch between the cleaned clouds and the aligned pair. Fitness is a number; this is the
          check that the number means what it should.
        </p>

        {error && <div className="pipeline-alert"><CircleAlert size={15} /> {error}</div>}

        {registration ? (
          <Suspense fallback={<div className="viewer-loading viewer-loading-fallback"><ScanLine size={23} />Loading 3D viewer…</div>}>
            <PointCloudViewer
              clouds={clouds}
              frame={frame}
              stage={stage}
              onStageChange={setStage}
              stages={stages}
              filenames={{ design: registration.target.file, 'as-built': stage === 'aligned' ? registration.alignedFile : registration.source.file }}
              loading={loading}
              footNote={`${registration.method === 'gravity' ? 'GRAVITY-AWARE' : 'FPFH + RANSAC'} · FITNESS ${asPercent(registration.after.fitness)}`}
            />
          </Suspense>
        ) : (
          <p className="pipeline-empty">Run registration to compare the cleaned clouds with the aligned pair.</p>
        )}
      </section>

      <section className="pipeline-section">
        <div className="panel-heading">
          <div><SectionLabel number="05">HOW EACH METHOD WORKS</SectionLabel><h3>Two ways to find the same transformation</h3></div>
          <span className="stage-badge stage-note">Open3D, via the registration modules</span>
        </div>
        <div className="operation-grid">
          {REGISTRATION_METHODS.map((method) => (
            <article className={`operation-card ${method.id === chosen?.id ? 'is-chosen' : ''}`} key={method.id}>
              <strong>{method.name}</strong>
              <p className="operation-lead">{method.oneLine}</p>
              <p>{method.how}</p>
              <p className="operation-tradeoff"><span>TRADE-OFF</span>{method.tradeOff}</p>
            </article>
          ))}
        </div>
      </section>
    </>
  )
}
