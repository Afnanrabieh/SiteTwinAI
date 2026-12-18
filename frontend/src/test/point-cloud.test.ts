import { describe, expect, it } from 'vitest'
import {
  CloudDecodeError, decodeCloud, formatBytes, formatExtent, formatPercent, formatSeconds, sharedFrame, toDatasetId, toDisplayPositions,
} from '../features/pointcloud/point-cloud'

function plyBuffer(vertices: number[][]): ArrayBuffer {
  const header = [
    'ply', 'format ascii 1.0', `element vertex ${vertices.length}`,
    'property float x', 'property float y', 'property float z', 'end_header',
  ].join('\n')
  const body = vertices.map((vertex) => vertex.join(' ')).join('\n')
  return asciiBuffer(`${header}\n${body}\n`)
}

/** PLYLoader checks `instanceof ArrayBuffer`, so build one in this realm. */
function asciiBuffer(text: string): ArrayBuffer {
  const buffer = new ArrayBuffer(text.length)
  const view = new Uint8Array(buffer)
  for (let index = 0; index < text.length; index += 1) view[index] = text.charCodeAt(index)
  return buffer
}

describe('point cloud decoding', () => {
  const vertices = [[0, 0, 0], [1, 2, 3], [-1, 4, 2]]

  it('reads positions and the source bounding box', () => {
    const cloud = decodeCloud(plyBuffer(vertices))
    expect(cloud.count).toBe(3)
    expect(cloud.positions).toBeInstanceOf(Float32Array)
    expect(cloud.min).toEqual([-1, 0, 0])
    expect(cloud.max).toEqual([1, 4, 3])
  })

  it('rejects bytes that are not a point cloud', () => {
    expect(() => decodeCloud(asciiBuffer('this is not a ply file'))).toThrow(CloudDecodeError)
  })

  it('shares one frame across clouds so their offset survives', () => {
    const design = decodeCloud(plyBuffer(vertices))
    const scan = decodeCloud(plyBuffer(vertices.map(([x, y, z]) => [x + 10, y, z])))
    const frame = sharedFrame([design, scan])

    expect(frame.center).toEqual([5, 2, 1.5])
    const designPoints = toDisplayPositions(design, frame)
    const scanPoints = toDisplayPositions(scan, frame)
    // Same point in each cloud stays exactly 10 units apart after centring.
    expect(scanPoints[0] - designPoints[0]).toBeCloseTo(10, 5)
  })

  it('presents a Z-up source as Y-up without changing distances', () => {
    const cloud = decodeCloud(plyBuffer([[1, 2, 3]]))
    const display = toDisplayPositions(cloud, { center: [0, 0, 0], radius: 1 })
    expect(Array.from(display)).toEqual([1, 3, -2])
  })

  it('falls back to a usable frame when there is nothing to draw', () => {
    expect(sharedFrame([])).toEqual({ center: [0, 0, 0], radius: 1 })
  })
})

describe('pipeline formatting', () => {
  it('formats the measured values the backend reports', () => {
    expect(formatPercent(36.0865)).toBe('36.09%')
    expect(formatSeconds(0.0198)).toBe('20 ms')
    expect(formatSeconds(1.5)).toBe('1.50 s')
    expect(formatBytes(480148)).toBe('468.9 KB')
    expect(formatExtent({ min: [0, 0, 0], max: [4, 3, 2.8], dimensions: [4, 3, 2.8] }, 'm')).toBe('4.00 × 3.00 × 2.80 m')
  })
})

describe('dataset identifiers', () => {
  it('keeps safe ids and repairs unsafe ones', () => {
    expect(toDatasetId('prj-001')).toBe('prj-001')
    expect(toDatasetId('a/b c')).toBe('a-b-c')
    expect(toDatasetId('--leading')).toBe('leading')
    expect(toDatasetId('')).toBe('dataset')
    expect(toDatasetId('x'.repeat(200))).toHaveLength(64)
  })
})
