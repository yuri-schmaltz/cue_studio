import type { GenerateParams, ModelOptions } from '../types'

/**
 * YuE-style music models have no native duration: the planner writes one
 * segment per lyric section and Stage 2 renders a fixed number of seconds
 * per segment, so the song length is segments x seconds per segment. The
 * backend declares the bounds in `modelOptions.music_segment_controls`; this
 * module is the single place that resolves them, so the sidebar control, the
 * song-writing hint and the submitted params can never disagree.
 */
export type MusicSegmentControls = NonNullable<ModelOptions['music_segment_controls']>

export interface MusicSegmentPlan {
  segments: number
  segmentSeconds: number
  /** Length the knobs actually produce, in seconds. */
  durationSeconds: number
}

const DEFAULT_SEGMENTS_MIN = 1
const DEFAULT_SEGMENTS_MAX = 12
const DEFAULT_SEGMENT_SECONDS_MIN = 6
const DEFAULT_SEGMENT_SECONDS_MAX = 30

function clampInt(value: unknown, min: number, max: number, fallback: number): number {
  const parsed = typeof value === 'number' ? value : Number(value)
  if (!Number.isFinite(parsed)) return fallback
  return Math.min(max, Math.max(min, Math.round(parsed)))
}

export function resolveMusicSegmentPlan(
  controls: MusicSegmentControls | null | undefined,
  params: Pick<GenerateParams, 'yue_run_n_segments' | 'yue_segment_duration'>,
): MusicSegmentPlan | null {
  if (!controls) return null

  const segmentsBounds = controls.segments ?? {}
  const secondsBounds = controls.segment_seconds ?? {}

  const segments = clampInt(
    params.yue_run_n_segments,
    segmentsBounds.min ?? DEFAULT_SEGMENTS_MIN,
    segmentsBounds.max ?? DEFAULT_SEGMENTS_MAX,
    segmentsBounds.default ?? DEFAULT_SEGMENTS_MIN,
  )
  const segmentSeconds = clampInt(
    params.yue_segment_duration,
    secondsBounds.min ?? DEFAULT_SEGMENT_SECONDS_MIN,
    secondsBounds.max ?? DEFAULT_SEGMENT_SECONDS_MAX,
    secondsBounds.default ?? DEFAULT_SEGMENT_SECONDS_MIN,
  )

  return { segments, segmentSeconds, durationSeconds: segments * segmentSeconds }
}
