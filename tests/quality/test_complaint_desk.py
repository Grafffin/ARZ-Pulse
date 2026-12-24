import copy
import unittest
from quality.complaint_desk import desk


def page():
    root = 'https://forum.arizona-rp.com/threads/19/'
    obs = [dict(url=root+'post-'+str(i), role=r, date='2026-12-23T12:00:00Z',
                date_kind='source_post_date', observed_at=1798104600, source_token=str(i)*64,
                representation='both', facts=[dict(kind=k,value=v)])
           for i,r,k,v in [(1,'original_statement','penalty_duration_mentioned','ban:30:days'),
                           (2,'reply_statement','outcome_phrase_mentioned','accepted_mentioned')]]
    obs[1]['reply_diagnostics'] = dict(crosscheck='same',comparison='same_label')
    item = dict(kind='complaint', case_revision=1, source_gate='reply_available',
                links=[dict(url=root)], observations=obs, truncated=False, publication_ready=False)
    return dict(method='q2_bounded_read_only_sample_v2',as_of=1798104639,
                items=[item],publication_ready=False)


class Desk(unittest.TestCase):
    def test_partial(self):
        p = page()
        card = desk([p,p])['cards'][0]
        self.assertEqual(card['next_check'],'authority')
        self.assertFalse(card['sanction_verified'] or card['publication_ready'])
        self.assertEqual(len(card['reasons']),2)
        obs = p['items'][0]['observations']
        del obs[1]['reply_diagnostics']
        self.assertEqual(desk([p])['checks'],{'extract':1})
        obs.pop()
        self.assertEqual(desk([p])['checks'],{'reply':1})
        obs.clear()
        self.assertEqual(desk([p])['checks'],{'original':1})

    def test_newer_gap_and_ties(self):
        a = page()
        b = copy.deepcopy(a)
        b['items'][0]['source_gate']='dirty'
        for delta in (0,1):
            b['as_of']=a['as_of']+delta
            self.assertEqual(desk([a,b]),desk([b,a]))
            self.assertEqual(desk([a,b])['cards'][0]['timeline'],[])

    def test_mixed_thread_snapshot_revokes_previous_evidence(self):
        good = page()
        bad = copy.deepcopy(good)
        bad['items'][0]['observations'][1]['url'] = 'https://forum.arizona-rp.com/threads/20/post-3'
        for delta in (0, 1):
            bad['as_of'] = good['as_of'] + delta
            for pages in ([good, bad], [bad, good]):
                result = desk(pages)
                self.assertEqual(result['checks'], {'scope': 1})
                self.assertEqual(result['cards'][0]['timeline'], [])
                self.assertIsNone(result['cards'][0]['revision'])
        good['as_of'] += 2
        self.assertEqual(desk([bad, good])['checks'], {'authority': 1})

    def test_divergent_replies_never_reach_authority_check(self):
        for kind,a,b in (
            ('outcome_phrase_mentioned','accepted_mentioned','denied_mentioned'),
            ('administrative_statement_mentioned','penalty_correct','penalty_removed'),
            ('administrative_statement_mentioned','penalty_error','penalty_correct')):
            p=page()
            obs=p['items'][0]['observations']
            obs[1]['facts']=[dict(kind=kind,value=a)]
            obs.append(dict(obs[1],url=obs[1]['url'][:-1]+'3',
                            source_token='3'*64,facts=[dict(kind=kind,value=b)]))
            for _ in range(2):
                card=desk([p])['cards'][0]
                self.assertEqual(card['next_check'],'conflict')
                self.assertEqual(card['timeline'],[])
                obs.reverse()

    def test_invalid_evidence(self):
        for change in (dict(date=None),dict(observed_at=1),dict(date='2026-12-22'),
                       dict(reply_diagnostics={'comparison':'conflicting_labels'})):
            p=page()
            p['items'][0]['observations'][1].update(change)
            self.assertEqual(desk([p])['checks'],{'revision':1})
        p=page()
        p['items'][0]['observations'][1]['url']='https://forum.arizona-rp.com/threads/20/post-3'
        self.assertEqual(desk([p])['cards'],[])

    def test_exclude_untrusted_text_and_gate(self):
        p=page()
        p['items'][0]['observations'][0]['facts'][0]['value']='RAW_CONTENT'
        self.assertNotIn('RAW_CONTENT',str(desk([p])))
        p['publication_ready']=True
        with self.assertRaises(ValueError):
            desk([p])

    def test_sqlite_to_both_export_versions(self):
        import sqlite3
        from quality import sample_plan, sample_plan_v2
        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.executescript("""
        CREATE TABLE editorial_events(event_id,kind,revision,verification,updated);
        INSERT INTO editorial_events VALUES('forum:19','complaint',1,'reply_available',1798104600);
        CREATE TABLE editorial_dirty(event_id);
        CREATE TABLE editorial_members(event_id,provider,remote_id);
        INSERT INTO editorial_members VALUES('forum:19','forum_thread','19');
        CREATE TABLE external_entries(provider,remote_id,url,published_label,revision,last_seen);
        INSERT INTO external_entries VALUES('forum_thread','19','https://forum.arizona-rp.com/threads/19/','2026-12-23',1,1798104600);
        CREATE TABLE external_sources(id,enabled);
        INSERT INTO external_sources VALUES('s',1);
        CREATE TABLE external_refs(source_id,provider,remote_id);
        INSERT INTO external_refs VALUES('s','forum_thread','19');
        CREATE TABLE forum_details(thread_id,status,provider,revision,source_id,original_id,post_id);
        INSERT INTO forum_details VALUES('19','Закрыта','forum_thread',1,'s','1','2');
        CREATE TABLE knowledge_forum_observations(id,thread_id,provider,source_revision,post_id,role,source_date,token,shape,observed);
        CREATE TABLE knowledge_forum_facts(token,kind,value);
        CREATE TABLE forum_case_reply_observation(token,crosscheck,comparison,body_family);
        """)
        for i,o in enumerate(page()['items'][0]['observations'],1):
            db.execute("INSERT INTO knowledge_forum_observations VALUES(?,'19','forum_thread',1,?,?,?,?,?,?)",
                       (i,str(i),o['role'],o['date'],o['source_token'],'both',o['observed_at']))
            f=o['facts'][0]
            db.execute("INSERT INTO knowledge_forum_facts VALUES(?,?,?)",(o['source_token'],f['kind'],f['value']))
        db.execute("INSERT INTO forum_case_reply_observation VALUES(?,'same','same_label','known_statement_family')",('2'*64,))
        db.commit()
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        for module,check in [(sample_plan,'extract'),(sample_plan_v2,'authority')]:
            data = module.export(db,now=page()['as_of'])
            self.assertEqual(desk([data])['checks'],{check:1})
        from quality.original_gap import audit
        a=sample_plan.export(db,now=page()['as_of'])
        b=sample_plan_v2.export(db,now=page()['as_of'])
        result=audit([a,b])
        self.assertEqual(result['unique_identifiable_cases'],1)
        self.assertEqual(result['usable_original_cases'],1)
        self.assertEqual(result['primary_reasons'],{})
        self.assertEqual(result,audit([b,a]))
