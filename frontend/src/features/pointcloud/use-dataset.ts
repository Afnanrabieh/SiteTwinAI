// Dataset state shared by the three point-cloud workspace pages.
//
// The layout route owns one copy of this state and hands it to its child pages through
// the router outlet, so loading the sample pair on the input page is immediately
// visible to the preprocessing and viewer pages without refetching.
import { useCallback, useEffect, useMemo, useState } from 'react'
import { useOutletContext } from 'react-router-dom'
import { api, ApiError } from '../../services/api'
import { CloudDecodeError, describeUploadProblem, toDatasetId } from './point-cloud'
import type {
  CloudKind, DatasetState, DeviationOptions, DeviationResult, PreprocessingOptions,
  PreprocessingResult, RegistrationOptions, RegistrationResult,
} from '../../types/project'

export const CLOUD_KINDS: CloudKind[] = ['design', 'as-built']

export const CLOUD_LABELS: Record<CloudKind, string> = {
  design: 'Design model',
  'as-built': 'As-built scan',
}

export const CLOUD_SUBTITLES: Record<CloudKind, string> = {
  design: 'How the structure should be built',
  'as-built': 'LiDAR measurement of what was built',
}

export const DEFAULT_OPTIONS: PreprocessingOptions = {
  voxelSize: 0.05, nbNeighbors: 20, stdRatio: 2, designUnit: 'm', asBuiltUnit: 'm',
}

/**
 * The gravity-aware method is the default because it is the one that holds up on this
 * project's data; feature matching can settle on a confidently wrong orientation. Both
 * are offered, and every run reports its own before-and-after fitness.
 */
export const DEFAULT_REGISTRATION_OPTIONS: RegistrationOptions = {
  method: 'gravity', coarseVoxel: 0.1, wallOffsetDegrees: 1, ambiguousMargin: 0.05,
}

/** Defaults mirror the deviation module's own command-line defaults. */
export const DEFAULT_DEVIATION_OPTIONS: DeviationOptions = {
  threshold: 0.05, objectDistance: 0.3, missingDistance: 0.15, voxelSize: 0.02, minRegionPoints: null,
}

/** Turn an unknown throw into something worth showing a user. */
export function describeError(error: unknown, fallback: string): string {
  if (error instanceof ApiError || error instanceof CloudDecodeError) return error.message
  return error instanceof Error ? error.message : fallback
}

export interface DatasetWorkspace {
  projectId: string
  datasetId: string
  state: DatasetState | null
  stateError: string | null
  /** Which long-running action is in flight, or null. */
  busy: string | null
  options: PreprocessingOptions
  setOptions: (options: PreprocessingOptions) => void
  runError: string | null
  result: PreprocessingResult | null
  ready: boolean
  refresh: () => Promise<void>
  loadSample: () => Promise<void>
  uploadFile: (kind: CloudKind, file: File) => Promise<void>
  clearDataset: () => Promise<void>
  runPreprocessing: () => Promise<void>

  // Stage 3
  registrationOptions: RegistrationOptions
  setRegistrationOptions: (options: RegistrationOptions) => void
  registration: RegistrationResult | null
  registrationError: string | null
  /** Registration runs on the preprocessed clouds, so preprocessing has to be done. */
  canRegister: boolean
  runRegistration: () => Promise<void>

  // Stage 4
  deviationOptions: DeviationOptions
  setDeviationOptions: (options: DeviationOptions) => void
  deviation: DeviationResult | null
  deviationError: string | null
  /** Deviation detection compares the aligned scan, so registration has to be done. */
  canDetect: boolean
  runDeviation: () => Promise<void>
}

interface WorkspaceHandlers {
  notify: (message: string) => void
  /**
   * The signed-in session token, when there is one. The backend publishes each completed
   * run to that user's Firebase project; without it the run still happens and reports
   * that nothing was stored.
   */
  token?: string
}

export function useDatasetWorkspace(
  projectId: string,
  { notify, token }: WorkspaceHandlers,
): DatasetWorkspace {
  const datasetId = useMemo(() => toDatasetId(projectId), [projectId])
  const [state, setState] = useState<DatasetState | null>(null)
  const [stateError, setStateError] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [options, setOptions] = useState<PreprocessingOptions>(DEFAULT_OPTIONS)
  const [runError, setRunError] = useState<string | null>(null)
  const [registrationOptions, setRegistrationOptions] = useState<RegistrationOptions>(
    DEFAULT_REGISTRATION_OPTIONS,
  )
  const [registrationError, setRegistrationError] = useState<string | null>(null)
  const [deviationOptions, setDeviationOptions] = useState<DeviationOptions>(DEFAULT_DEVIATION_OPTIONS)
  const [deviationError, setDeviationError] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    try {
      setState(await api.pointCloud.state(datasetId))
      setStateError(null)
    } catch (error: unknown) {
      setStateError(describeError(error, 'Could not read the dataset state.'))
    }
  }, [datasetId])

  useEffect(() => { void refresh() }, [refresh])

  const withBusy = useCallback(async (label: string, action: () => Promise<void>) => {
    setBusy(label)
    try {
      await action()
    } finally {
      setBusy(null)
    }
  }, [])

  const loadSample = useCallback(() => withBusy('sample', async () => {
    try {
      setState(await api.pointCloud.loadSample(datasetId))
      setStateError(null)
      setRunError(null)
      notify('Loaded the bundled design.ply and as_built.ply pair.')
    } catch (error: unknown) {
      setStateError(describeError(error, 'Could not load the bundled sample pair.'))
    }
  }), [datasetId, notify, withBusy])

  const uploadFile = useCallback((kind: CloudKind, file: File) => withBusy(`upload-${kind}`, async () => {
    // The backend checks this too and is the authority; refusing here spares the user
    // a long upload that would only be rejected once it finished.
    const problem = describeUploadProblem(file)
    if (problem) {
      setStateError(problem)
      return
    }
    try {
      setState(await api.pointCloud.uploadInput(datasetId, kind, file))
      setStateError(null)
      setRunError(null)
      notify(`${CLOUD_LABELS[kind]} uploaded as ${file.name}.`)
    } catch (error: unknown) {
      setStateError(describeError(error, `Could not upload the ${CLOUD_LABELS[kind].toLowerCase()}.`))
    }
  }), [datasetId, notify, withBusy])

  const clearDataset = useCallback(() => withBusy('clear', async () => {
    try {
      setState(await api.pointCloud.clear(datasetId))
      setRunError(null)
      notify('Cleared the stored inputs and preprocessing output.')
    } catch (error: unknown) {
      setStateError(describeError(error, 'Could not clear the dataset.'))
    }
  }), [datasetId, notify, withBusy])

  const runPreprocessing = useCallback(() => withBusy('run', async () => {
    setRunError(null)
    try {
      const outcome = await api.pointCloud.runPreprocessing(datasetId, options)
      // The backend drops alignment and deviation, which described the previous clouds.
      setState((current) => (
        current ? { ...current, preprocessing: outcome, registration: null, deviation: null } : current
      ))
      setRegistrationError(null)
      setDeviationError(null)
      notify(`Preprocessing completed in ${outcome.totalSeconds.toFixed(2)} s.`)
    } catch (error: unknown) {
      setRunError(describeError(error, 'Preprocessing failed.'))
      await refresh()
    }
  }), [datasetId, notify, options, refresh, withBusy])

  const runRegistration = useCallback(() => withBusy('register', async () => {
    setRegistrationError(null)
    try {
      const outcome = await api.pointCloud.runRegistration(
        datasetId, { ...registrationOptions, projectId }, token,
      )
      // A new alignment invalidates the deviation result measured against the old one.
      setState((current) => (current ? { ...current, registration: outcome, deviation: null } : current))
      setDeviationError(null)
      notify(outcome.verdict.improved
        ? `Registration completed in ${outcome.totalSeconds.toFixed(2)} s.`
        : 'Registration completed, but the alignment fits worse than no alignment. See the comparison on the page.')
    } catch (error: unknown) {
      setRegistrationError(describeError(error, 'Registration failed.'))
      await refresh()
    }
  }), [datasetId, notify, projectId, refresh, registrationOptions, token, withBusy])

  const runDeviation = useCallback(() => withBusy('deviation', async () => {
    setDeviationError(null)
    try {
      const outcome = await api.pointCloud.runDeviation(
        datasetId, { ...deviationOptions, projectId }, token,
      )
      setState((current) => (current ? { ...current, deviation: outcome } : current))
      notify(`Deviation detection completed in ${outcome.totalSeconds.toFixed(2)} s.`)
    } catch (error: unknown) {
      setDeviationError(describeError(error, 'Deviation detection failed.'))
      await refresh()
    }
  }), [datasetId, deviationOptions, notify, projectId, refresh, token, withBusy])

  return {
    projectId,
    datasetId,
    state,
    stateError,
    busy,
    options,
    setOptions,
    runError,
    result: state?.preprocessing ?? null,
    ready: state?.ready ?? false,
    refresh,
    loadSample,
    uploadFile,
    clearDataset,
    runPreprocessing,

    registrationOptions,
    setRegistrationOptions,
    registration: state?.registration ?? null,
    registrationError,
    canRegister: Boolean(state?.preprocessing) && (state?.registrationAvailable ?? false),
    runRegistration,

    deviationOptions,
    setDeviationOptions,
    deviation: state?.deviation ?? null,
    deviationError,
    canDetect: Boolean(state?.registration) && (state?.deviationAvailable ?? false),
    runDeviation,
  }
}

/** The workspace state the layout route passes down to each stage page. */
export function useWorkspace(): DatasetWorkspace {
  return useOutletContext<DatasetWorkspace>()
}
