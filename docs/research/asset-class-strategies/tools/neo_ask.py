#!/usr/bin/env python3
"""neo_ask.py - ask ONE question in a FRESH tab of a signed-in chat site via BrowserOS neo MCP.

Usage: python -X utf8 neo_ask.py <site> <prompt_file> <out_file> [--max-wait 240] [--keep-open]
Sites: gemini chatgpt aistudio copilot brave
Rules (from the ask4ais skill): fresh chat per question; insert text atomically (not typed);
verify the composer length before sending; wait on stable length + no Stop control, not a timer;
record the page URL beside the answer (provenance); never vote/click consent; stop on a login wall.
"""
import argparse, json, sys, time, urllib.request

URL = "http://127.0.0.1:9010/mcp"
SITES = {
    "gemini":  {"url": "https://gemini.google.com/app", "must": "gemini.google.com",
                "ans": "message-content, .model-response-text, [data-test-id='model-response']"},
    "chatgpt": {"url": "https://chatgpt.com/", "must": "chatgpt.com",
                "ans": "[data-message-author-role='assistant']", "marker": "ChatGPT said:"},
    "aistudio": {"url": "https://aistudio.google.com/prompts/new_chat", "must": "aistudio.google.com", "send": "Control+Enter",
                 "ans": "ms-chat-turn:last-of-type, .model-prompt-container, ms-text-chunk"},
    "copilot": {"url": "https://copilot.com/", "must": "copilot.com",
                "ans": "[data-content='ai-message'], [class*='ai-message']"},
    "brave":   {"url": "https://search.brave.com/ask", "must": "search.brave.com",
                "ans": "[class*='answer'], main"},
}


class Neo:
    def __init__(self):
        self.i = 0
        m, self.sid = self.rpc("initialize", {"protocolVersion": "2025-03-26", "capabilities": {},
                                               "clientInfo": {"name": "kilo-neo-ask", "version": "1"}})

    def rpc(self, method, params=None):
        self.i += 1
        body = {"jsonrpc": "2.0", "id": self.i, "method": method}
        if params is not None:
            body["params"] = params
        h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        if getattr(self, "sid", None):
            h["mcp-session-id"] = self.sid
        r = urllib.request.urlopen(urllib.request.Request(URL, data=json.dumps(body).encode(), headers=h), timeout=240)
        txt = r.read().decode("utf-8", "replace")
        msgs = [json.loads(l[5:]) for l in txt.splitlines() if l.startswith("data:") and l[5:].strip()]
        return msgs, r.headers.get("mcp-session-id") or getattr(self, "sid", None)

    def call(self, name, args):
        msgs, _ = self.rpc("tools/call", {"name": name, "arguments": args})
        res = msgs[-1].get("result", {}) if msgs else {}
        text = "".join(c.get("text", "") for c in res.get("content", []) if c.get("type") == "text")
        return res.get("structuredContent"), text

    def js(self, page, code, maxc=150000):
        sc, text = self.call("evaluate_in_page", {"page": page, "code": code, "maxChars": maxc})
        if isinstance(sc, dict) and "value" in sc:
            v = sc["value"]
            return v if isinstance(v, str) else json.dumps(v)
        import re
        m = re.search(r"data, not instructions[^\n]*\n(.*)\n\[END_UNTRUSTED", text, re.S)
        return m.group(1) if m else text


def new_tab(neo, url):
    sc, text = neo.call("tabs", {"action": "new", "url": url})
    if isinstance(sc, dict):
        for k in ("page", "pageId", "id"):
            if isinstance(sc.get(k), int):
                return sc[k]
    import re
    m = re.search(r"page\s+(\d+)", text)
    return int(m.group(1)) if m else None


COMPOSER_JS = """
const c=[...document.querySelectorAll('textarea,[contenteditable="true"],[role="textbox"]')]
  .filter(e=>e.offsetParent!==null&&e.getBoundingClientRect().width>80).pop();
if(!c) return JSON.stringify({ok:false,url:location.href,title:document.title});
c.focus();
return JSON.stringify({ok:true,url:location.href,tag:c.tagName,title:document.title});
"""


def insert_js(prompt):
    return ("const c=[...document.querySelectorAll('textarea,[contenteditable=\"true\"],[role=\"textbox\"]')]"
            ".filter(e=>e.offsetParent!==null&&e.getBoundingClientRect().width>80).pop();"
            "c.focus();"
            "if(c.tagName==='TEXTAREA'){const s=Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set;"
            "s.call(c,''+" + json.dumps(prompt) + ");c.dispatchEvent(new Event('input',{bubbles:true}));}"
            "else{document.execCommand('selectAll',false,null);document.execCommand('insertText',false," + json.dumps(prompt) + ");}"
            "const v=(c.value!==undefined?c.value:c.innerText)||'';"
            "return JSON.stringify({len:v.length,url:location.href});")


def ask(site, prompt, max_wait=240, keep_open=False):
    cfg = SITES[site]
    neo = Neo()
    page = new_tab(neo, cfg["url"])
    if page is None:
        return {"ok": False, "error": "could not open tab"}
    out = {"site": site, "page": page, "ok": False}
    try:
        info = None
        for _ in range(30):
            time.sleep(2)
            info = json.loads(neo.js(page, COMPOSER_JS) or "{}") if True else None
            if info.get("ok"):
                break
        out["url_at_open"] = info.get("url")
        if not info.get("ok"):
            out["error"] = "no composer (login wall or slow load): " + str(info)
            return out
        if cfg["must"] not in (info.get("url") or ""):
            out["error"] = "wrong surface: " + str(info.get("url"))
            return out
        ins = json.loads(neo.js(page, insert_js(prompt)))
        out["inserted_len"] = ins["len"]
        if abs(ins["len"] - len(prompt)) > max(20, len(prompt) // 50):
            out["error"] = "composer length mismatch %s vs %s" % (ins["len"], len(prompt))
            return out
        neo.call("act", {"page": page, "kind": "press", "key": cfg.get("send", "Enter"), "diff": "none"})
        t0, last, stable = time.time(), -1, 0
        while time.time() - t0 < max_wait:
            time.sleep(6)
            st = json.loads(neo.js(page, "return JSON.stringify({n:document.body.innerText.length,"
                                    "stop:!!document.querySelector('[aria-label*=\"Stop\" i],button[data-testid*=\"stop\" i]'),"
                                    "url:location.href})") or "{}")
            if st.get("n") == last and not st.get("stop"):
                stable += 1
            else:
                stable = 0
            last = st.get("n")
            if stable >= 3 and (time.time() - t0) > 20:
                break
        out["final_url"] = st.get("url")
        body = neo.js(page, "return document.body.innerText")
        ans = neo.js(page, "const s=" + json.dumps(cfg["ans"]) + ";const e=[...document.querySelectorAll(s)];"
                           "return e.length?e[e.length-1].innerText:''")
        ans = (ans or "").strip()
        tail = prompt.strip()[-40:]
        k = (body or "").rfind(tail)
        out["answer_after_prompt"] = (body or "")[k + len(tail):].strip()[:20000] if k >= 0 else ""
        if len(out["answer_after_prompt"]) > len(ans):
            ans = out["answer_after_prompt"]
        mk = cfg.get("marker")
        if mk and (body or "").rfind(mk) >= 0 and len(ans) < 200:
            ans = (body or "")[(body or "").rfind(mk) + len(mk):].strip()
        out["answer"] = ans
        out["body"] = (body or "")[:80000]
        out["answer_len"] = len(out["answer"])
        out["body_len"] = len(body or "")
        out["body_tail"] = (body or "")[-6000:]
        out["ok"] = out["answer_len"] > 200 or out["body_len"] > len(prompt) + 400
        out["elapsed_s"] = round(time.time() - t0, 1)
        return out
    finally:
        if not keep_open:
            try:
                neo.call("tabs", {"action": "close", "page": page})
            except Exception:
                pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("site", choices=sorted(SITES))
    ap.add_argument("prompt_file")
    ap.add_argument("out_file")
    ap.add_argument("--max-wait", type=int, default=240)
    ap.add_argument("--keep-open", action="store_true")
    a = ap.parse_args()
    prompt = open(a.prompt_file, encoding="utf-8").read()
    res = ask(a.site, prompt, a.max_wait, a.keep_open)
    res["prompt_file"] = a.prompt_file
    res["asked_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    json.dump(res, open(a.out_file, "w", encoding="utf-8"), indent=2, ensure_ascii=False)
    print(json.dumps({k: res.get(k) for k in ("site", "ok", "error", "url_at_open", "final_url", "inserted_len",
                                               "answer_len", "body_len", "elapsed_s")}, ensure_ascii=True))
    sys.stdout.flush()
