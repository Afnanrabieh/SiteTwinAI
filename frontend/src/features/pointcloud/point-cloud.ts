// Decoding for display only. No downsampling, registration or deviation maths runs
// here: those stay in the FastAPI processing services. This file turns PLY bytes
// into something WebGL can draw and formats the backend's measured numbers.
import { PLYLoader } from 'three/examples/jsm/loaders/PLYLoader.js'
import type { CloudBounds } from '../../types/project'

export interface DecodedCloud {
  /** Source-frame coordinates as x, y, z triples. */
  positions: Float32Array
  /** Per-point colours (0..1 r, g, b triples) when the file carries them. */
  colors?: Float32Array
  /** A per-point `deviation` property (signed metres) when the file carries one. */
  deviation?: Float32Array
  count: number
  min: [number, number, number]
  max: [number, number, number]
}

export interface DisplayFrame {
  /** Source-frame point subtracted from every cloud, so relative offsets survive. */
  center: [number, number, number]
  /** Half-diagonal of the combined bounding box, used to place the camera. */
  radius: number
}

export class CloudDecodeError extends Error {}

/**
 * Parse a binary or ASCII PLY into a Float32 position array.
 *
 * The bundled clouds store coordinates as `double`, which WebGL cannot upload, so
 * the attribute is always rebuilt as Float32 regardless of the source property type.
 */
export function decodeCloud(buffer: ArrayBuffer): DecodedCloud {
  let geometry
  try {
    const loader = new PLYLoader()
    // The deviation heatmap cloud carries each point's signed deviation as a float property.
    loader.setCustomPropertyNameMapping({ deviation: ['deviation'] })
    geometry = loader.parse(buffer)
  } catch (error: unknown) {
    throw new CloudDecodeError(error instanceof Error ? error.message : 'The PLY file could not be parsed.')
  }
  const attribute = geometry.getAttribute('position')
  if (!attribute || attribute.count === 0) {
    geometry.dispose()
    throw new CloudDecodeError('The PLY file contains no vertex positions.')
  }

  const count = attribute.count
  const positions = new Float32Array(count * 3)
  const min: [number, number, number] = [Infinity, Infinity, Infinity]
  const max: [number, number, number] = [-Infinity, -Infinity, -Infinity]
  for (let index = 0; index < count; index += 1) {
    for (let axis = 0; axis < 3; axis += 1) {
      const value = attribute.getComponent(index, axis)
      positions[index * 3 + axis] = value
      if (value < min[axis]) min[axis] = value
      if (value > max[axis]) max[axis] = value
    }
  }
  const colorAttribute = geometry.getAttribute('color')
  const colors = colorAttribute && colorAttribute.count === count
    ? Float32Array.from({ length: count * 3 }, (_, at) => colorAttribute.getComponent(Math.floor(at / 3), at % 3))
    : undefined
  // With the custom mapping set, the loader adds a `deviation` attribute to every cloud and
  // fills it with NaN when the file has no such property; that is no deviation at all.
  const deviationAttribute = geometry.getAttribute('deviation')
  const deviationValues = deviationAttribute && deviationAttribute.count === count
    ? Float32Array.from({ length: count }, (_, at) => deviationAttribute.getX(at))
    : undefined
  const deviation = deviationValues?.some(Number.isFinite) ? deviationValues : undefined
  geometry.dispose()
  return { positions, colors, deviation, count, min, max }
}

/** One frame for several clouds, so design and as-built keep their real offset. */
export function sharedFrame(clouds: DecodedCloud[]): DisplayFrame {
  const present = clouds.filter((cloud) => cloud.count > 0)
  if (present.length === 0) return { center: [0, 0, 0], radius: 1 }
  const min = [0, 1, 2].map((axis) => Math.min(...present.map((cloud) => cloud.min[axis])))
  const max = [0, 1, 2].map((axis) => Math.max(...present.map((cloud) => cloud.max[axis])))
  const size = [0, 1, 2].map((axis) => max[axis] - min[axis])
  const radius = Math.max(0.5, Math.hypot(size[0], size[1], size[2]) / 2)
  return { center: [(min[0] + max[0]) / 2, (min[1] + max[1]) / 2, (min[2] + max[2]) / 2], radius }
}

/**
 * Centre a cloud on the shared frame and present it Y-up.
 *
 * The source clouds are Z-up (room height runs along Z), while three.js cameras and
 * controls assume Y-up, so source (x, y, z) is drawn at (x, z, -y). This only rotates
 * the view; distances and relative positions are unchanged.
 */
export function toDisplayPositions(cloud: DecodedCloud, frame: DisplayFrame): Float32Array {
  const display = new Float32Array(cloud.count * 3)
  for (let index = 0; index < cloud.count; index += 1) {
    const at = index * 3
    display[at] = cloud.positions[at] - frame.center[0]
    display[at + 1] = cloud.positions[at + 2] - frame.center[2]
    display[at + 2] = -(cloud.positions[at + 1] - frame.center[1])
  }
  return display
}

/** Project ids become dataset ids; the API accepts only this character set. */
export function toDatasetId(projectId: string): string {
  const cleaned = projectId.replace(/[^A-Za-z0-9._-]/g, '-').replace(/^[^A-Za-z0-9]+/, '')
  return (cleaned || 'dataset').slice(0, 64)
}

export const formatCount = (value: number): string => value.toLocaleString('en-US')

export const formatPercent = (value: number, digits = 2): string => `${value.toFixed(digits)}%`

export const formatSeconds = (value: number): string =>
  value < 1 ? `${(value * 1000).toFixed(0)} ms` : `${value.toFixed(2)} s`

export function formatBytes(value: number): string {
  if (value < 1024) return `${value} B`
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`
  return `${(value / (1024 * 1024)).toFixed(1)} MB`
}

export const formatExtent = (bounds: CloudBounds, unit: string): string =>
  bounds.dimensions.map((value) => value.toFixed(2)).join(' × ') + ` ${unit}`

// --- Upload validation -------------------------------------------------------------
//
// These mirror what the processing pipeline can genuinely read. The preprocessing
// module loads clouds through Open3D (`SUPPORTED_SUFFIXES` in
// `backend/app/services/preprocessing.py`), which in this project means PLY and PCD
// only. IFC, LAS, LAZ and XYZ are deliberately absent: no reader for them is wired
// into the pipeline, so offering them would promise an analysis that cannot run.
export const SUPPORTED_UPLOAD_SUFFIXES = ['.ply', '.pcd'] as const

/** Matches `SITETWIN_MAX_UPLOAD_BYTES` in `dataset_storage.py`, whose default is 512 MiB. */
export const MAX_UPLOAD_BYTES = 512 * 1024 * 1024

export const UPLOAD_ACCEPT = SUPPORTED_UPLOAD_SUFFIXES.join(',')

export function uploadSuffix(filename: string): string {
  const dot = filename.lastIndexOf('.')
  return dot < 0 ? '' : filename.slice(dot).toLowerCase()
}

export function isSupportedUpload(filename: string): boolean {
  return (SUPPORTED_UPLOAD_SUFFIXES as readonly string[]).includes(uploadSuffix(filename))
}

/**
 * Why this file cannot be sent, or null when it can.
 *
 * The backend checks the same three things and is the authority; this only spares the
 * user a round trip and, for a large file, a long upload that would be refused at the end.
 */
export function describeUploadProblem(file: File): string | null {
  const suffix = uploadSuffix(file.name)
  if (!isSupportedUpload(file.name)) {
    return `${file.name} is ${suffix ? `a ${suffix} file` : 'missing a file extension'}. The processing pipeline reads ${SUPPORTED_UPLOAD_SUFFIXES.join(' and ')} point clouds only.`
  }
  if (file.size === 0) return `${file.name} is empty (0 bytes). Choose a file that contains points.`
  if (file.size > MAX_UPLOAD_BYTES) {
    return `${file.name} is ${formatBytes(file.size)}, above the ${MAX_UPLOAD_BYTES / (1024 * 1024)} MiB upload limit.`
  }
  return null
}
