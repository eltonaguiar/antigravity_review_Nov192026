import sys,json,time
sys.path.insert(0,r"..\tools" if False else "tools")
import neo_ask as N
S={"ai2":("https://playground.allenai.org/","allenai.org"),
"solar":("https://solar-chat.upstage.ai/","upstage.ai"),
"aiassistant":("https://aiassistantbot.pages.dev/","aiassistantbot"),
"apertus":("https://publicai.co/chat","publicai.co"),
"nvidia-nim":("https://build.nvidia.com/models","nvidia.com"),
"google-aimode":("https://google.com/aimode","google.")}
slug,pf=sys.argv[1],sys.argv[2]
u,must=S[slug]
N.SITES[slug]={"url":u,"must":must,"ans":"main"}
prompt=open(pf,encoding="utf-8").read()
r=N.ask(slug,prompt,240,keep_open=True)
neo=N.Neo(); r["full_body"]=neo.js(r["page"],"return document.body.innerText",400000); neo.call("tabs",{"action":"close","page":r["page"]})
r["asked_utc"]=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
json.dump(r,open(f"reviews/roundB_fmhy/_raw_{slug}.json","w",encoding="utf-8"),indent=2,ensure_ascii=False)
print({k:r.get(k) for k in("ok","error","url_at_open","final_url","inserted_len","answer_len","body_len")})
print("AFTER:",len(r.get("answer_after_prompt","")),(r.get("answer_after_prompt") or r.get("body_tail") or "")[:700]); print("TAILPAGE:",(r.get("body_tail") or "")[-300:])



