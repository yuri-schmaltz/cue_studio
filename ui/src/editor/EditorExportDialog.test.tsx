/**
 * The export dialog has to be usable from the keyboard: it opens with the
 * file name focused, Escape closes it, and the focus goes back to whatever
 * opened it. The browser suite covers this end to end; these tests keep the
 * same contract one `vitest` run away, without a backend.
 */

// @vitest-environment jsdom
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen } from '@testing-library/react'

import { EditorExportDialog } from './EditorExportDialog'
import { useEditorStore } from './useEditorStore'
import * as api from '../api/client'
import type { EditorProject } from '../types'

const project: EditorProject = {
  schema_version: 1,
  id: 'project-1',
  name: 'Night drive',
  workspace: 'demo-project',
  created_at: 1,
  updated_at: 2,
  canvas: { width: 1920, height: 1080, fps: 24, background: '#000000' },
  assets: {},
  tracks: [],
  markers: [],
  export: {
    quality: 'high',
    codec: 'h264',
    encoder: 'auto',
    include_audio: true,
    resolution: 'canvas',
    frame_rate: 'project',
    filename: 'night-drive',
    spatial_upsampling: '',
    film_grain_intensity: 0,
    film_grain_saturation: 0,
  },
  exports: [],
}

describe('EditorExportDialog focus contract', () => {
  const onClose = vi.fn()
  const setExportSettings = vi.fn()

  beforeEach(() => {
    onClose.mockClear()
    setExportSettings.mockClear()
    vi.spyOn(api, 'fetchEditorExportCapabilities').mockResolvedValue({
      encoders: {
        software: true,
        nvidia: false,
        intel: false,
        apple: false,
        amd: false,
        vaapi: false,
      },
    } as never)
    useEditorStore.setState({
      project,
      exportJobId: null,
      exportProgress: 0,
      setExportSettings,
      exportProject: vi.fn(),
    } as never)
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('opens with the file name focused', () => {
    render(<EditorExportDialog open onClose={onClose} />)

    expect(screen.getByLabelText('File name')).toHaveFocus()
  })

  it('closes on Escape and restores focus to the trigger', () => {
    const trigger = document.createElement('button')
    trigger.textContent = 'Export'
    document.body.appendChild(trigger)
    trigger.focus()

    const { unmount } = render(<EditorExportDialog open onClose={onClose} />)
    expect(screen.getByLabelText('File name')).toHaveFocus()

    // Browsers fire `cancel` on the dialog when Escape is pressed.
    fireEvent(screen.getByRole('dialog'), new Event('cancel', { cancelable: true }))
    expect(onClose).toHaveBeenCalledTimes(1)

    unmount()
    expect(trigger).toHaveFocus()
    trigger.remove()
  })

  it('edits the file name through the labelled input', () => {
    render(<EditorExportDialog open onClose={onClose} />)

    const input = screen.getByLabelText('File name') as HTMLInputElement
    expect(input.value).toBe('night-drive')
    fireEvent.change(input, { target: { value: 'night drive v2' } })
    expect(setExportSettings).toHaveBeenCalledWith({ filename: 'night drive v2' })
  })
})
