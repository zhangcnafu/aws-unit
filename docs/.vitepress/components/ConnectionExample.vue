<script setup lang="ts">
import { computed, ref } from 'vue'

const project = ref('DpackWebNew')
const mode = ref('人工连接')
const production = ref(false)
const rows = computed(() => {
  if (project.value === 'MIS / UAC') {
    const first = (production.value ? 35433 : 35435) + (mode.value === 'Agent 连接' ? 10000 : 0)
    return ['MIS', 'UAC'].map((name, index) => ({ name, port: first + index }))
  }
  if (!production.value && mode.value === '人工连接') {
    return [15435, 15436, 15437].map(port => ({ name: 'UAT · ' + port, port }))
  }
  const first = mode.value === '人工连接' ? 15432 : production.value ? 25432 : 25435
  return ['SD', 'MD', 'YIMM'].map((name, index) => ({ name, port: first + index }))
})
const key = (port: number) => String(port)
const sessions = ref<Record<string, number>>({})
const clients = (port: number) => sessions.value[key(port)]
function setGroup(on: boolean) {
  for (const row of rows.value) {
    if (on) sessions.value[key(row.port)] ??= 0
    else delete sessions.value[key(row.port)]
  }
}
</script>

<template>
  <section class="demo" aria-label="连接范围交互示例">
    <div class="bar">
      <strong>本地转发示例</strong>
      <span aria-live="polite">全部模块共 {{ Object.keys(sessions).length }} 条运行中</span>
    </div>
    <div class="controls">
      <div role="group" aria-label="项目">
        <button v-for="item in ['DpackWebNew','MIS / UAC']" :key="item" :aria-pressed="project===item" @click="project=item">{{item}}</button>
      </div>
      <div role="group" aria-label="连接模块">
        <button v-for="item in ['人工连接','Agent 连接']" :key="item" :aria-pressed="mode===item" @click="mode=item">{{item}}</button>
      </div>
      <div role="group" aria-label="环境">
        <button :aria-pressed="!production" @click="production = false">UAT</button>
        <button :aria-pressed="production" @click="production = true">PRD</button>
      </div>
    </div>
    <div class="controls">
      <button class="start" @click="setGroup(true)">一键连接 {{ production ? 'PRD' : 'UAT' }}</button>
      <button @click="setGroup(false)">断开本组</button>
      <button @click="sessions = {}">重置示例</button>
    </div>
    <div class="scroll">
      <table aria-live="polite">
        <thead><tr><th>转发目标</th><th>本地端口</th><th>隧道状态</th><th>客户端</th><th>模拟操作</th></tr></thead>
        <tbody><tr v-for="r in rows" :key="r.port">
          <td>{{ r.name }}</td><td>{{ r.port }}</td>
          <td :class="{ live: clients(r.port) != null }">{{ clients(r.port) == null ? '待连接' : '已启动' }}</td>
          <td>{{ clients(r.port) == null ? '—' : clients(r.port) ? '已连接 · 1' : '待连接' }}</td>
          <td><button :disabled="clients(r.port) == null" @click="sessions[key(r.port)] = clients(r.port) ? 0 : 1">{{ clients(r.port) ? '客户端离开' : '客户端接入' }}</button></td>
        </tr></tbody>
      </table>
    </div>
  </section>
</template>

<style scoped>
.demo{padding:16px;border:1px solid var(--vp-c-divider);border-radius:12px;background:var(--vp-c-bg-soft);font-size:14px}
.bar,.controls,.controls>div{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.bar,.controls{margin-bottom:12px}
.bar{justify-content:space-between}
.bar span{color:var(--vp-c-text-2);font-size:13px}
.controls>div:first-child{margin-right:12px}
.demo button{font:inherit;background:var(--vp-c-bg);color:var(--vp-c-text-1);padding:4px 10px;border:1px solid var(--vp-c-divider);border-radius:6px}
.demo button:focus-visible,.demo button:hover:not(:disabled){outline:2px solid var(--vp-c-brand-1);outline-offset:1px}
.demo button[aria-pressed=true]{background:var(--vp-c-brand-soft);color:var(--vp-c-brand-1);border-color:currentColor}
.demo .start{background:var(--vp-c-brand-3);color:white}
.demo button:disabled{opacity:.5;cursor:default}
.scroll{overflow:auto}
.demo table{display:table;margin:0;width:100%;white-space:nowrap}
.demo th,.demo td{padding:7px 9px;font-size:13px}
.live{color:var(--vp-c-green-1);font-weight:600}
</style>
