"""Topic packs: hand-picked themed sets of topics, played one topic per quiz, with progress per pack. Pure (no Flask,
no database), so tests call it directly.

Every topic is an exact Wikipedia article title from the game's own checked topic list (default_text.TOPICS), so a
pack quiz is made the same way as a category quiz. Names are English source strings, translated on the pages.
"""

PACKS = [
    {'slug': 'painters', 'emoji': '🎨', 'name': 'Famous painters',
     'topics': ['Leonardo da Vinci', 'Michelangelo', 'Rembrandt', 'Vincent van Gogh', 'Claude Monet', 'Pablo Picasso',
                'Frida Kahlo', 'Salvador Dalí']},
    {'slug': 'scientists', 'emoji': '🔬', 'name': 'Great scientists',
     'topics': ['Galileo Galilei', 'Isaac Newton', 'Charles Darwin', 'Marie Curie', 'Nikola Tesla', 'Albert Einstein',
                'Ada Lovelace', 'Alan Turing']},
    {'slug': 'empires', 'emoji': '🏛️', 'name': 'Ancient empires',
     'topics': ['Ancient Egypt', 'Roman Empire', 'Han dynasty', 'Maurya Empire', 'Byzantine Empire', 'Mali Empire',
                'Aztecs', 'Inca Empire']},
    {'slug': 'dinosaurs', 'emoji': '🦖', 'name': 'Dinosaurs',
     'topics': ['Dinosaur', 'Tyrannosaurus', 'Triceratops', 'Velociraptor', 'Stegosaurus', 'Pterosaur', 'Archaeopteryx']},
    {'slug': 'ocean', 'emoji': '🌊', 'name': 'Ocean life',
     'topics': ['Blue whale', 'Great white shark', 'Octopus', 'Dolphin', 'Sea turtle', 'Jellyfish', 'Seahorse',
                'Coral reef']},
    {'slug': 'space', 'emoji': '🚀', 'name': 'Space explorers',
     'topics': ['Yuri Gagarin', 'Valentina Tereshkova', 'Neil Armstrong', 'Moon landing', 'Edwin Hubble', 'Mars']},
    {'slug': 'orchestra', 'emoji': '🎻', 'name': 'The orchestra',
     'topics': ['Violin', 'Cello', 'Flute', 'Trumpet', 'Harp', 'Piano', 'Pipe organ', 'Saxophone']},
    {'slug': 'olympics', 'emoji': '🏅', 'name': 'Olympic legends',
     'topics': ['Sport of athletics', 'Marathon', 'Usain Bolt', 'Swimming', 'Michael Phelps', 'Gymnastics',
                'Simone Biles']},
    {'slug': 'wild-earth', 'emoji': '🌋', 'name': 'Wild Earth',
     'topics': ['Volcano', 'Earthquake', 'Tsunami', 'Tornado', 'Avalanche', 'Wildfire']},
]
PACKS_BY_SLUG = {pack['slug']: pack for pack in PACKS}
PACK = 'pack'  # The setup form's category value for a pack quiz


def progress(pack, scores):
    """How a player stands in `pack`, from their (topic, correct, questions) scores: {'topics': [{topic, games,
    accuracy}] in the pack's order (accuracy None before the first game), 'played', 'total', 'accuracy' over the
    pack's games, 'done', 'next'}. 'next' is the first topic not played yet, or once all are played, the one with
    the lowest accuracy (worth another go)."""
    rows = []
    for topic in pack['topics']:
        games = [(c, q) for t, c, q in scores if t == topic and q]
        questions = sum(q for _c, q in games)
        rows.append({'topic': topic, 'games': len(games),
                     'accuracy': round(sum(c for c, _q in games) / questions * 100) if questions else None})
    played = [r for r in rows if r['games']]
    questions = sum(q for t, _c, q in scores if t in pack['topics'])
    correct = sum(c for t, c, _q in scores if t in pack['topics'])
    unplayed = [r for r in rows if not r['games']]
    next_row = unplayed[0] if unplayed else min(rows, key=lambda r: r['accuracy'])
    return {'topics': rows, 'played': len(played), 'total': len(rows), 'done': not unplayed,
            'accuracy': round(correct / questions * 100) if questions else None, 'next': next_row['topic']}


def pack_topic(slug, wanted, scores):
    """The topic a pack quiz should be about: `wanted` when it belongs to the pack, else the pack's next topic for
    this player. None for an unknown pack."""
    pack = PACKS_BY_SLUG.get(slug)
    if not pack:
        return None
    return wanted if wanted in pack['topics'] else progress(pack, scores)['next']


def finished_any(topics_played):
    """Whether a player has played every topic of at least one pack (the Pack master badge)."""
    return any(set(pack['topics']) <= topics_played for pack in PACKS)
