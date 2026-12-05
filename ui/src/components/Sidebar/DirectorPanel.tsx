/* eslint-disable react-refresh/only-export-components */
import { DirectorTimelineIconButton } from './DirectorTimelineEditor'
import { useId, useState, useCallback, useRef, useMemo, useEffect } from 'react'
import { Upload, Loader2, Music, Zap, RotateCcw, X, ChevronRight, ImageIcon, Play } from 'lucide-react'
import { useStore } from '../../stores/useStore'
import { speakerImageSrc } from '../../lib/speakerImage'
import { DirectorActivityBadge } from './DirectorActivityBar'
import { DirectorErrorBanner } from './DirectorErrorBanner'
const AUDIO_ACCEPT = '.wav,.mp3,.flac,.ogg,.m4a'
const IMAGE_ACCEPT = '.png,.jpg,.jpeg,.webp,.bmp'

function formatTime(s: number): string {
  const m = Math.floor(s / 60)
  const sec = Math.floor(s % 60)
  return `${m}:${sec.toString().padStart(2, '0')}`
}

const sectionColors: Record<string, string> = {
  intro: 'bg-blue-500/20 text-chip-blue',
  verse: 'bg-green-500/20 text-chip-green',
  chorus: 'bg-purple-500/20 text-chip-purple',
  bridge: 'bg-yellow-500/20 text-chip-yellow',
  outro: 'bg-gray-500/20 text-chip-gray',
  instrumental: 'bg-cyan-500/20 text-chip-cyan',
}

const sectionBarColors: Record<string, string> = {
  intro: 'bg-blue-500',
  verse: 'bg-green-500',
  chorus: 'bg-purple-500',
  bridge: 'bg-yellow-500',
  outro: 'bg-gray-500',
  instrumental: 'bg-cyan-500',
}

function SectionBadge({ label }: { label: string }) {
  return (
    <span className={`text-2xs px-1.5 py-0.5 rounded-full ${sectionColors[label] || 'bg-bg-hover text-text-muted'}`}>
      {label}
    </span>
  )
}

function EnergyDot({ energy }: { energy: number }) {
  const color = energy > 0.6 ? 'bg-chip-red' : energy < 0.3 ? 'bg-chip-blue' : 'bg-chip-yellow'
  return <span className={`inline-block w-2 h-2 rounded-full ${color}`} title={`Energy: ${(energy * 100).toFixed(0)}%`} />
}

export const SPEAKER_CATEGORIES: Record<string, { label: string; color: string }> = {
  vocals_male: { label: 'Vocal Masculino', color: 'bg-green-500/20 text-chip-green border-green-400/30' },
  vocals_female: { label: 'Vocal Feminino', color: 'bg-pink-500/20 text-chip-pink border-pink-400/30' },
  choir: { label: 'Coro / Coral', color: 'bg-purple-500/20 text-chip-purple border-purple-400/30' },
  rapping: { label: 'Rap / Flow', color: 'bg-orange-500/20 text-chip-orange border-orange-400/30' },
  duet: { label: 'Dueto', color: 'bg-cyan-500/20 text-chip-cyan border-cyan-400/30' },
  other: { label: 'Outros / Instrumental', color: 'bg-gray-500/20 text-chip-gray border-gray-400/30' },
}

export function getAutoCategory(text?: string, role?: string): string {
  if (role) {
    if (role === 'rapping') return 'rapping'
    if (role === 'singing') return 'vocals_female'
    if (role === 'speaking') return 'vocals_male'
  }
  if (!text) return 'other'
  const lower = text.toLowerCase()
  if (/duet|dueto|dúo/i.test(lower)) return 'duet'
  if (/chorus|coral|corais|grupo/i.test(lower)) return 'choir'
  if (/(?<![_])rapping(?:ing)?/i.test(lower) || /\bdiss|flow|rap/i.test(lower)) return 'rapping'
  if (/female|woman|mulher|girl|ela|ella/i.test(lower)) return 'vocals_female'
  if (/male|man|homem|boy|ele|el/i.test(lower)) return 'vocals_male'
  return 'other'
}

function ClipImageThumbnail({ file, clipIndex, sizeClass = "aspect-square rounded-lg border border-border" }: { file: File; clipIndex: number; sizeClass?: string }) {
  const [url, setUrl] = useState<string | null>(null)

  useEffect(() => {
    const objectUrl = URL.createObjectURL(file)
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setUrl(objectUrl)
    return () => {
      URL.revokeObjectURL(objectUrl)
    }
  }, [file])

  if (!url) return null

  return (
    <img
      src={url}
      alt={`Clip ${clipIndex + 1}`}
      className={`w-full object-cover ${sizeClass}`}
    />
  )
}

export function DirectorPanel() {
  const uid = useId()
  const step = useStore(s => s.directorStep)
  const loading = useStore(s => s.directorLoading)
  // See DirectorChat.tsx for full rationale — sub-status set by the
  // polling loop in director*UploadAndAnalyze.
  const loadingMessage = useStore(s => s.directorLoadingMessage)
  const error = useStore(s => s.directorError)
  const analysis = useStore(s => s.directorAnalysis)
  const plannedClips = useStore(s => s.directorPlannedClips)
  const energyBias = useStore(s => s.directorEnergyBias)
  const clipPlans = useStore(s => s.directorClipPlans)
  const sceneDescription = useStore(s => s.directorSceneDescription)
  const audioFile = useStore(s => s.directorAudioFile)
  const referenceImage = useStore(s => s.directorReferenceImage)
  const clipImages = useStore(s => s.directorClipImages)
  const imageGenProgress = useStore(s => s.directorImageGenProgress)
  const uploadAndAnalyze = useStore(s => s.directorUploadAndAnalyze)
  const setEnergyBias = useStore(s => s.directorSetEnergyBias)
  const confirmStructure = useStore(s => s.directorConfirmStructure)
  const setSceneDescription = useStore(s => s.directorSetSceneDescription)
  const setReferenceImage = useStore(s => s.directorSetReferenceImage)
  const planPrompts = useStore(s => s.directorPlanPrompts)
  const planVideoPrompts = useStore(s => s.directorPlanVideoPrompts)
  const generateStartImages = useStore(s => s.directorGenerateStartImages)
  const applyToClips = useStore(s => s.directorApplyToClips)
  const directorGenerate = useStore(s => s.directorGenerate)
  const editClipPlan = useStore(s => s.directorEditClipPlan)
  const reset = useStore(s => s.directorReset)
  const speakers = useStore(s => s.directorSpeakers)
  const speakerMappings = useStore(s => s.directorSpeakerMappings)
  const setSpeakerMapping = useStore(s => s.directorSetSpeakerMapping)
  const setSpeakerImage = useStore(s => s.directorSetSpeakerImage)
  const insertSpeakerMention = useStore(s => s.directorInsertSpeakerMention)
  const autoMode = useStore(s => s.directorAutoMode)
  const setAutoMode = useStore(s => s.setDirectorAutoMode)

  const [refImagePreview, setRefImagePreview] = useState<string | null>(null)

  useEffect(() => {
    if (!referenceImage) {
      setRefImagePreview(null)
      return
    }
    const url = URL.createObjectURL(referenceImage)
    setRefImagePreview(url)
    return () => {
      URL.revokeObjectURL(url)
    }
  }, [referenceImage])

  // Sample lyrics per speaker for identification
  const speakerSamples = useMemo(() => {
    const samples: Record<string, string[]> = {}
    if (analysis?.lyrics) {
      for (const seg of analysis.lyrics) {
        if (seg.speaker && !samples[seg.speaker]) {
          samples[seg.speaker] = []
        }
        if (seg.speaker && samples[seg.speaker].length < 2) {
          samples[seg.speaker].push(seg.text)
        }
      }
    }
    return samples
  }, [analysis])

  const [dragOver, setDragOver] = useState(false)
  const [localBias, setLocalBias] = useState<number | null>(null)
  const [showAnalysisDetails, setShowAnalysisDetails] = useState(false)
  const sliderRef = useRef<number | null>(null)

  const handleFile = useCallback((file: File) => {
    if (!file.type.startsWith('audio/') && !AUDIO_ACCEPT.split(',').some(ext => file.name.toLowerCase().endsWith(ext))) {
      return
    }
    uploadAndAnalyze(file)
  }, [uploadAndAnalyze])

  const handleDrop = useCallback((e: React.DragEvent) => {
    e.preventDefault()
    setDragOver(false)
    const file = e.dataTransfer.files[0]
    if (file) handleFile(file)
  }, [handleFile])

  // Compute total duration and total beat count from planned clips
  const totalClipDuration = useMemo(
    () => plannedClips.length > 0 ? plannedClips[plannedClips.length - 1].end : 0,
    [plannedClips]
  )

  const totalBeats = useMemo(
    () => plannedClips.reduce((s, c) => s + c.beat_count, 0),
    [plannedClips]
  )

  // Beat count distribution summary
  const beatDistribution = useMemo(() => {
    const counts: Record<number, number> = {}
    for (const c of plannedClips) {
      counts[c.beat_count] = (counts[c.beat_count] || 0) + 1
    }
    return Object.entries(counts)
      .sort(([a], [b]) => Number(a) - Number(b))
      .map(([beats, count]) => `${count}x${beats}-beat`)
      .join(', ')
  }, [plannedClips])

  // Section clip counts memoized
  const sectionCounts = useMemo(() => {
    const counts: Record<string, number> = {}
    for (const c of plannedClips) {
      counts[c.section_label] = (counts[c.section_label] || 0) + 1
    }
    return counts
  }, [plannedClips])

  return (
    <div className="bg-bg-tertiary/50 border border-accent-blue/30 rounded-lg p-3 space-y-3">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5">
          <Music size={14} className="text-accent-blue" />
          <span className="text-xs font-medium text-text-primary">Director</span>
          {analysis && (
            <span className="text-2xs text-text-muted">
              {analysis.bpm.toFixed(0)} BPM
            </span>
          )}
        </div>
        {step !== 'upload' && (
          <button
            onClick={reset}
            className="text-2xs text-text-muted hover:text-text-primary flex items-center gap-0.5 transition-colors"
            title="Start over"
          >
            <RotateCcw size={10} /> Start Over
          </button>
        )}
      </div>

      {/* Error — rich banner. See DirectorErrorBanner for the full list
          of supported error kinds (OOM, VRAM, network, LoRA, …) and
          the per-kind remediation steps it renders. */}
      {error && (
        <DirectorErrorBanner
          error={error}
          pipelineStatus={useStore.getState().pipelineStatus}
        />
      )}

      {/* Step 1: Upload */}
      {(step === 'upload' || step === 'analyze') && (
        <div className="flex flex-col gap-2">
          <div
            onDragOver={e => { e.preventDefault(); setDragOver(true) }}
            onDragLeave={() => setDragOver(false)}
            onDrop={handleDrop}
            className={`group relative w-full h-[45vh] min-h-[140px] border-2 border-dashed transition-all cursor-pointer flex flex-col items-center justify-center text-center rounded-lg p-4 overflow-hidden ${
              dragOver ? 'border-accent-blue bg-accent-blue/10' : 'border-border hover:border-border-light'
            }`}
          >
            {loading ? (
              <div className="flex flex-col items-center gap-2 py-4">
                <Loader2 size={24} className="animate-spin text-accent-blue" />
                <span className="text-xs text-text-muted text-center px-4">
                  {loadingMessage || 'Analyzing audio...'}
                </span>
              </div>
            ) : audioFile ? (
              <div className="flex flex-col items-center gap-2 p-2">
                <Music size={24} className="text-accent-blue animate-pulse" />
                <span className="text-xs font-medium text-text-secondary truncate max-w-[240px]">{audioFile.name}</span>
                <span className="text-2xs text-text-muted">Ready for processing</span>
              </div>
            ) : (
              <label className="cursor-pointer flex flex-col items-center gap-2">
                <Upload size={24} className="text-text-muted group-hover:text-accent-blue transition-colors mb-1" />
                <span className="text-xs font-medium text-text-secondary">Drop your audio here</span>
                <span className="text-2xs text-text-muted">or click to select (.wav, .mp3, .flac, .ogg, .m4a)</span>
                <input
                  type="file"
                  accept={AUDIO_ACCEPT}
                  className="hidden"
                  onChange={e => {
                    const file = e.target.files?.[0]
                    if (file) handleFile(file)
                  }}
                />
              </label>
            )}
          </div>

          {audioFile && (
            <div className="bg-bg-tertiary rounded-lg p-2.5 space-y-1.5 text-xs border border-border">
              <div className="flex items-center justify-between">
                <span className="text-text-secondary font-medium">Bias de energia</span>
                <span className={`text-xs font-mono ${(localBias ?? energyBias) > 0 ? 'text-chip-red' : (localBias ?? energyBias) < 0 ? 'text-chip-blue' : 'text-text-muted'}`}>
                  {(localBias ?? energyBias) > 0 ? '+' : ''}{localBias ?? energyBias}
                </span>
              </div>
              <input
                type="range"
                min={-2}
                max={2}
                step={1}
                value={localBias ?? energyBias}
                onChange={e => {
                  const v = Number(e.target.value)
                  setLocalBias(v)
                  setEnergyBias(v)
                }}
                className="w-full h-1.5 bg-bg-secondary rounded-lg appearance-none cursor-pointer accent-accent-blue"
              />
              <div className="flex items-center justify-between text-3xs text-text-muted">
                <span>Slow cuts (-2)</span>
                <span>Fast cuts (+2)</span>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Analysis summary (shown as context once past upload) */}
      {analysis && step !== 'upload' && step !== 'analyze' && (
        <div className="space-y-1.5">
          <button
            type="button"
            onClick={() => setShowAnalysisDetails(v => !v)}
            className="flex items-center justify-between text-xs text-text-muted w-full hover:text-text-secondary bg-bg-secondary/40 hover:bg-bg-secondary/70 border border-border/80 rounded-lg px-2.5 py-1.5 transition-colors select-none"
          >
            <div className="flex items-center gap-2">
              <ChevronRight size={12} className={`text-accent-blue transition-transform duration-200 ${showAnalysisDetails ? 'rotate-90' : ''}`} />
              <span className="font-medium text-text-primary text-2xs">Audio Details</span>
            </div>
            <div className="flex items-center gap-2 font-mono text-3xs">
              <span className="px-1.5 py-0.5 rounded bg-accent-blue/15 text-accent-blue font-medium">{analysis.bpm.toFixed(0)} BPM</span>
              <span>{formatTime(analysis.duration)}</span>
              <span>{analysis.sections.length} sections</span>
              {analysis.lyrics && <span>{analysis.lyrics.length} lines</span>}
            </div>
          </button>

          {showAnalysisDetails && (
            <div className="bg-bg-tertiary rounded-lg p-2.5 space-y-2.5 max-h-[300px] overflow-y-auto text-2xs border border-border animate-in fade-in duration-150">
              {/* Sections */}
              <div>
                <div className="text-text-muted uppercase tracking-wider mb-1 font-medium">Sections</div>
                <div className="space-y-0.5">
                  {analysis.sections.map((sec, i) => (
                    <div key={i} className="flex items-center gap-2">
                      <span className="text-text-muted w-16 shrink-0">
                        {formatTime(sec.start)}-{formatTime(sec.end)}
                      </span>
                      <SectionBadge label={sec.label} />
                      <EnergyDot energy={sec.energy} />
                      <span className="text-text-muted">{(sec.energy * 100).toFixed(0)}%</span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Lyrics — grouped by song structure if available */}
              {analysis.lyrics && analysis.lyrics.length > 0 && (
                <div>
                  <div className="text-text-muted uppercase tracking-wider mb-1 font-medium">
                    Lyrics {analysis.song_structure?.length ? '(LLM Structure)' : '(Whisper)'}
                  </div>
                  <div className="space-y-0.5">
                    {analysis.song_structure && analysis.song_structure.length > 0 ? (
                      // Show lyrics grouped under LLM-identified section headers
                      analysis.song_structure.map((section, si) => {
                        const nextStart = si < analysis.song_structure!.length - 1
                          ? analysis.song_structure![si + 1].start
                          : Infinity
                        const sectionLyrics = analysis.lyrics!.filter(
                          seg => seg.start >= section.start && seg.start < nextStart
                        )
                        return (
                          <div key={si} className="mb-1.5">
                            <div className="flex items-center gap-1.5 mb-0.5">
                              <SectionBadge label={section.label} />
                              <span className="text-text-muted">{formatTime(section.start)}</span>
                              <span className="text-text-secondary font-medium">[{section.display_label}]</span>
                            </div>
                            {sectionLyrics.map((seg, li) => (
                              <div key={li} className="flex gap-2 pl-2">
                                <span className="text-text-muted w-14 shrink-0 text-right">
                                  {formatTime(seg.start)}
                                </span>
                                <span className="text-text-secondary">
                                  {seg.speaker && (
                                    <span className="text-accent-blue text-2xs mr-1">[{seg.speaker}]</span>
                                  )}
                                  {seg.text}
                                </span>
                              </div>
                            ))}
                            {sectionLyrics.length === 0 && (
                              <div className="pl-2 text-text-muted italic">(instrumental)</div>
                            )}
                          </div>
                        )
                      })
                    ) : (
                      // Fallback: flat transcript
                      analysis.lyrics.map((seg, i) => (
                        <div key={i} className="flex gap-2">
                          <span className="text-text-muted w-16 shrink-0">
                            {formatTime(seg.start)}-{formatTime(seg.end)}
                          </span>
                          <span className="text-text-secondary">
                            {seg.speaker && (
                              <span className="text-accent-blue text-2xs mr-1">[{seg.speaker}]</span>
                            )}
                            {seg.text}
                          </span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* Step 2: Clip Structure (beat-aligned) */}
      {step === 'structure' && (
        <div className="space-y-3">
          <div>
            <div className="flex items-center justify-between mb-1.5">
              <label htmlFor={`${uid}-cut-speed`} className="text-xs text-text-muted uppercase tracking-wider">Cut Speed</label>
              <span className="text-xs text-text-secondary">
                {(localBias ?? energyBias) > 0 ? '+' : ''}{localBias ?? energyBias}
              </span>
            </div>
            <input
              id={`${uid}-cut-speed`}
              type="range"
              min={-2}
              max={2}
              step={1}
              value={localBias ?? energyBias}
              onChange={e => {
                const v = Number(e.target.value)
                setLocalBias(v)
                sliderRef.current = v
              }}
              onMouseUp={() => {
                if (sliderRef.current !== null && sliderRef.current !== energyBias) {
                  setEnergyBias(sliderRef.current)
                }
                setLocalBias(null)
                sliderRef.current = null
              }}
              onTouchEnd={() => {
                if (sliderRef.current !== null && sliderRef.current !== energyBias) {
                  setEnergyBias(sliderRef.current)
                }
                setLocalBias(null)
                sliderRef.current = null
              }}
              className="w-full"
            />
            <div className="flex items-center justify-between mt-1 text-2xs text-text-muted">
              <span>Slower cuts</span>
              <span>Faster cuts</span>
            </div>
          </div>

          {/* Clip structure visualization */}
          <div className="bg-bg-tertiary rounded-lg p-2 space-y-2">
            <div className="flex items-center justify-between text-xs">
              <div className="flex items-center gap-2">
                <span className="text-text-secondary font-medium">{plannedClips.length} clips</span>
                <span className="text-text-muted">{formatTime(totalClipDuration)} total</span>
              </div>
              <DirectorTimelineIconButton />
            </div>

            {loading ? (
              /* Live activity badge — replaces the hard-coded
                 "Recalculating..." string that used to sit here. Reads
                 directorActivityLabel from the store (derived from the
                 live pipeline status in useStore.ts) so the user sees
                 the actual phase: "Planning with LLM…", "Polishing
                 prompts…", "Generating start image 3/13…", etc.
                 Cancel button reuses cancelDirectorV2Plan() which aborts
                 the HTTP request AND tells the backend to short-circuit
                 the worker thread, so the GPU/llama-server stops
                 generating tokens that no one will read. */
              <DirectorActivityBadge cancelTitle="Stop the Director run" />
            ) : (
              <>
                {/* Proportional bar chart */}
                <div className="flex gap-px h-8 rounded overflow-hidden">
                  {plannedClips.map((clip, i) => {
                    const widthPct = Math.max((clip.beat_count / (totalBeats || 1)) * 100, 1.5)
                    const barColor = sectionBarColors[clip.section_label] || 'bg-gray-500'
                    return (
                      <div
                        key={i}
                        className={`${barColor} opacity-70 hover:opacity-100 transition-opacity relative group cursor-default`}
                        style={{ width: `${widthPct}%` }}
                        title={`Clip ${i + 1}: ${clip.section_label}, ${clip.beat_count} beats (${(clip.end - clip.start).toFixed(1)}s)`}
                      >
                        {/* Tooltip on hover */}
                        <div className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1 hidden group-hover:block z-10 pointer-events-none">
                          <div className="bg-bg-primary border border-border rounded px-1.5 py-1 text-2xs text-text-secondary whitespace-nowrap shadow-lg">
                            Clip {i + 1}: {clip.section_label}, {clip.beat_count} beats ({(clip.end - clip.start).toFixed(1)}s)
                          </div>
                        </div>
                      </div>
                    )
                  })}
                </div>

                {/* Beat distribution and section legend */}
                <div className="text-2xs text-text-muted space-y-1">
                  <div>{beatDistribution}</div>
                  <div className="flex flex-wrap gap-x-3 gap-y-0.5">
                    {Object.entries(sectionBarColors).map(([label, color]) => {
                      const count = sectionCounts[label] || 0
                      if (count === 0) return null
                      return (
                        <div key={label} className="flex items-center gap-1">
                          <span className={`w-2 h-2 rounded-sm ${color}`} />
                          <span>{label} ({count})</span>
                        </div>
                      )
                    })}
                  </div>
                </div>
              </>
            )}
          </div>

          <button
            onClick={confirmStructure}
            disabled={loading || plannedClips.length === 0}
            className="w-full py-2 rounded-lg bg-accent-blue text-white text-xs font-medium hover:bg-accent-blue-hover transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-1.5"
          >
            <ChevronRight size={12} /> Continue
          </button>
        </div>
      )}

      {/* Step 3: Scene description + Reference image */}
      {step === 'style' && (
        <div className="space-y-2">
          {/* Auto-mode checkbox */}
          <label className="flex items-center gap-2 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={autoMode}
              onChange={e => setAutoMode(e.target.checked)}
              className="accent-accent-blue"
            />
            <span className="text-xs text-text-secondary font-medium">Automatic production — skip review stages</span>
          </label>
          {autoMode && (
            <p className="text-2xs text-text-muted -mt-1">
              After planning, the Director will generate images, video prompts, and start generation without stopping for review.
            </p>
          )}

          {/* Reference image upload */}
          <div>
            <span className="text-xs text-text-muted uppercase tracking-wider block mb-1">Reference Photo</span>
            {referenceImage && refImagePreview ? (
              <div className="relative inline-block">
                <img
                  src={refImagePreview}
                  alt="Reference"
                  className="w-20 h-20 object-contain bg-bg-tertiary rounded-lg border border-border"
                />
                <button
                  onClick={() => setReferenceImage(null)}
                  className="absolute -top-1 -right-1 bg-bg-secondary rounded-full p-0.5 border border-border hover:bg-bg-hover"
                >
                  <X size={10} />
                </button>
              </div>
            ) : (
              <label className="cursor-pointer flex items-center gap-2 border border-dashed border-border rounded-lg px-3 py-2 hover:border-border-light transition-colors">
                <ImageIcon size={14} className="text-text-muted" />
                <span className="text-xs text-text-muted">Upload reference photo (optional)</span>
                <input
                  type="file"
                  accept={IMAGE_ACCEPT}
                  className="hidden"
                  onChange={e => {
                    const file = e.target.files?.[0]
                    if (file) setReferenceImage(file)
                  }}
                />
              </label>
            )}
            <span className="text-2xs text-text-muted mt-0.5 block">
              Used to generate unique start images for each clip
            </span>
          </div>

          {/* Speaker Mapping — shown when diarization found 2+ speakers */}
          {speakers.length >= 1 && (
            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs text-text-muted uppercase tracking-wider block">Speakers Detectados</span>
                <span className="text-3xs text-text-muted">{speakers.length} {speakers.length === 1 ? 'voz' : 'vozes'}</span>
              </div>
              <div className="space-y-2">
                {speakerMappings.map((mapping, idx) => {
                  const samples = speakerSamples[mapping.speakerId] || []
                  const autoCategoryKey = getAutoCategory(samples[0] || mapping.name, mapping.role)
                  const categoryInfo = SPEAKER_CATEGORIES[autoCategoryKey] || SPEAKER_CATEGORIES.other
                  return (
                    <div key={mapping.speakerId} className="group relative bg-bg-tertiary rounded-lg p-2.5 space-y-1.5 border border-border hover:border-accent-blue/40 transition-colors">
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => insertSpeakerMention(mapping.speakerId)}
                          className="text-2xs px-2 py-0.5 rounded-full bg-accent-blue/15 text-accent-blue hover:bg-accent-blue/25 shrink-0 transition-colors font-medium"
                          title={`Inserir @${mapping.speakerId} no briefing`}
                        >
                          #{idx + 1} {mapping.speakerId}
                        </button>

                        <span className={`text-3xs px-1.5 py-0.5 rounded-full border ${categoryInfo.color} font-medium shrink-0`}>
                          {categoryInfo.label}
                        </span>

                        <input
                          type="text"
                          value={mapping.name}
                          onChange={e => setSpeakerMapping(mapping.speakerId, e.target.value, mapping.role, mapping.image, mapping.imagePreview)}
                          placeholder="Ex: homem de moletom verde"
                          className="flex-1 bg-bg-secondary border border-border rounded px-2 py-1 text-xs text-text-primary placeholder:text-text-muted focus:outline-none focus:border-accent-blue transition-colors"
                        />

                        <select
                          value={mapping.role}
                          onChange={e => setSpeakerMapping(mapping.speakerId, mapping.name, e.target.value as typeof mapping.role, mapping.image, mapping.imagePreview)}
                          className="bg-bg-secondary border border-border rounded px-1.5 py-1 text-2xs text-text-secondary focus:outline-none focus:border-accent-blue transition-colors"
                        >
                          <option value="">papel</option>
                          <option value="singing">cantando</option>
                          <option value="rapping">rap / flow</option>
                          <option value="speaking">falando</option>
                        </select>

                        {/* Speaker reference image */}
                        {speakerImageSrc(mapping) ? (
                          <div className="relative group/avatar shrink-0">
                            <img
                              src={speakerImageSrc(mapping)!}
                              alt={mapping.name || mapping.speakerId}
                              className="w-7 h-7 rounded-md object-contain bg-bg-tertiary border border-accent-blue/50"
                              title="Speaker reference photo"
                            />
                            <button
                              type="button"
                              onClick={() => setSpeakerMapping(mapping.speakerId, mapping.name, mapping.role, null, null)}
                              className="absolute -top-1 -right-1 bg-red-500 rounded-full p-0.5 opacity-0 group-hover/avatar:opacity-100 transition-opacity"
                              title="Remove photo"
                            >
                              <X size={8} className="text-white" />
                            </button>
                          </div>
                        ) : (
                          <label
                            className="w-7 h-7 rounded-md border border-dashed border-border hover:border-accent-blue bg-bg-secondary hover:bg-accent-blue/10 flex items-center justify-center cursor-pointer shrink-0 transition-colors"
                            title="Add reference photo for this speaker"
                          >
                            <ImageIcon size={12} className="text-text-muted hover:text-accent-blue" />
                            <input
                              type="file"
                              accept={IMAGE_ACCEPT}
                              className="hidden"
                              onChange={e => {
                                const f = e.target.files?.[0]
                                if (f) void setSpeakerImage(mapping.speakerId, f)
                              }}
                            />
                          </label>
                        )}
                      </div>

                      {/* Sample lyrics hover preview */}
                      {samples.length > 0 && (
                        <div className="text-2xs text-text-muted pl-1 italic border-l-2 border-accent-blue/30 mt-1">
                          <div className="truncate text-text-secondary/80">
                            &ldquo;{samples[0]}&rdquo;
                          </div>
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
              <span className="text-3xs text-text-muted mt-1 block">
                Name each speaker to keep visual consistency between shots. Click the chip to mention them in the scene.
              </span>
            </div>
          )}

          <label htmlFor={`${uid}-scene-characters`} className="text-xs text-text-muted uppercase tracking-wider block">Scene & Characters</label>
          <textarea
            id={`${uid}-scene-characters`}
            value={sceneDescription}
            onChange={e => setSceneDescription(e.target.value)}
            placeholder={speakers.length >= 2
              ? "Describe the scene... e.g., Rap music video in a gym. Neon lights and grunge aesthetic."
              : "Describe the scene and characters... e.g., Rap music video in a gym. Verses are rapped by the man in green hoodie, chorus is sung by the woman in grey."
            }
            rows={3}
            className="w-full bg-bg-tertiary border border-border rounded-lg px-3 py-2 text-sm text-text-primary placeholder:text-text-muted resize-none focus:outline-none focus:border-accent-blue transition-colors"
          />
          <button
            onClick={planPrompts}
            disabled={!sceneDescription.trim() || loading}
            className="w-full py-2 rounded-lg bg-accent-blue text-white text-xs font-medium hover:bg-accent-blue-hover transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-1.5"
          >
            {loading ? (
              <><Loader2 size={12} className="animate-spin" /> Planning shots...</>
            ) : (
              <><Zap size={12} /> Plan Shots</>
            )}
          </button>
        </div>
      )}

      {/* Step 4: Review image prompts (phase 1) */}
      {step === 'review' && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-text-muted uppercase tracking-wider">Start Image Prompts</span>
            <button
              onClick={planPrompts}
              disabled={loading}
              className="text-2xs text-accent-blue hover:text-accent-blue-hover flex items-center gap-0.5"
            >
              <RotateCcw size={10} /> Regenerate
            </button>
          </div>

          <div className="space-y-2 max-h-[350px] overflow-y-auto pr-1">
            {clipPlans.map((plan, i) => {
              const clip = plannedClips[i]
              return (
                <div key={i} className="bg-bg-tertiary rounded-lg p-2 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-2xs text-text-muted">
                    <span className="font-medium text-text-secondary">Clip {i + 1}</span>
                    {clip && (
                      <>
                        <span>{formatTime(clip.start)}-{formatTime(clip.end)}</span>
                        <span>{clip.beat_count}b</span>
                        <SectionBadge label={clip.section_label} />
                        <EnergyDot energy={clip.energy} />
                        {clip.dominant_speaker && (
                          <span className="text-accent-blue">
                            {speakerMappings.find(m => m.speakerId === clip.dominant_speaker)?.name || clip.dominant_speaker}
                          </span>
                        )}
                      </>
                    )}
                  </div>
                  <textarea
                    value={plan.image_prompt}
                    onChange={e => editClipPlan(i, 'image_prompt', e.target.value)}
                    rows={2}
                    className="w-full bg-bg-secondary border border-border rounded px-2 py-1.5 text-xs text-text-primary resize-none focus:outline-none focus:border-accent-blue transition-colors"
                  />
                </div>
              )
            })}
          </div>

          {referenceImage ? (
            <button
              onClick={generateStartImages}
              className="w-full py-2 rounded-lg bg-accent-blue text-white text-xs font-medium hover:bg-accent-blue-hover transition-colors flex items-center justify-center gap-1.5"
            >
              <ImageIcon size={12} /> Generate Start Images
            </button>
          ) : (
            <button
              onClick={() => { planVideoPrompts() }}
              disabled={loading}
              className="w-full py-2 rounded-lg bg-accent-blue text-white text-xs font-medium hover:bg-accent-blue-hover transition-colors flex items-center justify-center gap-1.5"
            >
              <ChevronRight size={12} /> Plan Video Shots
            </button>
          )}
        </div>
      )}

      {/* Step 5: Generate per-clip start images */}
      {step === 'generate_images' && (
        <div className="space-y-3">
          <span className="text-xs text-text-muted uppercase tracking-wider block">Generating Start Images</span>

          {/* Progress */}
          {imageGenProgress && (
            <div className="space-y-2">
              <div className="flex items-center justify-between text-xs">
                <span className="text-text-secondary">
                  {imageGenProgress.status === 'done'
                    ? 'All images ready — planning video shots...'
                    : `Clip ${imageGenProgress.current + 1} of ${imageGenProgress.total}`}
                </span>
                <span className="text-text-muted">
                  {imageGenProgress.currentClipLabel}
                  {imageGenProgress.status !== 'done' && ` — ${imageGenProgress.status}`}
                </span>
              </div>
              <div className="w-full bg-bg-tertiary rounded-full h-1.5">
                <div
                  className="bg-accent-blue h-1.5 rounded-full transition-all"
                  style={{
                    width: `${imageGenProgress.status === 'done'
                      ? 100
                      : ((imageGenProgress.current + (imageGenProgress.status === 'polling' ? 0.5 : 0)) / imageGenProgress.total) * 100
                    }%`,
                  }}
                />
              </div>
            </div>
          )}

          {/* Loading spinner while generating */}
          {loading && (
            <div className="flex items-center justify-center gap-2 py-2">
              <Loader2 size={16} className="animate-spin text-accent-blue" />
              <span className="text-xs text-text-muted">
                {imageGenProgress?.status === 'generating' ? 'Submitting...' :
                 imageGenProgress?.status === 'polling' ? 'Waiting for result...' :
                 imageGenProgress?.status === 'downloading' ? 'Downloading...' : 'Processing...'}
              </span>
            </div>
          )}

          {/* Clip image thumbnails (3-column grid) */}
          {clipImages.length > 0 && (
            <div className="grid grid-cols-3 gap-1.5 max-h-[300px] overflow-y-auto">
              {clipImages.map((img, i) => (
                <div key={i} className="relative">
                  <ClipImageThumbnail
                    file={img.file}
                    clipIndex={img.clipIndex}
                    sizeClass="aspect-square rounded-lg border border-border"
                  />
                  <span className="absolute bottom-0.5 left-0.5 text-2xs bg-black/60 text-white px-1 py-0.5 rounded">
                    {img.clipIndex + 1}
                  </span>
                </div>
              ))}
            </div>
          )}

          {/* Error recovery: let user retry video planning */}
          {!loading && imageGenProgress?.status === 'error' && (
            <button
              onClick={() => { planVideoPrompts() }}
              className="w-full py-2 rounded-lg bg-accent-blue text-white text-xs font-medium hover:bg-accent-blue-hover transition-colors flex items-center justify-center gap-1.5"
            >
              <RotateCcw size={12} /> Retry Video Planning
            </button>
          )}
        </div>
      )}

      {/* Step 6: Review video prompts (phase 2) */}
      {step === 'review_video' && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="text-xs text-text-muted uppercase tracking-wider">Video Prompts</span>
            <button
              onClick={planVideoPrompts}
              disabled={loading}
              className="text-2xs text-accent-blue hover:text-accent-blue-hover flex items-center gap-0.5"
            >
              <RotateCcw size={10} /> Regenerate
            </button>
          </div>

          {/* Generated images preview */}
          {clipImages.length > 0 && (
            <div className="grid grid-cols-5 gap-1 mb-1">
              {clipImages.map((img, i) => (
                <div key={i} className="relative">
                  <ClipImageThumbnail
                    file={img.file}
                    clipIndex={img.clipIndex}
                    sizeClass="aspect-square rounded border border-border"
                  />
                  <span className="absolute bottom-0 left-0 text-2xs bg-black/60 text-white px-0.5 rounded-br">
                    {img.clipIndex + 1}
                  </span>
                </div>
              ))}
            </div>
          )}

          <div className="space-y-2 max-h-[300px] overflow-y-auto pr-1">
            {clipPlans.map((plan, i) => {
              const clip = plannedClips[i]
              return (
                <div key={i} className="bg-bg-tertiary rounded-lg p-2 space-y-1.5">
                  <div className="flex items-center gap-1.5 text-2xs text-text-muted">
                    <span className="font-medium text-text-secondary">Clip {i + 1}</span>
                    {clip && (
                      <>
                        <span>{formatTime(clip.start)}-{formatTime(clip.end)}</span>
                        <SectionBadge label={clip.section_label} />
                        {clip.dominant_speaker && (
                          <span className="text-accent-blue">
                            {speakerMappings.find(m => m.speakerId === clip.dominant_speaker)?.name || clip.dominant_speaker}
                          </span>
                        )}
                      </>
                    )}
                  </div>
                  <textarea
                    value={plan.video_prompt}
                    onChange={e => editClipPlan(i, 'video_prompt', e.target.value)}
                    rows={2}
                    className="w-full bg-bg-secondary border border-border rounded px-2 py-1.5 text-xs text-text-primary resize-none focus:outline-none focus:border-accent-blue transition-colors"
                  />
                </div>
              )
            })}
          </div>

          <div className="space-y-2">
            <button
              onClick={directorGenerate}
              className="w-full py-2.5 rounded-lg bg-accent-green hover:bg-accent-green-hover text-white text-sm font-semibold transition-colors flex items-center justify-center gap-1.5"
            >
              <Play size={14} fill="white" /> Generate
            </button>
            <button
              onClick={applyToClips}
              className="w-full py-2 rounded-lg border border-border text-text-secondary text-xs font-medium hover:bg-bg-hover hover:text-text-primary transition-colors flex items-center justify-center gap-1.5"
            >
              <ChevronRight size={12} /> Edit in Studio
            </button>
          </div>
        </div>
      )}

      {/* Loading overlay for plan steps */}
      {step === 'plan' && loading && (
        <div className="relative flex flex-col items-center gap-2 py-4">
          <Loader2 size={20} className="animate-spin text-accent-blue" />
          <span className="text-xs text-text-muted">Writing image prompts...</span>
          <button
            type="button"
            onClick={() => { void useStore.getState().cancelPlan() }}
            title="Stop planning"
            aria-label="Stop planning"
            className="absolute top-1 right-1 bg-bg-secondary rounded-full p-1 border border-border text-text-muted hover:bg-bg-hover hover:text-text-primary transition-colors"
          >
            <X size={10} />
          </button>
        </div>
      )}
      {step === 'plan_video' && loading && (
        <div className="relative flex flex-col items-center gap-2 py-4">
          <Loader2 size={20} className="animate-spin text-accent-blue" />
          <span className="text-xs text-text-muted">Writing video prompts...</span>
          <button
            type="button"
            onClick={() => { void useStore.getState().cancelPlan() }}
            title="Stop planning"
            aria-label="Stop planning"
            className="absolute top-1 right-1 bg-bg-secondary rounded-full p-1 border border-border text-text-muted hover:bg-bg-hover hover:text-text-primary transition-colors"
          >
            <X size={10} />
          </button>
        </div>
      )}
    </div>
  )
}
