<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ArrowUpRight, Copy, Database, FileText, FolderOpen, Play, RefreshCw, RotateCw, Server, Square } from 'lucide-vue-next'
import { dbhub, type DBHubAction, type DBHubState, type Route } from './api'
import { tone } from './routeDisplay'

const props = defineProps<{ routes:Route[]; offline:boolean }>()
const emit = defineEmits<{ change:[]; focusRow:[row:Route] }>()
const hub = ref<DBHubState>()
const issue = ref('')
const pending = ref(false)
const locked = computed(()=>props.offline || pending.value || !!issue.value)
const external = computed(()=>hub.value?.status==='外部服务')
const rows = computed(()=>(hub.value?.sources ?? []).map(source=>({
  ...source,
  route:props.routes.find(r=>r.project==='dpackwebnew' && r.mode==='agent' && r.local===source.port)
})))
const statusTone = computed(()=>{
  const status=hub.value?.status ?? ''
  if(external.value)return 'busy'
  return ['异常退出','无响应'].includes(status) ? 'bad' : tone(status)
})
let timer:number
let sequence=0
async function load(action?:DBHubAction, silent=false){
  if(pending.value)return
  const n=++sequence
  if(!silent)pending.value=true
  try{
    const result=await dbhub(action)
    if(n!==sequence)return
    hub.value=result
    issue.value=''
    if(action)emit('change')
  }catch(e){
    if(n===sequence){
      const message=e instanceof Error ? e.message : '无法读取 DBHub 状态'
      if(action)ElMessage.error(message)
      else issue.value=message
    }
  }finally{
    if(!silent)pending.value=false
  }
}
onMounted(()=>{load(); timer=window.setInterval(()=>load(undefined,true),2000)})
onUnmounted(()=>clearInterval(timer))
async function copy(url:string){
  try{await navigator.clipboard.writeText(url); ElMessage.success('MCP 地址已复制')}
  catch{ElMessage.warning('请手动复制 '+url)}
}
</script>

<template>
  <header>
    <h1>DpackWebNew · DBHub MCP</h1>
    <button class="sync" :disabled="pending" @click="load()"><RefreshCw/>刷新状态</button>
  </header>
  <div v-if="offline || issue" role="alert" class="alert">{{offline?'无法连接本机服务，当前状态可能已过时。':issue}}</div>
  <template v-if="hub">
    <section class="summary">
      <article>
        <div class="heading">
          <span class="badge"><Server/></span>
          <div>
            <strong>HTTP 服务</strong>
            <span class="pill" :class="statusTone" role="status"><i/>{{hub.status}}</span>
            <div class="muted" v-if="hub.started">PID {{hub.pid}} · {{new Date(hub.started*1000).toLocaleTimeString('zh-CN',{hour12:false})}} 启动</div>
            <div class="muted" v-else>Streamable HTTP · 仅本机访问</div>
          </div>
        </div>
        <div class="endpoint">
          <span class="muted">MCP 地址</span>
          <button class="address" title="复制 MCP 地址" @click="copy(hub.url)">{{hub.url}}<Copy/></button>
        </div>
        <p v-if="external">已有外部服务通过健康检查。请核对其配置，并在原启动位置管理该服务。</p>
        <p v-else-if="hub.error" class="error" role="alert">{{hub.error}}</p>
        <p v-else-if="hub.status==='启动中'">正在等待 /healthz 返回 200 和 OK…</p>
        <p v-else-if="hub.status==='已启动'">HTTP 健康检查通过。数据库登录结果请在 MCP 客户端验证。</p>
        <p v-else>请先连接需要的 Agent 隧道。启动服务不会自动连接数据库隧道。</p>
        <div class="actions">
          <template v-if="hub.managed">
            <button v-if="hub.status!=='启动中'" class="primary" :disabled="locked || !!hub.configError || !!hub.commandError"
              @click="load('restart')"><RotateCw/>重启服务</button>
            <button class="halt" :disabled="locked" @click="load('stop')">
              <Square/>{{hub.status==='启动中'?'取消启动':'停止服务'}}
            </button>
          </template>
          <button v-else class="primary" :disabled="locked || external || hub.status==='端口冲突' || !!hub.configError || !!hub.commandError"
            @click="load('start')"><Play/>启动服务</button>
        </div>
      </article>
      <article>
        <div class="heading"><FileText/><strong>项目配置</strong>
          <button class="link" :disabled="locked" @click="load('open-folder')"><FolderOpen/>打开配置目录</button>
        </div>
        <dl>
          <dt>运行目录</dt><dd><code>{{hub.directory}}</code></dd>
          <dt>配置文件</dt><dd>{{hub.config}} · {{hub.configError?'不可用':'已读取'}}</dd>
          <dt>环境变量</dt><dd>.env · {{hub.env?'已找到':'未找到，请核对变量来源'}}</dd>
          <dt>运行环境</dt><dd v-if="hub.commandError" class="error">内置环境不可用</dd>
          <dd v-else>内置 · Node.js v{{hub.nodeVersion}} · DBHub v{{hub.dbhubVersion}}</dd>
        </dl>
      </article>
    </section>
    <div v-if="hub.commandError || hub.configError || hub.changed" class="alert" role="alert">
      <div v-if="hub.configError">{{hub.configError}}</div>
      <div v-if="hub.commandError">{{hub.commandError}}</div>
      <div v-if="hub.changed">配置文件已变更。下方显示磁盘上的配置，点击「重启服务」后生效。</div>
    </div>
    <section class="panel">
      <div class="logtitle"><Database/>数据源<span class="muted">{{rows.length}} 个数据源 · {{hub.tools}} 个工具</span></div>
      <table>
        <thead><tr><th>数据源 ID</th><th>本地端口</th><th>Agent 隧道</th><th>隧道状态</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-if="!rows.length"><td class="empty" colspan="5">未读取到数据源，请检查 DBHub.toml。</td></tr>
          <tr v-for="row in rows" :key="row.id">
            <td>{{row.id}}</td><td><code>{{row.port ?? (row.dsn?'DSN 已隐藏':'—')}}</code></td>
            <td>{{row.route ? row.route.env+' · '+row.route.name : row.port?'未匹配':'—'}}</td>
            <td><span v-if="row.route" class="pill" :class="tone(row.route.status)"><i/>{{row.route.status}}</span>
              <span v-else class="muted">—</span></td>
            <td><button v-if="row.route" class="link" @click="emit('focusRow',row.route)">查看转发<ArrowUpRight/></button>
              <span v-else class="muted">—</span></td>
          </tr>
        </tbody>
      </table>
      <div class="note">按本地端口匹配 DpackWebNew 的 Agent 连接。停止 DBHub 会断开 MCP 客户端，已有隧道继续运行。</div>
    </section>
  </template>
  <div v-else-if="!issue && !offline" class="muted">正在读取 DBHub 配置…</div>
</template>

<style scoped>
.summary{display:grid;grid-template-columns:1.2fr 1fr;gap:18px}
article{min-width:0;display:flex;flex-direction:column;gap:14px}
.heading,.endpoint{display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.heading>svg{color:var(--green);width:19px;height:19px}
.heading button{margin-left:auto}
.actions{display:flex;gap:10px;margin-top:auto}
.halt{color:#aa3924;border-color:#ecd2cc}
.endpoint{padding:5px 12px;background:#f4f8f8;border-radius:7px;gap:4px 10px}
.address{color:var(--green);font-size:14px}
p,dl{margin:0;font-size:13px}
p:not(.error),dt{color:var(--muted)}
dl{display:grid;grid-template-columns:auto 1fr;gap:7px 18px}
dd{margin:0;overflow-wrap:anywhere}
code{font:13px Consolas,monospace}
.logtitle{padding-block:15px}
.logtitle span{font-weight:400;margin-left:auto}
th:first-child,td:first-child{width:30%;padding-left:20px}
td{height:47px;padding-block:6px}
td:first-child{font-weight:500;white-space:normal;overflow-wrap:anywhere}
td .link{height:30px}
@media(max-width:1100px){.summary{gap:12px;grid-template-columns:1.35fr 1fr}article{padding:14px}.badge{display:none}.address{font-size:13px}dl{column-gap:10px}}
@media(max-width:840px){.summary{grid-template-columns:1fr}}
</style>
