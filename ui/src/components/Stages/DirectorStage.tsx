import { DirectorReview } from '../Director/DirectorReview'
// filepath: ui/src/components/Stages/DirectorStage.tsx
//
// DirectorStage — Strategy B (Director-as-Stage) from the
// merge feasibility analysis. This component is a thin wrapper that
// mounts the existing `<DirectorChat/>` inside a Studio-styled shell so
// it can be displayed as a tab alongside the other Studio controls
// instead of forcing the user to flip `sidebarMode: 'director' | 'studio'`.
//
// Why this exists
// ----------------
// Pre-merge, the only way to access the Director planning UI was to
// flip the top-level mode toggle (`AppModeToggle`). That meant the
// user lost the Studio queue / generation context every time they
// wanted to plan a new scene or revisit a prompt plan. Strategy B
// promotes Director to a Stage that lives inside the Workspace; the
// old `sidebarMode === 'director'` mode is kept as a feature-flagged
// fallback so this rollout can be reverted with zero risk.
//
// What's NOT here
// ---------------
// - No new state. The DirectorChat reads from the same Director
//   slices (`directorStep`, `directorLoading`, `directorClipPlans`, …).
// - No API changes. Cancel still routes through
//   `useStore.cancelDirectorV2Plan()` + `useStore.stopPipeline()`.
// - No Python changes. `director_pipeline.py`, `v2_plan_cancel.py`,
//   `DirectorOrchestrator` are untouched.
//
// The wrapper only renders a header + the existing DirectorChat and
// listens for the parent to mount/unmount it. Cancellation, planning,
// and prompt polish flow through unchanged.
//
// Skill chooser
// -------------
// A "Choose different skill" button in the header opens an in-stage
// modal with the same Music Video / Short Film cards the DirectorChat
// shows on first launch. Clicking a card calls
// `useStore.resetDirectorSkillOnly()` (preserves audio, analysis,
// scene description, plan progress) + `setDirectorSkill(skill)` so
// the chat picks up at the new skill's "upload" step. Cancelling
// leaves the existing skill untouched.

import { useEffect, useState } from 'react'
import { useStore } from '../../stores/useStore'
import { useIsMobile } from '../../lib/useIsMobile'
import {
  deriveDirectorStep,
  DIRECTOR_LABELS,
  tabForStep,
  type DirectorMobileTab,
} from '../../director/types'
import {
  DirectorBriefingColumn,
} from '../Sidebar/DirectorBriefingColumn'
import { DirectorPlanColumn } from '../Sidebar/DirectorPlanColumn'
import { DirectorRightColumn } from '../Director/DirectorRightColumn'
import { DirectorTourOverlay } from './DirectorTourOverlay'
import { DirectorStatusBar } from './DirectorStatusBar'

/**
 * Mounts the Director planning UI as a Stage inside the Workspace.
 *
 * The 3-column layout (chat / plan / setup) gives the user a single
 * surface for everything Director: creative conversation on the left,
 * per-shot artifacts (clip structure, image prompts, generated images,
 * video prompts) in the middle, and the technical choices (LoRAs,
 * advanced parameters, audio speed, reference strength, negative
 * prompt) plus the live preview on the right. The right column is
 * itself tabbed ("Generation Options" / "Outputs & Preview") so both
 * surfaces stay reachable without breaking the 3-column grid.
 *
 * The skill chooser modal that used to live here was removed — the
 * `<SkillSelector/>` inside DirectorChat already offers the same
 * switching surface during the upload step.
 *
 * A12 additions
 * -------------
 * - `<DirectorHeader/>` above the columns: step stepper (Briefing →
 *   Scenes → Options → Review), next action and "Back to briefing".
 * - At ≤767px the three columns become tabs (Briefing / Scenes /
 *   Options). Inactive panels are hidden with inline display:none —
 *   they stay mounted so DirectorChat drafts and polling survive tab
 *   switches. Arrow keys / Home / End move between tabs.
 */

// ---------------------------------------------------------------------------
// DirectorStatusBar — the pipeline tracker lives in its own bar under the
// three columns (./DirectorStatusBar.tsx). It used to be a footer inside
// the middle column, which meant the progress was invisible while the
// brief or the options panel was open. The steps describe the run as a
// whole, so they belong to the whole stage.
// ---------------------------------------------------------------------------


const MOBILE_TABS: readonly DirectorMobileTab[] = ['briefing', 'scenes', 'options']
const tabDomId = (tab: DirectorMobileTab) => `director-tab-${tab}`
const panelDomId = (tab: DirectorMobileTab) => `director-${tab}`

export function DirectorStage() {
  const pipelineId = useStore(s => s.pipelineId)
  const pipelineStatus = useStore(s => s.pipelineStatus)
  const directorStep = useStore(s => s.directorStep)
  const isMobile = useIsMobile(800)
  // A12: tabs replace the stacked columns at ≤767px (spec breakpoint),
  // matching the `@media(max-width:800px)` stack for anything wider.
  const isCompact = useIsMobile(768)
  // Tab selection starts from the pipeline's current group so opening
  // the stage mid-run lands on the relevant panel; after that the user
  // owns the selection (the header's next/back links also drive it).
  const [activeTab, setActiveTab] = useState<DirectorMobileTab>(() =>
    tabForStep(deriveDirectorStep(directorStep)),
  )

  const activeWorkspace = useStore(s => s.activeWorkspace)
  const loadDirectorDraft = useStore(s => s.loadDirectorDraft)
  const saveDirectorDraftNow = useStore(s => s.saveDirectorDraftNow)
  const directorAudioPath = useStore(s => s.directorAudioPath)
  const directorAnalysis = useStore(s => s.directorAnalysis)
  const directorPlannedClips = useStore(s => s.directorPlannedClips)
  const directorClipPlans = useStore(s => s.directorClipPlans)
  const directorSceneDescription = useStore(s => s.directorSceneDescription)
  const directorTechnicalPrompt = useStore(s => s.directorTechnicalPrompt)
  const hasBriefingHistory = useStore(s => s.directorBriefingHistory.entries.length > 1)
  const directorSongDescription = useStore(s => s.directorSongDescription)
  const directorSpeakerMappings = useStore(s => s.directorSpeakerMappings)

  // Ensure draft is loaded when DirectorStage mounts for active workspace
  useEffect(() => {
    if (activeWorkspace && activeWorkspace !== '__uploads__' && activeWorkspace !== 'default') {
      void loadDirectorDraft(activeWorkspace)
    }
  }, [activeWorkspace, loadDirectorDraft])

  // Autosave draft on planning changes
  useEffect(() => {
    if (
      !directorAudioPath
      && !directorAnalysis
      && (!directorPlannedClips || directorPlannedClips.length === 0)
      && (!directorClipPlans || directorClipPlans.length === 0)
      && (!directorSpeakerMappings || directorSpeakerMappings.length === 0)
      && !directorSceneDescription?.trim()
      && !directorSongDescription?.trim()
      && !directorTechnicalPrompt?.trim()
      && !hasBriefingHistory
    ) {
      return
    }
    const timer = setTimeout(() => {
      void saveDirectorDraftNow()
    }, 1000)
    return () => clearTimeout(timer)
  }, [
    directorAudioPath,
    directorAnalysis,
    directorPlannedClips,
    directorClipPlans,
    directorSpeakerMappings,
    directorSceneDescription,
    directorTechnicalPrompt,
    hasBriefingHistory,
    directorSongDescription,
    directorStep,
    saveDirectorDraftNow,
  ])

  // Roving-focus keyboard navigation for the mobile tablist
  // (ArrowLeft/ArrowRight wrap, Home/End jump to the ends).
  const handleTabKeyDown = (event: React.KeyboardEvent<HTMLDivElement>) => {
    const index = MOBILE_TABS.indexOf(activeTab)
    let nextIndex: number | null = null
    if (event.key === 'ArrowRight') nextIndex = (index + 1) % MOBILE_TABS.length
    else if (event.key === 'ArrowLeft') nextIndex = (index - 1 + MOBILE_TABS.length) % MOBILE_TABS.length
    else if (event.key === 'Home') nextIndex = 0
    else if (event.key === 'End') nextIndex = MOBILE_TABS.length - 1
    if (nextIndex === null) return
    event.preventDefault()
    const nextTab = MOBILE_TABS[nextIndex]
    setActiveTab(nextTab)
    document.getElementById(tabDomId(nextTab))?.focus()
  }

  const panelVisible = (tab: DirectorMobileTab) => !isCompact || activeTab === tab
  // Panels keep their ids (header href targets) and only gain tabpanel
  // semantics while the tab UI is mounted.
  const panelA11y = () => (isCompact ? ({ role: 'tabpanel', tabIndex: 0 } as const) : {})

  // The right column is now strictly per-take (changes land in the
  // per-pipeline snapshot at submit time) and stays editable throughout.


  // Make sure the DirectorChat's LLM-log polling effect runs whenever
  // the Stage is mounted. The legacy `<DirectorChat/>` was only mounted
  // when sidebarMode === 'director', so its effects could rely on that
  // signal; here we forward a minimal re-mount hint by changing the
  // wrapper key. Polling itself is already keyed off `useEffect` deps
  // inside DirectorChat, so we don't actually need a key — but we keep
  // the place marker so a future log-stream-pause change has a hook.
  useEffect(() => {
    // Intentionally empty: present so React DevTools shows the mount.
    return () => {
      // Same: cleanup hook reserved for future "pause LLM stream when
      // stage is hidden" behavior (out of scope for Stage 1).
    }
  }, [pipelineId, pipelineStatus?.status])

  return (
    <div
      className="flex flex-col h-full min-h-0 gap-3"
      data-testid="director-stage"
      data-pipeline-status={pipelineStatus?.status ?? 'idle'}
      data-mobile={isMobile ? 'true' : 'false'}
    >
      {/* First-run guided tour — only fires once per browser (see
          DirectorTourOverlay for the localStorage flag). Sits outside
          the columns container so its fixed positioning can cover the
          full viewport while still highlighting each column. */}
      <DirectorTourOverlay />
      {isCompact && (
        <div
          role="tablist"
          aria-label="Director panels"
          className="shrink-0 flex items-center gap-1.5 px-1"
          onKeyDown={handleTabKeyDown}
        >
          {MOBILE_TABS.map((tab) => (
            <button
              key={tab}
              type="button"
              role="tab"
              id={tabDomId(tab)}
              aria-controls={panelDomId(tab)}
              aria-selected={activeTab === tab}
              tabIndex={activeTab === tab ? 0 : -1}
              onClick={() => setActiveTab(tab)}
              data-testid={`director-stage-tab-${tab}`}
              className={`flex flex-1 items-center justify-center gap-1 rounded-lg border px-2 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent-blue focus-visible:ring-offset-1 focus-visible:ring-offset-bg-primary ${
                activeTab === tab
                  ? 'border-accent-blue bg-accent-blue/15 text-accent-blue'
                  : 'border-border bg-bg-tertiary text-text-secondary hover:border-border-light hover:text-text-primary'
              }`}
            >
              {DIRECTOR_LABELS.tabs[tab]}
            </button>
          ))}
        </div>
      )}
      <div className="director-stage-columns">
        <aside
          className="director-stage-chat"
          aria-label="Director chat & decisions"
          id={panelDomId('briefing')}
          style={panelVisible('briefing') ? undefined : { display: 'none' }}
          {...panelA11y()}
        >
          <DirectorBriefingColumn />
        </aside>
        <section
          className="director-stage-plan"
          aria-label="Director plan & shots"
          id={panelDomId('scenes')}
          style={panelVisible('scenes') ? undefined : { display: 'none' }}
          {...panelA11y()}
        >
          <div className="flex-1 min-h-0 min-w-0 flex flex-col">
            {pipelineStatus?.status === 'paused' ? (
              <section aria-label="Production review and progress" className="flex-1 min-h-0 flex flex-col">
                <DirectorReview />
              </section>
            ) : <DirectorPlanColumn />}
          </div>
        </section>
        <aside
          className="director-stage-options"
          aria-label="Director options and outputs"
          id={panelDomId('options')}
          style={panelVisible('options') ? undefined : { display: 'none' }}
          {...panelA11y()}
        >
          {/* The options column is a two-tab switcher: "Generation
              Options" (LoRAs, advanced params, strength sliders,
              negative prompt) and "Outputs & Preview" (monitor +
              per-clip video prompt). Both surfaces used to live in this
              column; keeping them behind tabs preserves the 3-column
              grid while making the generation options reachable
              again. */}
          <DirectorRightColumn />
        </aside>
      </div>
      <DirectorStatusBar />
    </div>
  )
}
