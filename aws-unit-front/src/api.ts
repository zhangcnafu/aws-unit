export type Env = 'UAT' | 'PRD'
export type Mode = 'human' | 'agent'
export type Project = 'dpackwebnew' | 'mis-uac'
export type Route = {
  id:string; project:Project; mode:Mode; env:Env; name:string; group:string; host:string; local:number
  remote:number; clients:number|null; status:string; started:number|null; error:string
}
export type State = {
  notice?:string
  auth:Record<Env,{status:string; role:string; expires:string|null; checked:number|null; error:string}>
  routes:Route[]
  deps:Record<string,boolean>
  logs:{time:string; name:string; message:string; level:string}[]
}

const session = location.hash.slice(1) || sessionStorage.getItem('unite') || 'development'
if (location.hash) {
  sessionStorage.setItem('unite',session)
  history.replaceState(null,'',location.pathname)
}
export async function request(path='state', ids?:string[]):Promise<State> {
  const response = await fetch('/api/' + path, {
    method: path==='state' ? 'GET':'POST',
    headers: {'Content-Type':'application/json','X-Unite':session},
    body:ids ? JSON.stringify({ids}):undefined,
    signal:AbortSignal.timeout(15000)
  })
  const data = await response.json()
  if (!response.ok) throw new Error(typeof data.detail==='string' ? data.detail : '操作失败')
  return data
}
