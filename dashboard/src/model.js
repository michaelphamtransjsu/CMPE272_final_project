export const STATES=['queued','running','passed','failed','stalled'];
export const EMPTY_METRICS={pass_rate_pct:null,average_duration_seconds:null,average_upload_delay_seconds:null,failure_counts_by_code:{}};
export function list(body,key){if(!Array.isArray(body?.[key]))throw Error(`Invalid API response: ${key} must be an array`);return body[key]}
export function metrics(body){if(!body||typeof body!=='object'||Array.isArray(body))throw Error('Invalid metrics response');for(const k of Object.keys(EMPTY_METRICS)){if(!(k in body))throw Error(`Missing metric: ${k}`);if(k!=='failure_counts_by_code'&&body[k]!==null&&(typeof body[k]!=='number'||!Number.isFinite(body[k])))throw Error(`Invalid metric: ${k}`)}if(!body.failure_counts_by_code||typeof body.failure_counts_by_code!=='object'||Array.isArray(body.failure_counts_by_code)||Object.values(body.failure_counts_by_code).some(x=>typeof x!=='number'||!Number.isFinite(x)||x<0))throw Error('Invalid failure counts');return body}
export function duration(n){if(n===null||n===undefined||!Number.isFinite(n))return 'Unavailable';let s=Math.round(n);return s>=60?`${Math.floor(s/60)}m ${s%60}s`:`${s}s`}
export function rate(n){return n===null||n===undefined||!Number.isFinite(n)?'Unavailable':`${Number(n.toFixed(1))}%`}
export function timestamp(s){if(!s)return '—';const d=new Date(s);return Number.isNaN(+d)?String(s):d.toISOString().replace('T',' ').replace(/\.\d{3}Z$/,' UTC')}
export function ordered(events){return [...events].sort((a,b)=>Date.parse(a.reported_at)-Date.parse(b.reported_at)||String(a.event_id).localeCompare(String(b.event_id)))}
export function filterRuns(runs,query,state){const q=query.trim().toLowerCase();return runs.filter(r=>(state==='all'||r.state===state)&&[r.unit_id,r.run_id,r.step,r.state].some(v=>String(v??'').toLowerCase().includes(q)))}
export function counts(runs){return Object.fromEntries(STATES.map(s=>[s,runs.filter(r=>r.state===s).length]))}
export function isActive(alert){return alert.resolved_at==null}
export function mergeResult(previous, settled){return settled.status==='fulfilled'?{data:settled.value,error:null,updatedAt:new Date().toISOString()}:{...previous,error:settled.reason?.message||String(settled.reason)}}
