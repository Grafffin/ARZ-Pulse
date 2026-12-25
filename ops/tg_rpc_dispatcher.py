"""Shared, conservative dispatcher for explicit Telegram read RPCs.
No new client/session. A job receives one raw request and is accounted before
transport invocation. Run only against the incumbent authorized transport.
This does not intercept Telethon-internal requests: integration must use
explicit raw calls or an audited adapter, not claim a high-level call is one RPC.
"""
import asyncio
from dataclasses import dataclass
from ops import tg_adaptive_policy as policy

RPCS={"GetHistoryRequest","GetRepliesRequest","GetMessagesRequest","GetMessagesViewsRequest",
      "ResolveUsernameRequest","GetChannelsRequest","GetFullChannelRequest","GetDiscussionMessageRequest"}

@dataclass
class Job:
    key:str
    kind:str
    due:int
    request:object
    failures:int=0

class Dispatcher:
    def __init__(self,db,transport,floodwait_type,clock,capacity=lambda:True):
        self.db=db; self.transport=transport;self.floodwait_type=floodwait_type
        self.clock=clock;self.capacity=capacity;self.jobs={};self.lock=asyncio.Lock()
        self.consecutive_live=0
        policy.init_budget(db)
    def submit(self,job):
        if job.kind not in policy.PRIORITY or not isinstance(job.key,str) or not 1<=len(job.key)<=160:raise ValueError("job")
        if type(job.due) is not int:raise ValueError("due")
        name=type(job.request).__name__
        if name not in RPCS:raise ValueError("only explicit collector read RPCs")
        if name=="GetMessagesViewsRequest" and getattr(job.request,"increment",None) is not False:
            raise ValueError("view increments forbidden")
        if name in ("ResolveUsernameRequest","GetChannelsRequest","GetFullChannelRequest","GetDiscussionMessageRequest") and job.kind!="identity":
            raise ValueError("identity operations need explicit job class")
        if name=="GetRepliesRequest" and job.kind!="comment":raise ValueError("reply job scope")
        if job.key in self.jobs:return False
        if len(self.jobs)>=2048:raise OverflowError("bounded queue")
        self.jobs[job.key]=job;return True
    def _pick(self,now):
        eligible=[j for j in self.jobs.values() if j.due<=now]
        if self.consecutive_live>=8:
            other=[j for j in eligible if not j.kind.startswith("live_")]
            if other:
                return min(other,key=lambda j:(j.due,j.key))
        z=policy.next_job([dict(kind=j.kind,due=j.due,stable_key=j.key) for j in eligible],now)
        return self.jobs[z["stable_key"]] if z else None
    async def step(self):
        async with self.lock:
            now=int(self.clock())
            job=self._pick(now)
            if not job:return {"state":"idle","queued":len(self.jobs)}
            if not self.capacity():return {"state":"capacity","queued":len(self.jobs)}
            guard=policy.reserve(self.db,now)
            if not guard["allowed"]:return {"state":guard["reason"],"retry_at":guard["retry_at"],"queued":len(self.jobs)}
            try:
                result=await self.transport(job.request)
            except self.floodwait_type as exc:
                # Stored before lock is released. No alternative session or retry.
                delay=int(exc.seconds)
                policy.record_floodwait(self.db,int(self.clock()),delay)
                job.due=max(job.due,int(self.clock())+delay+5)
                return {"state":"floodwait","retry_at":job.due,"queued":len(self.jobs)}
            except asyncio.CancelledError:
                # Reservation stays consumed, job remains for supervised recovery.
                raise
            except Exception as exc:
                job.failures+=1
                if job.failures>=3:
                    self.jobs.pop(job.key,None)
                    return {"state":"terminal_error","kind":job.kind,"error_class":type(exc).__name__,"key":job.key}
                job.due=int(self.clock())+60*2**(job.failures-1)
                return {"state":"retry","error_class":type(exc).__name__,"retry_at":job.due,"queued":len(self.jobs)}
            self.jobs.pop(job.key,None)
            self.consecutive_live=self.consecutive_live+1 if job.kind.startswith("live_") else 0
            # Caller commits/validates payload and requeues unfinished pages, with
            # durable source cursor unchanged until its transaction commits.
            return {"state":"received","kind":job.kind,"key":job.key,"result":result,"queued":len(self.jobs)}
