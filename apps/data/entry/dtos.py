import dataclasses


@dataclasses.dataclass
class LinkedPageAuthor:
    name: str | None
    url: str | None
    photo: str | None  # url


@dataclasses.dataclass
class LinkedPage:
    url: str
    title: str
    description: str
    author: LinkedPageAuthor | None
