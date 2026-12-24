"""Second diagnostic and independent reserved holdout for real local read path.
Hand-label useful review pointers, never truth of claims. All fixture text.
"""
import json,argparse,runpy
B=runpy.run_path("tests/performance/bench_actual_radar_pair.py");P1=B["P1"];P2=B["P2"];P3=B["P3"]
def row(i,text,truth,context,label,peer=P1):
 # Expected attention is a policy chosen before measuring lexical detection.
 if not truth:attention=None
 elif context=="reference":attention="explicit_reference"
 elif context=="uncertain":attention="question_or_uncertain"
 else:attention="short_watch" if len(" ".join(text.split()))<20 else "topic_watch"
 return (peer,i,text,truth,label,attention,"fixture_episode_"+str(i) if truth else None,1,0,10+i)
DIAGNOSTIC=[
 row(1,"Серваки легли.",True,"statement","gaming_outage"),
 row(2,"Заблокировали персонажа.",True,"statement","game_banned"),
 row(3,"Промик на ивент?",True,"uncertain","promo_question"),
 row(4,"Вышел фикс механики.",True,"statement","fix_release"),
 row(5,"Дюп? Это слух.",True,"uncertain","exploit_rumor"),
 row(6,"Лаги на сервере.",True,"statement","lag_report"),
 row(7,"Турнир завершился, финальная сетка опубликована.",True,"statement","tournament_result",P2),
 row(8,"RP-суд: решение вынесено, детали в теме.",True,"statement","rp_case",P2),
 row(9,"Старт сезона по боевому пропуску.",True,"statement","season_start",P2),
 row(10,"Нерф рецепта после патча.",True,"statement","nerf",P2),
 row(11,"Аук?",True,"uncertain","auction_slang",P2),
 row(12,"Баф изменили.",True,"statement","buff",P2),
 row(13,"Территория перешла другой семье по итогам игровой войны.",True,"statement","territory",P3),
 row(14,"Продаю кейсы, новый промокод в описании.",False,"none","routine_promotion",P3),
 row(15,"Скупка и продажа предметов. Рынок, цены.",False,"none","routine_market",P3),
 row(16,"Забавно, вчера обсуждали сервер.",False,"none","routine_conversation",P3),
 row(17,"Играем вечером?",False,"none","casual_question",P3),
 row(18,"Дюп не подтверждён.",True,"uncertain","unconfirmed_issue",P3),
 row(19,"Судя по всему, все нормально.",False,"none","word_boundary",P3),
 row(20,"Банка энергетика",False,"none","ban_substring",P3),
 row(21,"Рынок упал?",True,"uncertain","market_question",P3),
 row(22,"https://chatwoot.arizona-rp.com/hc/arizona-rp/articles/123456-fixture",True,"reference","official_card_pointer",P3),
 row(23,"Новости Arizona: патч для транспорта.",True,"statement","patch",P3),
 row(24,"Выборы главы организации объявили.",True,"statement","election",P3),
]
# Reserved independently authored variation set. Do not optimize rules using
# these labels before running the first after-change observation.
RESERVED=[
 row(101,"Сервера лежат уже час.",True,"statement","outage_plural"),
 row(102,"Разбан аккаунта?",True,"uncertain","appeal_question"),
 row(103,"Апнули награду на шахте.",True,"statement","buff_slang",P2),
 row(104,"Итоги турнира: победила игровая команда.",True,"statement","tournament",P2),
 row(105,"На сервере обнаружили уязвимость.",True,"statement","issue",P2),
 row(106,"Новая акция для игроков с бонусом.",True,"statement","bonus",P2),
 row(107,"Бизнес выставили на аукцион.",True,"statement","auction_listing",P2),
 row(108,"Продам бизнес, аукцион не нужен.",False,"none","sales_pitch",P3),
 row(109,"Обменяю ресурсы по цене рынка.",False,"none","exchange_pitch",P3),
 row(110,"Это просто разговор об игре.",False,"none","ordinary_chat",P3),
 row(111,"https://forum.arizona-rp.com/threads/9000/",True,"reference","exact_thread",P3),
 row(112,"Нерф? Возможно.",True,"uncertain","unconfirmed_balance",P3),
 row(113,"Банк открылся утром.",False,"none","unrelated_bank",P3),
 row(114,"Лагает клиент после обновления.",True,"statement","client_lag",P3),
 row(115,"Шаблон: как подать жалобу.",False,"none","guide_not_event",P3),
 row(116,"Промокод уже недействителен?",True,"uncertain","expiry_question",P3),
]
if __name__=="__main__":
 p=argparse.ArgumentParser();p.add_argument("--reserved",action="store_true");a=p.parse_args()
 print(json.dumps(B["run"](RESERVED if a.reserved else DIAGNOSTIC),ensure_ascii=False,indent=2))
