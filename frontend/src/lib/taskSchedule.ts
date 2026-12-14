export const DAY_MS=86400000;
// Calendar day indices in Korea, independent of browser time zone and DST.
export function koreaDay(value:string|null|undefined):number|null{
  if(!value)return null;
  const ms=Date.parse(value);
  return Number.isFinite(ms)?Math.floor((ms+9*3600000)/DAY_MS):null;
}
export function dayLabel(day:number){return new Date(day*DAY_MS).toISOString().slice(0,10);}
export function scheduleSpan(task:{start_at?:string|null;due_at?:string|null},first:number,days:number){
  const start=koreaDay(task.start_at),due=koreaDay(task.due_at);
  if(start===null&&due===null)return {kind:"unscheduled" as const};
  if(start!==null&&due!==null&&start>due)return {kind:"invalid" as const};
  const a=start??due!,b=due??start!;
  const last=first+days-1;
  if(b<first||a>last)return {kind:"outside" as const};
  return {kind:"visible" as const,left:Math.max(a,first)-first,
    length:Math.min(b,last)-Math.max(a,first)+1,
    milestone:start===null||due===null,clippedLeft:a<first,clippedRight:b>last};
}
