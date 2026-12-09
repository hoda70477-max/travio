"""A tiny, explicit state machine used for booking, payment and refund status.

Business rule: a status can only change along transitions that are listed
here. Anything else raises ``InvalidTransition`` so inconsistent states are
rejected in one place instead of being checked ad hoc in views.
"""
from __future__ import annotations

from typing import Generic, Hashable, Iterable, Mapping, TypeVar

S = TypeVar("S", bound=Hashable)


class InvalidTransition(Exception):
    """Raised when a status change is not allowed."""


class StateMachine(Generic[S]):
    def __init__(self, name: str, transitions: Mapping[S, Iterable[S]]) -> None:
        self.name = name
        self._transitions = {state: frozenset(targets) for state, targets in transitions.items()}
        known = set(self._transitions)
        for state, targets in self._transitions.items():
            unknown = targets - known
            if unknown:
                raise ValueError(f"{name}: {state!r} points to undeclared states {unknown!r}")

    @property
    def states(self) -> frozenset:
        return frozenset(self._transitions)

    def allowed_from(self, current: S) -> frozenset:
        return self._transitions[current]

    def is_terminal(self, state: S) -> bool:
        return not self._transitions[state]

    def can_transition(self, current: S, target: S) -> bool:
        return target in self._transitions.get(current, frozenset())

    def ensure(self, current: S, target: S) -> None:
        if not self.can_transition(current, target):
            raise InvalidTransition(f"{self.name}: cannot change status from {current!r} to {target!r}")
