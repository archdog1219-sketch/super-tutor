import { apiFetch, apiUrl } from '@/lib/api'
import type {
  AnswerResult,
  BankImportJob,
  BankQuestion,
  DiagnosticResult,
  Explanation,
  HistoryPreview,
  MasteryView,
  QuizResult,
  QuizStart,
  MixChoice,
  MixView,
  PracticeTrack,
  MistakeSummary,
  PublicQuestion,
  LlmView,
  HelperPreset,
  ResumeState,
  Gameplan,
  ProviderId,
  SatProfile,
  Tier,
  SatSource,
  SkillRow,
  MissedList,
  TimingReport,
  CoachState,
  TutorReply,
  Prediction,
  StudyAnswerResult,
  StudyState,
  UsageTotals,
  BrainOverview,
} from './types'

export class SatApiError extends Error {
  constructor(
    readonly code: string,
    readonly hint: string,
    readonly status: number
  ) {
    super(hint || code)
    this.name = 'SatApiError'
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await apiFetch(apiUrl(`/api${path}`), init)
  if (!response.ok) {
    let code = 'http_error'
    let hint = `${response.status} ${response.statusText}`.trim()
    try {
      const body = await response.json()
      const detail = body?.detail
      if (detail && typeof detail === 'object') {
        code = String(detail.code ?? code)
        hint = String(detail.hint ?? hint)
      } else if (typeof detail === 'string') {
        hint = detail
      }
    } catch {
      /* body was not JSON; the status line is all we have */
    }
    throw new SatApiError(code, hint, response.status)
  }
  return (await response.json()) as T
}

const send = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export const bankImageUrl = (questionId: string, kind: 'question' | 'rationale' | 'figure') =>
  `/api/bank/image/${encodeURIComponent(questionId)}/${kind}`

export const bankPartUrl = (questionId: string, part: 'stem' | 'A' | 'B' | 'C' | 'D') =>
  `/api/bank/image/${encodeURIComponent(questionId)}/question/${part}`

export const satApi = {
  profile: () => call<SatProfile>('/profile'),
  updateProfile: (body: {
    onboarded?: boolean
    source?: string
    tutor_style?: string
  }) =>
    call<SatProfile>('/profile', send('POST', body)),
  handoffPrompt: (source: SatSource) =>
    call<{ prompt: string }>(`/handoff-prompt?source=${source}`),
  previewHistory: (text: string) =>
    call<HistoryPreview>('/history/preview', send('POST', { text })),
  commitHistory: (text: string) =>
    call<{ inserted: number }>('/history/commit', send('POST', { text })),
  startBankImport: (file: File, confirmedDeep: boolean) => {
    const form = new FormData()
    form.append('file', file)
    // Without a confirmation, a PDF that needs the most capable model comes back as `{ job_id: null, needs_confirm: true }`.
    return call<{ job_id: string | null; needs_confirm?: boolean }>(`/bank/import/start?confirmed_deep=${confirmedDeep}`, {
      method: 'POST',
      body: form,
    })
  },
  bankImportJob: (id: string) => call<BankImportJob>(`/bank/import/jobs/${id}`),
  cancelBankImport: (id: string) =>
    call<BankImportJob>(`/bank/import/jobs/${id}/cancel`, { method: 'POST' }),
  commitBank: (questions: BankQuestion[]) =>
    call<{ inserted: number }>('/bank/import/commit', send('POST', { questions })),
  bankCounts: () => call<Record<string, number>>('/bank/counts'),
  skillMap: () => call<{ skills: SkillRow[] }>('/skillmap'),
  diagnostic: () =>
    call<{ questions: PublicQuestion[]; missing_skills: string[] }>('/diagnostic', {
      method: 'POST',
    }),
  next: (body: { skill_ids?: string[]; exclude?: string[]; domain_id?: string; track?: PracticeTrack; mix?: MixChoice; section?: 'math' | 'rw'; tool?: 'desmos'; set_id?: string }) =>
    call<PublicQuestion>('/practice/next', send('POST', { skill_ids: [], exclude: [], ...body })),
  answer: (body: { question_id: string; answer: string; time_seconds?: number }) =>
    call<AnswerResult>('/practice/answer', send('POST', body)),
  explain: (body: { question_id: string; answer: string; deep?: boolean; confirmed?: boolean }) =>
    call<Explanation>('/practice/explain', send('POST', body)),
  chat: (body: {
    question_id: string
    answer: string
    explanation: string
    history: { role: 'user' | 'assistant'; content: string }[]
    message: string
    calculator?: string[]
  }) => call<{ text: string; model: string }>('/practice/chat', send('POST', body)),
  hint: (body: { question_id: string; message: string; history: { role: 'user' | 'assistant'; content: string }[]; picked?: string; calculator?: string[] }) =>
    call<{ text: string; model: string; hints_used: number; still_learning: boolean }>('/practice/hint', send('POST', body)),
  tutorChat: (body: { message: string; question_id?: string; answered?: boolean; explanation?: string; calculator?: string[] }) =>
    call<TutorReply>('/tutor/chat', send('POST', body)),
  tutorLog: () => call<{ log: { role: 'student' | 'tutor'; text: string }[] }>('/tutor/log'),
  tutorClear: () => call<{ log: [] }>('/tutor/log', { method: 'DELETE' }),
  brain: () => call<BrainOverview>('/brain'),
  brainCourseNote: (title: string) => call<{ title: string; text: string }>(`/brain/course/${encodeURIComponent(title)}`),
  brainNote: (id: string) => call<{ id: string; title: string; body: string; skill_ids: string[] }>(`/brain/notes/${encodeURIComponent(id)}`),
  brainAdd: (body: { title: string; body: string; skill_ids?: string[]; source?: string }) => call<{ id: string }>('/brain/notes', send('POST', body)),
  brainYoutube: (body: { url: string; skill_ids: string[]; title?: string }) => call<{ id: string }>('/brain/youtube', send('POST', body)),
  brainDelete: (id: string) => call<{ ok: boolean }>(`/brain/notes/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  getSet: (id: string) => call<{ id: string; title: string; count: number }>(`/sets/${encodeURIComponent(id)}`),
  desmosConfig: () => call<{ key: string | null }>('/desmos/config'),
  desmosSetKey: (key: string) => call<{ set: boolean; hint: string | null }>('/desmos/key', send('PUT', { key })),
  desmosMakeSet: (body: { count: number; topic?: string; difficulty?: 'easy' | 'medium' | 'hard' }) =>
    call<{ added: number; ids: string[] }>('/desmos/set', send('POST', body)),
  tagMistake: (attemptId: string, reason: string) =>
    call<{ ok: boolean }>('/practice/mistake', send('POST', { attempt_id: attemptId, reason })),
  mistakes: () => call<MistakeSummary>('/mistakes'),
  timing: () => call<TimingReport>('/timing'),
  coach: () => call<CoachState>('/coach'),
  coachChat: (message: string) => call<CoachState & { reply: string; changes: string[] }>('/coach/chat', send('POST', { message })),
  coachReset: () => call<CoachState>('/coach/rules/reset', send('POST', {})),
  mix: (choice: MixChoice) => call<MixView>(`/mix?math=${encodeURIComponent(choice.math)}&rw=${encodeURIComponent(choice.rw)}`),
  diagnosticSubmit: (answers: { question_id: string; answer: string; time_seconds?: number }[]) =>
    call<DiagnosticResult>('/diagnostic/submit', send('POST', { answers })),
  mastery: (track: PracticeTrack = 'mixed') => call<MasteryView>(`/mastery?track=${track}`),
  quizStart: (quizId: string) => call<QuizStart>('/quiz/start', send('POST', { quiz_id: quizId })),
  quizSubmit: (quizId: string, answers: { question_id: string; answer: string; time_seconds?: number }[]) =>
    call<QuizResult>('/quiz/submit', send('POST', { quiz_id: quizId, answers })),
  study: () => call<StudyState>('/study'),
  studyPlan: (body: { force?: boolean; confirmed?: boolean }) => call<StudyState>('/study/plan', send('POST', body)),
  studyLesson: (skillId: string) =>
    call<{ text: string; model: string; cached: boolean }>('/study/lesson', send('POST', { skill_id: skillId })),
  studyLessonDone: (skillId: string) => call<StudyState>('/study/lesson/done', send('POST', { skill_id: skillId })),
  studyNext: (body: { skill_id: string; exclude?: string[] }) =>
    call<PublicQuestion>('/study/next', send('POST', { exclude: [], ...body })),
  studyAnswer: (body: { skill_id: string; question_id: string; answer: string; time_seconds?: number }) =>
    call<StudyAnswerResult>('/study/answer', send('POST', body)),
  studyTips: (message: string) => call<StudyState>('/study/tips', send('POST', { message })),
  studyTipsClear: () => call<StudyState>('/study/tips/clear', send('POST', {})),
  resumeGet: (scope: string) => call<{ question: PublicQuestion | null; state: ResumeState }>(`/resume?scope=${encodeURIComponent(scope)}`),
  resumeSave: (scope: string, question_id: string, state: ResumeState) => call<{ ok: boolean }>('/resume', send('PUT', { scope, question_id, state })),
  resumeClear: (scope: string) => call<{ ok: boolean }>(`/resume?scope=${encodeURIComponent(scope)}`, { method: 'DELETE' }),
  gameplan: () => call<Gameplan>('/gameplan'),
  gameplanExplain: () => call<{ text: string }>('/gameplan/explain', send('POST', {})),
  setFlag: (question_id: string, flagged: boolean) => call<{ flagged: boolean }>('/flags', send('POST', { question_id, flagged })),
  flags: () => call<{ items: { question: PublicQuestion; correct_answer: string; skill_name: string }[] }>('/flags'),
  reviewMissed: () => call<MissedList>('/review/missed'),
  reviewDone: (questionId: string) => call<{ ok: boolean }>('/review/done', send('POST', { question_id: questionId })),
  studyDefer: (skillId: string) => call<StudyState>('/study/defer', send('POST', { skill_id: skillId })),
  predict: () => call<Prediction>('/predict'),
  usage: () => call<UsageTotals>('/usage'),
  llm: () => call<LlmView>('/llm'),
  saveLlm: (body: {
    add_helper?: { id: string; base_url: string; model: string; key?: string }
    remove_helper?: string
    move_helper_up?: string
    provider?: ProviderId
    models?: Partial<Record<ProviderId, Partial<Record<Tier, string>>>>
    pin_tier?: Tier
    clear_pin?: boolean
  }) => call<LlmView>('/llm', send('PUT', body)),
  saveKey: (provider: ProviderId | string, key: string) =>
    call<LlmView['providers'][number]['key']>('/llm/key', send('PUT', { provider, key })),
  removeKey: (provider: ProviderId | string) =>
    call<LlmView['providers'][number]['key']>(`/llm/key/${provider}`, { method: 'DELETE' }),
  testLlm: (provider: ProviderId) =>
    call<{ ok: boolean; model: string }>('/llm/test', send('POST', { provider })),
  helperPresets: () => call<{ presets: HelperPreset[] }>('/llm/helper/presets'),
  helperTest: (body: { base_url: string; model: string; id?: string; key?: string }) => call<{ ok: boolean; model: string }>('/llm/helper/test', send('POST', body)),
  planStatus: () => call<{ limit_active: boolean; seconds_left: number; helper_set: boolean }>('/llm/plan-status'),
  llmModels: (provider: ProviderId) =>
    call<{ models: string[] }>(`/llm/models?provider=${provider}`),
  drawDiagram: (question_id: string, instruction?: string) =>
    call<{ spec: unknown }>('/whiteboard/draw', send('POST', { question_id, instruction })),
  reviewBoard: (question_id: string, png: Blob, summary: string, note?: string) => {
    const form = new FormData()
    form.append('question_id', question_id)
    form.append('summary', summary)
    if (note) form.append('note', note)
    form.append('image', png, 'board.png')
    return call<{ text: string }>('/whiteboard/review', { method: 'POST', body: form })
  },
}
