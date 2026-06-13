#!/usr/bin/env python3
"""
InfoPiguła filter — pobiera dzienny newsletter z o2.pl (IMAP), filtruje przez
Claude Code i odsyła skrót na własną skrzynkę (SMTP).

Cron: codziennie 07:00, pon–sob. Niedziela = pomijane.
Brak maila w dzień pon–sob -> wysyła powiadomienie o braku.

Dane logowania ze zmiennych środowiskowych (NIE w kodzie):
    O2_USER  — np. estpil@o2.pl
    O2_PASS  — hasło do aplikacji z o2.pl
"""

import os
import sys
import ssl
import imaplib
import smtplib
import subprocess
from datetime import datetime, date
from email import message_from_bytes
from email.message import EmailMessage
from html.parser import HTMLParser

try:
    import markdown as _markdown
except ImportError:
    _markdown = None

# ── Konfiguracja ────────────────────────────────────────────────────────────
IMAP_HOST, IMAP_PORT = "poczta.o2.pl", 993
SMTP_HOST, SMTP_PORT = "poczta.o2.pl", 465

USER = os.environ.get("O2_USER")
PASS = os.environ.get("O2_PASS")
RECIPIENT = USER                          # skrót do samego siebie
SENDER = "newsletter@infopigula.pl"
CLAUDE_BIN = os.environ.get("CLAUDE_BIN", "claude")

# ── Instrukcja filtrowania ───────────────────────────────────────────────────
FILTER_INSTRUCTIONS = """\
Jesteś osobistym filtrem wiadomości. Dostajesz treść dziennego newslettera
InfoPiguła. Każda wiadomość ma: tytuł, krótki opis, a na końcu źródło.

JAK ROZPOZNAĆ GRANICE WIADOMOŚCI (ważne, często się tu mylisz):
Każda wiadomość ZAWSZE kończy się źródłem. Źródło to najczęściej jedno słowo
będące linkiem (np. PAP, Onet, Reuters, TVN24) i ma pustą linię oddzielającą je
od kolejnej wiadomości. Traktuj źródło + następującą po nim pustą linię jako
KONIEC danej wiadomości. Dopiero to, co jest po pustej linii, to nowa
wiadomość. Nie sklejaj dwóch newsów w jeden i nie tnij jednego newsa na dwa —
kieruj się źródłem jako znacznikiem końca.

Twoim JEDYNYM zadaniem jest FILTROWANIE, nie streszczanie. Przepuszczone
wiadomości przepisz DOKŁADNIE tak, jak są w oryginale — ten sam tytuł, ten sam
opis, to samo źródło/link. NIE skracaj, NIE parafrazuj, NIE zmieniaj słów, NIE
dodawaj własnych komentarzy. Po prostu USUŃ wiadomości, które nie przechodzą
filtra, i zostaw resztę w niezmienionej formie.

Zostaw TYLKO to, co naprawdę istotne dla odbiorcy.

POMIJAJ:
- czystą politykę partyjną i wojny na słowa między politykami,
- symboliczne/proceduralne głosowania bez realnego skutku (np. immunitety),
- dyplomatyczną kurtuazję i apele bez konkretnych decyzji,
- symboliczne spory historyczno-polityczne,
- pojedyncze, lokalne sprawy sądowe/kryminalne jednostek bez szerszego znaczenia.

Kryminał zostaw TYLKO, gdy pokazuje szerszy problem systemowy, podwójne
standardy albo dotyczy ogółu (np. Polak aresztowany po zamieszkach za granicą).
Pojedyncze lokalne incydenty wycinaj.

ZOSTAW:
- konkretne ustawy i przepisy o realnych skutkach,
- duże, systemowe działania państwa,
- naukę, medycynę, technologię,
- geopolitykę i bezpieczeństwo o realnym znaczeniu strategicznym,
- demografię i gospodarkę, przemysł zbrojeniowy,
- pozytywy i ciekawostki.

Zwróć przepuszczone wiadomości w oryginalnym brzmieniu (tytuł, opis,
źródło/link — wszystko bez zmian). Formatuj tak, by dobrze się czytało:

- tytuł każdej wiadomości pogrub: **tytuł**,
- ZACHOWAJ oryginalne podziały na akapity — każdy akapit oddziel PUSTĄ LINIĄ,
  a nie pojedynczym przejściem do nowej linii,
- źródło/link zostaw na końcu danej wiadomości,
- kolejne wiadomości oddziel od siebie linią "---" (pusta linia, "---", pusta
  linia).

NIE numeruj i nie dodawaj punktorów. Bez wstępu, bez podsumowania, bez
komentarza od siebie — tylko odfiltrowane, niezmienione wiadomości.
"""

# ── Pomocnicze ────────────────────────────────────────────────────────────────


class _HTMLToText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self._skip = False

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self._skip = True
        if tag in ("p", "br", "div", "li", "tr", "h1", "h2", "h3"):
            self.parts.append("\n")
        if tag == "a":
            for k, v in attrs:
                if k == "href" and v:
                    self.parts.append(f" ({v}) ")

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self._skip = False

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data)

    def text(self):
        return "".join(self.parts)


def html_to_text(html: str) -> str:
    p = _HTMLToText()
    p.feed(html)
    return "\n".join(l.strip() for l in p.text().splitlines() if l.strip())


def extract_body(msg) -> str:
    plain, html = None, None
    if msg.is_multipart():
        for part in msg.walk():
            if "attachment" in str(part.get("Content-Disposition") or ""):
                continue
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace")
            ctype = part.get_content_type()
            if ctype == "text/plain" and plain is None:
                plain = text
            elif ctype == "text/html" and html is None:
                html = text
    else:
        charset = msg.get_content_charset() or "utf-8"
        text = msg.get_payload(decode=True).decode(charset, errors="replace")
        if msg.get_content_type() == "text/html":
            html = text
        else:
            plain = text
    if plain and plain.strip():
        return plain.strip()
    return html_to_text(html) if html else ""


def fetch_today_infopigula():
    ctx = ssl.create_default_context()
    imap = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT, ssl_context=ctx)
    imap.login(USER, PASS)
    imap.select("INBOX")
    since = date.today().strftime("%d-%b-%Y")          # np. 12-Jun-2026
    status, data = imap.search(None, "FROM", SENDER, "SINCE", since)
    if status != "OK" or not data or not data[0]:
        imap.logout()
        return None
    latest = data[0].split()[-1]
    status, msg_data = imap.fetch(latest, "(RFC822)")
    imap.logout()
    if status != "OK" or not msg_data:
        return None
    return extract_body(message_from_bytes(msg_data[0][1]))


def run_claude_filter(text: str) -> str:
    result = subprocess.run(
        [CLAUDE_BIN, "-p", FILTER_INSTRUCTIONS],
        input=text, capture_output=True, text=True, timeout=300,
    )
    if result.returncode != 0:
        raise RuntimeError(f"claude error: {result.stderr.strip()}")
    return result.stdout.strip()


def markdown_to_html(body: str) -> str:
    if _markdown is not None:
        # bez nl2br: puste linie -> osobne akapity <p> z marginesem
        inner = _markdown.markdown(body, extensions=["extra", "sane_lists"])
    else:                                              # awaryjnie, bez biblioteki
        from html import escape
        paras = [p.strip() for p in body.split("\n\n") if p.strip()]
        inner = "".join(f"<p>{escape(p)}</p>" for p in paras)
    return (
        '<!DOCTYPE html><html><head><meta charset="utf-8"><style>'
        'body{font-family:-apple-system,"Segoe UI",Roboto,Helvetica,Arial,'
        'sans-serif;font-size:15px;line-height:1.55;color:#1a1a1a;max-width:640px}'
        'p{margin:0 0 .85em}'
        'a{color:#0b6bcb;text-decoration:none}a:hover{text-decoration:underline}'
        'strong{font-size:1.05em}'
        'hr{border:none;border-top:1px solid #d9d9d9;margin:1.6em 0}'
        f'</style></head><body>{inner}</body></html>'
    )


def send_email(subject: str, body: str):
    msg = EmailMessage()
    msg["From"] = USER
    msg["To"] = RECIPIENT
    msg["Subject"] = subject
    msg.set_content(body)                              # fallback text/plain
    msg.add_alternative(markdown_to_html(body), subtype="html")
    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ctx) as s:
        s.login(USER, PASS)
        s.send_message(msg)


def main():
    if not USER or not PASS:
        sys.exit("Brak O2_USER / O2_PASS w środowisku.")
    now = datetime.now()
    if now.weekday() == 6:                              # niedziela
        print("Niedziela — pomijam.")
        return
    d = now.strftime("%Y-%m-%d")
    try:
        newsletter = fetch_today_infopigula()
    except Exception as e:
        send_email(f"⚠️ Błąd filtra InfoPiguła ({d})",
                   f"Nie udało się pobrać poczty: {e}")
        raise
    if not newsletter:
        send_email(f"ℹ️ Nie wykryłem InfoPiguły dziś ({d})",
                   "Dziś (pon–sob) nie znalazłem maila od InfoPiguły. "
                   "W święta bywa, że nie przychodzi.")
        print("Brak newslettera — wysłano powiadomienie.")
        return
    digest = run_claude_filter(newsletter)
    send_email(f"📰 InfoPiguła — skrót ({d})", digest)
    print("Skrót wysłany.")


if __name__ == "__main__":
    main()
