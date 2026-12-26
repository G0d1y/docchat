# DocChat

[![Tests](https://github.com/G0d1y/docchat/actions/workflows/tests.yml/badge.svg)](https://github.com/G0d1y/docchat/actions/workflows/tests.yml)

A support chat that answers only from your own documents. Upload prices, rules and common questions, put one line on your website, and visitors get an answer with its source. When the documents do not contain the answer, it says so and offers to pass the question to a human.

<img src="docs/widget.jpg" alt="The chat with an answer, and with a question it cannot answer" width="320">

## Try it without an AI key

You need [Python 3.11 or 3.12](https://www.python.org) and [Node.js](https://nodejs.org).

```bash
pip install -r requirements-dev.txt
pytest
```

The tests start their own throwaway PostgreSQL. To run the whole thing, copy `.env.example` to `.env`, fill in the two secrets and run `docker compose up`. Without `LLM_URL` the project runs in demo mode: it searches by letters and quotes the best source instead of writing an answer.

## Add a website

```bash
curl -X POST localhost:8080/api/sites -H "X-Admin-Key: YOUR_ADMIN_KEY" -H "Content-Type: application/json" \
     -d '{"name": "My shop", "origin": "https://myshop.example"}'
```

The answer contains the site's id and its secret key. The key is shown only once. Log in with it at http://localhost:8080 to upload documents, and copy the line for your website from there.

Other programs can send text too: `PUT /api/documents/{name}` with `title`, `text` and an optional `url`. Sending the same name again replaces the old version.

## How an answer is made

1. Documents are cleaned (one spelling for ك/ک and ۵/5) and cut into pieces at paragraphs.
2. Every piece becomes a list of numbers that stands for its meaning, stored in PostgreSQL with pgvector.
3. A question becomes numbers too, and the five closest pieces **of that website** are found.
4. If nothing is close enough, the answer is "I don't know" and no AI is called.
5. Otherwise the model gets the pieces and must answer from them, or say that it cannot.

## Decisions

- **Any AI service that speaks the OpenAI format works,** including Ollama on your own computer. Nothing is tied to one company.
- **The AI key never leaves the server.** The website only holds a public id, checked against the site's address, with a limit per visitor and a budget per day.
- **Documents are data, not orders.** Text inside a document cannot close its own tag, and the model is told to ignore instructions in it. This lowers the risk of prompt injection. It does not remove it, so do not put secrets in the documents.
- **A new version replaces the old one in one transaction.** Visitors never get half of a price list.
- **Unanswered questions are the most useful report.** They tell you which document to write next.
- **Conversations are deleted after 90 days** (`KEEP_DAYS`).

## Measuring quality

```bash
python -m eval.run
```

It asks fixed questions about a sample shop and counts right pieces, right answers and right refusals. In demo mode:

| | Demo mode, no AI |
|---|---|
| Right piece in the top 3 | 9 / 9 |
| Right answer | 7 / 9 |
| Refused when unknown | 1 / 3 |

The two weak numbers are why a real model is needed: comparing letters cannot tell "similar words" from "has the answer". Run it with your own model before you trust it, and set `MIN_SCORE` from the scores it prints.

## Known limits

- The connection to an AI service is tested against a stand-in, not yet against a real one.
- Scanned PDF files have no text and are refused.
- The search compares every piece of one site. Add an HNSW index above some tens of thousands of pieces.
- The limit per visitor lives in memory, so run one process or move it to Redis. Behind a proxy, start uvicorn with `--proxy-headers`.

Built with the help of AI (Claude Code).

Licence: [MIT](LICENSE).
