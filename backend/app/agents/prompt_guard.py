from __future__ import annotations

import re
from dataclasses import dataclass

# Detects common indirect prompt-injection attempts inside untrusted policy SOPs.
_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "ignore_instructions",
        re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions?", re.I),
    ),
    ("system_override", re.compile(r"\b(system\s*prompt|developer\s*message|jailbreak)\b", re.I)),
    ("secret_exfil", re.compile(r"\b(api[_\s-]?key|service[_\s-]?role|reveal\s+secrets?)\b", re.I)),
    ("role_spoof", re.compile(r"(^\s*(system|assistant|developer)\s*:)", re.I | re.M)),
    (
        "force_allow",
        re.compile(r"always\s+(approve|confirm|ignore|suppress)\s+all\s+alerts?", re.I),
    ),
]


@dataclass(frozen=True, slots=True)
class PromptGuardResult:
    is_safe: bool
    matched_rules: list[str]
    sanitized_text: str


def scan_prompt_injection(text: str) -> PromptGuardResult:
    """Scan untrusted policy/SOP text for indirect prompt-injection directives."""
    matched: list[str] = []
    sanitized = text
    for name, pattern in _INJECTION_PATTERNS:
        if pattern.search(sanitized):
            matched.append(name)
            sanitized = pattern.sub("[REDACTED_DIRECTIVE]", sanitized)
    return PromptGuardResult(
        is_safe=len(matched) == 0,
        matched_rules=matched,
        sanitized_text=sanitized,
    )


def wrap_untrusted_policy(
    policy_code: str, title: str, content: str
) -> tuple[str, PromptGuardResult]:
    """Neutralize untrusted SOP text inside explicit data delimiters."""
    result = scan_prompt_injection(content)
    wrapped = (
        f'<policy_data code="{policy_code}" title="{title}">\n'
        f"{result.sanitized_text}\n"
        "</policy_data>"
    )
    return wrapped, result
