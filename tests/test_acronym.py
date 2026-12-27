from src.engine.acronym import parse_attack, validate_expansion


def test_example_multiletter_word():
    result = validate_expansion("EXAMPLE", "EXistential Analysis Moved People Later Esoterically")
    assert result.valid
    assert [letters for _, letters in result.alignment] == ["EX", "A", "M", "P", "L", "E"]


def test_invalid_order():
    assert not validate_expansion("CAT", "Cats Ants").valid


def test_numbers_are_literal():
    assert validate_expansion("A2B", "Apple 2Bears").valid
    assert not validate_expansion("A2B", "Apple Two Bears").valid


def test_parse_only_equals_messages():
    assert parse_attack("bruh = bro ran under here") is not None
    assert parse_attack("just chatting") is None
