"""Wire schema for the isolated authenticated application."""
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

Key = Annotated[str, Field(pattern="^[a-f0-9]{32}$")]
Text = Annotated[str, Field(min_length=1, max_length=1600)]
Label = Annotated[str, Field(min_length=1, max_length=120)]
Number = Annotated[int, Field(ge=1, le=9007199254740991)]
PREFACES = ("按自己的节奏来。", "可以随时跳过。", "只选这一件。")


class Wire(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


class Start(Wire):
    kind: Literal["text", "shortcut", "followup", "voice", "cancel"]


class Ack(Wire):
    turn: Number
    revoked: StrictBool
    blocked: Literal["urgent", "pause"] | None = None


class Signal(Wire):
    status: Literal["urgent", "pause"]
    text: str = Field(max_length=1600)


class Departure(Wire):
    safety: Literal["urgent", "pause"] | None = None


class Input(Wire):
    turn: Number
    original: Text
    edited: Text
    self_confirmed: StrictBool = False
    assessment: Key | None = None


class Block(Wire):
    turn: Number
    status: Literal["urgent", "pause", "refused", "clarify", "sleep", "unavailable"]


class Action(Wire):
    turn: Number
    status: Literal["card"]
    decision: Key
    engine: Literal["nut", "mov", "rec"]
    title: Label
    action: Label
    seconds: int = Field(ge=1, le=60)
    intro: Label
    source: Literal["static", "substitute", "fallback"]
    reference: str = Field(default="示例", pattern=r"^(?:示例|通用|(?:示例|受控) · (?:KE|MAT)-[0-9]{3})$")

    @field_validator("intro")
    @classmethod
    def approved(cls, text):
        if text not in PREFACES:
            raise ValueError("unapproved phrase")
        return text


Decision = Annotated[Action | Block, Field(discriminator="status")]


class Confirm(Wire):
    event: Key
    decision: Key
    confirmed: StrictBool

    @field_validator("confirmed")
    @classmethod
    def require_true(cls, value):
        if not value:
            raise ValueError("explicit confirmation required")
        return value


class Progress(Wire):
    count: int = Field(ge=0)
    cells: int = Field(ge=0)


class Receipt(Progress):
    status: Literal["credited"]
    event: Key
    decision: Key
