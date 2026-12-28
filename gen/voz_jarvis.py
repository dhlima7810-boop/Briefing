#!/usr/bin/env python3
"""Jarvis neural narration for the Briefing Diario dashboard.

Reads the day's dataset JSON files, writes the narration script (narration.json) and the
narrated audio for each voice (voice_alex.json, voice_dora.json). Every unit of speech has a
key the dashboard page knows how to highlight.

Usage: python3 voz_jarvis.py <data_dir> <kokoro_dir> <out_dir>
  data_dir   holds weather.json market.json news.json ai_news.json dossier.json
             dossier_full.json geopolitics.json forces.json glossary.json faq.json brief.json
  kokoro_dir is the unpacked kokoro-multi-lang-v1_0 model from sherpa-onnx
Needs: pip install sherpa-onnx soundfile espeakng-loader phonemizer-fork ; ffmpeg on PATH.
"""
import base64, json, os, re, subprocess, sys, tempfile
import numpy as np

VOICES = {'alex': 43, 'dora': 42}          # Kokoro v1.0: pm_alex (male), pf_dora (female)
SPEED = 0.93
SENTENCE_GAP = 0.42                         # seconds of silence between sentences
MONTHS = ['janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho', 'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro']
MON3 = {m[:3]: i for i, m in enumerate(MONTHS)}
WEEKDAYS = ['segunda-feira', 'terça-feira', 'quarta-feira', 'quinta-feira', 'sexta-feira', 'sábado', 'domingo']

# words the Portuguese phonemizer would say wrong, spelled the way a Brazilian says them
SAY = [
    (r'\bbriefing\b', 'brífin'), (r'\bBriefing\b', 'Brífin'), (r'\bDheryck\b', 'Dérik'), (r'\bZyra\b', 'Záira'), (r'\bRyck\b', 'Rique'),
    (r'\bOpenAI\b', 'Ópen Ei Ai'), (r'\bChatGPT\b', 'Tchat G P T'), (r'\bGPT\b', 'G P T'),
    (r'\bDeepMind\b', 'Dip Maind'), (r'\bGoogle\b', 'Gúgou'), (r'\bGitHub\b', 'Guit Rãb'),
    (r'\bApple\b', 'Épou'), (r'\bAnthropic\b', 'Ântropic'), (r'\bClaude\b', 'Clód'),
    (r'\bGemini\b', 'Djêmini'), (r'\bBitcoin\b', 'Bitcóin'), (r'\bEthereum\b', 'Etérium'),
    (r'\bNasdaq\b', 'Násdac'), (r'\bTrump\b', 'Trâmp'), (r'\bMilei\b', 'Milêi'),
    (r'\bReuters\b', 'Róiters'), (r'\bBloomberg\b', 'Blúmberg'), (r'\bWall Street Journal\b', 'Uól Strit Djârnal'),
    (r'\bWashington Post\b', 'Uóchinton Pôust'), (r'\bWashington\b', 'Uóchinton'), (r'\bBusiness Insider\b', 'Bízness Insáider'),
    (r'\bThe Information\b', 'Di Informêichon'), (r'\bThe Register\b', 'Di Réjister'), (r'\bThe Verge\b', 'Di Vêrdj'),
    (r'\bTechCrunch\b', 'Téc Crântch'), (r'\bBig Technology\b', 'Big Tecnólodji'), (r'\bCathedral\b', 'Catídral'),
    (r'\bRevolut\b', 'Révolut'), (r'\bCohere\b', 'Corír'), (r'\bBrent\b', 'Brént'), (r'\bWhite House\b', 'Uáit Ráus'),
    (r'\bSiri\b', 'Síri'), (r'\biOS\b', 'ai ó és'), (r'\bCEO\b', 'C E O'), (r'\bIPO\b', 'I P O'), (r'\bSEC\b', 'S E C'),
    (r'\bDOGE\b', 'Dôudji'), (r'\bIA\b', 'I A'), (r'\bAI\b', 'Ei Ai'), (r'\bEUA\b', 'Estados Unidos'), (r'\bBTC\b', 'Bitcóin'),
    (r'\bB3\b', 'B três'), (r'\bCopom\b', 'Cópom'), (r'\bpts\b', 'pontos'), (r'\bp\.p\.', 'pontos percentuais'),
]

# ElevenLabs already says English names right; it only needs these
SAY_EL = [(r'\bZyra\b', 'Záira'), (r'\bRyck\b', 'Rique'), (r'\bDheryck\b', 'Dérik'), (r'\bIA\b', 'I A'), (r'\bEUA\b', 'Estados Unidos'),
          (r'\bpts\b', 'pontos'), (r'\bp\.p\.', 'pontos percentuais')]

def speakable(s, say=None, words=False):
    s = str(s or '')
    s = re.sub(r'(\d{1,2})/(\d{1,2})/(\d{4})', lambda m: f"{int(m[1])} de {MONTHS[int(m[2]) - 1]} de {m[3]}" if 1 <= int(m[2]) <= 12 else m[0], s)
    s = re.sub(r'(\d{1,2})/(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)/(\d{4})', lambda m: f"{int(m[1])} de {MONTHS[MON3[m[2].lower()]]} de {m[3]}", s, flags=re.I)
    s = re.sub(r'\b(jan|fev|mar|abr|mai|jun|jul|ago|set|out|nov|dez)/(\d{4})', lambda m: f"{MONTHS[MON3[m[1].lower()]]} de {m[2]}", s, flags=re.I)
    s = re.sub(r'\b(\d{1,2})/(\d{1,2})\b', lambda m: f"{int(m[1])} de {MONTHS[int(m[2]) - 1]}" if 1 <= int(m[2]) <= 12 else m[0], s)
    s = re.sub(r'(\d{4})-(\d{2})-(\d{2})', lambda m: f"{int(m[3])} de {MONTHS[int(m[2]) - 1]}", s)
    s = re.sub(r'US\$\s?(\d[\d.]*(?:,\d+)?)\s?(bi|bilhões|bilhão)\b', r'\1 bilhões de dólares', s)
    s = re.sub(r'US\$\s?(\d[\d.]*(?:,\d+)?)\s?(mi|milhões|milhão)\b', r'\1 milhões de dólares', s)
    s = re.sub(r'US\$\s?(\d[\d.]*(?:,\d+)?)', r'\1 dólares', s)
    s = re.sub(r'R\$\s?(\d[\d.]*(?:,\d+)?)\s?(bi|bilhões)\b', r'\1 bilhões de reais', s)
    s = re.sub(r'R\$\s?(\d[\d.]*(?:,\d+)?)', r'\1 reais', s)
    s = re.sub(r'\s*\((?:[A-Z]{2,}[/ -]?)+\)', '', s)
    s = re.sub(r'\ba\.a\.', 'ao ano', s)
    s = re.sub(r'(\d)\.(?=\d{3}\b)', r'\1', s)          # 167.921,80 -> 167921,80
    s = re.sub(r'(\d)\.(?=\d{3}\b)', r'\1', s)
    s = re.sub(r'(?<![\w.,])([+−-])(?=\d)', lambda m: 'mais ' if m[1] == '+' else 'menos ', s)
    s = s.replace('%', ' por cento')
    for pat, rep in (SAY if say is None else say):
        s = re.sub(pat, rep, s)
    s = re.sub(r'(\w)\s?[–—]\s?(\w)', r'\1, \2', s)
    s = re.sub(r'[▾▲▼·•"“”]', ' ', s)
    if words: s = por_extenso(s)
    return re.sub(r'\s+', ' ', s).strip()

# ---- numbers spelled out in Portuguese (for voices that read digits badly, like ElevenLabs Flash) ----
_UN = ['zero', 'um', 'dois', 'três', 'quatro', 'cinco', 'seis', 'sete', 'oito', 'nove', 'dez', 'onze', 'doze', 'treze',
       'catorze', 'quinze', 'dezesseis', 'dezessete', 'dezoito', 'dezenove']
_DEZ = ['', '', 'vinte', 'trinta', 'quarenta', 'cinquenta', 'sessenta', 'setenta', 'oitenta', 'noventa']
_CEN = ['', 'cento', 'duzentos', 'trezentos', 'quatrocentos', 'quinhentos', 'seiscentos', 'setecentos', 'oitocentos', 'novecentos']
_FEM = {'um': 'uma', 'dois': 'duas'}

def _ate999(n, fem=False):
    if n == 100: return 'cem'
    c, r = divmod(n, 100)
    parts = []
    if c:
        w = _CEN[c]
        parts.append(w[:-2] + 'as' if fem and c > 1 else w)
    if r:
        if r < 20: w = _UN[r]
        else:
            d, u = divmod(r, 10)
            w = _DEZ[d] + (' e ' + _UN[u] if u else '')
        if fem: w = ' '.join(_FEM.get(x, x) for x in w.split())
        parts.append(w)
    return ' e '.join(parts)

def extenso(n, fem=False):
    """int -> words: 166987 -> 'cento e sessenta e seis mil novecentos e oitenta e sete'."""
    n = int(n)
    if n < 0: return 'menos ' + extenso(-n, fem)
    if n < 1000: return _UN[n] if n == 0 else _ate999(n, fem)
    groups = []                                   # [(value, scale index)] from the top
    i = 0
    while n:
        n, g = divmod(n, 1000)
        if g: groups.append((g, i))
        i += 1
    groups.reverse()
    out = []
    for g, sc in groups:
        if sc == 0: w = _ate999(g, fem)
        elif sc == 1: w = 'mil' if g == 1 else _ate999(g, fem) + ' mil'
        else:
            nome = [('milhão', 'milhões'), ('bilhão', 'bilhões'), ('trilhão', 'trilhões')][min(sc, 4) - 2]
            w = _ate999(g) + ' ' + (nome[0] if g == 1 else nome[1])
        out.append((g, w))
    s = out[0][1]
    for k, (g, w) in enumerate(out[1:], 2):
        last = k == len(out)
        s += (' e ' if last and (g < 100 or g % 100 == 0) else ' ') + w     # 'mil e cem', 'mil duzentos e cinquenta'
    return s

def _decimais(d):
    """digits after the comma: '43' -> 'quarenta e três', '05' -> 'zero cinco', '648' -> 'seiscentos e quarenta e oito'."""
    zeros = len(d) - len(d.lstrip('0'))
    resto = d.lstrip('0')
    return ' '.join(['zero'] * zeros + ([extenso(int(resto))] if resto else []))

# nouns that make 'um/dois/duzentos' feminine: 'duas horas', 'duzentas pessoas'
_FEM_NOUN = r'(?:horas?|pessoas?|vezes|semanas?|toneladas?|libras?|ações|empresas?|vagas?|mortes?|vítimas?|crianças?|mulheres|cidades?|páginas?|unidades?|doses?|famílias?|escolas?|tropas?|casas?)'
_ORD_M = ['', 'primeiro', 'segundo', 'terceiro', 'quarto', 'quinto', 'sexto', 'sétimo', 'oitavo', 'nono', 'décimo']

def _num(m, fem_next):
    inteiro, dec = m.group(1), m.group(2)
    fem = bool(fem_next)
    w = extenso(int(inteiro), fem and not dec)
    if dec: w += ' vírgula ' + _decimais(dec)
    return w

def por_extenso(s):
    """Spell out every number left in an already 'speakable' sentence (dates, R$, %, thousands dots done before)."""
    # money with exactly 2 decimals: '5,64 reais' -> 'cinco reais e sessenta e quatro centavos'
    def money(m):
        i, c, moeda = int(m[1]), int(m[2]), m[3]
        um = {'reais': 'real', 'dólares': 'dólar', 'euros': 'euro'}[moeda]
        cent = extenso(c) + (' centavo' if c == 1 else ' centavos')
        if i == 0 and c: return cent
        return extenso(i) + ' ' + (um if i == 1 else moeda) + (' e ' + cent if c else '')
    s = re.sub(r'(?<![\d,])(\d+),(\d{2})\s(reais|dólares|euros)\b', money, s)
    # temperatures: 31°C, 18°
    s = re.sub(r'(\d+)\s?°\s?C?(?![A-Za-z])', lambda m: extenso(int(m[1])) + (' grau' if int(m[1]) == 1 else ' graus'), s)
    s = re.sub(r'(?<=[A-Za-z])-(?=\d)', ' ', s)      # GPT-4 -> GPT 4
    # ordinals: 1º, 2ª
    def ordinal(m):
        n = int(m[1])
        if not 1 <= n <= 10: return extenso(n)
        return _ORD_M[n][:-1] + 'a' if m[2] == 'ª' else _ORD_M[n]
    s = re.sub(r'\b(\d{1,2})\s?([ºª])', ordinal, s)
    # times: 17:00, 7:30, 14h, 14h30
    def hora(h, mi):
        h, mi = int(h), int(mi or 0)
        w = extenso(h, fem=True) + (' hora' if h in (0, 1) else ' horas')
        return w + (' e ' + extenso(mi) if mi else '')
    s = re.sub(r'\b(\d{1,2}):(\d{2})\b', lambda m: hora(m[1], m[2]) if int(m[1]) < 24 and int(m[2]) < 60 else m[0], s)
    s = re.sub(r'\b(\d{1,2})h(\d{2})?\b', lambda m: hora(m[1], m[2]) if int(m[1]) < 24 else m[0], s)
    # versions written with a dot: 'Gemini 2.5' -> 'dois ponto cinco'
    s = re.sub(r'(?<![\d,])(\d+)\.(\d{1,2})(?![\d])', lambda m: extenso(int(m[1])) + ' ponto ' + _decimais(m[2]), s)
    # everything else: 166987,43 / 2026 / 48 / COP30
    s = re.sub(r'(\d+)(?:,(\d+))?(?=(\s+(?:de\s+)?' + _FEM_NOUN + r'\b)?)',
               lambda m: ' ' + _num(m, m.group(3)) + ' ', s)
    return re.sub(r'\s+', ' ', s).replace(' ,', ',').replace(' .', '.').strip()

def arr(v):
    if isinstance(v, list): return v
    if isinstance(v, str) and v.strip().startswith('['):
        try:
            p = json.loads(v); return p if isinstance(p, list) else []
        except Exception: return []
    return []

def load(d, name):
    p = os.path.join(d, name + '.json')
    if not os.path.exists(p): return []
    data = json.load(open(p, encoding='utf-8'))
    if isinstance(data, dict):
        for k in ('rows', 'data', 'results'):
            if isinstance(data.get(k), list): return data[k]
        return []
    return data

def delta_words(r):
    v = re.sub(r'^[+−-]', '', str(r.get('delta', '')))
    t = r.get('trend')
    return f'em alta de {v}' if t == 'up' else f'em queda de {v}' if t == 'down' else v

def status_words(r):
    st = str(r.get('status', ''))
    if re.search('confirm', st, re.I): return ''
    if re.search('disput', st, re.I): return 'Informação disputada. '
    return f"Segundo {r.get('source', '')}. "

def limpa_leitura(s):
    """O texto da conclusão às vezes já começa com "Leitura do dia:"; o Ryck fala o rótulo uma vez só."""
    s = re.sub(r'^\s*(a\s+)?leitura do dia\s*[:.\u2013\u2014-]\s*', '', str(s or ''), flags=re.I)
    return s[:1].upper() + s[1:]


RAIN_MIN = 40  # same rule as site/page.html: from this chance on, the hour counts as "vai chover"

def rain_runs(hours):
    if not isinstance(hours, list) or len(hours) < 24: return None
    runs, s = [], -1
    for h in range(24):
        try: v = float(hours[h])
        except Exception: v = 0
        if v >= RAIN_MIN:
            if s < 0: s = h
        elif s >= 0: runs.append([s, h]); s = -1
    if s >= 0: runs.append([s, 24])
    out = []
    for r in runs:  # a dry gap of a single hour does not split a rainy stretch
        if out and r[0] - out[-1][1] <= 1: out[-1][1] = r[1]
        else: out.append(r)
    return out

def rain_speech(hours):
    """Same words as rainSpeech() in site/page.html."""
    runs = rain_runs(hours)
    if runs is None: return ''
    if not runs: return 'Nenhum horário com chuva provável.'
    if len(runs) == 1 and runs[0] == [0, 24]: return 'A chuva pode aparecer a qualquer hora do dia.'
    parts = [('da meia-noite' if a == 0 else 'da uma' if a == 1 else f'das {a}') + (' até a meia-noite' if b == 24 else f' às {b} horas') for a, b in runs]
    return 'A chuva é mais provável ' + (parts[0] if len(parts) == 1 else ', '.join(parts[:-1]) + ' e ' + parts[-1]) + '.'

def end_dot(t):
    t = str(t or '').strip()
    return t if not t or t[-1] in '.!?…' else t + '.'

def news_speech(r):
    """Same words as newsSpeech() in site/page.html: what happened, what is known, why it matters, what is uncertain.
    A story that continues from an earlier briefing tells only what changed."""
    out = [end_dot(r.get('headline'))]
    if r.get('since') and r.get('changed'):
        out.append(f"Esse assunto continua desde o briefing de {r.get('since')}. O que mudou: {end_dot(r.get('changed'))}")
    else:
        out.append(end_dot(r.get('what')))
        known = [end_dot(k.get('text')) for k in arr(r.get('known')) if isinstance(k, dict) and k.get('text')]
        if known: out.append('O que se sabe: ' + ' '.join(known))
    out.append('Por que importa: ' + end_dot(r.get('why')))
    if r.get('uncertain'): out.append('O que ainda é incerto: ' + end_dot(r.get('uncertain')))
    return ' '.join(x for x in out if x)

ESS_ORD = ['Primeiro', 'Segundo', 'Terceiro', 'Quarto', 'Quinto']
ESS_NUM = {3: 'três', 4: 'quatro', 5: 'cinco'}
def essential_speech(pts):
    """Same words as essentialSpeech() in site/page.html."""
    return f"Antes de tudo, o essencial de hoje, em {ESS_NUM.get(len(pts), len(pts))} pontos. " + ' '.join(f"{ESS_ORD[i]}: {end_dot(p.get('text'))}" for i, p in enumerate(pts))

def essentials(d):
    b, w = load(d, 'brief'), load(d, 'weather')
    fresh = b and w and str(b[0].get('date')) == str(w[0].get('date'))   # never yesterday's essentials with today's data
    pts = [p for p in arr(b[0].get('points')) if isinstance(p, dict) and p.get('text')][:5] if fresh else []
    if len(pts) >= 3: return pts
    return [{'text': r.get('headline'), 'ref': r.get('id')} for r in load(d, 'news')[:5] if r.get('headline')]

def build_units(d):
    U = []
    def add(key, kind, section, title, target, text, seq=None):
        if text and str(text).strip():
            U.append({'key': key, 'kind': kind, 'section': section, 'title': title, 'target': target, 'text': re.sub(r'\s+', ' ', str(text)).strip(), 'seq': seq})
    seq = [0]
    def b(key, section, title, target, text):          # a unit read in the briefing, in this order
        seq[0] += 1; add(key, 'brief', section, title, target, text, seq[0])

    weather = load(d, 'weather'); market = load(d, 'market'); news = load(d, 'news'); ai = load(d, 'ai_news')
    dossier = load(d, 'dossier'); memo = load(d, 'dossier_full'); geo = load(d, 'geopolitics'); forces = load(d, 'forces')

    # opening: three greetings; the page plays the one that fits the hour
    day = ''
    if weather:
        try:
            y, m, dd = str(weather[0].get('date', '')).split('-')
            import datetime
            wd = datetime.date(int(y), int(m), int(dd)).weekday()
            day = f"{WEEKDAYS[wd]}, {int(dd)} de {MONTHS[int(m) - 1]}"
        except Exception: day = ''
    for k, g in (('open_m', 'Bom dia'), ('open_t', 'Boa tarde'), ('open_n', 'Boa noite')):
        add(k, 'open', 'topo', 'Abertura', '#topo', f"{g}, Dheryck. Aqui é o seu briefing{' de ' + day if day else ''}. Vou direto ao ponto, e com calma. Se quiser perguntar algo, é só falar.")

    # the essentials first (3 to 5 points), so the main facts come before the details
    pts = essentials(d)
    if len(pts) >= 3: b('resumo', 'resumo', 'O essencial', '#bx-ess', essential_speech(pts))

    # weather
    if weather:
        for x in weather:
            for f in ('high', 'low', 'precip'):
                try: x[f] = round(float(x.get(f)))
                except Exception: pass
        d0 = weather[0]; rest = weather[1:] or [d0]
        hot = max(rest, key=lambda x: x.get('high', 0)); wet = max(rest, key=lambda x: x.get('precip', 0))
        b('clima', 'clima', 'Clima', '#bx-wx', f"Primeiro, o tempo em Guarulhos. Hoje, {str(d0.get('condition', '')).lower()}. Máxima de {d0.get('high')} graus, mínima de {d0.get('low')}. Chance de chuva de {d0.get('precip')} por cento. {(rain_speech(d0.get('hours')) + ' ') if d0.get('hours') else ''}{d0.get('tip', '')} Nos próximos dias, o mais quente é {str(hot.get('weekday', '')).lower()}, com {hot.get('high')} graus. E fique atento a {str(wet.get('weekday', '')).lower()}: {str(wet.get('condition', '')).lower()}, com {wet.get('precip')} por cento de chance de chuva.")
        for i, x in enumerate(weather):
            lab = x.get('day_label') if x.get('day_label') in ('Hoje', 'Amanhã') else ''
            add(f'w{i}', 'answer', 'clima', 'Clima', '#bx-wx', f"{(lab + ', ') if lab else ''}{str(x.get('weekday', '')).lower()}: {str(x.get('condition', '')).lower()}, máxima de {x.get('high')} e mínima de {x.get('low')} graus, com {x.get('precip')} por cento de chance de chuva. {(rain_speech(x.get('hours')) + ' ') if x.get('hours') else ''}{x.get('tip', '')}")
        add('week', 'answer', 'clima', 'Clima', '#bx-wx', 'A semana em Guarulhos. ' + '. '.join(f"{x.get('day_label') if x.get('day_label') in ('Hoje', 'Amanhã') else str(x.get('weekday', '')).lower()}: {str(x.get('condition', '')).lower()}, {x.get('high')} graus" for x in weather) + '.')

    # market
    if market:
        b('intro_mercado', 'mercado', 'Mercado', '#mercado', 'Agora, o mercado. E hoje ele conta uma história.')
        for i, r in enumerate(market):
            b(f'm{i}', 'mercado', 'Mercado', f'[data-step="m{i}"]', f"{r.get('label')}: {r.get('value')}, {delta_words(r)}. {r.get('why', '')}")
        add('list_market', 'answer', 'mercado', 'Mercado', '#mercado', 'O mercado no último fechamento. ' + '. '.join(f"{r.get('label')}, {r.get('value')}, {delta_words(r)}" for r in market) + '. Pergunte sobre qualquer um e eu explico o motivo.')

    # news
    if news:
        b('intro_noticias', 'noticias', 'Notícias', '#noticias', 'Vamos às cinco notícias que mais pesam hoje.')
        for i, r in enumerate(news):
            b(f'n{i}', 'noticias', 'Notícias', f'[data-step="n{i}"]', news_speech(r))
        add('list_news', 'answer', 'noticias', 'Notícias', '#noticias', 'As notícias de hoje. ' + '. '.join(str(r.get('headline')) for r in news) + '. Quer que eu explique alguma?')

    # AI
    if ai:
        man = [(i, r) for i, r in enumerate(ai) if r.get('kind') != 'Bastidores']
        bas = [(i, r) for i, r in enumerate(ai) if r.get('kind') == 'Bastidores']
        if man: b('intro_ia', 'ia', 'Inteligência artificial', '#ia', 'Agora, inteligência artificial. Primeiro, as manchetes.')
        for i, r in man:
            b(f'ai{i}', 'ia', 'Inteligência artificial', f'[data-step="ai{i}"]', f"{r.get('headline')}. {status_words(r)}{r.get('summary', '')} {r.get('detail', '')} Como aplicar: {r.get('apply', '')}")
        if bas: b('intro_bastidores', 'ia', 'Inteligência artificial', '#ia', 'E agora, os bastidores. O que circula nos corredores, e ainda não é oficial.')
        for i, r in bas:
            b(f'ai{i}', 'ia', 'Inteligência artificial', f'[data-step="ai{i}"]', f"{r.get('headline')}. {status_words(r)}{r.get('summary', '')} {r.get('detail', '')}")
        add('list_ai_man', 'answer', 'ia', 'Inteligência artificial', '#ia', 'As manchetes de inteligência artificial hoje. ' + '. '.join(str(r.get('headline')) for _, r in man) + '. Quer que eu detalhe alguma?')
        add('list_ai_bas', 'answer', 'ia', 'Inteligência artificial', '#ia', 'Nos bastidores da inteligência artificial hoje. ' + '. '.join(str(r.get('headline')) for _, r in bas) + '. Quer que eu detalhe alguma?')

    # power dossier
    if dossier:
        b('intro_dossie', 'dossie', 'Dossiê de poder', '#dossie', 'Agora, o dossiê de poder.')
        for i, r in enumerate(dossier):
            b(f'd{i}', 'dossie', 'Dossiê de poder', f'[data-step="d{i}"]', f"Bloco {r.get('block')}, {r.get('country')}. {r.get('summary', '')}")
            for j, e in enumerate(arr(r.get('events'))):
                add(f'd{i}e{j}', 'answer', 'dossie', 'Dossiê de poder', f'[data-step="d{i}"]', f"{e.get('date', '')}. {e.get('headline', '')}. {e.get('detail', '')}")
    if memo:
        rows = sorted(memo, key=lambda r: float(r.get('order', 0) or 0))
        b('intro_memo', 'dossie-completo', 'Dossiê completo', '#dossie-completo', f'E agora, o dossiê completo, em {len(rows)} capítulos.')
        for i, r in enumerate(rows):
            b(f'c{i}', 'dossie-completo', 'Dossiê completo', f'[data-step="c{i}"]', f"Capítulo {i + 1}. {r.get('title', '')}. {r.get('body', '')}")

    # geopolitics
    if geo:
        g = geo[0]
        b('intro_geo', 'geopolitica', 'Geopolítica', '#geopolitica', 'Para fechar, a geopolítica financeira.')
        b('geo_intro', 'geopolitica', 'Geopolítica', '#bx-geo-intro', g.get('intro', ''))
        for i, p in enumerate(arr(g.get('points'))):
            b(f'p{i}', 'geopolitica', 'Geopolítica', f'[data-step="p{i}"]', re.sub(r'^\d+\.\s*', '', str(p.get('heading', ''))) + '. ' + str(p.get('body', '')))
        if forces:
            fronts = list(dict.fromkeys(r.get('front') for r in forces))
            txt = 'No mapa de forças: ' + '. '.join(f + ' pressiona ' + '; '.join(f"{r.get('asset')}, que {r.get('effect')}" for r in forces if r.get('front') == f) for f in fronts) + '.'
            b('forces', 'geopolitica', 'Geopolítica', '#bx-fside', txt)
        b('leitura', 'geopolitica', 'Geopolítica', '#leitura', 'A leitura do dia. ' + limpa_leitura(g.get('conclusion', '')))
        add('fecho_dia', 'close', 'geopolitica', 'Geopolítica', '#leitura', 'É isso. Tenha um ótimo dia.')
        add('fecho_fds', 'close', 'geopolitica', 'Geopolítica', '#leitura', 'É isso. Bom fim de semana.')

    # fixed phrases of the conversation
    add('ph_not_found', 'phrase', 'topo', 'Resposta', '#topo', 'Isso não está no briefing de hoje. Posso explicar os termos que aparecem nele, ou falar de clima, mercado, notícias, inteligência artificial, dossiê ou geopolítica.')
    for i, r in enumerate(load(d, 'glossary')):
        if r.get('text'):
            sec = r.get('section') or 'mercado'
            add(f'g{i}', 'answer', sec, 'Glossário', '#' + sec, str(r['text']))
    for i, r in enumerate(load(d, 'faq')):
        if r.get('a'):
            sec = r.get('section') or 'noticias'
            add(f'f{i}', 'answer', sec, 'Pergunta', '#' + sec, str(r['a']))
    # a question asked in the middle of the briefing: answer, then go back to where it stopped
    add('ph_sobre', 'phrase', 'topo', 'Resposta', '#topo', 'Sobre a sua pergunta.')
    add('ph_voltando', 'phrase', 'topo', 'Resposta', '#topo', 'Voltando ao briefing.')
    add('ph_stop', 'phrase', 'topo', 'Resposta', '#topo', 'Tudo bem. Estou aqui quando precisar.')
    add('ph_nothing', 'phrase', 'topo', 'Resposta', '#topo', 'Não tenho nada pausado. Quer que eu comece o briefing?')
    return U

_TTS = None
_BACK = None
_TOK = None
def engine(kdir):
    global _TTS, _BACK, _TOK
    if _TTS is None:
        import espeakng_loader, sherpa_onnx
        from phonemizer.backend.espeak.wrapper import EspeakWrapper
        EspeakWrapper.set_library(espeakng_loader.get_library_path()); EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
        from phonemizer.backend import EspeakBackend
        _BACK = EspeakBackend('pt-br', preserve_punctuation=True, with_stress=True)
        _TOK = set()
        for line in open(os.path.join(kdir, 'tokens.txt'), encoding='utf-8'):
            p = line.rstrip('\n').rsplit(' ', 1)
            if len(p) == 2: _TOK.add(p[0] if p[0] else ' ')
        cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
            model=os.path.join(kdir, 'model.onnx'), voices=os.path.join(kdir, 'voices.bin'), tokens=os.path.join(kdir, 'tokens.txt'),
            data_dir=os.path.join(kdir, 'espeak-ng-data'), dict_dir=os.path.join(kdir, 'dict'), lexicon=os.path.join(kdir, 'lexicon-us-en.txt')),
            num_threads=int(os.environ.get('VOZ_THREADS') or max(2, os.cpu_count() or 2))))
        _TTS = sherpa_onnx.OfflineTts(cfg)
    return _TTS

def synth(text, sid, kdir):
    import sherpa_onnx
    tts = engine(kdir)
    sentences = [p.strip() for p in re.split(r'(?<=[.!?:])\s+', speakable(text)) if p.strip()]
    out, sr = [], 24000
    for s in sentences:
        ph = _BACK.phonemize([s], njobs=1)[0].strip()
        toks = [c for c in ph if c in _TOK]
        if not toks: continue
        g = sherpa_onnx.GenerationConfig(); g.sid = sid; g.speed = SPEED; g.tokens = [toks]
        a = tts.generate('', config=g); sr = a.sample_rate
        out.append(np.asarray(a.samples, dtype=np.float32)); out.append(np.zeros(int(sr * SENTENCE_GAP), dtype=np.float32))
    if not out: return None, sr
    x = np.concatenate(out)
    peak = float(np.max(np.abs(x))) or 1.0
    return (x / peak * 0.92).astype(np.float32), sr

BITRATE = os.environ.get('VOZ_BITRATE', '24k')

# ElevenLabs: when ELEVENLABS_API_KEY exists, the voice 'caio' (files audio/caio/) is narrated by
# ElevenLabs voice Caio . It is all or nothing: if any unit fails (no credit, network), no Caio
# files are written today and the page offers only James and Dora (both free). Dora stays Kokoro.
EL_KEY = os.environ.get('ELEVENLABS_API_KEY', '').strip()
EL_VOICE = os.environ.get('ELEVENLABS_VOICE', 'Vo3lgHqRkD6mBfAYzAGm')     # Caio - Conversational, Witty, Brazilian
EL_MODEL = os.environ.get('ELEVENLABS_MODEL', 'eleven_flash_v2_5')
EL_FOR = 'caio'

def el_mp3(text):
    import urllib.request
    body = json.dumps({'text': speakable(text, SAY_EL, words=True), 'model_id': EL_MODEL, 'language_code': 'pt',
                       'voice_settings': {'stability': 0.5, 'similarity_boost': 0.75, 'speed': 0.97}}).encode()
    req = urllib.request.Request(f'https://api.elevenlabs.io/v1/text-to-speech/{EL_VOICE}?output_format=mp3_22050_32',
                                 data=body, headers={'xi-api-key': EL_KEY, 'Content-Type': 'application/json', 'Accept': 'audio/mpeg'})
    for tent in range(3):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception as e:
            code = getattr(e, 'code', None)
            if code in (401, 402, 403, 422) or tent == 2: raise
            import time; time.sleep(3 * (tent + 1))

def mp3_secs(b):
    with tempfile.NamedTemporaryFile(suffix='.mp3') as f:
        f.write(b); f.flush()
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', f.name], capture_output=True, text=True)
        try: return float(r.stdout.strip())
        except ValueError: return 0.0

def eleven_voice(units):
    """[(unit, mp3 bytes, secs)] for every unit, or None if ElevenLabs is off or failed."""
    if not EL_KEY: return None
    out = []
    try:
        for u in units:
            if not speakable(u['text'], SAY_EL): continue
            b = el_mp3(u['text']); out.append((u, b, mp3_secs(b)))
    except Exception as e:
        print(f'::warning::ElevenLabs falhou ({getattr(e, "code", "") or e}); hoje sem a voz Caio (James e Dora seguem).')
        return None
    print(f'ElevenLabs: {len(out)} trechos, {sum(len(speakable(u["text"], SAY_EL, words=True)) for u, _, _ in out)} caracteres')
    return out

def to_mp3_bytes(x, sr):
    import soundfile as sf
    with tempfile.TemporaryDirectory() as t:
        w = os.path.join(t, 'a.wav'); m = os.path.join(t, 'a.mp3')
        sf.write(w, x, sr, subtype='PCM_16')
        subprocess.run(['ffmpeg', '-loglevel', 'error', '-y', '-i', w, '-ac', '1', '-ar', '24000', '-b:a', BITRATE, m], check=True)
        return open(m, 'rb').read()

def to_mp3_b64(x, sr):
    return base64.b64encode(to_mp3_bytes(x, sr)).decode('ascii')

def main():
    # VOZ_FILES=1 writes one MP3 per unit in <out_dir>/audio/<voice>/<key>.mp3 (used by the standalone site);
    # otherwise writes voice_<voice>.json with base64 MP3s (used by the claude.ai dashboard).
    # VOZ_ONLY=alex (or dora, caio) renders just one voice, so two processes can run in parallel.
    data_dir, kdir, out_dir = sys.argv[1], sys.argv[2], sys.argv[3]
    as_files = os.environ.get('VOZ_FILES') == '1'
    only = os.environ.get('VOZ_ONLY')
    os.makedirs(out_dir, exist_ok=True)
    units = build_units(data_dir)
    json.dump(units, open(os.path.join(out_dir, 'narration.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    print('units:', len(units))
    for name, sid in list(VOICES.items()) + [(EL_FOR, None)]:
        if only and name != only: continue
        el = eleven_voice(units) if name == EL_FOR else None
        if name == EL_FOR and el is None:
            print(f'{name}: sem ElevenLabs hoje, nenhum arquivo gravado'); continue
        rows, total = [], 0.0
        adir = os.path.join(out_dir, 'audio', name)
        if as_files: os.makedirs(adir, exist_ok=True)
        if el is not None:
            for u, b, secs in el:
                total += secs
                if as_files: open(os.path.join(adir, u['key'] + '.mp3'), 'wb').write(b)
                else: rows.append({'key': u['key'], 'secs': round(secs, 2), 'mp3': base64.b64encode(b).decode('ascii')})
        for u in (units if el is None else []):
            x, sr = synth(u['text'], sid, kdir)
            if x is None: continue
            total += len(x) / sr
            if as_files:
                open(os.path.join(adir, u['key'] + '.mp3'), 'wb').write(to_mp3_bytes(x, sr))
            else:
                rows.append({'key': u['key'], 'secs': round(len(x) / sr, 2), 'mp3': to_mp3_b64(x, sr)})
        if as_files:
            print(f'audio/{name}: {len(os.listdir(adir))} files, {total / 60:.1f} min')
        else:
            p = os.path.join(out_dir, f'voice_{name}.json')
            json.dump(rows, open(p, 'w'), separators=(',', ':'))
            print(f'voice_{name}.json: {len(rows)} units, {total / 60:.1f} min, {os.path.getsize(p) / 1e6:.2f} MB')

if __name__ == '__main__':
    main()
