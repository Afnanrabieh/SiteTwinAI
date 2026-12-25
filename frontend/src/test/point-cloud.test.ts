import { describe, expect, it } from 'vitest'
import { Color, SRGBColorSpace } from 'three'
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

  it('reads the heatmap cloud the deviation module writes: colours and signed deviation', () => {
    // The exact layout of write_heatmap_cloud() in stage3_deviation.py.
    const rows: [number, number, number, number, number, number, number][] = [
      [0, 0, 0, 48, 18, 59, 0.0],
      [1, 2, 3, 122, 4, 3, -0.31],
    ]
    const header = [
      'ply', 'format binary_little_endian 1.0', `element vertex ${rows.length}`,
      'property float x', 'property float y', 'property float z',
      'property uchar red', 'property uchar green', 'property uchar blue',
      'property float deviation', 'end_header', '',
    ].join('\n')
    const stride = 19
    const buffer = new ArrayBuffer(header.length + rows.length * stride)
    const bytes = new Uint8Array(buffer)
    for (let index = 0; index < header.length; index += 1) bytes[index] = header.charCodeAt(index)
    const view = new DataView(buffer)
    rows.forEach(([x, y, z, r, g, b, d], at) => {
      const offset = header.length + at * stride
      view.setFloat32(offset, x, true)
      view.setFloat32(offset + 4, y, true)
      view.setFloat32(offset + 8, z, true)
      view.setUint8(offset + 12, r)
      view.setUint8(offset + 13, g)
      view.setUint8(offset + 14, b)
      view.setFloat32(offset + 15, d, true)
    })

    const cloud = decodeCloud(buffer)
    expect(cloud.count).toBe(2)
    expect(Array.from(cloud.positions.slice(3, 6))).toEqual([1, 2, 3])
    expect(cloud.colors).toBeDefined()
    // The loader keeps colours in three.js's linear working space, as THREE.Color('#hex')
    // does, so they match the module's sRGB bytes once converted the same way.
    const expected = [[48, 18, 59], [122, 4, 3]].flatMap(([r, g, b]) => {
      const colour = new Color().setRGB(r / 255, g / 255, b / 255, SRGBColorSpace)
      return [colour.r, colour.g, colour.b]
    })
    Array.from(cloud.colors!).forEach((value, at) => expect(value).toBeCloseTo(expected[at], 2))
    expect(cloud.deviation).toBeDefined()
    expect(cloud.deviation![0]).toBe(0)
    expect(cloud.deviation![1]).toBeCloseTo(-0.31, 5)
  })

  it('leaves colours and deviation out for a plain cloud', () => {
    const cloud = decodeCloud(plyBuffer(vertices))
    expect(cloud.colors).toBeUndefined()
    expect(cloud.deviation).toBeUndefined()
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
