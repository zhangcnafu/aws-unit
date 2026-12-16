import type { Mode, Project, Route } from './api'

export const projects:Record<Project,string> = { dpackwebnew:'DpackWebNew', 'mis-uac':'MIS / UAC' }
export const modes:Record<Mode,string> = { human:'人工连接', agent:'Agent 连接' }

export const active = (r:Route) => ['已启动','启动中','检测中'].includes(r.status)

export function clientStatus(r:Route) {
  if (r.clients === null) return active(r) ? '待检测' : '—'
  return r.clients ? '已连接 · ' + r.clients : '待连接'
}

export const tone = (s:string)=>['有效','已启动'].includes(s)?'ok':
  ['启动中','检测中','刷新中','登录中','取消中'].includes(s)?'busy':
  ['启动失败','登录失败','检测失败','端口冲突','已过期'].includes(s)?'bad':'idle'
