# 🌿 Blogtanica

Sistema agentico basato su **LangGraph** per supportare un blogger di botanica nella creazione dei post.
Progetto sviluppato per il corso universitario di Artificial Intelligence (primo mini progetto: *Supporto per Blogger*).

## Funzionalità

Il sistema parte da un menu iniziale con tre percorsi:

1. **Crea un nuovo post**: l'utente inserisce un argomento oppure lascia che sia l'agente a suggerirlo, tenendo conto dei post già trattati (`past_topics`). Dopo la conferma del titolo, l'agente esegue in sequenza:
   - ricerca web delle fonti (Tavily)
   - valutazione e selezione delle risorse (completezza, affidabilità, accuratezza scientifica, aggiornamento)
   - stesura della bozza
   - reflection per migliorare fluidità e chiarezza, con output strutturato (titolo, sottotitolo, corpo, conclusione)
2. **Pianifica post**: l'agente propone 5 argomenti (tutorial, eventi imminenti, recensioni), l'utente li approva o ne chiede di nuovi, poi l'agente prepara tutti i post in un colpo solo.
3. **Vedi post pianificati**: l'utente sceglie quale post pubblicare tra quelli già preparati; il post viene rimosso dalla lista.

Il workflow usa *conditional edges* (routing) per le scelte dell'utente e una *reflection* di base per migliorare le bozze. Il controllo umano (human-in-the-loop) è implementato tramite i tool di input.

## Struttura del progetto

| Elemento | Descrizione |
|---|---|
| `Blogtanica.ipynb` | Notebook con l'intero sistema (stato, tool, nodi, grafo, test) |
| `blogtanica.py` | Stessa logica come script da terminale |
| `requirements.txt` | Dipendenze Python |
| `docs/assignment.pdf` | Traccia dell'esercizio (opzionale) |

### Stato (`BlogState`)

`topic`, `resources`, `selected_resource`, `draft`, `improved_draft`, `past_topics`, `plan_topic`, `planned_posts`.

### Tool

- `get_user_choice`: scelta tra opzioni numerate
- `get_user_input`: input testuale libero
- Tavily Search per la ricerca web

## Installazione

```bash
git clone https://github.com/<tuo-utente>/blogtanica.git
cd blogtanica
pip install -r requirements.txt
```

Imposta le chiavi API come variabili d'ambiente:

OPENAI_API_KEY="..."
TAVILY_API_KEY="..."

e avvia lo script da terminale

```bash
python blogtanica.py            # avvio
python blogtanica.py --grafo    # salva anche il grafo in grafo.png
```

## Utilizzo

1. Digita `1` per creare un nuovo post
2. Scrivi un argomento oppure premi invio per un suggerimento automatico
3. Conferma il titolo con `s` (oppure `n` per ottenerne un altro)
4. L'agente esegue ricerca, valutazione, bozza e reflection

Gli altri due percorsi funzionano in modo analogo.

## Possibili sviluppi futuri

- Integrare altre API (es. Tropicos per informazioni sulle piante)
- Automatizzare il flusso e inviare i post via email al blogger
- Servizio che rileva eventi imminenti o novità e le comunica all'agente tramite endpoint
- Ciclo finale per ricominciare senza rilanciare il grafo
- Prompt in inglese per risparmiare token (circa 20-30%)

## Autori

- Luca Bonafede
- Bontempo
- Pulvirenti

## Licenza

Progetto universitario a scopo didattico. Vedi `LICENSE` se presente.
