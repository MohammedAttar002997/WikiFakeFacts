"""The site asks models OpenAI still runs, and tells each how long to think."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

import ai_models
import chatbot
import data

ROOT = Path(__file__).resolve().parent.parent
RETIRED = {'gpt-5-mini', 'gpt-4o-mini', 'gpt-4o', 'gpt-4.1', 'gpt-4.1-mini'}  # Off by January 14, 2027


class Refused(Exception):
    """Raised by the stand-in client once it has seen the call."""


@pytest.fixture
def asked(monkeypatch):
    """What each AI call sent, for the real functions of data.py and chatbot.py."""
    calls = []

    def call(**kwargs):
        calls.append(kwargs)
        raise Refused
    chat = SimpleNamespace(completions=SimpleNamespace(parse=call, create=call))
    for module in (data, chatbot):
        monkeypatch.setattr(module, 'OPEN_AI_KEY', 'test')
        monkeypatch.setattr(module, 'OpenAI', lambda api_key: SimpleNamespace(chat=chat, beta=SimpleNamespace(chat=chat)))
    return calls


ROUND = ({'a': True, 'b': True, 'c': True, 'd': False}, None, None)
CALLS = {
    'quiz': lambda: data.get_ai_response(3, None, custom_content='Text'),
    'topic check': lambda: data.check_topic_audience('A title no other test uses'),
    'fact check': lambda: data.check_rounds('Text', [ROUND]),
    'player fake': lambda: data.check_player_fake('d', ['a', 'b', 'c'], 'Topic', 'Text'),
    'why': lambda: data.explain_mistake('Topic', [('a', True), ('d', False)], 'a', 'd', None, None),
    'coach': lambda: data.get_ai_analysis('[]'),
    'help chat': lambda: chatbot.get_chatbot_response('Hi'),
}


@pytest.mark.parametrize('name', CALLS)
def test_every_call_uses_a_current_model_and_says_how_long_to_think(asked, name):
    try:
        CALLS[name]()
    except Refused:
        pass  # check_rounds handles the error itself; the others pass it on
    (sent,) = asked
    assert sent['model'] not in RETIRED
    assert sent.get('reasoning_effort') == ai_models.reasoning(sent['model']).get('reasoning_effort')


def test_the_default_model_is_current_and_thinks_briefly():
    assert ai_models.DEFAULT_MODEL not in RETIRED
    assert ai_models.reasoning(ai_models.DEFAULT_MODEL) == {'reasoning_effort': 'low'}
    assert ai_models.reasoning('gpt-4o-mini') == {}  # It would refuse the argument


def test_no_file_names_a_retired_model():
    for name in ('data.py', 'chatbot.py', 'rag_indexer.py', 'README.md'):
        named = set(re.findall(r'gpt-[\w.]+(?:-mini)?', (ROOT / name).read_text(encoding='utf-8')))
        assert not named & RETIRED, name


def test_the_quiz_prompt_forbids_facts_that_give_the_fake_away(asked):
    with pytest.raises(Refused):
        data.get_ai_response(3, None, custom_content='Text')
    assert 'two statements that clash give the fake away' in asked[0]['messages'][1]['content']
