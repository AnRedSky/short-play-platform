import { http } from '../../api/client'
import { apiDownload } from '../../api'
import type { Row } from '../types.ts'
import { projectRef } from '../projects/registry'
import { videoApi } from '../video'

/** 导演域：镜头契约与生成任务发起 */
export const directorApi = {
  /** 镜头清单按项目收口：两个数据源共用项目级聚合路径。 */
  shots: (project: string, limit = 60) =>
    http.list<Row>(`/projects/${projectRef(project)}/shots`, { limit }),
  /** 生成任务统一走视频域：项目级路径、能力族映射与幂等键只保留一处。 */
  createTask: (payload: Record<string, unknown>) => videoApi.createTask(payload),
  /** 固化前预告：齐备度、逐镜缺失项与集内时长偏差，与固化准入同源。 */
  planReadiness: (storyboard: string) =>
    http.get<Row>(`/storyboards/${storyboard}/readiness`),
  /** 齐备度清单导出：一镜一行，缺失项合并成一列。 */
  exportReadiness: (storyboard: string, signal?: AbortSignal) =>
    apiDownload(`/storyboards/${encodeURIComponent(storyboard)}/readiness/export`, { signal }),
  /** 固化一次计划版本：后端校验镜头契约齐备，固化后同一版本不可再改。 */
  freezePlan: (storyboard: string) =>
    http.post<Row>(`/storyboards/${storyboard}/freeze`, {}),
  /** 以已固化版本派生下一版：只复制镜头与契约，不复制任务。 */
  clonePlanVersion: (storyboard: string) =>
    http.post<Row>(`/storyboards/${storyboard}/versions`, {}),
  /** 对比同集两个计划版本：镜头与契约的增删改由后端计算。 */
  diffPlan: (storyboard: string, base: string) =>
    http.get<Row>(`/storyboards/${storyboard}/diff`, { base }),
  /** 给缺契约的镜头批量补草稿：优先沿用同集上一版同镜头号载荷。 */
  backfillContracts: (storyboard: string) =>
    http.post<Row>(`/storyboards/${storyboard}/contracts/backfill`, {}),
  /** 对已固化版本申请解冻：理由落库，等有管理权限的人审批。 */
  requestUnfreeze: (storyboard: string, reason: string) =>
    http.post<Row>(`/storyboards/${storyboard}/unfreeze-requests`, { reason }),
  /** 审批解冻：通过清空固化事件，驳回保留固化。 */
  decideUnfreeze: (requestId: string, approve: boolean, note: string) =>
    http.post<Row>(`/storyboard-unfreeze-requests/${requestId}/decision`, { approve, note }),
  /** 镜头候选：按镜头取所有生成产物，可入库与可选中由后端判定。 */
  candidates: (shotRecordId: string) =>
    http.list<Row>(`/shots/${encodeURIComponent(shotRecordId)}/candidates`),
  /** 选中候选：同一产物重复选中按幂等成功返回。 */
  selectCandidate: (shotRecordId: string, taskId: string) =>
    http.post<Row>(`/shots/${encodeURIComponent(shotRecordId)}/candidates/${encodeURIComponent(taskId)}/select`, {}),
}
