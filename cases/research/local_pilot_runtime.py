"""One reusable, exclusive local investigation pass, not an enabled scheduler.

The HTTP fixture action and future (separately approved) scheduler can call
the same read-only source adapter. No external transport or background thread.
The Linux advisory lock releases when a process exits; never remove its inode.
"""
from contextlib import contextmanager,closing
import errno,os,stat
from pathlib import Path
from .observed_basis import read_current_basis
from .observed_queue import ObservedQueue,work_one,refresh_cases,_now
from .observed_pilot import discover_candidates,read_admission_basis,pilot_cycle
from .reference_research_queue import ReferenceResearchQueue,work_reference_once
from cases.brief.observed_public_references import read_case_public_references

FLAG="local-db-fixture-v1"
class PilotBusy(RuntimeError):pass

def _validate(path):
    if any(os.environ.get(k)!=FLAG for k in ("ARZPULSE_EDITORIAL_WORKSPACE","ARZPULSE_OBSERVED_QUEUE_PREVIEW")):raise ValueError("fixture_flags_required")
    p=Path(path)
    if p.name!="workspace-observed-queue-fixture.db" or p.is_symlink() or p.parent.is_symlink() or not p.parent.is_dir():raise ValueError("fixture_path_required")
    return p

@contextmanager
def fixture_cycle_lock(path):
    p=_validate(path)
    # No unlocked fallback: host without flock is not a validated runtime.
    try:import fcntl
    except ImportError as e:raise OSError("fixture_cycle_lock_unsupported") from e
    fd=os.open(p.parent/"workspace-observed-queue-fixture.pilot.lock",os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):raise OSError("fixture_cycle_lock_not_regular")
        try:fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:
            if e.errno in (errno.EAGAIN,errno.EACCES):raise PilotBusy("local_cycle_active") from e
            raise
        # Closing this descriptor releases ownership even on exception.
        yield p
    finally:os.close(fd)

def _snapshot(read_db,attach_yt,reader):
    with closing(read_db()) as c:
        attach_yt(c)
        c.execute("PRAGMA query_only=ON");c.execute("BEGIN")
        return reader(c)

def run_local_pilot_cycle(adapter,read_db,attach_yt,path,clock,*,minimum_interval=0):
    """Manual pass (0) or due-check (60..86400s); one cycle at most.

    The interval is based on the last completed recorded local cycle. A crash
    does not create success; row leases/CAS protect interrupted work on retry.
    This entry point never starts a timer or changes configuration.
    """
    if type(minimum_interval) is not int or minimum_interval!=0 and not 60<=minimum_interval<=86400:raise ValueError("pilot_interval")
    with fixture_cycle_lock(path) as p:
        q=ObservedQueue(p);now=clock();_now(now)
        previous=q.last_cycle()
        if previous is None and q.capacity()["cycles"]["count"]:
            return dict(state="cycle_history_invalid",summary=None,external_calls=0,publication_ready=False)
        if previous is not None and previous["ts"]>now:
            return dict(state="clock_regression",summary=None,external_calls=0,publication_ready=False)
        if minimum_interval and previous is not None and now-previous["ts"]<minimum_interval:
            return dict(state="not_due",summary=None,external_calls=0,publication_ready=False)
        def read_case(key,stamp):
            return _snapshot(read_db,attach_yt,lambda c:read_current_basis(adapter,c,key,stamp))
        def discover(excluded,stamp,limit):
            return _snapshot(read_db,attach_yt,lambda c:discover_candidates(adapter,c,stamp,excluded,limit))
        def admission(lead,stamp):
            return _snapshot(read_db,attach_yt,lambda c:read_admission_basis(adapter,c,lead,stamp))
        def observation(key,stamp):
            def read(c):
                notice_index=None
                if key.startswith("notice:"):
                    from editorial_ui.official_notice_corrections import NoticeCorrectionIndex
                    notice_index=NoticeCorrectionIndex(adapter,c,stamp)
                b=read_current_basis(adapter,c,key,stamp,notice_index=notice_index)
                return (b,read_case_public_references(adapter,c,b["card"],b["dependencies"],stamp,notice_index=notice_index)) if b else (None,None)
            return _snapshot(read_db,attach_yt,read)
        def scan_one():
            return work_reference_once(ReferenceResearchQueue(q),observation,read_case,clock)
        result=pilot_cycle(q,discover,read_case,clock,read_admission=admission,reference_worker=scan_one)
        return dict(state="completed",summary=result,external_calls=0,publication_ready=False)

def run_local_manual_tick(path,read_case,clock):
    """Use same exclusive guard as due/local pilot; no additional discoveries."""
    with fixture_cycle_lock(path) as p:
        if not p.is_file():return dict(state="not_initialized")
        q=ObservedQueue(p);refresh_cases(q,read_case,clock,limit=5)
        return work_one(q,read_case,clock)
