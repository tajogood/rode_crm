from datetime import date, datetime, timedelta, time
from fastapi import HTTPException
from app.api.common import KST

def bounds(start=None,end=None,days=30):
    today=datetime.now(KST).date()
    end=end or today
    start=start or end-timedelta(days=days-1)
    if not 0 <= (end-start).days < 366:
        raise HTTPException(400,"조회 기간은 최대 366일입니다.")
    return datetime.combine(start,time.min,KST),datetime.combine(end+timedelta(days=1),time.min,KST)

def pagination(page,size):
    if page<1 or not 1<=size<=100:
        raise HTTPException(422,"페이지는 1 이상, 페이지 크기는 1~100입니다.")
