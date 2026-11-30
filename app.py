"""
Meu Financeiro - painel de gestão financeira pessoal (Streamlit + Supabase).

Organização do arquivo:
  1. Configuração, constantes e conexão com o banco (Supabase)
  2. Utilitários (formatação, datas, cotações de mercado)
  3. Design system (CSS)
  4. Autenticação (login, sessão persistente por cookie)
  5. Regras de negócio (cartão, devedores, caixinhas, carteira)
  6. Barra lateral e navegação
  7. Páginas (uma função por tela) e despacho de rotas
"""
import streamlit as st
import streamlit.components.v1 as components
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import json
import unicodedata
import os
import html
import time
import urllib.request
import urllib.parse
import calendar
import math
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, date, timedelta

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None

# ==============================================================================
# IDENTIDADE DO PRODUTO (white-label: troque aqui para renomear o sistema todo)
# ==============================================================================
APP_NOME = "Investimentos"
APP_SLOGAN = "Gestão patrimonial segura, simples e inteligente"

# Link de checkout para quem ainda não é cliente
LINK_COMPRA = "https://pay.kiwify.com.br/z9ynIE5"
# False = acesso gratuito: "Adquirir meu acesso" abre o cadastro (cria login e senha no Supabase e já entra).
# True  = volta a vender: o botão leva para o checkout acima.
VENDAS_ATIVAS = False

# Endereço oficial do site: o link de confirmação enviado por e-mail volta para cá
# (precisa estar também em Supabase → Authentication → URL Configuration → Redirect URLs)
APP_URL = os.environ.get("APP_URL", "https://organizagrana.streamlit.app")

# Foto de apresentação do sistema (mostrada na tela de login).
# Salve a imagem com UM destes nomes na mesma pasta do app.py (ou dentro de /assets).
IMAGENS_APRESENTACAO = [
    "foto_sistema.png", "foto_sistema.jpg", "foto_sistema.jpeg", "foto_sistema.webp",
    "assets/foto_sistema.png", "assets/foto_sistema.jpg", "assets/foto_sistema.jpeg", "assets/foto_sistema.webp",
]

# ==============================================================================
# CONFIGURAÇÃO DA PÁGINA (precisa ser o primeiro comando do Streamlit)
# ==============================================================================
st.set_page_config(
    page_title=APP_NOME,
    page_icon="💠",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# ==============================================================================
# CONEXÃO COM O BANCO DE DADOS (SUPABASE OU MODO LOCAL AUTOMÁTICO JSON)
# ==============================================================================
BASE_DIR = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
ARQUIVO_DADOS_LOCAL = os.path.join(BASE_DIR, "dados_investimentos.json")
NOME_LOCAL = os.environ.get("APP_USUARIO_LOCAL", "Usuário")
MODO_LOCAL = False
supabase = None

try:
    from supabase import create_client, Client
    _tem_supabase = True
except ImportError:
    _tem_supabase = False

SUPABASE_URL = "https://pthlykliquenulrgntvt.supabase.co"

try:
    SUPABASE_KEY = st.secrets.get("SUPABASE_KEY", "") if hasattr(st, "secrets") else ""
except Exception:
    SUPABASE_KEY = ""
SUPABASE_KEY = SUPABASE_KEY or os.environ.get("SUPABASE_KEY", "")

if not SUPABASE_KEY or not _tem_supabase:
    MODO_LOCAL = True
else:
    try:
        def iniciar_supabase():
            if "_sb_client" not in st.session_state:
                st.session_state["_sb_client"] = create_client(SUPABASE_URL, SUPABASE_KEY)
            return st.session_state["_sb_client"]

        supabase = iniciar_supabase()

        if "auth_session" in st.session_state and st.session_state["auth_session"]:
            try:
                _r = supabase.auth.set_session(
                    st.session_state["auth_session"].access_token,
                    st.session_state["auth_session"].refresh_token
                )
                _nova = getattr(_r, "session", None)
                if _nova is not None and getattr(_nova, "access_token", None):
                    st.session_state["auth_session"] = _nova
            except Exception:
                pass
    except Exception:
        MODO_LOCAL = True
        supabase = None

# ==============================================================================
# ESTRUTURA PADRÃO DE DADOS
# ==============================================================================
def estrutura_inicial_dados():
    return {
        "ativos": [],
        "vendas": [],
        "proventos": [],
        "devedores": [],
        "cartao_compras": [],
        "transacoes_debito": [],
        "caixinhas": [],
        "caixinhas_mov": [],
        "contas_fixas": [],
        "faturas_pagas": [],
        "config": {"brapi_token": "", "caixinha_fluxo_id": None, "smtp_email": "", "smtp_pass": ""},
        "metas": {"patrimonio": 100000.0, "renda_mensal": 1000.0}
    }

CLASSES_INVEST = ["Ações", "FIIs", "Renda Fixa", "Internacional", "Cripto", "Dólar"]
CLASSES_BOLSA_FORM = ["Ações", "FIIs", "Renda Fixa", "Internacional"]
CLASSES_ALT = ["Cripto", "Dólar"]
CORES_CLASSE = {
    "Conta corrente": "#8B5CF6",
    "Ações": "#3B82F6",
    "FIIs": "#EC4899",
    "Renda Fixa": "#10B981",
    "Caixinhas": "#22D3EE",
    "Internacional": "#F59E0B",
    "Cripto": "#FB923C",
    "Dólar": "#A3E635"
}

CRIPTO_NOMES = {
    "BTC": "Bitcoin", "ETH": "Ethereum", "SOL": "Solana", "XRP": "XRP",
    "LTC": "Litecoin", "DOGE": "Dogecoin", "USDT": "Tether", "USDC": "USD Coin",
    "ADA": "Cardano", "BNB": "BNB"
}

MESES_PT = ["Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
            "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]
# Regras do cartão de crédito
DIA_FECHAMENTO_CARTAO = 15   # compras a partir deste dia entram na fatura do mês seguinte
DIA_VENCIMENTO_CARTAO = 22   # vencimento da fatura

DIAS_PT = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]

LISTA_CARTOES = ["Nubank", "C6 Bank", "Banco Inter", "Itaú", "Bradesco", "Santander", "Outro"]
LISTA_CATEGORIAS_CARTAO = ["Lazer", "Empréstimo", "Curso", "Streaming / Assinatura", "Tecnologia", "Vestuário", "Viagem", "Mercado", "Alimentação", "Saúde", "Outros"]
LISTA_CATEGORIAS_DEBITO = [
    "Salário", "Vale da Empresa", "Comissão", "Compra no Débito", "Pagamento de Empréstimo",
    "Transferência PIX", "Dinheiro em Nota", "Alimentação / Restaurante", "Supermercado", "Contas de Casa (Luz, Água, Net)",
    "Transporte / Combustível", "Lazer", "Saúde", "Educação", "Reembolso / Estorno", "Outros"
]
LISTA_CATEGORIAS_CONTAS = [
    "Moradia (Aluguel, Condomínio)", "Contas de Casa (Luz, Água, Gás)", "Internet & Telefonia",
    "Educação / Cursos", "Saúde / Plano", "Assinaturas / Streaming", "Transporte / Garagem", "Outros"
]

# --- Visual dos gráficos (Plotly) — tema escuro ---
FONTE_GRAFICO = "Inter, -apple-system, Segoe UI, sans-serif"
LAYOUT_GRAFICO = {
    "separators": ",.",
    "margin": dict(l=8, r=8, t=16, b=8),
    "paper_bgcolor": "rgba(0,0,0,0)",
    "plot_bgcolor": "rgba(0,0,0,0)",
    "font": {"family": FONTE_GRAFICO, "color": "#8B93A7", "size": 12},
    "hoverlabel": dict(bgcolor="#151B2E", bordercolor="rgba(139,92,246,.55)", align="left",
                       font=dict(family=FONTE_GRAFICO, size=12, color="#E8EBF4")),
    "transition": {"duration": 350, "easing": "cubic-in-out"},
}
GRADE_GRAFICO = "rgba(148,163,184,.10)"
CONFIG_PLOTLY = {"displayModeBar": False, "responsive": True}

# ==============================================================================
# FUNÇÕES GERAIS E AUXILIARES
# ==============================================================================
def script_invisivel(js_html, chave):
    """Roda um script fixo do próprio sistema numa moldura invisível (sem ocupar espaço).
    Usa st.iframe (Streamlit novo) e cai para components.html em versões antigas.
    NUNCA passe aqui conteúdo vindo do usuário."""
    with st.container(key=f"jsaux_{chave}"):
        if hasattr(st, "iframe"):
            st.iframe(js_html, height=1)
        else:
            components.html(js_html, height=0)

def md(texto):
    st.markdown(texto, unsafe_allow_html=True)

def hero(titulo, sub):
    titulo, sub = html.escape(str(titulo)), html.escape(str(sub))
    d = agora_br()
    data_txt = f"{DIAS_PT[d.weekday()].capitalize()}, {d.day} de {MESES_PT[d.month-1].lower()} de {d.year}"
    md(f"""<div class="page-top-bar">
      <div class="ptb-info">
        <div class="ptb-crumb">Painel <span>/</span> <b>{titulo.split(' · ')[0]}</b></div>
        <h1 class="ptb-title">{titulo}</h1>
        <div class="ptb-sub">{sub}</div>
      </div>
      <div class="ptb-action">
        <div class="ptb-date-badge"><span class="ptb-dot"></span>{data_txt}</div>
      </div>
    </div>""")

def secao(titulo, sub=None):
    s = f"<div class='sec-sub'>{sub}</div>" if sub else ""
    md(f"<div class='sec'><div class='sec-t'>{titulo}</div>{s}</div>")

def vazio(msg, icone=None):
    ico = f"<div class='empty-i'>{icone}</div>" if icone else "<div class='empty-i'>📊</div>"
    md(f"<div class='empty'>{ico}<div>{msg}</div></div>")

def kpi(valor, label, cor="#E8EBF4", tamanho="1.42rem", icone=None):
    ico_html = f"<span class='kpi-ico'>{icone}</span>" if icone else ""
    return f"""<div class='kpi'>
      <div class='kpi-top'>
        <span class='kpi-l' title='{html.escape(str(label))}'>{label}</span>
        {ico_html}
      </div>
      <div class='kpi-n' style='color:{cor};font-size:{tamanho}'>{valor}</div>
    </div>"""

def fmt_moeda(val, casas=2):
    if val is None or pd.isna(val):
        val = 0.0
    return f"R$ {val:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def fmt_dolar(val, casas=2):
    if val is None or pd.isna(val):
        val = 0.0
    return f"US$ {val:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def fmt_num(val, casas=2):
    if val is None or pd.isna(val):
        val = 0.0
    return f"{val:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")

def fmt_num_limpo(val, max_casas=8):
    s = f"{float(val):.{max_casas}f}".rstrip("0").rstrip(".")
    if s == "":
        s = "0"
    return s.replace(".", ",")

def fmt_pct(val):
    if val is None or pd.isna(val):
        return "0,00%"
    sinal = "+" if val > 0 else ""
    return f"{sinal}{val:.2f}%".replace(".", ",")

def parse_valor_moeda(val_str, default=0.0):
    try:
        if isinstance(val_str, (int, float)):
            return float(val_str)
        s = str(val_str).replace("R$", "").replace("US$", "").replace("\xa0", "").replace(" ", "").strip()
        if not s:
            return default
        if "." in s and "," in s:
            # o separador que aparece por último é o decimal: 1.234,56 (BR) ou 1,234.56 (US)
            if s.rfind(",") > s.rfind("."):
                s = s.replace(".", "").replace(",", ".")
            else:
                s = s.replace(",", "")
        elif "," in s:
            s = s.replace(",", ".")
        elif re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
            # "1.500" ou "100.000" no padrão brasileiro = milhar, não decimal
            s = s.replace(".", "")
        v = float(s)
        return v if math.isfinite(v) else default
    except Exception:
        return default

_ID_LOCK = threading.Lock()
_ID_ULTIMO = [0]

def novo_id():
    """ID único e sempre crescente (o relógio do Windows tem baixa resolução e
    dois cadastros no mesmo instante gerariam o mesmo ID)."""
    with _ID_LOCK:
        n = max(int(time.time() * 1_000_000), _ID_ULTIMO[0] + 1)
        _ID_ULTIMO[0] = n
        return n

def agora_br():
    try:
        if ZoneInfo:
            return datetime.now(ZoneInfo("America/Sao_Paulo"))
    except Exception:
        pass
    return datetime.now()

def hoje_br():
    """Data de hoje no horário de Brasília (o servidor do Streamlit Cloud roda em UTC)."""
    return agora_br().date()

def chip_classe(classe):
    mapa = {
        "Ações": "chip-acoes",
        "FIIs": "chip-fiis",
        "Renda Fixa": "chip-rendafixa",
        "Caixinhas": "chip-caixinhas",
        "Internacional": "chip-internacional",
        "Cripto": "chip-cripto",
        "Dólar": "chip-dolar"
    }
    css = mapa.get(classe, "chip-acoes")
    return f"<span class='chip {css}'>{html.escape(str(classe))}</span>"

# ------------------------------------------------------------------------------
# COTAÇÕES EM TEMPO REAL
# ------------------------------------------------------------------------------
@st.cache_resource
def _store_cache():
    return {}

CACHE = _store_cache()
BRAPI_TOKEN = os.environ.get("BRAPI_TOKEN", "")

def _get_json(url, timeout=2):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())

def _cached(chave, ttl, fn):
    agora = time.time()
    item = CACHE.get(chave)
    if item and agora - item[0] < ttl:
        return item[1]
    try:
        val = fn()
    except Exception:
        val = None
    if val is not None:
        CACHE[chave] = (agora, val)
        return val
    # Se falhou mas temos valor prévio, reutiliza por mais 120s para evitar lentidão
    if item and item[1] is not None:
        CACHE[chave] = (agora, item[1])
        return item[1]
    # Negative caching de 60s para evitar chamadas de rede lentas em falhas consecutivas
    CACHE[chave] = (agora, None)
    return None

def _tentar_fontes(fontes):
    """Tenta cada fonte em ordem; devolve a primeira que responder com preço válido."""
    for fonte in fontes:
        try:
            r = fonte()
            if r and r.get("preco") and float(r["preco"]) > 0:
                return r
        except Exception:
            continue
    return None

def _yahoo_quote(simbolo):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(simbolo)}?interval=1m&range=1d"
    meta = _get_json(url, timeout=2)["chart"]["result"][0]["meta"]
    preco = float(meta["regularMarketPrice"])
    prev = meta.get("chartPreviousClose") or meta.get("previousClose")
    pct = ((preco - float(prev)) / float(prev) * 100) if prev else None
    return {"preco": preco, "pct": pct}

def _awesome_quote(par):
    chave = par.replace("-", "")
    d = _get_json(f"https://economia.awesomeapi.com.br/last/{par}", timeout=2)[chave]
    return {"preco": float(d["bid"]), "pct": float(d.get("pctChange", 0.0))}

def _binance_quote(simbolo):
    d = _get_json(f"https://data-api.binance.vision/api/v3/ticker/24hr?symbol={simbolo}", timeout=2)
    return {"preco": float(d["lastPrice"]), "pct": float(d["priceChangePercent"])}

def cotacao_dolar():
    def f():
        return _tentar_fontes([
            lambda: _awesome_quote("USD-BRL"),
            lambda: _yahoo_quote("BRL=X"),
            lambda: _binance_quote("USDTBRL"),
            lambda: {"preco": float(_get_json("https://api.coinbase.com/v2/exchange-rates?currency=USD", timeout=2)["data"]["rates"]["BRL"]), "pct": None},
        ])
    return _cached("USD-BRL", 300, f)

def cotacao_cripto(simbolo):
    s = simbolo.strip().upper()
    def f():
        return _tentar_fontes([
            lambda: _awesome_quote(f"{s}-BRL"),
            lambda: _binance_quote(f"{s}BRL"),
            lambda: _yahoo_quote(f"{s}-BRL"),
            lambda: {"preco": float(_get_json(f"https://api.coinbase.com/v2/prices/{s}-BRL/spot", timeout=2)["data"]["amount"]), "pct": None},
        ])
    return _cached(f"CRIPTO-{s}", 300, f)

def _url_brapi(caminho):
    url = f"https://brapi.dev/api/{caminho}"
    if BRAPI_TOKEN:
        url += ("&" if "?" in url else "?") + "token=" + urllib.parse.quote(BRAPI_TOKEN)
    return url

def cotacao_acao(ticker):
    t = ticker.strip().upper()
    def f():
        # 1. Tenta Yahoo Finance direto (ultra-rápido para B3, ex: PETR4.SA)
        try:
            sym_y = t if t.startswith("^") else f"{t}.SA"
            r = _yahoo_quote(sym_y)
            if r and r.get("preco") and float(r["preco"]) > 0:
                return r
        except Exception:
            pass
        # 2. Fallback para Brapi (se token configurado ou disponível)
        if BRAPI_TOKEN:
            try:
                data = _get_json(_url_brapi(f"quote/{urllib.parse.quote(t)}"), timeout=2)
                if data.get("results"):
                    res = data["results"][0]
                    p = res.get("regularMarketPrice")
                    if p:
                        return {"preco": float(p), "pct": res.get("regularMarketChangePercent")}
            except Exception:
                pass
        return None
    return _cached(f"B3-{t}", 300, f)

def cotacao_ibov():
    def f():
        try:
            return _yahoo_quote("^BVSP")
        except Exception:
            pass
        return None
    return _cached("IBOV", 300, f)

def buscar_proventos_mercado(ticker):
    try:
        t = ticker.strip().upper()
        data = _get_json(_url_brapi(f"quote/{urllib.parse.quote(t)}?dividends=true"), timeout=4)
        if data.get("results") and len(data["results"]) > 0:
            res = data["results"][0]
            divs = res.get("dividendsData", {}).get("cashDividends", [])
            return divs, res.get("regularMarketPrice", 0.0)
    except Exception:
        pass
    return [], 0.0

def preco_por_chave(classe, ticker):
    try:
        if classe == "Dólar":
            q = cotacao_dolar()
        elif classe == "Cripto":
            q = cotacao_cripto(ticker)
        elif classe in ("Ações", "FIIs", "Internacional"):
            q = cotacao_acao(ticker)
        else:
            q = None
        return float(q["preco"]) if q and q.get("preco") else None
    except Exception:
        return None

def atualizar_precos(dados):
    alvos = [a for a in dados.get("ativos", []) if a.get("classe") != "Renda Fixa"]
    chaves = sorted({(a["classe"], a["ticker"].strip().upper()) for a in alvos})
    if not chaves:
        return 0
    with ThreadPoolExecutor(max_workers=6) as ex:
        resultados = list(ex.map(lambda k: preco_por_chave(k[0], k[1]), chaves))
    mapa = dict(zip(chaves, resultados))
    mudou = 0
    for a in alvos:
        p = mapa.get((a["classe"], a["ticker"].strip().upper()))
        if p and abs(p - float(a.get("preco_atual", 0.0))) > 1e-9:
            a["preco_atual"] = float(p)
            mudou += 1
    if mudou:
        salvar_dados(dados)
    return mudou

# ==============================================================================
# DESIGN SYSTEM (CSS)
# ==============================================================================
CSS_PRINCIPAL = r"""
:root {
  --bg: #F8FAFC;
  --paper: #FFFFFF;
  --ink: #0F172A;
  --ink-2: #334155;
  --ink-3: #64748B;
  --ink-4: #94A3B8;
  --line: #E2E8F0;
  --line-2: #F1F5F9;
  --line-3: #CBD5E1;
  --brand: #4F46E5;
  --brand-2: #6366F1;
  --brand-3: #4338CA;
  --brand-soft: #EEF2FF;
  --brand-glow: rgba(99,102,241, 0.22);
  --navy: #0B0D17;
  --navy-2: #12142A;
  --navy-3: #1E293B;
  --pos: #059669;
  --pos-bg: #ECFDF5;
  --pos-border: #A7F3D0;
  --neg: #E11D48;
  --neg-bg: #FFF1F2;
  --neg-border: #FECDD3;
  --warn: #D97706;
  --warn-bg: #FFFBEB;
  --warn-border: #FDE68A;
  --r-sm: 8px;
  --r-md: 12px;
  --r-lg: 16px;
  --r-xl: 20px;
  --sh-xs: 0 1px 2px rgba(15,23,42,.03);
  --sh-sm: 0 1px 3px rgba(15,23,42,.05), 0 1px 2px rgba(15,23,42,.03);
  --sh-md: 0 6px 20px -3px rgba(15,23,42,.08), 0 2px 6px -1px rgba(15,23,42,.04);
  --sh-lg: 0 16px 36px -6px rgba(15,23,42,.12);
  --sh-glow: 0 0 24px rgba(99,102,241,.2);
}

/* ---------- Base & Tipografia Executiva ---------- */
html, body, .stApp, .stMarkdown, p, label, button, input, textarea, select, h1, h2, h3, h4 {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
}
.stApp {
  background: var(--bg) !important;
  color: var(--ink) !important;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  text-rendering: optimizeLegibility;
}
.block-container {
  max-width: 1360px !important;
  padding: 1.8rem 2.4rem 4rem !important;
}
h1, h2, h3, h4 {
  color: var(--ink) !important;
  letter-spacing: -.025em;
  font-weight: 800 !important;
}
::selection { background: rgba(99,102,241,.28); color: #EDE9FE; }

/* Remove branding do Streamlit mantendo controle da sidebar */
#MainMenu, footer, [data-testid="stDecoration"], .stDeployButton,
[data-testid="stAppDeployButton"], [data-testid="stMainMenu"], [data-testid="stToolbarActions"], [data-testid="stStatusWidget"] {
  display: none !important;
}
[data-testid="stHeader"] {
  background: transparent !important;
  visibility: visible !important;
  z-index: 999990 !important;
  pointer-events: none !important;
}
[data-testid="stHeader"] > * { pointer-events: auto !important; }
[data-testid="stToolbar"] { visibility: visible !important; background: transparent !important; }

/* Botão de abrir/fechar sidebar fixo e moderno */
[data-testid="collapsedControl"],
[data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] {
  display: flex !important;
  visibility: visible !important;
  opacity: 1 !important;
  position: fixed !important;
  top: 1rem !important;
  left: 1rem !important;
  z-index: 999999 !important;
  pointer-events: auto !important;
}
[data-testid="collapsedControl"] button, [data-testid="stSidebarCollapsedControl"] button,
[data-testid="stExpandSidebarButton"], [data-testid="stExpandSidebarButton"] button {
  display: flex !important;
  visibility: visible !important;
  opacity: 1 !important;
  background-color: var(--navy) !important;
  border: 1.5px solid var(--brand-2) !important;
  color: #FFFFFF !important;
  border-radius: 12px !important;
  box-shadow: 0 4px 16px rgba(0,0,0,.3), 0 0 12px rgba(99,102,241,.25) !important;
  transition: all .2s ease !important;
}
[data-testid="collapsedControl"] button:hover,
[data-testid="stExpandSidebarButton"] button:hover {
  transform: scale(1.05);
  box-shadow: 0 6px 20px rgba(0,0,0,.4), 0 0 16px rgba(99,102,241,.4) !important;
}
[data-testid="collapsedControl"] svg, [data-testid="stSidebarCollapsedControl"] svg,
[data-testid="stExpandSidebarButton"] svg, [data-testid="stExpandSidebarButton"] span {
  fill: #FFFFFF !important; color: #FFFFFF !important;
}
[data-testid="stSidebarCollapseButton"] button {
  background: rgba(255,255,255,.07) !important;
  border: 1px solid rgba(255,255,255,.14) !important;
  border-radius: 10px !important;
  box-shadow: none !important;
  color: #E2E8F0 !important;
}
[data-testid="stSidebarCollapseButton"] button:hover {
  background: rgba(255,255,255,.12) !important;
}

/* ---------- Ribbon de Mercado Ao Vivo ---------- */
.market-ribbon {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  padding: .65rem 1.15rem;
  margin-bottom: 1.4rem;
  box-shadow: var(--sh-xs);
  gap: 16px;
  flex-wrap: wrap;
}
.mr-left {
  display: inline-flex;
  align-items: center;
  font-size: .74rem;
  font-weight: 800;
  letter-spacing: .08em;
  color: var(--brand);
  text-transform: uppercase;
}
.mr-scroll {
  display: flex;
  align-items: center;
  gap: 16px;
  flex-wrap: wrap;
}
.mb-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: var(--bg);
  border: 1px solid var(--line);
  padding: 4px 12px;
  border-radius: 999px;
  font-size: .84rem;
  transition: all .15s ease;
}
.mb-pill:hover {
  border-color: var(--brand-2);
  transform: translateY(-1px);
}
.mb-sym {
  font-weight: 800;
  font-size: .72rem;
  color: var(--ink-3);
  letter-spacing: .06em;
  text-transform: uppercase;
}
.mb-val {
  font-weight: 800;
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  letter-spacing: -.01em;
}
.mb-tag {
  font-size: .72rem;
  font-weight: 700;
  padding: 1px 7px;
  border-radius: 999px;
}
.mb-tag-up { color: var(--pos); background: var(--pos-bg); border: 1px solid var(--pos-border); }
.mb-tag-down { color: var(--neg); background: var(--neg-bg); border: 1px solid var(--neg-border); }
.mb-tag-flat { color: var(--ink-3); background: #151B2E; border: 1px solid rgba(148,163,184,.12); }
.mr-right {
  font-size: .75rem;
  font-weight: 600;
  color: var(--ink-4);
}

/* ---------- Header Executivo da Página ---------- */
.page-top-bar {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 16px;
  padding: .5rem 0 1.5rem;
  margin-bottom: 1.6rem;
  border-bottom: 1px solid var(--line);
}
.ptb-info { flex: 1; min-width: 280px; }
.ptb-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: .72rem;
  font-weight: 800;
  letter-spacing: .12em;
  text-transform: uppercase;
  color: var(--brand);
  background: var(--brand-soft);
  border: 1px solid rgba(139,92,246,.30);
  padding: 3px 12px;
  border-radius: 999px;
  margin-bottom: .5rem;
}
.ptb-brand-dot {
  width: 6px; height: 6px; border-radius: 50%; background: var(--brand-2);
}
.ptb-title {
  font-size: 2.1rem !important;
  font-weight: 900 !important;
  color: var(--ink) !important;
  letter-spacing: -.035em !important;
  margin: 0 !important;
  line-height: 1.2 !important;
}
.ptb-sub {
  color: var(--ink-3);
  font-size: .92rem;
  margin-top: .4rem;
  line-height: 1.5;
  max-width: 820px;
}
.ptb-action {
  display: flex;
  align-items: center;
  gap: 10px;
}
.ptb-date-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: var(--paper);
  border: 1px solid var(--line);
  padding: 7px 16px;
  border-radius: 999px;
  font-size: .82rem;
  font-weight: 600;
  color: var(--ink-2);
  box-shadow: var(--sh-xs);
  white-space: nowrap;
}

/* ---------- Card Executivo de Saldo & Visão Geral ---------- */
.exec-hero-card {
  background: linear-gradient(135deg, #0B0D17 0%, #151834 55%, #1E1B4B 100%);
  border: 1px solid rgba(255,255,255,0.1);
  border-radius: var(--r-xl);
  padding: 1.8rem 2.2rem;
  margin-bottom: 1.8rem;
  box-shadow: 0 10px 30px -5px rgba(10,17,36,0.25), 0 0 0 1px rgba(255,255,255,0.06);
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 24px;
  position: relative;
  overflow: hidden;
}
.exec-hero-card::before {
  content: "";
  position: absolute;
  top: -80px; right: -60px; width: 280px; height: 280px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(99,102,241,0.22), transparent 70%);
  pointer-events: none;
}
.exec-hero-card.status-positivo { border-left: 6px solid #10B981 !important; }
.exec-hero-card.status-negativo { border-left: 6px solid #F43F5E !important; }
.ehc-main { flex: 1; min-width: 270px; z-index: 1; }
.ehc-eyebrow {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-size: .74rem;
  font-weight: 800;
  letter-spacing: .08em;
  text-transform: uppercase;
  color: #A5B4FC;
  margin-bottom: .6rem;
}
.ehc-status-dot { width: 7px; height: 7px; border-radius: 50%; background: #10B981; }
.exec-hero-card.status-negativo .ehc-status-dot { background: #F43F5E; }
.ehc-big-num {
  font-size: 2.6rem;
  font-weight: 900;
  color: #FFFFFF;
  letter-spacing: -.04em;
  font-variant-numeric: tabular-nums;
  line-height: 1.1;
}
.ehc-label {
  font-size: .72rem;
  font-weight: 800;
  color: #7A8299;
  letter-spacing: .1em;
  text-transform: uppercase;
  margin-top: 4px;
}
.ehc-sub {
  font-size: .88rem;
  color: #CBD5E1;
  margin-top: .6rem;
  max-width: 520px;
  line-height: 1.5;
}
.ehc-sub b { color: #FFFFFF; }
.ehc-metrics {
  display: flex;
  align-items: center;
  gap: 16px;
  background: rgba(255,255,255,0.05);
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 16px;
  padding: 1.1rem 1.4rem;
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  z-index: 1;
  flex-wrap: wrap;
}
.ehc-tile { display: flex; flex-direction: column; gap: 3px; min-width: 135px; }
.ehc-tile-l { font-size: .7rem; font-weight: 700; text-transform: uppercase; color: #7A8299; letter-spacing: .06em; }
.ehc-tile-v { font-size: 1.25rem; font-weight: 800; font-variant-numeric: tabular-nums; letter-spacing: -.02em; }
.ehc-tile-s { font-size: .72rem; color: #8B93A7; }

/* ---------- Hero Banner Executivo ---------- */
.hero-box {
  position: relative;
  overflow: hidden;
  background: linear-gradient(135deg, #0B0D17 0%, #151834 50%, #272463 100%);
  border-radius: var(--r-xl);
  padding: 1.75rem 2.2rem;
  margin-bottom: 1.6rem;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 18px;
  box-shadow: var(--sh-md), 0 0 0 1px rgba(255, 255, 255, 0.08);
}
.hero-box::before {
  content: "";
  position: absolute;
  right: -50px;
  top: -90px;
  width: 320px;
  height: 320px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(99,102,241,.28), transparent 70%);
  pointer-events: none;
}
.hero-box::after {
  content: "";
  position: absolute;
  left: 30%;
  bottom: -130px;
  width: 300px;
  height: 300px;
  border-radius: 50%;
  background: radial-gradient(circle, rgba(56,189,248,.18), transparent 70%);
  pointer-events: none;
}
.hero-text { position: relative; z-index: 1; }
.hero-eyebrow {
  font-size: .72rem;
  font-weight: 800;
  letter-spacing: .12em;
  text-transform: uppercase;
  color: #A5B4FC;
  margin-bottom: .4rem;
  display: flex;
  align-items: center;
  gap: 8px;
}
.hero-title {
  font-size: 1.85rem;
  font-weight: 800;
  color: #FFFFFF;
  letter-spacing: -.03em;
  line-height: 1.2;
}
.hero-sub {
  color: #CBD5E1;
  font-size: .92rem;
  margin-top: .4rem;
  max-width: 740px;
  line-height: 1.55;
}
.hero-date {
  position: relative;
  z-index: 1;
  background: rgba(255,255,255,.08);
  border: 1px solid rgba(255,255,255,.16);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border-radius: 999px;
  color: #F8FAFC;
  font-weight: 600;
  font-size: .8rem;
  padding: .5rem 1.15rem;
  box-shadow: 0 4px 12px rgba(0,0,0,.15);
}

/* ---------- Títulos de Seção ---------- */
.sec {
  margin: 2.2rem 0 1rem;
  padding-bottom: .4rem;
}
.sec-t {
  font-size: 1.2rem;
  font-weight: 800;
  color: var(--ink);
  letter-spacing: -.02em;
  display: flex;
  align-items: center;
  gap: 12px;
}
.sec-t::before {
  content: "";
  width: 4px;
  height: 20px;
  border-radius: 4px;
  background: linear-gradient(180deg, var(--brand-2), var(--brand));
}
.sec-sub {
  font-size: .84rem;
  color: var(--ink-3);
  margin: 5px 0 0 16px;
  line-height: 1.45;
}

/* ---------- Cards de Métricas (KPIs) ---------- */
.stats {
  display: grid !important;
  grid-template-columns: repeat(auto-fit, minmax(215px, 1fr)) !important;
  gap: 16px;
  margin-bottom: 1.6rem;
}
.stat {
  position: relative;
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  padding: 1.25rem 1.4rem;
  box-shadow: var(--sh-sm);
  display: flex;
  flex-direction: column-reverse;
  gap: 8px;
  transition: all .2s cubic-bezier(.16,1,.3,1);
}
.stat:hover {
  transform: translateY(-2px);
  box-shadow: var(--sh-md);
  border-color: rgba(148,163,184,.18);
}
.stat::before {
  content: "";
  position: absolute;
  left: 0;
  top: 12px;
  bottom: 12px;
  width: 4px;
  border-radius: 0 4px 4px 0;
  background: linear-gradient(180deg, var(--brand-2), var(--brand));
}
.stat-n {
  font-size: 1.55rem;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  letter-spacing: -.03em;
  color: var(--ink);
  line-height: 1.15;
}
.stat-l {
  color: var(--ink-3);
  font-size: .74rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .08em;
}

.ex-card {
  flex-direction: column;
  gap: 2px;
  padding-top: 1.1rem;
  border-top: 3px solid var(--ex-c, var(--brand));
}
.ex-card::before { display: none; }
.ex-card .stat-l { order: 0; }
.ex-card .stat-n { order: 1; font-size: 1.7rem; margin-top: 6px; }
.ex-desc { order: 2; font-size: .78rem; color: var(--ink-3); line-height: 1.4; margin-top: 8px; font-weight: 500; }
.ex-devo { --ex-c: #E11D48; }
.ex-invest { --ex-c: #7C3AED; }
.ex-pode { --ex-c: #059669; }
.ex-nao { --ex-c: #F59E0B; }
.ex-saldo { --ex-c: #4F46E5; }

.dv-wrap {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  box-shadow: var(--sh-sm);
  overflow-x: auto;
  margin-bottom: 1.6rem;
}
.dv-table { width: 100%; border-collapse: collapse; font-size: .9rem; }
.dv-table th {
  text-align: left;
  font-size: .7rem;
  font-weight: 800;
  text-transform: uppercase;
  letter-spacing: .08em;
  color: var(--ink-3);
  background: #0F1424;
  padding: .8rem 1.1rem;
  border-bottom: 1px solid var(--line);
  white-space: nowrap;
}
.dv-table td {
  padding: .85rem 1.1rem;
  border-bottom: 1px solid var(--line-2);
  color: var(--ink-2);
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.dv-table tbody tr:last-child td { border-bottom: none; }
.dv-table tbody tr:hover td { background: #0F1424; }
.dv-table .num { text-align: right; white-space: nowrap; }
.dv-nome { display: flex; align-items: center; gap: 10px; font-weight: 800; color: var(--ink); }
.dv-total { font-weight: 800 !important; color: var(--ink) !important; }

.kpi { padding: 4px 2px 8px; }
.kpi-top { display: flex; align-items: center; justify-content: space-between; margin-bottom: 8px; }
.kpi-l { color: var(--ink-3); font-size: .72rem; font-weight: 700; text-transform: uppercase; letter-spacing: .08em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.kpi-ico { width: 30px; height: 30px; border-radius: 9px; background: #151B2E; display: flex; align-items: center; justify-content: center; font-size: 1rem; line-height: 1; flex-shrink: 0; }
.kpi-n { font-weight: 800; font-variant-numeric: tabular-nums; letter-spacing: -.025em; line-height: 1.15; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }

/* Botão de popover dentro de card de KPI */
[data-testid="stVerticalBlockBorderWrapper"]:has(.kpi) [data-testid="stPopover"] button,
.block-container [data-testid="stVerticalBlockBorderWrapper"]:has(.kpi) [data-testid="stPopover"] > button {
  background: #0F1424 !important;
  border: 1px solid rgba(148,163,184,.12) !important;
  font-size: 0.78rem !important;
  font-weight: 600 !important;
  color: #8B93A7 !important;
  border-radius: 8px !important;
  min-height: 2.1rem !important;
  padding: 0.35rem 0.65rem !important;
  transition: all 0.15s ease !important;
  box-shadow: none !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:has(.kpi) [data-testid="stPopover"] button:hover {
  background: var(--brand-soft) !important;
  color: var(--brand) !important;
  border-color: var(--brand-2) !important;
  transform: translateY(-1px) !important;
}

/* ---------- Banner de Diagnóstico ---------- */
.banner {
  border: 1px solid var(--line);
  border-left: 6px solid var(--accent, #10B981);
  border-radius: var(--r-xl);
  padding: 1.45rem 1.85rem;
  margin-bottom: 1.6rem;
  box-shadow: var(--sh-sm);
  background: var(--paper);
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 18px;
  position: relative;
  overflow: hidden;
}
.banner::after {
  content: "";
  position: absolute;
  top: 0; right: 0; bottom: 0; width: 140px;
  background: linear-gradient(90deg, transparent, rgba(255,255,255,0.4));
  pointer-events: none;
}
.banner-t { font-size: .78rem; font-weight: 800; letter-spacing: .1em; text-transform: uppercase; }
.banner-d { font-size: .92rem; color: var(--ink-2); margin-top: 6px; line-height: 1.6; }
.banner-v { font-size: 2.2rem; font-weight: 900; letter-spacing: -.035em; font-variant-numeric: tabular-nums; text-align: right; line-height: 1.1; }
.banner-vl { font-size: .78rem; font-weight: 700; color: var(--ink-3); text-align: right; text-transform: uppercase; letter-spacing: .06em; margin-top: 4px; }

/* ---------- Fita de Cotações em Tempo Real ---------- */
.ticker {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  margin-bottom: 1.6rem;
}
.tk {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--r-md);
  padding: .9rem 1.2rem;
  min-width: 165px;
  flex: 1;
  box-shadow: var(--sh-xs);
  transition: all .2s ease;
  position: relative;
  overflow: hidden;
}
.tk:hover {
  box-shadow: var(--sh-md);
  border-color: rgba(148,163,184,.18);
  transform: translateY(-2px);
}
.tk::before {
  content: "";
  position: absolute;
  top: 0; left: 0; right: 0; height: 3px;
  background: transparent;
  transition: background .2s ease;
}
.tk:hover::before {
  background: linear-gradient(90deg, var(--brand-2), var(--brand));
}
.tk-n { font-size: .72rem; color: var(--ink-3); font-weight: 700; text-transform: uppercase; letter-spacing: .08em; }
.tk-v { font-size: 1.3rem; font-weight: 800; color: var(--ink); font-variant-numeric: tabular-nums; margin-top: 3px; letter-spacing: -.02em; }
.tk-p { font-size: .74rem; font-weight: 700; margin-top: 4px; display: inline-block; }
.tk-up { color: var(--pos); background: rgba(16,185,129,.12); padding: 2px 8px; border-radius: 999px; border: 1px solid rgba(16,185,129,.35); }
.tk-down { color: var(--neg); background: rgba(244,63,94,.10); padding: 2px 8px; border-radius: 999px; border: 1px solid rgba(244,63,94,.35); }
.tk-flat { color: var(--ink-3); background: #151B2E; padding: 2px 8px; border-radius: 999px; border: 1px solid rgba(148,163,184,.12); }
.tk-live {
  background: linear-gradient(135deg, #0B0D17, #12142A);
  border: 1px solid rgba(255,255,255,0.09);
  border-radius: var(--r-md);
  padding: .9rem 1.2rem;
  min-width: 160px;
  display: flex;
  flex-direction: column;
  justify-content: center;
  color: #FFFFFF;
  box-shadow: var(--sh-sm);
}
.tk-live b { font-size: .78rem; color: #FFFFFF; letter-spacing: .06em; display: flex; align-items: center; }
.tk-live span { color: #7A8299; font-size: .72rem; margin-top: 3px; }
.live-dot {
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #10B981;
  margin-right: 6px;
  box-shadow: 0 0 0 0 rgba(16,185,129,.7);
  animation: pulse-green 2s infinite;
}
@keyframes pulse-green {
  0% { box-shadow: 0 0 0 0 rgba(16,185,129,.7); }
  70% { box-shadow: 0 0 0 7px rgba(16,185,129,0); }
  100% { box-shadow: 0 0 0 0 rgba(16,185,129,0); }
}

/* ---------- Callout Insights ---------- */
.insight {
  display: flex;
  align-items: center;
  gap: 12px;
  background: rgba(139,92,246,.12);
  border: 1px solid rgba(139,92,246,.30);
  border-left: 4px solid var(--brand-2);
  border-radius: 12px;
  padding: .95rem 1.25rem;
  margin: 1rem 0;
  color: #A78BFA;
  font-size: .88rem;
  font-weight: 500;
  line-height: 1.55;
  box-shadow: 0 1px 2px rgba(15,23,42,.03);
}
.insight div { color: #DDD6FE; }
.insight b { color: #EDE9FE; font-weight: 700; }
.insight[style*="background:rgba(244,63,94,.10)"],
.insight[style*="background: rgba(244,63,94,.10)"] {
  background: rgba(244,63,94,.10) !important;
  border-color: rgba(244,63,94,.35) !important;
  border-left: 4px solid #F43F5E !important;
  color: #FB7185 !important;
}
.insight[style*="background:rgba(244,63,94,.10)"] div,
.insight[style*="background: rgba(244,63,94,.10)"] div { color: #FDA4AF !important; }
.insight[style*="background:rgba(244,63,94,.10)"] b,
.insight[style*="background: rgba(244,63,94,.10)"] b { color: #FDA4AF !important; }

/* ---------- Meter Boxes (Renda Comprometida, etc.) ---------- */
.meter-box {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--r-xl);
  padding: 1.35rem 1.6rem;
  margin: 1rem 0 1.5rem;
  box-shadow: var(--sh-sm);
  transition: all .2s ease;
}
.meter-box:hover {
  box-shadow: var(--sh-md);
  border-color: rgba(148,163,184,.18);
}
.meter-top {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  margin-bottom: .9rem;
}
.meter-l {
  font-size: .74rem;
  font-weight: 700;
  text-transform: uppercase;
  letter-spacing: .08em;
  color: var(--ink-3);
  margin-bottom: 3px;
}
.meter-v {
  font-size: 1.5rem;
  font-weight: 800;
  color: var(--ink);
  letter-spacing: -.025em;
  font-variant-numeric: tabular-nums;
  line-height: 1.15;
}
.meter-f {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-top: .75rem;
  font-size: .82rem;
  color: var(--ink-3);
}
.meter-f b { color: var(--ink); font-weight: 700; }
.prog-wrap { background: #1C2338; border-radius: 999px; height: 10px; overflow: hidden; }
.prog-bar { height: 100%; border-radius: 999px; background: linear-gradient(90deg, #8B5CF6, #7C3AED); transition: width .4s ease; }
.seg-bar { display: flex; height: 14px; border-radius: 999px; overflow: hidden; background: #1C2338; margin: .4rem 0 .9rem; }
.seg-bar > div { height: 100%; transition: width .4s ease; }
.seg-bar > div + div { border-left: 2px solid #0F1424; }
.ex-legenda { display: flex; flex-wrap: wrap; gap: 8px 18px; font-size: .82rem; color: var(--ink-3); }
.ex-leg { display: inline-flex; align-items: center; gap: 7px; }
.ex-leg i { width: 10px; height: 10px; border-radius: 3px; display: inline-block; }
.ex-leg b { color: var(--ink); font-weight: 700; }

/* ---------- Chart Header & Legends ---------- */
.chart-h {
  margin-bottom: .9rem;
  padding-bottom: .5rem;
  border-bottom: 1px solid var(--line-2);
}
.chart-t {
  font-size: 1.05rem;
  font-weight: 800;
  color: var(--ink);
  letter-spacing: -.02em;
  line-height: 1.25;
}
.chart-s {
  font-size: .8rem;
  color: var(--ink-3);
  margin-top: 3px;
  line-height: 1.4;
}
.leg { margin-top: .6rem; }
.leg-row {
  display: grid;
  grid-template-columns: 12px 1fr auto 54px;
  align-items: center;
  gap: 10px;
  padding: .5rem .6rem;
  border-radius: 8px;
  font-size: .84rem;
  transition: background .12s ease;
}
.leg-row:hover { background: #151B2E; }
.leg-dot { width: 10px; height: 10px; border-radius: 3px; }
.leg-n { color: var(--ink-2); font-weight: 600; }
.leg-v { color: var(--ink); font-weight: 700; font-variant-numeric: tabular-nums; }
.leg-p { color: var(--ink-3); font-weight: 600; text-align: right; font-variant-numeric: tabular-nums; font-size: .78rem; }

/* ---------- Calendário de Vencimentos ---------- */
.legend-cal {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin: .6rem 0 1.2rem;
  align-items: center;
}
.legend-cal span {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  background: var(--paper);
  border: 1px solid var(--line);
  padding: 4px 12px;
  border-radius: 999px;
  font-size: .76rem;
  font-weight: 700;
  color: var(--ink-2);
  box-shadow: var(--sh-xs);
}
.legend-cal span::before {
  content: "";
  display: inline-block;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background-color: var(--c, #16A34A);
}
.cal-grid {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 8px;
  margin: 12px 0 24px 0;
  width: 100%;
}
.cal-head {
  text-align: center;
  font-weight: 800;
  font-size: .72rem;
  padding: 9px 4px;
  background: linear-gradient(135deg, #0B132B, #1C2541);
  border-radius: 8px;
  color: #7A8299;
  letter-spacing: .1em;
  text-transform: uppercase;
  box-shadow: 0 1px 2px rgba(0,0,0,.08);
}
.cal-cell {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: 12px;
  min-height: 98px;
  padding: 8px 9px;
  display: flex;
  flex-direction: column;
  box-shadow: var(--sh-xs);
  transition: all .2s ease;
}
.cal-cell:hover {
  border-color: rgba(148,163,184,.18);
  box-shadow: var(--sh-sm);
  transform: translateY(-1px);
}
.cal-cell-empty {
  background: rgba(241, 245, 249, 0.4);
  border: 1px dashed rgba(148,163,184,.12);
  min-height: 98px;
  border-radius: 12px;
}
.cal-day-num { font-size: .82rem; font-weight: 800; color: var(--ink-3); margin-bottom: 6px; }
.cal-day-hoje {
  background: rgba(139,92,246,.12) !important;
  border: 2px solid var(--brand) !important;
  box-shadow: 0 0 0 3px rgba(99,102,241,0.12) !important;
}
.cal-day-hoje .cal-day-num { color: var(--brand); font-weight: 900; }
.cal-tag {
  font-size: .68rem;
  padding: 3px 7px;
  border-radius: 6px;
  margin-bottom: 4px;
  font-weight: 700;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  display: block;
  transition: transform .12s ease;
}
.cal-tag:hover { transform: scale(1.02); }
.tag-pago { background: rgba(16,185,129,.12); color: #34D399; border-left: 3px solid #10B981; }
.tag-atraso { background: rgba(244,63,94,.10); color: #FB7185; border-left: 3px solid #F43F5E; }
.tag-hoje { background: rgba(245,158,11,.10); color: #FBBF24; border-left: 3px solid #F59E0B; }
.tag-avencer { background: rgba(56,189,248,.10); color: #7DD3FC; border-left: 3px solid #0EA5E9; }

/* ---------- Sidebar Executiva ---------- */
section[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #0B0D17 0%, #12142A 100%) !important;
  border-right: 1px solid rgba(255,255,255,.08) !important;
}
section[data-testid="stSidebar"] * { color: #CBD5E1 !important; }
section[data-testid="stSidebar"] div[role="radiogroup"] { gap: 4px !important; }
section[data-testid="stSidebar"] div[role="radiogroup"] label {
  border-radius: 10px !important;
  padding: .72rem 1rem !important;
  margin: 1px 0 !important;
  transition: all .15s ease !important;
  cursor: pointer !important;
  width: 100% !important;
  background: transparent !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover {
  background: rgba(255,255,255,.06) !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked),
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] {
  background: linear-gradient(90deg, rgba(99,102,241,.2), rgba(99,102,241,.04)) !important;
  box-shadow: inset 4px 0 0 #6366F1 !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p,
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] p {
  color: #FFFFFF !important;
  font-weight: 700 !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child,
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child {
  display: none !important;
}
section[data-testid="stSidebar"] button {
  background: linear-gradient(135deg, #8B5CF6, #7C3AED) !important;
  border-radius: 10px !important;
  border: none !important;
  box-shadow: 0 4px 14px rgba(99,102,241,.3) !important;
  font-weight: 700 !important;
}
section[data-testid="stSidebar"] button p { color: #EDE9FE !important; font-weight: 700 !important; }
section[data-testid="stSidebar"] input {
  background: rgba(255,255,255,.07) !important;
  color: #FFFFFF !important;
  border: 1px solid rgba(255,255,255,.14) !important;
  border-radius: 10px !important;
}
section[data-testid="stSidebar"] [data-baseweb="input"] { background: transparent !important; }
section[data-testid="stSidebar"] label p { color: #E2E8F0 !important; font-weight: 600 !important; font-size: .88rem !important; }

/* ---------- Sidebar Brand & User ---------- */
.side-brand-box {
  padding: .4rem 0 1.2rem;
  margin-bottom: .8rem;
  border-bottom: 1px solid rgba(255,255,255,0.08);
}
.side-logo-wrap {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 1rem;
}
.side-logo-icon {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: linear-gradient(135deg, #8B5CF6, #7C3AED);
  display: grid;
  place-items: center;
  font-weight: 900;
  color: #FFFFFF !important;
  font-size: .95rem;
  letter-spacing: .04em;
  box-shadow: 0 4px 16px rgba(99,102,241,0.4);
}
.side-logo-title {
  font-size: 1.05rem;
  font-weight: 900;
  letter-spacing: .08em;
  color: #FFFFFF !important;
  line-height: 1.15;
}
.side-logo-badge {
  font-size: .64rem;
  font-weight: 800;
  color: #A5B4FC !important;
  letter-spacing: .12em;
}
.side-user-card {
  display: flex;
  align-items: center;
  gap: 10px;
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.07);
  border-radius: 12px;
  padding: .6rem .85rem;
}
.side-user-avatar {
  width: 32px;
  height: 32px;
  border-radius: 50%;
  background: linear-gradient(135deg, #1E293B, #0F172A);
  border: 1.5px solid #6366F1;
  display: grid;
  place-items: center;
  font-weight: 800;
  font-size: .78rem;
  color: #FFFFFF !important;
  flex-shrink: 0;
}
.side-user-info { display: flex; flex-direction: column; }
.side-user-name { font-size: .86rem; font-weight: 700; color: #FFFFFF !important; line-height: 1.2; }
.side-user-status { font-size: .7rem; color: #7A8299 !important; display: flex; align-items: center; gap: 4px; }

.brand {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: .5rem 0 1.4rem;
  margin-bottom: 1rem;
  border-bottom: 1px solid rgba(255,255,255,.09);
}
.brand-mark {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  background: linear-gradient(135deg, #8B5CF6, #7C3AED);
  display: grid;
  place-items: center;
  font-weight: 800;
  color: #fff !important;
  font-size: 1.05rem;
  box-shadow: 0 6px 18px rgba(99,102,241,.4);
  flex-shrink: 0;
}
.brand-name { font-size: 1.1rem; font-weight: 800; color: #fff !important; line-height: 1.2; letter-spacing: -.02em; }
.brand-sub { font-size: .74rem; color: #7A8299 !important; }
.side-label {
  font-size: .7rem;
  color: #8B93A7 !important;
  margin: 1.5rem 0 .5rem;
  text-transform: uppercase;
  font-weight: 800;
  letter-spacing: .12em;
}
.side-user {
  font-size: .78rem;
  color: #7A8299 !important;
  line-height: 1.55;
  background: rgba(255,255,255,.04);
  border: 1px solid rgba(255,255,255,.08);
  border-radius: 12px;
  padding: .85rem 1rem;
  margin-bottom: .8rem;
  word-break: break-all;
}
.side-user b { color: #fff !important; font-weight: 700; }

/* ---------- Chips & Badges ---------- */
.chip {
  display: inline-flex;
  align-items: center;
  padding: 3px 10px;
  border-radius: 999px;
  font-size: .72rem;
  font-weight: 700;
  letter-spacing: .02em;
  vertical-align: middle;
}
.chip-acoes { background: rgba(59,130,246,.14); color: #93C5FD; border: 1px solid rgba(59,130,246,.35); }
.chip-fiis { background: rgba(139,92,246,.14); color: #C4B5FD; border: 1px solid rgba(139,92,246,.35); }
.chip-rendafixa { background: rgba(16,185,129,.14); color: #34D399; border: 1px solid rgba(16,185,129,.35); }
.chip-caixinhas { background: rgba(236,72,153,.14); color: #F9A8D4; border: 1px solid rgba(236,72,153,.35); }
.chip-internacional { background: rgba(245,158,11,.14); color: #FBBF24; border: 1px solid rgba(245,158,11,.35); }
.chip-cripto { background: rgba(249,115,22,.14); color: #FDBA74; border: 1px solid rgba(249,115,22,.35); }
.chip-dolar { background: rgba(34,211,238,.14); color: #67E8F9; border: 1px solid rgba(34,211,238,.35); }
.chip-cartao { background: rgba(139,92,246,.16); color: #C4B5FD; border: 1px solid rgba(139,92,246,.35); }
.chip-pix { background: rgba(245,158,11,.14); color: #FCD34D; border: 1px solid rgba(245,158,11,.35); }
.chip-entrada { background: rgba(16,185,129,.14); color: #34D399; border: 1px solid rgba(16,185,129,.35); }
.chip-saida { background: rgba(244,63,94,.14); color: #FDA4AF; border: 1px solid rgba(244,63,94,.35); }

.badge-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 11px;
  border-radius: 999px;
  font-size: .74rem;
  font-weight: 700;
  white-space: nowrap;
}
.badge-status::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: currentColor; }
.status-alta { background: rgba(16,185,129,.12); color: #34D399; border: 1px solid rgba(16,185,129,.35); }
.status-baixa { background: rgba(244,63,94,.10); color: #FB7185; border: 1px solid rgba(244,63,94,.35); }
.status-atraso { background: rgba(244,63,94,.10); color: #FDA4AF; border: 1px solid rgba(244,63,94,.45); }
.status-alerta { background: rgba(245,158,11,.10); color: #FBBF24; border: 1px solid rgba(245,158,11,.35); }
.status-neutro { background: #151B2E; color: #A3ABBD; border: 1px solid rgba(148,163,184,.12); }

/* ---------- Lista de Ativos & Pessoas ---------- */
.asset { display: flex; align-items: center; gap: 14px; }
.avatar {
  width: 44px;
  height: 44px;
  border-radius: 12px;
  display: grid;
  place-items: center;
  font-weight: 800;
  font-size: .84rem;
  flex-shrink: 0;
  letter-spacing: .02em;
  box-shadow: var(--sh-xs);
  border: 1px solid rgba(0,0,0,0.05);
}
.asset-tk { font-size: 1.05rem; font-weight: 800; color: var(--ink); letter-spacing: -.01em; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.asset-sub { font-size: .78rem; color: var(--ink-3); margin-top: 2px; line-height: 1.4; }
.cell-l { text-transform: uppercase; letter-spacing: .05em; font-size: .68rem; font-weight: 700; color: var(--ink-4); }
.cell-v { font-size: .98rem; font-weight: 700; color: var(--ink); font-variant-numeric: tabular-nums; margin-top: 1px; }
.cell-big { font-size: 1.15rem; font-weight: 800; color: var(--ink); font-variant-numeric: tabular-nums; letter-spacing: -.015em; }

/* ---------- Cards & Containers ---------- */
.card-pro {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--r-xl);
  padding: 1.5rem 1.8rem;
  margin-bottom: 1.4rem;
  box-shadow: var(--sh-sm);
}
.tip {
  background: var(--paper);
  border: 1px solid var(--line);
  border-left: 4px solid var(--brand);
  border-radius: var(--r-md);
  padding: 1rem 1.35rem;
  margin-bottom: 12px;
  color: var(--ink);
  box-shadow: var(--sh-xs);
  font-size: .92rem;
  line-height: 1.6;
}
.person {
  background: var(--paper);
  border: 1px solid var(--line);
  border-left: 4px solid var(--brand);
  border-radius: var(--r-lg);
  padding: 1rem 1.4rem;
  margin: 18px 0 10px;
  box-shadow: var(--sh-xs);
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.empty {
  text-align: center;
  padding: 3rem 1.5rem;
  border: 1.5px dashed rgba(148,163,184,.18);
  border-radius: var(--r-xl);
  color: var(--ink-3);
  background: #0F1424;
  margin: 1.2rem 0;
  font-size: .92rem;
  box-shadow: var(--sh-xs);
}
.empty-i { font-size: 2.2rem; margin-bottom: .6rem; }

/* ---------- Controles Streamlit Nativos ---------- */
[data-testid="stVerticalBlockBorderWrapper"] {
  border-radius: 18px !important;
  border-color: var(--line) !important;
  background: var(--paper) !important;
  box-shadow: 0 1px 3px rgba(15,23,42,0.04), 0 1px 2px rgba(15,23,42,0.02) !important;
  transition: all .25s cubic-bezier(0.16, 1, 0.3, 1) !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:hover {
  box-shadow: 0 10px 24px -4px rgba(15,23,42,0.07) !important;
  border-color: rgba(148,163,184,.18) !important;
}
.block-container > [data-testid="stVerticalBlockBorderWrapper"],
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] {
  background: transparent !important;
  box-shadow: none !important;
  border-color: transparent !important;
}

.stTextInput div[data-baseweb="input"], .stNumberInput div[data-baseweb="input"], .stDateInput div[data-baseweb="input"],
.stSelectbox div[data-baseweb="select"] > div, .stTextArea div[data-baseweb="textarea"] {
  border-radius: 12px !important;
  border-color: var(--line) !important;
  background: #0F1424 !important;
  box-shadow: var(--sh-xs) !important;
  transition: all 0.15s ease !important;
}
.stTextInput div[data-baseweb="input"]:focus-within, .stNumberInput div[data-baseweb="input"]:focus-within,
.stDateInput div[data-baseweb="input"]:focus-within, .stSelectbox div[data-baseweb="select"] > div:focus-within {
  border-color: var(--brand) !important;
  box-shadow: 0 0 0 3px rgba(79,70,229,.16) !important;
}
.stApp label p, [data-testid="stWidgetLabel"] p {
  font-weight: 600 !important;
  color: var(--ink-2) !important;
  font-size: .84rem !important;
}

.stButton > button, .stFormSubmitButton > button, [data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-primary"],
[data-testid="stBaseButton-secondaryFormSubmit"], [data-testid="stBaseButton-primaryFormSubmit"] {
  border-radius: 9999px !important;
  font-weight: 700 !important;
  transition: all .2s cubic-bezier(0.16, 1, 0.3, 1) !important;
  min-height: 2.6rem !important;
  padding: 0.55rem 1.4rem !important;
}
.stButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"],
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"] {
  background: linear-gradient(135deg, #7C3AED 0%, #5B21B6 100%) !important;
  border: none !important;
  color: #FFFFFF !important;
  font-weight: 700 !important;
  box-shadow: 0 4px 14px rgba(79,70,229,.28) !important;
}
.stButton > button[kind="primary"]:hover, [data-testid="stBaseButton-primary"]:hover {
  filter: brightness(1.08);
  transform: translateY(-1.5px) !important;
  box-shadow: 0 8px 20px rgba(79,70,229,.35) !important;
}
.stButton > button[kind="secondary"], [data-testid="stBaseButton-secondary"] {
  background: #0F1424 !important;
  border: 1.5px solid var(--line) !important;
  color: var(--ink) !important;
}
.stButton > button[kind="secondary"]:hover, [data-testid="stBaseButton-secondary"]:hover {
  border-color: var(--brand) !important;
  color: var(--brand) !important;
  background: var(--brand-soft) !important;
  transform: translateY(-1px) !important;
}

/* Popovers e Modais */
[data-testid="stPopover"] > button,
[data-testid="stPopover"] button {
  border-radius: 9999px !important;
  font-weight: 600 !important;
  font-size: 0.82rem !important;
  transition: all 0.15s ease !important;
  border: 1px solid var(--line) !important;
  background: var(--paper) !important;
  color: var(--ink-2) !important;
}
[data-testid="stPopover"] > button:hover,
[data-testid="stPopover"] button:hover {
  border-color: var(--brand) !important;
  color: var(--brand) !important;
  background: var(--brand-soft) !important;
  transform: translateY(-1px);
}
[data-testid="stPopoverBody"],
div[data-baseweb="popover"] > div {
  border-radius: 20px !important;
  border: 1px solid var(--line) !important;
  box-shadow: 0 20px 40px -8px rgba(15,23,42,0.18), 0 0 0 1px rgba(15,23,42,0.04) !important;
  background: #0F1424 !important;
  padding: 1.35rem 1.5rem !important;
}

/* ==============================================================================
   TABS ULTRA-MODERNAS (SEGMENTED PILL BAR) - 100% REDONDO (SEM CANTOS QUADRADOS)
   ============================================================================== */
[data-testid="stTabs"],
.stTabs,
div[data-testid="stTabs"] {
  margin-top: 0.8rem !important;
}

/* Barra externa em pílula moderna */
[data-testid="stTabs"] [data-baseweb="tab-list"],
[data-testid="stTabs"] div[role="tablist"],
.stTabs [data-baseweb="tab-list"],
div[data-baseweb="tab-list"],
div[role="tablist"] {
  background: #151B2E !important;
  border: 1px solid rgba(148,163,184,.12) !important;
  border-radius: 9999px !important;
  padding: 6px 8px !important;
  gap: 6px !important;
  box-shadow: inset 0 1px 3px rgba(15, 23, 42, 0.06) !important;
  margin-bottom: 2rem !important;
  display: inline-flex !important;
  width: auto !important;
  max-width: 100% !important;
  overflow-x: auto !important;
  border-bottom: none !important;
}

/* Remove completamente linhas cinzas retas nativas */
[data-testid="stTabs"] [data-baseweb="tab-border"],
[data-testid="stTabs"] [data-baseweb="tab-highlight"],
.stTabs [data-baseweb="tab-border"],
.stTabs [data-baseweb="tab-highlight"],
div[data-baseweb="tab-border"],
div[data-baseweb="tab-highlight"],
[data-baseweb="tab-border"],
[data-baseweb="tab-highlight"] {
  display: none !important;
  height: 0 !important;
  width: 0 !important;
  border: none !important;
  background: transparent !important;
  visibility: hidden !important;
}

/* Cada botão de aba: 100% formato pílula arredondada */
[data-testid="stTabs"] button[role="tab"],
[data-testid="stTabs"] button[data-baseweb="tab"],
[data-testid="stTabs"] button,
.stTabs [data-baseweb="tab"],
button[role="tab"],
button[data-baseweb="tab"],
[data-testid="stTab"] {
  background: transparent !important;
  border: none !important;
  border-radius: 9999px !important;
  padding: 10px 22px !important;
  height: auto !important;
  min-height: 42px !important;
  font-size: 0.9rem !important;
  font-weight: 600 !important;
  color: #8B93A7 !important;
  white-space: nowrap !important;
  transition: all 0.22s cubic-bezier(0.16, 1, 0.3, 1) !important;
  box-shadow: none !important;
  outline: none !important;
}

/* Hover suave em cada aba */
[data-testid="stTabs"] button[role="tab"]:hover,
[data-testid="stTabs"] button[data-baseweb="tab"]:hover,
button[role="tab"]:hover {
  color: #E8EBF4 !important;
  background: rgba(255, 255, 255, 0.75) !important;
  border-radius: 9999px !important;
}

/* ABA SELECIONADA: Pílula moderna com cantos 100% arredondados (nunca quadrada) */
[data-testid="stTabs"] button[role="tab"][aria-selected="true"],
[data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"],
[data-testid="stTabs"] button[aria-selected="true"],
[data-testid="stTabs"] [aria-selected="true"],
.stTabs [data-baseweb="tab"][aria-selected="true"],
.stTabs [aria-selected="true"],
button[role="tab"][aria-selected="true"],
button[data-baseweb="tab"][aria-selected="true"],
[data-testid="stTab"][aria-selected="true"],
div[role="tab"][aria-selected="true"] {
  background: linear-gradient(135deg, #7C3AED 0%, #5B21B6 100%) !important;
  color: #FFFFFF !important;
  font-weight: 800 !important;
  border-radius: 9999px !important;
  box-shadow: 0 4px 14px rgba(79,70,229, 0.35) !important;
  border: none !important;
}

/* Força textos e ícones brancos na aba ativa */
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] *,
[data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"] *,
[data-testid="stTabs"] [aria-selected="true"] *,
.stTabs [aria-selected="true"] *,
button[role="tab"][aria-selected="true"] * {
  color: #FFFFFF !important;
  font-weight: 800 !important;
}

/* Chat IA - Fintech Executive Styling */
[data-testid="stChatMessage"] {
  border-radius: 14px !important;
  padding: 1.1rem 1.4rem !important;
  margin-bottom: 0.9rem !important;
  border: 1px solid var(--line) !important;
  box-shadow: 0 1px 3px rgba(15,23,42,0.03) !important;
  background: #0F1424 !important;
}
[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-assistant"]) {
  background: #0F1424 !important;
  border-left: 4px solid var(--brand) !important;
}
[data-testid="stChatMessage"]:has([data-testid="chatAvatarIcon-user"]) {
  background: rgba(16,185,129,.10) !important;
  border-left: 4px solid #10B981 !important;
}
[data-testid="stChatInput"] textarea {
  border-radius: 14px !important;
  border: 1.5px solid rgba(148,163,184,.18) !important;
  font-size: 0.92rem !important;
  box-shadow: 0 2px 8px rgba(15,23,42,0.04) !important;
}
[data-testid="stChatInput"] textarea:focus {
  border-color: var(--brand) !important;
  box-shadow: 0 0 0 3px rgba(79,70,229,0.15) !important;
}

/* Sugestões de Perguntas Rápidas */
.st-key-btn_sug_1 button, .st-key-btn_sug_2 button, .st-key-btn_sug_3 button,
.st-key-btn_sug_4 button, .st-key-btn_sug_5 button, .st-key-btn_sug_6 button {
  background: #0F1424 !important;
  border: 1px solid rgba(148,163,184,.12) !important;
  border-radius: 999px !important;
  font-size: 0.82rem !important;
  font-weight: 600 !important;
  color: #B4BBCC !important;
  padding: 0.45rem 1rem !important;
  box-shadow: 0 1px 2px rgba(15,23,42,0.03) !important;
  transition: all 0.2s cubic-bezier(.16,1,.3,1) !important;
}
.st-key-btn_sug_1 button:hover, .st-key-btn_sug_2 button:hover, .st-key-btn_sug_3 button:hover,
.st-key-btn_sug_4 button:hover, .st-key-btn_sug_5 button:hover, .st-key-btn_sug_6 button:hover {
  border-color: var(--brand) !important;
  color: var(--brand) !important;
  background: rgba(139,92,246,.12) !important;
  transform: translateY(-1.5px) !important;
  box-shadow: 0 4px 12px rgba(79,70,229,0.18) !important;
}

/* Tabelas e Dataframes */
[data-testid="stDataFrame"] {
  border-radius: 12px !important;
  border: 1px solid var(--line) !important;
  overflow: hidden !important;
  box-shadow: var(--sh-xs) !important;
}

[data-testid="stExpander"] {
  border: 1px solid var(--line) !important;
  border-radius: var(--r-lg) !important;
  background: var(--paper);
  box-shadow: var(--sh-xs);
  overflow: hidden;
}
[data-testid="stForm"] {
  border: 1px solid var(--line) !important;
  border-radius: var(--r-lg) !important;
  background: var(--paper);
  padding: 1.4rem !important;
  box-shadow: var(--sh-sm);
}
[data-testid="stAlert"] { border-radius: var(--r-md) !important; }
[data-testid="stPlotlyChart"] {
  background: var(--paper);
  border: 1px solid var(--line);
  border-radius: var(--r-lg);
  padding: .6rem;
  box-shadow: var(--sh-sm);
  overflow: hidden;
}
.js-plotly-plot .plotly .modebar { display: none !important; }

/* Gráficos dentro de cartões: sem borda duplicada */
[data-testid="stVerticalBlockBorderWrapper"]:has([data-testid="stPlotlyChart"]) { background: #0F1424 !important; }
[data-testid="stVerticalBlockBorderWrapper"] [data-testid="stPlotlyChart"] {
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
  padding: 0 !important;
}

/* Rodapé Institucional */
.app-footer {
  text-align: center;
  font-size: .82rem;
  font-weight: 600;
  color: var(--ink-4);
  padding: 2.5rem 0 1.5rem;
  margin-top: 3.5rem;
  border-top: 1px solid var(--line);
  letter-spacing: .04em;
}

/* Navegação celular */
.st-key-nav_mobile { display: none; }
@media (max-width: 768px) {
  .block-container { padding: 1rem .8rem 4rem !important; }
  .hero-box { padding: 1.2rem 1.2rem; }
  .hero-title { font-size: 1.4rem; }
  .st-key-nav_mobile { display: block; position: sticky; top: 0; z-index: 99; margin: -0.4rem 0 .9rem; padding: .55rem 0 .35rem; background: var(--bg); }
  .st-key-nav_mobile div[data-baseweb="select"] > div { background: var(--navy) !important; border: 1px solid #6366F1 !important; border-radius: 10px !important; min-height: 2.6rem; }
  .st-key-nav_mobile div[data-baseweb="select"] * { color: #FFFFFF !important; font-weight: 700 !important; }
  .cal-grid { gap: 3px !important; }
  .cal-cell, .cal-cell-empty { min-height: 55px !important; padding: 3px !important; border-radius: 6px !important; }
  .cal-tag { font-size: 0.52rem !important; }
}

/* ==========================================================================
   theme.css — camada visual do produto (carregada depois de styles.css)
   Paleta: Indigo (marca) · Esmeralda (positivo) · Rosa (negativo) · Slate (texto)
   ========================================================================== */

:root {
  --bg: #F5F6FA;
  --paper: #FFFFFF;
  --ink: #0B1020;
  --ink-2: #2B3245;
  --ink-3: #5B6478;
  --ink-4: #8E96A8;
  --line: #E4E7EE;
  --line-2: #EEF0F5;
  --line-3: #D3D8E2;

  --brand: #4F46E5;
  --brand-2: #6366F1;
  --brand-3: #4338CA;
  --brand-soft: #EEF2FF;
  --brand-glow: rgba(99, 102, 241, .22);
  --grad-brand: linear-gradient(135deg, #6366F1 0%, #4F46E5 45%, #7C3AED 100%);

  --navy: #0B0D17;
  --navy-2: #12142A;
  --navy-3: #1D2040;

  --r-sm: 8px;
  --r-md: 12px;
  --r-lg: 16px;
  --r-xl: 20px;
  --sh-xs: 0 1px 2px rgba(11, 16, 32, .04);
  --sh-sm: 0 1px 3px rgba(11, 16, 32, .06), 0 1px 2px rgba(11, 16, 32, .03);
  --sh-md: 0 8px 24px -6px rgba(11, 16, 32, .10), 0 2px 6px -2px rgba(11, 16, 32, .05);
  --sh-lg: 0 20px 44px -12px rgba(11, 16, 32, .18);
  --ease: cubic-bezier(.16, 1, .3, 1);
}

/* ---------- Base ---------- */
html, body, .stApp, .stMarkdown, p, label, button, input, textarea, select {
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif !important;
  font-feature-settings: "cv11", "ss01", "ss03";
}
h1, h2, h3, h4, .ptb-title, .hero-title, .ehc-big-num, .kpi-n, .stat-n, .banner-v,
.side-logo-title, .lg-h, .sec-t, .chart-t {
  font-family: 'Manrope', 'Inter', sans-serif !important;
}
.stApp {
  background:
    radial-gradient(1200px 380px at 85% -120px, rgba(99, 102, 241, .10), transparent 70%),
    radial-gradient(900px 320px at 0% -80px, rgba(16, 185, 129, .06), transparent 70%),
    var(--bg) !important;
}
.block-container { max-width: 1400px !important; padding: 1.6rem 2.4rem 4rem !important; }
::selection { background: rgba(99, 102, 241, .25); color: #EDE9FE; }

/* scrollbar discreta */
* { scrollbar-width: thin; scrollbar-color: #CBD1DD transparent; }
*::-webkit-scrollbar { width: 8px; height: 8px; }
*::-webkit-scrollbar-thumb { background: #CBD1DD; border-radius: 999px; }
*::-webkit-scrollbar-track { background: transparent; }

/* entrada suave do conteúdo */
@keyframes og-fade-up { from { opacity: 0; transform: translateY(6px); } to { opacity: 1; transform: none; } }
.page-top-bar, .exec-hero-card, .hero-box, .market-ribbon { animation: og-fade-up .45s var(--ease) both; }
@media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }

/* ---------- Cabeçalho da página ---------- */
.page-top-bar {
  border-bottom: none;
  padding: .25rem 0 1.25rem;
  margin-bottom: 1.25rem;
  position: relative;
}
.page-top-bar::after {
  content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 1px;
  background: linear-gradient(90deg, var(--line) 0%, var(--line) 60%, transparent 100%);
}
.ptb-eyebrow {
  background: var(--paper);
  border: 1px solid var(--line);
  color: var(--ink-3);
  font-size: .68rem;
  letter-spacing: .14em;
  box-shadow: var(--sh-xs);
}
.ptb-brand-dot { background: var(--grad-brand); box-shadow: 0 0 0 3px rgba(99, 102, 241, .15); }
.ptb-title { font-size: 2rem !important; font-weight: 800 !important; letter-spacing: -.03em !important; }
.ptb-sub { color: var(--ink-3); font-size: .93rem; }
.ptb-date-badge { border-color: var(--line); color: var(--ink-2); font-weight: 600; }

/* ---------- Fita de mercado ---------- */
.market-ribbon {
  background: rgba(255, 255, 255, .78);
  backdrop-filter: saturate(180%) blur(12px);
  -webkit-backdrop-filter: saturate(180%) blur(12px);
  border: 1px solid var(--line);
  border-radius: 14px;
  box-shadow: var(--sh-sm);
}
.mr-left { color: var(--brand); }
.mb-pill { background: var(--paper); border-color: var(--line); }
.mb-pill:hover { border-color: var(--brand-2); box-shadow: 0 0 0 3px rgba(99, 102, 241, .10); }

/* ---------- Cartões de destaque escuros ---------- */
.exec-hero-card, .hero-box {
  background:
    radial-gradient(600px 260px at 100% 0%, rgba(124, 58, 237, .35), transparent 65%),
    radial-gradient(500px 240px at 0% 100%, rgba(99, 102, 241, .28), transparent 65%),
    linear-gradient(135deg, #0B0D17 0%, #151834 60%, #1E1B4B 100%) !important;
  border: 1px solid rgba(255, 255, 255, .08) !important;
  box-shadow: 0 24px 48px -20px rgba(30, 27, 75, .55), inset 0 1px 0 rgba(255, 255, 255, .06) !important;
}
.exec-hero-card::before, .hero-box::before, .hero-box::after { opacity: .6; }
.ehc-eyebrow, .hero-eyebrow { color: #A5B4FC; }
.ehc-metrics { background: rgba(255, 255, 255, .04); border-color: rgba(255, 255, 255, .08); }

/* ---------- Containers (st.container(border=True)) ---------- */
[data-testid="stVerticalBlockBorderWrapper"] {
  border-radius: 16px !important;
  border: 1px solid var(--line) !important;
  box-shadow: var(--sh-sm) !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:hover {
  border-color: var(--line-3) !important;
  box-shadow: var(--sh-md) !important;
}
.block-container > [data-testid="stVerticalBlockBorderWrapper"],
section[data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] {
  border: none !important;
  box-shadow: none !important;
}

/* KPI com acento superior */
[data-testid="stVerticalBlockBorderWrapper"]:has(.kpi) { position: relative; overflow: hidden; }
[data-testid="stVerticalBlockBorderWrapper"]:has(.kpi)::before {
  content: ""; position: absolute; inset: 0 0 auto 0; height: 3px;
  background: var(--grad-brand); opacity: .9;
}
.kpi-l { color: var(--ink-3); letter-spacing: .09em; font-size: .7rem; }
.kpi-ico { background: var(--brand-soft); border: 1px solid rgba(139,92,246,.30); }
.kpi-n { letter-spacing: -.03em; }

.stat, .tk, .meter-box, .card-pro, .person, .dv-wrap {
  border-color: var(--line) !important;
  border-radius: 16px !important;
}
.stat:hover, .tk:hover, .meter-box:hover { border-color: rgba(139,92,246,.35) !important; box-shadow: var(--sh-md) !important; }
.prog-bar { background: var(--grad-brand) !important; }

/* Títulos de seção */
.sec-t::before { background: var(--grad-brand) !important; }

/* Insight / callout */
.insight { background: rgba(139,92,246,.08) !important; border: 1px solid rgba(139,92,246,.30) !important; border-left: 4px solid var(--brand) !important; border-radius: 12px !important; }
.insight div { color: #DDD6FE; }
.insight b { color: #EDE9FE; }

/* ---------- Inputs ---------- */
.stTextInput div[data-baseweb="input"], .stNumberInput div[data-baseweb="input"], .stDateInput div[data-baseweb="input"],
.stSelectbox div[data-baseweb="select"] > div, .stTextArea div[data-baseweb="textarea"], .stMultiSelect div[data-baseweb="select"] > div {
  border-radius: 10px !important;
  border: 1px solid var(--line) !important;
  min-height: 2.6rem;
}
.stTextInput div[data-baseweb="input"]:focus-within, .stNumberInput div[data-baseweb="input"]:focus-within,
.stDateInput div[data-baseweb="input"]:focus-within, .stSelectbox div[data-baseweb="select"] > div:focus-within,
.stTextArea div[data-baseweb="textarea"]:focus-within {
  border-color: var(--brand-2) !important;
  box-shadow: 0 0 0 4px rgba(99, 102, 241, .14) !important;
}
.stApp label p, [data-testid="stWidgetLabel"] p { color: var(--ink-2) !important; font-weight: 600 !important; font-size: .85rem !important; }

/* ---------- Botões ---------- */
.stButton > button, [data-testid^="stBaseButton"] {
  border-radius: 10px !important;
  font-weight: 600 !important;
  min-height: 2.6rem;
  transition: transform .15s var(--ease), box-shadow .2s var(--ease), background .2s ease !important;
}
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"], .stButton > button[kind="primary"] {
  background: var(--grad-brand) !important;
  border: none !important;
  color: #FFFFFF !important;
  box-shadow: 0 6px 16px -6px rgba(79, 70, 229, .55), inset 0 1px 0 rgba(255, 255, 255, .18) !important;
}
[data-testid="stBaseButton-primary"] *, [data-testid="stBaseButton-primaryFormSubmit"] * { color: #FFFFFF !important; }
[data-testid="stBaseButton-primary"]:hover, [data-testid="stBaseButton-primaryFormSubmit"]:hover {
  transform: translateY(-1px);
  box-shadow: 0 10px 22px -8px rgba(79, 70, 229, .65) !important;
}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"] {
  background: var(--paper) !important;
  border: 1px solid var(--line) !important;
  color: var(--ink) !important;
  box-shadow: var(--sh-xs) !important;
}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-secondaryFormSubmit"]:hover {
  border-color: rgba(139,92,246,.35) !important;
  background: #0F1424 !important;
  color: var(--brand-3) !important;
}
button:focus-visible { outline: 2px solid var(--brand-2) !important; outline-offset: 2px; }

/* ---------- Abas ---------- */
div[role="tablist"] {
  background: #151B2E !important;
  border: 1px solid var(--line) !important;
  padding: 4px !important;
  gap: 2px !important;
  box-shadow: none !important;
  margin-bottom: 1.5rem !important;
}
[data-testid="stTabs"] button[role="tab"], button[role="tab"] {
  min-height: 38px !important;
  padding: 8px 18px !important;
  font-size: .87rem !important;
  color: var(--ink-3) !important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"],
button[role="tab"][aria-selected="true"] {
  background: var(--grad-brand) !important;
  color: #FFFFFF !important;
  box-shadow: 0 6px 14px -6px rgba(79, 70, 229, .6) !important;
}
[data-testid="stTabs"] button[role="tab"][aria-selected="true"] *,
[data-testid="stTabs"] [aria-selected="true"] *,
button[role="tab"][aria-selected="true"] * { color: #FFFFFF !important; font-weight: 700 !important; }

/* ---------- Sidebar ---------- */
section[data-testid="stSidebar"] {
  background:
    radial-gradient(420px 260px at 0% 0%, rgba(99, 102, 241, .22), transparent 70%),
    linear-gradient(180deg, #0B0D17 0%, #10122A 100%) !important;
  border-right: 1px solid rgba(255, 255, 255, .06) !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label {
  padding: .62rem .9rem !important;
  border-radius: 10px !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label p { font-size: .9rem !important; font-weight: 500 !important; color: #A7AEC2 !important; }
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover { background: rgba(255, 255, 255, .05) !important; }
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked),
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] {
  background: linear-gradient(90deg, rgba(99, 102, 241, .28), rgba(99, 102, 241, .06)) !important;
  box-shadow: inset 3px 0 0 #818CF8, 0 0 0 1px rgba(129, 140, 248, .18) !important;
}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p { color: #FFFFFF !important; font-weight: 700 !important; }
section[data-testid="stSidebar"] button {
  background: var(--grad-brand) !important;
  box-shadow: 0 6px 18px -6px rgba(99, 102, 241, .6) !important;
}
section[data-testid="stSidebar"] button p, section[data-testid="stSidebar"] button * { color: #FFFFFF !important; }
section[data-testid="stSidebar"] [data-testid="stExpander"] { background: rgba(255, 255, 255, .03) !important; border-color: rgba(255, 255, 255, .08) !important; }
section[data-testid="stSidebar"] [data-testid="stExpander"] summary * { color: #CBD5E1 !important; }

.side-logo-icon {
  background: var(--grad-brand) !important;
  box-shadow: 0 10px 24px -8px rgba(99, 102, 241, .7) !important;
  color: #FFFFFF !important;
}
.side-logo-badge { color: #A5B4FC !important; }
.side-user-card { background: rgba(255, 255, 255, .04) !important; border: 1px solid rgba(255, 255, 255, .07) !important; }
.side-user-avatar { background: linear-gradient(135deg, #818CF8, #8B5CF6) !important; color: #FFFFFF !important; }
.side-label { color: #6B7390 !important; letter-spacing: .14em !important; }

/* ---------- Tabelas, expanders, formulários ---------- */
[data-testid="stDataFrame"], [data-testid="stExpander"], [data-testid="stForm"] {
  border-radius: 14px !important;
  border-color: var(--line) !important;
}
[data-testid="stExpander"] summary:hover { color: var(--brand-3) !important; }
.dv-table th { background: #131A2C !important; color: var(--ink-3) !important; }
.dv-table tbody tr:hover td { background: #F8F9FF !important; }

/* popover */
div[data-baseweb="popover"] > div { border-radius: 14px !important; box-shadow: var(--sh-lg) !important; border: 1px solid var(--line) !important; }

/* toasts */
[data-testid="stToast"] { border-radius: 12px !important; box-shadow: var(--sh-lg) !important; border: 1px solid var(--line) !important; }

/* ---------- Rodapé ---------- */
.app-footer { border-top: 1px solid var(--line) !important; color: var(--ink-4) !important; }

/* ---------- Mobile ---------- */
@media (max-width: 768px) {
  .block-container { padding: 1rem .9rem 4rem !important; }
  .ptb-title { font-size: 1.5rem !important; }
  .st-key-nav_mobile div[data-baseweb="select"] > div { background: var(--navy) !important; border: 1px solid #6366F1 !important; }
}

/* ==========================================================================
   TEMA ESCURO PREMIUM — "Midnight" (camada final, sobrescreve as anteriores)
   Marca: violeta #8B5CF6 → ciano #22D3EE · Positivo #34D399 · Negativo #FB7185
   ========================================================================== */
:root {
  --bg: #070A13;
  --paper: #0F1424;
  --paper-2: #131A2C;
  --paper-3: #182036;
  --ink: #E8EBF4;
  --ink-2: #B4BBCC;
  --ink-3: #8B93A7;
  --ink-4: #6B7389;
  --line: rgba(148,163,184,.12);
  --line-2: rgba(148,163,184,.07);
  --line-3: rgba(148,163,184,.22);
  --brand: #8B5CF6;
  --brand-2: #A78BFA;
  --brand-3: #7C3AED;
  --brand-soft: rgba(139,92,246,.12);
  --brand-glow: rgba(139,92,246,.35);
  --accent: #22D3EE;
  --grad-brand: linear-gradient(135deg, #7C3AED 0%, #8B5CF6 40%, #22D3EE 100%);
  --navy: #070A13;
  --navy-2: #0F1424;
  --navy-3: #182036;
  --pos: #34D399; --pos-bg: rgba(16,185,129,.12); --pos-border: rgba(16,185,129,.35);
  --neg: #FB7185; --neg-bg: rgba(244,63,94,.12); --neg-border: rgba(244,63,94,.35);
  --warn: #FBBF24; --warn-bg: rgba(245,158,11,.12); --warn-border: rgba(245,158,11,.35);
  --sh-xs: 0 1px 0 rgba(255,255,255,.03) inset;
  --sh-sm: 0 1px 0 rgba(255,255,255,.04) inset, 0 10px 30px -18px rgba(0,0,0,.8);
  --sh-md: 0 1px 0 rgba(255,255,255,.05) inset, 0 18px 40px -20px rgba(0,0,0,.9);
  --sh-lg: 0 30px 60px -24px rgba(0,0,0,.9);
}

/* ---------- Base ---------- */
.stApp {
  background:
    radial-gradient(1200px 600px at 110% -10%, rgba(139,92,246,.16), transparent 60%),
    radial-gradient(900px 520px at -10% 0%, rgba(34,211,238,.08), transparent 60%),
    #070A13 !important;
  color: var(--ink) !important;
}
.stApp, .stMarkdown, .stMarkdown p, .stMarkdown li { color: var(--ink-2); }
h1, h2, h3, h4, h5, h6, .stMarkdown h1, .stMarkdown h2, .stMarkdown h3, .stMarkdown h4 { color: var(--ink) !important; }
.block-container { max-width: 1440px !important; padding: .6rem 2.2rem 4rem !important; }
::selection { background: rgba(139,92,246,.35); color: #FFFFFF; }
* { scrollbar-color: #2A3350 transparent; }
*::-webkit-scrollbar-thumb { background: #2A3350; }

/* sem barra lateral: navegação fica no topo */
section[data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"],
[data-testid="stExpandSidebarButton"], #mf-open-sidebar { display: none !important; }
[data-testid="stHeader"] { height: 0 !important; min-height: 0 !important; }

/* ---------- Barra superior ---------- */
.st-key-topbar {
  position: sticky; top: 0; z-index: 990;
  margin: 0 -2.2rem 1.4rem !important;
  width: calc(100% + 4.4rem) !important; max-width: none !important;
  padding: .85rem 2.2rem .35rem !important;
  background: rgba(7,10,19,.78);
  backdrop-filter: saturate(160%) blur(18px);
  -webkit-backdrop-filter: saturate(160%) blur(18px);
  border-bottom: 1px solid var(--line);
  gap: .4rem !important;
}
.tb-brand { display: flex; align-items: center; gap: 12px; }
.tb-logo {
  width: 40px; height: 40px; border-radius: 12px; display: grid; place-items: center;
  background: var(--grad-brand);
  box-shadow: 0 10px 26px -10px rgba(139,92,246,.9), inset 0 1px 0 rgba(255,255,255,.25);
}
.tb-logo span { color: #FFFFFF; font-family: 'Manrope', sans-serif; font-weight: 800; font-size: 1.15rem; }
.tb-name { font-family: 'Manrope', sans-serif; font-weight: 800; font-size: 1.08rem; color: var(--ink); letter-spacing: -.02em; display: flex; align-items: center; gap: 8px; }
.tb-badge { font-size: .6rem; font-weight: 800; letter-spacing: .12em; padding: 2px 7px; border-radius: 6px; color: #0B0F1C; background: linear-gradient(90deg, #A78BFA, #22D3EE); }
.tb-sub { font-size: .75rem; color: var(--ink-3); display: flex; align-items: center; gap: 6px; margin-top: 2px; }
.live-dot { width: 7px; height: 7px; border-radius: 50%; background: #34D399; box-shadow: 0 0 0 3px rgba(52,211,153,.18); display: inline-block; }

/* navegação (radio horizontal) */
.st-key-menu_nav div[role="radiogroup"] { gap: 2px !important; flex-wrap: wrap; }
.st-key-menu_nav div[role="radiogroup"] label {
  margin: 0 !important; padding: .48rem .7rem !important; border-radius: 10px !important; flex-shrink: 0;
  background: transparent !important; transition: background .15s ease, box-shadow .15s ease !important;
  position: relative;
}
.st-key-menu_nav div[role="radiogroup"] label > div:first-child:not(:has(p)),
.st-key-menu_nav label[data-testid="stRadioOption"] > div > div:first-child:not([data-testid]) { display: none !important; }
.st-key-menu_nav div[role="radiogroup"] { flex-wrap: wrap !important; row-gap: 4px !important; }
.st-key-menu_nav div[role="radiogroup"]::-webkit-scrollbar { display: none; }
.st-key-menu_nav div[role="radiogroup"] p { white-space: nowrap !important; }
.st-key-menu_nav div[role="radiogroup"] label p { color: var(--ink-3) !important; font-weight: 600 !important; font-size: .86rem !important; }
.st-key-menu_nav div[role="radiogroup"] label:hover { background: rgba(148,163,184,.07) !important; }
.st-key-menu_nav div[role="radiogroup"] label:hover p { color: var(--ink) !important; }
.st-key-menu_nav label[data-selected="true"],
.st-key-menu_nav div[role="radiogroup"] label:has(input:checked) {
  background: rgba(139,92,246,.14) !important;
  box-shadow: inset 0 0 0 1px rgba(139,92,246,.40) !important;
}
.st-key-menu_nav label[data-selected="true"] p,
.st-key-menu_nav div[role="radiogroup"] label:has(input:checked) p { color: #FFFFFF !important; }
.st-key-menu_nav div[role="radiogroup"] label:has(input:checked)::after {
  content: ""; position: absolute; left: 14px; right: 14px; bottom: -7px; height: 2px; border-radius: 2px; background: var(--grad-brand);
}

/* botão de conta (popover) */
.st-key-topbar [data-testid="stPopoverButton"],
.st-key-topbar [data-testid="stPopover"] button {
  background: var(--paper-2) !important; border: 1px solid var(--line) !important; border-radius: 12px !important;
  color: var(--ink) !important; min-height: 2.5rem; box-shadow: none !important;
}
.st-key-topbar [data-testid="stPopover"] button:hover { border-color: rgba(139,92,246,.5) !important; }
.acc-card { display: flex; gap: 12px; align-items: center; padding: .2rem 0 .8rem; border-bottom: 1px solid var(--line); margin-bottom: .6rem; }
.acc-avatar { width: 42px; height: 42px; border-radius: 12px; background: var(--grad-brand); color: #FFFFFF; display: grid; place-items: center; font-weight: 800; }
.acc-name { color: var(--ink); font-weight: 700; }
.acc-mail { color: var(--ink-3); font-size: .78rem; }
.acc-label { color: var(--ink-4); font-size: .68rem; font-weight: 700; letter-spacing: .12em; text-transform: uppercase; margin: .9rem 0 .35rem; }
.acc-sep { height: 1px; background: var(--line); margin: 1rem 0 .7rem; }

/* ---------- Cabeçalho da página ---------- */
.page-top-bar { padding: .4rem 0 1.1rem; margin-bottom: 1.1rem; border-bottom: none !important; }
.page-top-bar::after { background: linear-gradient(90deg, rgba(139,92,246,.45), rgba(34,211,238,.18) 40%, transparent 80%) !important; }
.ptb-crumb { font-size: .78rem; color: var(--ink-4); margin-bottom: .35rem; letter-spacing: .02em; }
.ptb-crumb span { margin: 0 6px; color: var(--ink-4); }
.ptb-crumb b { color: var(--brand-2); font-weight: 600; }
.ptb-title { color: var(--ink) !important; font-size: 2.05rem !important; font-weight: 800 !important; letter-spacing: -.035em !important; }
.ptb-sub { color: var(--ink-3) !important; }
.ptb-date-badge { background: var(--paper) !important; border: 1px solid var(--line) !important; color: var(--ink-2) !important; box-shadow: none !important; gap: 8px; }
.ptb-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 10px var(--accent); }

/* ---------- Fita de mercado ---------- */
.market-ribbon { background: rgba(15,20,36,.72) !important; border: 1px solid var(--line) !important; box-shadow: var(--sh-sm) !important; }
.mr-left { color: var(--brand-2) !important; }
.mb-pill { background: var(--paper-2) !important; border: 1px solid var(--line) !important; }
.mb-sym { color: var(--ink-3) !important; }
.mb-val { color: var(--ink) !important; }
.mr-right { color: var(--ink-4) !important; }

/* ---------- Cartões ---------- */
[data-testid="stVerticalBlockBorderWrapper"] {
  background: linear-gradient(180deg, rgba(255,255,255,.025), rgba(255,255,255,0) 40%), var(--paper) !important;
  border: 1px solid var(--line) !important;
  border-radius: 18px !important;
  box-shadow: var(--sh-sm) !important;
}
[data-testid="stVerticalBlockBorderWrapper"]:hover { border-color: var(--line-3) !important; box-shadow: var(--sh-md) !important; }
.block-container > [data-testid="stVerticalBlockBorderWrapper"],
.st-key-topbar [data-testid="stVerticalBlockBorderWrapper"] { background: transparent !important; border: none !important; box-shadow: none !important; }
[data-testid="stVerticalBlockBorderWrapper"]:has(.kpi)::before { background: var(--grad-brand) !important; height: 2px !important; }
.kpi-l { color: var(--ink-3) !important; }
.kpi-ico { background: rgba(139,92,246,.12) !important; border: 1px solid rgba(139,92,246,.25) !important; }

.stat, .tk, .meter-box, .card-pro, .person, .dv-wrap, .lg-card, .cal-cell, .empty {
  background: var(--paper) !important; border-color: var(--line) !important; box-shadow: var(--sh-sm) !important;
}
.stat:hover, .tk:hover, .meter-box:hover { border-color: rgba(139,92,246,.4) !important; }
.stat-n, .tk-v, .meter-v, .cell-v, .cell-big, .asset-tk, .dv-nome, .dv-total, .leg-v, .ex-leg b { color: var(--ink) !important; }
.prog-wrap, .seg-bar { background: #1C2338 !important; }
.seg-bar > div + div { border-left-color: var(--paper) !important; }
.cal-head { color: var(--ink-3) !important; }
.cal-cell-empty { background: transparent !important; }
.cal-day-hoje { box-shadow: inset 0 0 0 1px rgba(139,92,246,.6) !important; background: rgba(139,92,246,.08) !important; }
.dv-table th { background: var(--paper-2) !important; color: var(--ink-3) !important; border-color: var(--line) !important; }
.dv-table td { border-color: var(--line) !important; color: var(--ink-2); }
.dv-table tbody tr:hover td { background: rgba(139,92,246,.06) !important; }
.leg-row:hover { background: rgba(148,163,184,.06) !important; }
.chart-t { color: var(--ink) !important; }
.chart-s, .sec-sub, .asset-sub, .cell-l { color: var(--ink-3) !important; }
.sec-t { color: var(--ink) !important; }
.sec-t::before { background: var(--grad-brand) !important; }

/* Destaques escuros (saldo do mês, banners) */
.exec-hero-card, .hero-box {
  background:
    radial-gradient(520px 260px at 100% 0%, rgba(139,92,246,.40), transparent 65%),
    radial-gradient(420px 240px at 0% 120%, rgba(34,211,238,.20), transparent 65%),
    linear-gradient(135deg, #140F2E 0%, #0F1424 55%, #0B1A2A 100%) !important;
  border: 1px solid rgba(139,92,246,.28) !important;
  box-shadow: 0 30px 60px -30px rgba(124,58,237,.55), inset 0 1px 0 rgba(255,255,255,.06) !important;
}
.ehc-metrics { background: rgba(7,10,19,.45) !important; border: 1px solid var(--line) !important; }
.banner { background: var(--paper) !important; border-color: var(--line) !important; }
.banner-d { color: var(--ink-2) !important; }
.insight { background: rgba(139,92,246,.07) !important; border: 1px solid rgba(139,92,246,.22) !important; border-left: 3px solid var(--brand) !important; }
.insight div { color: var(--ink-2) !important; }
.insight b { color: var(--ink) !important; }

/* ---------- Gráficos ---------- */
[data-testid="stPlotlyChart"] { background: transparent !important; border: none !important; box-shadow: none !important; }
.block-container > div [data-testid="stPlotlyChart"] { border-radius: 14px; }

/* ---------- Inputs ---------- */
/* campos de formulário: fundo branco e texto preto (legível nos dois temas) */
[data-testid="stTextInputRootElement"], [data-testid="stNumberInputContainer"], [data-testid="stDateInputField"],
[data-testid="stTextAreaRootElement"], .stSelectbox [role="group"], .stMultiSelect [role="group"], .react-aria-ComboBox > [role="group"] {
  background: #FFFFFF !important; background-color: #FFFFFF !important; border-color: rgba(148,163,184,.45) !important;
}
[data-testid="stTextInputRootElement"] input, [data-testid="stNumberInputContainer"] input, [data-testid="stDateInputField"],
[data-testid="stDateInputField"] *, [data-testid="stTextAreaRootElement"] textarea,
.stSelectbox [role="group"] *, .stMultiSelect [role="group"] *, .stSelectbox input, .stMultiSelect input {
  color: #0F172A !important; -webkit-text-fill-color: #0F172A !important; caret-color: #0F172A !important;
}
.stSelectbox [role="group"] svg, .stMultiSelect [role="group"] svg, [data-testid="stDateInputField"] svg { fill: #475569 !important; color: #475569 !important; }
.stTextInput div[data-baseweb="input"], .stNumberInput div[data-baseweb="input"], .stDateInput div[data-baseweb="input"],
.stSelectbox div[data-baseweb="select"] > div, .stTextArea div[data-baseweb="textarea"], .stMultiSelect div[data-baseweb="select"] > div,
.stTextInput [data-baseweb="base-input"], .stNumberInput [data-baseweb="base-input"], .stDateInput [data-baseweb="base-input"], .stTextArea [data-baseweb="base-input"] {
  background: #FFFFFF !important; background-color: #FFFFFF !important; border-color: rgba(148,163,184,.45) !important; box-shadow: none !important;
}
.stTextInput input, .stNumberInput input, .stDateInput input, .stTextArea textarea,
.stTextInput input[type="password"], [data-testid="stTextInputRootElement"] input {
  background: transparent !important; color: #0F172A !important; -webkit-text-fill-color: #0F172A !important; caret-color: #0F172A !important;
}
.stApp input::placeholder, .stApp textarea::placeholder { color: #94A3B8 !important; -webkit-text-fill-color: #94A3B8 !important; opacity: 1 !important; }
.stApp input:-webkit-autofill, .stApp input:-webkit-autofill:hover, .stApp input:-webkit-autofill:focus,
.stApp textarea:-webkit-autofill {
  -webkit-box-shadow: 0 0 0 1000px #FFFFFF inset !important; box-shadow: 0 0 0 1000px #FFFFFF inset !important;
  -webkit-text-fill-color: #0F172A !important; caret-color: #0F172A !important; transition: background-color 9999s ease-out 0s;
}
.stSelectbox div[data-baseweb="select"] > div *, .stMultiSelect div[data-baseweb="select"] > div * { color: #0F172A !important; -webkit-text-fill-color: #0F172A !important; }
.stSelectbox div[data-baseweb="select"] svg, .stDateInput svg, .stTextInput button svg, .stNumberInput button svg { fill: #475569 !important; color: #475569 !important; }
.stTextInput button, .stNumberInput button { background: transparent !important; color: #475569 !important; border: none !important; }
.stNumberInput [data-testid="stNumberInputStepDown"], .stNumberInput [data-testid="stNumberInputStepUp"] { background: #F1F5F9 !important; }
[data-testid="InputInstructions"], [data-testid="InputInstructions"] * { color: #64748B !important; }
.stTextInput div[data-baseweb="input"]:focus-within, .stNumberInput div[data-baseweb="input"]:focus-within,
.stDateInput div[data-baseweb="input"]:focus-within, .stSelectbox div[data-baseweb="select"] > div:focus-within,
.stTextArea div[data-baseweb="textarea"]:focus-within { border-color: #8B5CF6 !important; box-shadow: 0 0 0 3px rgba(139,92,246,.25) !important; }
.stApp label p, [data-testid="stWidgetLabel"] p { color: var(--ink-2) !important; }

/* ---------- Botões ---------- */
[data-testid="stBaseButton-primary"], [data-testid="stBaseButton-primaryFormSubmit"], .stButton > button[kind="primary"] {
  background: var(--grad-brand) !important; border: none !important; color: #FFFFFF !important;
  box-shadow: 0 10px 24px -12px rgba(139,92,246,.9), inset 0 1px 0 rgba(255,255,255,.2) !important;
}
[data-testid="stBaseButton-secondary"], [data-testid="stBaseButton-secondaryFormSubmit"], .stButton > button[kind="secondary"],
[data-testid="stPopover"] button, [data-testid="stBaseButton-tertiary"] {
  background: var(--paper-2) !important; border: 1px solid var(--line) !important; color: var(--ink) !important; box-shadow: none !important;
}
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-secondaryFormSubmit"]:hover, [data-testid="stPopover"] button:hover {
  border-color: rgba(139,92,246,.55) !important; background: rgba(139,92,246,.10) !important; color: #FFFFFF !important;
}
[data-testid="stBaseButton-secondary"] *, [data-testid="stPopover"] button * { color: inherit !important; }

/* ---------- Abas ---------- */
div[role="tablist"] { background: var(--paper) !important; border: 1px solid var(--line) !important; box-shadow: none !important; }
[data-testid="stTabs"] button[role="tab"], button[role="tab"] { color: var(--ink-3) !important; }
[data-testid="stTabs"] button[role="tab"]:hover, button[role="tab"]:hover { background: rgba(148,163,184,.08) !important; color: var(--ink) !important; }
[data-testid="stTabs"] button[role="tab"][aria-selected="true"], button[role="tab"][aria-selected="true"] {
  background: var(--grad-brand) !important; color: #FFFFFF !important; box-shadow: 0 8px 20px -10px rgba(139,92,246,.9) !important;
}

/* ---------- Popover, expander, formulário, tabela, toast ---------- */
div[data-baseweb="popover"] > div, div[data-baseweb="popover"] [data-testid="stPopoverBody"] {
  background: var(--paper-2) !important; border: 1px solid var(--line-3) !important; border-radius: 16px !important; box-shadow: var(--sh-lg) !important;
}
[data-testid="stExpander"], [data-testid="stExpander"] details { background: var(--paper) !important; border-color: var(--line) !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: var(--ink) !important; }
[data-testid="stForm"] { background: var(--paper) !important; border-color: var(--line) !important; }
[data-testid="stDataFrame"] { border: 1px solid var(--line) !important; }
[data-testid="stToast"] { background: var(--paper-2) !important; border: 1px solid var(--line-3) !important; color: var(--ink) !important; }
[data-testid="stAlert"] { border-radius: 12px !important; }
hr { border-color: var(--line) !important; }

/* chips e status ficam translúcidos no escuro */
.chip, .badge-status, .mb-tag, .tk-p { backdrop-filter: none; }

/* ---------- Rodapé ---------- */
.app-footer { color: var(--ink-4) !important; border-top: 1px solid var(--line) !important; }

.st-key-btn_tema button { min-height: 2.5rem !important; padding: 0 .4rem !important; }
.st-key-topbar [data-testid="stPopoverButton"], .st-key-topbar button { transition: none !important; }
.st-key-btn_tema button p { font-size: 1.15rem !important; line-height: 1.2 !important; overflow: visible !important; margin: 0 !important; }
/* ---------- Celular e tablet ---------- */
.st-key-nav_mobile { display: none !important; }
.dv-wrap { overflow-x: auto !important; -webkit-overflow-scrolling: touch; }
/* ---------- Grades de indicadores que se ajustam a qualquer tela ---------- */
/* 4 indicadores: 4 colunas no notebook, 2x2 no tablet/celular (nunca 3+1) */
.stats:has(> .stat:nth-child(4):last-child) { grid-template-columns: repeat(4, minmax(0, 1fr)) !important; }
.stats:has(> .stat:nth-child(3):last-child) { grid-template-columns: repeat(3, minmax(0, 1fr)) !important; }
.stats:has(> .stat:nth-child(2):last-child) { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
.stat { min-width: 0; }
.stat-n { overflow-wrap: anywhere; }
@media (max-width: 1100px) {
  .stats:has(> .stat:nth-child(4):last-child) { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; }
}
@media (max-width: 640px) {
  .stats { grid-template-columns: repeat(2, minmax(0, 1fr)) !important; gap: 10px !important; }
  /* número ímpar de indicadores: o primeiro vira destaque ocupando a linha toda */
  .stats > .stat:first-child:nth-last-child(odd) { grid-column: 1 / -1; }
  .stat { padding: .95rem 1rem !important; }
}

/* 5 cartões do topo (Visão Geral): quebram em linhas equilibradas em vez de espremer */
[data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .kpi) { flex-wrap: wrap !important; row-gap: 12px !important; }
@media (max-width: 1180px) {
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .kpi) > [data-testid="stColumn"] {
    flex: 1 1 calc(33.333% - 1rem) !important; min-width: calc(33.333% - 1rem) !important; width: auto !important;
  }
}
@media (max-width: 640px) {
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .kpi) { gap: 10px !important; }
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .kpi) > [data-testid="stColumn"] {
    flex: 1 1 calc(50% - 5px) !important; min-width: calc(50% - 5px) !important; max-width: 100% !important;
  }
  .kpi-ico { display: none !important; }
  .kpi-l { font-size: .66rem !important; letter-spacing: .06em !important; }
}

/* destaque do saldo do mês no celular: Recursos e Despesas lado a lado, Sobra embaixo */
@media (max-width: 640px) {
  .ehc-metrics { display: grid !important; grid-template-columns: 1fr 1fr; gap: 12px 14px !important; padding: .9rem !important; }
  .ehc-tile { min-width: 0 !important; }
  .ehc-tile:last-child { grid-column: 1 / -1; padding-top: 10px; border-top: 1px solid var(--line); }
  .ehc-tile-v { font-size: clamp(1rem, 4.8vw, 1.2rem) !important; white-space: nowrap; }
  .ehc-tile-l { font-size: .62rem !important; }
}

/* ---------- Somador de parcelas (Dívida Parcelada) ---------- */
[class*="st-key-somador_"] { position: sticky; top: .5rem; z-index: 50; }
[class*="st-key-somador_"] [data-testid="stVerticalBlockBorderWrapper"], [class*="st-key-somador_"] {
  background: radial-gradient(420px 180px at 100% 0%, rgba(139,92,246,.22), transparent 70%), var(--paper) !important;
  border-color: rgba(139,92,246,.40) !important;
}
.sm-wrap { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; flex-wrap: wrap; }
.sm-l { color: var(--ink-3); font-size: .72rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
.sm-n { font-family: 'Manrope', sans-serif; font-weight: 800; font-size: 2rem; letter-spacing: -.03em; color: var(--brand-2); font-variant-numeric: tabular-nums; margin-top: 4px; }
.sm-s { color: var(--ink-3); font-size: .8rem; }
.sm-b { display: flex; flex-direction: column; align-items: flex-end; gap: 2px; font-size: .78rem; color: var(--ink-3); }
.sm-b b { font-size: 1.15rem; font-variant-numeric: tabular-nums; }
@media (max-width: 640px) {
  [class*="st-key-somador_"] { top: 0; }
  [class*="st-key-somador_"] [data-testid="stHorizontalBlock"] { flex-wrap: nowrap !important; gap: 8px !important; }
  [class*="st-key-somador_"] [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] { min-width: 0 !important; flex: 1 1 0 !important; width: auto !important; }
  .sm-n { font-size: 1.6rem; } .sm-b { align-items: flex-start; }
}

/* ---------- Saldo automático da conta ---------- */
.sc-wrap { padding: .2rem .2rem .4rem; }
.sc-l { color: var(--ink-3); font-size: .72rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; display: flex; align-items: center; gap: 8px; }
.sc-n { font-family: 'Manrope', sans-serif; font-weight: 800; font-size: 2.1rem; letter-spacing: -.035em; margin-top: 6px; font-variant-numeric: tabular-nums; }
.sc-s { color: var(--ink-3); font-size: .82rem; margin-top: 2px; }
.sc-rows { margin-top: .8rem; border-top: 1px solid var(--line); padding-top: .5rem; display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); column-gap: 28px; }
.sc-row { display: flex; justify-content: space-between; gap: 10px; padding: .32rem 0; font-size: .84rem; color: var(--ink-2); border-bottom: 1px dashed var(--line-2); }
.sc-row b { font-variant-numeric: tabular-nums; white-space: nowrap; }
@media (max-width: 640px) { .sc-n { font-size: 1.7rem; } .sc-rows { grid-template-columns: 1fr; } }

/* ---------- Painel de devedores ---------- */
.dvp { display: grid; grid-template-columns: 1.35fr 1fr 1fr; gap: 16px; margin-bottom: 1.6rem; }
.dvp-main, .dvp-side {
  position: relative; background: var(--paper); border: 1px solid var(--line); border-radius: var(--r-lg);
  padding: 1.2rem 1.35rem; box-shadow: var(--sh-sm); min-width: 0;
}
.dvp-main { background: radial-gradient(420px 200px at 100% 0%, rgba(139,92,246,.18), transparent 70%), var(--paper); }
.dvp-l { color: var(--ink-3); font-size: .72rem; font-weight: 700; letter-spacing: .08em; text-transform: uppercase; }
.dvp-n { font-family: 'Manrope', sans-serif; font-weight: 800; font-size: 1.75rem; letter-spacing: -.03em; color: var(--ink); margin-top: 6px; font-variant-numeric: tabular-nums; }
.dvp-s { color: var(--ink-3); font-size: .8rem; margin-top: 4px; }
.dvp-bar { height: 8px; border-radius: 99px; background: rgba(148,163,184,.14); overflow: hidden; margin: 12px 0 6px; }
.dvp-bar > div { height: 100%; border-radius: 99px; background: linear-gradient(90deg, #10B981, #22D3EE); box-shadow: 0 0 12px rgba(34,211,238,.45); }
.dvp-leg { display: flex; justify-content: space-between; gap: 8px; font-size: .76rem; color: var(--ink-3); }
.dvp-leg b { color: var(--ink); font-weight: 700; }
.dvp-side .dvp-n { font-size: 1.45rem; }
.dvp-ico { position: absolute; top: 14px; right: 14px; width: 32px; height: 32px; border-radius: 10px; display: grid; place-items: center; font-size: .95rem; }
.dvp-alerta { border-color: rgba(244,63,94,.35); background: radial-gradient(300px 140px at 100% 0%, rgba(244,63,94,.14), transparent 70%), var(--paper); }
.dvp-ok { border-color: rgba(16,185,129,.30); }
@media (max-width: 900px) { .dvp { grid-template-columns: 1fr 1fr; } .dvp-main { grid-column: 1 / -1; } }
@media (max-width: 640px) {
  .dvp { gap: 10px; }
  .dvp-main, .dvp-side { padding: 1rem; }
  .dvp-n { font-size: 1.45rem; } .dvp-side .dvp-n { font-size: clamp(1rem, 5vw, 1.2rem); white-space: nowrap; }
  .dvp-l { font-size: .64rem; } .dvp-ico { display: none; }
}

/* scripts auxiliares (molduras invisíveis) não ocupam espaço no layout */
[class*="st-key-jsaux_"] {
  position: absolute !important; width: 0 !important; height: 0 !important; overflow: hidden !important; margin: 0 !important; padding: 0 !important;
}
/* Menu no celular/tablet: uma única linha de abas que desliza para o lado (como nos apps de banco),
   com espaçamento uniforme, aba ativa destacada e esmaecimento na borda indicando que há mais itens. */
@media (max-width: 900px) {
  .st-key-menu_nav { width: 100% !important; margin: .35rem 0 0 !important; }
  .st-key-menu_nav [data-testid="stRadio"], .st-key-menu_nav [data-testid="stRadio"] > div { width: 100% !important; max-width: 100% !important; }
  .st-key-menu_nav div[role="radiogroup"] {
    display: flex !important; flex-wrap: nowrap !important; overflow-x: auto !important; overflow-y: hidden !important;
    gap: 8px !important; row-gap: 0 !important; padding: 2px 28px 8px 2px !important; margin: 0 !important;
    scroll-snap-type: x proximity; scroll-behavior: smooth; -webkit-overflow-scrolling: touch; overscroll-behavior-x: contain;
    scrollbar-width: none; width: 100% !important;
    -webkit-mask-image: linear-gradient(90deg, #000 0, #000 calc(100% - 36px), transparent 100%);
            mask-image: linear-gradient(90deg, #000 0, #000 calc(100% - 36px), transparent 100%);
  }
  .st-key-menu_nav div[role="radiogroup"]::-webkit-scrollbar { display: none !important; height: 0 !important; }
  .st-key-menu_nav div[role="radiogroup"] label {
    flex: 0 0 auto !important; scroll-snap-align: start; min-height: 40px; display: inline-flex !important; align-items: center !important;
    padding: .5rem .95rem !important; border-radius: 999px !important;
    background: var(--paper-2) !important; border: 1px solid var(--line) !important; box-shadow: none !important;
  }
  .st-key-menu_nav div[role="radiogroup"] label p { font-size: .84rem !important; line-height: 1 !important; margin: 0 !important; }
  .st-key-menu_nav div[role="radiogroup"] label:has(input:checked) {
    background: var(--grad-brand) !important; border-color: transparent !important;
    box-shadow: 0 8px 18px -10px rgba(139,92,246,.95) !important;
  }
  .st-key-menu_nav div[role="radiogroup"] label:has(input:checked) p { color: #FFFFFF !important; }
  .st-key-menu_nav div[role="radiogroup"] label:has(input:checked)::after { display: none !important; }
}
@media (max-width: 768px) {
  .stApp, [data-testid="stAppViewContainer"], [data-testid="stMain"], .block-container { overflow-x: hidden !important; }
  .block-container { padding: .5rem .85rem 4rem !important; }
  .st-key-topbar { position: relative !important; margin: 0 0 1rem !important; width: 100% !important; padding: .6rem 0 .8rem !important;
                   background: transparent !important; backdrop-filter: none !important; -webkit-backdrop-filter: none !important; }
  .st-key-topbar [data-testid="stHorizontalBlock"] { flex-wrap: wrap !important; gap: .5rem !important; }
  .st-key-topbar [data-testid="stColumn"], .st-key-topbar [data-testid="column"] { min-width: 0 !important; width: auto !important; flex: 1 1 0 !important; }
  .st-key-topbar [data-testid="stColumn"]:first-child, .st-key-topbar [data-testid="column"]:first-child { flex: 1 1 100% !important; }
  .st-key-topbar [data-testid="stColumn"]:nth-child(2), .st-key-topbar [data-testid="column"]:nth-child(2) { flex: 0 0 56px !important; }
  .tb-logo { flex-shrink: 0; }
  .st-key-topbar [data-testid="stColumn"]:first-child, .st-key-topbar [data-testid="column"]:first-child { min-height: 48px !important; }
  .tb-brand { min-height: 44px; }
  .tb-sub { display: none !important; }
  .tb-logo { width: 34px; height: 34px; }
  .page-top-bar { flex-direction: column; align-items: flex-start !important; gap: 10px; }
  .ptb-title { font-size: 1.45rem !important; }
  .ptb-sub { font-size: .86rem !important; }
  .exec-hero-card, .hero-box { padding: 1.2rem 1.1rem !important; }
  .ehc-big-num { font-size: 2rem !important; }
  .ehc-metrics { width: 100%; }
  .ehc-tile { min-width: 45% !important; }
  .market-ribbon { flex-direction: column; align-items: flex-start !important; }
  .mr-scroll { gap: 8px !important; }
  .stats { grid-template-columns: 1fr 1fr !important; }
  .banner { flex-direction: column; align-items: flex-start !important; }
  .banner-v, .banner-vl { text-align: left !important; }
  div[role="tablist"] { display: flex !important; flex-wrap: nowrap !important; overflow-x: auto !important; }
  /* valores dos cartões numa linha só (sem quebrar "R$" do número) */
  .kpi-n, .stat-n { font-size: clamp(1.02rem, 5.2vw, 1.3rem) !important; white-space: nowrap !important; letter-spacing: -.02em; }
  .kpi-l, .stat-l { white-space: normal !important; line-height: 1.25 !important; }
}
"""

CSS_LOGIN = r"""
.stApp {
  background: radial-gradient(1000px 520px at 10% -5%, rgba(139,92,246,.28) 0%, transparent 65%),
              radial-gradient(900px 520px at 95% 105%, rgba(34,211,238,.14) 0%, transparent 65%),
              #070A13 !important;
}
.st-key-topbar, .st-key-nav_mobile { display: none !important; }
.lg-card { background: rgba(15,20,36,.8) !important; border: 1px solid rgba(148,163,184,.12) !important; }
.lg-badge { background: rgba(139,92,246,.14) !important; color: #C4B5FD !important; border-color: rgba(139,92,246,.35) !important; }
.lg-h span { background: linear-gradient(120deg, #A78BFA, #22D3EE) !important; -webkit-background-clip: text !important; background-clip: text !important; color: transparent !important; }
.lg-p, .lg-fd { color: #A3ABBD !important; }
.lg-logo { background: linear-gradient(135deg, #7C3AED, #8B5CF6 45%, #22D3EE) !important; }
.block-container { max-width: 1080px !important; padding-top: 2.5rem !important; }
section[data-testid="stSidebar"], [data-testid="collapsedControl"], [data-testid="stSidebarCollapsedControl"],
[data-testid="stExpandSidebarButton"] { display: none !important; }
.lg-top { text-align: center; margin-bottom: 1.4rem; }
.lg-badge {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  background: #0F1424;
  border: 1px solid rgba(139,92,246,.30);
  border-radius: 999px;
  padding: 6px 18px;
  font-size: .78rem;
  font-weight: 800;
  color: #A78BFA;
  letter-spacing: .08em;
  text-transform: uppercase;
  box-shadow: 0 2px 6px rgba(79,70,229,.08);
}
.lg-h {
  font-size: 2.6rem;
  font-weight: 900;
  letter-spacing: -.04em;
  line-height: 1.15;
  color: #E8EBF4;
  margin: 1.2rem 0 .8rem;
}
.lg-h span {
  background: linear-gradient(120deg, #7C3AED, #8B5CF6);
  -webkit-background-clip: text;
  background-clip: text;
  color: transparent;
}
.lg-p {
  font-size: 1.05rem;
  color: #A3ABBD;
  line-height: 1.65;
  max-width: 660px;
  margin: 0 auto;
}
.lg-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(235px, 1fr));
  gap: 16px;
  margin: 2rem 0 2.4rem;
}
.lg-card {
  background: #0F1424;
  border: 1px solid rgba(148,163,184,.12);
  border-radius: 16px;
  padding: 1.25rem 1.35rem;
  box-shadow: 0 2px 8px rgba(11,18,32,.04);
  transition: all .2s ease;
}
.lg-card:hover {
  transform: translateY(-2px);
  box-shadow: 0 12px 24px -6px rgba(15,23,42,.08);
  border-color: rgba(148,163,184,.18);
}
.lg-ic {
  width: 42px;
  height: 42px;
  border-radius: 12px;
  background: rgba(139,92,246,.12);
  border: 1px solid rgba(139,92,246,.30);
  display: grid;
  place-items: center;
  font-size: 1.2rem;
  margin-bottom: .8rem;
}
.lg-ft { font-weight: 800; color: #E8EBF4; font-size: .98rem; }
.lg-fd { color: #8B93A7; font-size: .85rem; margin-top: 4px; line-height: 1.5; }
.lg-logo {
  width: 56px;
  height: 56px;
  border-radius: 16px;
  background: linear-gradient(135deg, #8B5CF6, #7C3AED);
  display: grid;
  place-items: center;
  font-size: 1.25rem;
  font-weight: 800;
  color: #FFFFFF;
  letter-spacing: .02em;
  margin: 0 auto 12px;
  box-shadow: 0 12px 26px -8px rgba(79,70,229,.5);
}
[data-testid="stImage"] img { border-radius: 20px; box-shadow: 0 24px 50px -20px rgba(11,18,32,.35); }
@media (max-width: 768px) { .lg-h { font-size: 1.9rem; } }
"""

def carregar_css(css):
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)

carregar_css(CSS_PRINCIPAL)

# ==============================================================================
# TELA DE LOGIN (ACESSO EXCLUSIVO PARA CLIENTES + BOTÃO DE COMPRA)
# Versão protegida: SEM cadastro público. Quem não é cliente vê o botão de compra.
# ==============================================================================
if "auth_user" not in st.session_state:
    st.session_state["auth_user"] = None
if "auth_nome" not in st.session_state:
    st.session_state["auth_nome"] = ""

def _caminho_foto_sistema():
    base = os.path.dirname(os.path.abspath(__file__)) if "__file__" in globals() else os.getcwd()
    for nome in IMAGENS_APRESENTACAO:
        for raiz in (base, os.getcwd()):
            p = os.path.join(raiz, nome)
            if os.path.exists(p):
                return p
    return None

def render_tela_login():
    if st.session_state.pop("_apagar_cookie", False):
        apagar_cookie_sessao()
    # CSS exclusivo da tela de login (não afeta o painel depois que o cliente entra)
    carregar_css(CSS_LOGIN)

    # --- 1) FOTO DO SISTEMA NO COMEÇO ---
    foto = _caminho_foto_sistema()
    if foto:
        st.image(foto, width="stretch")
    else:
        md(f"""
        <div class="lg-top">
          <div class="lg-logo">INV</div>
          <div style="font-size:1.6rem;font-weight:900;color:#E8EBF4;letter-spacing:-.03em">{APP_NOME}</div>
        </div>
        """)

    # --- 2) IMPORTÂNCIA DA ORGANIZAÇÃO FINANCEIRA ---
    md(f"""
    <div class="lg-top">
      <div class="lg-badge">{APP_NOME}</div>
      <div class="lg-h">Organizar o dinheiro é o primeiro passo para <span>conquistar sua liberdade.</span></div>
      <div class="lg-p">{APP_SLOGAN}. Quem sabe exatamente quanto ganha, quanto deve e para onde o dinheiro vai toma decisões melhores, evita dívidas e constrói patrimônio com tranquilidade.</div>
    </div>
    <div class="lg-grid">
      <div class="lg-card"><div class="lg-ic">🎯</div><div class="lg-ft">Clareza para decidir</div><div class="lg-fd">Veja num só painel investimentos, cartão, contas, caixinhas e metas, sem planilhas espalhadas.</div></div>
      <div class="lg-card"><div class="lg-ic">🛡️</div><div class="lg-ft">Fim dos sustos</div><div class="lg-fd">Calendário de vencimentos e diagnóstico do mês mostram o que você pode gastar com segurança.</div></div>
      <div class="lg-card"><div class="lg-ic">📈</div><div class="lg-ft">Patrimônio crescendo</div><div class="lg-fd">Acompanhe ações, FIIs, cripto e dólar em tempo real e defina metas de patrimônio e renda.</div></div>
      <div class="lg-card"><div class="lg-ic">📱</div><div class="lg-ft">Em qualquer lugar</div><div class="lg-fd">Acesse do computador ou do celular, com seus dados protegidos e isolados na nuvem.</div></div>
    </div>
    """)

    # --- 3) LOGIN + CADASTRO (ou botão de compra, se VENDAS_ATIVAS) ---
    cadastrando = (not VENDAS_ATIVAS) and st.session_state.get("_modo_cadastro", False)
    c_center = st.columns([1, 1.5, 1])[1]
    with c_center:
        _sub = "Entre com sua conta ou adquira sua licença" if VENDAS_ATIVAS else "Entre com sua conta ou crie seu acesso gratuito"
        md(f"""
        <div style="text-align:center;margin-bottom:1rem">
          <div style="font-size:1.35rem;font-weight:800;color:#E8EBF4;letter-spacing:-.02em">{'Crie seu acesso' if cadastrando else 'Acesse seu painel financeiro'}</div>
          <div style="font-size:.88rem;color:#8B93A7;margin-top:2px">{'Leva menos de um minuto' if cadastrando else _sub}</div>
        </div>
        """)

        with st.container(border=True):
            if cadastrando:
                _form_cadastro()
                st.divider()
                st.markdown("<p style='text-align:center;font-size:0.88rem;color:#8B93A7;margin-bottom:8px'>Já tem uma conta?</p>", unsafe_allow_html=True)
                if st.button("Entrar com minha conta", width="stretch", key="btn_ir_login"):
                    st.session_state["_modo_cadastro"] = False
                    st.rerun()
            else:
                st.markdown("#### Acessar minha conta")
                with st.form("form_login"):
                    email_login = st.text_input("E-mail cadastrado", placeholder="seu.email@exemplo.com").strip().lower()
                    senha_login = st.text_input("Sua senha", type="password", placeholder="Digite sua senha")
                    btn_entrar = st.form_submit_button("Entrar no painel", width="stretch", type="primary")

                    if btn_entrar:
                        if not email_login or not senha_login:
                            st.error("Preencha o e-mail e a senha.")
                        else:
                            try:
                                res = supabase.auth.sign_in_with_password({"email": email_login, "password": senha_login})
                                if res.user and res.session:
                                    _entrar_com_sessao(res)
                            except Exception as e:
                                if "confirm" in str(e).lower():
                                    st.error("Confirme seu e-mail pelo link que enviamos antes de entrar.")
                                else:
                                    st.error("E-mail ou senha incorretos.")

                st.divider()
                st.markdown(f"<p style='text-align:center;font-size:0.88rem;color:#8B93A7;margin-bottom:8px'>{'Ainda não tem sua licença de acesso?' if VENDAS_ATIVAS else 'Ainda não tem conta?'}</p>", unsafe_allow_html=True)
                if VENDAS_ATIVAS:
                    st.link_button("Adquirir meu acesso", LINK_COMPRA, width="stretch", type="primary")
                elif st.button("Adquirir meu acesso", width="stretch", type="primary", key="btn_ir_cadastro"):
                    st.session_state["_modo_cadastro"] = True
                    st.rerun()

        st.markdown("<p style='text-align:center;font-size:0.75rem;color:#7A8299;margin-top:1.2rem'>Ambiente seguro e protegido contra acessos não autorizados.</p>", unsafe_allow_html=True)

def _entrar_com_sessao(res):
    """Guarda a sessão do Supabase e abre o painel."""
    st.session_state["auth_user"] = res.user
    st.session_state["auth_session"] = res.session
    st.session_state["_saiu"] = False
    st.session_state["_modo_cadastro"] = False
    supabase.auth.set_session(res.session.access_token, res.session.refresh_token)
    st.rerun()

_RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")

def _form_cadastro():
    """Cria a conta no Supabase (e-mail + senha) e entra direto no painel."""
    with st.form("form_cadastro"):
        nome_c = st.text_input("Seu nome", placeholder="Como quer ser chamado(a)", max_chars=60).strip()
        email_c = st.text_input("E-mail", placeholder="seu.email@exemplo.com", max_chars=120).strip().lower()
        senha_c = st.text_input("Crie uma senha", type="password", placeholder="8+ caracteres, letras e números", max_chars=72)
        senha_c2 = st.text_input("Repita a senha", type="password", placeholder="Digite a senha novamente", max_chars=72)
        enviar = st.form_submit_button("Criar meu acesso e entrar", width="stretch", type="primary")
    if not enviar:
        return
    if not nome_c or not email_c or not senha_c:
        st.error("Preencha nome, e-mail e senha.")
    elif not _RE_EMAIL.match(email_c):
        st.error("Digite um e-mail válido.")
    elif len(senha_c) < 8 or not re.search(r"[A-Za-z]", senha_c) or not re.search(r"\d", senha_c):
        st.error("A senha precisa ter pelo menos 8 caracteres, com letras e números.")
    elif senha_c != senha_c2:
        st.error("As senhas não coincidem.")
    else:
        try:
            res = supabase.auth.sign_up({"email": email_c, "password": senha_c, "options": {"data": {"nome": nome_c}, "email_redirect_to": APP_URL}})
        except Exception as e:
            msg = str(e).lower()
            if "already" in msg or "registered" in msg or "exists" in msg:
                st.error("Este e-mail já tem conta. Clique em “Entrar com minha conta”.")
            elif "not allowed" in msg or "disabled" in msg:
                st.error("O cadastro de novas contas está temporariamente fechado.")
            elif "rate" in msg or "too many" in msg or "security purposes" in msg:
                st.error("Muitas tentativas seguidas. Aguarde um minuto e tente de novo.")
            elif "password" in msg:
                st.error("Senha muito fraca. Use uma senha mais longa, misturando letras e números.")
            else:
                st.error("Não foi possível criar sua conta agora. Tente novamente em instantes.")
            return
        usuario = getattr(res, "user", None)
        if usuario is not None and getattr(usuario, "identities", None) == []:
            # o Supabase responde assim quando o e-mail já existe (sem revelar a conta)
            st.error("Este e-mail já tem conta. Clique em “Entrar com minha conta”.")
        elif getattr(res, "session", None) is not None and usuario is not None:
            st.session_state["auth_nome"] = nome_c
            _entrar_com_sessao(res)
        elif usuario is not None:
            st.success("Conta criada! Enviamos um link de confirmação para o seu e-mail. "
                       "Confirme e depois entre com seu e-mail e senha.")
        else:
            st.error("Não foi possível criar sua conta agora. Tente novamente em instantes.")

# --- Sessão persistente: o refresh token fica em um cookie do navegador, assim o
# --- F5 / recarregar a página não derruba o login. (Requer Streamlit >= 1.37)
COOKIE_SESSAO = "mf_rt"

def _ler_cookie_sessao():
    try:
        return st.context.cookies.get(COOKIE_SESSAO)
    except Exception:
        return None

def gravar_cookie_sessao(refresh_token):
    if not refresh_token:
        return
    tok = urllib.parse.quote(str(refresh_token), safe="")
    script_invisivel(
        "<script>(function(){try{var p=window.parent;"
        "var sec=(p.location.protocol==='https:')?'; Secure':'';"
        f"p.document.cookie='{COOKIE_SESSAO}={tok}; path=/; max-age=2592000; SameSite=Lax'+sec;"
        "}catch(e){}})();</script>", "grava_cookie")

def apagar_cookie_sessao():
    script_invisivel(
        "<script>(function(){try{var p=window.parent;"
        f"p.document.cookie='{COOKIE_SESSAO}=; path=/; max-age=0; SameSite=Lax';"
        "}catch(e){}})();</script>", "apaga_cookie")

def carregar_dados_local():
    d_init = estrutura_inicial_dados()
    if os.path.exists(ARQUIVO_DADOS_LOCAL):
        try:
            with open(ARQUIVO_DADOS_LOCAL, "r", encoding="utf-8") as f:
                d = json.load(f)
                for k, v in d_init.items():
                    d.setdefault(k, v)
                return d, NOME_LOCAL
        except Exception:
            pass
    return d_init, NOME_LOCAL

def salvar_dados_local(dados):
    """Gravação atômica: escreve num arquivo temporário e troca de uma vez.
    Se o computador desligar no meio, o arquivo antigo continua íntegro."""
    tmp = ARQUIVO_DADOS_LOCAL + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=1, default=str)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, ARQUIVO_DADOS_LOCAL)
    except Exception:
        st.toast("Não foi possível salvar os dados neste computador. Tente novamente.", icon="⚠️")

if st.session_state.get("auth_user") is None:
    if MODO_LOCAL or not supabase:
        class LocalUser:
            id = "user_local"
            email = "local@localhost"
            user_metadata = {"nome": NOME_LOCAL}
        st.session_state["auth_user"] = LocalUser()
        st.session_state["auth_nome"] = NOME_LOCAL
    elif not st.session_state.get("_saiu"):
        _rt = _ler_cookie_sessao()
        if _rt and supabase:
            try:
                _res = supabase.auth.refresh_session(urllib.parse.unquote(_rt))
                if _res and _res.user and _res.session:
                    st.session_state["auth_user"] = _res.user
                    st.session_state["auth_session"] = _res.session
            except Exception:
                pass

if st.session_state.get("auth_user") is None:
    render_tela_login()
    st.stop()

# ==============================================================================
# CARREGAMENTO E SINCRONIZAÇÃO
# ==============================================================================
user_logado = st.session_state["auth_user"]

class ErroCarregamento(Exception):
    """Falha ao ler os dados do cliente na nuvem (não pode cair em dados vazios)."""

def _nome_padrao(user):
    meta = getattr(user, "user_metadata", None) or {}
    nome = str(meta.get("nome") or meta.get("name") or "").strip()
    return nome or (user.email or "Cliente").split("@")[0].replace(".", " ").title()

def carregar_dados_usuario(user):
    """Carrega SOMENTE os dados do próprio usuário.
    Segurança: no modo nuvem o arquivo local nunca é lido nem gravado — o servidor é
    compartilhado por todos os clientes, então um arquivo ali misturaria dados de pessoas
    diferentes. Se a leitura falhar, levanta ErroCarregamento (nunca devolve dados vazios,
    pois a próxima gravação apagaria os dados reais do cliente)."""
    if MODO_LOCAL or not supabase:
        return carregar_dados_local()
    try:
        resp = supabase.table("perfis_financeiros").select("dados, nome").eq("user_id", user.id).limit(1).execute()
    except Exception as e:
        raise ErroCarregamento() from e
    d_init = estrutura_inicial_dados()
    if resp.data:
        d = resp.data[0].get("dados") or {}
        if not isinstance(d, dict):
            raise ErroCarregamento()
        for k, v in d_init.items():
            d.setdefault(k, v)
        return d, (resp.data[0].get("nome") or _nome_padrao(user))
    # Cliente novo: começa com a estrutura vazia (nunca com dados de outra pessoa)
    nome_f = _nome_padrao(user)
    try:
        supabase.table("perfis_financeiros").insert({
            "user_id": user.id, "nome": nome_f, "email": user.email, "dados": d_init
        }).execute()
    except Exception as e:
        raise ErroCarregamento() from e
    return d_init, nome_f

@st.cache_resource(show_spinner=False)
def _fila_gravacao():
    """Uma única thread por processo: as gravações saem em ordem e não travam a tela."""
    return ThreadPoolExecutor(max_workers=1, thread_name_prefix="gravacao")

def _gravar_supabase(cliente, snapshot, user_id, status):
    """Grava em segundo plano com até 3 tentativas. O resultado fica em `status`
    (dicionário da sessão) para a tela avisar o cliente se não salvou."""
    for tentativa in range(3):
        try:
            resp = cliente.table("perfis_financeiros").update({"dados": snapshot}).eq("user_id", user_id).execute()
            # nenhuma linha alterada (sessão expirada ou política RLS bloqueando) = NÃO salvou
            if getattr(resp, "data", None):
                status["erro"] = False
                return
        except Exception:
            pass
        time.sleep(0.6 * (tentativa + 1))
    status["erro"] = True
    status["pendente"] = snapshot

def salvar_dados_usuario(dados, user):
    if MODO_LOCAL or not supabase:
        salvar_dados_local(dados)
        return
    # cópia profunda e barata (dados são JSON puro) para a thread não ver mutações futuras
    snapshot = json.loads(json.dumps(dados, ensure_ascii=False, default=str))
    status = st.session_state.setdefault("_status_gravacao", {"erro": False})
    status.pop("pendente", None)
    _fila_gravacao().submit(_gravar_supabase, supabase, snapshot, user.id, status)

if "db_invest" not in st.session_state or st.session_state.get("db_invest") is None or st.session_state.get("last_uid") != user_logado.id:
    try:
        dados_carregados, nome_usuario = carregar_dados_usuario(user_logado)
    except ErroCarregamento:
        st.error("Não conseguimos carregar seus dados agora. Seus lançamentos estão seguros na nuvem — "
                 "verifique sua internet e tente novamente em instantes.", icon=":material/cloud_off:")
        if st.button("Tentar novamente", type="primary"):
            st.rerun()
        st.stop()
    st.session_state["db_invest"] = dados_carregados
    st.session_state["auth_nome"] = nome_usuario
    st.session_state["last_uid"] = user_logado.id

db = st.session_state["db_invest"]
# token da brapi informado pelo cliente (usado só se o servidor não tiver um próprio)
if not BRAPI_TOKEN:
    BRAPI_TOKEN = str(db.get("config", {}).get("brapi_token", "") or "").strip()
NOME_USUARIO_LOGADO = st.session_state.get("auth_nome", "Usuário")
EMAIL_USUARIO_LOGADO = user_logado.email

def salvar_dados(dados):
    st.session_state["db_invest"] = dados
    salvar_dados_usuario(dados, user_logado)

# Se a última gravação em segundo plano falhou, avisa e permite reenviar
_st_grav = st.session_state.get("_status_gravacao") or {}
if _st_grav.get("erro") and _st_grav.get("pendente") is not None:
    st.warning("A última alteração ainda não foi salva na nuvem (falha de conexão).", icon=":material/sync_problem:")
    if st.button("Salvar novamente", key="btn_reenviar_gravacao", type="primary"):
        salvar_dados(db)
        st.rerun()

def somar_ou_adicionar_ativo(novo):
    """Se o ativo (mesmo ticker e classe) já existe na carteira, soma a quantidade e
    recalcula o preço médio ponderado. Se não existe, cadastra como novo."""
    tk = str(novo["ticker"]).strip().upper()
    cl = novo["classe"]
    for a in db["ativos"]:
        if str(a.get("ticker", "")).strip().upper() == tk and a.get("classe") == cl:
            q_old, q_new = float(a["qtd"]), float(novo["qtd"])
            pm_old, pm_new = float(a["pm"]), float(novo["pm"])
            q_tot = round(q_old + q_new, 8)
            a["pm"] = float((q_old * pm_old + q_new * pm_new) / q_tot) if q_tot > 0 else pm_new
            a["qtd"] = q_tot if (cl in CLASSES_ALT or abs(q_tot - round(q_tot)) > 1e-9) else int(round(q_tot))
            a["preco_atual"] = float(novo.get("preco_atual", a.get("preco_atual", pm_new)))
            if novo.get("data_compra"):
                a["data_compra"] = novo["data_compra"]
            if novo.get("corretora"):
                a["corretora"] = novo["corretora"]
            st.toast(f"{tk} já estava na carteira: quantidade somada e preço médio atualizado!", icon="🔁")
            return True
    db["ativos"].append(novo)
    return False

def consolidar_ativos_duplicados():
    """Junta ativos repetidos (mesmo ticker e classe) em um só, somando as quantidades
    e recalculando o preço médio ponderado. Roda sozinho a cada carregamento."""
    grupos, unicos, mudou = {}, [], False
    for a in db.get("ativos", []):
        k = (str(a.get("ticker", "")).strip().upper(), a.get("classe"))
        if k in grupos:
            base = grupos[k]
            q1, q2 = float(base["qtd"]), float(a["qtd"])
            q_tot = round(q1 + q2, 8)
            if q_tot > 0:
                base["pm"] = float((q1 * float(base["pm"]) + q2 * float(a["pm"])) / q_tot)
            base["qtd"] = q_tot if (k[1] in CLASSES_ALT or abs(q_tot - round(q_tot)) > 1e-9) else int(round(q_tot))
            base["preco_atual"] = float(a.get("preco_atual", base.get("preco_atual", base["pm"])))
            if a.get("data_compra"):
                base["data_compra"] = a["data_compra"]
            if a.get("corretora") and not base.get("corretora"):
                base["corretora"] = a["corretora"]
            mudou = True
        else:
            grupos[k] = a
            unicos.append(a)
    if mudou:
        db["ativos"] = unicos
        salvar_dados(db)
        st.toast("Ativos repetidos foram juntados em um só, com preço médio atualizado.", icon="🔁")
    return mudou

consolidar_ativos_duplicados()

# Mantém o cookie de sessão sempre com o token mais recente
_rt_atual = getattr(st.session_state.get("auth_session"), "refresh_token", None)
if _rt_atual and st.session_state.get("_rt_gravado") != _rt_atual:
    gravar_cookie_sessao(_rt_atual)
    st.session_state["_rt_gravado"] = _rt_atual

# ------------------------------------------------------------------------------
# ACOMPANHAR A DATA: se o dia/mês virar com o site aberto, os filtros acompanham
# ------------------------------------------------------------------------------
CHAVES_FILTRO_MES = [
    "vg_mes", "vg_ano", "diag_mes", "diag_ano", "sel_m_contas", "sel_a_contas",
    "m_prov", "a_prov", "deb_mes", "deb_ano", "sel_mfat", "sel_afat",
]
_hoje_ref = hoje_br()
_ref_mes_anterior = st.session_state.get("_ref_mes")
if _ref_mes_anterior != (_hoje_ref.year, _hoje_ref.month):
    st.session_state["_ref_mes"] = (_hoje_ref.year, _hoje_ref.month)
    if _ref_mes_anterior is not None:  # o mês virou com a sessão aberta
        for _k in CHAVES_FILTRO_MES:
            st.session_state.pop(_k, None)
        st.session_state["fatura_mes_num"] = _hoje_ref.month
        st.session_state["fatura_ano_num"] = _hoje_ref.year
        st.toast("Novo mês: os painéis foram atualizados para " + MESES_PT[_hoje_ref.month - 1] + ".", icon="📅")
st.session_state["_ref_dia"] = _hoje_ref

def _vigia_data():
    # roda a cada 60s: se virou o dia (ou o mês), recarrega o painel sozinho
    if st.session_state.get("_ref_dia") != hoje_br():
        st.rerun()

if hasattr(st, "fragment"):
    st.fragment(run_every=60)(_vigia_data)()

iniciais = "".join([part[0] for part in NOME_USUARIO_LOGADO.split()[:2]]).upper() or "UF"


# ==============================================================================
# FUNÇÕES DE CÁLCULO FINANCEIRO
# ==============================================================================
def eh_reembolso_item(c):
    """Identifica se um lançamento do cartão é reembolso/estorno a ser abatido da fatura."""
    if not isinstance(c, dict):
        return False
    t = str(c.get("tipo", "")).strip().lower()
    return "reembolso" in t or "estorno" in t or c.get("is_reembolso") is True

def inicio_fatura_compra(c):
    try:
        dt_compra = datetime.strptime(str(c["data_compra"]), "%Y-%m-%d").date()
    except Exception:
        dt_compra = hoje_br()

    if c.get("mes_inicio_fatura"):
        try:
            partes = str(c["mes_inicio_fatura"]).split("-")
            a_cand, m_cand = int(partes[0]), int(partes[1])
            diff_meses = (a_cand - dt_compra.year) * 12 + (m_cand - dt_compra.month)
            if 0 <= diff_meses <= 2:
                return a_cand, m_cand
        except Exception:
            pass

    m = dt_compra.month + (1 if dt_compra.day >= DIA_FECHAMENTO_CARTAO else 0)
    a = dt_compra.year + (1 if m > 12 else 0)
    m = 1 if m > 12 else m
    return a, m

def calcular_fatura_cartao_mes(chave_mes):
    total = 0.0
    for c in db.get("cartao_compras", []):
        p_tot = max(int(c.get("parcelas_total", 1)), 1)
        v_parc = float(c.get("valor_parcela", float(c.get("valor_total", 0.0)) / p_tot))
        a_ini, m_ini = inicio_fatura_compra(c)
        eh_reemb = eh_reembolso_item(c)
        for p_idx in range(1, p_tot + 1):
            m_calc = m_ini + (p_idx - 1)
            a_calc = a_ini + (m_calc - 1) // 12
            m_real = ((m_calc - 1) % 12) + 1
            if f"{a_calc:04d}-{m_real:02d}" == chave_mes:
                if eh_reemb:
                    total -= v_parc
                else:
                    total += v_parc
    return max(0.0, total)

# ==============================================================================
# MOTOR DE CÁLCULO CDI E CAIXINHAS (150% DO CDI)
# ==============================================================================
FERIADOS_NACIONAIS_MES_DIA = {
    (1, 1),   # Confraternização Universal
    (4, 21),  # Tiradentes
    (5, 1),   # Dia do Trabalhador
    (9, 7),   # Independência do Brasil
    (10, 12), # Nossa Senhora Aparecida
    (11, 2),  # Finados
    (11, 15), # Proclamação da República
    (11, 20), # Dia da Consciência Negra
    (12, 25), # Natal
}

TABELA_IOF = {
    1: 0.96, 2: 0.93, 3: 0.90, 4: 0.86, 5: 0.83, 6: 0.80, 7: 0.76, 8: 0.73,
    9: 0.70, 10: 0.66, 11: 0.63, 12: 0.60, 13: 0.56, 14: 0.53, 15: 0.50,
    16: 0.46, 17: 0.43, 18: 0.40, 19: 0.36, 20: 0.33, 21: 0.30, 22: 0.26,
    23: 0.23, 24: 0.20, 25: 0.16, 26: 0.13, 27: 0.10, 28: 0.06, 29: 0.03
}

def obter_taxa_cdi():
    """Busca taxa anual do CDI (% a.a.) da BrasilAPI ou Banco Central, com fallback para 13.65%."""
    def _fetch():
        try:
            req = urllib.request.Request("https://brasilapi.com.br/api/taxas/v1/cdi", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                d = json.loads(resp.read().decode())
                if d and "valor" in d and float(d["valor"]) > 0:
                    return float(d["valor"])
        except Exception:
            pass
        try:
            req = urllib.request.Request("https://api.bcb.gov.br/dados/serie/bcdata.sgs.4389/dados/ultimos/1?formato=json", headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=4) as resp:
                arr = json.loads(resp.read().decode())
                if arr and len(arr) > 0 and "valor" in arr[0] and float(arr[0]["valor"]) > 0:
                    return float(arr[0]["valor"])
        except Exception:
            pass
        return 13.65
    val = _cached("CDI_ANUAL_TAXA", 3600, _fetch)
    return float(val) if val else 13.65

def obter_cdi_diario(taxa_cdi_anual=None):
    """Calcula a taxa diária do CDI a partir da taxa anual (base B3 de 252 dias úteis).
    Fórmula: (1 + CDI_anual/100)^(1/252) - 1. Exemplo: 13,65% a.a. -> 0,050788% ao dia."""
    if taxa_cdi_anual is None:
        taxa_cdi_anual = obter_taxa_cdi()
    return ((1.0 + (taxa_cdi_anual / 100.0)) ** (1.0 / 252.0)) - 1.0

def contar_dias_uteis(data_ini, data_fim):
    """Conta dias úteis (segunda a sexta, excluindo feriados nacionais) entre data_ini e data_fim."""
    if isinstance(data_ini, str):
        try:
            data_ini = datetime.strptime(data_ini, "%Y-%m-%d").date()
        except Exception:
            return 0
    if isinstance(data_fim, str):
        try:
            data_fim = datetime.strptime(data_fim, "%Y-%m-%d").date()
        except Exception:
            return 0
    if data_fim <= data_ini:
        return 0
    cur = data_ini + timedelta(days=1)
    dias = 0
    while cur <= data_fim:
        if eh_dia_util(cur):
            dias += 1
        cur += timedelta(days=1)
    return dias

def _pascoa(ano):
    """Domingo de Páscoa (algoritmo de Meeus/Jones/Butcher, calendário gregoriano)."""
    a, b, c = ano % 19, ano // 100, ano % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l_) // 451
    mes = (h + l_ - 7 * m + 114) // 31
    dia = ((h + l_ - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)

_FERIADOS_MOVEIS_CACHE = {}

def feriados_moveis(ano):
    """Feriados bancários móveis (calendário ANBIMA/B3): Carnaval (seg e ter),
    Sexta-feira Santa e Corpus Christi."""
    if ano not in _FERIADOS_MOVEIS_CACHE:
        p = _pascoa(ano)
        _FERIADOS_MOVEIS_CACHE[ano] = {p - timedelta(days=48), p - timedelta(days=47),
                                       p - timedelta(days=2), p + timedelta(days=60)}
    return _FERIADOS_MOVEIS_CACHE[ano]

def eh_dia_util(d):
    return (d.weekday() < 5 and (d.month, d.day) not in FERIADOS_NACIONAIS_MES_DIA
            and d not in feriados_moveis(d.year))

def calcular_impostos_renda_fixa(rendimento_bruto, dias_corridos):
    """Calcula IOF e Imposto de Renda (tabela regressiva) sobre o rendimento."""
    if rendimento_bruto <= 0:
        return {"iof": 0.0, "aliquota_iof": 0.0, "ir": 0.0, "aliquota_ir": 0.0, "liquido": 0.0}
    aliq_iof = TABELA_IOF.get(dias_corridos, 0.0) if dias_corridos < 30 else 0.0
    val_iof = rendimento_bruto * aliq_iof
    base_ir = max(0.0, rendimento_bruto - val_iof)
    if dias_corridos <= 180:
        aliq_ir = 0.225
    elif dias_corridos <= 360:
        aliq_ir = 0.200
    elif dias_corridos <= 720:
        aliq_ir = 0.175
    else:
        aliq_ir = 0.150
    val_ir = base_ir * aliq_ir
    val_liquido = max(0.0, rendimento_bruto - val_iof - val_ir)
    return {
        "iof": val_iof,
        "aliquota_iof": aliq_iof * 100.0,
        "ir": val_ir,
        "aliquota_ir": aliq_ir * 100.0,
        "liquido": val_liquido
    }

def calcular_rendimento_caixinha(saldo_inicial, percentual_cdi=150.0, dias_uteis=0, dias_corridos=0, taxa_cdi_anual=None):
    """Calcula o rendimento composto de uma caixinha com capitalização por dias úteis.
    Fórmula: Rendimento = Saldo * ((1 + CDI_diario * (pct_cdi/100))^dias_uteis - 1)"""
    if taxa_cdi_anual is None:
        taxa_cdi_anual = obter_taxa_cdi()
    cdi_d = obter_cdi_diario(taxa_cdi_anual)
    r_diario = cdi_d * (percentual_cdi / 100.0)
    fator = (1.0 + r_diario) ** max(0, dias_uteis)
    saldo_final_bruto = saldo_inicial * fator
    rendimento_bruto = max(0.0, saldo_final_bruto - saldo_inicial)
    impostos = calcular_impostos_renda_fixa(rendimento_bruto, dias_corridos)
    return {
        "saldo_inicial": saldo_inicial,
        "saldo_final_bruto": saldo_final_bruto,
        "rendimento_bruto": rendimento_bruto,
        "iof": impostos["iof"],
        "aliquota_iof": impostos["aliquota_iof"],
        "ir": impostos["ir"],
        "aliquota_ir": impostos["aliquota_ir"],
        "rendimento_liquido": impostos["liquido"],
        "saldo_liquido": saldo_inicial + impostos["liquido"],
        "taxa_anual_bruta": taxa_cdi_anual * (percentual_cdi / 100.0),
        "taxa_diaria_efetiva": r_diario * 100.0
    }

def atualizar_rendimentos_caixinhas_cdi(salvar=True):
    """Atualiza automaticamente o saldo e rendimento de cada caixinha indexada ao CDI."""
    hoje = hoje_br()
    taxa_cdi = obter_taxa_cdi()
    caixinhas = db.get("caixinhas", [])
    total_novo_rendimento = 0.0
    atualizadas = 0

    for cx in caixinhas:
        pct_cdi = float(cx.get("percentual_cdi", 150.0))
        dt_base_str = cx.get("data_ultimo_rendimento") or cx.get("data_criacao") or hoje.strftime("%Y-%m-%d")
        try:
            dt_base = datetime.strptime(dt_base_str, "%Y-%m-%d").date()
        except Exception:
            dt_base = hoje

        d_uteis = contar_dias_uteis(dt_base, hoje)
        if d_uteis > 0:
            saldo_atual = float(cx.get("saldo", 0.0))
            if saldo_atual > 0:
                d_corridos = (hoje - dt_base).days
                res = calcular_rendimento_caixinha(saldo_atual, pct_cdi, d_uteis, d_corridos, taxa_cdi)
                rend_ganho = res["rendimento_bruto"]
                if rend_ganho > 0.005:
                    cx["saldo"] = saldo_atual + rend_ganho
                    cx["rendimento"] = float(cx.get("rendimento", 0.0)) + rend_ganho
                    cx["data_ultimo_rendimento"] = hoje.strftime("%Y-%m-%d")
                    registrar_mov_caixinha(
                        cx["id"], "rendimento", rend_ganho, hoje.strftime("%Y-%m-%d"),
                        f"Rendimento automático ({d_uteis} dias úteis a {pct_cdi:.0f}% do CDI)"
                    )
                    total_novo_rendimento += rend_ganho
                    atualizadas += 1
            else:
                cx["data_ultimo_rendimento"] = hoje.strftime("%Y-%m-%d")

    if salvar and atualizadas > 0:
        salvar_dados(db)
    return atualizadas, total_novo_rendimento

def recebido_devedores_no_mes(chave_mes):
    return sum(r["valor"] for r in recebimentos_devedores_mes(chave_mes))

def obter_caixinha_fluxo():
    caixinhas = db.get("caixinhas", [])
    if not caixinhas:
        return None
    cfg_id = db.get("config", {}).get("caixinha_fluxo_id")
    if cfg_id:
        for c in caixinhas:
            if c.get("id") == cfg_id:
                return c
    for c in caixinhas:
        if "fluxo" in str(c.get("nome", "")).lower():
            return c
    return caixinhas[0]

# ------------------------------------------------------------------------------
# SALDO DA CONTA AUTOMÁTICO (como um extrato de banco)
# O cliente informa o saldo do banco UMA vez (ponto de partida). Daí em diante o saldo
# é recalculado sozinho a cada tela, somando tudo o que aconteceu depois desse ponto:
#   + entradas / - saídas em Movimentações (exceto dinheiro em nota)
#   - dinheiro guardado em caixinha / + dinheiro retirado da caixinha (quando marcado)
#   - contas fixas e faturas do cartão marcadas como pagas
# Nada é "somado no saldo" na hora do lançamento: apagar ou editar um lançamento
# corrige o saldo automaticamente.
# ------------------------------------------------------------------------------
def eh_dinheiro_em_nota(t):
    return t.get("meio") == "Dinheiro em Nota" or t.get("categoria") == "Dinheiro em Nota"

def eventos_conta():
    """Tudo que mexe no saldo da conta: (data 'AAAA-MM-DD', momento do registro ou None, valor com sinal, grupo)."""
    ev = []
    for t in db.get("transacoes_debito", []):
        if eh_dinheiro_em_nota(t):
            continue
        v = float(t.get("valor", 0.0))
        ev.append((str(t.get("data", "")), t.get("criado_em"), v if t.get("tipo") == "Entrada (+)" else -v,
                   "entradas" if t.get("tipo") == "Entrada (+)" else "saidas"))
    for m in db.get("caixinhas_mov", []):
        if not m.get("conta"):
            continue  # rendimento, ajustes e movimentos antigos não passam pela conta
        v = float(m.get("valor", 0.0))
        if m.get("tipo") == "entrada":
            ev.append((str(m.get("data", "")), m.get("criado_em"), -v, "caixinha_guardou"))
        elif m.get("tipo") == "saida":
            ev.append((str(m.get("data", "")), m.get("criado_em"), v, "caixinha_retirou"))
    for c in db.get("contas_fixas", []):
        if c.get("status") == "pago" and c.get("debitou_conta") and c.get("data_pagamento"):
            ev.append((str(c["data_pagamento"]), c.get("pago_ts"), -float(c.get("valor", 0.0)), "contas_pagas"))
    pagas = set(db.get("faturas_pagas", []))
    for chave, info in (db.get("faturas_pagas_info") or {}).items():
        if chave in pagas and info.get("data"):
            ev.append((str(info["data"]), info.get("ts"), -float(info.get("valor", 0.0)), "faturas_pagas"))
    return ev

def saldo_conta_detalhe():
    """Saldo calculado + de onde ele veio. None se o ponto de partida nunca foi informado."""
    s = db.get("saldo_conta") or {}
    if not s.get("data"):
        return None
    base_data, base_ts = str(s["data"]), s.get("ts")
    hoje_s = hoje_br().strftime("%Y-%m-%d")
    grupos = {"entradas": 0.0, "saidas": 0.0, "caixinha_guardou": 0.0, "caixinha_retirou": 0.0,
              "contas_pagas": 0.0, "faturas_pagas": 0.0}
    for data_ev, ts_ev, valor, grupo in eventos_conta():
        if not data_ev or data_ev > hoje_s:
            continue  # lançamento agendado para o futuro ainda não saiu da conta
        if data_ev < base_data:
            continue  # já estava dentro do saldo informado
        if data_ev == base_data:
            # mesmo dia do ponto de partida: só conta o que foi registrado DEPOIS de informar o saldo
            if ts_ev is None or base_ts is None or float(ts_ev) <= float(base_ts):
                continue
        grupos[grupo] += valor
    total = float(s.get("valor", 0.0)) + sum(grupos.values())
    return {"saldo": total, "base": float(s.get("valor", 0.0)), "data_base": base_data, **grupos}

def saldo_conta_informado():
    """Saldo atual da conta corrente (calculado). None se o ponto de partida nunca foi informado."""
    d = saldo_conta_detalhe()
    return None if d is None else d["saldo"]

def definir_saldo_conta(valor):
    """Novo ponto de partida: o saldo que aparece agora no app do banco."""
    db["saldo_conta"] = {"valor": float(valor), "data": hoje_br().strftime("%Y-%m-%d"), "ts": time.time()}

def definir_conta_paga(c, paga):
    """Marca/desmarca conta fixa como paga. Paga = sai do saldo da conta na data de hoje."""
    if paga:
        c["status"] = "pago"
        c["data_pagamento"] = hoje_br().strftime("%Y-%m-%d")
        c["pago_ts"] = time.time()
        c["debitou_conta"] = True
    else:
        c["status"] = "pendente"
        for k in ("data_pagamento", "pago_ts", "debitou_conta"):
            c.pop(k, None)

def definir_fatura_paga(chave, paga):
    """Marca/desmarca a fatura do mês como paga. Paga = o valor da fatura sai do saldo da conta hoje."""
    info = db.setdefault("faturas_pagas_info", {})
    if paga:
        if chave not in db.setdefault("faturas_pagas", []):
            db["faturas_pagas"].append(chave)
        info[chave] = {"data": hoje_br().strftime("%Y-%m-%d"), "valor": float(calcular_fatura_cartao_mes(chave)), "ts": time.time()}
    else:
        db["faturas_pagas"] = [x for x in db.get("faturas_pagas", []) if x != chave]
        info.pop(chave, None)

def painel_saldo_conta(chave_ui):
    """Cartão com o saldo automático da conta + opção de conferir/ajustar com o banco."""
    det = saldo_conta_detalhe()
    with st.container(border=True):
        if det is None:
            md("<div class='sc-wrap'><div class='sc-l'>Saldo da conta</div>"
               "<div class='sc-n' style='color:#8B93A7'>Ainda não informado</div>"
               "<div class='sc-s'>Informe uma única vez o saldo que aparece no app do seu banco. "
               "Depois disso ele se atualiza sozinho com suas movimentações, caixinhas e contas pagas.</div></div>")
        else:
            cor = "#34D399" if det["saldo"] >= 0 else "#FB7185"
            try:
                desde = datetime.strptime(det["data_base"], "%Y-%m-%d").strftime("%d/%m/%Y")
            except Exception:
                desde = det["data_base"]
            linhas = [("Saldo informado em " + desde, det["base"]), ("Entradas", det["entradas"]), ("Saídas (débito/PIX)", det["saidas"]),
                      ("Guardado em caixinhas", det["caixinha_guardou"]), ("Retirado de caixinhas", det["caixinha_retirou"]),
                      ("Contas fixas pagas", det["contas_pagas"]), ("Faturas do cartão pagas", det["faturas_pagas"])]
            itens = "".join(
                f"<div class='sc-row'><span>{n}</span><b style='color:{'#E8EBF4' if i == 0 else ('#34D399' if v > 0 else ('#FB7185' if v < 0 else '#8B93A7'))}'>"
                f"{('' if i == 0 else ('+' if v > 0 else ''))}{fmt_moeda(v)}</b></div>"
                for i, (n, v) in enumerate(linhas) if i == 0 or abs(v) > 0.004)
            md(f"<div class='sc-wrap'><div class='sc-l'><span class='live-dot'></span> Saldo atual da conta · automático</div>"
               f"<div class='sc-n' style='color:{cor}'>{fmt_moeda(det['saldo'])}</div>"
               f"<div class='sc-s'>Calculado desde {desde} com tudo o que entrou e saiu da conta.</div>"
               f"<div class='sc-rows'>{itens}</div></div>")
        rotulo = "Informar saldo do banco" if det is None else "Conferir com o banco / ajustar saldo"
        with st.expander(rotulo, expanded=det is None):
            st.caption("Digite o saldo que aparece AGORA no app do seu banco. Ele vira o novo ponto de partida; "
                       "lançamentos com data anterior a hoje já estão dentro desse valor.")
            a1, a2 = st.columns([1.6, 1], vertical_alignment="bottom")
            with a1:
                v_in = st.number_input("Saldo no banco agora (R$)", value=float(det["saldo"]) if det else 0.0,
                                       step=50.0, format="%.2f", key=f"saldo_base_{chave_ui}")
            with a2:
                if st.button("Salvar saldo", type="primary", width="stretch", key=f"btn_saldo_base_{chave_ui}"):
                    definir_saldo_conta(v_in)
                    salvar_dados(db)
                    st.toast("Saldo da conta ajustado. A partir de agora ele se atualiza sozinho.", icon="✅")
                    st.rerun()

def compromissos_pendentes_mes(chave):
    """Contas fixas e fatura do cartão do mês que ainda não foram pagas."""
    pend = sum(float(c["valor"]) for c in db.get("contas_fixas", []) if c["mes_ano"] == chave and c.get("status") != "pago")
    if chave not in db.get("faturas_pagas", []):
        pend += calcular_fatura_cartao_mes(chave)
    return pend

def saldo_caixinha_no_mes(cx, chave_mes=None):
    """Saldo da caixinha no fim do mês informado. Para meses passados o saldo é
    reconstruído desfazendo as movimentações posteriores (antes usava o saldo de hoje
    para qualquer mês, o que distorcia os meses anteriores)."""
    if not cx:
        return 0.0
    saldo = float(cx.get("saldo", 0.0))
    if not chave_mes:
        return saldo
    try:
        a, m = int(chave_mes[:4]), int(chave_mes[5:7])
    except Exception:
        return saldo
    hoje = hoje_br()
    if (a, m) >= (hoje.year, hoje.month):
        return saldo
    fim_mes = f"{a:04d}-{m:02d}-{calendar.monthrange(a, m)[1]:02d}"
    movs = [mv for mv in db.get("caixinhas_mov", []) if mv.get("caixinha_id") == cx.get("id")]

    def _efeito(mv):
        v = float(mv.get("valor", 0.0))
        return v if mv.get("tipo") in ("entrada", "rendimento") else -v

    # só reconstrói se o histórico explica o saldo atual; senão usa o saldo de hoje
    if abs(sum(_efeito(mv) for mv in movs) - saldo) > 0.05:
        return saldo
    for mv in movs:
        if str(mv.get("data", "")) > fim_mes:
            saldo -= _efeito(mv)
    return max(0.0, saldo)

def registrar_mov_caixinha(caixinha_id, tipo, valor, data_mov, obs="", conta=False):
    """conta=True: o dinheiro passou pela conta corrente (guardar tira do saldo, retirar devolve)."""
    db.setdefault("caixinhas_mov", []).append({
        "id": novo_id(),
        "caixinha_id": caixinha_id,
        "tipo": tipo,
        "valor": float(valor),
        "data": data_mov,
        "obs": obs,
        "conta": bool(conta),
        "criado_em": time.time()
    })

def _add_meses(d, n, dia=None):
    """Soma n meses a uma data, respeitando o último dia de cada mês."""
    m0 = d.month - 1 + n
    ano, mes = d.year + m0 // 12, m0 % 12 + 1
    dia = dia or d.day
    return date(ano, mes, min(int(dia), calendar.monthrange(ano, mes)[1]))

def _parcela_divida(dev):
    parc_tot = max(int(dev.get("parcelas_total", 1)), 1)
    v_tot = float(dev.get("valor_total", 0.0))
    v = float(dev.get("valor_parcela") or 0.0)
    return v if v > 0 else (v_tot / parc_tot)

def vencimentos_divida(dev):
    """Lista com a data de vencimento de cada parcela da dívida."""
    parc_tot = max(int(dev.get("parcelas_total", 1)), 1)
    base_str = dev.get("primeiro_vencimento") or dev.get("data_vencimento") or dev.get("data_emprestimo") or dev.get("data")
    try:
        base = datetime.strptime(str(base_str), "%Y-%m-%d").date()
    except Exception:
        base = hoje_br()
    dia = int(dev.get("dia_vencimento") or base.day)
    return [_add_meses(base, i, dia) for i in range(parc_tot)]

def calcular_atraso_real_divida(dev):
    """O atraso é calculado pela DATA DE VENCIMENTO de cada parcela:
    parcela vencida (data < hoje) e ainda não coberta pelos recebimentos = em atraso."""
    v_tot = float(dev.get("valor_total", 0.0))
    v_parc = _parcela_divida(dev)
    tot_pago = float(dev.get("total_pago_reais", 0.0))
    falta_tot = max(0.0, v_tot - tot_pago)
    hoje_atual = hoje_br()

    venc = vencimentos_divida(dev)
    n_vencidas = sum(1 for d in venc if d < hoje_atual)
    esperado = min(v_tot, n_vencidas * v_parc)
    val_atraso = max(0.0, min(falta_tot, esperado - tot_pago))

    parcelas_cobertas = int((tot_pago + 0.05) // v_parc) if v_parc > 0 else 0
    n_atrasadas = max(0, n_vencidas - parcelas_cobertas) if val_atraso > 0 else 0
    # Próximo vencimento = próxima data do calendário (>= hoje). Se há atraso, mostra a parcela vencida mais antiga em aberto.
    futuras = [d for d in venc if d >= hoje_atual]
    if val_atraso > 0 and n_vencidas > 0:
        proximo_venc = venc[min(parcelas_cobertas, n_vencidas - 1)]
    else:
        proximo_venc = futuras[0] if futuras else None

    is_quitado = falta_tot <= 0.05

    dias_atraso = 0
    if is_quitado:
        status_d = "quitado"
        badge = "<span class='badge-status status-alta'>Quitado</span>"
        msg_detalhe = "Dívida totalmente paga"
    elif val_atraso > 0:
        status_d = "atrasado"
        dias_atraso = max(0, (hoje_atual - proximo_venc).days) if proximo_venc else 0
        badge = f"<span class='badge-status status-atraso'>Em atraso · {fmt_moeda(val_atraso)}</span>"
        msg_detalhe = f"{n_atrasadas} parcela(s) vencida(s) · venceu em {proximo_venc.strftime('%d/%m/%Y')} ({dias_atraso} dia(s))" if proximo_venc else f"{n_atrasadas} parcela(s) vencida(s)"
    else:
        status_d = "em_dia"
        badge = "<span class='badge-status status-alta'>Em dia</span>"
        msg_detalhe = f"Próximo vencimento: {proximo_venc.strftime('%d/%m/%Y')}" if proximo_venc else "Parcelas em dia"

    return {
        "falta_total": falta_tot,
        "valor_atraso": val_atraso,
        "v_parc": v_parc,
        "total_pago": tot_pago,
        "total_contratado": v_tot,
        "status": status_d,
        "badge": badge,
        "msg_detalhe": msg_detalhe,
        "proximo_venc": proximo_venc,
        "dias_atraso": dias_atraso,
        "n_atrasadas": n_atrasadas,
        "parcelas_cobertas": parcelas_cobertas,
    }

def recebimentos_devedores_mes(chave_mes):
    """Cada recebimento (data + valor) registrado no mês, com o nome de quem pagou."""
    lista = []
    for d in db.get("devedores", []):
        for pg in d.get("pagamentos", []):
            if str(pg.get("data", "")).startswith(chave_mes):
                lista.append({"data": str(pg["data"]), "valor": float(pg.get("valor", 0.0)),
                              "nome": d.get("nome", ""), "descricao": d.get("descricao", "")})
    return sorted(lista, key=lambda x: x["data"])

def previsto_devedores_no_mes(chave_mes):
    """Soma das parcelas que vencem no mês (valor da parcela de cada devedor)."""
    total = 0.0
    for d in db.get("devedores", []):
        v = _parcela_divida(d)
        for dt in vencimentos_divida(d):
            if dt.strftime("%Y-%m") == chave_mes:
                total += v
    return total

def sincronizar_dividendos_carteira(mes, ano):
    adicionados = 0
    chave_mes = f"{ano:04d}-{mes:02d}"
    existentes = {(p["ticker"], p["data"]) for p in db.get("proventos", [])}
    for a in db.get("ativos", []):
        t = a.get("ticker", "").upper()
        cl = a.get("classe", "")
        if cl not in ("Ações", "FIIs", "Internacional"):
            continue
        divs, _ = buscar_proventos_mercado(t)
        for d in divs:
            dt = d.get("paymentDate") or d.get("approvedOn")
            if dt and str(dt).startswith(chave_mes):
                dt_s = str(dt)[:10]
                if (t, dt_s) not in existentes:
                    val_unit = float(d.get("rate", 0.0))
                    val_calc = val_unit * float(a.get("qtd", 1))
                    if val_calc > 0:
                        db.setdefault("proventos", []).append({
                            "id": novo_id(),
                            "data": dt_s,
                            "ticker": t,
                            "valor": val_calc,
                            "tipo": d.get("type", "Dividendo"),
                            "status": "previsto"
                        })
                        existentes.add((t, dt_s))
                        adicionados += 1
    if adicionados > 0:
        salvar_dados(db)
    return adicionados

# ==============================================================================
# SIDEBAR
# ==============================================================================
MENU_ITENS = [
    "Visão Geral",
    "Resumo",
    "Contas Fixas",
    "Minha Carteira",
    "Dividendos",
    "Cartão de Crédito",
    "Dívida Parcelada",
    "Movimentações",
    "Devedores",
    "Metas"
]

def _sincronizar_menu(origem):
    """Mantém o menu lateral (computador) e o menu do topo (celular) sempre na mesma página."""
    v = st.session_state.get(origem)
    if v in MENU_ITENS:
        st.session_state["menu_nav"] = v
        st.session_state["menu_nav_m"] = v

# ------------------------------------------------------------------------------
# MODO CLARO / ESCURO (preferência salva junto com os dados do usuário)
# ------------------------------------------------------------------------------
if "tema_claro" not in st.session_state:
    st.session_state["tema_claro"] = db.get("config", {}).get("tema") == "claro"

def _alternar_tema():
    novo = not st.session_state.get("tema_claro", False)
    st.session_state["tema_claro"] = novo
    db.setdefault("config", {})["tema"] = "claro" if novo else "escuro"
    salvar_dados(db)

TEMA_CLARO = bool(st.session_state.get("tema_claro", False))

CSS_CLARO = r"""
:root {
  --bg: #F4F6FB; --paper: #FFFFFF; --paper-2: #F7F8FC; --paper-3: #EEF1F7;
  --ink: #0F172A; --ink-2: #334155; --ink-3: #64748B; --ink-4: #94A3B8;
  --line: rgba(15,23,42,.09); --line-2: rgba(15,23,42,.05); --line-3: rgba(15,23,42,.16);
  --brand: #7C3AED; --brand-2: #7C3AED; --brand-3: #6D28D9; --brand-soft: rgba(124,58,237,.08);
  --pos: #059669; --pos-bg: rgba(16,185,129,.10); --neg: #E11D48; --neg-bg: rgba(244,63,94,.08); --warn: #D97706;
  --sh-xs: 0 1px 2px rgba(15,23,42,.04);
  --sh-sm: 0 1px 2px rgba(15,23,42,.05), 0 6px 16px -10px rgba(15,23,42,.14);
  --sh-md: 0 12px 28px -14px rgba(15,23,42,.22);
  --sh-lg: 0 24px 48px -20px rgba(15,23,42,.28);
}
.stApp {
  background:
    radial-gradient(1200px 600px at 110% -10%, rgba(139,92,246,.10), transparent 60%),
    radial-gradient(900px 520px at -10% 0%, rgba(34,211,238,.08), transparent 60%),
    #F4F6FB !important;
  color: var(--ink) !important;
}
.stApp [data-testid="stMarkdownContainer"], .stApp [data-testid="stMarkdownContainer"] p,
.stApp [data-testid="stMarkdownContainer"] li, .stApp [data-testid="stCaptionContainer"],
[data-testid="stPopoverBody"] [data-testid="stMarkdownContainer"] p, [data-testid="stPopoverBody"] label p,
.stApp label p, [data-testid="stWidgetLabel"] p, [data-testid="stCheckbox"] p, .stToggle p, .stRadio p { color: var(--ink-2) !important; }
.st-key-topbar { background: rgba(255,255,255,.82) !important; }
.market-ribbon { background: rgba(255,255,255,.85) !important; }
[data-testid="stVerticalBlockBorderWrapper"] { background: #FFFFFF !important; }
.prog-wrap, .seg-bar { background: #E2E8F0 !important; }
.cal-cell-empty { background: transparent !important; }
.st-key-menu_nav label[data-selected="true"] p,
.st-key-menu_nav div[role="radiogroup"] label:has(input:checked) p { color: #5B21B6 !important; }
.st-key-menu_nav div[role="radiogroup"] label:has(input:checked) { background: rgba(124,58,237,.10) !important; }
[data-testid="stBaseButton-secondary"]:hover, [data-testid="stBaseButton-secondaryFormSubmit"]:hover,
[data-testid="stPopover"] button:hover { color: #5B21B6 !important; }
[data-testid="stExpander"] summary, [data-testid="stExpander"] summary * { color: var(--ink) !important; }
[data-testid="stAlert"] p { color: var(--ink-2) !important; }
ul[role="listbox"], div[data-baseweb="menu"] { background: #FFFFFF !important; }
ul[role="listbox"] li, div[data-baseweb="menu"] li { color: #0F172A !important; }
ul[role="listbox"] li:hover, ul[role="listbox"] li[aria-selected="true"] { background: rgba(124,58,237,.08) !important; }
[data-testid="stToast"] * { color: var(--ink) !important; }
.tb-badge { color: #FFFFFF !important; }
.stApp div[role="tablist"], .stApp [data-testid="stTabs"] [role="tablist"] { background: #EEF1F7 !important; border-color: rgba(15,23,42,.08) !important; }
[data-testid="stPopoverButton"], .st-key-topbar [data-testid="stPopoverButton"] { background: #FFFFFF !important; color: #0F172A !important; border: 1px solid rgba(15,23,42,.12) !important; }
[data-testid="stPopoverButton"] * { color: #0F172A !important; }

/* cores fixas no HTML: versões escuras para fundo claro */
[style*="#E8EBF4"], [style*="rgb(232, 235, 244)"] { color: #0F172A !important; }
[style*="#B4BBCC"], [style*="rgb(180, 187, 204)"], [style*="#A3ABBD"], [style*="rgb(163, 171, 189)"] { color: #334155 !important; }
[style*="#8B93A7"], [style*="rgb(139, 147, 167)"], [style*="#7A8299"], [style*="rgb(122, 130, 153)"] { color: #64748B !important; }
[style*="#34D399"], [style*="rgb(52, 211, 153)"] { color: #059669 !important; }
[style*="#FB7185"], [style*="rgb(251, 113, 133)"], [style*="#FDA4AF"], [style*="rgb(253, 164, 175)"] { color: #E11D48 !important; }
[style*="#FBBF24"], [style*="rgb(251, 191, 36)"], [style*="#FCD34D"], [style*="rgb(252, 211, 77)"] { color: #B45309 !important; }
[style*="#60A5FA"], [style*="rgb(96, 165, 250)"], [style*="#93C5FD"], [style*="rgb(147, 197, 253)"], [style*="#7DD3FC"], [style*="rgb(125, 211, 252)"] { color: #2563EB !important; }
[style*="#A78BFA"], [style*="rgb(167, 139, 250)"], [style*="#C4B5FD"], [style*="rgb(196, 181, 253)"] { color: #6D28D9 !important; }
/* dentro dos cartões escuros de destaque mantém as cores claras */
.exec-hero-card [style*="#34D399"], .exec-hero-card [style*="rgb(52, 211, 153)"], .hero-box [style*="#34D399"], .hero-box [style*="rgb(52, 211, 153)"] { color: #34D399 !important; }
.exec-hero-card [style*="#FB7185"], .exec-hero-card [style*="rgb(251, 113, 133)"], .hero-box [style*="#FB7185"], .hero-box [style*="rgb(251, 113, 133)"] { color: #FB7185 !important; }
.exec-hero-card [style*="#E8EBF4"], .exec-hero-card [style*="rgb(232, 235, 244)"], .hero-box [style*="#E8EBF4"], .hero-box [style*="rgb(232, 235, 244)"] { color: #E8EBF4 !important; }
.exec-hero-card [style*="#8B93A7"], .exec-hero-card [style*="rgb(139, 147, 167)"], .exec-hero-card [style*="#7A8299"], .exec-hero-card [style*="rgb(122, 130, 153)"] { color: #94A3B8 !important; }

/* chips, selos e etiquetas */
.chip-acoes { color: #1D4ED8 !important; } .chip-fiis { color: #6D28D9 !important; } .chip-rendafixa { color: #047857 !important; }
.chip-caixinhas { color: #BE185D !important; } .chip-internacional { color: #B45309 !important; } .chip-cripto { color: #C2410C !important; }
.chip-dolar { color: #0E7490 !important; } .chip-cartao { color: #3730A3 !important; } .chip-pix { color: #92400E !important; }
.chip-entrada { color: #166534 !important; } .chip-saida { color: #991B1B !important; }
.status-alta, .tag-pago, .mb-tag-up, .tk-up { color: #047857 !important; }
.status-baixa, .status-atraso, .tag-atraso, .mb-tag-down, .tk-down { color: #BE123C !important; }
.status-alerta, .tag-hoje { color: #B45309 !important; }
.status-neutro, .mb-tag-flat, .tk-flat { color: #475569 !important; }
.tag-avencer { color: #0369A1 !important; }
"""
if TEMA_CLARO:
    carregar_css(CSS_CLARO)

_SLUGS = {m: "".join(ch for ch in unicodedata.normalize("NFKD", m.lower()) if not unicodedata.combining(ch)).replace(" & ", "-").replace(" ", "-") for m in MENU_ITENS}
try:
    _p_atual = st.query_params.get("p")
except Exception:
    _p_atual = None
_idx_menu = next((i for i, m in enumerate(MENU_ITENS) if _SLUGS[m] == _p_atual), 0)

ICONES_MENU = {
    "Visão Geral": ":material/space_dashboard: Visão Geral",
    "Resumo": ":material/insights: Resumo",
    "Contas Fixas": ":material/event_repeat: Contas",
    "Minha Carteira": ":material/account_balance_wallet: Carteira",
    "Dividendos": ":material/payments: Dividendos",
    "Cartão de Crédito": ":material/credit_card: Cartão",
    "Dívida Parcelada": ":material/receipt_long: Dívidas",
    "Movimentações": ":material/swap_horiz: Movimentações",
    "Devedores": ":material/handshake: Devedores",
    "Metas": ":material/flag: Metas",
}

# ------------------------------------------------------------------------------
# BARRA SUPERIOR: marca + conta (configurações) + navegação
# ------------------------------------------------------------------------------
with st.container(key="topbar"):
    c_marca, c_tema, c_conta = st.columns([5, 0.55, 1.25], vertical_alignment="center")
    with c_tema:
        st.button("🌙" if TEMA_CLARO else "☀️", key="btn_tema",
                  on_click=_alternar_tema, width="stretch",
                  help="Mudar para o modo escuro" if TEMA_CLARO else "Mudar para o modo claro")
    with c_marca:
        _status_base = "Base local" if MODO_LOCAL else "Nuvem sincronizada"
        md(f"""
        <div class="tb-brand">
          <div class="tb-logo"><span>{html.escape(APP_NOME[:1].upper())}</span></div>
          <div class="tb-txt">
            <div class="tb-name">{html.escape(APP_NOME)}<span class="tb-badge">PRO</span></div>
            <div class="tb-sub"><span class="live-dot"></span>{_status_base} · Gestão patrimonial</div>
          </div>
        </div>
        """)
    with c_conta:
        _primeiro_nome = (NOME_USUARIO_LOGADO.split() or ["Conta"])[0]
        with st.popover(f":material/account_circle: {_primeiro_nome}", width="stretch"):
            md(f"""
            <div class="acc-card">
              <div class="acc-avatar">{html.escape(iniciais)}</div>
              <div>
                <div class="acc-name">{html.escape(NOME_USUARIO_LOGADO)}</div>
                <div class="acc-mail">{html.escape(EMAIL_USUARIO_LOGADO or '')}</div>
              </div>
            </div>
            """)
            md("<div class='acc-label'>Mercado</div>")
            auto_tempo_real = st.toggle("Cotações em tempo real", value=True, key="tg_tempo_real",
                                        help="Atualiza dólar, Bitcoin, ações e FIIs automaticamente.")
            if st.button(":material/refresh: Atualizar cotações agora", type="primary", width="stretch"):
                CACHE.clear()
                n_mudou = atualizar_precos(db)
                st.toast(f"{n_mudou} cotações atualizadas!" if n_mudou else "Cotações já estavam em dia.", icon="📈")
                st.rerun()

            md("<div class='acc-label'>Token brapi.dev (opcional)</div>")
            tk_in = st.text_input("Token brapi", value=db.get("config", {}).get("brapi_token", ""), type="password",
                                  label_visibility="collapsed", placeholder="Cole aqui seu token")
            if tk_in.strip() != db.get("config", {}).get("brapi_token", ""):
                db.setdefault("config", {})["brapi_token"] = tk_in.strip()
                salvar_dados(db)
                st.rerun()

            if not MODO_LOCAL:
                md("<div class='acc-label'>Alterar minha senha</div>")
                with st.form("form_alt_senha", clear_on_submit=True, border=False):
                    nova_senha = st.text_input("Nova senha (mínimo 6 caracteres)", type="password", placeholder="Digite a nova senha")
                    conf_senha = st.text_input("Confirme a nova senha", type="password", placeholder="Repita a nova senha")
                    if st.form_submit_button("Atualizar senha", width="stretch"):
                        if len(nova_senha) < 6:
                            st.error("A senha precisa ter pelo menos 6 caracteres.")
                        elif nova_senha != conf_senha:
                            st.error("As senhas não coincidem.")
                        else:
                            try:
                                sess = st.session_state.get("auth_session")
                                if sess:
                                    supabase.auth.set_session(sess.access_token, sess.refresh_token)
                                supabase.auth.update_user({"password": nova_senha})
                                st.success("Senha alterada com sucesso! Use ela nos próximos logins.")
                            except Exception:
                                st.error("Erro ao alterar senha. Tente novamente ou saia e entre de novo na conta.")

            md("<div class='acc-sep'></div>")
            if st.button(":material/logout: Sair da conta", width="stretch"):
                try:
                    supabase.auth.sign_out()
                except Exception:
                    pass
                st.session_state["auth_user"] = None
                st.session_state["auth_session"] = None
                st.session_state["db_invest"] = None
                st.session_state["_saiu"] = True
                st.session_state["_apagar_cookie"] = True
                st.rerun()

    menu = st.radio(
        "Navegação",
        MENU_ITENS,
        index=_idx_menu,
        key="menu_nav",
        horizontal=True,
        on_change=_sincronizar_menu,
        args=("menu_nav",),
        format_func=lambda x: ICONES_MENU.get(x, x),
        label_visibility="collapsed"
    )
    try:
        if st.query_params.get("p") != _SLUGS[menu]:
            st.query_params["p"] = _SLUGS[menu]
    except Exception:
        pass
    # No celular o menu desliza para o lado: centraliza a aba ativa para ela ficar sempre visível.
    # Script fixo (sem nenhum dado do usuário); o comentário muda a cada página para o script rodar de novo.
    script_invisivel(
        f"<script>/* {_SLUGS[menu]} */(function(){{var t=0;function go(){{var d;try{{d=window.parent.document;}}catch(e){{return;}}"
        "var g=d.querySelector('.st-key-menu_nav [role=\"radiogroup\"]');var a=g&&g.querySelector('label:has(input:checked)');"
        "if(!a){if(++t<30)setTimeout(go,100);return;}"
        "if(g.scrollWidth>g.clientWidth){var ga=g.getBoundingClientRect(),aa=a.getBoundingClientRect();"
        "g.scrollLeft+=(aa.left-ga.left)-(g.clientWidth-aa.width)/2;}}"
        "setTimeout(go,80);})();</script>",
        "menu_ativo",
    )

with st.container(key="nav_mobile"):
    st.selectbox(
        "Menu", MENU_ITENS, index=MENU_ITENS.index(menu), key="menu_nav_m",
        on_change=_sincronizar_menu, args=("menu_nav_m",), label_visibility="collapsed"
    )

# Atualiza cotações em segundo plano no máximo a cada 5 minutos (evita lentidão e travamentos)
agora_ts = time.time()
if auto_tempo_real and (agora_ts - st.session_state.get("_ult_att_tempo_real", 0) > 300):
    st.session_state["_ult_att_tempo_real"] = agora_ts
    try:
        atualizar_precos(db)
    except Exception:
        pass

# ==============================================================================
# ENGENHARIA DE INVESTIMENTOS
# ==============================================================================
df_ativos = pd.DataFrame(db["ativos"])
if df_ativos.empty:
    df_ativos = pd.DataFrame(columns=["id", "ticker", "nome", "classe", "qtd", "pm", "preco_atual"])

if not df_ativos.empty:
    df_ativos["qtd"] = df_ativos["qtd"].astype(float)
    df_ativos["valor_investido"] = df_ativos["qtd"] * df_ativos["pm"]
    df_ativos["valor_atual"] = df_ativos["qtd"] * df_ativos["preco_atual"]
    df_ativos["lucro_reais"] = df_ativos["valor_atual"] - df_ativos["valor_investido"]
    df_ativos["rentabilidade_pct"] = (df_ativos["lucro_reais"] / df_ativos["valor_investido"].replace(0, float("nan"))) * 100
else:
    df_ativos["valor_investido"] = []
    df_ativos["valor_atual"] = []
    df_ativos["lucro_reais"] = []
    df_ativos["rentabilidade_pct"] = []

caixinhas_lista = db.get("caixinhas", [])
total_em_caixinhas = sum(float(c.get("saldo", 0.0)) for c in caixinhas_lista)
patrimonio_investido_bolsa = float(df_ativos["valor_atual"].sum()) if not df_ativos.empty else 0.0
saldo_conta_atual = saldo_conta_informado() or 0.0
patrimonio_total = patrimonio_investido_bolsa + total_em_caixinhas + saldo_conta_atual

# ==============================================================================
# BARRA DE COTAÇÕES AO VIVO
# ==============================================================================
def _card_cotacao(nome, q, tipo="moeda", casas=2):
    if not q:
        return ""
    if tipo == "dolar":
        v = fmt_moeda(q["preco"], 4)  # cotação do dólar é um preço em reais (R$ por US$ 1)
    elif tipo == "moeda":
        v = fmt_moeda(q["preco"], casas)
    else:
        v = fmt_num(q["preco"], 0) + " pts"
    pct = q.get("pct")
    if pct is None:
        p_html = "<span class='mb-tag mb-tag-flat'>—</span>"
    else:
        pct = float(pct)
        cls = "mb-tag-up" if pct > 0 else ("mb-tag-down" if pct < 0 else "mb-tag-flat")
        seta = "▲" if pct > 0 else ("▼" if pct < 0 else "■")
        p_html = f"<span class='mb-tag {cls}'>{seta} {fmt_pct(pct)}</span>"
    return f"<div class='mb-pill'><span class='mb-sym'>{nome}</span><span class='mb-val'>{v}</span>{p_html}</div>"

def render_barra_cotacoes():
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_usd = ex.submit(cotacao_dolar)
        f_btc = ex.submit(cotacao_cripto, "BTC")
        f_ibov = ex.submit(cotacao_ibov)
        usd, btc, ibov = f_usd.result(), f_btc.result(), f_ibov.result()

    hora = agora_br().strftime("%H:%M:%S")
    status = "AO VIVO · 30s" if auto_tempo_real else "MANUAL"

    cards_html = _card_cotacao("Dólar", usd, tipo="dolar", casas=4) + _card_cotacao("Bitcoin", btc, casas=0)
    if ibov:
        cards_html += _card_cotacao("Ibovespa", ibov, tipo="pts")

    md(f"""
    <div class="market-ribbon">
      <div class="mr-left">
        <span class="live-dot"></span>
        <span class="mr-status">MERCADO {status}</span>
      </div>
      <div class="mr-scroll">
        {cards_html}
      </div>
      <div class="mr-right">
        <span>Atualizado às {hora}</span>
      </div>
    </div>
    """)

def _barra_ao_vivo():
    render_barra_cotacoes()

if auto_tempo_real and hasattr(st, "fragment"):
    st.fragment(run_every=60)(_barra_ao_vivo)()
else:
    _barra_ao_vivo()

def txt_qtd(row):
    cl = row["classe"]
    q = float(row["qtd"])
    if cl == "Dólar":
        return f"US$ {fmt_num(q, 2)}"
    if cl == "Cripto":
        return f"{fmt_num_limpo(q)} {html.escape(str(row['ticker']))}"
    return f"{int(q)} cotas"

def listar_ativos(df_view):
    for idx, row in df_view.iterrows():
        cl = row["classe"]
        frac = cl in CLASSES_ALT
        casas_preco = 4 if cl == "Dólar" else 2
        lucro_r = row["lucro_reais"]
        ret_pct = row["rentabilidade_pct"]

        badge_mercado = f"<span class='badge-status {'status-alta' if lucro_r >= 0 else 'status-baixa'}'>{'Valorizou' if lucro_r >= 0 else 'Caiu'} · {fmt_moeda(lucro_r)} ({fmt_pct(ret_pct)})</span>"

        if cl == "Dólar":
            rot_pm, rot_cot = "Dólar que paguei", "Dólar agora"
        elif cl == "Cripto":
            rot_pm, rot_cot = "Preço que paguei", "Preço agora"
        else:
            rot_pm, rot_cot = "Preço pago", "Cotação"

        cor_cl = CORES_CLASSE.get(cl, "#60A5FA")

        extra = ""
        _corr = row.get("corretora")
        if isinstance(_corr, str) and _corr.strip():
            extra = f" · {html.escape(_corr.strip())}"
        _dt_c = row.get("data_compra")
        if isinstance(_dt_c, str) and _dt_c.strip():
            try:
                extra += " · " + datetime.strptime(_dt_c, "%Y-%m-%d").strftime("%d/%m/%Y")
            except Exception:
                pass

        with st.container(border=True):
            c_info, c_compra, c_atual, c_ret, c_act = st.columns([1.5, 1.2, 1.2, 1.3, 1.2], vertical_alignment="center")
            with c_info:
                md(f"""<div class="asset"><div class="avatar" style="background:{cor_cl}1A;color:{cor_cl}">{html.escape(str(row['ticker'])[:3])}</div>
                <div><div class="asset-tk">{html.escape(str(row['ticker']))} {chip_classe(cl)}</div>
                <div class="asset-sub">{html.escape(str(row['nome']))}{extra}</div></div></div>""")

            with c_compra:
                md(f"""<div><div class="cell-l">Você tem</div><div class="cell-v">{txt_qtd(row)}</div>
                <div class="cell-l" style="margin-top:4px">{rot_pm}: <b style="color:#E8EBF4">{fmt_moeda(row['pm'], casas_preco)}</b></div>
                <div class="cell-l">Investido: <b style="color:#E8EBF4">{fmt_moeda(row['valor_investido'])}</b></div></div>""")

            with c_atual:
                ao_vivo = " <span class='live-dot'></span>" if (auto_tempo_real and cl != "Renda Fixa") else ""
                md(f"""<div><div class="cell-l">{rot_cot}{ao_vivo}</div><div class="cell-v">{fmt_moeda(row['preco_atual'], casas_preco)}</div>
                <div class="cell-l" style="margin-top:4px">Saldo atual</div><div class="cell-big">{fmt_moeda(row['valor_atual'])}</div></div>""")

            with c_ret:
                md(f"<div>{badge_mercado}</div>")

            with c_act:
                col_vend, col_edit = st.columns(2)
                with col_vend:
                    with st.popover(":material/sell:", width="stretch", help="Vender"):
                        st.markdown(f"**Vender {row['ticker']}**")
                        if frac:
                            casas = 2 if cl == "Dólar" else 8
                            qtd_venda = st.number_input(
                                "Quantidade vendida", min_value=float(10 ** -casas), max_value=float(row["qtd"]),
                                value=float(row["qtd"]), step=float(10.0 if cl == "Dólar" else 0.001),
                                format=f"%.{casas}f", key=f"v_qtd_{row['id']}")
                        else:
                            qtd_venda = st.number_input("Cotas vendidas", min_value=1, max_value=int(row["qtd"]), value=int(row["qtd"]), step=1, key=f"v_qtd_{row['id']}")
                        p_venda = st.number_input("Valor da venda por unidade (R$)", min_value=0.0001, value=float(row["preco_atual"]), format="%.4f" if cl == "Dólar" else "%.2f", key=f"v_p_{row['id']}")
                        dt_venda = st.date_input("Data da venda", value=hoje_br(), format="DD/MM/YYYY", key=f"v_dt_{row['id']}")

                        if st.button("Confirmar Venda", key=f"btn_v_{row['id']}", type="primary", width="stretch"):
                            db.setdefault("vendas", []).append({
                                "id": novo_id(), "ticker": row["ticker"], "classe": row["classe"], "qtd": float(qtd_venda) if frac else int(qtd_venda),
                                "pm_compra": float(row["pm"]), "preco_venda": float(p_venda), "total_recebido": float(qtd_venda * p_venda),
                                "lucro_reais": float((p_venda - row["pm"]) * qtd_venda),
                                "rentabilidade_pct": float(((p_venda - row["pm"]) / row["pm"]) * 100) if row["pm"] > 0 else 0.0,
                                "data": dt_venda.strftime("%Y-%m-%d")
                            })
                            for at in db["ativos"]:
                                if at["id"] == row["id"]:
                                    nova_q = round(float(at["qtd"]) - float(qtd_venda), 8)
                                    at["qtd"] = nova_q if frac else int(round(nova_q))
                            db["ativos"] = [a for a in db["ativos"] if float(a["qtd"]) > 1e-8]
                            salvar_dados(db)
                            st.toast("Venda registrada!", icon="💰")
                            st.rerun()

                with col_edit:
                    with st.popover(":material/settings:", width="stretch", help="Editar / Excluir"):
                        n_atual = st.number_input("Cotação Atual (R$)", value=float(row["preco_atual"]), format="%.4f" if cl == "Dólar" else "%.2f", key=f"cot_{row['id']}")
                        n_pm = st.number_input("Preço Médio / Pago (R$)", value=float(row["pm"]), format="%.4f" if cl == "Dólar" else "%.2f", key=f"pm_{row['id']}")
                        if frac:
                            n_qtd = st.number_input("Quantidade", min_value=0.00000001, value=float(row["qtd"]), format="%.8f" if cl == "Cripto" else "%.2f", key=f"qtd_{row['id']}")
                        else:
                            n_qtd = st.number_input("Cotas", min_value=1, value=int(row["qtd"]), step=1, key=f"qtd_{row['id']}")
                        if st.button("Salvar", key=f"up_{row['id']}", type="primary", width="stretch"):
                            for at in db["ativos"]:
                                if at["id"] == row["id"]:
                                    at["preco_atual"] = float(n_atual)
                                    at["pm"] = float(n_pm)
                                    at["qtd"] = float(n_qtd) if frac else int(n_qtd)
                            salvar_dados(db)
                            st.toast("Atualizado!")
                            st.rerun()
                        if st.button("Excluir", key=f"del_{row['id']}", width="stretch"):
                            db["ativos"] = [a for a in db["ativos"] if a["id"] != row["id"]]
                            salvar_dados(db)
                            st.rerun()

# ==============================================================================
# VISUALIZAÇÕES (gráficos e componentes visuais reutilizáveis)
# ==============================================================================
ALTURA_CARD = 340  # altura padrão dos gráficos que ficam lado a lado
COR_ENTRADA = "#10B981"
COR_SAIDA = "#F43F5E"
COR_BRAND = "#8B5CF6"
COR_CIANO = "#22D3EE"
COR_AZUL = "#3B82F6"
COR_NEUTRA = "#2A3350"
COR_SUPERFICIE = "#0F1424"
COR_TEXTO = "#E8EBF4"
COR_TEXTO_2 = "#A3ABBD"
COR_TEXTO_3 = "#7A8299"
CORES_ORIGEM = {"Cartão": "#8B5CF6", "Contas fixas": "#F43F5E", "Débito / PIX": "#F59E0B"}
SEQ_CORES = ["#8B5CF6", "#22D3EE", "#10B981", "#F59E0B", "#F43F5E", "#3B82F6", "#EC4899", "#A3E635", "#94A3B8"]
if TEMA_CLARO:
    COR_SUPERFICIE, COR_TEXTO, COR_TEXTO_2, COR_TEXTO_3, COR_NEUTRA = "#FFFFFF", "#0F172A", "#475569", "#64748B", "#CBD5E1"
    GRADE_GRAFICO = "rgba(15,23,42,.08)"

def _rgba(hex_cor, alpha):
    h = hex_cor.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"

def estilizar(fig, altura=320, legenda=True, **extra):
    """Aplica o visual padrão (tema escuro) a qualquer gráfico Plotly."""
    layout = dict(LAYOUT_GRAFICO)
    layout.update(height=altura, showlegend=legenda)
    if legenda:
        layout["legend"] = dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0,
                                font=dict(size=11, color=COR_TEXTO_2), title=None, bgcolor="rgba(0,0,0,0)",
                                itemsizing="constant")
        layout["margin"] = dict(l=8, r=8, t=40, b=8)
    layout.update(extra)
    fig.update_layout(**layout)
    if TEMA_CLARO:
        fig.update_layout(font_color=COR_TEXTO_3,
                          hoverlabel=dict(bgcolor="#FFFFFF", bordercolor="rgba(124,58,237,.45)",
                                          font=dict(family=FONTE_GRAFICO, size=12, color="#0F172A")))
    fig.update_xaxes(showgrid=False, showline=True, linecolor="rgba(148,163,184,.16)", ticks="",
                     tickfont=dict(size=11, color=COR_TEXTO_3), title=None, zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor=GRADE_GRAFICO, griddash="dot", zeroline=False, showline=False,
                     tickfont=dict(size=11, color=COR_TEXTO_3), title=None)
    return fig

def mostrar(fig):
    st.plotly_chart(fig, width="stretch", config=CONFIG_PLOTLY)

def titulo_grafico(titulo, sub=""):
    s_ = f"<div class='chart-s'>{sub}</div>" if sub else ""
    md(f"<div class='chart-h'><div class='chart-t'>{titulo}</div>{s_}</div>")

def rotulo_mes(a, m):
    return f"{MESES_PT[m - 1][:3]}/{str(a)[2:]}"

def meses_ate(ano, mes, n):
    """Lista de (ano, mês) dos n meses que terminam no mês informado."""
    out = []
    for i in range(n - 1, -1, -1):
        m0 = (ano * 12 + mes - 1) - i
        out.append((m0 // 12, m0 % 12 + 1))
    return out

def resumo_mes(chave):
    """Totais do mês usados nos gráficos (mesmas regras da Visão Geral)."""
    trans = db.get("transacoes_debito", [])
    ent = sum(float(t["valor"]) for t in trans if t["tipo"] == "Entrada (+)" and t["data"].startswith(chave))
    prov = sum(float(p["valor"]) for p in db.get("proventos", []) if p.get("status") == "recebido" and p["data"].startswith(chave))
    deb = sum(float(t["valor"]) for t in trans if t["tipo"] == "Saída (-)" and t["data"].startswith(chave))
    fat = calcular_fatura_cartao_mes(chave)
    cfx = sum(float(c["valor"]) for c in db.get("contas_fixas", []) if c["mes_ano"] == chave)
    return {"entradas": ent + prov, "fatura": fat, "contas": cfx, "debito": deb, "despesas": fat + cfx + deb}

def despesas_por_categoria(chave):
    """Despesas do mês por categoria e origem (cartão, contas fixas, débito/PIX)."""
    linhas = []
    for c in db.get("cartao_compras", []):
        p_tot = max(int(c.get("parcelas_total", 1)), 1)
        v_parc = float(c.get("valor_parcela", float(c.get("valor_total", 0.0)) / p_tot))
        a_ini, m_ini = inicio_fatura_compra(c)
        eh_reemb = eh_reembolso_item(c)
        for p_idx in range(1, p_tot + 1):
            m_calc = m_ini + (p_idx - 1)
            a_calc = a_ini + (m_calc - 1) // 12
            m_real = ((m_calc - 1) % 12) + 1
            if f"{a_calc:04d}-{m_real:02d}" == chave:
                v_final = -v_parc if eh_reemb else v_parc
                linhas.append(("Cartão", c.get("categoria", "Outros"), v_final))
    for c in db.get("contas_fixas", []):
        if c["mes_ano"] == chave:
            linhas.append(("Contas fixas", c.get("categoria", "Outros"), float(c["valor"])))
    for t in db.get("transacoes_debito", []):
        if t["tipo"] == "Saída (-)" and t["data"].startswith(chave):
            linhas.append(("Débito / PIX", t.get("categoria", "Outros"), float(t["valor"])))
    return pd.DataFrame(linhas, columns=["origem", "categoria", "valor"])

def _brilho(fig, x, y, cor, largura=2.6, forma="linear", **kw):
    """Linha com halo luminoso (efeito neon): duas camadas largas e translúcidas
    por baixo da linha principal. As camadas não aparecem na legenda nem no hover."""
    for w, a in ((largura * 5.5, .06), (largura * 2.6, .14)):
        fig.add_scatter(x=x, y=y, mode="lines", line=dict(color=_rgba(cor, a), width=w, shape=forma),
                        hoverinfo="skip", showlegend=False, **kw)

def _degrade(cor, topo=.38, base=0.0):
    """Preenchimento em degradê vertical (forte em cima, some embaixo)."""
    return dict(type="vertical", colorscale=[[0, _rgba(cor, base)], [1, _rgba(cor, topo)]])

def _etiqueta(fig, x, y, texto, cor, **kw):
    """Selo com valor preso a um ponto do gráfico (ex.: último saldo)."""
    fig.add_annotation(x=x, y=y, text=f"<b>{texto}</b>", showarrow=False, yshift=18,
                       font=dict(size=11, color="#0B0F1C", family=FONTE_GRAFICO),
                       bgcolor=cor, bordercolor=cor, borderpad=4, opacity=.96, **kw)

def fig_fluxo_mes(entradas, caixinha, fatura, contas, debito, nome_caixinha="Caixinha"):
    """Duas barras empilhadas e proporcionais: o que você tem disponível x para onde vai o dinheiro.
    Atrás de cada barra há um 'trilho' do tamanho do maior total, para comparar de relance."""
    comp = [
        ("Disponível", "Entradas do mês", entradas, COR_ENTRADA),
        ("Disponível", "Caixinha de fluxo", caixinha, COR_CIANO),
        ("Despesas", "Cartão", fatura, COR_BRAND),
        ("Despesas", "Contas fixas", contas, COR_SAIDA),
        ("Despesas", "Débito / PIX", debito, "#F59E0B"),
    ]
    maior = max(entradas + caixinha, fatura + contas + debito, 1.0)
    fig = go.Figure()
    fig.add_bar(y=["Disponível", "Despesas"], x=[maior, maior], orientation="h", base=0, width=0.62,
                marker=dict(color=_rgba("#94A3B8", .07), cornerradius=10, line=dict(width=0)),
                hoverinfo="skip", showlegend=False)
    acum = {"Disponível": 0.0, "Despesas": 0.0}
    for linha, nome, valor, cor in comp:
        if valor <= 0:
            continue
        mostra_texto = valor / maior >= 0.16
        fig.add_bar(
            y=[linha], x=[valor], base=[acum[linha]], width=0.62, name=f"{nome} · {fmt_moeda(valor)}", orientation="h",
            marker=dict(color=cor, line=dict(color=COR_SUPERFICIE, width=2), cornerradius=9),
            text=[fmt_moeda(valor, 0)] if mostra_texto else [""], textposition="inside", insidetextanchor="middle", textangle=0,
            textfont=dict(size=12, color="#0B0F1C" if cor in (COR_CIANO, "#F59E0B", COR_ENTRADA) else "#FFFFFF", family=FONTE_GRAFICO),
            customdata=[valor / maior * 100],
            hovertemplate=f"<b>{nome}</b><br>R$ %{{x:,.2f}}<extra></extra>")
        acum[linha] += valor
    estilizar(fig, ALTURA_CARD, barmode="overlay", uniformtext=dict(minsize=10, mode="hide"))
    fig.update_layout(legend=dict(orientation="h", x=0, xanchor="left", y=-0.04, yanchor="top",
                                  font=dict(size=11, color=COR_TEXTO_2), title=None, traceorder="normal"),
                      margin=dict(l=8, r=8, t=8, b=8))
    # sem números no eixo: os valores já estão nas barras e na legenda (evita sobrepor no celular)
    fig.update_xaxes(showgrid=False, showticklabels=False, showline=False, range=[0, maior * 1.01])
    fig.update_yaxes(showgrid=False, autorange="reversed", tickfont=dict(size=13, color=COR_TEXTO))
    return fig

def fig_evolucao(lista_meses):
    """Entradas x despesas de cada mês (barras lado a lado, como no extrato do banco)
    e a linha luminosa do saldo (entradas - despesas). Linhas retas ligam os valores
    reais do mês: curvas suavizadas inventariam valores entre os meses."""
    rot, ent, desp, saldo = [], [], [], []
    for a, m in lista_meses:
        r = resumo_mes(f"{a:04d}-{m:02d}")
        # mês em cima e ano embaixo: cabe na tela do celular sem inclinar o texto
        rot.append(f"{MESES_PT[m - 1][:3]}<br>{a}"); ent.append(r["entradas"]); desp.append(r["despesas"]); saldo.append(r["entradas"] - r["despesas"])
    fig = go.Figure()
    fig.add_bar(x=rot, y=ent, name="Entradas", offsetgroup="e",
                marker=dict(color=_rgba(COR_ENTRADA, .9), cornerradius=7, line=dict(color=COR_ENTRADA, width=1)),
                hovertemplate="Entradas: <b>R$ %{y:,.2f}</b><extra></extra>")
    fig.add_bar(x=rot, y=desp, name="Despesas", offsetgroup="d",
                marker=dict(color=_rgba(COR_SAIDA, .9), cornerradius=7, line=dict(color=COR_SAIDA, width=1)),
                hovertemplate="Despesas: <b>R$ %{y:,.2f}</b><extra></extra>")
    _brilho(fig, rot, saldo, COR_CIANO)
    fig.add_scatter(x=rot, y=saldo, name="Saldo do mês", mode="lines+markers", line=dict(color=COR_CIANO, width=2.6),
                    marker=dict(size=10, color=[COR_ENTRADA if v >= 0 else COR_SAIDA for v in saldo],
                                line=dict(color=COR_SUPERFICIE, width=2.5)),
                    hovertemplate="Saldo: <b>R$ %{y:,.2f}</b><extra></extra>")
    if rot:
        _etiqueta(fig, rot[-1], saldo[-1], fmt_moeda(saldo[-1], 0), COR_ENTRADA if saldo[-1] >= 0 else "#FB7185")
    estilizar(fig, ALTURA_CARD, barmode="group", bargap=0.34, bargroupgap=0.1, hovermode="x unified")
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f", zeroline=True, zerolinecolor="rgba(148,163,184,.35)", zerolinewidth=1.2)
    fig.update_xaxes(showspikes=True, spikemode="across", spikethickness=1, spikedash="dot", spikecolor="rgba(148,163,184,.35)")
    fig.update_xaxes(tickangle=0)
    return fig

def rotulo_curto(txt, n=20):
    """Encurta nomes de categoria para caberem no gráfico sem distorcer."""
    t = str(txt).split(" (")[0].strip()
    if len(t) > n and " / " in t:
        t = t.split(" / ")[0].strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"

def fig_despesas_top(df, n=6):
    """Maiores categorias de despesa do mês, como barras de progresso sobre um trilho
    (o trilho inteiro = 100% das despesas). Valor e % ao lado."""
    if df.empty:
        return None
    d = df.copy()
    d["rot"] = d["categoria"].map(rotulo_curto)
    g = d.groupby("rot")["valor"].sum().sort_values(ascending=False)
    g = g[g > 0]
    if g.empty:
        return None
    top = g.head(n)
    resto = float(g.iloc[n:].sum())
    if resto > 0:
        top = pd.concat([top, pd.Series({"Demais categorias": resto})])
    total = float(g.sum()) or 1.0
    k = max(len(top) - 1, 1)
    cores = [COR_NEUTRA if r == "Demais categorias" else _rgba(COR_SAIDA, round(1 - 0.5 * i / k, 2)) for i, r in enumerate(top.index)]
    textos = [f"<b>{fmt_moeda(v)}</b>  {v / total * 100:.0f}%" for v in top.values]
    fig = go.Figure()
    fig.add_bar(x=[total] * len(top), y=list(top.index), orientation="h", width=0.5,
                marker=dict(color=_rgba("#94A3B8", .08), cornerradius=8, line=dict(width=0)), hoverinfo="skip", showlegend=False)
    fig.add_bar(x=list(top.values), y=list(top.index), orientation="h", width=0.5,
                marker=dict(color=cores, cornerradius=8, line=dict(width=0)),
                customdata=[v / total * 100 for v in top.values],
                hovertemplate="<b>%{y}</b><br>R$ %{x:,.2f} · %{customdata:.1f}% das despesas<extra></extra>")
    # rótulos no fim do trilho (não colidem com barras curtas)
    for rotulo, txt in zip(top.index, textos):
        fig.add_annotation(x=total, y=rotulo, text=txt, showarrow=False, xanchor="left", xshift=8,
                           font=dict(size=11, color=COR_TEXTO_2, family=FONTE_GRAFICO))
    estilizar(fig, ALTURA_CARD, legenda=False, margin=dict(l=8, r=128, t=8, b=8), barmode="overlay")
    fig.update_xaxes(showgrid=False, showticklabels=False, zeroline=False, showline=False, range=[0, total])
    fig.update_yaxes(showgrid=False, autorange="reversed", tickfont=dict(size=12, color=COR_TEXTO))
    return fig

def fig_categorias(df):
    """Barras empilhadas por categoria, coloridas pela origem do gasto."""
    if df.empty:
        return None
    ordem = df.groupby("categoria")["valor"].sum().sort_values().index.tolist()
    fig = px.bar(df.groupby(["categoria", "origem"], as_index=False)["valor"].sum(), x="valor", y="categoria", color="origem",
                 orientation="h", color_discrete_map=CORES_ORIGEM, category_orders={"categoria": ordem})
    fig.update_traces(marker=dict(cornerradius=7, line=dict(color=COR_SUPERFICIE, width=1.5)),
                      hovertemplate="<b>%{y}</b><br>%{fullData.name}: R$ %{x:,.2f}<extra></extra>")
    estilizar(fig, max(280, 38 * len(ordem) + 100), bargap=0.35)
    fig.update_xaxes(tickprefix="R$ ", tickformat=",.0f", showgrid=True, gridcolor=GRADE_GRAFICO, griddash="dot", showline=False)
    fig.update_yaxes(showgrid=False, tickfont=dict(size=12, color=COR_TEXTO))
    return fig

def fig_donut(rotulos, valores, cores, centro, altura=300, legenda=False):
    """Rosca com fatias separadas, halo interno luminoso e total no centro;
    com legenda=True a legenda fica à direita."""
    fig = go.Figure()
    # halo interno (decorativo): anel translúcido por dentro da rosca
    fig.add_trace(go.Pie(values=[1], hole=0.64, sort=False, textinfo="none", hoverinfo="skip", showlegend=False,
                         marker=dict(colors=[_rgba(COR_BRAND, .10)], line=dict(width=0))))
    fig.add_trace(go.Pie(
        labels=rotulos, values=valores, hole=0.76, sort=False, direction="clockwise",
        textinfo="none", marker=dict(colors=cores, line=dict(color=COR_SUPERFICIE, width=5)),
        hovertemplate="<b>%{label}</b><br>R$ %{value:,.2f} · %{percent}<extra></extra>"))
    fig.add_annotation(text=centro, showarrow=False, align="center", font=dict(size=17, color=COR_TEXTO, family=FONTE_GRAFICO))
    estilizar(fig, altura, legenda=legenda, margin=dict(l=8, r=8, t=8, b=8))
    if legenda:
        fig.update_layout(legend=dict(orientation="v", x=1.02, xanchor="left", y=0.5, yanchor="middle",
                                      font=dict(size=12, color=COR_TEXTO_2), bgcolor="rgba(0,0,0,0)"))
    return fig

def legenda_html(rotulos, valores, cores):
    total = sum(valores) or 1.0
    linhas = "".join(
        f"<div class='leg-row'><span class='leg-dot' style='background:{c}'></span><span class='leg-n'>{html.escape(str(r))}</span>"
        f"<span class='leg-v'>{fmt_moeda(v)}</span><span class='leg-p'>{v / total * 100:.1f}%</span></div>"
        for r, v, c in zip(rotulos, valores, cores))
    return f"<div class='leg'>{linhas}</div>"

def fig_resultado_ativos(df):
    """Lucro/prejuízo por ativo em formato 'pirulito': haste fina a partir do zero e
    um ponto luminoso no valor — mais limpo que barras grossas e fácil de comparar."""
    d = df.copy()
    d["sigla"] = d["ticker"].astype(str).str.strip().str.upper()
    d = d.sort_values("lucro_reais")
    cores = [COR_ENTRADA if v >= 0 else COR_SAIDA for v in d["lucro_reais"]]
    pcts = [fmt_pct(p) for p in d["rentabilidade_pct"]]
    fig = go.Figure()
    fig.add_bar(x=d["lucro_reais"], y=d["sigla"], orientation="h", width=0.14,
                marker=dict(color=[_rgba(c, .55) for c in cores], line=dict(width=0)), hoverinfo="skip", showlegend=False)
    fig.add_scatter(x=d["lucro_reais"], y=d["sigla"], mode="markers", hoverinfo="skip", showlegend=False,
                    marker=dict(size=24, color=[_rgba(c, .16) for c in cores], line=dict(width=0)))
    fig.add_scatter(x=d["lucro_reais"], y=d["sigla"], mode="markers+text", showlegend=False,
                    marker=dict(size=12, color=cores, line=dict(color=COR_SUPERFICIE, width=2)),
                    text=pcts, textposition=["middle right" if v >= 0 else "middle left" for v in d["lucro_reais"]],
                    textfont=dict(size=11, color=COR_TEXTO_2), customdata=pcts, cliponaxis=False,
                    hovertemplate="<b>%{y}</b><br>Resultado: R$ %{x:,.2f} (%{customdata})<extra></extra>")
    estilizar(fig, max(ALTURA_CARD, 40 * len(d) + 50), legenda=False, margin=dict(l=70, r=16, t=12, b=24))
    # folga dentro do gráfico para o rótulo de % não encostar nos nomes dos ativos
    v_min, v_max = float(min(d["lucro_reais"].min(), 0)), float(max(d["lucro_reais"].max(), 0))
    folga = max(v_max - v_min, 1.0) * 0.30
    fig.update_xaxes(range=[v_min - (folga if v_min < 0 else folga * .15), v_max + folga],
                     showgrid=True, gridcolor=GRADE_GRAFICO, griddash="dot", zeroline=True, zerolinecolor="rgba(148,163,184,.40)",
                     zerolinewidth=1.5, tickprefix="R$ ", tickformat=",.0f", showline=False)
    fig.update_yaxes(showgrid=False, type="category", automargin=True, tickfont=dict(size=12, color=COR_TEXTO))
    return fig

def fig_projecao_faturas(chaves, projecao, chave_sel):
    rot = [rotulo_mes(int(k[:4]), int(k[5:7])) for k in chaves]
    val = [projecao[k] for k in chaves]
    sel = [k == chave_sel for k in chaves]
    fig = go.Figure()
    # halo atrás da fatura selecionada
    fig.add_bar(x=rot, y=[v if s else 0 for v, s in zip(val, sel)], width=0.86, hoverinfo="skip", showlegend=False,
                marker=dict(color=_rgba(COR_BRAND, .18), cornerradius=10, line=dict(width=0)))
    fig.add_bar(x=rot, y=val, width=0.62,
                marker=dict(color=[COR_BRAND if s else _rgba(COR_BRAND, .32) for s in sel], cornerradius=8,
                            line=dict(color=[_rgba("#C4B5FD", .9) if s else _rgba(COR_BRAND, .5) for s in sel], width=1)),
                text=[fmt_moeda(v, 0) for v in val], textposition="outside", cliponaxis=False,
                textfont=dict(size=11, color=COR_TEXTO_2), showlegend=False,
                hovertemplate="<b>%{x}</b><br>Fatura: R$ %{y:,.2f}<extra></extra>")
    if val:
        media = sum(val) / len(val)
        fig.add_hline(y=media, line=dict(color=COR_CIANO, width=1.5, dash="dot"),
                      annotation_text=f"média {fmt_moeda(media, 0)}", annotation_position="top left",
                      annotation_font=dict(size=10, color=COR_CIANO))
    estilizar(fig, ALTURA_CARD, legenda=False, margin=dict(l=8, r=8, t=30, b=8), barmode="overlay")
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
    return fig

def fig_divida_restante(chaves, projecao):
    """Quanto ainda falta pagar de parcelas, mês a mês (área luminosa em degradê)."""
    rot = [rotulo_mes(int(k[:4]), int(k[5:7])) for k in chaves]
    rest = [sum(projecao[k] for k in chaves[i:]) for i in range(len(chaves))]
    fig = go.Figure()
    fig.add_scatter(x=rot, y=rest, mode="lines", fill="tozeroy", fillgradient=_degrade(COR_BRAND, .42),
                    line=dict(color="rgba(0,0,0,0)", width=0), hoverinfo="skip", showlegend=False)
    _brilho(fig, rot, rest, COR_BRAND)
    fig.add_scatter(x=rot, y=rest, mode="lines+markers", showlegend=False,
                    line=dict(color="#A78BFA", width=2.6),
                    marker=dict(size=8, color=COR_SUPERFICIE, line=dict(color="#A78BFA", width=2)),
                    hovertemplate="<b>%{x}</b><br>Ainda a pagar: R$ %{y:,.2f}<extra></extra>")
    if rot:
        _etiqueta(fig, rot[0], rest[0], fmt_moeda(rest[0], 0), "#C4B5FD", xanchor="left")
    estilizar(fig, ALTURA_CARD, legenda=False, hovermode="x")
    fig.update_yaxes(tickprefix="R$ ", tickformat=",.0f", rangemode="tozero")
    return fig

def fig_barras_simples(rotulos, valores, cor=COR_AZUL, altura=280, min_barras=0):
    total = max(max(valores) if len(valores) else 0.0, 1.0)
    fig = go.Figure()
    fig.add_bar(x=[total] * len(rotulos), y=list(rotulos), orientation="h", width=0.5, hoverinfo="skip", showlegend=False,
                marker=dict(color=_rgba("#94A3B8", .08), cornerradius=8, line=dict(width=0)))
    fig.add_bar(x=list(valores), y=list(rotulos), orientation="h", width=0.5, showlegend=False,
                marker=dict(color=cor, cornerradius=8, line=dict(width=0)),
                hovertemplate="<b>%{y}</b><br>R$ %{x:,.2f}<extra></extra>")
    for r, v in zip(rotulos, valores):
        fig.add_annotation(x=total, y=r, text=f"<b>{fmt_moeda(v)}</b>", showarrow=False, xanchor="left", xshift=8,
                           font=dict(size=11, color=COR_TEXTO_2, family=FONTE_GRAFICO))
    estilizar(fig, altura, legenda=False, margin=dict(l=8, r=105, t=8, b=8), barmode="overlay")
    fig.update_xaxes(showgrid=False, showticklabels=False, zeroline=False, showline=False, range=[0, total])
    fig.update_yaxes(tickfont=dict(size=12, color=COR_TEXTO))
    if len(rotulos) < min_barras:  # poucas barras: mantém espessura padrão, alinhadas ao topo
        fig.update_yaxes(showgrid=False, range=[min_barras - 0.5, -0.5])
    else:
        fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig

def barra_progresso(pct, cor=None, altura=10):
    """Barra de progresso em HTML (pct de 0 a 100)."""
    pct = max(0.0, min(100.0, float(pct)))
    fundo = cor or "linear-gradient(90deg,#7C3AED,#8B5CF6 45%,#22D3EE)"
    return f"<div class='prog-wrap' style='height:{altura}px'><div class='prog-bar' style='width:{pct:.1f}%;background:{fundo}'></div></div>"

# ==============================================================================
# TELA: VISÃO GERAL
# ==============================================================================
def pagina_visao_geral() -> None:
    """Tela: Visão Geral."""
    hero(f"Visão Geral · {NOME_USUARIO_LOGADO}", "Painel consolidado e interativo: clique em “Ver detalhes” em cada card para ver exatamente o que compõe cada número.")

    hoje = hoje_br()

    c_flt_title, c_m1, c_m2 = st.columns([2.6, 1.2, 0.9], vertical_alignment="center")
    with c_flt_title:
        md("<div class='period-filter-label'><span>📅</span> Período de Análise Financeira</div>")
    with c_m1:
        mes_vg_idx = st.selectbox("Mês de Análise", range(1, 13), index=hoje.month - 1, format_func=lambda x: MESES_PT[x-1], key="vg_mes", label_visibility="collapsed")
    with c_m2:
        ano_vg = st.selectbox("Ano", [hoje.year - 1, hoje.year, hoje.year + 1], index=1, key="vg_ano", label_visibility="collapsed")

    chave_mes_vg = f"{ano_vg:04d}-{mes_vg_idx:02d}"
    nome_mes_vg = MESES_PT[mes_vg_idx - 1]

    transacoes = db.get("transacoes_debito", [])
    trans_entradas_mes = [t for t in transacoes if t["tipo"] == "Entrada (+)" and t["data"].startswith(chave_mes_vg)]
    entradas_conta_mes = sum(float(t["valor"]) for t in trans_entradas_mes)

    proventos = db.get("proventos", [])
    prov_mes_lista = [p for p in proventos if p.get("status") == "recebido" and p["data"].startswith(chave_mes_vg)]
    proventos_mes = sum(float(p["valor"]) for p in prov_mes_lista)

    # Recebimentos de devedores NÃO entram na soma: já são lançados como entrada (PIX) em Conta & Débito.
    total_entradas_mes = entradas_conta_mes + proventos_mes

    contas_mes = [c for c in db.get("contas_fixas", []) if c["mes_ano"] == chave_mes_vg]
    total_contas_fixas_mes = sum(float(c["valor"]) for c in contas_mes)

    fatura_cartao_mes = calcular_fatura_cartao_mes(chave_mes_vg)

    trans_saidas_mes = [t for t in transacoes if t["tipo"] == "Saída (-)" and t["data"].startswith(chave_mes_vg)]
    saidas_debito_mes = sum(float(t["valor"]) for t in trans_saidas_mes)
    total_despesas_mes = fatura_cartao_mes + total_contas_fixas_mes + saidas_debito_mes

    cx_fluxo = obter_caixinha_fluxo()
    saldo_fluxo = saldo_caixinha_no_mes(cx_fluxo, chave_mes_vg)
    nome_cx_fluxo = cx_fluxo["nome"] if cx_fluxo else "Fluxo do Mês"

    total_recursos_disponiveis = total_entradas_mes + saldo_fluxo
    saldo_livre_consolidado = total_recursos_disponiveis - total_despesas_mes
    saldo_direto_receitas = total_entradas_mes - total_despesas_mes
    esta_positivo = saldo_livre_consolidado >= 0

    cor_borda = "#10B981" if esta_positivo else "#EF4444"
    cor_txt = "#34D399" if esta_positivo else "#FB7185"
    cls_status = "status-positivo" if esta_positivo else "status-negativo"
    status_label = "Financeiro Saudável & Positivo" if esta_positivo else "Atenção: Saldo Negativo no Mês"

    md(f"""
    <div class="exec-hero-card {cls_status}">
      <div class="ehc-main">
        <div class="ehc-eyebrow">
          <span class="ehc-status-dot"></span>
          <span>{status_label} &nbsp;·&nbsp; {nome_mes_vg}/{ano_vg}</span>
        </div>
        <div class="ehc-big-num">{fmt_moeda(saldo_livre_consolidado)}</div>
        <div class="ehc-label">SALDO LIVRE CONSOLIDADO NO MÊS</div>
        <div class="ehc-sub">
          Recursos totais <b>{fmt_moeda(total_recursos_disponiveis)}</b> &nbsp;·&nbsp; Despesas comprometidas <b>{fmt_moeda(total_despesas_mes)}</b>
          <br>Sobra direta das receitas: <b style="color:#A5B4FC">{fmt_moeda(saldo_direto_receitas)}</b> (sem mexer na caixinha de reserva).
        </div>
      </div>
      <div class="ehc-metrics">
        <div class="ehc-tile">
          <span class="ehc-tile-l">Total Recursos</span>
          <span class="ehc-tile-v" style="color:#34D399">{fmt_moeda(total_recursos_disponiveis)}</span>
          <span class="ehc-tile-s">Entradas + Caixinha {html.escape(nome_cx_fluxo)}</span>
        </div>
        <div class="ehc-tile">
          <span class="ehc-tile-l">Total Despesas</span>
          <span class="ehc-tile-v" style="color:#F87171">{fmt_moeda(total_despesas_mes)}</span>
          <span class="ehc-tile-s">Cartão + Contas + Débito</span>
        </div>
        <div class="ehc-tile">
          <span class="ehc-tile-l">Sobra das Receitas</span>
          <span class="ehc-tile-v" style="color:{'#34D399' if saldo_direto_receitas>=0 else '#F87171'}">{fmt_moeda(saldo_direto_receitas)}</span>
          <span class="ehc-tile-s">Sem usar caixinha</span>
        </div>
      </div>
    </div>
    """)

    col_c1, col_c2, col_c3, col_c4, col_c5 = st.columns(5)

    with col_c1:
        with st.container(border=True):
            md(kpi(f"+{fmt_moeda(total_entradas_mes)}", "Entradas no mês", "#34D399", icone="📥"))
            with st.popover("Ver detalhes", width="stretch"):
                st.markdown(f"**Entradas em {nome_mes_vg}/{ano_vg}**")
                st.write(f"• Conta / Débito: **{fmt_moeda(entradas_conta_mes)}**")
                st.write(f"• Proventos/Dividendos: **{fmt_moeda(proventos_mes)}**")
                st.divider()
                st.caption("Extrato das entradas:")
                for te in trans_entradas_mes:
                    st.text(f"• {te['data'][8:10]}/{te['data'][5:7]}: {te['descricao']} (+{fmt_moeda(te['valor'])})")

    with col_c2:
        with st.container(border=True):
            md(kpi(f"+{fmt_moeda(saldo_fluxo)}", f"Caixinha ({html.escape(nome_cx_fluxo)})", "#4F46E5", icone="🏦"))
            with st.popover("Ver detalhes", width="stretch"):
                st.markdown(f"**Caixinha {html.escape(nome_cx_fluxo)}**")
                st.write(f"• Saldo disponível: **{fmt_moeda(saldo_fluxo)}**")
                if cx_fluxo:
                    st.write(f"• Banco: **{cx_fluxo.get('banco', 'Nubank')}**")
                    st.write(f"• Rendimento acumulado: **{fmt_moeda(cx_fluxo.get('rendimento', 0.0))}**")

    with col_c3:
        with st.container(border=True):
            md(kpi(f"-{fmt_moeda(fatura_cartao_mes)}", "Fatura do cartão", "#60A5FA", icone="💳"))
            with st.popover("Ver detalhes", width="stretch"):
                st.markdown(f"**Compras na fatura de {nome_mes_vg}/{ano_vg}**")
                faturas_mes_itens = []
                for c in db.get("cartao_compras", []):
                    p_tot = max(int(c.get("parcelas_total", 1)), 1)
                    v_parc = float(c.get("valor_parcela", float(c["valor_total"]) / p_tot))
                    a_ini, m_ini = inicio_fatura_compra(c)
                    eh_reemb = eh_reembolso_item(c)
                    for p_idx in range(1, p_tot + 1):
                        m_calc = m_ini + (p_idx - 1)
                        a_calc = a_ini + (m_calc - 1) // 12
                        m_real = ((m_calc - 1) % 12) + 1
                        if f"{a_calc:04d}-{m_real:02d}" == chave_mes_vg:
                            faturas_mes_itens.append((c['descricao'], p_idx, p_tot, v_parc, eh_reemb))
                if not faturas_mes_itens:
                    st.caption("Nenhum lançamento nesta fatura.")
                else:
                    for nom_c, p_i, p_t, v_p, eh_r in faturas_mes_itens:
                        if eh_r:
                            st.write(f"• ↩️ **{nom_c}** (Reembolso abatido): -{fmt_moeda(v_p)}")
                        else:
                            st.write(f"• **{nom_c}** ({p_i}/{p_t}x): {fmt_moeda(v_p)}")

    with col_c4:
        with st.container(border=True):
            md(kpi(f"-{fmt_moeda(total_contas_fixas_mes)}", "Contas fixas", "#FB7185", icone="📅"))
            with st.popover("Ver detalhes", width="stretch"):
                st.markdown(f"**Contas Fixas em {nome_mes_vg}/{ano_vg}**")
                if not contas_mes:
                    st.caption("Nenhuma conta fixa cadastrada para este mês.")
                else:
                    for cf in contas_mes:
                        st_icon = "✅ PAGO" if cf.get("status") == "pago" else "⏳ A PAGAR"
                        st.write(f"• **{cf['nome']}** (Dia {cf['dia_vencimento']}): {fmt_moeda(cf['valor'])} — *{st_icon}*")

    with col_c5:
        with st.container(border=True):
            md(kpi(f"-{fmt_moeda(saidas_debito_mes)}", "Débito & PIX", "#EA580C", icone="💸"))
            with st.popover("Ver detalhes", width="stretch"):
                st.markdown(f"**Saídas no Débito em {nome_mes_vg}/{ano_vg}**")
                if not trans_saidas_mes:
                    st.caption("Nenhuma saída no débito registrada.")
                else:
                    for ts in trans_saidas_mes:
                        st.write(f"• {ts['data'][8:10]}/{ts['data'][5:7]}: **{ts['descricao']}** (-{fmt_moeda(ts['valor'])})")

    # ---------------- Fluxo do mês ----------------
    secao(f"Fluxo de {nome_mes_vg}", "De onde veio o dinheiro, para onde foi e quanto sobrou.")
    col_f1, col_f2 = st.columns(2, gap="large")
    with col_f1:
        with st.container(border=True):
            titulo_grafico("Disponível x despesas", "O que você tem para o mês e para onde o dinheiro vai")
            mostrar(fig_fluxo_mes(total_entradas_mes, saldo_fluxo, fatura_cartao_mes, total_contas_fixas_mes, saidas_debito_mes))
            _cls_s = "" if saldo_livre_consolidado >= 0 else "style='background:rgba(244,63,94,.10);border-color:rgba(244,63,94,.35);color:#FDA4AF;margin:.2rem 0 0'"
            _cls_s = _cls_s or "style='margin:.2rem 0 0'"
            md(f"<div class='insight' {_cls_s}><div>Saldo livre do mês: <b>{fmt_moeda(saldo_livre_consolidado)}</b></div></div>")
    with col_f2:
        with st.container(border=True):
            titulo_grafico("Despesas por categoria", "As maiores categorias do mês")
            _fig_desp = fig_despesas_top(despesas_por_categoria(chave_mes_vg))
            if _fig_desp is not None:
                mostrar(_fig_desp)
                _disp = total_entradas_mes + saldo_fluxo
                _pct_d = (total_despesas_mes / _disp * 100) if _disp > 0 else 0.0
                md(f"<div class='insight' style='margin:.2rem 0 0'><div>Despesas do mês: <b>{fmt_moeda(total_despesas_mes)}</b> ({_pct_d:.0f}% do disponível)</div></div>")
            else:
                vazio("Nenhuma despesa registrada neste mês.")

    # ---------------- Evolução ----------------
    secao("Evolução dos últimos 6 meses", "Entradas, despesas e o saldo de cada mês.")
    _meses_hist = meses_ate(ano_vg, mes_vg_idx, 6)
    _hist = [resumo_mes(f"{a:04d}-{m:02d}") for a, m in _meses_hist]
    with st.container(border=True):
        titulo_grafico("Entradas x despesas", "A linha mostra se sobrou ou faltou dinheiro em cada mês")
        mostrar(fig_evolucao(_meses_hist))
        if any(h["entradas"] > 0 or h["despesas"] > 0 for h in _hist):
            _me = sum(h["entradas"] for h in _hist) / len(_hist)
            _md = sum(h["despesas"] for h in _hist) / len(_hist)
            _tom = "sobrando" if _me >= _md else "faltando"
            md(f"<div class='insight' style='margin:.2rem 0 0'><div>Média dos últimos 6 meses: <b>{fmt_moeda(_me)}</b> de entradas e <b>{fmt_moeda(_md)}</b> de despesas. Em média está {_tom} <b>{fmt_moeda(abs(_me - _md))}</b> por mês.</div></div>")

    # ---------------- Patrimônio ----------------
    secao("Meu patrimônio", "Tudo o que você tem hoje: investimentos, moedas e caixinhas.")

    def _pat(cl):
        return float(df_ativos[df_ativos["classe"] == cl]["valor_atual"].sum()) if not df_ativos.empty else 0.0

    df_dolar = df_ativos[df_ativos["classe"] == "Dólar"]
    qtd_total_dolar = float(df_dolar["qtd"].sum()) if not df_dolar.empty else 0.0
    total_investido_ativos = float(df_ativos["valor_investido"].sum()) if not df_ativos.empty else 0.0
    resultado_ativos = patrimonio_investido_bolsa - total_investido_ativos
    cor_res = "#34D399" if resultado_ativos >= 0 else "#FB7185"
    pct_geral_invest = (resultado_ativos / total_investido_ativos * 100) if total_investido_ativos > 0 else 0.0

    md(f"""
    <div class="stats">
      <div class="stat"><div class="stat-n" style="color:#E8EBF4">{fmt_moeda(patrimonio_total)}</div><div class="stat-l">Patrimônio total</div></div>
      <div class="stat"><div class="stat-n" style="color:#60A5FA">{fmt_moeda(total_investido_ativos)}</div><div class="stat-l">Total investido em ativos</div></div>
      <div class="stat"><div class="stat-n" style="color:{cor_res}">{fmt_moeda(resultado_ativos)}</div><div class="stat-l">Lucro / prejuízo ({fmt_pct(pct_geral_invest)})</div></div>
      <div class="stat"><div class="stat-n" style="color:#F472B6">{fmt_moeda(total_em_caixinhas)}</div><div class="stat-l">Total nas caixinhas</div></div>
    </div>
    """)

    if not df_ativos.empty:
        col_a, col_b = st.columns(2, gap="large")
        with col_a:
            with st.container(border=True):
                titulo_grafico("Composição do patrimônio", "Distribuição por classe de ativo")
                _itens = []
                if saldo_conta_atual > 0:
                    _itens.append(("Conta corrente", saldo_conta_atual))
                if total_em_caixinhas > 0:
                    _itens.append(("Caixinhas", total_em_caixinhas))
                for cl in CLASSES_INVEST:
                    v_cl = _pat(cl)
                    if v_cl > 0:
                        _itens.append((cl, v_cl))
                if _itens:
                    _rot = [i[0] for i in _itens]
                    _val = [i[1] for i in _itens]
                    _cor = [CORES_CLASSE.get(r, "#8B93A7") for r in _rot]
                    mostrar(fig_donut(_rot, _val, _cor, f"<b>{fmt_moeda(patrimonio_total, 0)}</b><br><span style='font-size:11px;color:#8B93A7'>patrimônio</span>", ALTURA_CARD, legenda=True))
                else:
                    vazio("Sem valores para exibir.")
        with col_b:
            with st.container(border=True):
                titulo_grafico("Resultado por ativo", "Lucro ou prejuízo e rentabilidade")
                mostrar(fig_resultado_ativos(df_ativos))

        _cls = "" if resultado_ativos >= 0 else "style='background:rgba(244,63,94,.10);border-color:rgba(244,63,94,.35);color:#FDA4AF'"
        _usd = f" Você também tem <b>{fmt_dolar(qtd_total_dolar)}</b> em dólar." if qtd_total_dolar > 0 else ""
        _txt = (f"Você investiu <b>{fmt_moeda(total_investido_ativos)}</b> e hoje a carteira vale <b>{fmt_moeda(patrimonio_investido_bolsa)}</b>. "
                f"Resultado consolidado: <b>{'+' if resultado_ativos >= 0 else ''}{fmt_moeda(resultado_ativos)} ({fmt_pct(pct_geral_invest)})</b>.{_usd}")
        md(f"<div class='insight' {_cls}><div>{_txt}</div></div>")
    else:
        vazio("Cadastre ativos em “Minha Carteira” para ver o desempenho dos seus investimentos.")

    secao("Devedores", "Informativo: os recebimentos de devedores não entram na soma do mês, pois já são lançados como entrada (PIX).")
    devedores = db.get("devedores", [])
    _infos_dev = [calcular_atraso_real_divida(d) for d in devedores]
    total_geral_receber = sum(i["falta_total"] for i in _infos_dev)
    total_atraso_devedores = sum(i["valor_atraso"] for i in _infos_dev)
    previsto_dev_mes = previsto_devedores_no_mes(chave_mes_vg)

    if not devedores:
        vazio("Nenhum devedor cadastrado. Registre em “Devedores” quem está te devendo.", "🤝")
        return
    _n_pessoas = len({str(d.get('nome', '')).strip().title() for d in devedores})
    _contratado = sum(i["total_contratado"] for i in _infos_dev)
    _recebido = sum(min(i["total_pago"], i["total_contratado"]) for i in _infos_dev)
    _pct_rec = (_recebido / _contratado * 100) if _contratado > 0 else 0.0
    _n_atraso = sum(1 for i in _infos_dev if i["status"] == "atrasado")
    _cls_atraso = "dvp-alerta" if total_atraso_devedores > 0 else "dvp-ok"
    _sub_atraso = (f"{_n_atraso} cobrança(s) com parcela vencida" if total_atraso_devedores > 0 else "Tudo em dia")
    md(f"""
    <div class="dvp">
      <div class="dvp-main">
        <div class="dvp-l">Total a receber · {_n_pessoas} pessoa(s)</div>
        <div class="dvp-n">{fmt_moeda(total_geral_receber)}</div>
        <div class="dvp-bar"><div style="width:{max(0.0, min(100.0, _pct_rec)):.1f}%"></div></div>
        <div class="dvp-leg"><span>Recebido <b>{fmt_moeda(_recebido)}</b></span><span><b>{_pct_rec:.0f}%</b> de {fmt_moeda(_contratado)}</span></div>
      </div>
      <div class="dvp-side">
        <div class="dvp-ico" style="background:rgba(96,165,250,.14)">📅</div>
        <div class="dvp-l">Vencem em {nome_mes_vg}</div>
        <div class="dvp-n" style="color:#60A5FA">{fmt_moeda(previsto_dev_mes)}</div>
        <div class="dvp-s">Parcelas previstas no mês</div>
      </div>
      <div class="dvp-side {_cls_atraso}">
        <div class="dvp-ico" style="background:rgba(244,63,94,.14)">⏰</div>
        <div class="dvp-l">Em atraso</div>
        <div class="dvp-n" style="color:{'#FB7185' if total_atraso_devedores > 0 else '#34D399'}">{fmt_moeda(total_atraso_devedores)}</div>
        <div class="dvp-s">{_sub_atraso}</div>
      </div>
    </div>
    """)

# ==============================================================================
# TELA: RESUMO & DIAGNÓSTICO
# ==============================================================================
def pagina_resumo_diagnostico() -> None:
    """Tela: Resumo."""
    hero("Resumo Executivo", "A situação do seu mês em um só lugar: o que você deve, o que tem investido, o que está comprometido e quanto ainda pode gastar.")

    hoje = hoje_br()
    c_flt_title, c1, c2 = st.columns([2.6, 1.2, 0.9], vertical_alignment="center")
    with c_flt_title:
        md("<div class='period-filter-label'><span>🧭</span> Período de Diagnóstico</div>")
    with c1:
        m_diag = c1.selectbox("Mês do Diagnóstico", range(1, 13), index=hoje.month - 1, format_func=lambda x: MESES_PT[x-1], key="diag_mes", label_visibility="collapsed")
    with c2:
        a_diag = c2.selectbox("Ano", [hoje.year - 1, hoje.year, hoje.year + 1], index=1, key="diag_ano", label_visibility="collapsed")
    ch_diag = f"{a_diag:04d}-{m_diag:02d}"

    trans = db.get("transacoes_debito", [])
    ent_m = sum(float(t["valor"]) for t in trans if t["tipo"] == "Entrada (+)" and t["data"].startswith(ch_diag))
    sai_deb = sum(float(t["valor"]) for t in trans if t["tipo"] == "Saída (-)" and t["data"].startswith(ch_diag))
    fat_card = calcular_fatura_cartao_mes(ch_diag)
    contas_m = [c for c in db.get("contas_fixas", []) if c["mes_ano"] == ch_diag]
    tot_cfix = sum(float(c["valor"]) for c in contas_m)

    cx_flx = obter_caixinha_fluxo()
    sal_flx = float(cx_flx.get("saldo", 0.0)) if cx_flx else 0.0
    tot_caixas = sum(float(c.get("saldo", 0.0)) for c in db.get("caixinhas", []))
    tot_invest = float(df_ativos["valor_atual"].sum()) if not df_ativos.empty else 0.0
    patrimonio_geral = tot_caixas + tot_invest

    nao_deve_gastar = fat_card + tot_cfix
    saldo_conta_val = saldo_conta_informado()
    if saldo_conta_val is not None:
        _ch_hoje = hoje.strftime("%Y-%m")
        pode_gastar_seguro = max(0.0, saldo_conta_val + sal_flx - compromissos_pendentes_mes(_ch_hoje))
        desc_pode = "Saldo da conta + Fluxo do Mês, menos as contas e a fatura do mês que ainda não foram pagas"
        desc_saldo = f"Automático desde {datetime.strptime(db['saldo_conta']['data'], '%Y-%m-%d').strftime('%d/%m/%Y')}"
        valor_saldo_txt = fmt_moeda(saldo_conta_val)
    else:
        recursos_totais = ent_m + sal_flx
        pode_gastar_seguro = max(0.0, recursos_totais - (nao_deve_gastar + sai_deb))
        desc_pode = "Sobra das entradas do mês, depois do que já está comprometido"
        desc_saldo = "Informe uma vez o saldo do banco; depois é automático"
        valor_saldo_txt = "Não informado"

    modo_real = saldo_conta_val is not None
    if modo_real:
        ent_m = saldo_conta_val + sal_flx
        fat_card = 0.0 if ch_diag in db.get("faturas_pagas", []) else fat_card
        tot_cfix = sum(float(c["valor"]) for c in contas_m if c.get("status") != "pago")
        sai_deb = 0.0
    lbl_base = "Dinheiro disponível (saldo real)" if modo_real else "Entradas do mês"
    lbl_comp = "Contas pendentes do mês" if modo_real else "Despesas do mês"

    dicas = []
    if ent_m > 0 and (fat_card / ent_m) > 0.40:
        dicas.append(f"<b>Atenção ao Cartão de Crédito:</b> Sua fatura consome {fat_card / ent_m * 100:.1f}% da sua renda mensal. O ideal é manter abaixo de 35% para não comprometer os próximos meses.")
    if pode_gastar_seguro > 300:
        dicas.append(f"<b>Oportunidade de Investir:</b> Você tem {fmt_moeda(pode_gastar_seguro)} livres e seguros este mês. Considere colocar metade em Caixinha de Emergência e outra metade em FIIs de dividendos.")
    if tot_cfix > 0 and (tot_cfix / (ent_m if ent_m > 0 else 1)) > 0.50:
        dicas.append("<b>Contas Fixas Altas:</b> Suas despesas fixas pesam mais de 50% das suas entradas. Tente renegociar assinaturas, pacotes de internet e consumo.")
    if not dicas:
        dicas.append("<b>Parabéns!</b> Seu fluxo financeiro deste mês está equilibrado, seguro e pronto para continuar crescendo.")

    _comprometido = fat_card + tot_cfix + sai_deb
    _pct_comp = (_comprometido / ent_m * 100) if ent_m > 0 else (100.0 if _comprometido > 0 else 0.0)
    _txt_m = "Saudável" if _pct_comp < 60 else ("Atenção" if _pct_comp < 85 else "Crítico")
    _cor_txt_m = "#34D399" if _pct_comp < 60 else ("#FBBF24" if _pct_comp < 85 else "#FB7185")
    _excedente = max(0.0, _comprometido - ent_m)
    _sobra = max(0.0, ent_m - _comprometido)
    _base_barra = max(ent_m, _comprometido, 1.0)
    _segs = [("Cartão", fat_card, "#60A5FA"), ("Contas fixas", tot_cfix, "#FB7185"), ("Débito/PIX", sai_deb, "#F59E0B"), ("Livre", _sobra, "#34D399")]
    _barra_seg = "".join(
        f"<div title='{n}: {fmt_moeda(v)}' style='width:{v / _base_barra * 100:.2f}%;height:100%;background:{c}'></div>"
        for n, v, c in _segs if v > 0
    )
    _legenda_seg = "".join(
        f"<span class='ex-leg'><i style='background:{c}'></i>{n} <b>{fmt_moeda(v)}</b></span>"
        for n, v, c in _segs if v > 0
    )
    if ent_m <= 0 and _comprometido <= 0:
        _frase_m = "Ainda não há entradas nem despesas registradas neste mês."
    elif _excedente > 0:
        _frase_m = (f"As contas pendentes superam o dinheiro disponível em <b>{fmt_moeda(_excedente)}</b>. Revise os gastos deste mês." if modo_real
                    else f"Suas despesas superam as entradas em <b>{fmt_moeda(_excedente)}</b>. Revise os gastos deste mês.")
    else:
        _frase_m = f"Você ainda tem <b>{fmt_moeda(_sobra)}</b> livres ({100 - _pct_comp:.0f}% da renda)."

    painel_saldo_conta("resumo")

    secao("Situação financeira do mês", "Os quatro números que definem o seu mês.")
    md(f"""
    <div class="stats">
      <div class="stat ex-card ex-devo"><div class="stat-n" style="color:#FB7185">{fmt_moeda(_comprometido)}</div><div class="stat-l">Quanto devo no mês</div><div class="ex-desc">Cartão, contas fixas e débito/PIX deste mês</div></div>
      <div class="stat ex-card ex-invest"><div class="stat-n" style="color:#E8EBF4">{fmt_moeda(patrimonio_geral)}</div><div class="stat-l">Quanto tenho investido</div><div class="ex-desc">Bolsa, FIIs, cripto, dólar e caixinhas</div></div>
      <div class="stat ex-card ex-pode"><div class="stat-n" style="color:#34D399">{fmt_moeda(pode_gastar_seguro)}</div><div class="stat-l">Posso gastar</div><div class="ex-desc">{desc_pode}</div></div>
      <div class="stat ex-card ex-nao"><div class="stat-n" style="color:#FB7185">{fmt_moeda(nao_deve_gastar)}</div><div class="stat-l">Não posso gastar</div><div class="ex-desc">Cartão e contas fixas já reservados para pagar</div></div>
      <div class="stat ex-card ex-saldo"><div class="stat-n" style="color:#A78BFA">{valor_saldo_txt}</div><div class="stat-l">Saldo em conta</div><div class="ex-desc">{desc_saldo}</div></div>
    </div>
    """)

    secao("Nível de comprometimento da renda", "Quanto da sua entrada do mês já tem destino certo.")
    md(f"""
    <div class="meter-box">
      <div class="meter-top">
        <div><div class="meter-l">{'Contas pendentes em relação ao dinheiro disponível' if modo_real else 'Despesas do mês em relação à entrada'}</div><div class="meter-v">{min(_pct_comp, 100):.0f}%</div></div>
        <div style="text-align:right"><div class="meter-l">Situação</div><div class="meter-v" style="font-size:1.15rem;color:{_cor_txt_m}">{_txt_m}</div></div>
      </div>
      <div class="seg-bar">{_barra_seg}</div>
      <div class="ex-legenda">{_legenda_seg}</div>
      <div class="meter-f"><span>{_frase_m}</span></div>
      <div class="meter-f" style="margin-top:.35rem"><span>{lbl_base}: <b>{fmt_moeda(ent_m)}</b></span><span>{lbl_comp}: <b>{fmt_moeda(_comprometido)}</b></span></div>
    </div>
    """)
    col_r1, col_r2 = st.columns(2, gap="large")
    with col_r1:
        with st.container(border=True):
            titulo_grafico("Distribuição da renda do mês", "Cartão, contas fixas, débito/PIX e o que sobra")
            if ent_m > 0 or _comprometido > 0:
                _rot = ["Cartão", "Contas fixas", "Débito/PIX", "Livre"]
                _val = [fat_card, tot_cfix, sai_deb, max(0.0, ent_m - _comprometido)]
                _cor = ["#60A5FA", "#FB7185", "#F59E0B", "#34D399"]
                mostrar(fig_donut(_rot, _val, _cor, f"<b>{fmt_moeda(ent_m, 0)}</b><br><span style='font-size:11px;color:#8B93A7'>entradas</span>", ALTURA_CARD, legenda=True))
            else:
                vazio("Sem entradas nem despesas neste mês.")
    with col_r2:
        with st.container(border=True):
            titulo_grafico("Despesas por categoria", "As maiores categorias do mês")
            _fc = fig_despesas_top(despesas_por_categoria(ch_diag))
            if _fc is not None:
                mostrar(_fc)
            else:
                vazio("Nenhuma despesa registrada neste mês.")

    secao("Onde posso melhorar financeiramente?")
    for d in dicas:
        md(f"<div class='tip'><span style='font-size:1.2rem;line-height:1;flex-shrink:0'>💡</span><div>{d}</div></div>")

# ==============================================================================
# TELA: CONTAS FIXAS
# ==============================================================================
def pagina_contas_fixas() -> None:
    """Tela: Contas Fixas."""
    hero("Contas Fixas", f"Cadastre, edite e acompanhe os vencimentos do mês. A fatura do cartão entra automaticamente no dia {DIA_VENCIMENTO_CARTAO}.")

    hoje = hoje_br()

    c_flt_title, c_m1, c_m2 = st.columns([2.6, 1.2, 0.9], vertical_alignment="center")
    with c_flt_title:
        md("<div class='period-filter-label'><span>📅</span> Mês de Vencimento</div>")
    with c_m1:
        mes_contas_idx = st.selectbox("Mês de Vencimento", range(1, 13), index=hoje.month - 1, format_func=lambda x: MESES_PT[x-1], key="sel_m_contas", label_visibility="collapsed")
    with c_m2:
        ano_contas = st.selectbox("Ano", [hoje.year - 1, hoje.year, hoje.year + 1], index=1, key="sel_a_contas", label_visibility="collapsed")

    chave_mes_contas = f"{ano_contas:04d}-{mes_contas_idx:02d}"
    nome_mes_contas = MESES_PT[mes_contas_idx - 1]

    with st.expander("Cadastrar nova conta fixa", expanded=False):
        with st.form("form_nova_conta_fixa", clear_on_submit=True):
            f_col1, f_col2, f_col3 = st.columns(3)
            nome_cf = f_col1.text_input("Nome da Conta", placeholder="Ex: Aluguel, Luz, Internet, Netflix, Academia").strip()
            cat_cf = f_col2.selectbox("Categoria", LISTA_CATEGORIAS_CONTAS)
            valor_cf = f_col3.number_input("Valor da Conta (R$)", min_value=0.01, value=150.00, step=10.00)

            f_col4, f_col5 = st.columns(2)
            dia_venc_cf = f_col4.number_input("Dia do Vencimento", min_value=1, max_value=31, value=10, step=1)
            repetir_meses = f_col5.slider("Repetir para os próximos meses?", min_value=1, max_value=12, value=12,
                                          help="Gera automaticamente essa conta para os próximos meses para você não precisar digitar todo mês!")

            if st.form_submit_button("Salvar conta fixa", width="stretch", type="primary"):
                if nome_cf:
                    for i in range(repetir_meses):
                        m_calc = mes_contas_idx + i
                        a_calc = ano_contas + (m_calc - 1) // 12
                        m_real = ((m_calc - 1) % 12) + 1
                        _, max_dia_m = calendar.monthrange(a_calc, m_real)
                        dia_real = min(int(dia_venc_cf), max_dia_m)

                        db.setdefault("contas_fixas", []).append({
                            "id": novo_id() + i, "nome": nome_cf.title(), "categoria": cat_cf,
                            "valor": float(valor_cf), "dia_vencimento": dia_real,
                            "mes_ano": f"{a_calc:04d}-{m_real:02d}", "status": "pendente", "data_pagamento": None
                        })
                    salvar_dados(db)
                    st.toast(f"Conta '{nome_cf.title()}' cadastrada!", icon="📑")
                    st.rerun()

    contas_todas = db.get("contas_fixas", [])
    contas_do_mes = [c for c in contas_todas if c["mes_ano"] == chave_mes_contas]

    fatura_cartao_dinamica = calcular_fatura_cartao_mes(chave_mes_contas)
    faturas_pagas_lista = db.get("faturas_pagas", [])
    cartao_pago_neste_mes = chave_mes_contas in faturas_pagas_lista

    total_mes_contas = sum(float(c["valor"]) for c in contas_do_mes) + fatura_cartao_dinamica
    pago_contas = sum(float(c["valor"]) for c in contas_do_mes if c.get("status") == "pago") + (fatura_cartao_dinamica if cartao_pago_neste_mes else 0.0)
    pendente_contas = total_mes_contas - pago_contas

    contas_atrasadas = [c for c in contas_do_mes if c.get("status") != "pago" and date(ano_contas, mes_contas_idx, int(c["dia_vencimento"])) < hoje]
    if (not cartao_pago_neste_mes) and date(ano_contas, mes_contas_idx, DIA_VENCIMENTO_CARTAO) < hoje and fatura_cartao_dinamica > 0:
        qtd_atrasadas = len(contas_atrasadas) + 1
        tot_atrasado = sum(float(c["valor"]) for c in contas_atrasadas) + fatura_cartao_dinamica
    else:
        qtd_atrasadas = len(contas_atrasadas)
        tot_atrasado = sum(float(c["valor"]) for c in contas_atrasadas)

    md(f"""
    <div class="stats">
      <div class="stat"><div class="stat-n" style="color:#E8EBF4">{fmt_moeda(total_mes_contas)}</div><div class="stat-l">Total de obrigações em {nome_mes_contas}</div></div>
      <div class="stat"><div class="stat-n" style="color:#34D399">{fmt_moeda(pago_contas)}</div><div class="stat-l">Já pago no mês</div></div>
      <div class="stat"><div class="stat-n" style="color:#3B82F6">{fmt_moeda(pendente_contas)}</div><div class="stat-l">Pendente a pagar</div></div>
      <div class="stat"><div class="stat-n" style="color:#FB7185">{fmt_moeda(tot_atrasado)}</div><div class="stat-l">Em atraso ({qtd_atrasadas})</div></div>
    </div>
    """)

    _pct_pago = (pago_contas / total_mes_contas * 100) if total_mes_contas > 0 else 0.0
    md(f"""
    <div class="meter-box">
      <div class="meter-top">
        <div><div class="meter-l">Contas pagas em {nome_mes_contas}</div><div class="meter-v">{_pct_pago:.0f}%</div></div>
        <div style="text-align:right"><div class="meter-l">Falta pagar</div><div class="meter-v" style="color:#FB7185;font-size:1.2rem">{fmt_moeda(pendente_contas)}</div></div>
      </div>
      {barra_progresso(_pct_pago, None, 10)}
    </div>
    """)

    # CALENDÁRIO VISUAL
    secao(f"Vencimentos de {nome_mes_contas}/{ano_contas}")
    md("<div class='legend-cal'><span style='--c:#16A34A'>Pago</span><span style='--c:#DC2626'>Em atraso</span><span style='--c:#F59E0B'>Vence hoje</span><span style='--c:#0284C7'>A vencer</span></div>")

    cal_obj = calendar.Calendar(firstweekday=0)
    semanas = cal_obj.monthdayscalendar(ano_contas, mes_contas_idx)

    mapa_dias = {}
    for c in contas_do_mes:
        d = int(c["dia_vencimento"])
        mapa_dias.setdefault(d, []).append(c)

    if fatura_cartao_dinamica > 0:
        mapa_dias.setdefault(DIA_VENCIMENTO_CARTAO, []).append({
            "id": "fatura_cartao_auto", "nome": "Fatura do cartão", "categoria": "Cartão de Crédito",
            "valor": fatura_cartao_dinamica, "status": "pago" if cartao_pago_neste_mes else "pendente", "dia_vencimento": DIA_VENCIMENTO_CARTAO
        })

    dias_semana_lbl = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    grid_html = "<div class='cal-grid'>"
    for d_lbl in dias_semana_lbl:
        grid_html += f"<div class='cal-head'>{d_lbl}</div>"

    for semana in semanas:
        for dia in semana:
            if dia == 0:
                grid_html += "<div class='cal-cell-empty'></div>"
            else:
                dt_atual = date(ano_contas, mes_contas_idx, dia)
                eh_hoje = dt_atual == hoje
                cls_hoje = " cal-day-hoje" if eh_hoje else ""
                grid_html += f"<div class='cal-cell{cls_hoje}'>"
                grid_html += f"<div class='cal-day-num'>{dia}</div>"

                contas_dia = mapa_dias.get(dia, [])
                for ct in contas_dia:
                    st_pago = ct.get("status") == "pago"
                    if st_pago:
                        cls_tag = "tag-pago"
                        icone_st = "✓"
                    elif dt_atual < hoje:
                        cls_tag = "tag-atraso"
                        icone_st = "!"
                    elif dt_atual == hoje:
                        cls_tag = "tag-hoje"
                        icone_st = "●"
                    else:
                        cls_tag = "tag-avencer"
                        icone_st = "○"

                    nome_cut = html.escape(ct["nome"][:16])
                    grid_html += f"<span class='cal-tag {cls_tag}' title='{html.escape(ct['nome'])}: {fmt_moeda(ct['valor'])}'>{icone_st} {nome_cut} ({fmt_moeda(ct['valor'], 0)})</span>"

                grid_html += "</div>"

    grid_html += "</div>"
    md(grid_html)

    # LISTAGEM
    secao(f"Contas de {nome_mes_contas}/{ano_contas}")

    if fatura_cartao_dinamica > 0:
        dt_venc_c = date(ano_contas, mes_contas_idx, DIA_VENCIMENTO_CARTAO)
        atrasada_c = (not cartao_pago_neste_mes) and (dt_venc_c < hoje)
        with st.container(border=True):
            c_d, c_i, c_v, c_ac, _e1, _e2 = st.columns([1.0, 2.2, 1.3, 1.4, 0.45, 0.45], vertical_alignment="center")
            c_d.markdown(f"<div class='cell-big'>Dia {DIA_VENCIMENTO_CARTAO}</div><div class='cell-l'>{dt_venc_c.strftime('%d/%m/%Y')}</div>", unsafe_allow_html=True)
            c_i.markdown(f"<div class='asset-tk'>Fatura do cartão de crédito <span class='chip chip-cartao'>Automático</span></div><div class='asset-sub'>Valor calculado a partir das compras de {nome_mes_contas}</div>", unsafe_allow_html=True)
            cor_v_c = "#34D399" if cartao_pago_neste_mes else ("#FB7185" if atrasada_c else "#4F46E5")
            st_badge = "<span class='badge-status status-alta'>Fatura paga</span>" if cartao_pago_neste_mes else ("<span class='badge-status status-atraso'>Fatura atrasada</span>" if atrasada_c else "<span class='badge-status status-neutro'>A vencer</span>")
            c_v.markdown(f"<span style='font-size:1.15rem;font-weight:900;color:{cor_v_c}'>{fmt_moeda(fatura_cartao_dinamica)}</span><br>{st_badge}", unsafe_allow_html=True)

            with c_ac:
                if cartao_pago_neste_mes:
                    if st.button("Reabrir fatura", key="reab_fat_card", width="stretch"):
                        definir_fatura_paga(chave_mes_contas, False)
                        salvar_dados(db)
                        st.toast("Fatura reaberta!")
                        st.rerun()
                else:
                    if st.button("Marcar fatura como paga", key="pag_fat_card", type="primary", width="stretch"):
                        definir_fatura_paga(chave_mes_contas, True)
                        salvar_dados(db)
                        st.toast("Fatura marcada como Paga!", icon="✅")
                        st.rerun()

    for c in contas_do_mes:
        pago = c.get("status") == "pago"
        dt_venc = date(ano_contas, mes_contas_idx, int(c["dia_vencimento"]))
        atrasada = (not pago) and (dt_venc < hoje)
        vence_hoje = (not pago) and (dt_venc == hoje)

        if pago:
            badge_st = "<span class='badge-status status-alta'>Pago</span>"
        elif atrasada:
            badge_st = "<span class='badge-status status-atraso'>Atrasada</span>"
        elif vence_hoje:
            badge_st = "<span class='badge-status status-alerta'>Vence hoje</span>"
        else:
            badge_st = "<span class='badge-status status-neutro'>A vencer</span>"

        with st.container(border=True):
            col_dia, col_info, col_val, col_acao, col_edit, col_del = st.columns([1.0, 2.2, 1.3, 1.4, 0.45, 0.45], vertical_alignment="center")
            with col_dia:
                md(f"""<div><div class='cell-big'>Dia {c['dia_vencimento']}</div>
                <div class='cell-l'>{dt_venc.strftime('%d/%m/%Y')}</div></div>""")

            with col_info:
                md(f"""<div><div class='asset-tk'>{html.escape(c['nome'])}</div>
                <div class='asset-sub'>{html.escape(c['categoria'])}</div></div>""")

            with col_val:
                cor_v = "#34D399" if pago else ("#FB7185" if atrasada else "#E8EBF4")
                md(f"""<div><div style='font-size:1.1rem;font-weight:800;color:{cor_v};font-variant-numeric:tabular-nums'>{fmt_moeda(c['valor'])}</div>
                <div>{badge_st}</div></div>""")

            with col_acao:
                if pago:
                    if st.button("Reabrir", key=f"reab_{c['id']}", width="stretch"):
                        definir_conta_paga(c, False)
                        salvar_dados(db)
                        st.toast(f"{c['nome']} reaberta.")
                        st.rerun()
                else:
                    if st.button("Marcar como paga", key=f"pag_{c['id']}", type="primary", width="stretch"):
                        definir_conta_paga(c, True)
                        salvar_dados(db)
                        st.toast(f"{c['nome']} paga: {fmt_moeda(c['valor'])} saiu do saldo da conta.", icon="✅")
                        st.rerun()

            with col_edit:
                with st.popover(":material/edit:", width="stretch", help="Editar conta"):
                    st.markdown("**Editar conta fixa**")
                    e_nome = st.text_input("Nome da conta", value=c["nome"], key=f"cf_n_{c['id']}")
                    _idx_cat_cf = LISTA_CATEGORIAS_CONTAS.index(c["categoria"]) if c.get("categoria") in LISTA_CATEGORIAS_CONTAS else 0
                    e_cat = st.selectbox("Categoria", LISTA_CATEGORIAS_CONTAS, index=_idx_cat_cf, key=f"cf_c_{c['id']}")
                    e_val = st.number_input("Valor (R$)", min_value=0.01, value=float(c["valor"]), step=10.0, key=f"cf_v_{c['id']}")
                    e_dia = st.number_input("Dia do vencimento", min_value=1, max_value=31, value=int(c["dia_vencimento"]), step=1, key=f"cf_d_{c['id']}")
                    e_prox = st.checkbox("Aplicar também aos meses seguintes", value=True, key=f"cf_p_{c['id']}",
                                         help="Atualiza as contas com o mesmo nome dos próximos meses.")
                    if st.button("Salvar alterações", key=f"cf_s_{c['id']}", type="primary", width="stretch"):
                        nome_antigo, mes_ref = c["nome"], c["mes_ano"]
                        novo_nome = e_nome.strip().title() or nome_antigo
                        for x in db["contas_fixas"]:
                            alvo = x["id"] == c["id"] or (e_prox and x["nome"] == nome_antigo and x["mes_ano"] > mes_ref)
                            if alvo:
                                a_x, m_x = int(x["mes_ano"][:4]), int(x["mes_ano"][5:7])
                                x["nome"] = novo_nome
                                x["categoria"] = e_cat
                                x["valor"] = float(e_val)
                                x["dia_vencimento"] = min(int(e_dia), calendar.monthrange(a_x, m_x)[1])
                        salvar_dados(db)
                        st.toast("Conta atualizada.", icon="✅")
                        st.rerun()

            with col_del:
                with st.popover(":material/delete:", width="stretch", help="Excluir conta"):
                    st.markdown("**Excluir esta conta?**")
                    ex_prox = st.checkbox("Excluir também dos meses seguintes", value=False, key=f"cf_xp_{c['id']}")
                    if st.button("Sim, excluir", key=f"del_cfix_{c['id']}", type="primary", width="stretch"):
                        nome_x, mes_x = c["nome"], c["mes_ano"]
                        db["contas_fixas"] = [x for x in db["contas_fixas"]
                                              if not (x["id"] == c["id"] or (ex_prox and x["nome"] == nome_x and x["mes_ano"] > mes_x))]
                        salvar_dados(db)
                        st.rerun()

# ==============================================================================
# TELA: MINHA CARTEIRA
# ==============================================================================
def pagina_carteira() -> None:
    """Tela: Minha Carteira."""
    hero("Minha Carteira", "Ações, FIIs, Cripto, Dólar e Caixinhas — com cotações em tempo real e Radar de Aportes da Bolsa.")

    md("""
    <style>
    /* Pílulas 100% arredondadas e segmented controls para as abas de Minha Carteira */
    [data-testid="stTabs"] {
      margin-top: 0.8rem !important;
    }
    [data-testid="stTabs"] [data-baseweb="tab-list"],
    div[data-baseweb="tab-list"],
    div[role="tablist"] {
      background: #EEF2F6 !important;
      border: 1px solid rgba(148,163,184,.12) !important;
      border-radius: 9999px !important;
      padding: 5px 6px !important;
      gap: 5px !important;
      box-shadow: inset 0 1px 2px rgba(15, 23, 42, 0.05) !important;
      margin-bottom: 2rem !important;
      display: inline-flex !important;
      width: auto !important;
      max-width: 100% !important;
      border-bottom: none !important;
    }
    [data-testid="stTabs"] [data-baseweb="tab-border"],
    [data-testid="stTabs"] [data-baseweb="tab-highlight"],
    div[data-baseweb="tab-border"],
    div[data-baseweb="tab-highlight"] {
      display: none !important;
      height: 0 !important;
      visibility: hidden !important;
    }
    [data-testid="stTabs"] button[data-baseweb="tab"],
    [data-testid="stTabs"] button[role="tab"],
    button[data-baseweb="tab"],
    button[role="tab"] {
      border-radius: 9999px !important;
      border: none !important;
      padding: 9px 20px !important;
      background: transparent !important;
      color: #8B93A7 !important;
      font-weight: 600 !important;
      height: auto !important;
      min-height: 38px !important;
      outline: none !important;
      transition: all 0.2s cubic-bezier(0.16, 1, 0.3, 1) !important;
    }
    [data-testid="stTabs"] button[data-baseweb="tab"]:hover,
    button[data-baseweb="tab"]:hover {
      background: rgba(255, 255, 255, 0.75) !important;
      color: #E8EBF4 !important;
      border-radius: 9999px !important;
    }
    [data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"],
    [data-testid="stTabs"] button[role="tab"][aria-selected="true"],
    [data-testid="stTabs"] [aria-selected="true"],
    button[data-baseweb="tab"][aria-selected="true"],
    button[role="tab"][aria-selected="true"] {
      background: linear-gradient(135deg, #7C3AED 0%, #5B21B6 100%) !important;
      color: #FFFFFF !important;
      font-weight: 800 !important;
      border-radius: 9999px !important;
      box-shadow: 0 4px 14px rgba(79,70,229, 0.35) !important;
      border: none !important;
    }
    [data-testid="stTabs"] button[data-baseweb="tab"][aria-selected="true"] *,
    [data-testid="stTabs"] [aria-selected="true"] * {
      color: #FFFFFF !important;
      font-weight: 800 !important;
    }
    </style>
    """)

    aba_invest, aba_radar, aba_alt, aba_caixinhas, aba_vendas = st.tabs([
        "📈  Ações, FIIs e Renda Fixa",
        "🎯  Radar da Bolsa",
        "🪙  Cripto & Dólar",
        "📦  Caixinhas",
        "📑  Histórico de Vendas"
    ])

    with aba_invest:
        df_t1 = df_ativos[~df_ativos["classe"].isin(CLASSES_ALT)]

        with st.expander("Adicionar ação, FII ou renda fixa", expanded=df_t1.empty):
            with st.form("form_novo_ativo", clear_on_submit=True):
                f1, f2, f3 = st.columns(3)
                ticker_in = f1.text_input("Código do Ativo (Ticker)", placeholder="Ex: PETR4, MXRF11, HGLG11").strip().upper()
                nome_in = f2.text_input("Nome da Empresa ou Fundo", placeholder="Ex: Petrobras, Maxi Renda").strip()
                classe_in = f3.selectbox("Classe do Investimento", CLASSES_BOLSA_FORM)

                f4, f5, f6 = st.columns(3)
                qtd_in = f4.number_input("Quantidade de Cotas que comprei", min_value=1, value=10, step=1)
                pm_in = f5.number_input("Preço que paguei por cota (R$)", min_value=0.01, value=10.00, step=0.50)
                atual_in = f6.number_input("Cotação Atual de Mercado (R$)", min_value=0.01, value=10.50, step=0.50)

                if st.form_submit_button("Salvar investimento", width="stretch", type="primary"):
                    if ticker_in:
                        preco_final = float(atual_in)
                        live = preco_por_chave(classe_in, ticker_in)
                        if live:
                            preco_final = live
                        somar_ou_adicionar_ativo({
                            "id": novo_id(), "ticker": ticker_in.upper(), "nome": nome_in if nome_in else ticker_in.upper(),
                            "classe": classe_in, "qtd": int(qtd_in), "pm": float(pm_in), "preco_atual": preco_final
                        })
                        salvar_dados(db)
                        st.toast(f"{ticker_in.upper()} salvo com sucesso!", icon="✅")
                        st.rerun()

        if df_t1.empty:
            vazio("Nenhum ativo cadastrado nesta classe. Use o botão acima para cadastrar.", "📈")
        else:
            _inv1 = float(df_t1["valor_investido"].sum())
            _atu1 = float(df_t1["valor_atual"].sum())
            _res1 = _atu1 - _inv1
            _pct1 = (_res1 / _inv1 * 100) if _inv1 > 0 else 0.0
            _cor1 = "#34D399" if _res1 >= 0 else "#FB7185"
            md(f"""
            <div class="stats">
              <div class="stat"><div class="stat-n">{fmt_moeda(_inv1)}</div><div class="stat-l">Total investido</div></div>
              <div class="stat"><div class="stat-n" style="color:#60A5FA">{fmt_moeda(_atu1)}</div><div class="stat-l">Valor atual</div></div>
              <div class="stat"><div class="stat-n" style="color:{_cor1}">{fmt_moeda(_res1)}</div><div class="stat-l">Resultado ({fmt_pct(_pct1)})</div></div>
            </div>
            """)
            col_s1, col_s2 = st.columns(2, gap="large")
            with col_s1:
                with st.container(border=True):
                    titulo_grafico("Alocação por classe", "Quanto cada classe representa da carteira")
                    _g = df_t1.groupby("classe")["valor_atual"].sum()
                    _g = _g[_g > 0].sort_values(ascending=False)
                    _rotg, _valg = list(_g.index), [float(v) for v in _g.values]
                    _corg = [CORES_CLASSE.get(r, "#8B93A7") for r in _rotg]
                    mostrar(fig_donut(_rotg, _valg, _corg, f"<b>{fmt_moeda(_atu1, 0)}</b>", ALTURA_CARD, legenda=True))
            with col_s2:
                with st.container(border=True):
                    titulo_grafico("Resultado por ativo", "Lucro ou prejuízo e rentabilidade")
                    mostrar(fig_resultado_ativos(df_t1))
            secao("Meus ativos")
            listar_ativos(df_t1)

    with aba_radar:
        secao("Radar de oportunidades de compra", "Acompanhe o que está barato e valendo a pena comprar hoje, nos ativos que você já possui e nas maiores oportunidades do mercado.")

        df_radar = df_ativos[df_ativos["classe"].isin(["Ações", "FIIs", "Internacional"])].copy()
        if not df_radar.empty:
            md("#### Na sua carteira: onde vale a pena baixar o preço médio?")
            df_radar["diff_pct"] = ((df_radar["preco_atual"] - df_radar["pm"]) / df_radar["pm"]) * 100
            df_radar = df_radar.sort_values(by="diff_pct", ascending=True)

            for _, row in df_radar.iterrows():
                diff = row["diff_pct"]
                pm = row["pm"]
                atual = row["preco_atual"]
                ticker = row["ticker"]
                nome = row["nome"]
                cl = row["classe"]

                if diff < -2.0:
                    badge_radar = f"<span class='badge-status status-alta'>Bom valor para comprar ({fmt_pct(diff)})</span>"
                    msg_radar = f"A cotação está <b>{fmt_pct(abs(diff))} mais barata</b> que o seu Preço Médio. Ótima oportunidade de comprar mais cotas e <b>baixar seu preço médio</b>!"
                    cor_borda = "#86EFAC"
                    bg_card = "rgba(16,185,129,.10)"
                elif -2.0 <= diff <= 3.0:
                    badge_radar = f"<span class='badge-status status-alerta'>Preço em linha ({fmt_pct(diff)})</span>"
                    msg_radar = "A cotação está praticamente idêntica ao que você pagou. Bom para aportes regulares."
                    cor_borda = "#FCD34D"
                    bg_card = "rgba(245,158,11,.10)"
                else:
                    badge_radar = f"<span class='badge-status status-neutro' style='background:rgba(59,130,246,.14);color:#93C5FD'>Valorizado ({fmt_pct(diff)})</span>"
                    msg_radar = f"O ativo já valorizou <b>{fmt_pct(diff)}</b> em relação ao que você pagou. Se quiser comprar mais, priorize ativos com desconto na carteira."
                    cor_borda = "#93C5FD"
                    bg_card = "rgba(59,130,246,.10)"

                with st.container():
                    md(f"""
                    <div style="background:{bg_card};border:1px solid {cor_borda};border-radius:16px;padding:16px 20px;margin-bottom:12px;box-shadow:0 1px 3px rgba(11,18,32,.05)">
                      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px">
                        <div>
                          <span style="font-size:1.15rem;font-weight:800;color:#E8EBF4">{html.escape(str(ticker))}</span>
                          <span style="font-size:.85rem;color:#A3ABBD;margin-left:6px">· {html.escape(str(nome))}</span>
                          {chip_classe(cl)}
                        </div>
                        <div>{badge_radar}</div>
                      </div>
                      <div style="display:flex;gap:34px;margin-top:12px;flex-wrap:wrap">
                        <div><span class="cell-l">SEU PREÇO MÉDIO</span><br><b style="font-size:1.05rem;color:#E8EBF4">{fmt_moeda(pm)}</b></div>
                        <div><span class="cell-l">COTAÇÃO AGORA (BOLSA)</span><br><b style="font-size:1.05rem;color:#60A5FA">{fmt_moeda(atual)}</b></div>
                        <div><span class="cell-l">VOCÊ TEM</span><br><b style="font-size:1.05rem;color:#E8EBF4">{int(row['qtd'])} cotas</b></div>
                      </div>
                      <div style="font-size:.86rem;color:#B4BBCC;margin-top:12px;padding-top:10px;border-top:1px dashed rgba(148,163,184,.18);line-height:1.5">
                        💡 {msg_radar}
                      </div>
                    </div>
                    """)

        st.divider()
        secao("Oportunidades do mercado aberto", "Ativos monitorados pelo mercado com preços atraentes ou altos pagamentos de dividendos.")

        aba_m1, aba_m2, aba_m3, aba_m4 = st.tabs([
            "🏢  Fundos Imobiliários",
            "🏛️  Ações da B3",
            "💵  Dólar & Exterior",
            "₿  Criptoativos"
        ])

        fii_mercado = [
            {"ticker": "MXRF11", "nome": "Maxi Renda FII", "classe": "FIIs", "preco_ref": 10.15, "motivo": "Maior número de cotistas da B3. Dividendos mensais consistentes (Yield ~11.5% a.a.).", "destaque": "💎 Queridinho dos Dividendos"},
            {"ticker": "HGLG11", "nome": "CSHG Logística", "classe": "FIIs", "preco_ref": 160.50, "motivo": "Líder em galpões logísticos de alto padrão (AAA). Inquilinos de grande porte e vacância muito baixa.", "destaque": "🏢 Tijolo / Logística Premium"},
            {"ticker": "XPML11", "nome": "XP Malls FII", "classe": "FIIs", "preco_ref": 112.00, "motivo": "Portfólio com os melhores shoppings do Brasil (Catarina Fashion, Cidade Jardim, etc.). Alta resiliência.", "destaque": "🛍️ Shoppings Consolidados"},
            {"ticker": "BTLG11", "nome": "BTG Pactual Logística", "classe": "FIIs", "preco_ref": 100.80, "motivo": "Excelente gestão ativa e galpões próximos dos maiores centros de consumo de SP.", "destaque": "📦 Galpões Estratégicos"},
            {"ticker": "KNCR11", "nome": "Kinea Rendimentos", "classe": "FIIs", "preco_ref": 103.50, "motivo": "Fundo de papel indexado 100% ao CDI. Protege seu capital e paga dividendos altos quando os juros estão altos.", "destaque": "🛡️ Proteção Indexada ao CDI"}
        ]

        acoes_mercado = [
            {"ticker": "BBAS3", "nome": "Banco do Brasil", "classe": "Ações", "preco_ref": 27.50, "motivo": "Bancão muito lucrativo negociando com múltiplos baixos (P/L e P/VP com desconto histórico). Dividendos elevados.", "destaque": "💰 Bancão Barato / Dividendos"},
            {"ticker": "PETR4", "nome": "Petrobras PN", "classe": "Ações", "preco_ref": 36.80, "motivo": "Geração de caixa massiva no pré-sal e distribuição frequente de dividendos expressivos.", "destaque": "⛽ Dividendos Massivos"},
            {"ticker": "VALE3", "nome": "Vale", "classe": "Ações", "preco_ref": 62.00, "motivo": "Líder global em minério de ferro. Negociando em patamares atrativos de entrada com receita forte em dólar.", "destaque": "⛏️ Exportadora Global"},
            {"ticker": "ITUB4", "nome": "Itaú Unibanco", "classe": "Ações", "preco_ref": 34.00, "motivo": "Maior banco privado da América Latina. Crescimento contínuo de lucro e rentabilidade (ROE) impecável.", "destaque": "🏛️ Máxima Solidez e Lucro"},
            {"ticker": "TAEE11", "nome": "Taesa Transmissão", "classe": "Ações", "preco_ref": 35.50, "motivo": "Receita previsível corrigida por inflação (IPCA/IGP-M). Modelo de negócios seguro para quem busca renda passiva.", "destaque": "⚡ Energia Perene / Renda Passiva"}
        ]

        moedas_mercado = [
            {"ticker": "USD", "nome": "Dólar Comercial", "classe": "Dólar", "preco_ref": 5.45, "motivo": "Moeda de reserva mundial. Comprar dólar fracionado para conta Nomad protege seu patrimônio contra a desvalorização do Real.", "destaque": "💵 Proteção Cambial Nomad"},
            {"ticker": "IVVB11", "nome": "iShares S&P 500", "classe": "Internacional", "preco_ref": 320.00, "motivo": "ETF negociado na B3 que investe nas 500 maiores empresas dos Estados Unidos (Apple, Microsoft, Google, etc.).", "destaque": "🌐 Top 500 Empresas dos EUA"}
        ]

        criptos_mercado = [
            {"ticker": "BTC", "nome": "Bitcoin", "classe": "Cripto", "preco_ref": 380000.0, "motivo": "Ativo mais escasso do mundo com limite de 21 milhões de moedas. Excelente para aportes mensais de longo prazo.", "destaque": "₿ Reserva de Valor Digital"},
            {"ticker": "SOL", "nome": "Solana", "classe": "Cripto", "preco_ref": 950.0, "motivo": "Blockchain ultrarrápida com crescimento exponencial em finanças descentralizadas e aplicações.", "destaque": "⚡ Alta Velocidade e Adoção"},
            {"ticker": "ETH", "nome": "Ethereum", "classe": "Cripto", "preco_ref": 15000.0, "motivo": "A maior plataforma de contratos inteligentes e tokenização do mercado cripto.", "destaque": "🌐 Líder em Contratos Inteligentes"}
        ]

        def _render_lista_radar(itens):
            for op in itens:
                live_p = preco_por_chave(op["classe"], op["ticker"])
                preco_exibir = live_p if live_p else op["preco_ref"]
                casas_p = 4 if op["classe"] == "Dólar" else 2
                cor_op = CORES_CLASSE.get(op["classe"], "#60A5FA")

                with st.container(border=True):
                    c_r1, c_r2, c_r3 = st.columns([2.5, 1.2, 1], vertical_alignment="center")
                    with c_r1:
                        md(f"""<div class="asset" style="align-items:flex-start"><div class="avatar" style="background:{cor_op}1A;color:{cor_op}">{op['ticker'][:3]}</div>
                        <div><div class="asset-tk">{op['ticker']} <span style='font-size:.85rem;color:#A3ABBD;font-weight:500'>· {op['nome']}</span> <span class='badge-status status-alta'>{op['destaque']}</span></div>
                        <div style='font-size:.83rem;color:#A3ABBD;margin-top:4px;line-height:1.5'>{op['motivo']}</div></div></div>""")

                    with c_r2:
                        md(f"<div><span class='cell-l'>COTAÇÃO ESTIMADA</span><br><b style='font-size:1.15rem;color:#60A5FA;font-variant-numeric:tabular-nums'>{fmt_moeda(preco_exibir, casas_p)}</b></div>")

                    with c_r3:
                        with st.popover("Adicionar", width="stretch"):
                            st.markdown(f"**Registrar {op['ticker']}**")
                            q_add = st.number_input("Quantidade comprada", min_value=0.0001, value=10.0 if op["classe"] in ("Ações", "FIIs") else 1.0, key=f"q_rd_{op['ticker']}")
                            p_add = st.number_input("Preço pago (R$)", min_value=0.01, value=float(preco_exibir), key=f"p_rd_{op['ticker']}")
                            if st.button("Confirmar Compra", key=f"btn_rd_{op['ticker']}", type="primary", width="stretch"):
                                somar_ou_adicionar_ativo({
                                    "id": novo_id(), "ticker": op["ticker"], "nome": op["nome"], "classe": op["classe"],
                                    "qtd": float(q_add), "pm": float(p_add), "preco_atual": float(preco_exibir),
                                    "data_compra": hoje_br().strftime("%Y-%m-%d")
                                })
                                salvar_dados(db)
                                st.toast(f"{op['ticker']} adicionado à sua carteira com sucesso!", icon="✅")
                                st.rerun()

        with aba_m1:
            _render_lista_radar(fii_mercado)
        with aba_m2:
            _render_lista_radar(acoes_mercado)
        with aba_m3:
            _render_lista_radar(moedas_mercado)
        with aba_m4:
            _render_lista_radar(criptos_mercado)

    with aba_alt:
        df_alt = df_ativos[df_ativos["classe"].isin(CLASSES_ALT)]

        inv_alt = float(df_alt["valor_investido"].sum()) if not df_alt.empty else 0.0
        atu_alt = float(df_alt["valor_atual"].sum()) if not df_alt.empty else 0.0
        luc_alt = atu_alt - inv_alt
        pct_alt = (luc_alt / inv_alt * 100) if inv_alt > 0 else 0.0
        cor_alt = "#34D399" if luc_alt >= 0 else "#FB7185"

        md(f"""
        <div class="stats">
          <div class="stat"><div class="stat-n" style="color:#E8EBF4">{fmt_moeda(inv_alt)}</div><div class="stat-l">Total que investi (Cripto + Dólar)</div></div>
          <div class="stat"><div class="stat-n" style="color:#60A5FA">{fmt_moeda(atu_alt)}</div><div class="stat-l">Valor hoje (tempo real)</div></div>
          <div class="stat"><div class="stat-n" style="color:{cor_alt}">{fmt_moeda(luc_alt)}</div><div class="stat-l">Lucro / prejuízo</div></div>
          <div class="stat"><div class="stat-n" style="color:{cor_alt}">{fmt_pct(pct_alt)}</div><div class="stat-l">Rentabilidade</div></div>
        </div>
        """)

        df_usd = df_ativos[df_ativos["classe"] == "Dólar"]
        if not df_usd.empty:
            usd_total = float(df_usd["qtd"].sum())
            inv_usd = float(df_usd["valor_investido"].sum())
            cot_media = inv_usd / usd_total if usd_total > 0 else 0.0
            q_usd = cotacao_dolar()
            cot_agora = float(q_usd["preco"]) if q_usd else float(df_usd["preco_atual"].iloc[0])
            res_usd = usd_total * cot_agora - inv_usd
            cor_usd = "#34D399" if res_usd >= 0 else "#FB7185"
            md(f"""
            <div class="exec-hero-card" style="margin-bottom:1.5rem;border-left:5px solid #0891B2 !important">
              <div class="ehc-main">
                <div class="ehc-eyebrow">
                  <span class="live-dot"></span>
                  <span>CONTA INTERNACIONAL NOMAD</span>
                </div>
                <div class="ehc-big-num" style="color:#FFFFFF">US$ {fmt_num(usd_total)}</div>
                <div class="ehc-label">SALDO TOTAL EM DÓLAR AMERICANO</div>
                <div class="ehc-sub">Patrimônio dolarizado protegido contra a desvalorização cambial.</div>
              </div>
              <div class="ehc-metrics">
                <div class="ehc-tile">
                  <span class="ehc-tile-l">Cotação Média</span>
                  <span class="ehc-tile-v" style="color:#A5B4FC">{fmt_moeda(cot_media, 4)}</span>
                  <span class="ehc-tile-s">Preço médio pago</span>
                </div>
                <div class="ehc-tile">
                  <span class="ehc-tile-l">Cotação Agora</span>
                  <span class="ehc-tile-v" style="color:#38BDF8">{fmt_moeda(cot_agora, 4)}</span>
                  <span class="ehc-tile-s">Mercado ao vivo</span>
                </div>
                <div class="ehc-tile">
                  <span class="ehc-tile-l">Resultado Câmbio</span>
                  <span class="ehc-tile-v" style="color:{'#34D399' if res_usd>=0 else '#F87171'}">{fmt_moeda(res_usd)}</span>
                  <span class="ehc-tile-s">Lucro / perda cambial</span>
                </div>
              </div>
            </div>
            """)

        with st.expander("Registrar compra de criptomoeda (Bitcoin, Solana...)", expanded=df_alt.empty):
            with st.form("form_nova_cripto", clear_on_submit=True):
                k1, k2, k3 = st.columns(3)
                moeda_sel = k1.selectbox("Criptomoeda", ["BTC", "SOL", "XRP", "LTC", "DOGE", "USDT", "USDC", "ADA", "BNB", "Outra"])
                outra_moeda = k2.text_input("Se escolheu 'Outra', digite o código", placeholder="Ex: AVAX").strip().upper()
                qtd_cripto = k3.number_input("Quantidade comprada", min_value=0.00000001, value=0.00100000, step=0.0001, format="%.8f")

                k4, k5, k6 = st.columns(3)
                total_pago_cripto = k4.number_input("Total pago na compra (R$)", min_value=0.0, value=500.0, step=50.0)
                preco_un_cripto = k5.number_input("OU preço por unidade (R$)", min_value=0.0, value=0.0, step=1000.0)
                data_cripto = k6.date_input("Data da compra", value=hoje_br(), format="DD/MM/YYYY", key="dt_cripto")

                corretora_cripto = st.text_input("Corretora / Exchange", placeholder="Ex: Binance, Mercado Bitcoin, Nomad").strip()

                if st.form_submit_button("Salvar criptomoeda", width="stretch", type="primary"):
                    tick_c = outra_moeda if moeda_sel == "Outra" else moeda_sel
                    if not tick_c:
                        st.error("Informe o código da criptomoeda.")
                    else:
                        pm_c = float(preco_un_cripto) if preco_un_cripto > 0 else (float(total_pago_cripto) / float(qtd_cripto) if total_pago_cripto > 0 else 0.0)
                        if pm_c <= 0:
                            st.error("Informe o total pago ou o preço por unidade.")
                        else:
                            live = preco_por_chave("Cripto", tick_c)
                            somar_ou_adicionar_ativo({
                                "id": novo_id(), "ticker": tick_c, "nome": CRIPTO_NOMES.get(tick_c, tick_c),
                                "classe": "Cripto", "qtd": float(qtd_cripto), "pm": float(pm_c),
                                "preco_atual": float(live) if live else float(pm_c),
                                "data_compra": data_cripto.strftime("%Y-%m-%d"),
                                "corretora": corretora_cripto
                            })
                            salvar_dados(db)
                            st.toast(f"{tick_c} registrado!", icon="🪙")
                            st.rerun()

        cot_inicial = cotacao_dolar()
        cot_default = float(cot_inicial["preco"]) if cot_inicial else 5.00
        with st.expander("Registrar compra de dólar (Nomad)", expanded=False):
            with st.form("form_novo_dolar", clear_on_submit=True):
                u1, u2, u3 = st.columns(3)
                usd_comprado = u1.number_input("Quantos dólares comprei (US$)", min_value=0.01, value=100.00, step=10.0)
                cot_compra = u2.number_input("Cotação do dólar na compra (R$)", min_value=0.01, value=round(cot_default, 4), step=0.01, format="%.4f")
                taxas_usd = u3.number_input("Taxas / IOF pagos (R$)", min_value=0.0, value=0.0, step=1.0)

                u4, u5 = st.columns(2)
                data_usd = u4.date_input("Data da compra", value=hoje_br(), format="DD/MM/YYYY", key="dt_usd")
                corretora_usd = u5.text_input("Onde comprou", value="Nomad").strip()

                if st.form_submit_button("Salvar compra de dólar", width="stretch", type="primary"):
                    pm_usd = (float(usd_comprado) * float(cot_compra) + float(taxas_usd)) / float(usd_comprado)
                    live = cotacao_dolar()
                    somar_ou_adicionar_ativo({
                        "id": novo_id(), "ticker": "USD", "nome": "Dólar Americano",
                        "classe": "Dólar", "qtd": float(usd_comprado), "pm": float(pm_usd),
                        "preco_atual": float(live["preco"]) if live else float(cot_compra),
                        "data_compra": data_usd.strftime("%Y-%m-%d"),
                        "corretora": corretora_usd
                    })
                    salvar_dados(db)
                    st.toast("Compra de dólar registrada!", icon="💵")
                    st.rerun()

        if df_alt.empty:
            vazio("Nenhuma cripto ou dólar registrado.", "₿")
        else:
            listar_ativos(df_alt)

    with aba_caixinhas:
        hoje = hoje_br()
        movs_todas = db.get("caixinhas_mov", [])
        cdi_anual_oficial = obter_taxa_cdi()
        cdi_diario_oficial = obter_cdi_diario(cdi_anual_oficial)

        md(f"""
        <div class="exec-hero-card status-positivo" style="margin-bottom:1.5rem">
          <div class="ehc-main">
            <div class="ehc-eyebrow">
              <span class="ehc-status-dot"></span>
              <span>RESERVA E POUPANÇA PATRIMONIAL</span>
            </div>
            <div class="ehc-big-num">{fmt_moeda(total_em_caixinhas)}</div>
            <div class="ehc-label">TOTAL GUARDADO EM CAIXINHAS</div>
            <div class="ehc-sub">Rendimento automático atrelado ao CDI Oficial ({cdi_anual_oficial:.2f}% a.a.). A porcentagem do CDI é definida manualmente por você para cada caixinha.</div>
          </div>
          <div class="ehc-metrics">
            <div class="ehc-tile">
              <span class="ehc-tile-l">CDI Oficial Hoje</span>
              <span class="ehc-tile-v" style="color:#A5B4FC">{cdi_anual_oficial:.2f}%</span>
              <span class="ehc-tile-s">Taxa anual B3 / Bacen</span>
            </div>
            <div class="ehc-tile">
              <span class="ehc-tile-l">CDI Diário B3</span>
              <span class="ehc-tile-v" style="color:#A7F3D0">~{cdi_diario_oficial*100:.4f}%</span>
              <span class="ehc-tile-s">Taxa por dia útil</span>
            </div>
            <div class="ehc-tile">
              <span class="ehc-tile-l">Caixinhas Ativas</span>
              <span class="ehc-tile-v" style="color:#CBD5E1">{len(caixinhas_lista)}</span>
              <span class="ehc-tile-s">Metas em andamento</span>
            </div>
          </div>
        </div>
        """)

        # Botão para calcular e sincronizar rendimento diário de todas as caixinhas
        c_sync1, c_sync2 = st.columns([3, 1], vertical_alignment="center")
        with c_sync1:
            md("<div style='font-size:.88rem;color:#A3ABBD'><b>Atualização Automática do CDI:</b> Acumula o rendimento diário por dias úteis no saldo da sua Caixinha conforme o percentual que você definiu.</div>")
        with c_sync2:
            if st.button("⚡ Atualizar Rendimentos CDI", type="primary", width="stretch", help="Calcula e soma os rendimentos dos dias úteis decorridos"):
                qtd_at, tot_rend_novo = atualizar_rendimentos_caixinhas_cdi(salvar=True)
                if qtd_at > 0:
                    st.toast(f"{qtd_at} caixinha(s) atualizada(s)! +{fmt_moeda(tot_rend_novo)} de rendimento CDI somados ao saldo.", icon="📈")
                else:
                    st.toast("Suas Caixinhas já estão com os rendimentos do CDI atualizados até a data de hoje!", icon="✅")
                st.rerun()

        with st.expander("Criar nova caixinha"):
            with st.form("form_nova_caixinha", clear_on_submit=True):
                cx1, cx2 = st.columns(2)
                nome_cx = cx1.text_input("Nome da Caixinha", placeholder="Ex: Reserva de Emergência, Viagem, Metas").strip()
                banco_cx = cx2.text_input("Banco ou onde está guardado", placeholder="Ex: Nubank, Banco Inter, C6 Bank", value="Nubank").strip()

                cx3, cx4, cx5 = st.columns(3)
                saldo_inicial_cx = cx3.number_input("Valor guardado inicialmente (R$)", min_value=0.01, value=500.0, step=50.0)
                rendimento_cx = cx4.number_input("Rendimento inicial acumulado (R$)", min_value=0.0, value=0.0, step=10.0)
                pct_cdi_in = cx5.number_input("% do CDI contratado", min_value=1.0, max_value=500.0, value=100.0, step=5.0, help="Informe a porcentagem do CDI desta caixinha manualmente (ex: 100%, 110%, 120%, 150%).")
                inicial_da_conta = st.checkbox("O valor inicial saiu do saldo da conta", value=True,
                                               help="Desmarque se esse dinheiro já estava guardado em outro lugar.")

                if st.form_submit_button("Criar caixinha", width="stretch", type="primary"):
                    if nome_cx:
                        novo_cx_id = novo_id()
                        hoje_s = hoje_br().strftime("%Y-%m-%d")
                        db.setdefault("caixinhas", []).append({
                            "id": novo_cx_id, "nome": nome_cx.title(), "banco": banco_cx.title() if banco_cx else "Nubank",
                            "saldo": float(saldo_inicial_cx) + float(rendimento_cx), "guardado_inicial": float(saldo_inicial_cx),
                            "rendimento": float(rendimento_cx), "percentual_cdi": float(pct_cdi_in),
                            "data_criacao": hoje_s, "data_ultimo_rendimento": hoje_s
                        })
                        registrar_mov_caixinha(novo_cx_id, "entrada", saldo_inicial_cx, hoje_s, "Valor inicial", conta=inicial_da_conta)
                        if rendimento_cx > 0:
                            registrar_mov_caixinha(novo_cx_id, "rendimento", rendimento_cx, hoje_s, "Rendimento acumulado inicial")
                        salvar_dados(db)
                        st.toast(f"Caixinha '{nome_cx.title()}' criada a {pct_cdi_in:.0f}% do CDI!", icon="📦")
                        st.rerun()

        if not caixinhas_lista:
            vazio("Nenhuma caixinha criada ainda. Crie sua primeira caixinha no botão acima!", "📦")
        else:
            for cx in caixinhas_lista:
                saldo_cx = float(cx.get("saldo", 0.0))
                pct_cx = float(cx.get("percentual_cdi", 100.0))
                taxa_anual_cx = cdi_anual_oficial * (pct_cx / 100.0)
                m_cx = [m for m in movs_todas if m["caixinha_id"] == cx["id"]]
                tot_g = sum(float(m["valor"]) for m in m_cx if m["tipo"] == "entrada")
                tot_r = sum(float(m["valor"]) for m in m_cx if m["tipo"] == "saida")
                tot_rend = sum(float(m["valor"]) for m in m_cx if m["tipo"] == "rendimento")

                # Dias corridos para cálculo de alíquota do IR e IOF
                dt_cria_str = cx.get("data_criacao") or hoje.strftime("%Y-%m-%d")
                try:
                    dt_cria_obj = datetime.strptime(dt_cria_str, "%Y-%m-%d").date()
                except Exception:
                    dt_cria_obj = hoje
                dias_corridos_cx = max(1, (hoje - dt_cria_obj).days)

                # Cálculo de impostos sobre o rendimento bruto acumulado
                impostos_info = calcular_impostos_renda_fixa(tot_rend, dias_corridos_cx)
                rend_liq_acum = impostos_info["liquido"]
                saldo_liq_est = (saldo_cx - tot_rend) + tot_rend - impostos_info["ir"] - impostos_info["iof"]

                # Rendimento diário e mensal estimado com o saldo atual
                r_dia_cx = cdi_diario_oficial * (pct_cx / 100.0)
                ganho_dia_est = saldo_cx * r_dia_cx
                ganho_mes_est = saldo_cx * (((1.0 + r_dia_cx) ** 21) - 1.0)

                with st.container(border=True):
                    col_card, col_acoes_cx = st.columns([3.4, 2.2], vertical_alignment="center")

                    with col_card:
                        md(f"""
                        <div>
                          <div class="asset-tk">
                            📦 {html.escape(cx['nome'])} 
                            <span class="chip chip-caixinhas">{html.escape(cx.get('banco', 'Nubank'))}</span>
                            <span class="chip" style="background:rgba(139,92,246,.14);color:#C4B5FD;border:1px solid rgba(139,92,246,.35);font-weight:700">⚡ {pct_cx:.0f}% do CDI ({taxa_anual_cx:.2f}% a.a.)</span>
                          </div>
                          <div style="font-size:1.7rem;font-weight:900;color:#34D399;margin:4px 0;letter-spacing:-.03em;font-variant-numeric:tabular-nums">{fmt_moeda(saldo_cx)}</div>
                          <div style="display:flex;gap:18px;font-size:.8rem;color:#A3ABBD;flex-wrap:wrap;margin-bottom:6px">
                            <span>⬆️ Guardei: <b>{fmt_moeda(tot_g)}</b></span>
                            <span>⬇️ Retirei: <b>{fmt_moeda(tot_r)}</b></span>
                            <span>📈 Rendimento Bruto: <b style="color:#34D399">+{fmt_moeda(tot_rend)}</b></span>
                          </div>
                          <div style="display:flex;gap:14px;font-size:.76rem;color:#8B93A7;flex-wrap:wrap;background:#0F1424;padding:6px 10px;border-radius:8px;border:1px solid rgba(148,163,184,.12)">
                            <span>🏛️ IR ({impostos_info['aliquota_ir']:.1f}%): <b>-{fmt_moeda(impostos_info['ir'])}</b></span>
                            <span>📉 IOF: <b>-{fmt_moeda(impostos_info['iof'])}</b></span>
                            <span>💵 Líquido: <b style="color:#A78BFA">+{fmt_moeda(rend_liq_acum)}</b></span>
                            <span>📊 Saldo Líquido: <b>{fmt_moeda(saldo_liq_est)}</b></span>
                            <span>⚡ Rende hoje: <b>+{fmt_moeda(ganho_dia_est)}/dia útil</b> (~{fmt_moeda(ganho_mes_est)}/mês)</span>
                          </div>
                        </div>
                        """)

                    with col_acoes_cx:
                        c_guardar, c_retirar, c_editar_cx, c_del_cx = st.columns(4)

                        with c_guardar:
                            with st.popover(":material/add:", width="stretch", help="Guardar dinheiro"):
                                st.markdown(f"**Guardar na caixinha {cx['nome']}**")
                                tipo_g = st.radio("Tipo", ["Depósito", "Rendimento"], horizontal=True, key=f"tipo_g_{cx['id']}")
                                val_guardar = st.number_input("Valor (R$)", min_value=0.01, value=100.0, step=50.0, key=f"g_cx_{cx['id']}")
                                dt_g = st.date_input("Data", value=hoje_br(), format="DD/MM/YYYY", key=f"dt_g_{cx['id']}")
                                obs_g = st.text_input("Observação (opcional)", key=f"obs_g_{cx['id']}")
                                da_conta_g = st.checkbox("Saiu do saldo da conta", value=True, key=f"conta_g_{cx['id']}",
                                                         help="Desmarque se o dinheiro veio de fora da conta (ex.: dinheiro em mãos).") if tipo_g == "Depósito" else False
                                if st.button("Confirmar Entrada", key=f"btn_g_cx_{cx['id']}", type="primary", width="stretch"):
                                    # rende o saldo antigo até hoje ANTES do depósito (o dinheiro novo não rende retroativo)
                                    atualizar_rendimentos_caixinhas_cdi(salvar=False)
                                    cx["data_ultimo_rendimento"] = hoje_br().strftime("%Y-%m-%d")
                                    cx["saldo"] = float(cx.get("saldo", 0.0)) + float(val_guardar)
                                    if tipo_g == "Rendimento":
                                        cx["rendimento"] = float(cx.get("rendimento", 0.0)) + float(val_guardar)
                                    registrar_mov_caixinha(cx["id"], "rendimento" if tipo_g == "Rendimento" else "entrada", val_guardar, dt_g.strftime("%Y-%m-%d"), obs_g.strip(), conta=bool(da_conta_g))
                                    salvar_dados(db)
                                    st.toast(f"{fmt_moeda(val_guardar)} guardados em {cx['nome']}!", icon="💰")
                                    st.rerun()

                        with c_retirar:
                            with st.popover(":material/remove:", width="stretch", help="Retirar dinheiro"):
                                st.markdown(f"**Retirar da caixinha {cx['nome']}**")
                                val_retirar = st.number_input("Valor (R$)", min_value=0.01, max_value=max(0.01, saldo_cx), value=min(100.0, max(0.01, saldo_cx)), step=50.0, key=f"r_cx_{cx['id']}")
                                dt_r = st.date_input("Data", value=hoje_br(), format="DD/MM/YYYY", key=f"dt_r_{cx['id']}")
                                obs_r = st.text_input("Motivo (opcional)", key=f"obs_r_{cx['id']}")
                                para_conta_r = st.checkbox("Voltou para o saldo da conta", value=True, key=f"conta_r_{cx['id']}",
                                                           help="Desmarque se o dinheiro foi sacado ou usado direto da caixinha.")
                                if st.button("Confirmar Saída", key=f"btn_r_cx_{cx['id']}", type="primary", width="stretch"):
                                    atualizar_rendimentos_caixinhas_cdi(salvar=False)
                                    cx["data_ultimo_rendimento"] = hoje_br().strftime("%Y-%m-%d")
                                    cx["saldo"] = max(0.0, float(cx.get("saldo", 0.0)) - float(val_retirar))
                                    registrar_mov_caixinha(cx["id"], "saida", val_retirar, dt_r.strftime("%Y-%m-%d"), obs_r.strip(), conta=bool(para_conta_r))
                                    salvar_dados(db)
                                    st.toast(f"{fmt_moeda(val_retirar)} retirados de {cx['nome']}!", icon="💸")
                                    st.rerun()

                        with c_editar_cx:
                            with st.popover(":material/edit:", width="stretch", help="Editar"):
                                ed_nom_cx = st.text_input("Nome da Caixinha", value=cx["nome"], key=f"ed_nom_cx_{cx['id']}")
                                ed_bco_cx = st.text_input("Banco", value=cx.get("banco", "Nubank"), key=f"ed_bco_cx_{cx['id']}")
                                ed_sal_cx = st.number_input("Saldo atual (R$)", value=float(cx.get("saldo", 0.0)), key=f"ed_sal_cx_{cx['id']}")
                                ed_pct_cx = st.number_input("% do CDI", min_value=10.0, max_value=500.0, value=float(cx.get("percentual_cdi", 150.0)), step=10.0, key=f"ed_pct_cx_{cx['id']}")
                                if st.button("Salvar Edição", key=f"btn_e_cx_{cx['id']}", type="primary", width="stretch"):
                                    diff = float(ed_sal_cx) - float(cx.get("saldo", 0.0))
                                    if abs(diff) > 0.005:
                                        registrar_mov_caixinha(cx["id"], "entrada" if diff > 0 else "saida", abs(diff), hoje_br().strftime("%Y-%m-%d"), "Ajuste manual")
                                    cx["nome"] = ed_nom_cx.title()
                                    cx["banco"] = ed_bco_cx.title()
                                    cx["saldo"] = float(ed_sal_cx)
                                    cx["percentual_cdi"] = float(ed_pct_cx)
                                    salvar_dados(db)
                                    st.toast("Caixinha atualizada!")
                                    st.rerun()

                        with c_del_cx:
                            if st.button(":material/delete:", key=f"del_cx_{cx['id']}", help="Excluir caixinha"):
                                db["caixinhas"] = [x for x in db["caixinhas"] if x["id"] != cx["id"]]
                                db["caixinhas_mov"] = [m for m in db["caixinhas_mov"] if m["caixinha_id"] != cx["id"]]
                                salvar_dados(db)
                                st.rerun()

            # Simulador interativo de rendimento CDI futuro
            with st.expander("🧮 Simulador de Rendimento da Caixinha conforme o CDI"):
                st.markdown(f"Simule quanto seu dinheiro rende calculando capitalização diária por dias úteis com base no CDI Oficial ({cdi_anual_oficial:.2f}% a.a.) e no percentual do CDI que você definir abaixo.")
                sim_c1, sim_c2 = st.columns(2)
                sim_valor = sim_c1.number_input("Valor a simular (R$)", min_value=10.0, value=5000.0, step=500.0, key="sim_val_cdi")
                sim_pct = sim_c2.number_input("Percentual do CDI (%)", min_value=1.0, max_value=500.0, value=100.0, step=5.0, key="sim_pct_cdi")

                periodos_sim = [
                    ("1 Dia Útil", 1, 1),
                    ("1 Mês (21 dias úteis)", 21, 30),
                    ("6 Meses (126 dias úteis)", 126, 180),
                    ("1 Ano (252 dias úteis)", 252, 365),
                    ("2 Anos (504 dias úteis)", 504, 730),
                ]
                linhas_sim = []
                for rot_p, d_u, d_c in periodos_sim:
                    calc_sim = calcular_rendimento_caixinha(sim_valor, sim_pct, d_u, d_c, cdi_anual_oficial)
                    linhas_sim.append({
                        "Período": rot_p,
                        "Dias Úteis": d_u,
                        "Rendimento Bruto": fmt_moeda(calc_sim["rendimento_bruto"]),
                        "Alíquota IR": f"{calc_sim['aliquota_ir']:.1f}%",
                        "Imposto de Renda": f"-{fmt_moeda(calc_sim['ir'])}",
                        "IOF": f"-{fmt_moeda(calc_sim['iof'])}" if calc_sim['iof'] > 0 else "Isento",
                        "Rendimento Líquido": f"+{fmt_moeda(calc_sim['rendimento_liquido'])}",
                        "Saldo Final Líquido": fmt_moeda(calc_sim["saldo_liquido"])
                    })
                st.dataframe(pd.DataFrame(linhas_sim), width="stretch", hide_index=True)
                md(f"""
                <div class="insight" style="font-size:.82rem;margin-top:.6rem">
                  <div>
                    <b>Metodologia B3 / BACEN:</b> Rendimento diário = <code>(1 + CDI/100)^(1/252) - 1</code> multiplicado por <code>{sim_pct/100:.2f}</code>.
                    O rendimento acumula por dias úteis. Imposto de Renda segue a tabela regressiva legal de Renda Fixa (22,5% até 6 meses, 20% até 1 ano, 17,5% até 2 anos e 15% acima de 2 anos).
                  </div>
                </div>
                """)

    with aba_vendas:
        lista_vendas = db.get("vendas", [])
        if not lista_vendas:
            vazio("Nenhuma venda de ativos registrada ainda.", "💸")
        else:
            for v in reversed(lista_vendas):
                lucro_v = v["lucro_reais"]
                tag_v = f"<span class='badge-status {'status-alta' if lucro_v>=0 else 'status-baixa'}'>{'Lucro' if lucro_v>=0 else 'Prejuízo'} · {fmt_moeda(lucro_v)}</span>"
                with st.container(border=True):
                    cv1, cv2, cv3, cv4 = st.columns([1.5, 1.2, 1.3, 0.4], vertical_alignment="center")
                    cv1.markdown(f"<div class='asset-tk'>{html.escape(str(v['ticker']))}</div><div class='asset-sub'>{fmt_num_limpo(v['qtd'])} un. · Venda em {datetime.strptime(v['data'], '%Y-%m-%d').strftime('%d/%m/%Y')}</div>", unsafe_allow_html=True)
                    cv2.markdown(f"<div class='cell-l'>Total recebido</div><div class='cell-big'>{fmt_moeda(v['total_recebido'])}</div>", unsafe_allow_html=True)
                    cv3.markdown(tag_v, unsafe_allow_html=True)
                    if cv4.button(":material/delete:", key=f"del_v_{v['id']}"):
                        db["vendas"] = [x for x in db["vendas"] if x["id"] != v["id"]]
                        salvar_dados(db)
                        st.rerun()

# ==============================================================================
# TELA: AGENDA DE DIVIDENDOS
# ==============================================================================
def pagina_dividendos() -> None:
    """Tela: Dividendos."""
    hero("Agenda de Dividendos & Proventos", "Controle de proventos com cálculo automático e confirmação de recebimento.")

    hoje = hoje_br()
    c_flt_title, c1, c2 = st.columns([2.6, 1.2, 0.9], vertical_alignment="center")
    with c_flt_title:
        md("<div class='period-filter-label'><span>💰</span> Mês dos Proventos</div>")
    with c1:
        m_p = c1.selectbox("Mês", range(1, 13), index=hoje.month - 1, format_func=lambda x: MESES_PT[x-1], key="m_prov", label_visibility="collapsed")
    with c2:
        a_p = c2.selectbox("Ano", [hoje.year - 1, hoje.year, hoje.year + 1], index=1, key="a_prov", label_visibility="collapsed")
    chave_prv = f"{a_p:04d}-{m_p:02d}"

    col_auto, col_man = st.columns([2, 1], vertical_alignment="center")
    with col_auto:
        if st.button("Sincronizar dividendos da minha carteira", type="primary", width="stretch"):
            qtd_adicionados = sincronizar_dividendos_carteira(m_p, a_p)
            if qtd_adicionados > 0:
                st.toast(f"{qtd_adicionados} provento(s) adicionados para {MESES_PT[m_p-1]}!", icon="📈")
            else:
                st.toast("Os proventos dos seus ativos já estão cadastrados para este mês!", icon="ℹ️")
            st.rerun()

    with col_man:
        with st.popover(":material/add_card: Registrar o que recebi", width="stretch"):
            md("<div class='acc-label' style='margin-top:0'>Novo provento</div>")
            with st.form("form_novo_prov_man", clear_on_submit=True):
                nome_fundo = st.text_input("Nome do fundo / ativo", placeholder="Ex.: MXRF11 ou Fundo Imobiliário XP")
                lista_tickers = sorted({a["ticker"] for a in db["ativos"] if a["classe"] in ("Ações", "FIIs", "Renda Fixa", "Internacional")})
                tick_p = st.selectbox("…ou escolha um ativo da carteira", ["—"] + lista_tickers,
                                      help="Usado só quando o nome acima ficar em branco.")
                c_v, c_d = st.columns(2)
                val_total = c_v.number_input("Quanto você ganhou (R$)", min_value=0.01, value=50.0, step=1.0, format="%.2f")
                dt_pagamento = c_d.date_input("Data do pagamento", value=hoje_br(), format="DD/MM/YYYY")
                tipo_p = st.selectbox("Tipo de provento", ["Rendimento FII", "Dividendo / JCP", "Juros Renda Fixa", "Outro"])
                status_p = st.radio("Situação", ["✅ Já caiu na conta", "⏳ Ainda vou receber"], horizontal=True)

                if st.form_submit_button("Salvar provento", width="stretch", type="primary"):
                    nome_final = nome_fundo.strip() or ("" if tick_p == "—" else tick_p)
                    if not nome_final:
                        st.error("Informe o nome do fundo ou escolha um ativo da carteira.")
                    else:
                        db.setdefault("proventos", []).append({
                            "id": novo_id(), "data": dt_pagamento.strftime("%Y-%m-%d"),
                            "ticker": nome_final.upper() if len(nome_final) <= 8 and " " not in nome_final else nome_final,
                            "nome": nome_final, "valor": float(val_total), "tipo": tipo_p,
                            "status": "recebido" if "Já caiu" in status_p else "previsto",
                            "manual": True,
                        })
                        salvar_dados(db)
                        st.toast(f"Provento de {nome_final} registrado: {fmt_moeda(val_total)}", icon="💰")
                        st.rerun()

    prov_mes = [p for p in db.get("proventos", []) if p["data"].startswith(chave_prv)]
    tot_previsto = sum(float(p["valor"]) for p in prov_mes if p.get("status") == "previsto")
    tot_recebido = sum(float(p["valor"]) for p in prov_mes if p.get("status") == "recebido")

    md(f"""
    <div class="stats" style="margin-top:1.2rem">
      <div class="stat"><div class="stat-n" style="color:#60A5FA">{fmt_moeda(tot_previsto + tot_recebido)}</div><div class="stat-l">Total previsto em {MESES_PT[m_p-1]}</div></div>
      <div class="stat"><div class="stat-n" style="color:#FBBF24">{fmt_moeda(tot_previsto)}</div><div class="stat-l">A receber no mês</div></div>
      <div class="stat"><div class="stat-n" style="color:#34D399">{fmt_moeda(tot_recebido)}</div><div class="stat-l">Já recebido na conta</div></div>
    </div>
    """)

    secao(f"Proventos em {a_p}", "Recebidos e previstos mês a mês. O mês selecionado fica destacado.")
    _rec_m, _prev_m = [], []
    for _m in range(1, 13):
        _ch = f"{a_p:04d}-{_m:02d}"
        _rec_m.append(sum(float(p["valor"]) for p in db.get("proventos", []) if p["data"].startswith(_ch) and p.get("status") == "recebido"))
        _prev_m.append(sum(float(p["valor"]) for p in db.get("proventos", []) if p["data"].startswith(_ch) and p.get("status") == "previsto"))
    _rot_m = [MESES_PT[i][:3] for i in range(12)]
    fig_prov = go.Figure()
    fig_prov.add_bar(x=_rot_m, y=_rec_m, name="Recebido", marker=dict(color=[COR_ENTRADA if i == m_p - 1 else "rgba(16,185,129,.35)" for i in range(12)], cornerradius=5),
                     hovertemplate="<b>%{x}</b><br>Recebido: R$ %{y:,.2f}<extra></extra>")
    fig_prov.add_bar(x=_rot_m, y=_prev_m, name="Previsto", marker=dict(color=[COR_AZUL if i == m_p - 1 else "rgba(56,189,248,.35)" for i in range(12)], cornerradius=5),
                     hovertemplate="<b>%{x}</b><br>Previsto: R$ %{y:,.2f}<extra></extra>")
    estilizar(fig_prov, 300, barmode="stack", bargap=0.3)
    fig_prov.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
    mostrar(fig_prov)
    md(f"<div class='insight'><div>Total de proventos em {a_p}: <b>{fmt_moeda(sum(_rec_m))}</b> recebidos e <b>{fmt_moeda(sum(_prev_m))}</b> previstos.</div></div>")

    secao(f"Proventos de {MESES_PT[m_p-1]}/{a_p}")
    if not prov_mes:
        vazio(f"Nenhum dividendo agendado para {MESES_PT[m_p-1]}/{a_p}. Clique no botão acima para sincronizar!", "💰")
    else:
        for r in prov_mes:
            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([1.5, 1.4, 1.3, 0.4], vertical_alignment="center")
                _nome_f = r.get("nome") or r["ticker"]
                _sub_f = f" · {html.escape(str(r['ticker']))}" if r.get("nome") and r.get("nome") != r["ticker"] else ""
                c1.markdown(f"<div class='asset-tk'>{html.escape(str(_nome_f))}</div><div class='asset-sub'>🗓️ {datetime.strptime(r['data'], '%Y-%m-%d').strftime('%d/%m/%Y')} · {html.escape(str(r.get('tipo', '')))}{_sub_f}</div>", unsafe_allow_html=True)
                c2.markdown(f"<span style='font-size:1.2rem;font-weight:800;color:#E8EBF4;font-variant-numeric:tabular-nums'>{fmt_moeda(r['valor'])}</span>", unsafe_allow_html=True)

                with c3:
                    if r["status"] == "recebido":
                        md("<span class='badge-status status-alta'>Já caiu na conta</span>")
                    else:
                        if st.button("Confirmar recebimento", key=f"conf_{r['id']}", width="stretch"):
                            r["status"] = "recebido"
                            salvar_dados(db)
                            st.toast("Recebimento confirmado!", icon="💰")
                            st.rerun()

                with c4:
                    if st.button(":material/delete:", key=f"del_prv_{r['id']}"):
                        db["proventos"] = [p for p in db["proventos"] if p["id"] != r["id"]]
                        salvar_dados(db)
                        st.rerun()

# ==============================================================================
# TELA: CARTÃO DE CRÉDITO
# ==============================================================================
def pagina_cartao() -> None:
    """Tela: Cartão de Crédito."""
    hero("Faturas & Cartão de Crédito", f"Fechamento dia {DIA_FECHAMENTO_CARTAO} e vencimento dia {DIA_VENCIMENTO_CARTAO}. Selecione o mês para ver a fatura.")

    hoje = hoje_br()

    if "fatura_mes_num" not in st.session_state:
        st.session_state["fatura_mes_num"] = hoje.month
    if "fatura_ano_num" not in st.session_state:
        st.session_state["fatura_ano_num"] = hoje.year

    def _ir_para_divida():
        st.session_state["menu_nav"] = "Dívida Parcelada"
        st.session_state["menu_nav_m"] = "Dívida Parcelada"

    def _ir_para_fatura(mes_k, ano_k):
        # Atualiza direto as chaves dos seletores (antes de serem desenhados),
        # senão o selectbox ignora o novo valor e volta para o mês antigo.
        st.session_state["sel_mfat"] = mes_k
        st.session_state["sel_afat"] = ano_k
        st.session_state["fatura_mes_num"] = mes_k
        st.session_state["fatura_ano_num"] = ano_k

    c_flt_title, c_f1, c_f2 = st.columns([2.6, 1.2, 0.9], vertical_alignment="center")
    with c_flt_title:
        md("<div class='period-filter-label'><span>💳</span> Fatura de Referência</div>")
    with c_f1:
        mes_fat_idx = st.selectbox("Mês da fatura", range(1, 13), index=st.session_state["fatura_mes_num"] - 1, format_func=lambda x: MESES_PT[x-1], key="sel_mfat", label_visibility="collapsed")
        st.session_state["fatura_mes_num"] = mes_fat_idx
    with c_f2:
        anos_opcoes = [hoje.year - 2, hoje.year - 1, hoje.year, hoje.year + 1, hoje.year + 2]
        idx_ano = anos_opcoes.index(st.session_state["fatura_ano_num"]) if st.session_state["fatura_ano_num"] in anos_opcoes else 2
        ano_fat = st.selectbox("Ano da fatura", anos_opcoes, index=idx_ano, key="sel_afat", label_visibility="collapsed")
        st.session_state["fatura_ano_num"] = ano_fat

    mes_sel = st.session_state["fatura_mes_num"]
    ano_sel = st.session_state["fatura_ano_num"]
    fatura_chave_sel = f"{ano_sel:04d}-{mes_sel:02d}"
    mes_fat_nome = MESES_PT[mes_sel - 1]
    fatura_atual_real_chave = f"{hoje.year:04d}-{hoje.month:02d}"
    eh_fatura_passada = fatura_chave_sel < fatura_atual_real_chave
    status_paga = fatura_chave_sel in db.get("faturas_pagas", [])

    # Navegação rápida entre mês passado, fatura atual e próximo mês
    mes_ant_num = 12 if mes_sel == 1 else mes_sel - 1
    ano_ant_num = ano_sel - 1 if mes_sel == 1 else ano_sel
    mes_ant_nome = MESES_PT[mes_ant_num - 1]

    mes_prox_num = 1 if mes_sel == 12 else mes_sel + 1
    ano_prox_num = ano_sel + 1 if mes_sel == 12 else ano_sel
    mes_prox_nome = MESES_PT[mes_prox_num - 1]

    c_nav_ant, c_nav_atual, c_nav_prox = st.columns([1.3, 1.2, 1.3])
    with c_nav_ant:
        st.button(f"⬅️ Mês Passado ({mes_ant_nome[:3]}/{str(ano_ant_num)[2:]})", width="stretch",
                  on_click=_ir_para_fatura, args=(mes_ant_num, ano_ant_num), key="btn_nav_fat_ant")
    with c_nav_atual:
        st.button(f"💳 Fatura Atual ({MESES_PT[hoje.month - 1][:3]}/{str(hoje.year)[2:]})", width="stretch",
                  type="primary" if (mes_sel == hoje.month and ano_sel == hoje.year) else "secondary",
                  on_click=_ir_para_fatura, args=(hoje.month, hoje.year), key="btn_nav_fat_atual")
    with c_nav_prox:
        st.button(f"➡️ Próximo Mês ({mes_prox_nome[:3]}/{str(ano_prox_num)[2:]})", width="stretch",
                  on_click=_ir_para_fatura, args=(mes_prox_num, ano_prox_num), key="btn_nav_fat_prox")

    if eh_fatura_passada:
        col_inf, col_acao_paga = st.columns([3.2, 1.2], vertical_alignment="center")
        with col_inf:
            if status_paga:
                md(f"<div class='insight' style='background:rgba(16,185,129,.10);border-color:rgba(16,185,129,.35);margin-top:.4rem'><div>✅ <b>Fatura de {mes_fat_nome}/{ano_sel} (Mês Passado):</b> Marcada como <b>PAGA</b>.</div></div>")
            else:
                md(f"<div class='insight' style='background:rgba(245,158,11,.10);border-color:rgba(245,158,11,.35);margin-top:.4rem'><div>⏳ <b>Fatura de {mes_fat_nome}/{ano_sel} (Mês Passado):</b> Consta como <b>Pendente</b>.</div></div>")
        with col_acao_paga:
            if status_paga:
                if st.button("Marcar como Pendente", key=f"btn_alt_paga_{fatura_chave_sel}", width="stretch"):
                    definir_fatura_paga(fatura_chave_sel, False)
                    salvar_dados(db)
                    st.rerun()
            else:
                if st.button("Marcar como Paga", key=f"btn_alt_paga_{fatura_chave_sel}", type="primary", width="stretch"):
                    definir_fatura_paga(fatura_chave_sel, True)
                    salvar_dados(db)
                    st.toast(f"Fatura de {mes_fat_nome}/{ano_sel} marcada como paga!", icon="✅")
                    st.rerun()

    with st.expander("Lançar compra ou reembolso no cartão de crédito"):
        with st.form("form_compra_cartao", clear_on_submit=True):
            tipo_operacao = st.radio("Tipo do Lançamento:", ["Compra", "Reembolso / Estorno"], horizontal=True,
                                     help="Se for reembolso/estorno, o valor será retirado (abatido) do total da fatura.")
            f_c1, f_c2, f_c3 = st.columns(3)
            desc_compra = f_c1.text_input("Descrição / Loja", placeholder="Ex: Devolução loja, Mercado, Cinema...").strip()
            cartao_nome = f_c2.selectbox("Cartão Utilizado", LISTA_CARTOES)
            categoria_compra = f_c3.selectbox("Categoria", LISTA_CATEGORIAS_CARTAO)

            f_c4, f_c5, f_c6, f_c7 = st.columns(4)
            val_total_compra = f_c4.number_input("Valor Total (R$)", min_value=0.50, value=20.90, step=10.0)
            parc_total_compra = f_c5.number_input("Número de Parcelas", min_value=1, max_value=60, value=1, step=1)
            val_parc_compra = f_c6.number_input("Valor de cada Parcela (R$)", min_value=0.0, value=0.0, step=10.0)
            cashback_compra = f_c7.number_input("Cashback Ganho (R$)", min_value=0.0, value=0.0, step=0.50)

            f_c8, f_c9, f_c10 = st.columns([1.2, 1.4, 1.4])
            dt_compra = f_c8.date_input("Data do Lançamento", value=hoje_br(), format="DD/MM/YYYY")

            mes_sug = dt_compra.month + (1 if dt_compra.day >= DIA_FECHAMENTO_CARTAO else 0)
            ano_sug = dt_compra.year + (1 if mes_sug > 12 else 0)
            mes_sug = 1 if mes_sug > 12 else mes_sug

            mes_cobranca_idx = f_c9.selectbox("Fatura da 1ª Parcela (Mês):", range(1, 13), index=mes_sug - 1, format_func=lambda x: MESES_PT[x-1])
            ano_cobranca = f_c10.selectbox("Ano da Fatura:", [ano_sug - 1, ano_sug, ano_sug + 1], index=1)

            if st.form_submit_button("Lançar no cartão", width="stretch", type="primary"):
                if desc_compra:
                    p_calc = float(val_parc_compra) if val_parc_compra > 0 else (float(val_total_compra) / int(parc_total_compra))
                    db.setdefault("cartao_compras", []).append({
                        "id": int(datetime.now().timestamp() * 1000), "tipo": tipo_operacao,
                        "descricao": desc_compra, "cartao": cartao_nome,
                        "categoria": categoria_compra, "valor_total": float(val_total_compra), "parcelas_total": int(parc_total_compra),
                        "valor_parcela": float(p_calc), "cashback_reais": float(cashback_compra) if tipo_operacao == "Compra" else 0.0,
                        "data_compra": dt_compra.strftime("%Y-%m-%d"),
                        "mes_inicio_fatura": f"{ano_cobranca:04d}-{mes_cobranca_idx:02d}"
                    })
                    salvar_dados(db)
                    st.toast(f"{tipo_operacao} cadastrada!", icon="💳")
                    st.rerun()

    compras_cartao = db.get("cartao_compras", [])
    total_fatura_mes_sel = 0.0
    total_reembolso_mes_sel = 0.0
    total_cashback_mes_sel = 0.0
    total_divida_futura_restante = 0.0
    total_parcelada_futura_apos_sel = 0.0
    compras_do_mes = []
    projecao_meses = {}

    for c in compras_cartao:
        v_tot = float(c["valor_total"])
        p_tot = int(c["parcelas_total"])
        v_parc = float(c.get("valor_parcela", v_tot / max(p_tot, 1)))
        eh_reemb = eh_reembolso_item(c)
        try:
            dt_compra_obj = datetime.strptime(c["data_compra"], "%Y-%m-%d").date()
        except Exception:
            dt_compra_obj = hoje
        mes_compra_chave = f"{dt_compra_obj.year:04d}-{dt_compra_obj.month:02d}"

        ano_ini, mes_ini = inicio_fatura_compra(c)

        for p_idx in range(1, p_tot + 1):
            mes_num = mes_ini + (p_idx - 1)
            ano_num = ano_ini + (mes_num - 1) // 12
            mes_real = ((mes_num - 1) % 12) + 1
            fat_chave = f"{ano_num:04d}-{mes_real:02d}"

            sinal = -1.0 if eh_reemb else 1.0
            projecao_meses[fat_chave] = projecao_meses.get(fat_chave, 0.0) + (v_parc * sinal)

            if p_tot > 1 and fat_chave >= fatura_atual_real_chave:
                total_divida_futura_restante += (v_parc * sinal)
            if p_tot > 1 and fat_chave > fatura_chave_sel:
                total_parcelada_futura_apos_sel += (v_parc * sinal)

            if fat_chave == fatura_chave_sel:
                parc_restantes_depois = max(0, p_tot - p_idx)
                saldo_devedor_depois = parc_restantes_depois * v_parc
                if p_idx == 1 and not eh_reemb:
                    total_cashback_mes_sel += float(c.get("cashback_reais", 0.0))
                if eh_reemb:
                    total_fatura_mes_sel -= v_parc
                    total_reembolso_mes_sel += v_parc
                else:
                    total_fatura_mes_sel += v_parc

                compras_do_mes.append({
                    "id": c["id"], "tipo": c.get("tipo", "Compra"), "eh_reembolso": eh_reemb,
                    "descricao": c["descricao"], "cartao": c["cartao"], "categoria": c["categoria"],
                    "valor_total": v_tot, "parcela_atual": p_idx, "parcelas_total": p_tot, "valor_parcela": v_parc,
                    "parcelas_restantes": parc_restantes_depois, "saldo_restante": saldo_devedor_depois,
                    "cashback": float(c.get("cashback_reais", 0.0)) if (p_idx == 1 and not eh_reemb) else 0.0,
                    "cashback_total": float(c.get("cashback_reais", 0.0)),
                    "data_compra": c["data_compra"], "ano_inicio": ano_ini, "mes_inicio": mes_ini
                })

    total_divida_que_falta = sum(it["saldo_restante"] for it in compras_do_mes if not it["eh_reembolso"])

    stat_reemb_html = f"<div class='stat'><div class='stat-n' style='color:#34D399'>-{fmt_moeda(total_reembolso_mes_sel)}</div><div class='stat-l'>Reembolsos abatidos</div></div>" if total_reembolso_mes_sel > 0 else ""

    md(f"""
    <div class="stats" style="margin-top:1.2rem">
      <div class="stat"><div class="stat-n" style="color:#60A5FA">{fmt_moeda(max(0.0, total_fatura_mes_sel))}</div><div class="stat-l">Fatura em {mes_fat_nome}/{ano_sel}</div></div>
      <div class="stat"><div class="stat-n" style="color:#34D399">+{fmt_moeda(total_cashback_mes_sel)}</div><div class="stat-l">Cashback no mês</div></div>
      {stat_reemb_html}
      <div class="stat"><div class="stat-n" style="color:#FB7185">{fmt_moeda(total_divida_que_falta)}</div><div class="stat-l">Dívida parcelada restante</div></div>
      <div class="stat"><div class="stat-n">{len(compras_do_mes)}</div><div class="stat-l">Lançamentos nesta fatura</div></div>
    </div>
    """)
    st.button("Ver dívida parcelada restante →", key="btn_ver_divida_parcelada", on_click=_ir_para_divida, width="stretch")

    if projecao_meses:
        chaves_futuras = sorted(k for k in projecao_meses.keys() if k >= fatura_atual_real_chave)
        chaves_proj = chaves_futuras[:12] if chaves_futuras else [fatura_chave_sel]

        secao("Visão das faturas", "Quanto você paga em cada fatura e como a dívida parcelada vai diminuindo.")
        _media_f = sum(projecao_meses[k] for k in chaves_proj) / max(len(chaves_proj), 1)
        col_p1, col_p2 = st.columns(2, gap="large")
        with col_p1:
            with st.container(border=True):
                titulo_grafico("Projeção das próximas faturas", f"Destaque: {mes_fat_nome}/{ano_sel} · linha tracejada = média de {fmt_moeda(_media_f, 0)}")
                mostrar(fig_projecao_faturas(chaves_proj, projecao_meses, fatura_chave_sel))
        with col_p2:
            with st.container(border=True):
                titulo_grafico(f"Fatura de {mes_fat_nome} por categoria", "Para onde foi o dinheiro do cartão")
                if compras_do_mes:
                    _cat = {}
                    for it in compras_do_mes:
                        v_cat_item = -it["valor_parcela"] if it["eh_reembolso"] else it["valor_parcela"]
                        _cat[it["categoria"]] = _cat.get(it["categoria"], 0.0) + v_cat_item
                    _cat_ord = sorted([kv for kv in _cat.items() if kv[1] > 0], key=lambda kv: kv[1], reverse=True)
                    if _cat_ord:
                        _rot = [k for k, _ in _cat_ord]
                        _val = [v for _, v in _cat_ord]
                        _cor = [SEQ_CORES[i % len(SEQ_CORES)] for i in range(len(_rot))]
                        mostrar(fig_donut(_rot, _val, _cor, f"<b>{fmt_moeda(max(0.0, total_fatura_mes_sel), 0)}</b><br><span style='font-size:11px;color:#8B93A7'>fatura</span>", ALTURA_CARD, legenda=True))
                    else:
                        vazio("Reembolsos cobriram todos os gastos nesta fatura.")
                else:
                    vazio("Nenhuma compra nesta fatura.")

        col_p3, col_p4 = st.columns(2, gap="large")
        with col_p3:
            with st.container(border=True):
                titulo_grafico("Dívida parcelada a pagar", "Quanto ainda falta pagar, a partir de cada mês")
                mostrar(fig_divida_restante(chaves_futuras[:18], projecao_meses))
        with col_p4:
            with st.container(border=True):
                titulo_grafico(f"Por cartão em {mes_fat_nome}", "Quanto cada cartão pesa nesta fatura")
                if compras_do_mes:
                    _cartao = {}
                    for it in compras_do_mes:
                        v_c_item = -it["valor_parcela"] if it["eh_reembolso"] else it["valor_parcela"]
                        _cartao[it["cartao"]] = _cartao.get(it["cartao"], 0.0) + v_c_item
                    _cs = sorted([kv for kv in _cartao.items() if kv[1] > 0], key=lambda kv: kv[1], reverse=True)
                    if _cs:
                        mostrar(fig_barras_simples([k for k, _ in _cs], [v for _, v in _cs], COR_AZUL, ALTURA_CARD, min_barras=6))
                    else:
                        vazio("Sem saldo devedor por cartão nesta fatura.")
                else:
                    vazio("Nenhuma compra nesta fatura.")

        secao("Histórico e próximas faturas", "Selecione qualquer mês (passado ou futuro) para inspecionar a fatura completa.")
        chaves_botoes = []
        for delta in range(-6, 13):
            m_k = hoje.month + delta
            a_k = hoje.year + (m_k - 1) // 12
            m_r = ((m_k - 1) % 12) + 1
            chaves_botoes.append(f"{a_k:04d}-{m_r:02d}")

        for i in range(0, len(chaves_botoes), 6):
            linha = chaves_botoes[i:i + 6]
            cols_botoes = st.columns(6)
            for col_btn, k_chave in zip(cols_botoes, linha):
                ano_k = int(k_chave.split("-")[0])
                mes_k = int(k_chave.split("-")[1])
                val_fat_k = projecao_meses.get(k_chave, 0.0)
                paga_badge = " ✓" if k_chave in db.get("faturas_pagas", []) else ""
                rotulo = f"{MESES_PT[mes_k - 1][:3]}/{str(ano_k)[2:]}{paga_badge}\n{fmt_moeda(max(0.0, val_fat_k))}"
                eh_sel = (mes_k == mes_sel and ano_k == ano_sel)
                col_btn.button(
                    rotulo, key=f"btn_p_{k_chave}", width="stretch",
                    type="primary" if eh_sel else "secondary",
                    on_click=_ir_para_fatura, args=(mes_k, ano_k)
                )

    secao(f"Lançamentos na fatura de {mes_fat_nome}/{ano_sel}")
    if not compras_do_mes:
        vazio(f"Nenhum lançamento cai na fatura de {mes_fat_nome}/{ano_sel}.", "💳")
    else:
        for item in compras_do_mes:
            eh_reemb = item.get("eh_reembolso", False)
            with st.container(border=True):
                c_nom, c_parc, c_sal, c_cash, c_ed, c_del = st.columns([1.6, 1.4, 1.3, 1.1, 0.4, 0.4], vertical_alignment="center")
                tag_reemb = "<span class='chip' style='background:rgba(16,185,129,.14);color:#34D399;border:1px solid rgba(16,185,129,.35);font-weight:700'>↩️ Reembolso</span>" if eh_reemb else ""
                c_nom.markdown(f"<div class='asset-tk'>{html.escape(item['descricao'])} <span class='chip chip-cartao'>{html.escape(item['cartao'])}</span> {tag_reemb}</div><div class='asset-sub'>{html.escape(item['categoria'])} · {datetime.strptime(item['data_compra'], '%Y-%m-%d').strftime('%d/%m/%Y')}</div>", unsafe_allow_html=True)
                if eh_reemb:
                    c_parc.markdown(f"<div class='cell-l'>Abatimento da fatura</div><div class='cell-big' style='color:#34D399'>-{fmt_moeda(item['valor_parcela'])}</div>", unsafe_allow_html=True)
                    c_sal.markdown("<div style='color:#34D399;font-weight:700;font-size:.92rem'>Descontado</div><div class='asset-sub'>Retirado da fatura</div>", unsafe_allow_html=True)
                else:
                    c_parc.markdown(f"<div class='cell-l'>Parcela {item['parcela_atual']} de {item['parcelas_total']}</div><div class='cell-big'>{fmt_moeda(item['valor_parcela'])}</div>", unsafe_allow_html=True)
                    c_sal.markdown(f"<div style='color:#FB7185;font-weight:700;font-size:.92rem'>Falta: {fmt_moeda(item['saldo_restante'])}</div><div class='asset-sub'>Restam {item['parcelas_restantes']} parcelas</div>", unsafe_allow_html=True)
                c_cash.markdown(f"<span class='badge-status status-alta'>+{fmt_moeda(item['cashback'])}</span>" if item["cashback"] > 0 else "<span style='font-size:.78rem;color:#7A8299'>Sem cashback</span>", unsafe_allow_html=True)

                with c_ed:
                    with st.popover(":material/edit:", width="stretch"):
                        e_tipo = st.selectbox("Tipo", ["Compra", "Reembolso / Estorno"], index=1 if eh_reemb else 0, key=f"ed_t_{item['id']}")
                        e_desc = st.text_input("Descrição", value=item["descricao"], key=f"ed_d_{item['id']}")
                        idx_cat_c = LISTA_CATEGORIAS_CARTAO.index(item["categoria"]) if item["categoria"] in LISTA_CATEGORIAS_CARTAO else 0
                        e_cat = st.selectbox("Categoria", LISTA_CATEGORIAS_CARTAO, index=idx_cat_c, key=f"ed_cat_{item['id']}")
                        e_tot = st.number_input("Total (R$)", value=float(item["valor_total"]), key=f"ed_tot_{item['id']}")
                        e_parc = st.number_input("Parcelas", min_value=1, value=int(item["parcelas_total"]), key=f"ed_parc_{item['id']}")
                        e_vparc = st.number_input("Valor Parcela (R$)", value=float(item["valor_parcela"]), key=f"ed_vp_{item['id']}")
                        e_cash = st.number_input("Cashback (R$)", value=float(item["cashback_total"]), key=f"ed_cb_{item['id']}")
                        if st.button("Salvar Edição", key=f"btn_e_{item['id']}", type="primary"):
                            for cp in db["cartao_compras"]:
                                if cp["id"] == item["id"]:
                                    cp["tipo"] = e_tipo
                                    cp["descricao"] = e_desc
                                    cp["categoria"] = e_cat
                                    cp["valor_total"] = float(e_tot)
                                    cp["parcelas_total"] = int(e_parc)
                                    cp["valor_parcela"] = float(e_vparc)
                                    cp["cashback_reais"] = float(e_cash)
                            salvar_dados(db)
                            st.toast("Atualizado!")
                            st.rerun()

                with c_del:
                    if st.button(":material/delete:", key=f"del_cp_{item['id']}"):
                        db["cartao_compras"] = [x for x in db["cartao_compras"] if x["id"] != item["id"]]
                        salvar_dados(db)
                        st.rerun()

# ==============================================================================
# TELA: CONTA & DÉBITO
# ==============================================================================
def parcelas_em_aberto():
    """Compras parceladas (2x ou mais) com parcelas ainda não pagas.
    Para cada compra devolve a lista de parcelas em aberto: (chave 'AAAA-MM', número da parcela)."""
    hoje = hoje_br()
    chave_atual = f"{hoje.year:04d}-{hoje.month:02d}"
    faturas_pagas = set(db.get("faturas_pagas", []))
    itens = []
    for c in db.get("cartao_compras", []):
        p_tot = int(c.get("parcelas_total", 1))
        if p_tot <= 1 or eh_reembolso_item(c):
            continue
        v_parc = float(c.get("valor_parcela", float(c.get("valor_total", 0.0)) / max(p_tot, 1)))
        ano_ini, mes_ini = inicio_fatura_compra(c)
        abertas = []
        ultima = (ano_ini, mes_ini)
        for p_idx in range(1, p_tot + 1):
            mes_num = mes_ini + (p_idx - 1)
            ano_num = ano_ini + (mes_num - 1) // 12
            mes_real = ((mes_num - 1) % 12) + 1
            fat_chave = f"{ano_num:04d}-{mes_real:02d}"
            ultima = (ano_num, mes_real)
            if fat_chave >= chave_atual and fat_chave not in faturas_pagas:
                abertas.append((fat_chave, p_idx))
        if not abertas:
            continue
        itens.append({
            "uid": str(c.get("id") or f"{c.get('descricao', '')}-{c.get('data_compra', '')}-{p_tot}"),
            "descricao": c.get("descricao", ""), "cartao": c.get("cartao", ""), "categoria": c.get("categoria", ""),
            "valor_parcela": v_parc, "parcelas_total": p_tot, "abertas": abertas,
            "restantes": len(abertas), "proxima": abertas[0][1], "falta": len(abertas) * v_parc, "ate": ultima,
        })
    return itens

def _chave_soma(ctx, uid):
    return f"dp_soma_{ctx}_{uid}"

def _marcar_soma(ctx, uids, valor):
    for u in uids:
        st.session_state[_chave_soma(ctx, u)] = valor

def painel_somador(lista, ctx, mostra_falta):
    """Painel que soma as parcelas marcadas em 'Somar' (a marcação fica em cada compra)."""
    marcadas = [x for x in lista if st.session_state.get(_chave_soma(ctx, x["uid"]), False)]
    soma_parc = sum(x["valor_parcela"] for x in marcadas)
    soma_falta = sum(x["falta"] for x in marcadas)
    uids = [x["uid"] for x in lista]
    with st.container(border=True, key=f"somador_{ctx}"):
        extra = (f"<div class='sm-b'><span>Total que falta dessas compras</span><b style='color:#FB7185'>{fmt_moeda(soma_falta)}</b></div>"
                 if mostra_falta else "")
        md(f"""<div class='sm-wrap'>
          <div class='sm-a'><div class='sm-l'>🧮 Somar parcelas</div>
            <div class='sm-n'>{fmt_moeda(soma_parc)}</div>
            <div class='sm-s'>{len(marcadas)} de {len(lista)} compra(s) marcada(s) · marque “Somar” nas compras abaixo</div></div>
          {extra}</div>""")
        b1, b2 = st.columns(2)
        b1.button("Marcar todas", key=f"sm_all_{ctx}", width="stretch", on_click=_marcar_soma, args=(ctx, uids, True))
        b2.button("Limpar", key=f"sm_clr_{ctx}", width="stretch", on_click=_marcar_soma, args=(ctx, uids, False),
                  disabled=not marcadas)

def _txt_mes(chave):
    return f"{MESES_PT[int(chave[5:7]) - 1]}/{chave[:4]}"

def pagina_divida_parcelada() -> None:
    """Tela: compras parceladas do cartão que ainda têm parcelas em aberto."""
    hero("Dívida Parcelada no Cartão", "Tudo que ainda falta pagar em compras parceladas: quantas parcelas restam e até quando.")

    itens = parcelas_em_aberto()
    meses_abertos = sorted({ch for it in itens for ch, _ in it["abertas"]})

    # ---------------- Filtros ----------------
    TODOS = "Todos os meses"
    f1, f2 = st.columns([1, 1.4], vertical_alignment="bottom")
    with f1:
        mes_sel = st.selectbox("Mês da fatura", [TODOS] + meses_abertos, key="dp_mes",
                               format_func=lambda k: k if k == TODOS else _txt_mes(k),
                               help="Escolha um mês para ver exatamente o que você paga naquela fatura.")
    with f2:
        modo = st.segmented_control(
            "Mostrar", ["Todas do mês", "Só última parcela"], key="dp_modo",
            default="Todas do mês", disabled=(mes_sel == TODOS),
            help="“Só última parcela” mostra as compras cuja ÚLTIMA parcela cai no mês escolhido.")
        modo = modo or "Todas do mês"

    # ---------------- Visão geral (todos os meses) ----------------
    if mes_sel == TODOS:
        itens = sorted(itens, key=lambda it: (it["ate"], -it["falta"]))
        total_falta = sum(it["falta"] for it in itens)
        total_parcelas = sum(it["restantes"] for it in itens)
        ultima_geral = max((it["ate"] for it in itens), default=None)
        ate_geral_txt = f"{MESES_PT[ultima_geral[1] - 1]}/{ultima_geral[0]}" if ultima_geral else "-"
        md(f"""
        <div class="stats" style="margin-top:1.2rem">
          <div class="stat"><div class="stat-n" style="color:#FB7185">{fmt_moeda(total_falta)}</div><div class="stat-l">Falta pagar no total</div></div>
          <div class="stat"><div class="stat-n">{len(itens)}</div><div class="stat-l">Compras parceladas</div></div>
          <div class="stat"><div class="stat-n">{total_parcelas}</div><div class="stat-l">Parcelas restantes</div></div>
          <div class="stat"><div class="stat-n">{ate_geral_txt}</div><div class="stat-l">Última parcela</div></div>
        </div>
        """)
        secao("Compras parceladas em aberto", "Ordenadas pela data da última parcela.")
        if not itens:
            vazio("Nenhuma compra parcelada com parcelas em aberto.", "🎉")
            return
        painel_somador(itens, "todos", mostra_falta=True)
        for it in itens:
            with st.container(border=True):
                c_chk, c_nom, c_prox, c_val, c_rest, c_falta, c_ate = st.columns([0.55, 2.0, 1.1, 1.0, 1.0, 1.2, 1.2], vertical_alignment="center")
                c_chk.checkbox("Somar", key=_chave_soma("todos", it["uid"]))
                c_nom.markdown(f"<div class='asset-tk'>{html.escape(it['descricao'])} <span class='chip chip-cartao'>{html.escape(it['cartao'])}</span></div><div class='asset-sub'>{html.escape(it['categoria'])}</div>", unsafe_allow_html=True)
                c_prox.markdown(f"<div class='cell-l'>Próxima parcela</div><div class='cell-big'>{it['proxima']} de {it['parcelas_total']}</div>", unsafe_allow_html=True)
                c_val.markdown(f"<div class='cell-l'>Valor da parcela</div><div class='cell-big'>{fmt_moeda(it['valor_parcela'])}</div>", unsafe_allow_html=True)
                c_rest.markdown(f"<div class='cell-l'>Faltam</div><div class='cell-big'>{it['restantes']} parcelas</div>", unsafe_allow_html=True)
                c_falta.markdown(f"<div class='cell-l'>Total que falta</div><div class='cell-big' style='color:#FB7185'>{fmt_moeda(it['falta'])}</div>", unsafe_allow_html=True)
                c_ate.markdown(f"<div class='cell-l'>Até quando</div><div class='cell-big'>{MESES_PT[it['ate'][1] - 1]} de {it['ate'][0]}</div>", unsafe_allow_html=True)
        return

    # ---------------- Um mês escolhido ----------------
    nome_mes = _txt_mes(mes_sel)
    do_mes = []
    for it in itens:
        p_mes = next((p for ch, p in it["abertas"] if ch == mes_sel), None)
        if p_mes is None:
            continue
        depois = sum(1 for ch, _ in it["abertas"] if ch > mes_sel)
        do_mes.append({**it, "parcela_mes": p_mes, "eh_ultima": p_mes == it["parcelas_total"],
                       "depois": depois, "falta_apos": depois * it["valor_parcela"]})
    terminam = [x for x in do_mes if x["eh_ultima"]]
    total_mes = sum(x["valor_parcela"] for x in do_mes)
    total_terminam = sum(x["valor_parcela"] for x in terminam)
    # quanto sai da fatura a partir do mês seguinte, graças às compras que terminam agora
    alivio = total_terminam

    md(f"""
    <div class="stats" style="margin-top:1.2rem">
      <div class="stat"><div class="stat-n" style="color:#FB7185">{fmt_moeda(total_mes)}</div><div class="stat-l">Parcelas em {nome_mes}</div></div>
      <div class="stat"><div class="stat-n">{len(do_mes)}</div><div class="stat-l">Compras com parcela no mês</div></div>
      <div class="stat"><div class="stat-n" style="color:#34D399">{len(terminam)}</div><div class="stat-l">Terminam em {nome_mes} (última parcela)</div></div>
      <div class="stat"><div class="stat-n" style="color:#34D399">-{fmt_moeda(alivio)}</div><div class="stat-l">A fatura do mês seguinte fica mais leve em</div></div>
    </div>
    """)

    lista = terminam if modo == "Só última parcela" else do_mes
    lista = sorted(lista, key=lambda x: (not x["eh_ultima"], -x["valor_parcela"]))
    if modo == "Só última parcela":
        secao(f"Compras que terminam em {nome_mes}", f"Última parcela nesta fatura. Juntas somam {fmt_moeda(total_terminam)}.")
    else:
        secao(f"O que você paga em {nome_mes}", f"Parcelas de compras parceladas nesta fatura: {fmt_moeda(total_mes)}. As que terminam aparecem primeiro.")
    if not lista:
        vazio(f"Nenhuma compra termina em {nome_mes}." if modo == "Só última parcela"
              else f"Nenhuma parcela em {nome_mes}.", "🎉")
        return
    painel_somador(lista, mes_sel, mostra_falta=False)
    for x in lista:
        with st.container(border=True):
            c_chk, c_nom, c_parc, c_val, c_dep, c_falta = st.columns([0.55, 2.1, 1.2, 1.0, 1.1, 1.2], vertical_alignment="center")
            c_chk.checkbox("Somar", key=_chave_soma(mes_sel, x["uid"]))
            selo = " <span class='badge-status status-alta'>Última parcela</span>" if x["eh_ultima"] else ""
            c_nom.markdown(f"<div class='asset-tk'>{html.escape(x['descricao'])} <span class='chip chip-cartao'>{html.escape(x['cartao'])}</span>{selo}</div><div class='asset-sub'>{html.escape(x['categoria'])}</div>", unsafe_allow_html=True)
            c_parc.markdown(f"<div class='cell-l'>Parcela em {MESES_PT[int(mes_sel[5:7]) - 1]}</div><div class='cell-big'>{x['parcela_mes']} de {x['parcelas_total']}</div>", unsafe_allow_html=True)
            c_val.markdown(f"<div class='cell-l'>Valor</div><div class='cell-big' style='color:#FB7185'>{fmt_moeda(x['valor_parcela'])}</div>", unsafe_allow_html=True)
            if x["eh_ultima"]:
                c_dep.markdown("<div class='cell-l'>Depois deste mês</div><div class='cell-big' style='color:#34D399'>Quitada ✓</div>", unsafe_allow_html=True)
                c_falta.markdown(f"<div class='cell-l'>Termina em</div><div class='cell-big'>{nome_mes}</div>", unsafe_allow_html=True)
            else:
                c_dep.markdown(f"<div class='cell-l'>Depois deste mês</div><div class='cell-big'>faltam {x['depois']}</div>", unsafe_allow_html=True)
                c_falta.markdown(f"<div class='cell-l'>Termina em</div><div class='cell-big'>{MESES_PT[x['ate'][1] - 1]}/{x['ate'][0]}</div>", unsafe_allow_html=True)

def pagina_conta_debito() -> None:
    """Tela: Movimentações."""
    hero("Movimentações", "Controle tudo o que entra e sai da sua conta à vista: salário, vale, PIX e débito.")

    hoje = hoje_br()
    c_flt_title, c1, c2 = st.columns([2.6, 1.2, 0.9], vertical_alignment="center")
    with c_flt_title:
        md("<div class='period-filter-label'><span>🏦</span> Mês do Extrato</div>")
    with c1:
        mes_deb = c1.selectbox("Mês do Extrato", range(1, 13), index=hoje.month - 1, format_func=lambda x: MESES_PT[x-1], key="deb_mes", label_visibility="collapsed")
    with c2:
        ano_deb = c2.selectbox("Ano", [hoje.year - 1, hoje.year, hoje.year + 1], index=1, key="deb_ano", label_visibility="collapsed")
    chave_deb_sel = f"{ano_deb:04d}-{mes_deb:02d}"
    nome_mes_deb = MESES_PT[mes_deb - 1]

    painel_saldo_conta("mov")
    st.caption("Pagou uma conta fixa ou a fatura? Use \"Marcar como paga\" (em Contas ou Cartão): ela já sai do saldo. "
               "Não lance o mesmo pagamento aqui também, senão ele será descontado duas vezes.")

    with st.expander("Lançar nova movimentação (entrada ou saída)"):
        with st.form("form_nova_transacao", clear_on_submit=True):
            t1, t2 = st.columns(2)
            tipo_transacao = t1.radio("Tipo:", ["Entrada (+)", "Saída (-)"], horizontal=True)
            desc_transacao = t2.text_input("Descrição / O que foi", placeholder="Ex: Salário, Vale, Compra em dinheiro em nota...").strip()

            t3, t4, t5 = st.columns(3)
            val_transacao = t3.number_input("Valor (R$)", min_value=0.01, value=150.0, step=10.0)
            cat_transacao = t4.selectbox("Categoria", LISTA_CATEGORIAS_DEBITO)
            dt_transacao = t5.date_input("Data da Operação", value=hoje_br(), format="DD/MM/YYYY")

            t6, t7 = st.columns(2)
            meio_transacao = t6.selectbox("Forma de Pagamento / Meio:", ["💳 Conta Corrente / PIX / Débito", "💵 Dinheiro em Nota (Espécie / Físico)"], index=0)
            eh_reembolso_cartao = t7.checkbox("↩️ É reembolso a retirar da fatura do cartão?", help="Se marcado, deduzirá também o valor da fatura do cartão de crédito!")

            if st.form_submit_button("Lançar movimentação", width="stretch", type="primary"):
                if desc_transacao:
                    eh_nota_f = ("Dinheiro em Nota" in meio_transacao) or (cat_transacao == "Dinheiro em Nota")
                    novo_id_t = int(datetime.now().timestamp() * 1000)
                    db.setdefault("transacoes_debito", []).append({
                        "id": novo_id_t, "tipo": tipo_transacao,
                        "descricao": desc_transacao, "categoria": cat_transacao, "valor": float(val_transacao),
                        "data": dt_transacao.strftime("%Y-%m-%d"),
                        "meio": "Dinheiro em Nota" if eh_nota_f else "Conta / PIX",
                        "criado_em": time.time()
                    })
                    if eh_reembolso_cartao:
                        mes_fat_sug = dt_transacao.month + (1 if dt_transacao.day >= DIA_FECHAMENTO_CARTAO else 0)
                        ano_fat_sug = dt_transacao.year + (1 if mes_fat_sug > 12 else 0)
                        mes_fat_sug = 1 if mes_fat_sug > 12 else mes_fat_sug
                        db.setdefault("cartao_compras", []).append({
                            "id": novo_id_t + 1, "tipo": "Reembolso / Estorno",
                            "descricao": f"Reembolso: {desc_transacao}", "cartao": "Nubank",
                            "categoria": "Outros", "valor_total": float(val_transacao),
                            "parcelas_total": 1, "valor_parcela": float(val_transacao),
                            "cashback_reais": 0.0, "data_compra": dt_transacao.strftime("%Y-%m-%d"),
                            "mes_inicio_fatura": f"{ano_fat_sug:04d}-{mes_fat_sug:02d}"
                        })
                    salvar_dados(db)
                    st.toast(f"{tipo_transacao} registrada com sucesso!", icon="💸")
                    st.rerun()

    transacoes_todas = db.get("transacoes_debito", [])
    transacoes_mes = [t for t in transacoes_todas if t["data"].startswith(chave_deb_sel)]

    total_ent = sum(float(t["valor"]) for t in transacoes_mes if t["tipo"] == "Entrada (+)")
    total_sai = sum(float(t["valor"]) for t in transacoes_mes if t["tipo"] == "Saída (-)")
    saldo_conta_mes = total_ent - total_sai

    total_nota_ent = sum(float(t["valor"]) for t in transacoes_mes if t["tipo"] == "Entrada (+)" and (t.get("meio") == "Dinheiro em Nota" or t.get("categoria") == "Dinheiro em Nota"))
    total_nota_sai = sum(float(t["valor"]) for t in transacoes_mes if t["tipo"] == "Saída (-)" and (t.get("meio") == "Dinheiro em Nota" or t.get("categoria") == "Dinheiro em Nota"))
    total_nota_mov = total_nota_ent + total_nota_sai

    stat_nota_html = f"<div class='stat'><div class='stat-n' style='color:#FBBF24'>{fmt_moeda(total_nota_mov)}</div><div class='stat-l'>Dinheiro em nota ({'+' if total_nota_ent>=total_nota_sai else ''}{fmt_moeda(total_nota_ent - total_nota_sai)})</div></div>" if total_nota_mov > 0 else ""

    md(f"""
    <div class="stats" style="margin-top:1.2rem">
      <div class="stat"><div class="stat-n" style="color:#34D399">+{fmt_moeda(total_ent)}</div><div class="stat-l">Total de entradas em {nome_mes_deb}</div></div>
      <div class="stat"><div class="stat-n" style="color:#FB7185">-{fmt_moeda(total_sai)}</div><div class="stat-l">Total de saídas em {nome_mes_deb}</div></div>
      <div class="stat"><div class="stat-n" style="color:{'#34D399' if saldo_conta_mes >= 0 else '#FB7185'}">{fmt_moeda(saldo_conta_mes)}</div><div class="stat-l">Resultado de {nome_mes_deb} (entradas - saídas)</div></div>
      {stat_nota_html}
    </div>
    """)

    if transacoes_mes:
        col_m1, col_m2 = st.columns(2, gap="large")
        with col_m1:
            with st.container(border=True):
                _saidas_dia, _qtd_dia = {}, {}
                for _t in transacoes_mes:
                    if _t["tipo"] == "Saída (-)":
                        _d = int(_t["data"][8:10])
                        _saidas_dia[_d] = _saidas_dia.get(_d, 0.0) + float(_t["valor"])
                        _qtd_dia[_d] = _qtd_dia.get(_d, 0) + 1
                _hoje_m = hoje_br()
                _ult_dia_mes = calendar.monthrange(ano_deb, mes_deb)[1]
                if (ano_deb, mes_deb) < (_hoje_m.year, _hoje_m.month):
                    _ate = _ult_dia_mes
                elif (ano_deb, mes_deb) == (_hoje_m.year, _hoje_m.month):
                    _ate = _hoje_m.day
                else:
                    _ate = max(_saidas_dia) if _saidas_dia else _ult_dia_mes
                _ate = max(_ate, max(_saidas_dia) if _saidas_dia else 1)
                if _saidas_dia:
                    _media_dia = sum(_saidas_dia.values()) / _ate
                    titulo_grafico("Saídas por dia", f"Quanto saiu da conta em cada dia · média de {fmt_moeda(_media_dia)} por dia")
                    _dias = list(range(1, _ate + 1))
                    _vals = [_saidas_dia.get(d, 0.0) for d in _dias]
                    _pico = max(_vals)
                    _cores = ["#F43F5E" if v == _pico else "rgba(244,63,94,.45)" for v in _vals]
                    fig_dia = go.Figure(go.Bar(
                        x=[date(ano_deb, mes_deb, d) for d in _dias], y=_vals, marker=dict(color=_cores, cornerradius=4),
                        customdata=[_qtd_dia.get(d, 0) for d in _dias],
                        hovertemplate="<b>%{x|%d/%m}</b><br>Saiu: R$ %{y:,.2f}<br>%{customdata} lançamento(s)<extra></extra>"))
                    fig_dia.add_hline(y=_media_dia, line=dict(color="#8B93A7", width=1.5, dash="dash"))
                    estilizar(fig_dia, ALTURA_CARD, legenda=False, margin=dict(l=10, r=10, t=10, b=10), bargap=0.25)
                    fig_dia.update_xaxes(tickformat="%d/%m", nticks=8)
                    fig_dia.update_yaxes(tickprefix="R$ ", tickformat=",.0f")
                    mostrar(fig_dia)
                else:
                    titulo_grafico("Saídas por dia", "Quanto saiu da conta em cada dia")
                    vazio("Nenhuma saída neste mês.")
        with col_m2:
            with st.container(border=True):
                titulo_grafico("Saídas por categoria", "Onde o dinheiro da conta foi parar")
                _sc = {}
                for _t in transacoes_mes:
                    if _t["tipo"] == "Saída (-)":
                        _k = rotulo_curto(_t["categoria"])
                        _sc[_k] = _sc.get(_k, 0.0) + float(_t["valor"])
                if _sc:
                    _so = sorted(_sc.items(), key=lambda kv: kv[1], reverse=True)
                    if len(_so) > 7:
                        _so = _so[:7] + [("Demais categorias", sum(v for _, v in _so[7:]))]
                    mostrar(fig_barras_simples([k for k, _ in _so], [v for _, v in _so], "#F43F5E", ALTURA_CARD, min_barras=6))
                else:
                    vazio("Nenhuma saída neste mês.")

    col_ext_tit, col_ext_flt = st.columns([2.4, 1.4], vertical_alignment="center")
    with col_ext_tit:
        secao(f"Extrato de movimentações — {nome_mes_deb}/{ano_deb}")
    with col_ext_flt:
        flt_meio_deb = st.selectbox("Filtrar por meio:", ["Todas as movimentações", "💵 Apenas Dinheiro em Nota", "💳 Apenas Conta / PIX"], key="flt_meio_deb", label_visibility="collapsed")

    transacoes_exibidas = transacoes_mes
    if flt_meio_deb == "💵 Apenas Dinheiro em Nota":
        transacoes_exibidas = [t for t in transacoes_mes if t.get("meio") == "Dinheiro em Nota" or t.get("categoria") == "Dinheiro em Nota"]
    elif flt_meio_deb == "💳 Apenas Conta / PIX":
        transacoes_exibidas = [t for t in transacoes_mes if not (t.get("meio") == "Dinheiro em Nota" or t.get("categoria") == "Dinheiro em Nota")]

    if not transacoes_exibidas:
        vazio(f"Nenhuma movimentação encontrada para o filtro selecionado em {nome_mes_deb}/{ano_deb}.", "🏦")
    else:
        for t in sorted(transacoes_exibidas, key=lambda x: (x["data"], x["id"]), reverse=True):
            eh_ent = t["tipo"] == "Entrada (+)"
            cor_val = "#34D399" if eh_ent else "#FB7185"
            sinal = "+" if eh_ent else "-"
            chip_t = "chip-entrada" if eh_ent else "chip-saida"
            eh_nota = t.get("meio") == "Dinheiro em Nota" or t.get("categoria") == "Dinheiro em Nota"
            chip_nota = "<span class='chip' style='background:rgba(245,158,11,.14);color:#FBBF24;border:1px solid rgba(245,158,11,.35);font-weight:700'>💵 Dinheiro em Nota</span>" if eh_nota else ""

            with st.container(border=True):
                c1, c2, c3, c4 = st.columns([1.8, 1.1, 0.55, 0.45], vertical_alignment="center")
                c1.markdown(f"<div class='asset-tk'>{html.escape(t['descricao'])} <span class='chip {chip_t}'>{t['tipo']}</span> {chip_nota}</div><div class='asset-sub'>{html.escape(t['categoria'])} · {datetime.strptime(t['data'], '%Y-%m-%d').strftime('%d/%m/%Y')}</div>", unsafe_allow_html=True)
                c2.markdown(f"<span style='font-size:1.15rem;font-weight:800;color:{cor_val};font-variant-numeric:tabular-nums'>{sinal} {fmt_moeda(t['valor'])}</span>", unsafe_allow_html=True)

                with c3:
                    with st.popover(":material/edit:", width="stretch"):
                        e_tipo = st.selectbox("Tipo", ["Entrada (+)", "Saída (-)"], index=0 if t["tipo"] == "Entrada (+)" else 1, key=f"e_tip_{t['id']}")
                        e_desc = st.text_input("Descrição", value=t["descricao"], key=f"e_d_deb_{t['id']}")
                        e_val = st.number_input("Valor (R$)", value=float(t["valor"]), key=f"e_v_deb_{t['id']}")
                        idx_cat_deb = LISTA_CATEGORIAS_DEBITO.index(t.get("categoria", "Outros")) if t.get("categoria") in LISTA_CATEGORIAS_DEBITO else 0
                        e_cat = st.selectbox("Categoria", LISTA_CATEGORIAS_DEBITO, index=idx_cat_deb, key=f"e_c_deb_{t['id']}")
                        e_meio = st.selectbox("Meio", ["💳 Conta Corrente / PIX", "💵 Dinheiro em Nota"], index=1 if eh_nota else 0, key=f"e_m_deb_{t['id']}")

                        if st.button("Salvar Edição", key=f"btn_e_deb_{t['id']}", type="primary"):
                            t["tipo"] = e_tipo
                            t["descricao"] = e_desc
                            t["valor"] = float(e_val)
                            t["categoria"] = e_cat
                            t["meio"] = "Dinheiro em Nota" if "Dinheiro em Nota" in e_meio else "Conta / PIX"
                            salvar_dados(db)
                            st.toast("Atualizado!")
                            st.rerun()

                with c4:
                    if st.button(":material/delete:", key=f"del_deb_{t['id']}"):
                        db["transacoes_debito"] = [x for x in db["transacoes_debito"] if x["id"] != t["id"]]
                        salvar_dados(db)
                        st.rerun()

# ==============================================================================
# TELA: DEVEDORES
# ==============================================================================
def pagina_devedores() -> None:
    """Tela: Devedores."""
    hero("Devedores", "Valores a receber, vencimentos de cada parcela e recebimentos registrados. O atraso é calculado pela data de vencimento.")

    hoje = hoje_br()
    nomes_cadastrados = sorted(list(set(d["nome"].strip().title() for d in db.get("devedores", []))))

    with st.expander("Adicionar nova cobrança", expanded=not db.get("devedores", [])):
        with st.form("form_novo_devedor", clear_on_submit=True):
            c1_nome, c2_nome = st.columns(2)
            nome_escolhido = c1_nome.selectbox("Pessoa já cadastrada", ["-- Nenhuma (digitar ao lado) --"] + nomes_cadastrados if nomes_cadastrados else ["Nenhuma cadastrada"])
            nome_digitado = c2_nome.text_input("Ou digite o nome de uma nova pessoa", placeholder="Ex: Rafael, Julia").strip()

            d1, d2 = st.columns(2)
            desc_p = d1.text_input("Descrição do que foi", placeholder="Ex: Óculos, Celular, Camisa").strip()
            forma_p = d2.selectbox("Forma do empréstimo", ["💳 Cartão de Crédito", "💸 PIX / Dinheiro"])

            d3, d4, d5, d6 = st.columns(4)
            val_p = d3.number_input("Valor total (R$)", min_value=1.0, value=100.0, step=50.0)
            parc_total = d4.number_input("Número de parcelas", min_value=1, max_value=60, value=1, step=1)
            val_parc_manual = d5.number_input("Valor de cada parcela (R$)", min_value=0.0, value=0.0, step=10.0, help="Deixe 0,00 para dividir o total igualmente pelas parcelas.")
            valor_ja_pago_inicial = d6.number_input("Já recebido até hoje (R$)", min_value=0.0, value=0.0, step=50.0)

            d7, d8 = st.columns(2)
            data_emp = d7.date_input("Data da compra / empréstimo", value=hoje, format="DD/MM/YYYY")
            prim_venc = d8.date_input("Vencimento da 1ª parcela", value=_add_meses(hoje, 1), format="DD/MM/YYYY",
                                      help="As demais parcelas vencem no mesmo dia dos meses seguintes.")

            if st.form_submit_button("Cadastrar cobrança", width="stretch", type="primary"):
                nome_final = nome_digitado.title() if nome_digitado else (nome_escolhido.strip().title() if nome_escolhido not in ["-- Nenhuma (digitar ao lado) --", "Nenhuma cadastrada"] else None)
                if not nome_final:
                    st.error("Informe o nome da pessoa.")
                else:
                    parc_calc = float(val_parc_manual) if val_parc_manual > 0 else (float(val_p) / int(parc_total))
                    db.setdefault("devedores", []).append({
                        "id": int(datetime.now().timestamp() * 1000), "nome": nome_final,
                        "descricao": desc_p if desc_p else "Empréstimo", "forma": forma_p,
                        "valor_total": float(val_p), "parcelas_total": int(parc_total),
                        "valor_parcela": float(parc_calc), "total_pago_reais": float(valor_ja_pago_inicial),
                        "parcelas_pagas": int(float(valor_ja_pago_inicial) / parc_calc) if parc_calc > 0 else 0,
                        "data_emprestimo": data_emp.strftime("%Y-%m-%d"),
                        "primeiro_vencimento": prim_venc.strftime("%Y-%m-%d"),
                        "data_vencimento": prim_venc.strftime("%Y-%m-%d"),
                        "dia_vencimento": int(prim_venc.day),
                        "pagamentos": [], "status": "quitado" if float(valor_ja_pago_inicial) >= float(val_p) - 0.05 else "pendente"
                    })
                    salvar_dados(db)
                    st.toast("Cobrança cadastrada.", icon="✅")
                    st.rerun()

    devedores_lista = db.get("devedores", [])
    if not devedores_lista:
        vazio("Ninguém está te devendo no momento.")
    else:
        # ---- resumo geral ----
        infos_all = [calcular_atraso_real_divida(d) for d in devedores_lista]
        tot_receber = sum(i["falta_total"] for i in infos_all)
        tot_atrasado = sum(i["valor_atraso"] for i in infos_all)
        chave_hoje = hoje.strftime("%Y-%m")
        md(f"""
        <div class="stats">
          <div class="stat"><div class="stat-n" style="color:#E8EBF4">{fmt_moeda(tot_receber)}</div><div class="stat-l">Total a receber</div></div>
          <div class="stat"><div class="stat-n" style="color:#FB7185">{fmt_moeda(tot_atrasado)}</div><div class="stat-l">Em atraso (parcelas vencidas)</div></div>
          <div class="stat"><div class="stat-n" style="color:#60A5FA">{fmt_moeda(previsto_devedores_no_mes(chave_hoje))}</div><div class="stat-l">Parcelas que vencem em {MESES_PT[hoje.month-1]}</div></div>
          <div class="stat"><div class="stat-n" style="color:#34D399">{fmt_moeda(recebido_devedores_no_mes(chave_hoje))}</div><div class="stat-l">Recebido em {MESES_PT[hoje.month-1]}</div></div>
        </div>
        """)

        mes_hoje_txt = MESES_PT[hoje.month-1]
        resumo_pessoas = {}
        for d in devedores_lista:
            if calcular_atraso_real_divida(d)["status"] == "quitado":
                continue
            nome_p = d["nome"].strip().title()
            rp = resumo_pessoas.setdefault(nome_p, {"previsto": 0.0, "recebido": 0.0, "atraso": 0.0, "falta": 0.0})
            inf_p = calcular_atraso_real_divida(d)
            rp["falta"] += inf_p["falta_total"]
            rp["atraso"] += inf_p["valor_atraso"]
            v_parc_p = _parcela_divida(d)
            rp["previsto"] += sum(v_parc_p for dt_v in vencimentos_divida(d) if dt_v.strftime("%Y-%m") == chave_hoje)
            rp["recebido"] += sum(float(pg.get("valor", 0.0)) for pg in d.get("pagamentos", []) if str(pg.get("data", "")).startswith(chave_hoje))

        linhas_pessoas = []
        for nome_p, rp in sorted(resumo_pessoas.items(), key=lambda kv: -kv[1]["falta"]):
            ainda_mes = max(0.0, rp["previsto"] - rp["recebido"])
            cor_atr = "#FB7185" if rp["atraso"] > 0.005 else "#7A8299"
            linhas_pessoas.append(
                f"<tr><td><div class='dv-nome'><span class='avatar' style='width:34px;height:34px;font-size:.74rem;background:rgba(139,92,246,.12);color:#A78BFA'>{html.escape(nome_p[:2].upper())}</span>{html.escape(nome_p)}</div></td>"
                f"<td class='num'>{fmt_moeda(rp['previsto'])}</td>"
                f"<td class='num' style='color:#34D399'>{fmt_moeda(rp['recebido'])}</td>"
                f"<td class='num' style='color:#60A5FA'>{fmt_moeda(ainda_mes)}</td>"
                f"<td class='num' style='color:{cor_atr}'>{fmt_moeda(rp['atraso'])}</td>"
                f"<td class='num dv-total'>{fmt_moeda(rp['falta'])}</td></tr>"
            )
        md(
            "<div class='sec'><div class='sec-t'>Quanto cada pessoa me deve no mês</div>"
            f"<div class='sec-sub'>Parcelas com vencimento em {mes_hoje_txt} e o que já foi recebido delas.</div></div>"
            "<div class='dv-wrap'><table class='dv-table'><thead><tr>"
            f"<th>Pessoa</th><th class='num'>Vence em {mes_hoje_txt}</th><th class='num'>Já pagou no mês</th>"
            "<th class='num'>Ainda deve do mês</th><th class='num'>Em atraso</th><th class='num'>Total em aberto</th>"
            "</tr></thead><tbody>" + "".join(linhas_pessoas) + "</tbody></table></div>"
        )

        devedores_quitados = [d for d in devedores_lista if calcular_atraso_real_divida(d)["status"] == "quitado"]
        pessoas_agrupadas = {}
        for d in devedores_lista:
            if calcular_atraso_real_divida(d)["status"] == "quitado":
                continue
            pessoas_agrupadas.setdefault(d["nome"].strip().title(), []).append(d)

        for nome_pessoa, dividas in sorted(pessoas_agrupadas.items()):
            tot_falta = sum(calcular_atraso_real_divida(it)["falta_total"] for it in dividas)
            tot_atraso = sum(calcular_atraso_real_divida(it)["valor_atraso"] for it in dividas)
            cor_topo = "#FB7185" if tot_atraso > 0 else ("#60A5FA" if tot_falta > 0 else "#34D399")
            md(f"""
            <div class="person">
              <div style="display:flex;align-items:center;gap:12px">
                <div class="avatar" style="background:rgba(139,92,246,.12);color:#A78BFA">{html.escape(nome_pessoa[:2].upper())}</div>
                <div style="font-size:1.05rem;font-weight:800;color:#E8EBF4;letter-spacing:-.01em">{html.escape(nome_pessoa)}</div>
              </div>
              <div style="font-size:.88rem;font-weight:600;color:#8B93A7">Total que deve: <b style="color:{cor_topo};font-size:1.02rem">{fmt_moeda(tot_falta)}</b></div>
            </div>
            """)

            for dev in dividas:
                info = calcular_atraso_real_divida(dev)
                forma_tag = dev.get("forma", "💳 Cartão de Crédito")
                forma_txt = "Cartão" if "Cartão" in forma_tag else "PIX / Dinheiro"
                forma_class = "chip-cartao" if "Cartão" in forma_tag else "chip-pix"
                dt_emp_str = dev.get("data_emprestimo", dev.get("data", "2026-01-01"))
                pagamentos = dev.get("pagamentos", [])
                soma_pgtos = sum(float(p.get("valor", 0.0)) for p in pagamentos)
                valor_inicial = max(0.0, info["total_pago"] - soma_pgtos)

                with st.container(border=True):
                    c_desc, c_parc, c_val, c_abater, c_acoes = st.columns([1.9, 1.2, 1.4, 1.0, 1.1], vertical_alignment="center")
                    with c_desc:
                        md(f"""
                        <div>
                          <div class="asset-tk">{html.escape(dev['descricao'])} <span class="chip {forma_class}">{forma_txt}</span></div>
                          <div style="margin-top:5px">{info['badge']}</div>
                          <div class="asset-sub" style="margin-top:4px">Início {datetime.strptime(dt_emp_str, '%Y-%m-%d').strftime('%d/%m/%Y')} · {info['msg_detalhe']}</div>
                          <div style="margin:8px 0 4px;max-width:340px">{barra_progresso((info['total_pago'] / info['total_contratado'] * 100) if info['total_contratado'] > 0 else 0, None, 6)}</div>
                        </div>
                        """)

                    with c_parc:
                        if info["status"] == "quitado":
                            md(f"<div class='cell-l'>Total recebido</div><div class='cell-big' style='color:#34D399'>{fmt_moeda(info['total_pago'])}</div>")
                        else:
                            md(f"""
                            <div>
                              <div class="cell-l">{dev['parcelas_total']}x de</div>
                              <div class="cell-big">{fmt_moeda(info['v_parc'])}</div>
                              <div class="cell-l" style="margin-top:3px">Recebido: <b style="color:#34D399">{fmt_moeda(info['total_pago'])}</b></div>
                            </div>
                            """)

                    with c_val:
                        if info["status"] == "quitado":
                            md("<div class='cell-l'>Situação</div><div class='cell-big' style='color:#34D399'>Quitado</div>")
                        elif info["valor_atraso"] > 0:
                            md(f"""
                            <div>
                              <div class="cell-l">Em atraso</div>
                              <div class="cell-big" style="color:#FB7185">{fmt_moeda(info['valor_atraso'])}</div>
                              <div class="cell-l" style="margin-top:3px">Falta no total: <b style="color:#E8EBF4">{fmt_moeda(info['falta_total'])}</b></div>
                            </div>
                            """)
                        else:
                            md(f"""
                            <div>
                              <div class="cell-l">Próxima parcela</div>
                              <div class="cell-big">{fmt_moeda(min(info['v_parc'], info['falta_total']))}</div>
                              <div class="cell-l" style="margin-top:3px">Vence em <b style="color:#E8EBF4">{info['proximo_venc'].strftime('%d/%m/%Y') if info['proximo_venc'] else '—'}</b></div>
                            </div>
                            """)

                    with c_abater:
                        if info["status"] != "quitado":
                            with st.popover("Receber", icon=":material/payments:", width="stretch"):
                                st.markdown("**Registrar recebimento**")
                                st.caption(f"Parcela: {fmt_moeda(info['v_parc'])} · Falta no total: {fmt_moeda(info['falta_total'])}")
                                v_abt = st.number_input(
                                    "Valor recebido (R$)", min_value=0.01, max_value=float(max(0.01, info["falta_total"])),
                                    value=float(max(0.01, min(info["v_parc"], info["falta_total"]))), step=10.0, key=f"abt_{dev['id']}")
                                dt_abt = st.date_input("Data do recebimento", value=hoje, format="DD/MM/YYYY", key=f"dt_abt_{dev['id']}")
                                if st.button("Confirmar recebimento", key=f"btn_abt_{dev['id']}", type="primary", width="stretch"):
                                    novo_p = info["total_pago"] + float(v_abt)
                                    dev["total_pago_reais"] = round(float(novo_p), 2)
                                    dev.setdefault("pagamentos", []).append({"data": dt_abt.strftime("%Y-%m-%d"), "valor": float(v_abt)})
                                    dev["parcelas_pagas"] = int(novo_p / info["v_parc"]) if info["v_parc"] > 0 else 0
                                    dev["status"] = "quitado" if novo_p >= info["total_contratado"] - 0.05 else "pendente"
                                    salvar_dados(db)
                                    st.toast("Recebimento registrado.", icon="✅")
                                    st.rerun()

                    with c_acoes:
                        col_ed, col_dl = st.columns(2)
                        with col_ed:
                            with st.popover(":material/edit:", width="stretch", help="Editar cobrança"):
                                st.markdown("**Editar cobrança**")
                                ed_n = st.text_input("Nome", value=dev["nome"], key=f"ed_n_{dev['id']}")
                                ed_d = st.text_input("Descrição", value=dev["descricao"], key=f"ed_d_{dev['id']}")
                                ed_v = st.number_input("Valor total (R$)", min_value=1.0, value=float(dev["valor_total"]), key=f"ed_v_{dev['id']}")
                                ed_np = st.number_input("Nº de parcelas", min_value=1, max_value=60, value=int(dev["parcelas_total"]), key=f"ed_np_{dev['id']}")
                                ed_vp = st.number_input("Valor da parcela (R$)", min_value=0.01, value=float(info["v_parc"]), key=f"ed_vp_{dev['id']}")
                                try:
                                    _pv = datetime.strptime(str(dev.get("primeiro_vencimento") or dev.get("data_vencimento") or dt_emp_str), "%Y-%m-%d").date()
                                except Exception:
                                    _pv = hoje
                                ed_pv = st.date_input("Vencimento da 1ª parcela", value=_pv, format="DD/MM/YYYY", key=f"ed_pv_{dev['id']}")
                                ed_ini = st.number_input("Recebido antes do cadastro (R$)", min_value=0.0, value=float(valor_inicial), key=f"ed_ini_{dev['id']}",
                                                         help="Valor já recebido antes de começar a registrar aqui. Os recebimentos com data ficam no histórico.")
                                if st.button("Salvar alterações", key=f"btn_e_dev_{dev['id']}", type="primary", width="stretch"):
                                    dev["nome"] = ed_n.strip().title()
                                    dev["descricao"] = ed_d
                                    dev["valor_total"] = float(ed_v)
                                    dev["parcelas_total"] = int(ed_np)
                                    dev["valor_parcela"] = float(ed_vp)
                                    dev["primeiro_vencimento"] = ed_pv.strftime("%Y-%m-%d")
                                    dev["data_vencimento"] = ed_pv.strftime("%Y-%m-%d")
                                    dev["dia_vencimento"] = int(ed_pv.day)
                                    dev["total_pago_reais"] = round(float(ed_ini) + soma_pgtos, 2)
                                    dev["parcelas_pagas"] = int(dev["total_pago_reais"] / float(ed_vp)) if float(ed_vp) > 0 else 0
                                    dev["status"] = "quitado" if dev["total_pago_reais"] >= float(ed_v) - 0.05 else "pendente"
                                    salvar_dados(db)
                                    st.toast("Cobrança atualizada.", icon="✅")
                                    st.rerun()
                        with col_dl:
                            with st.popover(":material/delete:", width="stretch", help="Excluir cobrança"):
                                st.markdown("**Excluir esta cobrança?**")
                                st.caption("Os recebimentos registrados nela também serão removidos.")
                                if st.button("Sim, excluir", key=f"del_dev_{dev['id']}", type="primary", width="stretch"):
                                    db["devedores"] = [x for x in db["devedores"] if x["id"] != dev["id"]]
                                    salvar_dados(db)
                                    st.rerun()

                    # ---- histórico de recebimentos (data + valor), com ajuste/remoção ----
                    if pagamentos or valor_inicial > 0:
                        with st.expander(f"Histórico de recebimentos ({len(pagamentos)})"):
                            if valor_inicial > 0:
                                st.caption(f"Recebido antes do cadastro: {fmt_moeda(valor_inicial)}")
                            for pi, pg in sorted(enumerate(pagamentos), key=lambda t: str(t[1].get("data", ""))):
                                try:
                                    dt_pg_txt = datetime.strptime(str(pg["data"]), "%Y-%m-%d").strftime("%d/%m/%Y")
                                except Exception:
                                    dt_pg_txt = str(pg.get("data", ""))
                                h1, h2, h3, h4 = st.columns([1.2, 1.2, 0.6, 0.6], vertical_alignment="center")
                                h1.markdown(f"<div class='cell-l'>Data</div><div class='cell-v'>{dt_pg_txt}</div>", unsafe_allow_html=True)
                                h2.markdown(f"<div class='cell-l'>Valor</div><div class='cell-v' style='color:#34D399'>{fmt_moeda(pg['valor'])}</div>", unsafe_allow_html=True)
                                with h3:
                                    with st.popover(":material/edit:", width="stretch", help="Ajustar data / valor"):
                                        st.markdown("**Ajustar recebimento**")
                                        try:
                                            _dpg = datetime.strptime(str(pg["data"]), "%Y-%m-%d").date()
                                        except Exception:
                                            _dpg = hoje
                                        n_dt = st.date_input("Data", value=_dpg, format="DD/MM/YYYY", key=f"pg_dt_{dev['id']}_{pi}")
                                        n_vl = st.number_input("Valor (R$)", min_value=0.01, value=float(pg["valor"]), step=10.0, key=f"pg_vl_{dev['id']}_{pi}")
                                        if st.button("Salvar", key=f"pg_sv_{dev['id']}_{pi}", type="primary", width="stretch"):
                                            delta = float(n_vl) - float(pg["valor"])
                                            pg["valor"] = float(n_vl)
                                            pg["data"] = n_dt.strftime("%Y-%m-%d")
                                            dev["total_pago_reais"] = round(max(0.0, float(dev.get("total_pago_reais", 0.0)) + delta), 2)
                                            dev["status"] = "quitado" if dev["total_pago_reais"] >= float(dev["valor_total"]) - 0.05 else "pendente"
                                            salvar_dados(db)
                                            st.toast("Recebimento ajustado.", icon="✅")
                                            st.rerun()
                                with h4:
                                    if st.button(":material/delete:", key=f"pg_del_{dev['id']}_{pi}", help="Remover este recebimento", width="stretch"):
                                        dev["total_pago_reais"] = round(max(0.0, float(dev.get("total_pago_reais", 0.0)) - float(pg["valor"])), 2)
                                        dev["pagamentos"] = [x for j, x in enumerate(dev["pagamentos"]) if j != pi]
                                        dev["status"] = "quitado" if dev["total_pago_reais"] >= float(dev["valor_total"]) - 0.05 else "pendente"
                                        salvar_dados(db)
                                        st.toast("Recebimento removido.", icon="🗑️")
                                        st.rerun()

        if devedores_quitados:
            secao("Histórico de quitados", "Cobranças já pagas por completo, com o último recebimento.")
            def _ultimo_pgto(d):
                return max((str(p.get("data", "")) for p in d.get("pagamentos", [])), default="")
            for dev in sorted(devedores_quitados, key=_ultimo_pgto, reverse=True):
                ult = _ultimo_pgto(dev)
                ult_txt = datetime.strptime(ult, "%Y-%m-%d").strftime("%d/%m/%Y") if ult else "—"
                tot_rec = calcular_atraso_real_divida(dev)["total_pago"]
                with st.container(border=True):
                    h_nome, h_tot, h_ult = st.columns([2.2, 1.4, 1.4], vertical_alignment="center")
                    h_nome.markdown(f"<div class='asset-tk'>{html.escape(dev['nome'].strip().title())}</div><div class='asset-sub'>{html.escape(dev['descricao'])} · {dev['parcelas_total']}x de {fmt_moeda(float(dev['valor_parcela']))}</div>", unsafe_allow_html=True)
                    h_tot.markdown(f"<div class='cell-l'>Total recebido</div><div class='cell-big' style='color:#34D399'>{fmt_moeda(tot_rec)}</div>", unsafe_allow_html=True)
                    h_ult.markdown(f"<div class='cell-l'>Último recebimento</div><div class='cell-big'>{ult_txt}</div>", unsafe_allow_html=True)

# ==============================================================================
# TELA: METAS
# ==============================================================================
def pagina_metas() -> None:
    """Tela: Metas."""
    meta_p = float(db.get("metas", {}).get("patrimonio", 100000.0))
    meta_r = float(db.get("metas", {}).get("renda_mensal", 1000.0))
    hero("Metas de Independência Financeira", "Defina seus objetivos patrimoniais e de renda passiva.")

    with st.form("form_metas"):
        c1, c2 = st.columns(2)
        n_patrimonio_str = c1.text_input("Meta de Patrimônio (R$)", value=fmt_num(meta_p, 2), help="Pode digitar com vírgula ou ponto (ex: 100.000,00 ou 100000,50)")
        n_renda_str = c2.text_input("Meta de Renda Mensal Desejada (R$)", value=fmt_num(meta_r, 2), help="Pode digitar com vírgula ou ponto (ex: 1.000,00 ou 1000,00)")

        if st.form_submit_button("Salvar novas metas", width="stretch", type="primary"):
            val_p_calc = parse_valor_moeda(n_patrimonio_str, meta_p)
            val_r_calc = parse_valor_moeda(n_renda_str, meta_r)
            if val_p_calc <= 0:
                st.error("Informe um valor válido para a meta de patrimônio.")
            else:
                db["metas"] = {"patrimonio": float(val_p_calc), "renda_mensal": float(val_r_calc)}
                salvar_dados(db)
                st.toast("Metas salvas com sucesso!", icon="🎯")
                st.rerun()

    pct = int((patrimonio_total / meta_p * 100)) if meta_p > 0 else 0
    falta_meta = max(0.0, meta_p - patrimonio_total)

    secao("Progresso das metas", "Onde você está em relação ao que definiu.")
    _meses12 = {f"{a:04d}-{m:02d}" for a, m in meses_ate(hoje_br().year, hoje_br().month, 12)}
    _rec12 = sum(float(p["valor"]) for p in db.get("proventos", []) if p.get("status") == "recebido" and p["data"][:7] in _meses12)
    _media12 = _rec12 / 12
    _pct_renda = (_media12 / meta_r * 100) if meta_r > 0 else 0.0
    col_g1, col_g2 = st.columns(2, gap="large")
    with col_g1:
        md(f"""
        <div class="meter-box">
          <div class="meter-top">
            <div><div class="meter-l">Patrimônio atual</div><div class="meter-v">{fmt_moeda(patrimonio_total)}</div></div>
            <div style="text-align:right"><div class="meter-l">Meta de patrimônio</div><div class="meter-v" style="color:#A78BFA;font-size:1.2rem">{fmt_moeda(meta_p)}</div></div>
          </div>
          {barra_progresso(pct, None, 12)}
          <div class="meter-f"><span><b>{pct}%</b> atingido</span><span>Faltam <b>{fmt_moeda(falta_meta)}</b></span></div>
        </div>
        """)
    with col_g2:
        md(f"""
        <div class="meter-box">
          <div class="meter-top">
            <div><div class="meter-l">Renda passiva média (12 meses)</div><div class="meter-v">{fmt_moeda(_media12)}</div></div>
            <div style="text-align:right"><div class="meter-l">Meta de renda mensal</div><div class="meter-v" style="color:#A78BFA;font-size:1.2rem">{fmt_moeda(meta_r)}</div></div>
          </div>
          {barra_progresso(_pct_renda, None, 12)}
          <div class="meter-f"><span><b>{min(_pct_renda, 999):.0f}%</b> da meta</span><span>Faltam <b>{fmt_moeda(max(0.0, meta_r - _media12))}</b> por mês</span></div>
        </div>
        """)
    md("<div class='insight'><div>A renda passiva é calculada com os proventos marcados como <b>recebidos</b> na tela Dividendos, divididos por 12 meses.</div></div>")

# ==============================================================================
# ROTAS: nome do menu -> função da página
# ==============================================================================
PAGINAS = {
    "Visão Geral": pagina_visao_geral,
    "Resumo": pagina_resumo_diagnostico,
    "Contas Fixas": pagina_contas_fixas,
    "Minha Carteira": pagina_carteira,
    "Dividendos": pagina_dividendos,
    "Cartão de Crédito": pagina_cartao,
    "Dívida Parcelada": pagina_divida_parcelada,
    "Movimentações": pagina_conta_debito,
    "Devedores": pagina_devedores,
    "Metas": pagina_metas,
}
PAGINAS[menu]()

# ==============================================================================
# RODAPÉ INSTITUCIONAL
# ==============================================================================
md(f"<div class='app-footer'>{APP_NOME} · {APP_SLOGAN}</div>")