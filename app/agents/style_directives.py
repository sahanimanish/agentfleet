"""Slash-style response directives and execution mode parser.

Add new directives by adding an entry to `DIRECTIVE_REGISTRY`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class DirectiveSpec:
    name: str
    kind: str  # "style" or "mode"
    description: str
    instruction: str


DIRECTIVE_REGISTRY: dict[str, DirectiveSpec] = {
    "professional": DirectiveSpec(
        name="professional",
        kind="style",
        description="Polished, formal business tone",
        instruction="Respond in a clear, polished, professional business tone.",
    ),
    "casual": DirectiveSpec(
        name="casual",
        kind="style",
        description="Friendly, conversational tone",
        instruction="Respond in a warm, friendly, conversational style.",
    ),
    "brief": DirectiveSpec(
        name="brief",
        kind="style",
        description="Concise summary with minimal prose",
        instruction="Be extremely concise; favor tight bullets and key takeaways.",
    ),
    "detailed": DirectiveSpec(
        name="detailed",
        kind="style",
        description="Comprehensive, thorough breakdown",
        instruction="Provide a thorough, comprehensive explanation with supporting details.",
    ),
    "technical": DirectiveSpec(
        name="technical",
        kind="style",
        description="Engineering-focused with precise specifics",
        instruction="Use precise technical terminology, architecture details, and exact specifications.",
    ),
    "executive": DirectiveSpec(
        name="executive",
        kind="style",
        description="Decision-ready summary for leadership",
        instruction="Frame the response for executives: lead with bottom-line impact, risks, and recommendations.",
    ),
    "simple": DirectiveSpec(
        name="simple",
        kind="style",
        description="Plain language, jargon-free explanation",
        instruction="Explain concepts in simple, accessible language without unnecessary jargon.",
    ),
    "stepwise": DirectiveSpec(
        name="stepwise",
        kind="style",
        description="Numbered step-by-step walkthrough",
        instruction="Structure the response as clear numbered steps in execution order.",
    ),
    "review": DirectiveSpec(
        name="review",
        kind="style",
        description="Critical review highlighting strengths and gaps",
        instruction="Critically review the topic/artifact, listing strengths, issues, and concrete improvements.",
    ),
    "creative": DirectiveSpec(
        name="creative",
        kind="style",
        description="Imaginative, original framing",
        instruction="Approach the task creatively with engaging structure and fresh ideas.",
    ),
    "visual": DirectiveSpec(
        name="visual",
        kind="style",
        description="Prefer charts, tables, and inline Generative UI HTML",
        instruction="Prefer rich visual presentation: output self-contained fenced ```html blocks for dashboards, charts, and interactive UI cards (they render live in real time in chat).",
    ),
    "swarm": DirectiveSpec(
        name="swarm",
        kind="mode",
        description="Split task across parallel worker agents",
        instruction="Decompose this task into independent sub-tasks and run them concurrently using run_swarm.",
    ),
    "workflow": DirectiveSpec(
        name="workflow",
        kind="mode",
        description="Run ordered multi-stage agent pipeline",
        instruction="Execute this task as ordered stages where steps in each stage run in parallel and feed the next stage.",
    ),
    "expert": DirectiveSpec(
        name="expert",
        kind="mode",
        description="Invoke one specialist agent (e.g. /expert sanctions reviewer: ...)",
        instruction="Delegate directly to a focused specialist agent matching the requested expert role.",
    ),
    "goal": DirectiveSpec(
        name="goal",
        kind="mode",
        description="Plan with success criteria ('Done when:') and reviewer verification",
        instruction="Operate in Goal mode: define objective, steps, and Done-when criteria, then verify against them.",
    ),
}


@dataclass
class ParsedDirective:
    """Result of parsing slash directives from a user prompt."""

    raw_prompt: str
    clean_prompt: str
    mode: str = "chat"  # chat | swarm | workflow | expert | goal
    styles: list[str] = field(default_factory=list)
    expert_role: str = ""
    done_when: list[str] = field(default_factory=list)
    extra_instructions: list[str] = field(default_factory=list)


_SLASH_TOKEN_RE = re.compile(r"(?:^|\s)/([a-zA-Z_][a-zA-Z0-9_-]*)")


def parse_task_directives(prompt: str) -> ParsedDirective:
    """Extract leading or inline slash directives, /expert role, and Done when: criteria."""
    text = (prompt or "").strip()
    styles: list[str] = []
    mode = "chat"
    expert_role = ""
    extra: list[str] = []

    # Handle `/expert <role>: <task>`
    expert_match = re.match(r"^/expert\s+([^:\n]+):\s*(.+)$", text, flags=re.IGNORECASE | re.DOTALL)
    if expert_match:
        mode = "expert"
        expert_role = expert_match.group(1).strip()
        text = expert_match.group(2).strip()
        extra.append(DIRECTIVE_REGISTRY["expert"].instruction)

    # Extract all known `/directive` tokens
    found_tokens = _SLASH_TOKEN_RE.findall(text)
    cleaned = text
    for tok in found_tokens:
        key = tok.lower()
        spec = DIRECTIVE_REGISTRY.get(key)
        if spec is None:
            continue
        cleaned = re.sub(rf"(^|\s)/{re.escape(tok)}\b", " ", cleaned, count=1).strip()
        if spec.kind == "mode":
            mode = spec.name
            extra.append(spec.instruction)
        else:
            if spec.name not in styles:
                styles.append(spec.name)
                extra.append(spec.instruction)

    # Extract `Done when:` criteria lines for /goal mode
    done_when: list[str] = []
    done_match = re.search(r"Done when:\s*(.+)$", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if done_match:
        block = done_match.group(1).strip()
        for line in block.splitlines():
            item = re.sub(r"^[-*\d.)\s]+", "", line).strip()
            if item:
                done_when.append(item)
        if not done_when and block:
            done_when = [s.strip() for s in block.split(";") if s.strip()]

    return ParsedDirective(
        raw_prompt=prompt,
        clean_prompt=cleaned or text,
        mode=mode,
        styles=styles,
        expert_role=expert_role,
        done_when=done_when,
        extra_instructions=extra,
    )


def list_directives() -> list[dict[str, Any]]:
    """Return directive metadata for GET /api/directives and UI autocomplete."""
    return [
        {
            "name": f"/{spec.name}",
            "slug": spec.name,
            "kind": spec.kind,
            "description": spec.description,
        }
        for spec in DIRECTIVE_REGISTRY.values()
    ]
