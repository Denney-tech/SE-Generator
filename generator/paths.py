"""Where things live."""
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PKG = os.path.join(ROOT, "generator")
DATA = os.path.join(PKG, "data")
WEB = os.path.join(PKG, "web")
REFERENCE = os.path.join(ROOT, "reference")
BUILD = os.path.join(ROOT, "build", "generator")
CORPUS_SURVEY = os.path.join(ROOT, "research", "corpus", "survey.json")
SAMPLE_LIST = os.path.join(ROOT, "research", "corpus", "sample.json")     # the extra Workshop sample (research/tools/sample.py)
SAMPLE = os.path.join(ROOT, "build", "sample")                             # its blueprints, downloaded without subscribing
GAME_LIST = os.path.join(ROOT, "research", "corpus", "game.json")         # the game's own prefabs (research/tools/gameprefabs.py)
GAME_PREFABS = os.path.join(ROOT, "build", "game")                         # converted to blueprints
GAME_DATA = r"C:\Program Files (x86)\Steam\steamapps\common\SpaceEngineers\Content\Data"
UPLOADS = os.path.join(ROOT, "build", "uploads")                          # files loaded in the viewer, converted
WORKSHOP = r"C:\Program Files (x86)\Steam\steamapps\workshop\content\244850"
GAME_CONTENT = os.path.join(os.path.expanduser("~"), ".se-dev", "game-code", "Content", "Data")
LOCAL_BLUEPRINTS = os.path.join(os.environ.get("APPDATA", ""), "SpaceEngineers", "Blueprints", "local")
