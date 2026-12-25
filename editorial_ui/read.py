"""Local actual snapshot coordinator for workspace; no source write."""
from cases.brief.observed import read_complaint_dto,read_event_card,read_story_card
from cases.brief.dependencies import dependency_map
from cases.brief.observed_drafts import observed_dependency_map,build_observed_draft
from .workspace import visible_rows,identify
from urllib.parse import urlsplit,parse_qs
import re,sqlite3
def read_workspace(app,c,params,now):
    if not c.in_transaction or c.execute("PRAGMA query_only").fetchone()[0]!=1:raise ValueError("read_only_snapshot")
    if params.get("section") in ("investigations","analytics"):
        return dict(desk={"primary":[],"research":[]},card=None,dependencies=None,readiness=None,presentation=None,sources=[],diagnostics=None,intake=None,forum_worklist=None,draft=None,draft_error=None,observed_context=None,research_plan=None,plan_error=None)
    if params.get("section")=="selection":
        from quality.observed_ranking import read_observed_ranking
        from .radar_intake import read_radar_intake
        from .official_notice_shelf import read_notice_shelf
        intake=read_radar_intake(app,c,now)
        selection=read_observed_ranking(app,c,now,intake=intake)
        try:selection["official_notice_shelf"]=read_notice_shelf(app,c,now,intake)
        except (sqlite3.Error,ValueError,TypeError,AttributeError):
            selection["official_notice_shelf"]={"schema":"official_notice_shelf.v1","available":False,"reason":"local_read_unavailable","rows":[],"publication_ready":False}
        return dict(desk={"primary":[],"research":[]},card=None,dependencies=None,readiness=None,presentation=None,sources=[],diagnostics=None,intake=None,forum_worklist=None,draft=None,draft_error=None,observed_context=None,research_plan=None,plan_error=None,selection=selection)
    if params.get("section")=="radar":
        # Separate bounded read path: do not rebuild editorial/official views
        # or scan queue/storage on every early radar refresh.
        from .radar_intake import read_radar_intake
        from .official_notice import read_official_notices
        intake=read_radar_intake(app,c,now,compare=True)
        try:
            intake["official_notices"]=read_official_notices(app,c,now)
        except (sqlite3.Error,ValueError,TypeError):
            intake["official_notices"]={"schema":"official_notice_preview.v1","available":False,"reason":"local_read_unavailable","rows":[],"publication_ready":False}
        return dict(desk={"primary":[],"research":[]},card=None,dependencies=None,readiness=None,presentation=None,sources=[],diagnostics=None,intake=intake,forum_worklist=None,draft=None,draft_error=None,observed_context=None,research_plan=None,plan_error=None)
    if params.get("section")=="checks":
        # The checks page consumes only its bounded current worklist and the
        # separate fixture queue; don't rebuild the desk or source coverage.
        from .forum_worklist import read_forum_worklist
        return dict(desk={"primary":[],"research":[]},card=None,dependencies=None,readiness=None,presentation=None,sources=[],diagnostics=None,intake=None,forum_worklist=read_forum_worklist(app,c,now),draft=None,draft_error=None,observed_context=None,research_plan=None,plan_error=None)
    desk=app.editorial_newsdesk_read(c,now)
    card=None;deps=None;readiness=None;presentation=None;draft=None;draft_error=None;selected=None;observed_context=None;research_plan=None;plan_error=None;case_public_references=None;notice_index=None
    # Current story revision is its exact review token, not a guessed integer.
    # This is local projection metadata only. The original href remains intact.
    for _,row in visible_rows(desk,params):
        if row.get("kind")!="official_story":continue
        u=urlsplit(row.get("href",""))
        q=parse_qs(u.query)
        sid=q.get("id",[""])[0]
        if u.path!="/editorial-story" or not re.fullmatch(r"[a-f0-9]{32}",sid):continue
        packet=app.editorial_story_packet(c,sid,now)
        if packet and re.fullmatch(r"[a-f0-9]{64}",packet["review_token"]):
            row["workspace_key"]=["story:"+sid,packet["review_token"]]
    if params.get("id"):
        id,rev=params["id"],params["revision"]
        selected=next((r for _,r in visible_rows(desk,params) if identify(r)==(id,rev)),None)
        if selected is None and params.get("entry")=="radar" and re.fullmatch(r"(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20})",id) and re.fullmatch(r"[1-9][0-9]{0,9}",rev):
            # Exact case pointer may fall outside the limited editorial feed.
            # It still must be current, observed and not dismissed.
            r=c.execute("SELECT kind,title,verification FROM editorial_events WHERE event_id=? AND revision=?",(id,int(rev))).fetchone()
            if r and r[0] in ("complaint","auction","official_update") and r[2]!="unavailable":
                try:
                    app.editorial_current_for_relation(c,id,int(rev))
                    from urllib.parse import urlencode
                    selected=dict(kind=r[0],title=r[1],href="/editorial-brief?"+urlencode(dict(id=id,revision=rev)))
                except (ValueError,TypeError,KeyError):pass
        if selected is None and params.get("entry")=="radar" and re.fullmatch(r"story:[a-f0-9]{32}",id) and re.fullmatch(r"[a-f0-9]{64}",rev):
            # A journal candidate link may point to a story outside the
            # filtered/limited desk. Only the exact current review packet
            # authorizes opening it; stale or dismissed stories stay closed.
            sid=id.removeprefix("story:")
            packet=app.editorial_story_packet(c,sid,now)
            if packet and packet.get("review_token")==rev and packet.get("current_refs"):
                from urllib.parse import urlencode
                selected=dict(kind="official_story",title=packet["title"],href="/editorial-story?"+urlencode(dict(id=sid)))
        if selected is None and params.get("entry")=="radar" and re.fullmatch(r"notice:[a-f0-9]{32}:[1-9][0-9]{0,9}",id) and re.fullmatch(r"[1-9][0-9]{0,9}",rev):
            from cases.brief.official_notice import read_notice_card,notice_readiness
            from .official_notice_corrections import NoticeCorrectionIndex
            notice_index=NoticeCorrectionIndex(app,c,now)
            card=read_notice_card(app,c,id,int(rev),now,correction_index=notice_index)
            if card:
                deps=observed_dependency_map(card);readiness=notice_readiness(card)
                presentation=dict(headline={"G01":"Новый автомобиль · ","I01":"Локальная акция · ","G03":"Изменение свойства предмета · ","F06":"Расхождение описаний в одной версии · ","G04":"Возможные награды · ","F11":"Заявленное исправление · ","F12":"Сезонный прогресс · ","G02":"Заявленный рекорд скорости · ","G05":"Игровой рейтинг · "}[card["notice_rule"]]+card["notice_label"],legacy_href=None)
        if selected:
            kind=selected.get("kind")
            if kind=="complaint":
                card=read_complaint_dto(app,c,id,int(rev),now)
                if card:
                    from radar_v1.rules.observed_readiness import read_complaint_readiness
                    deps=dependency_map(card);readiness=read_complaint_readiness(app,c,id,int(rev),now)
                    if readiness and readiness["source_projection_token"]!=deps["projection_token"]:raise ValueError("readiness_snapshot_mismatch")
            elif kind in ("auction","official_update","official_story"):
                if kind=="official_story":
                    card=read_story_card(app,c,id.removeprefix("story:"),rev,now)
                    if card:
                        from radar_v1.rules.observed_readiness import read_official_readiness
                        readiness=read_official_readiness(app,c,id.removeprefix("story:"),rev,now)
                else:
                    card=read_event_card(app,c,id,int(rev),now)
                    if card and kind=="auction":
                        from radar_v1.rules.observed_readiness import read_auction_readiness
                        readiness=read_auction_readiness(app,c,id,int(rev),now)
                    elif card and kind=="official_update":
                        from radar_v1.rules.observed_readiness import read_official_update_readiness
                        readiness=read_official_update_readiness(app,c,id,int(rev),now)
                if card:
                    if readiness and readiness["source_digest"]!=card["digest"]:raise ValueError("observed_readiness_snapshot_mismatch")
                    try:deps=observed_dependency_map(card)
                    except (ValueError,TypeError,KeyError):draft_error="source_projection_invalid"
                    presentation=dict(headline=selected["title"],legacy_href=selected["href"])
    if params.get("id") and selected and card is None:
        # A current conflict is different from a stale or inaccessible card.
        # Only the existing exact, current packet can justify this warning.
        if selected.get("kind")=="auction":
            try:
                app.editorial_current_for_relation(c,id,int(rev))
                if not c.execute("SELECT 1 FROM editorial_review WHERE event_id=? AND state='dismissed'",(id,)).fetchone():
                    packet=app.auction_editorial_packet(c,id,now)
                    if packet and packet.get("conflict") is True:draft_error="source_conflict"
            except (ValueError,TypeError,KeyError):pass
        elif selected.get("kind")=="official_story":
            packet=app.editorial_story_packet(c,id.removeprefix("story:"),now)
            if packet and packet.get("review_token")==rev and packet.get("conflicts"):draft_error="source_conflict"
    if card is not None and deps is not None:
        try:draft=build_observed_draft(card,deps)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):draft_error="source_projection_invalid"
    if card is not None and deps is not None:
        if card.get("schema")=="complaint_research_dto.v1":
            from cases.brief.observed_context import read_observed_context
            try:observed_context=read_observed_context(app,c,card,deps,now)
            except (ValueError,TypeError,KeyError,AttributeError,OverflowError):plan_error="local_context_unavailable"
        from cases.research.observed_plan import build_plan
        try:research_plan=build_plan(card,deps,readiness,observed_context)
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError):plan_error="source_projection_invalid"
    if card is not None and deps is not None:
        from cases.brief.observed_public_references import read_case_public_references
        try:case_public_references=read_case_public_references(app,c,card,deps,now,notice_index=notice_index)
        except (sqlite3.Error,ValueError,TypeError,KeyError,AttributeError,OverflowError):case_public_references=dict(schema="case_public_reference_context.v1",state="local_read_unavailable",rows=[],matching_messages=None,publication_ready=False)
    sources=[]
    for sid,enabled,status,last_success,failures in c.execute("SELECT id,enabled,status,last_success,failures FROM external_sources ORDER BY id LIMIT 500"):
        state="Отключён" if not enabled else "Ошибка сбора" if failures else "Ещё нет подтверждённого чтения" if not last_success else "Последняя проверка сохранена"
        sources.append(dict(id=sid,state=state,detail="Последний успешный сбор: "+str(last_success) if last_success else "Дата неизвестна"))
    diagnostics=None
    if params.get("section")=="sources":
        coverage=app.forum_coverage_matrix(c,now);queue=app.forum_queue_dashboard(c,now)
        diagnostics=dict(coverage=coverage,queue=queue.get("states",{}),auction=queue.get("auction_states",{}))
    return dict(desk=desk,card=card,dependencies=deps,readiness=readiness,presentation=presentation,sources=sources,diagnostics=diagnostics,intake=None,forum_worklist=None,draft=draft,draft_error=draft_error,observed_context=observed_context,research_plan=research_plan,plan_error=plan_error,case_public_references=case_public_references)
