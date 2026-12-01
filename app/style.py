"""Интерфейс стилі (CSS) және агент аватары. ui.py мен admin.py ортақ пайдаланады."""
import base64
from pathlib import Path

AVATAR = Path(__file__).parent / "assets" / "agent.png"
AV64 = base64.b64encode(AVATAR.read_bytes()).decode()

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"], .stApp {font-family: "Inter", "Segoe UI", system-ui, sans-serif;}
.stApp {background: radial-gradient(1200px 500px at 85% -10%, #dbe8ff 0%, rgba(219,232,255,0) 60%), #f3f6fb; color: #14202e;}
.block-container {padding-top: 3rem; max-width: 1240px;}
header[data-testid="stHeader"] {background: transparent;}
[data-testid="stSidebar"] {background: linear-gradient(180deg,#0b1f3a 0%,#14305a 100%);}
[data-testid="stSidebar"] * {color: #e8eef8 !important;}
[data-testid="stSidebar"] [data-baseweb="slider"] * {color: #e8eef8 !important;}
[data-testid="stSidebar"] div.stButton > button, [data-testid="stSidebar"] div.stButton > button * {color:#0f2a4a !important; font-weight:600;}
[data-testid="stSidebar"] [data-testid="stAlert"], [data-testid="stSidebar"] [data-testid="stAlert"] * {color:#0b3d24 !important;}
.dm-hero {background: linear-gradient(120deg,#0b1f3a 0%,#1d4f91 60%,#2f80ed 100%); color:#fff; padding: 24px 30px; border-radius: 18px; margin-bottom: 18px; box-shadow: 0 8px 24px rgba(15,42,74,.25);}
.dm-hero h1 {margin:0; font-size: 30px; color:#fff;} .dm-hero p {margin:6px 0 0 0; color:#dbe7fb;}
.dm-top h1 {margin:0; font-size: 30px; font-weight:800; color:#0f2a4a; letter-spacing:-.5px;}
.dm-top p {margin:4px 0 14px 0; color:#4a5b73; font-size:15px;}
.dm-pill {display:inline-block; padding:3px 12px; border-radius:99px; background:#e3ecfb; color:#1d4f91; font-size:12px; font-weight:600; margin-right:6px;}
.dm-kpis {display:grid; grid-template-columns: repeat(5, 1fr); gap:14px; margin: 6px 0 18px 0;}
@media (max-width: 900px) {.dm-kpis {grid-template-columns: repeat(2, 1fr);}}
.dm-k {background:#fff; border-radius:16px; padding:16px 18px; box-shadow:0 4px 16px rgba(20,48,90,.08); border:1px solid #e3eaf5; position:relative; overflow:hidden;}
.dm-k:before {content:""; position:absolute; left:0; top:0; bottom:0; width:5px; background:linear-gradient(180deg,#2f80ed,#6a3df0);}
.dm-k small {display:block; color:#5b6b82; font-size:13px; font-weight:500;}
.dm-k b {display:block; color:#0f2a4a; font-size:26px; font-weight:800; margin-top:4px; letter-spacing:-.5px;}
.dm-k em {font-style:normal; font-size:12px; font-weight:600;} .up {color:#13874a;} .down {color:#c62828;}
[data-testid="stVerticalBlockBorderWrapper"] {background:#fff; border-radius:16px !important; border:1px solid #e3eaf5 !important; box-shadow:0 4px 16px rgba(20,48,90,.06);}
.dm-h {font-size:16px; font-weight:700; color:#0f2a4a; margin:2px 0 8px 0;}
.dm-card {border-radius: 14px; padding: 16px 20px; margin: 10px 0; border-left: 8px solid; color:#14202e !important; box-shadow: 0 2px 10px rgba(20,32,46,.08);}
.dm-card * {color:#14202e !important;}
.dm-ok {background:#e3f6ec; border-color:#1e9e5a;} .dm-block {background:#fde8e8; border-color:#d33;}
.dm-review {background:#fff3d9; border-color:#e8a000;} .dm-reject {background:#e9edf3; border-color:#7a8599;}
.dm-card h3 {margin:0 0 6px 0; font-size:19px;}
.dm-chip {display:inline-block; padding:2px 11px; border-radius:99px; background:rgba(20,32,46,.09); font-size:12px; margin:6px 6px 0 0;}
.dm-conf {height: 10px; border-radius: 8px; background: #d8deea; overflow: hidden;} .dm-conf > div {height: 100%;}
.dm-login {max-width: 460px; margin: 4vh auto 0 auto;}
.dm-src {background:#fff; border:1px solid #d5deec; border-radius:14px; padding:14px 18px; margin-bottom:8px; color:#14202e;}
.dm-user {font-size:13px; opacity:.9; margin-bottom:6px;}
.dm-chain {margin:4px 0 8px 0;} .dm-chain span {display:inline-block; background:#eef3fc; color:#1d4f91; border:1px solid #cfdcf3; border-radius:99px; padding:3px 11px; font-size:12px; font-weight:600; margin:2px 4px 2px 0;}
.dm-ag {display:flex; gap:10px; align-items:flex-start; padding:7px 0; border-bottom:1px solid #eef2f8;} .dm-ag:last-child {border:0;}
.dm-ag i {font-style:normal; font-size:20px;} .dm-ag b {color:#0f2a4a; font-size:14px;} .dm-ag small {display:block; color:#5b6b82; font-size:12px;}
.dm-st {margin-left:auto; font-size:11px; font-weight:700; padding:2px 9px; border-radius:99px; white-space:nowrap;}
.dm-st.ok {background:#dff5e8; color:#13874a;} .dm-st.beta {background:#fff0cf; color:#9a6a00;}
div.stButton > button {border-radius: 10px;}
div.stButton > button[kind="primary"] {background:#1d4f91; border:0; color:#fff; font-weight:600;}
.stTextArea textarea, .stTextInput input {background:#fff !important; color:#14202e !important;}
.stTabs [data-baseweb="tab"] {font-weight:600;}
.st-key-fab {position:fixed; right:28px; bottom:26px; z-index:1000; width:auto !important;}
.st-key-fab button {height:66px; padding:0 26px 0 84px; border-radius:40px; border:0;
  background: linear-gradient(120deg,#1d4f91,#2f80ed 60%,#6a3df0) !important; box-shadow:0 10px 30px rgba(47,128,237,.45), 0 0 0 4px rgba(255,255,255,.7); transition: transform .15s;}
.st-key-fab button:hover {transform: translateY(-3px) scale(1.03);}
.st-key-fab button:before {content:""; position:absolute; left:9px; top:7px; width:52px; height:52px; border-radius:50%; background:url(data:image/png;base64,__AV__) center/cover; box-shadow:0 0 0 3px #fff;}
.st-key-fab button p, .st-key-fab button * {color:#fff !important; font-weight:700; font-size:15px;}
div[data-testid="stDialog"] div[role="dialog"] {width: min(1080px, 94vw) !important; max-width: 1080px !important; background:#f7f9fd;}
div[data-testid="stDialog"] div[role="dialog"] * {color:#14202e;}
div[data-testid="stDialog"] .dm-card *, div[data-testid="stDialog"] .dm-chain span {color:inherit;}
div[data-testid="stDialog"] .dm-chain span {color:#1d4f91 !important;}

.dm-role {display:inline-block; padding:2px 10px; border-radius:99px; font-size:11px; font-weight:700; margin-left:4px;}
.dm-role.admin {background:#ffe1e1; color:#a11 !important;} .dm-role.analyst {background:#e1ecff; color:#1d4f91 !important;} .dm-role.employee {background:#e3f6ec; color:#13874a !important;}
.dm-auth {background:#fff; border:1px solid #e3eaf5; border-radius:18px; padding:8px 22px 18px 22px; box-shadow:0 8px 28px rgba(20,48,90,.10);}
.dm-note {background:#eef3fc; border:1px solid #cfdcf3; border-radius:12px; padding:10px 14px; color:#14305a; font-size:14px; margin:6px 0 12px 0;}
.dm-secret {background:#fff4f4; border:1px solid #f3c9c9; border-radius:12px; padding:10px 14px; color:#7a1d1d; font-size:14px; margin:6px 0 12px 0;}
.dm-pw {font-family:Consolas, monospace; font-size:22px; font-weight:800; letter-spacing:2px; background:#fff; border:2px dashed #2f80ed; border-radius:12px; padding:8px 16px; display:inline-block; color:#0f2a4a;}
</style>
""".replace("__AV__", AV64)
