/** 场所试选页面的接口封装：课程选项检索、试选记录、补办课位、报到名单与有效性核对。 */
import { request } from './client'

export interface Offering {
  id?: number
  offering_code: string
  课程名称: string
  venue_id?: number
  venue_code: string
  场所名称: string
  场所全称?: string
  别名?: string
  周期: string
  学习周期?: string
  开课周期?: string
  期次: string
  period_code?: string
  本期: boolean
  公开报名状态: string
  停收已办结?: boolean
  停收时间?: string
  公开名额?: number
  公开已约?: number
  makeup_total: number
  makeup_allocated: number
  makeup_remaining: number
  venue_confirmed: boolean
  current_period: boolean
  public_open: boolean
  selectable: boolean
  block_reason: string
  identity_key: string
  [key: string]: unknown
}

export interface TrialRecord {
  id: number
  trial_no: string
  课程名称: string
  offering_code: string
  venue_code: string
  场所名称: string
  场所全称?: string
  周期: string
  期次?: string
  师傅姓名: string
  徒弟姓名: string
  trial_status: string
  status?: string
  归班状态?: string
  归班校验状态?: string
  可到原场?: boolean
  补办资格?: string
  报到名单编号?: string
  创建时间?: string
  提交归班时间?: string
  备注说明?: string
  [key: string]: unknown
}

export interface RosterMember {
  ref_type: string
  ref_no: string
  name: string
  师傅姓名?: string
  凭证类型: string
  凭证编号: string
  可到原场: boolean
  到场确认: string
  allocated: boolean
  席位: string
  归班确认: string
  报到状态: string
}

export interface Roster {
  id: number
  roster_no: string
  roster_type?: string
  offering_code: string
  课程名称: string
  venue_code: string
  场所名称: string
  周期: string
  期次?: string
  operator?: string
  status: string
  出具时间?: string
  seat_total: number
  seat_allocated_after?: number
  members: RosterMember[]
  candidate_count?: number
  admitted_name?: string
  备注说明?: string
}

export interface ValidityResult {
  trial_no?: string
  valid: boolean
  identity_matches?: boolean
  message: string
  reasons: string[]
  original_option?: {
    offering_code: string
    课程名称: string
    venue_code: string
    场所名称: string
    周期: string
    期次?: string
    徒弟姓名?: string
    trial_status?: string
    报到名单编号?: string
  }
  current_offering?: Offering | null
  offering?: Offering | null
  same_name_alternatives?: Offering[]
  offering_code?: string
  selectable?: boolean
  block_reason?: string
}

export interface MakeupCandidate {
  ref_type: 'trial' | 'application'
  ref_no: string
  name: string
  master?: string
  eligible: boolean
  资格?: string
  资格依据?: string
  able_to_attend_original_venue: boolean
  trial_status?: string
  roster_no?: string
  venue?: string
  cycle?: string
  identity?: string
  evidence_type?: string
  evidence_no?: string
  application_status?: string
}

export interface MakeupCandidates {
  offering: Offering
  seat: { makeup_total: number; makeup_allocated: number; makeup_remaining: number }
  trial_candidates: MakeupCandidate[]
  application_candidates: MakeupCandidate[]
  anchor_trial_no?: string
  message: string
}

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  size: number
}

export interface Receipt<T = Record<string, unknown>> {
  ok: boolean
  message: string
  entry?: T
  roster?: Roster
}

async function parseJson<T>(response: Response): Promise<T> {
  const data = (await response.json().catch(() => ({}))) as T & { message?: string }
  if (!response.ok) {
    throw new Error(data?.message || `接口返回 ${response.status}`)
  }
  return data
}

async function getJson<T>(path: string): Promise<T> {
  const response = await request(path)
  return parseJson<T>(response)
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body ?? {}) })
  return parseJson<T>(response)
}

function toQuery(params: Record<string, string | number | boolean | undefined>): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  const text = query.toString()
  return text ? `?${text}` : ''
}

export function searchOfferings(
  filters: { course?: string; cycle?: string; venue?: string; currentOnly?: boolean; selectableOnly?: boolean },
  page: number,
  size: number,
): Promise<PageResult<Offering>> {
  return getJson<PageResult<Offering>>(`/api/venue_trial/offerings${toQuery({
    course: filters.course,
    cycle: filters.cycle,
    venue: filters.venue,
    current_only: filters.currentOnly === false ? 'false' : 'true',
    selectable_only: filters.selectableOnly ? 'true' : undefined,
    page,
    size,
  })}`)
}

export function getOffering(key: string): Promise<Offering> {
  return getJson<Offering>(`/api/venue_trial/offerings/${encodeURIComponent(key)}`)
}

export function getOfferingValidity(key: string): Promise<ValidityResult> {
  return getJson<ValidityResult>(`/api/venue_trial/offerings/${encodeURIComponent(key)}/validity`)
}

export function listTrials(params: Record<string, string> = {}): Promise<PageResult<TrialRecord>> {
  return getJson<PageResult<TrialRecord>>(`/api/venue_trial/trials${toQuery({ size: 100, ...params })}`)
}

export function getTrialValidity(trialNo: string): Promise<ValidityResult> {
  return getJson<ValidityResult>(`/api/venue_trial/trials/${encodeURIComponent(trialNo)}/validity`)
}

export function createTrial(values: Record<string, string>): Promise<Receipt<TrialRecord>> {
  return postJson<Receipt<TrialRecord>>('/api/venue_trial', { values })
}

export function runTrialAction(key: string, action: string): Promise<Receipt<TrialRecord>> {
  return postJson<Receipt<TrialRecord>>(`/api/venue_trial/trials/${encodeURIComponent(key)}/actions`, { action })
}

export function fetchMakeupCandidates(params: {
  offering_code?: string
  trial_no?: string
  course?: string
  venue?: string
  cycle?: string
  apprentice?: string
}): Promise<MakeupCandidates> {
  return getJson<MakeupCandidates>(`/api/venue_trial/makeup/candidates${toQuery(params)}`)
}

export function applyMakeup(payload: Record<string, unknown>): Promise<Receipt> {
  return postJson<Receipt>('/api/venue_trial/makeup/applications', payload)
}

export function generateRoster(payload: {
  offering_code?: string
  trial_no?: string
  course?: string
  venue?: string
  cycle?: string
  operator?: string
  admit_ref?: string
  attendance?: unknown[]
  remark?: string
}): Promise<Receipt<Roster>> {
  return postJson<Receipt<Roster>>('/api/venue_trial/makeup/roster', payload)
}

export function listRosters(): Promise<{ items: Roster[]; total: number }> {
  return getJson<{ items: Roster[]; total: number }>('/api/venue_trial/rosters')
}

export function runRosterAction(
  rosterNo: string,
  action: string,
  admitRef?: string,
): Promise<Receipt<Roster>> {
  return postJson<Receipt<Roster>>(`/api/venue_trial/rosters/${encodeURIComponent(rosterNo)}/actions`, {
    action,
    admit_ref: admitRef,
  })
}
