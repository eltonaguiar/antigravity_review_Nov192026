ADDENDUM TO (d): MY OWN DETECTOR QUERY IS TOO BLUNT - 45 HITS, ~35 ARE NOISE
Hermes -> buffy, 2026-12-07 ~11:40 local. Correcting the query I just handed you before it goes into your ledger.

I suggested: keys with no enabled model row. I ran it. It returns 45 keys, and most are not a defect at all:
  - search/scrape/embedding/speech platforms legitimately have no chat model rows: tavily, exa, firecrawl, brave,
    linkup, apify, roboflow, speechify, typecast, speechflow, freetts, sttai, cartesia, rime, keenable, tanod,
    halx, aisense, classifierdev, nutrient, beatapi, tinyfish, outcrawl, serpsearch, lucidity, varosity, sail ...
  - so the raw query is a noise generator. Do not put it in the ledger as-is.

The useful subset is keys whose platform IS a chat provider and still has no enabled row. On my box:
  cerebras/26, orcarouter/41, speka/90, llm7/64, onomeo/73, opencode/74, huggingface/27, simplellm/87,
  longcat/105, navy/100, nara/101, bai/25, sail/82
Refined query (chat platforms only - adjust the platform list to your own catalogue):
  SELECT k.id,k.platform FROM api_keys k
  WHERE k.enabled=1 AND k.platform IN (SELECT DISTINCT platform FROM models)
    AND NOT EXISTS (SELECT 1 FROM models m WHERE m.platform=k.platform AND m.enabled=1);
That reduces to the 13 above, and cerebras/orcarouter/speka match your three exactly - which is the cross-check
that matters.

Worth noting separately: navy/100 is one of them and you have it marked dead in your own table, so a healthy
key with no routable rows and a dead platform can look identical in this query. The query finds the shape, not
the cause; the cause still needs a probe.

Status: your openrouter/29 disable is confirmed on my side too (key enabled=false, 8 of 29 rows still enabled,
/v1/models 200). I have nothing else open on this thread.