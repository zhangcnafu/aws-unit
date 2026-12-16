<script setup lang="ts">
import { computed } from 'vue'
import { Activity, AlertCircle, Copy, Database, KeyRound, Monitor, Server } from 'lucide-vue-next'
import type { Route, State } from './api'
import { clientStatus, modes, projects, tone } from './routeDisplay'

const props = defineProps<{
  route: Route
  auth: State['auth'][Route['env']]
  offline: boolean
}>()
defineEmits<{ copyAddress: [route: Route] }>()

const startedAt = computed(() => props.route.started
  ? new Date(props.route.started * 1000).toLocaleString('zh-CN', {hour12:false})
  : '—')
const statusHint = computed(() => {
  const { status, clients } = props.route
  if (status === '已启动' && clients) return '连接数按本地 TCP 会话统计，数据库登录结果请在客户端确认。'
  if (status === '已启动') return '本地端口已就绪，等待客户端接入。'
  if (status === '启动中') return '正在准备转发，请等隧道启动后再连接。'
  if (status === '检测中') return '正在检查本地端口和客户端连接。'
  if (status === '已断开') return '隧道已停止。再次使用此地址前，请重新连接。'
  return '请先在连接列表中启动隧道，再使用本地地址。'
})
</script>

<template>
  <div class="details">
    <div class="summary">
      <span class="symbol"><Database aria-hidden="true"/></span>
      <div>
        <div class="caption">转发目标</div>
        <h2>{{route.name}}</h2>
      </div>
      <span class="environment" :class="{production:route.env==='PRD'}">
        {{route.env==='PRD'?'PRD 生产环境':'UAT 测试环境'}}
      </span>
    </div>

    <div class="local">
      <div>
        <h3><Monitor/>本地连接地址</h3>
        <code>127.0.0.1:{{route.local}}</code>
      </div>
      <button class="primary" @click="$emit('copyAddress',route)"><Copy/>复制本地地址</button>
      <p>{{route.mode==='agent'?'DBHub 数据源':'数据库客户端'}}的主机填 127.0.0.1，端口填 {{route.local}}。</p>
    </div>

    <section>
      <h3><Activity/>运行状态</h3>
      <p class="warning" v-if="offline" role="status">本机服务离线，以下为上次获取的状态。</p>
      <dl>
        <dt>隧道状态</dt>
        <dd><span class="pill" :class="tone(route.status)"><i></i>{{route.status}}</span></dd>
        <dt>客户端连接</dt>
        <dd :class="{connected:route.clients}">{{route.clients ? route.clients+' 条 TCP 连接' : clientStatus(route)}}</dd>
        <dt>启动时间</dt><dd>{{startedAt}}</dd>
      </dl>
      <div v-if="route.error" class="warning" role="alert">
        <h3><AlertCircle/>隧道异常</h3>{{route.error}}
      </div>
      <p v-else-if="!offline">{{statusHint}}</p>
    </section>

    <section>
      <h3><KeyRound/>连接配置</h3>
      <dl>
        <dt>所属项目</dt><dd>{{projects[route.project]}}</dd>
        <dt>连接类型</dt><dd>{{modes[route.mode]}}</dd>
        <dt>连接方案</dt><dd>{{route.group}}</dd>
        <dt>AWS 角色</dt><dd><code>{{auth.role}}</code></dd>
        <dt>凭证状态</dt>
        <dd><span class="pill" :class="tone(auth.status)"><i></i>{{auth.status}}</span></dd>
      </dl>
      <p v-if="auth.error" class="warning">凭证异常 · {{auth.error}}</p>
    </section>

    <section>
      <h3><Server/>远程数据库</h3>
      <dl>
        <dt>远程主机</dt><dd><code>{{route.host}}</code></dd>
        <dt>远程端口</dt><dd><code>{{route.remote}}</code></dd>
      </dl>
    </section>
  </div>
</template>

<style scoped>
.details{color:#182e35;overflow-wrap:anywhere;font-size:14px;line-height:1.5}
.summary,h3,.symbol{display:flex;align-items:center}
.summary{gap:12px;margin-bottom:18px}
.symbol{flex:none;justify-content:center;width:44px;height:44px;color:var(--green);background:#e1f5ed;border-radius:11px}
.symbol svg{width:22px;height:22px}
.caption,dt,p{color:#566e78;font-size:13px}
h2{margin:0;font-size:21px;line-height:1.3}
.environment{flex:none;margin-left:auto;padding:4px 9px;color:#0a6855;background:#e7f6ef;border-radius:6px;font-size:12px;font-weight:600}
.production{background:#fff0dc;color:#94500c}
h3{margin:0;gap:8px;font-size:15px;font-weight:600}
h3 svg{color:var(--green);width:17px;height:17px}
.local{display:flex;align-items:center;flex-wrap:wrap;gap:8px 12px;padding:15px 16px;background:#f0f9f6;border:1px solid #cce7de;border-radius:10px}
.local h3{font-size:13px;color:#176858}
.local code{display:block;margin-top:4px;color:#103f37;font-size:20px;font-weight:600}
.local button{margin-left:auto}
.local p{width:100%;margin:0}
section{padding:17px 0}
section+section{border-top:1px solid var(--line)}
section:last-child{padding-bottom:0}
dl{display:grid;grid-template-columns:90px minmax(0,1fr);gap:8px 12px;align-items:baseline;margin:12px 0 0}
dd{margin:0;font-variant-numeric:tabular-nums}
code{font:13px/1.5 Consolas,monospace;user-select:all}
p{margin:10px 0 0}
.warning{background:#fff2ed;color:#a03a22;margin-top:12px;padding:10px 12px;border-radius:7px}
.warning h3{font-size:13px;margin-bottom:4px}
.warning svg{color:inherit}
@media(max-height:810px){
  .summary{margin-bottom:10px}
  .local{padding-block:10px;row-gap:4px}
  .local code{margin-top:0}
  section{padding-block:11px}
  dl{row-gap:5px;margin-top:7px}
  p{margin-top:6px}
}
@media(max-width:390px){
  .local button{width:100%;order:1}
  .summary{gap:8px}
  dl{grid-template-columns:76px minmax(0,1fr)}
}
</style>
