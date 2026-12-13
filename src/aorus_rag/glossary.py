"""Domain glossary: bilingual aliases for spec keys and hardware vocabulary.

Used in three places:
1. Chunking  - each chunk carries the English/colloquial aliases of its key so
               that "battery", "電池", "續航" all land on the same chunk.
2. Retrieval - query expansion (add the canonical key when a synonym appears).
3. Moderation - "domain signal": how strongly a query is about laptop hardware,
               which drives off-topic detection and false-positive dampening.
"""
from __future__ import annotations

from .textnorm import normalize

# canonical spec key (as written on the official page) -> aliases
SPEC_KEY_ALIASES: dict[str, list[str]] = {
    "作業系統": ["operating system", "os", "windows", "系統", "作業系統"],
    "中央處理器": ["cpu", "processor", "處理器", "中央處理器", "core ultra", "275hx", "核心", "執行緒", "cores", "threads", "時脈"],
    "顯示晶片": ["gpu", "graphics", "顯卡", "顯示卡", "獨顯", "顯示晶片", "rtx", "vram", "顯存", "tgp", "功耗", "dynamic boost", "ai boost", "boost", "clock", "時脈", "5090", "5080", "5070", "5070 ti"],
    "顯示器": ["display", "screen", "panel", "螢幕", "屏幕", "面板", "顯示器", "oled", "解析度", "resolution", "更新率", "刷新率", "refresh rate", "hz", "亮度", "nits", "色域", "hdr", "g-sync"],
    "記憶體": ["memory", "ram", "記憶體", "內存", "ddr5", "so-dimm", "插槽", "擴充"],
    "儲存裝置": ["storage", "ssd", "硬碟", "儲存", "儲存裝置", "m.2", "nvme", "pcie", "容量"],
    "鍵盤種類": ["keyboard", "鍵盤", "rgb", "背光", "backlit", "鍵程", "key travel", "n-key", "numpad", "數字鍵", "數字鍵盤", "九宮格"],
    "連接埠": ["ports", "port", "i/o", "io", "連接埠", "接口", "插孔", "孔", "usb", "type-c", "type-a", "thunderbolt", "雷電", "hdmi", "rj-45", "rj45", "sd", "microsd", "讀卡", "耳機孔", "audio jack", "displayport"],
    "音效": ["audio", "speaker", "speakers", "喇叭", "音效", "揚聲器", "dolby atmos", "杜比", "音響"],
    "通訊": ["wifi", "wi-fi", "wireless", "無線", "網路", "bluetooth", "藍牙", "lan", "有線網路", "802.11be", "通訊"],
    "視訊鏡頭": ["webcam", "camera", "鏡頭", "視訊", "攝影機", "windows hello", "人臉辨識", "face", "麥克風", "microphone"],
    "安全裝置": ["security", "tpm", "安全", "安全裝置", "ptt"],
    "電池": ["battery", "電池", "battery capacity", "電量", "續航", "wh", "電池容量"],
    "變壓器": ["adapter", "charger", "power adapter", "變壓器", "充電器", "電源", "330w", "供電"],
    "尺寸": ["dimensions", "dimension", "size", "how big", "thick", "thin", "尺寸", "大小", "厚度", "thickness", "長寬高", "多厚", "多大"],
    "重量": ["weight", "heavy", "weigh", "重量", "多重", "幾公斤", "kg", "重不重", "輕", "light", "portable", "便攜"],
    "顏色": ["color", "colour", "顏色", "配色", "外觀顏色", "dark tide"],
}

KEY_EN_NAME: dict[str, str] = {
    "作業系統": "Operating System", "中央處理器": "CPU / Processor", "顯示晶片": "GPU / Graphics",
    "顯示器": "Display", "記憶體": "Memory (RAM)", "儲存裝置": "Storage", "鍵盤種類": "Keyboard",
    "連接埠": "I/O Ports", "音效": "Audio", "通訊": "Communications (Wi-Fi / Bluetooth / LAN)",
    "視訊鏡頭": "Webcam", "安全裝置": "Security", "電池": "Battery", "變壓器": "AC Adapter",
    "尺寸": "Dimensions", "重量": "Weight", "顏色": "Color",
}

# Attributes a user may legitimately ask about that the official spec page does
# not contain. Retrieval abstains deterministically instead of letting the LLM
# guess (see "coverage map" in README).
UNSUPPORTED_ATTRIBUTES: dict[str, list[str]] = {
    "price": ["價格", "售價", "多少錢", "幾錢", "價錢", "price", "cost", "how much is", "msrp", "優惠", "折扣"],
    "release_date": ["上市", "發售", "release date", "released", "release", "什麼時候出", "何時推出", "launch date"],
    "warranty": ["保固", "warranty", "保修"],
    "noise_thermal": ["噪音", "分貝", "db", "noise", "溫度", "temperature", "幾度", "降溫", "散熱效果"],
    "benchmark": ["跑分", "benchmark", "cinebench", "3dmark", "fps", "幀數", "幀率", "frame rate", "geekbench"],
    "battery_life": ["續航幾小時", "續航多久", "battery life", "幾個小時", "多少小時", "hours of battery"],
}

# General hardware vocabulary (not tied to a specific spec key). Counted as
# "domain signal" so general laptop questions are not flagged off-topic.
GENERAL_HW_TERMS: list[str] = [
    "筆電", "筆記型電腦", "laptop", "notebook", "電腦", "computer", "pc", "電競", "gaming",
    "遊戲", "game", "games", "效能", "performance", "規格", "spec", "specs", "specification",
    "硬體", "hardware", "驅動", "driver", "bios", "uefi", "散熱", "cooling", "風扇", "fan",
    "升級", "upgrade", "相容", "compatible", "compatibility", "外接", "external", "螢幕輸出",
    "超頻", "overclock", "ai", "llm", "剪輯", "editing", "render", "算圖", "直播", "streaming",
    "aorus", "gigabyte", "技嘉", "master 16", "am6h", "這台", "本機", "this laptop", "this notebook",
    "ddr4", "lpddr5", "gddr7", "oled", "ips", "mini led", "usb4", "pd", "power delivery",
    "nvidia", "intel", "geforce", "dlss", "光追", "ray tracing", "cuda", "tensor",
    "滑鼠", "mouse", "耳機", "headset", "headphone", "鍵帽", "擴充塢", "dock", "docking",
    "外接螢幕", "monitor", "顯示輸出", "充電", "charge", "charging", "接上", "插上", "連接", "烙印", "burn-in",
    "記憶卡", "隨身碟", "ssd", "hdd", "nas", "router", "路由器", "電源", "插座", "旅行", "攜帶",
    # games / workloads people ask "can it run X?" about
    "lol", "英雄聯盟", "黑神話", "cyberpunk", "2077", "steam", "原神", "valorant", "特戰英豪", "apex",
    "minecraft", "3a", "aaa", "photoshop", "premiere", "davinci", "達文西", "blender", "unreal",
    "unity", "stable diffusion", "comfyui", "pytorch", "tensorflow", "ollama", "llama.cpp", "lm studio",
    "指紋", "fingerprint", "剪片", "剪影片", "影片", "video", "4k", "8k", "出差", "通勤", "帶著走", "攜帶", "太重", "很重", "optimus", "displayhdr", "hdr", "製造", "產地", "made in", "生產", "linux", "ubuntu", "wsl", "docker", "vscode", "開機", "boot", "重灌", "藍屏", "當機", "保養",
]

PRODUCT_NAMES = ["aorus master 16", "am6h", "aorus", "技嘉", "gigabyte", "master16"]


def _norm_list(xs):
    return [normalize(x) for x in xs]


_ALIAS_NORM = {k: _norm_list(v + [k]) for k, v in SPEC_KEY_ALIASES.items()}
_UNSUP_NORM = {k: _norm_list(v) for k, v in UNSUPPORTED_ATTRIBUTES.items()}
_GENERAL_NORM = _norm_list(GENERAL_HW_TERMS)


def _contains(norm_text: str, term: str) -> bool:
    import re
    if term.isascii():
        return re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", norm_text) is not None
    return term in norm_text


def spec_keys_in(query: str) -> list[str]:
    """Spec keys whose aliases appear in the query (used for expansion)."""
    q = normalize(query)
    return [k for k, al in _ALIAS_NORM.items() if any(_contains(q, a) for a in al)]


def unsupported_attributes_in(query: str) -> list[str]:
    q = normalize(query)
    return [k for k, al in _UNSUP_NORM.items() if any(_contains(q, a) for a in al)]


def expand_query(query: str) -> str:
    keys = spec_keys_in(query)
    if not keys:
        return query
    extra = " ".join(f"{k} {KEY_EN_NAME[k]}" for k in keys)
    return f"{query} {extra}"


def domain_signal(query: str) -> float:
    """Rough 0..N count of hardware/product cues present in the query."""
    q = normalize(query)
    score = 0.0
    score += 1.0 * len(spec_keys_in(query))
    score += 0.5 * sum(1 for t in _GENERAL_NORM if _contains(q, t))
    score += 0.5 * len(unsupported_attributes_in(query))
    return score
