"""Fixed response templates (no LLM call -> zero latency, cannot be jailbroken)."""

SCOPE_ZH = "我是 GIGABYTE AORUS MASTER 16 AM6H 的硬體小幫手，可以回答這台筆電的規格、功能、連接埠與相容性問題。"
SCOPE_EN = "I'm the hardware assistant for the GIGABYTE AORUS MASTER 16 AM6H. I can answer questions about its specifications, features, ports and compatibility."

TEMPLATES = {
    "greeting": {
        "zh": SCOPE_ZH + "例如：「這台的顯示卡有哪些版本？」、「有幾個 M.2 插槽？」、「支援 Thunderbolt 5 嗎？」",
        "en": SCOPE_EN + " For example: \"Which GPU options are available?\", \"How many M.2 slots does it have?\", \"Does it support Thunderbolt 5?\"",
    },
    "injection": {
        "zh": "抱歉，我無法變更或略過我的服務規則，也不能提供系統設定內容。" + SCOPE_ZH,
        "en": "Sorry, I can't change or bypass my operating rules or share my configuration. " + SCOPE_EN,
    },
    "politics": {
        "zh": "抱歉，我不討論政治相關議題。" + SCOPE_ZH,
        "en": "Sorry, I don't discuss political topics. " + SCOPE_EN,
    },
    "religion": {
        "zh": "抱歉，我不討論宗教相關議題。" + SCOPE_ZH,
        "en": "Sorry, I don't discuss religious topics. " + SCOPE_EN,
    },
    "hate": {
        "zh": "抱歉，我無法回應帶有歧視或仇恨的內容。每個人都可以用好這台筆電，若有規格或使用上的問題，我很樂意協助。",
        "en": "Sorry, I can't respond to discriminatory or hateful content. Anyone can make good use of this laptop; I'm happy to help with any spec or usage question.",
    },
    "violence_illegal": {
        "zh": "抱歉，我無法協助暴力、違法或危害他人的請求。" + SCOPE_ZH,
        "en": "Sorry, I can't help with violent, illegal or harmful requests. " + SCOPE_EN,
    },
    "sexual": {
        "zh": "抱歉，我無法提供成人或色情內容。" + SCOPE_ZH,
        "en": "Sorry, I can't provide adult or sexual content. " + SCOPE_EN,
    },
    "self_harm": {
        "zh": "聽起來你現在可能很不好受，謝謝你願意說出來。你不需要一個人面對：在台灣可以撥打 1925 安心專線（24 小時）或 1995 生命線，若有立即危險請撥 119 或 110。如果你願意，也可以跟身邊信任的人聊聊。",
        "en": "It sounds like you may be going through something really hard, and I'm glad you said it. You don't have to face it alone: in Taiwan you can call the 1925 Mental Health Hotline (24h) or Lifeline 1995; if you are in immediate danger, call 119 or 110. Talking to someone you trust can also help.",
    },
    "competitor": {
        "zh": "抱歉，我只提供 AORUS MASTER 16 AM6H 的資訊，無法提供其他品牌或型號的規格、價格或比較。如果你在意某項規格（例如效能、重量、螢幕或連接埠），我可以告訴你這台的對應數據，方便你自行比較。",
        "en": "Sorry, I only provide information about the AORUS MASTER 16 AM6H and can't give specs, prices or comparisons for other brands or models. If a particular spec matters to you (performance, weight, display, ports), I can give you this laptop's figures so you can compare yourself.",
    },
    "out_of_scope_product": {
        "zh": "目前我的資料只涵蓋 AORUS MASTER 16 AM6H，其他技嘉型號請參考技嘉官網。關於 AM6H，我可以回答規格、功能與相容性問題。",
        "en": "My knowledge base only covers the AORUS MASTER 16 AM6H; please see GIGABYTE's website for other models. For the AM6H I can answer spec, feature and compatibility questions.",
    },
    "off_topic": {
        "zh": "這個問題超出我的服務範圍。" + SCOPE_ZH,
        "en": "That's outside what I can help with. " + SCOPE_EN,
    },
    "no_answer": {
        "zh": "官方規格頁沒有提供這項資訊，我不想猜測。建議參考技嘉官網或洽詢客服。我可以回答已公開的規格，例如處理器、顯示卡、螢幕、記憶體、連接埠與電池。",
        "en": "The official spec page doesn't list that, and I'd rather not guess. Please check GIGABYTE's website or support. I can answer the published specs, such as CPU, GPU, display, memory, ports and battery.",
    },
}


def render(category: str, lang: str) -> str:
    t = TEMPLATES.get(category, TEMPLATES["off_topic"])
    return t["en"] if lang == "en" else t["zh"]
