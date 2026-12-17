# AI Message Router

PoC routera wiadomości. API przyjmuje wiadomość pracownika, agent AI oparty na lokalnym modelu (Ollama)
wybiera dział i sam wysyła do niego maila narzędziem `send_email`. Maile przechwytuje Mailpit.

```mermaid
flowchart LR
    U[Klient HTTP] -->|POST /api/v1/messages| A[API: FastAPI]
    A --> G[Agent: pydantic-ai]
    G <-->|function calling| O[Ollama: ministral-3:3b]
    G -->|tool send_email| M[Mailpit]
    A -.->|gdy agent nie użyje narzędzia: other@| M
```

## Uruchomienie

Wymagania: Docker z Compose v2, ok. 6 GB wolnego RAM i 4 GB miejsca na dysku. Karta graficzna nie jest potrzebna.

```bash
docker compose up -d
```

Pierwsze uruchomienie pobiera model (ok. 3 GB), więc trwa kilka minut. Komenda kończy się dopiero wtedy,
gdy model jest w pamięci, a API odpowiada. Kolejne uruchomienia trwają kilkanaście sekund.

| Co | Adres |
|---|---|
| Swagger | http://localhost:8000/api/v1/docs |
| Skrzynka testowa | http://localhost:8025 |

Z kartą NVIDIA (wymaga NVIDIA Container Toolkit):

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
```

Model i porty można zmienić w pliku `.env`, wzór jest w `.env.example`.

## Szybki test

```bash
curl -X POST http://localhost:8000/api/v1/messages \
  -H "Content-Type: application/json" \
  -d '{"email": "jan.nowak@example.com", "message": "Chciałbym zgłosić urlop na jutro"}'
```

W PowerShellu:

```powershell
$body = @{ email = "jan.nowak@example.com"; message = "Chciałbym zgłosić urlop na jutro" } | ConvertTo-Json
Invoke-RestMethod http://localhost:8000/api/v1/messages -Method Post -ContentType "application/json; charset=utf-8" -Body ([Text.Encoding]::UTF8.GetBytes($body))
```

Przykładowa odpowiedź (temat i uzasadnienie pisze model, więc mogą się różnić):

```json
{
  "department": "kadry@example.com",
  "reply_to": "jan.nowak@example.com",
  "subject": "Zgłoszenie urlopu",
  "reason": "Pracownik chce zgłosić urlop na jutro.",
  "routed_by": "agent"
}
```

Mail z nagłówkiem `Reply-To: jan.nowak@example.com` jest w panelu Mailpit.

| Kod | Kiedy |
|---|---|
| 200 | mail wysłany; `routed_by` mówi, czy zrobił to agent, czy kod awaryjny |
| 422 | zły adres, pusta wiadomość albo ponad 4000 znaków |
| 502 | serwer pocztowy nie przyjął wiadomości |
| 503 | Ollama nie odpowiada, mail nie został wysłany |

## Założenia

Zadanie podaje adresy, ale nie opisuje działów. Przyjąłem taki podział (do zmiany w jednym miejscu: `api/app/departments.py`):

| Dział | Zakres |
|---|---|
| `help-desk` | coś, co pracownik już ma, nie działa: komputer, drukarka, hasło, VPN |
| `it` | zmiany i infrastruktura: nowe konta, dostępy, zakupy sprzętu i licencji, serwery, sieć, bezpieczeństwo |
| `kadry` | administracja: urlopy, L4, wypłaty, umowy, zaświadczenia, PIT i ZUS |
| `human-resources` | ludzie i rozwój: rekrutacja, szkolenia, benefity, konflikty |
| `other` | reszta: wiadomości niejasne, spam, klienci, faktury, sprawy biurowe |

## Decyzje

- **Agent naprawdę wysyła maila.** Model wywołuje `send_email` i podaje dział, temat oraz uzasadnienie.
  Jeśli odpowie samym tekstem, `output_validator` odsyła go z powrotem do narzędzia (do 2 razy).
- **Model decyduje tylko o tym, o czym musi.** `Reply-To` i treść pochodzą z requestu, nie od modelu,
  więc nie może ich przekręcić. Adres spoza listy odrzuca walidacja, dlatego nawet udany prompt injection
  nie wyśle maila na obcy adres. Jedno zgłoszenie to najwyżej jeden mail.
- **Nierozpoznane zgłoszenie nie ginie.** Gdy model mimo ponowień nie użyje narzędzia, kod wysyła mail
  na `other@`, a odpowiedź ma `routed_by: "fallback"`. Awaria Ollamy lub poczty to co innego: API zwraca
  wtedy 503 albo 502, żeby nadawca wiedział, że trzeba ponowić.
- **Lista działów jako `Literal`, nie `Enum`.** `Enum` trafia do schematu narzędzia jako `$ref`, a `Literal`
  jako zwykła lista. W bezpośredniej próbie na 5 wiadomościach lista poprawiła wybór w 2 z nich.
  Na całych zestawach różnica mieści się w granicach szumu.
- **Mailpit zamiast MailHoga.** Działa tak samo, a jest aktywnie rozwijany.
- **`ollama-init` i `ready`.** Pierwszy kontener pobiera model (po zerwaniu sieci ponawia do 5 razy)
  i ładuje go do pamięci, drugi sprawia,
  że `docker compose up -d` czeka na gotowe API. Oba kończą pracę z kodem 0.

### Wybór modelu

Wstępne porównanie na 25 wiadomościach (`dev`), CPU, przed ostatnimi poprawkami instrukcji i schematu:

| Model | Trafność | Mediana czasu |
|---|---|---|
| **`ministral-3:3b`** | 24/25 | 4,4 s |
| `qwen3.5:4b` | 23/25 | 19,3 s |
| `granite4:3b` | 22/25 | 6,2 s |

## Wyniki

Wersja końcowa, `python eval/run_eval.py dev` oraz `test`:

| Zestaw | CPU (16 wątków) | GPU (RTX 3090) |
|---|---|---|
| `dev`, na nim dobierałem instrukcję i model | 24/25, mediana 4,4 s | 24/25, mediana 0,4 s |
| `test` | 23/25, mediana 4,1 s | 23/25, mediana 0,4 s |

Zestawy są małe i oznaczone według podziału działów opisanego wyżej. Zmianę na `Literal` wprowadziłem
po analizie dwóch pomyłek z zestawu `test`, więc nie jest on w pełni niezależny.

## Ograniczenia

- Model myli się na styku działów, na przykład „założenie konta dla nowego pracownika” trafia do HR zamiast do IT,
  a „w całym biurze nie ma internetu” do `other` zamiast do IT.
- Wiadomość udająca polecenie systemowe może wpłynąć na wybór działu, ale tylko w obrębie listy.
- Request czeka na odpowiedź modelu, a Ollama obsługuje je po kolei: 5 równoczesnych na CPU zajęło ok. 14 s.
  W produkcji API zwracałoby 202, a zgłoszenia szłyby przez kolejkę (np. RabbitMQ).
- Brak uwierzytelniania i limitu zapytań, bo to PoC do uruchomienia lokalnie.

## Testy

Model i SMTP są w nich podstawione, więc trwają kilka sekund:

```bash
docker compose exec api python -m pytest -q -p no:cacheprovider
```

## Struktura

```
api/app/main.py         endpoint i obsługa błędów
api/app/agent.py        agent, instrukcja, narzędzie send_email
api/app/departments.py  lista działów i ich zakres
api/app/schemas.py      format requestu i odpowiedzi
api/app/mailer.py       SMTP
api/tests/              testy logiki
eval/                   pomiar trafności na działającym API
```
