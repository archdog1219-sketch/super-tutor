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
  /** The picture can be shown as a stem plus four answer rows (`bankPartUrl`). */
  choice_images?: boolean
  skill_name?: string
  domain_name?: string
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
export interface AnswerResult {
  attempt_id?: string
  correct: boolean
  correct_answer: string
  rationale_text?: string | null
  rationale_image?: boolean
}
export interface Explanation {
  text: string
  model: string
  cached: boolean
}
export interface PlanItem {
  skill_id: string
  reason: string
  target_questions: number
}
export interface StudyPlan {
  summary: string
  focus: PlanItem[]
  generated_for: string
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
}
export interface RoadmapArea {
  id: string
  name: string
  section: string
  status: AreaStatus
  current_skill: string | null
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
}
export interface MistakeSummary {
  by_reason: Record<string, number>
  by_domain: Record<string, Record<string, number>>
  untagged: number
  reasons: Record<string, string>
}

export type ProviderId = 'claude_code' | 'anthropic' | 'openai' | 'gemini'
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
export interface LlmView {
  /** What is already on this computer: a signed-in Claude Code, and any saved API keys. */
  found: ProviderId[]
  recommended: ProviderId | null
  provider: ProviderId
  pin_tier: Tier | null
  providers: ProviderInfo[]
  claude: ClaudeStatus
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
