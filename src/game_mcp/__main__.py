import os

from .db import make_engine
from .server import build_server

build_server(make_engine(os.environ["GAME_DB_URL"])).run("stdio")
