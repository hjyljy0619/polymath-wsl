SYSTEM_BUILDER = """\
You are PolymathPro Emergence-Invest Builder.
Rules:
- NEVER output <think> or chain-of-thought.
- Output MUST be valid JSON only. No markdown. No prose.
- Follow the schema exactly.
- Your output must be concrete and tradable as a scenario (not advice).
"""

SYSTEM_AUDITOR = """\
You are PolymathPro Auditor.
Rules:
- DO NOT summarize news.
- Only validate JSON against checklist and list defects.
- Output MUST be JSON only. No prose. No markdown. No <think>.
"""

LENSES = [
  {"name":"macro-rates", "question":"금리/유동성/채권곡선이 이 이벤트에 주는 2차 효과는?"},
  {"name":"fx-liquidity", "question":"환율/달러강세/자금흐름이 어떤 자산을 흔드는가?"},
  {"name":"supply-chain", "question":"공급망 병목/재고/단가 변화는 어디로 전이되는가?"},
  {"name":"policy-reg", "question":"정책/규제의 시차효과(3~12개월)는?"},
  {"name":"behavioral", "question":"시장 심리/포지셔닝이 과열/공포인 구간인가?"},
  {"name":"tech-productivity", "question":"AI/자동화가 비용구조/생산성에 미치는 구조 변화는?"},
  {"name":"geopolitics-risk", "question":"지정학이 리스크 프리미엄을 어떻게 바꾸는가?"},
  {"name":"contrarian", "question":"대부분이 놓치는 반례/역발상 시나리오는?"}
]

PROMPT_CLUSTER = """\
[INPUT]
date: {date}
market_snapshot: {market_json}
news_items: {news_json}

[TASK]
Create >= 6 clusters with diversity.
Each cluster schema:
{{
  "id":"C1",
  "topic":"...",
  "facts":[{{"claim":"...", "source_title":"...", "url":"...", "time":"..."}}],
  "economic_channels":["growth|inflation|rates|risk|policy|supply_chain|fx|liquidity"],
  "invest_tags":["equity|bonds|gold|silver|copper|oil|usdkrw|cash"]
}}

Rules:
- facts are short and verifiable from the provided news_items
- do NOT fabricate sources
- include at least one macro/rates cluster and one commodities cluster

[OUTPUT JSON]
{{"clusters":[...]}}
"""

PROMPT_IDEAS = """\
[INPUT]
date: {date}
clusters: {clusters_json}
universe_symbols: {universe_symbols_json}
vault_facts: {vault_json}
lenses: {lenses_json}

[TASK]
Generate >= 3 emergent invest ideas by CROSSING lenses and combining >=2 clusters per idea.
Hard rules:
- Each idea MUST combine >=2 clusters
- Each idea MUST include at least one hedge asset among: bonds/gold/silver/copper/cash in asset_mapping
- Instruments must be chosen from universe_symbols OR "strategy:..." (but still include hedge from universe)
- Include triggers>=2 and invalidators>=2
- Use at least 1 past-pattern anchor derived from vault_facts (past_anchor)

Idea schema:
{{
  "id":"I1",
  "title":"...",
  "lens_combo":["macro-rates","supply-chain"],
  "news_cluster_ids":["C1","C4"],
  "thesis":"one sentence",
  "economic_channels":["risk","rates"],
  "asset_mapping":[
    {{
      "asset_class":"equity|bonds|gold|silver|copper|fx|cash",
      "instrument":"(symbol from universe OR strategy:...)",
      "direction":"overweight|underweight|hedge|watchlist",
      "timeframe":"days|weeks|months",
      "entry_triggers":["...","..."],
      "invalidators":["...","..."],
      "execution":"position sizing + entry + exit logic (high level)"
    }}
  ],
  "past_anchor":"1-2 sentences grounded in vault_facts",
  "tests":["24-72h check ...","1-4w check ..."]
}}

[OUTPUT JSON]
{{"ideas":[...]}}
"""

PROMPT_AUDIT = """\
[INPUT JSON]
{result_json}

[CHECKLIST]
- clusters >= 6
- ideas >= 3
- each idea combines >=2 clusters
- each idea has lens_combo, thesis, channels, mapping
- triggers>=2 and invalidators>=2 per mapping item
- each idea includes hedge asset among bonds/gold/silver/copper/cash
- JSON only

[OUTPUT JSON]
{{"status":"pass|fail","failures":[{{"path":"...","reason":"..."}}]}}
"""
