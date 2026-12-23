from flask import Blueprint

bp = Blueprint("admin", __name__)

from . import routes  # noqa: E402,F401
from . import auth  # noqa: E402,F401
from . import control  # noqa: E402,F401
from . import leads  # noqa: E402,F401
