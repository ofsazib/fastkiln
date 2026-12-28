from itertools import pairwise

from app.services.documents._chunking import split_text


def test_a_short_text_is_one_chunk() -> None:
    assert split_text("One short sentence.") == ["One short sentence."]


def test_an_empty_text_has_no_chunks() -> None:
    assert split_text("   \n ") == []


def test_chunks_stay_within_the_size_and_break_between_words() -> None:
    text = " ".join(f"word{n}" for n in range(200))

    chunks = split_text(text, size=100, overlap=20)

    assert len(chunks) > 1
    assert all(len(chunk) <= 100 for chunk in chunks)
    assert all(word.startswith("word") for chunk in chunks for word in chunk.split())


def test_each_chunk_starts_with_the_end_of_the_one_before() -> None:
    text = " ".join(f"word{n}" for n in range(200))

    chunks = split_text(text, size=100, overlap=20)

    for before, after in pairwise(chunks):
        assert before.split()[-1] in after.split()[:3]


def test_nothing_is_lost() -> None:
    words = [f"word{n}" for n in range(200)]

    chunks = split_text(" ".join(words), size=100, overlap=20)

    assert {word for chunk in chunks for word in chunk.split()} == set(words)


def test_a_word_longer_than_the_size_is_kept_whole() -> None:
    assert split_text("short " + "x" * 50 + " short", size=20, overlap=0) == ["short", "x" * 50, "short"]
