import { describe, expect, it } from 'vitest'

import { resolveMusicSegmentPlan } from './musicSegments'

const controls = {
  segments: { min: 1, max: 12, default: 1 },
  segment_seconds: { min: 6, max: 30, default: 6 },
}

describe('resolveMusicSegmentPlan', () => {
  it('returns null when the model has no segment controls', () => {
    expect(resolveMusicSegmentPlan(null, {})).toBeNull()
    expect(resolveMusicSegmentPlan(undefined, {})).toBeNull()
  })

  it('falls back to the catalog defaults when the user has not chosen', () => {
    expect(resolveMusicSegmentPlan(controls, {})).toEqual({
      segments: 1,
      segmentSeconds: 6,
      durationSeconds: 6,
    })
  })

  it('derives the song length from both knobs', () => {
    expect(
      resolveMusicSegmentPlan(controls, { yue_run_n_segments: 4, yue_segment_duration: 10 }),
    ).toEqual({ segments: 4, segmentSeconds: 10, durationSeconds: 40 })
  })

  it('clamps values outside the declared bounds', () => {
    expect(
      resolveMusicSegmentPlan(controls, { yue_run_n_segments: 99, yue_segment_duration: 2 }),
    ).toEqual({ segments: 12, segmentSeconds: 6, durationSeconds: 72 })
  })

  it('ignores malformed values instead of producing NaN', () => {
    expect(
      resolveMusicSegmentPlan(controls, {
        yue_run_n_segments: Number.NaN,
        yue_segment_duration: 'ten' as unknown as number,
      }),
    ).toEqual({ segments: 1, segmentSeconds: 6, durationSeconds: 6 })
  })

  it('tolerates a backend that sends only some bounds', () => {
    expect(resolveMusicSegmentPlan({ segments: { default: 3 } }, {})).toEqual({
      segments: 3,
      segmentSeconds: 6,
      durationSeconds: 18,
    })
  })
})
