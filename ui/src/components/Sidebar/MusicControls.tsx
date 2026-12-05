import { useId, useLayoutEffect, useRef, useState } from 'react'
import { Music, Sparkles, Loader2 } from 'lucide-react'
import { useStore } from '../../stores/useStore'
import * as api from '../../api/client'
import { resolveMusicSegmentPlan } from '../../lib/musicSegments'
import type { GenerateParams } from '../../types'

const TEXTAREA_BASE =
  'w-full bg-bg-tertiary border border-border rounded-lg px-3 py-2 text-sm text-text-primary ' +
  'placeholder:text-text-muted focus:outline-none focus:border-accent-blue resize-none overflow-hidden'

// Textarea that grows to fit its content (no inner scrollbar — the sidebar
// already scrolls). Re-measures on every value change, so it also expands
// when the LLM fills it in. A min-height keeps it from collapsing when empty.
export function AutoGrowTextarea({
  value,
  onChange,
  placeholder,
  extraClass = '',
  id,
}: {
  value: string
  onChange: (v: string) => void
  placeholder?: string
  extraClass?: string
  id?: string
}) {
  const ref = useRef<HTMLTextAreaElement>(null)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [value])
  return (
    <textarea
      id={id}
      ref={ref}
      value={value}
      onChange={e => onChange(e.target.value)}
      placeholder={placeholder}
      className={`${TEXTAREA_BASE} ${extraClass}`}
    />
  )
}

function StyleField({
  value,
  onChange,
  label,
  placeholder,
  help,
}: {
  value: string
  onChange: (v: string) => void
  label: string
  placeholder: string
  help?: string
}) {
  const textareaId = useId()
  return (
    <div>
      <label htmlFor={textareaId} className="text-xs text-text-muted uppercase tracking-wider mb-1.5 block">{label}</label>
      <AutoGrowTextarea
        id={textareaId}
        value={value}
        onChange={onChange}
        placeholder={placeholder}
        extraClass="min-h-[5rem]"
      />
      {help && <p className="text-2xs text-text-muted leading-snug mt-1.5">{help}</p>}
    </div>
  )
}

function LyricsField({ value, onChange, help }: { value: string; onChange: (v: string) => void; help?: string }) {
  const textareaId = useId()
  return (
    <div>
      <label htmlFor={textareaId} className="text-xs text-text-muted uppercase tracking-wider mb-1.5 block">Lyrics</label>
      <AutoGrowTextarea
        id={textareaId}
        value={value}
        onChange={onChange}
        placeholder={'[Verse]\nYour lyrics here…\n[Chorus]\n…'}
        extraClass="min-h-[8rem] font-mono"
      />
      {help && <p className="text-2xs text-text-muted leading-snug mt-1.5">{help}</p>}
    </div>
  )
}

function NumberField({
  label,
  value,
  min,
  max,
  onChange,
}: {
  label: string
  value: number
  min: number
  max: number
  onChange: (v: number) => void
}) {
  const inputId = useId()
  return (
    <div>
      <label htmlFor={inputId} className="text-xs text-text-muted uppercase tracking-wider mb-1.5 block">
        {label}
      </label>
      <input
        id={inputId}
        type="number"
        min={min}
        max={max}
        step={1}
        value={value}
        onChange={e => {
          const parsed = Number(e.target.value)
          if (!Number.isFinite(parsed)) return
          onChange(Math.min(max, Math.max(min, Math.round(parsed))))
        }}
        className="w-full bg-bg-tertiary border border-border rounded-lg px-3 py-2 text-sm text-text-primary focus:outline-none focus:border-accent-blue"
      />
    </div>
  )
}

function SegmentControls() {
  const modelOptions = useStore(s => s.modelOptions)
  const params = useStore(s => s.params)
  const setParam = useStore(s => s.setParam)
  const controls = modelOptions?.music_segment_controls
  const plan = resolveMusicSegmentPlan(controls, params)
  if (!controls || !plan) return null

  const segmentsBounds = controls.segments ?? {}
  const secondsBounds = controls.segment_seconds ?? {}
  const setSegments = (value: number) => setParam('yue_run_n_segments', value)
  const setSegmentSeconds = (value: number) => setParam('yue_segment_duration', value)

  return (
    <div className="space-y-2">
      <div className="grid grid-cols-2 gap-2">
        <NumberField
          label="Segments"
          value={plan.segments}
          min={segmentsBounds.min ?? 1}
          max={segmentsBounds.max ?? 12}
          onChange={setSegments}
        />
        <NumberField
          label="Seconds per segment"
          value={plan.segmentSeconds}
          min={secondsBounds.min ?? 6}
          max={secondsBounds.max ?? 30}
          onChange={setSegmentSeconds}
        />
      </div>
      <p className="text-2xs text-text-muted leading-snug">
        This model has no duration setting — the song runs about{' '}
        <span className="text-text-secondary">{plan.durationSeconds}s</span> ({plan.segments} ×{' '}
        {plan.segmentSeconds}s). One segment is written per lyric section, so segments beyond the
        number of sections are ignored. Longer segments take proportionally longer to render.
      </p>
    </div>
  )
}

export function MusicControls() {
  const uid = useId()
  const description = useStore(s => s.musicDescription)
  const setDescription = useStore(s => s.setMusicDescription)
  const instrumental = useStore(s => s.musicInstrumental)
  const setInstrumental = useStore(s => s.setMusicInstrumental)
  const params = useStore(s => s.params)
  const modelOptions = useStore(s => s.modelOptions)
  const durationSeconds = useStore(s => s.durationSeconds)
  const setParam = useStore(s => s.setParam)
  const segmentPlan = resolveMusicSegmentPlan(modelOptions?.music_segment_controls, params)

  const style = (params.alt_prompt as string) || ''
  const lyrics = (params.prompt as string) || ''
  const [writing, setWriting] = useState(false)
  const [writeError, setWriteError] = useState<string | null>(null)
  const isMusic3 = !!modelOptions?.music3_structured_caption
  const captionLabel = modelOptions?.music_caption_label || 'Style / Music Caption'
  const captionPlaceholder = isMusic3
    ? '### Global Metadata\nGenre, tempo, mood, and production...\n\n### Vocal Details\nVoice, delivery, harmonies, and effects...\n\n### Arrangement\nSection-by-section instruments and energy changes...'
    : "Describe it like you're briefing musicians — genre, instruments, mood, production, vocals. e.g. dreamy bedroom-pop with shimmering reverb guitars and warm analog synths, soft breathy female vocals, nostalgic and intimate, gently mid-tempo"

  // alt_prompt = Music Caption (style); prompt = Lyrics. Both flow straight
  // to the selected music model (input_prompt=lyrics, alt_prompt=caption).
  const setStyle = (v: string) => setParam('alt_prompt' as keyof GenerateParams, v)
  const setLyrics = (v: string) => setParam('prompt', v)

  const toggleInstrumental = (on: boolean) => {
    setInstrumental(on)
    if (on) {
      setLyrics('[Instrumental]')
    } else if (lyrics.trim().toLowerCase() === '[instrumental]') {
      setLyrics('')
    }
  }

  const handleWriteSong = async () => {
    if (!description.trim() || writing) return
    setWriting(true)
    setWriteError(null)
    try {
      const r = await api.writeSong({
        description: description.trim(),
        instrumental,
        // Segment-driven models have no duration slider: brief the lyric
        // writer for the length the segment knobs actually produce.
        duration_seconds: segmentPlan ? segmentPlan.durationSeconds : durationSeconds,
        model_type: params.model_type,
      })
      if (r.style) setStyle(r.style)
      setLyrics(instrumental ? '[Instrumental]' : (r.lyrics || ''))
    } catch (e) {
      setWriteError(e instanceof Error ? e.message : 'Song writing failed')
    } finally {
      setWriting(false)
    }
  }

  return (
    <div className="space-y-3">
      {/* Header + instrumental toggle */}
      <div className="flex items-center justify-between">
        <div className="text-xs text-text-muted uppercase tracking-wider flex items-center gap-1.5">
          <Music size={12} /> Song
        </div>
        <label className="flex items-center gap-1.5 cursor-pointer group text-2xs text-text-secondary hover:text-text-primary transition-colors">
          <input
            type="checkbox"
            checked={instrumental}
            onChange={e => toggleInstrumental(e.target.checked)}
            className="accent-accent-blue"
          />
          Instrumental
        </label>
      </div>

      {/* Describe → let the LLM write it (optional — fields below are editable) */}
      <div className="space-y-2">
        <div>
          <label htmlFor={`${uid}-describe-song`} className="text-xs text-text-muted uppercase tracking-wider mb-1.5 block">Describe your song</label>
          <AutoGrowTextarea
            id={`${uid}-describe-song`}
            value={description}
            onChange={setDescription}
            placeholder="e.g. an upbeat synthwave track about late-night city driving — nostalgic but hopeful"
            extraClass="min-h-[4.5rem]"
          />
        </div>
        <button
          onClick={handleWriteSong}
          disabled={!description.trim() || writing}
          className={`w-full px-4 py-2 rounded-lg flex items-center justify-center gap-1.5 font-medium text-xs transition-all ${
            !description.trim() || writing
              ? 'bg-bg-tertiary text-text-muted cursor-not-allowed border border-border'
              : 'bg-cta hover:brightness-110 shadow-accent-glow text-white'
          }`}
        >
          {writing ? <Loader2 size={13} className="animate-spin" /> : <Sparkles size={13} />}
          {writing ? 'Writing…' : 'Write Song'}
        </button>
        {writeError && <p className="text-2xs text-red-400 leading-snug">{writeError}</p>}
        <p className="text-2xs text-text-muted leading-snug">
          Let the LLM write the {isMusic3 ? 'structured Music3 caption' : 'Style'}{instrumental ? '' : ' + Lyrics'} from your description — or fill them in yourself below. Either way, edit and Generate.
        </p>
      </div>

      {/* Style + Lyrics (editable, auto-sizing). Lyrics hidden when instrumental. */}
      <StyleField
        value={style}
        onChange={setStyle}
        label={captionLabel}
        placeholder={captionPlaceholder}
        help={modelOptions?.music_caption_help}
      />
      {!instrumental && <LyricsField value={lyrics} onChange={setLyrics} help={modelOptions?.music_lyrics_help} />}

      {/* Segment-driven models (YuE): the knobs that decide the song length. */}
      <SegmentControls />
    </div>
  )
}
