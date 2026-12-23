"""Local speech radar for owner-provided or otherwise authorized recordings."""
import argparse
import bisect
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import wave

VERSION = "0.1"
TOPICS = {
    "обновление": r"обновлен|патчноут|патч\b|новая механик|изменени",
    "аукцион": r"аукцион|победител|выиграл|финальная ставк",
    "экономика": r"экономик|подорожа|подешеве|курс валют|цена вырос",
    "серверное событие": r"открыти[ея] сервер|ивент|событи[ея]|турнир",
    "проблема": r"баг\b|ошибк|откат|не работает|краш",
    "итоги игрового эксперимента": r"(?:за|открыли|открыто) (?:\d+|тысяч[аи]?) (?:[\w-]+ ){0,3}(?:кейс|монет)[\w]*|выпало (?:\d+|[\w]+) (?:монет|предмет)",
    "затраты и прибыль": r"было потрачено|чист[а-я]+ профит|точный [\w ]{0,20}профит|(?:\d+|\w+) миллион[а-я]* за штуку|затрат[а-я]* (?:\d+|[а-я]+) миллиард",
    "вывод по механике": r"имейте в виду|не имеет смысла|сомнительн[а-я]+ идея|решать конечно вам",
}
MAX_DURATION = 4 * 3600
MAX_INPUT = 20 * 1024**3

def run(args, timeout):
    return subprocess.run(args, check=True, capture_output=True, timeout=timeout)

def probe(path):
    if not path.is_file() or path.stat().st_size > MAX_INPUT:
        raise ValueError("invalid input file or size")
    info = json.loads(run(["ffprobe", "-v", "error", "-protocol_whitelist", "file,pipe",
                           "-show_format", "-show_streams", "-of", "json", str(path)], 20).stdout)
    duration = float(info["format"]["duration"])
    if not math.isfinite(duration) or not 0 < duration <= MAX_DURATION:
        raise ValueError("unsupported recording duration")
    kinds = {s["codec_type"] for s in info["streams"]}
    if "audio" not in kinds:
        raise ValueError("recording has no audio")
    return duration, "video" in kinds

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def validate_words(values, duration):
    result = []
    if not isinstance(values, list) or len(values) > 250000:
        raise ValueError("invalid words")
    last = -1.0
    for v in values:
        start, end = float(v["start"]), float(v["end"])
        text = str(v["word"]).strip()
        p = v.get("probability")
        if (not all(math.isfinite(x) for x in (start, end)) or
                not 0 <= start <= duration or not start <= end <= duration + .25 or start < last or
                not text or len(text) > 120):
            raise ValueError("invalid word timing or text")
        if p is not None:
            p = float(p)
            if not math.isfinite(p) or not 0 <= p <= 1:
                raise ValueError("invalid word confidence")
        result.append({"start": start, "end": min(end, duration), "word": text, "probability": p})
        last = start
    return result

def transcribe(path, model, threads):
    # Explicit local model folder; no runtime download or cloud endpoint.
    from faster_whisper import WhisperModel
    model = Path(model).resolve(strict=True)
    if not model.is_dir() or not (model / "model.bin").is_file():
        raise ValueError("local CTranslate2 model required")
    with tempfile.TemporaryDirectory(prefix="arzpulse-audio-") as work:
        wav = Path(work) / "audio.wav"
        run(["ffmpeg","-v","error","-nostdin","-protocol_whitelist","file,pipe","-i",str(path),
             "-vn","-ac","1","-ar","16000","-c:a","pcm_s16le",str(wav)], 3600)
        engine = WhisperModel(str(model), device="cpu", compute_type="int8",
                              cpu_threads=max(1,min(threads,8)), num_workers=1, local_files_only=True)
        # ffmpeg already normalized PCM. Passing the array avoids a second decode.
        import numpy as np
        with wave.open(str(wav),"rb") as audio:
            if audio.getframerate()!=16000 or audio.getnchannels()!=1 or audio.getsampwidth()!=2:
                raise ValueError("unexpected PCM format")
            samples=np.frombuffer(audio.readframes(audio.getnframes()),dtype="<i2").astype(np.float32)/32768.0
        segments, _ = engine.transcribe(samples, language="ru", vad_filter=True, word_timestamps=True)
        return [{"start":w.start,"end":w.end,"word":w.word,"probability":w.probability}
                for s in segments for w in (s.words or [])]

def candidates(words, duration):
    # Anchor windows to matches in speech, not to the start of an arbitrary batch.
    spans=[];groups=[[]]
    for word in words:
        if groups[-1] and word["start"]-groups[-1][-1]["end"]>5:
            groups.append([])
        groups[-1].append(word)
    for group in groups:
        offsets=[];length=0
        for word in group:
            offsets.append(length);length+=len(word["word"])+1
        phrase=" ".join(w["word"] for w in group)
        for label,pattern in TOPICS.items():
            for match in re.finditer(pattern,phrase,re.I):
                a=max(0,bisect.bisect_right(offsets,match.start())-1)
                b=max(a,bisect.bisect_right(offsets,match.end()-1)-1)
                lo=max(0,group[a]["start"]-8)
                hi=min(duration,group[b]["end"]+12)
                if hi-lo>45:hi=min(hi,lo+45)
                confidence=[w["probability"] for w in group[a:b+1] if w["probability"] is not None]
                spans.append({"start":lo,"end":hi,"topics":[label],"low_confidence":not confidence or sum(confidence)/len(confidence)<.65,
                              "status":"requires_review"})
    hits=[]
    for hit in sorted(spans,key=lambda h:(h["start"],h["end"])):
        if hits and hit["start"]<=hits[-1]["end"] and max(hit["end"],hits[-1]["end"])-hits[-1]["start"]<=45:
            hits[-1]["end"]=max(hit["end"],hits[-1]["end"])
            hits[-1]["topics"]=sorted(set(hits[-1]["topics"]+hit["topics"]))
            hits[-1]["low_confidence"] |= hit["low_confidence"]
        else:hits.append(hit)
    starts=[w["start"] for w in words]
    for i,hit in enumerate(hits,1):
        hit["id"]=i
        hit["start"]=round(hit["start"],3)
        hit["end"]=round(hit["end"],3)
        hit["context"]=" ".join(w["word"] for w in words[bisect.bisect_left(starts,hit["start"]):bisect.bisect_right(starts,hit["end"])])[:2000]
    return hits

def write_json(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value,f,ensure_ascii=False,indent=2)

def scan(path, out, rights, model=None, words_path=None, threads=2):
    if rights not in ("owner","permission"):
        raise ValueError("authorization required")
    path = path.resolve(strict=True)
    duration, video = probe(path)
    before = sha(path)
    raw = json.loads(words_path.read_text(encoding="utf-8")) if words_path else transcribe(path,model,threads)
    words = validate_words(raw,duration)
    if sha(path) != before:
        raise ValueError("recording changed during scan")
    result = {"version":VERSION,"rights":rights,"input_sha256":before,"duration":duration,"video":video,
              "asr":"provided_words" if words_path else "local_faster_whisper",
              "candidates":candidates(words,duration)}
    # Transcript remains local to editorial work. No automated publishing.
    out.mkdir(mode=0o700,parents=False,exist_ok=False)
    write_json(out/"words.json",words)
    write_json(out/"review.json",result)
    return result

def clip(path, review_path, candidate_id, output):
    path = path.resolve(strict=True)
    review = json.loads(review_path.read_text(encoding="utf-8"))
    duration, video = probe(path)
    if review.get("rights") not in ("owner","permission") or review.get("input_sha256") != sha(path):
        raise ValueError("recording or rights mismatch")
    found = [h for h in review["candidates"] if h["id"]==candidate_id]
    if len(found)!=1:
        raise ValueError("unknown candidate")
    start,end=map(float,(found[0]["start"],found[0]["end"]))
    if not 0<=start<end<=duration+.001 or end-start>90:
        raise ValueError("invalid candidate duration")
    if output.exists() or output.suffix.lower()!=(".mp4" if video else ".m4a"):
        raise ValueError("output must be new mp4 or m4a")
    # Encode on exact boundaries; preserve original A/V relationship.
    with tempfile.TemporaryDirectory(prefix="arzpulse-clip-",dir=output.parent) as work:
        tmp=Path(work)/("clip"+output.suffix)
        cmd=["ffmpeg","-v","error","-nostdin","-protocol_whitelist","file,pipe","-ss",str(start),"-i",str(path),
             "-t",str(end-start),"-map","0:a:0","-c:a","aac","-b:a","128k"]
        if video:
            cmd += ["-map","0:v:0","-c:v","libx264","-preset","veryfast","-crf","23","-pix_fmt","yuv420p"]
        else:
            cmd += ["-vn"]
        run(cmd+["-movflags","+faststart",str(tmp)],180)
        actual,has_video=probe(tmp)
        if has_video!=video or abs(actual-(end-start))>.5:
            raise ValueError("clip verification failed")
        os.link(tmp,output)  # fail rather than overwrite a concurrent export
    return {"start":start,"end":end,"actual_duration":actual,"sha256":sha(output)}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    s=sub.add_parser("scan");s.add_argument("input",type=Path);s.add_argument("out",type=Path)
    s.add_argument("--rights",choices=["owner","permission"],required=True)
    src=s.add_mutually_exclusive_group(required=True);src.add_argument("--model");src.add_argument("--words",type=Path)
    s.add_argument("--threads",type=int,default=2)
    c=sub.add_parser("clip");c.add_argument("input",type=Path);c.add_argument("review",type=Path)
    c.add_argument("candidate",type=int);c.add_argument("output",type=Path)
    a=parser.parse_args()
    result=scan(a.input,a.out,a.rights,a.model,a.words,a.threads) if a.command=="scan" else clip(a.input,a.review,a.candidate,a.output)
    print(json.dumps(result,ensure_ascii=False))

if __name__=="__main__":
    main()
