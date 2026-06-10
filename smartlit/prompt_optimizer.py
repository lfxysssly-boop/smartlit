"""Token structural trimming optimizer (Phase 5 T5.3)."""
import re
import logging
from dataclasses import dataclass, field
from typing import Literal

logger = logging.getLogger(__name__)

# Words that trigger full sentence preservation
_PRESERVE_KEYWORDS = frozenset([
    "绝对", "必须", "禁止", "不允许", "严格", "绝不", "不得",
    "absolutely", "must", "never", "strictly", "forbidden",
])


@dataclass
class OptimizationResult:
    """Result of prompt optimization."""
    original: str
    optimized: str
    original_tokens: int
    optimized_tokens: int
    savings_percent: float
    steps_applied: list[str] = field(default_factory=list)


def _estimate_tokens(text: str) -> int:
    """Estimate token count (rough: len/4 for CJK-mixed text)."""
    return max(1, len(text) // 4)


def _is_protected(line: str) -> bool:
    """Check if a line contains any whitelist keyword (must be preserved)."""
    lower = line.lower()
    return any(kw in lower for kw in _PRESERVE_KEYWORDS)


class PromptOptimizer:
    """Structural-only prompt optimizer.

    Reduces token count by cleaning up formatting without changing semantics:
    1. Remove extra blank lines (collapse 3+ consecutive blanks to 1)
    2. Merge duplicate constraint lines
    3. Trim verbose examples (truncate long examples to max_example_length)
    """

    def __init__(
        self,
        enabled: bool = False,
        mode: Literal["structural_only"] = "structural_only",
        remove_extra_blank_lines: bool = True,
        merge_duplicate_constraints: bool = True,
        trim_verbose_examples: bool = True,
        max_example_length: int = 200,
        preserve_whitelist: list[str] | None = None,
    ) -> None:
        self.enabled = enabled
        self.mode = mode
        self.remove_extra_blank_lines = remove_extra_blank_lines
        self.merge_duplicate_constraints = merge_duplicate_constraints
        self.trim_verbose_examples = trim_verbose_examples
        self.max_example_length = max(50, max_example_length)
        # Allow additional custom keywords
        if preserve_whitelist:
            self._preserve_keywords = _PRESERVE_KEYWORDS | frozenset(
                k.lower() for k in preserve_whitelist
            )
        else:
            self._preserve_keywords = _PRESERVE_KEYWORDS

    def optimize(self, text: str) -> OptimizationResult:
        """Apply structural optimizations to the prompt text."""
        if not self.enabled:
            return OptimizationResult(
                original=text,
                optimized=text,
                original_tokens=_estimate_tokens(text),
                optimized_tokens=_estimate_tokens(text),
                savings_percent=0.0,
                steps_applied=["disabled"],
            )

        current = text
        steps: list[str] = []

        if self.remove_extra_blank_lines:
            before = current
            # Collapse 3+ consecutive blank lines to 1
            current = re.sub(r'\n{3,}', '\n\n', current)
            # Also collapse trailing whitespace on each line
            current = re.sub(r'[ \t]+$', '', current, flags=re.MULTILINE)
            if current != before:
                steps.append("remove_extra_blank_lines")

        if self.merge_duplicate_constraints:
            before = current
            current = self._merge_duplicates(current)
            if current != before:
                steps.append("merge_duplicate_constraints")

        if self.trim_verbose_examples:
            before = current
            current = self._trim_examples(current)
            if current != before:
                steps.append("trim_verbose_examples")

        orig_tokens = _estimate_tokens(text)
        opt_tokens = _estimate_tokens(current)
        savings = ((orig_tokens - opt_tokens) / orig_tokens * 100) if orig_tokens > 0 else 0.0

        return OptimizationResult(
            original=text,
            optimized=current,
            original_tokens=orig_tokens,
            optimized_tokens=opt_tokens,
            savings_percent=round(savings, 2),
            steps_applied=steps,
        )

    def _merge_duplicates(self, text: str) -> str:
        """Remove duplicate non-protected lines, keeping first occurrence."""
        lines = text.split('\n')
        seen: set[str] = set()
        result: list[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped or _is_protected(line):
                result.append(line)
                continue
            if stripped in seen:
                continue
            seen.add(stripped)
            result.append(line)
        return '\n'.join(result)

    def _trim_examples(self, text: str) -> str:
        """Truncate lines that look like long examples (> max_example_length)."""
        lines = text.split('\n')
        result: list[str] = []
        in_example = False
        for line in lines:
            if _is_protected(line):
                result.append(line)
                in_example = False
                continue
            # Detect example blocks (lines starting with common example markers)
            stripped = line.strip()
            if stripped.startswith(('例', 'Example', '示例', 'e.g.', '比如', '例如')):
                in_example = True
            elif in_example and not stripped:
                in_example = False

            if in_example and len(stripped) > self.max_example_length:
                line = stripped[:self.max_example_length] + "..."
            result.append(line)
        return '\n'.join(result)