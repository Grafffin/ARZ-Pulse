"""Local actual snapshot coordinator for workspace; no source write."""
from cases.brief.observed import read_complaint_dto
from cases.brief.dependencies import dependency_map
from .workspace import visible_rows,identify
def read_workspace(app,c,params,now):
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_snapshot")
    desk=app.editorial_newsdesk_read(c,now)
    card=None;deps=None
    if params.get("id"):
        id,rev=params["id"],params["revision"]
        # Selection is bound to the displayed filtered lane. Direct old links
        # stay on the legacy route, not a way to resurrect a stale case.
        if any(identify(r)==(id,rev) for _,r in visible_rows(desk,params)):
            card=read_complaint_dto(app,c,id,int(rev),now)
            if card:deps=dependency_map(card)
    sources=[]
    for sid,enabled,status,last_success,failures in c.execute("SELECT id,enabled,status,last_success,failures FROM external_sources ORDER BY id LIMIT 500"):
        state="Отключён" if not enabled else "Ошибка сбора" if failures else "Ещё нет подтверждённого чтения" if not last_success else "Последняя проверка сохранена"
        sources.append(dict(id=sid,state=state,detail="Последний успешный сбор: "+str(last_success) if last_success else "Дата неизвестна"))
    diagnostics=None
    if params.get("section")=="sources":
        coverage=app.forum_coverage_matrix(c,now);queue=app.forum_queue_dashboard(c,now)
        diagnostics=dict(coverage=coverage,queue=queue.get("states",{}),auction=queue.get("auction_states",{}))
    return dict(desk=desk,card=card,dependencies=deps,sources=sources,diagnostics=diagnostics)
