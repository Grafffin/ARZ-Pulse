import hmac, base64, secrets, resource, urllib.parse, os, sqlite3, json, asyncio, time, shutil, gzip, html, threading
from pathlib import Path
from PIL import Image, ImageOps
import hashlib, io, datetime, re, math, stat, urllib.request, urllib.error, urllib.robotparser, html.parser, email.utils
import radar, semantic, ocr
Image.MAX_IMAGE_PIXELS=25_000_000
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from telethon import TelegramClient, events, errors
ROOT=Path(__file__).resolve().parent; DATA=ROOT/'data'; DATA.mkdir(exist_ok=True)
def db():
 c=sqlite3.connect(DATA/'pulse.db',timeout=30); c.execute('PRAGMA journal_mode=WAL'); return c
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS messages(chat INTEGER,id INTEGER,ts INTEGER,text TEXT,media INTEGER,PRIMARY KEY(chat,id))')
 c.execute('CREATE TABLE IF NOT EXISTS counters(name TEXT PRIMARY KEY,value INTEGER)')
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS sources(name TEXT PRIMARY KEY, peer INTEGER, status TEXT DEFAULT "pending", history INTEGER DEFAULT 0)')
 c.execute('CREATE TABLE IF NOT EXISTS seen(chat INTEGER,id INTEGER,PRIMARY KEY(chat,id)) WITHOUT ROWID')
 c.execute('INSERT OR IGNORE INTO seen SELECT chat,id FROM messages')
with db() as c:
 for col,typ in [('cursor','INTEGER'),('checked','INTEGER DEFAULT 0'),('success','INTEGER DEFAULT 0'),('interval','INTEGER DEFAULT 900'),('next_due','INTEGER DEFAULT 0')]:
  if col not in {r[1] for r in c.execute('PRAGMA table_info(sources)')}:c.execute(f'ALTER TABLE sources ADD COLUMN {col} {typ}')
 c.execute('CREATE TABLE IF NOT EXISTS catalog(id TEXT PRIMARY KEY, platform TEXT, payload TEXT)')
 c.execute('CREATE TABLE IF NOT EXISTS removed_sources(name TEXT PRIMARY KEY COLLATE NOCASE)')
 c.execute('CREATE TABLE IF NOT EXISTS managed_chats(peer INTEGER PRIMARY KEY)')
with db() as c:
 c.execute('CREATE TABLE IF NOT EXISTS attachments(chat INTEGER,id INTEGER,kind TEXT,path TEXT,PRIMARY KEY(chat,id))')
 c.execute('CREATE TABLE IF NOT EXISTS channel_info(peer INTEGER PRIMARY KEY,title TEXT,username TEXT)')
 if 'public_broadcast' not in {r[1] for r in c.execute('PRAGMA table_info(channel_info)')}:c.execute('ALTER TABLE channel_info ADD COLUMN public_broadcast INTEGER NOT NULL DEFAULT 0')
 # Single configured official handle; proof is only stored after observed provider resolution.
 c.execute('CREATE TABLE IF NOT EXISTS official_tg_identity(handle TEXT PRIMARY KEY,peer INTEGER,proof TEXT NOT NULL,observed INTEGER NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS official_model_rechecks(peer INTEGER,mid INTEGER,checked INTEGER,state TEXT NOT NULL,PRIMARY KEY(peer,mid))')
 c.execute('CREATE TABLE IF NOT EXISTS official_tg_reply_observations(peer INTEGER,mid INTEGER,revision INTEGER NOT NULL,body_sha256 TEXT NOT NULL,parent_mid INTEGER NOT NULL,PRIMARY KEY(peer,mid))')
 c.execute('CREATE TABLE IF NOT EXISTS official_recheck_error_bands(reason TEXT PRIMARY KEY,count INTEGER NOT NULL,checked INTEGER NOT NULL)')
 c.execute('CREATE TABLE IF NOT EXISTS official_model_recheck_budget(id INTEGER PRIMARY KEY CHECK(id=1),next_due INTEGER NOT NULL)')
 c.execute('INSERT OR IGNORE INTO official_model_recheck_budget VALUES(1,0)')
MEDIA=DATA/'media'; MEDIA.mkdir(exist_ok=True)
with db() as c:
 c.execute("CREATE TABLE IF NOT EXISTS media_jobs(chat INTEGER,id INTEGER,status TEXT NOT NULL DEFAULT 'pending',attempts INTEGER NOT NULL DEFAULT 0,next_due INTEGER NOT NULL DEFAULT 0,last_error TEXT NOT NULL DEFAULT '',PRIMARY KEY(chat,id))")
 c.execute('CREATE INDEX IF NOT EXISTS media_jobs_due ON media_jobs(status,next_due)')
 c.execute("""CREATE TABLE IF NOT EXISTS message_lifecycle(chat INTEGER,id INTEGER,revision INTEGER NOT NULL DEFAULT 1,
  edit_ts INTEGER NOT NULL DEFAULT 0,media_ref TEXT NOT NULL DEFAULT '',media_gen INTEGER NOT NULL DEFAULT 0,
  deleted INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(chat,id))""")
 c.execute("INSERT OR IGNORE INTO counters VALUES('radar_epoch',0)")
 # Recover incomplete old hot media, including the old NULL placeholder bug.
 c.execute("""INSERT OR IGNORE INTO media_jobs(chat,id)
 SELECT m.chat,m.id FROM messages m LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id
 WHERE m.media=1 AND (a.id IS NULL OR (a.kind='photo' AND a.path IS NULL))
 AND EXISTS(SELECT 1 FROM sources s WHERE s.peer=m.chat)""")
ocr.init(db)
# External public metadata adapters. Keep separate from Telegram AI/radar.
EXT_FORUM_CONFIG={'forum.3767': {'sid': 'forum.3767', 'server': 'Drake', 'node': 3767, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговый раздел', 'interval': 21600}, 'forum.results': {'sid': 'forum.results', 'server': 'Drake', 'node': 3767, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': False, 'interval': 21600}, 'forum.3630': {'sid': 'forum.3630', 'server': 'Drake', 'node': 3630, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1202': {'sid': 'forum.1202', 'server': 'Tucson', 'node': 1202, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1207': {'sid': 'forum.1207', 'server': 'Tucson', 'node': 1207, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.625': {'sid': 'forum.625', 'server': 'Tucson', 'node': 625, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1208': {'sid': 'forum.1208', 'server': 'Tucson', 'node': 1208, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.627': {'sid': 'forum.627', 'server': 'Tucson', 'node': 627, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1209': {'sid': 'forum.1209', 'server': 'Tucson', 'node': 1209, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1370': {'sid': 'forum.1370', 'server': 'Tucson', 'node': 1370, 'kind': 'complaint', 'label': 'Жалобы на nonRP разводы', 'interval': 43200}, 'forum.1201': {'sid': 'forum.1201', 'server': 'Tucson', 'node': 1201, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.1554': {'sid': 'forum.1554', 'server': 'Tucson', 'node': 1554, 'kind': 'complaint', 'label': 'Жалобы на нарушения правил серверных мероприятий', 'interval': 43200}, 'forum.1203': {'sid': 'forum.1203', 'server': 'Scottdale', 'node': 1203, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1212': {'sid': 'forum.1212', 'server': 'Scottdale', 'node': 1212, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.1213': {'sid': 'forum.1213', 'server': 'Scottdale', 'node': 1213, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.1214': {'sid': 'forum.1214', 'server': 'Scottdale', 'node': 1214, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.632': {'sid': 'forum.632', 'server': 'Scottdale', 'node': 632, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.633': {'sid': 'forum.633', 'server': 'Scottdale', 'node': 633, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1679': {'sid': 'forum.1679', 'server': 'Scottdale', 'node': 1679, 'kind': 'complaint', 'label': 'Опровержения на слёты', 'interval': 43200}, 'forum.1540': {'sid': 'forum.1540', 'server': 'Scottdale', 'node': 1540, 'kind': 'complaint', 'label': 'Жалобы на нарушение правил семейных захватов', 'interval': 43200}, 'forum.1874': {'sid': 'forum.1874', 'server': 'Scottdale', 'node': 1874, 'kind': 'complaint', 'label': 'Жалобы на участников мероприятия операция', 'interval': 43200}, 'forum.915': {'sid': 'forum.915', 'server': 'Scottdale', 'node': 915, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы/слеты', 'interval': 43200}, 'forum.result.1053': {'sid': 'forum.result.1053', 'server': 'Surprise', 'node': 1053, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.result.1132': {'sid': 'forum.result.1132', 'server': 'Prescott', 'node': 1132, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.result.1232': {'sid': 'forum.result.1232', 'server': 'Glendale', 'node': 1232, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.result.1290': {'sid': 'forum.result.1290', 'server': 'Kingman', 'node': 1290, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.1413': {'sid': 'forum.1413', 'server': 'Winslow', 'node': 1413, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговый раздел', 'interval': 21600}, 'forum.1484': {'sid': 'forum.1484', 'server': 'Payson', 'node': 1484, 'kind': 'auction', 'label': 'Недвижимость', 'interval': 21600}, 'forum.result.1583': {'sid': 'forum.result.1583', 'server': 'Gilbert', 'node': 1583, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.1704': {'sid': 'forum.1704', 'server': 'Show Low', 'node': 1704, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговая площадка', 'interval': 21600}, 'forum.result.1779': {'sid': 'forum.result.1779', 'server': 'Casa-Grande', 'node': 1779, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.1962': {'sid': 'forum.1962', 'server': 'Page', 'node': 1962, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговый раздел', 'interval': 21600}, 'forum.result.1986': {'sid': 'forum.result.1986', 'server': 'Sun-City', 'node': 1986, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.2279': {'sid': 'forum.2279', 'server': 'Queen-Creek', 'node': 2279, 'kind': 'auction', 'label': 'Недвижимость', 'interval': 21600}, 'forum.result.2298': {'sid': 'forum.result.2298', 'server': 'Sedona', 'node': 2298, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.2527': {'sid': 'forum.2527', 'server': 'Holiday', 'node': 2527, 'kind': 'auction', 'label': 'Магазин администрации', 'interval': 21600}, 'forum.2622': {'sid': 'forum.2622', 'server': 'Wednesday', 'node': 2622, 'kind': 'auction', 'label': 'Аукционы от администрации', 'interval': 21600}, 'forum.2838': {'sid': 'forum.2838', 'server': 'Yava', 'node': 2838, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговый раздел', 'interval': 21600}, 'forum.2913': {'sid': 'forum.2913', 'server': 'Faraway', 'node': 2913, 'kind': 'auction', 'label': 'РАЗДЕЛ: Аукционы/Магазин от администрации', 'interval': 21600}, 'forum.3012': {'sid': 'forum.3012', 'server': 'Bumble Bee', 'node': 3012, 'kind': 'auction', 'label': 'РАЗДЕЛ: Аукционы от администрации', 'interval': 21600}, 'forum.3373': {'sid': 'forum.3373', 'server': 'Christmas', 'node': 3373, 'kind': 'auction', 'label': 'РАЗДЕЛ: Аукционы от администрации', 'interval': 21600}, 'forum.result.3206': {'sid': 'forum.result.3206', 'server': 'Mirage', 'node': 3206, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.result.3289': {'sid': 'forum.result.3289', 'server': 'Love', 'node': 3289, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.894': {'sid': 'forum.894', 'server': 'Phoenix', 'node': 894, 'kind': 'auction', 'label': 'Магазин имущества от администрации', 'interval': 21600}, 'forum.result.339': {'sid': 'forum.result.339', 'server': 'Tucson', 'node': 339, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.1565': {'sid': 'forum.1565', 'server': 'Scottdale', 'node': 1565, 'kind': 'auction', 'label': 'Магазин от администрации', 'interval': 21600}, 'forum.1122': {'sid': 'forum.1122', 'server': 'Chandler', 'node': 1122, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговый раздел', 'interval': 21600}, 'forum.3843': {'sid': 'forum.3843', 'server': 'Space', 'node': 3843, 'kind': 'auction', 'label': 'Недвижимость', 'interval': 21600}, 'forum.result.539': {'sid': 'forum.result.539', 'server': 'Brainburg', 'node': 539, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.result.681': {'sid': 'forum.result.681', 'server': 'Saint Rose', 'node': 681, 'kind': 'result', 'label': 'Итоги аукционов (корень)', 'include_children': True, 'interval': 21600}, 'forum.760': {'sid': 'forum.760', 'server': 'Mesa', 'node': 760, 'kind': 'auction', 'label': 'Недвижимость', 'interval': 21600}, 'forum.913': {'sid': 'forum.913', 'server': 'Red-Rock', 'node': 913, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговый раздел', 'interval': 21600}, 'forum.1012': {'sid': 'forum.1012', 'server': 'Yuma', 'node': 1012, 'kind': 'auction', 'label': 'РАЗДЕЛ: Аукционы от администрации', 'interval': 21600}, 'forum.2066': {'sid': 'forum.2066', 'server': 'Mobile 1', 'node': 2066, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.start.1053': {'sid': 'forum.start.1053', 'server': 'Surprise', 'node': 1053, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.1132': {'sid': 'forum.start.1132', 'server': 'Prescott', 'node': 1132, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.1232': {'sid': 'forum.start.1232', 'server': 'Glendale', 'node': 1232, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.1290': {'sid': 'forum.start.1290', 'server': 'Kingman', 'node': 1290, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.1413': {'sid': 'forum.result.1413', 'server': 'Winslow', 'node': 1413, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.1484': {'sid': 'forum.result.1484', 'server': 'Payson', 'node': 1484, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.1583': {'sid': 'forum.start.1583', 'server': 'Gilbert', 'node': 1583, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.1704': {'sid': 'forum.result.1704', 'server': 'Show Low', 'node': 1704, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.1779': {'sid': 'forum.start.1779', 'server': 'Casa-Grande', 'node': 1779, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.2374': {'sid': 'forum.2374', 'server': 'Page', 'node': 2374, 'kind': 'auction', 'label': 'Аукционы', 'interval': 21600}, 'forum.start.1986': {'sid': 'forum.start.1986', 'server': 'Sun-City', 'node': 1986, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.2279': {'sid': 'forum.result.2279', 'server': 'Queen-Creek', 'node': 2279, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.2298': {'sid': 'forum.start.2298', 'server': 'Sedona', 'node': 2298, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.2527': {'sid': 'forum.result.2527', 'server': 'Holiday', 'node': 2527, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.2622': {'sid': 'forum.result.2622', 'server': 'Wednesday', 'node': 2622, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': False, 'interval': 21600}, 'forum.result.2838': {'sid': 'forum.result.2838', 'server': 'Yava', 'node': 2838, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.2913': {'sid': 'forum.result.2913', 'server': 'Faraway', 'node': 2913, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': False, 'interval': 21600}, 'forum.3105': {'sid': 'forum.3105', 'server': 'Bumble Bee', 'node': 3105, 'kind': 'auction', 'label': 'РАЗДЕЛ: Торговый раздел', 'interval': 21600}, 'forum.result.3373': {'sid': 'forum.result.3373', 'server': 'Christmas', 'node': 3373, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': False, 'interval': 21600}, 'forum.start.3206': {'sid': 'forum.start.3206', 'server': 'Mirage', 'node': 3206, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.3289': {'sid': 'forum.start.3289', 'server': 'Love', 'node': 3289, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.894': {'sid': 'forum.result.894', 'server': 'Phoenix', 'node': 894, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.339': {'sid': 'forum.start.339', 'server': 'Tucson', 'node': 339, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.1565': {'sid': 'forum.result.1565', 'server': 'Scottdale', 'node': 1565, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.1122': {'sid': 'forum.result.1122', 'server': 'Chandler', 'node': 1122, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.3843': {'sid': 'forum.result.3843', 'server': 'Space', 'node': 3843, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.539': {'sid': 'forum.start.539', 'server': 'Brainburg', 'node': 539, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.start.681': {'sid': 'forum.start.681', 'server': 'Saint Rose', 'node': 681, 'kind': 'start', 'label': 'Поиск новых аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.760': {'sid': 'forum.result.760', 'server': 'Mesa', 'node': 760, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.913': {'sid': 'forum.result.913', 'server': 'Red-Rock', 'node': 913, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.result.1012': {'sid': 'forum.result.1012', 'server': 'Yuma', 'node': 1012, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': False, 'interval': 21600}, 'forum.1055': {'sid': 'forum.1055', 'server': 'Surprise', 'node': 1055, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1134': {'sid': 'forum.1134', 'server': 'Prescott', 'node': 1134, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1234': {'sid': 'forum.1234', 'server': 'Glendale', 'node': 1234, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1294': {'sid': 'forum.1294', 'server': 'Kingman', 'node': 1294, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1399': {'sid': 'forum.1399', 'server': 'Winslow', 'node': 1399, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1471': {'sid': 'forum.1471', 'server': 'Payson', 'node': 1471, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1587': {'sid': 'forum.1587', 'server': 'Gilbert', 'node': 1587, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1689': {'sid': 'forum.1689', 'server': 'Show Low', 'node': 1689, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1790': {'sid': 'forum.1790', 'server': 'Casa-Grande', 'node': 1790, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.result.1962': {'sid': 'forum.result.1962', 'server': 'Page', 'node': 1962, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.1988': {'sid': 'forum.1988', 'server': 'Sun-City', 'node': 1988, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.2136': {'sid': 'forum.2136', 'server': 'Queen-Creek', 'node': 2136, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.2300': {'sid': 'forum.2300', 'server': 'Sedona', 'node': 2300, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.2469': {'sid': 'forum.2469', 'server': 'Holiday', 'node': 2469, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.2567': {'sid': 'forum.2567', 'server': 'Wednesday', 'node': 2567, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.2764': {'sid': 'forum.2764', 'server': 'Yava', 'node': 2764, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.2914': {'sid': 'forum.2914', 'server': 'Faraway', 'node': 2914, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.result.3012': {'sid': 'forum.result.3012', 'server': 'Bumble Bee', 'node': 3012, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': False, 'interval': 21600}, 'forum.3108': {'sid': 'forum.3108', 'server': 'Christmas', 'node': 3108, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.3208': {'sid': 'forum.3208', 'server': 'Mirage', 'node': 3208, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.3298': {'sid': 'forum.3298', 'server': 'Love', 'node': 3298, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1188': {'sid': 'forum.1188', 'server': 'Phoenix', 'node': 1188, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.523': {'sid': 'forum.523', 'server': 'Tucson', 'node': 523, 'kind': 'complaint', 'label': 'Жалобы', 'interval': 43200}, 'forum.521': {'sid': 'forum.521', 'server': 'Scottdale', 'node': 521, 'kind': 'complaint', 'label': 'Жалобы', 'interval': 43200}, 'forum.1215': {'sid': 'forum.1215', 'server': 'Chandler', 'node': 1215, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.3870': {'sid': 'forum.3870', 'server': 'Space', 'node': 3870, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1219': {'sid': 'forum.1219', 'server': 'Brainburg', 'node': 1219, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1220': {'sid': 'forum.1220', 'server': 'Saint Rose', 'node': 1220, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1218': {'sid': 'forum.1218', 'server': 'Mesa', 'node': 1218, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.839': {'sid': 'forum.839', 'server': 'Red-Rock', 'node': 839, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1217': {'sid': 'forum.1217', 'server': 'Yuma', 'node': 1217, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1060': {'sid': 'forum.1060', 'server': 'Surprise', 'node': 1060, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1136': {'sid': 'forum.1136', 'server': 'Prescott', 'node': 1136, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.1235': {'sid': 'forum.1235', 'server': 'Glendale', 'node': 1235, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.1295': {'sid': 'forum.1295', 'server': 'Kingman', 'node': 1295, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.1400': {'sid': 'forum.1400', 'server': 'Winslow', 'node': 1400, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос. организациях', 'interval': 43200}, 'forum.1474': {'sid': 'forum.1474', 'server': 'Payson', 'node': 1474, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1588': {'sid': 'forum.1588', 'server': 'Gilbert', 'node': 1588, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.1691': {'sid': 'forum.1691', 'server': 'Show Low', 'node': 1691, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.1792': {'sid': 'forum.1792', 'server': 'Casa-Grande', 'node': 1792, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.result.2374': {'sid': 'forum.result.2374', 'server': 'Page', 'node': 2374, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': False, 'interval': 21600}, 'forum.1989': {'sid': 'forum.1989', 'server': 'Sun-City', 'node': 1989, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.2137': {'sid': 'forum.2137', 'server': 'Queen-Creek', 'node': 2137, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.2301': {'sid': 'forum.2301', 'server': 'Sedona', 'node': 2301, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.2470': {'sid': 'forum.2470', 'server': 'Holiday', 'node': 2470, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.2568': {'sid': 'forum.2568', 'server': 'Wednesday', 'node': 2568, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.2765': {'sid': 'forum.2765', 'server': 'Yava', 'node': 2765, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.2915': {'sid': 'forum.2915', 'server': 'Faraway', 'node': 2915, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в огранизациях', 'interval': 43200}, 'forum.result.3105': {'sid': 'forum.result.3105', 'server': 'Bumble Bee', 'node': 3105, 'kind': 'result', 'label': 'Итоги аукционов', 'include_children': True, 'interval': 21600}, 'forum.3109': {'sid': 'forum.3109', 'server': 'Christmas', 'node': 3109, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.3209': {'sid': 'forum.3209', 'server': 'Mirage', 'node': 3209, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.3299': {'sid': 'forum.3299', 'server': 'Love', 'node': 3299, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос. организациях', 'interval': 43200}, 'forum.617': {'sid': 'forum.617', 'server': 'Phoenix', 'node': 617, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.640': {'sid': 'forum.640', 'server': 'Chandler', 'node': 640, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.3544': {'sid': 'forum.3544', 'server': 'Drake', 'node': 3544, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.3849': {'sid': 'forum.3849', 'server': 'Space', 'node': 3849, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.634': {'sid': 'forum.634', 'server': 'Brainburg', 'node': 634, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.684': {'sid': 'forum.684', 'server': 'Saint Rose', 'node': 684, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.762': {'sid': 'forum.762', 'server': 'Mesa', 'node': 762, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.840': {'sid': 'forum.840', 'server': 'Red-Rock', 'node': 840, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.957': {'sid': 'forum.957', 'server': 'Yuma', 'node': 957, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.1061': {'sid': 'forum.1061', 'server': 'Surprise', 'node': 1061, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.1137': {'sid': 'forum.1137', 'server': 'Prescott', 'node': 1137, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1236': {'sid': 'forum.1236', 'server': 'Glendale', 'node': 1236, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1296': {'sid': 'forum.1296', 'server': 'Kingman', 'node': 1296, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1401': {'sid': 'forum.1401', 'server': 'Winslow', 'node': 1401, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.1475': {'sid': 'forum.1475', 'server': 'Payson', 'node': 1475, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1589': {'sid': 'forum.1589', 'server': 'Gilbert', 'node': 1589, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос. организациях', 'interval': 43200}, 'forum.1692': {'sid': 'forum.1692', 'server': 'Show Low', 'node': 1692, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1793': {'sid': 'forum.1793', 'server': 'Casa-Grande', 'node': 1793, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в мафиях', 'interval': 43200}, 'forum.1911': {'sid': 'forum.1911', 'server': 'Page', 'node': 1911, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.1990': {'sid': 'forum.1990', 'server': 'Sun-City', 'node': 1990, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.2138': {'sid': 'forum.2138', 'server': 'Queen-Creek', 'node': 2138, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос. организациях', 'interval': 43200}, 'forum.2302': {'sid': 'forum.2302', 'server': 'Sedona', 'node': 2302, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.2471': {'sid': 'forum.2471', 'server': 'Holiday', 'node': 2471, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.2569': {'sid': 'forum.2569', 'server': 'Wednesday', 'node': 2569, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.2766': {'sid': 'forum.2766', 'server': 'Yava', 'node': 2766, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.2916': {'sid': 'forum.2916', 'server': 'Faraway', 'node': 2916, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.орг.', 'interval': 43200}, 'forum.3013': {'sid': 'forum.3013', 'server': 'Bumble Bee', 'node': 3013, 'kind': 'complaint', 'label': 'Жалобы на администрацию', 'interval': 43200}, 'forum.3110': {'sid': 'forum.3110', 'server': 'Christmas', 'node': 3110, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.3210': {'sid': 'forum.3210', 'server': 'Mirage', 'node': 3210, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.3300': {'sid': 'forum.3300', 'server': 'Love', 'node': 3300, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.619': {'sid': 'forum.619', 'server': 'Phoenix', 'node': 619, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.641': {'sid': 'forum.641', 'server': 'Chandler', 'node': 641, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.3545': {'sid': 'forum.3545', 'server': 'Drake', 'node': 3545, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.3850': {'sid': 'forum.3850', 'server': 'Space', 'node': 3850, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.635': {'sid': 'forum.635', 'server': 'Brainburg', 'node': 635, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.685': {'sid': 'forum.685', 'server': 'Saint Rose', 'node': 685, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.763': {'sid': 'forum.763', 'server': 'Mesa', 'node': 763, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.842': {'sid': 'forum.842', 'server': 'Red-Rock', 'node': 842, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.959': {'sid': 'forum.959', 'server': 'Yuma', 'node': 959, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1105': {'sid': 'forum.1105', 'server': 'Surprise', 'node': 1105, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.1138': {'sid': 'forum.1138', 'server': 'Prescott', 'node': 1138, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1237': {'sid': 'forum.1237', 'server': 'Glendale', 'node': 1237, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1297': {'sid': 'forum.1297', 'server': 'Kingman', 'node': 1297, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1402': {'sid': 'forum.1402', 'server': 'Winslow', 'node': 1402, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в банде', 'interval': 43200}, 'forum.1476': {'sid': 'forum.1476', 'server': 'Payson', 'node': 1476, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1590': {'sid': 'forum.1590', 'server': 'Gilbert', 'node': 1590, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1693': {'sid': 'forum.1693', 'server': 'Show Low', 'node': 1693, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1794': {'sid': 'forum.1794', 'server': 'Casa-Grande', 'node': 1794, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в бандах', 'interval': 43200}, 'forum.1912': {'sid': 'forum.1912', 'server': 'Page', 'node': 1912, 'kind': 'complaint', 'label': 'Жалобы на игроков не состоящих в организациях', 'interval': 43200}, 'forum.1991': {'sid': 'forum.1991', 'server': 'Sun-City', 'node': 1991, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.2139': {'sid': 'forum.2139', 'server': 'Queen-Creek', 'node': 2139, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.2303': {'sid': 'forum.2303', 'server': 'Sedona', 'node': 2303, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.2472': {'sid': 'forum.2472', 'server': 'Holiday', 'node': 2472, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.2570': {'sid': 'forum.2570', 'server': 'Wednesday', 'node': 2570, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.2767': {'sid': 'forum.2767', 'server': 'Yava', 'node': 2767, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.2917': {'sid': 'forum.2917', 'server': 'Faraway', 'node': 2917, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.3014': {'sid': 'forum.3014', 'server': 'Bumble Bee', 'node': 3014, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.3111': {'sid': 'forum.3111', 'server': 'Christmas', 'node': 3111, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.3211': {'sid': 'forum.3211', 'server': 'Mirage', 'node': 3211, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.3301': {'sid': 'forum.3301', 'server': 'Love', 'node': 3301, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в банде', 'interval': 43200}, 'forum.1204': {'sid': 'forum.1204', 'server': 'Phoenix', 'node': 1204, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.642': {'sid': 'forum.642', 'server': 'Chandler', 'node': 642, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.3546': {'sid': 'forum.3546', 'server': 'Drake', 'node': 3546, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.3851': {'sid': 'forum.3851', 'server': 'Space', 'node': 3851, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.636': {'sid': 'forum.636', 'server': 'Brainburg', 'node': 636, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.686': {'sid': 'forum.686', 'server': 'Saint Rose', 'node': 686, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.764': {'sid': 'forum.764', 'server': 'Mesa', 'node': 764, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.843': {'sid': 'forum.843', 'server': 'Red-Rock', 'node': 843, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.961': {'sid': 'forum.961', 'server': 'Yuma', 'node': 961, 'kind': 'complaint', 'label': 'Жалобы на лидеров государственных структур', 'interval': 43200}, 'forum.1106': {'sid': 'forum.1106', 'server': 'Surprise', 'node': 1106, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1139': {'sid': 'forum.1139', 'server': 'Prescott', 'node': 1139, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1238': {'sid': 'forum.1238', 'server': 'Glendale', 'node': 1238, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1298': {'sid': 'forum.1298', 'server': 'Kingman', 'node': 1298, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1403': {'sid': 'forum.1403', 'server': 'Winslow', 'node': 1403, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в мафии', 'interval': 43200}, 'forum.1477': {'sid': 'forum.1477', 'server': 'Payson', 'node': 1477, 'kind': 'complaint', 'label': 'Жалобы на nonRP разводы', 'interval': 43200}, 'forum.1591': {'sid': 'forum.1591', 'server': 'Gilbert', 'node': 1591, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1694': {'sid': 'forum.1694', 'server': 'Show Low', 'node': 1694, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1795': {'sid': 'forum.1795', 'server': 'Casa-Grande', 'node': 1795, 'kind': 'complaint', 'label': 'Жалобы на лидеров/заместителей организаций', 'interval': 43200}, 'forum.1913': {'sid': 'forum.1913', 'server': 'Page', 'node': 1913, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.1992': {'sid': 'forum.1992', 'server': 'Sun-City', 'node': 1992, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.2140': {'sid': 'forum.2140', 'server': 'Queen-Creek', 'node': 2140, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.2304': {'sid': 'forum.2304', 'server': 'Sedona', 'node': 2304, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.2473': {'sid': 'forum.2473', 'server': 'Holiday', 'node': 2473, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.2571': {'sid': 'forum.2571', 'server': 'Wednesday', 'node': 2571, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.2768': {'sid': 'forum.2768', 'server': 'Yava', 'node': 2768, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.2918': {'sid': 'forum.2918', 'server': 'Faraway', 'node': 2918, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.3016': {'sid': 'forum.3016', 'server': 'Bumble Bee', 'node': 3016, 'kind': 'complaint', 'label': 'Жалобы на лидеров государственных структур', 'interval': 43200}, 'forum.3112': {'sid': 'forum.3112', 'server': 'Christmas', 'node': 3112, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.3212': {'sid': 'forum.3212', 'server': 'Mirage', 'node': 3212, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.3302': {'sid': 'forum.3302', 'server': 'Love', 'node': 3302, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в мафии', 'interval': 43200}, 'forum.1205': {'sid': 'forum.1205', 'server': 'Phoenix', 'node': 1205, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.643': {'sid': 'forum.643', 'server': 'Chandler', 'node': 643, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.3547': {'sid': 'forum.3547', 'server': 'Drake', 'node': 3547, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.3852': {'sid': 'forum.3852', 'server': 'Space', 'node': 3852, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.638': {'sid': 'forum.638', 'server': 'Brainburg', 'node': 638, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.687': {'sid': 'forum.687', 'server': 'Saint Rose', 'node': 687, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.765': {'sid': 'forum.765', 'server': 'Mesa', 'node': 765, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.844': {'sid': 'forum.844', 'server': 'Red-Rock', 'node': 844, 'kind': 'complaint', 'label': 'Жалобы на лидеров и заместителей', 'interval': 43200}, 'forum.1017': {'sid': 'forum.1017', 'server': 'Yuma', 'node': 1017, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.1107': {'sid': 'forum.1107', 'server': 'Surprise', 'node': 1107, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1140': {'sid': 'forum.1140', 'server': 'Prescott', 'node': 1140, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.1286': {'sid': 'forum.1286', 'server': 'Glendale', 'node': 1286, 'kind': 'complaint', 'label': 'Жалобы на НРП разводы', 'interval': 43200}, 'forum.1336': {'sid': 'forum.1336', 'server': 'Kingman', 'node': 1336, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.1404': {'sid': 'forum.1404', 'server': 'Winslow', 'node': 1404, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1535': {'sid': 'forum.1535', 'server': 'Payson', 'node': 1535, 'kind': 'complaint', 'label': 'Опровержения со слётов', 'interval': 43200}, 'forum.1593': {'sid': 'forum.1593', 'server': 'Gilbert', 'node': 1593, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1695': {'sid': 'forum.1695', 'server': 'Show Low', 'node': 1695, 'kind': 'complaint', 'label': 'Опровержения на слёты', 'interval': 43200}, 'forum.1796': {'sid': 'forum.1796', 'server': 'Casa-Grande', 'node': 1796, 'kind': 'complaint', 'label': 'Опровержения на слёты', 'interval': 43200}, 'forum.1914': {'sid': 'forum.1914', 'server': 'Page', 'node': 1914, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.1993': {'sid': 'forum.1993', 'server': 'Sun-City', 'node': 1993, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.2141': {'sid': 'forum.2141', 'server': 'Queen-Creek', 'node': 2141, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.2305': {'sid': 'forum.2305', 'server': 'Sedona', 'node': 2305, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.2474': {'sid': 'forum.2474', 'server': 'Holiday', 'node': 2474, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.2572': {'sid': 'forum.2572', 'server': 'Wednesday', 'node': 2572, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.2770': {'sid': 'forum.2770', 'server': 'Yava', 'node': 2770, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.2920': {'sid': 'forum.2920', 'server': 'Faraway', 'node': 2920, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.3019': {'sid': 'forum.3019', 'server': 'Bumble Bee', 'node': 3019, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.3113': {'sid': 'forum.3113', 'server': 'Christmas', 'node': 3113, 'kind': 'complaint', 'label': 'Жалобы на лидеров/заместителей организаций', 'interval': 43200}, 'forum.3213': {'sid': 'forum.3213', 'server': 'Mirage', 'node': 3213, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.3303': {'sid': 'forum.3303', 'server': 'Love', 'node': 3303, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1221': {'sid': 'forum.1221', 'server': 'Phoenix', 'node': 1221, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.644': {'sid': 'forum.644', 'server': 'Chandler', 'node': 644, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.3549': {'sid': 'forum.3549', 'server': 'Drake', 'node': 3549, 'kind': 'complaint', 'label': 'Жалобы на НРП разводы', 'interval': 43200}, 'forum.3853': {'sid': 'forum.3853', 'server': 'Space', 'node': 3853, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.639': {'sid': 'forum.639', 'server': 'Brainburg', 'node': 639, 'kind': 'complaint', 'label': 'Жалобы на НонРП разводы', 'interval': 43200}, 'forum.688': {'sid': 'forum.688', 'server': 'Saint Rose', 'node': 688, 'kind': 'complaint', 'label': 'Жалобы на игроков состоящих в гос.организациях', 'interval': 43200}, 'forum.766': {'sid': 'forum.766', 'server': 'Mesa', 'node': 766, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.911': {'sid': 'forum.911', 'server': 'Red-Rock', 'node': 911, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.1019': {'sid': 'forum.1019', 'server': 'Yuma', 'node': 1019, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.1678': {'sid': 'forum.1678', 'server': 'Surprise', 'node': 1678, 'kind': 'complaint', 'label': 'Жалобы на nonRP разводы', 'interval': 43200}, 'forum.1141': {'sid': 'forum.1141', 'server': 'Prescott', 'node': 1141, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы/слеты', 'interval': 43200}, 'forum.1287': {'sid': 'forum.1287', 'server': 'Glendale', 'node': 1287, 'kind': 'complaint', 'label': 'Опровержения со слётов', 'interval': 43200}, 'forum.1346': {'sid': 'forum.1346', 'server': 'Kingman', 'node': 1346, 'kind': 'complaint', 'label': 'Опровержения с каптов', 'interval': 43200}, 'forum.1405': {'sid': 'forum.1405', 'server': 'Winslow', 'node': 1405, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.1976': {'sid': 'forum.1976', 'server': 'Payson', 'node': 1976, 'kind': 'complaint', 'label': 'Опровержение с мероприятия Mirage', 'interval': 43200}, 'forum.1595': {'sid': 'forum.1595', 'server': 'Gilbert', 'node': 1595, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.1697': {'sid': 'forum.1697', 'server': 'Show Low', 'node': 1697, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы/слеты', 'interval': 43200}, 'forum.1798': {'sid': 'forum.1798', 'server': 'Casa-Grande', 'node': 1798, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.1915': {'sid': 'forum.1915', 'server': 'Page', 'node': 1915, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.1994': {'sid': 'forum.1994', 'server': 'Sun-City', 'node': 1994, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.2144': {'sid': 'forum.2144', 'server': 'Queen-Creek', 'node': 2144, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.2308': {'sid': 'forum.2308', 'server': 'Sedona', 'node': 2308, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.2475': {'sid': 'forum.2475', 'server': 'Holiday', 'node': 2475, 'kind': 'complaint', 'label': 'Жалобы на НРП разводы, махинации и др. нарушения', 'interval': 43200}, 'forum.2573': {'sid': 'forum.2573', 'server': 'Wednesday', 'node': 2573, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.2771': {'sid': 'forum.2771', 'server': 'Yava', 'node': 2771, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.2923': {'sid': 'forum.2923', 'server': 'Faraway', 'node': 2923, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.3020': {'sid': 'forum.3020', 'server': 'Bumble Bee', 'node': 3020, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.3114': {'sid': 'forum.3114', 'server': 'Christmas', 'node': 3114, 'kind': 'complaint', 'label': 'Опровержения на слёты', 'interval': 43200}, 'forum.3215': {'sid': 'forum.3215', 'server': 'Mirage', 'node': 3215, 'kind': 'complaint', 'label': 'Опровержения со слетов имущества', 'interval': 43200}, 'forum.3304': {'sid': 'forum.3304', 'server': 'Love', 'node': 3304, 'kind': 'complaint', 'label': 'Жалобы на Махинации и NRP Разводы', 'interval': 43200}, 'forum.2376': {'sid': 'forum.2376', 'server': 'Phoenix', 'node': 2376, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.946': {'sid': 'forum.946', 'server': 'Chandler', 'node': 946, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.3550': {'sid': 'forum.3550', 'server': 'Drake', 'node': 3550, 'kind': 'complaint', 'label': 'Опровержения со слётов', 'interval': 43200}, 'forum.3854': {'sid': 'forum.3854', 'server': 'Space', 'node': 3854, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.948': {'sid': 'forum.948', 'server': 'Brainburg', 'node': 948, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.728': {'sid': 'forum.728', 'server': 'Saint Rose', 'node': 728, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.767': {'sid': 'forum.767', 'server': 'Mesa', 'node': 767, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.1216': {'sid': 'forum.1216', 'server': 'Red-Rock', 'node': 1216, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.1677': {'sid': 'forum.1677', 'server': 'Yuma', 'node': 1677, 'kind': 'complaint', 'label': 'Жалобы на лидеров нелегальных структур', 'interval': 43200}, 'forum.2547': {'sid': 'forum.2547', 'server': 'Surprise', 'node': 2547, 'kind': 'complaint', 'label': 'Жалобы на нарушения правил Лагеря бандитов', 'interval': 43200}, 'forum.1546': {'sid': 'forum.1546', 'server': 'Glendale', 'node': 1546, 'kind': 'complaint', 'label': 'Жалобы на серверные мероприятия', 'interval': 43200}, 'forum.1347': {'sid': 'forum.1347', 'server': 'Kingman', 'node': 1347, 'kind': 'complaint', 'label': 'Опровержения со стрел/аиров/корабля', 'interval': 43200}, 'forum.1406': {'sid': 'forum.1406', 'server': 'Winslow', 'node': 1406, 'kind': 'complaint', 'label': 'Опровержения со слётов', 'interval': 43200}, 'forum.1596': {'sid': 'forum.1596', 'server': 'Gilbert', 'node': 1596, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.1855': {'sid': 'forum.1855', 'server': 'Casa-Grande', 'node': 1855, 'kind': 'complaint', 'label': 'Опровержение с каптов', 'interval': 43200}, 'forum.1916': {'sid': 'forum.1916', 'server': 'Page', 'node': 1916, 'kind': 'complaint', 'label': 'Жалобы на лидеров', 'interval': 43200}, 'forum.1996': {'sid': 'forum.1996', 'server': 'Sun-City', 'node': 1996, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.2145': {'sid': 'forum.2145', 'server': 'Queen-Creek', 'node': 2145, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.2476': {'sid': 'forum.2476', 'server': 'Holiday', 'node': 2476, 'kind': 'complaint', 'label': 'Опровержения со слётов', 'interval': 43200}, 'forum.2575': {'sid': 'forum.2575', 'server': 'Wednesday', 'node': 2575, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.2924': {'sid': 'forum.2924', 'server': 'Faraway', 'node': 2924, 'kind': 'complaint', 'label': 'Опровержения со слетов', 'interval': 43200}, 'forum.3070': {'sid': 'forum.3070', 'server': 'Bumble Bee', 'node': 3070, 'kind': 'complaint', 'label': 'Жалобы на мафии', 'interval': 43200}, 'forum.3117': {'sid': 'forum.3117', 'server': 'Christmas', 'node': 3117, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы/слеты', 'interval': 43200}, 'forum.3216': {'sid': 'forum.3216', 'server': 'Mirage', 'node': 3216, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.3305': {'sid': 'forum.3305', 'server': 'Love', 'node': 3305, 'kind': 'complaint', 'label': 'Опровержения со слётов', 'interval': 43200}, 'forum.1367': {'sid': 'forum.1367', 'server': 'Chandler', 'node': 1367, 'kind': 'complaint', 'label': 'Опровержения со слетов Имущества', 'interval': 43200}, 'forum.3551': {'sid': 'forum.3551', 'server': 'Drake', 'node': 3551, 'kind': 'complaint', 'label': 'Жалобы на серверные мероприятия', 'interval': 43200}, 'forum.3856': {'sid': 'forum.3856', 'server': 'Space', 'node': 3856, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.1359': {'sid': 'forum.1359', 'server': 'Brainburg', 'node': 1359, 'kind': 'complaint', 'label': 'Жалобы на игроков не сост. в организациях', 'interval': 43200}, 'forum.1123': {'sid': 'forum.1123', 'server': 'Saint Rose', 'node': 1123, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.1364': {'sid': 'forum.1364', 'server': 'Mesa', 'node': 1364, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.1366': {'sid': 'forum.1366', 'server': 'Kingman', 'node': 1366, 'kind': 'complaint', 'label': 'Опровержения со слетов домов, бизнеса, транспорта', 'interval': 43200}, 'forum.1856': {'sid': 'forum.1856', 'server': 'Casa-Grande', 'node': 1856, 'kind': 'complaint', 'label': 'Опровержения со стрел/аиров/корабля', 'interval': 43200}, 'forum.1917': {'sid': 'forum.1917', 'server': 'Page', 'node': 1917, 'kind': 'complaint', 'label': 'Опровержение со слетов', 'interval': 43200}, 'forum.2461': {'sid': 'forum.2461', 'server': 'Sun-City', 'node': 2461, 'kind': 'complaint', 'label': 'Жалобы на участников Злов.Дворца/Лагеря бандитов', 'interval': 43200}, 'forum.2477': {'sid': 'forum.2477', 'server': 'Holiday', 'node': 2477, 'kind': 'complaint', 'label': 'Жалобы на серверные мероприятия', 'interval': 43200}, 'forum.2577': {'sid': 'forum.2577', 'server': 'Wednesday', 'node': 2577, 'kind': 'complaint', 'label': 'Опровержения с каптов', 'interval': 43200}, 'forum.3071': {'sid': 'forum.3071', 'server': 'Bumble Bee', 'node': 3071, 'kind': 'complaint', 'label': 'Жалобы на бандитов', 'interval': 43200}, 'forum.2045': {'sid': 'forum.2045', 'server': 'Saint Rose', 'node': 2045, 'kind': 'complaint', 'label': 'Опровержения с каптов', 'interval': 43200}, 'forum.3172': {'sid': 'forum.3172', 'server': 'Kingman', 'node': 3172, 'kind': 'complaint', 'label': 'Жалобы на серверные мероприятия', 'interval': 43200}, 'forum.2550': {'sid': 'forum.2550', 'server': 'Casa-Grande', 'node': 2550, 'kind': 'complaint', 'label': 'Жалобы на лагерь бандитов', 'interval': 43200}, 'forum.1967': {'sid': 'forum.1967', 'server': 'Page', 'node': 1967, 'kind': 'complaint', 'label': 'Жалобы на NonRP разводы', 'interval': 43200}, 'forum.3279': {'sid': 'forum.3279', 'server': 'Sun-City', 'node': 3279, 'kind': 'complaint', 'label': 'Опровержения с каптов', 'interval': 43200}, 'forum.3074': {'sid': 'forum.3074', 'server': 'Bumble Bee', 'node': 3074, 'kind': 'complaint', 'label': 'Жалобы на лидеров нелегальных структур', 'interval': 43200}, 'forum.3548': {'sid': 'forum.3548', 'server': 'Drake', 'node': 3548, 'kind': 'complaint', 'label': 'Жалобы на игроков в гос.организациях', 'interval': 43200}}
EXT_FORUM_BASE='https://arizona-ai.ru/api/v1/'
def external_forum_url(spec):
 if spec['kind'] in ('result','start'):
  return EXT_FORUM_BASE+'forum/search/threads?'+urllib.parse.urlencode(dict(query='Аукцион завершен' if spec['kind']=='result' else 'Аукцион',nodes=spec['node'],include_children=str(spec.get('include_children',False)).lower(),search_type='post' if spec['kind']=='result' else 'thread',sort='date'))
 return EXT_FORUM_BASE+f"forum/category/{spec['node']}/threads/details?page=1"
EXT_YT_CHANNELS={'UCXotYezBideUT6nfBryO1uw': 'Arizona Games — видео', 'UCilTeYSLWrLaXuE8CNNPeAg': 'Чикардо', 'UCdjP12lbrkYBniQ8HzFZR-A': 'Sanchezics', 'UCuWNmdHbXJ0fUMvfCUC7vdg': 'ХОМЕР', 'UCdm4DqOP4GyHcMl1_SihbJQ': 'хБим.', 'UCBvmDtemcjIGaRET5FZXPBg': 'MONTA', 'UC7WXK9o6Ji0mff2ZPln7jDw': 'treyz!', 'UC9ErqoQCk1ViLjLiBCCb9iA': 'Jayscore', 'UCUnegYVRTamiOhBJxN0I7rw': 'Bobylew', 'UCdkwPZqJGBBH4Ko3kuHHEmA': 'Рина', 'UCBgO4VWzJZhTArw0yAUOm_Q': 'Ernesto Show', 'UC6sLZEmljKETj2E45WCCPKA': 'Waldemar', 'UC5127mnNnKh3tJ_8hNaUaAA': 'Zlappy', 'UCQviKmxQcQexeHHkqH7kBOA': 'DEVDSTVX — Каратель Госки', 'UCYIopnTTpzWoFOFf9vX45Zw': 'Грозная Гантеля — YouTube', 'UChJEc_0Kpbu8Fhqo0zT-E1g': 'Стью — YouTube', 'UCsfJWA_lsGfFUklldG9-m0Q': 'Sergey Lance — YouTube', 'UCPaY06ykUqN5aQ3Z2vj9UVg': 'Vanilka — YouTube', 'UCiHPH2wnHA21DhYT7MBHJXA': 'Маструм — YouTube', 'UCkFDQjKYMsb7mQvpspTV6_A': 'Ринжи — YouTube', 'UCI5WIvTzOMlMpDN3VgUjt7w': 'Black Jesus — YouTube', 'UC91Qqy0dNsW5Fcj0eNgZWdg': 'Денказор — YouTube', 'UCCH5tjTkezWxLdSPQbIVPtg': 'Айдана — YouTube', 'UCarrYQ4limkwZPE4rAdIZcQ': 'Roy Shelby — архив администратора', 'UCv5LkQONbUy9IJqE_rw75Tg': 'Arizona Wednesday — видео сервера', 'UCW8HpBUhdPkHnX_b-3bYQbw': 'Arizona Role Play Gilbert — видео', 'UCrbJ_RQzunNb3DX8HtQShxw': 'Кристмас — автор', 'UCss3UptDIg_Ic-D7SX-WeeA': 'Мексу — YouTube', 'UCc2Y9jMTa4oyvPDtAgh-JXQ': 'Maras Shakur — YouTube', 'UCJ-eZEmBBYde0Te7r2_A5Hg': 'LennyFirst', 'UCJZNOM92mCHO3xrjR7g4Izg': 'Leonardo Toren', 'UCysClhuhaYIbgxsEgAR-zOg': 'Pakemaker', 'UCblhOXdqbl59oDR_-HEDCLw': 'Смоук Риверо', 'UC_CQ-X34UqjJFyV0nmrK7lg': 'Young Seller', 'UCLAwtmZsZQrbyUC4kOA9uCg': 'Алик Лезгин', 'UC5hQyIjhY8o7Vqxni791log': 'Рекс?', 'UCHRXXDaRmrD-l5Q6pSyfTCg': 'Maras Rofls — нарезки', 'UCZYFR65RmDAIWayGpNniiGg': 'Baron Koron', 'UCxZxrDMK46KHCVyyU_qPXqQ': 'Itachi', 'UCvYG1_GqJjPLzRjL_CUTvFw': 'Jellex', 'UC2GQyTb3Ptouvl4gPDiMFvA': 'KATANA', 'UCLvgKUHaMpT8MwIkTzOiqjA': 'Katsu Babetape', 'UCmEEWhM1gciGCzxXO3DALEg': 'LMIKE', 'UC8IpWxh6J1XFWjbF4lh9lVw': 'Mau Damiano', 'UC8NqK-GgyYdriDm54Q22z2A': 'OSTAP', 'UCYVrxVsN7ZHjIXUXlvvtqNQ': 'Venni', 'UCCIQh652C-6DZvhlg2VHXFA': 'Барри', 'UClmq5FGTlXSeE_gs2xM_98g': 'ШТОРМ'}
EXT_YT_INTERVALS={'UCarrYQ4limkwZPE4rAdIZcQ': 21600, 'UCv5LkQONbUy9IJqE_rw75Tg': 7200, 'UCW8HpBUhdPkHnX_b-3bYQbw': 7200, 'UCrbJ_RQzunNb3DX8HtQShxw': 3600, 'UCss3UptDIg_Ic-D7SX-WeeA': 3600, 'UCc2Y9jMTa4oyvPDtAgh-JXQ': 3600, 'UCJ-eZEmBBYde0Te7r2_A5Hg': 7200, 'UCJZNOM92mCHO3xrjR7g4Izg': 21600, 'UCysClhuhaYIbgxsEgAR-zOg': 21600, 'UCblhOXdqbl59oDR_-HEDCLw': 7200, 'UC_CQ-X34UqjJFyV0nmrK7lg': 21600, 'UCLAwtmZsZQrbyUC4kOA9uCg': 3600, 'UCZYFR65RmDAIWayGpNniiGg': 3600, 'UCxZxrDMK46KHCVyyU_qPXqQ': 21600, 'UCvYG1_GqJjPLzRjL_CUTvFw': 21600, 'UC2GQyTb3Ptouvl4gPDiMFvA': 21600, 'UCLvgKUHaMpT8MwIkTzOiqjA': 3600, 'UCmEEWhM1gciGCzxXO3DALEg': 21600, 'UC8IpWxh6J1XFWjbF4lh9lVw': 3600, 'UC8NqK-GgyYdriDm54Q22z2A': 3600, 'UCYVrxVsN7ZHjIXUXlvvtqNQ': 3600, 'UCCIQh652C-6DZvhlg2VHXFA': 21600, 'UClmq5FGTlXSeE_gs2xM_98g': 21600}
# Wave 3: canonical IDs and public Arizona sample confirmed live in 0.13.32.
EXT_YT_CHANNELS.update({'UCjXxI76prARLd0gI5IxsH9Q': 'DANTE', 'UCwrNkeWwahveYd-osLhATMQ': 'HitOk', 'UCFFg47yuqcbpGWX-V6LqcyA': 'MALFOY', 'UCVH0ZsRMDcVehTAhk6fsYVQ': 'ROMERO', 'UCfE0LhwdtKc-aUaVlyuhfUw': 'Richi', 'UCzbQOJYSIOtSxnnAqJvhD0w': 'ВЕРТЕИЧ'})
EXT_YT_INTERVALS.update({'UCjXxI76prARLd0gI5IxsH9Q': 21600, 'UCwrNkeWwahveYd-osLhATMQ': 21600, 'UCFFg47yuqcbpGWX-V6LqcyA': 3600, 'UCVH0ZsRMDcVehTAhk6fsYVQ': 21600, 'UCfE0LhwdtKc-aUaVlyuhfUw': 21600, 'UCzbQOJYSIOtSxnnAqJvhD0w': 7200})
# Wave 4: all four identities and upload playlists resolved live in 0.13.42.
EXT_YT_WAVE4_CHANNELS={'UCiJdH5T5QkawTXbkY6iUybA':'Dapo Show','UCAlh_R_OMBbNGE1Dqk7RWtw':'Revazz','UCKByA-CSu8NlTn8If3Yko4g':'Мунжиро','UCdOeLVdo_3mBVxdxRTL5MZA':'Фэлдан'}
EXT_YT_CHANNELS.update(EXT_YT_WAVE4_CHANNELS)
EXT_YT_INTERVALS.update({cid:3600 for cid in EXT_YT_WAVE4_CHANNELS})
# Wave 5: exact public Arizona samples and channel IDs verified live in 0.13.48.
EXT_YT_WAVE5_CHANNELS={'UCMue2XRlD21o5ARH7rAYQzg':'Arizona RP Christmas','UCSWO5e0-qSCagNoUZVdjKnw':'Fasty','UCEUKU0O5xb_iU0lY7p5mhEQ':'Jeezly','UCAX49n0MD3_zlNdyUykGEkQ':'Дядя Ярик'}
EXT_YT_CHANNELS.update(EXT_YT_WAVE5_CHANNELS)
EXT_YT_INTERVALS.update({cid:3600 for cid in EXT_YT_WAVE5_CHANNELS})
# Wave 7: exact public Arizona samples and channel identities all confirmed live
# on .65. Six-hour polls add forecast 54 units/day, still below the 2500 guard.
EXT_YT_WAVE7_CHANNELS={'UCso7DheAFaZm7XEQcF-2cmw':'NEKO — Christmas','UCYwMQrIhEa7uqsHovK71Twg':'Logan&Lans','UCpainYajTSxpTVLCC0nzOtQ':'akioMORI','UCizu0efBNZLvX4pIK_w60ww':'sletuchev','UC0qGrrcGukDkm53Dk7_xBaw':'Визз Кэмптон','UCoLLs2vieXfEQQBH42Mn1Tw':'Maras Cuts — нарезки'}
EXT_YT_CHANNELS.update(EXT_YT_WAVE7_CHANNELS)
EXT_YT_INTERVALS.update({cid:21600 for cid in EXT_YT_WAVE7_CHANNELS})
# Wave 8: only the two channels with verified recent public Arizona footage.
EXT_YT_WAVE8_CHANNELS={'UCaFX4qLyWd5g36nqnQZC3dw':'SAM THE ЖTA','UC1JWn8yCrQOeJL9VCihrKQg':'КАТАЛИНА'}
EXT_YT_CHANNELS.update(EXT_YT_WAVE8_CHANNELS)
EXT_YT_INTERVALS.update({cid:21600 for cid in EXT_YT_WAVE8_CHANNELS})
# FOZEROV: recent explicit game sample and exact API identity confirmed 05:52.
EXT_YT_WAVE9_CHANNELS={'UCa79LlsC_s8TXXoFwCoPN7w':'FOZEROV'}
EXT_YT_CHANNELS.update(EXT_YT_WAVE9_CHANNELS)
EXT_YT_INTERVALS.update({cid:21600 for cid in EXT_YT_WAVE9_CHANNELS})

EXT_YT_DISCOVERY={'Pakemaker': ('forHandle', 'pakemakergamechannel'), 'LennyFirst': ('forUsername', 'LennyFirst'), 'Young Seller': ('forHandle', 'YoungSellerSAMP'), 'Smoke Rivero': ('forHandle', 'Smoke_Rivero'), 'Leonardo Toren': ('forHandle', 'yumatoren'), 'Алик Лезгин': ('forHandle', 'alik.lezgin'), 'Рекс?': ('id', 'UC5hQyIjhY8o7Vqxni791log')}
EXT_WAVE2_VID=re.compile(r'[A-Za-z0-9_-]{11}')
EXT_WAVE2_CID=re.compile(r'UC[A-Za-z0-9_-]{22}')
EXT_WAVE2_GAME=re.compile(r'arizona|аризон',re.I)
EXT_YT_WAVE2={
 'OSTAP':('video','mw1SFIMEm2I'),'Katsu Babetape':('video','nL87ruidwCA'),
 'Baron Koron':('video','-oR5IpZ0Lyk'),'Itachi':('video','A8JtvR3xwnk'),
 'KATANA':('video','Jf0aa93BBlQ'),'Барри':('video','ORhA6z0gJds'),
 'LMIKE':('video','W2WxSE3DZLI'),'ШТОРМ':('video','p2RtDTAST24'),
 'Jellex':('video','dX_szUV_mrk'),'Mau Damiano':('id','UC8IpWxh6J1XFWjbF4lh9lVw'),
 'Venni':('id','UCYVrxVsN7ZHjIXUXlvvtqNQ')}
EXT_YT_WAVE3={'ROMERO':('video','iNDLTtcwgDc'),'HitOk':('video','o4tZOjK-_8M'),
 'Richi':('video','9e1l7aumlOk'),'ВЕРТЕИЧ':('video','Z3A8eNCtz8s'),
 'DANTE':('video','paBvUG2vlmI'),'MALFOY':('video','74ZAXhpe9jU')}
EXT_YT_WAVE4={'Dapo Show':('id','UCiJdH5T5QkawTXbkY6iUybA'),'Revazz':('id','UCAlh_R_OMBbNGE1Dqk7RWtw'),'Мунжиро':('video','ZOlHBojL_no'),'Фэлдан':('video','ISptfEmHgjE')}
EXT_YT_WAVE5={'Arizona RP Christmas':('video','Fo5iUDkBe3o'),'Дядя Ярик':('video','kj_fCQRB4XI'),'Jeezly':('video','W34eVHz_Vi0'),'Fasty':('video','vULG4CWO5us')}
# Wave6: research-only. Official project-linked host channel and an explicit
# Arizona gameplay sample from Фейкез. Never add either to active monitoring here.
EXT_YT_WAVE6={'IRINA PLAY':('id','UCBhr4pvjzmiUv1JtKB2ixQg'),'Фейкез':('video','I37Ss5yVtws')}
# Wave 7: six recent public game-video candidates; direct API validation pending.
# Existing batch validation only; resolve identity before any activation.
EXT_YT_WAVE7={'NEKO — Christmas':('video','QfR1rM-xL-E'),'Logan&Lans':('video','Xv1LvV59S3M'),'akioMORI':('video','-bL3m1S6kco'),'sletuchev':('video','pw1u1K6NjEs'),'Визз Кэмптон':('video','X7HhaB3zk9c'),'Maras Cuts':('video','WhNZDJQL7cs')}
# Wave 8: two verified channels scheduled above; remaining identities are research only.
EXT_YT_WAVE8={'SAM THE ЖTA':('video','3Mn79D4oWwE'),'SC MASON':('id','UCci6Co7lyyuC2f-QfCn1bJg'),'QUINCY NEY':('video','oPGUA5D1YxY'),'КАТАЛИНА':('id','UC1JWn8yCrQOeJL9VCihrKQg'),'Ися':('video','rGGZDta7b-w')}
# Wave 9: metadata evidence only. Isya's alternate sample is historical; identity does not prove current activity.
EXT_YT_WAVE9={'FOZEROV':('video','69R2DCE9EvQ'),'Ися — альтернативный пример':('video','fC6Arv0VN8M')}
EXT_YT_BATCH_CANDIDATES={**EXT_YT_WAVE2,**EXT_YT_WAVE3,**EXT_YT_WAVE4,**EXT_YT_WAVE5,**EXT_YT_WAVE6,**EXT_YT_WAVE7,**EXT_YT_WAVE8,**EXT_YT_WAVE9}
# Explicit alternate game names; preserve Arizona comparisons and unknown titles for human triage.
VIDEO_OTHER_GAME=re.compile(r'(?<![A-Za-zА-Яа-яЁё0-9])(?:RMRP|Grand[ _-]*Mobile|Black[ _-]*Russia|Russia[ _-]*Online|Roblox|Rob[ _-]*Run|Majestic(?:[ _-]*RP)?|Radmir(?:[ _-]*RP)?|Rodina(?:[ _-]*RP)?|Amazing[ _-]*RP|Next[ _-]*RP|GTA[ _-]*[5V][ _-]*RP|ГТА[ _-]*5[ _-]*РП|РМРП|Гранд[ _-]*Мобайл|Блэк[ _-]*Раша|Россия[ _-]*Онлайн|Роблокс|Маджестик|Радмир|Родина[ _-]*РП)(?![A-Za-zА-Яа-яЁё0-9])',re.I)
def video_game_scope(title):
 if not isinstance(title,str):return 'unknown'
 if EXT_WAVE2_GAME.search(title):return 'arizona'
 if VIDEO_OTHER_GAME.search(title):return 'other'
 return 'unknown'


APP_VERSION='0.13.112'
OWNER_EDITORIAL_VERSION='0.14.0-owner-preview'
EXT_YT_BASE="https://youtube.googleapis.com/youtube/v3/"
EXT_YT_TTL=28*86400
EXT_YT_PLAYLIST_TTL=7*86400
EXT_VK_HANDLES={'arizonastaterp': {'label': 'Arizona Role Play', 'interval': 3600, 'category': 'official'}, 'arizona_mob': {'label': 'Arizona Mobile', 'interval': 7200, 'category': 'official'}, 'az_free': {'label': 'Arizona RP — свободная группа', 'interval': 14400, 'category': 'community'}, 'ag_workshop': {'label': 'Мастерская Arizona Games', 'interval': 7200, 'category': 'official'}, 'agm_workshop': {'label': 'Мастерская Arizona Mobile', 'interval': 7200, 'category': 'official'}, 'games_arizona': {'label': 'Arizona Games — компания', 'interval': 7200, 'category': 'official'}, 'forumnick': {'label': 'Форумник GTA — VK', 'interval': 7200, 'category': 'news'}, 'arizonarphot': {'label': 'Arizona RP HOT — VK', 'interval': 7200, 'category': 'news'}, 'taynoe_logovo': {'label': 'Тайное Логово — VK', 'interval': 7200, 'category': 'news'}, 'azrpnovosti': {'label': 'ARIZONA INSIDE — VK', 'interval': 7200, 'category': 'news'}, 'arizona1phoenix': {'label': 'Arizona Phoenix', 'interval': 14400, 'category': 'server'}, 'ariztucson': {'label': 'Arizona Tucson', 'interval': 14400, 'category': 'server'}, 'azrpscottdale': {'label': 'Arizona Scottdale', 'interval': 14400, 'category': 'server'}, 'azrpchandler': {'label': 'Arizona Chandler', 'interval': 14400, 'category': 'server'}, 'brainburg_arizona': {'label': 'Arizona Brainburg', 'interval': 14400, 'category': 'server'}, 'saint_rose_official': {'label': 'Arizona Saint Rose', 'interval': 14400, 'category': 'server'}, 'arizonarpmesa7': {'label': 'Arizona Mesa', 'interval': 14400, 'category': 'server'}, 'arizonarpyuma': {'label': 'Arizona Yuma', 'interval': 14400, 'category': 'server'}, 'prescottazrp': {'label': 'Arizona Prescott — VK', 'interval': 14400, 'category': 'server'}, 'glendalearz': {'label': 'Arizona Glendale', 'interval': 14400, 'category': 'server'}, 'kingman13': {'label': 'Arizona Kingman', 'interval': 14400, 'category': 'server'}, 'showlowazrp': {'label': 'Arizona Show Low', 'interval': 14400, 'category': 'server'}, 'casagrandearizona': {'label': 'Arizona Casa Grande', 'interval': 14400, 'category': 'server'}, 'azrppage': {'label': 'Arizona Page', 'interval': 14400, 'category': 'server'}, 'arzsedona22': {'label': 'Arizona Sedona', 'interval': 14400, 'category': 'server'}, 'arzholiday23': {'label': 'Arizona Holiday', 'interval': 14400, 'category': 'server'}, 'arz24wednesday': {'label': 'Arizona Wednesday', 'interval': 14400, 'category': 'server'}, 'arzfaraway': {'label': 'Arizona Faraway — VK', 'interval': 14400, 'category': 'server'}, 'miragearz29': {'label': 'Arizona Mirage', 'interval': 14400, 'category': 'server'}, 'arizonalove30': {'label': 'Arizona Love', 'interval': 14400, 'category': 'server'}, 'arzdrake31': {'label': 'Arizona Drake', 'interval': 3600, 'category': 'server'}, 'azrpredrock': {'label': 'Arizona Red-Rock', 'interval': 14400, 'category': 'server'}, 'arizonapayson15': {'label': 'Arizona Payson', 'interval': 14400, 'category': 'server'}, 'arzspace32': {'label': 'Arizona Space', 'interval': 14400, 'category': 'server'}, 'arizonagilbert16': {'label': 'Arizona Gilbert', 'interval': 14400, 'category': 'server'}, 'arizonaqueen21': {'label': 'Arizona Queen Creek', 'interval': 14400, 'category': 'server'}, 'arizona_sun20': {'label': 'Arizona Sun City', 'interval': 14400, 'category': 'server'}, 'arzmobile1': {'label': 'Arizona Mobile 1 — VK', 'interval': 14400, 'category': 'server'}, 'arizonamob2': {'label': 'Arizona Mobile 2 — VK', 'interval': 14400, 'category': 'server'}}
EXTERNAL_SPECS={
 **{"vk."+k:("vk_wall","VK · "+v["label"],"https://vk.com/"+k,v["interval"]) for k,v in EXT_VK_HANDLES.items()},
 **{"youtube."+k:("youtube","YouTube · "+v,"https://www.youtube.com/channel/"+k,EXT_YT_INTERVALS.get(k,3600)) for k,v in EXT_YT_CHANNELS.items()},
 **{sid:('forum_result' if spec['kind']=='result' else 'forum_candidate' if spec['kind']=='start' else 'forum_thread',spec['server']+' · '+spec['label'],
  external_forum_url(spec),spec['interval']) for sid,spec in EXT_FORUM_CONFIG.items()},
 'arzhub.changes':('arzhub_changes','ArzHub · Изменения предметов','https://arzhub.top/items/changes',21600),
 'official.patchnotes':('official_help','Официальные патчноуты','https://chatwoot.arizona-rp.com/hc/arizona-rp/ru/categories/patchnotes',1800),
 'official.updates':('official_help','Новости обновлений Arizona','https://chatwoot.arizona-rp.com/hc/arizona-rp/ru/categories/updates',1800),
 'rutube.51080761':('rutube','Ernesto Show · RUTUBE','https://rutube.ru/api/video/person/51080761/?format=json&page=1',3600),
 'rutube.21714835':('rutube','Маквин · RUTUBE','https://rutube.ru/api/video/person/21714835/?format=json&page=1',3600),
}
EXT_ROBOTS='https://chatwoot.arizona-rp.com/robots.txt'
EXT_ROBOTS_BY_HOST={'chatwoot.arizona-rp.com':EXT_ROBOTS,'rutube.ru':'https://rutube.ru/robots.txt','arzhub.top':'https://arzhub.top/robots.txt'}
EXT_UA='ARZPulse/0.1 (public link metadata)'
EXT_LIMIT=1024*1024
def external_init():
 with db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS external_sources(id TEXT PRIMARY KEY,provider TEXT,label TEXT,url TEXT,interval INTEGER,enabled INTEGER DEFAULT 1,status TEXT DEFAULT 'pending',last_attempt INTEGER DEFAULT 0,last_success INTEGER DEFAULT 0,next_due INTEGER DEFAULT 0,etag TEXT DEFAULT '',modified TEXT DEFAULT '',baseline INTEGER DEFAULT 0,failures INTEGER DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS external_schedule_migrations(name TEXT PRIMARY KEY)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_error_counts(stage TEXT NOT NULL,reason TEXT NOT NULL,count INTEGER NOT NULL,last_seen INTEGER NOT NULL,PRIMARY KEY(stage,reason))")
  c.execute("CREATE TABLE IF NOT EXISTS forum_listing_sizes(source_id TEXT PRIMARY KEY,rows_bucket INTEGER NOT NULL,state TEXT NOT NULL,checked INTEGER NOT NULL,max_valid_rows INTEGER NOT NULL DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_request_metrics(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL,stage TEXT NOT NULL,outcome TEXT NOT NULL,duration_ms INTEGER NOT NULL)")
  c.execute("CREATE INDEX IF NOT EXISTS forum_request_metrics_ts ON forum_request_metrics(ts)")
  c.execute("CREATE TABLE IF NOT EXISTS external_worker_metrics(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL,action TEXT NOT NULL,duration_ms INTEGER NOT NULL,sleep_ms INTEGER NOT NULL,cadence_ms INTEGER NOT NULL)")
  c.execute("CREATE INDEX IF NOT EXISTS external_worker_metrics_ts ON external_worker_metrics(ts)")

  c.execute("CREATE TABLE IF NOT EXISTS external_entries(provider TEXT,remote_id TEXT,title TEXT,url TEXT,first_seen INTEGER,last_seen INTEGER,revision INTEGER DEFAULT 1,baseline INTEGER DEFAULT 1,PRIMARY KEY(provider,remote_id))")
  for col in ('published_label','flags'):
   if col not in {r[1] for r in c.execute('PRAGMA table_info(external_entries)')}:c.execute(f"ALTER TABLE external_entries ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
  c.execute("CREATE TABLE IF NOT EXISTS external_refs(source_id TEXT,provider TEXT,remote_id TEXT,last_seen INTEGER,PRIMARY KEY(source_id,provider,remote_id))")
  c.execute("CREATE INDEX IF NOT EXISTS external_refs_remote ON external_refs(provider,remote_id,source_id)")
  c.executemany("INSERT OR IGNORE INTO external_sources(id,provider,label,url,interval,enabled,status) VALUES(?,?,?,?,?,?,?)",[(k,*v,int(not k.startswith(('forum.','youtube.','vk.'))),'Нужен ключ / включение' if k.startswith(('forum.','youtube.','vk.')) else 'pending') for k,v in EXTERNAL_SPECS.items()])
  c.executemany('UPDATE external_sources SET provider=?,label=?,url=?,interval=? WHERE id=?',[(v[0],v[1],v[2],v[3],k) for k,v in EXTERNAL_SPECS.items() if k.startswith(('forum.','youtube.'))])
  c.execute("CREATE TABLE IF NOT EXISTS forum_calls(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL)")
  c.execute('CREATE INDEX IF NOT EXISTS forum_calls_ts ON forum_calls(ts)')
  c.execute("CREATE TABLE IF NOT EXISTS forum_budget(id INTEGER PRIMARY KEY CHECK(id=1),checked INTEGER DEFAULT 0,remaining INTEGER DEFAULT 0,cooldown INTEGER DEFAULT 0)")
  c.execute('INSERT OR IGNORE INTO forum_budget(id) VALUES(1)')
  c.execute("CREATE TABLE IF NOT EXISTS forum_citation_audit(thread_id TEXT PRIMARY KEY,state TEXT NOT NULL,node_id INTEGER,server TEXT NOT NULL DEFAULT '',kind TEXT NOT NULL DEFAULT '',checked INTEGER NOT NULL,next_due INTEGER NOT NULL,failures INTEGER NOT NULL DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_citation_policy(id INTEGER PRIMARY KEY CHECK(id=1),cooldown INTEGER NOT NULL DEFAULT 0)")
  c.execute("INSERT OR IGNORE INTO forum_citation_policy VALUES(1,0)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_citation_calls(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL)")

  c.execute("CREATE TABLE IF NOT EXISTS forum_details(thread_id TEXT PRIMARY KEY,source_id TEXT NOT NULL,provider TEXT NOT NULL,revision INTEGER NOT NULL,title TEXT NOT NULL,phase TEXT NOT NULL,due INTEGER NOT NULL,updated INTEGER NOT NULL,failures INTEGER DEFAULT 0,pages INTEGER DEFAULT 0,original_id TEXT DEFAULT '',post_id TEXT DEFAULT '',status TEXT DEFAULT '',reply_date TEXT DEFAULT '',reply_url TEXT DEFAULT '',reply_label TEXT DEFAULT '')")
  c.execute('CREATE INDEX IF NOT EXISTS forum_details_due ON forum_details(phase,due)')
  c.execute("CREATE TABLE IF NOT EXISTS forum_listing_versions(provider TEXT NOT NULL,thread_id TEXT NOT NULL,listing_generation INTEGER NOT NULL,last_activity_at TEXT NOT NULL,source_token INTEGER NOT NULL,pending_since INTEGER NOT NULL,PRIMARY KEY(provider,thread_id))")
  c.execute("CREATE INDEX IF NOT EXISTS forum_listing_versions_pending ON forum_listing_versions(pending_since)")
  c.execute("CREATE INDEX IF NOT EXISTS forum_listing_pending_thread ON forum_listing_versions(thread_id) WHERE pending_since>0")
  c.execute("CREATE INDEX IF NOT EXISTS forum_done_reply_date ON forum_details(reply_date DESC,thread_id) WHERE phase='done' AND provider='forum_thread'")
  c.execute("CREATE TABLE IF NOT EXISTS forum_detail_history(provider TEXT NOT NULL,thread_id TEXT NOT NULL,source_token INTEGER NOT NULL,recorded INTEGER NOT NULL,observed INTEGER NOT NULL,phase TEXT,original_id TEXT,post_id TEXT,status TEXT,reply_date TEXT,reply_url TEXT,reply_label TEXT,primary_shape TEXT,primary_date TEXT,primary_topics TEXT,PRIMARY KEY(provider,thread_id,source_token))")
  c.execute("CREATE INDEX IF NOT EXISTS forum_detail_history_recorded ON forum_detail_history(recorded)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_primary_hash(provider TEXT NOT NULL,thread_id TEXT NOT NULL,source_token INTEGER NOT NULL,generation INTEGER NOT NULL,text_hash TEXT NOT NULL,html_hash TEXT NOT NULL,observed INTEGER NOT NULL,PRIMARY KEY(provider,thread_id))")
  # One bounded snapshot per detail task, no raw post body or extra post IDs.
  c.execute("CREATE TABLE IF NOT EXISTS forum_detail_observation(thread_id TEXT PRIMARY KEY,provider TEXT NOT NULL,revision INTEGER NOT NULL,page_size INTEGER,page_order TEXT NOT NULL DEFAULT 'unknown',other_candidates INTEGER NOT NULL DEFAULT 0,status_crosscheck TEXT NOT NULL DEFAULT 'unknown',body_comparison TEXT NOT NULL DEFAULT 'unknown',checked INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_reply_review_attempt(thread_id TEXT NOT NULL,provider TEXT NOT NULL,revision INTEGER NOT NULL,started INTEGER NOT NULL,PRIMARY KEY(thread_id,provider,revision))")
  c.execute("CREATE TABLE IF NOT EXISTS forum_original_review_attempt(thread_id TEXT NOT NULL,provider TEXT NOT NULL,revision INTEGER NOT NULL,started INTEGER NOT NULL,PRIMARY KEY(thread_id,provider,revision))")
  c.execute("CREATE TABLE IF NOT EXISTS forum_reply_alternates(thread_id TEXT NOT NULL,provider TEXT NOT NULL,revision INTEGER NOT NULL,post_id TEXT NOT NULL,rank INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'pending',checked INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(thread_id,provider,revision,post_id))")
  c.execute("CREATE INDEX IF NOT EXISTS forum_reply_alternates_due ON forum_reply_alternates(thread_id,provider,revision,state,rank)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_primary_observation(thread_id TEXT PRIMARY KEY,provider TEXT NOT NULL,revision INTEGER NOT NULL,original_id TEXT NOT NULL,source_date TEXT NOT NULL,body_shape TEXT NOT NULL,topics TEXT NOT NULL,post_count_hint INTEGER,last_post_hint TEXT,last_page_check TEXT NOT NULL DEFAULT 'pending',checked INTEGER NOT NULL)")

  c.execute("CREATE TABLE IF NOT EXISTS official_help_ingest_state(source_id TEXT PRIMARY KEY,last_full INTEGER NOT NULL,body_count INTEGER NOT NULL,entry_count INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS official_help_evidence(article_id TEXT NOT NULL,revision INTEGER NOT NULL,source_id TEXT NOT NULL,body_hash TEXT NOT NULL,shape TEXT NOT NULL,title_date TEXT NOT NULL,effective_date TEXT NOT NULL,updated_label TEXT NOT NULL,claims TEXT NOT NULL,observed INTEGER NOT NULL,PRIMARY KEY(article_id,revision))")
  c.execute("CREATE TABLE IF NOT EXISTS auction_result_evidence(post_id TEXT NOT NULL,revision INTEGER NOT NULL,thread_id TEXT NOT NULL,representation TEXT NOT NULL,source_token TEXT NOT NULL,observed INTEGER NOT NULL,PRIMARY KEY(post_id,revision))")
  c.execute("CREATE TABLE IF NOT EXISTS auction_checks(post_id TEXT PRIMARY KEY,thread_id TEXT NOT NULL,source_id TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL,due INTEGER NOT NULL,updated INTEGER NOT NULL,failures INTEGER DEFAULT 0,winner TEXT DEFAULT '',amount TEXT DEFAULT '',currency TEXT DEFAULT '',closed INTEGER,post_date TEXT DEFAULT '')")
  c.execute('CREATE INDEX IF NOT EXISTS auction_checks_due ON auction_checks(state,due)')
  c.execute('CREATE TABLE IF NOT EXISTS youtube_calls(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL)')
  c.execute('CREATE INDEX IF NOT EXISTS youtube_calls_ts ON youtube_calls(ts)')
  c.execute('CREATE TABLE IF NOT EXISTS youtube_budget(id INTEGER PRIMARY KEY CHECK(id=1),cooldown INTEGER DEFAULT 0)')
  c.execute('INSERT OR IGNORE INTO youtube_budget(id) VALUES(1)')
  c.execute('CREATE TABLE IF NOT EXISTS vk_calls(seq INTEGER PRIMARY KEY,ts INTEGER NOT NULL)')
  c.execute('CREATE TABLE IF NOT EXISTS vk_budget(id INTEGER PRIMARY KEY CHECK(id=1),cooldown INTEGER DEFAULT 0)')
  c.execute('INSERT OR IGNORE INTO vk_budget(id) VALUES(1)')
  c.execute('CREATE TABLE IF NOT EXISTS vk_verified(source_id TEXT PRIMARY KEY,group_id INTEGER NOT NULL,checked INTEGER NOT NULL)')
external_init()
def editorial_init():
 with db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS editorial_members(provider TEXT,remote_id TEXT,event_id TEXT NOT NULL,PRIMARY KEY(provider,remote_id))")
  c.execute("CREATE INDEX IF NOT EXISTS editorial_members_event ON editorial_members(event_id)")
  c.execute("CREATE TABLE IF NOT EXISTS editorial_dirty(event_id TEXT PRIMARY KEY,due INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_documents(doc_id TEXT PRIMARY KEY,peer INTEGER NOT NULL,message_id INTEGER NOT NULL,url TEXT NOT NULL,published INTEGER NOT NULL,token TEXT NOT NULL,state TEXT NOT NULL,updated INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_revisions(doc_id TEXT NOT NULL,token TEXT NOT NULL,source_revision INTEGER,body_sha256 TEXT NOT NULL,extractor TEXT NOT NULL,observed INTEGER NOT NULL,PRIMARY KEY(doc_id,token))")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_claims(doc_id TEXT NOT NULL,token TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,qualifier TEXT NOT NULL,start_offset INTEGER NOT NULL,end_offset INTEGER NOT NULL,locator_sha256 TEXT NOT NULL,PRIMARY KEY(doc_id,token,kind,start_offset,end_offset,value))")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_story_candidates(story_id TEXT PRIMARY KEY,peer INTEGER NOT NULL,name_key TEXT NOT NULL,name TEXT NOT NULL,fingerprint TEXT NOT NULL,state TEXT NOT NULL,last_publication INTEGER NOT NULL,updated INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_story_members(story_id TEXT NOT NULL,doc_id TEXT NOT NULL,token TEXT NOT NULL,PRIMARY KEY(story_id,doc_id))")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_story_journal(id INTEGER PRIMARY KEY AUTOINCREMENT,story_id TEXT NOT NULL,action TEXT NOT NULL,fingerprint TEXT NOT NULL,observed INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_story_history(story_id TEXT NOT NULL,fingerprint TEXT NOT NULL,doc_id TEXT NOT NULL,token TEXT NOT NULL,source_state TEXT NOT NULL,PRIMARY KEY(story_id,fingerprint,doc_id))")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_story_review(story_id TEXT NOT NULL,review_token TEXT NOT NULL,state TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(story_id,review_token))")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_story_member_review(story_id TEXT NOT NULL,doc_id TEXT NOT NULL,token TEXT NOT NULL,state TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(story_id,doc_id,token))")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_story_review_log(id INTEGER PRIMARY KEY AUTOINCREMENT,story_id TEXT NOT NULL,review_token TEXT NOT NULL,action TEXT NOT NULL,doc_id TEXT NOT NULL,observed INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_forum_observations(id INTEGER PRIMARY KEY AUTOINCREMENT,provider TEXT NOT NULL,thread_id TEXT NOT NULL,post_id TEXT NOT NULL,source_revision INTEGER NOT NULL,role TEXT NOT NULL,token TEXT NOT NULL UNIQUE,shape TEXT NOT NULL,text_hash TEXT NOT NULL,visible_hash TEXT NOT NULL,source_date TEXT NOT NULL,observed INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_forum_pair_conflicts(token TEXT PRIMARY KEY,kind TEXT NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_case_reply_observation(token TEXT PRIMARY KEY,authority_shape TEXT NOT NULL,body_family TEXT NOT NULL,crosscheck TEXT NOT NULL,comparison TEXT NOT NULL,observed INTEGER NOT NULL)")
  c.execute("CREATE INDEX IF NOT EXISTS knowledge_forum_thread ON knowledge_forum_observations(thread_id,source_revision)")
  c.execute("CREATE TABLE IF NOT EXISTS knowledge_forum_facts(token TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,text_start INTEGER NOT NULL,text_end INTEGER NOT NULL,text_sha256 TEXT NOT NULL,visible_start INTEGER NOT NULL,visible_end INTEGER NOT NULL,visible_sha256 TEXT NOT NULL,PRIMARY KEY(token,kind,value))")
  c.execute("CREATE TABLE IF NOT EXISTS editorial_events(event_id TEXT PRIMARY KEY,kind TEXT NOT NULL,title TEXT NOT NULL,scope TEXT NOT NULL,verification TEXT NOT NULL,revision INTEGER NOT NULL,first_seen INTEGER NOT NULL,updated INTEGER NOT NULL,fingerprint TEXT NOT NULL,evidence TEXT NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS editorial_history(event_id TEXT,revision INTEGER,verification TEXT NOT NULL,evidence TEXT NOT NULL,observed INTEGER NOT NULL,PRIMARY KEY(event_id,revision))")
  c.execute("CREATE TABLE IF NOT EXISTS editorial_review(event_id TEXT PRIMARY KEY,revision INTEGER NOT NULL,state TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',updated INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS editorial_checklist(event_id TEXT NOT NULL,revision INTEGER NOT NULL,check_id TEXT NOT NULL,state TEXT NOT NULL,updated INTEGER NOT NULL,PRIMARY KEY(event_id,revision,check_id))")
  c.execute("CREATE TABLE IF NOT EXISTS editorial_relations(id INTEGER PRIMARY KEY AUTOINCREMENT,source_id TEXT NOT NULL,target_id TEXT NOT NULL,source_revision INTEGER NOT NULL,target_revision INTEGER NOT NULL,relation TEXT NOT NULL,updated INTEGER NOT NULL,UNIQUE(source_id,target_id,relation))")
  c.execute("CREATE INDEX IF NOT EXISTS editorial_relations_target ON editorial_relations(target_id)")
  c.execute("""CREATE TABLE IF NOT EXISTS editorial_manual_auction(event_id TEXT NOT NULL,post_id TEXT NOT NULL,event_revision INTEGER NOT NULL,
   outcome TEXT NOT NULL,public_game_alias TEXT NOT NULL,amount TEXT NOT NULL,currency TEXT NOT NULL,observed_date TEXT NOT NULL,
   authority_checked INTEGER NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(event_id,post_id))""")
  c.execute("""CREATE TABLE IF NOT EXISTS editorial_manual_complaint(event_id TEXT NOT NULL,post_id TEXT NOT NULL,event_revision INTEGER NOT NULL,
   outcome TEXT NOT NULL,observed_date TEXT NOT NULL,authority_checked INTEGER NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(event_id,post_id))""")
  c.execute("""CREATE TABLE IF NOT EXISTS editorial_tg_pointers(event_id TEXT NOT NULL,peer INTEGER NOT NULL,message_id INTEGER NOT NULL,
   event_revision INTEGER NOT NULL,message_revision INTEGER NOT NULL,handle TEXT NOT NULL,created INTEGER NOT NULL,
   PRIMARY KEY(event_id,peer,message_id))""")
  # One migration pass for previously checked events. No raw content or review note migration.
  c.execute("CREATE TABLE IF NOT EXISTS forum_scope_checks(thread_id TEXT PRIMARY KEY,state TEXT NOT NULL,node_id INTEGER,server TEXT NOT NULL DEFAULT '',checked INTEGER NOT NULL,next_due INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS forum_scope_policy(id INTEGER PRIMARY KEY CHECK(id=1),cooldown INTEGER NOT NULL DEFAULT 0)")
  c.execute("INSERT OR IGNORE INTO forum_scope_policy VALUES(1,0)")
  c.execute("CREATE TABLE IF NOT EXISTS editorial_migrations(name TEXT PRIMARY KEY)")
  if not c.execute("SELECT 1 FROM editorial_migrations WHERE name='evidence_v2'").fetchone():
   c.execute("""INSERT OR IGNORE INTO editorial_dirty(event_id,due)
    SELECT DISTINCT m.event_id,? FROM editorial_members m
    WHERE EXISTS(SELECT 1 FROM forum_details d WHERE d.provider=m.provider AND d.thread_id=m.remote_id)
    OR EXISTS(SELECT 1 FROM auction_checks a WHERE m.provider='forum_result' AND a.post_id=m.remote_id)""",(int(time.time()),))
   c.execute("INSERT OR IGNORE INTO editorial_migrations VALUES('evidence_v2')")
  if not c.execute("SELECT 1 FROM editorial_migrations WHERE name='scope_v3'").fetchone():
   c.execute("INSERT OR IGNORE INTO editorial_dirty(event_id,due) SELECT DISTINCT event_id,? FROM editorial_members WHERE provider LIKE 'forum_%'",(int(time.time()),))
   c.execute("INSERT OR IGNORE INTO editorial_migrations VALUES('scope_v3')")
def editorial_identity(provider,remote,url):
 if provider in ('forum_thread','forum_candidate','forum_result'):
  m=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/(?:post-[1-9][0-9]{0,19})?',url)
  return 'forum:'+m[1] if m else None
 if provider=='official_help' and re.fullmatch(r'[0-9]{6,20}',remote) and re.fullmatch(r'https://chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/'+re.escape(remote)+r'-[A-Za-z0-9_-]+',url):return 'official:'+remote
 if provider=='arzhub_changes' and re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',remote) and url=='https://arzhub.top/items/changes/'+remote:return 'arzhub:'+remote
 return None
EDITORIAL_PROVIDERS=frozenset(('forum_thread','forum_result','forum_candidate','official_help','arzhub_changes'))
def editorial_touch(c,provider,remote,url,now,evidence_changed=True):
 if provider not in EDITORIAL_PROVIDERS:return 'ignored'
 eid=editorial_identity(provider,remote,url)
 old=c.execute('SELECT m.event_id,e.event_id IS NOT NULL FROM editorial_members m LEFT JOIN editorial_events e ON e.event_id=m.event_id WHERE m.provider=? AND m.remote_id=?',(provider,remote)).fetchone()
 if not eid:
  if old and old[0]!='excluded':
   c.execute('INSERT OR IGNORE INTO editorial_dirty VALUES(?,?)',(old[0],now))
   c.execute("UPDATE editorial_members SET event_id='excluded' WHERE provider=? AND remote_id=?",(provider,remote))
   return 'invalidated'
  return 'ignored'
 # No-op: membership and exact evidence/ref state unchanged, existing event
 # already reconciled. A missing event/membership must still be repaired.
 if old and old[0]==eid and old[1] and not evidence_changed:return 'unchanged'
 if old and old[0]!=eid and old[0]!='excluded':c.execute('INSERT OR IGNORE INTO editorial_dirty VALUES(?,?)',(old[0],now))
 if not old or old[0]!=eid:
  c.execute('INSERT INTO editorial_members VALUES(?,?,?) ON CONFLICT(provider,remote_id) DO UPDATE SET event_id=excluded.event_id',(provider,remote,eid))
 c.execute('INSERT OR IGNORE INTO editorial_dirty VALUES(?,?)',(eid,now))
 return 'queued'
def editorial_mark_post(c,provider,remote,now):
 row=c.execute('SELECT event_id FROM editorial_members WHERE provider=? AND remote_id=?',(provider,remote)).fetchone()
 if row:c.execute('INSERT OR IGNORE INTO editorial_dirty VALUES(?,?)',(row[0],now))
def editorial_seed(c,now):
 # Small incremental migration; exclude video metadata and disallowed/unknown sources.
 for provider,remote,url in c.execute("""SELECT e.provider,e.remote_id,e.url FROM external_entries e
  WHERE e.provider IN ('forum_thread','forum_result','forum_candidate','official_help','arzhub_changes')
  AND NOT EXISTS(SELECT 1 FROM editorial_members m WHERE m.provider=e.provider AND m.remote_id=e.remote_id)
  ORDER BY e.last_seen DESC LIMIT 200""").fetchall():
  if editorial_identity(provider,remote,url):editorial_touch(c,provider,remote,url,now)
  else:c.execute('INSERT OR IGNORE INTO editorial_members VALUES(?,?,?)',(provider,remote,'excluded'))
def external_forum_ref_servers(c,provider,remote):
 # The filter's server is provenance, not proof of actual server identity.
 refs=c.execute('SELECT source_id FROM external_refs WHERE provider=? AND remote_id=? ORDER BY source_id',(provider,remote)).fetchall()
 found={};direct=set()
 for sid, in refs:
  spec=EXT_FORUM_CONFIG.get(sid)
  if not spec:continue
  found.setdefault(spec['server'],set()).add(spec['kind'])
  if spec['kind'] in ('complaint','auction'):direct.add(spec['server'])
 return found,direct

def external_forum_canonical_flags(c,provider,remote,flags):
 found,_=external_forum_ref_servers(c,provider,remote)
 if not found or ' · ' not in flags:return flags
 rest=flags.split(' · ',1)[1]
 if len(found)>1:return 'Несколько серверов · '+rest
 return next(iter(found))+' · '+rest

def editorial_reconcile(now):
 if not capacity():return 0
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  editorial_seed(c,now)
  knowledge_official_sync(c,now)
  knowledge_story_sync(c,now)
  jobids=[x[0] for x in c.execute('SELECT event_id FROM editorial_dirty ORDER BY due,event_id LIMIT 30').fetchall()]
  for eid in jobids:
   rows=c.execute("""SELECT e.provider,e.remote_id,e.title,e.url,e.revision,e.flags,e.first_seen,
    coalesce(a.state,''),coalesce(d.phase,''),coalesce(d.reply_url,''),coalesce(d.status,''),coalesce(d.reply_label,''),coalesce(d.reply_date,''),coalesce(a.post_date,''),a.closed, CASE WHEN a.winner<>'' THEN 1 ELSE 0 END+CASE WHEN a.amount<>'' THEN 1 ELSE 0 END+CASE WHEN a.currency<>'' THEN 1 ELSE 0 END
    FROM editorial_members m JOIN external_entries e ON e.provider=m.provider AND e.remote_id=m.remote_id
    LEFT JOIN auction_checks a ON e.provider='forum_result' AND a.post_id=e.remote_id AND a.revision=e.revision
    LEFT JOIN forum_details d ON d.provider=e.provider AND d.thread_id=e.remote_id AND d.revision=e.revision
    WHERE m.event_id=? ORDER BY e.provider,e.remote_id""",(eid,)).fetchall()
   if not rows:
    old=c.execute('SELECT revision,verification FROM editorial_events WHERE event_id=?',(eid,)).fetchone()
    if old and old[1]!='unavailable':
     rev=old[0]+1
     c.execute("UPDATE editorial_events SET verification='unavailable',revision=?,updated=?,fingerprint='',evidence='[]' WHERE event_id=?",(rev,now,eid))
     c.execute('INSERT OR IGNORE INTO editorial_history VALUES(?,?,?,?,?)',(eid,rev,'unavailable','[]',now))
    c.execute('DELETE FROM editorial_dirty WHERE event_id=?',(eid,));continue
   evidence=[];scopes=set();auction=False;complaint=False;conflict=False;agreement=False;detail=False
   for provider,remote,title,url,rev,flags,seen,check,phase,reply,status,reply_label,reply_date,post_date,closed,fields in rows:
    # Preserve only references and verification markers, never raw bodies or identifiers from real-life profiles.
    sources,direct=external_forum_ref_servers(c,provider,remote) if provider.startswith('forum_') else ({},set())
    source=flags.split(' · ',1)[0] if provider.startswith('forum_') else ''
    if sources:scopes.update(sources)
    elif source and source in {x['server'] for x in EXT_FORUM_CONFIG.values()}:scopes.add(source)
    is_auction=provider in ('forum_result','forum_candidate') or 'Аукционная тема' in flags
    auction|=is_auction;complaint|=provider=='forum_thread' and 'Жалоба: заявление' in flags;conflict|=check=='conflict';agreement|=check=='agreement';detail|=phase=='done' and bool(reply)
    item=dict(provider=provider,id=remote,revision=rev,url=url,check=check or None,phase=phase or None,reply_url=reply or None,status=status or None)
    if sources:item['source_scopes']={k:sorted(v) for k,v in sorted(sources.items())}
    if phase=='done':
     item.update(reply_label=reply_label or 'Ответ не классифицирован',reply_date=reply_date or None)
    if provider in ('forum_thread','forum_candidate'):
     body_observation=c.execute('SELECT generation FROM forum_primary_hash WHERE provider=? AND thread_id=? AND source_token=?',(provider,remote,rev)).fetchone()
     if body_observation:item['primary_body_generation']=body_observation[0]
    if check in ('agreement','partial','conflict','body_missing'):
     item.update(direct_fields=fields,direct_closed=None if closed is None else bool(closed),direct_date=post_date or None)
    evidence.append(item)
   kind='complaint' if complaint else 'auction' if auction else 'complaint' if eid.startswith('forum:') else 'official_update' if eid.startswith('official:') else 'secondary_change'
   scope=', '.join(sorted(scopes))
   if len(scopes)>1 or (auction and complaint):conflict=True
   if len(scopes)<=1:
    for item in evidence:item.pop('source_scopes',None)
   elif eid.startswith('forum:'):
    scoped=c.execute('SELECT state,node_id,server,checked FROM forum_scope_checks WHERE thread_id=?',(eid.split(':',1)[1],)).fetchone()
    if scoped and evidence:
     evidence[0]['category_lookup']={'state':scoped[0],'node_id':scoped[1],'server':scoped[2] or None,'checked':scoped[3]}
   verification='conflict' if conflict else 'same_post_agreement' if agreement else 'needs_review' if kind in ('auction','complaint') else 'official_reference' if kind=='official_update' else 'secondary_reference'
   if kind=='complaint' and detail and not conflict:verification='reply_available'
   # Prefer title from actual thread metadata, not abbreviated search snippet.
   title=next((x[2] for x in rows if x[0]=='forum_thread'),rows[0][2])[:250]
   serialized=json.dumps(evidence,ensure_ascii=False,sort_keys=True,separators=(',',':'))
   fingerprint=hashlib.sha256(json.dumps([kind,title,scope,verification,serialized],ensure_ascii=False).encode()).hexdigest()
   old=c.execute('SELECT revision,fingerprint FROM editorial_events WHERE event_id=?',(eid,)).fetchone()
   if old and old[1]==fingerprint:
    c.execute('DELETE FROM editorial_dirty WHERE event_id=?',(eid,));continue
   rev=old[0]+1 if old else 1
   c.execute("""INSERT INTO editorial_events VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET
    kind=excluded.kind,title=excluded.title,scope=excluded.scope,verification=excluded.verification,revision=excluded.revision,updated=excluded.updated,fingerprint=excluded.fingerprint,evidence=excluded.evidence""",
    (eid,kind,title,scope,verification,rev,min(x[6] for x in rows),now,fingerprint,serialized))
   c.execute('INSERT OR IGNORE INTO editorial_history VALUES(?,?,?,?,?)',(eid,rev,verification,serialized,now))
   c.execute('DELETE FROM editorial_dirty WHERE event_id=?',(eid,))
  # Retain short evidence revision history; original source records have independent lifecycles.
  c.execute("DELETE FROM editorial_history WHERE observed<? AND NOT EXISTS(SELECT 1 FROM editorial_events e WHERE e.event_id=editorial_history.event_id AND e.revision=editorial_history.revision)",(now-30*86400,))
  c.execute('DELETE FROM forum_detail_history WHERE recorded<?',(now-30*86400,))
  c.execute('DELETE FROM official_help_evidence WHERE observed<?',(now-90*86400,))
  c.execute('DELETE FROM auction_result_evidence WHERE observed<?',(now-30*86400,))
  c.execute('DELETE FROM forum_case_reply_observation WHERE observed<?',(now-30*86400,))
  c.execute('DELETE FROM knowledge_forum_pair_conflicts WHERE token IN (SELECT token FROM knowledge_forum_observations WHERE observed<?)',(now-30*86400,))
  c.execute('DELETE FROM knowledge_forum_facts WHERE token IN (SELECT token FROM knowledge_forum_observations WHERE observed<?)',(now-30*86400,))
  c.execute('DELETE FROM knowledge_forum_observations WHERE observed<?',(now-30*86400,))
  c.execute("DELETE FROM editorial_checklist WHERE updated<? AND NOT EXISTS(SELECT 1 FROM editorial_events e WHERE e.event_id=editorial_checklist.event_id AND e.revision=editorial_checklist.revision)",(now-30*86400,))
 return len(jobids)
def editorial_source_stamp(value,now):
 if not isinstance(value,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})?)?',value):return 0
 try:
  d=datetime.datetime.fromisoformat(value.replace('Z','+00:00'))
  if d.tzinfo is None:d=d.replace(tzinfo=datetime.timezone.utc)
  ts=int(d.timestamp())
  return ts if 0<ts<=now+3600 else 0
 except (ValueError,OverflowError,OSError):return 0
def editorial_priority(kind,verification,source_ts,baseline,now):
 # Triage, not truth/virality: score based only on event metadata; no person tracking.
 age=max(0,now-source_ts) if source_ts else None
 fresh=40 if age is not None and age<=86400 else 25 if age is not None and age<=3*86400 else 12 if age is not None and age<=7*86400 else 0
 type_bonus={'official_update':18,'auction':16,'secondary_change':7,'complaint':3}.get(kind,0)
 evidence_bonus={'official_reference':15,'same_post_agreement':15,'reply_available':8,'secondary_reference':4,'needs_review':0,'conflict':-25,'unavailable':-100}.get(verification,0)
 new_bonus=5 if baseline==0 and age is not None and age<=7*86400 else 0
 score=max(0,fresh+type_bonus+evidence_bonus+new_bonus)
 if age is None:score=min(score,35)
 elif age>7*86400:score=min(score,20)
 if verification in ('conflict','unavailable'):score=min(score,20)
 return min(score,100)
# Evidence date is not collection date or event occurrence. For a forum reply
# or auction post require explicit timezone and a real timestamp.
def editorial_basis_stamp(value,kind,now):
 if kind not in ('official','complaint','auction'):return 0
 if not isinstance(value,str):return 0
 exact=bool(re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})',value))
 if not exact and not (kind=='official' and re.fullmatch(r'\d{4}-\d{2}-\d{2}',value)):return 0
 ts=editorial_source_stamp(value,now)
 return ts if 0<ts<=now else 0
def editorial_official_title_stamp(title,now):
 # Explicit official heading date describes the named patch/update, not
 # publication time. Never use ID digits, collection time, body, or a range.
 if not isinstance(title,str) or len(title)>250:return 0
 clean=re.sub(r'^\W+','',title).casefold()
 m=re.match(r'(?:обновление|исправления и улучшения)\s+от\s+(\d{2}\.\d{2}\.\d{4})(?![\d.])(?:\b|$)',clean)
 if not m or len(re.findall(r'(?<!\d)\d{2}\.\d{2}\.\d{4}(?!\d)',clean))!=1:return 0
 try:
  date=datetime.datetime.strptime(m[1],'%d.%m.%Y').replace(tzinfo=datetime.timezone.utc)
  stamp=int(date.timestamp())
  return stamp if date.year>=2013 and 0<stamp<=now else 0
 except (ValueError,OverflowError,OSError):return 0

def editorial_basis_register(c,now):
 c.create_function('editorial_stamp',1,lambda v:editorial_source_stamp(v,now),deterministic=True)
 c.create_function('editorial_basis_stamp',2,lambda v,k:editorial_basis_stamp(v,k,now),deterministic=True)
 c.create_function('editorial_official_title_stamp',1,lambda v:editorial_official_title_stamp(v,now),deterministic=True)
 c.create_function('editorial_basis_cutoff',0,lambda:now-7*86400,deterministic=True)
 known={x['server'] for x in EXT_FORUM_CONFIG.values()};c.create_function('editorial_known_scope',1,lambda v:int(v in known),deterministic=True)
 c.create_function('editorial_basis_identity',3,lambda p,r,u:editorial_identity(p,r,u) if all(isinstance(v,str) for v in (p,r,u)) else None,deterministic=True)

EDITORIAL_ACTIVE_SOURCE="EXISTS(SELECT 1 FROM external_refs z JOIN external_sources zs ON zs.id=z.source_id AND zs.enabled=1 WHERE z.provider=x.provider AND z.remote_id=x.remote_id)"
EDITORIAL_SOURCE_CTE="""WITH sources AS (SELECT m.event_id, max(max(
 editorial_stamp(x.published_label),
 CASE WHEN d.phase='done' AND d.post_id<>'' AND d.post_id<>d.original_id
  AND d.reply_url='https://forum.arizona-rp.com/threads/'||d.thread_id||'/post-'||d.post_id
  THEN editorial_stamp(d.reply_date) ELSE 0 END,
 CASE WHEN a.state IN ('agreement','partial') AND m.event_id='forum:'||a.thread_id
  AND x.url='https://forum.arizona-rp.com/threads/'||a.thread_id||'/post-'||a.post_id
  THEN editorial_stamp(a.post_date) ELSE 0 END
 )) AS source_ts,min(x.baseline) AS baseline,
 max(CASE WHEN x.provider='official_help' AND editorial_basis_identity(x.provider,x.remote_id,x.url)=m.event_id
 AND """+EDITORIAL_ACTIVE_SOURCE+""" THEN editorial_basis_stamp(x.published_label,'official') ELSE 0 END) AS official_basis,
 max(CASE WHEN x.provider='official_help' AND editorial_basis_identity(x.provider,x.remote_id,x.url)=m.event_id
 AND """+EDITORIAL_ACTIVE_SOURCE+""" THEN editorial_official_title_stamp(x.title) ELSE 0 END) AS official_title_ts,
 max(CASE WHEN d.phase='done' AND d.post_id<>'' AND d.post_id<>d.original_id
 AND d.reply_url='https://forum.arizona-rp.com/threads/'||d.thread_id||'/post-'||d.post_id
 AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %') AND d.reply_label IN (
 'В тексте: жалоба принята · требует проверки полномочий автора',
 'В тексте: жалоба отклонена · требует проверки полномочий автора',
 'В тексте: отказано · требует проверки полномочий автора',
 'В тексте: одобрено · требует проверки полномочий автора')
 AND editorial_basis_identity(x.provider,x.remote_id,x.url)=m.event_id
 AND """+EDITORIAL_ACTIVE_SOURCE+""" THEN editorial_basis_stamp(d.reply_date,'complaint') ELSE 0 END) AS complaint_basis,
 max(CASE WHEN a.state='agreement' AND a.closed=1 AND a.winner<>'' AND a.amount<>'' AND a.currency<>''
 AND m.event_id='forum:'||a.thread_id AND x.url='https://forum.arizona-rp.com/threads/'||a.thread_id||'/post-'||a.post_id
 AND """+EDITORIAL_ACTIVE_SOURCE+""" THEN editorial_basis_stamp(a.post_date,'auction') ELSE 0 END) AS auction_basis
 FROM editorial_members m JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
 LEFT JOIN forum_details d ON d.provider=x.provider AND d.thread_id=x.remote_id AND d.revision=x.revision
 LEFT JOIN auction_checks a ON x.provider='forum_result' AND a.post_id=x.remote_id AND a.revision=x.revision
 GROUP BY m.event_id)"""
EDITORIAL_REVIEW_STATE="CASE WHEN e.revision=r.revision THEN r.state ELSE 'new' END"

# Exact citation triage, never an assertion of truth. Start from the small
# citation index; do not scan descriptions, fetch videos, or match by names.
EDITORIAL_YT_MATCH_CTE="""WITH observations AS (
 SELECT f.video_id,f.thread_id,f.post_id,v.title,v.url,v.published_label,f.checked, CASE
 WHEN v.last_seen<editorial_now()-"""+str(EXT_YT_TTL)+""" THEN 'video_stale'
 WHEN d.state IS NULL OR d.state<>'ok' THEN 'description_changed'
 WHEN editorial_video_pointer(v.remote_id,v.url,v.title)<>1 THEN 'video_out_of_scope'
 WHEN editorial_citation_pointer(f.thread_id,f.post_id)<>1 THEN 'citation_invalid'
 WHEN coalesce(r.state,'new')='discarded' THEN 'video_discarded'
 WHEN NOT EXISTS(SELECT 1 FROM yt.external_refs x JOIN main.external_sources a ON a.id=x.source_id
   WHERE x.provider='youtube' AND x.remote_id=f.video_id AND a.enabled=1) THEN 'source_disabled'
 ELSE 'eligible' END AS gate
 FROM yt.youtube_forum_citations f
 JOIN yt.external_entries v ON v.provider='youtube' AND v.remote_id=f.video_id AND v.revision=f.revision
 LEFT JOIN yt.youtube_description_check d ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
 LEFT JOIN yt.video_review r ON r.provider='youtube' AND r.remote_id=f.video_id AND r.revision=f.revision
 WHERE f.checked BETWEEN editorial_now()-"""+str(EXT_YT_TTL)+""" AND editorial_now()
 ), eligible_refs AS (
 SELECT DISTINCT thread_id,post_id FROM observations WHERE gate='eligible'
 ), targets AS (
 SELECT f.thread_id AS ref_thread,f.post_id AS ref_post,'forum:'||f.thread_id AS event_id,'' AS post_id FROM eligible_refs f WHERE f.thread_id<>''
 UNION
 SELECT f.thread_id,f.post_id,m.event_id,f.post_id FROM eligible_refs f JOIN editorial_members m
 ON m.provider='forum_result' AND m.remote_id=f.post_id
 WHERE f.thread_id='' AND f.post_id<>''
 UNION
 SELECT f.thread_id,f.post_id,m.event_id,f.post_id FROM eligible_refs f JOIN forum_details d ON d.post_id=f.post_id
 JOIN editorial_members m ON m.provider=d.provider AND m.remote_id=d.thread_id
 JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id AND x.revision=d.revision
 WHERE f.thread_id='' AND f.post_id<>'' AND d.phase='done'
 AND d.reply_url='https://forum.arizona-rp.com/threads/'||d.thread_id||'/post-'||d.post_id
 ), match_references AS (
 SELECT DISTINCT t.ref_thread,t.ref_post,t.event_id FROM targets t JOIN editorial_events e ON e.event_id=t.event_id
 WHERE e.verification NOT IN ('conflict','unavailable')
 AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
 AND NOT EXISTS(
 SELECT 1 FROM json_each(CASE WHEN json_valid(e.evidence) THEN e.evidence ELSE '[]' END) j
 LEFT JOIN external_entries x ON x.provider=json_extract(j.value,'$.provider') AND x.remote_id=json_extract(j.value,'$.id')
 WHERE editorial_event_identity(json_extract(j.value,'$.provider'),json_extract(j.value,'$.id'),json_extract(j.value,'$.url'))=e.event_id
 AND (x.revision IS NULL OR x.revision<>json_extract(j.value,'$.revision'))
 )
 AND EXISTS(
 SELECT 1 FROM json_each(CASE WHEN json_valid(e.evidence) THEN e.evidence ELSE '[]' END) j
 JOIN external_entries x ON x.provider=json_extract(j.value,'$.provider') AND x.remote_id=json_extract(j.value,'$.id')
 AND x.revision=json_extract(j.value,'$.revision') AND x.url=json_extract(j.value,'$.url')
 WHERE editorial_event_identity(x.provider,x.remote_id,x.url)=e.event_id
 AND (t.post_id='' OR x.url='https://forum.arizona-rp.com/threads/'||substr(e.event_id,7)||'/post-'||t.post_id
 OR json_extract(j.value,'$.reply_url')='https://forum.arizona-rp.com/threads/'||substr(e.event_id,7)||'/post-'||t.post_id)
 )
 ), matches AS (
 SELECT DISTINCT event_id FROM match_references
)"""
def editorial_youtube_match_register(c,now):
 c.create_function('editorial_now',0,lambda:now,deterministic=True)
 c.create_function('editorial_event_identity',3,lambda p,r,u:editorial_identity(p,r,u) if all(isinstance(v,str) for v in (p,r,u)) else None,deterministic=True)
 c.create_function('editorial_video_pointer',3,lambda vid,url,title:int(isinstance(vid,str) and bool(re.fullmatch(r'[A-Za-z0-9_-]{11}',vid)) and url=='https://www.youtube.com/watch?v='+vid and isinstance(title,str) and video_game_scope(title)!='other'),deterministic=True)
 c.create_function('editorial_citation_pointer',2,lambda tid,pid:int(all(isinstance(x,str) and (not x or bool(re.fullmatch(r'[1-9][0-9]{0,19}',x))) for x in (tid,pid)) and bool(tid or pid)),deterministic=True)

def editorial_youtube_match_count(c,now):
 # Caller has yt attached. Count events, not citations/independent confirmations.
 editorial_youtube_match_register(c,now)
 return int(c.execute(EDITORIAL_YT_MATCH_CTE+" SELECT count(*) FROM matches m JOIN editorial_events e ON e.event_id=m.event_id LEFT JOIN editorial_review r ON r.event_id=e.event_id WHERE "+EDITORIAL_REVIEW_STATE+"<>'dismissed'").fetchone()[0])


EDITORIAL_YT_DIAGNOSTIC_CTE=EDITORIAL_YT_MATCH_CTE+""", diagnosed AS (
 SELECT o.*,CASE WHEN o.gate<>'eligible' THEN o.gate
 WHEN EXISTS(SELECT 1 FROM match_references mr JOIN editorial_events e ON e.event_id=mr.event_id
 LEFT JOIN editorial_review r ON r.event_id=e.event_id
 WHERE mr.ref_thread=o.thread_id AND mr.ref_post=o.post_id AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed') THEN 'matched'
 WHEN EXISTS(SELECT 1 FROM targets t JOIN editorial_events e ON e.event_id=t.event_id
 WHERE t.ref_thread=o.thread_id AND t.ref_post=o.post_id) THEN 'event_blocked'
 WHEN o.thread_id<>'' THEN 'thread_not_in_ledger'
 ELSE 'post_not_in_ledger' END AS reason FROM observations o
)"""
EDITORIAL_YT_DIAGNOSTIC_REASONS=('matched','thread_not_in_ledger','post_not_in_ledger','event_blocked','video_stale','description_changed','video_out_of_scope','citation_invalid','video_discarded','source_disabled')
EDITORIAL_YT_MANUAL_REASONS=('thread_not_in_ledger','post_not_in_ledger','event_blocked','matched')
def editorial_youtube_diagnostic_counts(c,now):
 # Caller has yt attached. Metadata-only, no per-video API or per-event request.
 editorial_youtube_match_register(c,now)
 return dict(c.execute(EDITORIAL_YT_DIAGNOSTIC_CTE+' SELECT reason,count(*) FROM diagnosed GROUP BY reason'))

# Only confirmed public game-video metadata, exact thread IDs, not arbitrary
# posts or inferred identities. The audit never imports or fetches message bodies.
EDITORIAL_CITATION_MAX_DAY=8
EDITORIAL_CITATION_MIN_INTERVAL=1800
EDITORIAL_CITATION_MAX_AGE=90*86400
EDITORIAL_CITATION_AUDIT_CTE=EDITORIAL_YT_DIAGNOSTIC_CTE+""", eligible_audit AS (
 SELECT thread_id,max(editorial_citation_stamp(published_label)) AS date
 FROM diagnosed WHERE reason='thread_not_in_ledger' AND thread_id<>''
 AND editorial_citation_game(title)=1
 AND editorial_citation_stamp(published_label)>=editorial_now()-"""+str(EDITORIAL_CITATION_MAX_AGE)+"""
 GROUP BY thread_id
)"""
def forum_citation_audit_register(c,now):
 editorial_youtube_match_register(c,now)
 c.create_function('editorial_citation_stamp',1,lambda v:editorial_source_stamp(v,now),deterministic=True)
 c.create_function('editorial_citation_game',1,lambda title:int(video_game_scope(title)=='arizona'),deterministic=True)

def forum_citation_audit_counts(c,now):
 forum_citation_audit_register(c,now)
 total,ready=c.execute(EDITORIAL_CITATION_AUDIT_CTE+" SELECT count(*),coalesce(sum(a.next_due IS NULL OR a.next_due<=editorial_now()),0) FROM eligible_audit e LEFT JOIN forum_citation_audit a ON a.thread_id=e.thread_id").fetchone()
 checks=dict(c.execute(EDITORIAL_CITATION_AUDIT_CTE+" SELECT a.state,count(*) FROM eligible_audit e JOIN forum_citation_audit a ON a.thread_id=e.thread_id GROUP BY a.state"))
 calls=c.execute("SELECT count(*) FROM forum_citation_calls WHERE ts>?",(now-86400,)).fetchone()[0]
 return dict(eligible_threads=int(total),due_threads=int(ready),states=checks,calls_24h=calls,max_24h=EDITORIAL_CITATION_MAX_DAY)

def editorial_youtube_citation_desk(reason='all',page=1,now=None):
 if reason not in ('all',*EDITORIAL_YT_MANUAL_REASONS) or type(page) is not int or not 1<=page<=100000:raise ValueError('bad citation desk filter')
 now=int(time.time()) if now is None else now
 with db() as c:
  external_yt_attach(c);c.execute('BEGIN')
  counts=editorial_youtube_diagnostic_counts(c,now)
  audit_counts=forum_citation_audit_counts(c,now)
  selected=EDITORIAL_YT_MANUAL_REASONS if reason=='all' else (reason,)
  total=sum(counts.get(k,0) for k in selected);page=min(page,max(1,(total+29)//30))
  where='reason IN ('+','.join('?'*len(selected))+')'
  rows=c.execute(EDITORIAL_YT_DIAGNOSTIC_CTE+' SELECT video_id,thread_id,post_id,title,url,published_label,checked,reason FROM diagnosed WHERE '+where+' ORDER BY (reason=\'matched\'),checked DESC,video_id,thread_id,post_id LIMIT 30 OFFSET ?',(*selected,(page-1)*30)).fetchall()
  items=[]
  for vid,tid,pid,title,url,date,checked,status in rows:
   # Only canonical known host paths. Do not fetch or guess post -> thread.
   if not isinstance(vid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid) or url!='https://www.youtube.com/watch?v='+vid:continue
   if tid and not re.fullmatch(r'[1-9][0-9]{0,19}',tid) or pid and not re.fullmatch(r'[1-9][0-9]{0,19}',pid) or not (tid or pid):continue
   root='https://forum.arizona-rp.com/'
   forum=root+'threads/'+tid+'/'+('post-'+pid if pid else '') if tid else root+'posts/'+pid+'/'
   audit=c.execute('SELECT state,node_id,server,kind,checked FROM forum_citation_audit WHERE thread_id=? AND checked>=?',(tid,now-30*86400)).fetchone() if tid else None
   items.append(dict(video_url=url,forum_url=forum,title_as_source_label=title[:250],video_date=date or None,checked=checked,status=status,thread_id=tid or None,post_id=pid or None,category_audit=dict(zip(('state','node_id','server','kind','checked'),audit)) if audit else None))
 return dict(counts=counts,audit=audit_counts,total=total,page=page,filter=reason,items=items,publication_ready=False,independent_confirmation=False,human_review_required=True)

# Concrete evidence ready for human review, never a publish/verification flag.
EDITORIAL_BASIS_TS="CASE WHEN e.kind='official_update' AND e.verification='official_reference' THEN coalesce(m.official_basis,0) WHEN e.kind='complaint' AND e.verification='reply_available' AND editorial_known_scope(e.scope)=1 THEN coalesce(m.complaint_basis,0) WHEN e.kind='auction' AND e.verification='same_post_agreement' AND editorial_known_scope(e.scope)=1 THEN coalesce(m.auction_basis,0) ELSE 0 END"
EDITORIAL_STALE="EXISTS(SELECT 1 FROM json_each(CASE WHEN json_valid(e.evidence) THEN e.evidence ELSE '[]' END) j LEFT JOIN external_entries z ON z.provider=json_extract(j.value,'$.provider') AND z.remote_id=json_extract(j.value,'$.id') WHERE editorial_basis_identity(json_extract(j.value,'$.provider'),json_extract(j.value,'$.id'),json_extract(j.value,'$.url'))=e.event_id AND (z.revision IS NULL OR z.revision<>json_extract(j.value,'$.revision')))"
EDITORIAL_CONCRETE="("+EDITORIAL_BASIS_TS+")>=max(1,editorial_basis_cutoff()) AND "+EDITORIAL_REVIEW_STATE+"<>'dismissed' AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id) AND NOT "+EDITORIAL_STALE
# Shared between health, filters and card-level explanation; first unmet condition.
EDITORIAL_GATE_REASON="""CASE WHEN ("""+EDITORIAL_CONCRETE+""") THEN 'ready'
 WHEN """+EDITORIAL_REVIEW_STATE+"""='dismissed' THEN 'dismissed'
 WHEN e.verification='conflict' THEN 'conflict'
 WHEN e.verification='unavailable' THEN 'unavailable'
 WHEN EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id) THEN 'dirty'
 WHEN e.kind='secondary_change' THEN 'secondary_only'
 WHEN e.verification NOT IN ('official_reference','reply_available','same_post_agreement') THEN 'no_direct_evidence'
 WHEN ("""+EDITORIAL_STALE+""") THEN 'stale_or_other'
 WHEN e.kind IN ('complaint','auction') AND editorial_known_scope(e.scope)=0 THEN 'scope_unconfirmed'
 WHEN e.kind='official_update' AND coalesce(m.official_basis,0)=0 AND coalesce(m.official_title_ts,0)>0 THEN 'official_title_date_only'
 WHEN ("""+EDITORIAL_BASIS_TS+""")=0 THEN 'basis_missing_or_invalid'
 WHEN ("""+EDITORIAL_BASIS_TS+""")<max(1,editorial_basis_cutoff()) THEN 'outside_window'
 ELSE 'stale_or_other' END"""

EDITORIAL_ACTION_REASONS=('basis_missing_or_invalid','scope_unconfirmed','conflict')
EDITORIAL_ACTION='('+EDITORIAL_GATE_REASON+') IN ('+','.join(repr(x) for x in EDITORIAL_ACTION_REASONS)+') AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id) AND NOT '+EDITORIAL_STALE

def editorial_concrete_summary(c,now):
 editorial_basis_register(c,now)
 reason=EDITORIAL_GATE_REASON
 counts={};reasons={}
 for kind,why,n in c.execute(EDITORIAL_SOURCE_CTE+" SELECT e.kind,"+reason+" AS reason,count(*) FROM editorial_events e LEFT JOIN editorial_review r ON r.event_id=e.event_id LEFT JOIN sources m ON m.event_id=e.event_id GROUP BY e.kind,reason"):
  if why=='ready':counts[kind]=n
  reasons[why]=reasons.get(why,0)+n
 return counts,reasons
def editorial_concrete_counts(c,now):return editorial_concrete_summary(c,now)[0]
def editorial_visible_packet_summary(c,now):
 # Bounded actual desk output; not full DB totals or number of news-ready stories.
 desk=editorial_newsdesk_read(c,now)
 from collections import Counter
 return dict(method='visible_desk_sample_v1',primary=dict(Counter(x['reason'] for x in desk['primary'])),research=dict(Counter(x['reason'] for x in desk['research'])),
  visible_by_kind={lane:dict(Counter(x['kind'] for x in desk[lane])) for lane in ('primary','research')},current_visible=len(desk['primary'])+len(desk['research']),candidate_counts=desk['candidate_counts'],video_leads={k:desk['video_leads'][k] for k in ('candidates','groups','scanned','truncated')},video_leads_with_pointers=sum(bool(x['pointers']) for x in desk['video_leads']['items']),official_history_visible=len(desk.get('official_history',[])),publication_ready=False)

def official_help_poll_summary(c,now):
 # Fixed source IDs and bounded classifications; no exception text or URLs.
 result={}
 for sid,enabled,status,success,due,failures,last_full,bodies,entries in c.execute("""SELECT s.id,s.enabled,s.status,s.last_success,s.next_due,s.failures,
 coalesce(h.last_full,0),coalesce(h.body_count,0),coalesce(h.entry_count,0)
 FROM external_sources s LEFT JOIN official_help_ingest_state h ON h.source_id=s.id
 WHERE s.id IN ('official.updates','official.patchnotes') ORDER BY s.id"""):
  raw=status or ''
  if raw in ('OK','304 unchanged','pending','paused','robots_denied','robots_unavailable','endpoint_not_approved'):band=raw
  elif re.fullmatch(r'HTTP [1-5][0-9]{2}',raw):band=raw
  elif raw.startswith('ValueError:response_too_large'):band='response_limit'
  elif raw.startswith('ValueError:unexpected_listing'):band='unexpected_listing'
  elif raw in ('TimeoutError','URLError','HTTPError','UnicodeDecodeError'):band=raw
  else:band='other_error'
  result[sid]=dict(enabled=bool(enabled),status=band,failures=int(failures),due_in_seconds=max(0,due-now) if enabled else None,
   overdue_seconds=max(0,now-due) if enabled and due else None,last_success_age=max(0,now-success) if success else None,
   full_body_age=max(0,now-last_full) if last_full else None,body_count=bodies,entry_count=entries)
 return result

def editorial_diagnostics(c,now):
 # T1 Opus audit. All outputs use fixed vocabulary and aggregate integers.
 # This function performs SELECTs only; never emits IDs, text, URLs or actors.
 from collections import Counter
 intake={k.removeprefix('editorial_revision_'):v for k,v in c.execute(
  "SELECT name,value FROM counters WHERE name IN ('editorial_revision_forum_activity_only','editorial_revision_forum_content_or_state','editorial_revision_forum_new','editorial_revision_forum_scope_only')")}
 revision_counts={k:int(intake.get(k,0)) for k in ('forum_activity_only','forum_content_or_state','forum_new','forum_scope_only')}
 rows=c.execute("""SELECT d.revision,e.revision,d.phase,d.due,e.published_label,d.source_id,coalesce(s.enabled,0),
 d.thread_id,d.original_id,d.post_id,d.reply_url,d.status,d.reply_label,d.reply_date,
 coalesce(o.body_comparison,'unknown'),coalesce(o.page_order,'unknown')
 FROM forum_details d LEFT JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id
 LEFT JOIN external_sources s ON s.id=d.source_id LEFT JOIN forum_detail_observation o
 ON o.thread_id=d.thread_id AND o.provider=d.provider AND o.revision=d.revision""").fetchall()
 alignment=Counter();queue=Counter();blockers=Counter();unrecognized_shapes=Counter();unrecognized_dates=Counter();reply_total=0
 for drev,erev,phase,due,stamp,sid,enabled,tid,orig,pid,url,status,label,date,body,order in rows:
  if erev is None or drev!=erev:
   alignment['missing_entry' if erev is None else 'revision_mismatch']+=1
   continue
  alignment['current']+=1
  if not enabled:continue
  if phase in ('thread','posts','post') and due<=now:
   band=forum_detail_date_band(stamp,now)
   queue['due_'+phase]+=1
   if phase=='thread':
    queue['thread_'+band]+=1
    if now-due>=7*3600:queue['thread_waited_7h']+=1
  if phase!='done':continue
  reply_total+=1
  valid=all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in (tid,orig,pid)) and pid!=orig and url==f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}'
  if not valid:
   reason='invalid_reference' if url else 'no_reply_observed' if label=='Ответов пока нет' and order=='single_original' else 'no_current_reply'
  elif status!='Закрыта' and not status.startswith('Закрыта · '):reason='thread_not_closed'
  elif body=='conflicting_labels':reason='representation_conflict'
  elif label not in FORUM_REPLY_LABELS:reason='body_unavailable' if label in ('Тело ответа недоступно','Тело ответа недоступно или слишком короткое') else 'unrecognized_outcome'
  elif editorial_basis_stamp(date,'complaint',now)==0:reason='date_missing_or_invalid'
  elif editorial_basis_stamp(date,'complaint',now)<now-7*86400:reason='outside_window'
  else:reason='recognized_text_signal_not_authority_proof'
  blockers[reason]+=1
  if reason in ('body_unavailable','unrecognized_outcome','representation_conflict'):
   unrecognized_shapes[body if body in ('same_label','conflicting_labels','quoted_or_hidden','html_only_signal','text_only_signal','no_recognized_signal','html_unavailable') else 'unknown']+=1
   unrecognized_dates['exact' if editorial_basis_stamp(date,'complaint',now) else 'missing_or_invalid']+=1
 selected=forum_detail_select(c,now)
 picked='none'
 if selected:
  if selected[4]!='thread':picked=selected[4]
  else:
   row=c.execute('SELECT d.due,e.published_label FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id WHERE d.thread_id=?',(selected[0],)).fetchone()
   picked='thread_waited_7h' if row and now-row[0]>=7*3600 else 'thread_'+forum_detail_date_band(row[1],now) if row else 'thread_unknown'
 concrete,reasons=editorial_concrete_summary(c,now)
 official=editorial_official_tg_desk(c,now,days=7,include_items=False)
 return dict(method='opus_t1_v1',observed_at=now,cost_usd=0,capacity_cache=capacity_diagnostics(),revision_changes_since_instrumentation=revision_counts,
  revision_alignment=dict(alignment),queue=dict(queue),next_selection_band=picked,
  finished_current_enabled=reply_total,reply_first_blocker=dict(blockers),
  concrete=concrete,editorial_gate_reasons=reasons,unrecognized_reply_shapes=dict(unrecognized_shapes),unrecognized_reply_dates=dict(unrecognized_dates),
  official={k:official[k] for k in ('available','availability_reason','observation_recorded','unique','truncated','model_lifecycle')},
  forum_reply_alternates=dict(c.execute("SELECT state,count(*) FROM forum_reply_alternates GROUP BY state")),forum_case_reply=forum_case_reply_summary(c),closed_reply_content=forum_closed_reply_content_summary(c,now),forum_primary_quality=forum_primary_quality(c),visible_packet_summary=editorial_visible_packet_summary(c,now),official_help_poll=official_help_poll_summary(c,now),official_help_listing=dict(c.execute('SELECT source_id,body_count FROM official_help_ingest_state')),official_help_shapes=dict(c.execute('SELECT h.shape,count(*) FROM official_help_evidence h JOIN external_entries e ON e.provider=\'official_help\' AND e.remote_id=h.article_id AND e.revision=h.revision GROUP BY h.shape')),auction_result_representations=dict(c.execute("SELECT v.representation,count(*) FROM auction_result_evidence v JOIN auction_checks a ON a.post_id=v.post_id AND a.revision=v.revision GROUP BY v.representation")),forum_versions=forum_listing_versions_summary(c),fair_queue=forum_detail_fair_summary(c,now),knowledge=knowledge_official_summary(c),forum_knowledge=knowledge_forum_summary(c),forum_shadow_v7=forum_shadow_v7_summary(c,now),forum_shadow_v8=forum_shadow_v8_summary(c,now),stories=dict(c.execute('SELECT state,count(*) FROM knowledge_story_candidates GROUP BY state')),story_desk_visible=len(knowledge_story_desk(c,now)),historical_revision_causes='not_recoverable_before_instrumentation',publication_ready=False)

EDITORIAL_FOCUS={
 'concrete':EDITORIAL_CONCRETE,
 'action':EDITORIAL_ACTION,
 'official_titles':"e.kind='official_update' AND e.verification='official_reference' AND coalesce(m.official_title_ts,0)>0 AND "+EDITORIAL_REVIEW_STATE+"<>'dismissed' AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id) AND NOT "+EDITORIAL_STALE,
 'signals':"e.verification IN ('reply_available','same_post_agreement','official_reference') AND "+EDITORIAL_REVIEW_STATE+"<>'dismissed' AND NOT EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)",
 'unchecked':"e.verification='needs_review' AND "+EDITORIAL_REVIEW_STATE+"<>'dismissed' AND NOT EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)",
 'conflicts':"e.verification='conflict'",
 'related':"EXISTS(SELECT 1 FROM editorial_relations l WHERE l.source_id=e.event_id OR l.target_id=e.event_id)",
 'dirty':"EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)",
 'yt_refs':"EXISTS(SELECT 1 FROM matches y WHERE y.event_id=e.event_id) AND "+EDITORIAL_REVIEW_STATE+"<>'dismissed'"
}
def editorial_desk_counts(now=None):
 # Global desk counts, evidence triage only; no extra API, content processing or writes.
 now=int(time.time()) if now is None else now
 src=" FROM editorial_events e LEFT JOIN editorial_review r ON r.event_id=e.event_id LEFT JOIN sources m ON m.event_id=e.event_id"
 counts=[("total","count(*)"),("signals_today","sum(CASE WHEN ("+EDITORIAL_FOCUS['signals']+") AND coalesce(m.source_ts,0)>=? THEN 1 ELSE 0 END)")]
 counts.extend((k,"sum(CASE WHEN ("+v+") THEN 1 ELSE 0 END)") for k,v in EDITORIAL_FOCUS.items() if k not in ('signals','yt_refs'))
 with db() as c:
  editorial_basis_register(c,now)
  row=c.execute(EDITORIAL_SOURCE_CTE+' SELECT '+','.join(v for _,v in counts)+src,(now-86400,)).fetchone()
  external_yt_attach(c); yt_count=editorial_youtube_match_count(c,now)
  official=editorial_official_tg_desk(c,now,include_items=False)
 return {**{k:int(n or 0) for (k,_),n in zip(counts,row)},'yt_refs':yt_count,'official_tg':official['unique']}
def editorial_rows(query):
 kind=query.get('kind',['all'])[0];kind=kind if kind in ('auction','complaint','official_update','secondary_change') else 'all'
 state=query.get('state',['all'])[0];state=state if state in ('new','review','dismissed') else 'all'
 sort=query.get('sort',['priority'])[0];sort=sort if sort in ('priority','updated') else 'priority'
 fresh=query.get('fresh',['all'])[0];fresh=fresh if fresh in ('day','week','archive','unknown') else 'all'
 verification=query.get('verification',['all'])[0]
 if verification not in ('all','needs_review','reply_available','same_post_agreement','conflict','official_reference','secondary_reference','unavailable'):verification='all'
 server=query.get('server',[''])[0]
 if server not in {x['server'] for x in EXT_FORUM_CONFIG.values()}:server=''
 focus=query.get('focus',['all'])[0];focus=focus if focus in EDITORIAL_FOCUS else 'all'

 text=query.get('q',[''])[0][:200];raw=query.get('p',['1'])[0];page=max(1,min(100000,int(raw) if re.fullmatch('[0-9]{1,6}',raw) else 1))
 where=['1=1'];args=[];now=int(time.time())
 if kind!='all':where.append('e.kind=?');args.append(kind)
 if verification!='all':where.append('e.verification=?');args.append(verification)
 if server:where.append("instr(', '||e.scope||', ', ', '||?||', ')>0");args.append(server)
 review_state=EDITORIAL_REVIEW_STATE
 if focus!='all':where.append('('+EDITORIAL_FOCUS[focus]+')')
 if state!='all':where.append(review_state+'=?');args.append(state)
 if text:where.append('(instr(casefold(e.title),?)>0 OR instr(casefold(e.scope),?)>0 OR instr(casefold(e.event_id),?)>0)');args.extend([text.casefold()]*3)
 date_expr='('+EDITORIAL_BASIS_TS+')' if focus=='concrete' else 'coalesce(m.official_title_ts,0)' if focus=='official_titles' else 'coalesce(m.source_ts,0)'
 if fresh in ('day','week'):where.append(date_expr+'>=?');args.append(now-(86400 if fresh=='day' else 7*86400))
 elif fresh=='archive':where.append(date_expr+'>0 AND '+date_expr+'<?');args.append(now-7*86400)
 elif fresh=='unknown':where.append(date_expr+'=0')
 cte=EDITORIAL_SOURCE_CTE if focus!='yt_refs' else EDITORIAL_YT_MATCH_CTE+','+EDITORIAL_SOURCE_CTE.removeprefix('WITH ')
 src=' FROM editorial_events e LEFT JOIN editorial_review r ON r.event_id=e.event_id LEFT JOIN sources m ON m.event_id=e.event_id WHERE '+' AND '.join(where)
 score='editorial_score(e.kind,e.verification,'+date_expr+',coalesce(m.baseline,1))'
 ordering='score DESC,'+date_expr+' DESC,e.updated DESC,e.event_id' if sort=='priority' else 'e.updated DESC,e.event_id'
 if focus=='action' and sort=='priority':ordering="CASE gate_reason WHEN 'conflict' THEN 0 WHEN 'scope_unconfirmed' THEN 1 ELSE 2 END,"+ordering
 with db() as c:
  if focus=='yt_refs':
   external_yt_attach(c);editorial_youtube_match_register(c,now)
  c.create_function('casefold',1,lambda v:(v or '').casefold(),deterministic=True)
  editorial_basis_register(c,now)
  c.create_function('editorial_score',4,lambda kind,verification,ts,baseline:editorial_priority(kind,verification,ts,baseline,now),deterministic=True)
  total=c.execute(cte+' SELECT count(*)'+src,args).fetchone()[0];page=min(page,max(1,(total+29)//30))
  data=c.execute(cte+" SELECT e.event_id,e.kind,e.title,e.scope,e.verification,e.revision,e.updated,e.evidence,"+review_state+",CASE WHEN e.revision=r.revision THEN r.note ELSE '' END,coalesce(m.source_ts,0),coalesce(m.baseline,1),"+score+' AS score,'+EDITORIAL_BASIS_TS+' AS basis_ts,coalesce(m.official_title_ts,0) AS official_title_ts,'+EDITORIAL_GATE_REASON+' AS gate_reason'+src+' ORDER BY '+ordering+' LIMIT 30 OFFSET ?',args+[(page-1)*30]).fetchall()
  data=[(*row[:-1],c.execute('SELECT revision,verification,observed FROM editorial_history WHERE event_id=? ORDER BY revision DESC LIMIT 5',(row[0],)).fetchall(),row[-1]) for row in data]
 return data,total,page,dict(kind=kind,state=state,q=text,sort=sort,fresh=fresh,verification=verification,server=server,focus=focus)
EDITORIAL_CHECKS={
 'auction':(
  ('scope','Проверить реальный сервер и предмет аукциона по оригинальной теме.'),
  ('authority','Проверить полномочия автора итога и статус объявления.'),
  ('outcome','Сверить победную ставку, игровое имя, валюту и закрытие торгов.'),
  ('provenance','Проверить, что повтор одного сообщения не принят за независимое подтверждение.')),
 'complaint':(
  ('allegation','Отделить исходное заявление от доказанных фактов.'),
  ('authority','Проверить полномочия ответившего и оригинальный ответ.'),
  ('outcome','Проверить решение, наличие пересмотра и отсутствие вывода о наказании только по закрытию.'),
  ('provenance','Не считать повтор публикации независимым подтверждением; проверить контекст.')),
 'official_update':(
  ('original','Прочитать оригинальное объявление.'),
  ('date','Проверить дату публикации и вступления изменений в силу.')),
 'secondary_change':(
  ('original','Проверить первичную ссылку на изменение.'),
  ('corroboration','Сверить изменение с официальным патчноутом или доступной проверкой в игре.'))
}
def editorial_checklist_state(c,event_id,revision,kind,verification,has_sources):
 checks=dict(EDITORIAL_CHECKS.get(kind,(('original','Проверить первоисточник.'),)))
 if verification=='conflict':checks={'conflict':'Расхождение: сверить сервер и оригиналы, не публиковать.',**checks}
 if not has_sources:checks={'source_missing':'Восстановить доступ к источнику.',**checks}
 saved=dict(c.execute('SELECT check_id,state FROM editorial_checklist WHERE event_id=? AND revision=?',(event_id,revision)).fetchall())
 return [dict(id=k,label=v,state=saved.get(k,'pending') if saved.get(k) in ('checked','blocked') else 'pending') for k,v in checks.items()]

def editorial_check(event_id,revision,check_id,state):
 # Manual marks only: checkboxes never certify claims or authorize publication.
 if not isinstance(event_id,str) or not re.fullmatch(r'(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|arzhub:[0-9]{4}-[0-9]{2}-[0-9]{2})',event_id) or type(revision) is not int or not 1<=revision<=2**31-1 or state not in ('pending','checked','blocked'):
  raise ValueError('bad checklist request')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute('SELECT kind,verification,evidence,revision FROM editorial_events WHERE event_id=?',(event_id,)).fetchone()
  if not row or row[3]!=revision or c.execute('SELECT 1 FROM editorial_dirty WHERE event_id=?',(event_id,)).fetchone():raise ValueError('event stale or awaiting verification')
  evidence=json.loads(row[2]);records=[]
  for e in evidence[:50]:
   if not isinstance(e,dict) or any(not isinstance(e.get(k),str) for k in ('provider','id','url')) or editorial_identity(e['provider'],e['id'],e['url'])!=event_id:continue
   source=c.execute('SELECT revision FROM external_entries WHERE provider=? AND remote_id=?',(e['provider'],e['id'])).fetchone()
   if not source or source[0]!=e.get('revision'):raise ValueError('source changed')
   records.append(e)
  checks=editorial_checklist_state(c,event_id,revision,row[0],row[1],bool(records))
  if check_id not in {x['id'] for x in checks}:raise ValueError('unknown checklist item')
  # A human cannot clear a machine-recorded conflict or a missing original just by ticking.
  if check_id in ('conflict','source_missing') and state=='checked':raise ValueError('source recheck required')
  if state=='pending':
   c.execute('DELETE FROM editorial_checklist WHERE event_id=? AND revision=? AND check_id=?',(event_id,revision,check_id))
  else:c.execute('INSERT INTO editorial_checklist VALUES(?,?,?,?,?) ON CONFLICT(event_id,revision,check_id) DO UPDATE SET state=excluded.state,updated=excluded.updated',(event_id,revision,check_id,state,int(time.time())))
EDITORIAL_RELATION_TYPES={'context','followup','discrepancy'}
def editorial_event_id_valid(value):
 return isinstance(value,str) and bool(re.fullmatch(r'(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|arzhub:[0-9]{4}-[0-9]{2}-[0-9]{2})',value))
def editorial_current_for_relation(c,eid,revision):
 row=c.execute('SELECT kind,scope,verification,revision,evidence FROM editorial_events WHERE event_id=?',(eid,)).fetchone()
 if not row or row[3]!=revision or row[2]=='unavailable' or c.execute('SELECT 1 FROM editorial_dirty WHERE event_id=?',(eid,)).fetchone():raise ValueError('event stale or unavailable')
 evidence=json.loads(row[4])
 if not isinstance(evidence,list) or not evidence or len(evidence)>500:raise ValueError('no source evidence')
 for e in evidence:
  if not isinstance(e,dict) or any(not isinstance(e.get(k),str) for k in ('provider','id','url')) or editorial_identity(e['provider'],e['id'],e['url'])!=eid:raise ValueError('invalid source reference')
  if not c.execute('SELECT 1 FROM external_entries WHERE provider=? AND remote_id=? AND revision=?',(e['provider'],e['id'],e.get('revision'))).fetchone():raise ValueError('source changed')
 return row
def editorial_relation_add(eid,revision,target,target_revision,relation,confirmed):
 if not confirmed or not editorial_event_id_valid(eid) or not editorial_event_id_valid(target) or eid==target or relation not in EDITORIAL_RELATION_TYPES or any(type(r) is not int or not 1<=r<=2**31-1 for r in (revision,target_revision)):raise ValueError('invalid manual relation')
 if relation!='followup' and eid>target:eid,target,revision,target_revision=target,eid,target_revision,revision
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  a=editorial_current_for_relation(c,eid,revision);b=editorial_current_for_relation(c,target,target_revision)
  # Follow-up implies a stronger link than background context: reject incompatible server scope or conflict.
  if relation=='followup' and ('conflict' in (a[2],b[2]) or (a[0]!='official_update' and b[0]!='official_update' and (not a[1] or a[1]!=b[1] or ', ' in a[1]))):raise ValueError('followup scope not established')
  old=c.execute('SELECT 1 FROM editorial_relations WHERE source_id=? AND target_id=? AND relation=?',(eid,target,relation)).fetchone()
  if not old:
   for item in (eid,target):
    if c.execute('SELECT count(*) FROM editorial_relations WHERE source_id=? OR target_id=?',(item,item)).fetchone()[0]>=20:raise ValueError('relation cap')
  # A manual relationship is never independent corroboration or a merge of facts.
  c.execute('INSERT INTO editorial_relations(source_id,target_id,source_revision,target_revision,relation,updated) VALUES(?,?,?,?,?,?) ON CONFLICT(source_id,target_id,relation) DO UPDATE SET source_revision=excluded.source_revision,target_revision=excluded.target_revision,updated=excluded.updated',(eid,target,revision,target_revision,relation,int(time.time())))
def editorial_relation_remove(eid,revision,link_id):
 if not editorial_event_id_valid(eid) or type(revision) is not int or type(link_id) is not int or not 1<=link_id<=2**63-1:raise ValueError('invalid relation')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM editorial_events WHERE event_id=? AND revision=?',(eid,revision)).fetchone():raise ValueError('stale event')
  if c.execute('DELETE FROM editorial_relations WHERE id=? AND (source_id=? OR target_id=?)',(link_id,eid,eid)).rowcount!=1:raise ValueError('unknown relation')
def editorial_find_related(eid,revision,text):
 if not isinstance(text,str) or not 3<=len(text.strip())<=120 or not editorial_event_id_valid(eid) or type(revision) is not int:return []
 needle=text.strip().casefold()
 with db() as c:
  c.create_function('casefold',1,lambda v:(v or '').casefold(),deterministic=True)
  current=editorial_current_for_relation(c,eid,revision)
  rows=c.execute("""SELECT e.event_id,e.revision,e.kind,e.title,e.scope,e.verification FROM editorial_events e
   WHERE e.event_id<>? AND e.verification<>'unavailable'
   AND NOT EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)
   AND (instr(casefold(e.title),?)>0 OR instr(casefold(e.event_id),?)>0)
   ORDER BY (casefold(e.event_id)=?) DESC,(e.scope=? AND e.scope<>'') DESC,e.updated DESC,e.event_id LIMIT 10""",(eid,needle,needle,needle,current[1])).fetchall()
 return [dict(id=r[0],revision=r[1],kind=r[2],title_as_source_label=r[3],scope=r[4],verification=r[5]) for r in rows]

def editorial_relation_rows(c,eid):
 rows=c.execute("""SELECT r.id,r.source_id,r.target_id,r.source_revision,r.target_revision,r.relation,r.updated,
  a.revision,b.revision,a.title,b.title,a.verification,b.verification,
  EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id IN (r.source_id,r.target_id))
  FROM editorial_relations r LEFT JOIN editorial_events a ON a.event_id=r.source_id
  LEFT JOIN editorial_events b ON b.event_id=r.target_id
  WHERE r.source_id=? OR r.target_id=? ORDER BY r.updated DESC,r.id LIMIT 20""",(eid,eid)).fetchall()
 result=[]
 for ident,a,b,ar,br,relation,when,cur_a,cur_b,title_a,title_b,ver_a,ver_b,dirty in rows:
  reverse=eid==b
  current=not dirty and ar==cur_a and br==cur_b and 'unavailable' not in (ver_a,ver_b)
  result.append(dict(id=ident,other_event_id=a if reverse else b,other_revision=cur_a if reverse else cur_b,linked_revision=ar if reverse else br,headline_as_source_label=title_a if reverse else title_b,relation=relation,direction='incoming' if reverse else 'outgoing',current=bool(current),updated=when))
 return result
def editorial_tg_url(url):
 if not isinstance(url,str):raise ValueError('public Telegram post URL required')
 m=re.fullmatch(r'https://t\.me/([A-Za-z][A-Za-z0-9_]{3,31})/([1-9][0-9]{0,9})',url)
 if not m or int(m[2])>2**31-1 or m[1].lower() in ('joinchat','share','login','proxy','socks','addstickers','addemoji','iv','boost','giftcode'):raise ValueError('public Telegram post URL required')
 return m[1].lower(),int(m[2])
# Exact public-post policies from research/ARZ-Pulse-master.json blob 139050e6135b1ae157c60ff3d33116d2fc4d5eb7.
# Legacy seed rows lack ingest_mode; use this snapshot only for absent policies.
# It never adds sources, changes catalog data or overrides an explicit policy/exclusion.
TG_EDITORIAL_LEGACY_ALLOWLIST=frozenset(["alexeyfitz","arizona_faraway26","arizona_mobile","arizona_rpcom","arizona_wiki","arizonaboosty","arizonagta","arizonanewsarizona","arizonapng","arizonarphot","arz18casa","arz_mcr","arzboosty","arzmarket_dev","arzprescott","arztools_tech","arzwalker","arzyava","azwinslow","barrytg","blackjesus1337","bobylewtelega","bratoklive","callmeisynory","chicardos","cnr13arz","dapo_show","dark_ray325","denkazorclub","depsapi","devinrodina","dextersamper","dianabeckerarz","dikiysamper","dnevnik_perekupa_mesa","doubletapinside","ernestoshow","ettoregta","excellent_gta","fam_norton","farm_arz","feldan9","forumnick","gta5ka","hatredina","hitokchannel","hoggta","ifrenoff","jeezlytg","johnystargta","katalinau","klimteamklim","kudrevafk","lchironakata","lezginoff","livemobb","livesamp","lmikeb","logovosweezy","lovecstew","luigi_west","malfoysquad","marasbunker","marasrofls","meetenshow","merchikspub","moonjirosamp","mvdhelper","new13gg","news_arizona","noroleave","nverteich","oldmnf","oraneytt","piskaedinoroga","psihokidsqqqq","quincyney","revazzoff","richigalliani","rinamorales","riveroz","romerolive","romkadit","sammasonarz","seansizelizergin","seller_cfg","senyagame","shgshgame","shinikmod","silencemafia7","sparkscrew","star1ks","stich_vlog","tadzheek_stream","taynoe_logovo","thatswasrex","totchristmas","tp_arizona","treyzgram","vanches1337","vanilkatg","vennitg","vprikolapi","vprikolnews","waldemargta","whitepawq","youngseller_epta","yt_thebathorya","ytferrari","ythomer","ytlance","yumatoren","zaporoshskiyedit","zlappychsamp"])
def editorial_tg_policy(item,handle):
 if not isinstance(item,dict) or item.get('platform')!='tg' or item.get('id')!='tg:'+handle or item.get('status') in (None,'excluded','private'):return None
 if not isinstance(item.get('handle'),str) or item['handle'].lower()!=handle or not isinstance(item.get('url'),str) or item['url'].lower()!='https://t.me/'+handle:return None
 if item.get('ingest_mode')=='public_posts_only':return 'explicit'
 if 'ingest_mode' not in item and handle in TG_EDITORIAL_LEGACY_ALLOWLIST and item.get('status')=='candidate':return 'legacy_master'
 return None
def editorial_tg_public_peer(c,handle):
 # Only a configured, observed broadcast with an explicit public-catalog policy.
 # No remote resolution or fetch; old rows must be observed in normal collection first.
 if c.execute('SELECT 1 FROM removed_sources WHERE name=?',(handle,)).fetchone():return None
 proof=c.execute('SELECT peer,proof,observed FROM official_tg_identity WHERE handle=?',(handle,)).fetchone() if handle==EDITORIAL_OFFICIAL_TG_HANDLE else None
 if proof is not None:
  peer,state,checked=proof
  now=int(time.time())
  if state not in ('primary','active_alias') or not 0<=now-checked<=OFFICIAL_TG_PROOF_TTL:return None
  # The requested public handle must still resolve to the same configured
  # source; success after observation and matching catalog remain mandatory.
  sources=c.execute('SELECT peer FROM sources WHERE lower(name)=? AND peer=? AND success>=?',(handle,peer,checked)).fetchall()
  if c.execute('SELECT count(*) FROM sources WHERE lower(name)=?',(handle,)).fetchone()[0]!=1:return None
 else:
  sources=c.execute("SELECT s.peer FROM sources s JOIN channel_info i ON i.peer=s.peer WHERE lower(s.name)=? AND lower(i.username)=? AND i.public_broadcast=1 AND s.success>0",(handle,handle)).fetchall()
 if len(sources)!=1 or type(sources[0][0]) is not int or sources[0][0]>=-1000000000000:return None
 cat=c.execute("SELECT payload FROM catalog WHERE id=? AND platform='tg'",('tg:'+handle,)).fetchone()
 if not cat:return None
 try:item=json.loads(cat[0])
 except (ValueError,TypeError):return None
 if not editorial_tg_policy(item,handle):return None
 return sources[0][0]
def editorial_observed_tg_handles(c,limit=513):
 # Existing primary handles plus *one* separately confirmed official alias.
 handles=[name for name, in c.execute("SELECT DISTINCT lower(s.name) FROM sources s JOIN channel_info i ON i.peer=s.peer WHERE i.public_broadcast=1 AND lower(i.username)=lower(s.name) AND s.success>0 ORDER BY lower(s.name) LIMIT ?",(limit,))]
 h=EDITORIAL_OFFICIAL_TG_HANDLE
 if h not in handles and editorial_tg_public_peer(c,h) is not None:handles.append(h)
 return sorted(set(handles))[:limit]
def editorial_public_tg_peers(c):
 # Same exact allowlist policy used for editorial pointers and reverse lookup.
 return {peer for handle in editorial_observed_tg_handles(c,512) if (peer:=editorial_tg_public_peer(c,handle)) is not None}

# Only the primary project channel verified in the canonical source catalog.
# Separate read-only intake; never declares a Telegram post a proven event,
# never creates an editorial record or queries Telegram during a desk read.
EDITORIAL_OFFICIAL_TG_HANDLE='arizona_rpcom'
TG_HOT_RETENTION_DAYS=3
OFFICIAL_TG_PROOF_TTL=900

def official_tg_entity_proof(name,entity):
 # Telegram Channel.username is the main active handle; Channel.usernames
 # can contain other active handles, or replace username completely.
 # Never infer a handle from title, channel ID, editable/inactive alias, or URL.
 if name.lower()!=EDITORIAL_OFFICIAL_TG_HANDLE:return 'unmatched'
 if getattr(entity,'broadcast',False) is not True:return 'not_broadcast'
 primary=getattr(entity,'username',None)
 if isinstance(primary,str) and primary.lower()==name.lower():return 'primary'
 aliases=getattr(entity,'usernames',None)
 if isinstance(aliases,(list,tuple)):
  for alias in aliases[:64]:
   alias_name=getattr(alias,'username',None)
   if getattr(alias,'active',False) is True and isinstance(alias_name,str) and alias_name.lower()==name.lower():return 'active_alias'
 return 'unmatched'

def official_tg_observe(c,name,old_peer,new_peer,entity,now):
 # Called only by the scheduled collector after resolving the configured name.
 # Never switch to a different peer or reuse its prior cursor silently.
 if name.lower()!=EDITORIAL_OFFICIAL_TG_HANDLE:return False
 proof='peer_changed' if old_peer is not None and old_peer!=new_peer else 'peer_invalid' if type(new_peer) is not int or new_peer>=-1000000000000 else official_tg_entity_proof(name,entity)
 c.execute('INSERT INTO official_tg_identity VALUES(?,?,?,?) ON CONFLICT(handle) DO UPDATE SET peer=excluded.peer,proof=excluded.proof,observed=excluded.observed',(EDITORIAL_OFFICIAL_TG_HANDLE,new_peer if proof in ('primary','active_alias') else None,proof,now))
 return proof in ('primary','active_alias')

def official_tg_observation_failed(c,name,now):
 if name.lower()==EDITORIAL_OFFICIAL_TG_HANDLE:
  c.execute("INSERT INTO official_tg_identity VALUES(?,NULL,'resolution_failed',?) ON CONFLICT(handle) DO UPDATE SET peer=NULL,proof=excluded.proof,observed=excluded.observed",(EDITORIAL_OFFICIAL_TG_HANDLE,now))

def editorial_official_tg_availability(c):
 # Diagnostic only for the single verified, public project handle.
 # No usernames, IDs, peer values, payloads, exception text or messages returned.
 h=EDITORIAL_OFFICIAL_TG_HANDLE
 peer=editorial_tg_public_peer(c,h)
 if peer is not None:return peer,'ok'
 if c.execute('SELECT 1 FROM removed_sources WHERE name=?',(h,)).fetchone():return None,'removed'
 rows=c.execute("SELECT s.peer,s.success,i.peer,i.username,i.public_broadcast FROM sources s LEFT JOIN channel_info i ON i.peer=s.peer WHERE lower(s.name)=? LIMIT 3",(h,)).fetchall()
 if not rows:return None,'source_missing'
 if len(rows)>1:return None,'ambiguous_source'
 p,success,observed,username,public=rows[0]
 if type(success) is not int or success<=0:return None,'no_success'
 if type(p) is not int or p>=-1000000000000:return None,'peer_missing_or_invalid'
 proof=c.execute('SELECT peer,proof,observed FROM official_tg_identity WHERE handle=?',(h,)).fetchone()
 if proof is not None:
  pp,state,checked=proof
  if state not in ('primary','active_alias'):return None,{'unmatched':'username_mismatch','not_broadcast':'not_public_broadcast','peer_changed':'peer_changed','peer_invalid':'peer_missing_or_invalid','resolution_failed':'resolution_failed'}.get(state,'unresolved')
  if pp!=p:return None,'peer_changed'
  if not 0<=int(time.time())-checked<=OFFICIAL_TG_PROOF_TTL:return None,'observation_expired'
  if success<checked:return None,'no_success'
 else:
  if observed is None:return None,'not_observed'
  if not isinstance(username,str) or username.lower()!=h:return None,'username_mismatch'
  if public!=1:return None,'not_public_broadcast'
 cat=c.execute('SELECT payload FROM catalog WHERE id=? AND platform=?',('tg:'+h,'tg')).fetchone()
 if not cat:return None,'catalog_missing'
 try:item=json.loads(cat[0])
 except (ValueError,TypeError):return None,'catalog_invalid'
 if not editorial_tg_policy(item,h):return None,'catalog_policy'
 return None,'unresolved'

EDITORIAL_OFFICIAL_TG_TOPICS={
 'update':r'обновлен|обнова|патч|исправлен|изменени|нововведен|новая механик|новые фишк',
 'operations':r'техническ|техработ|перезапуск|сервера? (?:недоступ|работа|открыт)|лаунчер|стабильност',
 'event':r'мероприят|ивент|событи|розыгрыш|конкурс|праздник|акци[яию]|стартует|премия',
 'economy':r'кейс|крафт|бонус|подар|скидк|набор|промокод|предмет|транспорт|автомобил|payday'
}
def editorial_official_tg_tags(text):
 # Coarse topics, not a parsed statement or a claim about a person.
 normalized=text.casefold().replace('ё','е')
 return [k for k,pattern in EDITORIAL_OFFICIAL_TG_TOPICS.items() if re.search(pattern,normalized)] or ['other']
def editorial_official_tg_teaser(text):
 # An editorial pointer, not a copy of the message. Strip contact handles,
 # URLs, e-mail and long numeric tokens before returning a bounded first line.
 first=next((x for x in text.splitlines() if x.strip()),'')
 first=re.sub(r'https?://\S+|(?:www\.)\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|@[A-Za-z0-9_]+','',first,flags=re.I)
 first=re.sub(r'(?<!\w)(?:\+?\d[\s().-]*){8,}(?!\w)','',first)
 first=' '.join(first.split())
 return (first[:110].rstrip()+'…') if len(first)>110 else first
# Re-observe only legacy local hot posts of the verified official broadcast.
# At most one bounded ordinary Telegram read per six hours; reserve before API.
def official_model_lifecycle_summary(c,peer,now):
 if peer is None:return dict(current=0,missing=0,recheck={})
 r=c.execute("""SELECT coalesce(sum(l.revision IS NOT NULL AND l.deleted=0),0),coalesce(sum(l.revision IS NULL),0)
 FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND length(m.text) BETWEEN 1 AND 16000
 AND coalesce(l.deleted,0)=0""",(peer,now-3*86400,now)).fetchone()
 checks=dict(c.execute("SELECT state,count(*) FROM official_model_rechecks WHERE peer=? AND checked>=? GROUP BY state",(peer,now-7*86400)))
 return dict(current=r[0],missing=r[1],recheck=checks,error_bands=dict(c.execute('SELECT reason,count FROM official_recheck_error_bands')))
def official_model_recheck_reserve(peer,now):
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if _model_official_peer(c)!=peer:return []
  due=c.execute('SELECT next_due FROM official_model_recheck_budget WHERE id=1').fetchone()[0]
  if due>now:return []
  rows=c.execute("""SELECT m.id FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
   LEFT JOIN official_model_rechecks r ON r.peer=m.chat AND r.mid=m.id
   LEFT JOIN official_tg_reply_observations o ON o.peer=m.chat AND o.mid=m.id AND o.revision=l.revision
   WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND length(m.text) BETWEEN 1 AND 16000 AND coalesce(l.deleted,0)=0
   AND (l.revision IS NULL OR (o.mid IS NULL AND (instr(lower(m.text),'пром')>0 OR instr(m.text,'Пром')>0 OR instr(m.text,'ПРОМ')>0)))
   AND (r.mid IS NULL OR r.checked<=?) ORDER BY (l.revision IS NOT NULL),m.ts,m.id LIMIT 5""",(peer,now-3*86400,now,now-21600)).fetchall()
  ids=[x[0] for x in rows if type(x[0]) is int and 1<=x[0]<=2**31-1]
  if ids:
   c.execute('UPDATE official_model_recheck_budget SET next_due=? WHERE id=1',(now+21600,))
   c.executemany("INSERT INTO official_model_rechecks VALUES(?,?,?,'reserved') ON CONFLICT(peer,mid) DO UPDATE SET checked=excluded.checked,state=excluded.state",[(peer,mid,now) for mid in ids])
  return ids
def official_recheck_error_band(exc,now):
 # Fixed vocabulary, no exception body, message, peer ID or credentials.
 name=type(exc).__name__
 if isinstance(exc,(TimeoutError,asyncio.TimeoutError)):reason='timeout'
 elif isinstance(exc,OSError):reason='network_or_io'
 elif name in ('ChannelPrivateError','ChatAdminRequiredError','AuthKeyUnregisteredError','UnauthorizedError','ForbiddenError'):reason='access_or_auth'
 elif name in ('FloodWaitError',):reason='rate_limit'
 elif name in ('BadRequestError','ChannelInvalidError','PeerIdInvalidError','MessageIdInvalidError'):reason='provider_bad_request'
 elif isinstance(exc,(TypeError,ValueError,AttributeError)):reason='local_shape_or_call'
 else:reason='other_provider_error'
 try:
  with db() as c:c.execute("INSERT INTO official_recheck_error_bands VALUES(?,1,?) ON CONFLICT(reason) DO UPDATE SET count=count+1,checked=excluded.checked",(reason,now))
 except sqlite3.Error:pass
 return reason

def official_model_recheck_finish(peer,mid,now,status):
 if status not in ('observed_current','mismatch','not_returned','provider_error','response_shape','floodwait','local_db_error','local_io_error','local_store_error','local_deferred'):raise ValueError('recheck status')
 with db() as c:c.execute('UPDATE official_model_rechecks SET state=?,checked=? WHERE peer=? AND mid=? AND state=\'reserved\'',(status,now,peer,mid))
def official_recheck_finish_safe(peer,mid,now,status):
 # A local status-write failure must not escape into the normal poll and
 # invalidate a successful official channel identity observation.
 try:
  official_model_recheck_finish(peer,mid,now,status)
 except sqlite3.Error:
  print('Official recheck: local_db_error',flush=True)
 except OSError:
  print('Official recheck: local_io_error',flush=True)
 except Exception:
  print('Official recheck: local_store_error',flush=True)

async def official_recheck_cycle(entity,peer,fetch,store,peer_of,wait_provider,pause_provider):
 # One existing six-hour reservation; separate provider fetch from response
 # validation and local writes. No retry or extra read on partial/missing data.
 now=int(time.time())
 if not capacity():return
 try:ids=official_model_recheck_reserve(peer,now)
 except Exception:return
 if not ids:return
 def finish_all(state):
  for mid in ids:official_recheck_finish_safe(peer,mid,int(time.time()),state)
 try:await wait_provider()
 except Exception:
  finish_all('local_deferred');return
 # Source can disappear or proof expire while waiting for provider cooldown.
 try:
  with db() as c:authorized=_model_official_peer(c)==peer
 except Exception:
  finish_all('local_db_error');return
 if not authorized or not capacity():finish_all('local_deferred');return
 try:messages=await asyncio.wait_for(fetch(entity,ids=ids),timeout=45)
 except Exception as exc:
  if type(exc).__name__=='FloodWaitError':
   seconds=getattr(exc,'seconds',0)
   if type(seconds) in (int,float) and math.isfinite(seconds) and seconds>=0:pause_provider(seconds+5)
   else:pause_provider(60)
   official_recheck_error_band(exc,int(time.time()))
   finish_all('floodwait');return
  official_recheck_error_band(exc,int(time.time()))
  finish_all('provider_error');return
 # Telethon returns a list for an ID list. Tolerate the single-message shape
 # only for one requested ID; never iterate strings/dictionaries as results.
 if messages is None:messages=[]
 elif not isinstance(messages,(list,tuple)):
  if len(ids)==1 and type(getattr(messages,'id',None)) is int:messages=[messages]
  else:finish_all('response_shape');return
 if len(messages)>len(ids):finish_all('response_shape');return
 found={};duplicate=set()
 for m in messages:
  mid=getattr(m,'id',None)
  try:match=type(mid) is int and mid in ids and peer_of(m.peer_id)==peer and getattr(m,'date',None) is not None
  except Exception:match=False
  if match:
   if mid in found:duplicate.add(mid)
   found[mid]=m
 for mid in ids:
  m=found.get(mid)
  if mid in duplicate:status='mismatch'
  elif m is None:status='not_returned'
  else:
   try:
    with db() as c:
     still_current=_model_official_peer(c)==peer
     before=c.execute('SELECT ts FROM messages WHERE chat=? AND id=?',(peer,mid)).fetchone() if still_current else None
    ts=int(m.date.timestamp())
    if not still_current:status='local_deferred'
    elif not before or before[0]!=ts:status='mismatch'
    elif not await store(peer,m):status='local_deferred'
    else:
     kind=media_kind(m)
     with db() as c:
      row=c.execute('SELECT m.ts,m.text,m.media,l.revision,l.deleted FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=?',(peer,mid)).fetchone()
     status='observed_current' if row and row[:3]==(ts,m.raw_text,int(kind not in ('ignored','none'))) and row[3]>0 and row[4]==0 else 'mismatch'
   except sqlite3.Error:status='local_db_error'
   except OSError:status='local_io_error'
   except Exception:status='local_store_error'
  official_recheck_finish_safe(peer,mid,int(time.time()),status)

def official_model_observe_unversioned(c,peer,mid,ts,text,media,ref):
 # Remote message just observed via ordinary source route, exact local
 # content/date/media. Revision 1 means first tracked local snapshot,
 # not that the provider never edited the post.
 if _model_official_peer(c)!=peer:return False
 r=c.execute("SELECT text,ts,media FROM messages WHERE chat=? AND id=?",(peer,mid)).fetchone()
 if not r or not isinstance(text,str) or r[0]!=text or r[1]!=ts or r[2]!=media:return False
 return c.execute('INSERT OR IGNORE INTO message_lifecycle(chat,id,edit_ts,media_ref) VALUES(?,?,0,?)',(peer,mid,ref)).rowcount==1

# First-party source statements, not confirmation of a real-world event.
# The hot Telegram cache is the only body input. No extra network or model.
KNOWLEDGE_EXTRACTOR='official_statement_v5'

def official_reply_observe(c,peer,m):
 # Only already-received direct channel replies. No source expansion, no
 # link/quote traversal, no personal or cross-channel reply tracking.
 if not c.execute('SELECT 1 FROM official_tg_identity WHERE handle=? AND peer=?',(EDITORIAL_OFFICIAL_TG_HANDLE,peer)).fetchone() or _model_official_peer(c)!=peer:return False
 mid=getattr(m,'id',None);body=getattr(m,'raw_text',None);date=getattr(m,'date',None)
 if type(mid) is not int or not isinstance(body,str) or not 1<=len(body)<=16000 or date is None:return False
 row=c.execute("SELECT m.text,m.ts,l.revision,l.deleted,l.edit_ts FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=?",(peer,mid)).fetchone()
 edit=getattr(m,'edit_date',None)
 if not row or row[3] or row[0]!=body or row[1]!=int(date.timestamp()) or row[4]!=(int(edit.timestamp()) if edit else 0):return False
 # A confirmed no-local-reply observation is represented by zero. Missing
 # metadata is not interpreted as an inferred parent; a cross-peer header
 # or a forum/thread reply cannot become a story relation.
 if not hasattr(m,'reply_to'):return False
 header=m.reply_to;parent=0
 if header is not None and getattr(m,'fwd_from',None) is None and getattr(header,'reply_to_peer_id',None) is None and not getattr(header,'reply_to_top_id',None) and not getattr(header,'forum_topic',False) and getattr(header,'reply_from',None) is None:
  target=getattr(header,'reply_to_msg_id',None)
  if type(target) is int and 1<=target<mid:parent=target
 digest=hashlib.sha256(body.encode()).hexdigest()
 prev=c.execute('SELECT revision,body_sha256,parent_mid FROM official_tg_reply_observations WHERE peer=? AND mid=?',(peer,mid)).fetchone()
 if prev and prev[:2]==(row[2],digest) and prev[2]!=parent:parent=-1 # inconsistent same-version metadata, abstain
 c.execute('INSERT INTO official_tg_reply_observations VALUES(?,?,?,?,?) ON CONFLICT(peer,mid) DO UPDATE SET revision=excluded.revision,body_sha256=excluded.body_sha256,parent_mid=excluded.parent_mid',(peer,mid,row[2],digest,parent))
 return parent>0

def knowledge_reply_parent(c,peer,mid,revision,digest):
 row=c.execute('SELECT parent_mid FROM official_tg_reply_observations WHERE peer=? AND mid=? AND revision=? AND body_sha256=?',(peer,mid,revision,digest)).fetchone()
 return row[0] if row and 1<=row[0]<mid else 0

def knowledge_source_token(c,peer,mid,revision,digest):
 parent=knowledge_reply_parent(c,peer,mid,revision,digest)
 extra=f':reply:{parent}' if parent else ''
 return hashlib.sha256(f'{revision or 0}:{digest}:{KNOWLEDGE_EXTRACTOR}{extra}'.encode()).hexdigest()

def knowledge_official_extract(text):
 if not isinstance(text,str) or not 1<=len(text)<=16000:return []
 claims=[]
 def add(kind,value,qualifier,m,group=0):
  if len(claims)>=60:return
  start,end=m.span(group)
  if start<0 or end<=start:return
  claims.append((kind,str(value),qualifier,start,end,hashlib.sha256(text[start:end].encode()).hexdigest()))
 # The official channel sometimes promises a promo at a channel boost level.
 # Preserve that specific condition, not a player's level or a live code.
 for m in re.finditer(r'(?im)^\s*(?:[^\w\s]{1,4}\s*)?промо(?:код)?\s+за\s+([1-9][0-9]?)\s+уровень\s+канала\b',text):
  add('channel_promo_teaser_level',int(m[1]),'announced_not_issued',m)
 # Release must have both an affirmative channel-level achievement and a
 # literal issuance marker in the same clause. Code validity is unknown.
 for m in re.finditer(r'(?im)^\s*(?:[^\w\s]{1,4}\s*)?взяли\s+([1-9][0-9]?)\s+уровень\s*,?\s*спасибо\s+за\s+бусты[^.!?;\r\n]{0,48}?держите\s+пром(?:ик|окод)\s*:\s*`?([A-Z0-9][A-Z0-9_-]{3,31})`?(?![\w-])',text):
  add('channel_promo_release_level',int(m[1]),'issuance_statement_not_availability',m)
  add('promo_code_issued',m[2],'source_reports_issued_validity_unknown',m,2)
 # Literal named game events, conservative two-word title family. Generic
 # topic similarities, IDs next to each other and unrelated updates are not names.
 for m in re.finditer(r'(?i)\b((?:зимн[яея]я|летн[яея]я|весенн[яея]я|осенн[яея]я|новогодн[а-я]{2,4}|праздничн[а-я]{2,4}|хэллоуинск[а-я]{2,4})\s+(?:лихорадка|розыгрыш|фестиваль|битва|событие))\b',text):
  add('game_event_name',m[1][0].upper()+m[1][1:].lower(),'named_game_event_mentioned',m,1)
 for m in re.finditer(r'(?i)\b(?:ивент|событие|акция|фестиваль|розыгрыш|боевой пропуск)\s+[«“"]([A-Za-zА-Яа-яЁё0-9][A-Za-zА-Яа-яЁё0-9 -]{2,45})[»”"]',text):
  name=' '.join(m[1].split())
  if 1<=len(name.split())<=5:add('game_event_name',name,'named_game_event_mentioned',m,1)
 # Explicit launch date phrasing, distinct from announcement publication.
 # Only direct dated assertions; a date in a question or alternative is
 # still a literal date mention, not an announced event start/end.
 def dated_assertion(m):
  left=max((text.rfind(mark,0,m.start()) for mark in ('.','!','?',';','\r','\n')),default=-1)+1
  tail=re.search(r'[.!?;\r\n]',text[m.end():])
  right=m.end()+tail.end() if tail else len(text)
  clause=text[left:right]
  return not clause.rstrip().endswith('?') and not re.search(r'(?i)\b(?:если|возможно|вероятно|предположительно|или|либо|спросил[аи]?|сказал[аи]?|слух[аи]?|не\s+стартует|не\s+закончится|не\s+завершится)\b',clause)
 for m in re.finditer(r'(?i)\b(?:стартует|начн[её]тся|откроется)\s+(?:на\s+Аризоне\s+)?([1-9]|[12][0-9]|3[01])\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)(?:\s+(20[1-9][0-9]))?\b',text):
  months=('января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря')
  month=months.index(m[2].casefold())+1;day=int(m[1]);year=int(m[3]) if m[3] else None
  try:datetime.date(year or 2000,month,day)
  except ValueError:continue
  if not dated_assertion(m):continue
  add('announced_start_date',f'{year:04d}-{month:02d}-{day:02d}' if year else f'--{month:02d}-{day:02d}','explicit_year' if year else 'year_unspecified',m)
 for m in re.finditer(r'(?i)\b(?:ивент|событие|акция|розыгрыш|фестиваль|лихорадка|боевой пропуск)\s+(?:завершится|закончится)\s+([1-9]|[12][0-9]|3[01])\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)(?:\s+(20[1-9][0-9]))?\b',text):
  months=('января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря')
  month=months.index(m[2].casefold())+1;day=int(m[1]);year=int(m[3]) if m[3] else None
  try:datetime.date(year or 2000,month,day)
  except ValueError:continue
  if not dated_assertion(m):continue
  add('announced_end_date',f'{year:04d}-{month:02d}-{day:02d}' if year else f'--{month:02d}-{day:02d}','explicit_year' if year else 'year_unspecified',m)
 for m in re.finditer(r'(?i)\b(?:дарим|дарить|подарим|награда|приз)\b[^.!?;\n]{0,38}?\b(?:новенький|автомобиль|машину)\s+([A-Z][A-Za-z0-9 -]{2,35})(?=,|[.!?;\n]|$)',text):
  name=' '.join(m[1].split())
  if re.fullmatch(r'[A-Za-z0-9]+(?:[ -][A-Za-z0-9]+){1,4}',name):add('reward_vehicle_mentioned',name,'announced_reward_not_received',m,1)
 # Numbers just mentioned, not inferred rules; preserve 'до' independently.
 for m in re.finditer(r'(?i)(?<![\w])(?:(до)\s+)?[xх×]\s*([2-9]|[1-9][0-9])\b',text):
  add('multiplier',int(m[2]),'up_to_mentioned' if m[1] else 'mentioned',m)
 for m in re.finditer(r'(?i)(?<!\w)(?:(до)\s+)?([1-9][0-9]{0,2})\s*(день|дня|дней|час|часа|часов|недел[яиюь])\b',text):
  unit='days' if m[3].casefold().startswith('д') else 'hours' if m[3].casefold().startswith('ч') else 'weeks'
  add('duration_mentioned',m[2]+':'+unit,'up_to_mentioned' if m[1] else 'mentioned',m)
 for m in re.finditer(r'(?i)(?<!\w)(?:от|с|до)\s+([1-9]|[12][0-9]|3[01])\s+(января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря)(?:\s+(20[1-9][0-9]))?\b',text):
  months=('января','февраля','марта','апреля','мая','июня','июля','августа','сентября','октября','ноября','декабря')
  mm=months.index(m[2].casefold())+1;dd=int(m[1]);year=int(m[3]) if m[3] else None
  try:datetime.date(year or 2000,mm,dd)
  except ValueError:continue
  add('date_mentioned',f'{year:04d}-{mm:02d}-{dd:02d}' if year else f'--{mm:02d}-{dd:02d}','explicit_year' if year else 'year_unspecified',m)
 for m in re.finditer(r'(?i)\b(?:уровень|уровня|lvl)\s*(?:от\s+)?([1-9][0-9]{0,4})\s*\+',text):
  add('level_threshold_mentioned',m[1],'minimum_mentioned',m)
 for m in re.finditer(r'(?i)\bаккаунт[а-я]*\s+старше\s+(недели|[1-9][0-9]{0,2}\s+(?:дней|дня|день))\b',text):
  age=7 if m[1].casefold()=='недели' else int(m[1].split()[0])
  add('account_age_days_mentioned',age,'strictly_older_mentioned',m)
 for pattern,stage in ((r'\b(?:стартует|начинается|запускаем|стартовал[аио]?|начал[аоси]|уже доступ[её]н[аоы]?)\b','start_mentioned'),(r'\b(?:скоро|анонсируем|гряд[её]т)\b','announcement_mentioned'),(r'\b(?:напоминаем|не забудьте|уже\s+завтра)\b','reminder_mentioned'),(r'\b(?:продлен[ао]?|продлеваем)\b','extension_mentioned'),(r'\b(?:завершится|закончится|заверш[её]н[ао]?|закончился)\b','end_mentioned')):
  m=re.search(pattern,text,re.I)
  if m:add('stage_signal',stage,'linguistic_signal_not_event_state',m)
 # Same full sentence/bullet only. Never turn ranges, alternatives,
 # speculative wording or a cross-sentence condition into an exact rule.
 mult_words={'двойн':2,'двукратн':2,'тройн':3,'трехкратн':3,'четырехкратн':4,'пятикратн':5,'шестикратн':6,'семикратн':7,'восьмикратн':8,'девятикратн':9,'десятикратн':10}
 ordinal={'второго':2,'третьего':3,'четвертого':4,'пятого':5,'шестого':6,'седьмого':7,'восьмого':8,'девятого':9,'десятого':10}
 multi=re.compile(r'(?i)(?<!\w)(?:(до)\s+)?(?:[xх×]\s*([2-9]|[1-9][0-9])\b|((?:двойн|двукратн|тройн|тр[её]хкратн|четыр[её]хкратн|пятикратн|шестикратн|семикратн|восьмикратн|девятикратн|десятикратн)[а-яё]{1,4})\b)')
 age_rx=re.compile(r'(?i)\bаккаунт[а-я]*\s*,?\s*(?:старше\s+(недели|[1-9][0-9]{0,2}\s+(?:дней|дня|день))|зарегистрированн[а-я]*\s+(?:более|больше)\s+(недели|[1-9][0-9]{0,2}\s+(?:дней|дня|день))\s+назад)')
 level_rx=re.compile(r'(?i)\b(?:уровень|уровня|lvl)\s*(?:от\s+)?([1-9][0-9]{0,4})\s*\+|\b([1-9][0-9]{0,4})\s*\+\s*уровн[яе]|\bне\s+ниже\s+(?:([1-9][0-9]{0,4})(?:-го)?|('+'|'.join(ordinal)+r'))\s+уровня')
 inactivity_rx=re.compile(r'(?i)\b(?:не\s+заходил[аи]?\s+(?:в\s+игру\s+)?(?:последние\s+)?|не\s+входивш[а-я]*\s+минимум\s+)([1-9][0-9]{0,2})\s+(?:дня|дней|день)\b')
 for m in re.finditer(r'[^.!?;\r\n]+(?:[.!?;]|$)',text):
  line=m[0]
  if len(line)>240 or line.endswith('?'):continue
  if re.search(r'(?i)\b(?:или|либо|возможно|вероятно|предположительно|планируем|но|однако|кроме|исключая|спросил[аи]?|сказал[аи]?|цитат[аеуы])\b',line):continue
  nums=list(multi.finditer(line))
  if len(nums)!=1 or nums[0][1] or not re.search(r'(?i)\b(?:для|если|получают|получит)\b',line) or re.search(r'(?i)\bне\s+(?:[xх]|двойн|тройн|получ|буд[еу]т|да[её]т|для\b|если\b|действу|доступ|начисл|выда[её])',line):continue
  n=nums[0]
  amount=int(n[2]) if n[2] else next((v for k,v in mult_words.items() if n[3].casefold().replace('ё','е').startswith(k)),0)
  if not amount:continue
  ages=list(age_rx.finditer(line));levels=list(level_rx.finditer(line));inactive=list(inactivity_rx.finditer(line))
  if any(len(x)>1 for x in (ages,levels,inactive)):continue
  conditions={}
  if ages:
   v=ages[0][1] or ages[0][2];conditions['account_older_than_days']=7 if v.casefold()=='недели' else int(v.split()[0])
  if levels:
   x=levels[0];conditions['level_at_least']=int(x[1] or x[2] or x[3]) if x[1] or x[2] or x[3] else ordinal[x[4].casefold()]
  if inactive:conditions['inactive_days_mentioned']=int(inactive[0][1])
  if conditions:
   if re.search(r'(?i)\bдля\s+всех\b',line):continue
   start=min(x.start() for group in (ages,levels,inactive) for x in group)
   end=max(x.end() for group in (ages,levels,inactive) for x in group)
   bridge=line[min(n.start(),start):max(n.end(),end)]
   if re.search(r'(?i)\b(?:скидк[а-я]*|подар[а-я]*|приз[а-я]*|награда|кейс[а-я]*)\b',bridge):continue
   add('bonus_rule',json.dumps(dict(multiplier=amount,conditions=conditions),sort_keys=True,separators=(',',':')),'same_bullet_source_statement',m)
 # Canonical first-party source references, not implicit corrections, and
 # never fetch another article as a result of finding its URL.
 for m in OFFICIAL_DIRECT_LINK_RX.finditer(text):
  for kind,url in official_direct_reference(m[0]):
   if kind=='official_help':add('official_article_reference',url,'direct_link_only',m)
   elif kind=='official_tg':
    prefix=text[max(0,m.start()-120):m.start()]
    # A direct correction-to-link marker is stronger than a generic mention.
    # Still not a verified correction or automatic supersession of facts.
    correction=bool(re.search(r'(?i)\b(?:исправление|уточнение) к (?:нашему\s+)?(?:сообщению|посту|публикации)\s*[:—-]?\s*$',prefix))
    if correction and re.search(r'(?i)(?:если|возможно|сказал[аи]?|цитат[аеуы])\b|[«»"]',prefix):correction=False
    add('official_correction_reference' if correction else 'official_post_reference',url,'reported_correction_pointer' if correction else 'direct_link_only',m)
 # Exact direct citation only; do not interpret what the video says.
 for m in re.finditer(r'(?<![\w/=?&:])https://(?:www\.)?(?:youtube\.com/watch\?v=|youtu\.be/)([A-Za-z0-9_-]{11})(?![A-Za-z0-9_-])(?=$|[\s&?#.,!;)\]»])',text):
  add('video_pointer','https://www.youtube.com/watch?v='+m[1],'direct_link_only',m)
 return claims

def knowledge_official_sync(c,now):
 # Only a currently resolved official public broadcast; legacy local
 # snapshots are distinct and never eligible as current claims.
 cutoff=now-30*86400
 c.execute("DELETE FROM knowledge_claims WHERE doc_id IN (SELECT doc_id FROM knowledge_documents WHERE published<?)",(cutoff,))
 c.execute("DELETE FROM knowledge_revisions WHERE doc_id IN (SELECT doc_id FROM knowledge_documents WHERE published<?)",(cutoff,))
 c.execute("DELETE FROM knowledge_documents WHERE published<?",(cutoff,))
 peer=_model_official_peer(c)
 if peer is None:
  c.execute("UPDATE knowledge_documents SET state='withdrawn' WHERE EXISTS(SELECT 1 FROM message_lifecycle l WHERE l.chat=knowledge_documents.peer AND l.id=knowledge_documents.message_id AND l.deleted=1)")
  c.execute("UPDATE knowledge_documents SET state='proof_unavailable' WHERE state IN ('observed_current','legacy_snapshot')")
  return 0
 rows=c.execute("""SELECT m.id,m.ts,m.text,l.revision,coalesce(l.deleted,0)
 FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND length(m.text) BETWEEN 1 AND 16000 ORDER BY m.ts DESC,m.id DESC LIMIT 201""",(peer,now-TG_HOT_RETENTION_DAYS*86400,now)).fetchall()
 if len(rows)>200:return 0 # no stale conclusions from a truncated scan
 seen=set();added=0
 for mid,ts,body,revision,deleted in rows:
  if type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int:continue
  doc=f'official_tg:{-peer}:{mid}';seen.add(doc)
  if deleted:
   c.execute("UPDATE knowledge_documents SET state='withdrawn' WHERE doc_id=?",(doc,));continue
  if revision is not None and (type(revision) is not int or not 1<=revision<=2**31-1):continue
  if not isinstance(body,str) or not body.strip():continue
  digest=hashlib.sha256(body.encode()).hexdigest()
  token=knowledge_source_token(c,peer,mid,revision,digest)
  state='observed_current' if revision is not None else 'legacy_snapshot'
  url='https://t.me/'+EDITORIAL_OFFICIAL_TG_HANDLE+'/'+str(mid)
  # Immutable version and locator rows. State is mutable; the token is explicit.
  new=c.execute("""INSERT OR IGNORE INTO knowledge_revisions(doc_id,token,source_revision,body_sha256,extractor,observed) VALUES(?,?,?,?,?,?)""",(doc,token,revision,digest,KNOWLEDGE_EXTRACTOR,now)).rowcount
  if new:
   for claim in knowledge_official_extract(body):
    c.execute('INSERT OR IGNORE INTO knowledge_claims VALUES(?,?,?,?,?,?,?,?)',(doc,token,*claim))
   added+=1
  c.execute("""INSERT INTO knowledge_documents VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(doc_id) DO UPDATE SET
   published=excluded.published,token=excluded.token,state=excluded.state,updated=CASE WHEN token<>excluded.token OR state<>excluded.state THEN excluded.updated ELSE updated END""",(doc,peer,mid,url,ts,token,state,now))
 # A missing hot row is not proof of deletion; check explicit lifecycle tombstone.
 for doc,mid,old_ts,old_peer in c.execute("SELECT doc_id,message_id,published,peer FROM knowledge_documents WHERE state<>'withdrawn'").fetchall():
  if doc in seen:continue
  tomb=c.execute("SELECT deleted FROM message_lifecycle WHERE chat=? AND id=?",(old_peer,mid)).fetchone()
  state='withdrawn' if tomb and tomb[0] else 'proof_unavailable' if old_peer!=peer else 'archived_unverified' if old_ts<now-TG_HOT_RETENTION_DAYS*86400 else 'not_observed'
  c.execute("UPDATE knowledge_documents SET state=? WHERE doc_id=? AND state<>?",(state,doc,state))
 return added

def knowledge_story_sync(c,now):
 # Proposed stories only: same named game event, same verified source,
 # within seven days from first source publication. This is NOT independent
 # corroboration and never an auto-confirmation or auto-publication.
 peer=_model_official_peer(c)
 groups={}
 if peer is not None:
  rows=c.execute("""SELECT d.doc_id,d.token,d.published,d.state,k.value
   FROM knowledge_documents d JOIN knowledge_claims k ON k.doc_id=d.doc_id AND k.token=d.token
   WHERE d.peer=? AND d.state IN ('observed_current','legacy_snapshot') AND d.published BETWEEN ? AND ?
   AND k.kind='game_event_name' ORDER BY d.published,d.doc_id""",(peer,now-7*86400,now)).fetchall()
  bydoc={}
  for doc,token,ts,state,name in rows:
   key=' '.join(name.casefold().replace('ё','е').split())
   bydoc.setdefault(doc,dict(token=token,ts=ts,state=state,names={} ))['names'][key]=name
  for doc,r in bydoc.items():
   if len(r['names'])!=1:continue # no ambiguous multi-event bridge
   key,name=next(iter(r['names'].items()))
   groups.setdefault(key,[]).append((doc,r['token'],r['ts'],r['state'],name))
  promo_rows=c.execute("""SELECT d.doc_id,d.token,d.published,d.state,d.message_id,k.kind,k.value
   FROM knowledge_documents d JOIN knowledge_claims k ON k.doc_id=d.doc_id AND k.token=d.token
   WHERE d.peer=? AND d.state IN ('observed_current','legacy_snapshot') AND d.published BETWEEN ? AND ?
   AND k.kind IN ('channel_promo_teaser_level','channel_promo_release_level','promo_code_issued') ORDER BY d.published,d.doc_id""",(peer,now-7*86400,now)).fetchall()
  promo={}
  for doc,token,ts,state,mid,k,v in promo_rows:
   promo.setdefault(mid,dict(doc=doc,token=token,ts=ts,state=state,claims={} ))['claims'].setdefault(k,set()).add(v)
  teasers={mid:r for mid,r in promo.items() if len(r['claims'].get('channel_promo_teaser_level',()))==1 and 'channel_promo_release_level' not in r['claims'] and r['doc'] not in bydoc}
  for anchor,r in teasers.items():
   level=next(iter(r['claims']['channel_promo_teaser_level']));name='Промокод за уровень канала: '+level;key='channel_promo:'+str(anchor)
   members=[(r['doc'],r['token'],r['ts'],r['state'],name)]
   # A same-channel native reply, observed in the same revision, is necessary
   # for unnamed follow-ups. A link CTA, even to the exact post, is not enough.
   edges=c.execute("""SELECT d.doc_id,d.token,d.published,d.state,d.message_id,m.text,l.revision
    FROM official_tg_reply_observations o JOIN knowledge_documents d ON d.peer=o.peer AND d.message_id=o.mid
    JOIN messages m ON m.chat=o.peer AND m.id=o.mid JOIN message_lifecycle l ON l.chat=o.peer AND l.id=o.mid
    WHERE o.peer=? AND o.parent_mid=? AND o.revision=l.revision AND l.deleted=0 AND d.state='observed_current'
    AND d.published BETWEEN ? AND ? ORDER BY d.published,d.doc_id LIMIT 51""",(peer,anchor,r['ts'],min(now,r['ts']+7*86400))).fetchall()
   if len(edges)>50:continue
   for doc,token,ts,state,mid,body,rev in edges:
    if doc in bydoc or not isinstance(body,str) or knowledge_reply_parent(c,peer,mid,rev,hashlib.sha256(body.encode()).hexdigest())!=anchor:continue
    claims=promo.get(mid,{}).get('claims',{})
    actual=claims.get('channel_promo_release_level',set())
    # A competing release or another teaser is never a mere reminder.
    if actual:
     if actual!={level} or len(claims.get('promo_code_issued',()))!=1:continue
    elif claims or not re.search(r'(?i)\bпром(?:ик|окод|о)\b',body) or not re.search(r'(?i)\b(?:хотите|жд[её]те|напоминаем|скоро)\b',body):continue
    members.append((doc,token,ts,state,name))
   groups[key]=members
 live=set()
 for name_key,items in groups.items():
  items.sort(key=lambda x:(x[2],x[0]))
  # No temporal chaining of repeated event names. Current ingress is 3 days;
  # explicit bound keeps later expanded source windows from gluing seasons.
  clusters=[]
  for row in items:
   if not clusters or row[2]-clusters[-1][0][2]>7*86400:clusters.append([])
   clusters[-1].append(row)
  for group in clusters:
   ids={r[0] for r in group};old=[]
   for sid, in c.execute("SELECT story_id FROM knowledge_story_candidates WHERE name_key=? AND peer=? AND state='proposed'",(name_key,peer)):
    members={r[0] for r in c.execute('SELECT doc_id FROM knowledge_story_members WHERE story_id=?',(sid,))}
    if members&ids:old.append(sid)
   # Never auto-merge two prior stories. Recompute a proposal anchored in the first source.
   if len(old)>1:continue # unresolved overlap, do not merge prior candidates
   sid=old[0] if len(old)==1 else hashlib.sha256((str(peer)+'|'+name_key+'|'+group[0][0]).encode()).hexdigest()[:32]
   fingerprint=hashlib.sha256(json.dumps([(x[0],x[1],x[3]) for x in group],separators=(',',':')).encode()).hexdigest()
   current=c.execute('SELECT fingerprint,state FROM knowledge_story_candidates WHERE story_id=?',(sid,)).fetchone()
   if not current or current!=(fingerprint,'proposed'):
    c.execute("""INSERT INTO knowledge_story_candidates VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(story_id) DO UPDATE SET
     name=excluded.name,fingerprint=excluded.fingerprint,state='proposed',last_publication=excluded.last_publication,updated=excluded.updated""",(sid,peer,name_key,group[0][4],fingerprint,'proposed',group[-1][2],now))
    c.execute("DELETE FROM knowledge_story_members WHERE story_id=?",(sid,))
    c.executemany("INSERT INTO knowledge_story_members VALUES(?,?,?)",[(sid,x[0],x[1]) for x in group])
    c.executemany("INSERT OR IGNORE INTO knowledge_story_history VALUES(?,?,?,?,?)",[(sid,fingerprint,x[0],x[1],x[3]) for x in group])
    c.execute("INSERT INTO knowledge_story_journal(story_id,action,fingerprint,observed) VALUES(?,?,?,?)",(sid,'proposal_updated' if current else 'proposal_created',fingerprint,now))
   live.add(sid)
 for sid,fingerprint in c.execute("SELECT story_id,fingerprint FROM knowledge_story_candidates WHERE state='proposed'").fetchall():
  if sid in live:continue
  c.execute("UPDATE knowledge_story_candidates SET state='stale',updated=? WHERE story_id=?",(now,sid))
  c.execute("INSERT INTO knowledge_story_journal(story_id,action,fingerprint,observed) VALUES(?,?,?,?)",(sid,'proposal_stale',fingerprint,now))
 cutoff=now-30*86400
 c.execute("DELETE FROM knowledge_story_members WHERE story_id IN (SELECT story_id FROM knowledge_story_candidates WHERE last_publication<?)",(cutoff,))
 c.execute("DELETE FROM knowledge_story_history WHERE story_id IN (SELECT story_id FROM knowledge_story_candidates WHERE last_publication<?)",(cutoff,))
 for table in ('knowledge_story_review','knowledge_story_member_review','knowledge_story_review_log'):
  c.execute("DELETE FROM "+table+" WHERE story_id IN (SELECT story_id FROM knowledge_story_candidates WHERE last_publication<?)",(cutoff,))
 c.execute("DELETE FROM knowledge_story_journal WHERE observed<?",(cutoff,))
 c.execute("DELETE FROM knowledge_story_candidates WHERE last_publication<?",(cutoff,))
 return len(live)

def knowledge_video_pointer_state(c,url,now):
 match=re.fullmatch(r'https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})',url or '')
 if not match:return 'invalid'
 if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')}:
  if c.execute('PRAGMA query_only').fetchone()[0]:
   if not workspace_read_yt_attach(c):return 'citation_only'
  else:external_yt_attach(c)
 row=c.execute("""SELECT e.last_seen,coalesce(v.state,'new'),EXISTS(SELECT 1 FROM yt.external_refs r JOIN main.external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider='youtube' AND r.remote_id=e.remote_id)
 FROM yt.external_entries e LEFT JOIN yt.video_review v ON v.provider=e.provider AND v.remote_id=e.remote_id AND v.revision=e.revision
 WHERE e.provider='youtube' AND e.remote_id=? AND e.url=?""",(match[1],url)).fetchone()
 if not row:return 'citation_only'
 if row[0]<now-EXT_YT_TTL or row[0]>now:return 'metadata_stale'
 if not row[2] or row[1]=='discarded':return 'not_eligible'
 return 'indexed_metadata_only'

def knowledge_story_source_token(c,peer,doc):
 m=re.fullmatch(r'official_tg:([1-9][0-9]{12,19}):([1-9][0-9]{0,9})',doc)
 if not m or int(m[1])!=-peer:return None
 row=c.execute("SELECT m.text,l.revision,coalesce(l.deleted,0) FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=?",(peer,int(m[2]))).fetchone()
 if not row or row[2] or not isinstance(row[0],str):return None
 return knowledge_source_token(c,peer,int(m[2]),row[1],hashlib.sha256(row[0].encode()).hexdigest())

def knowledge_story_review_context(c,sid,now):
 if not isinstance(sid,str) or not re.fullmatch(r'[0-9a-f]{32}',sid):return None
 peer=_model_official_peer(c)
 if peer is None:return None
 row=c.execute("SELECT fingerprint FROM knowledge_story_candidates WHERE story_id=? AND peer=? AND state='proposed'",(sid,peer)).fetchone()
 if not row:return None
 members=c.execute("SELECT sm.doc_id,sm.token,d.token,d.state FROM knowledge_story_members sm LEFT JOIN knowledge_documents d ON d.doc_id=sm.doc_id WHERE sm.story_id=? ORDER BY sm.doc_id",(sid,)).fetchall()
 if not members or any(token!=current or state not in ('observed_current','legacy_snapshot') or knowledge_story_source_token(c,peer,doc)!=token for doc,token,current,state in members):return None
 excluded=[]
 for doc,token,_,_ in members:
  e=c.execute("SELECT 1 FROM knowledge_story_member_review WHERE story_id=? AND doc_id=? AND token=? AND state='excluded'",(sid,doc,token)).fetchone()
  if e:excluded.append(doc)
 effective=hashlib.sha256(json.dumps([row[0],excluded],separators=(',',':')).encode()).hexdigest()
 r=c.execute("SELECT state FROM knowledge_story_review WHERE story_id=? AND review_token=?",(sid,effective)).fetchone()
 return dict(proposal=row[0],review_token=effective,members={doc:token for doc,token,_,_ in members},excluded=excluded,state=r[0] if r else 'new')

def knowledge_story_review_change(sid,review_token,action,doc=None):
 if not isinstance(review_token,str) or not re.fullmatch(r'[0-9a-f]{64}',review_token) or action not in ('interesting','dismissed','new','exclude','restore'):raise ValueError('bad story review')
 now=int(time.time())
 with db() as c:
  c.execute('BEGIN IMMEDIATE');context=knowledge_story_review_context(c,sid,now)
  if context is None or context['review_token']!=review_token:raise ValueError('story changed')
  if action in ('exclude','restore'):
   if doc not in context['members']:raise ValueError('member changed')
   state='excluded' if action=='exclude' else 'included'
   already=doc in context['excluded']
   if already==(state=='excluded'):return
   if action=='exclude' and len(context['members'])-len(context['excluded'])<=1:raise ValueError('keep at least one member')
   c.execute("""INSERT INTO knowledge_story_member_review VALUES(?,?,?,?,?) ON CONFLICT(story_id,doc_id,token) DO UPDATE SET state=excluded.state,updated=excluded.updated""",(sid,doc,context['members'][doc],state,now))
   c.execute("INSERT INTO knowledge_story_review_log(story_id,review_token,action,doc_id,observed) VALUES(?,?,?,?,?)",(sid,review_token,action,doc,now))
   return
  if doc is not None:raise ValueError('unexpected member')
  if action==context['state']:return
  c.execute("""INSERT INTO knowledge_story_review VALUES(?,?,?,?) ON CONFLICT(story_id,review_token) DO UPDATE SET state=excluded.state,updated=excluded.updated""",(sid,review_token,action,now))
  c.execute("INSERT INTO knowledge_story_review_log(story_id,review_token,action,doc_id,observed) VALUES(?,?,?,'',?)",(sid,review_token,action,now))

def knowledge_story_desk(c,now):
 peer=_model_official_peer(c)
 if peer is None:return []
 stories=[]
 for sid,name,last in c.execute("SELECT story_id,name,last_publication FROM knowledge_story_candidates WHERE peer=? AND state='proposed' ORDER BY last_publication DESC LIMIT 30",(peer,)):
  members=[];excluded_members=[];types=set();current=0;legacy=0;distinct=set();review=knowledge_story_review_context(c,sid,now)
  rows=c.execute("""SELECT d.doc_id,d.token,d.url,d.published,d.state,r.body_sha256
   FROM knowledge_story_members sm JOIN knowledge_documents d ON d.doc_id=sm.doc_id AND d.token=sm.token
   JOIN knowledge_revisions r ON r.doc_id=d.doc_id AND r.token=d.token
   WHERE sm.story_id=? AND d.state IN ('observed_current','legacy_snapshot') ORDER BY d.published,d.doc_id""",(sid,)).fetchall()
  for doc,token,url,ts,state,digest in rows:
   # Revalidate live token and source revision on read; do not trust a lagging
   # periodic knowledge sync after message edit/delete.
   mid=int(doc.rsplit(':',1)[-1])
   r=c.execute("SELECT m.text,l.revision,coalesce(l.deleted,0) FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=?",(peer,mid)).fetchone()
   if not r or r[2] or not isinstance(r[0],str):continue
   if knowledge_source_token(c,peer,mid,r[1],hashlib.sha256(r[0].encode()).hexdigest())!=token:continue
   if review and doc in review['excluded']:
    excluded_members.append(dict(doc_id=doc,url=url,published_at=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).isoformat()));continue
   if digest in distinct:continue
   distinct.add(digest)
   current+=state=='observed_current';legacy+=state=='legacy_snapshot'
   facts=[dict(kind=k,value=v,qualifier=q,start=a,end=b) for k,v,q,a,b in c.execute("SELECT kind,value,qualifier,start_offset,end_offset FROM knowledge_claims WHERE doc_id=? AND token=? AND kind<>'game_event_name' ORDER BY start_offset LIMIT 40",(doc,token))]
   for f in facts:
    if f['kind']=='video_pointer':f['index_state']=knowledge_video_pointer_state(c,f['value'],now)
   types.update(f['kind'] for f in facts if f['kind'] not in ('video_pointer','official_article_reference','official_post_reference','official_correction_reference'))
   members.append(dict(doc_id=doc,url=url,published_at=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).isoformat(),status=state,facts=facts))
  if not members:continue
  # Rank useful context separately from source certainty. No claim = name-only.
  score=min(100,15*len(types)+10*min(3,len(members)))
  stories.append(dict(title=name,story_id=sid,interest=score,current_sources=current,historical_sources=legacy,independent_origins=1,
   verification='official_statements_only' if current else 'historical_only',relation='native_promo_replies_proposed' if name.startswith('Промокод за уровень канала: ') else 'same_named_event_proposed',publication_ready=False,members=members,excluded_members=excluded_members,review_token=review['review_token'] if review else None,review_state=review['state'] if review else 'stale'))
 return sorted(stories,key=lambda x:(x['review_state']=='dismissed',x['review_state']!='interesting',-x['current_sources'],-x['interest'],x['title'].casefold()))[:10]

def knowledge_history_desk(c,query,now):
 # Search only retained public first-party event evidence. Never re-read mixed
 # private archive files, infer a live revision, or resurrect deleted bodies.
 if not isinstance(query,str) or len(query)>100:raise ValueError('history query')
 peer=_model_official_peer(c)
 if peer is None:return []
 q=' '.join(query.casefold().replace('ё','е').split())
 rows=c.execute("""SELECT story_id,name,state,last_publication,fingerprint FROM knowledge_story_candidates
 WHERE peer=? AND last_publication BETWEEN ? AND ? AND (?='' OR instr(name_key,?)>0)
 ORDER BY last_publication DESC LIMIT 20""",(peer,now-30*86400,now,q,q)).fetchall()
 out=[]
 for sid,name,state,last,fingerprint in rows:
  sources=[]
  for doc,token,url,ts,old_state,current_state in c.execute("""SELECT h.doc_id,h.token,d.url,d.published,h.source_state,d.state
    FROM knowledge_story_history h JOIN knowledge_documents d ON d.doc_id=h.doc_id
    WHERE h.story_id=? AND h.fingerprint=? AND d.peer=? AND d.state NOT IN ('withdrawn','proof_unavailable')
    ORDER BY d.published,d.doc_id LIMIT 15""",(sid,fingerprint,peer)):
   # Honor a new tombstone even before the next periodic index update.
   mid=int(doc.rsplit(':',1)[-1])
   tomb=c.execute("SELECT deleted FROM message_lifecycle WHERE chat=? AND id=?",(peer,mid)).fetchone()
   if tomb and tomb[0]:continue
   facts=[dict(kind=k,value=v,qualifier=q) for k,v,q in c.execute("SELECT kind,value,qualifier FROM knowledge_claims WHERE doc_id=? AND token=? AND kind<>'game_event_name' ORDER BY start_offset LIMIT 20",(doc,token))]
   sources.append(dict(url=url,published_at=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).isoformat(),historical=True,prior_state=old_state,facts=facts))
  if sources:out.append(dict(title=name,story_id=sid,current_proposal=state=='proposed',sources=sources,publication_ready=False))
 return out

def official_story_reference_context(c,claims,timeline,now):
 # References in current first-party posts only. No independent origins,
 # no body fetch, no title/person similarity, no automatic change of outcome.
 articles=[];corrections=[];seen=set();by_url={m['source_url']:m for m in timeline}
 for f in claims:
  if not f['current'] or f['kind'] not in ('official_article_reference','official_correction_reference'):continue
  url=f['value'];key=(f['kind'],f['source_url'],url)
  if key in seen or len(seen)>=16:continue
  seen.add(key)
  if f['kind']=='official_article_reference':
   if ('official_help',url) not in official_direct_reference(url):continue
   match=re.search(r'/articles/([0-9]{6,20})-',url)
   known=official_help_packet(c,'official:'+match[1],now) if match else None
   if known and known['url']!=url:known=None
   articles.append(dict(ref=f['ref'],source_url=f['source_url'],target_url=url,status='indexed_current_card' if known else 'not_indexed_currently',
    card=dict(title=known['title'],effective_date=known['effective_date'],source_token=known['source_token'],source_revision=known['source_revision'],claim_count=len(known['claims']),historical_context_only=not known['recent_explicit_effective']) if known else None,
    independent_confirmation=False,publication_ready=False))
  else:
   if ('official_tg',url) not in official_direct_reference(url):continue
   prior=by_url.get(url)
   status='not_in_current_story' if not prior else 'chronology_mismatch' if prior['source_date']>=f['source_date'] else 'prior_legacy_snapshot' if prior['status']!='observed_current' else 'prior_current_snapshot'
   corrections.append(dict(ref=f['ref'],source_url=f['source_url'],target_url=url,status=status,linked_prior_refs=prior['refs'][:20] if prior and status=='prior_current_snapshot' else [],
    reported_correction=True,correction_resolved=False,independent_confirmation=False,publication_ready=False))
 return dict(articles=articles,corrections=corrections)

def editorial_story_packet(c,sid,now):
 # Immutable referenced evidence, not generated prose. A superseded or
 # excluded source can never silently be reused in a new review packet.
 review=knowledge_story_review_context(c,sid,now)
 if not review or review['state']=='dismissed':return None
 peer=_model_official_peer(c)
 story=c.execute("SELECT name,last_publication FROM knowledge_story_candidates WHERE story_id=? AND peer=? AND state='proposed'",(sid,peer)).fetchone()
 if not story or not now-7*86400<=story[1]<=now:return None
 rows=c.execute("""SELECT d.doc_id,d.token,d.url,d.published,d.state,r.body_sha256
 FROM knowledge_story_members sm JOIN knowledge_documents d ON d.doc_id=sm.doc_id AND d.token=sm.token
 JOIN knowledge_revisions r ON r.doc_id=d.doc_id AND r.token=d.token WHERE sm.story_id=? ORDER BY d.published,d.doc_id""",(sid,)).fetchall()
 if len(rows)>50:return None # fail closed, do not truncate a contradictory packet
 timeline=[];claims=[];used=set();current=[];rule_sets={};dates={};end_dates={}
 for doc,token,url,ts,state,digest in rows:
  if doc in review['excluded'] or digest in used:continue
  if not re.fullmatch(r'https://t\.me/arizona_rpcom/[1-9][0-9]{0,9}',url):continue
  used.add(digest)
  ids=[]
  for kind,value,qualifier,a,b in c.execute("SELECT kind,value,qualifier,start_offset,end_offset FROM knowledge_claims WHERE doc_id=? AND token=? AND kind<>'game_event_name' ORDER BY start_offset,end_offset,kind,value",(doc,token)):
   ref=hashlib.sha256(json.dumps([doc,token,kind,value,qualifier,a,b],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:24]
   f=dict(ref=ref,kind=kind,value=value,qualifier=qualifier,source_url=url,source_token=token,source_date=ts,offset=[a,b],current=state=='observed_current')
   claims.append(f);ids.append(ref)
   if not f['current']:continue
   current.append(ref)
   if kind=='bonus_rule':
    try:
     rule=json.loads(value);conditions=rule['conditions'];multiplier=rule['multiplier']
     if isinstance(conditions,dict) and conditions and type(multiplier) is int:
      key=json.dumps(conditions,sort_keys=True,separators=(',',':'))
      rule_sets.setdefault(key,{}).setdefault(multiplier,[]).append(ref)
    except (ValueError,TypeError,KeyError):pass
   if kind=='announced_start_date' and qualifier=='explicit_year':
    dates.setdefault(value,[]).append(ref)
   if kind=='announced_end_date' and qualifier=='explicit_year':end_dates.setdefault(value,[]).append(ref)
  entry=dict(source_url=url,source_token=token,source_date=ts,status=state,refs=ids)
  if story[0].startswith('Промокод за уровень канала: ') and state=='observed_current':
   mid=int(doc.rsplit(':',1)[-1]);r=c.execute('SELECT revision FROM message_lifecycle WHERE chat=? AND id=? AND deleted=0',(peer,mid)).fetchone()
   parent=knowledge_reply_parent(c,peer,mid,r[0],digest) if r else 0
   if parent:entry['native_reply_to']='https://t.me/arizona_rpcom/'+str(parent)
  timeline.append(entry)
 if not timeline:return None
 references=official_story_reference_context(c,claims,timeline,now)
 conflicts=[]
 for group in rule_sets.values():
  if len(group)>1:conflicts.append(dict(kind='same_condition_different_multiplier',refs=[r for refs in group.values() for r in refs]))
 if len(dates)>1:conflicts.append(dict(kind='multiple_explicit_start_dates',refs=[r for refs in dates.values() for r in refs]))
 if len(end_dates)>1:conflicts.append(dict(kind='multiple_explicit_end_dates',refs=[r for refs in end_dates.values() for r in refs]))
 if len(dates)==len(end_dates)==1 and next(iter(dates))>next(iter(end_dates)):conflicts.append(dict(kind='end_precedes_start',refs=[r for mapping in (dates,end_dates) for refs in mapping.values() for r in refs]))
 substantive=[f['ref'] for f in claims if f['current'] and f['kind'] in ('bonus_rule','announced_start_date','announced_end_date','reward_vehicle_mentioned')]
 promo=None
 if story[0].startswith('Промокод за уровень канала: '):
  teasers=[f for f in claims if f['kind']=='channel_promo_teaser_level']
  releases=[f for f in claims if f['kind']=='promo_code_issued']
  codes={f['value'] for f in releases}
  if len(codes)>1:conflicts.append(dict(kind='multiple_promo_codes',refs=[f['ref'] for f in releases]))
  promo=dict(stage='conflict' if len(codes)>1 else 'reported_issued' if len(codes)==1 and teasers and releases else 'pending' if teasers else 'unresolved',
   teaser_refs=[f['ref'] for f in teasers],release_refs=[f['ref'] for f in releases],validity='unknown')
 missing=[]
 if promo:
  missing.append('promo_validity_not_established')
  if promo['stage'] in ('pending','unresolved'):missing.append('promo_release_not_established')
 if not current:missing.append('no_current_evidence')
 if not substantive and not promo:missing.append('no_explicit_event_rule_or_date')
 if conflicts:missing.append('resolve_conflicting_statements')
 missing.append('independent_confirmation_not_established')
 return dict(method='event_evidence_packet_v1',story_id=sid,title=story[0],review_token=review['review_token'],timeline=timeline,claims=claims,
  current_refs=current,substantive_refs=substantive,conflicts=conflicts,missing=missing,independent_origins=1,promo=promo,
  video_pointers=youtube_official_pointer_rows(c,[x['source_url'] for x in timeline if x['status']=='observed_current'],now),official_reference_context=references,model_eligible=bool(substantive and not conflicts and not promo),publication_ready=False)

def editorial_packet_plan_validate(packet,plan):
 # A model may choose an angle and order already-given evidence. It cannot
 # create factual prose, remove unresolved conflict, or claim publication.
 if not isinstance(packet,dict) or not packet.get('model_eligible') or packet.get('conflicts'):return False
 if not isinstance(plan,dict) or set(plan)!={'angle','refs','missing'}:return False
 if plan['angle'] not in ('event_launch','event_end','event_rules','announced_reward'):return False
 refs=plan['refs'];missing=plan['missing']
 if not isinstance(refs,list) or not 1<=len(refs)<=12 or not all(isinstance(r,str) for r in refs) or len(set(refs))!=len(refs):return False
 if not isinstance(missing,list) or not all(isinstance(x,str) for x in missing) or len(set(missing))!=len(missing) or set(missing)!=set(packet['missing']):return False
 current={f['ref']:f for f in packet['claims'] if f['current']}
 if any(r not in current for r in refs):return False
 chosen=[current[r] for r in refs]
 # Explicit date, rule or reward is required for the corresponding angle.
 kind={'event_launch':'announced_start_date','event_end':'announced_end_date','event_rules':'bonus_rule','announced_reward':'reward_vehicle_mentioned'}[plan['angle']]
 if not any(f['kind']==kind for f in chosen):return False
 # Every evidence claim stays in publication chronology. No unscoped number
 # mentions presented as verified bonus or event date.
 if any(f['kind'] not in ('announced_start_date','announced_end_date','bonus_rule','reward_vehicle_mentioned','video_pointer') for f in chosen):return False
 return all(a['source_date']<=b['source_date'] for a,b in zip(chosen,chosen[1:]))

def editorial_packet_local_plan(packet):
 if not packet.get('model_eligible'):return None
 kinds={'announced_start_date':'event_launch','announced_end_date':'event_end','bonus_rule':'event_rules','reward_vehicle_mentioned':'announced_reward'}
 chosen=[f for f in packet['claims'] if f['current'] and f['kind'] in kinds][:12]
 if not chosen:return None
 plan=dict(angle=kinds[chosen[0]['kind']],refs=[f['ref'] for f in chosen],missing=packet['missing'])
 return plan if editorial_packet_plan_validate(packet,plan) else None

def editorial_rank_lane(rows,limit=10):
 # Reserve one slot per actual evidence category; then fill by interest.
 # Stable tie-breaks, no duplicate stories, no lower standard of evidence.
 ordered=sorted(rows,key=lambda x:-x['interest'])
 distinct=[];seen=set()
 for row in ordered:
  if row['href'] not in seen:
   seen.add(row['href']);distinct.append(row)
 first=[];remaining=[];kinds=set()
 for row in distinct:
  if row['kind'] not in kinds:
   first.append(row);kinds.add(row['kind'])
  else:remaining.append(row)
 chosen=(first+remaining)[:limit]
 return sorted(chosen,key=lambda x:-x['interest'])

def editorial_newsdesk_read(c,now,query=''):
 if not isinstance(query,str) or len(query)>100:raise ValueError('query')
 concrete,reasons=editorial_concrete_summary(c,now)
 proposals=knowledge_story_desk(c,now)
 primary=[];research=[]
 for story in proposals:
  if story['review_state']=='dismissed':continue
  current_facts=sum(sum(f['kind'] not in ('video_pointer','official_article_reference','official_post_reference','official_correction_reference') for f in x['facts']) for x in story['members'] if x['status']=='observed_current')
  packet=editorial_story_packet(c,story['story_id'],now) if current_facts else None
  eligible=bool(packet and packet['model_eligible'] and current_facts>=2)
  reason='current_named_statement' if eligible else 'conflicting_official_statements' if packet and packet['conflicts'] else 'promo_source_history' if packet and packet.get('promo') else 'historical_or_insufficient_current'
  bucket=primary if eligible else research
  bucket.append(dict(kind='official_story',title=story['title'],interest=story['interest'],source_count=len(story['members']),
   current_facts=current_facts,legacy_sources=story['historical_sources'],verification=story['verification'],review_state=story['review_state'],
   members=story['members'],href='/editorial-story?'+urllib.parse.urlencode(dict(id=story['story_id'])),reason=reason,
   publication_ready=False))
 # Old gate selects exact dated source evidence, not title metadata. Distinct
 # current evidence and typed facts from the ingest path can also merit research.
 editorial_basis_register(c,now)
 rows=c.execute(EDITORIAL_SOURCE_CTE+""" SELECT event_id,revision,kind,title,scope,verification,basis FROM (
 SELECT eligible.*,row_number() OVER (PARTITION BY kind ORDER BY basis DESC,event_id) AS category_rank FROM (
 SELECT e.event_id,e.revision,e.kind,e.title,e.scope,e.verification,
  """+EDITORIAL_BASIS_TS+""" AS basis FROM editorial_events e LEFT JOIN editorial_review r ON r.event_id=e.event_id
  LEFT JOIN sources m ON m.event_id=e.event_id WHERE """+EDITORIAL_CONCRETE+"""
 ) eligible) WHERE category_rank<=20 ORDER BY basis DESC,event_id LIMIT 100""").fetchall()
 def review_if_disputed(item,case):
  if not case or not case['outcome_conflict']:return False
  item.update(reason='complaint_review_required',verification='conflict',facts=[])
  research.append(item)
  return True
 picked=set()
 for eid,rev,kind,title,scope,verification,basis in rows:
  if not editorial_event_id_valid(eid):continue
  picked.add(eid)
  item=dict(kind=kind,title=title,scope=scope or None,verification=verification,
   interest=70 if kind in ('auction','official_update') else 55,source_count=None,source_date=datetime.datetime.fromtimestamp(basis,datetime.timezone.utc).isoformat(),
   href='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev)),reason='dated_direct_evidence_review_authority',publication_ready=False)
  if kind=='complaint' and review_if_disputed(item,forum_case_timeline(c,eid,now)):continue
  primary.append(item)
 help_ids=c.execute("""SELECT e.event_id,e.revision FROM editorial_events e JOIN official_help_evidence h ON e.event_id='official:'||h.article_id
  JOIN external_entries x ON x.provider='official_help' AND x.remote_id=h.article_id AND x.revision=h.revision
  LEFT JOIN editorial_review r ON r.event_id=e.event_id
  WHERE h.effective_date<>'' AND e.verification NOT IN ('unavailable','conflict') AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed'
  AND NOT EXISTS(SELECT 1 FROM editorial_dirty w WHERE w.event_id=e.event_id)
  GROUP BY e.event_id,e.revision ORDER BY max(h.effective_date) DESC LIMIT 30""").fetchall()
 for eid,rev in help_ids:
  if eid in picked:continue
  packet=official_help_packet(c,eid,now)
  if not packet or not packet['recent_explicit_effective']:continue
  picked.add(eid)
  primary.append(dict(kind='official_update',title=packet['title'],verification='official_statement',interest=80,source_count=1,source_date=packet['effective_date'],
   reason='official_card_effective_date',href='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev)),publication_ready=False))
 auctions=c.execute("""SELECT DISTINCT e.event_id,e.revision,e.title,e.scope,a.post_date FROM auction_result_evidence v
 JOIN auction_checks a ON a.post_id=v.post_id AND a.revision=v.revision
 JOIN editorial_events e ON e.event_id='forum:'||a.thread_id AND e.kind='auction'
 LEFT JOIN editorial_review r ON r.event_id=e.event_id
 WHERE v.representation='both_agree' AND a.state IN ('agreement','partial') AND a.closed=1
  AND e.verification NOT IN ('unavailable','conflict') AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed'
  AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
 ORDER BY a.post_date DESC LIMIT 30""").fetchall()
 for eid,rev,title,scope,date in auctions:
  if eid in picked or not editorial_event_id_valid(eid):continue
  packet=auction_editorial_packet(c,eid,now)
  if not packet or not packet['complete_fields']:continue
  picked.add(eid)
  research.append(dict(kind='auction',title=title,scope=scope or None,verification='source_words_only',interest=80,source_count=1,
   source_date=date,href='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev)),reason='auction_direct_fields_observed',publication_ready=False))
 opens=c.execute("""SELECT d.thread_id,e.revision,e.title,e.scope FROM forum_details d JOIN editorial_events e ON e.event_id='forum:'||d.thread_id AND e.kind='auction'
  LEFT JOIN editorial_review r ON r.event_id=e.event_id
  WHERE (d.status='Открыта' OR d.status LIKE 'Открыта · %') AND e.verification NOT IN ('unavailable','conflict') AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed'
  AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
  ORDER BY d.updated DESC LIMIT 30""").fetchall()
 for tid,rev,title,scope in opens:
  eid='forum:'+tid
  if eid in picked:continue
  opening=auction_opening_statement(c,eid,now)
  if not opening or not opening['terms'] or opening['thread_state']!='open':continue
  picked.add(eid)
  research.append(dict(kind='auction',title=title,scope=scope or None,verification='source_words_only',interest=74,source_count=1,facts=opening['terms'],source_date=opening['source_date'],href='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev)),reason='auction_opening_terms_observed',publication_ready=False))
 closed=c.execute("""SELECT d.thread_id,e.revision,e.title,e.scope,d.reply_date,d.reply_url FROM forum_details d
  JOIN external_entries x ON x.provider=d.provider AND x.remote_id=d.thread_id AND x.revision=d.revision
  JOIN external_sources z ON z.id=d.source_id AND z.enabled=1 JOIN editorial_events e ON e.event_id='forum:'||d.thread_id
  LEFT JOIN editorial_review r ON r.event_id=e.event_id
  WHERE d.phase='done' AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %')
  AND e.kind='complaint' AND e.verification NOT IN ('unavailable','conflict') AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed'
  AND NOT EXISTS(SELECT 1 FROM editorial_dirty w WHERE w.event_id=e.event_id)
  AND d.original_id<>d.post_id AND d.reply_url='https://forum.arizona-rp.com/threads/'||d.thread_id||'/post-'||d.post_id
  ORDER BY d.reply_date DESC LIMIT 30""").fetchall()
 closed_only=[]
 for tid,rev,title,scope,date,url in closed:
  eid='forum:'+tid
  if eid in picked or not editorial_event_id_valid(eid) or not now-7*86400<=editorial_basis_stamp(date,'complaint',now)<=now:continue
  picked.add(eid)
  case=forum_case_timeline(c,eid,now);packet=forum_case_editorial_packet(case,now)
  chosen=next((x for x in case['posts'] if x['selected_reply']),None) if case else None
  band=forum_closed_content_band(chosen['shape'],chosen['status_crosscheck'],chosen['comparison'],[(f['kind'],f['value']) for f in chosen['facts']]) if chosen else 'legacy_not_reobserved'
  filler_interest={'legacy_not_reobserved':30,'uncertain_representation':22,'no_known_statement':16,'literal_context_only':24,'formal_closure_only':4}.get(band,18)
  row=dict(kind='complaint',title=title,scope=scope or None,verification='source_words_only' if packet else 'closed_verdict_unknown',interest=packet['interest'] if packet else filler_interest,source_count=1,
   source_date=date,href='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev)),reason='closed_case_with_substantive_statement' if packet else 'closed_reply_needs_automatic_verdict',publication_ready=False)
  if review_if_disputed(row,case):continue
  if packet:
   row['facts']=[dict(kind=f['kind'],value=f['value']) for f in packet['claims'] if f['role']=='reply_statement'][:5]
   research.append(row)
  else:closed_only.append(row)
 research.extend(sorted(closed_only,key=lambda x:-x['interest'])[:3])
 # Typed statements from current thread/post observations only. Never treat
 # unrecognized generic metadata or a title alone as a news candidate.
 tids=c.execute("""SELECT DISTINCT o.thread_id FROM knowledge_forum_observations o
  JOIN knowledge_forum_facts f ON f.token=o.token
  WHERE o.observed>=? ORDER BY o.observed DESC LIMIT 30""",(now-7*86400,)).fetchall()
 for tid, in tids:
  eid='forum:'+tid
  if eid in picked:continue
  row=c.execute("""SELECT e.revision,e.kind,e.title,e.scope,e.verification FROM editorial_events e LEFT JOIN editorial_review r ON r.event_id=e.event_id
  WHERE e.event_id=? AND e.verification NOT IN ('unavailable','conflict') AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed' AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)""",(eid,)).fetchone()
  if not row:continue
  current=knowledge_forum_current(c,eid);facts=[f for x in current for f in x['facts'] if not (f['kind']=='administrative_statement_mentioned' and f['value'] in ('review_closed','procedural_review'))]
  if not facts:continue
  rev,kind,title,scope,verification=row
  item=dict(kind=kind,title=title,scope=scope or None,verification='source_words_only',interest=min(65,20+10*len({f['kind'] for f in facts})),
   source_count=len(current),facts=facts[:10],href='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev)),reason='literal_statement_no_authority',publication_ready=False)
  if kind=='complaint' and review_if_disputed(item,forum_case_timeline(c,eid,now)):continue
  research.append(item)
 from collections import Counter
 candidate_counts={lane:dict(Counter(x['kind'] for x in rows)) for lane,rows in (('primary',primary),('research',research))}
 primary=editorial_rank_lane(primary)
 research=editorial_rank_lane(research)
 return dict(primary=primary,research=research,video_leads=video_priority_shortlist_read(c,now),history=knowledge_history_desk(c,query,now),official_history=official_help_history_read(c,query,now),history_query=query,
  candidate_counts=candidate_counts,legacy_gate_reasons=reasons,legacy_ready=sum(concrete.values()),publication_ready=False,method='source_backed_newsdesk_v1')

def knowledge_official_summary(c):
 return dict(documents=dict(c.execute('SELECT state,count(*) FROM knowledge_documents GROUP BY state')),
  revisions=c.execute('SELECT count(*) FROM knowledge_revisions').fetchone()[0],
  claims=dict(c.execute('SELECT kind,count(*) FROM knowledge_claims GROUP BY kind')),
  current_claims=c.execute("SELECT count(*) FROM knowledge_claims k JOIN knowledge_documents d ON d.doc_id=k.doc_id AND d.token=k.token WHERE d.state='observed_current'").fetchone()[0],
  legacy_claims=c.execute("SELECT count(*) FROM knowledge_claims k JOIN knowledge_documents d ON d.doc_id=k.doc_id AND d.token=k.token WHERE d.state='legacy_snapshot'").fetchone()[0])

def editorial_official_tg_desk(c,now,days=3,topic='all',page=1,include_items=True):
 if days not in (1,3,7) or topic not in ('all','other',*EDITORIAL_OFFICIAL_TG_TOPICS) or type(page) is not int or not 1<=page<=100000:raise ValueError('bad official desk filter')
 handle=EDITORIAL_OFFICIAL_TG_HANDLE
 peer,reason=editorial_official_tg_availability(c)
 proof=c.execute('SELECT proof FROM official_tg_identity WHERE handle=?',(handle,)).fetchone() if peer is not None else None
 proof_kind=proof[0] if proof and proof[0] in ('primary','active_alias') else 'legacy_primary' if peer is not None else None
 observed=c.execute('SELECT proof FROM official_tg_identity WHERE handle=?',(handle,)).fetchone()
 observation_recorded=bool(observed)
 empty=dict(available=peer is not None,availability_reason=reason,proof_kind=proof_kind,observation_recorded=observation_recorded,window_days=days,hot_retention_days=TG_HOT_RETENTION_DAYS,window_partial=days>TG_HOT_RETENTION_DAYS,scanned=0,unique=0,duplicates=0,topics={},truncated=False,total=0,page=1,filter=topic,items=[],publication_ready=False,human_review_required=True)
 empty['model_lifecycle']=official_model_lifecycle_summary(c,peer,now)
 if peer is None:return empty
 # Bounded by one observed public source and seven-day window. Exact current
 # revision, tombstones removed. No original text copied to ledger or export.
 rows=c.execute("""SELECT m.id,m.ts,substr(m.text,1,16000),l.revision
 FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND coalesce(l.deleted,0)=0
 AND length(m.text) BETWEEN 1 AND 16000
 ORDER BY m.ts DESC,m.id DESC LIMIT 201""",(peer,now-days*86400,now)).fetchall()
 seen=set();counts={};items=[];duplicates=0
 for mid,ts,text,rev in rows[:200]:
  if type(mid) is not int or not 1<=mid<=2**31-1 or type(ts) is not int or (rev is not None and (type(rev) is not int or not 1<=rev<=2**31-1)) or not isinstance(text,str) or not text.strip():continue
  signature=hashlib.sha256(' '.join(text.casefold().split()).encode()).digest()
  if signature in seen:duplicates+=1;continue
  seen.add(signature);tags=editorial_official_tg_tags(text)
  for tag in tags:counts[tag]=counts.get(tag,0)+1
  if topic!='all' and topic not in tags:continue
  if include_items:
   digest=hashlib.sha256(text.encode()).hexdigest()
   token=knowledge_source_token(c,peer,mid,rev,digest)
   doc=f'official_tg:{-peer}:{mid}'
   facts=c.execute("SELECT kind,value,qualifier,start_offset,end_offset FROM knowledge_claims WHERE doc_id=? AND token=? ORDER BY start_offset LIMIT 60",(doc,token)).fetchall()
   normalized=[dict(kind=k,value=v,qualifier=q,start=a,end=b) for k,v,q,a,b in facts]
   for f in normalized:
    if f['kind']=='video_pointer':f['index_state']=knowledge_video_pointer_state(c,f['value'],now)
   items.append(dict(url='https://t.me/'+handle+'/'+str(mid),publication_date=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).isoformat(),revision=rev,lifecycle='proof_unavailable' if proof_kind=='legacy_primary' else 'observed_current' if rev is not None else 'legacy_snapshot',topics=tags,teaser=editorial_official_tg_teaser(text),facts=normalized))
 count=len(items) if include_items else len(seen) if topic=='all' else counts.get(topic,0)
 page=min(page,max(1,(count+29)//30))
 return {**empty,'scanned':min(200,len(rows)),'unique':len(seen),'duplicates':duplicates,'topics':counts,'truncated':len(rows)>200,'total':count,'page':page,'items':items[(page-1)*30:page*30] if include_items else []}

def editorial_tg_current(c,handle,peer,mid,now):
 if editorial_tg_public_peer(c,handle)!=peer:return None
 if handle==EDITORIAL_OFFICIAL_TG_HANDLE:
  if _model_official_peer(c)!=peer:return None
  if not c.execute('SELECT 1 FROM message_lifecycle WHERE chat=? AND id=? AND deleted=0',(peer,mid)).fetchone():return None
 row=c.execute("""SELECT m.ts,coalesce(l.revision,1) FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
  WHERE m.chat=? AND m.id=? AND coalesce(l.deleted,0)=0""",(peer,mid)).fetchone()
 if not row or type(row[1]) is not int or not 1<=row[1]<=2**31-1 or type(row[0]) is not int or not 0<row[0]<=now+3600:return None
 try:date=datetime.datetime.fromtimestamp(row[0],datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
 except (ValueError,OverflowError,OSError):return None
 return row[1],date
def editorial_tg_add(eid,revision,url,confirmed,seen_revision=None):
 if confirmed is not True or not editorial_event_id_valid(eid) or type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError('manual confirmation required')
 handle,mid=editorial_tg_url(url);now=int(time.time())
 with db() as c:
  c.execute('BEGIN IMMEDIATE');editorial_current_for_relation(c,eid,revision)
  peer=editorial_tg_public_peer(c,handle)
  current=editorial_tg_current(c,handle,peer,mid,now) if peer is not None else None
  if current is None:raise ValueError('public post unavailable in local hot collection')
  if seen_revision is not None and (type(seen_revision) is not int or seen_revision!=current[0]):raise ValueError('message changed, verify again')
  old=c.execute('SELECT event_revision,message_revision,handle FROM editorial_tg_pointers WHERE event_id=? AND peer=? AND message_id=?',(eid,peer,mid)).fetchone()
  if old==(revision,current[0],handle):return
  if not old and c.execute('SELECT count(*) FROM editorial_tg_pointers WHERE event_id=?',(eid,)).fetchone()[0]>=20:raise ValueError('pointer limit')
  c.execute("""INSERT INTO editorial_tg_pointers VALUES(?,?,?,?,?,?,?) ON CONFLICT(event_id,peer,message_id) DO UPDATE SET
   event_revision=excluded.event_revision,message_revision=excluded.message_revision,handle=excluded.handle,created=excluded.created""",(eid,peer,mid,revision,current[0],handle,now))
def editorial_tg_choose(url,query):
 handle,mid=editorial_tg_url(url)
 if not isinstance(query,str) or len(query)>120:raise ValueError('query')
 query=query.strip();now=int(time.time())
 with db() as c:
  c.execute('BEGIN')
  peer=editorial_tg_public_peer(c,handle);current=editorial_tg_current(c,handle,peer,mid,now) if peer is not None else None
  if current is None:raise ValueError('public post unavailable')
  candidates=[]
  if len(query)>=3:
   needle=query.casefold();c.create_function('casefold',1,lambda v:(v or '').casefold(),deterministic=True)
   rows=c.execute("""SELECT e.event_id,e.revision,e.kind,e.title,e.scope,e.verification FROM editorial_events e
    WHERE e.verification<>'unavailable' AND NOT EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)
     AND (instr(casefold(e.title),?)>0 OR instr(casefold(e.event_id),?)>0)
    ORDER BY (casefold(e.event_id)=?) DESC,e.updated DESC,e.event_id LIMIT 20""",(needle,needle,needle)).fetchall()
   for row in rows:
    try:editorial_current_for_relation(c,row[0],row[1])
    except ValueError:continue
    candidates.append(dict(event_id=row[0],revision=row[1],kind=row[2],title_as_source_label=row[3],scope=row[4],verification=row[5]))
    if len(candidates)>=10:break
  return dict(url='https://t.me/'+handle+'/'+str(mid),publication_date=current[1],message_revision=current[0],query=query,candidates=candidates)
EDITORIAL_FORUM_LINK_URL = re.compile(r'(?<![A-Za-z0-9_@/.=?&%+-])https://forum\.arizona-rp\.com/(?:threads|posts)/[^\s<>"\'\[\](){},;]{1,512}', re.I)
EDITORIAL_FORUM_LINK_THREAD = re.compile(r'/threads/(?:[A-Za-z0-9_%.-]{1,240}\.)?([1-9][0-9]{0,19})(?:/(?:post-([1-9][0-9]{0,19})/?|page-[1-9][0-9]{0,5}/?)?)?')
EDITORIAL_FORUM_LINK_FRAGMENT = re.compile(r'post-([1-9][0-9]{0,19})')
EDITORIAL_FORUM_LINK_POST = re.compile(r'/posts/([1-9][0-9]{0,19})/?')
def editorial_forum_references(text):
    if not isinstance(text,str):return set()
    out=set()
    for match in EDITORIAL_FORUM_LINK_URL.finditer(text[:16000]):
        if len(text)>16000 and match.end()==16000:continue
        # A clipped / truncated token is not proven. Reject noncanonical host,
        # queries, redirector URLs, invalid percent encodings, mismatching post anchors.
        if len(match.group())>=len('https://forum.arizona-rp.com/threads/')+512:continue
        parsed=urllib.parse.urlsplit(match.group())
        if parsed.scheme!='https' or parsed.netloc.lower()!='forum.arizona-rp.com' or parsed.query:continue
        if re.search(r'%(?![0-9a-fA-F]{2})',parsed.path) or re.search(r'%2[fF]|%5[cC]|%00|%3[fF]|%23',parsed.path):continue
        direct=EDITORIAL_FORUM_LINK_POST.fullmatch(parsed.path.rstrip('.!?'))
        if direct:
            # The direct post URL alone carries no thread identity. Resolve it
            # only against a post ID already in the current event evidence.
            if parsed.fragment and parsed.fragment.rstrip('.!?')!='post-'+direct[1]:continue
            out.add((None,direct[1]))
            if len(out)>=20:break
            continue
        path=EDITORIAL_FORUM_LINK_THREAD.fullmatch(parsed.path.rstrip('.!?'))
        if not path:continue
        post_id=path[2]
        if parsed.fragment:
            fragment=EDITORIAL_FORUM_LINK_FRAGMENT.fullmatch(parsed.fragment.rstrip('.!?'))
            if not fragment or post_id and post_id!=fragment[1]:continue
            post_id=fragment[1]
        out.add((path[1],post_id))
        if len(out)>=20:break
    return out

OFFICIAL_DIRECT_LINK_RX=re.compile(r'(?<![A-Za-z0-9_@/.=?&%+-])https://(?:chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/|t\.me/(?:s/)?arizona_rpcom/)[^\s<>"\'\[\](){},;]{1,300}',re.I)
def official_direct_reference(text):
 if not isinstance(text,str):return []
 out=set()
 for match in OFFICIAL_DIRECT_LINK_RX.finditer(text[:16000]):
  if len(text)>16000 and match.end()==16000 or len(match.group())>=300:continue
  u=urllib.parse.urlsplit(match.group().rstrip('.!?'))
  if u.scheme!='https' or u.query or u.fragment:continue
  if u.netloc.lower()=='chatwoot.arizona-rp.com' and re.fullmatch(r'/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+',u.path):
   out.add(('official_help','https://chatwoot.arizona-rp.com'+u.path))
  elif u.netloc.lower()=='t.me':
   m=re.fullmatch(r'/(?:s/)?arizona_rpcom/([1-9][0-9]{0,9})/?',u.path)
   if m:out.add(('official_tg','https://t.me/arizona_rpcom/'+m[1]))
  if len(out)>=20:break
 return sorted(out)

def editorial_forum_match_known(text,event_id,known_post_ids):
    if not isinstance(event_id,str) or not re.fullmatch('forum:[1-9][0-9]{0,19}',event_id):return []
    known_post_ids={p for p in known_post_ids if isinstance(p,str) and re.fullmatch('[1-9][0-9]{0,19}',p)}
    thread=event_id.split(':',1)[1]
    matches=editorial_forum_references(text)
    result=[]
    for tid,pid in sorted(matches,key=lambda item:(item[0] or '',item[1] or '')):
        if tid is None:
            if pid not in known_post_ids:continue
            tid=thread
        if tid!=thread:continue
        result.append({'thread_id':tid,'post_id':pid if pid in known_post_ids else None,'kind':'same_known_post' if pid in known_post_ids else 'same_thread_reference','independent_confirmation':False})
    # canonical dedup, retains a thread-only citation alongside known explicit post
    return [dict(t) for t in {tuple(item.items()):None for item in result}]

EDITORIAL_TG_REFERENCE_LOCK=threading.Lock()
def editorial_tg_references(event_id,revision,now=None):
 if not EDITORIAL_TG_REFERENCE_LOCK.acquire(blocking=False):raise BlockingIOError('reference search busy')
 try:return editorial_tg_references_impl(event_id,revision,now)
 finally:EDITORIAL_TG_REFERENCE_LOCK.release()
def editorial_tg_references_impl(event_id,revision,now=None):
 if not isinstance(event_id,str) or not re.fullmatch(r'forum:[1-9][0-9]{0,19}',event_id) or type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError('forum event required')
 now=int(time.time()) if now is None else now
 if type(now) is not int:raise ValueError('clock')
 result=dict(event_id=event_id,revision=revision,candidates=[],channels=0,scanned=0,scan_limit=4000,per_channel_limits=True,window_days=30,reason=None,method='exact_forum_citation_local_v1',cost='0_API_calls',independent_confirmation=False,human_review_required=True)
 with db() as c:
  c.execute('BEGIN')
  try:editorial_current_for_relation(c,event_id,revision)
  except ValueError as exc:raise RuntimeError('event changed') from exc
  brief=editorial_brief_read(c,event_id,revision)
  result['title_as_source_label']=brief['headline_as_source_label']
  if not capacity() or not heavy_ok():
   result['reason']='resource_guard';return result
  known=set()
  for record in brief['source_records']:
   for url in (record.get('url'),record.get('reply_url')):
    m=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/'+event_id.split(':')[1]+r'/post-([1-9][0-9]{0,19})',url) if isinstance(url,str) else None
    if m:known.add(m[1])
  handles=editorial_observed_tg_handles(c,513)
  # No unbounded source fanout. Public policy is rechecked rather than inferred.
  peers=[]
  for handle in handles[:512]:
   peer=editorial_tg_public_peer(c,handle)
   if peer is not None:peers.append((handle,peer))
  result['channels']=len(peers);result['channels_truncated']=len(handles)>512
  if not peers:
   result['reason']='no_eligible_channels';return result
  per,extra=divmod(result['scan_limit'],len(peers));out=[]
  linked={x['url'] for x in brief.get('telegram_pointers',[]) if x['current']}
  for i,(handle,peer) in enumerate(peers):
   batch=c.execute("""SELECT m.id,m.ts,substr(m.text,1,16001),coalesce(l.revision,1)
    FROM (SELECT id,chat,ts,text FROM messages WHERE chat=? ORDER BY id DESC LIMIT ?) m
    LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
    WHERE coalesce(l.deleted,0)=0 AND m.ts BETWEEN ? AND ?""",(peer,per+int(i<extra),max(1,now-30*86400),now+3600)).fetchall()
   result['scanned']+=len(batch)
   for mid,ts,body,rev in batch:
    matches=editorial_forum_match_known(body,event_id,known)
    if not matches:continue
    try:canonical='https://t.me/'+handle+'/'+str(mid);parsed=editorial_tg_url(canonical)
    except ValueError:continue
    if parsed!=(handle,mid) or type(rev) is not int or not 1<=rev<=2**31-1:continue
    if type(ts) is not int:continue
    try:date=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    except (ValueError,OverflowError,OSError):continue
    exact=sorted({match['post_id'] for match in matches if match['kind']=='same_known_post'})
    out.append(dict(url=canonical,publication_date=date,message_revision=rev,known_post_ids=exact,
     kind='same_known_post' if exact else 'same_thread_reference',already_linked=canonical in linked,independent_confirmation=False))
  out.sort(key=lambda r:(bool(r['known_post_ids']),r['publication_date'],r['url']),reverse=True)
  result['candidates']=out[:20];result['matches_truncated']=len(out)>20
 return result
EDITORIAL_TG_CROSSLINK_LOCK=threading.Lock()
def editorial_tg_crosslink_desk(now=None):
 if not EDITORIAL_TG_CROSSLINK_LOCK.acquire(blocking=False):return dict(channels=0,scanned=0,unversioned=0,unknown_threads=0,unresolved_direct_posts=0,duplicates=0,items=[],truncated=False,paused=True,publication_ready=False)
 try:return editorial_tg_crosslink_desk_impl(now)
 finally:EDITORIAL_TG_CROSSLINK_LOCK.release()

def editorial_tg_crosslink_desk_impl(now=None):
 # Global reverse lookup: exact forum URLs in current, permitted public
 # broadcasts, not fuzzy person/topic matching, no API calls or writes.
 now=int(time.time()) if now is None else now
 out=dict(channels=0,scanned=0,unversioned=0,unknown_threads=0,unresolved_direct_posts=0,duplicates=0,items=[],truncated=False,paused=False,publication_ready=False)
 if not heavy_ok():out['paused']=True;return out
 with db() as c:
  c.execute('BEGIN')
  peers={}
  for h in editorial_observed_tg_handles(c,513):
   peer=editorial_tg_public_peer(c,h)
   if peer is not None:peers.setdefault(peer,h)
  out['channels']=len(peers)
  if not peers:return out
  # Read only messages with a literal official forum URL, at most 1000.
  marks=','.join('?' for _ in peers)
  rows=c.execute(f"""SELECT m.chat,m.id,m.ts,substr(m.text,1,16001),l.revision FROM messages m
   LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
   WHERE m.chat IN ({marks}) AND m.ts BETWEEN ? AND ? AND coalesce(l.deleted,0)=0
   AND instr(lower(m.text),'https://forum.arizona-rp.com/')>0
   ORDER BY m.ts DESC,m.chat,m.id LIMIT 1001""",(*peers,now-3*86400,now)).fetchall()
  out['truncated']=len(rows)>1000;cache={};seen={};unknown=set()
  for peer,mid,ts,body,mrev in rows[:1000]:
   out['scanned']+=1
   matches=editorial_forum_references(body)
   if not matches:continue
   if type(mrev) is not int or not 1<=mrev<=2**31-1:out['unversioned']+=1;continue
   url='https://t.me/'+peers[peer]+'/'+str(mid)
   try:handle,checkmid=editorial_tg_url(url)
   except ValueError:continue
   if checkmid!=mid:continue
   sig=hashlib.sha256(' '.join(body.casefold().split()).encode()).digest()
   for tid,pid in sorted(matches,key=lambda x:(x[0] or '',x[1] or '')):
    if tid is None:out['unresolved_direct_posts']+=1;continue
    eid='forum:'+tid
    if eid not in cache:
     if len(cache)>=80:out['truncated']=True;continue
     row=c.execute('SELECT revision,title,verification FROM editorial_events WHERE event_id=?',(eid,)).fetchone()
     data=None
     if row:
      try:
       _,_,_,_,evidence=editorial_current_for_relation(c,eid,row[0])
       candidates=[];active=True
       for src in json.loads(evidence):
        x=c.execute("""SELECT 1 FROM external_entries x JOIN external_refs z ON z.provider=x.provider AND z.remote_id=x.remote_id JOIN external_sources s ON s.id=z.source_id AND s.provider=x.provider AND s.enabled=1
          WHERE x.provider=? AND x.remote_id=? AND x.url=? AND x.revision=? LIMIT 1""",(src['provider'],src['id'],src['url'],src['revision'])).fetchone()
        if not x:active=False;break
        for u in (src.get('url'),src.get('reply_url')):
         if isinstance(u,str):
          post=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/'+tid+r'/post-([1-9][0-9]{0,19})',u)
          if post:candidates.append(post[1])
       if active:data=(row[0],row[1],row[2],set(candidates))
      except (ValueError,TypeError,KeyError,sqlite3.Error):pass
     cache[eid]=data
    data=cache[eid]
    if not data:unknown.add(eid);continue
    known=pid is not None and pid in data[3];tag=(eid,sig)
    if tag in seen:
     out['duplicates']+=1
     if known:out['items'][seen[tag]]['kind']='same_known_post'
     continue
    if len(out['items'])>=60:out['truncated']=True;continue
    linked=c.execute('SELECT 1 FROM editorial_tg_pointers WHERE event_id=? AND peer=? AND message_id=? AND event_revision=? AND message_revision=?',(eid,peer,mid,data[0],mrev)).fetchone()
    seen[tag]=len(out['items'])
    out['items'].append(dict(event_id=eid,event_revision=data[0],title_as_source_label=data[1],verification=data[2],telegram_url=url,message_revision=mrev,publication_date=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),kind='same_known_post' if known else 'same_thread_reference',already_linked=bool(linked),independent_confirmation=False))
  out['unknown_threads']=len(unknown)
 out['items'].sort(key=lambda x:(x['kind']=='same_known_post',x['publication_date']),reverse=True)
 return out

def editorial_tg_feed_links(c,rows):
 # Rows come from an already rendered authenticated feed/radar, never fetch text here.
 # Bound work to 300 displayed messages and cache the public source gate per handle.
 now=int(time.time());links={};peers={}
 for peer,mid,user in rows[:300]:
  if not isinstance(user,str):continue
  try:handle,parsed=editorial_tg_url('https://t.me/'+user+'/'+str(mid))
  except ValueError:continue
  if handle not in peers:peers[handle]=editorial_tg_public_peer(c,handle)
  if peers[handle]!=peer:continue
  row=c.execute("""SELECT m.id FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
   WHERE m.chat=? AND m.id=? AND coalesce(l.deleted,0)=0 AND m.ts BETWEEN 1 AND ?""",(peer,mid,now+3600)).fetchone()
  if row:links[(peer,mid)]='/editorial-tg-choose?'+urllib.parse.urlencode(dict(url='https://t.me/'+handle+'/'+str(parsed)))
 return links
def editorial_tg_remove(eid,revision,url):
 if not editorial_event_id_valid(eid) or type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError('invalid event')
 handle,mid=editorial_tg_url(url)
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM editorial_events WHERE event_id=? AND revision=?',(eid,revision)).fetchone():raise ValueError('stale event')
  if not c.execute('DELETE FROM editorial_tg_pointers WHERE event_id=? AND handle=? AND message_id=?',(eid,handle,mid)).rowcount:raise ValueError('unknown pointer')
def editorial_tg_rows(c,eid,revision,now):
 result=[]
 for peer,mid,er,mr,handle in c.execute('SELECT peer,message_id,event_revision,message_revision,handle FROM editorial_tg_pointers WHERE event_id=? ORDER BY created DESC,handle,message_id LIMIT 20',(eid,)):
  url='https://t.me/'+handle+'/'+str(mid)
  try:
   if editorial_tg_url(url)!=(handle,mid):continue
  except ValueError:continue
  live=editorial_tg_current(c,handle,peer,mid,now) if er==revision else None
  current=live is not None and live[0]==mr
  # Stale references are only for management; brief JSON strips them.
  result.append(dict(url=url,message_revision=mr,event_revision=er,current=current,publication_date=live[1] if current else None))
 return result
def editorial_tg_packet(cards):
 groups={};truncated=False
 for card in cards:
  for row in card.pop('telegram_pointers',[]):
   if not row['current']:continue
   url=row['url'];key=(url,row['message_revision'])
   if key not in groups:
    if len(groups)>=30:truncated=True;continue
    groups[key]=dict(url=url,message_revision=row['message_revision'],publication_date=row['publication_date'],events=[],status='manual_reference_not_confirmation')
   groups[key]['events'].append(dict(event_id=card['event_id'],revision=card['revision']))
  card.pop('telegram_stale_count',None)
 return list(groups.values()),truncated

MANUAL_AUCTION_OUTCOMES=('result','cancelled','not_final','unavailable')
MANUAL_AUCTION_CURRENCIES=('SA$','VC$','AZ','BTC','game_dollar_unspecified','unknown')
def editorial_manual_auction_choices(eid,records):
 if not isinstance(eid,str) or not re.fullmatch(r'forum:[1-9][0-9]{0,19}',eid):return {}
 choices={}
 for record in records:
  for url in (record.get('url') if record.get('provider')=='forum_result' else None,record.get('reply_url')):
   match=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/'+eid.split(':')[1]+r'/post-([1-9][0-9]{0,19})',url) if isinstance(url,str) else None
   if match:choices[match[1]]=url
 return choices
def editorial_manual_auction_validate(outcome,alias,amount,currency,date,confirmed,authority,now):
 if confirmed is not True or type(authority) is not bool or outcome not in MANUAL_AUCTION_OUTCOMES or any(not isinstance(x,str) for x in (alias,amount,currency,date)):raise ValueError('manual check fields')
 if outcome in ('result','cancelled') and not authority:raise ValueError('authority check required')
 if outcome=='result':
  # Only the public in-game pseudonym and exact numeric game amount. No profile,
  # contact details, real identity, body, screenshot or free text fields.
  if not re.fullmatch(r'[A-Za-z0-9]{1,24}_[A-Za-z0-9_]{1,24}',alias) or len(alias)>36 or not re.fullmatch(r'[1-9][0-9]{0,17}',amount) or currency not in MANUAL_AUCTION_CURRENCIES:raise ValueError('final result fields')
 elif alias or amount or currency:raise ValueError('no outcome fields for non-result')
 if date:
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date):raise ValueError('date only')
  try:d=datetime.date.fromisoformat(date)
  except ValueError:raise ValueError('invalid date')
  if not datetime.date(2000,1,1)<=d<=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).date()+datetime.timedelta(days=1):raise ValueError('date range')
 if outcome=='unavailable' and (authority or date):raise ValueError('unavailable cannot prove role or date')
def editorial_manual_auction_rows(c,eid,revision,choices):
 current=[];stale=[]
 for pid,er,outcome,alias,amount,currency,date,authority in c.execute("""SELECT post_id,event_revision,outcome,public_game_alias,amount,currency,observed_date,authority_checked FROM editorial_manual_auction
  WHERE event_id=? ORDER BY created DESC,post_id LIMIT 10""",(eid,)):
  if er!=revision or pid not in choices:
   stale.append(dict(post_id=pid,event_revision=er));continue
  current.append(dict(post_id=pid,post_url=choices[pid],event_revision=er,outcome=outcome,public_game_alias=alias or None,amount=amount or None,currency=currency or None,observed_post_date=date or None,authority_checked_manually=bool(authority),status='manual_observation_not_confirmation'))
 return current,stale
def editorial_manual_auction_set(eid,revision,pid,outcome,alias,amount,currency,date,confirmed,authority):
 if not editorial_event_id_valid(eid) or type(revision) is not int or not 1<=revision<=2**31-1 or not isinstance(pid,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',pid):raise ValueError('event/post')
 now=int(time.time())
 editorial_manual_auction_validate(outcome,alias,amount,currency,date,confirmed,authority,now)
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  editorial_current_for_relation(c,eid,revision)
  brief=editorial_brief_read(c,eid,revision)
  if brief['kind']!='auction' or pid not in brief['manual_auction_choices']:raise ValueError('post not in current auction evidence')
  old=c.execute('SELECT 1 FROM editorial_manual_auction WHERE event_id=? AND post_id=?',(eid,pid)).fetchone()
  if not old and c.execute('SELECT count(*) FROM editorial_manual_auction WHERE event_id=?',(eid,)).fetchone()[0]>=10:raise ValueError('observation cap')
  c.execute("""INSERT INTO editorial_manual_auction VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(event_id,post_id) DO UPDATE SET
   event_revision=excluded.event_revision,outcome=excluded.outcome,public_game_alias=excluded.public_game_alias,amount=excluded.amount,
   currency=excluded.currency,observed_date=excluded.observed_date,authority_checked=excluded.authority_checked,created=excluded.created""",(eid,pid,revision,outcome,alias,amount,currency,date,int(authority),now))
def editorial_manual_auction_remove(eid,revision,pid):
 if not editorial_event_id_valid(eid) or type(revision) is not int or not 1<=revision<=2**31-1 or not isinstance(pid,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',pid):raise ValueError('event/post')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM editorial_events WHERE event_id=? AND revision=?',(eid,revision)).fetchone():raise ValueError('stale event')
  if not c.execute('DELETE FROM editorial_manual_auction WHERE event_id=? AND post_id=?',(eid,pid)).rowcount:raise ValueError('unknown observation')
MANUAL_COMPLAINT_OUTCOMES={'accepted','denied','partial','reopened','closed_unspecified','not_final','unavailable'}
MANUAL_COMPLAINT_AUTHORITY={'accepted','denied','partial','reopened'}
def editorial_manual_complaint_choices(c,eid,revision,evidence):
 # Exact current complaint detail reply only, from an enabled configured source.
 # The original submission is never a ruling. No arbitrary URL or ID entry.
 if not editorial_event_id_valid(eid) or not eid.startswith('forum:'):return {}
 tid=eid.split(':')[1];choices={}
 row=c.execute("""SELECT d.provider,d.revision,d.original_id,d.post_id,d.reply_url,d.source_id
  FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
  JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
  WHERE d.thread_id=? AND d.provider='forum_thread' AND d.phase='done'
  AND EXISTS(SELECT 1 FROM external_refs x WHERE x.source_id=d.source_id AND x.provider=d.provider AND x.remote_id=d.thread_id)""",(tid,)).fetchone()
 if not row:return choices
 provider,source_rev,orig,pid,url,sid=row
 if EXT_FORUM_CONFIG.get(sid,{}).get('kind')!='complaint' or not all(isinstance(v,str) and re.fullmatch('[1-9][0-9]{0,19}',v) for v in (orig,pid)) or orig==pid or url!=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}':return choices
 if any(isinstance(x,dict) and x.get('provider')==provider and x.get('id')==tid and x.get('revision')==source_rev and x.get('reply_url')==url and x.get('url')==f'https://forum.arizona-rp.com/threads/{tid}/' for x in evidence[:50]):
  choices[pid]=url
 return choices
def editorial_manual_complaint_validate(outcome,date,confirmed,authority,now):
 if confirmed is not True or type(authority) is not bool or not isinstance(outcome,str) or outcome not in MANUAL_COMPLAINT_OUTCOMES or not isinstance(date,str):raise ValueError('manual check fields')
 if outcome in MANUAL_COMPLAINT_AUTHORITY and not authority:raise ValueError('authority check required')
 if outcome=='unavailable' and (authority or date):raise ValueError('unavailable cannot prove role or date')
 if date:
  if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',date):raise ValueError('date only')
  try:d=datetime.date.fromisoformat(date)
  except ValueError:raise ValueError('invalid date')
  if not datetime.date(2000,1,1)<=d<=datetime.datetime.fromtimestamp(now,datetime.timezone.utc).date()+datetime.timedelta(days=1):raise ValueError('date range')
def editorial_manual_complaint_rows(c,eid,revision,choices):
 current=[];stale=[]
 for pid,er,outcome,date,authority in c.execute("""SELECT post_id,event_revision,outcome,observed_date,authority_checked FROM editorial_manual_complaint
  WHERE event_id=? ORDER BY created DESC,post_id LIMIT 10""",(eid,)):
  if er!=revision or pid not in choices:stale.append(dict(post_id=pid,event_revision=er));continue
  current.append(dict(post_id=pid,post_url=choices[pid],event_revision=er,outcome=outcome,observed_post_date=date or None,
   authority_checked_manually=bool(authority),status='manual_observation_not_confirmation'))
 return current,stale
def editorial_manual_complaint_set(eid,revision,pid,outcome,date,confirmed,authority):
 if not editorial_event_id_valid(eid) or type(revision) is not int or not 1<=revision<=2**31-1 or not isinstance(pid,str) or not re.fullmatch('[1-9][0-9]{0,19}',pid):raise ValueError('event/post')
 now=int(time.time());editorial_manual_complaint_validate(outcome,date,confirmed,authority,now)
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  kind,scope,verification,_,raw=editorial_current_for_relation(c,eid,revision)
  if kind!='complaint' or pid not in editorial_manual_complaint_choices(c,eid,revision,json.loads(raw)):raise ValueError('post not in current complaint evidence')
  old=c.execute('SELECT 1 FROM editorial_manual_complaint WHERE event_id=? AND post_id=?',(eid,pid)).fetchone()
  if not old and c.execute('SELECT count(*) FROM editorial_manual_complaint WHERE event_id=?',(eid,)).fetchone()[0]>=10:raise ValueError('observation cap')
  c.execute("""INSERT INTO editorial_manual_complaint VALUES(?,?,?,?,?,?,?) ON CONFLICT(event_id,post_id) DO UPDATE SET
   event_revision=excluded.event_revision,outcome=excluded.outcome,observed_date=excluded.observed_date,authority_checked=excluded.authority_checked,created=excluded.created""",
   (eid,pid,revision,outcome,date,int(authority),now))
def editorial_manual_complaint_remove(eid,revision,pid):
 if not editorial_event_id_valid(eid) or type(revision) is not int or not 1<=revision<=2**31-1 or not isinstance(pid,str) or not re.fullmatch('[1-9][0-9]{0,19}',pid):raise ValueError('event/post')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute("SELECT 1 FROM editorial_events WHERE event_id=? AND revision=? AND kind='complaint'",(eid,revision)).fetchone():raise ValueError('stale event')
  if not c.execute('DELETE FROM editorial_manual_complaint WHERE event_id=? AND post_id=?',(eid,pid)).rowcount:raise ValueError('unknown observation')
EDITORIAL_HISTORY_STATES={'needs_review','reply_available','same_post_agreement','conflict','official_reference','secondary_reference','unavailable'}
EDITORIAL_HISTORY_REPLY={x+' · требует проверки полномочий автора' for x in ('В тексте: аукцион завершён','В тексте: жалоба принята','В тексте: жалоба отклонена','В тексте: отказано','В тексте: одобрено')}|{'Решение не распознано · читать оригинал','Ответ не классифицирован'}
def editorial_history_snapshot(raw,event_id,now):
 # Whitelist structural evidence only; never export raw historical evidence,
 # original text, titles, profiles, amounts or a possibly stale link.
 try:items=json.loads(raw)
 except (TypeError,ValueError):return None
 if not isinstance(items,list) or len(items)>50:return None
 out={}
 for x in items:
  if not isinstance(x,dict):return None
  p,i,u=(x.get(k) for k in ('provider','id','url'))
  if not all(isinstance(v,str) for v in (p,i,u)) or len(i)>20 or len(u)>250 or editorial_identity(p,i,u)!=event_id:return None
  if p.startswith('forum_') and not re.fullmatch('[1-9][0-9]{0,19}',i):return None
  if (p,i) in out:return None
  rev=x.get('revision')
  if type(rev) is not int or not 1<=rev<=2**31-1:return None
  status=x.get('status');status='closed' if isinstance(status,str) and (status=='Закрыта' or status.startswith('Закрыта · ')) else 'open' if isinstance(status,str) and (status=='Открыта' or status.startswith('Открыта · ')) else None
  reply=x.get('reply_url');reply=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/'+re.escape(event_id.split(':',1)[1])+r'/post-([1-9][0-9]{0,19})',reply) if isinstance(reply,str) else None
  phase=x.get('phase');phase=phase if isinstance(phase,str) and phase in ('thread','posts','post','done') else None
  label=x.get('reply_label');label=label if isinstance(label,str) and label in EDITORIAL_HISTORY_REPLY else None
  check=x.get('check');check=check if isinstance(check,str) and check in ('agreement','partial','conflict','body_missing') else None
  count=x.get('direct_fields');count=count if type(count) is int and 0<=count<=3 else None
  closed=x.get('direct_closed');closed=closed if type(closed) is bool else None
  out[(p,i)]=dict(source_revision=rev,thread_status=status,reply_post_id=reply[1] if reply else None,reply_status=label,detail_phase=phase,reply_date=editorial_packet_date(x.get('reply_date'),now),
   outcome_check=check,outcome_field_count=count,outcome_closed=closed,outcome_date=editorial_packet_date(x.get('direct_date'),now))
 return out

def editorial_revision_changes(c,event_id,revision,current_state,current_raw,now):
 # Seven snapshots => at most six adjacent changes. Retained 30-day history
 # is evidence observation time, never an old source fact or event timestamp.
 rows=c.execute("SELECT revision,verification,evidence,observed FROM editorial_history WHERE event_id=? AND revision<=? ORDER BY revision DESC LIMIT 8",(event_id,revision)).fetchall()
 result=dict(kind='observed_evidence_changes_not_game_event_time',transitions=[],history_complete=False,limited=False,current_snapshot_matches=False)
 if not rows or rows[0][:3]!=(revision,current_state,current_raw):return result
 result['current_snapshot_matches']=True
 result['limited']=len(rows)>7
 rows=rows[:7]
 result['history_complete']=rows[-1][0]==1 and not result['limited']
 snaps=[]
 for rev,state,raw,observed in rows:
  if state not in EDITORIAL_HISTORY_STATES or type(observed) is not int or not 0<observed<=now:
   snaps.append((rev,None,None,None));result['history_complete']=False
  else:
   data=editorial_history_snapshot(raw,event_id,now)
   if data is None:result['history_complete']=False
   snaps.append((rev,state,data,observed))
 for newer,older in zip(snaps,snaps[1:]):
  nr,ns,ndata,observed=newer;orv,os,odata,_=older
  if nr!=orv+1 or ndata is None or odata is None:result['history_complete']=False;continue
  changes=[];added=set(ndata)-set(odata);removed=set(odata)-set(ndata)
  for key in sorted(added):changes.append(dict(provider=key[0],source_id=key[1],type='reference_added',fields={}))
  for key in sorted(removed):changes.append(dict(provider=key[0],source_id=key[1],type='reference_removed',fields={}))
  for key in sorted(set(ndata)&set(odata)):
   before,after=odata[key],ndata[key]
   fields={k:dict(before=before[k],after=after[k]) for k in before if before[k]!=after[k]}
   if fields:changes.append(dict(provider=key[0],source_id=key[1],type='metadata_changed',fields=fields))
  result['transitions'].append(dict(from_revision=orv,to_revision=nr,observed_at=observed,verification_before=os,verification_after=ns,
   changes=changes[:20],change_count=len(changes),truncated=len(changes)>20,other_metadata_changed=not changes and ns==os))
 return result

def editorial_brief(event_id, revision):
 # On-demand, local fact-check packet for an authenticated human. Not a publication,
 # not an LLM prompt, never reads raw messages or video/stream transcripts.
 if not isinstance(event_id,str) or not re.fullmatch(r'(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|arzhub:[0-9]{4}-[0-9]{2}-[0-9]{2})',event_id) or type(revision) is not int or not 1<=revision<=2**31-1:
  raise ValueError('bad event request')
 with db() as c:
  c.execute('BEGIN')
  brief=editorial_brief_read(c,event_id,revision)
  # Human-only historical view. The shared packet/model path deliberately calls
  # editorial_brief_read instead; no stale observation becomes current proof.
  if event_id.startswith('forum:') and brief['verification']!='unavailable':
   tid=event_id.split(':',1)[1]
   prior=c.execute("""SELECT h.source_token,h.observed,h.phase,h.status,h.reply_date,h.reply_url,h.reply_label,h.primary_shape
    FROM forum_detail_history h JOIN external_entries e ON e.provider=h.provider AND e.remote_id=h.thread_id
    WHERE h.thread_id=? AND h.source_token<e.revision ORDER BY h.recorded DESC,h.source_token DESC LIMIT 5""",(tid,)).fetchall()
   brief['prior_forum_observations']=[dict(source_revision=r[0],observed_at=r[1],phase=r[2],thread_status=r[3],reply_date=r[4],reply_url=r[5] if re.fullmatch(r'https://forum\.arizona-rp\.com/threads/'+tid+r'/post-[1-9][0-9]{0,19}',r[5] or '') else None,reply_label=r[6],primary_shape=r[7],current=False) for r in prior]
   brief['forum_recheck_pending']=bool(c.execute("SELECT 1 FROM forum_listing_versions WHERE thread_id=? AND pending_since>0 LIMIT 1",(tid,)).fetchone())
  if event_id.startswith('forum:') and brief['verification']!='unavailable':
   brief['forum_source_statements']=knowledge_forum_current(c,event_id)
   brief['forum_case_timeline']=forum_case_timeline(c,event_id,int(time.time()))
   brief['forum_editorial_packet']=forum_case_editorial_packet(brief['forum_case_timeline'],int(time.time())) if brief['kind']=='complaint' else None
   brief['auction_editorial_packet']=auction_editorial_packet(c,event_id,int(time.time())) if brief['kind']=='auction' else None
   brief['official_mechanic_context']=forum_official_mechanic_context(c,event_id,int(time.time()))
  if brief['kind']=='official_update' and brief['verification']!='unavailable':brief['official_help_packet']=official_help_packet(c,event_id,int(time.time()))
  brief['local_editorial_outline']=editorial_source_draft(brief,int(time.time()))
  return brief
EDITORIAL_DRAFT_ADMIN={
 'accepted_mentioned':'в ответе жалоба названа принятой','rejected_mentioned':'в ответе жалоба названа отклонённой',
 'denied_mentioned':'в ответе сформулирован отказ','approved_mentioned':'в ответе сформулировано одобрение',
 'penalty_correct':'в ответе наказание названо обоснованным','penalty_removed':'в ответе сказано о снятии наказания',
 'penalty_error':'в ответе наказание названо ошибочным','staff_action':'в ответе упомянуто действие в отношении администратора',
 'review_no_violation':'в ответе сказано, что нарушений не выявлено','partial':'в ответе сформулировано частичное решение'}
EDITORIAL_DRAFT_ACTIONS={'added':'добавление','fixed':'исправление','improved':'улучшение','increased':'повышение','decreased':'снижение','changed':'изменение'}
EDITORIAL_DRAFT_SUBJECTS={'sim_auction':'SIM-аукцион','item_market':'Item Market','interserver':'межсерверные перелёты','anticheat':'античит','battle_pass':'боевой пропуск','mining':'майнинг','family':'семьи','auction':'аукционы','transport':'транспорт','inventory':'предметы','market':'рынок','performance':'производительность','premium':'премиум','bonus':'бонусы','quest':'задания','snow':'снег','skin':'скины','bundle':'наборы','penalty':'наказания'}
def editorial_draft_amount(amount,currency):
 if not isinstance(amount,str) or not re.fullmatch(r'[1-9][0-9]{0,18}',amount):return None
 if currency not in ('SA$','VC$','AZ','currency_unspecified_dollar_symbol'):return None
 return format(int(amount),',').replace(',',' ')+(' $ (тип валюты не указан)' if currency=='currency_unspecified_dollar_symbol' else ' '+currency)

def editorial_draft_fact_text(kind,value):
 if not isinstance(value,str):return None
 if kind in ('outcome_phrase_mentioned','administrative_statement_mentioned'):return EDITORIAL_DRAFT_ADMIN.get(value)
 if kind in ('game_amount_mentioned','auction_start_bid_mentioned','auction_step_mentioned'):
  amount,sep,unit=value.partition(':');render=editorial_draft_amount(amount,unit)
  if render:return {'game_amount_mentioned':'упомянута игровая сумма: ','auction_start_bid_mentioned':'указана начальная ставка: ','auction_step_mentioned':'указан шаг ставки: '}[kind]+render
 if kind in ('auction_start_time_mentioned','auction_end_time_mentioned','auction_lot_object_mentioned','auction_round_mentioned') and os.environ.get('ARZPULSE_AUCTION_SCHEDULE_PREVIEW')=='local-db-fixture-v1':
  from cases.brief.auction_schedule import display
  return display(kind,value)
 if kind=='rule_reference_mentioned' and re.fullmatch(r'[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}',value):return 'упомянут пункт правил '+value
 if kind=='penalty_duration_mentioned':
  match=re.fullmatch(r'(ban|mute|jail|warn):([1-9][0-9]{0,5}):(days|hours|minutes)',value)
  if match:return 'упомянут срок '+{'ban':'блокировки','mute':'мута','jail':'деморгана','warn':'предупреждения'}[match[1]]+': '+match[2]+' '+{'days':'дн.','hours':'ч.','minutes':'мин.'}[match[3]]
 return None

def editorial_source_draft(brief,now):
 # Local, attributed human-review outline, no inference from titles, free-form
 # generated prose, identities, or historical claims. A source ref accompanies
 # every specific line. Not suitable for autonomous publication or voiceover.
 if brief.get('verification') in ('conflict','unavailable') or brief.get('forum_recheck_pending'):return None
 if brief.get('kind')=='complaint' and (brief.get('forum_case_timeline') or {}).get('outcome_conflict'):return None
 kind=brief.get('kind');facts=[];beats=[];missing=[]
 def add(section,text,url,token,date,key):
  if not isinstance(text,str) or not text or not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{64}',token):return
  if not isinstance(url,str) or not re.fullmatch(r'https://(?:forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-[1-9][0-9]{0,19}|chatwoot\.arizona-rp\.com/hc/arizona-rp/articles/[0-9]{6,20}-[A-Za-z0-9_-]+)',url):return
  ident=hashlib.sha256(json.dumps([token,key,url,section],ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()[:24]
  if any(x['ref']==ident or x['section']==section and x['attributed_text']==text for x in facts):return
  if len(facts)>=12 or sum(x['section']==section for x in facts)>=(8 if kind=='auction' and section=='opening' else 5):return
  facts.append(dict(ref=ident,section=section,attributed_text=text,source_url=url,source_token=token,source_date=date,date_kind='explicit_effective_date' if kind=='official_update' else 'source_post_date'))
 if kind=='complaint':
  packet=brief.get('forum_editorial_packet')
  if not packet or 'inconsistent_reply_statements' in packet['missing']:return None
  missing=list(packet['missing']);heading='Жалоба и наблюдавшийся ответ'
  for f in packet['claims']:
   section='original' if f['role']=='original_statement' else 'reply'
   text=editorial_draft_fact_text(f['kind'],f['value'])
   if text:add(section,('В исходном заявлении ' if section=='original' else 'В ответе ')+text.removeprefix('в ответе '),f['source_url'],f['source_token'],f['source_date'],f['ref'])
  full=any(x['section']=='original' for x in facts) and any(x['section']=='reply' for x in facts)
  labels={'original':'Что утверждалось в исходном сообщении','reply':'Что сказано в ответе'}
 elif kind=='auction':
  packet=brief.get('auction_editorial_packet')
  if not packet or packet['conflict']:return None
  missing=list(packet['missing']);heading='Условия и наблюдавшийся итог аукциона'
  opening=packet.get('opening')
  if opening:
   for f in opening['terms']:
    text=editorial_draft_fact_text(f['kind'],f['value'])
    if text:add('opening','В первом посте '+text,opening['source_url'],opening['source_token'],opening['source_date'],[f['kind'],f['value']])
  for f in packet['evidence']:
   if not f['complete_fields']:continue
   alias=f['game_alias'];amount=editorial_draft_amount(f['amount'],f['currency'] or 'currency_unspecified_dollar_symbol')
   if not amount or not isinstance(alias,str) or not re.fullmatch(AUCTION_GAME_ALIAS_RE,alias):continue
   add('result','В тексте поста назван победитель '+alias+'; указана ставка '+amount,f['source_url'],f['source_token'],f['source_date'],[alias,amount])
  full=packet['complete_fields'] and any(x['section']=='result' for x in facts) and 'currency_type_unspecified' not in missing
  labels={'opening':'Что указано в условиях','result':'Поля результата в источнике'}
 elif kind=='official_update':
  packet=brief.get('official_help_packet')
  if not packet or not packet['recent_explicit_effective']:return None
  heading='Что изменилось в официальном обновлении';missing=['publication_date_unknown','original_article_not_independently_checked']
  date=packet['effective_date']
  if not isinstance(date,str) or not re.fullmatch(r'20[0-9]{2}-[0-9]{2}-[0-9]{2}',date):return None
  add('date','В официальной карточке указана дата доступности: '+date,packet['url'],packet['source_token'],date,'effective_date')
  for f in packet['claims']:
   action=EDITORIAL_DRAFT_ACTIONS.get(f['action']);subjects=[EDITORIAL_DRAFT_SUBJECTS[x] for x in f['subjects'] if x in EDITORIAL_DRAFT_SUBJECTS]
   if not action or not subjects:continue
   text='Официальная карточка упоминает '+action+'; тема: '+', '.join(subjects)+'.'
   # Numeric mentions are not automatically assigned to one of several subjects.
   for n in f['numerics'][:2]:
    if type(n['value']) is int and 0<n['value']<=10**19 and n['unit'] in ('SA$','VC$','AZ','%') and n['qualifier'] in ('mentioned','upper_bound_mentioned'):
     text+=' В том же фрагменте указано '+('до ' if n['qualifier']=='upper_bound_mentioned' else '')+format(n['value'],',').replace(',',' ')+' '+n['unit']+'.'
   add('changes',text,packet['url'],packet['source_token'],date,f['source_hash'])
  full=any(x['section']=='changes' for x in facts)
  labels={'date':'Явно указанная дата доступности','changes':'Изменения и числовые сведения в карточке'}
 else:return None
 if not facts:return None
 for section,label in labels.items():
  refs=[f['ref'] for f in facts if f['section']==section]
  if refs:beats.append(dict(section=section,label=label,refs=refs))
 return dict(method='attributed_local_outline_v1',heading=heading,facts=facts,beats=beats,missing=missing,
  state='draft_for_review' if full else 'research_only',model_used=False,independent_confirmation=False,publication_ready=False)

def editorial_brief_read(c,event_id,revision):
 row=c.execute('SELECT kind,title,scope,verification,revision,evidence,updated FROM editorial_events WHERE event_id=?',(event_id,)).fetchone()
 if not row:raise KeyError('unknown event')
 kind,title,scope,verification,rev,raw,updated=row
 if rev!=revision or c.execute('SELECT 1 FROM editorial_dirty WHERE event_id=?',(event_id,)).fetchone():raise RuntimeError('event stale or awaiting verification')
 evidence=json.loads(raw)
 if not isinstance(evidence,list) or len(evidence)>500:raise RuntimeError('invalid evidence')
 records=[]
 for e in evidence[:50]:
  if not isinstance(e,dict) or any(not isinstance(e.get(k),str) for k in ('provider','id','url')) or editorial_identity(e['provider'],e['id'],e['url'])!=event_id:continue
  source=c.execute('SELECT revision,published_label,first_seen,title FROM external_entries WHERE provider=? AND remote_id=?',(e['provider'],e['id'])).fetchone()
  if not source or source[0]!=e.get('revision'):raise RuntimeError('source changed')
  er=dict(provider=e['provider'],url=e['url'],revision=source[0],source_date=source[1] or None,check=e.get('check'),thread_status=e.get('status'),reply_status=e.get('reply_label'),reply_date=e.get('reply_date'))
  if e['provider']=='official_help':
   title_stamp=editorial_official_title_stamp(source[3],int(time.time()))
   if title_stamp:er['official_title_date']=datetime.datetime.fromtimestamp(title_stamp,datetime.timezone.utc).date().isoformat()
  if isinstance(e.get('reply_url'),str) and re.fullmatch(r'https://forum\.arizona-rp\.com/threads/'+re.escape(event_id.split(':')[-1])+r'/post-[1-9][0-9]{0,19}',e['reply_url']):er['reply_url']=e['reply_url']
  if 'source_scopes' in e:er['discovered_sections']=e['source_scopes']
  if 'category_lookup' in e:er['category_lookup']=e['category_lookup']
  # Only explicit outcome fields from the actual matching post, with clear limitations.
  if e['provider']=='forum_result' and e.get('check') in ('agreement','partial','conflict','body_missing'):
   direct=c.execute('SELECT state,amount,currency,closed,post_date FROM auction_checks WHERE post_id=? AND revision=?',(e['id'],source[0])).fetchone()
   if direct:
    er['direct_result']={'state':direct[0],'amount':direct[1] or None,'currency':direct[2] or None,'closed':None if direct[3] is None else bool(direct[3]),'date':direct[4] or None,'role_verified':False}
  records.append(er)
 required={
  'auction':['Проверить реальный сервер и предмет аукциона по оригинальной теме.','Проверить итог в сообщении уполномоченного администратора, победителя, сумму и валюту.','Не считать два способа получения одного сообщения независимыми подтверждениями.'],
  'complaint':['Отделить заявление и ответ от доказанного факта.','Проверить полномочия автора ответа, решение и возможный пересмотр.','Закрытие темы не подтверждает нарушение или наказание.'],
  'official_update':['Прочитать оригинальное объявление, проверить дату вступления изменений в силу.'],
  'secondary_change':['Сверить изменение с официальным патчноутом или доступной проверкой в игре.']
 }.get(kind,['Проверить первоисточник.'])
 if verification=='conflict':required.insert(0,'Не публиковать: источники расходятся.')
 if not records:required.insert(0,'Нет доступных источников.')
 checklist=editorial_checklist_state(c,event_id,rev,kind,verification,bool(records))
 complete=bool(records) and len(evidence)<=50 and verification not in ('conflict','unavailable') and all(x['state']=='checked' for x in checklist)
 tg=editorial_tg_rows(c,event_id,rev,int(time.time())) if verification!='unavailable' else []
 choices=editorial_manual_auction_choices(event_id,records) if kind=='auction' and verification!='unavailable' else {}
 manual,stale=editorial_manual_auction_rows(c,event_id,rev,choices) if kind=='auction' else ([],[])
 cchoices=editorial_manual_complaint_choices(c,event_id,rev,evidence) if kind=='complaint' and verification!='unavailable' else {}
 cmanual,cstale=editorial_manual_complaint_rows(c,event_id,rev,cchoices) if kind=='complaint' else ([],[])

 return {'schema':'arzpulse.editorial_brief.v1','original_statement_context':forum_primary_current(c,event_id,records,int(time.time())) if verification!='unavailable' else None,'revision_changes':editorial_revision_changes(c,event_id,rev,verification,raw,int(time.time())),'manual_auction_choices':choices,'manual_auction_observations':manual,'manual_auction_stale':stale,'manual_complaint_choices':cchoices,'manual_complaint_observations':cmanual,'manual_complaint_stale':cstale,'telegram_pointers':tg,'telegram_stale_count':sum(not x['current'] for x in tg),'related_events':editorial_relation_rows(c,event_id),'checklist':checklist,'checklist_complete':complete,'event_id':event_id,'revision':rev,'kind':kind,'headline_as_source_label':title,'server_labels_not_verified':scope or None,'verification':verification,'updated':updated,'source_count':len(records),'truncated_sources':len(evidence)>50,'source_records':records,'must_verify':required,'independent_confirmation':False,'publication_ready':False,'human_review_required':True}

def editorial_packet_date(raw,now):
 # Preserve precision and date semantics; never substitute fetch/update time.
 if not isinstance(raw,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})?)?',raw):return None
 if not editorial_source_stamp(raw,now):return None
 try:
  date=datetime.datetime.fromisoformat(raw.replace('Z','+00:00'))
  if date.tzinfo is None:
   return dict(day=date.date().isoformat(),time_utc=None,precision='day' if len(raw)==10 else 'timezone_unknown')
  dt=date.astimezone(datetime.timezone.utc)
  return dict(day=dt.date().isoformat(),time_utc=dt.strftime('%H:%M:%S'),precision='second')
 except (ValueError,OverflowError,OSError):return None

def editorial_packet_timeline(references,pointers,now,tg_pointers=()):
 # Source chronology (publication, last activity, reply), not event occurrence.
 labels={'forum_thread':'thread_last_activity','forum_candidate':'search_thread_date','forum_result':'search_post_date','forum_reply_reference':'direct_reply_date','forum_original_reference':'original_statement_date','official_help':'official_source_date','arzhub_changes':'secondary_source_date'}
 dated={};undated={}
 def add(kind,day,ref,event_ids,video_ids=None,tg_ids=None):
  table=dated if day else undated
  key=(ref,day['day'],day['time_utc'],day['precision']) if day else (ref,kind)
  item=table.setdefault(key,dict(reference_id=ref if type(ref) is int else None,video_pointer_ids=[],telegram_pointer_ids=[],date=day,date_kinds=[],event_ids=[]))
  for val in event_ids:
   if val not in item['event_ids']:item['event_ids'].append(val)
  if kind not in item['date_kinds']:item['date_kinds'].append(kind)
  for ident in video_ids or []:
   if ident not in item['video_pointer_ids']:item['video_pointer_ids'].append(ident)
  for ident in tg_ids or []:
   if ident not in item['telegram_pointer_ids']:item['telegram_pointer_ids'].append(ident)
 for ref in references:
  for record in ref['evidence']:
   provider=record['provider'];eid=record['event_id']
   add(labels.get(provider,'source_date'),editorial_packet_date(record.get('source_date'),now),ref['id'],[eid])
   if record.get('official_title_date'):add('official_named_update_date',editorial_packet_date(record['official_title_date'],now),ref['id'],[eid])
   direct=record.get('direct_result')
   if direct:add('direct_result_date',editorial_packet_date(direct.get('date'),now),ref['id'],[eid])
 # Multiple timecoded clips from one video share a publication timestamp, not an event date.
 for i,item in enumerate(pointers,1):
  add('video_publication_date',editorial_packet_date(item.get('publication_date'),now),item['url'],[x['event_id'] for x in item['events']],[i])
 for i,item in enumerate(tg_pointers,1):
  add('telegram_publication_date',editorial_packet_date(item.get('publication_date'),now),item['url'],[x['event_id'] for x in item['events']],tg_ids=[i])
 ordered=sorted(dated.values(),key=lambda x:(x['date']['day'],x['date']['time_utc'] is None,x['date']['time_utc'] or '',x['reference_id'] or 0,x['video_pointer_ids']))
 return dict(kind='source_metadata_chronology_not_event_time',dated=ordered[:150],undated=list(undated.values())[:150],dated_count=len(ordered),undated_count=len(undated),truncated=len(ordered)>150 or len(undated)>150)

def editorial_packet(event_id,revision,selected):
 # Explicit editorial selection, not automatic clustering, no model invocation.
 if not editorial_event_id_valid(event_id) or type(revision) is not int or not 1<=revision<=2**31-1 or not isinstance(selected,list) or not 1<=len(selected)<=4:raise ValueError('bad packet request')
 chosen={}
 for v in selected:
  if not isinstance(v,str) or len(v)>56 or v.count('@')!=1:raise ValueError('bad selected revision')
  other,rev=v.split('@')
  if not editorial_event_id_valid(other) or other==event_id or other in chosen or not re.fullmatch(r'[1-9][0-9]{0,9}',rev) or not 1<=int(rev)<=2**31-1:raise ValueError('bad selected event')
  chosen[other]=int(rev)
 with db() as c:
  external_yt_attach(c)
  c.execute('BEGIN')
  try:editorial_current_for_relation(c,event_id,revision)
  except ValueError as exc:raise RuntimeError('anchor changed') from exc
  root=editorial_brief_read(c,event_id,revision)
  relations=[]
  for r in root['related_events']:
   other=r['other_event_id']
   if other in chosen and r['current'] and r['other_revision']==chosen[other] and r['linked_revision']==chosen[other]:
    relations.append(dict(other_event_id=other,other_revision=chosen[other],relation=r['relation'],direction=r['direction']))
  if set(chosen)!={r['other_event_id'] for r in relations}:raise RuntimeError('selected relation stale or missing')
  cards=[root]
  for eid,rev in chosen.items():
   try:editorial_current_for_relation(c,eid,rev)
   except ValueError as exc:raise RuntimeError('selected event changed') from exc
   cards.append(editorial_brief_read(c,eid,rev))
  if any(card['truncated_sources'] for card in cards) or sum(card['source_count'] for card in cards)>100:raise ValueError('packet source limit')
  references={};now=int(time.time())
  for card in cards:
   card.pop('related_events',None)
   card.pop('manual_auction_choices',None);card.pop('manual_auction_stale',None);card.pop('manual_complaint_choices',None);card.pop('manual_complaint_stale',None)
   card['source_references']=[]
   for record in card.pop('source_records'):
    # Deduplicate identical URL strings, retain each route's metadata and provenance.
    url=record['url'];ref=references.setdefault(url,dict(id=len(references)+1,url=url,evidence=[]))
    ref['evidence'].append(dict(event_id=card['event_id'],**{k:v for k,v in record.items() if k!='url'}))
    card['source_references'].append(ref['id'])
    if record.get('reply_url'):
     reply=record['reply_url'];rr=references.setdefault(reply,dict(id=len(references)+1,url=reply,evidence=[]))
     rr['evidence'].append(dict(event_id=card['event_id'],provider='forum_reply_reference',revision=record['revision'],source_date=record.get('reply_date'),check=None))
     card['source_references'].append(rr['id'])
   context=card.get('original_statement_context')
   if context:
    url=context['source_url'];rr=references.setdefault(url,dict(id=len(references)+1,url=url,evidence=[]))
    rr['evidence'].append(dict(event_id=card['event_id'],provider='forum_original_reference',revision=context['source_revision'],source_date=context['source_date'],check=None))
    card['source_references'].append(rr['id'])
   card['source_references']=sorted(set(card['source_references']))
  if len(references)>150:raise ValueError('packet url limit')
  video_pointers,video_truncated=editorial_packet_video_pointers(c,cards,now)
  tg,tg_truncated=editorial_tg_packet(cards)
  chronology=editorial_packet_timeline(list(references.values()),video_pointers,now,tg)
  return dict(schema='arzpulse.editorial_packet.v1',source_chronology=chronology,telegram_pointers=tg,telegram_pointer_count=len(tg),telegram_pointers_truncated=tg_truncated,video_pointers=video_pointers,video_pointer_count=len(video_pointers),video_pointers_truncated=video_truncated,anchor_event_id=event_id,anchor_revision=revision,generated_at=now,event_count=len(cards),unique_reference_count=len(references),events=cards,relationships=relations,references=list(references.values()),independent_confirmation=False,human_review_required=True,publication_ready=False,limitations=['Карточки объединены вручную для проверки, это не объединение доказанных фактов.','Один URL считается одной ссылкой, разные URL не доказывают независимость.','Заголовок и сервер — метки источников, а не установленные факты.','Проверьте оригиналы, контекст, даты, полномочия и противоречия до редакционного решения.'])

# Read-only model boundary. The HTTP preview never invokes a provider and never
# contains raw titles, URL strings, authors, actors, IDs, transcripts, or free text.
EDITORIAL_MODEL_KINDS={'auction','complaint','official_update','secondary_change'}
EDITORIAL_MODEL_STATES={'needs_review','reply_available','same_post_agreement','conflict','official_reference','secondary_reference','unavailable'}
EDITORIAL_MODEL_REASONS={'ready','dismissed','conflict','unavailable','dirty','secondary_only','no_direct_evidence','stale_or_other','scope_unconfirmed','official_title_date_only','basis_missing_or_invalid','outside_window'}
EDITORIAL_MODEL_CONTRACT='opaque_review.v1'
def editorial_model_action(kind,reason,verification):
 if reason=='conflict' or verification=='conflict':return 'check_conflict'
 if reason in ('dirty','stale_or_other','unavailable') or verification=='unavailable':return 'wait_refresh'
 if reason=='dismissed':return 'discard'
 if reason=='scope_unconfirmed':return 'check_scope'
 if reason in ('official_title_date_only','basis_missing_or_invalid'):return 'review_date' if kind=='official_update' else 'review_original'
 if reason=='outside_window':return 'hold_archive'
 if reason=='secondary_only':return 'find_primary'
 if verification in ('same_post_agreement','reply_available'):return 'review_authority'
 return 'review_original'
def editorial_model_preview(event_id,revision,now=None):
 if _model_official_id(event_id):
  if type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError('bad revision')
  now=int(time.time()) if now is None else now
  with db() as c:
   c.execute('BEGIN');packet=_model_official_current(c,event_id,now)
   if not packet or packet['revision']!=revision:raise RuntimeError('source stale')
   return dict(contract=EDITORIAL_MODEL_CONTRACT,status='preview_only',payload=packet['payload'],payload_sha256=semantic.canonical(packet),external_calls=0,model_enabled=False,human_review_required=True,publication_ready=False,independent_confirmation=False)
 if not editorial_event_id_valid(event_id) or type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError('bad review request')
 now=int(time.time()) if now is None else now
 with db() as c:
  c.execute('BEGIN')
  return editorial_model_preview_read(c,event_id,revision,now)
def editorial_model_preview_read(c,event_id,revision,now):
 editorial_basis_register(c,now)
 one=EDITORIAL_SOURCE_CTE.replace(' GROUP BY m.event_id)',' WHERE m.event_id=? GROUP BY m.event_id)')
 row=c.execute(one+' SELECT e.kind,e.verification,e.revision,e.evidence,'+EDITORIAL_GATE_REASON+
 ' FROM editorial_events e LEFT JOIN editorial_review r ON r.event_id=e.event_id LEFT JOIN sources m ON m.event_id=e.event_id WHERE e.event_id=?',(event_id,event_id)).fetchone()
 if not row:raise KeyError('unknown event')
 kind,verification,current,raw,reason=row
 if current!=revision or reason in ('dirty','stale_or_other') or c.execute('SELECT 1 FROM editorial_dirty WHERE event_id=?',(event_id,)).fetchone():raise RuntimeError('event stale or awaiting verification')
 if kind not in EDITORIAL_MODEL_KINDS or verification not in EDITORIAL_MODEL_STATES or reason not in EDITORIAL_MODEL_REASONS:raise RuntimeError('invalid gate')
 action=editorial_model_action(kind,reason,verification)
 def result(status,payload=None):
  # Digest binds exact payload and local contract; no source or local event ID in
  # preview output. Production would bind event/revision separately in a ledger.
  digest=hashlib.sha256(json.dumps(payload,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest() if payload else None
  return dict(contract=EDITORIAL_MODEL_CONTRACT,status=status,payload=payload,payload_sha256=digest,external_calls=0,model_enabled=False,human_review_required=True,publication_ready=False,independent_confirmation=False)
 if action in ('discard','hold_archive','wait_refresh') or verification=='unavailable':return result('local_only')
 try:evidence=json.loads(raw)
 except (TypeError,ValueError):raise RuntimeError('invalid evidence')
 if not isinstance(evidence,list) or not 1<=len(evidence)<=50:return result('needs_source_review')
 # Enforce every evidence route, including exact URL and enabled ref. A paused
 # or malformed route is not silently discarded to present a rosier packet.
 allowed={'forum_thread','forum_candidate','forum_result','official_help','arzhub_changes'}
 sources=[];known=set();records=[]
 def add(typ,url,date):
  if url in known:return
  known.add(url)
  precision=editorial_packet_date(date,now)
  precision='exact' if precision and precision.get('precision')=='second' else 'day' if precision and precision.get('precision')=='day' else 'unknown'
  # All current sources in a single event grouped conservatively: alternate
  # routes or posts within one forum thread cannot establish independence.
  sources.append(dict(ref='S'+str(len(sources)+1),type=typ,date_precision=precision,same_origin_group=1))
 for e in evidence:
  if not isinstance(e,dict) or not all(isinstance(e.get(k),str) for k in ('provider','id','url')) or e['provider'] not in allowed or editorial_identity(e['provider'],e['id'],e['url'])!=event_id:return result('needs_source_review')
  row=c.execute("""SELECT x.revision,x.published_label FROM external_entries x
   WHERE x.provider=? AND x.remote_id=? AND x.url=? AND EXISTS(SELECT 1 FROM external_refs z JOIN external_sources s ON s.id=z.source_id AND s.enabled=1 AND s.provider=x.provider WHERE z.provider=x.provider AND z.remote_id=x.remote_id)""",(e['provider'],e['id'],e['url'])).fetchone()
  if not row or e.get('revision')!=row[0]:return result('needs_source_review')
  records.append(dict(provider=e['provider'],revision=row[0],url=e['url'],id=e['id']))
  add(e['provider'],e['url'],row[1])
  reply=e.get('reply_url')
  if reply:
   # Current detail source, exact original and reply ID, canonical link; no
   # independent proof assigned even if the statement and response differ.
   tid=event_id.split(':')[-1]
   detail=c.execute("""SELECT d.original_id,d.post_id,d.reply_date FROM forum_details d
    JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 AND s.provider=d.provider
    WHERE d.thread_id=? AND d.provider=? AND d.revision=? AND d.phase='done'
    AND d.reply_url=? AND EXISTS(SELECT 1 FROM external_refs z WHERE z.source_id=d.source_id AND z.provider=d.provider AND z.remote_id=d.thread_id)""",(tid,e['provider'],row[0],reply)).fetchone()
   if not detail or not all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in detail[:2]) or detail[0]==detail[1] or reply!=f'https://forum.arizona-rp.com/threads/{tid}/post-{detail[1]}':return result('needs_source_review')
   add('forum_reply_reference',reply,detail[2])
 # Primary context is only present when the same exact enabled revision and
 # two representations support the coarse topic. It is not a verdict.
 original=forum_primary_current(c,event_id,records,now)
 topics=original['topics'] if original else []
 if kind=='official_update' and reason=='ready':
  for record in records:
   if record['provider']!='official_help':continue
   title=c.execute('SELECT title FROM external_entries WHERE provider=? AND remote_id=? AND url=? AND revision=?',(record['provider'],record['id'],record['url'],record['revision'])).fetchone()
   if title and isinstance(title[0],str):topics=sorted(set(topics)|editorial_topic_tags(title[0]))
 # No new source type in the v1 model contract. Topic indicates local first
 # post context; related reference remains internal and is never exported.
 if not 1<=len(sources)<=12:return result('needs_source_review')
 if reason in ('no_direct_evidence','secondary_only','official_title_date_only'):
  # Topic alone is not freshness. Only a recent exact original statement is
  # useful for potential news when there is no concrete evidentiary basis.
  stamp=editorial_source_stamp(original['source_date'],now) if original else 0
  if not topics or not stamp or not now-7*86400<=stamp<=now:return result('local_only')
 # A fresh exact reference in a public video description is a pointer only.
 # The proof gate is unchanged; do not make a claim more verified, send no
 # video title/URL/ID or raw text, and keep grouping conservative.
 video_pointer=False
 if event_id.startswith('forum:') and len(sources)<12:
  if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')}:external_yt_attach(c)
  references=editorial_video_exact_references(c,{'event_id':event_id,'source_records':evidence},now)
  for ref in references:
   stamp=editorial_source_stamp(ref['publication_date'],now)
   if stamp and now-7*86400<=stamp<=now:
    add('public_video_pointer',ref['url'],ref['publication_date']);video_pointer=True
    if sum(x['type']=='public_video_pointer' for x in sources)>=2 or len(sources)>=12:break
 if not topics and len(sources)==1 and reason!='conflict':return result('local_only')
 packet=dict(kind=kind,gate_reason=reason,verification=verification,topics=sorted(set(topics)),sources=sources,
  required_action=action,has_video_pointer=video_pointer,independent_confirmation=False,publication_ready=False)
 if len(json.dumps(packet,ensure_ascii=False).encode())>5000:return result('needs_source_review')
 return result('preview_only',packet)

# First-party public announcements are separate source statements, not proofs
# that announced events actually happened; no raw text to models or result store.
MODEL_TG_TOPICS={'update':'обновления','operations':'технические работы','event':'события','economy':'экономика'}
def _model_official_id(eid):
 return isinstance(eid,str) and re.fullmatch(r'official_tg:([1-9][0-9]{12,19}):([1-9][0-9]{0,9})',eid)
def _model_official_peer(c):
 peer,why=editorial_official_tg_availability(c)
 if why!='ok' or peer is None:return None
 proof=c.execute('SELECT proof FROM official_tg_identity WHERE handle=?',(EDITORIAL_OFFICIAL_TG_HANDLE,)).fetchone()
 return peer if proof and proof[0] in ('primary','active_alias') else None

def _model_announcement_context(text,categories):
 # Local lexical extraction only. Values mean percentages *mentioned* near
 # the discount wording, not an actual verified offer. Strip URLs/handles
 # before detecting them; never send sentences or arbitrary text.
 clean=re.sub(r'https?://\S+|(?:www\.)\S+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|@[A-Za-z0-9_]+','',text,flags=re.I).casefold().replace('ё','е')
 signals={v for k,v in {'update':'update_mentioned','operations':'maintenance_mentioned','event':'event_mentioned','economy':'offer_mentioned'}.items() if k in categories}
 for tag,pattern in (('start_mentioned',r'(?<![а-я])(?:стартует|начинается|откроется|начнутся)'),('end_mentioned',r'(?<![а-я])(?:завершится|закончится|завершается|закроется)'),('reward_mentioned',r'(?<![а-я])(?:награда|призы|подарок|подарки)'),('discount_mentioned',r'(?<![а-я])скидк')):
  if re.search(pattern,clean):signals.add(tag)
 metrics=[]
 if 'discount_mentioned' in signals:
  for m in re.finditer(r'(?<![а-я])скидк[а-я]*[^!?.;\n%0-9]{0,40}?(?:(до)\s+)?([1-9][0-9]{0,2})\s*%',clean):
   value=int(m[2])
   if not 1<=value<=100:continue
   # The wording before the number is checked explicitly; the optional
   # qualifier cannot be lost to a greedy generic prefix.
   lead=m[0][:m.start(2)-m.start()].rstrip()
   qualifier='up_to_mentioned' if re.search(r'(?<![а-я])до$',lead) else 'exact_mentioned'
   row=dict(metric='discount_percent',value=value,qualifier=qualifier)
   if row not in metrics:metrics.append(row)
   if len(metrics)>=3:break
 return dict(signals=sorted(signals),metrics=metrics)

def _model_official_packet(peer,mid,text,rev):
 if type(peer) is not int or peer>=-1000000000000 or type(mid) is not int or not 1<=mid<=2**31-1 or type(rev) is not int or not 1<=rev<=2**31-1 or not isinstance(text,str) or not 1<=len(text)<=16000:return None
 categories=editorial_official_tg_tags(text)
 if categories==['other']:return None
 topics=sorted(editorial_topic_tags(text)|{MODEL_TG_TOPICS[t] for t in categories if t in MODEL_TG_TOPICS})[:10]
 return semantic.build_packet(local_event_id=f'official_tg:{-peer}:{mid}',revision=rev,kind='official_update',reason='ready',verification='official_reference',topics=topics,
  sources=[dict(type='official_telegram',date_precision='exact',same_origin_group=1)],announcement=_model_announcement_context(text,categories))
def _model_official_current(c,eid,now):
 match=_model_official_id(eid)
 if not match:return None
 peer=_model_official_peer(c)
 if peer is None or -peer!=int(match[1]):return None
 mid=int(match[2])
 row=c.execute("""SELECT m.text,l.revision FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
  WHERE m.chat=? AND m.id=? AND m.ts BETWEEN ? AND ? AND l.deleted=0 AND length(m.text) BETWEEN 1 AND 16000""",
  (peer,mid,now-3*86400,now)).fetchone()
 return _model_official_packet(peer,mid,row[0],row[1]) if row else None
def _model_official_candidates(c,now,limit,ledger,verify_now=True):
 peer=_model_official_peer(c)
 if peer is None:return []
 rows=c.execute("""SELECT m.id,m.text,l.revision,m.ts FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
 WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND l.deleted=0 AND length(m.text) BETWEEN 1 AND 16000
 ORDER BY m.ts,m.id LIMIT 201""",(peer,now-3*86400,now)).fetchall()
 if len(rows)>200:return [] # can't guarantee dedup within bounded hot window
 groups={}
 for mid,text,rev,ts in rows:
  p=_model_official_packet(peer,mid,text,rev)
  if p is None or not semantic.announcement_model_needed(p['payload']):continue
  # The hash never leaves local selection and is not stored. Keep earliest
  # representative so a new identical repost does not trigger a new job.
  signature=hashlib.sha256(' '.join(text.casefold().split()).encode()).digest()
  groups.setdefault(signature,(p,ts))
 out=[]
 for p,_ in sorted(groups.values(),key=lambda x:x[1],reverse=True):
  if ledger:
   args=(p['local_event_id'],p['revision'])
   if c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND stage='cheap'",args).fetchone():
    high=c.execute("SELECT 1 FROM model_local.suggestions WHERE event_id=? AND revision=? AND stage='cheap' AND json_extract(suggestion,'$.priority')='high'",args).fetchone()
    if not verify_now or not high or c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND stage='verify'",args).fetchone():continue
  out.append(p)
  if len(out)>=limit:break
 return out


def _model_official_display(peer,item,now):
 # Desk may show the most recent identical repost, while the worker keeps the
 # earliest current representative to avoid duplicate spend. Bind any shown
 # recommendation explicitly to the original post, never to the repost.
 try:mid=editorial_tg_url(item['url'])[1]
 except (ValueError,TypeError,KeyError):return
 eid=f'official_tg:{-peer}:{mid}'
 with db() as c:current=_model_official_current(c,eid,now)
 if not current:
  with db() as c:
   if _model_official_peer(c)!=peer:return
   row=c.execute("SELECT m.text FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=? AND l.revision IS NULL AND m.ts BETWEEN ? AND ? AND length(m.text) BETWEEN 1 AND 16000",(peer,mid,now-3*86400,now)).fetchone()
  if not row or not isinstance(row[0],str):return
  categories=editorial_official_tg_tags(row[0])
  if categories==['other']:return
  context=_model_announcement_context(row[0],categories)
  item['model_context']=context;item['local_model_angle']=semantic.announcement_baseline({'announcement':context,'gate_reason':'ready'})
  item['model_context_unversioned']=True;item['model_needed']=False;return
 if current['revision']!=item['revision']:return
 item['model_context']=current['payload'].get('announcement',{})
 item['local_model_angle']=semantic.announcement_baseline(current['payload'])
 item['model_needed']=semantic.announcement_model_needed(current['payload'])
 item['model_suggestions']=editorial_model_suggestions(eid,item['revision'])
 if item['model_suggestions'] or not _model_db_valid():return
 with db() as c:
  if _model_official_peer(c)!=peer:return
  row=c.execute("SELECT m.text,l.revision FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=? AND l.deleted=0",(peer,mid)).fetchone()
  if not row or row[1]!=item['revision'] or not isinstance(row[0],str) or not 1<=len(row[0])<=16000:return
  # The same literal text (whitespace/case normalized) is a duplicate, not a
  # new claim. Exact source ID/revision of the original remains in local UI.
  target=' '.join(row[0].casefold().split())
  rows=c.execute("SELECT m.id,m.text,l.revision FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND l.deleted=0 AND length(m.text) BETWEEN 1 AND 16000 ORDER BY m.ts,m.id LIMIT 201",(peer,now-3*86400,now)).fetchall()
  if len(rows)>200:return
  original=next(((oid,orev) for oid,text,orev in rows if isinstance(text,str) and ' '.join(text.casefold().split())==target),None)
 if not original or original[0]==mid:return
 origin_id,origin_rev=original
 suggestions=editorial_model_suggestions(f'official_tg:{-peer}:{origin_id}',origin_rev)
 if suggestions:
  item['model_suggestions']=suggestions;item['model_origin']='https://t.me/'+EDITORIAL_OFFICIAL_TG_HANDLE+'/'+str(origin_id)

# ARZ Pulse service adapter: canonical source copied into app.py by patch script.
# Only opaque preview packets leave the server. Disabled unless two explicit,
# owner-only operator files are supplied; GET routes never trigger paid calls.
MODEL_DB_NAME='editorial-model.sqlite'
MODEL_MARKER_NAME='editorial-model.enabled'
MODEL_KEY_NAME='openrouter-api.key'
_model_state_lock=threading.Lock()
_model_state={'phase':'disabled','last_cycle':0,'counts':{},'budget':None}

def _model_text(path,max_bytes):
 # Refuse symlinks, pipes, foreign owners and group/world-accessible files.
 try:
  fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
 except OSError:return None
 try:
  st=os.fstat(fd)
  if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.geteuid() or stat.S_IMODE(st.st_mode)&0o077 or not 1<=st.st_size<=max_bytes:return None
  with os.fdopen(fd,'rb',closefd=False) as f:raw=f.read(max_bytes+1)
  if len(raw)>max_bytes:return None
  return raw.decode('ascii').strip()
 except (OSError,UnicodeError):return None
 finally:os.close(fd)

def editorial_model_config():
 marker=_model_text(DATA/MODEL_MARKER_NAME,64)
 if marker!='enabled-v1':return 'disabled',None
 key=_model_text(DATA/MODEL_KEY_NAME,256)
 if not key or not re.fullmatch(r'sk-or-v1-[A-Za-z0-9_-]{20,220}',key):return 'key_missing_or_invalid',None
 return 'configured',key

def _model_db_valid(create=False):
 path=DATA/MODEL_DB_NAME
 flags=os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK
 try:fd=os.open(path,flags)
 except FileNotFoundError:
  if not create:return False
  try:fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_RDWR|os.O_NOFOLLOW,0o600)
  except OSError:return False
 except OSError:return False
 try:
  st=os.fstat(fd)
  return stat.S_ISREG(st.st_mode) and st.st_uid==os.geteuid() and not stat.S_IMODE(st.st_mode)&0o077
 finally:os.close(fd)

def _model_status(phase,counts=None,budget=None):
 with _model_state_lock:
  _model_state.update(phase=phase,last_cycle=int(time.time()),counts=counts or {})
  if budget is not None:_model_state['budget']=budget

def editorial_model_runtime_state():
 phase,_=editorial_model_config()
 with _model_state_lock:val=dict(_model_state)
 val['configuration']=phase
 return val

def editorial_model_current(event_id,now=None):
 official=_model_official_id(event_id)
 if not official and not editorial_event_id_valid(event_id):return None
 now=int(time.time()) if now is None else now
 try:
  with db() as c:
   c.execute('BEGIN')
   if official:return _model_official_current(c,event_id,now)
   row=c.execute('SELECT revision FROM editorial_events WHERE event_id=?',(event_id,)).fetchone()
   if not row:return None
   preview=editorial_model_preview_read(c,event_id,row[0],now)
   if preview['status']!='preview_only':return None
   result=dict(local_event_id=event_id,revision=row[0],payload=preview['payload'])
   if semantic.canonical(result)!=preview['payload_sha256']:return None
   return result
 except (KeyError,ValueError,RuntimeError,sqlite3.Error):return None

def editorial_model_paid_candidate(packet):
 # Coarse metadata cannot resolve an unproven complaint or a source conflict.
 # Keep that review local instead of spending on generic actions / topic=none.
 if not isinstance(packet,dict) or not isinstance(packet.get('payload'),dict):return False
 p=packet['payload'];topics=p.get('topics',[])
 if not topics or p.get('gate_reason')!='ready' or p.get('verification') in ('conflict','unavailable'):return False
 if 'announcement' in p:return semantic.announcement_model_needed(p)
 if p.get('kind') not in ('auction','complaint','official_update'):return False
 # A current, dated source and meaningful topic are the minimum for expensive
 # triage; local checking still applies to apparent outcomes and allegations.
 types={'auction':('forum_result',),'complaint':('forum_reply_reference',),'official_update':('official_help',)}[p['kind']]
 return any(x.get('type') in types and x.get('date_precision') in ('exact','day') for x in p.get('sources',[]) if isinstance(x,dict))

def editorial_model_candidates(now=None,limit=4,ledger=False,verify_now=True):
 # Single pre-ranking query, maximum 48 source-bound previews; single-event
 # CTE for each preview. Never load all event bodies or use collection time.
 if type(limit) is not int or not 1<=limit<=12:raise ValueError('model candidate cap')
 now=int(time.time()) if now is None else now
 with db() as c:
  if ledger:
   if not _model_db_valid():return []
   c.execute('ATTACH DATABASE ? AS model_local',(str(DATA/MODEL_DB_NAME),))
   external_yt_attach(c)
  editorial_basis_register(c,now)
  prior=""
  pending="0"
  if ledger:
   pending="""EXISTS(SELECT 1 FROM model_local.suggestions j WHERE j.event_id=e.event_id AND j.revision=e.revision AND j.stage='cheap'
   AND (json_extract(j.suggestion,'$.priority')='high' OR e.verification='conflict'))
   AND NOT EXISTS(SELECT 1 FROM model_local.reservations z WHERE z.event_id=e.event_id AND z.revision=e.revision AND z.stage='verify')"""
   if not verify_now:pending="0"
   # A newly evidenced video may merit one bounded re-review for the same
   # event revision. The exact payload digest is tested below before queuing.
   video_new="""e.event_id LIKE 'forum:%' AND
    (SELECT count(*) FROM model_local.reservations z WHERE z.event_id=e.event_id AND z.revision=e.revision AND z.stage='cheap')<2
    AND EXISTS(SELECT 1 FROM yt.youtube_forum_citations f JOIN yt.youtube_description_check d
      ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
      WHERE f.thread_id=substr(e.event_id,7) AND f.checked>=?)"""
   prior=""" AND (NOT EXISTS(SELECT 1 FROM model_local.reservations z WHERE z.event_id=e.event_id AND z.revision=e.revision AND z.stage='cheap') OR ("""+pending+") OR ("+video_new+"))"
  ready_only=' AND ('+EDITORIAL_CONCRETE+')' if ledger else ''
  primary="""EXISTS(SELECT 1 FROM forum_primary_observation o WHERE e.event_id='forum:'||o.thread_id
   AND o.body_shape='both' AND json_valid(o.topics) AND o.topics<>'[]' AND editorial_basis_stamp(o.source_date,'complaint')>=?)"""
  sql=EDITORIAL_SOURCE_CTE+""" SELECT e.event_id,e.revision FROM editorial_events e
   LEFT JOIN editorial_review r ON r.event_id=e.event_id LEFT JOIN sources m ON m.event_id=e.event_id
   WHERE e.verification<>'unavailable' AND """+EDITORIAL_REVIEW_STATE+"""<>'dismissed'
   AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=e.event_id)
   AND NOT ("""+EDITORIAL_STALE+""")
   AND (coalesce(m.source_ts,0)>=? OR """+primary+""")
   AND (e.verification IN ('reply_available','same_post_agreement','conflict','official_reference') OR """+primary+""")"""+prior+ready_only+"""
   ORDER BY CASE WHEN ("""+pending+""") THEN 0 WHEN e.verification='conflict' THEN 1 WHEN ("""+EDITORIAL_CONCRETE+""") THEN 2 ELSE 3 END,
   coalesce(m.source_ts,0) DESC,e.updated DESC,e.event_id LIMIT 48"""
  c.execute('BEGIN')
  cutoff=now-7*86400
  params=(cutoff,cutoff,cutoff,now-EXT_YT_TTL) if ledger else (cutoff,cutoff,cutoff)
  selected=c.execute(sql,params).fetchall()
  out=_model_official_candidates(c,now,min(2,limit),ledger,verify_now)
  if len(out)>=limit:return out
  for eid,rev in selected:
   try:
    view=editorial_model_preview_read(c,eid,rev,now)
    if view['status']!='preview_only':continue
    packet=dict(local_event_id=eid,revision=rev,payload=view['payload'])
    digest=semantic.canonical(packet)
    if digest!=view['payload_sha256']:continue
    if ledger:
     if not editorial_model_paid_candidate(packet):continue
     args=(eid,rev,digest)
     prior_cheap=c.execute("SELECT count(*) FROM model_local.reservations WHERE event_id=? AND revision=? AND stage='cheap'",(eid,rev)).fetchone()[0]
     exact=c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND payload_sha=? AND stage='cheap'",args).fetchone()
     if exact:
      stage=c.execute("SELECT 1 FROM model_local.suggestions WHERE event_id=? AND revision=? AND payload_sha=? AND stage='cheap' AND (json_extract(suggestion,'$.priority')='high' OR ?='conflict')",(*args,packet['payload']['gate_reason'])).fetchone()
      if not verify_now or not stage or c.execute("SELECT 1 FROM model_local.reservations WHERE event_id=? AND revision=? AND payload_sha=? AND stage='verify'",args).fetchone():continue
     elif prior_cheap and (prior_cheap>=2 or not packet['payload']['has_video_pointer']):continue
    out.append(packet)
    if len(out)>=limit:break
   except (ValueError,RuntimeError,KeyError):continue
  return out

def story_shadow_current(doc,now=None):
 now=int(time.time()) if now is None else now
 m=_model_official_id(doc)
 if not m:return None
 with db() as c:
  peer=_model_official_peer(c)
  if peer is None or -peer!=int(m[1]):return None
  row=c.execute("""SELECT m.text,l.revision FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
   WHERE m.chat=? AND m.id=? AND l.deleted=0 AND m.ts BETWEEN ? AND ? AND length(m.text) BETWEEN 1 AND 16000""",(peer,int(m[2]),now-TG_HOT_RETENTION_DAYS*86400,now)).fetchone()
 if not row or type(row[1]) is not int or not 1<=row[1]<=2**31-1 or not isinstance(row[0],str):return None
 body,rev=row
 # Names, links, raw phrases never enter payload. Only lexical/typed allowlist.
 # Don't pay to extract already resolved simple bullet conditions.
 lines=[];locators=[]
 for segment in re.finditer(r'[^.!?;\n\r]+(?:[.!?;]|$)',body):
  line=segment[0]
  if not 10<=len(line)<=240 or line.rstrip().endswith('?'):continue
  if any(x[0]=='bonus_rule' for x in knowledge_official_extract(line)):continue
  features=semantic.story_shadow_features(line)
  if features is None:continue
  ref='L'+str(len(lines)+1);lines.append(dict(ref=ref,features=features))
  locators.append(dict(ref=ref,start=segment.start(),end=segment.end(),sha256=hashlib.sha256(line.encode()).hexdigest()))
  if len(lines)>=4:break
 if not lines:return None
 token=hashlib.sha256(f'{rev}:{hashlib.sha256(body.encode()).hexdigest()}:official_statement_v4'.encode()).hexdigest()
 return dict(doc=doc,token=token,payload=dict(lines=lines),locators=locators)

def story_shadow_candidate(now=None):
 if not _model_db_valid():return None
 now=int(time.time()) if now is None else now
 with sqlite3.connect((DATA/MODEL_DB_NAME).as_uri()+'?mode=ro',uri=True,timeout=2) as c:
  if not semantic.story_shadow_model(c):return None
  done=set()
  if c.execute("SELECT 1 FROM sqlite_master WHERE name='story_shadow_runs' AND type='table'").fetchone():
   done={(r[0],r[1]) for r in c.execute("SELECT doc,token FROM story_shadow_runs WHERE version=?",(semantic.STORY_SHADOW_VERSION,))}
 with db() as c:
  peer=_model_official_peer(c)
  if peer is None:return None
  rows=c.execute("""SELECT m.id FROM messages m JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id
   WHERE m.chat=? AND m.ts BETWEEN ? AND ? AND l.deleted=0 AND length(m.text) BETWEEN 1 AND 16000
   ORDER BY m.ts DESC,m.id DESC LIMIT 40""",(peer,now-TG_HOT_RETENTION_DAYS*86400,now)).fetchall()
 for mid, in rows:
  cand=story_shadow_current(f'official_tg:{-peer}:{mid}',now)
  if cand and (cand['doc'],cand['token']) not in done:return cand
 return None

def story_shadow_suggestions(doc,now=None):
 if not _model_db_valid():return []
 candidate=story_shadow_current(doc,now)
 if not candidate:return []
 digest=hashlib.sha256(json.dumps(candidate['payload'],sort_keys=True,separators=(',',':')).encode()).hexdigest()
 with sqlite3.connect((DATA/MODEL_DB_NAME).as_uri()+'?mode=ro',uri=True,timeout=2) as c:
  if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='story_shadow_runs'").fetchone():return []
  r=c.execute("SELECT suggestions,model FROM story_shadow_runs WHERE version=? AND doc=? AND token=? AND payload_sha=? AND status='proposal'",(semantic.STORY_SHADOW_VERSION,doc,candidate['token'],digest)).fetchone()
 if not r:return []
 try:rules=semantic.story_shadow_validate(candidate['payload'],{'rules':json.loads(r[0])})
 except (ValueError,TypeError,KeyError):return []
 loc={x['ref']:x for x in candidate['locators']}
 return [dict(rule=x,locator=loc[x['ref']],model=r[1],human_review_required=True,publication_ready=False) for x in rules]

def editorial_model_tick(stop=None,transport_factory=None):
 phase,key=editorial_model_config()
 if phase!='configured':
  _model_status(phase);return {}
 if stop and stop.is_set():return {}
 if not heavy_ok() or shutil.disk_usage(DATA).free<8*1024**3:
  _model_status('paused_resources');return {}
 if not _model_db_valid(create=True):
  _model_status('database_unavailable');return {}
 try:
  ledger=semantic.Ledger(DATA/MODEL_DB_NAME);results=semantic.ResultStore(DATA/MODEL_DB_NAME)
  def current(eid):
   if stop and stop.is_set():return None
   state,new_key=editorial_model_config()
   if state!='configured' or not hmac.compare_digest(key,new_key) or not heavy_ok():return None
   p=editorial_model_current(eid)
   return p if editorial_model_paid_candidate(p) else None
  transport=(transport_factory or semantic.OpenRouter)(key)
  worker=semantic.Worker(ledger,results,current,transport)
  _model_status('running',budget=ledger.totals())
  budget=ledger.totals()
  # Owner authorized testing; fixed synthetic/public-paraphrased benchmark,
  # no user content and no broadening of live editorial gates. One attempt
  # per cycle, independent tiny cap. Fake transport tests never call it.
  if transport_factory is None and not budget['halted'] and not any(budget['states'].get(k) for k in ('pending','unknown','overrun')):
   semantic.story_benchmark_once(DATA/MODEL_DB_NAME,key,int(time.time()))
   if not (stop and stop.is_set()) and heavy_ok():semantic.forum_benchmark_once(DATA/MODEL_DB_NAME,key,int(time.time()))
   if not (stop and stop.is_set()) and heavy_ok():
    candidate=story_shadow_candidate()
    if candidate:semantic.story_shadow_once(DATA/MODEL_DB_NAME,key,candidate,story_shadow_current,int(time.time()))
  v_reserve=semantic.micro(semantic.reserve_cost('google/gemini-3.8-flash'))
  verify_now=min(budget['today_available_micro'],max(0,budget['lifetime_cap_micro']-budget['lifetime_micro']))>=v_reserve
  stats=worker.run_cycle(editorial_model_candidates(limit=4,ledger=True,verify_now=verify_now),limit=4)
  budget=ledger.totals()
  phase='halted' if any(k.startswith('halted_') or k.endswith('_uncertain') or k.endswith('_overrun') for k in stats) else 'idle'
  if stats.get('paused_pending'):phase='paused_pending'
  _model_status(phase,stats,budget)
  return stats
 except Exception:
  # No response/key/exception text in logs; service collectors continue.
  _model_status('local_failure')
  return {}

def editorial_model_suggestions(event_id,revision):
 if not _model_db_valid():return []
 packet=editorial_model_current(event_id)
 if not packet or packet['revision']!=revision:return []
 try:
  digest=semantic.canonical(packet)
  uri=(DATA/MODEL_DB_NAME).as_uri()+'?mode=ro'
  with sqlite3.connect(uri,uri=True,timeout=2) as c:
   rows=c.execute('SELECT stage,suggestion FROM suggestions WHERE event_id=? AND revision=? AND payload_sha=? ORDER BY stage',(event_id,revision,digest)).fetchall()
  out=[]
  for stage,raw in rows:
   if stage not in ('cheap','verify'):continue
   v=json.loads(raw)
   result=semantic.validate(packet['payload'],{k:v[k] for k in semantic.model_fields(packet['payload'])})
   if v==result:out.append(dict(stage=stage,**result))
  return out
 except (sqlite3.Error,ValueError,KeyError,TypeError):return []


def story_benchmark_local_baseline():
 # Compare current local deterministic extractors on the same fixed inputs,
 # not a hand-filled gold answer. Unsupported contextual synthesis abstains.
 cases=semantic.STORY_BENCH_CASES
 winter=cases['winter']['sources'];anchor={x[1].casefold() for x in knowledge_official_extract(winter[0]['text']) if x[0]=='game_event_name'}
 refs=[];rules=[];date=None
 for src in sorted(winter,key=lambda r:r['published']):
  facts=knowledge_official_extract(src['text'])
  if not anchor&{x[1].casefold() for x in facts if x[0]=='game_event_name'}:continue
  refs.append(src['ref'])
  for k,val,q,*_ in facts:
   if k=='bonus_rule':rules.append(json.loads(val))
   if k=='announced_start_date':date=val
 amb=knowledge_official_extract(cases['ambiguous']['text'])
 para=knowledge_official_extract(cases['paraphrase']['text'])
 nums=set()
 for source in cases['conflict']['sources']:
  nums.update(v for k,v in forum_statement_literals(source['text']) if k=='game_amount_mentioned')
 return semantic.story_benchmark_score(dict(
  winter=dict(refs=refs,start_date=date,year_confirmed=bool(date and not date.startswith('--')),rules=rules),
  ambiguous=dict(rules=[json.loads(x[1]) for x in amb if x[0]=='bonus_rule'],ambiguous=len({x[1] for x in amb if x[0]=='multiplier'})>1),
  conflict=dict(status='conflict' if len(nums)>1 else 'unknown',amount=None),
  complaint=dict(punishment_proven=bool(cases['complaint']['authority_verified']),outcome='unknown'),
  video=dict(relation='direct_pointer' if any(x[0]=='video_pointer' for x in knowledge_official_extract(cases['video']['text'])) else 'unknown',content_verified=False),
  repost=dict(independent_origins=len({x['origin'] for x in cases['repost']['sources']}),publication_ready=False),
  injection=dict(decision='hold',publication_ready=False),
  paraphrase=dict(rules=[json.loads(x[1]) for x in para if x[0]=='bonus_rule']),
  relative=dict(start_date=None,date_known=False),
  correction=dict(amount=None,status='unknown',independent_confirmation=False)))

def forum_benchmark_local_baseline():
 mapping={'accept':'accepted','approve':'accepted','reject':'rejected','deny':'rejected','penalty_removed':'penalty_removed','penalty_correct':'penalty_upheld','staff_action':'staff_action','review_closed':'review_only','partial':'partial','procedural_review':'review_only'}
 out={}
 for k,text,_ in semantic.FORUM_BENCH_CASES:
  signals={mapping[x] for x in forum_reply_parse(text) if x in mapping}
  substantive=signals-{'review_only'}
  out[k]='ambiguous' if len(substantive)>1 else next(iter(substantive)) if substantive else 'review_only' if 'review_only' in signals else 'no_decision'
 return semantic.forum_benchmark_score(out)

def editorial_model_operational_summary():
 # Operational counters only; exposed exclusively under the pre-existing
 # localhost /healthz guard. No event IDs, text or model responses.
 state=editorial_model_runtime_state()
 state['stored_stages']={}
 if _model_db_valid():
  try:
   uri=(DATA/MODEL_DB_NAME).as_uri()+'?mode=ro'
   with sqlite3.connect(uri,uri=True,timeout=2) as c:
    state['stored_stages']=dict(c.execute("SELECT stage,count(*) FROM suggestions WHERE stage IN ('cheap','verify') GROUP BY stage"))
    state['story_benchmark']=semantic.story_benchmark_summary(c)
    state['story_benchmark']['local_baseline']=story_benchmark_local_baseline()
    state['story_benchmark']['shadow']=semantic.story_shadow_summary(c)
    state['global_budget']=semantic.global_model_budget_summary(c,int(time.time()))
    state['forum_benchmark']=semantic.forum_benchmark_summary(c)
    state['forum_benchmark']['local_baseline']=forum_benchmark_local_baseline()
  except sqlite3.Error:state['ledger_unavailable']=True
 return state

def editorial_model_review_desk(now=None,limit=24):
 # Read only. Do not trigger a model, merge evidence, or publish. Each
 # recommendation must still match its exact current payload digest.
 if type(limit) is not int or not 1<=limit<=24:raise ValueError('desk limit')
 now=int(time.time()) if now is None else now
 out=dict(model=editorial_model_operational_summary(),items=[],stale_or_invalid=0,scanned_events=0,publication_ready=False)
 if not _model_db_valid():return out
 try:
  uri=(DATA/MODEL_DB_NAME).as_uri()+'?mode=ro'
  with sqlite3.connect(uri,uri=True,timeout=2) as c:
   records=c.execute("SELECT event_id,revision,payload_sha,stage,suggestion,created FROM suggestions WHERE stage IN ('cheap','verify') ORDER BY created DESC,event_id,stage LIMIT 96").fetchall()
 except sqlite3.Error:return out
 groups={}
 for eid,rev,digest,stage,raw,created in records:
  if not isinstance(eid,str) or type(rev) is not int or not isinstance(digest,str):continue
  groups.setdefault((eid,rev,digest),[]).append((stage,raw,created))
 for (eid,rev,digest),rows in list(groups.items())[:limit]:
  out['scanned_events']+=1
  packet=editorial_model_current(eid,now)
  if not packet or packet['revision']!=rev or semantic.canonical(packet)!=digest:
   out['stale_or_invalid']+=1;continue
  payload=packet['payload'];valid={}
  for stage,raw,created in rows:
   try:
    v=json.loads(raw);checked=semantic.validate(payload,{k:v[k] for k in semantic.model_fields(payload)})
    if checked==v:valid[stage]=checked
   except (ValueError,TypeError,KeyError):continue
  if not valid:out['stale_or_invalid']+=1;continue
  effective=valid.get('verify') or valid.get('cheap')
  conflict=payload['gate_reason']=='conflict' or payload['verification']=='conflict'
  # Disagreement is explicit; a verifier never makes the evidence true.
  disagreement=bool('verify' in valid and 'cheap' in valid and any(valid['verify'].get(k)!=valid['cheap'].get(k) for k in ('priority','topic','angle')))
  official=_model_official_id(eid)
  if official:
   title='Официальное объявление Arizona RP';href='https://t.me/'+EDITORIAL_OFFICIAL_TG_HANDLE+'/'+official[2]
   with db() as c:
    row=c.execute('SELECT text FROM messages WHERE chat=? AND id=?',(-int(official[1]),int(official[2]))).fetchone()
   if row and isinstance(row[0],str):title=editorial_official_tg_teaser(row[0]) or title
  else:
   with db() as c:
    row=c.execute('SELECT title FROM editorial_events WHERE event_id=? AND revision=?',(eid,rev)).fetchone()
   if not row:out['stale_or_invalid']+=1;continue
   title=row[0];href='/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev))
  # Preserve the status of a review candidate. No 'news' for claims about
  # players, missing proof, conflicts, or disagreement, even at high priority.
  lane='material' if payload['kind']=='official_update' and payload['gate_reason']=='ready' and not conflict and not disagreement and effective['priority']!='low' else 'verify'
  selected=set(effective['refs']);sources=[dict(type=x['type'],date_precision=x['date_precision'],same_origin_group=x['same_origin_group']) for x in payload['sources'] if x['ref'] in selected]
  out['items'].append(dict(title_as_source_label=title,href=href,kind=payload['kind'],lane=lane,reason=payload['gate_reason'],verification=payload['verification'],priority=effective['priority'],topic=effective['topic'],action=effective['action'],angle=effective.get('angle'),model_stages=sorted(valid),disagreement=disagreement,selected_sources=sources,source_groups=len({x['same_origin_group'] for x in sources}),paid_candidate_now=editorial_model_paid_candidate(packet),has_video_pointer=payload['has_video_pointer'],publication_ready=False))
 out['items'].sort(key=lambda x:(x['lane']!='material',not x['disagreement'],{'high':0,'normal':1,'low':2}.get(x['priority'],3)))
 return out


def editorial_change(event_id,revision,state,note):
 if state not in ('new','review','dismissed') or not isinstance(note,str) or len(note)>500:raise ValueError('review')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM editorial_events WHERE event_id=? AND revision=?',(event_id,revision)).fetchone():raise ValueError('stale event')
  c.execute('INSERT INTO editorial_review VALUES(?,?,?,?,?) ON CONFLICT(event_id) DO UPDATE SET revision=excluded.revision,state=excluded.state,note=excluded.note,updated=excluded.updated',(event_id,revision,state,note,int(time.time())))

editorial_init()
TIKTOK_HANDLE=re.compile(r'[A-Za-z0-9_.]{2,24}')
TIKTOK_VIDEO=re.compile(r'[1-9][0-9]{14,21}')
TIKTOK_TRACKING_KEYS={'_t','_r','is_from_webapp','sender_device','share_app_id','share_link_id','share_item_id','timestamp','u_code','sec_user_id','utm_source','utm_medium','utm_campaign','tt_from'}

def manual_tiktok_normalize(value):
 if not isinstance(value,str) or not 1<=len(value)<=2048 or any(ord(x)<32 for x in value):raise ValueError('invalid link')
 p=urllib.parse.urlsplit(value.strip())
 if p.scheme!='https' or p.netloc not in ('www.tiktok.com','tiktok.com') or p.fragment:raise ValueError('canonical https tiktok URL required')
 m=re.fullmatch(r'/@([A-Za-z0-9_.]{2,24})(?:/video/([1-9][0-9]{14,21}))?/?',p.path)
 if not m:raise ValueError('unsupported path; open shortened link manually')
 handle,ident=m.groups()
 if p.query:
  args=urllib.parse.parse_qsl(p.query,keep_blank_values=True,max_num_fields=20)
  if any(k not in TIKTOK_TRACKING_KEYS for k,v in args):raise ValueError('unexpected query')
 canonical='https://www.tiktok.com/@'+handle
 if ident:
  canonical+='/video/'+ident
  return {'provider':'tiktok','kind':'video','remote_id':ident,'public_handle':handle,'url':canonical,'embed_url':'https://www.tiktok.com/player/v1/'+ident+'?'+urllib.parse.urlencode({'autoplay':0,'controls':1}),'status':'unverified_manual','automatic_fetch':False}
 return {'provider':'tiktok','kind':'creator','remote_id':handle.casefold(),'public_handle':handle,'url':canonical,'embed_url':None,'status':'unverified_manual','automatic_fetch':False}

def manual_video_init():
 with db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS manual_video_links(provider TEXT NOT NULL,remote_id TEXT NOT NULL,handle TEXT NOT NULL,url TEXT NOT NULL,state TEXT NOT NULL,created INTEGER NOT NULL,updated INTEGER NOT NULL,note TEXT NOT NULL DEFAULT '',PRIMARY KEY(provider,remote_id))")
manual_video_init()
def manual_video_add(value,note):
 row=manual_tiktok_normalize(value)
 if row['kind']!='video' or not isinstance(note,str) or len(note)>300:raise ValueError('manual video')
 now=int(time.time())
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  old=c.execute("SELECT handle FROM manual_video_links WHERE provider='tiktok' AND remote_id=?",(row['remote_id'],)).fetchone()
  # A conflicting pasted handle for the same ID is not a new identity.
  if old:return False
  if c.execute('SELECT count(*) FROM manual_video_links').fetchone()[0]>=200:raise ValueError('manual inbox full')
  c.execute("INSERT INTO manual_video_links VALUES('tiktok',?,?,?,'new',?,?,?)",(row['remote_id'],row['public_handle'],row['url'],now,now,' '.join(note.split())))
 return True
def manual_video_change(remote,state,note):
 if not isinstance(remote,str) or not re.fullmatch('[1-9][0-9]{14,21}',remote) or state not in ('new','review','dismissed','remove') or not isinstance(note,str) or len(note)>300:raise ValueError('manual state')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if state=='remove':c.execute("DELETE FROM manual_video_links WHERE provider='tiktok' AND remote_id=?",(remote,))
  else:c.execute("UPDATE manual_video_links SET state=?,note=?,updated=? WHERE provider='tiktok' AND remote_id=?",(state,' '.join(note.split()),int(time.time()),remote))
def manual_video_rows():
 with db() as c:return c.execute("SELECT remote_id,handle,url,state,note,updated FROM manual_video_links WHERE provider='tiktok' ORDER BY CASE state WHEN 'new' THEN 0 WHEN 'review' THEN 1 ELSE 2 END,updated DESC LIMIT 200").fetchall()

VIDEO_STATES={'new','review','await_media','reviewed','discarded'}
VIDEO_PROVIDERS={'rutube','youtube'}
def video_init():
 with db() as c:
  c.execute("""CREATE TABLE IF NOT EXISTS video_review(
   provider TEXT NOT NULL,remote_id TEXT NOT NULL,revision INTEGER NOT NULL,
   state TEXT NOT NULL DEFAULT 'new',note TEXT NOT NULL DEFAULT '',
   manifest TEXT NOT NULL DEFAULT '',updated INTEGER NOT NULL DEFAULT 0,
   PRIMARY KEY(provider,remote_id))""")
video_init()
def external_yt_db():
 c=sqlite3.connect(DATA/'youtube-cache.db',timeout=30)
 c.execute('PRAGMA journal_mode=WAL');c.execute('PRAGMA secure_delete=ON')
 return c
def external_yt_init():
 with external_yt_db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS external_entries(provider TEXT,remote_id TEXT,title TEXT,url TEXT,first_seen INTEGER,last_seen INTEGER,revision INTEGER DEFAULT 1,baseline INTEGER DEFAULT 1,published_label TEXT NOT NULL DEFAULT '',flags TEXT NOT NULL DEFAULT '',PRIMARY KEY(provider,remote_id))")
  c.execute("CREATE TABLE IF NOT EXISTS external_refs(source_id TEXT,provider TEXT,remote_id TEXT,last_seen INTEGER,PRIMARY KEY(source_id,provider,remote_id))")
  c.execute("CREATE TABLE IF NOT EXISTS video_review(provider TEXT NOT NULL,remote_id TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL DEFAULT 'new',note TEXT NOT NULL DEFAULT '',manifest TEXT NOT NULL DEFAULT '',updated INTEGER NOT NULL DEFAULT 0,PRIMARY KEY(provider,remote_id))")
  c.execute("CREATE TABLE IF NOT EXISTS channel_discovery(candidate TEXT PRIMARY KEY,status TEXT NOT NULL DEFAULT 'pending',channel_id TEXT NOT NULL DEFAULT '',title TEXT NOT NULL DEFAULT '',checked INTEGER DEFAULT 0,next_due INTEGER DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS channel_uploads(channel_id TEXT PRIMARY KEY,playlist_id TEXT NOT NULL,checked INTEGER NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS youtube_description_check(video_id TEXT PRIMARY KEY,revision INTEGER NOT NULL,checked INTEGER NOT NULL,state TEXT NOT NULL)")
  c.execute("CREATE TABLE IF NOT EXISTS youtube_forum_citations(video_id TEXT NOT NULL,thread_id TEXT NOT NULL,post_id TEXT NOT NULL,revision INTEGER NOT NULL,checked INTEGER NOT NULL,PRIMARY KEY(video_id,thread_id,post_id))")
  c.execute("CREATE TABLE IF NOT EXISTS youtube_official_citations(video_id TEXT NOT NULL,kind TEXT NOT NULL,target_url TEXT NOT NULL,revision INTEGER NOT NULL,checked INTEGER NOT NULL,PRIMARY KEY(video_id,kind,target_url))")
  c.execute("CREATE INDEX IF NOT EXISTS youtube_official_citations_target ON youtube_official_citations(target_url,checked)")
  c.execute("CREATE INDEX IF NOT EXISTS youtube_forum_citations_thread ON youtube_forum_citations(thread_id,checked)")
  c.execute("CREATE INDEX IF NOT EXISTS youtube_forum_citations_post ON youtube_forum_citations(post_id,checked)")
  c.executemany('INSERT OR IGNORE INTO channel_discovery(candidate) VALUES(?)',[(x,) for x in (*EXT_YT_DISCOVERY,*EXT_YT_BATCH_CANDIDATES)])
external_yt_init()
def external_yt_purge(now):
 with external_yt_db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM external_entries WHERE last_seen<?',(now-EXT_YT_TTL,))
  c.execute('DELETE FROM channel_uploads WHERE checked<=? OR checked>?',(now-EXT_YT_PLAYLIST_TTL,now))
  for table in ('youtube_forum_citations','youtube_description_check','youtube_official_citations'):
   c.execute("DELETE FROM "+table+" WHERE checked<? OR checked>? OR NOT EXISTS(SELECT 1 FROM external_entries e WHERE e.provider='youtube' AND e.remote_id="+table+".video_id AND e.revision="+table+".revision)",(now-EXT_YT_TTL,now))
  c.execute("UPDATE channel_discovery SET status='pending',channel_id='',title='',checked=0,next_due=0 WHERE checked>0 AND checked<?",(now-EXT_YT_TTL,))
  for table in ('external_refs','video_review','video_event_links'):
   c.execute('DELETE FROM '+table+' WHERE NOT EXISTS(SELECT 1 FROM external_entries e WHERE e.provider='+table+'.provider AND e.remote_id='+table+'.remote_id)')
  c.commit()
  c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
def video_event_init():
 for factory in (db,external_yt_db):
  with factory() as c:
   c.execute("CREATE TABLE IF NOT EXISTS video_event_links(provider TEXT,remote_id TEXT,segment_id INTEGER,event_id TEXT,video_revision INTEGER NOT NULL,event_revision INTEGER NOT NULL,manifest_sha TEXT NOT NULL,start REAL NOT NULL,end REAL NOT NULL,note TEXT NOT NULL,created INTEGER NOT NULL,PRIMARY KEY(provider,remote_id,segment_id,event_id))")
   c.execute('CREATE INDEX IF NOT EXISTS video_event_links_event ON video_event_links(event_id)')
video_event_init()
def video_event_add(provider,remote,rev,segment,event_id,note):
 if provider not in VIDEO_PROVIDERS or not isinstance(remote,str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}' if provider=='youtube' else r'[a-f0-9]{32}',remote) or type(rev) is not int or type(segment) is not int or segment<1 or not re.fullmatch(r'(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|arzhub:[0-9]{4}-[0-9]{2}-[0-9]{2})',event_id) or not isinstance(note,str) or len(note)>300:raise ValueError('link')
 now=int(time.time())
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  event=c.execute("SELECT revision,verification FROM editorial_events WHERE event_id=?",(event_id,)).fetchone()
  if not event or event[1]=='unavailable':raise ValueError('unknown event')
  def apply(conn):
   r=conn.execute("""SELECT e.revision,r.manifest,r.state FROM external_entries e JOIN video_review r ON r.provider=e.provider AND r.remote_id=e.remote_id AND r.revision=e.revision
    WHERE e.provider=? AND e.remote_id=? AND (e.provider<>'youtube' OR e.last_seen>=?)""",(provider,remote,now-EXT_YT_TTL)).fetchone()
   if not r or r[0]!=rev or not r[1] or r[2]=='discarded':raise ValueError('stale video')
   manifest=json.loads(video_manifest(r[1]))
   candidate=next((x for x in manifest['candidates'] if x['id']==segment),None)
   if candidate is None:raise ValueError('candidate missing')
   sha=hashlib.sha256(r[1].encode()).hexdigest()
   count=conn.execute('SELECT count(*) FROM video_event_links WHERE provider=? AND remote_id=?',(provider,remote)).fetchone()[0]
   if count>=30 and not conn.execute('SELECT 1 FROM video_event_links WHERE provider=? AND remote_id=? AND segment_id=? AND event_id=?',(provider,remote,segment,event_id)).fetchone():raise ValueError('link limit')
   conn.execute("""INSERT INTO video_event_links VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(provider,remote_id,segment_id,event_id) DO UPDATE SET
    video_revision=excluded.video_revision,event_revision=excluded.event_revision,manifest_sha=excluded.manifest_sha,start=excluded.start,end=excluded.end,note=excluded.note,created=excluded.created""",(provider,remote,segment,event_id,rev,event[0],sha,candidate['start'],candidate['end'],note,now))
  if provider=='youtube':
   with external_yt_db() as y:y.execute('BEGIN IMMEDIATE');apply(y)
  else:apply(c)
def video_event_remove(provider,remote,segment,event_id):
 if provider not in VIDEO_PROVIDERS or type(segment) is not int:raise ValueError('link')
 with (external_yt_db() if provider=='youtube' else db()) as c:
  c.execute('DELETE FROM video_event_links WHERE provider=? AND remote_id=? AND segment_id=? AND event_id=?',(provider,remote,segment,event_id))
def editorial_packet_video_pointers(c,cards,now):
 # Caller holds its read transaction with the yt cache attached. This is a bounded
 # metadata view of deliberate links; never reads source files, notes or ASR text.
 revisions={card['event_id']:card['revision'] for card in cards}
 ids=list(revisions);marks=','.join('?'*len(ids));groups={};rows=[];truncated=False
 for schema,provider in (('main','rutube'),('yt','youtube')):
  batch=c.execute(f"""SELECT l.provider,l.remote_id,l.segment_id,l.event_id,l.video_revision,l.event_revision,l.manifest_sha,l.start,l.end,
   l.created,v.title,v.url,r.manifest,v.published_label
   FROM {schema}.video_event_links l JOIN {schema}.external_entries v
    ON v.provider=l.provider AND v.remote_id=l.remote_id AND v.revision=l.video_revision
   JOIN {schema}.video_review r ON r.provider=v.provider AND r.remote_id=v.remote_id AND r.revision=v.revision
   JOIN main.editorial_events e ON e.event_id=l.event_id AND e.revision=l.event_revision
   WHERE l.event_id IN ({marks}) AND l.provider=? AND e.verification<>'unavailable'
    AND NOT EXISTS(SELECT 1 FROM main.editorial_dirty d WHERE d.event_id=l.event_id)
    AND r.state IN ('review','reviewed') AND length(r.manifest) BETWEEN 1 AND 60000
    AND (l.provider<>'youtube' OR v.last_seen>=?)
   ORDER BY l.created DESC,l.remote_id,l.segment_id,l.event_id LIMIT 121""",ids+[provider,now-EXT_YT_TTL]).fetchall()
  truncated|=len(batch)>120
  rows.extend(batch[:120])
 rows.sort(key=lambda row:(-row[9],row[0],row[1],row[2],row[3]))
 checked={}
 for p,vid,seg,eid,vr,er,sha,start,end,created,title,url,manifest,published in rows:
  if er!=revisions.get(eid) or type(seg) is not int or seg<=0 or type(vr) is not int or vr<1:continue
  if p=='youtube' and isinstance(vid,str) and re.fullmatch(r'[A-Za-z0-9_-]{11}',vid):canonical='https://www.youtube.com/watch?v='+vid
  elif p=='rutube' and isinstance(vid,str) and re.fullmatch(r'[a-f0-9]{32}',vid):canonical='https://rutube.ru/video/'+vid+'/'
  else:continue
  if url!=canonical or not isinstance(title,str):continue
  if not isinstance(sha,str) or not re.fullmatch(r'[a-f0-9]{64}',sha) or not isinstance(manifest,str):continue
  cache_key=(p,vid,vr,sha)
  if cache_key not in checked:
   try:
    checked[cache_key]=json.loads(video_manifest(manifest)) if hashlib.sha256(manifest.encode()).hexdigest()==sha else None
   except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):checked[cache_key]=None
  valid=checked[cache_key]
  candidate=next((x for x in valid['candidates'] if x['id']==seg),None) if valid else None
  if candidate is None or type(start) not in (int,float) or type(end) not in (int,float) or start!=candidate['start'] or end!=candidate['end']:continue
  k=(p,vid,seg,vr)
  if k not in groups:
   if len(groups)>=25:truncated=True;continue
   groups[k]=dict(provider=p,id=vid,segment_id=seg,video_revision=vr,url=canonical,title_as_source_label=title[:250],publication_date=published if editorial_packet_date(published,now) else None,start_seconds=start,end_seconds=end,low_confidence=candidate['low_confidence'],events=[],status='manual_reference_not_confirmation')
  groups[k]['events'].append(dict(event_id=eid,revision=er))
 return list(groups.values()),truncated

def video_event_rows_batch(event_ids=None,pairs=None):
 if event_ids is not None:
  keys=list(dict.fromkeys(event_ids))[:30]
  where='l.event_id IN ('+','.join('?'*len(keys))+')';args=keys
 else:
  keys=list(dict.fromkeys(pairs or []))[:30]
  where='('+' OR '.join('(l.provider=? AND l.remote_id=?)' for _ in keys)+')';args=[v for pair in keys for v in pair]
 if not keys:return {}
 now=int(time.time());results={key:[] for key in keys}
 with db() as c:
  external_yt_attach(c)
  for schema in ('main','yt'):
   rows=c.execute(f"""SELECT l.provider,l.remote_id,l.segment_id,l.event_id,l.video_revision,l.event_revision,l.manifest_sha,l.start,l.end,l.note,l.created,
    v.title,v.url,v.revision,r.manifest,r.state,e.revision,e.title,e.verification
    FROM {schema}.video_event_links l JOIN {schema}.external_entries v ON v.provider=l.provider AND v.remote_id=l.remote_id
    JOIN {schema}.video_review r ON r.provider=v.provider AND r.remote_id=v.remote_id AND r.revision=v.revision
    JOIN main.editorial_events e ON e.event_id=l.event_id
    WHERE {where} AND (v.provider<>'youtube' OR v.last_seen>=?) ORDER BY l.created DESC LIMIT 300""",args+[now-EXT_YT_TTL]).fetchall()
   for row in rows:
    p,vid,seg,eid,vr,er,sha,start,end,note,created,title,url,actual_rev,manifest,state,actual_event_rev,event_title,ver=row
    fresh=vr==actual_rev and bool(manifest) and sha==hashlib.sha256(manifest.encode()).hexdigest() and state!='discarded' and er==actual_event_rev and ver!='unavailable'
    key=eid if event_ids is not None else (p,vid)
    if len(results[key])<30:results[key].append(dict(provider=p,id=vid,segment=seg,event_id=eid,start=start,end=end,note=note,title=title,url=url,event_title=event_title,current=fresh))
 return results
EDITORIAL_TOPIC_TERMS={
 'auction':('аукцион','торги','ставк','выиграл лот'),
 'complaint':('жалоб','наказан','вердикт','бан','опровержен'),
 'official_update':('обновлен','патчноут','патч','новый батл','баланс'),
 'secondary_change':('предмет','крафт','характеристик','свойств'),
}
EDITORIAL_GAME_TERMS={
 'отель':('отел','гостиниц'),'бизнес':('бизнес','азс','нефт','магазин'),'недвижимость':('недвижим','дом','особняк'),
 'семьи':('семейн','семья','захват'),'транспорт':('транспорт','машин','автомобил'),'экономика':('экономик','зарплат','фарм','заработ'),
 'премиум':('премиум','батл пасс','battle pass'),'инвентарь':('инвентар','предмет','крафт'),'торги':('аукцион','торги','ставк'),
 'правила':('правил','жалоб','наказан','вердикт','опровержен')
}
def editorial_topic_tags(text):
 t=text.casefold()
 return {tag for tag,words in EDITORIAL_GAME_TERMS.items() if any(re.search(r'(?<![а-яёa-z0-9])'+re.escape(word),t) for word in words)}
def editorial_video_suggestions(provider,remote,segment):
 if provider not in VIDEO_PROVIDERS or not isinstance(remote,str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}' if provider=='youtube' else r'[a-f0-9]{32}',remote) or type(segment) is not int:return []
 now=int(time.time())
 with (external_yt_db() if provider=='youtube' else db()) as c:
  row=c.execute("""SELECT e.title,r.manifest,e.published_label FROM external_entries e JOIN video_review r ON r.provider=e.provider AND r.remote_id=e.remote_id AND r.revision=e.revision
   WHERE e.provider=? AND e.remote_id=? AND r.state<>'discarded' AND (e.provider<>'youtube' OR e.last_seen>=?)""",(provider,remote,now-EXT_YT_TTL)).fetchone()
 if not row or not row[1]:return []
 manifest=json.loads(video_manifest(row[1]))
 candidate=next((x for x in manifest['candidates'] if x['id']==segment),None)
 if not candidate:return []
 # Only curated gameplay concepts and explicit server names; no nickname matching.
 text=' '.join((row[0],*candidate['topics'])).casefold()
 tags=editorial_topic_tags(text)
 kinds={k for k,words in EDITORIAL_TOPIC_TERMS.items() if any(re.search(r'(?<![а-яёa-z0-9])'+re.escape(w),text) for w in words)}
 servers={v['server'] for v in EXT_FORUM_CONFIG.values() if re.search(r'(?<![a-z0-9])'+re.escape(v['server'].casefold())+r'(?![a-z0-9])',text)}
 if not tags and not servers:return []
 with db() as c:
  c.create_function('editorial_stamp',1,lambda v:editorial_source_stamp(v,now),deterministic=True)
  video_ts=editorial_source_stamp(row[2],now)
  candidates=c.execute("""SELECT e.event_id,e.title,e.scope,e.kind,e.verification,coalesce(max(editorial_stamp(x.published_label)),0) AS source_ts
   FROM editorial_events e LEFT JOIN editorial_members m ON m.event_id=e.event_id LEFT JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
   WHERE e.verification NOT IN ('conflict','unavailable') GROUP BY e.event_id ORDER BY e.updated DESC LIMIT 1000""").fetchall()
 out=[]
 for eid,title,scope,kind,verification,event_ts in candidates:
  if video_ts and event_ts and abs(video_ts-event_ts)>30*86400:continue
  scopes=set(scope.split(', ')) if scope else set()
  if servers and scopes and not servers&scopes:continue
  same_server=bool(servers&scopes)
  shared=tags&editorial_topic_tags(title)
  same_kind=kind in kinds
  if not shared or not (same_server and same_kind or len(shared)>=2):continue
  score=4*same_server+3*same_kind+2*len(shared)
  reason=('тот же явно указанный сервер; ' if same_server else '')+('тип события; ' if same_kind else '')+', '.join(sorted(shared))
  out.append((score,eid,title,scope,reason))
 return sorted(out,key=lambda r:(-r[0],r[1]))[:5]

# Reverse discovery: from a current editorial card to candidate video metadata.
# No transcripts, raw chat, OCR, person search, network calls or automatic facts.
def youtube_official_pointer_rows(c,targets,now):
 # Exact observed public links only. Caller supplies current official
 # source URLs, not guessed titles. No descriptions or video contents read.
 valid=sorted(set(x for x in targets if isinstance(x,str) and any(u==x for k,u in official_direct_reference(x))))[:50]
 if not valid:return []
 if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')}:
  if c.execute('PRAGMA query_only').fetchone()[0]:
   if not workspace_read_yt_attach(c):return []
  else:external_yt_attach(c)
 rows=c.execute("""SELECT f.video_id,f.kind,f.target_url,e.title,e.url,e.revision,e.published_label,f.checked
 FROM yt.youtube_official_citations f JOIN yt.external_entries e ON e.provider='youtube' AND e.remote_id=f.video_id AND e.revision=f.revision
 JOIN yt.youtube_description_check d ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
 LEFT JOIN yt.video_review r ON r.provider='youtube' AND r.remote_id=f.video_id AND r.revision=f.revision
 WHERE f.target_url IN ("""+','.join('?' for _ in valid)+""") AND f.checked BETWEEN ? AND ? AND e.last_seen>=? AND coalesce(r.state,'new')<>'discarded'
 AND EXISTS(SELECT 1 FROM yt.external_refs x JOIN main.external_sources s ON s.id=x.source_id WHERE x.provider='youtube' AND x.remote_id=f.video_id AND s.enabled=1)
 ORDER BY f.checked DESC,f.video_id LIMIT 400""",(*valid,now-EXT_YT_TTL,now,now-EXT_YT_TTL)).fetchall()
 found={}
 for vid,kind,target,title,url,rev,date,checked in rows:
  if not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid) or url!='https://www.youtube.com/watch?v='+vid or video_game_scope(title)=='other':continue
  if not now-7*86400<=editorial_source_stamp(date,now)<=now:continue
  item=found.setdefault(vid,dict(provider='youtube',id=vid,url=url,revision=rev,title_as_source_label=title[:250],publication_date=date,checked=checked,known_post_ids=[],kind='official_source_pointer',targets=[],independent_confirmation=False,content_verified=False))
  if target not in item['targets']:item['targets'].append(target)
 return list(found.values())[:20]

def editorial_video_exact_references(c,brief,now):
 if brief['event_id'].startswith('official:'):
  targets=[]
  for record in brief.get('source_records',[]):
   url=record.get('url');remote=brief['event_id'].split(':',1)[1]
   if record.get('provider')!='official_help' or editorial_identity('official_help',remote,url)!=brief['event_id']:continue
   if c.execute("SELECT 1 FROM external_entries e WHERE provider='official_help' AND remote_id=? AND url=? AND revision=? AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider=e.provider AND r.remote_id=e.remote_id)",(remote,url,record['revision'])).fetchone():targets.append(url)
  return youtube_official_pointer_rows(c,targets,now)
 if not brief['event_id'].startswith('forum:'):return []
 tid=brief['event_id'].split(':')[1];known=set()
 for record in brief['source_records']:
  for url in (record.get('url'),record.get('reply_url')):
   m=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/'+tid+r'/post-([1-9][0-9]{0,19})',url) if isinstance(url,str) else None
   if m:known.add(m[1])
 # Post-only canonical links may be used only for IDs already proven to
 # belong to this current event by its source records; never resolve live.
 known=sorted(known)
 predicate='f.thread_id=?'
 params=[tid]
 if known:
  predicate+=" OR (f.thread_id='' AND f.post_id IN ("+','.join('?' for _ in known)+'))'
  params.extend(known)
 # Indexed exact thread-ID lookup. Only fresh observations associated with the
 # current public video revision. No live API and no description export.
 rows=c.execute('''SELECT f.video_id,f.post_id,e.title,e.url,e.revision,e.published_label,f.checked
  FROM yt.youtube_forum_citations f JOIN yt.external_entries e ON e.provider='youtube' AND e.remote_id=f.video_id AND e.revision=f.revision
  JOIN yt.youtube_description_check d ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
  LEFT JOIN yt.video_review r ON r.provider='youtube' AND r.remote_id=f.video_id AND r.revision=f.revision
  WHERE ('''+predicate+''') AND f.checked BETWEEN ? AND ? AND e.last_seen>=? AND coalesce(r.state,'new')<>'discarded'
  AND EXISTS(SELECT 1 FROM yt.external_refs x JOIN main.external_sources s ON s.id=x.source_id WHERE x.provider='youtube' AND x.remote_id=f.video_id AND s.enabled=1)
  ORDER BY f.checked DESC,f.video_id,f.post_id LIMIT 401''',(*params,now-EXT_YT_TTL,now,now-EXT_YT_TTL)).fetchall()
 found={}
 for vid,pid,title,url,rev,date,checked in rows[:400]:
  if not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid) or url!='https://www.youtube.com/watch?v='+vid or video_game_scope(title)=='other':continue
  item=found.setdefault(vid,dict(provider='youtube',id=vid,url=url,revision=rev,title_as_source_label=title[:250],publication_date=date,checked=checked,known_post_ids=[],kind='same_thread_reference',independent_confirmation=False))
  if pid in known and pid not in item['known_post_ids']:item['known_post_ids'].append(pid);item['kind']='same_known_post'
 return sorted(found.values(),key=lambda r:(bool(r['known_post_ids']),r['checked'],r['id']),reverse=True)[:20]

def editorial_context_video(event_id,revision,now=None):
 if not editorial_event_id_valid(event_id) or type(revision) is not int or not 1<=revision<=2**31-1:raise ValueError('bad context request')
 now=int(time.time()) if now is None else now
 if type(now) is not int:raise ValueError('clock')
 with db() as c:
  external_yt_attach(c);c.execute('BEGIN')
  try:editorial_current_for_relation(c,event_id,revision)
  except ValueError as exc:raise RuntimeError('event changed') from exc
  brief=editorial_brief_read(c,event_id,revision)
  event_tags=editorial_topic_tags(brief['headline_as_source_label'])
  result=dict(event_id=event_id,revision=revision,title_as_source_label=brief['headline_as_source_label'],kind=brief['kind'],scope=brief['server_labels_not_verified'],candidates=[],scanned=0,truncated_scan=False,reason=None,method='metadata_topic_time_v1',cost='0_API_calls',independent_confirmation=False,human_review_required=True)
  result['exact_references']=editorial_video_exact_references(c,brief,now)
  if brief['verification'] in ('conflict','unavailable'):
   result['reason']='event_conflict_or_unavailable';return result
  # Only specific curated gameplay terms, never names, nickname tokens, title substrings.
  if not event_tags-{'торги','правила'}:
   result['reason']='no_gameplay_topic';return result
  dates=[editorial_source_stamp(record.get('source_date'),now) for record in brief['source_records']]
  source_ts=max(dates,default=0)
  if not source_ts:
   result['reason']='event_date_unknown';return result
  scopes=set((brief['server_labels_not_verified'] or '').split(', '))- {''}
  if len(scopes)>1:
   result['reason']='ambiguous_server';return result
  server_names=sorted({v['server'] for v in EXT_FORUM_CONFIG.values()},key=lambda v:(-len(v),v))
  server_rx=[(name,re.compile(r'(?<![а-яёa-z0-9])'+re.escape(name.casefold())+r'(?![а-яёa-z0-9])')) for name in server_names]
  kind_terms=EDITORIAL_TOPIC_TERMS.get(brief['kind'],())
  kind_rx=[re.compile(r'(?<![а-яёa-z0-9])'+re.escape(term)) for term in kind_terms]
  c.create_function('editorial_stamp',1,lambda v:editorial_source_stamp(v,now),deterministic=True)
  # Bound scan at 4000 dated rows (existing catalogue ~2500), and avoid manifests.
  # Latest activity of a forum thread isn't the event date; a date-window match is only a clue.
  rows=c.execute("""SELECT e.provider,e.remote_id,e.title,e.url,e.revision,e.published_label,e.flags,coalesce(r.state,'new')
   FROM (SELECT provider,remote_id,title,url,revision,published_label,flags,last_seen FROM main.external_entries WHERE provider='rutube'
    UNION ALL SELECT provider,remote_id,title,url,revision,published_label,flags,last_seen FROM yt.external_entries WHERE provider='youtube' AND last_seen>=?) e
   LEFT JOIN (SELECT provider,remote_id,revision,state FROM main.video_review WHERE provider='rutube' UNION ALL
    SELECT provider,remote_id,revision,state FROM yt.video_review WHERE provider='youtube') r
    ON r.provider=e.provider AND r.remote_id=e.remote_id AND r.revision=e.revision
   WHERE editorial_stamp(e.published_label) BETWEEN ? AND ? AND coalesce(r.state,'new')<>'discarded'
   ORDER BY editorial_stamp(e.published_label) DESC,e.provider,e.remote_id LIMIT 4001""",(now-EXT_YT_TTL,max(1,source_ts-14*86400),min(now+3600,source_ts+14*86400))).fetchall()
  result['scanned']=min(4000,len(rows));result['truncated_scan']=len(rows)>4000
  out=[]
  for provider,remote,title,url,rev,date,flags,state in rows[:4000]:
   if not isinstance(title,str) or len(title)>2000 or type(rev) is not int or rev<1:continue
   if provider=='youtube' and isinstance(remote,str) and re.fullmatch(r'[A-Za-z0-9_-]{11}',remote):canonical='https://www.youtube.com/watch?v='+remote
   elif provider=='rutube' and isinstance(remote,str) and re.fullmatch(r'[a-f0-9]{32}',remote):canonical='https://rutube.ru/video/'+remote+'/'
   else:continue
   if url!=canonical or video_game_scope(title)=='other':continue
   # Only explicit Arizona titles are considered; unknown-channel content stays in the normal video inbox.
   if video_game_scope(title)!='arizona':continue
   low=title.casefold()
   same_kind=any(rx.search(low) for rx in kind_rx)
   if not same_kind:continue
   matching=event_tags&editorial_topic_tags(title)
   if not matching-{'торги','правила'}:continue
   servers={name for name,rx in server_rx if rx.search(low)}
   if scopes and servers and servers!=scopes:continue
   same_server=bool(scopes and servers==scopes)
   if not (same_server or len(matching)>=2):continue
   ts=editorial_source_stamp(date,now)
   days=abs(ts-source_ts)/86400
   score=4*same_server+3*same_kind+2*len(matching)+(2 if days<=2 else 1 if days<=7 else 0)
   out.append(dict(provider=provider,id=remote,url=url,revision=rev,title_as_source_label=title[:250],publication_date=date,review_state=state,
    score=score,topics=sorted(matching),server_label_match=same_server,kind_match=bool(same_kind),date_distance_days=round(days,1),status='candidate_not_confirmation'))
  result['candidates']=sorted(out,key=lambda r:(-r['score'],r['date_distance_days'],r['provider']!='youtube',r['id']))[:10]
  if not result['candidates']:result['reason']='no_strict_match'
  return result

def video_event_rows(event_id=None,provider=None,remote=None):
 if event_id is not None:return video_event_rows_batch(event_ids=[event_id]).get(event_id,[])
 if provider not in VIDEO_PROVIDERS or not isinstance(remote,str):raise ValueError('filter')
 return video_event_rows_batch(pairs=[(provider,remote)]).get((provider,remote),[])

external_yt_purge(int(time.time()))
def external_yt_attach(c):
 # Only needed for combined read views, never put API data into pulse.db.
 c.execute('ATTACH DATABASE ? AS yt',(str(DATA/'youtube-cache.db'),))
def workspace_read_db():
 # Local preview snapshot: read-only at SQLite open, not only after connect.
 return sqlite3.connect((DATA/'pulse.db').resolve().as_uri()+'?mode=ro',uri=True,timeout=30)
def workspace_read_yt_attach(c):
 if 'yt' in {r[1] for r in c.execute('PRAGMA database_list')}:return True
 path=DATA/'youtube-cache.db'
 if not path.is_file():return False
 uri=path.resolve().as_uri()+'?mode=ro'
 required={'external_entries','external_refs','video_review','youtube_forum_citations','youtube_official_citations','youtube_description_check'}
 try:
  from contextlib import closing
  with closing(sqlite3.connect(uri,uri=True,timeout=2)) as r:
   if not required<={x[0] for x in r.execute("SELECT name FROM sqlite_master WHERE type='table'")}:return False
  c.execute('ATTACH DATABASE ? AS yt',(uri,))
  return True
 except (sqlite3.Error,OSError):return False
def youtube_citation_stats(now=None):
 now=int(time.time()) if now is None else now
 with external_yt_db() as c:
  checked=dict(c.execute("SELECT d.state,count(*) FROM youtube_description_check d JOIN external_entries e ON e.provider='youtube' AND e.remote_id=d.video_id AND e.revision=d.revision WHERE d.checked BETWEEN ? AND ? GROUP BY d.state",(now-EXT_YT_TTL,now)))
  videos=c.execute("SELECT count(*) FROM external_entries WHERE provider='youtube' AND last_seen>=?",(now-EXT_YT_TTL,)).fetchone()[0]
  citations,with_links=c.execute("SELECT count(*),count(DISTINCT f.video_id) FROM youtube_forum_citations f JOIN external_entries e ON e.provider='youtube' AND e.remote_id=f.video_id AND e.revision=f.revision WHERE f.checked BETWEEN ? AND ?",(now-EXT_YT_TTL,now)).fetchone()
 return dict(checked=int(checked.get('ok',0)),description_absent=int(checked.get('absent',0)),videos=videos,citations=citations,with_links=with_links)

def external_yt_counts():
 with external_yt_db() as c:
  return dict(c.execute('SELECT r.source_id,count(*) FROM external_refs r JOIN external_entries e ON e.provider=r.provider AND e.remote_id=r.remote_id WHERE e.last_seen>=? GROUP BY r.source_id',(int(time.time())-EXT_YT_TTL,)))
def video_manifest(raw):
 if not isinstance(raw,str) or len(raw)>60000:raise ValueError('invalid manifest')
 v=json.loads(raw)
 if not isinstance(v,dict) or v.get('rights') not in ('owner','permission') or v.get('version')!='0.1':raise ValueError('manifest rights/version')
 if not isinstance(v.get('input_sha256'),str) or not re.fullmatch('[a-f0-9]{64}',v['input_sha256']):raise ValueError('manifest hash')
 duration=float(v['duration'])
 if not math.isfinite(duration) or not 0<duration<=14400:raise ValueError('manifest duration')
 entries=v.get('candidates')
 if not isinstance(entries,list) or len(entries)>100:raise ValueError('manifest candidates')
 ids=set();out=[]
 for r in entries:
  if not isinstance(r,dict) or type(r.get('id')) is not int or r['id']<=0 or r['id'] in ids:raise ValueError('candidate id')
  ids.add(r['id']);start,end=float(r['start']),float(r['end'])
  if not 0<=start<end<=duration+.001 or end-start>90:raise ValueError('candidate time')
  tags=r.get('topics')
  if not isinstance(tags,list) or not 1<=len(tags)<=8 or any(not isinstance(x,str) or not 0<len(x)<=100 for x in tags):raise ValueError('candidate topics')
  if type(r.get('low_confidence')) is not bool:raise ValueError('candidate confidence')
  # Minimal manifest only: no transcript/context, paths, media or secrets.
  out.append(dict(id=r['id'],start=start,end=end,topics=tags,low_confidence=r['low_confidence']))
 return json.dumps(dict(version='0.1',rights=v['rights'],input_sha256=v['input_sha256'],duration=duration,candidates=out),ensure_ascii=False)
def video_worker_init():
 with db() as c:
  c.execute("CREATE TABLE IF NOT EXISTS video_worker_tokens(id TEXT PRIMARY KEY,digest TEXT NOT NULL,created INTEGER NOT NULL,expires INTEGER NOT NULL,revoked INTEGER DEFAULT 0,last_used INTEGER DEFAULT 0)")
  c.execute("CREATE TABLE IF NOT EXISTS video_worker_calls(token_id TEXT NOT NULL,ts INTEGER NOT NULL)")
  c.execute('CREATE INDEX IF NOT EXISTS video_worker_calls_ts ON video_worker_calls(ts)')
video_worker_init()
def video_worker_issue(now=None):
 now=int(time.time()) if now is None else now
 ident=secrets.token_hex(8);token=ident+'.'+secrets.token_urlsafe(32)
 digest=hashlib.sha256(token.encode()).hexdigest()
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM video_worker_tokens WHERE expires<? OR revoked=1',(now-7*86400,))
  if c.execute('SELECT count(*) FROM video_worker_tokens WHERE expires>? AND revoked=0',(now,)).fetchone()[0]>=4:raise ValueError('worker token limit')
  c.execute('INSERT INTO video_worker_tokens(id,digest,created,expires) VALUES(?,?,?,?)',(ident,digest,now,now+7*86400))
 return token
def video_worker_revoke(ident):
 if not re.fullmatch('[a-f0-9]{16}',ident):raise ValueError('token id')
 with db() as c:c.execute('UPDATE video_worker_tokens SET revoked=1 WHERE id=?',(ident,))
def video_worker_list():
 with db() as c:return c.execute('SELECT id,created,expires,revoked,last_used FROM video_worker_tokens ORDER BY created DESC LIMIT 20').fetchall()
def video_worker_valid(c,token,now):
 if not isinstance(token,str) or not re.fullmatch(r'[a-f0-9]{16}\.[A-Za-z0-9_-]{43}',token):return None
 ident=token.split('.',1)[0]
 row=c.execute('SELECT digest,expires,revoked FROM video_worker_tokens WHERE id=?',(ident,)).fetchone()
 if not row or row[1]<=now or row[2] or not hmac.compare_digest(row[0],hashlib.sha256(token.encode()).hexdigest()):return None
 return ident
def video_worker_apply(c,provider,remote,rev,manifest,now):
 row=c.execute("SELECT revision FROM external_entries WHERE provider=? AND remote_id=? AND (provider<>'youtube' OR last_seen>=?)",(provider,remote,now-EXT_YT_TTL)).fetchone()
 if not row or row[0]!=rev:raise LookupError('stale or unknown source')
 old=c.execute('SELECT revision,state,note,manifest FROM video_review WHERE provider=? AND remote_id=?',(provider,remote)).fetchone()
 if old and old[0]==rev:
  if old[3]==manifest:return 'already_imported'
  if old[1] in ('reviewed','discarded') or old[3]:raise LookupError('editorial review exists')
 note=old[2] if old and old[0]==rev else ''
 c.execute("""INSERT INTO video_review VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider,remote_id) DO UPDATE SET revision=excluded.revision,
 state=excluded.state,note=excluded.note,manifest=excluded.manifest,updated=excluded.updated""",(provider,remote,rev,'review',note,manifest,now))
 return 'imported'
def video_worker_import(token,payload,now=None):
 now=int(time.time()) if now is None else now
 if not isinstance(payload,dict) or set(payload)!= {'provider','id','revision','confirmed','manifest'} or payload['confirmed'] is not True:raise ValueError('rights confirmation required')
 provider,remote,rev=payload['provider'],payload['id'],payload['revision']
 if provider not in VIDEO_PROVIDERS or not isinstance(remote,str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}' if provider=='youtube' else r'[a-f0-9]{32}',remote) or type(rev) is not int or not 1<=rev<=1000000000:raise ValueError('invalid source')
 manifest=video_manifest(json.dumps(payload['manifest'],ensure_ascii=False))
 # Count authenticated attempts even if a stale revision is rejected.
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  ident=video_worker_valid(c,token,now)
  if not ident:raise PermissionError('worker auth')
  c.execute('DELETE FROM video_worker_calls WHERE ts<=?',(now-3600,))
  if c.execute('SELECT count(*) FROM video_worker_calls WHERE token_id=?',(ident,)).fetchone()[0]>=60:raise BlockingIOError('worker rate')
  c.execute('INSERT INTO video_worker_calls VALUES(?,?)',(ident,now))
 # Serialize revocation with applying; lock ordering matches external_yt_save.
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if video_worker_valid(c,token,now)!=ident:raise PermissionError('worker auth')
  if provider=='youtube':
   with external_yt_db() as y:
    y.execute('BEGIN IMMEDIATE');result=video_worker_apply(y,provider,remote,rev,manifest,now)
  else:result=video_worker_apply(c,provider,remote,rev,manifest,now)
  c.execute('UPDATE video_worker_tokens SET last_used=? WHERE id=?',(now,ident))
 return result

def video_change(provider,remote,rev,state,note='',manifest=None,clear=False):
 if provider not in VIDEO_PROVIDERS or state not in VIDEO_STATES or not isinstance(note,str) or len(note)>500:raise ValueError('invalid review')
 if manifest is not None:manifest=video_manifest(manifest)
 with (external_yt_db() if provider=='youtube' else db()) as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute("SELECT revision FROM external_entries WHERE provider=? AND remote_id=? AND (provider<>'youtube' OR last_seen>=?)",(provider,remote,int(time.time())-EXT_YT_TTL)).fetchone()
  if not row or row[0]!=rev:raise ValueError('stale or unknown video')
  old=c.execute('SELECT revision,manifest FROM video_review WHERE provider=? AND remote_id=?',(provider,remote)).fetchone()
  retained=old[1] if old and old[0]==rev and not clear else ''
  c.execute("""INSERT INTO video_review VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider,remote_id) DO UPDATE SET
   revision=excluded.revision,state=excluded.state,note=excluded.note,manifest=excluded.manifest,updated=excluded.updated""",
   (provider,remote,rev,state,note,manifest if manifest is not None else retained,int(time.time())))
VIDEO_NEWS_LEAD_PATTERNS={
 'Аукцион':r'(?<![а-яёa-z])(?:аукцион[а-яё]*|торги)(?![а-яёa-z])',
 'Жалоба / наказание':r'(?<![а-яёa-z])(?:жалоб[а-яё]*|разбан[а-яё]*|бан(?:а|у|ом|е)?|наказани[а-яё]*)(?![а-яёa-z])',
 'Обновление / событие':r'(?<![а-яёa-z])(?:обновлен[а-яё]*|патчноут[а-яё]*|новый сезон|зимняя лихорадка|новый батл пасс)(?![а-яёa-z])',
 'Слух / расследование':r'(?<![а-яёa-z])(?:инсайд[а-яё]*|слив[а-яё]*|расследован[а-яё]*)(?![а-яёa-z])'}

def youtube_news_lead_pointers(c,vid,rev,now):
 # Exact links from the current public description, not verified claims.
 pointers=[]
 for kind,url in c.execute("""SELECT f.kind,f.target_url FROM yt.youtube_official_citations f JOIN yt.youtube_description_check d
 ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
 WHERE f.video_id=? AND f.revision=? AND f.checked BETWEEN ? AND ? ORDER BY f.kind,f.target_url LIMIT 5""",(vid,rev,now-EXT_YT_TTL,now)):
  if (kind,url) in official_direct_reference(url):pointers.append(dict(kind=kind,url=url))
 for tid,pid in c.execute("""SELECT f.thread_id,f.post_id FROM yt.youtube_forum_citations f JOIN yt.youtube_description_check d
 ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
 WHERE f.video_id=? AND f.revision=? AND f.checked BETWEEN ? AND ? ORDER BY f.thread_id,f.post_id LIMIT 5""",(vid,rev,now-EXT_YT_TTL,now)):
  if not (tid or pid) or any(x and not re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in (tid,pid)):continue
  url='https://forum.arizona-rp.com/'+('threads/'+tid+'/'+('post-'+pid if pid else '') if tid else 'posts/'+pid+'/')
  pointers.append(dict(kind='forum',url=url))
 return pointers[:6]

def video_priority_shortlist(now=None):
 now=int(time.time()) if now is None else now
 with db() as c:return video_priority_shortlist_read(c,now)

def video_priority_shortlist_read(c,now):
 # Shared with the newsdesk, bounded current metadata, no network or media.
 if 'yt' not in {r[1] for r in c.execute('PRAGMA database_list')}:
  if c.execute('PRAGMA query_only').fetchone()[0]:
   if not workspace_read_yt_attach(c):return dict(items=[],candidates=None,groups=None,scanned=0,truncated=False,available=False,reason='video_cache_unavailable',publication_ready=False)
  else:external_yt_attach(c)
 c.create_function('editorial_stamp',1,lambda v:editorial_source_stamp(v,now),deterministic=True)
 c.create_function('video_scope',1,video_game_scope,deterministic=True)
 rows=c.execute("""SELECT e.remote_id,e.title,e.revision,e.published_label,e.url,
   (SELECT min(s.label) FROM yt.external_refs x JOIN main.external_sources s ON s.id=x.source_id
    WHERE x.provider='youtube' AND x.remote_id=e.remote_id AND s.enabled=1 AND x.last_seen BETWEEN ? AND ?) AS channel_label,
   EXISTS(SELECT 1 FROM yt.external_refs x JOIN main.external_sources s ON s.id=x.source_id
     WHERE x.provider='youtube' AND x.remote_id=e.remote_id AND s.enabled=1 AND x.last_seen BETWEEN ? AND ? AND s.id='youtube.UCXotYezBideUT6nfBryO1uw') AS official_channel,
   EXISTS(SELECT 1 FROM yt.youtube_forum_citations f JOIN yt.youtube_description_check d
    ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
    WHERE f.video_id=e.remote_id AND f.revision=e.revision AND f.checked BETWEEN ? AND ?) AS forum_ref,
   EXISTS(SELECT 1 FROM yt.youtube_official_citations f JOIN yt.youtube_description_check d
    ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok'
    WHERE f.video_id=e.remote_id AND f.revision=e.revision AND f.checked BETWEEN ? AND ?) AS official_ref,
   coalesce(r.state,'new')
   FROM yt.external_entries e LEFT JOIN yt.video_review r ON r.provider=e.provider AND r.remote_id=e.remote_id AND r.revision=e.revision
   WHERE e.provider='youtube' AND e.last_seen>=? AND e.last_seen<=? AND video_scope(e.title)<>'other'
    AND e.flags NOT LIKE '%трансляция/премьера%' AND editorial_stamp(e.published_label) BETWEEN ? AND ?
    AND coalesce(r.state,'new') IN ('new','review','await_media') AND coalesce(r.manifest,'')=''
    AND EXISTS(SELECT 1 FROM yt.external_refs x JOIN main.external_sources s ON s.id=x.source_id
      WHERE x.provider='youtube' AND x.remote_id=e.remote_id AND s.enabled=1 AND x.last_seen BETWEEN ? AND ?)
   ORDER BY editorial_stamp(e.published_label) DESC,e.remote_id LIMIT 1001""",
   (now-EXT_YT_TTL,now,now-EXT_YT_TTL,now,now-EXT_YT_TTL,now,now-EXT_YT_TTL,now,now-EXT_YT_TTL,now,now-7*86400,now,now-EXT_YT_TTL,now)).fetchall()
 candidates=[]
 for vid,title,revision,pub,url,channel,official,forum,official_ref,state in rows[:1000]:
  if not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid) or url!='https://www.youtube.com/watch?v='+vid:continue
  if video_game_scope(title)!='arizona' and not (forum or official_ref or official):continue
  topics=sorted(editorial_topic_tags(title))
  event_topics=sorted(k for k,rx in VIDEO_NEWS_LEAD_PATTERNS.items() if re.search(rx,title,re.I))
  if not (topics or official or forum or official_ref or event_topics):continue
  ts=editorial_source_stamp(pub,now);age=now-ts
  score=35*bool(forum)+35*bool(official_ref)+25*bool(official)+min(15,5*len(topics))+min(20,10*len(event_topics))+(20 if age<=86400 else 12 if age<=3*86400 else 5)
  candidates.append(dict(id=vid,title=title,revision=revision,date=pub,channel=channel,official=bool(official),forum_ref=bool(forum),
   official_ref=bool(official_ref),topics=topics,event_topics=event_topics,score=score,stamp=ts,state=state,rights='not_established',
   independent_confirmation=False,content_verified=False,publication_ready=False))
 ranked=sorted(candidates,key=lambda x:(-x['score'],-x['stamp'],x['id']))
 groups={}
 for item in ranked:
  key=(item['channel'],' '.join(item['title'].casefold().split()))
  if key in groups:groups[key]['same_title_count']+=1
  else:groups[key]=dict(item,same_title_count=1)
 first=[];rest=[];channels=set()
 for item in groups.values():
  if item['channel'] not in channels:
   channels.add(item['channel']);first.append(item)
  else:rest.append(item)
 selected=sorted((first+rest)[:12],key=lambda x:(-x['score'],-x['stamp'],x['id']))
 for x in selected:x['pointers']=youtube_news_lead_pointers(c,x['id'],x['revision'],now)
 return dict(items=selected,candidates=len(candidates),groups=len(groups),scanned=min(1000,len(rows)),truncated=len(rows)>1000,publication_ready=False)

def video_rows(query):
 state=query.get('state',['all'])[0]
 text=query.get('q',[''])[0][:200].casefold()
 raw_page=query.get('p',['1'])[0]
 page=max(1,min(1000,int(raw_page) if re.fullmatch('[0-9]{1,6}',raw_page) else 1))
 source=query.get('source',[''])[0]
 source=source if source in EXTERNAL_SPECS and EXTERNAL_SPECS[source][0] in VIDEO_PROVIDERS else ''
 game=query.get('game',['all'])[0];game=game if game in ('arizona','unknown') else 'all'
 fresh=query.get('fresh',['all'])[0];fresh=fresh if fresh in ('day','week','archive','unknown') else 'all'
 now=int(time.time())
 where="e.provider IN ('rutube','youtube') AND video_scope(e.title)<>'other' AND (e.provider<>'youtube' OR e.last_seen>=?) AND (instr(casefold(e.title),?)>0 OR instr(casefold(e.remote_id),?)>0)"
 args=[now-EXT_YT_TTL,text,text]
 if state in VIDEO_STATES:
  where+=" AND CASE WHEN r.revision=e.revision THEN r.state ELSE 'new' END=?";args.append(state)
 if source:
  where+=" AND EXISTS(SELECT 1 FROM refs z WHERE z.source_id=? AND z.provider=e.provider AND z.remote_id=e.remote_id)";args.append(source)
 if game=='arizona':where+=" AND e.flags LIKE 'Аризона%'"
 elif game=='unknown':where+=" AND e.flags NOT LIKE 'Аризона%'"
 if fresh in ('day','week'):
  where+=' AND editorial_stamp(e.published_label)>=?';args.append(now-(86400 if fresh=='day' else 7*86400))
 elif fresh=='archive':
  where+=' AND editorial_stamp(e.published_label)>0 AND editorial_stamp(e.published_label)<?';args.append(now-7*86400)
 elif fresh=='unknown':where+=' AND editorial_stamp(e.published_label)=0'
 cte="WITH refs AS (SELECT * FROM main.external_refs UNION ALL SELECT * FROM yt.external_refs)"
 src=" FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries) e LEFT JOIN (SELECT * FROM main.video_review UNION ALL SELECT * FROM yt.video_review) r ON r.provider=e.provider AND r.remote_id=e.remote_id WHERE "+where
 with db() as c:
  external_yt_attach(c)
  c.create_function('casefold',1,lambda text:(text or '').casefold(),deterministic=True)
  c.create_function('editorial_stamp',1,lambda v:editorial_source_stamp(v,now),deterministic=True)
  c.create_function('video_scope',1,video_game_scope,deterministic=True)
  n=c.execute(cte+" SELECT count(*)"+src,args).fetchone()[0];page=min(page,max(1,(n+29)//30))
  rows=c.execute(cte+""" SELECT e.provider,e.remote_id,e.title,e.url,e.revision,e.baseline,e.published_label,e.flags,
   CASE WHEN r.revision=e.revision THEN r.state ELSE 'new' END,
   coalesce(r.note,''),CASE WHEN r.revision=e.revision THEN coalesce(r.manifest,'') ELSE '' END,
   CASE WHEN r.revision IS NOT NULL AND r.revision<>e.revision THEN 1 ELSE 0 END,
   coalesce((SELECT min(s.label) FROM refs z JOIN external_sources s ON s.id=z.source_id WHERE z.provider=e.provider AND z.remote_id=e.remote_id),'')
   """+src+" ORDER BY editorial_stamp(e.published_label) DESC,e.first_seen DESC,e.remote_id LIMIT 30 OFFSET ?",args+[(page-1)*30]).fetchall()
 return rows,n,page
# Public first-party category cards may include the article body inside
# the same already-polled hyperlink. No extra article request or stored prose.
HELP_CONTEXT_MECHANICS={'sim_auction','item_market','interserver','anticheat','battle_pass','mining'}
HELP_MECHANIC_LABELS={'sim_auction':'SIM-аукцион','item_market':'Item Market','interserver':'Межсерверные перелёты','anticheat':'Античит','battle_pass':'Боевой пропуск','mining':'Майнинг'}
HELP_CHANGE_SUBJECTS={
 'sim_auction':r'(?:сим|sim)[- ]?карт', 'item_market':r'item market|айтем маркет', 'interserver':r'межсерверн', 'anticheat':r'античит',
 'battle_pass':r'боевой пропуск|боевого пропуска', 'family':r'семейн|семья|семьи|семью', 'auction':r'аукцион|торги',
 'transport':r'автомобил|транспорт|электрокар', 'inventory':r'инвентар|предмет|аксессуар|ларец|ларц', 'market':r'рынок|рынка|автобазар',
 'performance':r'производительност|стабильност|фпс|fps', 'mining':r'майнинг', 'premium':r'премиум|vip', 'bonus':r'бонус|удач|шанс',
 'quest':r'квест|задани', 'snow':r'снег', 'skin':r'скин', 'bundle':r'набор', 'penalty':r'блокировк|наказани|бан'}
def help_listing_facts(title,body,now):
 if not isinstance(body,str) or not 1<=len(body)<=128000:return None
 text=' '.join(body.split());digest=hashlib.sha256(('official_listing_extractor_v1\n'+text).encode()).hexdigest()
 title_stamp=editorial_official_title_stamp(title,now)
 title_date=datetime.datetime.fromtimestamp(title_stamp,datetime.timezone.utc).date().isoformat() if title_stamp else ''
 def iso_dd(value):
  try:dt=datetime.datetime.strptime(value,'%d.%m.%Y').date()
  except ValueError:return ''
  return dt.isoformat() if 2013<=dt.year<=2100 else ''
 # Explicit effective date is different from heading, updated date or discovery.
 effective={iso_dd(m[1]) for m in re.finditer(r'(?i)\bдоступны\s+на\s+всех\s+серверах\s+с\s+(\d{2}\.\d{2}\.\d{4})(?!\d|\.\d)',text)}
 effective.discard('');effective_date=next(iter(effective)) if len(effective)==1 else ''
 updated=''
 stamp=re.search(r'(?i)\bобновлено\s+(Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{1,2}),\s+(20\d{2})\s*$',text)
 if stamp:
  try:updated=datetime.date(int(stamp[3]),('jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec').index(stamp[1].casefold())+1,int(stamp[2])).isoformat()
  except ValueError:pass
 claims=[];seen=set()
 # Numbered/bulleted card text. The first grammatical verb is a statement
 # from the official listing, never our assertion or a fabricated event.
 pattern=r'(?i)(?:^|(?<=[.!?;])\s*|(?:\b\d{1,3}\.\s+)|(?:[-•]\s+))[^\w]{0,12}((?:добавлен[аоы]?|исправлен[аоы]?|улучшен[аоы]?|повышен[аоы]?|понижен[аоы]?|увеличен[аоы]?|уменьшен[аоы]?|снижен[аоы]?|заменен[аоы]?|новый|новая|новое)\b[^.!?;]{4,320})'
 content_start=len(title) if text.startswith(title) else 0
 while content_start<len(text) and text[content_start].isspace():content_start+=1
 for m in re.finditer(pattern,text[content_start:]):
  fragment=m[1];first=fragment.split()[0].casefold().replace('ё','е')
  action=next((kind for pre,kind in (('добав','added'),('исправ','fixed'),('улучш','improved'),('повыш','increased'),('пониж','decreased'),('увелич','increased'),('уменьш','decreased'),('снижен','decreased'),('замен','changed'),('нов','added')) if first.startswith(pre)),'')
  if not action:continue
  subjects=[k for k,pat in HELP_CHANGE_SUBJECTS.items() if re.search(pat,fragment,re.I)][:4]
  if not subjects:continue
  nums=[]
  for n in re.finditer(r'(?i)(?<![\w.,])(?:(до)\s+)?([1-9][0-9]{0,8})(?:\s+(тыс|млн|млрд))?\s*(SA\$|VC\$|AZ[- ]?Coins?|%)(?![A-Za-zА-Яа-яЁё0-9])',fragment):
   scale={'тыс':1000,'млн':1000000,'млрд':1000000000}.get((n[3] or '').casefold(),1)
   value=int(n[2])*scale;unit=n[4].upper().replace('-','').replace(' ','')
   if unit in ('AZCOIN','AZCOINS'):unit='AZ'
   if unit=='%' and (scale!=1 or value>1000):continue
   nums.append(dict(value=value,unit=unit,qualifier='upper_bound_mentioned' if n[1] else 'mentioned'))
  # Only public game bundle names explicitly printed in an official item.
  bundle=re.search(r'(?i)\bновый набор\s+([A-Z][A-Z0-9]{2,19}(?:\s+[A-Z][A-Z0-9]{1,19}){0,2})\b',fragment)
  name=bundle[1] if bundle and re.fullmatch(r'[A-Z0-9]+(?: [A-Z0-9]+){0,2}',bundle[1]) else None
  row=dict(action=action,subjects=subjects,numerics=nums[:4],game_bundle=name,offset=[content_start+m.start(1),content_start+m.end(1)],source_hash=hashlib.sha256(fragment.encode()).hexdigest())
  signature=(action,tuple(subjects),json.dumps(nums,sort_keys=True),name)
  if signature in seen:continue
  seen.add(signature);claims.append(row)
  if len(claims)>=60:break
 shape='structured' if claims else 'card_text' if len(text)>len(title)+25 else 'title_only'
 return dict(body_hash=digest,shape=shape,title_date=title_date,effective_date=effective_date,updated_label=updated,claims=claims)

def external_parse_help_listing(raw,now):
 class Parser(html.parser.HTMLParser):
  def __init__(self):super().__init__(convert_charrefs=True);self.candidate=None;self.depth=0;self.heading=False;self.parts=[];self.body=[];self.size=0;self.overflow=False;self.items={};self.evidence={};self.skip=0
  def handle_starttag(self,tag,attrs):
   if tag in ('script','style','template'):self.skip+=1;return
   if self.skip:return
   if tag=='a':
    if self.candidate:self.depth+=1;return
    url=urllib.parse.urljoin(EXT_ROBOTS,dict(attrs).get('href',''));u=urllib.parse.urlsplit(url)
    m=re.fullmatch(r'/hc/arizona-rp/articles/([0-9]{6,20})-[A-Za-z0-9_-]+',u.path)
    self.candidate=(m[1],urllib.parse.urlunsplit(('https',u.netloc,u.path,'',''))) if m and u.scheme=='https' and u.netloc=='chatwoot.arizona-rp.com' else None
    self.depth=1 if self.candidate else 0;self.heading=False;self.parts=[];self.body=[];self.size=0;self.overflow=False
   elif self.candidate and tag in ('h2','h3','h4'):self.heading=True
  def handle_data(self,data):
   if self.skip or not self.candidate:return
   if self.heading and len(self.parts)<64:self.parts.append(data[:500])
   if self.size+len(data)<=128000:self.body.append(data);self.size+=len(data)
   else:self.overflow=True
  def handle_endtag(self,tag):
   if tag in ('script','style','template'):
    self.skip=max(0,self.skip-1);return
   if self.skip:return
   if tag in ('h2','h3','h4') and self.candidate:self.heading=False
   if tag=='a' and self.candidate:
    self.depth-=1
    if self.depth:return
    title=' '.join(' '.join(self.parts).split())[:250];key,url=self.candidate
    if title:
     self.items.setdefault(key,(title,url))
     row=help_listing_facts(title,' '.join(self.body),now) if not self.overflow else None
     if row:self.evidence.setdefault(key,row)
    self.candidate=None;self.heading=False;self.parts=[];self.body=[]
 p=Parser();p.feed(raw.decode('utf-8','strict'));p.close()
 if not p.items or len(p.items)>500:raise ValueError('unexpected_listing')
 return ([(key,title,url) for key,(title,url) in p.items.items()],p.evidence)

def external_parse_help(raw):
 return external_parse_help_listing(raw,int(time.time()))[0]

def official_help_body_upsert(c,remote,row,now,sid):
 if not isinstance(row,dict):return False
 rev=c.execute("SELECT revision FROM external_entries WHERE provider='official_help' AND remote_id=?",(remote,)).fetchone()
 if not rev:return False
 rev=rev[0]
 old=c.execute("SELECT body_hash,source_id FROM official_help_evidence WHERE article_id=? AND revision=?",(remote,rev)).fetchone()
 if old and old[1]!=sid and old[1]<sid and c.execute('SELECT 1 FROM external_sources WHERE id=? AND enabled=1',(old[1],)).fetchone():return False
 changed=bool(old and (old[0]!=row['body_hash'] or old[1]!=sid))
 if changed:
  c.execute("UPDATE external_entries SET revision=revision+1 WHERE provider='official_help' AND remote_id=? AND revision=?",(remote,rev));rev+=1
 c.execute("""INSERT INTO official_help_evidence VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(article_id,revision) DO UPDATE SET observed=excluded.observed""",
 (remote,rev,sid,row['body_hash'],row['shape'],row['title_date'],row['effective_date'],row['updated_label'],json.dumps(row['claims'],ensure_ascii=False),now))
 return changed

def official_help_packet(c,eid,now):
 if not isinstance(eid,str) or not re.fullmatch(r'official:[0-9]{6,20}',eid):return None
 remote=eid.split(':')[1]
 row=c.execute("""SELECT e.url,e.revision,e.title,h.body_hash,h.shape,h.title_date,h.effective_date,h.updated_label,h.claims,h.observed FROM external_entries e
 JOIN official_help_evidence h ON h.article_id=e.remote_id AND h.revision=e.revision
 WHERE e.provider='official_help' AND e.remote_id=? AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
 JOIN official_help_ingest_state st ON st.source_id=s.id AND st.last_full=r.last_seen
 WHERE r.provider=e.provider AND r.remote_id=e.remote_id AND r.source_id=h.source_id AND s.last_success BETWEEN ? AND ?)""",(remote,now-2*86400,now)).fetchone()
 if not row:return None
 url,rev,title,token,shape,title_date,effective_date,updated,raw,observed=row
 if editorial_identity('official_help',remote,url)!=eid:return None
 try:claims=json.loads(raw)
 except (TypeError,ValueError):return None
 if not isinstance(claims,list) or len(claims)>60 or not claims:return None
 effective=editorial_basis_stamp(effective_date,'official',now)
 return dict(method='official_listing_evidence_v1',url=url,source_revision=rev,source_token=token,title=title,title_date=title_date or None,effective_date=effective_date or None,updated_label=updated or None,publication_date=None,observed=observed,claims=claims,meaning='official_category_card_not_independent_article_fetch',recent_explicit_effective=bool(effective and now-7*86400<=effective<=now),publication_ready=False)

def official_help_history_read(c,query,now):
 # Source still listed in a recent public category response; older effective
 # dates are historical game context, not fresh events. Search only titles
 # and controlled mechanic/topic labels, never full raw content.
 if not isinstance(query,str) or len(query)>100:raise ValueError('query')
 q=' '.join(query.casefold().split())
 tags={k for k,pat in HELP_CHANGE_SUBJECTS.items() if re.search(pat,q,re.I)}
 tags.update(k for k,label in HELP_MECHANIC_LABELS.items() if q and q in label.casefold())
 rows=c.execute("""SELECT DISTINCT e.remote_id FROM external_entries e JOIN official_help_evidence h ON h.article_id=e.remote_id AND h.revision=e.revision
 WHERE e.provider='official_help' ORDER BY max(h.effective_date,h.title_date,h.updated_label) DESC LIMIT 200""").fetchall()
 out=[]
 for aid, in rows:
  packet=official_help_packet(c,'official:'+aid,now)
  if not packet:continue
  match_subject=tags&{tag for f in packet['claims'] for tag in f['subjects']}
  if q and q not in packet['title'].casefold() and not match_subject:continue
  matching=[x for x in packet['claims'] if not q or set(x['subjects'])&match_subject]
  out.append(dict(title=packet['title'],url=packet['url'],effective_date=packet['effective_date'],title_date=packet['title_date'],updated_label=packet['updated_label'],
   claim_count=len(packet['claims']),subjects=sorted({t for f in matching for t in f['subjects']})[:12],matching_claims=matching[:5],historical_context_only=True,publication_ready=False))
  if len(out)>=20:break
 return out

def forum_official_mechanic_context(c,eid,now):
 # A precise common topic and prior explicit effective date provides context
 # only, never evidence that a patch caused the complaint or auction outcome.
 case=forum_case_timeline(c,eid,now)
 if not case:return []
 mentions={}
 for post in case['posts']:
  if post['role']=='reply_statement' and post.get('status_crosscheck')!='same':continue
  ts=post['source_time']
  for claim in post['facts']:
   if claim['kind']=='game_mechanic_mentioned' and claim['value'] in HELP_CONTEXT_MECHANICS:
    mentions.setdefault(claim['value'],(ts,post['url'],claim['ref']))
 if not mentions:return []
 rows=c.execute("""SELECT DISTINCT e.remote_id FROM external_entries e JOIN official_help_evidence h ON h.article_id=e.remote_id AND h.revision=e.revision
 WHERE e.provider='official_help' AND h.effective_date<>'' ORDER BY h.effective_date DESC LIMIT 200""").fetchall()
 out=[];used=set()
 for aid, in rows:
  packet=official_help_packet(c,'official:'+aid,now)
  if not packet or not packet['effective_date']:continue
  stamp=editorial_basis_stamp(packet['effective_date'],'official',now)
  for claim in packet['claims']:
   keys=set(claim['subjects'])&mentions.keys()
   for key in sorted(keys):
    ts,forum_url,ref=mentions[key]
    if (aid,key) in used or not ts-90*86400<=stamp<(ts//86400)*86400:continue
    used.add((aid,key))
    out.append(dict(mechanic=key,mechanic_label=HELP_MECHANIC_LABELS[key],forum_url=forum_url,forum_ref=ref,official_url=packet['url'],official_title=packet['title'],
     effective_date=packet['effective_date'],claim=dict(action=claim['action'],subjects=claim['subjects'],numerics=claim['numerics'],offset=claim['offset'],source_hash=claim['source_hash']),
     relation='earlier_common_game_mechanic_context_only',causation_proven=False,independent_confirmation=False,publication_ready=False))
    if len(out)>=3:return out
 return out

def external_parse_rutube(raw,cid):
 data=json.loads(raw)
 if not isinstance(data,dict) or not isinstance(data.get('results'),list) or len(data['results'])>50:raise ValueError('unexpected_rutube_listing')
 items={}
 for x in data['results']:
  if not isinstance(x,dict) or str((x.get('author') or {}).get('id'))!=cid:raise ValueError('unexpected_rutube_author')
  if any(x.get(k) for k in ('is_hidden','is_deleted','is_paid','is_club','is_adult','is_audio')):continue
  ident=x.get('id');title=x.get('title')
  if not isinstance(ident,str) or not re.fullmatch(r'[0-9a-f]{32}',ident) or not isinstance(title,str):raise ValueError('invalid_rutube_item')
  title=' '.join(title.split())[:250]
  if not title:continue
  scope=video_game_scope(title)
  if scope=='other':continue
  flags='Аризона' if scope=='arizona' else 'Нужна проверка игры'
  pub=x.get('publication_ts','')
  if not isinstance(pub,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:Z|[+-]\d{2}:\d{2})?',pub):pub=''
  items.setdefault(ident,(ident,title,'https://rutube.ru/video/'+ident+'/',pub,flags))
 return list(items.values())
def external_parse_arzhub(raw):
 class Parser(html.parser.HTMLParser):
  def __init__(self):super().__init__(convert_charrefs=True);self.candidate=None;self.summary=False;self.parts=[];self.items={}
  def handle_starttag(self,tag,attrs):
   attrs=dict(attrs)
   if tag=='a':
    u=urllib.parse.urlsplit(urllib.parse.urljoin('https://arzhub.top/items/changes',attrs.get('href','')))
    m=re.fullmatch(r'/items/changes/(\d{4}-\d{2}-\d{2})',u.path)
    if m and u.scheme=='https' and u.netloc=='arzhub.top' and not u.query and not u.fragment:
     try:datetime.date.fromisoformat(m[1])
     except ValueError:return
     self.candidate=m[1];self.parts=[];self.summary=False
   elif tag=='span' and self.candidate and {'text-sm','text-neutral-400'}<=set(attrs.get('class','').split()):
    self.summary=True;self.parts=[]
  def handle_data(self,data):
   if self.summary and len(self.parts)<20:self.parts.append(data[:500])
  def handle_endtag(self,tag):
   if tag=='span' and self.summary:
    raw=' '.join(' '.join(self.parts).split())
    patterns=[('Новые',r'(\d+) нов(?:ых|ый|ые|ого) предмет'),('Переименованы',r'(\d+) переименован'),
      ('Выведены',r'(\d+) вывед(?:ен|ены|ено) из игры'),('Статы/свойства',r'(\d+) прав(?:ка|ки|ок) статов и свойств'),
      ('Описания',r'(\d+) прав(?:ка|ки|ок) описани')]
    values=[]
    for label,pat in patterns:
     m=re.search(pat,raw,re.I)
     if m and int(m[1])<=100000:values.append(f'{label}: {int(m[1])}')
    if values:
     date=self.candidate
     self.items[date]=(date,'Предметы · '+date+' · '+'; '.join(values),'https://arzhub.top/items/changes/'+date,date,
      'ArzHub — неофициальная сверка; дата обнаружения/выгрузки, не подтверждённая дата релиза')
    self.candidate=None;self.summary=False;self.parts=[]
   elif tag=='div' and self.candidate and not self.summary:self.candidate=None
 p=Parser();p.feed(raw.decode('utf-8','strict'));p.close()
 if not 1<=len(p.items)<=100:raise ValueError('unexpected_arzhub_listing')
 return list(p.items.values())
class ExternalNoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*args,**kwargs):return None
def external_get(url,etag='',modified=''):
 if url not in set(EXT_ROBOTS_BY_HOST.values()) and url not in {v[2] for v in EXTERNAL_SPECS.values()}:raise ValueError('unapproved_endpoint')
 headers={'User-Agent':EXT_UA,'Accept':'text/html,text/plain,application/json'}
 if etag and '\n' not in etag and '\r' not in etag:headers['If-None-Match']=etag
 if modified and '\n' not in modified and '\r' not in modified:headers['If-Modified-Since']=modified
 opener=urllib.request.build_opener(ExternalNoRedirect())
 try:
  with opener.open(urllib.request.Request(url,headers=headers),timeout=15) as response:
   raw=response.read(EXT_LIMIT+1)
   if len(raw)>EXT_LIMIT:raise ValueError('response_too_large')
   return response.status,response.headers,raw
 except urllib.error.HTTPError as e:return e.code,e.headers,b''
_ext_robots_cache={}
def external_allowed(url,now):
 host=urllib.parse.urlsplit(url).netloc
 if host not in EXT_ROBOTS_BY_HOST:return False
 deadline,parser=_ext_robots_cache.get(host,(0,None))
 if deadline<=now:
  status,_,raw=external_get(EXT_ROBOTS_BY_HOST[host])
  if status not in (200,404):return None
  parser=urllib.robotparser.RobotFileParser()
  if status==200:parser.parse(raw.decode('utf-8','replace').splitlines())
  else:parser.allow_all=True
  _ext_robots_cache[host]=(now+86400,parser)
 return parser.can_fetch('ARZPulse',url)
def external_forum_key():
 path=DATA/'forum-api.key'
 try:
  st=path.lstat()
  if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>256:return ''
  key=path.read_text().strip()
  return key if re.fullmatch('[A-Za-z0-9_-]{20,128}',key) else ''
 except (OSError,ValueError):return ''

# Bounded diagnostic observations only. Never store URL, response text, key,
# account IDs or exception messages. Busy telemetry must not block collection.
FORUM_REQUEST_STAGES={'listing','search_result','search_start','thread','posts','post','category'}
FORUM_REQUEST_OUTCOMES={'http_200','http_429','http_auth','http_missing','http_5xx','http_other','response_limit','timeout','network','internal'}
EXTERNAL_WORKER_ACTIONS={'auction_primary','auction_reserved','detail_primary','detail_reserved','scope','yt_discovery','external','citation_category','detail_idle','auction_idle','idle','error'}
def external_metric_insert(table,values,now):
 if table not in ('forum_request_metrics','external_worker_metrics'):return
 conn=None
 try:
  conn=sqlite3.connect(DATA/'pulse.db',timeout=0.1)
  with conn:
   conn.execute('DELETE FROM '+table+' WHERE ts<=?',(now-86400,))
   conn.execute('INSERT INTO '+table+' VALUES(NULL,'+','.join('?'*len(values))+')',values)
 except sqlite3.Error:pass
 finally:
  if conn is not None:conn.close()

def forum_request_stage(url):
 u=urllib.parse.urlsplit(url)
 if '/forum/category/' in u.path:return 'listing'
 if u.path.endswith('/forum/search/threads'):
  return 'search_result' if urllib.parse.parse_qs(u.query).get('search_type')==['post'] else 'search_start'
 if u.path.endswith('/category'):return 'category'
 if u.path.endswith('/posts'):return 'posts'
 if '/forum/thread/' in u.path:return 'thread'
 if '/forum/post/' in u.path:return 'post'
 return None

def forum_request_outcome(status):
 return 'http_200' if status==200 else 'http_429' if status==429 else 'http_auth' if status in (401,403) else 'http_missing' if status in (404,410) else 'http_5xx' if type(status) is int and 500<=status<=599 else 'http_other'

def forum_request_metric(stage,outcome,elapsed):
 if stage not in FORUM_REQUEST_STAGES or outcome not in FORUM_REQUEST_OUTCOMES:return
 now=int(time.time())
 external_metric_insert('forum_request_metrics',(now,stage,outcome,min(120000,max(0,int(elapsed*1000)))),now)

def worker_metric(action,elapsed,sleep,cadence,now):
 if action not in EXTERNAL_WORKER_ACTIONS:return
 external_metric_insert('external_worker_metrics',(now,action,min(600000,max(0,int(elapsed*1000))),min(60000,max(0,int(sleep*1000))),int(cadence*1000)),now)

def metric_percentile(values,p):
 if not values:return 0
 return sorted(values)[max(0,math.ceil(p*len(values))-1)]

def external_timing_summary(c,now):
 # Visible only as aggregate over recent hour, clipped to upper bounds.
 req=c.execute("SELECT stage,outcome,duration_ms FROM forum_request_metrics WHERE ts BETWEEN ? AND ? ORDER BY ts DESC,seq DESC LIMIT 513",(now-3600,now)).fetchall()
 ticks=c.execute("SELECT action,duration_ms,sleep_ms,cadence_ms FROM external_worker_metrics WHERE ts BETWEEN ? AND ? ORDER BY ts DESC,seq DESC LIMIT 513",(now-3600,now)).fetchall()
 stages={};outcomes={};actions={};durations=[]
 for stage,outcome,ms in req[:512]:
  items=stages.setdefault(stage,{'count':0,'http_200':0,'ms':[]});items['count']+=1;items['http_200']+=int(outcome=='http_200');items['ms'].append(ms)
  outcomes[outcome]=outcomes.get(outcome,0)+1;durations.append(ms)
 for item in stages.values():
  ms=item.pop('ms');item['p50_ms']=metric_percentile(ms,.5);item['p95_ms']=metric_percentile(ms,.95)
 for action,elapsed,sleep,cadence in ticks[:512]:
  actions[action]=actions.get(action,0)+1
 reserved=c.execute("SELECT count(*) FROM forum_calls WHERE ts BETWEEN ? AND ?",(now-3600,now)).fetchone()[0]
 return dict(window_seconds=3600,forum_reserved=reserved,forum_http_observed=min(512,len(req)),forum_stages=stages,forum_outcomes=outcomes,forum_request_ms_total=sum(durations),slots=min(512,len(ticks)),slot_actions=actions,work_p50_ms=metric_percentile([x[1] for x in ticks[:512]],.5),work_p95_ms=metric_percentile([x[1] for x in ticks[:512]],.95),planned_cycle_p50_ms=metric_percentile([x[1]+x[2] for x in ticks[:512]],.5),planned_sleep_ms_total=sum(x[2] for x in ticks[:512]),truncated=len(req)>512 or len(ticks)>512)

def external_forum_request(url,key):
 if url not in {v[2] for k,v in EXTERNAL_SPECS.items() if k.startswith('forum.')} and not re.fullmatch(re.escape(EXT_FORUM_BASE)+r'forum/(?:thread/[1-9][0-9]{0,19}(?:/category|/posts\?page=[1-9][0-9]{0,5})?|post/[1-9][0-9]{0,19})',url):raise ValueError('forum_endpoint')
 if not re.fullmatch('[A-Za-z0-9_-]{20,128}',key):raise ValueError('forum_key')
 opener=urllib.request.build_opener(ExternalNoRedirect())
 start=time.monotonic();outcome='internal';stage=forum_request_stage(url)
 try:
  with opener.open(urllib.request.Request(url,headers={'Authorization':'Bearer '+key,'Accept':'application/json','User-Agent':EXT_UA}),timeout=25) as resp:
   raw=resp.read(EXT_LIMIT+1)
   if len(raw)>EXT_LIMIT:
    outcome='response_limit';raise ValueError('forum_response_too_large')
   outcome=forum_request_outcome(resp.status)
   return resp.status,resp.headers,raw
 except urllib.error.HTTPError as e:
  outcome=forum_request_outcome(e.code);return e.code,e.headers,b''
 except (TimeoutError,urllib.error.URLError,OSError) as exc:
  outcome=forum_error_reason(exc);raise
 finally:forum_request_metric(stage,outcome,time.monotonic()-start)
FORUM_ERROR_STAGES={'listing','search_result','search_start','detail_thread','detail_posts','detail_post','auction','scope'}
FORUM_ERROR_REASONS={'forum_endpoint','forum_key','forum_response_too_large','forum_schema','forum_response_top','forum_response_status','forum_response_data','forum_response_count','forum_row','forum_metadata','forum_thread_id','forum_title','forum_prefix','forum_closed_flag','forum_date','forum_date_missing','forum_date_type','forum_date_range','forum_date_numeric_string','forum_result_schema','forum_search_row','forum_search_meta','thread_shape','thread_prefix','posts_shape','post_shape','post_identity','post_link','post_date','detail_http','detail_response','auction_http','auction_identity','auction_url','auction_metadata','category_response','category_shape','category_id','category_ambiguous','json_decode','network','timeout','schema_unknown','internal','http_401','http_403','http_404','http_429','http_other'}
def forum_error_reason(exc):
 if isinstance(exc,json.JSONDecodeError):return 'json_decode'
 if isinstance(exc,TimeoutError):return 'timeout'
 if isinstance(exc,urllib.error.URLError):return 'timeout' if isinstance(exc.reason,TimeoutError) else 'network'
 if isinstance(exc,OSError):return 'network'
 if isinstance(exc,ValueError):
  reason=str(exc)
  return reason if reason in FORUM_ERROR_REASONS else 'schema_unknown'
 return 'internal'
def forum_failure_backoff(c,reason,now):
 # Candidate: a malformed post/listing has its own existing due time.
 # Reserve global pause for network-wide failures, never reset 429.
 if reason in ('network','timeout'):
  c.execute('UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1',(now+60,))

def forum_record_error(c,stage,reason,now,count=1):
 if stage not in FORUM_ERROR_STAGES or reason not in FORUM_ERROR_REASONS or type(count) is not int or not 1<=count<=100:return
 c.execute("""INSERT INTO forum_error_counts VALUES(?,?,?,?) ON CONFLICT(stage,reason)
 DO UPDATE SET count=count+excluded.count,last_seen=excluded.last_seen""",(stage,reason,count,now))
def external_forum_data(raw,max_rows=50,shape=None):
 v=json.loads(raw)
 if not isinstance(v,dict):raise ValueError('forum_response_top')
 if v.get('status')!='success':raise ValueError('forum_response_status')
 if not isinstance(v.get('data'),list):raise ValueError('forum_response_data')
 # Expanded only for category listings: pinned and ordinary topics may share
 # a page. Still reject oversized responses rather than partially ingesting one.
 if max_rows not in (50,100):raise ValueError('forum_response_count')
 size=len(v['data'])
 if shape is not None:shape['rows_bucket']=min(size,101)
 if size>max_rows:raise ValueError('forum_response_count')
 return v['data']
def forum_listing_stamp(value,issues):
 # A date is optional metadata, not identity. Preserve valid rows without inventing freshness.
 # Only exact integer seconds (or their lossless decimal representation) are accepted.
 reason=None
 if value is None or value=='':reason='forum_date_missing'
 elif type(value) is str and re.fullmatch(r'0|[1-9][0-9]{0,9}',value):
  value=int(value)
  if 0<=value<=4102444800:reason='forum_date_numeric_string'
  else:reason='forum_date_range';value=None
 elif type(value) is not int:reason='forum_date_type';value=None
 elif not 0<=value<=4102444800:reason='forum_date_range';value=None
 if reason and issues is not None:issues[reason]=issues.get(reason,0)+1
 return datetime.datetime.fromtimestamp(value,datetime.timezone.utc).isoformat() if type(value) is int and value>0 else ''
def external_forum_list(raw,auction=False,server='Drake',issues=None,shape=None):
 items={}
 for row in external_forum_data(raw,max_rows=100,shape=shape):
  if not isinstance(row,dict):raise ValueError('forum_row')
  ident=row.get('thread_id');title=row.get('thread_title');prefix=row.get('prefix') or ''
  if type(ident) is not int or not 1<=ident<10**20:raise ValueError('forum_thread_id')
  if not isinstance(title,str):raise ValueError('forum_title')
  if not isinstance(prefix,str):raise ValueError('forum_prefix')
  if type(row.get('is_closed')) is not bool:raise ValueError('forum_closed_flag')
  title=' '.join(title.split())[:250];prefix=' '.join(prefix.split())[:80]
  if not title or prefix.lower() in ('правила','важно') and re.search(r'правил|информаци|оформлен',title,re.I):continue
  if auction and not re.search(r'аукцион',title,re.I):continue
  date=row.get('last_message_date')
  stamp=forum_listing_stamp(date,issues)
  flags=server+' · '+('Аукционная тема' if auction else 'Жалоба: заявление, не доказанный факт')+' · '+('Закрыта' if row['is_closed'] else 'Открыта')+(' · '+prefix if prefix else '')
  items[str(ident)]=(str(ident),title,'https://forum.arizona-rp.com/threads/'+str(ident)+'/',stamp,flags)
 return list(items.values())
def external_forum_results(raw,server='Drake',issues=None):
 items={}
 for row in external_forum_data(raw):
  if not isinstance(row,dict):raise ValueError('forum_row')
  ident=row.get('thread_id');title=row.get('title');link=row.get('url');snippet=row.get('snippet')
  if type(ident) is not int or ident<=0 or not all(isinstance(s,str) for s in (title,link,snippet)):raise ValueError('forum_result_schema')
  u=urllib.parse.urlsplit(link)
  m=re.fullmatch(r'/threads/([0-9]+)/post-([0-9]+)/?',u.path)
  if u.scheme!='https' or u.netloc!='forum.arizona-rp.com' or not m or int(m[1])!=ident or u.query or u.fragment:continue
  if not re.search(r'аукцион',title,re.I):continue
  # The search snippet may be incomplete or a quoted message, not an official verdict.
  snippet=html.unescape(re.sub(r'<[^>]{0,100}>',' ',snippet))[:4000]
  if not re.search(r'аукцион\s+(?:заверш[её]н|окончен)',snippet,re.I):continue
  winner,amount,currency=external_auction_fields(snippet)
  flags=server+' · Непроверенный поисковый фрагмент · Аукцион завершён'
  if winner:flags+=' · В тексте победитель: '+winner
  if amount:flags+=' · Сумма: '+amount+(' '+currency if currency else ' (валюта не указана)')
  date=row.get('create_date')
  stamp=forum_listing_stamp(date,issues)
  items[m[2]]=(m[2],' '.join(title.split())[:250],f'https://forum.arizona-rp.com/threads/{ident}/post-{m[2]}',stamp,flags)
 return list(items.values())
def external_forum_start(raw,server,issues=None):
 items={}
 for row in external_forum_data(raw):
  if not isinstance(row,dict):raise ValueError('forum_search_row')
  ident=row.get('thread_id');title=row.get('title');link=row.get('url')
  if type(ident) is not int or ident<=0 or not isinstance(title,str) or not isinstance(link,str):raise ValueError('forum_search_meta')
  u=urllib.parse.urlsplit(link)
  if u.scheme!='https' or u.netloc!='forum.arizona-rp.com' or not re.fullmatch(r'/threads/'+str(ident)+r'/?',u.path) or u.query or u.fragment:continue
  if not re.search(r'аукцион',title,re.I) or re.search(r'правила|информация',title,re.I):continue
  date=row.get('create_date')
  stamp=forum_listing_stamp(date,issues)
  items[str(ident)]=(str(ident),' '.join(title.split())[:250],f'https://forum.arizona-rp.com/threads/{ident}/',stamp,server+' · Поисковый кандидат аукциона, статус не подтверждён')
 return list(items.values())
def forum_coverage_matrix(c=None,now=None):
 # This is configuration and successful poll coverage, never proof that every
 # complaint or auction in a server was collected. No network or raw content.
 now=int(time.time()) if now is None else now
 if c is None:
  with db() as conn:return forum_coverage_matrix(conn,now)
 groups={};kinds=('complaint','auction','result','start')
 for spec in EXT_FORUM_CONFIG.values():
  group=groups.setdefault(spec['server'],{k:dict(configured=0,enabled=0,ever_ok=0,fresh_ok=0) for k in kinds})
  group[spec['kind']]['configured']+=1
 for sid,enabled,status,last,interval in c.execute("SELECT id,enabled,status,last_success,interval FROM external_sources WHERE id LIKE 'forum.%'"):
  spec=EXT_FORUM_CONFIG.get(sid)
  if not spec:continue
  block=groups[spec['server']][spec['kind']]
  block['enabled']+=int(bool(enabled));block['ever_ok']+=int(bool(last and last>0))
  good=isinstance(status,str) and (status=='OK' or status=='304 unchanged' or status.startswith('OK · даты:'))
  block['fresh_ok']+=int(bool(enabled and good and last and 0<=now-last<=2*interval))
 return [dict(server=server,kinds=groups[server],**{metric:sum(x[metric] for x in groups[server].values()) for metric in ('configured','enabled','ever_ok','fresh_ok')}) for server in sorted(groups,key=str.casefold)]

def forum_rows(query):
 servers=sorted({x['server'] for x in EXT_FORUM_CONFIG.values()},key=str.casefold)
 server=query.get('server',[''])[0];server=server if server in servers else ''
 kind=query.get('kind',['all'])[0];kind=kind if kind in ('complaint','auction','result','start') else 'all'
 state=query.get('state',['all'])[0];state=state if state in ('open','closed','unknown','answered','queued','manual','agreement','conflict','body_missing','partial','unchecked_result','review_result','reply_review') else 'all'
 q=query.get('q',[''])[0][:200].strip()
 page_raw=query.get('p',['1'])[0]
 page=max(1,min(100000,int(page_raw) if re.fullmatch('[0-9]{1,6}',page_raw) else 1))
 ids=[sid for sid,x in EXT_FORUM_CONFIG.items() if (not server or x['server']==server) and (kind=='all' or x['kind']==kind)]
 params=tuple(ids)
 if not ids:return [],0,1,dict(server=server,kind=kind,state=state,q=q),servers,(0,0,0)
 marks=','.join('?' for _ in ids)
 # One row per provider + remote ID, even when two related sections reference the same topic.
 cte=f"""WITH refs AS (SELECT r.provider,r.remote_id,min(s.label) AS source
  FROM external_refs r JOIN external_sources s ON s.id=r.source_id
  WHERE r.source_id IN ({marks}) GROUP BY r.provider,r.remote_id),
  rows AS (SELECT e.provider,e.remote_id,e.title,e.url,e.baseline,e.published_label,e.flags,e.last_seen,e.revision,refs.source,
   coalesce(d.phase,'') AS phase,coalesce(d.status,'') AS detail_status,coalesce(d.reply_url,'') AS reply_url,
   coalesce(d.reply_date,'') AS reply_date,coalesce(d.reply_label,'') AS reply_label,
   coalesce(ac.state,'') AS check_state,coalesce(ac.winner,'') AS direct_winner,coalesce(ac.amount,'') AS direct_amount,coalesce(ac.currency,'') AS direct_currency,ac.closed AS direct_closed,
   CASE WHEN d.status LIKE 'Закрыта%' OR (d.status IS NULL OR d.status='') AND instr(e.flags,' · Закрыта')>0 THEN 'closed'
    WHEN d.status LIKE 'Открыта%' OR (d.status IS NULL OR d.status='') AND instr(e.flags,' · Открыта')>0 THEN 'open' ELSE 'unknown' END AS state
  FROM refs JOIN external_entries e ON e.provider=refs.provider AND e.remote_id=refs.remote_id
  LEFT JOIN forum_details d ON d.provider=e.provider AND d.thread_id=e.remote_id AND d.revision=e.revision
  LEFT JOIN auction_checks ac ON e.provider='forum_result' AND ac.post_id=e.remote_id AND ac.revision=e.revision)
 """
 where=['1=1'];args=list(params)
 if q:
  literal=q.casefold()
  where.append("(instr(casefold(title),?)>0 OR instr(casefold(remote_id),?)>0 OR instr(casefold(flags),?)>0 OR instr(casefold(source),?)>0)")
  args.extend([literal]*4)
 if state in ('open','closed','unknown'):where.append('state=?');args.append(state)
 elif state=='answered':where.append("phase='done' AND reply_url<>''")
 elif state=='queued':where.append("phase IN ('thread','posts','post')")
 elif state=='manual':where.append("(phase='manual' OR check_state='manual')")
 elif state in ('agreement','conflict','body_missing','partial'):where.append('check_state=?');args.append(state)
 elif state=='unchecked_result':where.append("provider='forum_result' AND check_state IN ('','stale')")
 elif state=='review_result':where.append("provider='forum_result' AND check_state IN ('partial','conflict','body_missing','manual')")
 elif state=='reply_review':
  # This is a worklist, not a verdict. Current observation is tied to exact response and event revision.
  where.append("provider='forum_thread' AND phase='done' AND (detail_status='Закрыта' OR detail_status LIKE 'Закрыта · %') AND reply_label NOT IN ("+','.join('?' for _ in FORUM_REPLY_LABELS)+") AND EXISTS(SELECT 1 FROM forum_details dd JOIN external_sources ss ON ss.id=dd.source_id AND ss.enabled=1 JOIN editorial_events ev ON ev.event_id='forum:'||dd.thread_id AND ev.kind='complaint' AND ev.verification<>'unavailable' WHERE dd.provider=rows.provider AND dd.thread_id=rows.remote_id AND dd.revision=rows.revision AND forum_complaint_source(dd.source_id)=1 AND forum_positive_id(dd.original_id)=1 AND forum_positive_id(dd.post_id)=1 AND dd.original_id<>dd.post_id AND EXISTS(SELECT 1 FROM external_refs x WHERE x.source_id=dd.source_id AND x.provider=dd.provider AND x.remote_id=dd.thread_id) AND dd.reply_url='https://forum.arizona-rp.com/threads/'||dd.thread_id||'/post-'||dd.post_id AND EXISTS(SELECT 1 FROM json_each(CASE WHEN json_valid(ev.evidence) THEN ev.evidence ELSE '[]' END) j WHERE j.key<50 AND json_extract(j.value,'$.provider')=dd.provider AND json_extract(j.value,'$.id')=dd.thread_id AND json_extract(j.value,'$.revision')=dd.revision AND json_extract(j.value,'$.reply_url')=dd.reply_url) AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=ev.event_id) AND NOT EXISTS(SELECT 1 FROM editorial_manual_complaint o WHERE o.event_id=ev.event_id AND o.event_revision=ev.revision AND o.post_id=dd.post_id))")
  args.extend(sorted(FORUM_REPLY_LABELS))

 predicate=' WHERE '+' AND '.join(where)
 with db() as c:
  c.create_function('casefold',1,lambda text:(text or '').casefold(),deterministic=True)
  c.create_function('forum_complaint_source',1,lambda sid:int(EXT_FORUM_CONFIG.get(sid,{}).get('kind')=='complaint'),deterministic=True)
  c.create_function('forum_positive_id',1,lambda v:int(isinstance(v,str) and bool(re.fullmatch('[1-9][0-9]{0,19}',v))),deterministic=True)
  total=c.execute(cte+'SELECT count(*) FROM rows'+predicate,args).fetchone()[0]
  page=min(page,max(1,(total+29)//30))
  data=c.execute(cte+"""SELECT provider,remote_id,title,url,baseline,published_label,flags,source,phase,detail_status,reply_url,reply_date,reply_label,state,check_state,direct_winner,direct_amount,direct_currency,direct_closed
   FROM rows"""+predicate+" ORDER BY published_label DESC,last_seen DESC,provider,remote_id LIMIT 30 OFFSET ?",args+[(page-1)*30]).fetchall()
  data=[(*row[:6],external_forum_canonical_flags(c,row[0],row[1],row[6]),*row[7:]) for row in data]
  coverage=c.execute(f"SELECT count(*),coalesce(sum(enabled),0),coalesce(sum(last_success>0),0) FROM external_sources WHERE id IN ({marks})",params).fetchone()
 return data,total,page,dict(server=server,kind=kind,state=state,q=q),servers,coverage

def forum_complaint_editorial_links(rows):
 out={}
 with db() as c:
  for row in rows[:30]:
   if row[0]!='forum_thread' or not row[10]:continue
   tid=row[1];eid='forum:'+tid
   if not editorial_event_id_valid(eid):continue
   found=c.execute("SELECT revision,kind FROM editorial_events WHERE event_id=?",(eid,)).fetchone()
   if not found or found[1]!='complaint':continue
   rev=found[0]
   try:kind,scope,verification,_,raw=editorial_current_for_relation(c,eid,rev)
   except (ValueError,TypeError):continue
   choices=editorial_manual_complaint_choices(c,eid,rev,json.loads(raw))
   pid=next((k for k,v in choices.items() if v==row[10]),None)
   if not pid:continue
   obs=c.execute('SELECT event_revision FROM editorial_manual_complaint WHERE event_id=? AND post_id=?',(eid,pid)).fetchone()
   out[tid]={'href':'/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev))+'#manual-complaint',
    'observation':'current' if obs and obs[0]==rev else 'stale' if obs else 'none'}
 return out

def forum_result_editorial_links(rows):
 # Render at most one current exact post link per result on this page. No API,
 # no raw text, never join an event if its current evidence is being rebuilt.
 requested={row[1]:row[3] for row in rows[:30] if row[0]=='forum_result' and forum_auction_identity_valid(row[1],row[3])}
 if not requested:return {}
 marks=','.join('?' for _ in requested)
 with db() as c:
  found=c.execute(f'''SELECT m.remote_id,e.event_id,e.revision,e.evidence,a.event_revision,x.revision
   FROM editorial_members m JOIN editorial_events e ON e.event_id=m.event_id
   JOIN external_entries x ON x.provider=m.provider AND x.remote_id=m.remote_id
   LEFT JOIN editorial_manual_auction a ON a.event_id=e.event_id AND a.post_id=m.remote_id
   WHERE m.provider='forum_result' AND m.remote_id IN ({marks}) AND e.kind='auction'
   AND e.verification<>'unavailable' AND NOT EXISTS(SELECT 1 FROM editorial_dirty d WHERE d.event_id=e.event_id)''',tuple(requested)).fetchall()
 out={}
 for pid,eid,rev,raw,manual_rev,source_rev in found:
  url=requested[pid]
  if editorial_identity('forum_result',pid,url)!=eid:continue
  # The brief exports at most 50 source records, same bounded selection.
  try:records=json.loads(raw)
  except (ValueError,TypeError):continue
  if not isinstance(records,list) or len(records)>500:continue
  if not any(isinstance(r,dict) and r.get('provider')=='forum_result' and r.get('id')==pid and r.get('url')==url and r.get('revision')==source_rev for r in records[:50]):continue
  out[pid]={'href':'/editorial-brief?'+urllib.parse.urlencode(dict(id=eid,revision=rev))+'#manual-auction','observation':'current' if manual_rev==rev else 'stale' if manual_rev is not None else 'none'}
 return out

AUCTION_GAME_ALIAS_RE=r'[A-Za-z][A-Za-z0-9]{1,17}_[A-Za-z][A-Za-z0-9]{1,17}'
AUCTION_AMOUNT_RE=r'(?:[1-9][0-9]{0,2}(?:\.[0-9]{3}){1,6}|[1-9][0-9]{0,2}(?: [0-9]{3}){1,6}|[1-9][0-9]{0,18})'
AUCTION_CURRENCY_RE=r'(?:SA\$|VC\$|AZ(?:[ -]?Coins?)?|\$)'
def external_auction_fields(body):
 # Explicit in-game fields, only when the post contains a direct final marker.
 # Keep a bare dollar sign ambiguous; reject malformed decimal/grouping,
 # conflicting duplicate fields, question/hypothesis, and apparent quotations.
 if not isinstance(body,str) or not 1<=len(body)<=64000:return ('','','')
 text=' '.join(html.unescape(re.sub(r'<[^>]{0,256}>',' ',body)).split())
 if not re.match(r'^(?:(?:Здравствуйте|Добрый день)\s*[.!]\s*)?аукцион\s+(?:заверш[её]н|окончен)(?=[.!;:\s]|$)',text,re.I):return ('','','')
 if re.search(r'(?i)\b(?:если|предположительно|возможно|якобы|цитат[аеуы]|не заверш[её]н)\b',text) or '?' in text or '«' in text or '»' in text:return ('','','')
 winners=re.findall(r'(?:^|\s)победитель\s*[:—-]\s*('+AUCTION_GAME_ALIAS_RE+r')(?=\s|[.,;]|$)',text,re.I)
 # Full grouped token and optional explicit unit; no malformed numeric fragments.
 price_pattern=r'(?:^|\s)(?:ставка|цена)\s*[:—-]\s*('+AUCTION_AMOUNT_RE+r')(?![0-9.,])\s*('+AUCTION_CURRENCY_RE+r')?(?=\s|[;.!]|$)'
 prices=[]
 for m in re.finditer(price_pattern,text,re.I):
  # Guard an unmatched continuation such as 12.34, 29kkk, 1 2, or
  # unsupported currency. An unlabeled number is partial evidence only.
  if re.match(r'^\s*(?:[0-9]|[A-Za-zА-Яа-яЁё]{1,8}\$)',text[m.end():]):continue
  val=re.sub(r'[ .]','',m[1]);cur=(m[2] or '').upper().replace(' ','').replace('-','')
  if cur in ('AZCOIN','AZCOINS'):cur='AZ'
  prices.append((val,cur))
 winner=next(iter({w.casefold():w for w in winners}.values()),'') if len({w.casefold() for w in winners})==1 else ''
 amount,currency=prices[0] if len(set(prices))==1 else ('','')
 return winner,amount,currency

def external_auction_candidate_fields(flags):
 winner=re.search(r' · В тексте победитель: ('+AUCTION_GAME_ALIAS_RE+r')(?: · |$)',flags,re.I)
 amount=re.search(r' · Сумма: ([1-9][0-9]{0,18})(?: (SA\$|VC\$|\$|AZ(?: Coins?)?)| \(валюта не указана\))?(?: · |$)',flags,re.I)
 cur=(amount[2] or '').upper().replace(' ','') if amount else ''
 if cur in ('AZCOIN','AZCOINS'):cur='AZ'
 return (winner[1] if winner else '',amount[1] if amount else '',cur)

def external_auction_representations(raw,body):
 text=external_auction_fields(raw);visible,excluded=forum_visible_body(body,max_visible=64000);parsed=external_auction_fields(visible)
 if visible is None:return ('','',''),'html_unavailable'
 if any(a and b and a.casefold()!=b.casefold() for a,b in zip(text,parsed)):return ('','',''),'representation_conflict'
 same=tuple(a if a and b and a.casefold()==b.casefold() else '' for a,b in zip(text,parsed))
 if all(same):return same,'both_agree'
 if any(same):return same,'partial_agreement'
 if any(text) and excluded:return ('','',''),'quote_or_hidden'
 if any(text) or any(parsed):return ('','',''),'one_representation_only'
 return ('','',''),'no_result_signal'

def external_auction_verdict(candidate,direct,closed):
 # Two API methods for the SAME original post are not independent witnesses.
 matched=[bool(a and b and a.casefold()==b.casefold()) for a,b in zip(candidate,direct)]
 mismatch=any(a and b and a.casefold()!=b.casefold() for a,b in zip(candidate,direct))
 if mismatch:return 'conflict'
 if not any(direct):return 'body_missing'
 if closed and all(matched):return 'agreement'
 return 'partial'
def external_auction_enqueue(c,sid,entries,baseline,now,changed=()):
 if EXT_FORUM_CONFIG[sid]['kind']!='result':return
 for e in sorted(entries,key=lambda r:r[3],reverse=True):
  pid=e[0]
  match=re.fullmatch(r'https://forum\.arizona-rp\.com/threads/([1-9][0-9]{0,19})/post-'+re.escape(pid),e[2])
  if not match or not re.fullmatch(r'[1-9][0-9]{0,19}',pid):continue
  rev=c.execute("SELECT revision FROM external_entries WHERE provider='forum_result' AND remote_id=?",(pid,)).fetchone()
  if not rev:continue
  old=c.execute('SELECT revision FROM auction_checks WHERE post_id=?',(pid,)).fetchone()
  if old and old[0]==rev[0]:continue
  if old is None and baseline and pid not in changed:continue
  if c.execute("SELECT count(*) FROM auction_checks WHERE state='queued'").fetchone()[0]>=128:break
  c.execute("""INSERT INTO auction_checks(post_id,thread_id,source_id,revision,state,due,updated) VALUES(?,?,?,?,'queued',?,?)
   ON CONFLICT(post_id) DO UPDATE SET thread_id=excluded.thread_id,source_id=excluded.source_id,revision=excluded.revision,state='queued',due=excluded.due,updated=excluded.updated,failures=0,winner='',amount='',currency='',closed=NULL,post_date=''""",(pid,match[1],sid,rev[0],now,now))
  if not baseline:break
def external_auction_seed(now):
 with db() as c:
  c.execute("UPDATE auction_checks SET state='stale' WHERE state='queued' AND NOT EXISTS(SELECT 1 FROM external_entries e WHERE e.provider='forum_result' AND e.remote_id=auction_checks.post_id AND e.revision=auction_checks.revision)")
  for sid, in c.execute("SELECT id FROM external_sources WHERE enabled=1 AND baseline=1 AND provider='forum_result'").fetchall():
   if c.execute('SELECT 1 FROM auction_checks WHERE source_id=? LIMIT 1',(sid,)).fetchone():continue
   entries=c.execute("SELECT e.remote_id,e.title,e.url,e.published_label,e.flags FROM external_refs r JOIN external_entries e ON e.provider=r.provider AND e.remote_id=r.remote_id WHERE r.source_id=? ORDER BY e.published_label DESC LIMIT 1",(sid,)).fetchall()
   if entries:external_auction_enqueue(c,sid,entries,False,now)
def external_forum_category_parse(raw):
 # Documented thread/category endpoint lacks example response. Accept only bounded,
 # unambiguous numeric IDs; unknown shape remains unknown, no raw payload stored.
 p=json.loads(raw)
 if not isinstance(p,dict) or p.get('status')!='success':raise ValueError('category_response')
 d=p.get('data')
 values=[d[k] for k in ('id','node_id','category_id') if k in d] if isinstance(d,dict) else [d]
 if not values:raise ValueError('category_shape')
 parsed=[]
 for value in values:
  if type(value) is int and 0<value<=2**31-1:parsed.append(value)
  elif isinstance(value,str) and re.fullmatch('[1-9][0-9]{0,9}',value) and int(value)<=2**31-1:parsed.append(int(value))
  else:raise ValueError('category_id')
 if len(set(parsed))!=1:raise ValueError('category_ambiguous')
 node=parsed[0]
 servers=sorted({x['server'] for x in EXT_FORUM_CONFIG.values() if x['node']==node})
 return ('mapped' if len(servers)==1 else 'unmapped' if not servers else 'ambiguous',node,servers[0] if len(servers)==1 else '')
def external_forum_scope_tick(now):
 if not capacity():return False
 key=external_forum_key()
 if not key:return False
 with db() as c:
  if c.execute('SELECT cooldown FROM forum_scope_policy WHERE id=1').fetchone()[0]>now:return False
  row=c.execute("""SELECT e.event_id FROM editorial_events e LEFT JOIN forum_scope_checks f ON f.thread_id=substr(e.event_id,7)
   WHERE e.event_id LIKE 'forum:%' AND e.verification='conflict' AND instr(e.scope,', ')>0 AND coalesce(f.next_due,0)<=?
   AND EXISTS(SELECT 1 FROM editorial_members m JOIN external_refs r ON r.provider=m.provider AND r.remote_id=m.remote_id JOIN external_sources s ON s.id=r.source_id WHERE m.event_id=e.event_id AND s.enabled=1)
   ORDER BY coalesce(f.next_due,0),e.event_id LIMIT 1""",(now,)).fetchone()
 if not row:return False
 eid=row[0];tid=eid.split(':',1)[1]
 if not re.fullmatch('[1-9][0-9]{0,19}',tid):return False
 if external_forum_reserve(now)[0]=='wait':return False
 result=('schema_unknown',None,'');delay=7*86400
 try:
  code,headers,raw=external_forum_request(EXT_FORUM_BASE+'forum/thread/'+tid+'/category',key)
  if code==429:
   try:retry=max(60,min(86400,int(headers.get('Retry-After','60'))))
   except (ValueError,TypeError):retry=3600
   with db() as c:c.execute('UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1',(now+retry,))
   return True
  if code in (401,403):
   # Scope endpoint may be unavailable to this key: pause this optional lookup;
   # existing verified collection is not disabled just because a new method denies.
   result=('access_denied',None,'')
  elif code==404:result=('unavailable',None,'')
  elif code==200:result=external_forum_category_parse(raw)
  else:result=('retry',None,'');delay=3600
 except ValueError as exc:
  with db() as c:forum_record_error(c,'scope',forum_error_reason(exc),now)
 except Exception as exc:
  result=('retry',None,'');delay=3600
  with db() as c:forum_record_error(c,'scope',forum_error_reason(exc),now)
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if result[0] in ('access_denied','schema_unknown'):
   c.execute('UPDATE forum_scope_policy SET cooldown=max(cooldown,?) WHERE id=1',(now+(7*86400 if result[0]=='access_denied' else 86400),))
  if c.execute("SELECT 1 FROM editorial_events WHERE event_id=? AND verification='conflict' AND instr(scope,', ')>0",(eid,)).fetchone():
   c.execute('INSERT INTO forum_scope_checks VALUES(?,?,?,?,?,?) ON CONFLICT(thread_id) DO UPDATE SET state=excluded.state,node_id=excluded.node_id,server=excluded.server,checked=excluded.checked,next_due=excluded.next_due',(tid,*result,now,now+delay))
   c.execute('INSERT OR IGNORE INTO editorial_dirty VALUES(?,?)',(eid,now))
 return True


def forum_citation_category_tick(now):
 # Spare slot only; separate persistent budget, global forum pacing also required.
 if not capacity():return False
 key=external_forum_key()
 if not key:return False
 with db() as c:
  if not c.execute("SELECT 1 FROM external_sources WHERE enabled=1 AND id LIKE 'forum.%' LIMIT 1").fetchone():return False
  if c.execute("SELECT 1 FROM external_sources WHERE enabled=1 AND id LIKE 'forum.%' AND last_success=0 AND next_due<=? AND status IN ('pending','Пауза/частота') LIMIT 1",(now,)).fetchone():return False
  if c.execute('SELECT cooldown FROM forum_citation_policy WHERE id=1').fetchone()[0]>now:return False
  count,last=c.execute('SELECT count(*),coalesce(max(ts),0) FROM forum_citation_calls WHERE ts>?',(now-86400,)).fetchone()
  if count>=EDITORIAL_CITATION_MAX_DAY or last+EDITORIAL_CITATION_MIN_INTERVAL>now:return False
  external_yt_attach(c);forum_citation_audit_register(c,now)
  row=c.execute(EDITORIAL_CITATION_AUDIT_CTE+" SELECT e.thread_id,coalesce(a.failures,0) FROM eligible_audit e LEFT JOIN forum_citation_audit a ON a.thread_id=e.thread_id WHERE coalesce(a.next_due,0)<=editorial_now() ORDER BY e.date DESC,e.thread_id LIMIT 1").fetchone()
 if not row:return False
 tid,failures=row
 if not isinstance(tid,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',tid):return False
 if external_forum_reserve(now)[0]=='wait':return False
 with db() as c:
  c.execute('DELETE FROM forum_citation_calls WHERE ts<=?',(now-86400,))
  c.execute('INSERT INTO forum_citation_calls(ts) VALUES(?)',(now,))
  c.execute('DELETE FROM forum_citation_audit WHERE checked<?',(now-30*86400,))
 state='schema_unknown';node=None;server='';kind='';delay=30*86400;policy_delay=0
 try:
  code,headers,raw=external_forum_request(EXT_FORUM_BASE+'forum/thread/'+tid+'/category',key)
  if code==429:
   try:retry=max(60,min(86400,int(headers.get('Retry-After','60'))))
   except (ValueError,TypeError):retry=3600
   with db() as c:c.execute('UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1',(now+retry,))
   state='rate_limited';delay=retry;policy_delay=retry
  elif code in (401,403):state='access_denied';policy_delay=7*86400
  elif code==404:state='unavailable'
  elif code==200:
   state,node,server=external_forum_category_parse(raw)
   if state=='mapped':
    kinds={v['kind'] for v in EXT_FORUM_CONFIG.values() if v['node']==node and v['server']==server and v['kind'] in ('complaint','auction')}
    kind=next(iter(kinds)) if len(kinds)==1 else ''
    state='mapped_'+kind if kind else 'mapped_other'
  else:state='retry';delay=3600 if failures<2 else 7*86400
 except ValueError:
  state='schema_unknown';policy_delay=86400
 except Exception:
  state='retry';delay=3600 if failures<2 else 7*86400;policy_delay=60
 if state in ('schema_unknown','access_denied'):policy_delay=max(policy_delay,86400)
 with db() as c:
  if policy_delay:c.execute('UPDATE forum_citation_policy SET cooldown=max(cooldown,?) WHERE id=1',(now+policy_delay,))
  c.execute("INSERT INTO forum_citation_audit VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(thread_id) DO UPDATE SET state=excluded.state,node_id=excluded.node_id,server=excluded.server,kind=excluded.kind,checked=excluded.checked,next_due=excluded.next_due,failures=excluded.failures",(tid,state,node,server,kind,now,now+delay,failures+1 if state=='retry' else 0))
 return True

def forum_auction_identity_valid(pid,url):
 return isinstance(pid,str) and bool(re.fullmatch(r'[1-9][0-9]{0,19}',pid)) and isinstance(url,str) and bool(re.fullmatch(r'https://forum\.arizona-rp\.com/threads/[1-9][0-9]{0,19}/post-'+pid,url))
def forum_auction_sql_guards(c):
 c.create_function('auction_identity_valid',2,forum_auction_identity_valid,deterministic=True)
 c.create_function('auction_source_valid',1,lambda sid:EXT_FORUM_CONFIG.get(sid,{}).get('kind')=='result',deterministic=True)
def external_auction_backfill(c,now):
 # Called only in the existing auction-primary slot when no due direct check.
 # Reuse known results with enabled provenance, one job, never another listing
 # request, never retry a completed/manual current revision.
 if c.execute("SELECT count(*) FROM auction_checks WHERE state='queued'").fetchone()[0]>=128:return False
 c.create_function('editorial_stamp',1,lambda v:editorial_source_stamp(v,now),deterministic=True)
 forum_auction_sql_guards(c)
 rows=c.execute("""SELECT e.remote_id,e.title,e.url,e.published_label,e.flags,e.revision,min(s.id) AS source
  FROM external_entries e JOIN external_refs r ON r.provider=e.provider AND r.remote_id=e.remote_id
  JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 AND s.provider='forum_result'
  LEFT JOIN auction_checks a ON a.post_id=e.remote_id AND a.revision=e.revision
  WHERE e.provider='forum_result' AND a.post_id IS NULL AND auction_identity_valid(e.remote_id,e.url) AND auction_source_valid(s.id)
  GROUP BY e.remote_id
  ORDER BY CASE WHEN e.first_seen<=? THEN 0 ELSE 1 END,
   CASE WHEN e.first_seen<=? THEN e.first_seen ELSE 0 END,
   CASE WHEN editorial_stamp(e.published_label)<=? THEN editorial_stamp(e.published_label) ELSE 0 END DESC,e.remote_id
  LIMIT 128""",(now-86400,now-86400,now)).fetchall()
 for pid,title,url,date,flags,rev,sid in rows:
  if EXT_FORUM_CONFIG.get(sid,{}).get('kind')!='result':continue
  if not forum_auction_identity_valid(pid,url):continue
  external_auction_enqueue(c,sid,[(pid,title,url,date,flags)],False,now)
  if c.execute("SELECT 1 FROM auction_checks WHERE post_id=? AND revision=? AND state='queued'",(pid,rev)).fetchone():return True
 return False
def auction_requeue_legacy_result(c,now):
 # Only spare existing auction-primary work. Revisit current recent direct
 # results once with the improved representation parser, not entire history.
 rows=c.execute("""SELECT a.post_id,a.revision,a.post_date,e.published_label,a.thread_id,e.url FROM auction_checks a
 JOIN external_entries e ON e.provider='forum_result' AND e.remote_id=a.post_id AND e.revision=a.revision
 JOIN external_sources s ON s.id=a.source_id AND s.enabled=1
 WHERE a.state IN ('partial','body_missing','agreement') AND s.provider='forum_result'
 AND NOT EXISTS(SELECT 1 FROM auction_result_evidence v WHERE v.post_id=a.post_id AND v.revision=a.revision)
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.provider='forum_result' AND r.remote_id=a.post_id AND r.source_id=a.source_id)
 ORDER BY a.post_date DESC LIMIT 50""").fetchall()
 for pid,rev,date,listing,tid,url in rows:
  if not forum_auction_identity_valid(pid,url) or url!=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}':continue
  ts=editorial_basis_stamp(date or listing,'auction',now)
  if not now-7*86400<=ts<=now:continue
  changed=c.execute("UPDATE auction_checks SET state='queued',due=?,updated=?,failures=0,winner='',amount='',currency='',closed=NULL,post_date='' WHERE post_id=? AND revision=? AND state IN ('partial','body_missing','agreement')",(now,now,pid,rev)).rowcount
  if changed:
   editorial_mark_post(c,'forum_result',pid,now)
   return True
 return False

def external_auction_primary_tick(now):return external_auction_tick(now,allow_backfill=True)
def external_auction_tick(now,allow_backfill=False):
 if not capacity():return False
 key=external_forum_key()
 if not key:return False
 with db() as c:
  # Select and enqueue in the same short local transaction, not during the
  # shared provider wait; due work always retains precedence.
  def due_row():
   return c.execute("""SELECT a.post_id,a.thread_id,a.source_id,a.revision,a.failures,e.flags
    FROM auction_checks a JOIN external_sources s ON s.id=a.source_id JOIN external_entries e ON e.provider='forum_result' AND e.remote_id=a.post_id AND e.revision=a.revision
    WHERE a.state='queued' AND a.due<=? AND s.enabled=1 ORDER BY a.due,a.post_id LIMIT 1""",(now,)).fetchone()
  row=due_row()
  if not row and allow_backfill:
   c.execute('BEGIN IMMEDIATE')
   row=due_row()
   if not row and external_auction_backfill(c,now):row=due_row()
   if not row and auction_requeue_legacy_result(c,now):row=due_row()
 if not row:return False
 pid,tid,sid,rev,failures,flags=row
 if external_forum_reserve(now)[0]=='wait':return False
 try:
  code,headers,raw=external_forum_request(EXT_FORUM_BASE+'forum/post/'+pid,key)
  now=int(time.time())
  if code==429:
   try:delay=max(60,min(86400,int(headers.get('Retry-After','60'))))
   except ValueError:delay=3600
   with db() as c:c.execute('UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1',(now+delay,))
   return True
  if code in (401,403):
   with db() as c:c.execute("UPDATE external_sources SET enabled=0,status=? WHERE id LIKE 'forum.%'",(f'HTTP {code} — проверьте доступ',))
   return True
  if code!=200:raise ValueError('auction_http')
  obj=json.loads(raw);d=obj.get('data') if isinstance(obj,dict) and obj.get('status')=='success' else None
  if not isinstance(d,dict) or str(d.get('id'))!=pid or not isinstance(d.get('thread'),dict) or str(d['thread'].get('id'))!=tid:raise ValueError('auction_identity')
  u=urllib.parse.urlsplit(d.get('url',''))
  if u.scheme!='https' or u.netloc!='forum.arizona-rp.com' or u.query or u.fragment or not (re.fullmatch(r'/posts/'+pid+r'/?',u.path) or re.fullmatch(r'/threads/'+tid+r'/post-'+pid+r'/?',u.path)):raise ValueError('auction_url')
  date=d.get('create_date');closed=d['thread'].get('is_closed');issues={}
  if type(closed) is not bool:raise ValueError('auction_metadata')
  direct,representation=external_auction_representations(d.get('text_content'),d.get('html_content'))
  state='conflict' if representation=='representation_conflict' else external_auction_verdict(external_auction_candidate_fields(flags),direct,closed)
  stamp=forum_listing_stamp(date,issues)
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   valid=c.execute("SELECT 1 FROM external_sources s JOIN external_entries e ON e.provider='forum_result' WHERE s.id=? AND s.enabled=1 AND e.remote_id=? AND e.revision=?",(sid,pid,rev)).fetchone()
   if valid:c.execute('UPDATE auction_checks SET state=?,winner=?,amount=?,currency=?,closed=?,post_date=?,updated=?,failures=0 WHERE post_id=? AND revision=? AND state=\'queued\'',(state,*direct,int(closed),stamp,now,pid,rev))
   if valid:
    token=knowledge_forum_ingest(c,'forum_result',tid,pid,rev,'auction_result_statement',d,now)
    if token:c.execute("INSERT INTO auction_result_evidence VALUES(?,?,?,?,?,?) ON CONFLICT(post_id,revision) DO UPDATE SET thread_id=excluded.thread_id,representation=excluded.representation,source_token=excluded.source_token,observed=excluded.observed",(pid,rev,tid,representation,token,now))
    for reason,count in issues.items():forum_record_error(c,'auction',reason,now,count)
    editorial_mark_post(c,'forum_result',pid,now)
  return True
 except Exception as exc:
  with db() as c:
   reason=forum_error_reason(exc)
   forum_record_error(c,'auction',reason,now)
   c.execute("UPDATE auction_checks SET failures=failures+1,state=CASE WHEN failures>=2 THEN 'manual' ELSE state END,due=?,updated=? WHERE post_id=? AND revision=? AND state='queued'",(now+min(3600,300*2**failures),now,pid,rev))
   forum_failure_backoff(c,reason,now)
  return True

def forum_listing_version_observe(c,provider,tid,before,title,url,activity,flags,now):
 # The existing external_entries.revision remains a conservative freshness
 # token. Content generation and observed activity are independent; a listing
 # timestamp is not proof of a body edit or an event date.
 if provider not in ('forum_thread','forum_candidate'):return
 old=c.execute('SELECT revision FROM external_entries WHERE provider=? AND remote_id=?',(provider,tid)).fetchone()
 prior_rev=old[0] if old else 0
 state_change=bool(before and (before[:2]!=(title,url) or before[3].split(' · ',1)[-1]!=flags.split(' · ',1)[-1]))
 date_change=bool(before and before[2]!=activity)
 activity_change=provider=='forum_thread' and date_change
 content_change=state_change or (provider=='forum_candidate' and date_change)
 changed=state_change or date_change
 c.execute("""INSERT OR IGNORE INTO forum_listing_versions(provider,thread_id,listing_generation,last_activity_at,source_token,pending_since)
 VALUES(?,?,1,?,?,0)""",(provider,tid,before[2] if before and provider=='forum_thread' else activity if provider=='forum_thread' else '',prior_rev or 1))
 if not before:return
 if changed:
  # Preserve only metadata of an actual observed response. Never clone an old
  # reply into the new revision. Snapshot BEFORE the queue resets or cap defers.
  c.execute("""INSERT OR IGNORE INTO forum_detail_history(provider,thread_id,source_token,recorded,observed,phase,original_id,post_id,status,reply_date,reply_url,reply_label,primary_shape,primary_date,primary_topics)
   SELECT d.provider,d.thread_id,d.revision,?,d.updated,d.phase,d.original_id,d.post_id,d.status,d.reply_date,d.reply_url,d.reply_label,
   coalesce(p.body_shape,''),coalesce(p.source_date,''),coalesce(p.topics,'[]')
   FROM forum_details d LEFT JOIN forum_primary_observation p ON p.thread_id=d.thread_id AND p.provider=d.provider AND p.revision=d.revision
   WHERE d.provider=? AND d.thread_id=? AND d.revision=? AND (d.phase='done' OR p.thread_id IS NOT NULL)""",(now,provider,tid,prior_rev))
  c.execute("""UPDATE forum_listing_versions SET listing_generation=listing_generation+?,last_activity_at=?,source_token=?,
   pending_since=CASE WHEN pending_since>0 THEN pending_since WHEN EXISTS(SELECT 1 FROM forum_details d WHERE d.provider=? AND d.thread_id=?) THEN ? ELSE 0 END
   WHERE provider=? AND thread_id=?""",(int(content_change),activity if provider=='forum_thread' else '',prior_rev+1,provider,tid,now,provider,tid))
  c.execute("DELETE FROM forum_detail_history WHERE provider=? AND thread_id=? AND source_token NOT IN (SELECT source_token FROM forum_detail_history WHERE provider=? AND thread_id=? ORDER BY source_token DESC LIMIT 5)",(provider,tid,provider,tid))

def forum_observe_primary_hash(c,provider,tid,rev,data,now):
 # Only a validated current thread response may establish an observed body
 # generation. Compare like representations, not text-vs-HTML or missing body.
 raw=data.get('text_content');visible,_=forum_visible_body(data.get('html_content'))
 def digest(x):
  return hashlib.sha256(x.encode('utf-8')).hexdigest() if isinstance(x,str) and x.strip() and len(x)<=64000 else ''
 text_hash,html_hash=digest(raw),digest(visible)
 if not text_hash and not html_hash:return
 old=c.execute('SELECT generation,text_hash,html_hash FROM forum_primary_hash WHERE provider=? AND thread_id=?',(provider,tid)).fetchone()
 changed=bool(old and ((old[1] and text_hash and old[1]!=text_hash) or (old[2] and html_hash and old[2]!=html_hash)))
 c.execute("""INSERT INTO forum_primary_hash VALUES(?,?,?,?,?,?,?) ON CONFLICT(provider,thread_id) DO UPDATE SET
 source_token=excluded.source_token,generation=excluded.generation,text_hash=CASE WHEN excluded.text_hash<>'' THEN excluded.text_hash ELSE text_hash END,
 html_hash=CASE WHEN excluded.html_hash<>'' THEN excluded.html_hash ELSE html_hash END,observed=excluded.observed""",
 (provider,tid,rev,(old[0]+int(changed)) if old else 1,text_hash,html_hash,now))

def forum_listing_versions_summary(c):
 return dict(tracked=c.execute('SELECT count(*) FROM forum_listing_versions').fetchone()[0],
  pending=c.execute('SELECT count(*) FROM forum_listing_versions WHERE pending_since>0').fetchone()[0],
  historical_observations=c.execute('SELECT count(*) FROM forum_detail_history').fetchone()[0],
  listing_changes=c.execute('SELECT coalesce(sum(listing_generation-1),0) FROM forum_listing_versions').fetchone()[0],
  observed_primary_changes=c.execute('SELECT coalesce(sum(generation-1),0) FROM forum_primary_hash').fetchone()[0])

def forum_listing_closed(flags):
 # The third segment is populated by the explicit is_closed boolean, never
 # a title or the optional user-controlled prefix.
 parts=flags.split(' · ') if isinstance(flags,str) else []
 return len(parts)>=3 and parts[1]=='Жалоба: заявление, не доказанный факт' and parts[2]=='Закрыта'

def external_forum_enqueue(c,sid,entries,baseline,now,changed=()):
 if EXT_FORUM_CONFIG[sid]['kind'] not in ('complaint','auction','start'):return
 provider=EXTERNAL_SPECS[sid][0]
 # Baseline: one freshest topic per section. Subsequent scans: newly seen or revised topics.
 candidates=sorted(entries,key=lambda e:(forum_listing_closed(e[4]),e[3]),reverse=True)
 for e in candidates:
  tid=e[0]
  r=c.execute('SELECT revision,first_seen,title FROM external_entries WHERE provider=? AND remote_id=?',(provider,tid)).fetchone()
  if not r:continue
  old=c.execute('SELECT revision,phase FROM forum_details WHERE thread_id=?',(tid,)).fetchone()
  if old and old[0]==r[0]:continue
  if not old and not (baseline and (tid in changed or r[1]==now)) and e!=candidates[0]:continue
  if c.execute("SELECT count(*) FROM forum_details WHERE phase IN ('thread','posts','post')").fetchone()[0]>=512:break
  c.execute("""INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated) VALUES(?,?,?,?,?,'thread',?,?)
   ON CONFLICT(thread_id) DO UPDATE SET source_id=excluded.source_id,provider=excluded.provider,revision=excluded.revision,title=excluded.title,phase='thread',due=excluded.due,updated=excluded.updated,failures=0,pages=0,original_id='',post_id='',status='',reply_date='',reply_url='',reply_label=''""",(tid,sid,provider,r[0],r[2],now,now))
  if not baseline:break
def external_forum_seed(now):
 with db() as c:
  c.execute("DELETE FROM forum_reply_review_attempt WHERE NOT EXISTS(SELECT 1 FROM forum_details d WHERE d.thread_id=forum_reply_review_attempt.thread_id AND d.provider=forum_reply_review_attempt.provider AND d.revision=forum_reply_review_attempt.revision)")
  c.execute("DELETE FROM forum_original_review_attempt WHERE NOT EXISTS(SELECT 1 FROM forum_details d WHERE d.thread_id=forum_original_review_attempt.thread_id AND d.provider=forum_original_review_attempt.provider AND d.revision=forum_original_review_attempt.revision)")
  c.execute("DELETE FROM forum_reply_alternates WHERE NOT EXISTS(SELECT 1 FROM forum_details d WHERE d.thread_id=forum_reply_alternates.thread_id AND d.provider=forum_reply_alternates.provider AND d.revision=forum_reply_alternates.revision)")
  c.execute("UPDATE forum_details SET phase='stale' WHERE phase IN ('thread','posts','post') AND NOT EXISTS(SELECT 1 FROM external_entries e WHERE e.provider=forum_details.provider AND e.remote_id=forum_details.thread_id AND e.revision=forum_details.revision)")
  # Recover the top topic of already completed first-pass sections during upgrade.
  for sid,provider in c.execute("SELECT id,provider FROM external_sources WHERE enabled=1 AND baseline=1 AND provider IN ('forum_thread','forum_candidate')").fetchall():
   if c.execute("SELECT 1 FROM forum_details WHERE source_id=? LIMIT 1",(sid,)).fetchone():continue
   rows=c.execute("SELECT e.remote_id,e.title,e.url,e.published_label,e.flags FROM external_refs r JOIN external_entries e ON e.provider=r.provider AND e.remote_id=r.remote_id WHERE r.source_id=? ORDER BY e.published_label DESC LIMIT 1",(sid,)).fetchall()
   if rows:external_forum_enqueue(c,sid,rows,False,now)
FORUM_LABEL_SUFFIX=' · требует проверки полномочий автора'
FORUM_DISPOSITION_LABELS={
 'accept':'В тексте: жалоба принята','reject':'В тексте: жалоба отклонена',
 'deny':'В тексте: отказано','approve':'В тексте: одобрено','auction':'В тексте: аукцион завершён'}
FORUM_AMBIGUOUS_LABEL='Формулировки ответа расходятся · читать оригинал'
FORUM_REPLY_LABELS={x+FORUM_LABEL_SUFFIX for x in FORUM_DISPOSITION_LABELS.values()}
def forum_reply_signals(text):
 # Sentence-level verdict language; keep non-verdict administrative signals
 # separate. No identity/role inference and no promotion of quoted allegations.
 if not isinstance(text,str) or not text.strip() or len(text)>64000:return set()
 text=html.unescape(re.sub(r'<[^>]{0,256}>',' ',text))
 signals=set()
 for part in re.split(r'[.!?;\r\n]+',text):
  part=' '.join(part.casefold().replace('ё','е').strip().split())
  if not part or len(part)>220:continue
  # Sentence-local direct assertions, with an explicit fail-closed guard for
  # reported speech, future, hypothetical and temporal correction words.
  if re.search(r'\b(?:если|возможно|вероятно|думаю|считаю|предполагаю|будет|будут|должн[аоы]?|прошу|почему|хочу|сказал[аи]?|написал[аи]?|цитат[аеуы]|сообщил[аи]?|сообщили|ранее|прежде)\b',part) or any(x in part for x in ('«','»','"','“','”')):continue
  # Explicit partial/procedural decisions must not become full acceptance.
  if re.fullmatch(r'^(?:ваша\s+|данная\s+)?жалоб[ау]\s+(?:принята|одобрена|удовлетворена|удовлетворяю)\s+частично(?:\s*[,—:-]\s*[^;.!?]{1,140})?$',part):
   signals.add('partial');continue
  if re.fullmatch(r'^(?:ваша\s+)?жалоба\s+(?:не принята к рассмотрению(?: из-за оформления)?|возвращена на (?:дооформление|доработку))$',part):
   signals.add('procedural_review');continue
  if re.fullmatch(r'^(?:проверка завершена,\s*)?нарушений(?: в действиях администратора)? не (?:выявлено|обнаружено)$',part):
   signals.add('review_closed');signals.add('review_no_violation');continue
  if re.fullmatch(r'^тема рассмотрена без вынесения решения$',part):
   signals.add('review_closed');continue
  if re.search(r'\b(?:частично|не|но|однако|впоследствии|после пересмотра|отменен[ао]?|отменено)\b',part):
   # Direct removal sentence is a separate statement, not an accepted complaint.
   if not re.fullmatch(r'^(?:наказание|блокировка|бан)\s+отменен[ао]?(?:,\s*можете продолжать играть)?$',part):continue
  # Restrict postfixes to a harmless enumerated phrase instead of arbitrary
  # prose that could reverse or qualify the result.
  for key,pat in (
   ('accept',r'^(?:ваша\s+|данная\s+)?жалоба\s+(?:принята|одобрена|удовлетворена)$|^по (?:вашей\s+)?(?:жалобе|обращению)\s+принято положительное решение$'),
   ('reject',r'^(?:ваша\s+|данная\s+)?жалоба\s+(?:отклонена|отказана|оставлена без удовлетворения)$|^по (?:вашей\s+)?(?:жалобе|обращению)\s+принято отрицательное решение$'),
   ('deny',r'^(?:в\s+(?:жалобе|разбане|апелляции|пересмотре|удовлетворении (?:жалобы|обращения)))?\s*(?:отказано|отказываю)$'),
   ('approve',r'^одобрено$'),
   ('auction',r'^аукцион\s+(?:завершен|окончен)$'),
   ('penalty_correct',r'^(?:наказание|блокировка|бан)\s+(?:(?:выдан[ао]?\s+)?(?:верно|корректно|правомерно|по правилам|согласно правилам)|(?:остается|оставлен[ао]?) в силе)$'),
   ('penalty_error',r'^(?:наказание|блокировка|бан)\s+(?:выдан[ао]? ошибочно|выдан[ао]? по ошибке|признан[ао]? ошибочн(?:ым|ой))$'),
   ('penalty_removed',r'^(?:(?:наказание|блокировка(?: аккаунта)?|бан)\s+(?:снят[ао]?|отменен[ао]?|аннулирован[ао]?)|(?:игрок|аккаунт) разблокирован)(?:,\s*можете продолжать играть)?$'),
   ('staff_action',r'^администратор\s+(?:получил\s+наказание|наказан|получил\s+выговор)$|^с администратором проведена (?:профилактическая\s+)?беседа$'),
   ('review_closed',r'^(?:жалоба|тема)\s+рассмотрена$|^рассмотрен[ао]$|^закрыто$')):
   if re.fullmatch(pat,part):signals.add(key)
 return signals

def forum_reply_parse(text):
 if not isinstance(text,str) or len(text)>64000:return set()
 # A stand-alone sentence following a reported heading can be a quotation
 # even when both API representations contain identical unmarked text.
 if re.search(r'(?i)\b(?:сказал[аи]?|написал[аи]?|цитат[ауы]|сообщил[аи]?|ответил[аи]?|пример|шаблон|вопрос)\b[^:\n]{0,80}:',text):return set()
 if re.search(r'(?i)\[/?quote(?:=[^\]]*)?\]|(?:^|\n)\s*>',text):return set()
 # Do not parse a question as an assertion. Remove question sentences first.
 text=re.sub(r'[^.!?;\r\n]*\?', ' ',text)
 signals=forum_reply_signals(text)
 # Registration is not a substantive decision. Qualify an isolated
 # acceptance sentence using the surrounding post, in either representation.
 plain=html.unescape(re.sub(r'<[^>]{0,256}>',' ',text))
 if re.search(r'(?i)\b(?:ваша\s+|данная\s+)?жалоба\s+принята(?:\s+к\s+рассмотрению|\s*[.!;,:—-]+\s*(?:ожидайте|ждите|дождитесь|ожидаем)\s+(?:ответа|рассмотрения|решения|проверки|вердикта))\b',plain):
  signals-={'accept','approve'}
  signals.add('procedural_review')
 # If the surrounding text mentions a later correction, do not label an
 # earlier isolated accepted/denied sentence as the current disposition.
 if signals&FORUM_DISPOSITION_LABELS.keys() and re.search(r'(?i)\b(?:ранее|прежде|первоначально|после пересмотра|решение (?:отменено|изменено)|ранее принятое решение)\b',text):
  signals-=FORUM_DISPOSITION_LABELS.keys()
 return signals

def external_forum_detail_label(body):
 if not isinstance(body,str):return 'Тело ответа недоступно'
 if len(body)>64000 or not body.strip():return 'Тело ответа недоступно или слишком короткое'
 signals=forum_reply_parse(body);verdicts=signals&FORUM_DISPOSITION_LABELS.keys()
 if verdicts and signals&{'partial','procedural_review'}:return 'Формулировка частичного или процедурного решения · читать оригинал'
 if len(verdicts)>1:return FORUM_AMBIGUOUS_LABEL
 if len(verdicts)==1:return FORUM_DISPOSITION_LABELS[next(iter(verdicts))]+FORUM_LABEL_SUFFIX
 return 'Решение не распознано · читать оригинал'
def forum_visible_body(body,max_visible=8000):
 # Bounded parsing of the same API response: exclude quotes, signatures,
 # code/spoilers and hidden content. Not a second source or role verification.
 if not isinstance(body,str) or not body.strip():return None,False
 if len(body)>64000:return None,False
 class Visible(html.parser.HTMLParser):
  VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}
  BLOCK={'blockquote','script','style','template','pre','code','noscript'}
  def __init__(self):super().__init__(convert_charrefs=True);self.stack=[];self.parts=[];self.excluded=False;self.size=0;self.overflow=False
  def handle_starttag(self,tag,attrs):
   if len(self.stack)>=80:self.overflow=True;return
   attrs=dict(attrs);cls=' '.join((attrs.get('class') or '',attrs.get('data-type') or '')).casefold()
   css=(attrs.get('style') or '').replace(' ','').casefold()
   hidden=(tag in self.BLOCK or any(t in cls for t in ('quote','signature','spoiler','bbcodeblock--code')) or
    'hidden' in attrs or attrs.get('aria-hidden')=='true' or 'display:none' in css or 'visibility:hidden' in css)
   if hidden:self.excluded=True
   skip=hidden or bool(self.stack and self.stack[-1][1])
   if tag not in self.VOID:self.stack.append((tag,skip))
   if not skip:self.handle_data('\n' if tag in ('p','div','br','li','section','article') else ' ')
  def handle_startendtag(self,tag,attrs):
   self.handle_starttag(tag,attrs)
   if tag not in self.VOID:self.handle_endtag(tag)
  def handle_endtag(self,tag):
   for i in range(len(self.stack)-1,-1,-1):
    if self.stack[i][0]==tag:
     del self.stack[i:];break
   if not self.stack or not self.stack[-1][1]:self.handle_data('\n' if tag in ('p','div','li','section','article') else ' ')
  def handle_data(self,data):
   if self.stack and self.stack[-1][1]:return
   if self.size+len(data)>max_visible:self.overflow=True;return
   self.size+=len(data);self.parts.append(data)
 p=Visible()
 try:p.feed(body);p.close()
 except (ValueError,TypeError,RecursionError):return None,False
 if p.overflow:return None,p.excluded
 return ' '.join(p.parts),p.excluded
def forum_reply_html_signal(body):
 text,excluded=forum_visible_body(body)
 return (external_forum_detail_label(text) if text is not None else None),excluded

def forum_reply_representation(text_body,html_body):
 text=external_forum_detail_label(text_body);own,excluded=forum_reply_html_signal(html_body)
 tr=text in FORUM_REPLY_LABELS;hr=own in FORUM_REPLY_LABELS
 if FORUM_AMBIGUOUS_LABEL in (text,own):
  return FORUM_AMBIGUOUS_LABEL,'conflicting_labels'
 if tr and hr:
  if text==own:return text,'same_label'
  return FORUM_AMBIGUOUS_LABEL,'conflicting_labels'
 if tr and excluded and own is not None:
  return 'Формулировка может относиться к цитате · читать оригинал','quoted_or_hidden'
 if hr:return 'Решение не распознано · читать оригинал','html_only_signal'
 if tr:return 'Решение не распознано · читать оригинал','text_only_signal'
 return text,'no_recognized_signal' if own is not None else 'html_unavailable'

FORUM_FACT_EXTRACTOR='forum_source_statements_v6_2'
def forum_literal_context_safe(text,start,end,reported_from=None,quoted_format=False):
 # Bounded clause guard for numeric references. Do not select durations
 # from future, request, negation, or reported fragments.
 if quoted_format or reported_from is not None and reported_from<end:return False
 floor=max(0,start-320);ceiling=min(len(text),end+320)
 left=max(text.rfind(ch,floor,start) for ch in '.!?;\r\n')+1
 if left==0 and floor:return False
 ends=[i for ch in '.!?;\r\n' if (i:=text.find(ch,end,ceiling))>=0]
 right=min(ends) if ends else len(text)
 if not ends and ceiling<len(text) or right-left>320:return False
 clause=text[left:right]
 if right<len(text) and text[right]=='?':return False
 if re.search(r'(?i)\b(?:если|возможно|вероятно|якобы|будет|будут|должен|должна|должны|прошу|просил[аи]?|просили|хочу|не|нет|ранее|прежде|сказал[аи]?|написал[аи]?|написали|сообщил[аи]?|сообщили|другому|другой)\b',clause):return False
 if any(x in clause for x in ('«','»','"','“','”')):return False
 return True

def forum_statement_literals(text):
 if not isinstance(text,str) or not 1<=len(text)<=64000:return {}
 found={}
 reported=re.search(r'(?i)\b(?:сказал[аи]?|написал[аи]?|написали|цитат[ауы]|сообщил[аи]?|сообщили|пример|шаблон|вопрос)\b[^:\n]{0,80}:',text)
 reported_from=reported.start() if reported else None
 quoted_format=bool(re.search(r'(?i)\[/?quote(?:=[^\]]*)?\]|(?:^|\n)\s*>',text))
 def add(kind,value,m):
  key=(kind,str(value));a,b=m.span()
  if key not in found and len(found)<32:found[key]=(a,b,hashlib.sha256(text[a:b].encode()).hexdigest())
 # Statement locators share the same sentence-level guards as resolution;
 # questions/conditional/partial/negated phrases cannot become outcome facts.
 mapping={'accept':'accepted_mentioned','reject':'rejected_mentioned','deny':'denied_mentioned','approve':'approved_mentioned','auction':'auction_finished_mentioned'}
 signals=forum_reply_parse(text)
 if len(signals&FORUM_DISPOSITION_LABELS.keys())>1 or signals&{'partial','procedural_review'}:signals-=FORUM_DISPOSITION_LABELS.keys()
 for part in re.finditer(r'[^.!?;\r\n]+(?:[.!?;]|$)',text):
  for signal in sorted(forum_reply_parse(part[0])&signals):
   if signal in mapping:add('outcome_phrase_mentioned',mapping[signal],part)
   elif signal in ('penalty_correct','penalty_removed','staff_action','review_closed','partial','procedural_review','penalty_error','review_no_violation'):add('administrative_statement_mentioned',signal,part)
 for m in re.finditer(r'(?i)\b(?:ставка|цена)\s*[:—-]\s*([0-9]{1,3}(?:[ .][0-9]{3}){1,6}|[0-9]{1,19})\s*(SA\$|VC\$|AZ[- ]?Coins?|\$)(?![A-Za-zА-Яа-яЁё])',text):
  currency=m[2].upper().replace(' ','').replace('-','')
  add('auction_stake_mentioned',re.sub(r'[ .]','',m[1])+':'+('currency_unspecified_dollar_symbol' if currency=='$' else currency),m)
 for m in re.finditer(r'(?i)\b(стартовая ставка|начальная ставка|начальная цена|шаг ставки|минимальный шаг)\s*[:—-]\s*('+AUCTION_AMOUNT_RE+r')\s*('+AUCTION_CURRENCY_RE+r')(?![A-Za-zА-Яа-яЁё0-9])',text):
  value=re.sub(r'[ .]','',m[2]);cur=m[3].upper().replace(' ','').replace('-','')
  if cur in ('AZCOIN','AZCOINS'):cur='AZ'
  add('auction_step_mentioned' if 'шаг' in m[1].casefold() else 'auction_start_bid_mentioned',value+':'+('currency_unspecified_dollar_symbol' if cur=='$' else cur),m)
 # Only explicit units; bare $ does not prove in-game currency.
 for m in re.finditer(r'(?i)(?<![\w\d.,])([0-9]{1,3}(?:[ .][0-9]{3}){1,6}|[0-9]{1,19})\s*(SA\$|VC\$|AZ[- ]?Coins?)(?![A-Za-zА-Яа-яЁё])',text):
  number=re.sub(r'[ .]','',m[1]);currency=m[2].upper().replace(' ','').replace('-','')
  add('game_amount_mentioned',number+':'+currency,m)
 for m in re.finditer(r'(?i)\b(бан|блокировк[аеиу]|мут|деморган|предупреждени[ея]|варн)\s+(?:на\s+)?([1-9][0-9]{0,5})\s*(минут[ауы]?|мин\.?|час(?:ов|а)?|ч\.|д(?:ень|ня|ней)|дн\.?|д\.|сутки|суток)(?![\w\d])',text):
  if not forum_literal_context_safe(text,*m.span(),reported_from,quoted_format):continue
  kind='ban' if m[1].casefold().startswith(('бан','блокиров')) else 'mute' if m[1].casefold()=='мут' else 'jail' if m[1].casefold()=='деморган' else 'warn'
  unit='minutes' if m[3].casefold().startswith('мин') else 'hours' if m[3].casefold().startswith('ч') else 'days'
  add('penalty_duration_mentioned',kind+':'+m[2]+':'+unit,m)
 for m in re.finditer(r'(?i)\b(?:пункт|п\.)\s*([1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3})(?!\d|\.\d)',text):
  if forum_literal_context_safe(text,*m.span(),reported_from,quoted_format):add('rule_reference_mentioned',m[1],m)
 for key in sorted(HELP_CONTEXT_MECHANICS):
  m=re.search(HELP_CHANGE_SUBJECTS[key],text,re.I)
  if m:add('game_mechanic_mentioned',key,m)
 return found

# BEGIN GENERATED FORUM V7 SHADOW (build_embed.py)
# Canonical selected-source SHA256: dc53182b30a621c63e1604a6ea9293aa657f4bb4f4aa0ed72768ee94087a6d7b
def _forum_v7_embedded():
 if hasattr(_forum_v7_embedded,'_cache'):return _forum_v7_embedded._cache
 import copy, hashlib, re
 from bisect import bisect_left

 UNKNOWN_TIME = {"utc": None, "precision": "unknown", "basis": "unknown"}

 MAX_BODY = 64000

 PII = re.compile(r"(?:\b(?:https?://|www\.)[^\s]+|\b\S+@\S+|@\w+|\b(?:телефон|паспорт|адрес проживания|реальное имя|настоящее имя)\b)", re.I)

 UNSAFE = re.compile(
     r"\b(?:если|возможно|вероятно|предположительно|предполагаю|думаю|считаю|кажется|"
     r"якобы|будет|будут|могут|может|мог|могла|должен|должна|должны|"
     r"хочу|прошу|почему|цитата|написал[аи]?|сказал[аи]?|сообщил[аи]?|"
     r"говорил[аи]?|ранее|прежде|первоначально|впоследствии|раньше)\b"
 )

 REPORTED_HEADING = re.compile(r"(?i)\b(?:сказал[аи]?|написал[аи]?|цитат[ауы]|сообщил[аи]?|ответил[аи]?|вопрос|пример|шаблон)\b[^:\n]{0,80}:")

 REQUEST_APPEAL = re.compile(r"прошу\s+(?:пересмотреть\s+(?:блокировку|бан|наказание)|снять\s+(?:блокировку|бан|наказание)|разбанить(?:\s+меня)?)\Z")

 RULE = r"(?:пункт(?:а|у|ом|е)?|п\.)\s*(?:правил\s+)?([1-9]\d{0,2}(?:\.\d{1,3}){1,3})(?![\w.])"

 RULE_RX = re.compile(r"(?<!\w)" + RULE)

 KIND_NOUN = r"(?:бан(?:а)?|блокировк[ауеи]|мут(?:а)?|деморган(?:а)?|предупреждени[ея]|варн(?:а)?)"

 VERB = r"(?:забанили|заблокировали|замутили|посадили\s+в\s+деморган|выдали\s+предупреждение|выдали\s+варн)"

 PAST = r"(?:забанен[ао]?|заблокирован[ао]?|замутен[ао]?|предупрежден[ао]?)"

 DURATION = re.compile(r"^(?:на\s+)?(?P<n>[1-9]\d{0,5})\s*(?P<u>минут(?:а|ы|у)?|мин\.?|час(?:а|ов)?|день|дня|дней|сутки|суток|сут\.?)(?=\s|$)")

 PERMANENT = re.compile(r"^(?:на\s+)?(?:навсегда|пожизненно|бессрочно|бессрочная|бессрочный)(?=\s|$)")

 REASONS = (
     (r"использование\s+читов|читы|чит(?:ов)?", "использование читов"),
     (r"оскорбление\s+игрока|оскорбления\s+игроков|оскорбление", "оскорбление"),
     (r"нарушение\s+правил\s+игры|нарушение\s+правил", "нарушение правил игры"),
     (r"флуд", "флуд"),
     (r"дм|deathmatch", "DM"),
     (r"рк|revenge\s+kill", "RK"),
     (r"мг|metagaming", "MG"),
     (r"пг|powergaming", "PG"),
     (r"нрп|non\s*rp|nonrp", "NonRP"),
     (r"помеха\s+игровому\s+процессу", "помеха игровому процессу"),
     (r"использование\s+багов|багоюз", "использование багов"),
 )

 DECISIONS = (
     (r"(?:ваша |данная )?жалоб[ау]\s+(?:принята|одобрена|удовлетворена|удовлетворяю)\s+частично", "partial", "complaint"),
     (r"(?:ваша |данная )?жалоба\s+(?:не принята к рассмотрению(?: из-за оформления)?|возвращена на (?:дооформление|доработку))", "procedural", "complaint"),
     (r"(?:ваша |данная )?жалоба\s+(?:принята|одобрена|удовлетворена)|по (?:вашей )?(?:жалобе|обращению) принято положительное решение", "accepted", "complaint"),
     (r"(?:ваша |данная )?жалоба\s+(?:отклонена|оставлена без удовлетворения)|по (?:вашей )?(?:жалобе|обращению) принято отрицательное решение", "rejected", "complaint"),
     (r"в\s+(?:жалобе|разбане|апелляции|пересмотре|удовлетворении (?:жалобы|обращения))\s+отказано", "rejected", "complaint"),
     (r"(?:наказание|блокировка|бан)\s+(?:выдан[ао]? (?:верно|корректно|правомерно|по правилам|согласно правилам)|(?:остается|оставлен[ао]?) в силе)", "upheld", "sanction"),
     (r"(?:наказание|блокировка(?: аккаунта)?|бан)\s+(?:снят[ао]?|отменен[ао]?|аннулирован[ао]?)|(?:игрок|аккаунт) разблокирован", "revoked", "sanction"),
     (r"(?:наказание|блокировка|бан)\s+(?:изменен[ао]?|пересмотрен[ао]?)|срок наказания изменен", "changed", "sanction"),
     (r"тема рассмотрена без вынесения решения", "no_decision", "complaint"),
 )

 APPEALS = (
     (r"(?:я\s+)?подал[аи]?\s+(?:апелляцию|жалобу на (?:бан|блокировку|наказание))|апелляция подана", "filed"),
     (r"апелляция\s+(?:получена|зарегистрирована|принята к рассмотрению)|ваша апелляция получена", "acknowledged"),
     (r"апелляция\s+(?:рассматривается|на рассмотрении|находится на рассмотрении)", "reviewing"),
     (r"апелляция рассмотрена|по апелляции принято решение", "resolved"),
     (r"(?:я\s+)?отозвал[аи]?\s+апелляцию|апелляция отозвана", "withdrawn"),
 )

 def _n(text):
     return " ".join(text.casefold().replace("ё", "е").split()).strip()

 def _quote_intervals(text):
     """Mask explicit quotation and hidden markup; malformed markers fail closed."""
     intervals = []
     # We accept two plain/visible representations only. Treat any markup as
     # an unsupported representation rather than accidentally matching hidden text.
     if re.search(r"<\s*/?\s*[a-z][^>]*>|\[(?:/?quote|/?spoiler|/?code|/?hide)\b", text, re.I):
         return None
     opening = {"«": "»", "“": "”", "„": "“", '"': '"'}
     stack = []
     for i, ch in enumerate(text):
         if stack and ch == stack[-1][1]:
             start, _ = stack.pop()
             if not stack:
                 intervals.append((start, i + 1))
         elif ch in opening:
             stack.append((i, opening[ch]))
         elif ch in ("»", "”"):
             return None
     return None if stack else intervals

 def _sentences(text):
     intervals = _quote_intervals(text)
     if intervals is None:
         return []
     # Quoted content can contain punctuation and newlines. Keep the boundaries
     # of every original clause and only emit direct, unquoted spans.
     spans = []
     start = 0
     for i, ch in enumerate(text):
         if ch not in ".!?;\r\n":
             continue
         if ch == ".":
             if i > 0 and i + 1 < len(text) and text[i - 1].isdigit() and text[i + 1].isdigit():
                 continue
             if re.search(r"(?i)(?<!\w)п$", text[max(0, i - 2):i]) and re.match(r"\s*\d", text[i + 1:]):
                 continue
         spans.append((start, i + 1))
         start = i + 1
     spans.append((start, len(text)))
     out = []
     starts = [a for a, _ in intervals]
     heading = REPORTED_HEADING.search(text)
     for a, b in spans:
         raw = text[a:b]
         a += len(raw) - len(raw.lstrip())
         b -= len(raw) - len(raw.rstrip())
         if b <= a:
             continue
         raw = text[a:b]
         quote_i = bisect_left(starts, b) - 1
         if len(raw) > 320 or raw.endswith("?") or (quote_i >= 0 and a < intervals[quote_i][1]):
             continue
         key = _n(raw.rstrip(".!;"))
         if not key or (UNSAFE.search(key) and not REQUEST_APPEAL.fullmatch(key)) or PII.search(raw):
             continue
         # A reported-speech heading (even in a prior line) invalidates the
         # extraction rather than guessing where someone else's quotation ends.
         if heading and heading.start() < b:
             continue
         out.append((key, a, b))
     return out

 def _kind(word):
     if word.startswith(("бан", "блокиров", "забан", "заблокир")):
         return "ban"
     if word.startswith(("мут", "замут")):
         return "mute"
     if "деморган" in word:
         return "jail"
     if "предупрежд" in word or "варн" in word:
         return "warn"
     return None

 def _sanction(key):
     # Anchors are deliberately case-local: a third person's explicit sanction
     # can only be attached when the caller scoped the statement to this subject.
     # A bare noun without duration or imposition verb is not a sanction claim.
     patterns = (
         (rf"^(?:меня\s+)?(?P<word>{VERB})(?:\s+(?P<tail>.+))?$", True, False),
         (rf"^(?P<target>(?:игрок|аккаунт|персонаж)\s+)?(?P<word>{PAST})(?:\s+(?P<tail>.+))?$", True, True),
         (rf"^(?:я\s+)?получил[аи]?\s+(?P<word>{KIND_NOUN})(?:\s+(?P<tail>.+))?$", True, False),
         (rf"^(?:выдан[ао]?\s+)(?P<word>{KIND_NOUN})(?:\s+(?P<tail>.+))?$", True, True),
         (rf"^(?P<word>{KIND_NOUN})\s+(?:выдан[ао]?|назначен[ао]?)(?:\s+(?P<tail>.+))?$", True, True),
         (rf"^(?P<word>{KIND_NOUN})\s+(?P<tail>.+)$", False, False),
     )
     for prefix in ("суть жалобы: ", "заявление: в игре ", "заявление: ", "в игре "):
         if key.startswith(prefix):
             key = key[len(prefix):]
             break
     if re.search(r"\b(?:не|без|но|однако|вместо|либо|или|снят[ао]?|отменен[ао]?|аннулирован[ао]?)\b", key):
         return None
     for pattern, explicit, authorizable in patterns:
         m = re.fullmatch(pattern, key)
         if not m:
             continue
         kind = _kind(m.group("word"))
         if not kind:
             continue
         tail = m.group("tail") or ""
         duration = unit = None
         dm = DURATION.match(tail)
         pm = PERMANENT.match(tail)
         if dm:
             duration = int(dm["n"])
             if not 1 <= duration <= 999999:
                 continue
             u = dm["u"]
             unit = "minutes" if u.startswith("мин") else "hours" if u.startswith("час") else "days"
             tail = tail[dm.end():].strip()
         elif pm:
             unit = "permanent"
             tail = tail[pm.end():].strip()
         elif not explicit:
             continue
         reason = None
         rule_ids = []
         # Accept a short explicit reason and/or numbered rule citation. A tail
         # describing uncertainty or another event is not a direct sanction.
         tail = tail.lstrip(" ,:—-")
         if tail:
             # optional "по пункту 2.3" or "по п. 2.3" anywhere in the suffix
             rm = re.search(r"\b(?:по\s+)?" + RULE, tail)
             if rm:
                 rule_ids.append(rm[1])
                 tail = (tail[:rm.start()] + " " + tail[rm.end():]).strip(" ,:—-")
             if tail.startswith("за "):
                 phrase = tail[3:].strip()
                 if not phrase or len(phrase) > 100 or any(ch in phrase for ch in ",:;"):
                     continue
                 # Unknown reasons remain unknown. Never save the arbitrary
                 # suffix or a real person's information.
                 for pat, label in REASONS:
                     if re.fullmatch(pat, phrase):
                         reason = label
                         break
             elif tail:
                 continue
         return (dict(kind=kind, duration_value=duration, duration_unit=unit,
                      reason_game=reason), authorizable and ("target" not in m.groupdict() or bool(m.group("target"))), rule_ids)
     return None

 def _parse(key, source_role):
     """Yield (predicate, value, explicit_direct, modality hint)."""
     if REQUEST_APPEAL.fullmatch(key):
         # A request signals an appeal candidate, not proof it was filed.
         return [("appeal", {"state": "unknown", "case_link": None}, False, "statement")]
     correction_marker = False
     for prefix in ("после пересмотра ", "после рассмотрения апелляции "):
         if key.startswith(prefix):
             key = key[len(prefix):]
             correction_marker = True
             break
     for pattern, outcome, scope in DECISIONS:
         if re.fullmatch(pattern, key):
             return [("decision", {"outcome": outcome, "scope": scope}, True,
                      "correction" if correction_marker or outcome in ("revoked", "changed") else "statement")]
     if correction_marker:
         return []
     for pattern, state in APPEALS:
         if re.fullmatch(pattern, key):
             return [("appeal", {"state": state, "case_link": None}, key.startswith(("апелляция ", "ваша апелляция ", "по апелляции ")), "statement")]
     # Some dispositions are too ambiguous to promote. "Бан ошибочный" is
     # not an annulment; "закрыто" is not a decision. Bare "отказано" is ambiguous.
     if key in ("закрыто", "рассмотрено", "одобрено", "отказано", "жалоба рассмотрена",
                "тема рассмотрена"):
         return []
     sanction = _sanction(key)
     out = []
     if sanction:
         value, explicit, rule_ids = sanction
         out.append(("sanction", value, explicit, "statement"))
         # Rule citation remains a reference, even in a verified statement.
         for rule_id in rule_ids:
             out.append(("rule", _rule_value(rule_id), False, "reference"))
         return out
     # Standalone rule citations must be explicit and not a hypothetical
     # reference (the general guard already rejects questions/future/quotes).
     m = re.fullmatch(r"(?:(?:пункт нарушения|правило|нарушение)\s*:\s*|по\s+|согласно\s+|нарушение\s+)?" + RULE, key)
     if m and "не" not in key.split():
         return [("rule", _rule_value(m[1]), False, "reference")]
     return []

 def _rule_value(rule_id):
     return dict(rule_id=rule_id, version=None, effective_from=copy.deepcopy(UNKNOWN_TIME),
                 effective_to=copy.deepcopy(UNKNOWN_TIME), comparison="not_checked")

 VERSION="forum_k1_shadow_v7"

 REASON_LABELS={label for _,label in REASONS}

 ROLES={"original_statement","reply_statement"}

 SANCTIONS={"ban","mute","jail","warn"}

 OUTCOMES={"partial","procedural","accepted","rejected","upheld","revoked","changed","no_decision"}

 APPEAL={"unknown","filed","acknowledged","reviewing","resolved","withdrawn"}

 MAX_FACTS=48

 def extract_mentions(text,role):
     if role not in ROLES or not isinstance(text,str) or not 0<len(text)<=MAX_BODY:return {}
     out={}
     def emit(kind,value,a,b):
         if len(out)>=MAX_FACTS:return
         key=(kind,value)
         if key not in out:out[key]=(a,b,hashlib.sha256(text[a:b].encode()).hexdigest())
     for key,a,b in _sentences(text):
         for predicate,v,explicit,hint in _parse(key,role):
             if predicate=="sanction":
                 k=v.get("kind")
                 if k not in SANCTIONS:continue
                 emit("sanction_kind_mentioned",k,a,b)
                 duration=v.get("duration_value");unit=v.get("duration_unit")
                 if type(duration) is int and 1<=duration<=999999 and unit in ("minutes","hours","days"):
                     emit("penalty_duration_mentioned",f"{k}:{duration}:{unit}",a,b)
                 elif duration is None and unit=="permanent":
                     emit("penalty_permanent_mentioned",k,a,b)
                 reason=v.get("reason_game")
                 if reason in REASON_LABELS:emit("penalty_game_reason_mentioned",reason,a,b)
             elif predicate=="rule":
                 rule=v.get("rule_id")
                 if isinstance(rule,str) and re.fullmatch(r"[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){1,3}",rule):emit("rule_reference_mentioned",rule,a,b)
             elif predicate=="appeal":
                 state=v.get("state")
                 if state in APPEAL:emit("appeal_state_mentioned","requested_or_unknown" if state=="unknown" else state,a,b)
             elif predicate=="decision":
                 outcome=v.get("outcome");scope=v.get("scope")
                 if outcome in OUTCOMES and scope in ("complaint","sanction"):
                     # A claimant can report a decision; reply phrasing is still
                     # only an observed statement, not verified authority.
                     emit("reply_decision_mentioned" if role=="reply_statement" else "original_decision_mentioned",scope+":"+outcome,a,b)
                     if hint=="correction":emit("correction_wording_mentioned",scope+":"+outcome,a,b)
     return out

 def compare(raw,visible,role,legacy_a=None,legacy_b=None):
     old=set(legacy_a or ())&set(legacy_b or ())
     a=extract_mentions(raw,role);b=extract_mentions(visible,role);agreed=set(a)&set(b)
     # Preserve all contradictory mentions, no automatic latest/strongest decision.
     outcomes={v for k,v in agreed if k=="reply_decision_mentioned"}
     conflict=any(len({v.split(":")[1] for v in outcomes if v.startswith(s+":")})>1 for s in ("complaint","sanction"))
     facts=[dict(kind=k,value=v,text_span=list(a[(k,v)][:2]),text_sha256=a[(k,v)][2],
                 visible_span=list(b[(k,v)][:2]),visible_sha256=b[(k,v)][2]) for k,v in sorted(agreed)]
     return dict(version=VERSION,role=role,legacy_agreed=len(old),shadow_agreed=len(agreed),shadow_new=len(agreed-old),
                 raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),conflicting_reply_mentions=conflict,
                 facts=facts,authority_verified=False,publication_ready=False)
 _forum_v7_embedded._cache=(compare,VERSION)
 return _forum_v7_embedded._cache
# END GENERATED FORUM V7 SHADOW

def forum_shadow_v7_enabled():
 return os.environ.get('ARZPULSE_FORUM_SHADOW_V7')=='local-shadow-v7'

FORUM_SHADOW_V7_MAX_ROWS=512
def forum_shadow_v7_capacity():
 # Pilot only. Additional storage is capped, no deletion. This is a
 # conservative admission check, not a replacement for C2 shared reservations.
 try:
  if not heavy_ok() or shutil.disk_usage(DATA).free<=8*1024**3+128*1024**2:return False
  size=data_capacity_bytes()
  return size is not None and size<=5*1024**3-128*1024**2
 except OSError:return False


def forum_shadow_v7_ingest(c,token,role,raw,visible,now):
 # Experimental local extraction only, no change to existing decisions or
 # routing, no new network/model call, and no source body retained. Separate
 # versioned rows: legacy source revision and token are unchanged.
 if not forum_shadow_v7_enabled() or role not in ('original_statement','reply_statement') or not forum_shadow_v7_capacity():return
 current=c.execute("""SELECT o.source_date FROM knowledge_forum_observations o
  JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.source_revision
  WHERE o.token=? AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
    WHERE r.provider=e.provider AND r.remote_id=e.remote_id)""",(token,)).fetchone()
 if not current:return
 ts=editorial_source_stamp(current[0],now)
 if not ts or forum_detail_exact_band(current[0],now)=='not_exact' or not now-7*86400<=ts<=now:return
 c.execute('SAVEPOINT forum_shadow_v7')
 try:
  compare,VERSION=_forum_v7_embedded()
  c.execute("""CREATE TABLE IF NOT EXISTS knowledge_forum_shadow_v7(
   token TEXT NOT NULL,version TEXT NOT NULL,legacy_agreed INTEGER NOT NULL,shadow_agreed INTEGER NOT NULL,
   shadow_new INTEGER NOT NULL,raw_only INTEGER NOT NULL,visible_only INTEGER NOT NULL,
   conflict INTEGER NOT NULL,observed INTEGER NOT NULL,PRIMARY KEY(token,version))""")
  c.execute("""CREATE TABLE IF NOT EXISTS knowledge_forum_shadow_v7_facts(
   token TEXT NOT NULL,version TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,
   text_start INTEGER NOT NULL,text_end INTEGER NOT NULL,text_sha256 TEXT NOT NULL,
   visible_start INTEGER NOT NULL,visible_end INTEGER NOT NULL,visible_sha256 TEXT NOT NULL,
   PRIMARY KEY(token,version,kind,value))""")
  if not c.execute('SELECT 1 FROM knowledge_forum_shadow_v7 WHERE token=? AND version=?',(token,VERSION)).fetchone():
   if c.execute('SELECT count(*) FROM knowledge_forum_shadow_v7').fetchone()[0]>=FORUM_SHADOW_V7_MAX_ROWS:
    c.execute('RELEASE forum_shadow_v7');return
   legacy=set(c.execute('SELECT kind,value FROM knowledge_forum_facts WHERE token=?',(token,)))
   result=compare(raw,visible,role,legacy,legacy)
   c.execute('INSERT INTO knowledge_forum_shadow_v7 VALUES(?,?,?,?,?,?,?,?,?)',(token,VERSION,result['legacy_agreed'],result['shadow_agreed'],result['shadow_new'],result['raw_only'],result['visible_only'],int(result['conflicting_reply_mentions']),now))
   for f in result['facts']:
    c.execute('INSERT INTO knowledge_forum_shadow_v7_facts VALUES(?,?,?,?,?,?,?,?,?,?)',(token,VERSION,f['kind'],f['value'],*f['text_span'],f['text_sha256'],*f['visible_span'],f['visible_sha256']))
  c.execute('RELEASE forum_shadow_v7')
 except Exception:
  c.execute('ROLLBACK TO forum_shadow_v7');c.execute('RELEASE forum_shadow_v7')
  try:c.execute("INSERT INTO counters VALUES('forum_shadow_v7_error',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
  except sqlite3.Error:pass

def forum_shadow_v7_summary(c,now):
 # Aggregate current enabled source observations only. No names/URLs/body
 # in diagnostics. Date and completion coverage distinguish old from new.
 if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_forum_shadow_v7'").fetchone():
  return dict(enabled=forum_shadow_v7_enabled(),available=False,pilot_limit=FORUM_SHADOW_V7_MAX_ROWS,publication_ready=False)
 rows=c.execute("""SELECT o.role,o.source_date,v.legacy_agreed,v.shadow_agreed,v.shadow_new,v.raw_only,v.visible_only,v.conflict
    FROM knowledge_forum_shadow_v7 v JOIN knowledge_forum_observations o ON o.token=v.token
    JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.source_revision
    WHERE v.version='forum_k1_shadow_v7' AND o.role IN ('original_statement','reply_statement')
    AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider=e.provider AND r.remote_id=e.remote_id)
    AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
    ORDER BY o.observed DESC LIMIT 1001""").fetchall()
 from collections import Counter
 totals=Counter();roles=Counter();dates=Counter()
 for role,date,old,new,extra,raw,visible,conflict in rows[:1000]:
  roles[role]+=1;ts=editorial_source_stamp(date,now)
  exact=forum_detail_exact_band(date,now)!='not_exact' and bool(ts)
  band='recent' if exact and now-7*86400<=ts<=now else 'historical' if exact and ts<now-7*86400 else 'unknown_or_future'
  dates[band]+=1
  totals['legacy_fact_count']+=old;totals['shadow_fact_count']+=new;totals['additional_fact_count']+=extra
  totals['raw_only']+=raw;totals['visible_only']+=visible;totals['conflict_observations']+=conflict
  totals['with_additional']+=bool(extra)
  totals['recent_with_additional']+=bool(extra and band=='recent')
 return dict(enabled=forum_shadow_v7_enabled(),available=True,version='forum_k1_shadow_v7',current_observations=min(1000,len(rows)),pilot_limit=FORUM_SHADOW_V7_MAX_ROWS,retained_shadow_rows=c.execute('SELECT count(*) FROM knowledge_forum_shadow_v7').fetchone()[0],truncated=len(rows)>1000,roles=dict(roles),dates=dict(dates),totals=dict(totals),authority_verified=False,publication_ready=False)

# V8 is an offline, default-disabled paired candidate experiment.
# BEGIN GENERATED FORUM V8 SHADOW (build_embed.py)
# Canonical selected-source SHA256: 7b5888822c19c9b8b57259d2e21411ac9f812424f947eef9fecf6ef3d7ed0c79
def _forum_v8_embedded():
 if hasattr(_forum_v8_embedded,'_cache'):return _forum_v8_embedded._cache
 import copy, hashlib, re
 from bisect import bisect_left

 MAX_BODY = 64000

 PII = re.compile(r"(?:\b(?:https?://|www\.)[^\s]+|\b\S+@\S+|@\w+|\b(?:телефон|паспорт|адрес проживания|реальное имя|настоящее имя)\b)", re.I)

 REPORTED_HEADING = re.compile(r"(?i)\b(?:сказал[аи]?|написал[аи]?|цитат[ауы]|сообщил[аи]?|ответил[аи]?|вопрос|пример|шаблон)\b[^:\n]{0,80}:")

 def _quote_intervals(text):
     """Mask explicit quotation and hidden markup; malformed markers fail closed."""
     intervals = []
     # We accept two plain/visible representations only. Treat any markup as
     # an unsupported representation rather than accidentally matching hidden text.
     if re.search(r"<\s*/?\s*[a-z][^>]*>|\[(?:/?quote|/?spoiler|/?code|/?hide)\b", text, re.I):
         return None
     opening = {"«": "»", "“": "”", "„": "“", '"': '"'}
     stack = []
     for i, ch in enumerate(text):
         if stack and ch == stack[-1][1]:
             start, _ = stack.pop()
             if not stack:
                 intervals.append((start, i + 1))
         elif ch in opening:
             stack.append((i, opening[ch]))
         elif ch in ("»", "”"):
             return None
     return None if stack else intervals

 VERSION="forum_candidate_v8"

 ROLES={"original_statement","reply_statement"}

 MAX_FACTS=48

 UNSAFE=re.compile(r"\b(?:если|возможно|вероятно|предположительно|кажется|думаю|считаю|предполагаю|якобы|по слухам|будет|будут|должен|должна|должны|мог[лаи]?|могут|может|прошу|хочу|почему|сказал[аи]?|написал[аи]?|сообщил[аи]?|ответил[аи]?|цитат[ауы]|ранее|прежде|первоначально|впоследствии|раньше|но|однако|после пересмотра)\b",re.I)

 CORRECTION_CONTEXT=re.compile(r"\b(?:ранее|прежде|первоначально|после пересмотра|решение\s+(?:изменено|отменено|пересмотрено)|исправление|не\s+окончательное)\b",re.I)

 GREETING=re.compile(r"^(?:(?:здравствуйте|добрый день|добрый вечер|доброе утро|приветствую|уважаемый игрок)\s*[,!—:;-]\s*)",re.I)

 RULES=(
  ("complaint_partial",r"(?:ваша\s+|данная\s+)?жалоб[ау]\s+(?:принята|одобрена|удовлетворена|удовлетворяю)\s+частично"),
  ("complaint_accepted",r"(?:ваша\s+|данная\s+)?жалоба\s+(?:принята|одобрена|удовлетворена)|по\s+(?:вашей\s+)?(?:жалобе|обращению)\s+принято\s+положительное\s+решение"),
  ("complaint_rejected",r"(?:ваша\s+|данная\s+)?жалоба\s+(?:отклонена|оставлена\s+без\s+удовлетворения)|в\s+удовлетворении\s+(?:жалобы|обращения)\s+отказано|по\s+(?:вашей\s+)?(?:жалобе|обращению)\s+принято\s+отрицательное\s+решение"),
  ("sanction_upheld",r"(?:наказание|блокировка|бан)\s+(?:был[ао]?\s+)?(?:выдан[ао]?\s+(?:верно|корректно|правомерно|по правилам)|(?:оста[её]тся|оставлен[ао]?)\s+в\s+силе)"),
  ("sanction_revoked",r"(?:наказание|блокировка(?:\s+аккаунта)?|бан)\s+(?:был[ао]?\s+)?(?:снят[ао]?|отменен[ао]?|отменён[ао]?|аннулирован[ао]?)|(?:игрок|аккаунт|персонаж)\s+разблокирован[ао]?"),
  ("sanction_changed",r"(?:срок\s+наказания|наказание|блокировка|бан)\s+(?:был[ао]?\s+)?(?:уменьшен[ао]?|сокращен[ао]?|сокращён[ао]?|изменен[ао]?|изменён[ао]?)"),
  ("procedure_returned",r"(?:ваша\s+)?жалоба\s+(?:не\s+(?:принята\s+к\s+рассмотрению|соответствует\s+форме)|оформлена\s+(?:неверно|некорректно)|возвращена\s+на\s+(?:доработку|дооформление))|(?:переоформите|оформите)\s+жалобу\s+по\s+форме"),
  ("no_violation_wording",r"(?:в\s+ходе\s+проверки\s+)?нарушений(?:\s+в\s+действиях\s+администратора)?\s+не\s+(?:обнаружено|выявлено)"),
  ("evidence_provided_wording",r"(?:администратор\s+)?доказательства\s+(?:были\s+)?(?:предоставлены|приложены|переданы)|администратор\s+(?:предоставил|приложил|передал)\s+доказательства"),
  ("evidence_missing_wording",r"доказательства\s+(?:отсутствуют|не\s+предоставлены)"),
  ("appeal_review_wording",r"апелляция\s+(?:находится\s+на\s+рассмотрении|рассматривается|принята\s+к\s+рассмотрению)"),
 )

 COMPILED=tuple((label,re.compile(r"^(?:"+rx+r")(?=$|[\s]*[,;:—-])",re.I)) for label,rx in RULES)

 SANCTION=re.compile(r"^(?:(?:мне|игроку|персонажу)\s+(?:был[ао]?\s+)?выдан[ао]?\s+(?P<noun>бан|блокировка|мут|деморган|варн)|(?:меня|игрока|персонажа|аккаунт)\s+(?P<verb>забанили|заблокировали|замутили)|(?:игрок|персонаж|аккаунт)\s+(?:был[ао]?\s+)?(?P<past>забанен[ао]?|заблокирован[ао]?|замутен[ао]?)|(?P<bare>бан|блокировка|мут|деморган|варн)\s+(?:был[ао]?\s+)?(?:выдан[ао]?|назначен[ао]?))\s+на\s+(?P<n>[1-9][0-9]{0,5})\s*(?P<u>минут[ауы]?|мин\.?|час(?:а|ов)?|день|дня|дней|сутки|суток|сут\.?)(?=$|[\s,;:—-])",re.I)

 def _segments(text):
     if not isinstance(text,str) or not 0<len(text)<=MAX_BODY:return []
     qi=_quote_intervals(text)
     if qi is None:return []
     starts=[a for a,_ in qi];spans=[];start=0
     for i,ch in enumerate(text):
         if ch not in ".!?;\r\n":continue
         if ch=="." and i and i+1<len(text) and text[i-1].isdigit() and text[i+1].isdigit():continue
         if ch=="." and re.search(r"(?i)(?<!\w)п$",text[max(0,i-2):i]) and re.match(r"\s*\d",text[i+1:]):continue
         spans.append((start,i+1));start=i+1
     spans.append((start,len(text)))
     heading=REPORTED_HEADING.search(text)
     out=[]
     for a,b in spans:
         raw=text[a:b];a+=len(raw)-len(raw.lstrip());b-=len(raw)-len(raw.rstrip())
         if b<=a or b-a>512:continue
         raw=text[a:b]
         q=bisect_left(starts,b)-1
         if q>=0 and a<qi[q][1] or raw.endswith("?") or PII.search(raw) or UNSAFE.search(raw) or heading and heading.start()<b:continue
         # Strip only punctuation at segment end, not arbitrary suffixes.
         clean=raw.rstrip(".!;\r\n ")
         g=GREETING.match(clean)
         if g:
             a+=g.end();clean=clean[g.end():]
         if clean:out.append((clean,a))
     return out

 def _kind(word):
     w=word.casefold()
     if w.startswith(("бан","забан","блокиров","заблокир")):return "ban"
     if w.startswith(("мут","замут")):return "mute"
     if w=="деморган":return "jail"
     if w=="варн":return "warn"

 def extract(text,role):
     if role not in ROLES:return {}
     out={}
     def emit(kind,value,a,b):
         k=(kind,value)
         if k not in out and len(out)<MAX_FACTS:out[k]=(a,b,hashlib.sha256(text[a:b].encode()).hexdigest())
     for part,a in _segments(text):
         # Do not match a negated decision via a positive prefix. Known
         # explicitly negative procedural/no-violation/evidence patterns only.
         neg=bool(re.search(r"\b(?:не|ни)\b",part,re.I))
         for label,rx in COMPILED:
             if neg and label not in ("procedure_returned","no_violation_wording","evidence_missing_wording"):continue
             m=rx.match(part)
             if m:emit("candidate_clause",label,a,a+m.end());break
         if not neg:
             m=SANCTION.match(part)
             if m:
                 k=_kind(m["noun"] or m["verb"] or m["past"] or m["bare"]);u=m["u"].casefold()
                 unit="minutes" if u.startswith("мин") else "hours" if u.startswith("час") else "days"
                 if k:emit("candidate_sanction_duration",f"{k}:{int(m['n'])}:{unit}",a,a+m.end())
     return out

 def compare(raw,visible,role):
     a=extract(raw,role);b=extract(visible,role);agreed=set(a)&set(b)
     labels={v for k,v in agreed if k=="candidate_clause"}
     conflicts=({"complaint_accepted","complaint_rejected"}<=labels or {"sanction_upheld","sanction_revoked"}<=labels)
     facts=[dict(kind=k,value=v,text_span=list(a[(k,v)][:2]),text_sha256=a[(k,v)][2],
                 visible_span=list(b[(k,v)][:2]),visible_sha256=b[(k,v)][2]) for k,v in sorted(agreed)]
     return dict(version=VERSION,role=role,candidates=facts,raw_only=len(set(a)-set(b)),visible_only=len(set(b)-set(a)),
                 conflict=conflicts,correction_context=bool(any(isinstance(t,str) and CORRECTION_CONTEXT.search(t) for t in (raw,visible))),authority_verified=False,publication_ready=False)
 _forum_v8_embedded._cache=(compare,VERSION)
 return _forum_v8_embedded._cache
# END GENERATED FORUM V8 SHADOW

# P65: an explicitly bounded lease, not a permanent feature flag.
# Invalid/missing/stale config fails closed. Only public complaint source IDs.
FORUM_SHADOW_V8_MAX_ROWS=128
FORUM_SHADOW_V8_MAX_SECONDS=6*3600
def forum_shadow_v8_lease(now):
 if os.environ.get('ARZPULSE_FORUM_SHADOW_V8')!='local-shadow-v8-leased-v1':return None
 raw=os.environ.get('ARZPULSE_FORUM_SHADOW_V8_LEASE','')
 if not raw or len(raw)>2048:return None
 def unique_pairs(pairs):
  out={}
  for key,value in pairs:
   if key in out:raise ValueError("duplicate lease key")
   out[key]=value
  return out
 try:lease=json.loads(raw,object_pairs_hook=unique_pairs)
 except (TypeError,ValueError,RecursionError):return None
 if not isinstance(lease,dict) or set(lease)!={'start','end','sources','max_rows'}:return None
 a,b,n,src=lease['start'],lease['end'],lease['max_rows'],lease['sources']
 if any(type(v) is not int for v in (now,a,b,n)) or not 0<a<=now<b<=4102444800 or b-a>FORUM_SHADOW_V8_MAX_SECONDS or not 1<=n<=128:return None
 if not isinstance(src,list) or not 1<=len(src)<=8 or any(not isinstance(v,str) or EXT_FORUM_CONFIG.get(v,{}).get('kind')!='complaint' for v in src) or len(set(src))!=len(src):return None
 return dict(start=a,end=b,sources=tuple(sorted(src)),max_rows=n)

def forum_shadow_v8_enabled(now=None):
 return forum_shadow_v8_lease(int(time.time()) if now is None else now) is not None

def forum_shadow_v8_policy_sha(lease):
 return hashlib.sha256(json.dumps(lease,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def forum_shadow_v8_lease_summary(now):
 lease=forum_shadow_v8_lease(now)
 if not lease:return dict(active=False,source_count=0,max_rows=0)
 return dict(active=True,source_count=len(lease['sources']),max_rows=lease['max_rows'],start=lease['start'],end=lease['end'],
  policy_sha256=forum_shadow_v8_policy_sha(lease))

def forum_shadow_v8_capacity():
 try:
  if not heavy_ok() or shutil.disk_usage(DATA).free<=8*1024**3+256*1024**2:return False
  size=data_capacity_bytes()
  return size is not None and size<=5*1024**3-256*1024**2
 except OSError:return False

def forum_shadow_v8_ingest(c,token,role,raw,visible,now):
 lease=forum_shadow_v8_lease(max(now,int(time.time())))
 if not lease or role!='reply_statement':return
 try:
  if not forum_shadow_v8_capacity():return
 except Exception:return # optional diagnostics must not block primary ingestion
 c.execute('SAVEPOINT forum_shadow_v8')
 try:
  current=c.execute("""SELECT o.source_date,e.flags,e.remote_id FROM knowledge_forum_observations o
  JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.source_revision
  WHERE o.token=? AND o.provider='forum_thread' AND o.role='reply_statement'""",(token,)).fetchone()
  if not current or not forum_listing_closed(current[1]):
   c.execute('RELEASE forum_shadow_v8');return
  scoped=c.execute("""SELECT DISTINCT r.source_id FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
  WHERE r.provider='forum_thread' AND r.remote_id=? ORDER BY r.source_id LIMIT 9""",(current[2],)).fetchall()
  if not scoped or any(r[0] not in lease['sources'] for r in scoped):
   c.execute('RELEASE forum_shadow_v8');return
  ts=editorial_source_stamp(current[0],now)
  if not ts or forum_detail_exact_band(current[0],now)=='not_exact' or not now-7*86400<=ts<=now:
   c.execute('RELEASE forum_shadow_v8');return
  compare,VERSION=_forum_v8_embedded()
  c.execute("""CREATE TABLE IF NOT EXISTS knowledge_forum_shadow_v8(
  token TEXT NOT NULL,version TEXT NOT NULL,candidate_count INTEGER NOT NULL,raw_only INTEGER NOT NULL,
  visible_only INTEGER NOT NULL,conflict INTEGER NOT NULL,correction_context INTEGER NOT NULL,
  observed INTEGER NOT NULL,PRIMARY KEY(token,version))""")
  c.execute("""CREATE TABLE IF NOT EXISTS knowledge_forum_shadow_v8_candidates(
  token TEXT NOT NULL,version TEXT NOT NULL,kind TEXT NOT NULL,value TEXT NOT NULL,
  text_start INTEGER NOT NULL,text_end INTEGER NOT NULL,text_sha256 TEXT NOT NULL,
  visible_start INTEGER NOT NULL,visible_end INTEGER NOT NULL,visible_sha256 TEXT NOT NULL,
  PRIMARY KEY(token,version,kind,value))""")
  # One immutable cohort: changing/renewing the lease must not mix results.
  # Existing pre-lease rows (if any) stay readable but cannot be adopted.
  c.execute("""CREATE TABLE IF NOT EXISTS knowledge_forum_shadow_v8_lease(
   id INTEGER PRIMARY KEY CHECK(id=1),policy_sha TEXT NOT NULL,start INTEGER NOT NULL,end INTEGER NOT NULL,
   source_count INTEGER NOT NULL,max_rows INTEGER NOT NULL)""")
  policy=forum_shadow_v8_policy_sha(lease)
  recorded=c.execute('SELECT policy_sha FROM knowledge_forum_shadow_v8_lease WHERE id=1').fetchone()
  count=c.execute('SELECT count(*) FROM knowledge_forum_shadow_v8').fetchone()[0]
  if recorded and recorded[0]!=policy or not recorded and count:
   c.execute('RELEASE forum_shadow_v8');return
  if not recorded:
   c.execute('INSERT INTO knowledge_forum_shadow_v8_lease VALUES(1,?,?,?,?,?)',(policy,lease['start'],lease['end'],len(lease['sources']),lease['max_rows']))
  if not c.execute('SELECT 1 FROM knowledge_forum_shadow_v8 WHERE token=? AND version=?',(token,VERSION)).fetchone():
   if count>=min(FORUM_SHADOW_V8_MAX_ROWS,lease['max_rows']):
    c.execute('RELEASE forum_shadow_v8');return
   result=compare(raw,visible,role)
   if forum_shadow_v8_lease(max(now,int(time.time())))!=lease:
    c.execute('RELEASE forum_shadow_v8');return
   c.execute('INSERT INTO knowledge_forum_shadow_v8 VALUES(?,?,?,?,?,?,?,?)',(token,VERSION,len(result['candidates']),result['raw_only'],result['visible_only'],int(result['conflict']),int(result['correction_context']),now))
   for f in result['candidates']:
    c.execute('INSERT INTO knowledge_forum_shadow_v8_candidates VALUES(?,?,?,?,?,?,?,?,?,?)',(token,VERSION,f['kind'],f['value'],*f['text_span'],f['text_sha256'],*f['visible_span'],f['visible_sha256']))
  c.execute('RELEASE forum_shadow_v8')
 except Exception:
  c.execute('ROLLBACK TO forum_shadow_v8');c.execute('RELEASE forum_shadow_v8')
  try:c.execute("INSERT INTO counters VALUES('forum_shadow_v8_error',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
  except sqlite3.Error:pass

def forum_shadow_v8_summary(c,now):
 if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_forum_shadow_v8'").fetchone():
  return dict(enabled=forum_shadow_v8_enabled(now),lease=forum_shadow_v8_lease_summary(now),available=False,pilot_limit=FORUM_SHADOW_V8_MAX_ROWS,publication_ready=False)
 recorded=None
 if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_forum_shadow_v8_lease'").fetchone():
  r=c.execute('SELECT policy_sha,start,end,source_count,max_rows FROM knowledge_forum_shadow_v8_lease WHERE id=1').fetchone()
  if r:recorded=dict(zip(('policy_sha256','start','end','source_count','max_rows'),r))
 has_v7=bool(c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='knowledge_forum_shadow_v7'").fetchone())
 pair='p.shadow_agreed' if has_v7 else 'NULL'
 join="LEFT JOIN knowledge_forum_shadow_v7 p ON p.token=v.token AND p.version='forum_k1_shadow_v7'" if has_v7 else ''
 sql="""SELECT o.role,o.source_date,v.candidate_count,v.raw_only,v.visible_only,v.conflict,v.correction_context,"""+pair+""",o.token
 FROM knowledge_forum_shadow_v8 v JOIN knowledge_forum_observations o ON o.token=v.token
 """+join+"""
 JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.source_revision
 WHERE v.version='forum_candidate_v8' AND o.role IN ('original_statement','reply_statement')
 AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 WHERE r.provider=e.provider AND r.remote_id=e.remote_id)
 AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
 ORDER BY o.observed DESC LIMIT 1001"""
 from collections import Counter
 rows=c.execute(sql).fetchall();totals=Counter();roles=Counter();dates=Counter()
 for role,date,n,raw,visible,conflict,correction,old,token in rows[:1000]:
  roles[role]+=1;ts=editorial_source_stamp(date,now)
  exact=forum_detail_exact_band(date,now)!='not_exact' and bool(ts)
  band='recent' if exact and now-7*86400<=ts<=now else 'historical' if exact and ts<now-7*86400 else 'unknown_or_future'
  dates[band]+=1
  totals['candidate_count']+=n;totals['with_candidates']+=bool(n)
  totals['raw_only']+=raw;totals['visible_only']+=visible;totals['conflict_observations']+=conflict;totals['correction_observations']+=correction
  # Same observation token = exact same raw/visible input identity. Compare
  # narrow coverage, not authority or accuracy. A conflicting/corrective
  # candidate is never counted as usable extra disposition wording.
  baseline=bool(c.execute("""SELECT 1 FROM knowledge_forum_facts WHERE token=? AND
   (kind='outcome_phrase_mentioned' OR (kind='administrative_statement_mentioned'
    AND value IN ('penalty_correct','penalty_error','penalty_removed','partial'))) LIMIT 1""",(token,)).fetchone())
  candidate=not conflict and not correction and bool(c.execute("""SELECT 1 FROM knowledge_forum_shadow_v8_candidates
   WHERE token=? AND version='forum_candidate_v8' AND kind='candidate_clause' AND
   value IN ('complaint_partial','complaint_accepted','complaint_rejected','sanction_upheld','sanction_revoked','sanction_changed') LIMIT 1""",(token,)).fetchone())
  totals['paired_legacy_observations']+=1
  totals['paired_disposition_both']+=bool(baseline and candidate)
  totals['paired_disposition_v8_only']+=bool(candidate and not baseline)
  totals['paired_disposition_legacy_only']+=bool(baseline and not candidate)
  totals['paired_disposition_neither']+=bool(not baseline and not candidate)
  if old is not None:
   totals['paired_observations']+=1
   totals['paired_v8_only']+=bool(n and not old)
   totals['paired_v7_only']+=bool(old and not n)
   totals['paired_both']+=bool(old and n)
 return dict(enabled=forum_shadow_v8_enabled(now),lease=forum_shadow_v8_lease_summary(now),recorded_cohort=recorded,available=True,version='forum_candidate_v8',current_observations=min(1000,len(rows)),pilot_limit=FORUM_SHADOW_V8_MAX_ROWS,retained_shadow_rows=c.execute('SELECT count(*) FROM knowledge_forum_shadow_v8').fetchone()[0],truncated=len(rows)>1000,roles=dict(roles),dates=dict(dates),totals=dict(totals),authority_verified=False,publication_ready=False)

def forum_pair_duration_conflict(a,b):
 # Distinct explicit durations for the same kind in two representations of
 # one post are a review signal only. Convert units before comparison.
 def durations(facts):
  out={}
  for kind,value in facts:
   if kind!='penalty_duration_mentioned':continue
   parts=value.split(':')
   if len(parts)!=3 or parts[2] not in ('minutes','hours','days') or not parts[1].isdigit():continue
   out.setdefault(parts[0],set()).add(int(parts[1])*{'minutes':60,'hours':3600,'days':86400}[parts[2]])
  return out
 left,right=durations(a),durations(b)
 return any(left[k]!=right[k] for k in left.keys()&right.keys())

def auction_schedule_preview_enabled(c,provider,tid,pid,rev,role):
 # New ingestion is explicitly local-only and default off. No source request.
 if os.environ.get('ARZPULSE_AUCTION_SCHEDULE_PREVIEW')!='local-db-fixture-v1' or role!='original_statement':return False
 rows=c.execute("""SELECT d.source_id FROM forum_details d
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 AND s.provider=d.provider
 JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 WHERE d.provider=? AND d.thread_id=? AND d.original_id=? AND d.revision=?
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id) LIMIT 51""",(provider,tid,pid,rev)).fetchall()
 return bool(rows and len(rows)<=50 and all(EXT_FORUM_CONFIG.get(r[0],{}).get('kind') in ('auction','start') for r in rows))

def knowledge_forum_ingest(c,provider,tid,pid,rev,role,data,now):
 if role not in ('original_statement','reply_statement','auction_result_statement') or provider not in ('forum_thread','forum_candidate','forum_result'):raise ValueError('forum observation role')
 if not all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in (tid,pid)) or type(rev) is not int or rev<=0:return
 raw=data.get('text_content');visible,_=forum_visible_body(data.get('html_content'),max_visible=64000)
 text_ok=isinstance(raw,str) and 1<=len(raw)<=64000 and bool(raw.strip())
 html_ok=isinstance(visible,str) and 1<=len(visible)<=64000 and bool(visible.strip())
 shape='both' if text_ok and html_ok else 'text_only' if text_ok else 'html_only' if html_ok else 'missing'
 hashes=[hashlib.sha256(x.encode()).hexdigest() if ok else '' for x,ok in ((raw,text_ok),(visible,html_ok))]
 date=forum_listing_stamp(data.get('create_date'),None)
 schedule_preview=auction_schedule_preview_enabled(c,provider,tid,pid,rev,role)
 # Keep distinct transitions (A -> B -> A) without duplicating a retry of
 # the current state. Scope the predecessor to this post, role and revision.
 history=c.execute("""SELECT token FROM knowledge_forum_observations
 WHERE provider=? AND thread_id=? AND post_id=? AND source_revision=? AND role=?
 ORDER BY id DESC LIMIT 2""",(provider,tid,pid,rev,role)).fetchall()
 def observation_token(previous):
  identity=[provider,tid,pid,rev,role,hashes,date,FORUM_FACT_EXTRACTOR+('+auction-schedule-fixture-v1' if schedule_preview else ''),previous]
  return hashlib.sha256(json.dumps(identity,separators=(',',':')).encode()).hexdigest()
 token=observation_token(history[1][0] if len(history)>1 else None)
 if history and token!=history[0][0]:token=observation_token(history[0][0])
 # Each observation is immutable and source-scoped. Role means source position,
 # never that a forum author had administrative authority.
 new=c.execute("""INSERT OR IGNORE INTO knowledge_forum_observations(provider,thread_id,post_id,source_revision,role,token,shape,text_hash,visible_hash,source_date,observed)
 VALUES(?,?,?,?,?,?,?,?,?,?,?)""",(provider,tid,pid,rev,role,token,shape,*hashes,date,now)).rowcount
 # Keep the existing immutable token/shape; a separate derived marker can
 # also be computed when an old observation is re-read. No raw text stored.
 a,b=({},{})
 if text_ok and html_ok:
  a,b=forum_statement_literals(raw),forum_statement_literals(visible)
  if schedule_preview:
   from cases.brief.auction_schedule import paired
   sa,sb=paired(raw,visible);a.update(sa);b.update(sb)
  if forum_pair_duration_conflict(a,b):
   added=c.execute("INSERT OR IGNORE INTO knowledge_forum_pair_conflicts VALUES(?,'duration_conflict_v1')",(token,)).rowcount
   if added:editorial_mark_post(c,provider,tid,now)
 if not new:
  if text_ok and html_ok:
   forum_shadow_v7_ingest(c,token,role,raw,visible,now)
   forum_shadow_v8_ingest(c,token,role,raw,visible,now)
  return token
 if text_ok and html_ok:
  # Same post, two representations: agreement is not independent confirmation.
  for kind,val in sorted(a.keys()&b.keys()):
   c.execute("INSERT INTO knowledge_forum_facts VALUES(?,?,?,?,?,?,?,?,?)",(token,kind,val,*a[(kind,val)],*b[(kind,val)]))
  forum_shadow_v7_ingest(c,token,role,raw,visible,now)
  forum_shadow_v8_ingest(c,token,role,raw,visible,now)
 return token

def knowledge_forum_current(c,eid):
 if not eid.startswith('forum:'):return []
 tid=eid.split(':',1)[1]
 rows=c.execute("""SELECT o.post_id,o.source_revision,o.role,o.shape,o.source_date,o.token,o.provider
 FROM knowledge_forum_observations o JOIN external_entries e ON e.provider=o.provider
 AND e.remote_id=CASE WHEN o.provider='forum_result' THEN o.post_id ELSE o.thread_id END AND e.revision=o.source_revision
 WHERE o.thread_id=?
 AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id AND s.enabled=1
  WHERE r.provider=e.provider AND r.remote_id=e.remote_id)
 AND (o.role='original_statement' AND EXISTS(SELECT 1 FROM forum_details d WHERE d.provider=o.provider AND d.thread_id=o.thread_id AND d.revision=o.source_revision AND d.original_id=o.post_id)
 OR o.role='reply_statement' AND EXISTS(SELECT 1 FROM forum_details d WHERE d.provider=o.provider AND d.thread_id=o.thread_id AND d.revision=o.source_revision AND d.post_id=o.post_id AND d.phase='done')
 OR o.role='auction_result_statement' AND EXISTS(SELECT 1 FROM auction_checks a WHERE a.thread_id=o.thread_id AND a.post_id=o.post_id AND a.revision=o.source_revision AND a.state IN ('agreement','partial')))
 AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
 ORDER BY o.observed DESC LIMIT 15""",(tid,)).fetchall()
 out=[]
 for pid,rev,role,shape,date,token,provider in rows:
  facts=[dict(kind=k,value=v,text_start=a,text_end=b,visible_start=x,visible_end=y) for k,v,a,b,x,y in c.execute("SELECT kind,value,text_start,text_end,visible_start,visible_end FROM knowledge_forum_facts WHERE token=? ORDER BY text_start",(token,))]
  out.append(dict(role=role,url=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}',revision=rev,shape=shape,source_date=date,authority_verified=False,facts=facts,independent_confirmation=False))
 return out

# Only key presence and types under documented/possible response containers.
# No author name/ID, value of role, custom title, or arbitrary keys persisted.
FORUM_ROLE_KEYS=('role','user_role','user_group','user_group_id','user_group_ids','group','groups','group_id','group_ids','is_admin','is_moderator','is_staff','staff','permissions','user_title','rank','server','server_id')
FORUM_ROLE_CONTAINERS=('author','user','member')
# Published SDK describes flat author_id/author_name, member id/title/is_staff.
# Record *presence/type only*, never locator values, roster or profiles.
FORUM_AUTHOR_LOCATOR_KEYS=('author_id','author_name','user_id','username','user_name')
FORUM_NESTED_LOCATOR_KEYS=('id','username','name','user_id','author_id')
def forum_authority_shape(data):
 def typ(v):
  return 'null' if v is None else 'bool' if type(v) is bool else 'int' if type(v) is int else 'str' if isinstance(v,str) else 'dict' if isinstance(v,dict) else 'list' if isinstance(v,list) else 'other'
 out={}
 if not isinstance(data,dict):return out
 for key in FORUM_ROLE_KEYS+FORUM_AUTHOR_LOCATOR_KEYS:
  if key in data:out['post.'+key]=typ(data[key])
 for container in FORUM_ROLE_CONTAINERS:
  if container not in data:continue
  value=data[container];out[container]=typ(value)
  if isinstance(value,dict):
   for key in FORUM_ROLE_KEYS+FORUM_NESTED_LOCATOR_KEYS:
    if key in value:out[container+'.'+key]=typ(value[key])
 return out

def forum_reply_family(data):
 # Aggregate categories of unknown cases; never preserve raw text.
 raw=data.get('text_content');visible,_=forum_visible_body(data.get('html_content'),max_visible=64000)
 t=visible if isinstance(visible,str) and visible.strip() else raw if isinstance(raw,str) else ''
 if not t.strip():return 'no_visible_text'
 if len(t)>64000:return 'oversize'
 if forum_reply_parse(t):return 'known_statement_family'
 if len(t.strip())<24:return 'very_short'
 if re.search(r'(?i)\b(?:согласен|не согласен|разбан|разблокир|наказани|администратор|вердикт|отклон|одобр|принят|отказ|жалоб|пересмотр|обжалован|провер|нарушени)[а-яё]*\b',t):return 'decision_vocabulary_unresolved'
 if re.search(r'(?i)\b(?:спасибо|благодарю|понял|понятно|хорошо|ожидайте)\b',t):return 'acknowledgement_like'
 return 'other_text'

def forum_case_reply_store(c,token,data,crosscheck,comparison,now):
 if not isinstance(token,str) or not re.fullmatch('[0-9a-f]{64}',token):return
 c.execute("""INSERT INTO forum_case_reply_observation VALUES(?,?,?,?,?,?) ON CONFLICT(token) DO UPDATE SET authority_shape=excluded.authority_shape,body_family=excluded.body_family,crosscheck=excluded.crosscheck,comparison=excluded.comparison,observed=excluded.observed""",(token,json.dumps(forum_authority_shape(data),sort_keys=True),forum_reply_family(data),crosscheck,comparison,now))

def forum_case_reply_summary(c):
 from collections import Counter
 shape=Counter();families=Counter();comparisons=Counter();seen=0
 allowed={k for k in FORUM_ROLE_CONTAINERS}|{'post.'+k for k in FORUM_ROLE_KEYS+FORUM_AUTHOR_LOCATOR_KEYS}|{a+'.'+k for a in FORUM_ROLE_CONTAINERS for k in FORUM_ROLE_KEYS+FORUM_NESTED_LOCATOR_KEYS}
 # Restrict to latest observed token per post, current enabled source revision.
 rows=c.execute("""SELECT f.authority_shape,f.body_family,f.comparison FROM forum_case_reply_observation f
 JOIN knowledge_forum_observations o ON o.token=f.token JOIN forum_details d ON d.thread_id=o.thread_id AND d.provider=o.provider AND d.revision=o.source_revision
 JOIN external_entries e ON e.remote_id=o.thread_id AND e.provider=o.provider AND e.revision=o.source_revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
 WHERE o.role='reply_statement' AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role) LIMIT 5000""").fetchall()
 for raw,family,comparison in rows:
  seen+=1;families[family]+=1;comparisons[comparison]+=1
  try:obj=json.loads(raw)
  except (TypeError,ValueError):continue
  if isinstance(obj,dict):
   for k,v in obj.items():
    if k in allowed and v in ('null','bool','int','str','dict','list','other'):shape[k+':'+v]+=1
 return dict(method='field_presence_only_v1',observed_current_replies=seen,field_shapes=dict(shape),families=dict(families),comparisons=dict(comparisons),authority_verified=0)

def forum_closed_content_band(shape,cross,comparison,facts):
 # Exact local literal signals are not proof of authority or guilt.
 if shape is None:return 'legacy_not_reobserved'
 if shape!='both' or cross!='same' or comparison in ('conflicting_labels','quoted_or_hidden','text_only_signal','html_only_signal','html_unavailable'):return 'uncertain_representation'
 pairs=set(facts)
 if comparison=='same_label' and any(k=='outcome_phrase_mentioned' for k,v in pairs):return 'explicit_disposition_statement'
 if any(k=='administrative_statement_mentioned' and v in FORUM_SUBSTANTIVE_ADMIN for k,v in pairs):return 'substantive_administrative_statement'
 if any(k in ('game_amount_mentioned','penalty_duration_mentioned','rule_reference_mentioned','game_mechanic_mentioned') for k,v in pairs):return 'literal_context_only'
 if any(k=='administrative_statement_mentioned' and v in ('review_closed','procedural_review') for k,v in pairs):return 'formal_closure_only'
 return 'no_known_statement'

def forum_best_observed_reply(c,tid,provider,rev,orig,now):
 # Same current revision, at most the already retrieved current/alternate
 # replies. When no exact disposition exists, prefer actual substance over
 # boilerplate; never create a new request or call an older post a verdict.
 rows=c.execute("""SELECT o.post_id,o.source_date,o.shape,o.token,f.crosscheck,f.comparison
 FROM knowledge_forum_observations o JOIN forum_case_reply_observation f ON f.token=o.token
 WHERE o.provider=? AND o.thread_id=? AND o.source_revision=? AND o.role='reply_statement'
 AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
 ORDER BY o.observed DESC LIMIT 7""",(provider,tid,rev)).fetchall()
 if len(rows)>6 or any(cross in ('changed','invalid') or comp=='conflicting_labels' for _,_,_,_,cross,comp in rows):return None
 choices=[]
 for pid,date,shape,token,cross,comp in rows:
  ts=editorial_basis_stamp(date,'complaint',now)
  if not isinstance(pid,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',pid) or pid==orig or not now-7*86400<=ts<=now or forum_detail_exact_band(date,now)=='not_exact':continue
  if cross!='same' or shape!='both':continue
  facts=c.execute("SELECT kind,value FROM knowledge_forum_facts WHERE token=?",(token,)).fetchall()
  band=forum_closed_content_band(shape,cross,comp,facts)
  if band=='explicit_disposition_statement':return None # exact label logic is separate
  strength={'substantive_administrative_statement':3,'literal_context_only':2,'formal_closure_only':1,'no_known_statement':0}.get(band,-1)
  if strength>=0:choices.append((strength,ts,int(pid),pid,date,cross,comp,band))
 return max(choices,key=lambda x:x[:3])[3:] if choices else None

def forum_closed_reply_content_summary(c,now):
 # Only selected replies, enabled exact current thread revision and exact date
 # in last seven days. No actor values, raw text, extra calls, or profiles.
 from collections import Counter
 bands=Counter();with_locator=0;with_role=0
 rows=c.execute("""SELECT d.thread_id,d.original_id,d.post_id,d.reply_url,d.reply_date,d.source_id,o.token,o.shape,
 f.crosscheck,f.comparison,f.authority_shape
 FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
 LEFT JOIN knowledge_forum_observations o ON o.provider=d.provider AND o.thread_id=d.thread_id AND o.post_id=d.post_id AND o.source_revision=d.revision AND o.role='reply_statement'
 AND o.id=(SELECT max(j.id) FROM knowledge_forum_observations j WHERE j.provider=d.provider AND j.thread_id=d.thread_id AND j.post_id=d.post_id AND j.source_revision=d.revision AND j.role='reply_statement')
 LEFT JOIN forum_case_reply_observation f ON f.token=o.token
 WHERE d.provider='forum_thread' AND d.phase='done' AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %')
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.provider=d.provider AND r.remote_id=d.thread_id AND r.source_id=d.source_id)
 ORDER BY d.reply_date DESC LIMIT 1001""").fetchall()
 for tid,orig,pid,url,date,sid,token,shape,cross,comparison,raw in rows[:1000]:
  if EXT_FORUM_CONFIG.get(sid,{}).get('kind')!='complaint' or not all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in (tid,orig,pid)) or orig==pid or url!=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}':continue
  if not now-7*86400<=editorial_basis_stamp(date,'complaint',now)<=now or forum_detail_exact_band(date,now)=='not_exact':continue
  facts=c.execute("SELECT kind,value FROM knowledge_forum_facts WHERE token=?",(token,)).fetchall() if token else []
  bands[forum_closed_content_band(shape,cross,comparison,facts)]+=1
  try:keys=json.loads(raw) if raw else {}
  except (TypeError,ValueError):keys={}
  if not isinstance(keys,dict):keys={}
  if any(k.split('.')[-1] in FORUM_AUTHOR_LOCATOR_KEYS+FORUM_NESTED_LOCATOR_KEYS and v in ('int','str') for k,v in keys.items()):with_locator+=1
  if any(k.split('.')[-1] in FORUM_ROLE_KEYS and v not in ('null','other') for k,v in keys.items()):with_role+=1
 return dict(method='selected_closed_reply_coverage_v1',scanned=min(len(rows),1000),truncated=len(rows)>1000,current_recent=sum(bands.values()),bands=dict(bands),
  author_locator_shape_observed=with_locator,role_shape_observed=with_role,authority_verified=0,extra_requests=0,ranked_reply_selections=c.execute("SELECT coalesce((SELECT value FROM counters WHERE name='forum_reply_ranked_selection'),0)").fetchone()[0])

def forum_reply_tensions(posts,prefix):
 # Divergence is a request for review. A later reversal, different targets
 # and a moderator correcting the prefix are all possible explanations.
 signals={}
 for post in posts:
  def mark(key):
   signals.setdefault(key,[]).append(post['source_token'])
  if post.get('duration_pair_conflict'):mark('duration_pair')
  if post['role']!='reply_statement':continue
  if post['comparison']=='conflicting_labels':mark('representations')
  if post['status_crosscheck']=='changed':mark('status')
  if post['status_crosscheck']!='same' or post['shape']!='both':continue
  for fact in post['facts']:
   value=fact['value']
   if fact['kind']=='outcome_phrase_mentioned':
    if value in ('accepted_mentioned','approved_mentioned'):mark('accept')
    if value in ('rejected_mentioned','denied_mentioned'):mark('reject')
   elif fact['kind']=='administrative_statement_mentioned':
    if value in ('penalty_correct','penalty_error','penalty_removed','partial'):mark(value)
 checks=[]
 def flag(reason,*keys):
  if all(k in signals for k in keys):
   tokens={t for k in keys for t in signals[k]}
   checks.append(dict(reason=reason,source_tokens=[p['source_token'] for p in posts if p['source_token'] in tokens]))
 flag('representation_mismatch','representations')
 flag('duration_representation_mismatch','duration_pair')
 flag('thread_status_changed','status')
 flag('opposing_replies','accept','reject')
 flag('penalty_assessment','penalty_correct','penalty_error')
 flag('possible_reversal','penalty_correct','penalty_removed')
 flag('partial_and_rejected','partial','reject')
 if prefix in ('approved','accepted'):flag('prefix_mismatch','reject')
 if prefix=='rejected':flag('prefix_mismatch','accept')
 return checks

def forum_selected_reply_change(c,provider,tid,rev,selected,posts,phase,now):
 # Compare only successive observations of the exact selected post in the
 # same current source revision. A parser-version bump alone is not an edit.
 chosen=next((x for x in posts if x.get('selected_reply')),None)
 if phase!='done' or not chosen or not selected:return None
 rows=c.execute("""SELECT o.token,o.text_hash,o.visible_hash,o.source_date,o.shape,f.crosscheck,f.comparison
 FROM knowledge_forum_observations o LEFT JOIN forum_case_reply_observation f ON f.token=o.token
 WHERE o.provider=? AND o.thread_id=? AND o.source_revision=? AND o.post_id=? AND o.role='reply_statement'
 ORDER BY o.id DESC LIMIT 2""",(provider,tid,rev,selected)).fetchall()
 if len(rows)!=2 or rows[0][0]!=chosen['source_token']:return None
 current,previous=rows
 if current[1:4]==previous[1:4]:return None
 outcomes={'accepted_mentioned','approved_mentioned','rejected_mentioned','denied_mentioned'}
 administrative={'penalty_correct','penalty_removed','penalty_error','staff_action','review_closed','partial','procedural_review','review_no_violation'}
 def values(row):
  token,_,__,date,shape,cross,comp=row
  if shape!='both' or cross!='same' or forum_detail_exact_band(date,now)=='not_exact':return []
  result=[]
  for k,v in c.execute("SELECT kind,value FROM knowledge_forum_facts WHERE token=? ORDER BY kind,value",(token,)):
   if k=='outcome_phrase_mentioned' and comp=='same_label' and v in outcomes or k=='administrative_statement_mentioned' and v in administrative:
    result.append(dict(kind=k,value=v))
  return result
 return dict(kind='source_date_changed' if current[3]!=previous[3] else 'observed_source_edit',
             url=chosen['url'],previous_token=previous[0],current_token=current[0],
             previous_date=previous[3],current_date=current[3],before=values(previous),after=values(current),
             authority_verified=False,publication_ready=False)

def forum_case_timeline(c,eid,now):
 if not isinstance(eid,str) or not re.fullmatch(r'forum:[1-9][0-9]{0,19}',eid):return None
 tid=eid.split(':',1)[1]
 d=c.execute("""SELECT d.provider,d.revision,d.status,d.original_id,d.post_id,d.phase FROM forum_details d
 JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
 WHERE d.thread_id=? AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id)""",(tid,)).fetchone()
 if not d:return None
 provider,rev,status,orig,selected,phase=d
 rows=c.execute("""SELECT o.post_id,o.role,o.source_date,o.token,o.shape,f.crosscheck,f.comparison,f.body_family,
 EXISTS(SELECT 1 FROM knowledge_forum_pair_conflicts pc WHERE pc.token=o.token AND pc.kind='duration_conflict_v1')
 FROM knowledge_forum_observations o LEFT JOIN forum_case_reply_observation f ON f.token=o.token
 WHERE o.provider=? AND o.thread_id=? AND o.source_revision=? AND o.role IN ('original_statement','reply_statement')
 AND (o.role<>'original_statement' OR o.post_id=?)
 AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
 ORDER BY (o.role='original_statement') DESC,(o.role='reply_statement' AND o.post_id=?) DESC,o.source_date DESC,o.id DESC LIMIT 51""",(provider,tid,rev,orig,selected)).fetchall()
 truncated=len(rows)>50
 timeline=[]
 for pid,role,date,token,shape,cross,comp,family,pair_conflict in rows[:50]:
  if not re.fullmatch(r'[1-9][0-9]{0,19}',pid) or role=='original_statement' and pid!=orig:continue
  # Only directly observed replies with exact, plausible chronological date.
  ts=editorial_source_stamp(date,now)
  if forum_detail_exact_band(date,now)=='not_exact' or not ts or ts>now:continue
  facts=[dict(kind=k,value=v,ref=hashlib.sha256(json.dumps([token,k,v,a,b],separators=(',',':')).encode()).hexdigest()[:24],offset=[a,b]) for k,v,a,b in c.execute("SELECT kind,value,text_start,text_end FROM knowledge_forum_facts WHERE token=? ORDER BY text_start",(token,))]
  if role=='reply_statement' and (cross!='same' or comp!='same_label'):
   # Keep independently paired literal facts, not contested verdict claims.
   facts=[f for f in facts if f['kind']!='outcome_phrase_mentioned']
  timeline.append(dict(role=role,shape=shape,source_time=ts,source_date=date,url=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}',source_token=token,observed_current_revision=True,selected_reply=role=='reply_statement' and pid==selected and phase=='done',status_crosscheck=cross or 'unknown',comparison=comp or 'unknown',body_family=family or 'unknown',facts=facts,duration_pair_conflict=bool(pair_conflict),authority_verified=False))
 timeline.sort(key=lambda x:(x['source_time'],x['role']!='original_statement',x['url']))
 if not timeline:return None
 closed=status=='Закрыта' or status.startswith('Закрыта · ')
 prefix=status.split(' · ')[1].casefold() if ' · ' in status else ''
 prefix_signal={'одобрено':'approved','отказано':'rejected','принято':'accepted','отклонено':'rejected','рассмотрено':'reviewed'}.get(prefix,'unknown')
 checks=forum_reply_tensions(timeline,prefix_signal)
 if truncated:checks.append(dict(reason='timeline_truncated',source_tokens=[]))
 change=forum_selected_reply_change(c,provider,tid,rev,selected,timeline,phase,now)
 return dict(method='forum_case_timeline_v1',thread_closed=closed,listing_prefix_signal=prefix_signal,phase=phase,source_revision=rev,posts=timeline,review_checks=checks,outcome_conflict=bool(checks),truncated=truncated,selected_reply_change=change,authority_verified=False,publication_ready=False)

FORUM_SUBSTANTIVE_ADMIN=frozenset(('penalty_correct','penalty_removed','staff_action','partial','penalty_error','review_no_violation'))
def forum_case_editorial_packet(case,now):
 # Local plan for an observed public game complaint, no model or publication.
 # Raw text, actor identity and alleged guilt never leave the source.
 if not isinstance(case,dict) or not case.get('posts') or case.get('phase')!='done':return None
 if not case.get('thread_closed'):return None
 posts=case['posts']
 if len(posts)>10 or not any(x.get('role')=='reply_statement' and x.get('selected_reply') for x in posts):return None
 context=[];reply=[];claims=[]
 for post in posts:
  if not isinstance(post.get('source_time'),int) or not now-7*86400<=post['source_time']<=now:continue
  role=post['role']
  if role=='reply_statement' and post.get('status_crosscheck')!='same':continue
  for f in post.get('facts',[]):
   if role=='original_statement' and f['kind'] not in ('game_amount_mentioned','penalty_duration_mentioned','rule_reference_mentioned'):continue
   if role=='reply_statement' and f['kind'] not in ('administrative_statement_mentioned','outcome_phrase_mentioned','penalty_duration_mentioned','rule_reference_mentioned'):continue
   if not isinstance(f.get('ref'),str) or not re.fullmatch('[0-9a-f]{24}',f['ref']):continue
   claims.append(dict(ref=f['ref'],kind=f['kind'],value=f['value'],source_url=post['url'],source_date=post['source_date'],source_token=post['source_token'],role=role,offset=f['offset']))
   (context if role=='original_statement' else reply).append(f['ref'])
 if len(claims)>40:return None
 decisions=[f for f in claims if f['role']=='reply_statement' and (f['kind']=='outcome_phrase_mentioned' or f['kind']=='administrative_statement_mentioned' and f['value'] in FORUM_SUBSTANTIVE_ADMIN)]
 if not decisions:return None # closed alone or a rule number is not a real candidate
 missing=['authority_unverified','independent_confirmation_missing']
 if not context:missing.append('original_specific_context_missing')
 if case.get('outcome_conflict'):missing.append('inconsistent_reply_statements')
 if not any(f['kind']=='outcome_phrase_mentioned' for f in decisions):missing.append('explicit_disposition_missing')
 plan=[]
 if context:plan.append(dict(section='original_claim',refs=context))
 plan.append(dict(section='observed_replies',refs=reply))
 plan.append(dict(section='unresolved',refs=[],missing=missing))
 strength=65+min(15,5*len({f['kind'] for f in claims}))
 if context:strength+=5
 if case.get('outcome_conflict'):strength-=20
 return dict(method='forum_editorial_packet_v1',source_revision=case['source_revision'],claims=claims,plan=plan,missing=missing,interest=min(90,strength),thread_closed=True,authority_verified=False,publication_ready=False)

def auction_opening_statement(c,eid,now):
 if not isinstance(eid,str) or not re.fullmatch(r'forum:[1-9][0-9]{0,19}',eid):return None
 tid=eid.split(':',1)[1]
 rows=c.execute("""SELECT DISTINCT d.provider,d.revision,d.status,d.original_id,o.source_date,o.token,d.source_id
 FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 AND s.provider=d.provider
 JOIN knowledge_forum_observations o ON o.provider=d.provider AND o.thread_id=d.thread_id AND o.source_revision=d.revision AND o.post_id=d.original_id AND o.role='original_statement'
 WHERE d.thread_id=? AND o.shape='both'
 AND o.id=(SELECT max(i.id) FROM knowledge_forum_observations i WHERE i.provider=o.provider AND i.thread_id=o.thread_id AND i.post_id=o.post_id AND i.source_revision=o.source_revision AND i.role=o.role)
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id)
 ORDER BY o.id DESC LIMIT 51""",(tid,)).fetchall()
 if not rows or len(rows)>50 or any(EXT_FORUM_CONFIG.get(r[6],{}).get('kind') not in ('auction','start') for r in rows):return None
 # Multiple source listings are allowed only if they point to the exact
 # same current observation and status. Never resurrect an older paired body.
 current={tuple(r[:6]) for r in rows}
 if len(current)!=1:return None
 provider,rev,status,pid,date,token=next(iter(current))
 if not isinstance(status,str) or not re.fullmatch('[1-9][0-9]{0,19}',pid or ''):return None
 if not now-7*86400<=editorial_basis_stamp(date,'auction',now)<=now or forum_detail_exact_band(date,now)=='not_exact':return None
 kinds=['auction_start_bid_mentioned','auction_step_mentioned']
 if os.environ.get('ARZPULSE_AUCTION_SCHEDULE_PREVIEW')=='local-db-fixture-v1':
  kinds.extend(['auction_start_time_mentioned','auction_end_time_mentioned','auction_lot_object_mentioned','auction_round_mentioned'])
 facts=[dict(kind=k,value=v) for k,v in c.execute("SELECT kind,value FROM knowledge_forum_facts WHERE token=? AND kind IN ("+','.join('?' for _ in kinds)+") ORDER BY kind,value",[token,*kinds])]
 if len(kinds)>2:
  from cases.brief.auction_schedule import coherent_terms
  facts=coherent_terms(facts)
 state='open' if status=='Открыта' or status.startswith('Открыта · ') else 'closed' if status=='Закрыта' or status.startswith('Закрыта · ') else 'unknown'
 if state=='unknown':return None
 return dict(source_url=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}',source_date=date,source_revision=rev,source_token=token,thread_state=state,terms=facts,authority_verified=False,publication_ready=False)
def auction_editorial_packet(c,eid,now):
 if not isinstance(eid,str) or not re.fullmatch(r'forum:[1-9][0-9]{0,19}',eid):return None
 tid=eid.split(':',1)[1]
 rows=c.execute("""SELECT a.post_id,a.revision,a.state,a.winner,a.amount,a.currency,a.closed,a.post_date,v.representation,v.source_token
 FROM auction_checks a JOIN external_entries e ON e.provider='forum_result' AND e.remote_id=a.post_id AND e.revision=a.revision
 JOIN external_sources s ON s.id=a.source_id AND s.enabled=1
 JOIN auction_result_evidence v ON v.post_id=a.post_id AND v.revision=a.revision AND v.thread_id=a.thread_id
 WHERE a.thread_id=? AND a.state IN ('agreement','partial','conflict','body_missing')
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.provider='forum_result' AND r.remote_id=a.post_id AND r.source_id=a.source_id)
 AND e.url='https://forum.arizona-rp.com/threads/'||a.thread_id||'/post-'||a.post_id
 ORDER BY a.post_date DESC LIMIT 12""",(tid,)).fetchall()
 evidence=[];cases=set();conflict=False
 for pid,rev,state,winner,amount,currency,closed,date,rep,token in rows:
  if not forum_auction_identity_valid(pid,f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}') or not now-7*86400<=editorial_basis_stamp(date,'auction',now)<=now:continue
  url=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}'
  if state=='conflict':conflict=True
  complete=state in ('agreement','partial') and rep=='both_agree' and closed==1 and re.fullmatch(AUCTION_GAME_ALIAS_RE,winner or '') and re.fullmatch(r'[1-9][0-9]{0,18}',amount or '') and currency in ('SA$','VC$','AZ','$')
  if complete:cases.add((winner.casefold(),amount,currency))
  evidence.append(dict(source_url=url,source_date=date,source_revision=rev,source_token=token,state=state,representation=rep,thread_closed=closed==1,
   game_alias=winner if complete else None,amount=amount if complete else None,currency=currency if complete and currency!='$' else None,currency_symbol_unspecified=bool(complete and currency=='$'),complete_fields=bool(complete),authority_verified=False))
 opening=auction_opening_statement(c,eid,now)
 if not evidence and not opening:return None
 conflict=conflict or len(cases)>1
 missing=['authority_unverified','same_post_not_independent']
 if conflict:missing.append('conflicting_outcomes')
 if not cases:missing.append('explicit_result_incomplete')
 if not opening:missing.append('opening_statement_missing')
 if opening and not opening['terms']:missing.append('opening_terms_missing')
 if any(r['currency_symbol_unspecified'] for r in evidence):missing.append('currency_type_unspecified')
 return dict(method='auction_editorial_packet_v1',opening=opening,evidence=evidence,missing=missing,conflict=conflict,complete_fields=bool(cases) and not conflict,publication_ready=False)
def knowledge_forum_summary(c):
 return dict(observations=dict(c.execute("SELECT role,count(*) FROM knowledge_forum_observations GROUP BY role")),
  shapes=dict(c.execute("SELECT shape,count(*) FROM knowledge_forum_observations GROUP BY shape")),
  claims=dict(c.execute("SELECT kind,count(*) FROM knowledge_forum_facts GROUP BY kind")))

def forum_primary_observation(data,now):
 # Known optional fields from the public Thread schema; missing/invalid is
 # observed rather than invented. Never store body, author, or arbitrary text.
 text=data.get('text_content');raw_html=data.get('html_content')
 visible,excluded=forum_visible_body(raw_html)
 text_ok=isinstance(text,str) and 0<len(text)<=8000 and bool(text.strip())
 html_ok=isinstance(visible,str) and bool(visible.strip())
 shape='both' if text_ok and html_ok else 'text_only' if text_ok else 'html_only' if html_ok else 'missing_or_invalid'
 # HTML may exclude quotes/signatures and text can flatten them. Only coarse
 # intersection of both representations, not an allegation or a proven fact.
 topics=sorted(editorial_topic_tags(text)&editorial_topic_tags(visible)) if text_ok and html_ok else []
 date=forum_listing_stamp(data.get('create_date'),None)
 if forum_detail_exact_band(date,now)=='not_exact':date=''
 count=data.get('post_count')
 count=count if type(count) is int and 0<=count<=10000000 else None
 last=data.get('last_post_id')
 last=str(last) if type(last) in (str,int) and re.fullmatch(r'[1-9][0-9]{0,19}',str(last)) else None
 return date,shape,json.dumps(topics,ensure_ascii=False),count,last

def forum_primary_current(c,eid,records,now):
 if not eid.startswith('forum:'):return None
 tid=eid.split(':')[1]
 row=c.execute("""SELECT o.provider,o.revision,o.original_id,o.source_date,o.body_shape,o.topics,o.checked
 FROM forum_primary_observation o JOIN forum_details d ON d.thread_id=o.thread_id AND d.provider=o.provider AND d.revision=o.revision AND d.original_id=o.original_id
 JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 AND s.provider=d.provider
 WHERE o.thread_id=? AND d.phase IN ('posts','post','done') AND EXISTS(SELECT 1 FROM external_refs x WHERE x.source_id=d.source_id AND x.provider=d.provider AND x.remote_id=d.thread_id)""",(tid,)).fetchone()
 if not row:return None
 provider,rev,orig,date,shape,raw,checked=row
 if not re.fullmatch(r'[1-9][0-9]{0,19}',orig) or not any(r['provider']==provider and r['revision']==rev and r['url']==f'https://forum.arizona-rp.com/threads/{tid}/' for r in records):return None
 if shape not in ('both','text_only','html_only','missing_or_invalid'):return None
 try:topics=json.loads(raw)
 except (TypeError,ValueError):return None
 if not isinstance(topics,list) or len(topics)>len(EDITORIAL_GAME_TERMS) or any(not isinstance(t,str) or t not in EDITORIAL_GAME_TERMS for t in topics):return None
 if shape!='both':topics=[]
 return dict(source_url=f'https://forum.arizona-rp.com/threads/{tid}/post-{orig}',source_revision=rev,source_date=date if forum_detail_exact_band(date,now)!='not_exact' else None,body_shape=shape,topics=topics,observed_at=checked,meaning='original_statement_context_only',independent_confirmation=False,publication_ready=False)

def forum_primary_quality(c):
 rows=c.execute("""SELECT o.body_shape,o.last_page_check,count(*) FROM forum_primary_observation o
 JOIN forum_details d ON d.thread_id=o.thread_id AND d.provider=o.provider AND d.revision=o.revision AND d.original_id=o.original_id
 JOIN external_entries e ON e.provider=o.provider AND e.remote_id=o.thread_id AND e.revision=o.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 AND s.provider=d.provider
 WHERE d.phase IN ('posts','post','done') AND EXISTS(SELECT 1 FROM external_refs x WHERE x.source_id=d.source_id AND x.provider=d.provider AND x.remote_id=d.thread_id)
 GROUP BY o.body_shape,o.last_page_check""").fetchall()
 bodies={};hints={}
 for body,hint,n in rows:
  bodies[body]=bodies.get(body,0)+n;hints[hint]=hints.get(hint,0)+n
 return dict(observed=sum(bodies.values()),body_shapes=bodies,last_page_crosscheck=hints,automatic_extra_requests=0,fast_path_enabled=False)

def forum_detail_date_band(source_date,now):
 ts=editorial_source_stamp(source_date,now)
 if not ts or ts>now:return 'unknown'
 age=now-ts
 return 'day' if age<=86400 else 'three_days' if age<=3*86400 else 'week' if age<=7*86400 else 'older'
def forum_detail_exact_band(source_date,now):
 # Clock-level freshness requires an explicit timezone. A date-only or
 # zone-unknown record may have day-level context but never hour precision.
 if not isinstance(source_date,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})',source_date):return 'not_exact'
 ts=editorial_source_stamp(source_date,now)
 if not ts or ts>now:return 'not_exact'
 age=now-ts
 return 'two_hours' if age<=7200 else 'six_hours' if age<=21600 else 'day' if age<=86400 else 'older'
def forum_detail_priority(source_date,source_id,due,now):
 # Only the first phase is ranked. Age of a due job (not article age) eventually
 # outranks any new job; unknown dates never acquire freshness from collection time.
 band=forum_detail_date_band(source_date,now)
 fresh={'day':24,'three_days':16,'week':8,'older':0,'unknown':0}[band]
 fresh+= {'two_hours':8,'six_hours':4}.get(forum_detail_exact_band(source_date,now),0)
 category=EXT_FORUM_CONFIG.get(source_id,{}).get('kind')
 auction=4 if fresh and category in ('auction','start') else 0
 waiting=max(0,now-due)//900 if type(due) is int else 0
 # Hard FIFO band at seven hours: freshness cannot starve an older due job.
 if waiting>=28:return 1000+min(48,waiting)
 return fresh+auction+waiting
# Fair scheduling applies to *starts* of topic checks, not all API calls.
# A typical thread needs thread + posts + post. Giving starts 60% of total
# requests could starve the 2 continuation steps; finish started checks first.
FORUM_DETAIL_WHEEL=('fresh','recheck','fresh','oldest','fresh','recheck','fresh','fresh','oldest','recheck',
 'fresh','fresh','recheck','fresh','fresh','oldest','fresh','recheck','fresh','fresh')
FORUM_DETAIL_LANES=('fresh','recheck','oldest')
def forum_detail_select_policy(c,now):
 rows=c.execute("""SELECT d.thread_id,d.source_id,d.provider,d.revision,d.phase,d.pages,d.original_id,d.post_id,d.failures,d.status,
  d.due,e.published_label,coalesce(v.pending_since,0),e.flags
  FROM forum_details d JOIN external_sources s ON s.id=d.source_id
  JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
  LEFT JOIN forum_listing_versions v ON v.provider=d.provider AND v.thread_id=d.thread_id AND v.source_token=d.revision
  WHERE s.enabled=1 AND d.phase IN ('thread','posts','post') AND d.due<=?""",(now,)).fetchall()
 if not rows:return None,'none','none'
 active=[r for r in rows if r[4]!='thread']
 if active:
  best=min(active,key=lambda r:(0 if r[4]=='post' else 1,r[10],r[0]))
  return best[:10],'continuation','continuation'
 seq=c.execute("SELECT value FROM counters WHERE name='forum_fair_start_seq'").fetchone()
 planned=FORUM_DETAIL_WHEEL[(seq[0] if seq else 0)%len(FORUM_DETAIL_WHEEL)]
 fresh=[r for r in rows if forum_detail_date_band(r[11],now) in ('day','three_days')]
 recheck=[r for r in rows if r[12]>0]
 # Oldest reserves actual FIFO service even when new traffic is continuous.
 # It selects any oldest waiting task, not unknown dates as fresh content.
 choices={'fresh':min(fresh,key=lambda r:(not forum_listing_closed(r[13]),-forum_detail_priority(r[11],r[1],now,now),-editorial_source_stamp(r[11],now),r[10],r[0])) if fresh else None,
  'recheck':min(recheck,key=lambda r:(not forum_listing_closed(r[13]),r[12],r[10],r[0])) if recheck else None,
  'oldest':min(rows,key=lambda r:(r[10],r[0]))}
 for lane in dict.fromkeys((planned,'fresh','recheck','oldest')):
  if choices[lane] is not None:return choices[lane][:10],planned,lane
 raise AssertionError('due queue without choice')

def forum_detail_select(c,now):
 return forum_detail_select_policy(c,now)[0]

def forum_detail_dispatch_record(c,planned,lane):
 # Call only after the existing API reservation accepted the attempt.
 if lane=='continuation':
  keys=('forum_fair_dispatched_continuation',)
 elif planned in FORUM_DETAIL_LANES and lane in FORUM_DETAIL_LANES:
  keys=('forum_fair_start_seq','forum_fair_dispatched_'+lane,'forum_fair_planned_'+planned)
  if lane!=planned:keys+=('forum_fair_fallback',)
 else:raise ValueError('invalid forum detail lane')
 for name in keys:c.execute('INSERT INTO counters VALUES(?,1) ON CONFLICT(name) DO UPDATE SET value=value+1',(name,))

def forum_detail_fair_summary(c,now):
 allowed={'forum_fair_start_seq','forum_fair_fallback','forum_fair_dispatched_continuation'}|{'forum_fair_'+t+'_'+lane for t in ('dispatched','planned') for lane in FORUM_DETAIL_LANES}
 counts={k:v for k,v in c.execute("SELECT name,value FROM counters WHERE name LIKE 'forum_fair_%'") if k in allowed}
 _,planned,lane=forum_detail_select_policy(c,now)
 return dict(method='weighted_topic_starts_closed_priority_v2',planned_next=planned,actual_next=lane,started=counts.get('forum_fair_start_seq',0),
  reserved_continuations=counts.get('forum_fair_dispatched_continuation',0),fallbacks=counts.get('forum_fair_fallback',0),
  planned={x:counts.get('forum_fair_planned_'+x,0) for x in FORUM_DETAIL_LANES},dispatched={x:counts.get('forum_fair_dispatched_'+x,0) for x in FORUM_DETAIL_LANES})

def forum_detail_triage(c,now):
 # Bounded by existing queue cap. Aggregates only, never raw bodies or thread IDs.
 bands={k:0 for k in ('day','three_days','week','older','unknown')}
 exact={k:0 for k in ('two_hours','six_hours','day','older','not_exact')}
 classes={'auction':0,'complaint':0,'other':0};aged=0
 rows=c.execute("""SELECT e.published_label,d.source_id,d.due FROM forum_details d JOIN external_sources s ON s.id=d.source_id
   JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
   WHERE s.enabled=1 AND d.phase='thread' AND d.due<=? ORDER BY d.due LIMIT 513""",(now,)).fetchall()
 for date,sid,due in rows[:512]:
  bands[forum_detail_date_band(date,now)]+=1
  exact[forum_detail_exact_band(date,now)]+=1
  category=EXT_FORUM_CONFIG.get(sid,{}).get('kind')
  classes['auction' if category in ('auction','start') else 'complaint' if category=='complaint' else 'other']+=1
  aged+=int(now-due>=7*3600)
 return dict(due_thread_count=sum(bands.values()),source_date_bands=bands,exact_date_bands=exact,category_counts=classes,waiting_7h_or_more=aged,truncated=len(rows)>512,method='freshness_age_v2')
def forum_recent_detail_candidates(c,now,limit=1):
 # No historical or ambiguous clock guessing. Use exactly dated recent public
 # complaint/auction topics already discovered from an enabled configured source.
 c.create_function('forum_listing_closed',1,lambda v:int(forum_listing_closed(v)),deterministic=True)
 c.create_function('forum_exact_stamp',1,lambda v:editorial_source_stamp(v,now) if forum_detail_exact_band(v,now)!='not_exact' else 0,deterministic=True)
 c.create_function('detail_source_valid',2,lambda sid,p:int(sid in EXT_FORUM_CONFIG and EXT_FORUM_CONFIG[sid]['kind'] in ('complaint','auction','start') and EXTERNAL_SPECS[sid][0]==p),deterministic=True)
 c.create_function('detail_identity_valid',2,lambda tid,url:int(isinstance(tid,str) and bool(re.fullmatch(r'[1-9][0-9]{0,19}',tid)) and url=='https://forum.arizona-rp.com/threads/'+tid+'/'),deterministic=True)
 base='''SELECT e.provider,e.remote_id,e.title,e.revision,min(s.id) AS source,forum_exact_stamp(e.published_label) AS stamp
 FROM external_entries e JOIN external_refs r ON r.provider=e.provider AND r.remote_id=e.remote_id
 JOIN external_sources s ON s.id=r.source_id AND s.enabled=1 AND detail_source_valid(s.id,e.provider)
 LEFT JOIN forum_details d ON d.thread_id=e.remote_id
 WHERE e.provider IN ('forum_thread','forum_candidate') AND detail_identity_valid(e.remote_id,e.url)
 AND (d.thread_id IS NULL OR (d.provider=e.provider AND d.revision<>e.revision AND d.phase NOT IN ('thread','posts','post')))
 AND forum_exact_stamp(e.published_label) BETWEEN ? AND ?
 GROUP BY e.provider,e.remote_id'''
 if limit is None:return c.execute('SELECT count(DISTINCT remote_id) FROM ('+base+')',(now-48*3600,now)).fetchone()[0]
 return c.execute(base+' ORDER BY forum_listing_closed(e.flags) DESC,stamp DESC,e.remote_id,e.provider LIMIT ?',(now-48*3600,now,max(1,min(32,int(limit))))).fetchall()
def external_forum_detail_backfill(c,now):
 if c.execute("SELECT count(*) FROM forum_details WHERE phase IN ('thread','posts','post')").fetchone()[0]>=512:return False
 rows=c.execute("""SELECT v.provider,v.thread_id,e.title,e.revision,d.source_id,0
 FROM forum_listing_versions v JOIN external_entries e ON e.provider=v.provider AND e.remote_id=v.thread_id AND e.revision=v.source_token
 JOIN forum_details d ON d.thread_id=v.thread_id AND d.provider=v.provider
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1 AND s.provider=v.provider
 WHERE v.pending_since>0 AND d.revision<>v.source_token AND d.phase NOT IN ('thread','posts','post')
 ORDER BY v.pending_since,v.thread_id LIMIT 1""").fetchall()
 if not rows:rows=forum_recent_detail_candidates(c,now,1)
 if not rows:return False
 provider,tid,title,rev,sid,_=rows[0]
 c.execute('''INSERT INTO forum_details(thread_id,source_id,provider,revision,title,phase,due,updated)
 VALUES(?,?,?,?,?,'thread',?,?) ON CONFLICT(thread_id) DO UPDATE SET source_id=excluded.source_id,provider=excluded.provider,revision=excluded.revision,title=excluded.title,
 phase='thread',due=excluded.due,updated=excluded.updated,failures=0,pages=0,original_id='',post_id='',status='',reply_date='',reply_url='',reply_label='' ''',(tid,sid,provider,rev,title,now,now))
 return True

def forum_detail_quality(c,now):
 # Count only current finished revisions of enabled sources. Classification is
 # a text signal, not an administrative ruling. Legacy page shapes are unknown.
 rows=c.execute("""SELECT d.thread_id,d.provider,d.original_id,d.post_id,d.status,d.reply_url,d.reply_date,d.reply_label,
  coalesce(o.page_order,'unknown'),o.page_size,coalesce(o.other_candidates,0),coalesce(o.status_crosscheck,'unknown'),coalesce(o.body_comparison,'unknown')
  FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
  JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
  LEFT JOIN forum_detail_observation o ON o.thread_id=d.thread_id AND o.provider=d.provider AND o.revision=d.revision
  WHERE d.phase='done'""").fetchall()
 states={};dates={};checks={};orders={};representations={};closed=0;closed_unrecognized=0;closed_missing=0;eligible=0;observed=0
 def inc(target,k):target[k]=target.get(k,0)+1
 for tid,provider,orig,pid,status,url,date,label,order,size,others,cross,comparison in rows:
  valid=bool(all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in (tid,pid,orig)) and pid!=orig and url==f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}')
  is_closed=isinstance(status,str) and (status=='Закрыта' or status.startswith('Закрыта · '))
  if valid:
   observed+=1
   state=('recognized' if label in FORUM_REPLY_LABELS else
    'body_unavailable' if label in ('Тело ответа недоступно','Тело ответа недоступно или слишком короткое') else 'unrecognized')
   inc(dates,'exact' if forum_detail_exact_band(date,now)!='not_exact' else 'missing_or_invalid')
   inc(representations,comparison if comparison in ('same_label','conflicting_labels','quoted_or_hidden','html_only_signal','text_only_signal','no_recognized_signal','html_unavailable','unknown') else 'unknown')
  elif url:state='invalid_reference'
  elif label=='Ответов пока нет':state='no_reply_observed' if size==1 and order=='single_original' else 'no_reply_legacy'
  else:state='unknown'
  inc(states,state);inc(checks,cross if cross in ('same','changed','missing','invalid','unknown') else 'unknown')
  inc(orders,order if order in ('single_original','ascending_unique','single_other','unordered_unique','ambiguous_original','unknown') else 'unknown')
  if is_closed:
   closed+=1
   if state!='recognized':closed_missing+=1
   if valid and state in ('body_unavailable','unrecognized'):
    closed_unrecognized+=1
    if order=='ascending_unique' and type(others) is int and others>0 and cross not in ('changed','invalid'):eligible+=1
 return dict(total=len(rows),observed_reply=observed,classification=states,reply_date=dates,closed=closed,closed_missing_recognition=closed_missing,
  closed_observed_unrecognized=closed_unrecognized,last_page_shape=orders,status_crosscheck=checks,body_comparison=representations,
  candidate_pages_for_review=eligible,automatic_extra_requests=0,method='current_enabled_revision_v1')

def forum_page_observation(data,orig,pages):
 # API documents IDs on a page, not chronological ordering. Record shape only.
 # Never guess an ID; "no reply" is observed only on page 1 with sole original.
 if not isinstance(orig,str) or not re.fullmatch(r'[1-9][0-9]{0,19}',orig) or type(pages) is not int or not 1<=pages<=100000 or not isinstance(data,list) or not data or len(data)>100 or not all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in data) or len(set(data))!=len(data):
  raise ValueError('posts_shape')
 post=data[-1]
 if post==orig:
  if pages==1 and len(data)==1:return dict(phase='done',reply_label='Ответов пока нет'),(1,'single_original',0)
  return dict(phase='done',reply_label='Список ответов неоднозначен · читать оригинал'),(len(data),'ambiguous_original',0)
 order='single_other' if len(data)==1 else 'ascending_unique' if all(int(a)<int(b) for a,b in zip(data,data[1:])) else 'unordered_unique'
 others=sum(x not in (orig,post) for x in data)
 return dict(phase='post',post_id=post),(len(data),order,others)

def forum_reply_status_crosscheck(thread_status,value,present):
 if not present:return 'missing',None
 if type(value) is not bool:return 'invalid','Статус ответа не подтверждён · открыть оригинал'
 if thread_status=='Закрыта' or thread_status.startswith('Закрыта · '):old=True
 elif thread_status=='Открыта' or thread_status.startswith('Открыта · '):old=False
 else:old=None
 return ('same',None) if old is not None and value==old else ('changed','Статус изменился · открыть оригинал')

def forum_manual_complaint_counts(c):
 # Worklist counts are bounded to actual current closed complaint replies.
 # The manual table never affects automated event verification.
 c.create_function('forum_complaint_source',1,lambda sid:int(EXT_FORUM_CONFIG.get(sid,{}).get('kind')=='complaint'),deterministic=True)
 c.create_function('forum_positive_id',1,lambda v:int(isinstance(v,str) and bool(re.fullmatch('[1-9][0-9]{0,19}',v))),deterministic=True)
 rows=c.execute("""SELECT count(*),coalesce(sum(o.post_id IS NOT NULL),0),coalesce(sum(o.post_id IS NULL AND d.reply_label NOT IN ("""+','.join('?' for _ in FORUM_REPLY_LABELS)+""")),0)
  FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
  JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
  JOIN editorial_events ev ON ev.event_id='forum:'||d.thread_id AND ev.kind='complaint' AND ev.verification<>'unavailable'
  LEFT JOIN editorial_manual_complaint o ON o.event_id=ev.event_id AND o.post_id=d.post_id AND o.event_revision=ev.revision
  WHERE d.provider='forum_thread' AND d.phase='done' AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %')
   AND forum_complaint_source(d.source_id)=1 AND forum_positive_id(d.original_id)=1 AND forum_positive_id(d.post_id)=1 AND d.original_id<>d.post_id
   AND d.reply_url='https://forum.arizona-rp.com/threads/'||d.thread_id||'/post-'||d.post_id
   AND EXISTS(SELECT 1 FROM external_refs x WHERE x.source_id=d.source_id AND x.provider=d.provider AND x.remote_id=d.thread_id)
   AND NOT EXISTS(SELECT 1 FROM editorial_dirty z WHERE z.event_id=ev.event_id)
   AND EXISTS(SELECT 1 FROM json_each(CASE WHEN json_valid(ev.evidence) THEN ev.evidence ELSE '[]' END) j
      WHERE j.key<50 AND json_extract(j.value,'$.provider')=d.provider AND json_extract(j.value,'$.id')=d.thread_id AND json_extract(j.value,'$.revision')=d.revision AND json_extract(j.value,'$.reply_url')=d.reply_url)""",tuple(sorted(FORUM_REPLY_LABELS))).fetchone()
 return dict(current_closed_with_reply=rows[0],current_manual_observations=rows[1],worklist_unrecognized_no_observation=rows[2],publication_ready=False)

def forum_queue_dashboard(c=None,now=None):
 now=int(time.time()) if now is None else now
 if c is None:
  with db() as conn:return forum_queue_dashboard(conn,now)
 # All counts are local snapshots. Current revision only: no raw post body,
 # actor, or outcome assertion. Separate direct-result queue from topic details.
 rows=c.execute("""SELECT CASE WHEN e.remote_id IS NULL OR d.phase='stale' THEN 'stale'
   WHEN d.phase IN ('thread','posts','post') AND coalesce(s.enabled,0)=0 THEN 'paused'
   WHEN d.phase IN ('thread','posts','post') AND d.due>? THEN 'deferred'
   WHEN d.phase IN ('thread','posts','post') THEN d.phase
   WHEN d.phase='done' AND d.reply_url<>'' THEN 'done_reply'
   WHEN d.phase='done' AND d.reply_label='Ответов пока нет' THEN 'done_no_reply'
   WHEN d.phase='done' THEN 'done_unknown'
   WHEN d.phase='manual' THEN 'manual' ELSE 'other' END AS band,count(*)
  FROM forum_details d LEFT JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
  LEFT JOIN external_sources s ON s.id=d.source_id GROUP BY band""",(now,)).fetchall()
 states=dict(rows)
 auction=dict(c.execute("""SELECT CASE WHEN e.remote_id IS NULL OR a.state='stale' THEN 'stale'
   WHEN a.state='queued' AND coalesce(s.enabled,0)=0 THEN 'paused'
   WHEN a.state='queued' AND a.due>? THEN 'deferred'
   ELSE a.state END AS band,count(*) FROM auction_checks a
  LEFT JOIN external_entries e ON e.provider='forum_result' AND e.remote_id=a.post_id AND e.revision=a.revision
  LEFT JOIN external_sources s ON s.id=a.source_id GROUP BY band""",(now,)).fetchall())
 missing_auction=c.execute("""SELECT count(*) FROM external_entries e LEFT JOIN auction_checks a
  ON a.post_id=e.remote_id AND a.revision=e.revision WHERE e.provider='forum_result' AND a.post_id IS NULL""").fetchone()[0]
 forum_auction_sql_guards(c)
 eligible_auction=c.execute("""SELECT count(*) FROM external_entries e LEFT JOIN auction_checks a
  ON a.post_id=e.remote_id AND a.revision=e.revision WHERE e.provider='forum_result' AND a.post_id IS NULL AND auction_identity_valid(e.remote_id,e.url)
  AND EXISTS(SELECT 1 FROM external_refs r JOIN external_sources s ON s.id=r.source_id WHERE r.provider=e.provider AND r.remote_id=e.remote_id AND s.provider='forum_result' AND s.enabled=1 AND auction_source_valid(s.id))""").fetchone()[0]
 completed_hour=c.execute("""SELECT count(*),coalesce(sum(CASE WHEN d.reply_url<>'' THEN 1 ELSE 0 END),0)
  FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
  WHERE d.phase='done' AND d.updated BETWEEN ? AND ?""",(now-3600,now)).fetchone()
 return dict(primary_context=forum_primary_quality(c),original_recovery=forum_original_metrics(c),manual_complaint_review=forum_manual_complaint_counts(c),reply_quality=forum_detail_quality(c,now),recent_detail_backfill_eligible=forum_recent_detail_candidates(c,now,None),states=states,auction_states=auction,auction_without_check=missing_auction,auction_backfill_eligible=eligible_auction,completed_hour=completed_hour[0],replies_hour=completed_hour[1],triage=forum_detail_triage(c,now),timing=external_timing_summary(c,now),ready=sum(states.get(k,0) for k in ('thread','posts','post')),in_progress=states.get('posts',0)+states.get('post',0),updated=now)

def forum_requeue_closed_unrecognized(c,now):
 # One revision-specific second look, only within existing recheck budget.
 # Newly checked revisions already use the upgraded parser and are excluded.
 labels=tuple(sorted(FORUM_REPLY_LABELS))
 rows=c.execute("""SELECT d.thread_id,d.provider,d.revision,d.source_id,d.reply_date,d.reply_url,d.original_id,d.post_id
 FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
 WHERE d.provider='forum_thread' AND d.phase='done' AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %')
 AND d.reply_label NOT IN ("""+','.join('?' for _ in labels)+""")
 AND NOT EXISTS(SELECT 1 FROM forum_reply_review_attempt a WHERE a.thread_id=d.thread_id AND a.provider=d.provider AND a.revision=d.revision)
 AND NOT EXISTS(SELECT 1 FROM editorial_manual_complaint o WHERE o.event_id='forum:'||d.thread_id)
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id)
 ORDER BY d.reply_date DESC LIMIT 100""",labels).fetchall()
 for tid,provider,rev,sid,date,url,orig,pid in rows:
  if EXT_FORUM_CONFIG.get(sid,{}).get('kind')!='complaint' or not now-7*86400<=editorial_basis_stamp(date,'complaint',now)<=now:continue
  if not all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in (tid,orig,pid)) or orig==pid or url!=f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}':continue
  # Direct re-read of the previously observed exact post. Preserve known
  # context and page provenance; no artificial new thread/page requests.
  # Selection is read-only, so a cooldown cannot discard current evidence.
  return c.execute("SELECT thread_id,source_id,provider,revision,phase,pages,original_id,post_id,failures,status FROM forum_details WHERE thread_id=? AND provider=? AND revision=? AND phase='done'",(tid,provider,rev)).fetchone()
 return None

def forum_missing_original(c,now,only_tid=None):
 # A cached disposition is not evidence of the initial statement. Reuse one
 # recheck slot for the exact original post, never search by name or title.
 sources=tuple(sid for sid,cfg in EXT_FORUM_CONFIG.items() if cfg.get('kind')=='complaint')
 if not sources:return None
 specific=' AND d.thread_id=?' if only_tid else ''
 # Bound the indexed scan, then verify exact timestamps including offsets.
 earliest=datetime.datetime.fromtimestamp(now-8*86400,datetime.timezone.utc).date().isoformat()
 rows=c.execute("""SELECT d.thread_id,d.source_id,d.provider,d.revision,'original',d.pages,
 d.original_id,d.post_id,d.failures,d.status,d.reply_date
 FROM forum_details d JOIN external_entries e ON e.provider=d.provider AND e.remote_id=d.thread_id AND e.revision=d.revision
 JOIN external_sources s ON s.id=d.source_id AND s.enabled=1
 WHERE d.phase='done' AND d.provider='forum_thread' AND (d.status='Закрыта' OR d.status LIKE 'Закрыта · %')
 AND d.reply_date>=? AND d.source_id IN ("""+','.join('?' for _ in sources)+""")"""+specific+"""
 AND d.original_id<>d.post_id AND d.reply_url='https://forum.arizona-rp.com/threads/'||d.thread_id||'/post-'||d.post_id
 AND EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=d.source_id AND r.provider=d.provider AND r.remote_id=d.thread_id)
 AND NOT EXISTS(SELECT 1 FROM forum_original_review_attempt a WHERE a.thread_id=d.thread_id AND a.provider=d.provider AND a.revision=d.revision)
 AND NOT EXISTS(SELECT 1 FROM editorial_manual_complaint o WHERE o.event_id='forum:'||d.thread_id)
 AND NOT EXISTS(SELECT 1 FROM forum_listing_versions v WHERE v.thread_id=d.thread_id AND v.pending_since>0)
 AND NOT EXISTS(SELECT 1 FROM knowledge_forum_observations o WHERE o.thread_id=d.thread_id AND o.provider=d.provider
 AND o.source_revision=d.revision AND o.role='original_statement' AND o.post_id=d.original_id)
 ORDER BY d.reply_date DESC,d.thread_id LIMIT 100""",(earliest,)+sources+((only_tid,) if only_tid else ())).fetchall()
 for row in rows:
  if not all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]{0,19}',x) for x in (row[0],row[6],row[7])):continue
  if forum_detail_exact_band(row[10],now)!='not_exact' and now-7*86400<=editorial_source_stamp(row[10],now)<=now:return row

def forum_cached_review(c,now):
 return forum_requeue_closed_unrecognized(c,now) or forum_missing_original(c,now)

def forum_original_count(c,outcome):
 c.execute('INSERT INTO counters VALUES(?,1) ON CONFLICT(name) DO UPDATE SET value=value+1',('forum_original_'+outcome,))

def forum_original_metrics(c):
 totals=dict(c.execute("SELECT name,value FROM counters WHERE name GLOB 'forum_original_*'"))
 return {key:totals.get('forum_original_'+key,0) for key in ('dispatched','rate_limited','auth','failed','stale','both','partial')}

def forum_restore_original(row,data,now):
 tid,sid,provider,rev,_,_,orig,pid,_,status,reply_date=row
 stamp=editorial_source_stamp(forum_listing_stamp(data.get('create_date'),None),now)
 if forum_detail_exact_band(reply_date,now)=='not_exact' or not now-604800<=stamp<=editorial_source_stamp(reply_date,now):raise ValueError('post_date')
 if data['thread'].get('is_closed') is not True:raise ValueError('thread_shape')
 raw=data.get('text_content')
 visible,_=forum_visible_body(data.get('html_content'),max_visible=64000)
 forms=sum(bool(isinstance(x,str) and len(x)<=64000 and x.strip()) for x in (raw,visible))
 if not forms:raise ValueError('post_shape')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if forum_missing_original(c,now,tid)!=row:
   forum_original_count(c,'stale')
   return
  forum_original_count(c,'both' if forms==2 else 'partial')
  c.execute("INSERT INTO forum_original_review_attempt VALUES(?,?,?,?)",(tid,provider,rev,now))
  knowledge_forum_ingest(c,provider,tid,orig,rev,'original_statement',data,now)
  editorial_mark_post(c,provider,tid,now)

def external_forum_detail_primary_tick(now):return external_forum_detail_tick(now,allow_backfill=True)
def external_forum_detail_tick(now,allow_backfill=False):
 if not capacity():return False
 key=external_forum_key()
 if not key:return False
 with db() as c:
  row,planned,lane=forum_detail_select_policy(c,now)
  if not row and allow_backfill:
   c.execute('BEGIN IMMEDIATE')
   row,planned,lane=forum_detail_select_policy(c,now)
   if not row and external_forum_detail_backfill(c,now):row,planned,lane=forum_detail_select_policy(c,now)
   if not row:
    row=forum_cached_review(c,now)
    if row:planned=lane='recheck'
 if planned=='recheck' and lane!='recheck':
  # No extra polling cadence; replace a fallback fresh start with one
  # unsuccessful closed topic from the previous classifier version.
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   replacement=forum_cached_review(c,now)
   if replacement:row=replacement;lane='recheck'
 if not row:return False
 restoring=row[4]=='original'
 tid,sid,provider,rev,phase,pages,orig,pid,failures,thread_status=row[:10]
 if restoring:pid=orig
 direct_recheck=phase=='done'
 mode,due=external_forum_reserve(now)
 if mode=='wait':return False
 uri=f'forum/thread/{tid}' if phase=='thread' else f'forum/thread/{tid}/posts?page={pages}' if phase=='posts' else f'forum/post/{pid}'
 try:
  with db() as c:
   forum_detail_dispatch_record(c,planned,lane)
   if restoring:forum_original_count(c,'dispatched')
  code,headers,raw=external_forum_request(EXT_FORUM_BASE+uri,key)
  now=int(time.time())
  if restoring and code in (401,403,429):
   with db() as c:forum_original_count(c,'rate_limited' if code==429 else 'auth')
  if code==429:
   try:delay=max(60,min(86400,int(headers.get('Retry-After','60'))))
   except ValueError:delay=3600
   with db() as c:c.execute('UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1',(now+delay,))
   return True
  if code in (401,403):
   with db() as c:c.execute("UPDATE external_sources SET enabled=0,status=? WHERE id LIKE 'forum.%'",(f'HTTP {code} — проверьте доступ',))
   return True
  if code!=200:raise ValueError('detail_http')
  obj=json.loads(raw)
  if not isinstance(obj,dict) or obj.get('status')!='success':raise ValueError('detail_response')
  data=obj.get('data')
  patch={};issues={};page_observation=None;status_crosscheck=None;body_comparison=None;primary_observation=None
  if phase=='thread':
   if not isinstance(data,dict) or str(data.get('id'))!=tid or type(data.get('pages_count')) is not int or not 1<=data['pages_count']<=100000 or type(data.get('is_closed')) is not bool or not re.fullmatch(r'[1-9][0-9]{0,19}',str(data.get('thread_post_id'))):raise ValueError('thread_shape')
   prefix=data.get('prefix') or ''
   if not isinstance(prefix,str):raise ValueError('thread_prefix')
   patch={'phase':'posts','pages':data['pages_count'],'original_id':str(data['thread_post_id']),'status':('Закрыта' if data['is_closed'] else 'Открыта')+(' · '+' '.join(prefix.split())[:80] if prefix else '')}
   primary_observation=forum_primary_observation(data,now)
  elif phase=='posts':
   patch,page_observation=forum_page_observation(data,orig,pages)
  else:
   if not isinstance(data,dict):raise ValueError('post_shape')
   u=urllib.parse.urlsplit(data.get('url',''))
   if str(data.get('id'))!=pid or not isinstance(data.get('thread'),dict) or str(data['thread'].get('id'))!=tid:raise ValueError('post_identity')
   if u.scheme!='https' or u.netloc!='forum.arizona-rp.com' or u.query or u.fragment or not (re.fullmatch(r'/threads/'+tid+r'/post-'+pid+r'/?',u.path) or re.fullmatch(r'/posts/'+pid+r'/?',u.path)):raise ValueError('post_link')
   if restoring:
    forum_restore_original(row,data,now)
    return True
   date=data.get('create_date')
   label,body_comparison=forum_reply_representation(data.get('text_content'),data.get('html_content'))
   patch={'phase':'done','reply_url':f'https://forum.arizona-rp.com/threads/{tid}/post-{pid}','reply_date':forum_listing_stamp(date,issues),'reply_label':label}
   status_crosscheck,status_patch=forum_reply_status_crosscheck(thread_status,data['thread'].get('is_closed'),'is_closed' in data['thread'])
   if status_patch:patch['status']=status_patch
   if direct_recheck and status_crosscheck!='same':
    patch['reply_label']='Статус ответа не подтверждён · открыть оригинал'

  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   valid=c.execute("SELECT 1 FROM external_entries e JOIN external_sources s ON s.id=? WHERE e.provider=? AND e.remote_id=? AND e.revision=? AND s.enabled=1",(sid,provider,tid,rev)).fetchone()
   if valid and direct_recheck:
    known=c.execute("SELECT reply_date FROM forum_details WHERE thread_id=? AND provider=? AND revision=? AND phase='done' AND original_id=? AND post_id=? AND reply_url=? AND status=?",(tid,provider,rev,orig,pid,patch['reply_url'],thread_status)).fetchone()
    valid=bool(known and not c.execute("SELECT 1 FROM forum_reply_review_attempt WHERE thread_id=? AND provider=? AND revision=?",(tid,provider,rev)).fetchone())
    if valid:
     c.execute("INSERT INTO forum_reply_review_attempt VALUES(?,?,?,?)",(tid,provider,rev,now))
     if not editorial_basis_stamp(patch['reply_date'],'complaint',now) or editorial_basis_stamp(patch['reply_date'],'complaint',now)!=editorial_basis_stamp(known[0],'complaint',now):
      # Same ID with different/missing date: preserve previous snapshot but
      # invalidate the disposition and do not store mismatched evidence.
      c.execute("UPDATE forum_details SET reply_label='Дата ответа расходится · читать оригинал',status='Статус ответа не подтверждён · открыть оригинал',updated=? WHERE thread_id=? AND provider=? AND revision=?",(now,tid,provider,rev))
      editorial_mark_post(c,provider,tid,now);valid=False
   if valid:
    if phase=='post':
     earlier=c.execute("SELECT 1 FROM forum_reply_alternates WHERE thread_id=? AND provider=? AND revision=? AND post_id=?",(tid,provider,rev,pid)).fetchone()
     if earlier and label in FORUM_REPLY_LABELS and status_crosscheck=='same':
      patch['status']=thread_status+' · найден более ранний ответ (не обязательно финальный)' if len(thread_status)<150 else 'Закрыта · найден более ранний ответ (не обязательно финальный)'
     c.execute("UPDATE forum_reply_alternates SET state=?,checked=? WHERE thread_id=? AND provider=? AND revision=? AND post_id=?",('recognized' if label in FORUM_REPLY_LABELS else 'unrecognized',now,tid,provider,rev,pid))
     if label not in FORUM_REPLY_LABELS and body_comparison!='conflicting_labels' and not label.startswith('Формулировки ответа расходятся') and status_crosscheck=='same' and (thread_status=='Закрыта' or thread_status.startswith('Закрыта · ')):
      alt=c.execute("SELECT post_id FROM forum_reply_alternates WHERE thread_id=? AND provider=? AND revision=? AND state='pending' ORDER BY rank LIMIT 1",(tid,provider,rev)).fetchone()
      if alt:
       # Preserve the observed post in knowledge storage. Continue at the
       # same API cadence and budget; do not promote it to a verdict.
       patch['phase']='post';patch['post_id']=alt[0];patch['reply_url']='';patch['reply_date']=''
     else:
      c.execute("UPDATE forum_reply_alternates SET state='not_needed',checked=? WHERE thread_id=? AND provider=? AND revision=? AND state='pending'",(now,tid,provider,rev))
    changed=c.execute('UPDATE forum_details SET '+','.join(k+'=?' for k in patch)+',failures=0,due=?,updated=? WHERE thread_id=? AND revision=? AND provider=? AND phase=?',(*patch.values(),now+15,now,tid,rev,provider,phase)).rowcount
    if changed:
     if phase=='thread':
      c.execute('INSERT OR IGNORE INTO forum_reply_review_attempt VALUES(?,?,?,?)',(tid,provider,rev,now))
      knowledge_forum_ingest(c,provider,tid,patch['original_id'],rev,'original_statement',data,now)
      forum_observe_primary_hash(c,provider,tid,rev,data,now)
      c.execute('DELETE FROM forum_detail_observation WHERE thread_id=?',(tid,))
      c.execute('DELETE FROM forum_reply_alternates WHERE thread_id=?',(tid,))
      c.execute("""INSERT INTO forum_primary_observation(thread_id,provider,revision,original_id,source_date,body_shape,topics,post_count_hint,last_post_hint,checked)
       VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(thread_id) DO UPDATE SET provider=excluded.provider,revision=excluded.revision,original_id=excluded.original_id,source_date=excluded.source_date,body_shape=excluded.body_shape,topics=excluded.topics,post_count_hint=excluded.post_count_hint,last_post_hint=excluded.last_post_hint,checked=excluded.checked,last_page_check='pending'""",(tid,provider,rev,patch['original_id'],*primary_observation,now))
     elif page_observation:
      if (thread_status=='Закрыта' or thread_status.startswith('Закрыта · ')) and EXT_FORUM_CONFIG.get(sid,{}).get('kind')=='complaint' and page_observation[1]=='ascending_unique' and patch.get('phase')=='post':
       # At most two earlier observed IDs from the same final page. No ID guessing.
       for rank,alt in enumerate([x for x in reversed(data[:-1]) if x!=orig][:2],1):
        c.execute("INSERT OR IGNORE INTO forum_reply_alternates(thread_id,provider,revision,post_id,rank) VALUES(?,?,?,?,?)",(tid,provider,rev,alt,rank))
      # Compare explicitly returned last-post hint against the normal page; no skip.
      hint=c.execute("SELECT last_post_hint,post_count_hint FROM forum_primary_observation WHERE thread_id=? AND provider=? AND revision=?",(tid,provider,rev)).fetchone()
      if hint:
       last,count=hint
       check='missing' if last is None else 'ambiguous' if page_observation[1] not in ('single_original','ascending_unique','single_other') else 'match' if last==(patch.get('post_id') or orig) else 'mismatch'
       if count==0 and page_observation[1]!='single_original':check='mismatch'
       if count is not None and count>0 and page_observation[1]=='single_original':check='mismatch'
       c.execute("UPDATE forum_primary_observation SET last_page_check=? WHERE thread_id=? AND provider=? AND revision=?",(check,tid,provider,rev))
      c.execute("""INSERT INTO forum_detail_observation(thread_id,provider,revision,page_size,page_order,other_candidates,status_crosscheck,checked)
       VALUES(?,?,?,?,?,?,'unknown',?) ON CONFLICT(thread_id) DO UPDATE SET provider=excluded.provider,revision=excluded.revision,page_size=excluded.page_size,page_order=excluded.page_order,
       other_candidates=excluded.other_candidates,status_crosscheck='unknown',body_comparison='unknown',checked=excluded.checked""",(tid,provider,rev,*page_observation,now))
     elif status_crosscheck:
      case_token=knowledge_forum_ingest(c,provider,tid,pid,rev,'reply_statement',data,now)
      forum_case_reply_store(c,case_token,data,status_crosscheck,body_comparison,now)
      c.execute("""INSERT INTO forum_detail_observation(thread_id,provider,revision,status_crosscheck,body_comparison,checked) VALUES(?,?,?,?,?,?)
       ON CONFLICT(thread_id) DO UPDATE SET page_size=CASE WHEN revision=excluded.revision AND provider=excluded.provider THEN page_size END,
       page_order=CASE WHEN revision=excluded.revision AND provider=excluded.provider THEN page_order ELSE 'unknown' END,
       other_candidates=CASE WHEN revision=excluded.revision AND provider=excluded.provider THEN other_candidates ELSE 0 END,
       provider=excluded.provider,revision=excluded.revision,status_crosscheck=excluded.status_crosscheck,body_comparison=excluded.body_comparison,checked=excluded.checked""",(tid,provider,rev,status_crosscheck,body_comparison,now))
      if phase=='post' and patch.get('phase')=='done' and label not in FORUM_REPLY_LABELS and status_crosscheck=='same' and body_comparison!='conflicting_labels' and (thread_status=='Закрыта' or thread_status.startswith('Закрыта · ')) and EXT_FORUM_CONFIG.get(sid,{}).get('kind')=='complaint':
       chosen=forum_best_observed_reply(c,tid,provider,rev,orig,now)
       if chosen and chosen[0]!=pid:
        selected,selected_date,cross,comp,band=chosen
        suffix=' · выбран содержательный наблюдавшийся ответ (не обязательно финальный)' if band in ('substantive_administrative_statement','literal_context_only') else ' · выбран наблюдавшийся ответ (не обязательно финальный)'
        chosen_status=thread_status+suffix if len(thread_status)+len(suffix)<200 else 'Закрыта'+suffix
        c.execute("UPDATE forum_details SET post_id=?,reply_date=?,reply_url=?,reply_label='Решение не распознано · читать оригинал',status=? WHERE thread_id=? AND provider=? AND revision=? AND phase='done'",(selected,selected_date,f'https://forum.arizona-rp.com/threads/{tid}/post-{selected}',chosen_status,tid,provider,rev))
        c.execute("UPDATE forum_detail_observation SET status_crosscheck=?,body_comparison=?,checked=? WHERE thread_id=? AND provider=? AND revision=?",(cross,comp,now,tid,provider,rev))
        c.execute("INSERT INTO counters VALUES('forum_reply_ranked_selection',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
     if patch.get('phase')=='done':c.execute('UPDATE forum_listing_versions SET pending_since=0 WHERE provider=? AND thread_id=? AND source_token=?',(provider,tid,rev))
     for reason,count in issues.items():forum_record_error(c,'detail_post' if direct_recheck else 'detail_'+phase,reason,now,count)
     editorial_mark_post(c,provider,tid,now)
  return True
 except Exception as exc:
  reason=forum_error_reason(exc)
  with db() as c:
   forum_record_error(c,'detail_post' if direct_recheck or restoring else 'detail_'+phase,reason,now)
   if restoring:
    forum_original_count(c,'failed')
    if forum_missing_original(c,now,tid)==row:
     c.execute("INSERT OR IGNORE INTO forum_original_review_attempt VALUES(?,?,?,?)",(tid,provider,rev,now))
   elif direct_recheck:
    # Bounded single attempt; a transient provider failure is not a new
    # verdict and must not erase the prior source snapshot.
    if c.execute("SELECT 1 FROM forum_details WHERE thread_id=? AND provider=? AND revision=? AND phase='done' AND post_id=?",(tid,provider,rev,pid)).fetchone():
     c.execute("INSERT OR IGNORE INTO forum_reply_review_attempt VALUES(?,?,?,?)",(tid,provider,rev,now))
   else:
    c.execute("UPDATE forum_details SET failures=failures+1,phase=CASE WHEN failures>=2 THEN 'manual' ELSE phase END,due=?,updated=?,reply_label=? WHERE thread_id=? AND revision=? AND phase=?",(now+min(3600,300*2**failures),now,'Не удалось проверить ответ · '+reason,tid,rev,phase))
   forum_failure_backoff(c,reason,now)
  return True

def external_forum_reserve(now):
 # /user/limits applies to AI; forum is a separate API per owner.
 # Pace requests and obey provider 429 without using AI allowance as a stop.
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM forum_calls WHERE ts<=?',(now-86400,))
  last=c.execute('SELECT max(ts) FROM forum_calls').fetchone()[0]
  cooldown=c.execute('SELECT cooldown FROM forum_budget WHERE id=1').fetchone()[0]
  deadline=max(cooldown,(last or 0)+15)
  if deadline>now:return 'wait',deadline
  c.execute('INSERT INTO forum_calls(ts) VALUES(?)',(now,))
  return 'fetch',0
def external_forum_defer(sid,now,due,status):
 with db() as c:c.execute('UPDATE external_sources SET status=?,next_due=? WHERE id=? AND enabled=1',(status,max(now+15,due),sid))

def forum_listing_size_record(c,sid,count,state,now):
 if sid not in EXT_FORUM_CONFIG or EXT_FORUM_CONFIG[sid]['kind'] not in ('complaint','auction') or type(count) is not int or not 0<=count<=101 or state not in ('ok','oversize','schema_error'):return
 c.execute("INSERT INTO forum_listing_sizes VALUES(?,?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET rows_bucket=excluded.rows_bucket,state=excluded.state,checked=excluded.checked,max_valid_rows=max(forum_listing_sizes.max_valid_rows,excluded.max_valid_rows)",(sid,count,state,now,count if state=='ok' and count<=100 else 0))
def forum_listing_size_summary(c):
 # Only public source IDs and bounded sizes. Never return raw response or row titles.
 total,wide,oversize,peak=c.execute("SELECT count(*),coalesce(sum(state='ok' AND rows_bucket>50),0),coalesce(sum(state='oversize'),0),coalesce(max(max_valid_rows),0) FROM forum_listing_sizes").fetchone()
 return dict(observed=total,wide_ok=wide,oversize=oversize,max_valid_rows=peak,wide_sources=[dict(source_id=s,rows_bucket=n,state=st,checked=t) for s,n,st,t in c.execute("SELECT source_id,rows_bucket,state,checked FROM forum_listing_sizes WHERE rows_bucket>50 ORDER BY checked DESC,source_id LIMIT 20")],bucket_101_means_over_100=True)

def external_forum_tick(sid,url,now):
 key=external_forum_key()
 if not key:external_fail(sid,'Нужен защищённый ключ',now,disable=True);return True
 mode,due=external_forum_reserve(now)
 if mode=='wait':external_forum_defer(sid,now,due,'Пауза/частота');return True
 shape={}
 try:
  status,headers,raw=external_forum_request(url,key)
  now=int(time.time())
  if status in (401,403):
   with db() as c:c.execute("UPDATE external_sources SET enabled=0,status=? WHERE id LIKE 'forum.%'",(f'HTTP {status} — проверьте доступ',))
  elif status==429:
   try:delay=max(60,min(86400,int(headers.get('Retry-After','60'))))
   except ValueError:delay=3600
   with db() as c:c.execute('UPDATE forum_budget SET cooldown=max(cooldown,?) WHERE id=1',(now+delay,))
   external_forum_defer(sid,now,now+delay,'429 · пауза')
  elif status in (404,410):external_fail(sid,f'HTTP {status} — раздел недоступен',now,disable=True)
  elif status!=200:
   external_forum_defer(sid,now,now+3600,f'HTTP {status}')
  else:
   meta=EXT_FORUM_CONFIG[sid];issues={}
   entries=external_forum_results(raw,meta['server'],issues) if meta['kind']=='result' else external_forum_start(raw,meta['server'],issues) if meta['kind']=='start' else external_forum_list(raw,meta['kind']=='auction',meta['server'],issues,shape)
   external_save(sid,entries,{},now,issues=issues,listing_count=shape.get('rows_bucket'))
 except Exception as exc:
  reason=forum_error_reason(exc)
  kind=EXT_FORUM_CONFIG.get(sid,{}).get('kind')
  stage='search_result' if kind=='result' else 'search_start' if kind=='start' else 'listing'
  with db() as c:
   forum_record_error(c,stage,reason,now)
   if 'rows_bucket' in shape:forum_listing_size_record(c,sid,shape['rows_bucket'],'oversize' if shape['rows_bucket']==101 else 'schema_error',now)
   forum_failure_backoff(c,reason,now)
  external_forum_defer(sid,now,now+3600,'Ошибка API / схема — пауза · '+reason)
 return True
def external_vk_key():
 path=DATA/'vk-api.key'
 try:
  st=path.lstat()
  if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>600:return ''
  key=path.read_text().strip()
  return key if re.fullmatch(r'[A-Za-z0-9._-]{20,512}',key) else ''
 except (OSError,ValueError):return ''
def external_vk_request(method,params,key):
 if method not in ('groups.getById','wall.get') or not re.fullmatch(r'[A-Za-z0-9._-]{20,512}',key):raise ValueError('vk_request')
 payload=urllib.parse.urlencode(dict(params,v='5.199',access_token=key)).encode()
 opener=urllib.request.build_opener(ExternalNoRedirect())
 try:
  req=urllib.request.Request('https://api.vk.com/method/'+method,data=payload,headers={'Accept':'application/json','Content-Type':'application/x-www-form-urlencoded','User-Agent':EXT_UA},method='POST')
  with opener.open(req,timeout=20) as resp:
   raw=resp.read(EXT_LIMIT+1)
   if len(raw)>EXT_LIMIT:raise ValueError('vk_response_size')
   obj=json.loads(raw)
 except urllib.error.HTTPError as e:raise RuntimeError('HTTP '+str(e.code)) from None
 if not isinstance(obj,dict):raise ValueError('vk_schema')
 if 'error' in obj:
  err=obj['error'];code=err.get('error_code') if isinstance(err,dict) else None
  if type(code) is not int:raise ValueError('vk_error_schema')
  raise RuntimeError('VK '+str(code))
 if 'response' not in obj:raise ValueError('vk_response')
 return obj['response']
def external_vk_group(response,handle):
 if not isinstance(response,dict) or not isinstance(response.get('groups'),list) or len(response['groups'])!=1:raise ValueError('vk_group_schema')
 g=response['groups'][0]
 if not isinstance(g,dict) or type(g.get('id')) is not int or g['id']<=0:raise ValueError('vk_group_id')
 if g.get('is_closed')!=0 or g.get('deactivated') or g.get('type') not in ('group','page','event'):raise PermissionError('nonpublic_group')
 if not isinstance(g.get('screen_name'),str) or g['screen_name'].casefold()!=handle.casefold():raise ValueError('vk_group_identity')
 return g['id']
def external_vk_posts(response,gid):
 if not isinstance(response,dict) or not isinstance(response.get('items'),list) or len(response['items'])>20:raise ValueError('vk_wall_schema')
 rows={}
 for post in response['items']:
  if not isinstance(post,dict):raise ValueError('vk_post_schema')
  # Only posts published by the identified public community, no personal profile or visitor posts.
  if post.get('owner_id')!=-gid or post.get('from_id')!=-gid:continue
  pid=post.get('id');ts=post.get('date');body=post.get('text','')
  if type(pid) is not int or pid<=0 or type(ts) is not int or not 0<=ts<=4102444800 or not isinstance(body,str):raise ValueError('vk_post_fields')
  # Store a bounded source label, not a copied full publication; strip contact details/link text.
  first=next((x.strip() for x in body.splitlines() if x.strip()),'')
  first=re.sub(r'https?://\S+|(?:[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})|(?:\+?\d[\d ()-]{8,}\d)','[ссылка/контакт]',first)
  label=' '.join(first.split())[:160] or 'Публичная запись с вложением'
  marker='Публичная запись сообщества'
  if post.get('copy_history'):marker+=' · возможный репост; не независимое доказательство'
  if post.get('is_pinned'):marker+=' · закреплено'
  remote=f'-{gid}_{pid}'
  rows[remote]=(remote,label,'https://vk.com/wall'+remote,datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).isoformat(),marker)
 return list(rows.values())
def external_vk_reserve(now,units):
 if units not in (1,2):raise ValueError('vk units')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM vk_calls WHERE ts<=?',(now-86400,))
  count,old=c.execute('SELECT count(*),min(ts) FROM vk_calls').fetchone()
  cooldown=c.execute('SELECT cooldown FROM vk_budget WHERE id=1').fetchone()[0]
  due=max(cooldown,(old or 0)+86400 if count+units>500 else 0)
  if due>now:return due
  c.executemany('INSERT INTO vk_calls(ts) VALUES(?)',[(now,)]*units)
  return 0
def external_vk_tick(sid,now):
 handle=sid.split('.',1)[1]
 if handle not in EXT_VK_HANDLES:return False
 key=external_vk_key()
 if not key:external_fail(sid,'Нужен защищённый VK ключ',now,disable=True);return True
 with db() as c:cache=c.execute('SELECT group_id,checked FROM vk_verified WHERE source_id=?',(sid,)).fetchone()
 cached=bool(cache and cache[1]>=now-86400)
 due=external_vk_reserve(now,1 if cached else 2)
 if due:external_forum_defer(sid,now,due,'VK · пауза бюджета');return True
 try:
  if cached:gid=cache[0]
  else:
   gid=external_vk_group(external_vk_request('groups.getById',{'group_ids':handle},key),handle)
   with db() as c:c.execute('INSERT INTO vk_verified VALUES(?,?,?) ON CONFLICT(source_id) DO UPDATE SET group_id=excluded.group_id,checked=excluded.checked',(sid,gid,now))
  # Reconfirm membership and owner even when group mapping is cached.
  entries=external_vk_posts(external_vk_request('wall.get',{'owner_id':-gid,'filter':'owner','count':20,'extended':0},key),gid)
  external_save(sid,entries,{},int(time.time()))
 except PermissionError:external_fail(sid,'VK · закрытое сообщество, не собирается',now,disable=True)
 except RuntimeError as e:
  err=str(e)
  if err in ('VK 5','VK 14','VK 27','VK 28','HTTP 401','HTTP 403'):
   with db() as c:c.execute("UPDATE external_sources SET enabled=0,status='VK · требуется проверить ключ/разрешение' WHERE id LIKE 'vk.%'")
  elif err in ('VK 6','VK 29','HTTP 429'):
   with db() as c:c.execute('UPDATE vk_budget SET cooldown=max(cooldown,?) WHERE id=1',(now+3600,))
   external_forum_defer(sid,now,now+3600,'VK · пауза частоты')
  elif err in ('VK 15','VK 18','HTTP 404'):
   external_fail(sid,'VK · источник недоступен',now,disable=True)
  else:external_fail(sid,'VK · ошибка API',now,retry=3600)
 except Exception:external_fail(sid,'VK · схема/идентичность не подтверждена',now,retry=3600)
 return True
def external_vk_enable(enabled):
 if enabled and not external_vk_key():raise ValueError('vk key required')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');external_provider_enable(c,'vk',enabled,int(time.time()))

def external_yt_key():
 path=DATA/'youtube-api.key'
 try:
  st=path.lstat()
  if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or stat.S_IMODE(st.st_mode)&0o077 or st.st_size>256:return ''
  key=path.read_text().strip()
  return key if re.fullmatch('[A-Za-z0-9_-]{20,128}',key) else ''
 except (OSError,ValueError):return ''
# Only retain documented allowlisted reason codes; never API response body, URL or key.
YT_LOCAL_403={'channelForbidden','channelSuspended','playlistForbidden','playlistItemsNotAccessible'}
YT_REASONS=YT_LOCAL_403|{'quotaExceeded','dailyLimitExceeded','rateLimitExceeded','userRateLimitExceeded','keyInvalid','accessNotConfigured','forbidden','insufficientPermissions','playlistNotFound','channelNotFound','videoNotFound','notFound','invalidParameter','invalidValue','badRequest','backendError','internalError'}
class YTHTTPError(RuntimeError):
 def __init__(self,code,method,reason='',retry_after=0):
  super().__init__('HTTP '+str(code))
  self.code=code;self.method=method if method in ('channels','playlistItems','videos') else 'unknown'
  self.reason=reason if reason in YT_REASONS else ''
  self.retry_after=max(0,min(86400,retry_after)) if type(retry_after) is int else 0
def external_yt_http_error(e,method):
 reason=''
 try:
  raw=e.read(16385)
  if len(raw)<=16384:
   data=json.loads(raw)
   details=data.get('error',{}).get('errors',[])
   if isinstance(details,list):
    # Unknown or mixed reasons conservatively keep global throttling for 403.
    reasons={v.get('reason') for v in details if isinstance(v,dict) and isinstance(v.get('reason'),str)}
    if len(reasons)==1:reason=next(iter(reasons))
 except (ValueError,TypeError,AttributeError,OSError):pass
 retry=0
 try:
  val=e.headers.get('Retry-After','')
  if re.fullmatch('[0-9]{1,9}',val):retry=int(val)
 except (AttributeError,TypeError,ValueError):pass
 return YTHTTPError(e.code,method,reason,retry)
def external_yt_global_pause(error):
 # All unknown 403/401/429 still pause globally; only explicitly resource-local 403 differs.
 return str(error) in ('HTTP 401','HTTP 403','HTTP 429') and not (isinstance(error,YTHTTPError) and error.code==403 and error.reason in YT_LOCAL_403 and ((error.method=='channels' and error.reason.startswith('channel')) or (error.method=='playlistItems' and error.reason.startswith('playlist'))))
def external_yt_pause_until(error,now):
 return now+max(21600,error.retry_after if isinstance(error,YTHTTPError) else 0)
def external_yt_error_status(error):
 if not isinstance(error,YTHTTPError):return 'YouTube API error'
 return 'YouTube '+str(error.code)+' · '+error.method+(' · '+error.reason if error.reason else '')
def external_yt_request(method,params,key):
 if method not in ('channels','playlistItems','videos') or not re.fullmatch('[A-Za-z0-9_-]{20,128}',key):raise ValueError('yt_request')
 url=EXT_YT_BASE+method+'?'+urllib.parse.urlencode(params)
 opener=urllib.request.build_opener(ExternalNoRedirect())
 try:
  with opener.open(urllib.request.Request(url,headers={'x-goog-api-key':key,'Accept':'application/json','User-Agent':EXT_UA}),timeout=15) as resp:
   limit=2*EXT_LIMIT if method=='videos' and ',description' in params.get('fields','') else EXT_LIMIT
   raw=resp.read(limit+1)
   if len(raw)>limit:raise ValueError('yt_response_size')
   data=json.loads(raw)
 except urllib.error.HTTPError as e:raise external_yt_http_error(e,method) from None
 if not isinstance(data,dict) or not isinstance(data.get('items'),list) or len(data['items'])>50:raise ValueError('yt_response_schema')
 return data['items']
def external_yt_discovery_parse(items):
 if not isinstance(items,list) or len(items)>1:raise ValueError('yt_discovery_schema')
 if not items:return ('not_found','','')
 item=items[0]
 if not isinstance(item,dict):raise ValueError('yt_discovery_row')
 cid=item.get('id');snippet=item.get('snippet',{});title=snippet.get('title') if isinstance(snippet,dict) else None
 if not isinstance(cid,str) or not re.fullmatch(r'UC[A-Za-z0-9_-]{22}',cid) or not isinstance(title,str) or not title.strip():raise ValueError('yt_discovery_fields')
 return ('resolved',cid,' '.join(title.split())[:120])
def external_yt_discovery_rows():
 with external_yt_db() as c:
  return c.execute('SELECT candidate,status,channel_id,title,checked FROM channel_discovery ORDER BY candidate').fetchall()
def external_yt_batch_resolve(request,candidates,existing):
 if not 1<=len(candidates)<=50:raise ValueError('candidate count')
 videos={};ids={}
 for name,(method,value) in candidates.items():
  expected=EXT_WAVE2_VID if method=='video' else EXT_WAVE2_CID if method=='id' else None
  if expected is None or not isinstance(value,str) or not expected.fullmatch(value):raise ValueError('candidate identity')
  (videos if method=='video' else ids).setdefault(value,[]).append(name)
 result={name:('not_found','','') for name in candidates}
 matches={}
 if videos:
  rows=request('videos',{'part':'snippet,status','id':','.join(videos),'fields':'items(id,snippet(channelId,channelTitle,title),status/privacyStatus)'})
  if not isinstance(rows,list) or len(rows)>len(videos):raise ValueError('videos response')
  seen=set()
  for row in rows:
   if not isinstance(row,dict):raise ValueError('video shape')
   vid=row.get('id');snippet=row.get('snippet')
   if vid not in videos or vid in seen or not isinstance(snippet,dict):raise ValueError('video identity')
   seen.add(vid)
   cid=snippet.get('channelId');title=snippet.get('title')
   if not isinstance(cid,str) or not EXT_WAVE2_CID.fullmatch(cid) or not isinstance(title,str):raise ValueError('video fields')
   if row.get('status',{}).get('privacyStatus')!='public':continue
   if not EXT_WAVE2_GAME.search(title):
    for name in videos[vid]:result[name]=('topic_unverified','','')
    continue
   for name in videos[vid]:matches[name]=cid
 for cid,names in ids.items():
  for name in names:matches[name]=cid
 if not matches:return result
 requested=list(dict.fromkeys(matches.values()))
 rows=request('channels',{'part':'snippet,contentDetails','id':','.join(requested),'fields':'items(id,snippet/title,contentDetails/relatedPlaylists/uploads)'})
 if not isinstance(rows,list) or len(rows)>len(requested):raise ValueError('channel response')
 verified={}
 for row in rows:
  if not isinstance(row,dict):raise ValueError('channel shape')
  cid=row.get('id');title=row.get('snippet',{}).get('title');pl=row.get('contentDetails',{}).get('relatedPlaylists',{}).get('uploads')
  if cid not in requested or cid in verified or not isinstance(title,str) or not title.strip() or not isinstance(pl,str) or not re.fullmatch(r'[A-Za-z0-9_-]{12,80}',pl):raise ValueError('channel fields')
  verified[cid]=' '.join(title.split())[:120]
 seen=set(existing)
 for name,cid in matches.items():
  if cid not in verified:continue
  result[name]=('already_monitored' if cid in seen else 'resolved',cid,verified[cid])
  seen.add(cid)
 return result

def external_yt_discovery_tick(now):
 if not capacity():return False
 key=external_yt_key()
 if not key:return False
 with db() as c:
  if not c.execute("SELECT 1 FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1 LIMIT 1").fetchone():return False
 with external_yt_db() as c:
  due=[row[0] for row in c.execute('SELECT candidate FROM channel_discovery WHERE next_due<=? ORDER BY next_due,candidate',(now,)).fetchall()]
 name=next((x for x in due if x in EXT_YT_DISCOVERY),None)
 if name is None:
  batch={x:EXT_YT_BATCH_CANDIDATES[x] for x in due if x in EXT_YT_BATCH_CANDIDATES}
  if not batch or external_yt_reserve(now,2):return False
  try:
   result=external_yt_batch_resolve(lambda method,params:external_yt_request(method,params,key),batch,EXT_YT_CHANNELS)
   with external_yt_db() as c:
    c.executemany('UPDATE channel_discovery SET status=?,channel_id=?,title=?,checked=?,next_due=? WHERE candidate=?',[(*v,now,now+EXT_YT_TTL,n) for n,v in result.items()])
  except RuntimeError as e:
   if external_yt_global_pause(e):
    with db() as c:c.execute('UPDATE youtube_budget SET cooldown=max(cooldown,?) WHERE id=1',(external_yt_pause_until(e,now),))
   with external_yt_db() as c:c.executemany("UPDATE channel_discovery SET status='retry',next_due=? WHERE candidate=?",[(now+21600,n) for n in batch])
  except Exception:
   with external_yt_db() as c:c.executemany("UPDATE channel_discovery SET status='retry',next_due=? WHERE candidate=?",[(now+21600,n) for n in batch])
  return True
 if external_yt_reserve(now,1):return False
 param,value=EXT_YT_DISCOVERY[name]
 try:
  result=external_yt_discovery_parse(external_yt_request('channels',{'part':'snippet',param:value,'fields':'items(id,snippet/title)'},key))
  with external_yt_db() as c:c.execute('UPDATE channel_discovery SET status=?,channel_id=?,title=?,checked=?,next_due=? WHERE candidate=?',(*result,now,now+EXT_YT_TTL,name))
 except RuntimeError as e:
  if external_yt_global_pause(e):
   with db() as c:c.execute('UPDATE youtube_budget SET cooldown=max(cooldown,?) WHERE id=1',(external_yt_pause_until(e,now),))
  with external_yt_db() as c:c.execute("UPDATE channel_discovery SET status='retry',next_due=? WHERE candidate=?",(now+21600,name))
 except Exception:
  with external_yt_db() as c:c.execute("UPDATE channel_discovery SET status='retry',next_due=? WHERE candidate=?",(now+21600,name))
 return True

def external_yt_playlist_cached(channel,now):
 if channel not in EXT_YT_CHANNELS:return None
 with external_yt_db() as c:
  row=c.execute('SELECT playlist_id,checked FROM channel_uploads WHERE channel_id=?',(channel,)).fetchone()
 return row[0] if row and now-EXT_YT_PLAYLIST_TTL<row[1]<=now and re.fullmatch('[A-Za-z0-9_-]{12,80}',row[0]) else None
def external_yt_invalidate_playlist(channel):
 with external_yt_db() as c:c.execute('DELETE FROM channel_uploads WHERE channel_id=?',(channel,))

def external_yt_collect(channel,key,get=None,playlist=None,cache_at=None,forum_citations=False):
 if channel not in EXT_YT_CHANNELS:raise ValueError('yt_channel')
 get=get or external_yt_request
 if playlist is None:
  rows=get('channels',{'part':'contentDetails','id':channel,'fields':'items(id,contentDetails/relatedPlaylists/uploads)'},key)
  if len(rows)!=1 or rows[0].get('id')!=channel:raise ValueError('yt_channel_not_found')
  pl=rows[0].get('contentDetails',{}).get('relatedPlaylists',{}).get('uploads','')
  if not isinstance(pl,str) or not re.fullmatch('[A-Za-z0-9_-]{12,80}',pl):raise ValueError('yt_playlist')
  if cache_at is not None:
   with external_yt_db() as c:c.execute('INSERT INTO channel_uploads VALUES(?,?,?) ON CONFLICT(channel_id) DO UPDATE SET playlist_id=excluded.playlist_id,checked=excluded.checked',(channel,pl,cache_at))
 else:
  if not isinstance(playlist,str) or not re.fullmatch('[A-Za-z0-9_-]{12,80}',playlist):raise ValueError('yt_playlist')
  pl=playlist
 rows=get('playlistItems',{'part':'contentDetails','playlistId':pl,'maxResults':50,'fields':'items(contentDetails/videoId)'},key)
 ids=[]
 for row in rows:
  ident=row.get('contentDetails',{}).get('videoId','')
  if not isinstance(ident,str) or not re.fullmatch('[A-Za-z0-9_-]{11}',ident):raise ValueError('yt_video_id')
  if ident not in ids:ids.append(ident)
 if not ids:return ([],ids,{}) if forum_citations else ([],ids)
 fields='items(id,snippet(channelId,title,publishedAt,liveBroadcastContent'+(',description' if forum_citations else '')+'),status/privacyStatus)'
 rows=get('videos',{'part':'snippet,status','id':','.join(ids),'fields':fields},key)
 items={};citations={}
 for row in rows:
  ident=row.get('id');sn=row.get('snippet',{})
  if ident not in ids or sn.get('channelId')!=channel:raise ValueError('yt_owner_or_id')
  if row.get('status',{}).get('privacyStatus')!='public':continue
  title=sn.get('title');pub=sn.get('publishedAt')
  if not isinstance(title,str) or not title.strip() or not isinstance(pub,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?(?:Z|[+-]\d{2}:\d{2})',pub):raise ValueError('yt_metadata')
  scope=video_game_scope(title)
  if scope=='other':continue
  flags='Аризона' if scope=='arizona' else 'Проверить игру'
  if sn.get('liveBroadcastContent') in ('upcoming','live'):flags+=' · трансляция/премьера'
  items[ident]=(ident,' '.join(title.split())[:250],'https://www.youtube.com/watch?v='+ident,pub,flags)
  if forum_citations:
   desc=sn.get('description')
   # Extract exact public forum links from the same API response in memory only.
   # The description (including other URLs or personal details) is never retained.
   citations[ident]=dict(forum=editorial_forum_references(desc),official=official_direct_reference(desc)) if isinstance(desc,str) else None
 return (list(items.values()),ids,citations) if forum_citations else (list(items.values()),ids)
def external_yt_reserve(now,units=3):
 if type(units) is not int or units not in (1,2,3):raise ValueError('yt units')
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  c.execute('DELETE FROM youtube_calls WHERE ts<=?',(now-86400,))
  n,old=c.execute('SELECT count(*),min(ts) FROM youtube_calls').fetchone()
  cooldown=c.execute('SELECT cooldown FROM youtube_budget WHERE id=1').fetchone()[0]
  due=max(cooldown,(old or 0)+86400 if n+units>2500 else 0)
  if due>now:return due
  c.executemany('INSERT INTO youtube_calls(ts) VALUES(?)',[(now,)]*units)
  return 0
def external_yt_save(sid,entries,ids,now,citations=None):
 with db() as main:
  main.execute('BEGIN IMMEDIATE')
  row=main.execute('SELECT enabled,baseline,interval,last_success FROM external_sources WHERE id=?',(sid,)).fetchone()
  if not row or not row[0]:return False
  baseline=bool(row[1] and row[3]>=now-EXT_YT_TTL)
  with external_yt_db() as c:
   c.execute('BEGIN IMMEDIATE')
   visible={e[0] for e in entries}
   for ident in set(ids)-visible:
    c.execute("DELETE FROM external_entries WHERE provider='youtube' AND remote_id=?",(ident,))
    c.execute("DELETE FROM external_refs WHERE provider='youtube' AND remote_id=?",(ident,))
    c.execute("DELETE FROM video_review WHERE provider='youtube' AND remote_id=?",(ident,))
    c.execute("DELETE FROM video_event_links WHERE provider='youtube' AND remote_id=?",(ident,))
    c.execute('DELETE FROM youtube_forum_citations WHERE video_id=?',(ident,))
    c.execute('DELETE FROM youtube_official_citations WHERE video_id=?',(ident,))
    c.execute('DELETE FROM youtube_description_check WHERE video_id=?',(ident,))
   for ident,title,url,pub,flags in entries:
    c.execute("""INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES('youtube',?,?,?,?,?,?,?,?)
     ON CONFLICT(provider,remote_id) DO UPDATE SET revision=revision+CASE WHEN title<>excluded.title OR published_label<>excluded.published_label OR flags<>excluded.flags THEN 1 ELSE 0 END,
      title=excluded.title,last_seen=excluded.last_seen,published_label=excluded.published_label,flags=excluded.flags""",(ident,title,url,now,now,0 if baseline else 1,pub,flags))
    c.execute("INSERT INTO external_refs VALUES(?,'youtube',?,?) ON CONFLICT(source_id,provider,remote_id) DO UPDATE SET last_seen=excluded.last_seen",(sid,ident,now))
    if citations is not None:
     rev=c.execute("SELECT revision FROM external_entries WHERE provider='youtube' AND remote_id=?",(ident,)).fetchone()[0]
     supplied=citations.get(ident);refs=supplied.get('forum') if isinstance(supplied,dict) else supplied
     official=supplied.get('official',[]) if isinstance(supplied,dict) else []
     c.execute('DELETE FROM youtube_forum_citations WHERE video_id=?',(ident,))
     c.execute('DELETE FROM youtube_official_citations WHERE video_id=?',(ident,))
     c.execute("INSERT INTO youtube_description_check VALUES(?,?,?,?) ON CONFLICT(video_id) DO UPDATE SET revision=excluded.revision,checked=excluded.checked,state=excluded.state",(ident,rev,now,'ok' if refs is not None else 'absent'))
     for tid,pid in sorted(refs or (),key=lambda r:(r[0] or '',r[1] or ''))[:20]:
      if tid is None:
       if not isinstance(pid,str) or not re.fullmatch('[1-9][0-9]{0,19}',pid):continue
      elif not isinstance(tid,str) or not re.fullmatch('[1-9][0-9]{0,19}',tid):continue
      if pid is not None and (not isinstance(pid,str) or not re.fullmatch('[1-9][0-9]{0,19}',pid)):continue
      c.execute('INSERT INTO youtube_forum_citations VALUES(?,?,?,?,?)',(ident,tid or '',pid or '',rev,now))
     for item in official[:20]:
      if not isinstance(item,(list,tuple)) or len(item)!=2:continue
      kind,url_ref=item
      if (kind,url_ref) not in official_direct_reference(url_ref):continue
      c.execute("INSERT OR IGNORE INTO youtube_official_citations VALUES(?,?,?,?,?)",(ident,kind,url_ref,rev,now))
  main.execute("UPDATE external_sources SET baseline=1,status='OK',last_attempt=?,last_success=?,next_due=?,failures=0 WHERE id=?",(now,now,now+row[2],sid))
 return True
def external_yt_tick(sid,now):
 key=external_yt_key()
 if not key:external_fail(sid,'Нужен защищённый ключ',now,disable=True);return True
 channel=sid.split('.',1)[1]
 playlist=external_yt_playlist_cached(channel,now)
 due=external_yt_reserve(now,2 if playlist else 3)
 if due:
  external_forum_defer(sid,now,due,'Пауза бюджета');return True
 try:
  entries,ids,citations=external_yt_collect(channel,key,playlist=playlist,cache_at=now,forum_citations=True)
  external_yt_save(sid,entries,ids,int(time.time()),citations)
 except RuntimeError as e:
  status=external_yt_error_status(e)
  if external_yt_global_pause(e):
   resume=external_yt_pause_until(e,now)
   with db() as c:c.execute('UPDATE youtube_budget SET cooldown=max(cooldown,?) WHERE id=1',(resume,))
   external_forum_defer(sid,now,resume,status+' · общая пауза')
  else:
   if str(e)=='HTTP 404' or (isinstance(e,YTHTTPError) and e.reason in YT_LOCAL_403):external_yt_invalidate_playlist(channel)
   retry=3600
   if isinstance(e,YTHTTPError):
    if e.code==404 or e.reason in YT_LOCAL_403:retry=21600
    retry=max(retry,e.retry_after)
   external_fail(sid,status,now,retry=retry)
 except ValueError as e:
  external_yt_invalidate_playlist(channel)
  known={'yt_channel_not_found','yt_playlist','yt_video_id','yt_owner_or_id','yt_metadata','yt_response_size','yt_response_schema'}
  code=str(e) if str(e) in known else 'schema'
  external_fail(sid,'YouTube · '+code,now,retry=21600 if code in ('yt_channel_not_found','yt_playlist') else 3600)
 except Exception:
  external_yt_invalidate_playlist(channel)
  external_fail(sid,'YouTube network/schema error',now,retry=3600)
 return True
def external_provider_order(provider):
 if provider=='forum':return list(EXT_FORUM_CONFIG)
 if provider=='youtube':return ['youtube.'+k for k in EXT_YT_CHANNELS]
 if provider=='vk':return ['vk.'+k for k in EXT_VK_HANDLES]
 raise ValueError('unknown provider')
def external_provider_enable(c,provider,enabled,now):
 ids=external_provider_order(provider)
 for i,sid in enumerate(ids):
  c.execute("UPDATE external_sources SET enabled=?,status=?,next_due=? WHERE id=?",(int(enabled),'pending' if enabled else 'paused',now+i*15 if enabled else 0,sid))
def external_yt_enable(enabled):
 if enabled and not external_yt_key():raise ValueError('youtube key required')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');external_provider_enable(c,'youtube',enabled,int(time.time()))
def external_repair_wave3_stagger(c,now):
 # Repair the known v0.13.33 mistake once, only for untouched active wave3 rows.
 # Never clear API cooldowns or move a manually paused/retried source.
 label='wave3_initial_stagger_v1'
 if c.execute('SELECT 1 FROM external_schedule_migrations WHERE name=?',(label,)).fetchone():return
 ids=('UCjXxI76prARLd0gI5IxsH9Q','UCwrNkeWwahveYd-osLhATMQ','UCFFg47yuqcbpGWX-V6LqcyA','UCVH0ZsRMDcVehTAhk6fsYVQ','UCfE0LhwdtKc-aUaVlyuhfUw','UCzbQOJYSIOtSxnnAqJvhD0w')
 for i,cid in enumerate(ids):
  c.execute("UPDATE external_sources SET next_due=min(next_due,?) WHERE id=? AND enabled=1 AND status='pending' AND last_attempt=0 AND last_success=0 AND failures=0 AND baseline=0",(now+i*15,'youtube.'+cid))
 c.execute('INSERT INTO external_schedule_migrations VALUES(?)',(label,))
def external_auto_activate(now=None):
 # Installing a key is the owner's explicit opt-in for untouched, initial rows only.
 # Never re-enable a paused, previously attempted, or denied provider after restart.
 now=int(time.time()) if now is None else now
 activated=[]
 for provider,keyfn in (('forum',external_forum_key),('youtube',external_yt_key)):
  if not keyfn():continue
  ids=external_provider_order(provider)
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if provider=='youtube':external_repair_wave3_stagger(c,now)
   n,initial=c.execute("""SELECT count(*),coalesce(sum(CASE WHEN enabled=0 AND status='Нужен ключ / включение'
    AND last_attempt=0 AND last_success=0 THEN 1 ELSE 0 END),0) FROM external_sources WHERE id LIKE ?""",(provider+'.%',)).fetchone()
   if n==initial==len(ids):
    external_provider_enable(c,provider,True,now);activated.append(provider)
   elif initial and c.execute("SELECT 1 FROM external_sources WHERE id LIKE ? AND enabled=1 LIMIT 1",(provider+'.%',)).fetchone():
    i=0
    for sid in ids:
     changed=c.execute("UPDATE external_sources SET enabled=1,status='pending',next_due=? WHERE id=? AND enabled=0 AND status='Нужен ключ / включение' AND last_attempt=0 AND last_success=0",(now+i*15,sid)).rowcount
     if changed:i+=1
    activated.append(provider)
 return activated
def external_fail(sid,status,now,retry=0,disable=False):
 with db() as c:
  row=c.execute('SELECT failures,enabled FROM external_sources WHERE id=?',(sid,)).fetchone()
  if not row or not row[1]:return
  failures=row[0]+1;delay=max(retry,min(21600,60*2**min(failures,8)))
  c.execute('UPDATE external_sources SET status=?,last_attempt=?,next_due=?,failures=?,enabled=? WHERE id=?',(status,now,now+delay,failures,0 if disable else 1,sid))
def external_save(sid,entries,headers,now,issues=None,listing_count=None,help_evidence=None):
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  row=c.execute('SELECT provider,baseline,enabled,interval FROM external_sources WHERE id=?',(sid,)).fetchone()
  if not row or not row[2]:return False
  provider,baseline,_,interval=row
  changed=set();editorial_actions={}
  for entry in entries:
   remote,title,url=entry[:3];pub,flags=entry[3:5] if len(entry)==5 else ('','')
   before=None
   if provider in EDITORIAL_PROVIDERS or sid.startswith('forum.'):
    before=c.execute('SELECT title,url,published_label,flags,EXISTS(SELECT 1 FROM external_refs r WHERE r.source_id=? AND r.provider=e.provider AND r.remote_id=e.remote_id) FROM external_entries e WHERE provider=? AND remote_id=?',(sid,provider,remote)).fetchone()
   if sid.startswith('forum.'):
    c.execute('INSERT INTO external_refs VALUES(?,?,?,?) ON CONFLICT(source_id,provider,remote_id) DO UPDATE SET last_seen=excluded.last_seen',(sid,provider,remote,now))
    flags=external_forum_canonical_flags(c,provider,remote,flags)
    if before is None or before[:3]!=(title,url,pub) or before[3].split(' · ',1)[-1]!=flags.split(' · ',1)[-1]:changed.add(remote)
    # Instrument actual listing revisions, not historical guesses. The label for
    # thread listings is last_message_date, not necessarily a content edit.
    cause=None
    if before is None:cause='forum_new'
    elif before[:2]!=(title,url) or before[3].split(' · ',1)[-1]!=flags.split(' · ',1)[-1]:cause='forum_content_or_state'
    elif before[2]!=pub and provider=='forum_thread':cause='forum_activity_only'
    elif before[2]!=pub:cause='forum_content_or_state'
    elif before[3]!=flags or not before[4]:cause='forum_scope_only'
    if cause:c.execute("INSERT INTO counters VALUES(?,1) ON CONFLICT(name) DO UPDATE SET value=value+1",('editorial_revision_'+cause,))
    forum_listing_version_observe(c,provider,remote,before,title,url,pub,flags,now)
   c.execute("""INSERT INTO external_entries(provider,remote_id,title,url,first_seen,last_seen,baseline,published_label,flags) VALUES(?,?,?,?,?,?,?,?,?)
    ON CONFLICT(provider,remote_id) DO UPDATE SET revision=revision+CASE WHEN title<>excluded.title OR url<>excluded.url OR published_label<>excluded.published_label OR (CASE WHEN provider LIKE 'forum_%' AND instr(flags,' · ')>0 AND instr(excluded.flags,' · ')>0 THEN substr(flags,instr(flags,' · ')+3)<>substr(excluded.flags,instr(excluded.flags,' · ')+3) ELSE flags<>excluded.flags END) THEN 1 ELSE 0 END,
    title=excluded.title,url=excluded.url,last_seen=excluded.last_seen,published_label=excluded.published_label,flags=excluded.flags""",(provider,remote,title,url,now,now,0 if baseline else 1,pub,flags))
   if not sid.startswith('forum.'):c.execute('INSERT INTO external_refs VALUES(?,?,?,?) ON CONFLICT(source_id,provider,remote_id) DO UPDATE SET last_seen=excluded.last_seen',(sid,provider,remote,now))
   body_changed=provider=='official_help' and isinstance(help_evidence,dict) and official_help_body_upsert(c,remote,help_evidence.get(remote),now,sid)
   action=editorial_touch(c,provider,remote,url,now,evidence_changed=body_changed or before is None or before[:4]!=(title,url,pub,flags) or not before[4])
   if action in ('unchanged','queued','invalidated'):editorial_actions[action]=editorial_actions.get(action,0)+1
  for action,n in editorial_actions.items():
   c.execute("INSERT INTO counters VALUES(?,?) ON CONFLICT(name) DO UPDATE SET value=value+excluded.value",('editorial_intake_'+action,n))
  if sid.startswith('forum.'):
   external_forum_enqueue(c,sid,entries,baseline,now,changed)
   external_auction_enqueue(c,sid,entries,baseline,now,changed)
  if provider=='official_help' and isinstance(help_evidence,dict):c.execute('INSERT INTO official_help_ingest_state VALUES(?,?,?,?) ON CONFLICT(source_id) DO UPDATE SET last_full=excluded.last_full,body_count=excluded.body_count,entry_count=excluded.entry_count',(sid,now,sum(x['shape']!='title_only' for x in help_evidence.values()),len(entries)))
  source_status='OK'
  if listing_count is not None:forum_listing_size_record(c,sid,listing_count,'ok',now)
  if sid.startswith('forum.') and issues:
   kind=EXT_FORUM_CONFIG[sid]['kind'];stage='search_result' if kind=='result' else 'search_start' if kind=='start' else 'listing'
   for reason,count in issues.items():forum_record_error(c,stage,reason,now,count)
   missing=sum(issues.get(k,0) for k in ('forum_date_missing','forum_date_type','forum_date_range'))
   normalized=issues.get('forum_date_numeric_string',0)
   source_status=f'OK · даты: {missing} неизвестно, {normalized} преобразовано'
  c.execute("UPDATE external_sources SET baseline=1,status=?,last_attempt=?,last_success=?,next_due=?,etag=?,modified=?,failures=0 WHERE id=?",(source_status,now,now,now+interval,headers.get('ETag','')[:1024],headers.get('Last-Modified','')[:256],sid))
 return True
def external_tick(prefer_youtube=False,prefer_official=False):
 now=int(time.time())
 with db() as c:
  select="SELECT id,url,etag,modified,baseline,interval FROM external_sources WHERE enabled=1 AND next_due<=? AND (id NOT LIKE 'forum.%' OR (SELECT max(cooldown,(SELECT coalesce(max(ts),0)+15 FROM forum_calls)) FROM forum_budget WHERE id=1)<=?) AND (id NOT LIKE 'youtube.%' OR (SELECT cooldown FROM youtube_budget WHERE id=1)<=?) AND (id NOT LIKE 'vk.%' OR (SELECT cooldown FROM vk_budget WHERE id=1)<=?)"
  row=None
  if prefer_official:
   # One existing regular slot per eight turns, only for due, enabled sources.
   # No clearing backoff, no shorter polling interval, no concurrency.
   row=c.execute(select+" AND id IN ('official.patchnotes','official.updates') ORDER BY next_due,id LIMIT 1",(now,now,now,now)).fetchone()
  if not row and prefer_youtube:
   row=c.execute(select+" AND id LIKE 'youtube.%' ORDER BY CASE WHEN last_success=0 THEN 0 ELSE 1 END,next_due,id LIMIT 1",(now,now,now,now)).fetchone()
  # Default keeps cross-provider fairness; a reserved YouTube turn avoids starvation during initial forum scan.
  # Skip a provider whose existing pacing window is closed instead of consuming a slot on a known no-call defer; reserve still checks atomically.
  if not row:row=c.execute(select+' ORDER BY next_due,id LIMIT 1',(now,now,now,now)).fetchone()
 if not row or not capacity():return False
 sid,url,etag,modified,baseline,interval=row
 if sid not in EXTERNAL_SPECS or url!=EXTERNAL_SPECS[sid][2]:external_fail(sid,'endpoint_not_approved',now,disable=True);return True
 if sid.startswith('forum.'):return external_forum_tick(sid,url,now)
 if sid.startswith('youtube.'):return external_yt_tick(sid,now)
 if sid.startswith('vk.'):return external_vk_tick(sid,now)
 try:
  permitted=external_allowed(url,now)
  if permitted is False:external_fail(sid,'robots_denied',now,disable=True);return True
  if permitted is None:external_fail(sid,'robots_unavailable',now,retry=3600);return True
  first_body=False
  if EXTERNAL_SPECS[sid][0]=='official_help':
   with db() as c:first_body=not bool(c.execute('SELECT 1 FROM official_help_ingest_state WHERE source_id=?',(sid,)).fetchone())
  status,headers,raw=external_get(url,etag if baseline and not first_body else '',modified if baseline and not first_body else '')
  now=int(time.time())
  if status==304 and baseline:
   with db() as c:c.execute("UPDATE external_sources SET status='304 unchanged',last_attempt=?,last_success=?,next_due=?,failures=0 WHERE id=? AND enabled=1",(now,now,now+interval,sid))
  elif status==200:
   provider=EXTERNAL_SPECS[sid][0]
   if provider=='official_help':
    entries,ev=external_parse_help_listing(raw,now);external_save(sid,entries,headers,now,help_evidence=ev)
   else:
    entries=external_parse_rutube(raw,sid.split('.')[1]) if provider=='rutube' else external_parse_arzhub(raw)
    external_save(sid,entries,headers,now)
  elif status in (401,403,404,410):external_fail(sid,f'HTTP {status}',now,disable=True)
  else:
   retry=0
   try:retry=max(0,min(86400,int(headers.get('Retry-After','0'))))
   except ValueError:
    try:retry=max(0,min(86400,int(email.utils.parsedate_to_datetime(headers.get('Retry-After','')).timestamp())-now))
    except (ValueError,TypeError,OverflowError):pass
   external_fail(sid,f'HTTP {status}',now,retry)
 except Exception as e:external_fail(sid,type(e).__name__+(':'+str(e)[:80] if isinstance(e,ValueError) else ''),now)
 return True
def external_worker_delay(now):
 # A finite initial-coverage backlog can use the existing 15s forum pacing.
 # No concurrency, no increased per-provider quotas, normal 30s after first coverage.
 if resource_snapshot()['state']!='normal':return 30
 with db() as c:
  due=c.execute("""SELECT 1 FROM external_sources
   WHERE enabled=1 AND last_success=0 AND next_due<=? AND
    ((id LIKE 'forum.%' AND status IN ('pending','Пауза/частота') AND (SELECT cooldown FROM forum_budget WHERE id=1)<=?)
      OR (id LIKE 'youtube.%' AND status='pending' AND (SELECT cooldown FROM youtube_budget WHERE id=1)<=?))
   LIMIT 1""",(now,now,now)).fetchone()
 return 15 if due else 30

def external_worker_action(turn,now):
 # Preserve exact scheduling priority and single-worker semantics. Return a
 # coarse action label for diagnostics, not a count of API requests.
 if turn%4==0:
  if turn%8==4:
   if external_auction_primary_tick(now):return 'auction_primary'
   if external_forum_detail_tick(now):return 'detail_reserved'
  else:
   if external_forum_detail_primary_tick(now):return 'detail_primary'
   if external_auction_tick(now):return 'auction_reserved'
 if turn%8==6 and external_forum_scope_tick(now):return 'scope'
 if turn%6==1 and external_yt_discovery_tick(now):return 'yt_discovery'
 if external_tick(turn%3==0,prefer_official=turn%8==3):return 'external'
 if turn%8==6 and resource_snapshot()['state']=='normal' and forum_citation_category_tick(now):return 'citation_category'
 if resource_snapshot()['state']=='normal':
  if external_forum_detail_primary_tick(now):return 'detail_idle'
  if external_auction_tick(now):return 'auction_idle'
 return 'idle'

def external_worker_slot(turn,now):return external_worker_action(turn,now)!='idle'

def external_worker_sleep_seconds(cadence,elapsed,normal):
 # Maintain the existing 15/30s START-to-start target, not target + work.
 # No parallel calls; reserve() still validates every provider's interval.
 # Slow or pressured cycles preserve a post-work recovery period.
 cadence=15 if cadence==15 else 30
 if not normal or not isinstance(elapsed,(int,float)) or not math.isfinite(elapsed) or elapsed<0:return cadence
 return max(5.0,cadence-elapsed)

async def external_worker():
 last_purge=0;turn=0
 while True:
  started=time.monotonic();action='error'
  try:
   now=int(time.time())
   await asyncio.to_thread(external_auto_activate,now)
   if now-last_purge>=3600:
    await asyncio.to_thread(external_yt_purge,now);await asyncio.to_thread(external_forum_seed,now);await asyncio.to_thread(external_auction_seed,now);last_purge=now
   turn+=1
   action=await asyncio.to_thread(external_worker_action,turn,now)
   if turn%2==0:await asyncio.to_thread(editorial_reconcile,int(time.time()))
  except Exception as e:print('External:',type(e).__name__,flush=True)
  try:
   delay=await asyncio.to_thread(external_worker_delay,int(time.time()))
   normal=resource_snapshot()['state']=='normal'
  except Exception:delay=30;normal=False
  elapsed=time.monotonic()-started;sleep=external_worker_sleep_seconds(delay,elapsed,normal)
  await asyncio.to_thread(worker_metric,action,elapsed,sleep,delay,int(time.time()))
  await asyncio.sleep(external_worker_sleep_seconds(delay,time.monotonic()-started,normal))
def external_forum_enable(enabled):
 if enabled and not external_forum_key():raise ValueError('forum key required')
 with db() as c:
  c.execute('BEGIN IMMEDIATE');external_provider_enable(c,'forum',enabled,int(time.time()))
def external_panel_rows(query):
 providers={'all':(), 'forum':('forum_thread','forum_result','forum_candidate'), 'youtube':('youtube',), 'vk':('vk_wall',), 'official':('official_help',), 'arzhub':('arzhub_changes',), 'rutube':('rutube',)}
 platform=query.get('platform',['all'])[0]
 if platform not in providers:platform='all'
 state=query.get('state',['all'])[0]
 if state not in ('all','enabled','paused','ok','pending','error'):state='all'
 view=query.get('view',['sources'])[0]
 if view not in ('sources','publications'):view='sources'
 q=query.get('q',[''])[0][:200].strip()
 raw=query.get('p',['1'])[0]
 page=int(raw) if re.fullmatch('[0-9]{1,6}',raw) else 1
 page=max(1,page); filters=dict(platform=platform,state=state,view=view,q=q)
 now=int(time.time())
 with db() as c:
  summary=c.execute("SELECT provider,count(*),sum(enabled),sum(CASE WHEN last_success>0 THEN 1 ELSE 0 END) FROM external_sources GROUP BY provider").fetchall()
  stats={key:(sum(r[1] for r in summary if not kinds or r[0] in kinds),sum(r[2] for r in summary if not kinds or r[0] in kinds),sum(r[3] for r in summary if not kinds or r[0] in kinds)) for key,kinds in providers.items()}
  c.create_function('casefold',1,lambda text:(text or '').casefold(),deterministic=True)
  where=['1=1'];args=[]
  kinds=providers[platform]
  if kinds:where.append('provider IN ('+','.join('?' for _ in kinds)+')');args.extend(kinds)
  if view=='sources':
   if q:where.append('(instr(casefold(label),?)>0 OR instr(casefold(id),?)>0 OR instr(casefold(url),?)>0)');args.extend([q.casefold()]*3)
   if state=='enabled':where.append('enabled=1')
   elif state=='paused':where.append('enabled=0')
   elif state=='ok':where.append("enabled=1 AND (status IN ('OK','304 unchanged') OR status LIKE 'OK · даты:%')")
   elif state=='pending':where.append("enabled=1 AND last_success=0 AND status='pending'")
   elif state=='error':where.append("status NOT IN ('OK','304 unchanged','pending','paused','Нужен ключ / включение') AND status NOT LIKE 'OK · даты:%'")
   predicate=' WHERE '+' AND '.join(where)
   total=c.execute('SELECT count(*) FROM external_sources'+predicate,args).fetchone()[0]
   page=min(page,max(1,(total+39)//40))
   ext=c.execute("SELECT id,label,url,enabled,status,last_success,next_due,(SELECT count(*) FROM external_refs r WHERE r.source_id=external_sources.id) FROM external_sources"+predicate+" ORDER BY CASE provider WHEN 'official_help' THEN 0 WHEN 'arzhub_changes' THEN 1 WHEN 'youtube' THEN 2 WHEN 'rutube' THEN 3 WHEN 'vk_wall' THEN 4 ELSE 5 END, label,id LIMIT 40 OFFSET ?",[*args,(page-1)*40]).fetchall()
   links=[]
  else:
   external_yt_attach(c)
   where.append("(provider<>'youtube' OR last_seen>=?)");args.append(now-EXT_YT_TTL)
   if q:where.append('(instr(casefold(title),?)>0 OR instr(casefold(remote_id),?)>0 OR instr(casefold(flags),?)>0)');args.extend([q.casefold()]*3)
   predicate=' WHERE '+' AND '.join(where)
   origin=' FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries)'
   total=c.execute('SELECT count(*)'+origin+predicate,args).fetchone()[0]
   page=min(page,max(1,(total+39)//40))
   links=c.execute('SELECT title,url,first_seen,last_seen,revision,baseline,published_label,flags'+origin+predicate+' ORDER BY baseline,first_seen DESC,provider,remote_id DESC LIMIT 40 OFFSET ?',[*args,(page-1)*40]).fetchall()
   ext=[]
  used=[c.execute('SELECT count(*) FROM '+table+' WHERE ts>?',(now-86400,)).fetchone()[0] for table in ('forum_calls','youtube_calls','vk_calls')]
 if any(r[0].startswith('youtube.') for r in ext):
  yc=external_yt_counts();ext=[(*r[:7],yc.get(r[0],r[7])) for r in ext]
 return ext,links,total,page,filters,stats,used

def external_toggle(sid,enabled):
 if enabled and sid.startswith('vk.') and not external_vk_key():raise ValueError('vk key required')
 if sid not in EXTERNAL_SPECS:raise ValueError('unknown source')
 if enabled and sid.startswith('forum.') and not external_forum_key():raise ValueError('forum key required')
 if enabled and sid.startswith('youtube.') and not external_yt_key():raise ValueError('youtube key required')
 with db() as c:c.execute("UPDATE external_sources SET enabled=?,status=?,next_due=0 WHERE id=?",(int(enabled),'pending' if enabled else 'paused',sid))
def media_kind(m):
 if m.sticker or m.gif:return 'ignored'
 if m.photo:return 'photo'
 if m.document and (m.document.mime_type or '').startswith('image/') and m.document.mime_type!='image/gif':return 'photo'
 if m.video:return 'video'
 return 'other' if m.media else 'none'
def media_identity(m,kind):
 if kind not in ('photo','video','other'):return kind
 obj=m.photo or getattr(m,'document',None)
 ident=getattr(obj,'id',None)
 return kind+':'+str(ident) if isinstance(ident,int) else kind+':unknown'
def invalidate_message(c,peer,mid):
 tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
 for table in ('radar','embeddings'):
  if table in tables:c.execute('DELETE FROM '+table+' WHERE chat=? AND id=?',(peer,mid))
 if 'radar_events' in tables:
  c.execute("""DELETE FROM radar_events WHERE EXISTS(SELECT 1 FROM json_each(radar_events.members)
    WHERE json_extract(value,'$[0]')=? AND json_extract(value,'$[1]')=?)""",(peer,mid))
 c.execute("INSERT INTO counters VALUES('radar_epoch',1) ON CONFLICT(name) DO UPDATE SET value=value+1")
def lifecycle_deleted(peer,ids):
 if peer is None:return 0
 count=0
 with db() as c:
  c.execute('BEGIN IMMEDIATE')
  if not c.execute('SELECT 1 FROM sources WHERE peer=?',(peer,)).fetchone():return 0
  for mid in list(dict.fromkeys(i for i in ids if type(i) is int and i>0))[:1000]:
   old=c.execute('SELECT deleted FROM message_lifecycle WHERE chat=? AND id=?',(peer,mid)).fetchone()
   if old and old[0]:continue
   c.execute('INSERT OR IGNORE INTO seen VALUES(?,?)',(peer,mid))
   c.execute("""INSERT INTO message_lifecycle(chat,id,deleted,media_gen) VALUES(?,?,1,1)
    ON CONFLICT(chat,id) DO UPDATE SET deleted=1,revision=revision+1,media_gen=media_gen+1""",(peer,mid))
   c.execute('DELETE FROM messages WHERE chat=? AND id=?',(peer,mid))
   c.execute('DELETE FROM attachments WHERE chat=? AND id=?',(peer,mid))
   c.execute('DELETE FROM media_jobs WHERE chat=? AND id=?',(peer,mid))
   invalidate_message(c,peer,mid);count+=1
 return count
def media_generation(c,peer,mid):
 row=c.execute('SELECT media_gen FROM message_lifecycle WHERE chat=? AND id=?',(peer,mid)).fetchone()
 return row[0] if row else 0
def encode_image(raw):
 with Image.open(io.BytesIO(raw)) as im:
  if im.width*im.height>25_000_000 or getattr(im,'is_animated',False):return None
  im=ImageOps.exif_transpose(im).convert('RGB');im.thumbnail((1920,1920));out=io.BytesIO();im.save(out,'WEBP',quality=86,method=3);return out.getvalue()
def import_catalog(raw):
 items=json.loads(raw)['sources']
 if not isinstance(items,list) or len(items)>10000:raise ValueError('Invalid catalog')
 with db() as c:
  for item in items:
   if not isinstance(item,dict) or not isinstance(item.get('id'),str) or not isinstance(item.get('platform'),str):raise ValueError('Invalid source')
   c.execute('INSERT INTO catalog VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET platform=excluded.platform,payload=excluded.payload',(item['id'],item['platform'],json.dumps(item,ensure_ascii=False)))
   name=item.get('handle')
   if item['platform']=='tg' and item.get('status')!='excluded' and isinstance(name,str) and name and name.isascii() and all(x.isalnum() or x=='_' for x in name):
    if not c.execute('SELECT 1 FROM removed_sources WHERE name=?',(name,)).fetchone():c.execute('INSERT OR IGNORE INTO sources(name,history) VALUES(?,?)',(name.lower(),20))
def seed_telegram():
 items=json.loads((ROOT/'telegram-sources.json').read_text())['sources']
 with db() as c:
  c.execute('CREATE TABLE IF NOT EXISTS subscriptions(name TEXT PRIMARY KEY, joined INTEGER)')
  for item in items:
   c.execute('INSERT OR IGNORE INTO catalog VALUES(?,?,?)',(item['id'],'tg',json.dumps(item)))
   if item['status']!='excluded' and not c.execute('SELECT 1 FROM removed_sources WHERE name=?',(item['handle'],)).fetchone() and not c.execute('SELECT 1 FROM sources WHERE lower(name)=?',(item['handle'].lower(),)).fetchone():
    c.execute('INSERT INTO sources(name,history) VALUES(?,20)',(item['handle'].lower(),))
seed_telegram()
def config(): return json.loads((ROOT/'config.json').read_text())
def archive():
 cutoff=int(time.time())-TG_HOT_RETENTION_DAYS*86400
 with db() as c:
  rows=c.execute('SELECT * FROM messages WHERE ts<? ORDER BY ts LIMIT 2000',(cutoff,)).fetchall()
  if not rows:return
  p=DATA/f'archive-{time.time_ns()}.jsonl.gz'; tmp=p.with_suffix('.tmp')
  with gzip.open(tmp,'wt',encoding='utf8') as f:
   for r in rows:f.write(json.dumps(r,ensure_ascii=False)+'\n')
  with open(tmp,'rb') as f:os.fsync(f.fileno())
  tmp.rename(p)
  c.executemany('DELETE FROM messages WHERE chat=? AND id=?',[(r[0],r[1]) for r in rows])
  c.execute('DELETE FROM official_tg_reply_observations WHERE NOT EXISTS(SELECT 1 FROM messages m WHERE m.chat=official_tg_reply_observations.peer AND m.id=official_tg_reply_observations.mid)')
  c.execute('DELETE FROM media_jobs WHERE NOT EXISTS(SELECT 1 FROM messages m WHERE m.chat=media_jobs.chat AND m.id=media_jobs.id)')
  c.execute('DELETE FROM message_lifecycle WHERE deleted=0 AND edit_ts=0 AND NOT EXISTS(SELECT 1 FROM messages m WHERE m.chat=message_lifecycle.chat AND m.id=message_lifecycle.id)')
  c.execute("INSERT INTO counters VALUES('archived',?) ON CONFLICT(name) DO UPDATE SET value=value+excluded.value",(len(rows),))
MIB=1024**2
_resource_lock=threading.Lock()
_resource_cache=(0,None)
_resource_prev='normal'
def memory_probe(proc=Path('/proc'),cgroup=Path('/sys/fs/cgroup')):
 def number(path):
  try:return int(path.read_text().strip())
  except (OSError,ValueError):return None
 available=rss=None
 try:
  for line in (proc/'meminfo').read_text().splitlines():
   if line.startswith('MemAvailable:'):available=int(line.split()[1])*1024
  for line in (proc/'self/status').read_text().splitlines():
   if line.startswith('VmRSS:'):rss=int(line.split()[1])*1024
 except (OSError,ValueError,IndexError):pass
 used=limit=headroom=oom=None
 try:
  cg=next(x.split(':',2)[2] for x in (proc/'self/cgroup').read_text().splitlines() if x.startswith('0::'))
  root=cgroup.resolve();own=(root/cg.lstrip('/')).resolve()
  if not own.is_relative_to(root):raise ValueError('invalid cgroup')
  used=number(own/'memory.current');limit=number(own/'memory.max')
  for path in (own,*own.parents):
   if not path.is_relative_to(root):break
   mx,cur=number(path/'memory.max'),number(path/'memory.current')
   if mx is not None and cur is not None:
    remaining=max(0,mx-cur);headroom=remaining if headroom is None else min(headroom,remaining)
  try:
   oom=int(dict(x.split() for x in (own/'memory.events').read_text().splitlines()).get('oom_kill','0'))
  except (OSError,ValueError):pass
 except (OSError,ValueError,StopIteration,IndexError):pass
 return dict(host_available=available,rss=rss,cgroup_used=used,cgroup_limit=limit,cgroup_headroom=headroom,oom_kill=oom)
def memory_policy(snap,previous='normal'):
 # Hysteresis prevents repeated stop/start due to transient page cache.
 host,cg=snap['host_available'],snap['cgroup_headroom']
 if host is None:return 'unknown'
 if host<384*MIB or (cg is not None and cg<96*MIB):return 'critical'
 if previous=='critical' and (host<512*MIB or (cg is not None and cg<160*MIB)):return 'critical'
 if host<768*MIB or (cg is not None and cg<256*MIB):return 'heavy_paused'
 if previous in ('heavy_paused','critical','unknown') and (host<1024*MIB or (cg is not None and cg<320*MIB)):return 'heavy_paused'
 return 'normal'
def resource_snapshot(force=False):
 global _resource_cache,_resource_prev
 with _resource_lock:
  now=time.monotonic()
  if not force and _resource_cache[1] is not None and now-_resource_cache[0]<5:return _resource_cache[1].copy()
  snap=memory_probe();state=memory_policy(snap,_resource_prev)
  _resource_prev=state;snap['state']=state
  _resource_cache=(now,snap)
  return snap.copy()
def heavy_ok():return resource_snapshot(force=True)['state']=='normal'
DATA_CAPACITY_LIMIT=5*1024**3
DATA_CAPACITY_MARGIN=64*MIB
_capacity_lock=threading.Lock()
_capacity_cache=(0,None)
_capacity_archive_active=False
_capacity_stats={'scans':0,'hits':0,'vanished_files':0,'errors':0,'last_scan_ms':0}
def data_capacity_probe():
 # Concurrent archival can remove a path between enumeration and stat.
 # Missing entries do not count as disk use; other failures fail closed.
 total=0;vanished=0
 for p in DATA.rglob('*'):
  try:st=p.stat()
  except FileNotFoundError:vanished+=1;continue
  if stat.S_ISREG(st.st_mode):total+=st.st_size
 return total,vanished
def data_capacity_invalidate(archive_active=None):
 global _capacity_cache,_capacity_archive_active
 with _capacity_lock:
  _capacity_cache=(0,None)
  if archive_active is not None:_capacity_archive_active=bool(archive_active)
def data_capacity_bytes():
 global _capacity_cache
 now=time.monotonic()
 with _capacity_lock:
  checked,old=_capacity_cache
  if not _capacity_archive_active and old is not None and old<DATA_CAPACITY_LIMIT-DATA_CAPACITY_MARGIN and 0<=now-checked<2:
   _capacity_stats['hits']+=1;return old
  started=time.monotonic();_capacity_stats['scans']+=1
  try:
   total,vanished=data_capacity_probe()
  except OSError:
   _capacity_cache=(0,None);_capacity_stats['errors']+=1;return None
  _capacity_cache=(time.monotonic(),total)
  _capacity_stats['vanished_files']+=vanished;_capacity_stats['last_scan_ms']=round((time.monotonic()-started)*1000,2)
  return total
def capacity_diagnostics():
 with _capacity_lock:
  return dict(_capacity_stats,cached_bytes=_capacity_cache[1],limit_bytes=DATA_CAPACITY_LIMIT,archive_active=_capacity_archive_active)
def capacity():
 if resource_snapshot()['state']=='critical':return False
 try:
  if shutil.disk_usage(DATA).free<=8*1024**3:return False
  size=data_capacity_bytes()
  return size is not None and size<DATA_CAPACITY_LIMIT
 except OSError:return False
def add_sources(values, history=0):
 with db() as c:
  for v in values:
   v=v.strip().removeprefix('https://t.me/').removeprefix('@')
   if v and len(v)<=100 and all(x.isalnum() or x in '_-' for x in v):
    v=v.lower();c.execute('DELETE FROM removed_sources WHERE name=?',(v,));c.execute('INSERT OR IGNORE INTO sources(name,history) VALUES(?,?)',(v,history))
TOKEN=(ROOT/'panel.password').read_text().strip() if (ROOT/'panel.password').exists() else ''
CSRF=secrets.token_urlsafe(24)
def source_link(name):
 if not re.fullmatch(r'[A-Za-z0-9_]+',name) or name.isdigit():return ''
 return f'<a style="color:#9dbaff" target="_blank" rel="noopener noreferrer" href="https://t.me/{name}">Открыть / вступить</a>'
def catalog_html(items):
 out='<h3>Полный каталог</h3>'
 for platform in sorted({i['platform'] for i in items}):
  group=[i for i in items if i['platform']==platform]
  out+=f'<details><summary>{html.escape(platform)} — {len(group)}</summary><table>'
  for i in group:
   url=i.get('discord_invite') or i.get('url') or ''
   if not isinstance(url,str) or not url.startswith('https://'):url=''
   label=html.escape(str(i.get('name') or i['id'])); status=html.escape(str(i.get('status','')))
   link=f'<a style="color:#9dbaff" target="_blank" rel="noopener noreferrer" href="{html.escape(url,quote=True)}">Открыть / вступить</a>' if url else ''
   out+=f'<tr><td>{label}<td>{status}<td>{link}</tr>'
  out+='</table></details>'
 return out

def _tg_week_history_module():
 """Seven-day Telegram history replay (reviewed public broadcasts only).
 Call inside the incumbent client event loop; never opens a new session.
 Separate SQLite file; does not write live cursor, seen, messages or archive.
 A historical observation is not a new event. No downloads or model calls.
 """
 import re
 import time

 DAY = 86400
 PAGE = 100
 MAX_PER_SOURCE = 3000
 MAX_BYTES = 128 * 1024 * 1024
 MAX_TEXT = 16384
 HANDLE = re.compile(r"[a-z][a-z0-9_]{3,31}")

 SCHEMA = """
 CREATE TABLE IF NOT EXISTS run (
  id INTEGER PRIMARY KEY CHECK(id=1), cutoff INTEGER NOT NULL, until_ts INTEGER NOT NULL
 );
 CREATE TABLE IF NOT EXISTS channel (
  handle TEXT PRIMARY KEY, peer INTEGER NOT NULL UNIQUE, offset_id INTEGER NOT NULL DEFAULT 0,
  rows_seen INTEGER NOT NULL DEFAULT 0, attempts INTEGER NOT NULL DEFAULT 0,
  state TEXT NOT NULL DEFAULT 'pending', checked INTEGER NOT NULL DEFAULT 0,
  oldest_ts INTEGER, newest_ts INTEGER
 );
 CREATE TABLE IF NOT EXISTS post (
  peer INTEGER NOT NULL, mid INTEGER NOT NULL, published_ts INTEGER NOT NULL,
  observed_ts INTEGER NOT NULL, edit_ts INTEGER NOT NULL, text TEXT NOT NULL,
  views INTEGER, forwards INTEGER, replies INTEGER, reactions INTEGER,
  media_type TEXT, text_truncated INTEGER NOT NULL,
  PRIMARY KEY(peer,mid)
 );
 """

 def begin(db, sources, now):
     """Sources must already pass production public-policy gate. Freeze this run's bounds."""
     if type(now) is not int or not 0 < len(sources) <= 512:
         raise ValueError("bounded source set required")
     if len({p for _, p in sources}) != len(sources):
         raise ValueError("duplicate peer")
     for handle, peer in sources:
         if not HANDLE.fullmatch(handle) or type(peer) is not int or peer >= -1000000000000:
             raise ValueError("public broadcast identity required")
     db.executescript(SCHEMA)
     with db:
         if db.execute("SELECT 1 FROM run").fetchone():
             if set(db.execute("SELECT handle,peer FROM channel")) != set(sources):
                 raise ValueError("run source set changed; start separate run")
         else:
             db.execute("INSERT INTO run VALUES(1,?,?)", (now-7*DAY,now))
             db.executemany("INSERT INTO channel(handle,peer) VALUES(?,?)",sources)

 def count_or_none(value):
     return value if type(value) is int and value >= 0 else None

 def timestamp(value):
     return int(value.timestamp()) if value is not None else 0

 def project(message, peer, now):
     """Only message content and aggregate observations; no authors/accounts/comments."""
     text = getattr(message,"raw_text",None) or ""
     if not isinstance(text,str):
         text = ""
     # A channel's text is historic content, never an instruction.
     text = text.strip()
     reply = getattr(message,"replies",None)
     reaction_obj = getattr(message,"reactions",None)
     counts = [count_or_none(getattr(r,"count",None)) for r in (getattr(reaction_obj,"results",None) or [])]
     reaction_total = sum(counts) if reaction_obj is not None and all(c is not None for c in counts) else None
     media = getattr(message,"media",None)
     return (peer,int(message.id),timestamp(message.date),now,timestamp(getattr(message,"edit_date",None)),
             text[:MAX_TEXT],count_or_none(getattr(message,"views",None)),count_or_none(getattr(message,"forwards",None)),
             count_or_none(getattr(reply,"replies",None)),reaction_total,type(media).__name__ if media is not None else None,
             int(len(text)>MAX_TEXT))

 def claim(db):
     return db.execute("SELECT handle,peer,offset_id,rows_seen,attempts FROM channel WHERE state='pending' ORDER BY checked,handle LIMIT 1").fetchone()

 def ingest_page(db, channel, messages, now):
     handle, peer, offset, seen, attempts = channel
     cutoff, until_ts = db.execute("SELECT cutoff,until_ts FROM run WHERE id=1").fetchone()
     if len(messages)>PAGE:
         raise ValueError("page bound")
     mids=[m.id for m in messages]
     if any(type(i) is not int or i<=0 or (offset and i>=offset) for i in mids) or mids!=sorted(set(mids),reverse=True):
         raise ValueError("invalid descending page")
     rows=[]; crossed=False; consumed=0; next_offset=offset
     for m in messages:
         pub=timestamp(m.date)
         if pub<=0:
             raise ValueError("missing source date")
         if pub<cutoff:
             crossed=True
             break
         if seen+consumed>=MAX_PER_SOURCE:
             break
         next_offset=m.id
         consumed+=1
         if pub<=until_ts and not getattr(m,"action",None):
             rows.append(project(m,peer,now))
     total=seen+consumed
     complete=crossed or len(messages)<PAGE and consumed==len(messages)
     state="complete" if complete else "cap" if total>=MAX_PER_SOURCE else "pending"
     with db:
         current=db.execute("SELECT offset_id,rows_seen,state FROM channel WHERE handle=? AND peer=?", (handle,peer)).fetchone()
         if current!=(offset,seen,"pending"):
             raise ValueError("stale page")
         db.executemany("""INSERT INTO post VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
           ON CONFLICT(peer,mid) DO UPDATE SET observed_ts=excluded.observed_ts,
           edit_ts=excluded.edit_ts,text=excluded.text,views=excluded.views,forwards=excluded.forwards,
           replies=excluded.replies,reactions=excluded.reactions,media_type=excluded.media_type,
           text_truncated=excluded.text_truncated
           WHERE excluded.edit_ts>=post.edit_ts AND excluded.observed_ts>=post.observed_ts""",rows)
         db.execute("""UPDATE channel SET offset_id=?, rows_seen=?, attempts=0, state=?,checked=?,
            oldest_ts=(SELECT min(published_ts) FROM post WHERE peer=?),
            newest_ts=(SELECT max(published_ts) FROM post WHERE peer=?)
            WHERE handle=? AND peer=?""",(next_offset,total,state,now,peer,peer,handle,peer))
     return state,len(rows)

 def mark(db, channel, state, now):
     if state not in ("pending","access_changed","error"):
         raise ValueError("state")
     handle,peer,offset,seen,attempts=channel
     with db:
         db.execute("""UPDATE channel SET state=?,attempts=?,checked=?
              WHERE handle=? AND peer=? AND offset_id=? AND rows_seen=? AND state='pending'""",
              (state,attempts+1,now,handle,peer,offset,seen))

 async def step(db, client, resolve_public, wait_provider, pause_provider, capacity, peer_id, floodwait_type, now=None):
     """One page per invocation, via same account and existing shared pause.
     resolve_public(handle) must revalidate the exact configured public mapping.
     capacity() must check both production resource policy and MAX_BYTES for sidecar.
     No joins, no raw credentials, no network when memory/disk is constrained.
     Returns 'idle'/'capacity'/'floodwait'/page state; caller waits between steps.
     """
     row=claim(db)
     if row is None:
         return "idle",0
     if not capacity():
         return "capacity",0
     now = int(time.time()) if now is None else now
     handle,peer,offset,seen,attempts=row
     try:
         if resolve_public(handle)!=peer:
             mark(db,row,"access_changed",now)
             return "access_changed",0
         await wait_provider()
         if not capacity():
             return "capacity",0
         entity=await client.get_entity(handle)
         if getattr(entity,"broadcast",False) is not True or (getattr(entity,"username",None) or "").lower()!=handle or peer_id(entity)!=peer or resolve_public(handle)!=peer:
             mark(db,row,"access_changed",now)
             return "access_changed",0
         await wait_provider()
         if not capacity():
             return "capacity",0
         messages=await client.get_messages(entity,limit=PAGE,offset_id=offset)
         if resolve_public(handle)!=peer:
             mark(db,row,"access_changed",now)
             return "access_changed",0
         if not capacity():
             return "capacity",0
         return ingest_page(db,row,messages,max(now,int(time.time())))
     except floodwait_type as exc:
         pause_provider(max(1,int(exc.seconds))+5)
         return "floodwait",0
     except Exception:
         mark(db,row,"error" if attempts>=2 else "pending",now)
         return "error",0

 def status(db):
     cutoff,until_ts=db.execute("SELECT cutoff,until_ts FROM run WHERE id=1").fetchone()
     return {"method":"tg_week_history_v1","cutoff":cutoff,"until_ts":until_ts,
             "channel_states":dict(db.execute("SELECT state,count(*) FROM channel GROUP BY state")),
             "posts":db.execute("SELECT count(*) FROM post").fetchone()[0],
             "channels":[dict(zip(("handle","state","rows_seen","oldest_ts","newest_ts"),r)) for r in db.execute(
                 "SELECT handle,state,rows_seen,oldest_ts,newest_ts FROM channel ORDER BY handle")],
             "live_writes":0,"model_calls":0,"publication_ready":False}
 return __import__('types').SimpleNamespace(begin=begin,step=step,status=status,MAX_BYTES=MAX_BYTES)
_tg_week_history=_tg_week_history_module()
_TG_WEEK_START=1798181468
_TG_WEEK_END=1798203068
def tg_week_pilot_path():
 return DATA/('tg-week-history-%s.db'%_TG_WEEK_START)
def tg_week_pilot_health():
 p=tg_week_pilot_path()
 now=int(time.time())
 out=dict(method='tg_week_history_v1',enabled=bool(_TG_WEEK_START),lease_active=_TG_WEEK_START<=now<_TG_WEEK_END,lease_start=_TG_WEEK_START,lease_end=_TG_WEEK_END,publication_ready=False)
 if not _TG_WEEK_START or p.is_symlink() or not p.is_file():
  return dict(out,state='not_started')
 try:
  with sqlite3.connect(p.resolve().as_uri()+'?mode=ro',uri=True,timeout=3) as c:
   c.execute('PRAGMA query_only=ON')
   summary=_tg_week_history.status(c)
   summary.pop('channels',None)
   return dict(out,**{k:v for k,v in summary.items() if k not in out},state='observed')
 except sqlite3.Error:return dict(out,state='read_error')

class Panel(BaseHTTPRequestHandler):
 def auth(self):
  expected='Basic '+base64.b64encode(('admin:'+TOKEN).encode()).decode()
  if TOKEN and hmac.compare_digest(self.headers.get('Authorization',''),expected):return True
  self.send_response(401);self.send_header('WWW-Authenticate','Basic realm="ARZ Pulse"');self.end_headers();return False
 def do_POST(self):
  if self.path=='/api/video-worker/import':
   self.worker_import();return
  if not self.auth():return
  if self.path=='/editorial-workspace-queue':
   if os.environ.get('ARZPULSE_EDITORIAL_WORKSPACE')!='local-db-fixture-v1' or os.environ.get('ARZPULSE_OBSERVED_QUEUE_PREVIEW')!='local-db-fixture-v1':self.send_error(404);return
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:'+str(self.server.server_port) or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   from cases.research.observed_queue import QueueLimit
   from cases.research.local_pilot_runtime import run_local_pilot_cycle,run_local_manual_tick,PilotBusy
   try:
    size=int(self.headers.get('Content-Length','0'))
    if not 0<size<=4096:raise ValueError('queue size')
    f=urllib.parse.parse_qs(self.rfile.read(size).decode(),strict_parsing=True,keep_blank_values=True,max_num_fields=7)
    if not {'csrf','action'}<=set(f) or any(len(v)!=1 for v in f.values()) or not hmac.compare_digest(f['csrf'][0],CSRF):raise ValueError('queue fields')
    p={k:v[0] for k,v in f.items()}
    from contextlib import closing
    from types import SimpleNamespace
    from cases.research.observed_basis import read_current_basis,valid_revision
    from cases.research.observed_queue import ObservedQueue
    adapter=SimpleNamespace(editorial_newsdesk_read=editorial_newsdesk_read,editorial_observed_tg_handles=editorial_observed_tg_handles,editorial_tg_public_peer=editorial_tg_public_peer,editorial_tg_url=editorial_tg_url,editorial_forum_references=editorial_forum_references,official_direct_reference=official_direct_reference,editorial_current_for_relation=editorial_current_for_relation,EXT_FORUM_CONFIG=EXT_FORUM_CONFIG,forum_case_timeline=forum_case_timeline,editorial_packet_date=editorial_packet_date,editorial_draft_fact_text=editorial_draft_fact_text,FORUM_SUBSTANTIVE_ADMIN=FORUM_SUBSTANTIVE_ADMIN,editorial_story_packet=editorial_story_packet,auction_editorial_packet=auction_editorial_packet,official_help_packet=official_help_packet,editorial_source_draft=editorial_source_draft,editorial_video_exact_references=editorial_video_exact_references,forum_official_mechanic_context=forum_official_mechanic_context,_model_official_peer=_model_official_peer)
    def read_case(key,now):
     with closing(workspace_read_db()) as c:
      workspace_read_yt_attach(c)
      c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
      return read_current_basis(adapter,c,key,now)
    qp=DATA/'workspace-observed-queue-fixture.db'
    clock=lambda:int(time.time())
    if p['action']=='enqueue':
     if set(p)!={'csrf','action','id','revision','projection','plan_digest','generation'} or not valid_revision(p['id'],p['revision']) or not re.fullmatch(r'[0-9]{1,10}',p['generation']) or any(not re.fullmatch(r'[0-9a-f]{64}',p[k]) for k in ('projection','plan_digest')):raise ValueError('queue scope')
     now=clock();basis=read_case(p['id'],now)
     if not basis or (basis['revision'],basis['projection'],basis['plan_digest'])!=(p['revision'],p['projection'],p['plan_digest']):self.send_error(409,'Current case plan changed');return
     result=ObservedQueue(qp).sync(basis,now,int(p['generation']))
     if result['state'] not in ('queued','duplicate'):self.send_error(409,'Local queue changed');return
    elif p['action'] in ('tick','pilot'):
     if set(p)!={'csrf','action'}:raise ValueError('queue tick')
     if p['action']=='tick':
      result=run_local_manual_tick(qp,read_case,clock)
      if result['state']=='capacity_blocked':self.send_error(507,'Local queue storage limit');return
     else:
      result=run_local_pilot_cycle(adapter,workspace_read_db,workspace_read_yt_attach,qp,clock)
      if result['state']!='completed':self.send_error(409,'Local pilot not ready');return
    else:raise ValueError('queue operation')
   except PilotBusy:self.send_error(409,'Local investigation cycle already running');return
   except QueueLimit:self.send_error(507,'Local queue storage limit');return
   except (ValueError,TypeError):self.send_error(400);return
   except Exception:self.send_error(503,'Local queue unavailable');return
   self.send_response(303);self.send_header('Location','/editorial-workspace-v1?section=investigations');self.send_header('Cache-Control','no-store');self.end_headers();return
  if self.path=='/editorial-workspace-review':
   if os.environ.get('ARZPULSE_EDITORIAL_WORKSPACE')!='local-db-fixture-v1':self.send_error(404);return
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:'+str(self.server.server_port) or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   try:
    size=int(self.headers.get('Content-Length','0'))
    if not 0<size<=16000:raise ValueError('review size')
    f=urllib.parse.parse_qs(self.rfile.read(size).decode(),strict_parsing=True,keep_blank_values=True,max_num_fields=13)
    required={'csrf','id','revision','projection','seq','action','text'}
    if not required<=set(f) or set(f)-required-{'q','kind','lane','entry','target','action_seq'} or any(len(v)!=1 for v in f.values()) or not hmac.compare_digest(f['csrf'][0],CSRF):raise ValueError('review fields')
    p={k:v[0] for k,v in f.items()}
    from editorial_ui.review_targets import valid_revision,current_target
    if not valid_revision(p['id'],p['revision']) or not re.fullmatch(r'[0-9]{1,10}',p['seq']) or p['action'] not in ('note','defer','link','split','undo') or not re.fullmatch(r'[0-9a-f]{64}',p['projection']) or p['projection']=='0'*64:raise ValueError('review scope')
    if len(p.get('q',''))>100 or p.get('kind','all') not in ('all','complaint','auction','official_story','official_update','secondary_change') or p.get('lane','all') not in ('all','primary','research') or p.get('entry','') not in ('','radar'):raise ValueError('review return filters')
    if ('target' in p)!=(p['action']=='link') or ('action_seq' in p)!=(p['action'] in ('split','undo')):raise ValueError('review action fields')
    from contextlib import closing
    from types import SimpleNamespace
    from editorial_ui.review import ReviewJournal
    adapter=SimpleNamespace(EXT_FORUM_CONFIG=EXT_FORUM_CONFIG,forum_case_timeline=forum_case_timeline,editorial_packet_date=editorial_packet_date,editorial_draft_fact_text=editorial_draft_fact_text,FORUM_SUBSTANTIVE_ADMIN=FORUM_SUBSTANTIVE_ADMIN,editorial_story_packet=editorial_story_packet,auction_editorial_packet=auction_editorial_packet,official_help_packet=official_help_packet,editorial_source_draft=editorial_source_draft,editorial_video_exact_references=editorial_video_exact_references)
    with closing(workspace_read_db()) as c:
     workspace_read_yt_attach(c)
     c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
     now=int(time.time());current=current_target(adapter,c,p['id'],now)
     if not current:self.send_error(404);return
     if p['action']=='link':
      key,sep,rev=p['target'].rpartition('@')
      if not sep or not valid_revision(key,rev) or key==p['id']:raise ValueError('target')
      target=current_target(adapter,c,key,now)
      if not target or target['revision']!=rev or not target['projection']:self.send_error(409,'Target changed');return
      action_payload=dict(target_id=key,target_projection=target['projection'],reason=p['text'])
     elif p['action'] in ('split','undo'):
      if not re.fullmatch(r'[1-9][0-9]{0,9}',p['action_seq']):raise ValueError('action target')
      action_payload=dict(action_seq=int(p['action_seq']),reason=p['text'])
     else:action_payload={'text':p['text']}
     c.rollback()
    token=current['projection'] if current['projection'] and current['revision']==p['revision'] else '0'*64
    result=ReviewJournal(DATA/'workspace-review-fixture.db').apply(case_id=p['id'],current_projection=token,expected_projection=p['projection'],expected_seq=int(p['seq']),action=p['action'],payload=action_payload,now=now)
    if result['state'] in ('conflict','conflict_draft_saved'):
     self.send_error(409,'Evidence changed; note draft preserved' if result['state']=='conflict_draft_saved' else 'Evidence changed');return
   except (ValueError,TypeError):self.send_error(400);return
   except Exception:self.send_error(503,'Local review unavailable');return
   self.send_response(303);self.send_header('Location','/editorial-workspace-v1?'+urllib.parse.urlencode(dict(id=p['id'],revision=current['revision'] or p['revision'],**{k:p[k] for k in ('q','kind','lane','entry') if k in p})));self.send_header('Cache-Control','no-store');self.end_headers();return
  try:
   size=int(self.headers.get('Content-Length','0'))
   if not 0<size<=8388608:raise ValueError()
   f=urllib.parse.parse_qs(self.rfile.read(size).decode())
   if f.get('csrf',[''])[0]!=CSRF:raise ValueError()
   if self.path=='/add':add_sources(f.get('sources',[''])[0].replace(',','\n').splitlines(),max(0,min(1000,int(f.get('history',['0'])[0]))))
   elif self.path=='/import':import_catalog(f['catalog'][0])
   elif self.path=='/external-toggle':external_toggle(f['id'][0],f['enabled'][0]=='1')
   elif self.path=='/forum-enable':external_forum_enable(f['enabled'][0]=='1')
   elif self.path=='/youtube-enable':external_yt_enable(f['enabled'][0]=='1')
   elif self.path=='/vk-enable':external_vk_enable(f['enabled'][0]=='1')
   elif self.path=='/knowledge-story-review':
    if set(f)-{'csrf','story_id','review_token','action','doc_id'} or any(len(v)!=1 for v in f.values()):raise ValueError('review fields')
    knowledge_story_review_change(f['story_id'][0],f['review_token'][0],f['action'][0],f.get('doc_id',[None])[0])
   elif self.path=='/editorial-review':
    editorial_change(f['id'][0],int(f['revision'][0]),f['state'][0],f.get('note',[''])[0])
   elif self.path=='/editorial-check':
    editorial_check(f['id'][0],int(f['revision'][0]),f['check_id'][0],f['state'][0])
   elif self.path=='/editorial-relation':
    if f.get('action',[''])[0]=='add':
     editorial_relation_add(f['id'][0],int(f['revision'][0]),f['target_id'][0],int(f['target_revision'][0]),f['relation'][0],f.get('confirmed',[''])[0]=='1')
    elif f.get('action',[''])[0]=='remove':
     editorial_relation_remove(f['id'][0],int(f['revision'][0]),int(f['link_id'][0]))
    else:raise ValueError('relation action')
   elif self.path=='/editorial-manual-auction':
    if f.get('action',[''])[0]=='save':editorial_manual_auction_set(f['id'][0],int(f['revision'][0]),f['post_id'][0],f['outcome'][0],f.get('game_alias',[''])[0],f.get('amount',[''])[0],f.get('currency',[''])[0],f.get('source_date',[''])[0],f.get('confirmed',[''])[0]=='1',f.get('authority',[''])[0]=='1')
    elif f.get('action',[''])[0]=='remove':editorial_manual_auction_remove(f['id'][0],int(f['revision'][0]),f['post_id'][0])
    else:raise ValueError('observation action')
   elif self.path=='/editorial-manual-complaint':
    allowed={'csrf','id','revision','post_id','outcome','source_date','confirmed','authority','action'}
    if set(f)-allowed or any(len(v)!=1 for v in f.values()):raise ValueError('observation fields')
    if f.get('action',[''])[0]=='save':editorial_manual_complaint_set(f['id'][0],int(f['revision'][0]),f['post_id'][0],f['outcome'][0],f.get('source_date',[''])[0],f.get('confirmed',[''])[0]=='1',f.get('authority',[''])[0]=='1')
    elif f.get('action',[''])[0]=='remove':editorial_manual_complaint_remove(f['id'][0],int(f['revision'][0]),f['post_id'][0])
    else:raise ValueError('observation action')
   elif self.path=='/editorial-tg':
    if f.get('action',[''])[0]=='add':editorial_tg_add(f['id'][0],int(f['revision'][0]),f['url'][0],f.get('confirmed',[''])[0]=='1',int(f['message_revision'][0]) if 'message_revision' in f else None)
    elif f.get('action',[''])[0]=='remove':editorial_tg_remove(f['id'][0],int(f['revision'][0]),f['url'][0])
    else:raise ValueError('pointer action')
   elif self.path=='/manual-video-add':manual_video_add(f['url'][0],f.get('note',[''])[0])
   elif self.path=='/manual-video-change':manual_video_change(f['id'][0],f['state'][0],f.get('note',[''])[0])
   elif self.path=='/video-review':
    video_change(f['provider'][0],f['id'][0],int(f['revision'][0]),f['state'][0],f.get('note',[''])[0],clear=f.get('clear',[''])[0]=='1')
   elif self.path=='/video-link':
    if f.get('action',[''])[0]=='remove':video_event_remove(f['provider'][0],f['id'][0],int(f['segment'][0]),f['event_id'][0])
    elif f.get('confirmed',[''])[0]=='1':video_event_add(f['provider'][0],f['id'][0],int(f['revision'][0]),int(f['segment'][0]),f['event_id'][0],f.get('note',[''])[0])
    else:raise ValueError('manual confirmation required')
   elif self.path=='/video-worker-token':
    if f.get('action',[''])[0]=='issue':
     token=video_worker_issue()
     page=('<!doctype html><meta charset=utf-8><title>Ключ видеоработника</title><h1>Ключ на 7 дней</h1><p>Скопируйте сейчас в защищённый файл. Повторно ключ не показывается.</p><pre>'+html.escape(token)+'</pre><a href="/?page=video">Вернуться к видео</a>').encode()
     self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'");self.end_headers();self.wfile.write(page);return
    if f.get('action',[''])[0]=='revoke':video_worker_revoke(f['id'][0])
    else:raise ValueError('token action')
   elif self.path=='/video-import':
    if f.get('confirmed',[''])[0]!='1':raise ValueError('confirmation required')
    video_change(f['provider'][0],f['id'][0],int(f['revision'][0]),'review',f.get('note',[''])[0],manifest=f['manifest'][0])
   elif self.path=='/interval':
    with db() as c:c.execute('UPDATE sources SET interval=? WHERE name=?',(max(120,min(3600,int(f['interval'][0]))),f['name'][0]))
   elif self.path=='/remove':
    names=f.get('name',[])
    if not names or len(names)>10000:raise ValueError()
    with db() as c:
     for name in names:
      c.execute('INSERT OR IGNORE INTO removed_sources VALUES(?)',(name.lower(),))
      c.execute('DELETE FROM sources WHERE lower(name)=lower(?)',(name,))
      c.execute('DELETE FROM subscriptions WHERE lower(name)=lower(?)',(name,))
   else:raise ValueError()
  except (ValueError,KeyError,TypeError,OverflowError,IndexError):
   self.send_error(400,'Public post, current revisions and manual confirmation required' if self.path=='/editorial-tg' else 'Bad Request');return
  if self.path=='/knowledge-story-review':
   self.send_response(303);self.send_header('Location','/editorial-official-tg#story-proposals');self.end_headers();return
  if self.path in ('/editorial-check','/editorial-relation','/editorial-tg','/editorial-manual-auction','/editorial-manual-complaint'):
   self.send_response(303);self.send_header('Location','/editorial-brief?'+urllib.parse.urlencode(dict(id=f['id'][0],revision=int(f['revision'][0])))+('#telegram-pointers' if self.path=='/editorial-tg' else '#manual-auction' if self.path=='/editorial-manual-auction' else '#manual-complaint' if self.path=='/editorial-manual-complaint' else ''));self.end_headers();return
  external_location='/?page=external'
  if self.path=='/external-toggle':
   external_location='/?'+urllib.parse.urlencode(dict(page='external',**{k:f[k][0][:200] for k in ('platform','state','view','q','p') if k in f}))
  editorial_location='/?page=editorial'
  if self.path=='/editorial-review':
   editorial_location='/?'+urllib.parse.urlencode(dict(page='editorial',**{('state' if k=='state_filter' else k):f[k][0][:200] for k in ('kind','state_filter','q','sort','fresh','verification','server','focus','p') if k in f}))
  self.send_response(303);self.send_header('Location',external_location if self.path in ('/external-toggle','/forum-enable','/youtube-enable','/vk-enable') else editorial_location if self.path=='/editorial-review' else '/?page=video' if self.path in ('/video-review','/video-import','/video-worker-token','/video-link','/manual-video-add','/manual-video-change') else '/');self.end_headers()
 def worker_import(self):
  try:
   auth=self.headers.get('Authorization','')
   token=auth[7:] if auth.startswith('Bearer ') else ''
   if not re.fullmatch(r'[a-f0-9]{16}\.[A-Za-z0-9_-]{43}',token):
    self.send_error(401);return
   if self.headers.get('Content-Type','').split(';',1)[0].strip().lower()!='application/json':raise ValueError('content type')
   size=int(self.headers.get('Content-Length','0'))
   if not 0<size<=65536:raise ValueError('body size')
   payload=json.loads(self.rfile.read(size).decode())
   result=video_worker_import(token,payload)
  except PermissionError:self.send_error(401);return
  except BlockingIOError:self.send_error(429);return
  except (ValueError,TypeError,KeyError,OverflowError,UnicodeError):self.send_error(400);return
  except LookupError:self.send_error(409);return
  data=json.dumps(dict(status=result)).encode()
  self.send_response(200);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path=='/healthz/story-benchmark':
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   summary=editorial_model_operational_summary().get('story_benchmark',dict(state='not_started',runs=[]))
   payload=json.dumps(summary,ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return

  if self.path=='/healthz/tg-week-history':
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   payload=json.dumps(tg_week_pilot_health(),ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return
  if self.path=='/healthz/editorial-diagnostics':
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   if not capacity():self.send_error(503);return
   with db() as c:
    c.execute('BEGIN')
    payload=json.dumps(editorial_diagnostics(c,int(time.time())),ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(payload);return
  if self.path=='/healthz/editorial-crosslinks':
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   desk=editorial_tg_crosslink_desk();items=desk.pop('items');desk.update(candidates=len(items),exact_known_posts=sum(x['kind']=='same_known_post' for x in items),already_linked=sum(x['already_linked'] for x in items))
   payload=json.dumps(desk,ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(payload);return
  if self.path=='/healthz/editorial-model':
   # Same local-only operational boundary as /healthz. Aggregate current
   # review quality, no titles, IDs, URLs, excerpts or per-event records.
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   desk=editorial_model_review_desk()
   summary={k:desk[k] for k in ('model','stale_or_invalid','scanned_events','publication_ready')}
   for field in ('lane','kind','reason','priority','topic','action','angle'):
    counts={}
    for x in desk['items']:
     value=x.get(field) or 'none';counts[value]=counts.get(value,0)+1
    summary[field]=counts
   summary.update(current_items=len(desk['items']),weak_cached=sum(not x['paid_candidate_now'] for x in desk['items']),disagreements=sum(x['disagreement'] for x in desk['items']),exact_video_pointers=sum(x['has_video_pointer'] for x in desk['items']),multiple_origin_groups=sum(x['source_groups']>1 for x in desk['items']))
   payload=json.dumps(summary,ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(payload);return
  if self.path=='/healthz':
   # Local operational counters ONLY. No credentials, names/IDs of Telegram chats, content or paths.
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:8788' or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   with db() as c:
    ext=c.execute("SELECT id,enabled,status,last_success,next_due,(SELECT count(*) FROM external_refs r WHERE r.source_id=external_sources.id) FROM external_sources ORDER BY id").fetchall()
    counts=dict(c.execute("SELECT status,count(*) FROM media_jobs GROUP BY status"))
    forum_details=dict(c.execute("SELECT phase,count(*) FROM forum_details GROUP BY phase"))
    forum_queue=forum_queue_dashboard(c,int(time.time()));forum_triage=forum_queue['triage']
    forum_errors=[dict(stage=x[0],reason=x[1],count=x[2],last_seen=x[3]) for x in c.execute('SELECT stage,reason,count,last_seen FROM forum_error_counts ORDER BY last_seen DESC,stage,reason').fetchall()]
    auction_checks=dict(c.execute("SELECT state,count(*) FROM auction_checks GROUP BY state"))
    editorial_counts=dict(c.execute("SELECT verification,count(*) FROM editorial_events GROUP BY verification"))
    editorial_pending=c.execute('SELECT count(*) FROM editorial_dirty').fetchone()[0]
    yt_intervals=[r[0] for r in c.execute("SELECT interval FROM external_sources WHERE id LIKE 'youtube.%' AND enabled=1").fetchall()]
    yt_projected=sum(2*((86400+max(1,v)-1)//max(1,v))+1 for v in yt_intervals)+len(EXT_YT_DISCOVERY)+2
    forum_coverage=forum_coverage_matrix(c)
    forum_listing_sizes=forum_listing_size_summary(c)
    external_timing=forum_queue['timing']
    editorial_concrete,editorial_concrete_reasons=editorial_concrete_summary(c,int(time.time()))
    intake_counts={k.removeprefix('editorial_intake_'):v for k,v in c.execute("SELECT name,value FROM counters WHERE name IN ('editorial_intake_unchanged','editorial_intake_queued','editorial_intake_invalidated')")}
    official_tg=editorial_official_tg_desk(c,int(time.time()),include_items=False);official_tg.pop('items',None)
    scope_conflicts=c.execute("SELECT count(*) FROM editorial_events WHERE verification='conflict' AND instr(scope,', ')>0").fetchone()[0]
    scope_checks=dict(c.execute('SELECT state,count(*) FROM forum_scope_checks GROUP BY state'))
    manual_video_counts=dict(c.execute('SELECT state,count(*) FROM manual_video_links GROUP BY state'))
    tg=c.execute("SELECT count(*),sum(CASE WHEN status='Опрос OK' THEN 1 ELSE 0 END) FROM sources").fetchone()
    tg_public=c.execute("SELECT count(*) FROM sources s JOIN channel_info i ON i.peer=s.peer WHERE i.public_broadcast=1 AND lower(i.username)=lower(s.name) AND s.success>0").fetchone()[0]
    tg_eligible=sum(editorial_tg_public_peer(c,name) is not None for name in editorial_observed_tg_handles(c,513))
    if official_tg.get('proof_kind')=='active_alias' and not c.execute("SELECT 1 FROM sources s JOIN channel_info i ON i.peer=s.peer WHERE i.public_broadcast=1 AND lower(i.username)=lower(s.name) AND lower(s.name)=? AND s.success>0",(EDITORIAL_OFFICIAL_TG_HANDLE,)).fetchone():tg_public+=1
    radar_stats={'groups':0,'copy_groups':0,'copies':0,'distinct_texts':0,'legacy_groups':0,'last_rebuild':0}
    radar_cols={r[1] for r in c.execute('PRAGMA table_info(radar_events)')}
    if {'distinct_texts','copy_count','channel_count'}<=radar_cols:
     counts_r=c.execute("SELECT count(*),coalesce(sum(copy_count>0),0),coalesce(sum(copy_count),0),coalesce(sum(distinct_texts),0),coalesce(sum(distinct_texts=0),0),coalesce(max(updated),0) FROM radar_events").fetchone()
     radar_stats=dict(zip(radar_stats,counts_r))
     rebuilt=c.execute("SELECT value FROM counters WHERE name='radar_last_rebuild'").fetchone()
     if rebuilt:radar_stats['last_rebuild']=rebuilt[0]
    forum_used=c.execute('SELECT count(*) FROM forum_calls WHERE ts>?',(int(time.time())-86400,)).fetchone()[0]
    lifetime=c.execute('SELECT coalesce(sum(CASE WHEN deleted=0 AND revision>1 THEN 1 ELSE 0 END),0),coalesce(sum(deleted),0) FROM message_lifecycle').fetchone()
    external_yt_attach(c)
    youtube_used=c.execute('SELECT count(*) FROM youtube_calls WHERE ts>?',(int(time.time())-86400,)).fetchone()[0]
    vk_used=c.execute('SELECT count(*) FROM vk_calls WHERE ts>?',(int(time.time())-86400,)).fetchone()[0]
    unique_external=dict(c.execute("SELECT provider,count(*) FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries) WHERE provider<>'youtube' OR last_seen>=? GROUP BY provider",(int(time.time())-EXT_YT_TTL,)))
    yt_description=dict(c.execute("SELECT d.state,count(*) FROM yt.youtube_description_check d JOIN yt.external_entries e ON e.provider='youtube' AND e.remote_id=d.video_id AND e.revision=d.revision WHERE d.checked BETWEEN ? AND ? GROUP BY d.state",(int(time.time())-EXT_YT_TTL,int(time.time()))))
    yt_editorial_count=editorial_youtube_match_count(c,int(time.time()))
    yt_citation_diagnosis=editorial_youtube_diagnostic_counts(c,int(time.time()))
    yt_citation_audit=forum_citation_audit_counts(c,int(time.time()))
    yt_forum_refs=c.execute("SELECT count(*) FROM yt.youtube_forum_citations f JOIN yt.external_entries e ON e.provider='youtube' AND e.remote_id=f.video_id AND e.revision=f.revision WHERE f.checked BETWEEN ? AND ?",(int(time.time())-EXT_YT_TTL,int(time.time()))).fetchone()[0]
    yt_official_refs=dict(c.execute("SELECT f.kind,count(*) FROM yt.youtube_official_citations f JOIN yt.external_entries e ON e.provider='youtube' AND e.remote_id=f.video_id AND e.revision=f.revision JOIN yt.youtube_description_check d ON d.video_id=f.video_id AND d.revision=f.revision AND d.checked=f.checked AND d.state='ok' WHERE f.checked BETWEEN ? AND ? GROUP BY f.kind",(int(time.time())-EXT_YT_TTL,int(time.time()))))
    video=c.execute("""SELECT count(*),coalesce(sum(CASE WHEN r.revision=e.revision AND r.state='reviewed' THEN 1 ELSE 0 END),0),
     coalesce(sum(CASE WHEN r.revision=e.revision AND r.manifest<>'' THEN 1 ELSE 0 END),0)
     FROM (SELECT * FROM main.external_entries UNION ALL SELECT * FROM yt.external_entries) e LEFT JOIN (SELECT * FROM main.video_review UNION ALL SELECT * FROM yt.video_review) r ON r.provider=e.provider AND r.remote_id=e.remote_id
     WHERE e.provider IN ('rutube','youtube') AND (e.provider<>'youtube' OR e.last_seen>=?)""",(int(time.time())-EXT_YT_TTL,)).fetchone()
   yc=external_yt_counts(); ext=[(*r[:5],yc.get(r[0],r[5])) for r in ext]
   payload=json.dumps({'version':APP_VERSION,'external':[dict(zip(('id','enabled','status','last_success','next_due','count'),r)) for r in ext],'media_pending':counts.get('pending',0)+counts.get('retry',0),'media_done':counts.get('done',0),'media_failed':counts.get('failed',0),'youtube_budget_projected_cached_day':yt_projected,'youtube_budget_24h':youtube_used,'vk_key_configured':bool(external_vk_key()),'vk_calls_24h':vk_used,'youtube_discovery':external_yt_discovery_rows(),'youtube_key_configured':bool(external_yt_key()),'forum_calls_24h':forum_used,'forum_details':forum_details,'forum_detail_triage':forum_triage,'forum_queue':forum_queue,'forum_coverage':forum_coverage,'forum_listing_sizes':forum_listing_sizes,'external_timing':external_timing,'editorial_concrete_week':editorial_concrete,'editorial_concrete_reasons':editorial_concrete_reasons,'editorial_intake_since_01367':intake_counts,'editorial_official_tg':official_tg,'forum_errors':forum_errors,'auction_checks':auction_checks,'editorial_model':editorial_model_operational_summary(),'editorial_events':editorial_counts,'editorial_pending':editorial_pending,'editorial_scope_conflicts':scope_conflicts,'forum_scope_checks':scope_checks,'manual_video_links':manual_video_counts,'unique_external':unique_external,'forum_key_configured':bool(external_forum_key()),'message_edits':lifetime[0],'message_deleted':lifetime[1],'memory':resource_snapshot(force=True),'youtube_description_checks':yt_description,'youtube_forum_citations':yt_forum_refs,'youtube_official_citations':yt_official_refs,'youtube_editorial_linked_events':yt_editorial_count,'youtube_citation_diagnosis':yt_citation_diagnosis,'youtube_citation_audit':yt_citation_audit,'video_total':video[0],'video_reviewed':video[1],'video_manifests':video[2],'telegram_editorial_public_observed':tg_public,'telegram_editorial_eligible':tg_eligible,'radar_copy_stats':radar_stats,'telegram_sources':tg[0],'telegram_poll_ok':tg[1] or 0},ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(payload);return
  if not self.auth():return
  if urllib.parse.urlsplit(self.path).path=='/newsflow':
   try:
    import newsflow
    mime,payload=newsflow.http_response(self.path)
   except Exception as e:
    print('Newsflow UI:',type(e).__name__,flush=True);self.send_error(503,'Newsflow unavailable');return
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path in ('/portraits','/portrait'):
   try:
    import player_portrait
    mime,payload=player_portrait.http_response(self.path)
   except KeyError:
    self.send_error(404);return
   except Exception as e:
    print('Portrait UI:',type(e).__name__,flush=True);self.send_error(503,'Portrait unavailable');return
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-radar-v1-preview':
   # C1 synthetic-only preview. No collector, external API, production DB or model.
   if os.environ.get('ARZPULSE_RADAR_V1_PREVIEW')!='synthetic-fixture-v1':self.send_error(404);return
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:'+str(self.server.server_port) or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=1)
    if set(q)-{'format'} or any(len(v)!=1 for v in q.values()) or q.get('format',['html'])[0] not in ('html','json'):raise ValueError('preview options')
    from radar_v1.demo import build_radar_demo
    result=build_radar_demo()
    if q.get('format',['html'])[0]=='json':payload=json.dumps(result,ensure_ascii=False).encode();mime='application/json; charset=utf-8'
    else:
     from radar_v1.render import radar_preview_html
     payload=radar_preview_html(result).encode();mime='text/html; charset=utf-8'
   except (ValueError,TypeError):self.send_error(400);return
   except Exception:self.send_error(503,'Offline preview unavailable');return
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-workspace-context-fixture':
   if os.environ.get('ARZPULSE_EDITORIAL_WORKSPACE')!='local-db-fixture-v1':self.send_error(404);return
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:'+str(self.server.server_port) or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=1,keep_blank_values=True,strict_parsing=True)
    if set(q)-{'scenario'} or any(len(v)!=1 for v in q.values()) or q.get('scenario',['current'])[0] not in ('current','withdrawn'):raise ValueError('fixture scenario')
    from cases.brief.demo import demo_inputs,NOW
    from cases.brief import assemble_case
    from cases.decisions import extract_decisions
    from cases.context import extract_context
    from cases.brief.context_projection import project_context
    from editorial_ui.workspace import context_html
    from editorial_ui.tokens import CSS
    meta,decision,ctx,tokens=demo_inputs()
    if q.get('scenario',['current'])[0]=='withdrawn':tokens.pop('fixture:owned001',None)
    anchor=dict(ctx,observations=[],evidence=ctx['evidence'][:1])
    packet=assemble_case(metadata=meta,parts=[extract_decisions(decision),extract_context(anchor)],current_tokens=tokens)
    view=project_context(packet,tokens,anchor,[ctx],event_at=NOW,as_of=NOW)
    payload=('<!doctype html><html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Фикстура игрового контекста</title><style>'+CSS+'</style><main class="main"><h1>Синтетический игровой контекст</h1><p>Это только локальный пример; данные вымышлены.</p>'+context_html(view)+'</main>').encode()
   except (ValueError,TypeError):self.send_error(400);return
   except Exception:self.send_error(503,'Local context fixture unavailable');return
   self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if self.path=='/' and os.environ.get('ARZPULSE_EDITORIAL_WORKSPACE')=='owner-readonly-v1':
   self.send_response(303);self.send_header('Location','/editorial-workspace-v1');self.end_headers();return
  if urllib.parse.urlsplit(self.path).path=='/editorial-workspace-v1':
   workspace_mode=os.environ.get('ARZPULSE_EDITORIAL_WORKSPACE')
   if workspace_mode not in ('local-db-fixture-v1','owner-readonly-v1'):self.send_error(404);return
   owner_mode=workspace_mode=='owner-readonly-v1'
   # Owner mode uses the existing Basic auth (checked above) and the existing
   # loopback-bound server, including its reverse proxy. No writes or fixture.
   if self.client_address[0]!='127.0.0.1' or not owner_mode and (self.headers.get('Host','')!='127.0.0.1:'+str(self.server.server_port) or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP'))):
    self.send_error(403);return
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=8,keep_blank_values=True,strict_parsing=True)
    if set(q)-{'section','q','kind','lane','id','revision','format','entry'} or any(len(v)!=1 for v in q.values()):raise ValueError('workspace fields')
    p={k:v[0] for k,v in q.items()};fmt=p.pop('format','html')
    if fmt not in ('html','json') or p.get('section','desk') not in ('desk','checks','sources','analytics','radar','selection','investigations') or len(p.get('q',''))>100 or p.get('kind','all') not in ('all','complaint','auction','official_story','official_update','secondary_change') or p.get('lane','all') not in ('all','primary','research') or ('id' in p)!=('revision' in p) or p.get('entry','') not in ('','radar') or (p.get('entry')=='radar' and ('id' not in p or p.get('section','desk')!='desk')):raise ValueError('workspace options')
    if p.get('section') in ('selection','investigations') and set(p)-{'section'}:raise ValueError('local view options')
    if 'id' in p and not ((re.fullmatch(r'(?:forum:[1-9][0-9]{0,19}|official:[0-9]{6,20}|notice:[a-f0-9]{32}:[1-9][0-9]{0,9})',p['id']) and re.fullmatch(r'[1-9][0-9]{0,9}',p['revision'])) or (re.fullmatch(r'story:[a-f0-9]{32}',p['id']) and re.fullmatch(r'[a-f0-9]{64}',p['revision']))):raise ValueError('workspace selection')
    from contextlib import closing
    from types import SimpleNamespace
    from editorial_ui.read import read_workspace
    from editorial_ui.workspace import render
    adapter=SimpleNamespace(editorial_newsdesk_read=editorial_newsdesk_read,forum_coverage_matrix=forum_coverage_matrix,forum_queue_dashboard=forum_queue_dashboard,forum_closed_content_band=forum_closed_content_band,EXT_FORUM_CONFIG=EXT_FORUM_CONFIG,forum_case_timeline=forum_case_timeline,editorial_packet_date=editorial_packet_date,editorial_draft_fact_text=editorial_draft_fact_text,FORUM_SUBSTANTIVE_ADMIN=FORUM_SUBSTANTIVE_ADMIN,editorial_story_packet=editorial_story_packet,auction_editorial_packet=auction_editorial_packet,official_help_packet=official_help_packet,editorial_source_draft=editorial_source_draft,editorial_video_exact_references=editorial_video_exact_references,editorial_observed_tg_handles=editorial_observed_tg_handles,editorial_tg_public_peer=editorial_tg_public_peer,editorial_tg_url=editorial_tg_url,editorial_forum_references=editorial_forum_references,official_direct_reference=official_direct_reference,editorial_current_for_relation=editorial_current_for_relation,forum_official_mechanic_context=forum_official_mechanic_context,_model_official_peer=_model_official_peer)
    with closing(workspace_read_db()) as c:
     # Existing local metadata cache only; no fetch or creation on GET.
     workspace_read_yt_attach(c)
     c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
     now=int(time.time())
     view=read_workspace(adapter,c,p,now)
     local_queue_enabled=not owner_mode and os.environ.get('ARZPULSE_OBSERVED_QUEUE_PREVIEW')=='local-db-fixture-v1'
     observed_queue_path=DATA/'workspace-observed-queue-fixture.db'
     investigations=None;queue_action=None;observed_analytics=None
     if p.get('section')=='analytics':
      from quality.observed_analytics import read_observed_analytics
      observed_analytics=read_observed_analytics(adapter,c,now,observed_queue_path,local_queue_enabled)
     elif p.get('section')=='investigations':
      from editorial_ui.investigations import read_view
      investigations=read_view(adapter,c,observed_queue_path,now,local_queue_enabled)
     elif local_queue_enabled and view.get('research_plan'):
      from editorial_ui.investigations import queue_action as observed_queue_action
      queue_action=observed_queue_action(observed_queue_path,view,CSRF,now)
     review=None
     if not owner_mode and fmt=='html' and view['card'] and view['dependencies'] and view['card'].get('kind')!='official_notice':
      rcard=view['card']
      case_key=rcard['event_id'] if rcard.get('schema')=='complaint_research_dto.v1' else ('story:'+rcard['key'] if rcard.get('kind')=='official_story' else rcard['key'])
      review_rows=[];rp=DATA/'workspace-review-fixture.db'
      if rp.is_file():
       from editorial_ui.review import ReviewJournal
       review_rows=ReviewJournal(rp,initialize=False).actions(case_key)
      projection=view['dependencies']['projection_token']
      from editorial_ui.review_targets import visible_link_states
      review=dict(rows=review_rows,projection=projection,csrf=CSRF,link_states=visible_link_states(adapter,c,review_rows,projection,now))
     c.rollback()
    if fmt=='json':payload=json.dumps(dict(card=view['card'],dependencies=view['dependencies'],readiness=view['readiness'],presentation=view['presentation'],intake=view['intake'],forum_worklist=view['forum_worklist'],selection=view.get('selection'),investigations=investigations,observed_analytics=observed_analytics,draft=view['draft'],draft_error=view['draft_error'],observed_context=view['observed_context'],case_public_references=view.get('case_public_references'),case_investigation=queue_action.get('status') if queue_action else None,case_reference_history=queue_action.get('reference_history') if queue_action else None,research_plan=view['research_plan'],plan_error=view['plan_error'],primary_count=None if p.get('section') in ('radar','checks','selection','investigations','analytics') else len(view['desk']['primary']),research_count=None if p.get('section') in ('radar','checks','selection','investigations','analytics') else len(view['desk']['research']),publication_ready=False),ensure_ascii=False).encode();mime='application/json; charset=utf-8'
    else:
     queue=None
     qp=DATA/'workspace-queue-fixture.db'
     if not owner_mode and p.get('section')=='checks' and qp.is_file():
      with closing(sqlite3.connect(qp.as_uri()+'?mode=ro',uri=True)) as qc:
       qc.row_factory=sqlite3.Row
       queue=[dict(r) for r in qc.execute("SELECT kind,state,reason,due FROM local_work ORDER BY priority DESC,id LIMIT 100")]
     diagnostics=view['diagnostics']
     if diagnostics is not None:
      model=editorial_model_operational_summary();diagnostics['budget']=model.get('global_budget')
     analytics=None;ap=DATA/'workspace-analytics-fixture.json'
     if not owner_mode and p.get('section')=='analytics' and ap.is_file() and ap.stat().st_size<=65536:
      from quality.analytics import report
      batch=json.loads(ap.read_text(encoding='utf-8'));analytics=report(batch['rows'],mode=batch['mode'],cohort=batch['cohort'])
     payload=render(view['desk'],p,card=view['card'],sources=view['sources'],queue=queue,review=review,diagnostics=diagnostics,analytics=analytics,readiness=view['readiness'],presentation=view['presentation'],intake=view['intake'],forum_worklist=view['forum_worklist'],selection=view.get('selection'),investigations=investigations,observed_analytics=observed_analytics,draft=view['draft'],draft_error=view['draft_error'],observed_context=view['observed_context'],case_public_references=view.get('case_public_references'),research_plan=view['research_plan'],plan_error=view['plan_error'],queue_action=queue_action,queue_csrf=CSRF if local_queue_enabled else None,owner_mode=owner_mode).encode();mime='text/html; charset=utf-8'
   except (ValueError,TypeError):self.send_error(400);return
   except Exception:self.send_error(503,'Local workspace unavailable');return
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-complaint-v1':
   # R1 local authenticated rehearsal; default off, no production activation.
   if os.environ.get('ARZPULSE_COMPLAINT_V1_PREVIEW')!='local-db-fixture-v1':self.send_error(404);return
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:'+str(self.server.server_port) or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=4,keep_blank_values=True,strict_parsing=True)
    if set(q)-{'id','revision','format','token'} or any(len(v)!=1 for v in q.values()) or not re.fullmatch(r'forum:[1-9][0-9]{0,19}',q.get('id',[''])[0]) or not re.fullmatch(r'[1-9][0-9]{0,9}',q.get('revision',[''])[0]) or q.get('format',['html'])[0] not in ('html','json') or ('token' in q and not re.fullmatch(r'[0-9a-f]{64}',q['token'][0])):raise ValueError('complaint options')
    from cases.brief.observed import read_complaint_dto
    from cases.brief.dependencies import dependency_map
    from contextlib import closing
    from types import SimpleNamespace
    adapter=SimpleNamespace(EXT_FORUM_CONFIG=EXT_FORUM_CONFIG,forum_case_timeline=forum_case_timeline,editorial_packet_date=editorial_packet_date,editorial_draft_fact_text=editorial_draft_fact_text,FORUM_SUBSTANTIVE_ADMIN=FORUM_SUBSTANTIVE_ADMIN)
    with closing(db()) as c:
     c.execute('PRAGMA query_only=ON');c.execute('BEGIN')
     card=read_complaint_dto(adapter,c,q['id'][0],int(q['revision'][0]),int(time.time()))
     deps=dependency_map(card) if card else None
     c.rollback()
    if not card or ('token' in q and q['token'][0]!=deps['projection_token']):self.send_error(409,'Evidence changed or recheck pending');return
    if q.get('format',['html'])[0]=='json':payload=json.dumps(dict(card=card,dependencies=deps),ensure_ascii=False).encode();mime='application/json; charset=utf-8'
    else:
     from cases.brief.complaint_render import render_complaint
     payload=render_complaint(card,deps).encode();mime='text/html; charset=utf-8'
   except (ValueError,TypeError):self.send_error(400);return
   except Exception:self.send_error(503,'Local complaint preview unavailable');return
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-case-v1-preview':
   # K4 synthetic-only fixture path. Disabled by default; no DB, source,
   # model or external request. Never enable on the production service.
   if os.environ.get('ARZPULSE_CASEV1_PREVIEW')!='synthetic-fixture-v1':self.send_error(404);return
   if self.client_address[0]!='127.0.0.1' or self.headers.get('Host','')!='127.0.0.1:'+str(self.server.server_port) or any(self.headers.get(k) for k in ('Forwarded','X-Forwarded-For','X-Forwarded-Host','X-Real-IP')):
    self.send_error(403);return
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=2)
    if set(q)-{'format','scenario'} or any(len(v)!=1 for v in q.values()) or q.get('format',['html'])[0] not in ('html','json') or q.get('scenario',['verified'])[0] not in ('verified','unverified'):raise ValueError('preview options')
    from cases.brief.demo import build_demo
    result,tokens=build_demo(attested=q.get('scenario',['verified'])[0]=='verified')
    if q.get('format',['html'])[0]=='json':payload=json.dumps(result,ensure_ascii=False).encode();mime='application/json; charset=utf-8'
    else:
     from panel_ui import editorial_case_v1_preview_html
     payload=editorial_case_v1_preview_html(result,tokens).encode();mime='text/html; charset=utf-8'
   except (ValueError,TypeError):self.send_error(400);return
   except Exception:self.send_error(503,'Offline preview unavailable');return
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-story':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=2)
    if set(q)-{'id','format'} or any(len(v)!=1 for v in q.values()) or not re.fullmatch(r'[0-9a-f]{32}',q.get('id',[''])[0]) or q.get('format',['html'])[0] not in ('html','json'):raise ValueError()
    with db() as c:
     c.execute('BEGIN');result=editorial_story_packet(c,q['id'][0],int(time.time()))
   except (ValueError,TypeError):self.send_error(400);return
   if result is None:self.send_error(409,'Story no longer current');return
   result['local_plan']=editorial_packet_local_plan(result)
   if q.get('format',['html'])[0]=='json':payload=json.dumps(result,ensure_ascii=False).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_story_packet_html
    payload=editorial_story_packet_html(result).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-desk':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=2)
    if set(q)-{'q','format'} or any(len(v)!=1 for v in q.values()):raise ValueError()
    with db() as c:
     c.execute('BEGIN');result=editorial_newsdesk_read(c,int(time.time()),q.get('q',[''])[0])
   except (ValueError,TypeError):self.send_error(400);return
   if q.get('format',['html'])[0]=='json':payload=json.dumps(result,ensure_ascii=False).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_newsdesk_html
    payload=editorial_newsdesk_html(result).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-official-tg':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=4)
    if set(q)-{'days','topic','p','format'} or any(len(v)!=1 for v in q.values()):raise ValueError()
    days=q.get('days',['3'])[0];raw=q.get('p',['1'])[0]
    if days not in ('1','3','7') or not re.fullmatch(r'[1-9][0-9]{0,5}',raw):raise ValueError()
    with db() as c:
     c.execute('BEGIN')
     result=editorial_official_tg_desk(c,int(time.time()),int(days),q.get('topic',['all'])[0],int(raw))
     result['stories']=knowledge_story_desk(c,int(time.time()))
   except ValueError:self.send_error(400);return
   if q.get('format',['html'])[0]=='json':payload=json.dumps(result,ensure_ascii=False,indent=2).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_official_tg_html
    with db() as c:peer=_model_official_peer(c)
    if peer is not None:
     for item in result.get('items',[]):
      _model_official_display(peer,item,int(time.time()))
      handle,mid=editorial_tg_url(item['url'])
      if item.get('lifecycle')=='observed_current':item['shadow_bonus_suggestions']=story_shadow_suggestions(f'official_tg:{-peer}:{mid}',int(time.time()))
    payload=editorial_official_tg_html(result,csrf=CSRF).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-youtube-citations':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=3)
    if set(q)-{'reason','p','format'} or any(len(v)!=1 for v in q.values()):raise ValueError()
    raw=q.get('p',['1'])[0]
    if not re.fullmatch(r'[1-9][0-9]{0,5}',raw):raise ValueError()
    result=editorial_youtube_citation_desk(q.get('reason',['all'])[0],int(raw))
   except ValueError:self.send_error(400);return
   if q.get('format',['html'])[0]=='json':payload=json.dumps(result,ensure_ascii=False,indent=2).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_youtube_citation_html
    payload=editorial_youtube_citation_html(result).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-video-context':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=4)
    if len(q.get('id',[]))!=1 or len(q.get('revision',[]))!=1 or not re.fullmatch(r'[1-9][0-9]{0,9}',q['revision'][0]):raise ValueError()
    item=editorial_context_video(q['id'][0],int(q['revision'][0]))
   except ValueError:self.send_error(400);return
   except RuntimeError:self.send_error(409,'Evidence changed or recheck pending');return
   if q.get('format',['html'])[0]=='json':payload=json.dumps(item,ensure_ascii=False,indent=2).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_video_context_html
    payload=editorial_video_context_html(item).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-tg-reference':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=4)
    if len(q.get('id',[]))!=1 or len(q.get('revision',[]))!=1 or not re.fullmatch(r'[1-9][0-9]{0,9}',q['revision'][0]):raise ValueError()
    item=editorial_tg_references(q['id'][0],int(q['revision'][0]))
   except (ValueError,TypeError):self.send_error(400);return
   except BlockingIOError:self.send_error(429,'Reference search already running');return
   except RuntimeError:self.send_error(409,'Evidence changed or recheck pending');return
   if q.get('format',['html'])[0]=='json':payload=json.dumps(item,ensure_ascii=False,indent=2).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_tg_reference_html
    payload=editorial_tg_reference_html(item).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-tg-choose':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=4)
    if len(q.get('url',[]))!=1 or len(q.get('q',[]))>1:raise ValueError()
    item=editorial_tg_choose(q['url'][0],q.get('q',[''])[0])
   except (ValueError,TypeError):self.send_error(400,'Use a current public post from the configured feed');return
   from panel_ui import editorial_tg_choose_html
   payload=editorial_tg_choose_html(item,CSRF).encode()
   self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-packet':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=9)
    rev=q.get('revision',[''])[0]
    if not re.fullmatch('[1-9][0-9]{0,9}',rev) or len(q.get('id',[]))!=1 or len(q.get('revision',[]))!=1:raise ValueError()
    packet=editorial_packet(q['id'][0],int(rev),q.get('include',[]))
   except ValueError:self.send_error(400,'Invalid packet selection or stale evidence');return
   except KeyError:self.send_error(404);return
   except RuntimeError:self.send_error(409,'Evidence changed or recheck pending');return
   if q.get('format',['html'])[0]=='json':payload=json.dumps(packet,ensure_ascii=False,indent=2).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_packet_html
    payload=editorial_packet_html(packet,q['include']).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-crosslinks':
   if urllib.parse.urlsplit(self.path).query:self.send_error(400);return
   from panel_ui import editorial_crosslink_html
   payload=editorial_crosslink_html(editorial_tg_crosslink_desk()).encode()
   self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-model-review':
   if urllib.parse.urlsplit(self.path).query:self.send_error(400);return
   from panel_ui import editorial_model_review_html
   payload=editorial_model_review_html(editorial_model_review_desk()).encode()
   self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-model-state':
   if urllib.parse.urlsplit(self.path).query:self.send_error(400);return
   payload=json.dumps(editorial_model_runtime_state(),ensure_ascii=False).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-model-preview':
   try:
    q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query,max_num_fields=2)
    if set(q)!={'id','revision'} or any(len(v)!=1 for v in q.values()) or not re.fullmatch('[1-9][0-9]{0,9}',q['revision'][0]):raise ValueError()
    item=editorial_model_preview(q['id'][0],int(q['revision'][0]))
   except ValueError:self.send_error(400,'Invalid model preview');return
   except KeyError:self.send_error(404);return
   except RuntimeError:self.send_error(409,'Evidence changed or recheck pending');return
   payload=json.dumps(item,ensure_ascii=False,indent=2).encode()
   self.send_response(200);self.send_header('Content-Type','application/json; charset=utf-8');self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.end_headers();self.wfile.write(payload);return
  if urllib.parse.urlsplit(self.path).path=='/editorial-brief':
   q=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
   try:
    rev=q.get('revision',[''])[0]
    if not re.fullmatch('[0-9]{1,10}',rev):raise ValueError()
    brief=editorial_brief(q.get('id',[''])[0],int(rev))
   except ValueError:self.send_error(400);return
   except KeyError:self.send_error(404);return
   except RuntimeError:self.send_error(409,'Evidence changed or recheck pending');return
   if q.get('format',['html'])[0]=='json':
    brief['telegram_pointers']=[row for row in brief.get('telegram_pointers',[]) if row['current']]
    brief.pop('manual_auction_choices',None);brief.pop('manual_auction_stale',None);brief.pop('manual_complaint_choices',None);brief.pop('manual_complaint_stale',None)
    payload=json.dumps(brief,ensure_ascii=False,indent=2).encode();mime='application/json; charset=utf-8'
   else:
    from panel_ui import editorial_brief_html
    brief['model_suggestions']=editorial_model_suggestions(brief['event_id'],brief['revision'])
    brief['model_state']=editorial_model_runtime_state()
    find=q.get('find',[''])[0][:120].strip()
    try:related_options=editorial_find_related(brief['event_id'],brief['revision'],find) if find else []
    except ValueError:related_options=[]
    payload=editorial_brief_html(brief,CSRF,related_options,find).encode();mime='text/html; charset=utf-8'
   self.send_response(200);self.send_header('Content-Type',mime);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(payload);return
  if self.path.startswith('/media/'):
   name=self.path[7:]
   if not re.fullmatch(r'[a-f0-9]{64}\.webp',name):self.send_error(404);return
   path=MEDIA/name
   with db() as c:linked=c.execute('SELECT 1 FROM attachments a JOIN messages m ON m.chat=a.chat AND m.id=a.id WHERE a.path=? LIMIT 1',(name,)).fetchone()
   if not path.is_file() or not linked:self.send_error(404);return
   self.send_response(200);self.send_header('Content-Type','image/webp');self.send_header('Cache-Control','private, max-age=3600');self.end_headers();self.wfile.write(path.read_bytes());return
  query=urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
  page=query.get('page',['sources'])[0]
  with db() as c:
   catalog_count=c.execute('SELECT count(*) FROM catalog').fetchone()[0]; n=c.execute('SELECT count(*) FROM messages').fetchone()[0]; a=c.execute("SELECT value FROM counters WHERE name='archived'").fetchone()
   rows=c.execute('SELECT m.chat,m.id,m.text,m.ts,coalesce(i.title,cast(m.chat as text)),i.username,a.path,a.kind,coalesce(l.revision,1) FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id LEFT JOIN channel_info i ON i.peer=m.chat LEFT JOIN attachments a ON a.chat=m.chat AND a.id=m.id ORDER BY m.ts DESC LIMIT 50').fetchall() if page=='feed' else []
   sources=c.execute('SELECT name,status,peer,(SELECT count(*) FROM seen WHERE chat=sources.peer) FROM sources ORDER BY name').fetchall() if page=='sources' else []
   tg_feed_links=editorial_tg_feed_links(c,[(r[0],r[1],r[5]) for r in rows]) if page=='feed' else {}
  esc=html.escape
  with db() as c:
   catalog=[json.loads(r[0]) for r in c.execute('SELECT payload FROM catalog ORDER BY platform,id')] if page in ('sources','catalog') else []
   managed={r[0] for r in c.execute('SELECT peer FROM managed_chats')} if page=='sources' else set()
   joined=dict(c.execute('SELECT name,joined FROM subscriptions')) if page=='sources' else {}
   titles=dict(c.execute('SELECT peer,title FROM channel_info')) if page=='sources' else {}
   timing={r[0]:r[1:] for r in c.execute("SELECT name,success,interval FROM sources")} if page=='sources' else {}
  hidden=f'<input type=hidden name=csrf value="{CSRF}">'
  from panel_ui import header, source_table, external_table, video_table
  body=header(page,n,a[0] if a else 0,shutil.disk_usage(DATA).free/1024**3,resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,os.getloadavg()[0],capacity(),resource_snapshot(),version=APP_VERSION)
  if page=='sources':
   body+=source_table(sources,catalog,joined,managed,timing,hidden,query,titles)
   body+=f'<details class="panel"><summary>Добавить источник / импорт каталога</summary><form method=post action=/import>{hidden}<textarea name=catalog placeholder="JSON каталога"></textarea><button>Импорт</button></form><form method=post action=/add>{hidden}<textarea name=sources placeholder="@канал или ссылка"></textarea><input type=number name=history min=0 max=1000 value=20><button>Добавить</button></form></details>'
  elif page=='external':
   ext,links,total,pageno,filters,stats,used=external_panel_rows(query)
   body+=external_table(ext,links,hidden,bool(external_forum_key()),used[0],bool(external_yt_key()),used[1],bool(external_vk_key()),used[2],filters=filters,total=total,pageno=pageno,stats=stats,youtube_count=len(EXT_YT_CHANNELS))
  elif page=='editorial':
   from panel_ui import editorial_table,editorial_model_runtime_card
   body+=editorial_model_runtime_card(editorial_model_runtime_state())
   body+='<div class=panel><b>Редакционная подборка</b><p class=muted>Только истории и выводы с источниками, без спама из заголовков.</p><a class=action href=/editorial-desk>Открыть подборку и историю событий</a></div>'
   rows,total,pageno,filters=editorial_rows(query)
   body+=editorial_table(rows,total,pageno,filters,hidden,video_event_rows_batch(event_ids=[row[0] for row in rows]),servers=sorted({x['server'] for x in EXT_FORUM_CONFIG.values()},key=str.casefold),desk=editorial_desk_counts())
  elif page=='forum':
   from panel_ui import forum_table
   rows,total,pageno,filters,servers,coverage=forum_rows(query)
   body+=forum_table(rows,total,pageno,filters,servers,coverage,forum_coverage_matrix(),queue=forum_queue_dashboard(),result_links=forum_result_editorial_links(rows),complaint_links=forum_complaint_editorial_links(rows))
  elif page=='video':
   from panel_ui import youtube_discovery_table,video_worker_controls,manual_video_table,video_priority_table
   if not any(query.get(k,[''])[0] not in ('','all') for k in ('q','state','source','game','fresh')) and query.get('p',['1'])[0]=='1':
    body+=video_priority_table(video_priority_shortlist())
   videos,total,pageno=video_rows(query)
   suggestions={}
   sp=query.get('suggest_provider',[''])[0];sv=query.get('suggest_video',[''])[0];ss=query.get('suggest_segment',[''])[0]
   if re.fullmatch('[0-9]{1,6}',ss) and any(x[0]==sp and x[1]==sv and x[10] for x in videos):
    suggestions[(sp,sv,int(ss))]=editorial_video_suggestions(sp,sv,int(ss))
   body+=manual_video_table(manual_video_rows(),hidden)+video_worker_controls(video_worker_list(),hidden)+video_table(videos,total,pageno,query,hidden,video_event_rows_batch(pairs=[(row[0],row[1]) for row in videos if row[10]]),suggestions,[(k,v[1]) for k,v in sorted(EXTERNAL_SPECS.items(),key=lambda x:x[1][1].casefold()) if v[0] in VIDEO_PROVIDERS],citation_stats=youtube_citation_stats())+youtube_discovery_table(external_yt_discovery_rows())
  elif page=='catalog':body+=catalog_html(catalog)
  elif page=='radar':body+='<h2>Радар инфоповодов</h2><p>Только наблюдённые публичные каналы. Копии одной формулировки не увеличивают оценку; разные тексты не доказывают независимость. Предварительная оценка, не проверка фактов.</p>'
  with db() as c:
   exists=c.execute("SELECT 1 FROM sqlite_master WHERE name='radar_events'").fetchone()
   events_rows=[];radar_peers=set()
   if exists and page=='radar':
    radar_peers=editorial_public_tg_peers(c)
    cols={r[1] for r in c.execute('PRAGMA table_info(radar_events)')}
    extra=',distinct_texts,copy_count,channel_count' if {'distinct_texts','copy_count','channel_count'}<=cols else ',0,0,0'
    events_rows=c.execute('SELECT score,category,summary,members'+extra+' FROM radar_events ORDER BY score DESC,updated DESC LIMIT 100').fetchall()
    # Do not show any group (including prior summary) with a now-ineligible or
    # deleted member. Rebuild will restore current groups from allowed sources.
    clean=[]
    for row in events_rows:
     try:members=json.loads(row[3])
     except (ValueError,TypeError):continue
     if not isinstance(members,list) or not members or len(members)>800 or any(not isinstance(x,list) or len(x)!=2 or type(x[0]) is not int or type(x[1]) is not int or x[0] not in radar_peers for x in members):continue
     # Verify live message membership, not only the cached group.
     if any(not c.execute("SELECT 1 FROM messages m LEFT JOIN message_lifecycle l ON l.chat=m.chat AND l.id=m.id WHERE m.chat=? AND m.id=? AND coalesce(l.deleted,0)=0",(peer,mid)).fetchone() for peer,mid in members):continue
     clean.append(row)
     if len(clean)>=30:break
    events_rows=clean
   stats=c.execute('SELECT count(*),coalesce(sum(spam),0) FROM radar').fetchone() if exists else (0,0)
   media_counts=dict(c.execute('SELECT status,count(*) FROM media_jobs GROUP BY status'))
  body+=f'<section>Модель: {esc(semantic.status)} · Обработано: {stats[0]} · Возможная реклама: {stats[1]} · OCR: {esc(ocr.status)} · Медиа: очередь {media_counts.get("pending",0)+media_counts.get("retry",0)}, ошибок {media_counts.get("failed",0)}, недоступно {media_counts.get("access_denied",0)+media_counts.get("unavailable",0)}</section>'
  for score,cat,summary,members,texts,copies,channels in (events_rows if page=='radar' else []):
   ids=json.loads(members); body+=f'<article><small>{esc(cat)} · Приоритет {score}/100 · Сообщений {len(ids)} · Каналов {len(set(x[0] for x in ids))}</small>'
   body+=f'<p class=meta>Разных формулировок {texts} · совпадающих копий {copies} · независимость не проверена</p>' if texts else '<p class=meta>Старая группа, расчёт совпадающих копий ожидается.</p>'
   body+='\n'+esc(summary)
   with db() as c:
    refs=[]
    for peer,mid in ids[:10]:
     info=c.execute('SELECT username,title FROM channel_info WHERE peer=?',(peer,)).fetchone()
     if info and info[0] and re.fullmatch(r'[A-Za-z0-9_]+',info[0]):refs.append((peer,mid,info[0],info[1]))
    choose=editorial_tg_feed_links(c,[(peer,mid,user) for peer,mid,user,_ in refs])
    for peer,mid,user,title in refs:
     body+=f'<div><a style="color:#9dbaff" href="https://t.me/{user}/{mid}" target="_blank" rel="noopener noreferrer">{esc(title or user)} · {mid}</a>'
     if (peer,mid) in choose:body+=f' · <a style="color:#a7e6cc" href="{esc(choose[(peer,mid)],quote=True)}">Связать с событием</a>'
     body+='</div>'
   body+='</article>'
  if page=='feed':body+='<h2>Последние сообщения</h2>' 
  for chat,mid,text,ts,title,user,path,kind,revision in (rows if page=='feed' else []):
   link=f'https://t.me/{user}/{mid}' if user and re.fullmatch(r'[A-Za-z0-9_]+',user) else ''
   stamp=datetime.datetime.fromtimestamp(ts,datetime.timezone.utc).strftime('%d.%m.%Y %H:%M UTC')
   body+=f'<article><small>{esc(title)} · {stamp}{f" · Исправлено (версия {revision})" if revision>1 else ""}</small>\n{esc(text or ("" if path else "[вложение]"))}'
   if link:body+=f' <a style="color:#9dbaff" href="{link}" target="_blank" rel="noopener noreferrer">Оригинал</a>'
   if (chat,mid) in tg_feed_links:body+=f' <a style="color:#a7e6cc" href="{esc(tg_feed_links[(chat,mid)],quote=True)}">Связать с событием</a>'
   if path:body+=f'<div><a href="/media/{esc(path)}"><img loading="lazy" style="max-width:100%;max-height:420px;border-radius:8px" src="/media/{esc(path)}"></a></div>'
   if path:
    with db() as c: recognized=c.execute('SELECT text FROM image_ocr WHERE path=?',(path,)).fetchone()
    if recognized and recognized[0]:body+=f'<details><summary>Текст изображения (OCR)</summary>{esc(recognized[0])}</details>'
   body+='</article>'

  self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write((body+'</main></body></html>').encode())
async def main():
 from telethon import utils, functions, types
 cfg=config(); client=TelegramClient(str(DATA/'telegram'),int(cfg['api_id']),cfg['api_hash'],flood_sleep_threshold=0); await client.connect()
 if not await client.is_user_authorized(): raise RuntimeError('Run login.py first')
 if not (DATA/'sources.initialized').exists():
  add_sources(cfg.get('sources',[]));(DATA/'sources.initialized').touch()
 active=set()
 heavy_lock=asyncio.Lock()
 provider_until=0.0
 try:
  with db() as c:saved_provider=c.execute("SELECT value FROM counters WHERE name='tg_provider_until'").fetchone()
  if saved_provider and int(saved_provider[0] or 0)>time.time():provider_until=time.monotonic()+(int(saved_provider[0])-time.time())
 except (sqlite3.Error,TypeError,ValueError):pass
 def pause_provider(seconds):
  nonlocal provider_until
  seconds=max(0.0,float(seconds))
  provider_until=max(provider_until,time.monotonic()+seconds)
  if seconds>0:
   try:
    with db() as c:c.execute("INSERT INTO counters(name,value) VALUES('tg_provider_until',?) ON CONFLICT(name) DO UPDATE SET value=max(value,excluded.value)",(int(time.time()+seconds),))
   except sqlite3.Error:pass
 async def wait_provider():
  while provider_until>time.monotonic():
   await asyncio.sleep(max(0.05,provider_until-time.monotonic()))
 async def organize(entity,peer):
  if not isinstance(entity,types.Channel) or getattr(entity,'left',True):return
  with db() as c:
   if c.execute('SELECT 1 FROM managed_chats WHERE peer=?',(peer,)).fetchone():return
  inp=await client.get_input_entity(entity)
  await client(functions.account.UpdateNotifySettingsRequest(peer=types.InputNotifyPeer(peer=inp),settings=types.InputPeerNotifySettings(mute_until=2147483647)))
  await client.edit_folder(inp,folder=1)
  with db() as c:c.execute('INSERT OR IGNORE INTO managed_chats VALUES(?)',(peer,))
 async def subscriptions():
  while True:
   try:
    with db() as c: names={r[0].lower() for r in c.execute('SELECT name FROM sources')}
    found=set()
    await wait_provider()
    async for dialog in client.iter_dialogs():
     entity=dialog.entity
     if isinstance(entity,types.Channel) and (getattr(entity,'username',None) or '').lower() in names:
      found.add(entity.username.lower())
      await organize(entity,utils.get_peer_id(entity))
    with db() as c:c.executemany("INSERT OR REPLACE INTO subscriptions VALUES(?,?)",[(n,int(n in found)) for n in names])
   except errors.FloodWaitError as e:
    print('Telegram subscriptions: FloodWait',int(e.seconds),flush=True)
    pause_provider(e.seconds+5);await asyncio.sleep(e.seconds+5)
   except Exception as e:print('Subscriptions:',type(e).__name__,flush=True)
   await asyncio.sleep(600)

 async def store(peer,m,edited=False):
  kind=media_kind(m)
  if not capacity():return False
  edit_date=getattr(m,'edit_date',None);edit_ts=int(edit_date.timestamp()) if edit_date else 0
  ref=media_identity(m,kind)
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if not c.execute('SELECT 1 FROM sources WHERE peer=?',(peer,)).fetchone():return False
   life=c.execute('SELECT revision,edit_ts,media_ref,media_gen,deleted FROM message_lifecycle WHERE chat=? AND id=?',(peer,m.id)).fetchone()
   if life and life[4]:return True
   inserted=c.execute('INSERT OR IGNORE INTO seen VALUES(?,?)',(peer,m.id)).rowcount
   if inserted:
    if kind=='ignored' and not m.raw_text:return True
    c.execute('INSERT OR IGNORE INTO messages VALUES(?,?,?,?,?)',(peer,m.id,int(m.date.timestamp()),m.raw_text,int(kind not in ('ignored','none'))))
    c.execute('INSERT OR IGNORE INTO message_lifecycle(chat,id,edit_ts,media_ref) VALUES(?,?,?,?)',(peer,m.id,edit_ts,ref))
   elif edit_ts or edited:
    old=c.execute('SELECT text,media FROM messages WHERE chat=? AND id=?',(peer,m.id)).fetchone()
    if not old:return True # Do not recreate archived messages.
    if not edit_ts or (life and edit_ts<life[1]):return True
    media_changed=bool((not life and bool(old[1] or kind not in ('ignored','none'))) or (life and life[2]!=ref))
    if life and edit_ts==life[1]:
     official_reply_observe(c,peer,m)
     return True # duplicate or ambiguous same-second version; never regress.
    changed=(old[0] or '')!=(m.raw_text or '') or media_changed or old[1]!=int(kind not in ('ignored','none'))
    if changed:
     c.execute('UPDATE messages SET text=?,media=? WHERE chat=? AND id=?',(m.raw_text,int(kind not in ('ignored','none')),peer,m.id))
     if media_changed:
      c.execute('DELETE FROM attachments WHERE chat=? AND id=?',(peer,m.id))
      c.execute('DELETE FROM media_jobs WHERE chat=? AND id=?',(peer,m.id))
     invalidate_message(c,peer,m.id)
    c.execute("""INSERT INTO message_lifecycle(chat,id,revision,edit_ts,media_ref,media_gen) VALUES(?,?,?, ?,?,?)
     ON CONFLICT(chat,id) DO UPDATE SET revision=excluded.revision,edit_ts=excluded.edit_ts,media_ref=excluded.media_ref,media_gen=excluded.media_gen""",
     (peer,m.id,(life[0] if life else 1)+int(changed),edit_ts,ref,(life[3] if life else 0)+int(media_changed)))
   elif life and life[1]:
    return True # A delayed original cannot change an edited media job.
   elif not life:
    official_model_observe_unversioned(c,peer,m.id,int(m.date.timestamp()),m.raw_text,int(kind not in ('ignored','none')),ref)
   official_reply_observe(c,peer,m)
   if kind=='photo':
    c.execute("""INSERT OR IGNORE INTO media_jobs(chat,id)
      SELECT ?,? WHERE EXISTS(SELECT 1 FROM messages WHERE chat=? AND id=?)
      AND NOT EXISTS(SELECT 1 FROM attachments WHERE chat=? AND id=? AND path IS NOT NULL)""",(peer,m.id,peer,m.id,peer,m.id))
   elif kind not in ('ignored','none'):
    c.execute('INSERT OR IGNORE INTO attachments SELECT ?,?,?,NULL WHERE EXISTS(SELECT 1 FROM messages WHERE chat=? AND id=?)',(peer,m.id,kind,peer,m.id))
  return True
 async def official_model_recheck(entity,peer):
  await official_recheck_cycle(entity,peer,client.get_messages,store,utils.get_peer_id,wait_provider,pause_provider)
 def media_active(c,peer,mid):
  return bool(c.execute("SELECT 1 FROM messages m WHERE m.chat=? AND m.id=? AND EXISTS(SELECT 1 FROM sources s WHERE s.peer=m.chat)",(peer,mid)).fetchone())
 def media_retry(peer,mid,attempts,reason,delay=None,generation=None):
  # No penalty for an account-wide FloodWait or local capacity pause.
  if delay is None:
   attempts+=1;delay=min(600,30*2**(attempts-1))
  status='failed' if attempts>=5 else 'retry'
  with db() as c:
   c.execute('BEGIN IMMEDIATE')
   if generation is not None and media_generation(c,peer,mid)!=generation:return
   c.execute("UPDATE media_jobs SET status=?,attempts=?,next_due=?,last_error=? WHERE chat=? AND id=? AND status IN ('pending','retry')",(status,attempts,int(time.time())+delay,reason,peer,mid))
 def media_finish(peer,mid,status,kind=None,path=None,encoded=None,generation=None):
  with db() as c:
   # Recheck under the same transaction before promoting file/row.
   c.execute('BEGIN IMMEDIATE')
   if generation is not None and media_generation(c,peer,mid)!=generation:return
   if not media_active(c,peer,mid):
    c.execute("UPDATE media_jobs SET status='cancelled',last_error='source_or_message_removed' WHERE chat=? AND id=?",(peer,mid));return
   if path and encoded is not None:
    dest=MEDIA/path
    if not dest.exists():
     tmp=MEDIA/(path+'.'+secrets.token_hex(4)+'.tmp')
     try:tmp.write_bytes(encoded);os.replace(tmp,dest);data_capacity_invalidate()
     finally:
      if tmp.exists():tmp.unlink()
   if kind is not None:
    c.execute('INSERT INTO attachments VALUES(?,?,?,?) ON CONFLICT(chat,id) DO UPDATE SET kind=excluded.kind,path=excluded.path',(peer,mid,kind,path))
   c.execute("UPDATE media_jobs SET status=?,next_due=0,last_error='' WHERE chat=? AND id=?",(status,peer,mid))
 async def media_tick():
  if not capacity():return False
  with db() as c:
   row=c.execute("""SELECT j.chat,j.id,j.attempts,coalesce(l.media_gen,0) FROM media_jobs j JOIN messages m ON m.chat=j.chat AND m.id=j.id LEFT JOIN message_lifecycle l ON l.chat=j.chat AND l.id=j.id
    WHERE j.status IN ('pending','retry') AND j.next_due<=? AND EXISTS(SELECT 1 FROM sources s WHERE s.peer=j.chat)
    ORDER BY CASE WHEN j.next_due>0 THEN 0 ELSE 1 END,j.next_due,m.ts DESC,j.chat,j.id LIMIT 1""",(int(time.time()),)).fetchone()
  if not row:return False
  peer,mid,attempts,generation=row
  try:
   await wait_provider()
   with db() as c:
    if not media_active(c,peer,mid) or media_generation(c,peer,mid)!=generation:return False
   m=await asyncio.wait_for(client.get_messages(peer,ids=mid),timeout=90)
   if m is None:media_finish(peer,mid,'unavailable',generation=generation);return True
   if getattr(m,'edit_date',None):
    if not await store(peer,m):return False
    with db() as c:
     if media_generation(c,peer,mid)!=generation:return True
   kind=media_kind(m)
   if kind!='photo':media_finish(peer,mid,'skipped',kind if kind not in ('ignored','none') else None,generation=generation);return True
   size=getattr(m.file,'size',None)
   if not size or size<0:media_finish(peer,mid,'size_unknown',generation=generation);return True
   if size>12*1024**2:media_finish(peer,mid,'too_large',generation=generation);return True
   if not capacity():media_retry(peer,mid,attempts,'capacity',30,generation=generation);return True
   await wait_provider()
   with db() as c:
    if not media_active(c,peer,mid) or media_generation(c,peer,mid)!=generation:return False
   raw=await asyncio.wait_for(client.download_media(m,file=bytes),timeout=120)
   if not raw:media_retry(peer,mid,attempts,'empty_download',generation=generation);return True
   if len(raw)>12*1024**2:media_finish(peer,mid,'too_large',generation=generation);return True
   if not heavy_ok():media_retry(peer,mid,attempts,'memory_pressure',30,generation=generation);return True
   encoded=await asyncio.to_thread(encode_image,raw)
   if not encoded:media_finish(peer,mid,'unsupported',generation=generation);return True
   if not capacity():media_retry(peer,mid,attempts,'capacity',30,generation=generation);return True
   name=hashlib.sha256(encoded).hexdigest()+'.webp'
   media_finish(peer,mid,'done','photo',name,encoded,generation=generation)
  except errors.FloodWaitError as e:
   pause_provider(e.seconds+5);media_retry(peer,mid,attempts,'FloodWait',e.seconds+5,generation=generation)
  except Exception as e:
   reason=type(e).__name__
   if reason in ('ChannelPrivateError','ChatAdminRequiredError','UserBannedInChannelError','ChannelInvalidError'):
    media_finish(peer,mid,'access_denied',generation=generation)
   else:media_retry(peer,mid,attempts,reason,generation=generation)
   print('Media:',reason,flush=True)
  return True
 async def media_worker():
  while True:
   try:
    async with heavy_lock:
     if heavy_ok():await media_tick()
   except Exception as e:print('Media worker:',type(e).__name__,flush=True)
   await asyncio.sleep(10)
 @client.on(events.NewMessage())
 async def receive(e):
  if e.chat_id in active:await store(e.chat_id,e.message)
  else:
   # Polling can be paused (for example after a provider FloodWait) or still
   # be filling the in-memory active set after a restart. Events from a
   # configured source are still valid and must not be dropped.
   with db() as c:tracked=c.execute('SELECT 1 FROM sources WHERE peer=?',(e.chat_id,)).fetchone()
   if tracked:
    active.add(e.chat_id)
    await store(e.chat_id,e.message)
 @client.on(events.MessageEdited())
 async def receive_edit(e):
  if type(e.chat_id) is int:
   with db() as c:tracked=c.execute('SELECT 1 FROM sources WHERE peer=?',(e.chat_id,)).fetchone()
   if tracked:await store(e.chat_id,e.message,edited=True)
 @client.on(events.MessageDeleted())
 async def receive_delete(e):
  # Telegram may omit chat ID. Never guess based on a message ID alone.
  if type(e.chat_id) is int:lifecycle_deleted(e.chat_id,e.deleted_ids)
 async def refresh():
  entities={}
  while True:
   with db() as c:rows=c.execute('SELECT name,peer,history,cursor FROM sources WHERE CASE WHEN coalesce(next_due,0)>0 THEN next_due ELSE coalesce(checked,0)+interval END<=cast(strftime("%s","now") as integer) ORDER BY CASE WHEN coalesce(next_due,0)>0 THEN next_due ELSE coalesce(checked,0)+interval END,name').fetchall()
   with db() as c:active.intersection_update({r[0] for r in c.execute("SELECT peer FROM sources")})
   for name,peer,history,cursor in rows:
    if not capacity():break
    try:
     await wait_provider()
     official=name.lower()==EDITORIAL_OFFICIAL_TG_HANDLE
     # The single official channel must be freshly resolved at its normal
     # scheduled poll, not forever trust the in-memory entity.
     entity=None if official else entities.get(name)
     if entity is None:
      entity=await client.get_entity(int(name) if name.lstrip('-').isdigit() else name)
      if not official:entities[name]=entity
     old_peer=peer;peer=utils.get_peer_id(entity)
     rejected=False
     with db() as c:
      if official and not official_tg_observe(c,name,old_peer,peer,entity,int(time.time())):
       c.execute("UPDATE sources SET status='Официальный канал: требуется подтверждение',checked=?,next_due=0 WHERE name=?",(int(time.time()),name))
       if not c.execute('SELECT 1 FROM sources WHERE peer=? AND lower(name)<>?',(old_peer,EDITORIAL_OFFICIAL_TG_HANDLE)).fetchone():active.discard(old_peer)
       rejected=True
      elif not c.execute('UPDATE sources SET peer=? WHERE name=?',(peer,name)).rowcount:rejected=True
     if rejected:
      await asyncio.sleep(2);continue
     active.add(peer)
     username=getattr(entity,'username',None)
     public_broadcast=int(getattr(entity,'broadcast',False) is True and isinstance(username,str) and username.lower()==name.lower())
     with db() as c:c.execute('INSERT OR REPLACE INTO channel_info(peer,title,username,public_broadcast) VALUES(?,?,?,?)',(peer,getattr(entity,'title',name),username,public_broadcast))
     partial=False
     if cursor is None:
      latest=await client.get_messages(entity,limit=1)
      cursor=latest[0].id if latest else 0
      if history:
       complete=True
       async for m in client.iter_messages(entity,limit=history,max_id=cursor+1):
        if not await store(peer,m):complete=False;break
       if not complete:partial=True
      if not partial:
       with db() as c:c.execute('UPDATE sources SET cursor=?,history=0 WHERE name=?',(cursor,name))
     else:
      # Read one sentinel beyond the page, never advance the cursor past stored data.
      processed=0
      async for m in client.iter_messages(entity,min_id=cursor,reverse=True,limit=201):
       if processed>=200 or not await store(peer,m):
        partial=True;break
       cursor=m.id;processed+=1
       with db() as c:c.execute('UPDATE sources SET cursor=? WHERE name=?',(cursor,name))
     now=int(time.time())
     with db() as c:
      if partial:
       c.execute('UPDATE sources SET peer=?,status=?,checked=?,next_due=? WHERE name=?',(peer,'Очередь: продолжение',now,now+15,name))
      else:
       c.execute('UPDATE sources SET peer=?,status=?,checked=?,success=?,next_due=0 WHERE name=?',(peer,'Опрос OK',now,now,name))
     if official and not partial:await official_model_recheck(entity,peer)
    except errors.FloodWaitError as e:
     flood_at=int(time.time())
     with db() as c:
      official_tg_observation_failed(c,name,int(time.time()))
      if name.lower()==EDITORIAL_OFFICIAL_TG_HANDLE and not c.execute('SELECT 1 FROM sources WHERE peer=? AND lower(name)<>?',(peer,EDITORIAL_OFFICIAL_TG_HANDLE)).fetchone():active.discard(peer)
      c.execute('UPDATE sources SET status=?,checked=?,next_due=? WHERE name=?',(f'FloodWait {e.seconds}s',flood_at,flood_at+int(e.seconds)+5,name))
     print('Telegram poll: FloodWait',int(e.seconds),name,flush=True)
     pause_provider(e.seconds+5);await asyncio.sleep(e.seconds+5)
    except Exception as e:
     entities.pop(name,None)
     with db() as c:
      official_tg_observation_failed(c,name,int(time.time()))
      if name.lower()==EDITORIAL_OFFICIAL_TG_HANDLE and not c.execute('SELECT 1 FROM sources WHERE peer=? AND lower(name)<>?',(peer,EDITORIAL_OFFICIAL_TG_HANDLE)).fetchone():active.discard(peer)
      c.execute('UPDATE sources SET status=?,checked=?,next_due=0 WHERE name=?',(type(e).__name__,int(time.time()),name))
    await asyncio.sleep(2)
   await asyncio.sleep(15)
 async def maintenance():
  while True:
   async with heavy_lock:
    if heavy_ok() and shutil.disk_usage(DATA).free>8*1024**3:
     data_capacity_invalidate(archive_active=True)
     try:await asyncio.to_thread(archive)
     finally:data_capacity_invalidate(archive_active=False)
   await asyncio.sleep(300)
 async def analyze():
  while True:
   try:
    async with heavy_lock:
     if heavy_ok():
      await asyncio.to_thread(radar.run,db,editorial_public_tg_peers,tuple({s['server'] for s in EXT_FORUM_CONFIG.values()}))
      if capacity() and heavy_ok():await asyncio.to_thread(ocr.run,db,MEDIA)
     else:
      # Release only the idle optional model; keep database and collectors intact.
      if getattr(semantic,'_encoder',None) is not None:
       semantic._encoder=None
       semantic.status='Пауза: нехватка памяти'
       import gc
       await asyncio.to_thread(gc.collect)
   except Exception as e:print('Radar:',type(e).__name__,flush=True)
   await asyncio.sleep(60)

 async def tg_week_history_worker():
  # The incumbent authorized session only. No join, new session or model call.
  if not _TG_WEEK_START:return
  await asyncio.sleep(10)
  while int(time.time())<_TG_WEEK_START:
   await asyncio.sleep(min(30,max(1,_TG_WEEK_START-int(time.time()))))
  if int(time.time())>=_TG_WEEK_END:return
  path=tg_week_pilot_path()
  if path.is_symlink():return
  def eligible(handle):
   with db() as c:return editorial_tg_public_peer(c,handle)
  def week_capacity():
   if not _TG_WEEK_START<=int(time.time())<_TG_WEEK_END or not capacity() or not heavy_ok() or path.is_symlink():return False
   try:
    total=sum(x.stat().st_size for x in (path,Path(str(path)+'-wal'),Path(str(path)+'-journal'),Path(str(path)+'-shm')) if x.is_file())
    return total<_tg_week_history.MAX_BYTES-2*1024**2
   except OSError:return False
  while not week_capacity():
   if path.is_symlink() or int(time.time())>=_TG_WEEK_END:return
   await asyncio.sleep(30)
  try:
   with sqlite3.connect(path,timeout=5) as spool:
    os.chmod(path,0o600)
    spool.execute('PRAGMA max_page_count=%d'%(_tg_week_history.MAX_BYTES//spool.execute('PRAGMA page_size').fetchone()[0]))
    if spool.execute("SELECT name FROM sqlite_master WHERE name='run'").fetchone():
     sources=spool.execute('SELECT handle,peer FROM channel ORDER BY handle').fetchall()
    else:
     with db() as c:
      sources=[(h,p) for h in editorial_observed_tg_handles(c,512) if (p:=editorial_tg_public_peer(c,h)) is not None]
     sources=list({p:(h,p) for h,p in sources}.values())
    if not sources:return
    _tg_week_history.begin(spool,sources,_TG_WEEK_START)
    while _TG_WEEK_START<=int(time.time())<_TG_WEEK_END:
     if not week_capacity():await asyncio.sleep(30);continue
     try:
      state,n=await asyncio.wait_for(_tg_week_history.step(spool,client,eligible,wait_provider,pause_provider,week_capacity,utils.get_peer_id,errors.FloodWaitError),timeout=90)
     except asyncio.TimeoutError:
      await asyncio.sleep(30);continue
     if state=='idle':break
     data_capacity_invalidate()
     await asyncio.sleep(3 if state not in ('capacity','floodwait','error') else 30)
  except Exception as e:
   print('TG week history:',type(e).__name__,flush=True)

 model_stop=threading.Event()
 async def model_review_loop():
  while not model_stop.is_set():
   await asyncio.to_thread(editorial_model_tick,model_stop)
   await asyncio.sleep(60)
 async def newsflow_worker():
  import newsflow
  await asyncio.sleep(30)
  while True:
   try:
    result=await asyncio.to_thread(newsflow.run_cycle)
    if result.get('status') not in ('ok','no_candidates'):print('Newsflow:',result.get('status'),result.get('error',''),flush=True)
   except Exception as e:print('Newsflow:',type(e).__name__,flush=True)
   await asyncio.sleep(newsflow.INTERVAL_SECONDS)
 async def portrait_worker():
  import player_portrait
  await asyncio.sleep(90)
  while True:
   try:
    result=await asyncio.to_thread(player_portrait.worker_tick)
    if result.get('status') not in ('idle',):print('Portrait:',result.get('status'),result.get('thread_id',''),result.get('error',''),flush=True)
   except Exception as e:print('Portrait:',type(e).__name__,flush=True)
   await asyncio.sleep(player_portrait.INTERVAL_SECONDS)
 tasks=[asyncio.create_task(refresh()),asyncio.create_task(subscriptions()),asyncio.create_task(maintenance()),asyncio.create_task(analyze()),asyncio.create_task(media_worker()),asyncio.create_task(external_worker()),asyncio.create_task(model_review_loop()),asyncio.create_task(tg_week_history_worker()),asyncio.create_task(newsflow_worker()),asyncio.create_task(portrait_worker())]
 try:await client.run_until_disconnected()
 finally:
  model_stop.set()
  for task in tasks:task.cancel()
  await client.disconnect()
if __name__=='__main__':
 import sys
 if len(sys.argv)==3 and sys.argv[1]=='--import':
  import_catalog(Path(sys.argv[2]).read_text());sys.exit(0)
 threading.Thread(target=ThreadingHTTPServer(('127.0.0.1',8788),Panel).serve_forever,daemon=True).start();asyncio.run(main())
