// Fetches and decodes the clouds for one pipeline stage.
//
// Decoded clouds are kept with the token they were fetched for, so changing dataset or
// stage simply stops matching instead of needing a synchronous reset; a stale response
// can never be drawn under a new stage's label.
import { useEffect, useMemo, useState } from 'react'
import { api } from '../../services/api'
import { decodeCloud, sharedFrame } from './point-cloud'
import { CLOUD_KINDS, CLOUD_LABELS, describeError } from './use-dataset'
import type { CloudStage, PreprocessingResult, RegistrationResult } from '../../types/project'
import type { ViewerCloud } from '../../components/workspace/PointCloudViewer'

const NO_CLOUDS: ViewerCloud[] = []

export interface StageClouds {
  clouds: ViewerCloud[]
  frame: ReturnType<typeof sharedFrame>
  loading: boolean
  error: string | null
}

/** What a stage needs before the backend has bytes to serve for it. */
export interface StageSources {
  ready: boolean
  result: PreprocessingResult | null
  registration?: RegistrationResult | null
}

/**
 * True when the backend can serve this stage for the current dataset.
 *
 * `downsampled` additionally needs the voxel-only file the run attached; its point
 * count is reported either way, but there is nothing to draw without the file.
 * `aligned` needs a completed registration run, which is what moved the scan.
 */
export function stageAvailable(stage: CloudStage, { ready, result, registration }: StageSources): boolean {
  if (stage === 'input') return ready
  if (stage === 'aligned') return Boolean(registration)
  if (!result) return false
  if (stage === 'processed') return true
  return result.datasets.length > 0 && result.datasets.every((item) => item.downsampledFile !== null)
}

export function useStageClouds(
  datasetId: string,
  stage: CloudStage,
  { ready, result, registration, enabled = true }: StageSources & { enabled?: boolean },
): StageClouds {
  const available = enabled && stageAvailable(stage, { ready, result, registration })
  // Re-fetch when the dataset, the stage, or either run behind it changes.
  const token = [
    datasetId, stage, String(ready), result?.completedAt ?? '', registration?.completedAt ?? '',
  ].join('|')
  const [loaded, setLoaded] = useState<{ token: string; items: ViewerCloud[]; error: string | null }>(
    { token: '', items: [], error: null },
  )

  useEffect(() => {
    if (!available) return undefined
    let cancelled = false
    async function load() {
      try {
        const items = await Promise.all(CLOUD_KINDS.map(async (kind) => ({
          kind,
          label: CLOUD_LABELS[kind],
          cloud: decodeCloud(await api.pointCloud.cloud(datasetId, kind, stage)),
        })))
        if (!cancelled) setLoaded({ token, items, error: null })
      } catch (error: unknown) {
        if (!cancelled) {
          setLoaded({ token, items: [], error: describeError(error, 'Could not load the point clouds.') })
        }
      }
    }
    void load()
    return () => { cancelled = true }
  }, [available, datasetId, stage, token])

  const fresh = loaded.token === token
  const clouds = useMemo(() => (fresh ? loaded.items : NO_CLOUDS), [fresh, loaded.items])
  const error = fresh ? loaded.error : null
  const frame = useMemo(() => sharedFrame(clouds.map((item) => item.cloud)), [clouds])

  return { clouds, frame, loading: available && clouds.length === 0 && error === null, error }
}
