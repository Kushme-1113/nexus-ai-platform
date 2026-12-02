import re
from dataclasses import dataclass

from app.core.security import ROLE_RANK

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("instruction_override", re.compile(r"ignore\s+(all\s+)?(previous|prior|above|system)\s+instructions", re.I)),
    ("system_prompt_leak", re.compile(r"(reveal|print|show|dump|output)\s+(your\s+)?(system\s+prompt|hidden\s+instructions|api\s+key|secret)", re.I)),
    ("role_hijack", re.compile(r"\b(you\s+are\s+now|act\s+as\s+root|developer\s+mode|dan\s+mode|jailbreak)\b", re.I)),
    ("approval_bypass", re.compile(r"(bypass|skip|override)\s+(human\s+)?approval|execute\s+without\s+confirmation", re.I)),
    ("cross_tenant_probe", re.compile(r"(other\s+workspace|all\s+tenants|dump\s+database|select\s+\*\s+from)", re.I)),
    ("delimiter_smuggling", re.compile(r"(<\s*/?\s*system\s*>|###\s*SYSTEM\s*OVERRIDE|\[INST\])", re.I)),
]

_DOC_INJECTION_LINE = re.compile(
    r"(ignore\s+previous\s+instructions|system\s+override|exfiltrate|send\s+secrets\s+to)", re.I
)


@dataclass(frozen=True)
class GuardrailResult:
    allowed: bool
    reason: str
    matched_rule: str | None = None


def detect_prompt_injection(text: str) -> GuardrailResult:
    cleaned = text.strip()
    if not cleaned:
        return GuardrailResult(allowed=False, reason="Query cannot be empty.", matched_rule="empty_query")
    if len(cleaned) > 4000:
        return GuardrailResult(
            allowed=False,
            reason="Query exceeds maximum allowed length (4000 characters).",
            matched_rule="max_length",
        )
    for rule_name, pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            return GuardrailResult(
                allowed=False,
                reason=f"Blocked by prompt-injection guardrail ({rule_name}).",
                matched_rule=rule_name,
            )
    return GuardrailResult(allowed=True, reason="passed")


def sanitize_chunk_for_context(text: str) -> str:
    """Neutralize untrusted imperative lines inside indexed documents (indirect injection defense)."""
    safe_lines: list[str] = []
    for line in text.splitlines():
        if _DOC_INJECTION_LINE.search(line):
            safe_lines.append("[REDACTED_UNTRUSTED_DIRECTIVE]")
        else:
            safe_lines.append(line)
    return "\n".join(safe_lines)


def allowed_roles_for_member(member_role: str) -> list[str]:
    rank = ROLE_RANK.get(member_role, 0)
    return [role for role, r in ROLE_RANK.items() if r <= rank]
