#!/usr/bin/env python3
"""Collect dated headlines from Google News and independent public RSS feeds."""
import hashlib, html, json, re, time, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT / "news.json"
FEEDS = [
 ("Cape Breton","Local",'"Cape Breton" when:7d',13),
 ("Cape Breton","Local",'"New Waterford" ("Nova Scotia" OR "Cape Breton" OR CBRM) when:7d',5),
 ("Cape Breton","Local",'CBRM ("Cape Breton" OR "Nova Scotia") when:7d',5),
 ("Nova Scotia","Province",'"Nova Scotia" when:3d',10),
 ("Canada","National",'Canada when:2d',10),
 ("World","International",'world news when:1d',10),
 ("Business","Economy",'Canada economy business when:3d',8),
 ("Technology","AI",'"artificial intelligence" technology when:3d',7),
 ("Technology","Devices",'"Apple" OR "Samsung" OR "Google" smartphones gadgets when:3d',6),
 ("Technology","Security",'cybersecurity technology privacy software when:4d',6),
 ("Technology","Canada Tech",'"Canada" technology startups innovation when:7d',6),
 ("Technology","Digital Life",'consumer technology apps software laptops when:4d',6),
 ("Health","Health",'Canada healthcare health when:4d',8),
 ("Sports","Cape Breton Eagles",'"Cape Breton Eagles" when:7d',6),
 ("Sports","Boston Bruins",'"Boston Bruins" when:3d',6),
 ("Sports","NFL",'NFL when:2d',6),
 ("Sports","MLB",'MLB when:2d',6),
 ("Sports","NBA",'NBA when:2d',6),
 ("Sports","NHL",'NHL when:2d',6),
 ("Sports","MMA",'"UFC" MMA when:3d',7),
 ("Sports","MMA",'"PFL" mixed martial arts when:7d',4),
]
LIMITS = {"Cape Breton":13,"Nova Scotia":10,"Canada":10,"World":10,"Business":8,"Technology":18,"Health":8,"Sports":30}
# Direct publisher feeds are independent of Google News. Local stories are
# selected from provincial feeds only when their content mentions Cape Breton.
DIRECT = [
 ("Cape Breton","Local","https://www.cbc.ca/webfeed/rss/rss-canada-novascotia","CBC News",13),
 ("Cape Breton","Local","https://globalnews.ca/halifax/feed/","Global News",13),
 ("Nova Scotia","Province","https://www.cbc.ca/webfeed/rss/rss-canada-novascotia","CBC News",10),
 ("Nova Scotia","Province","https://globalnews.ca/halifax/feed/","Global News",10),
 ("Canada","National","https://www.cbc.ca/webfeed/rss/rss-canada","CBC News",10),
 ("Canada","National","https://globalnews.ca/canada/feed/","Global News",10),
 ("World","International","https://www.cbc.ca/webfeed/rss/rss-world","CBC News",10),
 ("World","International","https://globalnews.ca/world/feed/","Global News",10),
 ("Business","Economy","https://www.cbc.ca/webfeed/rss/rss-business","CBC News",8),
 ("Technology","Digital Life","https://www.cbc.ca/webfeed/rss/rss-technology","CBC News",12),
 ("Health","Health","https://www.cbc.ca/webfeed/rss/rss-health","CBC News",8),
 ("Sports","General","https://www.cbc.ca/webfeed/rss/rss-sports","CBC Sports",20),
 ("Sports","General","https://globalnews.ca/sports/feed/","Global News",15),
]
LOCAL = re.compile(r"cape breton|new waterford|glace bay|north sydney|sydney mines|sydney, n\.?s\.?|sydney, nova scotia|port hawkesbury|cbrm|eskasoni|membertou|baddeck|ingonish|louisbourg|inverness county|richmond county|victoria county", re.I)
# The Google News country setting is not a geographic filter. Require
# positive Canadian/local evidence for ambiguous place names.
CAPE_BRETON_CONTEXT = re.compile(r"\bcape breton\b|\bcbrm\b|\bglace bay\b|\bnorth sydney\b|\bsydney mines\b|\bsydney river\b|\bnew victoria\b|\bport hawkesbury\b|\beskasoni\b|\bmembertou\b|\bbaddeck\b|\bingonish\b|\blouisbourg\b", re.I)
NS_CONTEXT = re.compile(r"\bnova scotia\b|(?<![A-Za-z])N\.S\.(?![A-Za-z])|\bhalifax\b|\bns government\b", re.I)
WATERFORD = re.compile(r"\bwaterford\b", re.I)
FOREIGN_WATERFORD = re.compile(r"\b(?:county waterford|co\.?\s+waterford|waterford city|waterford county|waterford united|waterford fc|ireland|irish|munster|gaelic|gaa|ohio|connecticut|michigan|wisconsin|california)\b", re.I)
# This named facility is unambiguous in CBC's Nova Scotia reporting, even
# when Google News strips the regional label and repeats just the headline.
NEW_WATERFORD_HOSPITAL = re.compile(r"\bnew waterford (?:consolidated )?hospital\b", re.I)
EXPLICIT_OTHER_WATERFORD = re.compile(r"\b(?:county waterford|co\.?\s+waterford|waterford (?:city|county|united|fc)|new waterford(?:\s*,\s*|\s+)(?:ireland|ohio|oh))\b", re.I)
LOCAL_PUBLISHERS = {"cape breton post", "cape breton spectator", "cape breton regional municipality"}
LOCAL_DOMAINS = ("capebretonpost.com", "capebretonspectator.com", "cbrm.ns.ca")

def local_story(section, title, description, publisher, publisher_url, regional_feed=False):
 text = title + " " + description
 host = (urllib.parse.urlsplit(publisher_url).hostname or "").lower()
 local_publisher = publisher.casefold().strip() in LOCAL_PUBLISHERS or any(host == d or host.endswith("." + d) for d in LOCAL_DOMAINS)
 cape_breton = bool(CAPE_BRETON_CONTEXT.search(text))
 nova_scotia = bool(NS_CONTEXT.search(text))
 # Even a regional news source can run overseas stories.
 if WATERFORD.search(title):
  if EXPLICIT_OTHER_WATERFORD.search(title):
   return False
  if FOREIGN_WATERFORD.search(title) and not cape_breton and not re.search(r"\bnova scotia\b", title, re.I):
   return False
  if re.search(r"\bnew waterford\b", title, re.I):
   cbc_hospital = (host == "cbc.ca" or host.endswith(".cbc.ca")) and bool(NEW_WATERFORD_HOSPITAL.search(title))
   return cape_breton or nova_scotia or local_publisher or regional_feed or cbc_hospital
  # Other Waterfords are not the user's hometown.
  return cape_breton or bool(re.search(r"\bnova scotia\b", text, re.I))
 if section == "Cape Breton":
  return cape_breton or local_publisher or (bool(LOCAL.search(text)) and (nova_scotia or regional_feed))
 if section == "Nova Scotia":
  return nova_scotia or cape_breton or local_publisher or regional_feed
 return True

AGE = {"Cape Breton":7,"Nova Scotia":3,"Canada":2,"World":2,"Business":3,"Technology":4,"Health":4,"Sports":3}

def clean(s):
 return re.sub(r"\s+"," ",html.unescape(re.sub(r"<[^>]*>"," ",s or ""))).strip()
def main():
 now=datetime.now(timezone.utc)
 grouped={x:[] for x in LIMITS}; seen=set(); success=0
 cache={}; failures={}
 def read_feed(url):
  if url in cache:return cache[url]
  host=urllib.parse.urlsplit(url).hostname
  if failures.get(host,0)>=3:
   print("Skipping unavailable provider:",host)
   return None
  for attempt in range(2):
   try:
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0 KavanaughDaily/1.1","Accept":"application/rss+xml, application/xml, text/xml"})
    with urllib.request.urlopen(req,timeout=12) as response: xml=response.read(3000000)
    nodes=ET.fromstring(xml).findall("./channel/item")
    if not nodes:raise ValueError("Empty RSS feed")
    cache[url]=nodes;failures[host]=0
    return nodes
   except Exception as exc:
    print("Feed attempt failed:",url,str(exc))
    if attempt==0:time.sleep(2)
  failures[host]=failures.get(host,0)+1
  cache[url]=None
  return None
 def collect(section,topic,url,max_count,source=""):
  nonlocal success
  nodes=read_feed(url)
  if not nodes:return
  success+=1
  count=0
  for n in nodes:
   title=clean(n.findtext("title"));link=(n.findtext("link") or "").strip()
   se=n.find("source");publisher=source or clean(se.text if se is not None else "")
   if publisher and title.endswith(" - "+publisher):title=title[:-(len(publisher)+3)]
   if not title or not link.startswith("https://"):continue
   if section in ("Cape Breton","Nova Scotia"):
    publisher_url = (se.get("url") or "") if se is not None else link
    if not local_story(section,title,clean(n.findtext("description")),publisher,publisher_url,regional_feed=bool(source)):
     print("Rejected non-local headline:",title)
     continue
   try:
    published=parsedate_to_datetime(n.findtext("pubDate"))
    if published.tzinfo is None:continue
    published=published.astimezone(timezone.utc)
   except (ValueError,TypeError,OverflowError):continue
   age=7 if topic=="Cape Breton Eagles" else AGE[section]
   if not now-timedelta(days=age)<=published<=now+timedelta(minutes=10):continue
   norm=re.sub("[^a-z0-9]","",title.lower())[:110]
   if not norm or norm in seen:continue
   seen.add(norm)
   if section=="Sports" and topic=="General":
    for pattern,label in [(r"cape breton eagles","Cape Breton Eagles"),(r"boston bruins","Boston Bruins"),(r"\b(UFC|MMA|PFL)\b","MMA"),(r"\bNHL\b","NHL"),(r"\bNFL\b","NFL"),(r"\bMLB\b","MLB"),(r"\bNBA\b","NBA")]:
     if re.search(pattern,title,re.I):topic_for_item=label;break
    else:topic_for_item=topic
   else:topic_for_item=topic
   grouped[section].append({"id":hashlib.sha256((title+publisher).encode()).hexdigest()[:14],"category":section,"topic":topic_for_item,"title":title[:240],"source":publisher[:90] or "Publisher via Google News","url":link,"published":published.isoformat().replace("+00:00","Z"),"summary":""})
   count+=1
   if count>=max_count:break
 # Query Google for the personalized sections first, then fill from independent sources.
 for section,topic,query,max_count in FEEDS:
  url="https://news.google.com/rss/search?"+urllib.parse.urlencode({"q":query,"hl":"en-CA","gl":"CA","ceid":"CA:en"})
  collect(section,topic,url,max_count)
 for section,topic,url,source,max_count in DIRECT:
  collect(section,topic,url,max_count,source)
 fresh_sections=[section for section,items in grouped.items() if items]
 fresh_count=sum(map(len,grouped.values()))
 if fresh_count<12 or len(fresh_sections)<3:
  raise RuntimeError("Insufficient recent news; keeping the currently published edition for the next retry")
 articles=[]
 for section,limit in LIMITS.items():
  selection=grouped[section]
  selection.sort(key=lambda x:x["published"],reverse=True)
  if section=="Technology":
   # Blend AI, gadgets, security, Canadian technology and digital life.
   topics=["AI","Devices","Security","Canada Tech","Digital Life"]
   balanced=[]
   for round_index in range(4):
    for topic in topics:
     subset=[a for a in selection if a.get("topic")==topic]
     if len(subset)>round_index:
      balanced.append(subset[round_index])
   used={a["id"] for a in balanced}
   selection=balanced+[a for a in selection if a["id"] not in used]
  if section=="Sports":
   # Surface every sport (including MMA) instead of letting one busy league out-crowd others.
   topics=["Cape Breton Eagles","Boston Bruins","MMA","NHL","NFL","MLB","NBA"]
   balanced=[]
   for round_index in range(4):
    for topic in topics:
     subset=[a for a in selection if a.get("topic")==topic]
     if len(subset)>round_index:
      balanced.append(subset[round_index])
   used={a["id"] for a in balanced}
   selection=balanced+[a for a in selection if a["id"] not in used]
  articles.extend(selection[:limit])
 DEST.write_text(json.dumps({"updated_at":datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z"),"edition_status":"live" if len(fresh_sections)==len(LIMITS) else "partial","fresh_sections":fresh_sections,"audio_status":"unavailable","note":"Public RSS headline metadata and outbound publisher links; check original sources for details.","articles":articles},ensure_ascii=False,indent=2)+"\n")
 print("Updated",len(articles),"headlines from",success,"feeds")
if __name__=="__main__":main()
