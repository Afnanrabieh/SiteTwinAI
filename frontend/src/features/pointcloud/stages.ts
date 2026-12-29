// Names and plain-language explanations for the pipeline stages the backend serves.
//
// The wording describes what the processing modules actually do — Open3D's voxel filter
// and statistical outlier removal, the two alignment methods, and the deviation
// comparison — and is shown next to the measured numbers so each page can be read
// without opening the source. Nothing here is a measurement; every figure on a page
// comes from the backend.
import type {
  CloudStage, DeviationRegion, DeviationRegionSeverity, DeviationRegionType, RegistrationMethod,
} from '../../types/project'

export const STAGE_LABELS: Record<CloudStage, string> = {
  input: 'Original',
  downsampled: 'After voxel downsampling',
  processed: 'After outlier removal',
  aligned: 'After registration',
}

export const STAGE_SHORT: Record<CloudStage, string> = {
  input: 'Original',
  downsampled: 'Voxel downsampled',
  processed: 'Cleaned',
  aligned: 'Aligned',
}

export const STAGE_NOTES: Record<CloudStage, string> = {
  input: 'The stored file exactly as uploaded, before any filter runs.',
  downsampled: 'After the voxel grid only; the statistical outlier filter has not run yet.',
  processed: 'The pipeline output, after voxel downsampling and outlier removal.',
  aligned: 'The scan moved into the design\u2019s coordinate frame by registration. The design is unchanged, because registration holds it fixed and moves only the scan.',
}

export interface OperationExplainer {
  id: 'voxel' | 'sor'
  name: string
  oneLine: string
  how: string
  tradeOff: string
}

export const OPERATIONS: OperationExplainer[] = [
  {
    id: 'voxel',
    name: 'Voxel downsampling',
    oneLine: 'Thins the cloud to one point per small cube of space.',
    how: 'Open3D divides space into cubes of the chosen voxel size and replaces all points inside each occupied cube with their centroid. The result is an evenly spaced cloud that is far cheaper to store, draw and align.',
    tradeOff: 'Smaller voxels keep more detail but remove fewer points. Larger voxels reduce density further, but can blur edges, merge nearby surfaces and erase thin objects. Voxel centroids depend on each cloud\u2019s own bounds, so points in the two clouds do not correspond one to one.',
  },
  {
    id: 'sor',
    name: 'Statistical outlier removal',
    oneLine: 'Drops points that sit unusually far from their neighbours.',
    how: 'For every point, Open3D measures the mean distance to its nearest neighbours, then keeps only the points whose mean distance is below the global mean plus the standard-deviation ratio. Scanner speckle and stray points in mid-air fall away.',
    tradeOff: 'A lower ratio is stricter. The threshold is global, so it can remove valid sparse edges or keep clustered noise where scan density is uneven. Downsampling first changes the density, and therefore changes what this filter removes.',
  },
]

// --- Stage 3: registration --------------------------------------------------------

export interface MethodExplainer {
  id: RegistrationMethod
  name: string
  oneLine: string
  how: string
  tradeOff: string
}

export const REGISTRATION_METHODS: MethodExplainer[] = [
  {
    id: 'gravity',
    name: 'Gravity-aware alignment',
    oneLine: 'Tries the four yaw candidates and keeps the one that fits best.',
    how: 'Both clouds are recorded Z-up, so the remaining freedom is mostly a rotation about the vertical axis and a translation. The method rotates the scan by 0°, 90°, 180° and 270°, finds each one’s best translation by cross-correlating occupancy grids, refines every candidate with point-to-plane ICP at three scales, and scores them in both directions.',
    tradeOff: 'It assumes both clouds really are Z-up and that no large tilt remains. In exchange it cannot be fooled by surface texture, and because it scores all four orientations it can report how far ahead the winner is rather than committing silently.',
  },
  {
    id: 'fpfh',
    name: 'Feature matching with RANSAC',
    oneLine: 'Matches local shape signatures, then refines the match with ICP.',
    how: 'Open3D computes an FPFH descriptor for every downsampled point, which summarises the shape of its neighbourhood. RANSAC repeatedly samples three matching descriptor pairs, keeps the transformation with the most points in agreement, and ICP then refines it against the full clouds.',
    tradeOff: 'It needs no assumption about which way is up, so it can recover any orientation. But in a building, wall corners and flat surfaces look alike, and the search can settle on a confidently wrong orientation. Check the before-and-after fitness on every run.',
  },
]

// --- Stage 4: deviation detection ---------------------------------------------------
// The module reports a type and a severity per region. These labels name them in English;
// each region's own description, in the module's wording, is shown unchanged beside them.

export const REGION_TYPE_LABELS: Record<DeviationRegionType, string> = {
  extra_or_displaced: 'Extra or displaced material',
  recessed_or_missing_material: 'Recessed or missing material',
  object_not_in_design: 'Object not in the design',
  not_observed_in_scan: 'Not observed in the scan',
}

export const REGION_TYPE_NOTES: Record<DeviationRegionType, string> = {
  extra_or_displaced: 'Scan points sit inside the room relative to the design surface: a wall moved inward, a floor poured high, or material that should not be there.',
  recessed_or_missing_material: 'Scan points sit behind the design surface: a recess, a wall moved outward, or material that was not placed.',
  object_not_in_design: 'Points far from any design surface. Usually furniture or equipment standing in the space rather than a construction fault.',
  not_observed_in_scan: 'Design surface with no scan points near it. This may be missing construction or simply something the scanner could not see, so it is reported separately and not counted as a deviation.',
}

export const SEVERITY_LABELS: Record<DeviationRegionSeverity, string> = {
  minor: 'Minor',
  moderate: 'Moderate',
  major: 'Major',
  object: 'Object',
  check_occlusion: 'Check occlusion',
}

/** Severity order for sorting a region list, worst first. */
export const SEVERITY_RANK: Record<DeviationRegionSeverity, number> = {
  major: 4,
  moderate: 3,
  minor: 2,
  object: 1,
  check_occlusion: 0,
}

const MAX_LABELS = 15
const STRUCTURAL: DeviationRegionType[] = ['extra_or_displaced', 'recessed_or_missing_material']

/** Which regions get a label in the 3D scene: structural deviations first, then the largest others. */
export function labelledRegions(regions: DeviationRegion[]): DeviationRegion[] {
  const isStructural = (region: DeviationRegion) => STRUCTURAL.includes(region.type)
  return [...regions.filter(isStructural), ...regions.filter((region) => !isStructural(region))].slice(0, MAX_LABELS)
}

export const DEVIATION_STEPS = [
  {
    name: 'Crop to the design',
    detail: 'The aligned scan is cut to the design’s bounding box plus a margin, so rooms the design does not cover are not compared against it.',
  },
  {
    name: 'Distance to the nearest design point',
    detail: 'When the design points are far apart, the flat surfaces between them are filled in first, so a scan point on a wall is not counted as a deviation. A KD-tree finds the closest design point to every scan point. The sign comes from the design normal facing into the room, so inward and outward deviations can be told apart.',
  },
  {
    name: 'Group the points outside tolerance',
    detail: 'Points beyond the tolerance are clustered with DBSCAN into regions, with settings scaled to the scan’s point spacing. A cluster whose points sit mostly beyond the object distance is reported as an object rather than a structural deviation.',
  },
  {
    name: 'Find what the scan never saw',
    detail: 'The comparison is repeated the other way round: design points with no scan point nearby become "not observed" regions, kept apart from deviations because occlusion looks the same as absence.',
  },
]
