/**
 * YuE has no native duration: the song length is the number of segments
 * times the seconds per segment. These tests cover the two knobs the Studio
 * offers instead of a duration slider the pipeline would ignore.
 */

// @vitest-environment jsdom
import { describe, expect, it, beforeEach, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import { MusicControls } from './MusicControls'
import { useStore } from '../../stores/useStore'

const segmentControls = {
  segments: { min: 1, max: 12, default: 1 },
  segment_seconds: { min: 6, max: 30, default: 6 },
}

function setMusicState(overrides: Record<string, unknown> = {}) {
  useStore.setState({
    musicDescription: '',
    musicInstrumental: false,
    params: { model_type: 'yue', prompt: '', alt_prompt: '' },
    modelOptions: { music_segment_controls: segmentControls },
    durationSeconds: 5,
    ...overrides,
  } as never)
}

describe('MusicControls segment knobs', () => {
  const setParam = vi.fn()

  beforeEach(() => {
    setParam.mockClear()
    useStore.setState({ setParam } as never)
    setMusicState()
  })

  it('renders both knobs and the length they produce', () => {
    render(<MusicControls />)

    expect(screen.getByLabelText('Segments')).toHaveValue(1)
    expect(screen.getByLabelText('Seconds per segment')).toHaveValue(6)
    expect(screen.getByText('6s')).toBeInTheDocument()
  })

  it('shows the derived length for the chosen knobs', () => {
    setMusicState({
      params: { model_type: 'yue', prompt: '', alt_prompt: '', yue_run_n_segments: 4, yue_segment_duration: 10 },
    })
    render(<MusicControls />)

    expect(screen.getByText('40s')).toBeInTheDocument()
  })

  it('writes the clamped value back to the params', async () => {
    const user = userEvent.setup()
    render(<MusicControls />)

    const segments = screen.getByLabelText('Segments')
    await user.clear(segments)
    await user.type(segments, '99')

    expect(setParam).toHaveBeenCalledWith('yue_run_n_segments', 12)
  })

  it('stays hidden for models that declare no segment controls', () => {
    setMusicState({ modelOptions: { music_segment_controls: null } })
    render(<MusicControls />)

    expect(screen.queryByLabelText('Segments')).not.toBeInTheDocument()
    expect(screen.queryByLabelText('Seconds per segment')).not.toBeInTheDocument()
  })
})
