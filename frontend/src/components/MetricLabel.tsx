import { useId,useState,useRef,useLayoutEffect } from "react";
import { createPortal } from "react-dom";
import { Info } from "lucide-react";
import { metricDefinitions } from "../lib/metricDefinitions";

export function MetricHint({ text }: { text:string }){
 const id=useId(), ref=useRef<HTMLSpanElement>(null);
 const [open,setOpen]=useState(false);
 const [pos,setPos]=useState({left:0,top:0,above:false});
 useLayoutEffect(()=>{
  if(!open||!ref.current)return;
  const update=()=>{const r=ref.current!.getBoundingClientRect();const above=r.bottom+190>window.innerHeight&&r.top>190;setPos({left:Math.max(8,Math.min(r.left,window.innerWidth-292)),top:above?r.top-8:r.bottom+8,above});};
  update();window.addEventListener("resize",update);window.addEventListener("scroll",update,true);
  return ()=>{window.removeEventListener("resize",update);window.removeEventListener("scroll",update,true);};
 },[open]);
 return <span ref={ref} tabIndex={0} role="button" aria-label="산출 기준 보기" aria-expanded={open} aria-describedby={open?id:undefined}
   className="inline-flex align-middle ml-1 text-charcoal-400 hover:text-navy cursor-help focus:outline focus:outline-1 rounded"
   onMouseEnter={()=>setOpen(true)} onMouseLeave={()=>setOpen(false)} onFocus={()=>setOpen(true)} onBlur={()=>setOpen(false)}
   onClick={e=>{e.preventDefault();e.stopPropagation();setOpen(true);}} onKeyDown={e=>{if(e.key==="Escape"){e.stopPropagation();setOpen(false);}if(e.key==="Enter"||e.key===" "){e.preventDefault();e.stopPropagation();setOpen(v=>!v);}}}>
   <Info size={13} aria-hidden="true"/>
   {open&&createPortal(<span id={id} role="tooltip" className="fixed z-[100] pointer-events-none rounded-lg bg-navy text-white shadow-lg p-3 text-[12px] font-normal whitespace-normal leading-relaxed" style={{left:pos.left,top:pos.top,width:"min(280px, calc(100vw - 16px))",transform:pos.above?"translateY(-100%)":undefined}}><b className="block mb-1 text-gold-300">산출 기준</b>{text}</span>,document.body)}
 </span>;
}
export function MetricLabel({scope,label,extra}:{scope:string;label:string;extra?:string}){
 const info=metricDefinitions[scope]?.[label];
 return <>{label}{info&&<MetricHint text={info+(extra?" "+extra:"")}/>}</>;
}
