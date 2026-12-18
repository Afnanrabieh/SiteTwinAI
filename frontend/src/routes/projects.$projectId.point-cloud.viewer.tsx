// The interactive viewer: the design model and the as-built scan in one scene, at the
// stage the user picks. Comparing the planned model with the actual scan happens here.
import { Suspense, lazy, useState } from 'react'
import { Link } from 'react-router-dom'
import { CircleAlert, ScanLine } from 'lucide-react'
import SectionLabel from '../components/common/SectionLabel'
import { formatCount } from '../features/pointcloud/point-cloud'
import { STAGE_NOTES } from '../features/pointcloud/stages'
import { stageAvailable, useStageClouds } from '../features/pointcloud/use-clouds'
import { useWorkspace } from '../features/pointcloud/use-dataset'
import type { ViewerStageOption } from '../components/workspace/PointCloudViewer'
import type { CloudKind, CloudStage } from '../types/project'

const PointCloudViewer = lazy(() => import('../components/workspace/PointCloudViewer'))

const UNAVAILABLE: Record<CloudStage, string> = {
  input: 'Load or upload a readable design and as-built pair first.',
  downsampled: 'Run preprocessing to produce the voxel-only clouds.',
  processed: 'Run preprocessing to produce the cleaned clouds.',
  aligned: 'Run registration to align the scan onto the design model.',
}

export default function PointCloudViewerRoute() {
  const { datasetId, state, ready, result, registration } = useWorkspace()
  const [stage, setStage] = useState<CloudStage>('input')
  const sources = { ready, result, registration }
  const { clouds, frame, loading, error } = useStageClouds(datasetId, stage, sources)

  const stages: ViewerStageOption[] = (['input', 'downsampled', 'processed', 'aligned'] as CloudStage[]).map((option) => {
    const available = stageAvailable(option, sources)
    return { stage: option, available, reason: available ? undefined : UNAVAILABLE[option] }
  })

  // Filenames come from the run for processed stages and from the stored inputs otherwise.
  const filenames: Partial<Record<CloudKind, string>> = {}
  if (stage === 'input') {
    if (state?.inputs.design) filenames.design = state.inputs.design.filename
    if (state?.inputs.asBuilt) filenames['as-built'] = state.inputs.asBuilt.filename
  } else if (stage === 'aligned' && registration) {
    filenames.design = registration.target.file
    filenames['as-built'] = registration.alignedFile
  } else if (result) {
    for (const dataset of result.datasets) {
      filenames[dataset.kind] = stage === 'processed'
        ? dataset.processedFile
        : dataset.downsampledFile ?? dataset.sourceFile
    }
  }

  const totalPoints = clouds.reduce((sum, item) => sum + item.cloud.count, 0)
  const anythingToShow = stages.some((option) => option.available)

  return (
    <section className="pipeline-section">
      <div className="panel-heading">
        <div><SectionLabel number="02">3D VIEWER</SectionLabel><h3>Planned model against the actual scan</h3></div>
        <span className="stage-badge stage-note">
          {clouds.length > 0 ? `${formatCount(totalPoints)} points loaded` : 'Show, hide and recolour each model'}
        </span>
      </div>

      <p className="stage-intro">
        {STAGE_NOTES[stage]}{' '}
        {stage === 'aligned'
          ? 'Both clouds are drawn in one shared frame, so where they overlap is where the build matches the design.'
          : 'Each cloud keeps its own coordinate frame: the two are drawn in one shared frame so their real offset survives, but no alignment has been applied at this stage.'}
      </p>

      {error && <div className="pipeline-alert"><CircleAlert size={15} /> {error}</div>}

      {!anythingToShow ? (
        <p className="pipeline-empty">
          The viewer draws the stored clouds. <Link to="..">Load the bundled sample pair</Link> to see
          design.ply and as_built.ply together.
        </p>
      ) : (
        <Suspense fallback={<div className="viewer-loading viewer-loading-fallback"><ScanLine size={23} />Loading 3D viewer…</div>}>
          <PointCloudViewer
            clouds={clouds}
            frame={frame}
            stage={stage}
            onStageChange={setStage}
            stages={stages}
            filenames={filenames}
            loading={loading}
            footNote={stage === 'aligned' && registration
              ? `${registration.method === 'gravity' ? 'GRAVITY-AWARE' : 'FPFH + RANSAC'} ALIGNMENT · FITNESS ${(registration.after.fitness * 100).toFixed(1)}%`
              : result && stage !== 'input'
                ? `VOXEL ${result.parameters.voxelSize} ${result.parameters.outputUnit} · SOR ${result.parameters.nbNeighbors}/${result.parameters.stdRatio}`
                : undefined}
          />
        </Suspense>
      )}
    </section>
  )
}
