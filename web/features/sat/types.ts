export type SatSource = 'practice_test' | 'prep_course' | 'other'

export interface ClaudeStatus {
  installed: boolean
  logged_in: boolean
  detail: string
}
export interface SatProfile {
  onboarded: boolean
  source: string | null
  tutor_style: string
  styles: Record<string, { label: string; blurb: string }>
}
export interface HistoryPreview {
  ok: boolean
  preview: {
    total: number
    tests: number
    misses: number
    unmapped_skills: number
    skipped?: number
    missing_fields: string[]
  } | null
  errors: string[]
  fix_prompt: string | null
}
export interface Choice {
  label: string
  text_latex: string
}
export interface PublicQuestion {
  id: string
  skill_id: string
  kind: 'mcq' | 'grid_in'
  difficulty: 'easy' | 'medium' | 'hard' | null
  stem_latex: string
  passage_latex?: string | null
  section?: 'rw' | 'math'
  /** The question is a picture (equations and figures); see `bankImageUrl`. */
  image?: boolean
  /** A graph or table picture goes with the (real, highlightable) text; see `bankImageUrl(id, 'figure')`. */
  figure?: boolean
  /** The picture can be shown as a stem plus four answer rows (`bankPartUrl`). */
  choice_images?: boolean
  skill_name?: string
  domain_name?: string
  /** The student flagged this question to come back to. */
  flagged?: boolean
  /** The student needed more than three hints on it. */
  still_learning?: boolean
  /** `desmos` when the question is meant to be solved with the Desmos calculator. */
  tool?: 'desmos' | null
  choices: Choice[] | null
}
export interface BankQuestion extends PublicQuestion {
  key: string
  source: string
  generated?: boolean
}
export interface BankImportPreview {
  questions: BankQuestion[]
  problems: string[]
  pages_via_vision: number
}
export interface BankImportJob {
  state: 'running' | 'done' | 'error' | 'cancelled'
  done: number
  total: number
  filename: string
  found: number
  problems: string[]
  error: string | null
  /** Set for College Board exports, which are added to the bank as they are read. */
  added: number | null
  questions: BankQuestion[] | null
}
export interface SkillRow {
  id: string
  name: string
  domain: string
  accuracy: number
  confidence: number
  n: number
}
export interface GameplanStep {
  step: number
  name: string
  questions: string
  why: string
}
export interface GameplanArea {
  id: string
  name: string
  questions?: string
  n: number
  judged: boolean
  accuracy: number | null
  avg: number | null
  summary: string
}
export interface Gameplan {
  ready: boolean
  answers_used: number
  message: string | null
  budget: Record<'rw' | 'math', { minutes: number; questions: number; per_question: number }>
  rw: { order: GameplanStep[]; areas: GameplanArea[]; leave_for_last: string[]; notes: string[]; move_on_at: number }
  math: { kinds: GameplanArea[]; grab: string[]; park: string[]; notes: string[]; move_on_at: number }
}
export interface TimingNote {
  seconds: number
  par: number
  verdict: 'on_time' | 'over' | 'way_over' | 'rushed'
  message: string
  tip: string | null
}
/** What a screen needs to put a question back exactly as it was left. */
export interface ResumeState {
  answer?: string
  eliminated?: string[]
  elapsed?: number
  result?: AnswerResult
  index?: number
}
export interface AnswerResult {
  timing?: TimingNote | null
  attempt_id?: string
  correct: boolean
  correct_answer: string
  rationale_text?: string | null
  rationale_image?: boolean
  /** For a Desmos question: the steps to take on the calculator. */
  desmos_method?: string | null
}
export interface Explanation {
  text: string
  model: string
  cached: boolean
}
export type UsageTotals = Record<string, { calls: number; input: number; output: number }>

export type AreaStatus = 'new' | 'learning' | 'quiz_ready' | 'mastered' | 'skipped'
export type PracticeTrack = 'math' | 'rw' | 'mixed'
export interface RoadmapItem {
  kind: 'skill' | 'checkpoint' | 'test'
  id: string
  name: string
  /** skill: new | learning | done; checkpoint and test: locked | ready | passed */
  status: string
  recent_correct: number
  recent_n: number
  /** The last answers on this skill, oldest first (true = right). Empty for quizzes. */
  recent: boolean[]
  quiz_id: string | null
  /** A locked quiz: the skills still to finish before it opens. */
  needs?: string[]
}
export interface RoadmapArea {
  id: string
  name: string
  section: string
  status: AreaStatus
  current_skill: string | null
  /** A quiz was taken in this area (its locked quizzes stay on the shelf). */
  quizzed?: boolean
  items: RoadmapItem[]
}
export interface MasteryView {
  track: PracticeTrack
  current: string | null
  course_percent: number
  skill_needed: number
  skill_window: number
  domains: RoadmapArea[]
}
export interface QuizStart {
  quiz_id: string
  title: string
  n: number
  pass_needed: number
  questions: PublicQuestion[]
}
export interface QuizResult {
  quiz_id: string
  correct: number
  n: number
  needed: number
  passed: boolean
  results: { question_id: string; correct: boolean; correct_answer: string }[]
  /** The answers undid some of its skills, so the quiz is locked until they are done again. */
  locked?: boolean
  needs?: string[]
}
export interface MistakeSummary {
  by_reason: Record<string, number>
  by_domain: Record<string, Record<string, number>>
  untagged: number
  reasons: Record<string, string>
}

export type ProviderId = 'claude_code' | 'chatgpt_cli' | 'grok_cli' | 'anthropic' | 'openai' | 'gemini'
export type Tier = 'fast' | 'balanced' | 'deep'
export interface KeyStatus {
  set: boolean
  source: 'env' | 'keychain' | 'file' | null
  hint: string | null
}
export interface ProviderInfo {
  id: ProviderId
  label: string
  needs_key: boolean
  key_help: string
  defaults: Record<Tier, string>
  models: Record<Tier, string>
  key: KeyStatus
}
export interface HelperPreset {
  id: string
  label: string
  base_url: string
  model: string
  needs_key: boolean
  help: string
}
export interface HelperView {
  id: string
  base_url: string
  model: string
  key: { set: boolean; source: string | null; hint: string | null }
}
export interface LlmView {
  helpers: HelperView[]
  /** What is already on this computer: a signed-in Claude Code, and any saved API keys. */
  found: ProviderId[]
  recommended: ProviderId | null
  provider: ProviderId
  pin_tier: Tier | null
  providers: ProviderInfo[]
  claude: ClaudeStatus
  /** Sign-in status of each subscription provider (Claude, ChatGPT and Grok command-line apps). */
  subscriptions?: Record<string, ClaudeStatus>
}

export type MixLevelName = 'easy' | 'medium' | 'hard'
export interface MixLevel {
  level: MixLevelName | string
  status: 'done' | 'current' | 'todo'
  recent: boolean[]
  n: number
  correct: number
}
export interface MixSection {
  section: 'math' | 'rw'
  area: string
  name: string
  current: string | null
  mastered: boolean
  levels: MixLevel[]
}
export interface MixView {
  needed: number
  window: number
  sections: MixSection[]
}
export interface MixChoice {
  math: string
  rw: string
}

export interface DiagnosticArea {
  id: string
  name: string
  section: 'math' | 'rw'
  correct: number
  n: number
}
export interface DiagnosticResult {
  correct: number
  n: number
  results: { question_id: string; correct: boolean; correct_answer: string }[]
  areas: DiagnosticArea[]
}

export type StudyStage = 'practice' | 'learn' | 'done'
export interface StudyUnit {
  skill_id: string
  name: string
  domain: string
  section: 'math' | 'rw'
  reason: string
  stage: StudyStage
  fast_track: boolean
  defers: number
  practice: { n: number; right: number; recent: boolean[]; levels: string[]; window: number; needed: number; next_level: 'easy' | 'medium' | 'hard' }
  lessons: number
  stuck: boolean
  can_defer: boolean
}
export interface StudyOutlineItem {
  skill_id: string
  name: string
  domain: string
  section: 'math' | 'rw'
  reason: string
  fast_track: boolean
  defers: number
  status: 'done' | 'current' | 'locked'
}
export interface ScoreRange {
  low: number
  mid: number
  high: number
}
export interface Prediction {
  total: ScoreRange | null
  rw: ScoreRange | null
  math: ScoreRange | null
  confidence: 'none' | 'low' | 'medium' | 'high'
  n_used: number
  note: string
  domains: { id: string; name: string; section: 'math' | 'rw'; n: number; expected: number; weight: number }[]
  levers: { id: string; name: string; points: number }[]
  history?: { at: number; total: number; rw: number; math: number }[]
}
export interface StudyState {
  attempts: number
  min_attempts: number
  enough_data: boolean
  has_plan: boolean
  summary: string
  ai: boolean
  done: number
  total: number
  percent: number
  finished: boolean
  current: StudyUnit | null
  units: StudyOutlineItem[]
  tips: StudyTips
  prediction: Prediction
}
export interface StudyAnswerResult extends AnswerResult {
  unit: StudyUnit
}
export interface StudyTips {
  prefs: { levels: string[]; section: 'math' | 'rw' | null; areas: string[]; max_units: number | null; summary: string; empty: boolean }
  log: { role: 'student' | 'tutor'; text: string }[]
}
export interface MissedItemData {
  question: PublicQuestion
  your_answer: string
  correct_answer: string
  skill_name: string
  reviewed: boolean
}
export interface MissedList {
  items: MissedItemData[]
  reviewed: number
  total: number
}
export interface TimeRow {
  id: string
  name: string
  section: 'math' | 'rw'
  n: number
  avg: number
  pace: number
  ratio: number
}
export interface TimingReport {
  n: number
  avg: number | null
  pace: { math: number; rw: number }
  sections: { section: 'math' | 'rw'; name: string; n: number; avg: number; pace: number; ratio: number }[]
  domains: TimeRow[]
  skills: TimeRow[]
  slowest: TimeRow[]
  difficulty: { level: string; n: number; avg: number }[]
  right_wrong: { right: number | null; wrong: number | null }
  insights: string[]
}
export interface CoachState {
  log: TutorMsg[]
  rules: { right: number; window: number; min_n: number; hard_min: number; summary: string; default: boolean }
}

export interface TutorSet {
  id: string
  title: string
  count: number
  desmos: boolean
}

export type TutorMsg =
  | { id: number; role: 'user'; text: string }
  | { id: number; role: 'assistant'; kind: 'text' | 'explanation'; text: string; earlier?: boolean }
  | { id: number; role: 'assistant'; kind: 'timing'; verdict: string; message: string; tip?: string | null }
  | { id: number; role: 'assistant'; kind: 'official'; questionId: string; result: AnswerResult }
  | { id: number; role: 'assistant'; kind: 'method'; text: string }
  | { id: number; role: 'assistant'; kind: 'offer'; questionId: string; answer: string }
  | { id: number; role: 'assistant'; kind: 'changes'; changes: string[] }
  | { id: number; role: 'assistant'; kind: 'set'; set: TutorSet }
export interface TutorReply {
  reply: string
  /** What the tutor changed, in words (plan rules, a new set). */
  changes: string[]
  sets: TutorSet[]
  /** Things the student asked for that could not be done (a set that was refused): shown as plain text, not as a change. */
  problems?: string[]
}

export type BrainOverview = {
  course: { title: string; folder: string; chars: number; skills: string[] }[]
  mine: { id: string; title: string; skill_ids: string[]; source: string; added_at: number; chars: number }[]
  skills: { id: string; name: string }[]
  memory: {
    answers: number
    accuracy: number
    weakest: { skill: string; answers: number; accuracy: number }[]
    strongest: { skill: string; answers: number; accuracy: number }[]
    why_you_miss: Record<string, number>
    plan: { now: { skill: string; stage: string } | null; instructions: string | null }
    asked_most: { skill: string; times: number }[]
    recent_questions: { at: number; kind: string; skill: string; text: string }[]
    chat_messages: number
    sets: { id: string; title: string }[]
    added_notes: unknown[]
  }
}
