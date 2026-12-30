"""Local heuristic text-length analysis, not a writing-quality score."""
from __future__ import annotations
import argparse, json, math, re, sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

MAX_CHARS=250_000
MAX_BYTES=1_000_000
WORD=re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*|\d+(?:[.,]\d+)?",re.UNICODE)
SENT_END=re.compile(r"(?<![.!?。！？])[.!?。！？]+(?:[”’\"')\]]+)?(?=\s|$)")
PARA_BREAK=re.compile(r"(?:\r\n|\n|\r(?!\n))[ \t]*(?:\r\n|\n|\r(?!\n))(?:(?:[ \t]*)(?:\r\n|\n|\r(?!\n)))*")
ENGLISH_WORD=re.compile(r"[a-z]+(?:['-][a-z]+)*",re.I)

@dataclass(frozen=True)
class Span:
    start:int
    end:int
    words:int
@dataclass(frozen=True)
class Phrase:
    text:str
    count:int
    spans:tuple[tuple[int,int],...]
@dataclass
class Analysis:
    report:dict
    long_sentences:list[Span]
    repeated:list[Phrase]

def load_text(path):
    p=Path(path)
    if not p.is_file() or p.stat().st_size>MAX_BYTES:raise ValueError("Select a UTF-8 text file of at most 1 MB.")
    with p.open("rb") as f:raw=f.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError("File exceeds 1 MB.")
    text=raw.decode("utf-8-sig")
    if len(text)>MAX_CHARS:raise ValueError("Text exceeds 250,000 characters.")
    if "\x00" in text:raise ValueError("NUL is unsupported.")
    return text

def spans(text):
    """Split blank-line paragraphs; punctuation boundaries are only heuristics."""
    begin=0
    paragraphs=[]
    for m in PARA_BREAK.finditer(text):
        if text[begin:m.start()].strip():paragraphs.append((begin,m.start()))
        begin=m.end()
    if text[begin:].strip():paragraphs.append((begin,len(text)))
    sentences=[]
    for left,right in paragraphs:
        start=left
        for m in SENT_END.finditer(text,left,right):
            stop=m.end()
            while start<stop and text[start].isspace():start+=1
            if WORD.search(text,start,stop):sentences.append((start,stop))
            start=stop
        while start<right and text[start].isspace():start+=1
        if WORD.search(text,start,right):sentences.append((start,right))
    return paragraphs,sentences

def syllables(word):
    # Approximation for English alphabetic tokens only, not a dictionary.
    word=word.lower().replace("-","").replace("'","")
    groups=len(re.findall(r"[aeiouy]+",word))
    if word.endswith("e") and len(word)>2 and not word.endswith(("le","ye")) and groups>1:groups-=1
    return max(1,groups)

def analyze(text,wpm=200,long_at=25,phrase_size=3,english_flesch=False):
    if not isinstance(text,str) or len(text)>MAX_CHARS or "\x00" in text:raise ValueError("Text must contain <=250,000 characters and no NUL.")
    if type(wpm) is not int or not 1<=wpm<=2000:raise ValueError("Reading speed must be 1–2000 WPM.")
    if type(long_at) is not int or not 1<=long_at<=500:raise ValueError("Long-sentence threshold must be 1–500 words.")
    if phrase_size not in (2,3,4,5):raise ValueError("Phrase size must be 2–5 words.")
    # Preserve native offsets for CRLF and LF.
    paragraphs,sentences=spans(text)
    words=list(WORD.finditer(text)); lengths=[len(m.group()) for m in words]
    sentence_lengths=[];long=[];counts=Counter()
    for a,b in sentences:
        tokens=list(WORD.finditer(text,a,b));n=len(tokens);sentence_lengths.append(n)
        if n>=long_at:long.append(Span(a,b,n))
        normalized=[m.group().casefold() for m in tokens]
        for i in range(len(tokens)-phrase_size+1):counts[tuple(normalized[i:i+phrase_size])]+=1
    repeated_keys={k for k,v in counts.items() if v>=2}
    selected=sorted(repeated_keys,key=lambda x:(-counts[x],x))[:20]
    chosen=set(selected);examples={key:[] for key in selected}
    for a,b in sentences:
        tokens=list(WORD.finditer(text,a,b));normalized=[m.group().casefold() for m in tokens]
        for i in range(len(tokens)-phrase_size+1):
            key=tuple(normalized[i:i+phrase_size])
            if key in chosen and len(examples[key])<200:examples[key].append((tokens[i].start(),tokens[i+phrase_size-1].end()))
    phrase_objs=[Phrase(" ".join(k),counts[k],tuple(examples[k])) for k in selected]
    n=len(words);ns=len(sentences)
    report={
      "characters":len(text),"words":n,"paragraphs":len(paragraphs),"sentences":ns,
      "average_word_characters":round(sum(lengths)/n,2) if n else 0.0,
      "longest_word_characters":max(lengths,default=0),
      "average_sentence_words":round(sum(sentence_lengths)/ns,2) if ns else 0.0,
      "longest_sentence_words":max(sentence_lengths,default=0),
      "average_paragraph_words":round(n/len(paragraphs),2) if paragraphs else 0.0,
      "long_sentence_threshold_words":long_at,"long_sentence_count":len(long),
      "reading_speed_wpm":wpm,"estimated_reading_seconds":round(n*60/wpm,1),
      "phrase_words":phrase_size,"repeated_phrase_types":len(repeated_keys),
      "repeated_phrase_occurrences":sum(counts[k] for k in repeated_keys),
      "heuristic":True}
    if english_flesch:
        en=[m.group() for m in words if ENGLISH_WORD.fullmatch(m.group())]
        english_sentences=sum(bool(any(ENGLISH_WORD.fullmatch(m.group()) for m in WORD.finditer(text,a,b))) for a,b in sentences)
        # Reject mixed/non-English-alphabet words; digits excluded, language cannot be verified.
        nonascii_letters=any(c.isalpha() and not c.isascii() for c in text)
        if not en or not english_sentences or nonascii_letters:
            report["flesch_reading_ease_approx"]=None
        else:
            report["flesch_reading_ease_approx"]=round(206.835-1.015*(len(en)/english_sentences)-84.6*(sum(map(syllables,en))/len(en)),2)
        report["flesch_note"]="English-only approximate vowel groups; not a writing-quality or intelligence measure."
    return Analysis(report,long,phrase_objs)

def export_report(result,path):
    p=Path(path)
    if p.suffix.lower()!=".json":raise ValueError("Choose a new JSON file.")
    with p.open("x",encoding="utf-8") as f:json.dump(result.report,f,ensure_ascii=True,indent=2);f.write("\n")

def main(argv=None):
    a=argparse.ArgumentParser(description=__doc__);sub=a.add_subparsers(dest="cmd")
    p=sub.add_parser("inspect");inp=p.add_mutually_exclusive_group(required=True);inp.add_argument("--file");inp.add_argument("--stdin",action="store_true")
    p.add_argument("--wpm",type=int,default=200);p.add_argument("--long-at",type=int,default=25);p.add_argument("--phrase-size",type=int,default=3);p.add_argument("--english-flesch",action="store_true");p.add_argument("--report")
    sub.add_parser("gui");v=a.parse_args(argv)
    try:
        if v.cmd=="inspect":
            text=load_text(v.file) if v.file else sys.stdin.read(MAX_CHARS+1)
            result=analyze(text,v.wpm,v.long_at,v.phrase_size,v.english_flesch)
            if v.report:export_report(result,v.report)
            print(json.dumps(result.report,indent=2))
        else:
            from readabilitylens_gui import main as gui;gui()
        return 0
    except (ValueError,OSError) as exc:print(str(exc),file=sys.stderr);return 1
if __name__=="__main__":raise SystemExit(main())
