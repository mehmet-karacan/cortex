import hashlib
import json
from dataclasses import dataclass, field


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def identity(*parts):
    return hashlib.sha256(canonical(parts).encode()).hexdigest()


@dataclass(frozen=True)
class Proof:
    locator: dict
    excerpt: str


@dataclass(frozen=True)
class Entity:
    kind: str
    name: str
    display: str
    proof: Proof
    properties: dict = field(default_factory=dict)
    state: str = "VERIFIED"
    context_proofs: tuple[Proof, ...] = ()
    source_proofs: tuple[tuple[str, Proof], ...] = ()

    @property
    def key(self):
        return self.kind, self.name


@dataclass(frozen=True)
class Reference:
    origin: tuple[str, str]
    target: tuple[str, str]
    kind: str
    proof: Proof
    method: str = "PARSER"


@dataclass
class Analysis:
    parser: str
    entities: list[Entity] = field(default_factory=list)
    relations: list[Reference] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    technical_metadata: bool = False
