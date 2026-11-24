import { describe, expect, it } from 'vitest'
import { demoProjects } from '../features/projects/projects'
import { getDemoAnalysis } from '../features/analysis/analysis'

describe('demo analysis', () => {
  it('is deterministic per project and matches the advertised deviation thresholds', () => {
    const project = demoProjects[0]
    const analysis = getDemoAnalysis(project)

    expect(getDemoAnalysis(project)).toEqual(analysis)
    expect(analysis.maxDeviationMm).toBe(project.maxDeviationMm)
    expect(analysis.anomalies.every((item) => item.distanceMm >= 15)).toBe(true)
    expect(analysis.anomalies.filter((item) => item.severity === 'Critical').every((item) => item.distanceMm >= 40)).toBe(true)
    expect(analysis.anomalies.filter((item) => item.severity === 'Major').every((item) => item.distanceMm >= 25 && item.distanceMm < 40)).toBe(true)
    expect(analysis.distribution.reduce((total, bucket) => total + bucket.count, 0)).toBe(analysis.anomalies.length)
  })
})
