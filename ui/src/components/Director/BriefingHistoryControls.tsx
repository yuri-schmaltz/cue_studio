import { useStore } from '../../stores/useStore'
import { canMoveBriefing } from '../../stores/directorBriefingHistory'

export function BriefingHistoryControls({ disabled = false }: { disabled?: boolean }) {
  const move = useStore(s => s.moveDirectorBriefing)
  const loading = useStore(s => s.directorDraftLoading || s.directorDraftLoadFailed)
  const productionActive = useStore(s => Boolean(s.pipelineId && s.pipelineStatus
    && s.pipelineStatus.phase !== 'completed'
    && !['completed', 'failed', 'cancelled'].includes(s.pipelineStatus.status)))
  const canUndo = useStore(s => canMoveBriefing(s, -1))
  const canRedo = useStore(s => canMoveBriefing(s, 1))
  const locked = disabled || loading || productionActive

  return <div role="group" aria-label="Briefing history" className="ml-auto flex gap-2">
    <button type="button" onClick={() => void move(-1)} disabled={locked || !canUndo} className="shell-secondary-button disabled:opacity-40">
      Undo briefing
    </button>
    <button type="button" onClick={() => void move(1)} disabled={locked || !canRedo} className="shell-secondary-button disabled:opacity-40">
      Redo briefing
    </button>
  </div>
}
