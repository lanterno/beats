"""Where people heard of the product: one tap, once a first session is finished
(PRIVACY.md, *Where you heard of LifePete*). The places are a fixed list, so nothing
typed can hold a name.
"""

from enum import StrEnum


class Place(StrEnum):
    FRIEND = "friend"
    REPORT = "report"
    WORK = "work"
    SEARCH = "search"
    ASSISTANT = "assistant"
    FORUM = "forum"
    ARTICLE = "article"
    GITHUB = "github"
    STORE = "store"
    OBSIDIAN = "obsidian"
    ELSEWHERE = "elsewhere"
