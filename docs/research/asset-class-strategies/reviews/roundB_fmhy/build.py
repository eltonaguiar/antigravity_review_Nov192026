import json,re
def L(f):return json.load(open(f,encoding='utf-8'))
out={}
r=L('_raw_ai2.json');a=r['answer_after_prompt']
a=a.split('Response finished')[0].strip()
out['ai2']=dict(site="Ai2 Playground (playground.allenai.org)",url_at_open=r['url_at_open'],final_url=r['final_url'],asked_utc=r['asked_utc'],prompt_used='full',answer=a,model_label='Olmo-3.1-32B-Instruct (from URL ?model=; fmhy listed Olmo 3.1 32B Think)',truncated=False,notes='No login. Answer harvested from text after prompt echo.')
b=open('_raw_solar_d0e2.txt',encoding='utf-8').read()
s=b.index('WEAKEST CLAIM\nClaim 1',31000);e=b.find('You are a skeptical',s);a=b[s:e].replace('오후 6:32\n생각\n이전 질문:','').strip()
out['solar']=dict(site="Solar Chat (solar-chat.upstage.ai)",url_at_open='https://solar-chat.upstage.ai/',final_url='https://solar-chat.upstage.ai/c/d0e2b9cb-28e8-408e-b646-94030c9b2abf',asked_utc='2026-12-13 (approx 23:3x UTC; first of 3 sends)',prompt_used='full',answer=a,model_label='Solar Mini 4.5 (site shows; fmhy lists Solar Pro 4)',truncated=False,notes='No login. Prompt was sent 3 times (runs 2 and 3: page stayed on a thinking state with no answer text in innerText after 60s; answer taken from chat d0e2 re-opened by URL). Page UI is Korean, answer is English.')
r=L('_raw_google-aimode.json');b=r['full_body']
i=b.index('=== BRIEFING END ===\n1. WEAKEST CLAIM')+len('=== BRIEFING END ===\n');j=b.find("If you'd like to dig deeper",i);a=b[i:j].strip()
out['google-aimode']=dict(site="Google AI Mode (google.com/aimode)",url_at_open=r['url_at_open'],final_url=r['final_url'][:300]+'...[url contains the prompt as q=; truncated here]',asked_utc=r['asked_utc'],prompt_used='short',answer=a,model_label='none shown (fmhy: Gemini; not provenance)',truncated=False,notes='Attempt 1 with full prompt: "That message is too long. Try shortening it." Attempt 2 with promptB_short.txt (7459 B) answered. No login. Worked-example math is rendered one glyph per line by the page.')
for k,v in out.items():
    a=v['answer'];v['answer_len']=len(a);v['model_label_shown_by_site']=v.pop('model_label')
    json.dump(v,open(k+'.json','w',encoding='utf-8'),indent=2,ensure_ascii=False)
    sec=[bool(re.search(p,a,re.I)) for p in ('WEAKEST CLAIM','DEFENDED CLAIM','METHOD FLAWS','NEW IDEAS','WORKED EXAMPLE')]
    print(k,len(a),sec,len(a.split()),re.findall(r'3\.\d\d',a[-700:]),a.count('0.000649'))
