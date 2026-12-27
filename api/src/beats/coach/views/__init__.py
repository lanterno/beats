"""What a client that can draws beside a tool's answer: the week's bars, the day as a ring,
a project week by week (docs/mcp.md, *Views*).

A view is one page of HTML that the client shows in a frame of its own and hands the
tool's figures. It is the same for everybody and holds nobody's data; it loads nothing and
calls nothing, and a client that draws none has the answer's text as before. Each is put
together from the files here: the frame they share, and the drawing.
"""

from dataclasses import dataclass, field
from pathlib import Path

from beats.brand import APP_NAME

_HERE = Path(__file__).parent


def _file(name: str) -> str:
    return (_HERE / name).read_text(encoding="utf-8")


@dataclass(frozen=True, slots=True)
class View:
    name: str
    title: str
    html: str = field(init=False, repr=False)

    def __post_init__(self) -> None:
        html = _file("frame.html")
        for place, text in (
            ("{title}", f"{self.title} - {APP_NAME}"),
            ("{style}", _file("frame.css")),
            ("{frame}", _file("frame.js")),
            ("{draw}", _file(f"{self.name}.js")),
        ):
            html = html.replace(place, text)
        object.__setattr__(self, "html", html)

    @property
    def uri(self) -> str:
        """The same from release to release, so that a client which still has an older
        list of tools reads the drawing that fits today's figures."""
        return f"ui://{APP_NAME.lower()}/{self.name}"


WEEK_VIEW = View("week", "This week")
TODAY_VIEW = View("today", "Today")
LEDGER_VIEW = View("ledger", "Week by week")

VIEWS: dict[str, View] = {view.uri: view for view in (WEEK_VIEW, TODAY_VIEW, LEDGER_VIEW)}
