export function kstDate(offset=0){return new Date(Date.now()+9*3600000+offset*86400000).toISOString().slice(0,10);}
export const defaultWindow=(days=30)=>({start:kstDate(1-days),end:kstDate()});
