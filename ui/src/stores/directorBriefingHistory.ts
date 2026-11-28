export interface DirectorBriefing {
  directorSceneDescription: string
  directorTechnicalPrompt: string
  directorSongDescription: string
}

export interface DirectorBriefingHistory {
  entries: DirectorBriefing[]
  index: number
}

const emptyBriefing: DirectorBriefing = {
  directorSceneDescription: '',
  directorTechnicalPrompt: '',
  directorSongDescription: '',
}

const historyLimit = 10

export function readBriefing(source: Partial<DirectorBriefing>): DirectorBriefing {
  return {
    directorSceneDescription: source.directorSceneDescription ?? '',
    directorTechnicalPrompt: source.directorTechnicalPrompt ?? '',
    directorSongDescription: source.directorSongDescription ?? '',
  }
}

function sameBriefing(left: DirectorBriefing, right: DirectorBriefing): boolean {
  return left.directorSceneDescription === right.directorSceneDescription
    && left.directorTechnicalPrompt === right.directorTechnicalPrompt
    && left.directorSongDescription === right.directorSongDescription
}

export function initialBriefingHistory(current: DirectorBriefing = emptyBriefing): DirectorBriefingHistory {
  return { entries: [current], index: 0 }
}

export function recordBriefing(history: DirectorBriefingHistory, current: DirectorBriefing): DirectorBriefingHistory {
  if (sameBriefing(history.entries[history.index], current)) return history
  const entries = [...history.entries.slice(0, history.index + 1), current].slice(-historyLimit)
  return { entries, index: entries.length - 1 }
}

export function loadBriefingHistory(value: unknown, current: DirectorBriefing): DirectorBriefingHistory {
  if (value && typeof value === 'object' && 'entries' in value && 'index' in value) {
    const { entries, index } = value
    if (Array.isArray(entries) && entries.length <= historyLimit && typeof index === 'number'
      && Number.isInteger(index) && index >= 0 && index < entries.length
      && entries.every(entry => entry && typeof entry.directorSceneDescription === 'string'
        && typeof entry.directorTechnicalPrompt === 'string' && typeof entry.directorSongDescription === 'string')
      && sameBriefing(entries[index], current)) {
      return { entries: entries.map(readBriefing), index }
    }
  }
  return initialBriefingHistory(current)
}

export function canMoveBriefing(
  state: DirectorBriefing & { directorBriefingHistory: DirectorBriefingHistory },
  direction: -1 | 1,
): boolean {
  const { entries, index } = state.directorBriefingHistory
  const changed = !sameBriefing(entries[index], readBriefing(state))
  return direction === -1 ? index > 0 || changed : !changed && index + 1 < entries.length
}
