// @vitest-environment jsdom
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { DirectorErrorBanner } from './DirectorErrorBanner'
import { useStore } from '../../stores/useStore'
import type { PipelineStatus } from '../../api/client'

beforeEach(() => {
  useStore.setState({
    clearDirectorError: vi.fn(),
    resumePipeline: vi.fn().mockResolvedValue(undefined),
    updateSystemConfig: vi.fn().mockResolvedValue(undefined),
  })
})

describe('DirectorErrorBanner diagnostics', () => {
  it('distinguishes CUDA OOM from Host RAM OOM and wires recovery actions', async () => {
    const resumePipeline = vi.fn().mockResolvedValue(undefined)
    const updateSystemConfig = vi.fn().mockResolvedValue(undefined)
    useStore.setState({ resumePipeline, updateSystemConfig })

    const cudaStatus = {
      id: 'pipe-cuda',
      status: 'failed',
      phase: 'generating_video',
      progress: { current: 1, total: 2 },
      clip_plans: [],
      clip_images: [],
      output_files: [],
      error: 'CUDA out of memory',
      oom_info: {
        is_oom: true,
        current_coefficient: 0.8,
        suggested_coefficient: 0.7,
        message: 'CUDA out of memory',
      },
      error_info: {
        category: 'cuda_oom',
        cause: 'GPU ran out of VRAM during video generation',
        phase: 'generating_video',
        clip_index: 1,
        job_id: 'job-gpu-1',
        pipeline_id: 'pipe-cuda',
        recoverable: true,
        suggested_action: 'Lower VRAM headroom to 0.70 and resume.',
        technical_details: 'RuntimeError: CUDA out of memory',
      },
      pause_reason: null,
      llm_streaming: false,
    } as unknown as PipelineStatus

    const { rerender } = render(
      <DirectorErrorBanner error="CUDA out of memory" pipelineStatus={cudaStatus} />,
    )

    expect(screen.getByText('GPU VRAM OOM')).toBeInTheDocument()
    expect(screen.getByText('Clip 2')).toBeInTheDocument()
    expect(screen.getByText('Job job-gpu-1')).toBeInTheDocument()
    const lowerBtn = screen.getByRole('button', { name: /Lower VRAM \(0\.70\) & Resume/i })
    fireEvent.click(lowerBtn)
    await waitFor(() => expect(updateSystemConfig).toHaveBeenCalledWith({ vram_safety_coefficient: 0.7 }))
    expect(resumePipeline).toHaveBeenCalledWith('pipe-cuda')

    const ramStatus = {
      ...cudaStatus,
      id: 'pipe-ram',
      oom_info: null,
      error_info: {
        category: 'ram_oom',
        cause: 'System host RAM exhausted',
        phase: 'generating_video',
        clip_index: 0,
        job_id: 'job-ram-1',
        pipeline_id: 'pipe-ram',
        recoverable: true,
        suggested_action: 'Reduce Reserved RAM allocation and resume.',
        technical_details: 'MemoryError: host RAM',
      },
    } as unknown as PipelineStatus

    rerender(<DirectorErrorBanner error="Host RAM exhausted" pipelineStatus={ramStatus} />)
    expect(screen.getByText('Host RAM OOM')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Lower VRAM/i })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Resume production/i })).toBeInTheDocument()
  })
})
