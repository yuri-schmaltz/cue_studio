import { useId, useState, useEffect, useRef } from 'react'
import { Clock, Music, Sparkles, ChevronDown, ChevronUp, Loader2, Play, Pause, Volume2, ListPlus, Settings, AlertTriangle } from 'lucide-react'
import { useStore } from '../../stores/useStore'
import { getFileUrl } from '../../api/client'
import { formatTimecode, parseTimecode } from '../../lib/durationPlanning'

const DIRECTOR_MUSIC_MODEL_ORDER = [
  'ace_step_v1_5_xl_sft_lm_4b',
  'minimax_music3',
  'yue',
]


const STYLE_PRESETS = [
  'Dark Synthwave, Cyberpunk',
  'Lo-Fi Beats, Relaxing',
  'Epic Orchestral, Cinematic',
  'Acoustic Indie Rock',
  'Trap & Hip-Hop, Deep Bass',
  'Ambient Dream Pop',
]

export function DirectorSongSetup({ hideSongLength = false }: { hideSongLength?: boolean }) {
  const inputRef = useRef<HTMLInputElement>(null)
  const uid = useId()
  const models = useStore(s => s.models)
  const enabledModels = useStore(s => s.enabledModels)
  const nsfwMode = useStore(s => s.servicesConfig?.nsfw_mode ?? false)
  const musicModel = useStore(s => s.directorMusicModel)
  const setMusicModel = useStore(s => s.setDirectorMusicModel)
  const instrumental = useStore(s => s.directorSongInstrumental)
  const setInstrumental = useStore(s => s.setDirectorSongInstrumental)
  const duration = useStore(s => s.directorSongDuration)
  const setDuration = useStore(s => s.setDirectorSongDuration)

  const songDescription = useStore(s => s.directorSongDescription)
  const setSongDescription = useStore(s => s.setDirectorSongDescription)
  const songStyle = useStore(s => s.directorSongStyle)
  const setSongStyle = useStore(s => s.setDirectorSongStyle)
  const songLyrics = useStore(s => s.directorSongLyrics)
  const setSongLyrics = useStore(s => s.setDirectorSongLyrics)

  const generateTrack = useStore(s => s.directorGenerateTrack)
  const loading = useStore(s => s.directorLoading || s.directorTrackGenerating)
  const loadingMessage = useStore(s => s.directorLoadingMessage)
  const activityLabel = useStore(s => s.directorActivityLabel)
  const setSettingsOpen = useStore(s => s.setSettingsOpen)
  const setAppSection = useStore(s => s.setAppSection)
  const audioPath = useStore(s => s.directorAudioPath)
  const audioFile = useStore(s => s.directorAudioFile)

  const [isPlaying, setIsPlaying] = useState(false)
  const [audioCurrentTime, setAudioCurrentTime] = useState(0)
  const [audioTotalDuration, setAudioTotalDuration] = useState(0)
  const audioPlayerRef = useRef<HTMLAudioElement | null>(null)

  const audioSrc = audioFile
    ? URL.createObjectURL(audioFile)
    : audioPath
      ? getFileUrl(audioPath.replace(/\\/g, '/').split('/').pop() || '')
      : null

  useEffect(() => {
    return () => {
      if (audioPlayerRef.current) {
        audioPlayerRef.current.pause()
        audioPlayerRef.current = null
      }
    }
  }, [])

  const togglePlayback = () => {
    if (!audioSrc) return
    if (!audioPlayerRef.current) {
      const audio = new Audio(audioSrc)
      audioPlayerRef.current = audio
      audio.addEventListener('timeupdate', () => {
        setAudioCurrentTime(audio.currentTime)
      })
      audio.addEventListener('loadedmetadata', () => {
        setAudioTotalDuration(audio.duration)
      })
      audio.addEventListener('ended', () => {
        setIsPlaying(false)
        setAudioCurrentTime(0)
      })
    }

    if (isPlaying) {
      audioPlayerRef.current.pause()
      setIsPlaying(false)
    } else {
      audioPlayerRef.current.play().then(() => {
        setIsPlaying(true)
      }).catch(err => {
        console.warn('Playback error:', err)
        setIsPlaying(false)
      })
    }
  }

  const [showLyrics, setShowLyrics] = useState(false)
  const [customText, setCustomText] = useState<string | null>(null)

  const musicModels = DIRECTOR_MUSIC_MODEL_ORDER
    .map(modelType => models.find(model => model.model_type === modelType))
    .filter(model => model != null)
    .filter(model => enabledModels.has(model.model_type))
    .filter(model => !model.nsfw_only || nsfwMode)

  const effectiveModel = musicModels.some(model => model.model_type === musicModel)
    ? musicModel
    : (musicModels[0]?.model_type || '')
  const selectedModel = musicModels.find(model => model.model_type === effectiveModel)
  const isMusic3 = selectedModel?.architecture === 'minimax_music3'
  const maximumDuration = isMusic3 ? 300 : 360

  const [durationWarning, setDurationWarning] = useState<string | null>(null)

  useEffect(() => {
    if (!durationWarning) return
    const timer = setTimeout(() => setDurationWarning(null), 5000)
    return () => clearTimeout(timer)
  }, [durationWarning])

  useEffect(() => {
    if (effectiveModel && effectiveModel !== musicModel) {
      setMusicModel(effectiveModel)
    }
  }, [effectiveModel, musicModel, setMusicModel])

  useEffect(() => {
    const bounded = Math.min(maximumDuration, Math.max(5, duration))
    if (bounded !== duration) setDuration(bounded)
  }, [duration, maximumDuration, setDuration])

  const handleCommitCustom = () => {
    const text = (customText ?? formatTimecode(duration).slice(3)).trim()
    const parsed = parseTimecode(text)
    if (parsed != null) {
      const rounded = Math.round(parsed)
      if (rounded > maximumDuration) {
        const maxStr = formatTimecode(maximumDuration).slice(3)
        const modelLabel = selectedModel?.name || effectiveModel
        setDurationWarning(`The maximum length for ${modelLabel} is ${maxStr} (${Math.floor(maximumDuration / 60)} min). The duration was clamped to the supported limit.`)
      } else if (rounded < 5) {
        setDurationWarning('The minimum allowed duration is 5 seconds.')
      }
      const bounded = Math.min(maximumDuration, Math.max(5, rounded))
      setDuration(bounded)
      setCustomText(formatTimecode(bounded).slice(3))
    } else {
      setCustomText(formatTimecode(duration).slice(3))
    }
  }

  const canGenerate = (songDescription.trim() || songStyle.trim() || (!instrumental && songLyrics.trim())) && !loading

  return (
    // O card termina dentro do bubble, com o respiro do próprio bubble.
    // com o fundo do card interno da coluna central do Director.
    <section
      className="flex-1 min-h-0 bg-bg-tertiary rounded-lg p-3.5 border border-border flex flex-col space-y-3 shadow-sm transition-all overflow-hidden"
      aria-label="Song generation settings"
    >
      {/* 1. Header & Modelo */}
      <div className="space-y-1.5 shrink-0">
        <label
          htmlFor="music-model-select"
          className="flex items-center gap-1.5 text-xs text-text-muted uppercase tracking-wider font-semibold"
        >
          <Music size={13} className="text-violet-400" />
          <span>Modelo & Formato</span>
        </label>

        {musicModels.length > 0 ? (
          <div className="flex items-center gap-2">
            <select
              id="music-model-select"
              value={effectiveModel}
              onChange={e => setMusicModel(e.target.value)}
              className="flex-1 min-w-0 bg-bg-secondary border border-border rounded-lg px-2.5 py-1.5 text-xs text-text-primary focus:outline-none focus:border-violet-500 transition-colors"
            >
              {musicModels.map(model => (
                <option key={model.model_type} value={model.model_type}>
                  {model.name}
                </option>
              ))}
            </select>

            {!hideSongLength && (
              <div className="flex items-center gap-1 shrink-0 bg-bg-secondary border border-border rounded-lg px-2 py-1">
                <Clock size={12} className="text-text-muted" />
                <input
                  ref={inputRef}
                  type="text"
                  aria-label="Custom song length"
                  title="Custom song length (mm:ss)"
                  value={customText !== null ? customText : formatTimecode(duration).slice(3)}
                  onChange={e => setCustomText(e.target.value)}
                  onFocus={() => {
                    if (customText === null) {
                      setCustomText(formatTimecode(duration).slice(3))
                    }
                    requestAnimationFrame(() => inputRef.current?.select())
                  }}
                  onBlur={handleCommitCustom}
                  onKeyDown={e => {
                    if (e.key === 'Enter') handleCommitCustom()
                    if (e.key === 'Escape') setCustomText(null)
                  }}
                  placeholder="02:00"
                  className="w-12 bg-transparent text-xs text-text-primary font-mono text-center focus:outline-none"
                />
              </div>
            )}

            <label
              className={`flex items-center gap-1.5 shrink-0 px-2.5 py-1.5 rounded-lg border text-xs font-medium cursor-pointer transition-colors select-none ${
                instrumental
                  ? 'bg-violet-500/15 border-violet-500/50 text-violet-300'
                  : 'bg-bg-secondary border-border text-text-muted hover:text-text-primary'
              }`}
              title="Alternar entre faixa apenas instrumental ou com vocais"
            >
              <input
                type="checkbox"
                checked={instrumental}
                onChange={e => setInstrumental(e.target.checked)}
                className="accent-violet-500 rounded cursor-pointer w-3.5 h-3.5"
              />
              <span className="whitespace-nowrap">Instrumental</span>
            </label>
          </div>
        ) : (
          <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-2.5 text-xs text-amber-300 flex items-center justify-between gap-2">
            <span>ACE-Step / MiniMax models are not enabled</span>
            <button
              type="button"
              onClick={() => {
                setAppSection('configurations')
                setSettingsOpen(true)
              }}
              className="flex items-center gap-1 px-2 py-1 bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 rounded text-2xs font-medium transition-colors"
            >
              <Settings size={11} />
              Configurar
            </button>
          </div>
        )}

        {durationWarning && (
          <div className="flex items-start gap-2 p-2 rounded-lg bg-amber-500/15 border border-amber-500/40 text-amber-300 text-2xs animate-in fade-in duration-200">
            <AlertTriangle size={13} className="shrink-0 mt-0.5 text-amber-400" />
            <span className="flex-1 leading-tight">{durationWarning}</span>
            <button
              type="button"
              onClick={() => setDurationWarning(null)}
              className="text-amber-400 hover:text-amber-200 shrink-0 font-bold px-1"
            >
              ✕
            </button>
          </div>
        )}
      </div>


      {/* 2. Gênero / Estilo musical */}
      <div className="space-y-1.5 shrink-0">
        <label htmlFor={`${uid}-song-style`} className="text-xs text-text-muted uppercase tracking-wider font-semibold flex items-center gap-1">
          <Sparkles size={12} className="text-violet-400" />
          <span>Genre &amp; Musical Style</span>
        </label>
        <input
          id={`${uid}-song-style`}
          type="text"
          value={songStyle}
          onChange={e => setSongStyle(e.target.value)}
          placeholder="ex: Dark Synthwave, retro 80s, heavy drums, 120 bpm"
          className="w-full bg-bg-secondary border border-border rounded-lg px-2.5 py-1.5 text-xs text-text-primary placeholder:text-text-muted focus:outline-none focus:border-violet-500 transition-colors"
        />
        {/* Sugestões rápidas de estilo */}
        <div className="flex flex-wrap gap-1 pt-0.5">
          {STYLE_PRESETS.map(preset => (
            <button
              key={preset}
              type="button"
              onClick={() => setSongStyle(preset)}
              className="text-2xs px-2 py-0.5 rounded bg-bg-secondary hover:bg-bg-hover text-text-muted hover:text-text-secondary border border-border/60 transition-colors"
            >
              {preset}
            </button>
          ))}
        </div>
      </div>

      {/* 3. Tema & Descrição Criativa da Trilha */}
      <div className={`space-y-1.5 min-h-0 flex flex-col ${showLyrics && !instrumental ? 'flex-[1]' : 'flex-1'}`}>
        <label htmlFor={`${uid}-song-description`} className="text-xs text-text-muted uppercase tracking-wider font-semibold shrink-0">
          Tema &amp; Atmosfera da Faixa
        </label>
        <textarea
          id={`${uid}-song-description`}
          value={songDescription}
          onChange={e => setSongDescription(e.target.value)}
          placeholder="Describe the mood of the track, the instruments in the foreground, the rhythm and how the sound evolves through the video…"
          className="w-full flex-1 min-h-[70px] bg-bg-secondary border border-border rounded-lg p-2.5 text-xs text-text-primary placeholder:text-text-muted resize-none focus:outline-none focus:border-violet-500 transition-colors"
        />
      </div>

      {/* 4. Letra Personalizada (Opcional) */}
      {!instrumental && (
        <div className={`border-t border-border/50 pt-2 space-y-1.5 min-h-0 flex flex-col ${showLyrics ? 'flex-[1.2]' : 'shrink-0'}`}>
          <button
            type="button"
            onClick={() => setShowLyrics(!showLyrics)}
            className="flex items-center justify-between w-full text-xs text-text-secondary hover:text-text-primary transition-colors py-1 shrink-0"
          >
            <span className="font-medium flex items-center gap-1">
              {showLyrics ? <ChevronUp size={13} /> : <ChevronDown size={13} />}
              <span>Letra / Vocais Personalizados {songLyrics.trim() && '(preenchido)'}</span>
            </span>
            <span className="text-2xs text-text-muted">Opcional</span>
          </button>
          {showLyrics && (
            <textarea
              value={songLyrics}
              onChange={e => setSongLyrics(e.target.value)}
              placeholder="Paste the lyrics or the lyrical structure [Verse], [Chorus]…"
              className="w-full flex-1 min-h-[90px] bg-bg-secondary border border-border rounded-lg p-2.5 text-xs text-text-primary font-mono placeholder:text-text-muted resize-none focus:outline-none focus:border-violet-500 transition-colors"
            />
          )}
        </div>
      )}

      {/* 5. Ações de Início & Fila */}
      <div className="pt-2 border-t border-border/50 space-y-2 shrink-0">
        {/* Tocador da música atual / gerada */}
        {audioSrc && !loading && (
          <div className="flex items-center gap-2.5 px-3 py-2 rounded-lg bg-violet-950/30 border border-violet-500/40">
            <button
              type="button"
              onClick={togglePlayback}
              className="flex items-center justify-center w-7 h-7 rounded-full bg-violet-600 hover:bg-violet-500 text-white shrink-0 shadow transition-colors"
              title={isPlaying ? 'Pause playback' : 'Listen to the track'}
            >
              {isPlaying ? <Pause size={13} className="fill-current" /> : <Play size={13} className="fill-current ml-0.5" />}
            </button>
            <div className="flex-1 min-w-0">
              <div className="flex items-center justify-between text-2xs text-violet-300 font-medium mb-1">
                <span className="truncate flex items-center gap-1.5">
                  <Volume2 size={12} className="text-violet-400 shrink-0" />
                  <span>Generated Track ({audioFile?.name || audioPath?.replace(/\\/g, '/').split('/').pop() || 'audio'})</span>
                </span>
                <span className="font-mono text-text-muted shrink-0 ml-1">
                  {formatTimecode(Math.round(audioCurrentTime)).slice(3)} / {formatTimecode(Math.round(audioTotalDuration || duration)).slice(3)}
                </span>
              </div>
              <div
                className="w-full h-1.5 bg-bg-secondary rounded-full overflow-hidden cursor-pointer relative"
                onClick={e => {
                  if (!audioPlayerRef.current || !audioTotalDuration) return
                  const rect = e.currentTarget.getBoundingClientRect()
                  const pct = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
                  audioPlayerRef.current.currentTime = pct * audioTotalDuration
                  setAudioCurrentTime(pct * audioTotalDuration)
                }}
              >
                <div
                  className="h-full bg-violet-500 rounded-full transition-all duration-100"
                  style={{
                    width: `${audioTotalDuration > 0 ? (audioCurrentTime / audioTotalDuration) * 100 : 0}%`,
                  }}
                />
              </div>
            </div>
          </div>
        )}

        <div className="grid grid-cols-2 gap-2">
          <button
            type="button"
            onClick={() => void generateTrack('now')}
            disabled={!canGenerate}
            className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-violet-600 hover:bg-violet-500 text-white font-medium text-xs shadow transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            title="Compose the track with AI and start scene planning immediately"
          >
            {loading ? (
              <Loader2 size={14} className="animate-spin text-white" />
            ) : (
              <Play size={14} className="fill-current" />
            )}
            <span>{loading ? 'Generating…' : audioSrc ? 'Regenerate Track' : 'Generate Track'}</span>
          </button>

          <button
            type="button"
            onClick={() => void generateTrack('queue')}
            disabled={!canGenerate}
            className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-bg-secondary hover:bg-bg-hover text-text-primary border border-border font-medium text-xs transition-colors disabled:opacity-40 disabled:cursor-not-allowed"
            title="Compose the track and save the project to the queue"
          >
            <ListPlus size={14} className="text-violet-400" />
            <span>Add to Queue</span>
          </button>
        </div>

        {/* Feedback de execução ao vivo */}
        {loading && (
          <div className="rounded-lg bg-violet-950/40 border border-violet-500/30 p-2 text-2xs text-violet-300 flex items-center gap-2 animate-pulse">
            <Loader2 size={12} className="animate-spin shrink-0 text-violet-400" />
            <span className="truncate">{loadingMessage || activityLabel || 'Synthesising audio with AI…'}</span>
          </div>
        )}
      </div>
    </section>
  )
}

