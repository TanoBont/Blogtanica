"""
Blogtanica - agente LangGraph per supportare un blogger di botanica.

Uso:
    crea un file .env con OPENAI_API_KEY=... e TAVILY_API_KEY=... (oppure esporta le variabili)
    python blogtanica.py            # avvia l'agente da terminale
    python blogtanica.py --grafo    # salva anche il grafo in grafo.png (richiede rete)
"""

import os
import re
from dotenv import load_dotenv
from typing import Annotated
from langgraph.graph import StateGraph, END, START
from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from typing import TypedDict, List, Dict, Any, Optional
import sys
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_tavily import TavilySearch

# API Key: se esiste un file .env nella cartella, ne carica le variabili
load_dotenv()
os.environ.setdefault("OPENAI_API_KEY", "open_ai_key")  # se già impostata come variabile d'ambiente, viene usata quella
os.environ.setdefault("TAVILY_API_KEY", "tavily_api_key")

# LLM e web search
# Modello configurabile con la variabile OPENAI_MODEL (gpt-3.5-turbo e' stato dismesso da OpenAI).
# Temperatura 0.3 per non avere risposte troppo "fantasiose"
model = ChatOpenAI(model=os.getenv("OPENAI_MODEL"))
search = TavilySearch() #API di ricerca tavily per cercare fonti dalle quali attingere per creare gli articoli da postare sul blog


# custom tools, abbiamo deciso di implementare i seguenti tool, non come normali funzioni, sia per coerenza
# del progetto con l'architettura tool-based di langchain, e si per fare in modo che, qualora fosse necessario in futuro, i tool siano
# pronti per essere usati dall'agente in modo autonomo, ovviamente dopo aver fatto il bind e tutto quello che ne segue, oltre che anche
# per avere una gestione semplificata con i vari nodi del grafo.


#primo tool che prende una lista di opzioni possibili e un prompt, serve a far scegliere all'utente uno tra diversi topic.

@tool
def get_user_choice(options: List[str], prompt: str) -> int:
    """
    Mostra una lista di opzioni e restituisce l'indice scelto dall'utente (partendo da 1).
    """
    print(prompt)
    for i, opt in enumerate(options, 1):
        print(f"{i}. {opt}")
    while True:
        try:
            choice = int(input("👉 Inserisci il numero della tua scelta: "))
            if 1 <= choice <= len(options):
                return choice
            print("⚠️ Scelta non valida.")
        except ValueError:
            print("⚠️ Inserisci un numero intero valido.")

#secondo tool usato per altri tipi di input come inserie un topic.
@tool
def get_user_input(prompt: str) -> str:
    """
    Mostra un prompt all'utente e restituisce l'input come stringa.
    """
    return input(prompt)


#Definizione dello stato
class BlogState(TypedDict):
    topic: Optional[str] # topic selezionato per il quale si sta creando il post
    resources: Optional[List[Dict[str, Any]]] # questo dictionary viene usato per mantenere le risorse prima di averle valutate
    selected_resource: Optional[Dict[str, Any]] # risorse che vengono selezionate.
    draft: Optional[str]
    improved_draft: Optional[str] # post vero e proprio pronto per la pubblicazione
    past_topics: Optional[List[str]] # lista che mantiene traccia dei topic già trattati in precedenza
    plan_topic: Optional[Dict[int, str]] # topic pianificati
    planned_posts: Optional[Dict[int, str]] # post elaborati e pianificati

graph = StateGraph(BlogState)

#
# Nodes
#

#
# Funzione iniziale utilizzata per scegliere quale via intraprendere all'inizio, tramite un conditional edge (riga 316)
#

def start_choice(state: BlogState) -> str:
    choice = get_user_choice.invoke({
        "options": ["Crea un nuovo post", "Pianifica Post", "Vedi post pianificati"],
        "prompt": "🌿 Cosa vuoi fare?"
    })

    if choice == 1:
        return "new"
    elif choice ==  2:
        return "plan"
    else:
        return "show_planned"

#
# Funzioni di choice, come "start_choice" vengono usate per decidere quale via intraprendere nei conditional edges
#

def post_choice(state: BlogState) -> str:

    topic = state.get("topic")

    print(topic)
    choice = get_user_input.invoke({
        "prompt": "Ecco il topic suggerito va bene? (s/n):"
    })

    if choice == "s":
      return "s"
    else:
      return "n"

def plan_post_choice(state: BlogState) -> str:

    topic = state.get("plan_topic")
    print(topic)
    choice = get_user_input.invoke({
        "prompt": "Ecco i topic suggeriti vanno bene? (s/n):"
    })

    if choice == "s":
      return "s"
    else:
      return "n"

#
# Nodo "principale" dal quale inizia il processo di creazione di un nuovo post,
# abbiamo deciso di dare al relatore del blog la possibilità di scegliere l'argomento oppure
# farselo consigliare dall'agente, tenendo conto degli argomenti già trattati presenti nei "past topics"
#

def new_post(state: BlogState) -> str:
    topic_input = get_user_input.invoke({"prompt": "Inserisci un topic oppure premi invio per suggerimenti automatici: "}).strip()
    past = state.get("past_topics", [])

    if topic_input:
        prompt = f"""Sei un blogger di botanica. Suggerisci un argomento su {topic_input} per il prossimo post, il post può essere solamente uno di questi tre
        tipi:
        1) Post tutorial (how to) sull'argomento;
        2) Post che contengono eventi futuri (a distanza di qualche giorno massimo) legati all'argomento;
        3) Post recensioni su cose riguartanti l'argomento.
Evita questi argomenti già trattati: {past}. Motiva brevemente la scelta. Dopo "Argomento scelto:" inserisci solamente il titolo del post"""
    else:
        prompt = f"""Sei un blogger di botanica. Suggerisci un argomento generico di botanica per il prossimo post, il post può essere solamente uno di questi tre
        tipi:
        1) Post tutorial (how to) sull'argomento;
        2) Post che contengono eventi futuri (a distanza di qualche giorno massimo) legati all'argomento;
        3) Post recensioni su cose riguartanti l'argomento..
Evita questi argomenti già trattati: {past}. Motiva brevemente la scelta. Dopo "Argomento scelto:" inserisci solamente il titolo del post"""

    response = model.invoke([HumanMessage(content=prompt)])
    return {"topic": response.content}

#
# Nodi di elaborazione di un post, ricerca, valutazione delle fonti, draft e reflecion
#

# Abbiamo deciso di effettuare in ogni caso la ricerca, in modo da avere sia informazioni più aggiornate
# sia per cercare di sfruttare al meglio la possibilità di valutare le risorse, nel nodo successivo

def search_topic(state: BlogState) -> Dict:
    topic = state["topic"]

    # Estrai solo il titolo (prima riga o tra virgolette)
    match = re.search(r'Argomento scelto:\s*"([^"]+)"', topic)
    title_only = match.group(1) if match else topic.strip().split('\n')[0].strip()

    # Fai la ricerca con solo il titolo
    results = search.invoke({"query": title_only, "max_results": 5})

    # Aggiorna past_topics in modo sicuro
    past = state.setdefault("past_topics", [])
    if title_only not in past:
        past.append(title_only)

    return {"resources": results, "past_topics": past, "topic": title_only}


# Nodo semplice di evaluation delle risorse trovate.

def evaluate_results(state: BlogState) -> Dict:
    topic = state["topic"]
    resources = state["resources"]
    prompt = f"""Hai trovato queste risorse per il post "{topic}". Quali consiglieresti basandoti sui
    criteri di: Completezza del contenuto, affidabilità della fonte d'informazione, accuratezza scientifica, aggiornamento. Restituisci solo titolo e URL.
  Risorse: {resources}"""
    response = model.invoke([HumanMessage(content=prompt)])
    return {"selected_resource": {"content": response.content}}

# Nodo che genera un primo draft di post, e lo mostra.

def draft_post(state: BlogState) -> Dict:
    resource = state["selected_resource"]
    topic = state["topic"]
    prompt = f"""Scrivi un articolo (max 500 parole) sul tema: "{topic}".
  Fonte: {resource["content"]}. Tono: semplice, coinvolgente, utile per appassionati di botanica."""
    response = model.invoke([HumanMessage(content=prompt)])

    print(f"Primo draft: {response.content}")

    return {"draft": response.content}

# Nodo che implementa una reflection base.

def reflection(state: BlogState) -> Dict:
    draft = state["draft"]
    prompt = f"""Hai scritto questa bozza:
\"\"\"{draft}\"\"\"
Migliorala: più fluida, più chiara, stesso contenuto. E scrivilo nel seguente formato:
TITOLO;

sottotitolo (solo se necessario);

corpo principale del post;

conclusione.
"""
    response = model.invoke([HumanMessage(content=prompt)])
    improved = response.content
    return {"improved_draft": improved}

#
# Nodo "Principale" del processo di pianificazione dei post, è l'equivalente del precedente ma per i post da pianificare
#

def plan_post(state: BlogState) -> str:
    topic_input = get_user_input.invoke({"prompt": "Inserisci un topic oppure premi invio per suggerimenti automatici: "}).strip()
    past = state.get("past_topics", [])

    if topic_input:
         prompt = f"""Sei un blogger di botanica, e devi pianificare 5 post per il tuo blog, i post possono essere solamente uno di questi tre
          tipi:
          1) Post tutorial (how to) sull'argomento;
          2) Post che contengono eventi futuri (a distanza di qualche giorno massimo) legati all'argomento;
          3) Post recensioni su cose riguartanti l'argomento.
          Basandoti su questo Suggerisci 5 argomenti su {topic_input} per il prossimo post,
          Evita questi argomenti già trattati: {past}. Motiva brevemente la scelta. Scrivi i 5 argomenti nel seguente formato, uno per riga, numerati da 1 a 5, con i titoli tra virgolette:
          1. "Titolo del primo post"
          2. "Titolo del secondo post" ..."""
    else:
          prompt = f"""Sei un blogger di botanica, e devi pianificare 5 post per il tuo blog, i post possono essere solamente uno di questi tre
          tipi:
          1) Post tutorial (how to) sull'argomento;
          2) Post che contengono eventi futuri (a distanza di qualche giorno massimo) legati all'argomento;
          3) Post recensioni su cose riguartanti l'argomento.
          Basandoti su questo, suggeriscimi 5 argomenti generici di botanica.
          Evita questi argomenti già trattati: {past}. Motiva brevemente la scelta. Scrivi i 5 argomenti nel seguente formato, uno per riga, numerati da 1 a 5, con i titoli tra virgolette:
          1. "Titolo del primo post"
          2. "Titolo del secondo post" ..."""

    response = model.invoke([HumanMessage(content=prompt)])

    pattern = r'\d+\.\s*"([^"]+)"'
    titoli = re.findall(pattern, response.content)

    # Crea dizionario con chiavi da 1 a 5
    dizionario = {i + 1: titolo.strip() for i, titolo in enumerate(titoli)}


    return {"plan_topic": dizionario}

#
# Nodo che si occupa di prepare i post pianificati, essenzialmente funziona come il processo per i post singoli, ma
# research, evaluation, draft e reflection sono tutti dentro lo stesso nodo, questo perchè, il workflow per i post pianificati
# è leggermente diverso e abbiamo ritenuto più opportuno fare così rispetto a modificare le funzioni per i post singoli (rendendole più complesse)
#

def elaborate_plan_topics(state:BlogState) -> dict:
    topic = state["plan_topic"]
    ready_posts = {}
    past = list(state.get("past_topics", []) or [])

    for i in topic:

      #Ricerca di documenti per i topic
      results = search.invoke({"query": topic[i], "max_results": 5})

      #Valutazione dei risultati della ricerca e scelta della risorsa migliore
      prompt = f"""Hai trovato queste risorse per il post "{topic[i]}". Quali consiglieresti basandoti sui
      criteri di: Completezza del contenuto, affidabilità della fonte d'informazione, accuratezza scientifica, aggiornamento. Restituisci solo titolo e URL.
      Risorse: {results}"""
      response = model.invoke([HumanMessage(content=prompt)])

      #Primo draft del post
      prompt = f"""Scrivi un articolo (max 500 parole) sul tema: "{topic[i]}".
      Fonte: {response.content}. Tono: semplice, coinvolgente, utile per appassionati di botanica."""
      response = model.invoke([HumanMessage(content=prompt)])

      #Reflection
      prompt = f"""Hai scritto questa bozza:
      \"\"\"{response.content}\"\"\"
      Migliorala: più fluida, più chiara, stesso contenuto. E scrivilo nel seguente formato:
      TITOLO;

      sottotitolo (solo se necessario);

      corpo principale del post;

      conclusione.
      """
      response = model.invoke([HumanMessage(content=prompt)])
      if topic[i] not in past:
          past.append(topic[i])
      #Aggiunta del post al dizionario per il ritorno
      ready_posts[i] = response.content

    return {"planned_posts": ready_posts, "past_topics": past}

#
# Nodo che serve a vedere post pianificati e farci scegliere quale postare, nodo necessario per poter vedere post già pronti per pubblicarli
#

def show_planned(state: BlogState) -> dict:

    posts = state.get("planned_posts")

    if not posts:
        print("Nessun post pianificato: scegli prima l'opzione 2 (Pianifica Post).")
        return {}

    for k,v in posts.items():
      print(f"{k}: {v}")

    input = get_user_input.invoke({"prompt": "Quale post vuoi pubblicare?: "}).strip()

    try:
        key = int(input)
        published_post = posts.pop(key)
    except (ValueError, KeyError):
        print("Scelta non valida, nessun post pubblicato.")
        return {}
    print("Post da pubblicare:", published_post)

    # il post pubblicato diventa un "past topic" (si salva il titolo, non il testo)
    past = list(state.get("past_topics", []) or [])
    title = (state.get("plan_topic") or {}).get(key)
    if title and title not in past:
        past.append(title)

    return {"planned_posts": posts, "past_topics": past}

#
# Creazione dei nodi e degli edges
#

graph.add_node("new_post", new_post)
graph.add_node("search_topic", search_topic)
graph.add_node("show_planned", show_planned)
graph.add_node("evaluate_results", evaluate_results)
graph.add_node("draft_post", draft_post)
graph.add_node("reflection", reflection)
graph.add_node("plan_post", plan_post)
graph.add_node("elaborate_plan_topics", elaborate_plan_topics)

#
# Conditional edges, per scelte utente
#

graph.add_conditional_edges(START, start_choice, {
    "new": "new_post",
    "plan": "plan_post",
    "show_planned": "show_planned"
})

graph.add_conditional_edges("new_post", post_choice, {
    "s": "search_topic",
    "n": "new_post"
})

graph.add_conditional_edges("plan_post", plan_post_choice, {
    "s": "elaborate_plan_topics",
    "n": "plan_post"
})

#
# Edges
#

graph.add_edge("search_topic", "evaluate_results")
graph.add_edge("evaluate_results", "draft_post")
graph.add_edge("draft_post", "reflection")
graph.add_edge("elaborate_plan_topics", END)
graph.add_edge("show_planned", END)
graph.add_edge("reflection", END)


# Compilazione del grafo
blog_botanico = graph.compile()


def salva_grafo(path: str = "grafo.png") -> None:
    """Salva il disegno del grafo su file (usa il servizio mermaid.ink, quindi serve rete)."""
    try:
        with open(path, "wb") as f:
            f.write(blog_botanico.get_graph().draw_mermaid_png())
        print(f"Grafo salvato in {path}")
    except Exception as e:
        print(f"Impossibile salvare il grafo: {e}")


def stampa_risultato(result: dict) -> None:
    """Stampa topic e post finale (percorso 'nuovo post'), past topics e post pianificati."""
    if result.get("topic") is not None:
        print("\n=== TOPIC ===")
        print(result.get("topic"))
        print("\n=== POST FINALE ===")
        print(result.get("improved_draft"))

    print("\n=== PAST TOPICS ===")
    print(result.get("past_topics"))

    planned = result.get("planned_posts")
    if planned:
        print("\n=== POST PIANIFICATI ===")
        for k, v in planned.items():
            print(f"{k}: {v}\n")


def main() -> None:
    if "--grafo" in sys.argv:
        salva_grafo()

    # Stato iniziale con alcuni topic gia' trattati
    state = {
        "past_topics": ["Piante aromatiche sul balcone", "Orchidee: come farle rifiorire"],
    }

    # Lo stato restituito da ogni esecuzione viene riusato come stato di partenza
    # della successiva, cosi' past_topics e planned_posts si mantengono.
    while True:
        state = blog_botanico.invoke(state)
        stampa_risultato(state)
        if input("\nVuoi fare altro? (s/n): ").strip().lower() != "s":
            break


if __name__ == "__main__":
    main()
