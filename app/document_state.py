"""Content identity is independent of renderer and disk revisions."""

from dataclasses import dataclass, field
from uuid import uuid4


@dataclass
class Document:
    text: str = ""
    revision: int = 0
    identity: object = field(default_factory=uuid4)
    saved_text: str = ""
    replacements: list = field(default_factory=list)
    future: list = field(default_factory=list)

    def snapshot(self):
        return self.identity, self.revision, self.text

    def change(self, text):
        if text != self.text:
            self.text = text
            self.revision += 1
            self.future.clear()

    @property
    def modified(self):
        return self.text != self.saved_text

    def saved(self, receipt):
        if receipt[0] == self.identity:
            self.saved_text = receipt[2]
            return True
        return False

    def replace(self, text):
        self.replacements.append((self.text, text))
        self.change(text)

    def at_boundary(self, redo):
        entries = self.future if redo else self.replacements
        return bool(entries and self.text == entries[-1][0 if redo else 1])

    def replay(self, redo):
        source, target = (self.future, self.replacements) if redo else (self.replacements, self.future)
        if not source:
            return False
        before, after = source[-1]
        if self.text != (before if redo else after):
            return False
        self.text = after if redo else before
        self.revision += 1
        target.append(source.pop())
        return True
