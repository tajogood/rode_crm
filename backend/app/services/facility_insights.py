"""Hourly available/occupied capacity. Intervals are half-open [start, end)."""
from datetime import datetime, time, timedelta

def union(intervals):
    merged = []
    for a, b in sorted(intervals):
        if b <= a:
            continue
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged

def clipped(intervals, start, end):
    return union((max(a, start), min(b, end)) for a, b in intervals if a < end and b > start)

def minutes(intervals):
    return sum((b-a).total_seconds()/60 for a,b in intervals)

def slot_capacity(bookings, closures, start, end):
    blocked = clipped(closures, start, end)
    occupied = clipped(bookings, start, end)
    available = (end-start).total_seconds()/60 - minutes(blocked)
    overlap = sum(minutes(clipped(blocked, a,b)) for a,b in occupied)
    used = minutes(occupied) - overlap
    return max(0, available), max(0, used)

def rate(used, available):
    return round(100*used/available, 1) if available > 0 else None

def calculate(facilities, reservations, closures, receipts, start, end):
    """Inputs are row dictionaries; receipts are by transaction date, not booking date."""
    heat = {(d,h): [0.,0.] for d in range(1,8) for h in range(24)}
    result = []
    for f in facilities:
        fid = f["id"]
        active = [(r["start_at"],r["end_at"]) for r in reservations if r["facility_id"]==fid]
        closed = [(r["start_at"],r["end_at"]) for r in closures if r["facility_id"]==fid]
        avail = used = 0.
        # Stay occupancy requires room count and room-night data; do not assume one room.
        if f["category"] != "stay" and 0 <= f["open_hour"] < f["close_hour"] <= 24:
            day = start.date()
            while datetime.combine(day, time(0), tzinfo=start.tzinfo) < end:
                day_start = datetime.combine(day, time(0), tzinfo=start.tzinfo)
                day_end = day_start + timedelta(days=1)
                daily_active = clipped(active, day_start, day_end)
                daily_closed = clipped(closed, day_start, day_end)
                for h in range(f["open_hour"],f["close_hour"]):
                    a = datetime.combine(day, time(h), tzinfo=start.tzinfo)
                    b = min(a + timedelta(hours=1), end)
                    a = max(a, start)
                    if b <= a:
                        continue
                    av, us = slot_capacity(daily_active,daily_closed,a,b)
                    avail += av
                    used += us
                    cell = heat[(day.isoweekday(),h)]
                    cell[0] += av
                    cell[1] += us
                day += timedelta(days=1)
        cash = receipts.get(fid)
        net = cash["paid"] - cash["refunded"] if cash else None
        result.append({"id":fid,"name":f["name"],"category":f["category"],
                       "available_hours":round(avail/60,2) if avail else None,
                       "occupied_hours":round(used/60,2) if avail else None,
                       "rate":rate(used,avail),
                       "paid":cash["paid"] if cash else None,
                       "refunded":cash["refunded"] if cash else None,
                       "net":net,
                       "net_per_available_hour":round(net/(avail/60)) if net is not None and avail else None})
    return {"facilities":result,"heatmap":[{"dow":d,"hour":h,"available_hours":round(a/60,2),
             "occupied_hours":round(u/60,2),"rate":rate(u,a)} for (d,h),(a,u) in heat.items()]}
