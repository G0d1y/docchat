"""Measures the search and the answers with fixed questions, so a change can be judged by numbers and not by feeling.

Uses the same settings as the server: python -m eval.run
It adds its own temporary site to the database and removes it at the end.
"""
import json
import re
from pathlib import Path

import numpy

from docchat import answer, documents
from docchat.config import from_env
from docchat.db import open_pool
from docchat.model import open_model

HERE = Path(__file__).parent


def main():
    config = from_env()
    model = open_model(config)
    questions = json.loads((HERE / "questions.json").read_text(encoding="utf-8"))
    # Every paragraph becomes its own piece, otherwise this small file would be found as a whole every time.
    pieces = [documents.clean(p) for p in (HERE / "shop.md").read_text(encoding="utf-8").split("\n\n")]
    found_right = answered_right = refused_right = known = 0
    with open_pool(config) as pool, pool.connection() as db:
        site = db.execute("INSERT INTO sites (name, origin, key_hash) VALUES ('eval', 'https://eval.invalid', gen_random_uuid()::text) RETURNING id").fetchone()["id"]
        document = db.execute("INSERT INTO documents (site_id, name, title) VALUES (%s, 'shop', 'shop') RETURNING id", (site,)).fetchone()["id"]
        for piece, vector in zip(pieces, model.embed(pieces), strict=True):
            db.execute("INSERT INTO chunks (document_id, text, embedding) VALUES (%s, %s, %s)", (document, piece, numpy.array(vector)))
        for item in questions:
            found = answer.search(db, model, site, item["question"], limit=3)
            result = answer.Answer()
            for _ in answer.write(model, "فروشگاه کفش", item["question"], [], found, config.min_score, result):
                pass
            if item["must_find"]:
                known += 1
                right_piece = any(item["must_find"] in f.text for f in found)
                right_answer = result.answered and all(re.search(p, result.text) for p in item["must_say"])
                found_right += right_piece
                answered_right += right_answer
                mark = f"search {'ok ' if right_piece else 'BAD'}  answer {'ok ' if right_answer else 'BAD'}"
            else:
                refused_right += not result.answered
                mark = f"refused {'ok ' if not result.answered else 'BAD'}           "
            print(f"{mark}  best score {found[0].score:.2f}  {item['question']}")
        db.rollback()  # nothing of this test stays in the database
    print(f"\nRight piece in the top 3: {found_right}/{known}\nRight answer: {answered_right}/{known}\nRefused when unknown: {refused_right}/{len(questions) - known}")


if __name__ == "__main__":
    main()
