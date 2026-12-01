import runs from '../input/runs.json';import alerts from '../input/alerts.json';import mockMetrics from '../input/metrics.json';import {list,metrics,EMPTY_METRICS} from './model.js';
const histories=import.meta.glob('../input/histories/*.json',{eager:true,import:'default'});
export const baseURL=(import.meta.env.VITE_API_BASE_URL||'').trim().replace(/\/+$/,'');
export const refreshMs=Math.max(1000,Number(import.meta.env.VITE_REFRESH_MS)||5000);
export const live=!!baseURL;
export async function request(path,{scenario='normal',signal}={}){
 if(live){const response=await fetch(`${baseURL}${path}`,{signal,headers:{Accept:'application/json'},cache:'no-store'});if(!response.ok)throw Error(`HTTP ${response.status} · ${path}`);return response.json()}
 if(scenario==='offline')throw Error('Simulated API outage');
 if(scenario==='empty'){if(path==='/metrics')return EMPTY_METRICS;if(path==='/runs')return {runs:[]};if(path==='/alerts')return {alerts:[]};return {events:[]}}
 if(path==='/runs')return runs;if(path==='/alerts')return alerts;if(path==='/metrics')return mockMetrics;
 const id=decodeURIComponent(path.match(/^\/runs\/([^/]+)\/history$/)?.[1]||'');const data=histories[`../input/histories/${id}.json`];if(!data)throw Error('HTTP 404 · Run not found');return data;
}
export const getRuns=async o=>list(await request('/runs',o),'runs');
export const getAlerts=async o=>list(await request('/alerts',o),'alerts');
export const getMetrics=async o=>metrics(await request('/metrics',o));
export const getHistory=async (id,o)=>list(await request(`/runs/${encodeURIComponent(id)}/history`,o),'events');
