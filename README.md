# InfoPiguła — filtr newslettera

Skrypt pobiera codzienny newsletter [InfoPiguła](https://www.infopigula.pl/) ze skrzynki o2.pl, przepuszcza go przez Claude AI, który usuwa tematy czysto polityczne, a przefiltrowany skrót wysyła z powrotem na Twoją skrzynkę.

Działa automatycznie od poniedziałku do soboty. W niedzielę nic nie robi (newsletter i tak nie przychodzi). Jeśli w dzień roboczy newsletter nie dotrze, skrypt wysyła powiadomienie o braku.

<img width="1668" height="974" alt="image" src="https://github.com/user-attachments/assets/068738bf-6945-422b-b8b1-baf5eb7d778e" />

## Spis treści

- [Co robi filtr](#co-robi-filtr)
- [Wymagania](#wymagania)
  - [Hasło do aplikacji o2.pl](#hasło-do-aplikacji-o2pl)
- [Instalacja](#instalacja)
- [Konfiguracja](#konfiguracja)
- [Uruchomienie ręczne](#uruchomienie-ręczne)
- [Crontab — automatyczne uruchamianie](#crontab--automatyczne-uruchamianie)
  - [Weryfikacja](#weryfikacja)
- [Inni dostawcy poczty (np. Gmail)](#inni-dostawcy-poczty-np-gmail)
  - [Konfiguracja dla Gmaila](#konfiguracja-dla-gmaila)
- [Zmiana filtra](#zmiana-filtra)

## Co robi filtr

Claude usuwa:
- czystą politykę partyjną i spory między politykami,
- symboliczne głosowania bez realnego skutku,
- dyplomatyczną kurtuazję i apele bez decyzji,
- pojedyncze lokalne sprawy sądowe/kryminalne.

Zostają:
- konkretne ustawy i przepisy,
- nauka, medycyna, technologia,
- geopolityka i bezpieczeństwo,
- gospodarka, demografia, przemysł zbrojeniowy,
- ciekawostki i pozytywy.

Treść przepuszczonych newsów jest niezmieniona — filtr tylko wycina, nie streszcza.

## Wymagania

- Python 3.8+
- [Claude Code CLI](https://claude.ai/code) — zalogowany i działający (`claude --version`)
- Konto pocztowe **o2.pl** z włączoną obsługą IMAP/SMTP
- Opcjonalnie: `pip install markdown` (dla ładniejszego HTML w mailu)

### Hasło do aplikacji o2.pl

Skrypt wymaga **hasła do aplikacji** (nie hasła głównego). Aby je wygenerować:

1. Zaloguj się na [poczta.o2.pl](https://poczta.o2.pl).
2. Przejdź do **Ustawienia → Bezpieczeństwo → Hasła do aplikacji**.
3. Wygeneruj nowe hasło i skopiuj je — zobaczysz je tylko raz.

## Instalacja

```bash
git clone https://github.com/TWOJ_LOGIN/infopigula.git
cd infopigula
```

Opcjonalnie zainstaluj bibliotekę `markdown`:

```bash
pip install markdown
```

## Konfiguracja

Skopiuj przykładowy plik konfiguracyjny i uzupełnij dane:

```bash
cp .env.example .env
nano .env
```

Zawartość `.env`:

```
O2_USER=twoj@o2.pl
O2_PASS=haslo_do_aplikacji_z_o2

# Opcjonalnie — jeśli "claude" nie jest w PATH:
# CLAUDE_BIN=/home/user/.local/bin/claude
```

Plik `.env` jest wykluczony z repozytorium (`.gitignore`) — nigdy go nie commituj.

## Uruchomienie ręczne

```bash
set -a; source .env; set +a
python3 infopigula_filter.py
```

Lub jedną linią (bash):

```bash
sh -c 'set -a; . .env; set +a; python3 infopigula_filter.py'
```

## Crontab — automatyczne uruchamianie

Otwórz edytor crontabów:

```bash
crontab -e
```

Dodaj linię (przykład: uruchomienie codziennie o 7:00):

```
0 7 * * 1-6 sh -c 'set -a; . /PELNA/SCIEZKA/DO/infopigula/.env; set +a; /usr/bin/python3 /PELNA/SCIEZKA/DO/infopigula/infopigula_filter.py' >> /PELNA/SCIEZKA/DO/infopigula/infopigula.log 2>&1
```

Zamień `/PELNA/SCIEZKA/DO/infopigula` na rzeczywistą ścieżkę, np. `/home/pi/infopigula`.

Parametry crona: `0 7 * * 1-6` oznacza **o 7:00, poniedziałek–sobota**.

### Weryfikacja

Sprawdź, czy wpis został dodany:

```bash
crontab -l
```

Logi znajdziesz w pliku `infopigula.log` w katalogu projektu.

## Inni dostawcy poczty (np. Gmail)

Skrypt działa z dowolnym kontem obsługującym IMAP i SMTP — nie tylko z o2.pl. Wystarczy zmienić adresy serwerów (a czasem porty) na początku pliku `infopigula_filter.py`:

```python
IMAP_HOST, IMAP_PORT = "poczta.o2.pl", 993
SMTP_HOST, SMTP_PORT = "poczta.o2.pl", 465
```

Porty są standardowe dla połączeń szyfrowanych: **993** dla IMAP (SSL) i **465** dla SMTP (SSL). Zmienia się głównie adres serwera; jeśli Twój dostawca używa SMTP na porcie **587** (STARTTLS) zamiast 465, trzeba dodatkowo dostosować sposób łączenia (`smtplib.SMTP` + `starttls()` zamiast `SMTP_SSL`).

Przykładowe serwery:

| Dostawca | IMAP_HOST | IMAP_PORT | SMTP_HOST | SMTP_PORT |
|----------|-----------|-----------|-----------|-----------|
| o2.pl    | `poczta.o2.pl` | 993 | `poczta.o2.pl` | 465 |
| Gmail    | `imap.gmail.com` | 993 | `smtp.gmail.com` | 465 |
| Outlook / Hotmail | `outlook.office365.com` | 993 | `smtp.office365.com` | 587 (STARTTLS) |

### Konfiguracja dla Gmaila

Dla Gmaila ustaw w `infopigula_filter.py`:

```python
IMAP_HOST, IMAP_PORT = "imap.gmail.com", 993
SMTP_HOST, SMTP_PORT = "smtp.gmail.com", 465
```

a w `.env` podaj swój adres i **hasło aplikacji Google** (nie zwykłe hasło):

```
O2_USER=twoj@gmail.com
O2_PASS=haslo_aplikacji_google
```

Po stronie Gmaila trzeba wcześniej:

1. Włączyć **weryfikację dwuetapową** na koncie Google (bez niej hasła aplikacji są niedostępne).
2. Wygenerować hasło aplikacji: [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) — skopiuj 16-znakowy ciąg.
3. Upewnić się, że **IMAP jest włączony** w Gmailu: *Ustawienia → Zobacz wszystkie ustawienia → Przekazywanie i POP/IMAP → Włącz IMAP*.

Nazwy zmiennych (`O2_USER`, `O2_PASS`) pozostają bez zmian — to tylko etykiety, działają z każdym dostawcą.

## Zmiana filtra

Instrukcja filtrowania (`FILTER_INSTRUCTIONS`) znajduje się na początku pliku `infopigula_filter.py`. Możesz ją dowolnie modyfikować — np. dodać własne tematy do pomijania lub zostawiania.
