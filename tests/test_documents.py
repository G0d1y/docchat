import io
import zipfile

import pytest
from docx import Document

from docchat import documents


def test_same_word_has_one_spelling():
    assert documents.clean("كتاب  علي ۵ ٦") == "کتاب علی 5 6"


def test_split_keeps_paragraphs_whole_and_loses_nothing():
    paragraphs = [f"بند {i} " + "کلمه " * 60 for i in range(10)]
    chunks = documents.split([(3, "\n\n".join(paragraphs))])

    assert all(len(text) <= documents.CHUNK_SIZE for _, text in chunks)
    assert {page for page, _ in chunks} == {3}
    assert " ".join(" ".join(text for _, text in chunks).split()) == " ".join(" ".join(paragraphs).split())


@pytest.mark.parametrize("text", ["جمله‌ی کوتاه. " * 200, "کلمه " * 900, "x" * 2500])
def test_a_long_paragraph_is_cut_without_losing_letters(text):
    chunks = documents.split([(None, text.strip())])

    assert all(0 < len(part) <= documents.CHUNK_SIZE for _, part in chunks)
    assert "".join("".join(part for _, part in chunks).split()) == "".join(text.split())


def test_word_file_with_a_table():
    document = Document()
    document.add_paragraph("ارسال رایگان است")
    row = document.add_table(1, 2).rows[0]
    row.cells[0].text, row.cells[1].text = "تهران", "یک روزه"
    file = io.BytesIO()
    document.save(file)

    [(page, text)] = documents.read("info.docx", file.getvalue())

    assert page is None
    assert "ارسال رایگان است" in text and "تهران | یک روزه" in text


@pytest.mark.parametrize("name,data", [("a.exe", b"x"), ("a.pdf", b"not a pdf"), ("a.docx", b"broken"), ("a.txt", b"  \n "), ("a.txt", b"\xff\xfe\x00")])
def test_unreadable_files_are_refused(name, data):
    with pytest.raises(documents.UnreadableDocument):
        documents.read(name, data)


def test_a_small_file_that_unpacks_to_a_huge_one_is_refused():
    bomb = io.BytesIO()
    with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("word/document.xml", b"0" * (documents.MAX_UNPACKED + 1))

    with pytest.raises(documents.UnreadableDocument, match="بزرگ"):
        documents.read("x.docx", bomb.getvalue())
