"""Offline research: finite vocabulary for public game-forum response semantics.
No API, no persistence, no network. Model receives symbolic tokens only.
"""
import re

# Exact lexemes; no prefix matching that can preserve arbitrary names.
GROUPS={
 'COMPLAINT':'жалоба жалобу жалобе жалобы обращение обращению обращения жалобой',
 'REVIEW':'рассмотрение рассмотрению рассмотрена рассмотрено рассмотрел рассмотрели рассмотрим рассмотрения пересмотр пересмотра пересмотре пересмотрено пересмотрел проверка проверки проверено проверена проверку',
 'ACCEPT':'принята принято принял принимаю одобрена одобрено одобрил одобряю удовлетворена удовлетворено удовлетворить удовлетворяю положительное положительный',
 'GRANT_NOUN':'удовлетворении',
 'DENY':'отказано отказ отказала отказал отказываю отклонена отклонено отклонил отклоняю',
 'PENALTY':'наказание наказания наказанию блокировка блокировки блокировку бан бана',
 'REMOVE':'снято снята снял сняли отменена отменено отменен отменён отменили аннулировано аннулирована аннулировали',
 'UPHOLD':'остается остаётся оставлено оставлена оставлен верно корректно правомерно силе',
 'STAFF':'администратор администратора администрацией администрации административный старшей',
 'ACTION':'беседа беседу проведена проведено проведем проведём выговор наказан наказана сокращено сокращена',
 'PROCEDURE':'оформление оформления форму формы процедуре порядок',
 'PARTIAL':'частично частичная частичное',
 'PAST':'ранее прежде первоначально прошлое прошлый была было',
 'NOW':'сейчас теперь новое новый повторно',
 'WAIT':'ожидайте ожидаем жду ждать ожидать',
 'CONDITIONAL':'если возможно вероятно предположительно',
 'FUTURE':'будет будут буду сообщим',
 'QUESTION':'почему зачем когда разве',
 'NEG':'не нет нельзя без',
 'QUOTE':'цитата цитате цитируют написал написано сказал сказала сообщает сообщил',
 'CLOSE':'закрыто закрыта закрываю закрыт завершена завершено завершилась',
 'DECISION':'решение решения решением вердикт вынесен вынесено основания оснований нахожу',
 'COURTESY':'спасибо здравствуйте приветствую добрый день вечер приятной игры благодарю',
 'REQUEST':'прошу просит просим',
 'FILL':'ваша вашу вашей ваше по в к от с на для об о а и или но то потому что из за из-за до над можете можно продолжать',
 'VIOLATION':'нарушение нарушения нарушений выявлено выявлены действия действиях',
}
LEXICON={w:k for k,vs in GROUPS.items() for w in vs.split()}
PUNCT={'?':'QUESTION_MARK','«':'QUOTE_MARK','»':'QUOTE_MARK','"':'QUOTE_MARK','“':'QUOTE_MARK','”':'QUOTE_MARK',':':'COLON',',':'COMMA'}
SEMANTIC={'COMPLAINT','REVIEW','ACCEPT','DENY','PENALTY','REMOVE','UPHOLD','STAFF','ACTION','PROCEDURE','PARTIAL','PAST','NOW','WAIT','CONDITIONAL','FUTURE','QUESTION','NEG','QUOTE','CLOSE','DECISION','REQUEST','VIOLATION','GRANT_NOUN'}
DECISIVE={'ACCEPT','DENY','REMOVE','UPHOLD','ACTION','CLOSE','REVIEW','WAIT'}
RISK={'QUESTION','QUESTION_MARK','QUOTE','QUOTE_MARK','CONDITIONAL','FUTURE','PARTIAL','PROCEDURE','REQUEST'}
ALLOWED=set(LEXICON.values())|set(PUNCT.values())|{'GAP','PERIOD'}
IDENT_OR_SENSITIVE=re.compile(r'https?://|www\.|@|\b[\w.-]+@[\w.-]+\.[A-Za-z]{2,}\b|\b\d{5,}\b|\b\w+_\w+\b|\b(?:паспорт|телефон|адрес|почта|пароль|токен)\b',re.I)

def normalize(text):
 if not isinstance(text,str) or not 1<=len(text)<=1600:return None
 # Domain sentences may include unknown words; no sensitive or identifier-shaped
 # input is even admitted to normalization, not just replaced on output.
 if IDENT_OR_SENSITIVE.search(text):return None
 clauses=[]
 for sent in re.findall(r'[^.!?;\r\n]+(?:[.!?;]|$)',text):
  words=re.findall(r'[A-Za-zА-Яа-яЁё0-9_-]+|[?«»"“”:,]',sent.casefold())
  if not words:continue
  tokens=[LEXICON.get(w,PUNCT.get(w,'GAP')) for w in words]
  if sent.rstrip().endswith('?') and (not tokens or tokens[-1]!='QUESTION_MARK'):tokens.append('QUESTION_MARK')
  if len(tokens)>32:return None
  if not set(tokens)&DECISIVE and not set(tokens)&RISK:
   # Greetings can be skipped. Other unmapped sentences could contain a
   # correction and therefore make the post unsuitable for automatic routing.
   if set(tokens)<={'COURTESY','FILL','COMMA'}:continue
   if not set(tokens)&SEMANTIC:return None
  if 'GAP' in tokens and (tokens.count('GAP')>2 or tokens.count('GAP')/len(tokens)>.20):return None
  clauses.append(tokens)
 if not clauses or len(clauses)>6:return None
 if not any(set(c)&DECISIVE for c in clauses):return None
 return {'clauses':[{'ref':f'C{i+1}','tokens':v} for i,v in enumerate(clauses)]}

def candidate(text,visible):
 a,b=normalize(text),normalize(visible)
 if a is None or a!=b:return None
 # A single representation or lexical discrepancy cannot produce a suggestion.
 return a

def validate_payload(payload):
 if not isinstance(payload,dict) or set(payload)!={'clauses'}:return False
 clauses=payload['clauses']
 if not isinstance(clauses,list) or not 1<=len(clauses)<=6:return False
 for i,row in enumerate(clauses,1):
  if not isinstance(row,dict) or set(row)!={'ref','tokens'} or row['ref']!=f'C{i}':return False
  tokens=row['tokens']
  if not isinstance(tokens,list) or not 1<=len(tokens)<=32 or not all(isinstance(t,str) and t in ALLOWED for t in tokens):return False
 return True

def validate_suggestion(payload,answer):
 if not validate_payload(payload) or not isinstance(answer,dict) or set(answer)!={'label','refs'}:return None
 labels={'accepted','rejected','partial','penalty_removed','penalty_upheld','staff_action','review_only','no_decision','ambiguous'}
 label=answer['label'];refs=answer['refs'];mapping={c['ref']:set(c['tokens']) for c in payload['clauses']}
 if label not in labels or not isinstance(refs,list) or not refs or not all(isinstance(r,str) and r in mapping for r in refs) or len(set(refs))!=len(refs):return None
 all_tokens=set().union(*mapping.values());chosen=set().union(*(mapping[r] for r in refs))
 # Model must not create a high-level verdict from a question, quotation,
 # hypothetical, procedural or partial phrase, or competing polarity.
 if label in ('accepted','rejected','penalty_removed','penalty_upheld','staff_action') and (all_tokens&RISK):return None
 if label=='accepted' and ('ACCEPT' not in chosen or 'DENY' in all_tokens or 'NEG' in all_tokens):return None
 if label=='rejected' and ('DENY' not in chosen or 'ACCEPT' in all_tokens):return None
 if label=='partial' and 'PARTIAL' not in chosen:return None
 if label=='penalty_removed' and not {'PENALTY','REMOVE'}<=chosen:return None
 if label=='penalty_upheld' and not {'PENALTY','UPHOLD'}<=chosen:return None
 if label=='staff_action' and not {'STAFF','ACTION'}<=chosen:return None
 if label in ('penalty_removed','penalty_upheld','staff_action') and 'NEG' in all_tokens:return None
 if label=='review_only' and not chosen&{'REVIEW','CLOSE','PROCEDURE','VIOLATION','GRANT_NOUN'}:return None
 return {'label':label,'refs':refs,'authority_verified':False,'publication_ready':False}
