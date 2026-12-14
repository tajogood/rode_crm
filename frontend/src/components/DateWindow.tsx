import { defaultWindow } from "../lib/listWindow";
export default function DateWindow({value,onChange}:{value:{start:string;end:string};onChange:(v:{start:string;end:string})=>void}){
 return <div className="flex flex-wrap items-center gap-2 text-xs">
 {[7,30,90,365].map(n=><button type="button" className="btn-outline h-7" key={n} onClick={()=>onChange(defaultWindow(n))}>{n}일</button>)}
 <input aria-label="조회 시작일" className="input h-7" type="date" value={value.start} max={value.end} onChange={e=>e.target.value&&onChange({...value,start:e.target.value})}/>
 <span>~</span><input aria-label="조회 종료일" className="input h-7" type="date" value={value.end} min={value.start} onChange={e=>e.target.value&&onChange({...value,end:e.target.value})}/>
 </div>;
}
