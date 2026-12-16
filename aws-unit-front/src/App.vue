<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ElDrawer, ElMessage } from 'element-plus'
import { Activity, ArrowRight, Bot, Cable, ChevronDown, CircleHelp, ClipboardList, Copy, Database, FileText,
  Folder, KeyRound, LayoutGrid, Link2, Monitor, MonitorUp, Network, RefreshCw, Server, Settings2, Unplug, Zap } from 'lucide-vue-next'
import { request, type Env, type Mode, type Project, type Route, type State } from './api'
import ConnectionDetails from './ConnectionDetails.vue'
import DBHubPage from './DBHubPage.vue'
import { active, clientStatus, modes, projects, tone } from './routeDisplay'

const state = ref<State>()
const expanded = ref<Record<Project,boolean>>({ dpackwebnew:true, 'mis-uac':true })
type View = Pick<Route, 'project' | 'mode'>
const view = ref<View>({project:'dpackwebnew', mode:'human'})
const showHub = ref(false)
const matches = (r:View, project:Project, mode:Mode)=>r.project===project && r.mode===mode
const routeLabel = (r:View)=>projects[r.project]+' · '+modes[r.mode]
const env = ref<Env>('UAT')
const group = ref('')
const environments:Env[] = ['UAT','PRD']
const drawer = ref('')
const selected = ref<string[]>([])
const detailId = ref('')
const details = computed(()=>state.value?.routes.find(r=>r.id===detailId.value))
const offline = ref(false)
const updating = ref(false)
const clock = ref(Date.now())
const format = (time:number) => new Date(time).toLocaleTimeString('zh-CN',{hour12:false})
const scope = computed(()=>state.value?.routes.filter(r=>matches(r,view.value.project,view.value.mode) && r.env===env.value) || [])
const groups = computed(()=>[...new Set(scope.value.map(r=>r.group))].sort((a,b)=>priority(a)-priority(b)))
function priority(name:string){
  if(matches(view.value,'dpackwebnew','human') && env.value==='UAT' && name==='可编辑端点')return -1
  return ['默认','只读端点'].includes(name)?0:1
}
const rows = computed(()=>scope.value.filter(r=>r.group===group.value).sort((a,b)=>a.local-b.local))
const running = computed(()=>state.value?.routes.filter(active) || [])
const liveCount = (project:Project, mode:Mode)=>running.value.filter(r=>matches(r,project,mode)).length
const currentLive = computed(()=>rows.value.filter(active))
const allChecked = computed(()=>rows.value.length>0 && selected.value.length===rows.value.length)
const busy = (s:string)=>['登录中','取消中','刷新中','检测中'].includes(s)
const loginPending = computed(()=>Object.values(state.value?.auth ?? {}).some(item=>['登录中','取消中','刷新中'].includes(item.status)))
function openDetails(row:Route){
  detailId.value=row.id
  drawer.value='连接详情'
}
function remaining(value:string){
  const min=Math.ceil((Date.parse(value)-clock.value)/60000)
  if(min<=0)return '已到期，请重新检测'
  return '剩余 '+ Math.floor(min/60)+' 小时 '+ min%60 +' 分钟'
}
function focusRow(row:Route){
  showHub.value=false
  view.value={project:row.project, mode:row.mode}
  expanded.value[row.project]=true
  env.value=row.env
  group.value=row.group
  drawer.value=''
}
watch([view,env,()=>groups.value.join('|')],()=>{
  if(!groups.value.includes(group.value))group.value=groups.value[0]||''
},{immediate:true,flush:'sync'})
watch([view,env,group],()=>selected.value=[])
let seq=0
let timer:number
async function refresh(path='state',ids?:string[]){
  if(updating.value && path==='state')return
  const n=++seq
  if(path!=='state')updating.value=true
  try{
    const next=await request(path,ids)
    if(next.notice)ElMessage.success(next.notice)
    if(n===seq){state.value=next; offline.value=false; clock.value=Date.now()}
  }catch(e){
    if(path==='state'){if(n===seq)offline.value=true}
    else ElMessage.error(e instanceof Error?e.message:'请求失败')
  }finally{if(path!=='state')updating.value=false}
}
onMounted(()=>{refresh();timer=window.setInterval(()=>refresh(),1800)})
onUnmounted(()=>clearInterval(timer))
function operate(action:string,list:Route[]){
  if(list.length)refresh('tunnels/'+action,list.map(r=>r.id))
}
async function copy(r:Route){
  try{await navigator.clipboard.writeText('127.0.0.1:'+r.local);ElMessage.success('本地地址已复制')}
  catch{ElMessage.warning('请手动复制 127.0.0.1:'+r.local)}
}
</script>

<template>
  <aside>
    <div class="brand"><span class="mark"><Cable :size="24"/></span>AWS Unite</div>
    <div class="label">数据库转发</div>
    <nav aria-label="项目连接">
      <template v-for="(name,project) in projects" :key="project">
        <button class="project" :aria-expanded="expanded[project]" :aria-controls="project+'-nav'" @click="expanded[project]=!expanded[project]">
          <Folder/>{{name}}<ChevronDown class="caret"/>
        </button>
        <div v-show="expanded[project]" :id="project+'-nav'" class="projectModes" role="group" :aria-label="name">
          <button v-for="(title,mode) in modes" :key="mode" :class="{chosen:!showHub && matches(view,project,mode)}"
            :aria-current="!showHub && matches(view,project,mode)?'page':undefined" @click="showHub=false; view={project,mode}">
            <Monitor v-if="mode==='human'"/><Bot v-else/>{{title}}<b>{{liveCount(project,mode)}}</b>
          </button>
          <button v-if="project==='dpackwebnew'" class="hubNav" :class="{chosen:showHub}" :aria-current="showHub?'page':undefined"
            @click="showHub=true"><Server/>DBHub MCP
            <b v-if="state && !offline && ['启动中','已启动','无响应'].includes(state.dbhub)">{{state.dbhub}}</b>
          </button>
          <button v-else disabled title="MIS / UAC 的 DBHub MCP 尚未配置"><Server/>DBHub MCP<b>待配置</b></button>
        </div>
      </template>
    </nav>
    <div class="label">管理</div>
    <button @click="drawer='运行中的隧道'"><Network/>运行中的隧道<b>{{ running.length }}</b></button>
    <button @click="drawer='活动日志'"><ClipboardList/>活动日志</button>
    <button @click="drawer='连接配置'"><Settings2/>连接配置</button>
    <button :disabled="!state||offline||updating" title="在当前用户的桌面创建或更新 AWS Unite 快捷方式"
      @click="refresh('shortcuts/desktop')"><MonitorUp/>创建桌面快捷方式</button>
    <button :disabled="!state||offline||updating" title="在当前用户的开始菜单中创建或更新 AWS Unite 快捷方式"
      @click="refresh('shortcuts/start-menu')"><LayoutGrid/>加入开始菜单</button>
    <div class="bottom">
      <button @click="drawer='使用帮助'"><CircleHelp/>使用帮助</button>
      <div class="ready"><i :class="offline?'bad':state?'ok':'idle'"></i>{{ offline?'服务离线':state?'本机服务在线':'正在启动' }}<small>v0.1</small></div>
    </div>
  </aside>
  <main v-if="showHub">
    <DBHubPage :offline="offline" :routes="state?.routes ?? []" @change="refresh()" @focus-row="focusRow"/>
  </main>
  <main v-else>
    <header><h1>{{routeLabel(view)}}</h1>
      <span class="muted">{{view.mode==='human'?'数据库客户端':'DBHub'}} · 本地端口转发</span>
      <button class="sync" @click="refresh()"><RefreshCw/>{{offline?'重新连接':'刷新状态'}}</button>
    </header>
    <div v-if="offline" class="alert">无法连接本机服务，当前状态可能已过时。请检查后端是否已启动。</div>
    <template v-if="state">
      <section class="identity">
        <article v-for="key in environments" :key="key">
          <div class="credential">
            <span class="badge" :class="key"><KeyRound/></span>
            <div><strong>{{key}} 凭证</strong><span class="pill" :class="tone(state.auth[key].status)"><i></i>{{state.auth[key].status}}</span>
              <div class="sub">{{state.auth[key].role}}</div>
            </div>
          </div>
          <div class="credentialActions">
            <button v-if="state.auth[key].status==='登录中'" :disabled="offline||updating" @click="refresh('auth/'+key+'/cancel')">取消登录</button>
            <button v-else :disabled="offline||updating||loginPending||busy(state.auth[key].status)" @click="refresh('auth/'+key+'/login')">{{['已取消','登录失败','已过期'].includes(state.auth[key].status)?'重新登录':'登录 / 刷新凭证'}}</button>
            <button class="link" :disabled="offline||busy(state.auth[key].status)" @click="refresh('auth/'+key+'/check')">检测状态</button>
          </div>
          <div class="authHint" v-if="state.auth[key].status==='登录中'">请在浏览器中授权。若已关闭页面，点「取消登录」后重试。</div>
          <div class="authHint" v-else-if="state.auth[key].status==='已取消'">已停止等待授权，原有凭证未修改。</div>
          <div class="authHint" v-else-if="state.auth[key].status==='取消中'">正在结束本次登录…</div>
          <div class="authHint error" v-else-if="state.auth[key].error">{{state.auth[key].error}}</div>
          <div class="authHint" v-else-if="state.auth[key].checked">
            {{state.auth[key].expires ? remaining(state.auth[key].expires!) : '上次检测 '+format(state.auth[key].checked!*1000)}}
          </div>
        </article>
      </section>
      <div v-if="Object.values(state.deps).includes(false)" class="alert">缺少运行依赖，请在「连接配置」中查看。</div>
      <section class="panel">
        <div class="tools">
          <div class="switch"><button v-for="key in environments" :key="key" :class="{on:key===env}" @click="env=key">{{key}}</button></div>
          <label class="select" v-if="groups.length>1"><select v-model="group" aria-label="连接方案"><option v-for="g in groups" :key="g">{{g}}</option></select><ChevronDown/></label>
          <div class="right">
            <button v-if="selected.length" :disabled="offline||updating" @click="operate('start', rows.filter(r=>selected.includes(r.id)))">连接所选 ({{selected.length}})</button>
            <button v-else title="检查托管进程和本地监听" :disabled="offline||!rows.length" @click="operate('check',rows)"><Activity/>检测连接</button>
            <button :disabled="offline||!currentLive.length||updating" @click="operate('stop',currentLive)">断开本组</button>
            <button class="primary" :disabled="offline||!rows.length||updating||currentLive.length===rows.length" @click="operate('start',rows)"><Zap/>一键连接 {{env}}</button>
          </div>
        </div>
        <table>
          <thead><tr><th><input type="checkbox" aria-label="全选" :disabled="!rows.length" :checked="allChecked" @change="selected=allChecked?[]:rows.map(r=>r.id)"/></th><th>转发目标</th><th>本地地址</th><th>隧道状态</th><th>客户端</th><th>操作</th></tr></thead>
          <tbody>
            <tr v-if="!rows.length"><td colspan="6" class="empty">当前项目未配置 {{env}} 连接，请更新 connections.local.json 后重启。</td></tr>
            <tr v-for="row in rows" :key="row.id">
              <td><input v-model="selected" type="checkbox" :value="row.id" :aria-label="row.name"/></td>
              <td><button class="name" @click="openDetails(row)"><Database/>{{row.name}}</button></td>
              <td><button class="address" title="复制本地地址" @click="copy(row)">127.0.0.1:{{row.local}} <Copy/></button></td>
              <td><span class="pill" :class="tone(row.status)" :title="row.error"><i></i>{{row.status}}</span></td>
              <td><span :class="row.clients?'connected':'muted'">{{clientStatus(row)}}</span></td>
              <td>
                <div class="rowActions">
                  <button :class="active(row)?'stop':'link'" :disabled="offline||updating" @click="operate(active(row)?'stop':'start',[row])">
                    <Unplug v-if="active(row)"/><Link2 v-else/><span>{{row.status==='启动中'?'取消':active(row)?'断开':'连接'}}</span>
                  </button>
                  <button class="detailsButton" aria-haspopup="dialog" :aria-label="'查看 '+row.name+' 的连接详情'" @click="openDetails(row)">
                    <FileText/><span>详情</span>
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        <div class="note"><span>{{currentLive.length}} / {{rows.length}} 条运行中</span>{{view.project==='mis-uac'?(env==='UAT'?'MIS 和 UAC 共用 STG RDS，各端口可独立启停。':'MIS 和 UAC 分别连接不同的生产 RDS。'):'仅操作当前项目、模块、环境和连接方案。'}} 已连接表示本地 TCP 连接，数据库登录结果请在客户端查看。</div>
      </section>
      <section class="panel logs">
        <div class="logtitle"><Activity/>最近活动<button class="link" @click="drawer='活动日志'">全部日志 <ArrowRight/></button></div>
        <div class="log" v-for="(item,i) in state.logs.slice(0,4)" :key="i"><time>{{item.time}}</time><b>{{item.name}}</b><span :class="{error:item.level==='error'}">{{item.message}}</span></div>
      </section>
    </template>
    <div v-else-if="!offline" class="loading">正在读取本机配置…</div>
  </main>
  <ElDrawer v-if="state" :model-value="!!drawer" :title="drawer" size="min(480px, 100vw)" @close="drawer=''">
    <template v-if="drawer==='活动日志'"><div class="log" v-for="(item,i) in state.logs" :key="i"><time>{{item.time}}</time><b>{{item.name}}</b><span :class="{error:item.level==='error'}">{{item.message}}</span></div></template>
    <ConnectionDetails v-if="drawer==='连接详情'&&details" :route="details"
      :auth="state.auth[details.env]" :offline="offline" @copy-address="copy"/>
    <template v-if="drawer==='运行中的隧道'">
      <p v-if="!running.length">当前没有运行中的隧道。</p>
      <div class="running" v-for="row in running" :key="row.id">
        <button class="link" @click="focusRow(row)">{{row.project==='mis-uac'?row.name:'DpackWebNew'}} · {{row.mode==='human'?'人工':'Agent'}} · {{row.env}} · {{row.local}}</button>
        {{row.status}}<button :disabled="offline" @click="operate('stop',[row])">断开</button>
      </div>
    </template>
    <template v-if="drawer==='连接配置'">
      <h2>运行依赖</h2><p v-for="(exists,name) in state.deps" :key="name">{{name}} · {{exists?'已安装':'未找到，请安装并加入 PATH'}}</p>
      <h2>本机配置</h2><p>编辑程序目录下的 config/connections.local.json 后重启。凭证由 AWS CLI 获取，保存在当前用户的 AWS 凭证文件中。</p>
      <h2>转发方案</h2><p v-for="r in state.routes" :key="r.id">{{routeLabel(r)}} · {{r.env}} · {{r.group}} · {{r.name}} → {{r.local}}</p>
    </template>
    <template v-if="drawer==='使用帮助'">
      <h2>1. 检测凭证</h2><p>选择相应环境的「检测状态」。如需刷新，点击「登录 / 刷新凭证」，在浏览器中授权并等待身份校验。若提前关闭授权页，点击「取消登录」，再点「重新登录」。</p>
      <h2>2. 选择连接</h2><p>展开 DpackWebNew 或 MIS / UAC，选择人工连接或 Agent 连接。两种连接使用独立端口。切换项目、模块、环境或方案会保留已有隧道。同一端口上切换端点前，请先断开原连接。</p>
      <h2>3. 使用本地地址</h2><p>点击地址即可复制。已启动表示本地监听就绪，已连接表示出现 TCP 连接。数据库认证由客户端完成。</p>
      <h2>4. DBHub MCP</h2><p>按需连接 Agent 隧道，再到「DpackWebNew → DBHub MCP」核对本机配置，启动服务并复制 MCP 地址。HTTP 服务就绪后仍需在客户端验证数据库连接。</p>
      <h2>5. 退出</h2><p>桌面窗口关闭后会收起至托盘。托盘「退出」会停止本应用启动的 DBHub 和所有托管隧道。</p>
      <h2>6. 快捷方式</h2><p>在「管理」中选择「创建桌面快捷方式」或「加入开始菜单」。快捷方式仅对当前用户生效。移动程序目录后，请从新位置启动，再点击对应按钮更新。</p>
    </template>
  </ElDrawer>
</template>
