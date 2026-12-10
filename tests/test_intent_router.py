from agent.intent_router import parse_instruction


def test_parse_notepad_demo():
    intent = parse_instruction("Open Notepad and write Hello from GhostHands")
    assert intent.supported is True
    assert intent.name == "notepad_demo"


def test_parse_unknown():
    intent = parse_instruction("Book me a flight")
    assert intent.supported is False
